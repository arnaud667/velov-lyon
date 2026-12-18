# Construit road.json : graphe des rues pour les trajets à vélo et à pied.
#
# Entrées (exports GeoJSON du WFS Grand Lyon, dans DL) :
#   adr_voie_lieu.adraxevoie         -> axe.json   (tronçons + sens de circulation)
#   pvo_patrimoine_voirie.pvoamenagementcyclable (pistes, bandes, doubles sens cyclables)
#   pvo_patrimoine_voirie.pvozoneapaisee        -> zca.json (zones 30 / de rencontre)
#   fpc_fond_plan_communaut.fpccourbeniveau     -> courbes.npy (via scripts/contours.py)
# et OUT/data.json (stations Vélo'v). Écrit OUT/road.json.
#
# Ce que le graphe sait :
#   - sens uniques (senscirculation), sauf double sens cyclable ou zone 30 /
#     zone de rencontre, où les vélos peuvent rouler à contresens ;
#   - autoroutes, voies rapides, tunnels et trémies exclus ;
#   - escaliers à pied seulement, rues piétonnes à vélo au pas ;
#   - dénivelé de chaque tronçon (courbes de niveau tous les 2 m), dans les deux sens.
import json, math, collections, sys, heapq, base64, array, os
import numpy as np
from scipy.spatial import cKDTree
sys.setrecursionlimit(100000)
DL = os.environ.get('DL', '/tmp/dl/')
OUT = os.environ.get('OUT', '/tmp/out/')
LAT0, LON0 = 45.76, 4.85
KX = 111320*math.cos(math.radians(LAT0)); KY = 110540
def P(lon, lat): return ((lon-LON0)*KX, (LAT0-lat)*KY)
def dp(pts, tol):
    if len(pts) < 3: return pts
    a, b = pts[0], pts[-1]; dx, dy = b[0]-a[0], b[1]-a[1]; L = math.hypot(dx, dy)
    i, m = 0, -1
    for k in range(1, len(pts)-1):
        d = abs(dx*(a[1]-pts[k][1])-dy*(a[0]-pts[k][0]))/L if L > 1e-6 else math.hypot(pts[k][0]-a[0], pts[k][1]-a[1])
        if d > m: i, m = k, d
    if m > tol: return dp(pts[:i+1], tol)[:-1]+dp(pts[i:], tol)
    return [a, b]

# Coût « distance équivalente » : doit rester identique à road.js
BIKE_K = {0: 1.0, 1: 0.8, 2: 1.0, 3: 0.85, 4: 1.6}   # 5 = escalier : interdit à vélo
BIKE_UP, BIKE_DN, BIKE_DNMAX = 20, 4, 0.3
def bike_eq(L, up, dn): return L + BIKE_UP*up - min(BIKE_DN*dn, BIKE_DNMAX*L)

base = json.load(open(OUT+'data.json'))
V = base['vel']
xs = [v[2] for v in V]; ys = [v[3] for v in V]
BB = (min(xs)-2500, min(ys)-2500, max(xs)+2500, max(ys)+2500)
inb = lambda p: BB[0] <= p[0] <= BB[2] and BB[1] <= p[1] <= BB[3]
key = lambda p: (round(p[0]*2), round(p[1]*2))

zone30 = {f['properties']['codetroncon'] for f in json.load(open(DL+'zca.json'))['features']
          if f['properties']['reglementationzca'] in ('Zone 30', 'Zone de rencontre', 'Aire Piétonne')}
FAST = ('Autoroute', 'Voie métropolitaine', 'Boulevard Laurent Bonnevay', 'Rocade', 'Boulevard Périphérique',
        'Bretelle', 'Boulevard Urbain Sud', 'Contournement', 'Porte du', 'Porte de', 'Tunnel', 'Échangeur', 'Echangeur')
