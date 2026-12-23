# Kiểm tra tại chỗ (không cần mạng, không cần build): tìm địa chỉ + tải bản đồ khi chạy nhanh trên máy cũ.
# Chạy:  python3 tools/test_search_map.py   (cần app/src/main/assets/leaflet, xem build.yml)
# Máy chủ bản đồ được giả lập: Nominatim đòi khớp mọi từ, Photon trả cả kết quả không liên quan (như máy chủ thật).
import asyncio, json, math, os, sys, time, unicodedata, functools, threading, http.server
from urllib.parse import urlparse, parse_qs
from playwright.async_api import async_playwright
ROOT = os.environ.get('APP_ROOT') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app/src/main/assets')
SHOT = os.environ.get('SHOT_DIR')
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(H, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f'http://127.0.0.1:{srv.server_port}/index.html'

def fold(t):
    t = unicodedata.normalize('NFD', t.replace('đ', 'd').replace('Đ', 'D')); t = ''.join(c for c in t if not unicodedata.combining(c)).lower()
    return ' '.join(''.join(c if c.isalnum() else ' ' for c in t).split())
DB = [('Khu 4, Gia Thanh, Phù Ninh, Phú Thọ', 'Xã Phù Ninh, Phú Thọ', 21.45, 105.32),
      ('Chợ Phù Lộc', 'Phường Phù Chẩn, Từ Sơn, Tỉnh Bắc Ninh', 21.09, 105.97), ('Chợ Rồng', 'Phường Vân Giang, Thành phố Ninh Bình, Tỉnh Ninh Bình', 20.25, 105.97),
      ('Tràng An', 'Xã Trường Yên, Huyện Hoa Lư, Tỉnh Ninh Bình', 20.25, 105.91), ('Yên Mô', 'Yên Thịnh, Tỉnh Ninh Bình', 20.16, 106.0),
      ('Đường Nguyễn Trãi', 'Phường Thanh Xuân, Hà Nội', 21.0, 105.81), ('Bệnh viện Bạch Mai', 'Đường Giải Phóng, Phường Kim Liên, Hà Nội', 21.0, 105.84)]
JUNK = [('Chi cục Chất lượng, Chế biến và Phát triển thị trường tỉnh Phú Thọ', 'Phố Minh Lang', 'Việt Trì', 'Phú Thọ'), ('Chi cục Quản lý đất đai, đo đạc, bản đồ và viễn thám tỉnh Phú Thọ', 'Nguyễn Tất Thành', 'Việt Trì', 'Phú Thọ'),
        ('Nghĩa trang khu phố Phù Lộc', '', 'Đại Đồng', 'Bắc Ninh'), ('Phố Phù Lộc', '', 'Từ Sơn', 'Bắc Ninh')]
nomi_times, results, tiles = [], [], {'n': 0, 'delay': 0.05}
PNG = bytes.fromhex('89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c63f8ffff3f0005fe02fea735813c0000000049454e44ae426082')
CORS = {'Access-Control-Allow-Origin': '*'}
def check(name, ok, d=''):
    results.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + name + ' | ' + str(d)[:260])
