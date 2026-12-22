import json, urllib.request, urllib.parse, time
UA={'User-Agent':'DanDuongViet/1.0 (Android navigation app test)'}
def get(u):
    t=time.time()
    try:
        r=urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=30); b=r.read(); return r.status,json.loads(b),time.time()-t,r.headers.get('Access-Control-Allow-Origin')
    except urllib.error.HTTPError as e: return e.code,e.read()[:300],time.time()-t,None
    except Exception as e: return 0,str(e),time.time()-t,None
V='https://valhalla1.openstreetmap.de/'
def enc(pts,f=1e6):
    out='';p=[0,0]
    for a in pts:
        for k in (0,1):
            v=round(a[k]*f);d=v-p[k];p[k]=v;d=~(d<<1) if d<0 else d<<1
            while d>=0x20: out+=chr((0x20|(d&0x1f))+63);d>>=5
            out+=chr(d+63)
    return out

A='&'
def loc(n,a,b,**k):
    s,j,t,_=get(V+'locate?json='+urllib.parse.quote(json.dumps({'locations':[dict(lat=a,lon=b,radius=30,**k)],'costing':'auto','verbose':True})))
    print('--',n,k,s); 
    if s!=200: print(j); return
    for e in j[0].get('edges') or []:
        i=e['edge_info'];d=e['edge']; print('  ',i.get('names'),'way',i['way_id'],'lim',i['speed_limit'],'layer',i.get('layer'),e.get('layer'),d.get('layer'),'bridge',d['bridge'],d['classification']['classification'],d['classification']['use'],'hd',e['heading'],'d',e['distance'])
print('== tang'); 
s,j,t,_=get('https://routing.openstreetmap.de/routed-car/route/v1/driving/105.8480,20.9570;105.7790,21.0420?overview=full&geometries=geojson&steps=true')
r=j['routes'][0]; co=[(y,x) for x,y in r['geometry']['coordinates']]; print(r['distance'],[ (x['name'],round(x['distance'])) for x in r['legs'][0]['steps']])
k=len(co)//2; loc('VD3 giua tuyen',*co[k]); loc('VD3 layer1',*co[k],preferred_layer=1); loc('VD3 layer2',*co[k],preferred_layer=2)
loc('VD2 Truong Chinh',21.0015,105.8300); loc('VD2 Minh Khai',20.9975,105.8600)
def trace(n,pts,extra=''):
    q=json.dumps({'encoded_polyline':enc(pts),'costing':'auto','shape_match':'map_snap','filters':{'attributes':['edge.names','edge.way_id','edge.road_class','edge.bridge','edge.use','edge.speed_limit','edge.lane_count','edge.traversability','edge.density','edge.layer','matched.edge_index','matched.type','matched.distance_from_trace_point'],'action':'include'}})
    s,r,t,c=get(V+'trace_attributes?json='+urllib.parse.quote(q)); print('--',n,s,round(t,1)); 
    if s!=200: print(r); return
    print('  matched mau',r['matched_points'][:2], 'khong khop',sum(1 for m in r['matched_points'] if m['type']=='unmatched'))
    last=None
    for m in r['matched_points']:
        e=r['edges'][m['edge_index']] if m.get('edge_index',1e9)<len(r['edges']) else None
        x=e and (e.get('names'),e['way_id'],e['road_class'],e.get('bridge'),e.get('layer'),e.get('use'),e.get('speed_limit'))
        if x!=last: print('    ',x); last=x
import random; random.seed(3)
nz=lambda p,m: (p[0]+random.gauss(0,m)/111000,p[1]+random.gauss(0,m)/104000)
trace('ca tuyen',co[:300]); 
# vet GPS nhieu 6m, cach ~25-60m
trace('vet nhieu tren cao',[nz(p,6) for p in co[k-14:k]])
print('== valhalla route osrm')
for lay in (None,1,2,0):
    o={'lat':co[k][0],'lon':co[k][1],'heading':330,'heading_tolerance':60}
    if lay is not None: o['preferred_layer']=lay
    q={'locations':[o,{'lat':21.0420,'lon':105.7790}],'costing':'auto','format':'osrm','shape_format':'geojson','alternates':2,'language':'vi-VN'}
    s,j,t,_=get(V+'route?json='+urllib.parse.quote(json.dumps(q))); print(lay,s,round(t,1), [(r['distance'],[(x['name'][:40],round(x['distance']),x['maneuver']['type'],x['maneuver'].get('modifier')) for x in r['legs'][0]['steps']][:6]) for r in j['routes']] if s==200 else j)
    if s==200 and lay is None: print(json.dumps(j['routes'][0],ensure_ascii=False)[:1800])
print('== esri origin')
rq=urllib.request.Request('https://geocode.arcgis.com/arcgis/rest/services/World/GeocodeServer/findAddressCandidates?f=json&singleLine=Ninh%20Binh',headers={**UA,'Origin':'https://appassets.androidplatform.net'}); print(urllib.request.urlopen(rq).headers.get('Access-Control-Allow-Origin'))
