import json, math, numpy as np, sys
LAT0,LON0=45.76,4.85
KX=111320*math.cos(math.radians(LAT0)); KY=110540
F=json.load(open(sys.argv[1]))['features']
out=[]
for f in F:
    g=f['geometry']; z=f['properties']['altitude']
    parts=g['coordinates'] if g['type']=='MultiLineString' else [g['coordinates']]
    for part in parts:
        lx=ly=None
        for c in part:
            x=(c[0]-LON0)*KX; y=(LAT0-c[1])*KY
            if lx is None or math.hypot(x-lx,y-ly)>=8: out.append((x,y,z)); lx,ly=x,y
a=np.array(out,dtype=np.float32); np.save(sys.argv[2],a); print(a.shape)
