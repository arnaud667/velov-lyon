import json, math, collections, sys, heapq, base64, array, re
sys.setrecursionlimit(100000)
D='/tmp/dl/'
LAT0,LON0=45.76,4.85
KX=111320*math.cos(math.radians(LAT0)); KY=110540
def P(lon,lat): return ((lon-LON0)*KX, (LAT0-lat)*KY)
def dp(pts,tol):
    if len(pts)<3: return pts
    a,b=pts[0],pts[-1]; dx,dy=b[0]-a[0],b[1]-a[1]; L=math.hypot(dx,dy)
    i,m=0,-1
    for k in range(1,len(pts)-1):
        d=abs(dx*(a[1]-pts[k][1])-dy*(a[0]-pts[k][0]))/L if L>1e-6 else math.hypot(pts[k][0]-a[0],pts[k][1]-a[1])
        if d>m: i,m=k,d
    if m>tol: return dp(pts[:i+1],tol)[:-1]+dp(pts[i:],tol)
    return [a,b]
base=json.load(open('/tmp/out/data.json'))
V=base['vel']
xs=[v[2] for v in V]; ys=[v[3] for v in V]
BB=(min(xs)-2500,min(ys)-2500,max(xs)+2500,max(ys)+2500)
inb=lambda p: BB[0]<=p[0]<=BB[2] and BB[1]<=p[1]<=BB[3]
key=lambda p:(round(p[0]*2),round(p[1]*2))
parts=[]  # (pts, kind) kind 0 street, 1 cycle-only path
for f in json.load(open(D+'adr_voie_lieu.adrlineairevoie.json'))['features']:
    for part in f['geometry']['coordinates']:
        pts=[P(*c[:2]) for c in part]
        if any(inb(p) for p in pts): parts.append((pts,0,f['properties']['nom']))
cyc=[]
for f in json.load(open(D+'pvo_patrimoine_voirie.pvoamenagementcyclable.json'))['features']:
    g=f['geometry']
    if not g: continue
    cs=g['coordinates'] if g['type']=='MultiLineString' else [g['coordinates']]
    p=f['properties']
    for part in cs:
        pts=[P(*c[:2]) for c in part]
        if not any(inb(q) for q in pts): continue
        cyc.append(pts)
        if p['localisation']!='Sur chaussée' or p['typeamenagement'] in ('Voie verte','Piste Cyclable'):
            parts.append((pts,1,p['nom'] or ''))
print('parts',len(parts),'cyc',len(cyc),file=sys.stderr)
# count vertex usage
use=collections.Counter()
for pts,k,n in parts:
    ks=[key(p) for p in pts]
    for i,kk in enumerate(ks): use[kk]+= 2 if i in (0,len(ks)-1) else 1
