import json, math, collections, sys, re
LAT0,LON0=45.76,4.85
KX=111320*math.cos(math.radians(LAT0)); KY=110540
f=json.load(open('/tmp/dl/adr_voie_lieu.adradresse.json'))['features']
comm=[];ci={}
st=collections.defaultdict(list)
for x in f:
    p=x['properties'];g=x['geometry']
    if not g or not p['voie']: continue
    lon,lat=g['coordinates'][:2]
    c=(p['commune'] or '').replace(' Arrondissement','')
    if c not in ci: ci[c]=len(comm); comm.append(c)
    st[(p['voie'],ci[c])].append((p['numero'] or '',round((lon-LON0)*KX),round((LAT0-lat)*KY)))
def nk(n):
    m=re.match(r'(\d+)(.*)',n); return (int(m.group(1)),m.group(2)) if m else (10**9,n)
S=[]
for (v,c),L in st.items():
    L.sort(key=lambda t:nk(t[0]))
    seen=set();L2=[]
    for t in L:
        if t[0] in seen: continue
        seen.add(t[0]);L2.append(t)
    xs=[];ys=[];px=py=0
    for n,x,y in L2: xs.append(x-px);ys.append(y-py);px,py=x,y
    S.append([v,c,'|'.join(t[0] for t in L2),xs,ys])
s=json.dumps(dict(c=comm,s=S),separators=(',',':'),ensure_ascii=False)
open('/tmp/out/adresses.json','w').write(s)
print(len(S),'streets',len(s),'bytes',file=sys.stderr)
