# Lấy biển báo toàn quốc từ dữ liệu OpenStreetMap mới nhất (Geofabrik) -> app/src/main/assets/signs_vn.json
# Dùng: python3 tools/signs.py vietnam-latest.osm.pbf [tệp ra]
# Mỗi biển: [vĩ độ*1e5, kinh độ*1e5, loại, hướng xe tới (độ, -1 = mọi hướng), ghi chú]
import collections, json, math, re, sys
import osmium
SRC = sys.argv[1]; OUT = sys.argv[2] if len(sys.argv) > 2 else 'app/src/main/assets/signs_vn.json'
RES = {'no_left_turn': 'L', 'no_right_turn': 'R', 'no_u_turn': 'U', 'no_straight_on': 'S', 'only_straight_on': 'oS', 'only_left_turn': 'oL', 'only_right_turn': 'oR', 'no_entry': 'E'}
def num(v): # "4.5", "4.5 m", "10 t" -> 4.5
    m = re.match(r'^\s*(\d+(?:[.,]\d+)?)\s*(m|t)?\s*$', v or ''); return m.group(1).replace(',', '.') if m else ''
def brg(a, b): return round(math.degrees(math.atan2((b[1] - a[1]) * math.cos(math.radians(a[0])), b[0] - a[0]))) % 360
rels, wayN, needN, sw = [], {}, set(), []
class Rel(osmium.SimpleHandler):
    def relation(self, r):
        t = r.tags
        if not (t.get('type') or '').startswith('restriction'): return
        v, note = t.get('restriction') or t.get('restriction:motorcar'), ''
        if not v and t.get('restriction:conditional'):
            m = re.match(r'^\s*(\w+)\s*@\s*\(?(.*?)\)?\s*$', t['restriction:conditional'])
            if m: v, note = m.group(1), m.group(2)
        if v not in RES or re.search(r'motorcar|motor_vehicle', t.get('except') or ''): return
        fr = [m.ref for m in r.members if m.role == 'from' and m.type == 'w']; vn = [m.ref for m in r.members if m.role == 'via' and m.type == 'n']; vw = [m.ref for m in r.members if m.role == 'via' and m.type == 'w']
        if fr and (vn or vw): rels.append((RES[v], fr, vn, vw, note[:40])); wayN.update({w: None for w in fr + vw})
class Way(osmium.SimpleHandler):
    def way(self, w):
        t = w.tags; ns = [n.ref for n in w.nodes]
        if w.id in wayN: wayN[w.id] = ns; needN.update(ns)
        if 'highway' not in t or len(ns) < 2 or t['highway'] in ('footway', 'path', 'steps', 'cycleway', 'pedestrian', 'construction', 'proposed', 'track', 'service'): return
        k = [('H', num(t.get('maxheight'))), ('W', num(t.get('maxweight')))] + ([('O', '1')] if t.get('overtaking') == 'no' else [])
        for c, v in k:
            if v: sw.append((c, v if c != 'O' else '', ns, t.get('oneway') in ('yes', '1'))); needN.update((ns[0], ns[1], ns[-2], ns[-1]))
pts, xy = [], {}
CODE = [(r'P\.?\s*123\s*[aA]', 'L'), (r'P\.?\s*123\s*[bB]', 'R'), (r'P\.?\s*124', 'U'), (r'P\.?\s*102', 'E'), (r'P\.?\s*125', 'O'), (r'P\.?\s*131', 'K'), (r'P\.?\s*130', 'K')]
class Node(osmium.SimpleHandler):
    def node(self, n):
        t = n.tags
        if n.id in needN: xy[n.id] = (n.location.lat, n.location.lon)
        if not len(t): return
        k = v = ''
        if t.get('railway') == 'level_crossing': k = 'X'
        elif t.get('barrier') == 'toll_booth' or t.get('highway') == 'toll_booth': k = 'T'
        elif t.get('highway') == 'stop': k = 'P'
        elif t.get('traffic_calming') and t['traffic_calming'] not in ('no', 'island', 'choker'): k = 'B'
        elif num(t.get('maxheight')): k, v = 'H', num(t['maxheight'])
        else:
            for c, q in CODE:
                if re.search(c, t.get('traffic_sign') or ''): k = q; break
        if k:
            d = t.get('direction') or t.get('traffic_sign:direction') or ''
            pts.append((n.location.lat, n.location.lon, k, (int(d) + 180) % 360 if d.isdigit() else -1, v)) # mặt biển quay về phía xe
Rel().apply_file(SRC); Way().apply_file(SRC); Node().apply_file(SRC)
bad = 0
for k, fr, vn, vw, note in rels:
    for w in fr:
        ns = wayN.get(w)
        if not ns: bad += 1; continue
        via = set(vn) or set(wayN.get(vw[0]) or [])
        for end, order in ((0, ns[::-1]), (-1, ns)): # xe chạy dọc đường "from" tới nút
            if ns[end] in via and ns[end] in xy:
                b = xy[ns[end]]; a = None; d = 0; q = order[::-1]
                for m in q[1:]: # lấy hướng trên ~25 m trước nút
                    if m not in xy: break
                    a = xy[m]; d = math.hypot((a[0] - b[0]) * 111320, (a[1] - b[1]) * 104000)
                    if d > 25: break
                if a and d > 1: pts.append((b[0], b[1], k, brg(a, b), note))
                break
        else: bad += 1
for c, v, ns, one in sw:
    if ns[0] in xy and ns[1] in xy: pts.append((*xy[ns[0]], c, brg(xy[ns[0]], xy[ns[1]]), v))
    if not one and ns[-1] in xy and ns[-2] in xy: pts.append((*xy[ns[-1]], c, brg(xy[ns[-1]], xy[ns[-2]]), v))
seen, out = set(), []
for a, o, k, b, v in pts:
    q = (round(a, 4), round(o, 4), k, b // 45 if b >= 0 else -1, v)
    if q in seen: continue
    seen.add(q); out.append([round(a * 1e5), round(o * 1e5), k, b] + ([v] if v else []))
out.sort()
ts = osmium.io.Reader(SRC).header().get('osmosis_replication_timestamp') or ''
json.dump({'date': ts[:10], 's': out}, open(OUT, 'w'), ensure_ascii=False, separators=(',', ':'))
print('BIEN BAO', len(out), collections.Counter(x[2] for x in out).most_common(), 'ngay', ts, 'cam re khong khop', bad)