A, LEN = (21.05, 105.60), 20000
def route_json():
    pts = [[105.60 + i * 100 / (111320 * math.cos(math.radians(21.05))), 21.05] for i in range(LEN // 100 + 1)]
    st = lambda t, p: {'name': 'Quốc lộ 2', 'distance': LEN, 'duration': 800, 'maneuver': {'type': t, 'location': p, 'bearing_after': 90}, 'intersections': []}
    return {'code': 'Ok', 'routes': [{'distance': LEN, 'duration': 800, 'geometry': {'coordinates': pts}, 'legs': [{'steps': [st('depart', pts[0]), st('arrive', pts[-1])]}]}]}
vreq = []
def val_route(j): return route_json()
ESRI = [('25 Đường Lê Duẩn, Cửa Nam, Hà Nội, 11018', 21.0273, 105.8416, 'PointAddress'), ('Phú Lộc, Phù Ninh, Phú Thọ', 21.4318, 105.2907, 'Locality'), ('Yên Nhân, Yên Từ, Ninh Bình', 20.1221, 106.0409, 'Locality')]
LOCATE = [{'edges': []}]
EDGE_OF = lambda p: {'way_id': 1, 'names': ['QL.2', 'Quốc lộ 2'], 'road_class': 'trunk', 'use': 'road', 'traversability': 'forward', 'lane_count': 2, 'density': 5, 'speed_limit': 90, 'bridge': False}
def decode(e):
    out, i, v = [], 0, [0, 0]
    while i < len(e):
        for k in (0, 1):
            sh = r = 0
            while True:
                b = ord(e[i]) - 63; i += 1; r |= (b & 31) << sh; sh += 5
                if b < 32: break
            v[k] += ~(r >> 1) if r & 1 else r >> 1
        out.append((v[0] / 1e6, v[1] / 1e6))
    return out
async def handle(route):
    u = urlparse(route.request.url); h = u.hostname; q = parse_qs(u.query)
    try:
        if h == '127.0.0.1': return await route.continue_()
        if h.endswith('nominatim.openstreetmap.org'):
            if 'reverse' in u.path: return await route.fulfill(json={'display_name': 'Xã Phú Cường, Hà Nội', 'name': 'Phú Cường'}, headers=CORS)
            nomi_times.append(time.time()); ws = fold(q['q'][0]).split()
            out = [{'lat': str(a), 'lon': str(b), 'name': n, 'display_name': f'{n}, {d}, 12345, Việt Nam'} for n, d, a, b in DB if all(w in fold(n + ' ' + d).split() for w in ws)]
            await asyncio.sleep(1.5 if q['q'][0].startswith('cham') else .1); return await route.fulfill(json=out, headers=CORS)
        if 'photon' in h:
            return await route.fulfill(json={'features': [{'geometry': {'coordinates': [105.4, 21.3]}, 'properties': {'name': n, 'street': s, 'city': c, 'state': p, 'countrycode': 'VN'}} for n, s, c, p in JUNK]}, headers=CORS)
        if 'routing' in h: return await route.fulfill(json=route_json(), headers=CORS)
        if 'valhalla' in h:
            j = json.loads(q['json'][0]) if 'json' in q else {}
            if '/route' in u.path: vreq.append(j); return await route.fulfill(json=val_route(j), headers=CORS)
            if 'locate' in u.path: return await route.fulfill(json=LOCATE, headers=CORS)
            n = 0; e = j['encoded_polyline']; pts = decode(e); mm = []; ed = {}
            for p in pts:
                a = EDGE_OF(p); k = json.dumps(a); ed.setdefault(k, len(ed)); mm.append({'lat': p[0], 'lon': p[1], 'edge_index': ed[k], 'distance_from_trace_point': 2})
            return await route.fulfill(json={'edges': [json.loads(k) for k in ed], 'matched_points': mm}, headers=CORS)
        if 'geocode.arcgis' in h:
            ws = fold(q['singleLine'][0]).split(); out = [{'address': a, 'location': {'y': y, 'x': x}, 'score': 98, 'attributes': {'Addr_type': t}} for a, y, x, t in ESRI if all(w in fold(a).split() for w in ws)]
            return await route.fulfill(json={'candidates': out}, headers=CORS)
        if 'githubusercontent' in h: return await route.fulfill(status=404, body='x', headers=CORS)
        if 'overpass' in h: await asyncio.sleep(.2); return await route.fulfill(json={'elements': []}, headers=CORS)
        tiles['n'] += 1; await asyncio.sleep(tiles['delay']); return await route.fulfill(body=PNG, content_type='image/png', headers={**CORS, 'Cache-Control': 'max-age=9999'})
    except Exception: pass
async def search(pg, q, ms=9000):
    await pg.evaluate("q => { S.activeInput='to'; const i=document.getElementById('inTo'); i.value=q; onSearchInput({target:i, delay:0}); }", q)
    t = time.time()
    while time.time() - t < ms / 1000:
        await pg.wait_for_timeout(150)
        r = await pg.evaluate("[...document.querySelectorAll('#sugg div')].map(d => d.innerText)")
        if r and 'Đang tìm' not in r[0]: return r
    return r
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=os.environ.get('CHROME') or None)
        ctx = await b.new_context(viewport={'width': 1024, 'height': 520}, user_agent='Mozilla/5.0 (Linux; Android 6.0) AppleWebKit/537.36 Chrome/57.0.2987.132 Safari/537.36')
        await ctx.route('**/*', handle); pg = await ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(URL); await pg.evaluate("isNight = () => false; applyNight(); window.say = () => {}; S.sim = 1; onPos({coords:{latitude:21.2, longitude:105.8, accuracy:5, speed:0}})"); await pg.wait_for_timeout(500)
        go = lambda q: search(pg, q)
        await pg.evaluate("window.__c = document.getElementById('sugg')")
        r = await go('chợ Phú Lộc Phú Ninh Việt Trì Phú Thọ')
        check('Câu trong ảnh: không còn Chi cục / Bắc Ninh', not any('Chi cục' in x or 'Bắc Ninh' in x for x in r), r)
        check('Câu trong ảnh: ra xã Phú Lộc (Phù Ninh, Phú Thọ), báo rõ là gần đúng', 'chưa có đúng' in r[0] and 'Phù Ninh' in r[1], r)
        if SHOT: await pg.screenshot(path=SHOT + '/tim_kiem.png')
        gaps = [y - x for x, y in zip(nomi_times, nomi_times[1:])]; check('Không hỏi máy chủ quá 1 lần/giây', all(g > .95 for g in gaps), [round(g, 2) for g in gaps])
        r = await go('Yên Nhân Yên Mô Ninh Bình'); check('Đủ xã huyện tỉnh', 'Xã Yên Nhân' in r[0] and 'Yên Mô' in r[0] and 'Yên Từ' in r[0], r)
        r = await go('xóm Chùa Yên Nhân Yên Mô Ninh Bình'); check('Xóm + xã: ra đúng xã, nói rõ chưa có xóm', 'chưa có xóm' in r[0] and 'Xã Yên Nhân' in r[1], r)
        r = await go('xã Khánh Thượng Yên Mô Ninh Bình'); check('Xã cũ khác', 'Xã Khánh Thượng' in r[0], r)
        r = await go('yen nhan yen mo'); check('Gõ không dấu', 'Yên Nhân' in r[0], r)
        r = await go('chợ Rồng Ninh Bình'); check('Chợ + tỉnh', 'Chợ Rồng' in r[0] and 'Ninh Bình' in r[0], r)
        r = await go('Yên Nhân Yên Mô Hà Nam'); check('Tỉnh cũ/mới đã sáp nhập vẫn ra', any('Yên Mô' in x for x in r), r)
        r = await go('bệnh viện Bạch Mai'); check('Bệnh viện', 'Bệnh viện Bạch Mai' in r[0], r)
        r = await go('12 Nguyễn Trãi Hà Nội'); check('Không có số nhà: nói rõ, đưa đúng đường', 'Chưa có đúng số 12' in r[0] and 'Đường Nguyễn Trãi' in r[1], r)
        r = await go('25 Lê Duẩn Hà Nội'); check('Có đúng số nhà (nguồn Esri)', r[0].startswith('📍 25 Đường Lê Duẩn'), r)
        r = await go('Phú Lộc'); check('Tên trùng: nơi gần xe hơn đứng trước', 'Phú Thọ' in r[0], r)
        r = await go('chợ Abcxyz Phú Thọ'); check('Không có thì nói không có, không đưa bừa', len(r) == 1 and 'chưa có' in r[0], r)
        await pg.evaluate("i => { S.activeInput='to'; const e=document.getElementById('inTo'); e.value='cham Tràng'; onSearchInput({target:e, delay:0}); }", 0); await pg.wait_for_timeout(200)
        r = await go('Tràng An Ninh Bình'); await pg.wait_for_timeout(3500); r2 = await pg.evaluate("[...document.querySelectorAll('#sugg div')].map(d => d.innerText)")
        check('Kết quả cũ về muộn không đè kết quả mới', r2 == r and 'Tràng An' in r[0], r2)
        # bảng chọn không bị khung tìm kiếm che
        await pg.evaluate("document.getElementById('sugg').innerHTML=''; map.fire('click', {latlng: map.containerPointToLatLng([300, 330])})"); await pg.wait_for_timeout(1200)
        o = await pg.evaluate("(() => { const a=document.querySelector('.leaflet-popup').getBoundingClientRect(), t=document.getElementById('top').getBoundingClientRect(); return [a.left, a.top, t.right, t.bottom]; })()")
        check('Bảng "Đi đến đây" không bị khung tìm kiếm che', (o[0] >= o[2] or o[1] >= o[3]) and o[1] >= 0, o)
        if SHOT: await pg.screenshot(path=SHOT + '/bang_chon.png')
        await pg.evaluate("map.closePopup()")
        # chạy 90 km/h, mỗi ô ảnh mất 1,5 giây (mạng yếu)
        tiles['delay'] = 1.5; tiles['n'] = 0
        await pg.evaluate("S.sim=1; onPos({coords:{latitude:21.05, longitude:105.60, accuracy:5, speed:0}}); setDest({lat:21.05, lng:105.79, name:'Đích'})")
        await pg.wait_for_selector('#sheet:not([hidden])'); await pg.wait_for_timeout(3000)
        await pg.evaluate("S.nav=false; beginNav(false)")
        cov, sharp, step = [], [], 25 / (111320 * math.cos(math.radians(21.05)))
        for i in range(45):
            await pg.evaluate(f"onPos({{coords:{{latitude:21.05, longitude:{105.60 + i * step}, accuracy:5, speed:25, heading:90}}}})"); await pg.wait_for_timeout(1000)
            c = await pg.evaluate("""(() => { let any=0, sh=0, n=0; const T=[...document.querySelectorAll('.leaflet-tile-pane img')].filter(t => t.complete && t.naturalWidth && +getComputedStyle(t).opacity > .5).map(t => [t.getBoundingClientRect(), t.src]);
              for (let x=20;x<innerWidth;x+=60) for (let y=20;y<innerHeight;y+=60) { n++; const h=T.filter(([r]) => x>=r.left&&x<r.right&&y>=r.top&&y<r.bottom); if (h.length) any++; if (h.some(([r,u]) => !/\\/13\\//.test(u))) sh++; } return [any/n, sh/n]; })()""")
            cov.append(c[0]); sharp.append(c[1])
        print('   phủ kín theo giây (%):', [round(c * 100) for c in cov]); print('   ảnh nét theo giây (%):', [round(c * 100) for c in sharp])
        check('Chạy 90 km/h: luôn có hình bản đồ, không ô trống', min(cov[1:]) > .99, min(cov[1:]))
        check('Chạy 90 km/h: ảnh nét phủ từ giây 10 trở đi (TB)', sum(sharp[10:]) / 35 > .95, sum(sharp[10:]) / 35)
        check('Không tải thừa quá nhiều ảnh', tiles['n'] < 400, tiles['n'])
        if SHOT: await pg.screenshot(path=SHOT + '/chay.png')
        await pg.evaluate("document.getElementById('btnLayer').click()"); await pg.wait_for_timeout(4000)
        check('Chuyển vệ tinh trong lúc chạy', await pg.evaluate("map.hasLayer(underSat) && !map.hasLayer(underStreet) && !map.hasLayer(baseStreet)"))
        await pg.evaluate("document.getElementById('btnLayer').click(); stopNav(); document.getElementById('clr').click()"); tiles['delay'] = .05
        # lái tự do: bản đồ phải chạy theo xe
        await pg.evaluate("S.follow = true; document.activeElement && document.activeElement.blur(); document.getElementById('sugg').innerHTML=''; S.sim = 1")
        off = []
        for i in range(12):
            await pg.evaluate(f"onPos({{coords:{{latitude:21.3, longitude:{105.60 + i * step * 3}, accuracy:5, speed:25, heading:90}}}})"); await pg.wait_for_timeout(500)
            off.append(await pg.evaluate("(() => { const p = map.latLngToContainerPoint(S.me); return p.x > 415 && p.x < innerWidth && p.y > 0 && p.y < innerHeight; })()"))
        check('Lái tự do: xe luôn nằm trong vùng nhìn thấy', all(off[1:]), off)
        if SHOT: await pg.screenshot(path=SHOT + '/lai_tu_do.png')
        # đường đôi có quay đầu: GPS lệch sang chiều kia không được nhảy tuyến
        r = await pg.evaluate('''(() => { const c = [], m = 1/111320; for (let i=0;i<=40;i++) c.push([21.3, 105.6 + i*50*m]); for (let i=40;i>=0;i--) c.push([21.3 + 18*m, 105.6 + i*50*m]);
          const cum=[0]; for (let i=1;i<c.length;i++) cum.push(cum[i-1]+hav(c[i-1],c[i])); const r={coords:c,cum}; S.hintIdx=0; const out=[];
          for (let k=0;k<=38;k++) { const p = project([21.3 + 11*m, 105.6 + k*50*m], r); S.hintIdx = p.i; out.push(Math.round(p.along)); } return out; })()''')
        check('Đường đôi: không nhảy sang chiều bên kia', all(y - x < 120 for x, y in zip(r, r[1:])) and r[-1] < 1950, r[-6:])
        n = await pg.evaluate("(() => { let n = 0; const A = window.AudioContext; window.AudioContext = function () { n++; return new A(); }; S.audio = null; for (let i = 0; i < 12; i++) beep(); window.AudioContext = A; return n; })()")
        check('Tiếng tít dùng chung một bộ phát', n == 1, n)
        # kéo tay khi bản đồ đang xoay 90 độ
        await pg.evaluate("S.heading = 90; S.nav = true; showCar(false); applyRot(true, 40)"); await pg.wait_for_timeout(1200)
        q0 = await pg.evaluate("(() => { const m = meMarker.getElement().getBoundingClientRect(); return [m.left, m.top]; })()")
        await pg.mouse.move(700, 200); await pg.mouse.down(); await pg.mouse.move(760, 200, steps=6); await pg.wait_for_timeout(300)
        q1 = await pg.evaluate("(() => { const m = meMarker.getElement().getBoundingClientRect(); return [m.left, m.top]; })()"); await pg.mouse.up()
        check('Kéo tay khi bản đồ xoay: đi đúng hướng ngón tay', q1[0] - q0[0] > 40 and abs(q1[1] - q0[1]) < 6, [round(q1[0] - q0[0]), round(q1[1] - q0[1])])
        await pg.evaluate("S.nav = false; applyRot(false); setFollow(false)")
        check('Không có lỗi JavaScript', not errs, errs); await b.close()
    print('TONG KET:', sum(results), '/', len(results)); sys.exit(0 if all(results) else 1)
asyncio.run(main())
