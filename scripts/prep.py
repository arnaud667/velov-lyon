import json, math, collections, sys
D='/tmp/dl/'
LAT0,LON0=45.76,4.85
sys.setrecursionlimit(100000)
KX=111320*math.cos(math.radians(LAT0)); KY=110540
def P(lon,lat): return ((lon-LON0)*KX, (LAT0-lat)*KY)   # y down
def dp(pts,tol):
    if len(pts)<3: return pts
    a,b=pts[0],pts[-1]; dx,dy=b[0]-a[0],b[1]-a[1]; L=math.hypot(dx,dy) or 1e-9
    i,m=0,-1
    for k in range(1,len(pts)-1):
        d=abs(dx*(a[1]-pts[k][1])-dy*(a[0]-pts[k][0]))/L if L>1e-6 else math.hypot(pts[k][0]-a[0],pts[k][1]-a[1])
        if d>m: i,m=k,d
    if m>tol: return dp(pts[:i+1],tol)[:-1]+dp(pts[i:],tol)
    return [a,b]
def proj_on(line,pt):
    # returns (dist_along, perp_dist)
    best=(1e18,0); acc=0
    for (x1,y1),(x2,y2) in zip(line,line[1:]):
        dx,dy=x2-x1,y2-y1; L2=dx*dx+dy*dy
        t=0 if L2==0 else max(0,min(1,((pt[0]-x1)*dx+(pt[1]-y1)*dy)/L2))
        px,py=x1+t*dx,y1+t*dy; d=math.hypot(pt[0]-px,pt[1]-py)
        if d<best[0]: best=(d,acc+t*math.sqrt(L2))
        acc+=math.sqrt(L2)
    return best[1],best[0]
# --- traces
traces={}
for t in ['tcllignemf_2_0_0','tcllignetram_2_0_0','tcllignebus_2_0_0']:
    for f in json.load(open(D+t+'.json'))['features']:
        p=f['properties']
        if p['type_trace']!='NOM' or p['nom_type_ligne']!='Régulière': continue
        g=f['geometry']['coordinates']
        # merge multilinestring parts in order
        pts=[P(*c[:2]) for part in g for c in part]
        L=sum(math.hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip(pts,pts[1:]))
        key=(p['code_ligne'],'A' if p['sens']=='Aller' else 'R')
        if key not in traces or L>traces[key]['L']:
            traces[key]=dict(L=L,pts=pts,ligne=p['ligne'],fam=p['famille_transport'],col=p['couleur_hex'],dest=p['nom_destination'],did=p['destination'])
# --- stops
stops=[];sidx={};allxy={}
import itertools, unicodedata, re
def toks(x): x=unicodedata.normalize('NFD',x.lower()); x=''.join(c for c in x if not unicodedata.combining(c)); return {t for t in re.split('[^a-z0-9]+',x) if len(t)>=3}
def sim(a,b): return len(toks(a)&toks(b))
by=collections.defaultdict(list)
for f in json.load(open(D+'tclarret.json'))['features']:
    p=f['properties']; lon,lat=f['geometry']['coordinates'][:2]
    xy=P(lon,lat)
    ds=[t for t in (p['desserte'] or '').split(',') if t]
    keys=[(t.split(':')[0],t.split(':')[1]) for t in ds if ':' in t]
    keys=[k for k in keys if k in traces]
    if not keys: continue
    allxy[str(p['id'])]=xy
    i=len(stops); stops.append(dict(n=p['nom'],x=round(xy[0]),y=round(xy[1]),c=p['commune'] or ''))
    for k in keys: by[k].append(i)