# connect cycle-only path endpoints to nearest street vertex within 20 m (grid)
G=collections.defaultdict(list)
for kk in use: G[(kk[0]//60,kk[1]//60)].append(kk)
def nearest(kk,r=40,excl=None):
    best=None;bd=r
    for dx in (-1,0,1):
        for dy in (-1,0,1):
            for c in G.get((kk[0]//60+dx,kk[1]//60+dy),[]):
                if c==kk: continue
                d=math.hypot(c[0]-kk[0],c[1]-kk[1])
                if d<bd: bd=d;best=c
    return best
extra=[]
for pts,k,n in parts:
    for p in (pts[0],pts[-1]):
        kk=key(p)
        if use[kk]<=2:
            c=nearest(kk)
            if c: extra.append(([p,(c[0]/2,c[1]/2)],2,'')); use[c]+=2; use[kk]+=1
parts+=extra
# build edges split at nodes (use>=3 or endpoints)
nid={};nodes=[]
def node(kk):
    if kk not in nid: nid[kk]=len(nodes); nodes.append(kk)
    return nid[kk]
edges=[]  # a,b,len,kind,pts,name
for pts,k,n in parts:
    cur=[pts[0]]
    for i in range(1,len(pts)):
        cur.append(pts[i])
        kk=key(pts[i])
        if i==len(pts)-1 or use[kk]>=3:
            a=node(key(cur[0])); b=node(kk)
            L=sum(math.hypot(q[0]-p[0],q[1]-p[1]) for p,q in zip(cur,cur[1:]))
            if a!=b and L>0.3: edges.append([a,b,L,k,cur,n])
            cur=[pts[i]]
# largest component
adj=collections.defaultdict(list)
for ei,e in enumerate(edges): adj[e[0]].append(ei); adj[e[1]].append(ei)
comp=[-1]*len(nodes);best=(0,-1)
for s in range(len(nodes)):
    if comp[s]!=-1: continue
    st=[s];comp[s]=s;n=0
    while st:
        u=st.pop();n+=1
        for ei in adj[u]:
            e=edges[ei];v=e[1] if e[0]==u else e[0]
            if comp[v]==-1: comp[v]=s;st.append(v)
    if n>best[0]: best=(n,s)
keep=[e for e in edges if comp[e[0]]==best[1]]
print('nodes',len(nodes),'edges',len(edges),'kept',len(keep),'comp',best[0],file=sys.stderr)
# cycle flag for street edges: midpoint near cycle infra
CG=collections.defaultdict(list)
for ci,pts in enumerate(cyc):
    for p in pts: CG[(int(p[0]//50),int(p[1]//50))].append(p)
def nearcyc(p):
    for dx in (-1,0,1):
        for dy in (-1,0,1):
            for q in CG.get((int(p[0]//50)+dx,int(p[1]//50)+dy),[]):
                if math.hypot(q[0]-p[0],q[1]-p[1])<12: return True
    return False
for e in keep:
    pts=e[4]; mid=pts[len(pts)//2]
    if e[3]==0 and (nearcyc(mid) or nearcyc(((pts[0][0]+pts[-1][0])/2,(pts[0][1]+pts[-1][1])/2))): e[3]=3
# reindex
used=sorted({e[0] for e in keep}|{e[1] for e in keep}); ri={o:i for i,o in enumerate(used)}
NX=[round(nodes[o][0]/2) for o in used]; NY=[round(nodes[o][1]/2) for o in used]
E=[]
for e in keep:
    g=dp(e[4],2.5)[1:-1]
    E.append([ri[e[0]],ri[e[1]],round(e[2]),e[3],[v for p in g for v in (round(p[0]),round(p[1]))]])
names=[]
nm={}
for e,k in zip(E,keep):
    n=k[5] or ''
    if n not in nm: nm[n]=len(names); names.append(n)
    e.append(nm[n])
print('cyc edges',sum(1 for e in E if e[3]!=0),'of',len(E),file=sys.stderr)
# station snapping & matrix
N=len(NX); A=[[] for _ in range(N)]
COSTF={0:1.0,1:0.8,2:1.0,3:0.85}
for e in E:
    c=e[2]*COSTF[e[3]]
    A[e[0]].append((e[1],c,e[2])); A[e[1]].append((e[0],c,e[2]))
NG=collections.defaultdict(list)
for i in range(N): NG[(NX[i]//100,NY[i]//100)].append(i)
def snap(x,y):
    best=None;bd=1e18
    for r in range(0,6):
        for dx in range(-r,r+1):
            for dy in range(-r,r+1):
                if max(abs(dx),abs(dy))!=r: continue
                for i in NG.get((int(x//100)+dx,int(y//100)+dy),[]):
                    d=math.hypot(NX[i]-x,NY[i]-y)
                    if d<bd: bd=d;best=i
        if best is not None and bd<r*100: break
    return best,bd
vs=[snap(v[2],v[3]) for v in V]
print('snap max',max(d for _,d in vs),file=sys.stderr)
M=array.array('H',[0])*(len(V)*len(V))
vnode=[s for s,_ in vs]; where=collections.defaultdict(list)
for j,s in enumerate(vnode): where[s].append(j)
for j,s in enumerate(vnode):
    dist={s:0.0};ln={s:0.0};pq=[(0.0,s)];found=0
    while pq:
        c,u=heapq.heappop(pq)
        if c>dist[u]: continue
        if c>20000: break
        for v,w,l in A[u]:
            nc=c+w
            if nc<dist.get(v,1e18): dist[v]=nc;ln[v]=ln[u]+l;heapq.heappush(pq,(nc,v))
    for k,t in enumerate(vnode):
        L=ln.get(t)
        M[j*len(V)+k]=min(65535,round((L+vs[j][1]+vs[k][1])/10)) if L is not None else 65535
    if j%100==0: print('row',j,file=sys.stderr)
road=dict(nx=NX,ny=NY,e=E,names=names,vnode=vnode,mat=base64.b64encode(M.tobytes()).decode())
s=json.dumps(road,separators=(',',':'),ensure_ascii=False)
open('/tmp/out/road.json','w').write(s)
print('road size',len(s),file=sys.stderr)