# parts: (pts, kind, name, oneway, flat)   oneway 0 double, 1 dans le sens des points, 2 inverse (pour les vélos)
parts = []; drop = 0
for f in json.load(open(DL+'axe.json'))['features']:
    p = f['properties']; g = f['geometry']
    if not g: continue
    nom = p['nom'] or ''
    if p['importance'] in ('Grand axe', 'Tunnel') or p['particularite'] in ('Tunnel', 'Trémie') or nom.startswith(FAST):
        drop += 1; continue
    tc = p['typecirculation']
    kind = 5 if tc == 'Escalier' else 4 if tc == 'Piétons' else 1 if tc in ('Voie verte', 'Cycles') else 0
    s = p['senscirculation']
    ow = 1 if s == 'Conforme' else 2 if s == 'Inverse' else 0
    if ow and (p['codetroncon'] in zone30 or kind == 4): ow = 0
    flat = p['particularite'] == 'Pont'
    cs = g['coordinates'] if g['type'] == 'MultiLineString' else [g['coordinates']]
    for part in cs:
        pts = [P(*c[:2]) for c in part]
        if any(inb(q) for q in pts): parts.append((pts, kind, nom, ow, flat))
print('streets', len(parts), 'dropped (fast roads/tunnels)', drop, file=sys.stderr)
cyc = []; dsc = []
for f in json.load(open(DL+'pvo_patrimoine_voirie.pvoamenagementcyclable.json'))['features']:
    g = f['geometry']
    if not g: continue
    cs = g['coordinates'] if g['type'] == 'MultiLineString' else [g['coordinates']]
    p = f['properties']
    for part in cs:
        pts = [P(*c[:2]) for c in part]
        if not any(inb(q) for q in pts): continue
        cyc.append(pts)
        if p['typeamenagement'] == 'Double sens cyclable': dsc.append(pts)
        if p['localisation'] != 'Sur chaussée' or p['typeamenagement'] in ('Voie verte', 'Piste Cyclable'):
            parts.append((pts, 1, p['nom'] or '', 0, False))
print('parts', len(parts), 'cyc', len(cyc), 'dsc', len(dsc), file=sys.stderr)
use = collections.Counter()
for pts, *_ in parts:
    ks = [key(p) for p in pts]
    for i, kk in enumerate(ks): use[kk] += 2 if i in (0, len(ks)-1) else 1