print('stops',len(stops),'patterns',len(by),file=sys.stderr)
SPEED={'MET':31,'FUN':12,'TRA':19,'BUS':15}
HW={'MET':4,'FUN':8,'TRA':7,'BUS':15}
pats=[];lines={};nrev=0;nodest=0
for k,ids in by.items():
    tr=traces[k]
    pr=[]
    for i in ids:
        s=stops[i]; a,d=proj_on(tr['pts'],(s['x'],s['y']))
        if d<120: pr.append((a,i))
    pr.sort()
    seq=[];last=-1e9
    for a,i in pr:
        if seq and a-last<30: continue
        seq.append(i); last=a
    if len(seq)<2: continue
    sf=sim(tr['dest'],stops[seq[0]]['n']); sl=sim(tr['dest'],stops[seq[-1]]['n'])
    if sf>sl:
        pr=[(-a,i) for a,i in pr][::-1]; seq=seq[::-1]; nrev+=1
    elif sf==sl: nodest+=1
    # times: along distance
    ds=[]; prev=None
    for a,i in pr:
        if i in seq:
            if prev is not None: ds.append(a-prev)
            prev=a
    code,sens=k; fam=tr['fam']
    hw=HW[fam]
    if fam=='BUS' and code.startswith('C'): hw=9
    if fam=='BUS' and (code.startswith('GE') or code.startswith('S') or code.startswith('N')): hw=30
    sp=SPEED[fam]
    if fam=='BUS' and code.startswith('C'): sp=16
    tt=[round((d/1000/sp*60)+0.4,2) for d in ds]  # min, +dwell
    lines[code]=dict(l=tr['ligne'],f=fam,c=tr['col'])
    pats.append(dict(k=code,d=tr['dest'],h=hw,s=seq,t=tt))
print('rev',nrev,'nodest',nodest,file=sys.stderr)
fs=collections.defaultdict(list)
for p in pats: fs[p['k']].append(p['s'][0])
print('same-first',[k for k,v in fs.items() if len(v)==2 and v[0]==v[1]],file=sys.stderr)
# keep only stops used
used=sorted({i for p in pats for i in p['s']}); remap={o:n for n,o in enumerate(used)}
stops=[stops[i] for i in used]
for p in pats: p['s']=[remap[i] for i in p['s']]
# line shapes for drawing (rail only + all bus simplified hard)
shapes=[]
for (code,sens),tr in traces.items():
    if sens!='A' and (code,'A') in traces: continue
    if code not in lines: continue
    tol=8 if tr['fam']!='BUS' else 25
    shapes.append(dict(k=code,p=[v for x,y in dp(tr['pts'],tol) for v in (round(x),round(y))]))
# velov
vel=[]
for f in json.load(open(D+'velov/v.json'))['features']:
    p=f['properties']
    if p['status']!='OPEN': continue
    x,y=P(p['lng'],p['lat'])
    nm=p['name'].split(' - ',1)[-1].title()
    vel.append(dict(n=nm,id=p['number'],x=round(x),y=round(y),b=p['available_bikes'],e=p['available_bike_stands'],cap=p['bike_stands']))
snap=max(f['properties']['last_update'] for f in json.load(open(D+'velov/v.json'))['features'] if f['properties']['last_update'])
# background: water & communes
def polys(fn,tol):
    out=[]
    for f in json.load(open(D+fn))['features']:
        g=f['geometry']; cs=g['coordinates'] if g['type']=='MultiPolygon' else [g['coordinates']]
        for poly in cs:
            for ring in poly:
                r=dp([P(*c[:2]) for c in ring],tol)
                if len(r)>=3: out.append([v for x,y in r for v in (round(x),round(y))])
    return out
water=polys('fpc_fond_plan_communaut.fpcplandeau.json',12)
comm=[]
for f in json.load(open(D+'adr_voie_lieu.adrcommunes_2024.json'))['features']:
    g=f['geometry']; cs=g['coordinates'] if g['type']=='MultiPolygon' else [g['coordinates']]
    for poly in cs:
        r=dp([P(*c[:2]) for c in poly[0]],30)
        if len(r)>=3: comm.append([v for x,y in r for v in (round(x),round(y))])
data=dict(proj=dict(lat0=LAT0,lon0=LON0,kx=KX,ky=KY),stops=[[s['n'],s['x'],s['y'],s['c']] for s in stops],
  lines=lines,pats=pats,shapes=shapes,vel=[[v['n'],v['id'],v['x'],v['y'],v['b'],v['e'],v['cap']] for v in vel],
  snap=snap,water=water,comm=comm)
s=json.dumps(data,separators=(',',':'),ensure_ascii=False)
open('/tmp/out/data.json','w').write(s)
print('size',len(s),'stops',len(stops),'pats',len(pats),'vel',len(vel),'water',sum(map(len,water)),'comm',sum(map(len,comm)),'shapes',sum(len(x['p']) for x in shapes),snap,file=sys.stderr)