G = collections.defaultdict(list)
for kk in use: G[(kk[0]//60, kk[1]//60)].append(kk)
def nearest(kk, r=40):
    best = None; bd = r
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for c in G.get((kk[0]//60+dx, kk[1]//60+dy), []):
                if c == kk: continue
                d = math.hypot(c[0]-kk[0], c[1]-kk[1])
                if d < bd: bd = d; best = c
    return best
extra = []
for pts, k, *_ in parts:
    for p in (pts[0], pts[-1]):
        kk = key(p)
        if use[kk] <= 2:
            c = nearest(kk)
            if c: extra.append(([p, (c[0]/2, c[1]/2)], 2, '', 0, False)); use[c] += 2; use[kk] += 1
parts += extra
nid = {}; nodes = []
def node(kk):
    if kk not in nid: nid[kk] = len(nodes); nodes.append(kk)
    return nid[kk]
edges = []  # a,b,len,kind,pts,name,ow,flat
for pts, k, n, ow, flat in parts:
    cur = [pts[0]]
    for i in range(1, len(pts)):
        cur.append(pts[i]); kk = key(pts[i])
        if i == len(pts)-1 or use[kk] >= 3:
            a = node(key(cur[0])); b = node(kk)
            L = sum(math.hypot(q[0]-p[0], q[1]-p[1]) for p, q in zip(cur, cur[1:]))
            if a != b and L > 0.3: edges.append([a, b, L, k, cur, n, ow, flat])
            cur = [pts[i]]
adj = collections.defaultdict(list)
for ei, e in enumerate(edges): adj[e[0]].append(ei); adj[e[1]].append(ei)
comp = [-1]*len(nodes); best = (0, -1)
for s in range(len(nodes)):
    if comp[s] != -1: continue
    st = [s]; comp[s] = s; n = 0
    while st:
        u = st.pop(); n += 1
        for ei in adj[u]:
            e = edges[ei]; v = e[1] if e[0] == u else e[0]
            if comp[v] == -1: comp[v] = s; st.append(v)
    if n > best[0]: best = (n, s)
keep = [e for e in edges if comp[e[0]] == best[1]]
print('nodes', len(nodes), 'edges', len(edges), 'kept', len(keep), file=sys.stderr)
def grid(lines, cell=50):
    g = collections.defaultdict(list)
    for pts in lines:
        for i in range(len(pts)-1):
            # échantillonne tous les ~10 m
            (x0, y0), (x1, y1) = pts[i], pts[i+1]; n = max(1, int(math.hypot(x1-x0, y1-y0)//10))
            for t in range(n+1):
                q = (x0+(x1-x0)*t/n, y0+(y1-y0)*t/n); g[(int(q[0]//cell), int(q[1]//cell))].append(q)
    return g
def near(g, p, r=12, cell=50):
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for q in g.get((int(p[0]//cell)+dx, int(p[1]//cell)+dy), []):
                if math.hypot(q[0]-p[0], q[1]-p[1]) < r: return True
    return False
CG = grid(cyc); DG = grid(dsc)
for e in keep:
    pts = e[4]; mid = pts[len(pts)//2]; cen = ((pts[0][0]+pts[-1][0])/2, (pts[0][1]+pts[-1][1])/2)
    if e[3] == 0 and (near(CG, mid) or near(CG, cen)): e[3] = 3
    if e[6] and (near(DG, mid) or near(DG, cen)): e[6] = 0
print('one-way (bike) edges', sum(1 for e in keep if e[6]), 'of', len(keep), file=sys.stderr)

# ---- altitude : interpolation entre les deux courbes de niveau les plus proches
C = np.load(DL+'courbes.npy'); tree = cKDTree(C[:, :2])
def heights(P):
    P = np.asarray(P); d, i = tree.query(P, k=48, distance_upper_bound=600)
    out = np.empty(len(P))
    for r in range(len(P)):
        ok = np.isfinite(d[r])
        if not ok.any(): out[r] = np.nan; continue
        z = C[i[r][ok], 2]; dd = d[r][ok]; z1 = z[0]; d1 = dd[0]
        o = np.nonzero(z != z1)[0]
        if len(o): z2 = z[o[0]]; d2 = dd[o[0]]; out[r] = z1+(z2-z1)*d1/(d1+d2+1e-6)
        else: out[r] = z1
    return out
samp = []; idx = []
for ei, e in enumerate(keep):
    pts = e[4]; s = [pts[0]]
    for p, q in zip(pts, pts[1:]):
        L = math.hypot(q[0]-p[0], q[1]-p[1]); n = int(L//20)
        for t in range(1, n+1): s.append((p[0]+(q[0]-p[0])*t/(n+1), p[1]+(q[1]-p[1])*t/(n+1)))
        s.append(q)
    idx.append((len(samp), len(s))); samp += s
print('altitude samples', len(samp), file=sys.stderr)
Z = heights(samp); Z = np.where(np.isnan(Z), np.nanmedian(Z), Z)
for e, (o, n) in zip(keep, idx):
    z = Z[o:o+n]
    if e[7] or n < 2: e.append(0); e.append(0); continue
    # lisse un peu pour ne pas compter le bruit de l'interpolation
    if n >= 3: z = np.convolve(np.r_[z[0], z, z[-1]], [1/3, 1/3, 1/3], 'valid')
    dz = np.diff(z); L = e[2]  # pente plafonnée à 25 % (erreurs d'interpolation près des falaises)
    e.append(min(float(dz[dz > 0].sum()), 0.25*L)); e.append(min(float(-dz[dz < 0].sum()), 0.25*L))
print('total climb', round(sum(e[8] for e in keep)), file=sys.stderr)

used = sorted({e[0] for e in keep} | {e[1] for e in keep}); ri = {o: i for i, o in enumerate(used)}
NX = [round(nodes[o][0]/2) for o in used]; NY = [round(nodes[o][1]/2) for o in used]
E = []; names = []; nm = {}
for e in keep:
    g = dp(e[4], 2.5)[1:-1]; n = e[5] or ''
    if n not in nm: nm[n] = len(names); names.append(n)
    # [a, b, longueur, type, points, nom, sens unique vélo, montée a->b, descente a->b]
    E.append([ri[e[0]], ri[e[1]], round(e[2]), e[3], [v for p in g for v in (round(p[0]), round(p[1]))], nm[n], e[6], round(e[8]), round(e[9])])

# ---- matrice station -> station (orientée) en distance équivalente vélo (pente comprise)
N = len(NX); A = [[] for _ in range(N)]
for e in E:
    a, b, L, k, _, _, ow, up, dn = e
    if k == 5: continue
    if ow != 2: A[a].append((b, L*BIKE_K[k]+BIKE_UP*up-min(BIKE_DN*dn, BIKE_DNMAX*L), bike_eq(L, up, dn)))
    if ow != 1: A[b].append((a, L*BIKE_K[k]+BIKE_UP*dn-min(BIKE_DN*up, BIKE_DNMAX*L), bike_eq(L, dn, up)))
NG = collections.defaultdict(list)
for i in range(N): NG[(NX[i]//100, NY[i]//100)].append(i)
def snap(x, y):
    best = None; bd = 1e18
    for r in range(0, 6):
        for dx in range(-r, r+1):
            for dy in range(-r, r+1):
                if max(abs(dx), abs(dy)) != r: continue
                for i in NG.get((int(x//100)+dx, int(y//100)+dy), []):
                    d = math.hypot(NX[i]-x, NY[i]-y)
                    if d < bd: bd = d; best = i
        if best is not None and bd < r*100: break
    return best, bd
vs = [snap(v[2], v[3]) for v in V]
M = array.array('H', [0])*(len(V)*len(V))
vnode = [s for s, _ in vs]
for j, s in enumerate(vnode):
    dist = {s: 0.0}; ln = {s: 0.0}; pq = [(0.0, s)]
    while pq:
        c, u = heapq.heappop(pq)
        if c > dist[u]: continue
        if c > 30000: break
        for v, w, l in A[u]:
            nc = c+w
            if nc < dist.get(v, 1e18): dist[v] = nc; ln[v] = ln[u]+l; heapq.heappush(pq, (nc, v))
    for k, t in enumerate(vnode):
        L = ln.get(t)
        M[j*len(V)+k] = min(65534, round((L+vs[j][1]+vs[k][1])/10)) if L is not None else 65535
    if j % 100 == 0: print('row', j, file=sys.stderr)
# grille d'altitude (100 m) pour estimer la montée des trajets à pied dans router.js
GC = 100; gx0, gy0 = int(BB[0]//GC*GC), int(BB[1]//GC*GC); gnx = int((BB[2]-gx0)//GC)+2; gny = int((BB[3]-gy0)//GC)+2
gz = heights([(gx0+i*GC, gy0+j*GC) for j in range(gny) for i in range(gnx)]); gz = np.where(np.isnan(gz), np.nanmedian(gz), gz)
zg = dict(x0=gx0, y0=gy0, c=GC, nx=gnx, ny=gny, z=base64.b64encode(np.round(gz*10).astype('<i2').tobytes()).decode())
road = dict(v=2, zg=zg, nx=NX, ny=NY, e=E, names=names, vnode=vnode, mat=base64.b64encode(M.tobytes()).decode())
s = json.dumps(road, separators=(',', ':'), ensure_ascii=False)
open(OUT+'road.json', 'w').write(s)
print('road size', len(s), file=sys.stderr)
