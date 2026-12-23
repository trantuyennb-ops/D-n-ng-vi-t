# Giả lập LÁI XE THẬT: GPS nhiễu, đường phố, đi sai đường, trên cao/dưới thấp, chạm tay phóng và kéo bản đồ.
# So sánh bản khác: APP_ROOT=<thư mục assets> python3 tools/test_drive.py
import asyncio, math, os, random, sys, re, json
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test_search_map.py')).read().replace('asyncio.run(main())', '')
exec(compile(src.split('async def search(')[0], 'mock', 'exec'))
M = 1 / 111320.0; LAT0, LON0 = 21.02, 105.80; CL = math.cos(math.radians(LAT0))
P = lambda x, y: (LAT0 + y * M, LON0 + x * M / CL)  # mét -> tọa độ
# tuyến phố: đông 900 m (có đổi tên đường giữa chừng), rẽ trái (bắc) 700 m, rẽ phải (đông) 600 m
def line(a, b, step=40):
    n = max(1, int(math.dist(a, b) / step)); return [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n)]
XY = line((0, 0), (900, 0)) + line((900, 0), (900, 700)) + line((900, 700), (1500, 700)) + [(1500, 700)]
def mk(xy, steps, dur):
    st = [{'name': n, 'distance': d, 'duration': d / 11, 'maneuver': {'type': t, 'modifier': m, 'location': list(P(*p))[::-1], 'bearing_after': 0}, 'intersections': []} for t, m, n, p, d in steps]
    return {'code': 'Ok', 'routes': [{'distance': sum(x['distance'] for x in st), 'duration': dur, 'geometry': {'coordinates': [list(P(*p))[::-1] for p in xy]}, 'legs': [{'steps': st}]}]}
MAIN = mk(XY, [('depart', 'straight', 'Phố A', (0, 0), 400), ('new name', 'straight', 'Phố B', (400, 0), 200), ('continue', 'straight', 'Phố C', (600, 0), 300), ('turn', 'left', 'Phố D', (900, 0), 700), ('turn', 'right', 'Phố E', (900, 700), 600), ('arrive', 'right', 'Phố E', (1500, 700), 0)], 200)
req = []
def route_json(): return MAIN
ALT = []  # tuyến phụ trả kèm
def val_route(j): return {'code': 'Ok', 'routes': MAIN['routes'] + (ALT if j.get('alternates') else [])}
async def cnt(pg): return await pg.evaluate('__rt.length')
_h = handle
async def handle(route):
    if 'routing' in route.request.url: req.append(route.request.url)
    return await _h(route)
random.seed(11)
def noise(st, sd): # nhiễu GPS có tương quan, giống thật
    st[0] = st[0] * .8 + random.gauss(0, sd) * .6; st[1] = st[1] * .8 + random.gauss(0, sd) * .6; return st
async def fix(pg, xy, spd, hd, acc=8): await pg.evaluate("([a,b,s,h,c]) => onPos({coords:{latitude:a, longitude:b, accuracy:c, speed:s, heading:h}})", [*P(*xy), spd, hd % 360, acc])
VIEW = """(() => { const el = map.getContainer(), t = new DOMMatrix(getComputedStyle(el).transform), c = document.getElementById('car'), mk = meMarker.getElement().getBoundingClientRect();
  const r = (c && !c.hidden) ? c.getBoundingClientRect() : mk; return {rot: Math.atan2(t.b, t.a) * 180 / Math.PI, x: r.left + r.width / 2, y: r.top + r.height / 2, dist: document.getElementById('bDist').textContent, text: document.getElementById('bText').textContent}; })()"""
def path(xy, s):
    for a, b in zip(xy, xy[1:]):
        d = math.dist(a, b)
        if s <= d: return (a[0] + (b[0] - a[0]) * s / d, a[1] + (b[1] - a[1]) * s / d), math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))
        s -= d
    return xy[-1], 90
def meters(t): v = float(re.sub('[^0-9,]', '', t).replace(',', '.') or 0); return v * 1000 if 'km' in t else v
def flips(v, eps): # số lần đổi chiều qua lại
    d = [(b - a + 540) % 360 - 180 if eps < 9 else b - a for a, b in zip(v, v[1:])]; d = [x for x in d if abs(x) > eps]; return sum(1 for a, b in zip(d, d[1:]) if a * b < 0)
async def new(b, **k):
    ctx = await b.new_context(viewport={'width': 1024, 'height': 520}, has_touch=True, user_agent='Mozilla/5.0 (Linux; Android 6.0) AppleWebKit/537.36 Chrome/57.0.2987.132 Safari/537.36', **k)
    await ctx.route('**/*', handle); pg = await ctx.new_page(); pg.errs = []; pg.on('pageerror', lambda e: pg.errs.append(str(e)))
    await pg.goto(URL); await pg.evaluate("isNight = () => false; applyNight(); window.__s = []; window.__rt = []; { const o = route; route = (...a) => { if (S.nav) __rt.push([a[1] || S.me, S.heading]); return o(...a); }; } window.say = t => { if (t) __s.push(t); };"); return pg
async def start(pg):
    await fix(pg, (0, 0), 0, 90); await pg.evaluate("setDest({lat:%f, lng:%f, name:'Đích'})" % P(1500, 700)); await pg.wait_for_selector('#sheet:not([hidden])'); await pg.wait_for_timeout(700); await pg.evaluate("beginNav(false)")
async def main():
    global MAIN
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=os.environ.get('CHROME') or None)
        # ---- 1. Chạy phố 40 km/h, GPS lệch ~7 m, hướng nhiễu ~7 độ
        pg = await new(b); await start(pg); n0 = (await cnt(pg)); s, st, V, truth = 0, [0, 0], [], []
        while s < 1380:
            spd = 11 if s % 500 < 420 else 4
            s += spd; xy, hd = path(XY, s); e = noise(st, 7)
            await fix(pg, (xy[0] + e[0], xy[1] + e[1]), max(0, spd + random.gauss(0, .5)), hd + random.gauss(0, 7), 12)
            for q in range(4):
                await pg.wait_for_timeout(240); V.append({**await pg.evaluate(VIEW), 's': s})
            if s < 890: truth.append(abs(meters(V[-1]['dist']) - (900 - s)))
        W = [v for v in V if 60 < v['s'] < 860]
        amp = max(v['rot'] for v in W) - min(v['rot'] for v in W); jx = max(v['x'] for v in W) - min(v['x'] for v in W); jy = max(v['y'] for v in W) - min(v['y'] for v in W)
        check('Đường thẳng, GPS nhiễu: bản đồ không lắc xoay', amp < 3 and flips([v['rot'] for v in W], .5) <= 2, f'xoay qua lại {amp:.1f} độ, đổi chiều {flips([v["rot"] for v in W], .5)} lần')
        check('Biểu tượng xe đứng yên trên màn hình', jx < 3 and jy < 3, f'xê dịch ngang {jx:.0f} px, dọc {jy:.0f} px')
        d = [meters(v['dist']) for v in W]; up = sum(1 for x, y in zip(d, d[1:]) if y > x + 1)
        check('Số mét tới chỗ rẽ chỉ giảm, không nhảy ngược', up == 0, f'{up} lần tăng ngược')
        check('Số mét đúng thực tế', max(truth[3:]) <= 45 and sum(truth[3:]) / len(truth[3:]) < 20, f'lệch trung bình {sum(truth[3:]) / len(truth[3:]):.0f} m, lớn nhất {max(truth[3:]):.0f} m')
        check('Chỉ dẫn không đổi lung tung (bỏ qua đổi tên đường)', len({v['text'] for v in W}) == 1, {v['text'] for v in W})
        check('Chạy đúng đường thì không tìm lại đường lần nào', (await cnt(pg)) == n0, (await cnt(pg)) - n0)
        said = await pg.evaluate('__s'); check('Giọng đọc: rẽ trái rồi rẽ phải, không đọc Phố B, C', any('rẽ trái vào Phố D' in x for x in said) and any('rẽ phải vào Phố E' in x for x in said) and not any('Phố B' in x or 'Phố C' in x for x in said), said)
        if SHOT: await pg.screenshot(path=SHOT + '/lai_pho.png')
        check('Tốc độ: hiện đúng số bản đồ, viền liền', await pg.evaluate("document.getElementById('limV').textContent === '90' && !document.getElementById('lim').classList.contains('est')"))
        check('Không lỗi JavaScript (lái phố)', not pg.errs, pg.errs); 
        # ---- 2. Đứng đèn đỏ 15 giây, GPS trôi
        pg = await new(b); await start(pg); 
        for i in range(8): await fix(pg, (i * 11, 0), 11, 90); await pg.wait_for_timeout(250)
        D = []; 
        for i in range(15):
            e = noise(st, 9); await fix(pg, (88 + e[0], e[1]), abs(random.gauss(0, .2)), random.uniform(0, 360), 15); await pg.wait_for_timeout(250); D.append(await pg.evaluate(VIEW))
        check('Đứng đèn đỏ: số mét và hướng giữ nguyên', len({v['dist'] for v in D[3:]}) <= 1 and max(v['rot'] for v in D[6:]) - min(v['rot'] for v in D[6:]) < 1, {v['dist'] for v in D[3:]})
        # ---- 3. Một điểm GPS nhảy 400 m
        n0 = (await cnt(pg)); await fix(pg, (300, 300), 0.1, 10, 20); await pg.wait_for_timeout(200); await fix(pg, (90, 2), 5, 90); await pg.wait_for_timeout(300)
        check('GPS nhảy bậy 1 lần: bỏ qua', abs((await pg.evaluate('S.nf.along')) - 90) < 40 and (await cnt(pg)) == n0, await pg.evaluate('S.nf.along'))
        # ---- 4. Phóng, kéo khi đang chạy
        async def run(k0, k1):
            for i in range(k0, k1): await fix(pg, (90 + i * 11, 0), 11, 90); await pg.wait_for_timeout(1000)
        await run(0, 3); z0 = await pg.evaluate('map.getZoom()')
        if await pg.evaluate("!!document.getElementById('zIn')"):
            await pg.click('#zIn'); await run(3, 7); z1 = await pg.evaluate('map.getZoom()'); await pg.click('#zOut'); await pg.click('#zOut'); await pg.click('#zOut'); await run(7, 10); z2 = await pg.evaluate('map.getZoom()')
            check('Nút + / −: giữ đúng mức phóng khi đang chạy', z1 == z0 + 1 and z2 == z0 - 2, [z0, z1, z2])
        cdp = await pg.context.new_cdp_session(pg)
        async def touch(t, pts): await cdp.send('Input.dispatchTouchEvent', {'type': t, 'touchPoints': [{'x': x, 'y': y, 'id': i} for i, (x, y) in enumerate(pts)]})
        z0 = await pg.evaluate('map.getZoom()'); await touch('touchStart', [(600, 260)]); await touch('touchStart', [(600, 260), (640, 260)])
        for g in range(1, 13):
            await touch('touchMove', [(600 - g * 5, 260), (640 + g * 5, 260)]); await pg.wait_for_timeout(40)
            if g == 6: await fix(pg, (90 + 111, 0), 11, 90)
        await touch('touchEnd', []); await pg.wait_for_timeout(800); await run(10, 13); z1 = await pg.evaluate('map.getZoom()')
        check('Chụm hai ngón để phóng to: giữ mức mới, vẫn bám xe', z1 >= z0 + 1 and await pg.evaluate('S.follow'), [z0, z1])
        await pg.evaluate('S.headUp = true')
        c0 = await pg.evaluate("[map.getCenter().lat, map.getCenter().lng]"); await touch('touchStart', [(700, 300)])
        m0 = await pg.evaluate("(() => { const r = map.getContainer().getBoundingClientRect(); return 0; })()")
        for g in range(1, 13): await touch('touchMove', [(700, 300 + g * 15)]); await pg.wait_for_timeout(30)
        await touch('touchEnd', []); await pg.wait_for_timeout(600); a1 = await pg.evaluate("[map.getCenter().lat, map.getCenter().lng]"); await run(13, 17); a2 = await pg.evaluate("[map.getCenter().lat, map.getCenter().lng]")
        check('Kéo bản đồ xem phía trước: bản đồ ở yên chỗ kéo', abs(a1[1] - c0[1]) > 1e-4 and abs(a2[0] - a1[0]) + abs(a2[1] - a1[1]) < 2e-5 and a1[1] > c0[1], [round((a1[1] - c0[1]) / M * CL), 'm về phía trước'])
        if SHOT: await pg.screenshot(path=SHOT + '/keo_xem.png')
        await pg.evaluate('backToCar()'); await run(17, 19); await fix(pg, (90 + 19 * 11, 0), 11, 90); await pg.wait_for_timeout(500)
        PANE = "(() => { const m = new DOMMatrix(getComputedStyle(map._mapPane).transform); return [m.e, m.f]; })()"; p0 = await pg.evaluate(PANE); await touch('touchStart', [(700, 300)]); p1 = await pg.evaluate(PANE); await pg.wait_for_timeout(300); p2 = await pg.evaluate(PANE); await touch('touchEnd', [])
        check('Chạm tay lúc bản đồ đang trượt: dừng ngay tại chỗ, không giật', math.dist(p0, p1) < 12 and math.dist(p1, p2) < 1, [p0, p1, p2]); await pg.evaluate('setFollow(false, true)')
        if await pg.evaluate("!!document.getElementById('btnBack')"):
            await pg.click('#btnBack'); await run(20, 23); v = await pg.evaluate(VIEW); check('Bấm "Về vị trí xe": bám lại xe', await pg.evaluate("S.follow && document.getElementById('btnBack').hidden && !document.getElementById('car').hidden"), v)
        check('Không lỗi JavaScript (chạm)', not pg.errs, pg.errs)
        # ---- 5. Đi sai đường thật: chỉ tìm lại 1 lần, có gửi hướng xe
        pg = await new(b); await start(pg); old = MAIN
        for i in range(10): await fix(pg, (i * 11, 0), 11, 90); await pg.wait_for_timeout(250)
        NEW = mk(line((100, 0), (100, -900)) + [(100, -900)], [('depart', 'straight', 'Phố X', (100, 0), 900), ('arrive', 'left', 'Phố X', (100, -900), 0)], 100); MAIN = NEW; n0 = (await cnt(pg))
        for i in range(25): await fix(pg, (100, -i * 11), 11, 180); await pg.wait_for_timeout(1000)
        q = (await cnt(pg)) - n0; hh = [x['locations'][0].get('heading') for x in vreq]; check('Đi sai đường: tìm lại đúng 1 lần, báo hướng xe cho máy chủ', q == 1 and any(h is not None and abs(h - 180) < 15 for h in hh), [q, hh]); said = await pg.evaluate('__s'); check('Đi sai đường: báo bằng giọng nói', any('đi sai tuyến' in x for x in said) and any('Đã có đường mới' in x for x in said), said); MAIN = old
        # ---- 6. Đường trên cao tách khỏi đường dưới 14 m
        global EDGE_OF, LOCATE; st = [0, 0]
        up = {'way_id': 77, 'names': ['Đường trên cao'], 'road_class': 'motorway', 'use': 'road', 'traversability': 'forward', 'lane_count': 2, 'density': 12, 'speed_limit': 80, 'bridge': True}
        lo = {'way_id': 5, 'names': ['Phố dưới'], 'road_class': 'primary', 'use': 'road', 'traversability': 'forward', 'lane_count': 3, 'density': 12, 'speed_limit': 60, 'bridge': False}
        G['EDGE_OF'] = lambda p: up if (p[0] - LAT0) / M > 7 else lo
        pg = await new(b); await start(pg); n0 = (await cnt(pg))
        for i in range(20): e = noise(st, 3); await fix(pg, (i * 14, e[1]), 14, 90); await pg.wait_for_timeout(700)
        a = (await cnt(pg)) - n0; l0 = await pg.evaluate("document.getElementById('limV').textContent")
        for i in range(20, 52): e = noise(st, 3); await fix(pg, (i * 14, 15 + e[1]), 14, 90); await pg.wait_for_timeout(700)
        said = await pg.evaluate('__s'); check('Đi đường dưới: giữ đường dưới (60)', a == 0 and l0 == '60', [a, l0])
        check('Lên đường trên cao: app tự nhận ra', any('đường trên cao' in x for x in said) and (await cnt(pg)) - n0 == 1, said[-3:])
        E = lambda e, y: {'correlated_lat': P(400, y)[0], 'correlated_lon': P(400, y)[1], 'heading': 90, 'edge_info': {'way_id': e['way_id'], 'names': e['names'], 'speed_limit': e['speed_limit']}, 'edge': {'bridge': e['bridge'], 'lane_count': 2, 'classification': {'classification': e['road_class'], 'use': 'road'}}}
        G['LOCATE'] = [{'edges': [E(up, 15), E(lo, 0)]}]; n0 = (await cnt(pg))
        await pg.click('#btnLevel'); await pg.wait_for_selector('#pick:not([hidden])'); t = await pg.evaluate("[...document.querySelectorAll('#pickBox button')].map(x => x.textContent)")
        if SHOT: await pg.screenshot(path=SHOT + '/chon_tang.png')
        await pg.click('#pickBox button:nth-of-type(2)'); await pg.wait_for_timeout(500)
        check('Nút chọn trên cao / bên dưới', 'Trên cao' in t[0] and 'Bên dưới' in t[1] and (await cnt(pg)) == n0 + 1 and abs((await pg.evaluate('__rt[__rt.length-1][0][0]')) - P(400, 0)[0]) < 2e-6, t)
        # ---- 7. Người lái tự nhập biển báo
        await pg.click('#lim'); await pg.click('#pickBox button:nth-of-type(2)'); await fix(pg, (52 * 14, 15), 14, 90); await pg.wait_for_timeout(300)
        check('Tự nhập biển 50: app dùng số đó', await pg.evaluate("document.getElementById('limV').textContent") == '50')
        check('Không lỗi JavaScript (tầng, biển)', not pg.errs, pg.errs)
        # ---- 8. Tình huống khó
        G['EDGE_OF'] = lambda p: lo; G['LOCATE'] = [{'edges': []}]
        # 8a. Máy không báo tốc độ và hướng; xen vị trí wifi lệch 150 m; rồi vào hầm mất GPS 20 giây
        pg = await new(b); await start(pg); n0 = (await cnt(pg)); R = []; s = 0
        async def raw(x, y, acc): await pg.evaluate("([a,b,c]) => onPos({coords:{latitude:a, longitude:b, accuracy:c, speed:null, heading:null}})", [*P(x, y), acc])
        for i in range(22):
            s += 11; e = noise(st, 4); await raw(s + e[0], e[1], 8)
            if i % 3 == 2: await pg.wait_for_timeout(300); await raw(s + 100, 110, 150); await pg.wait_for_timeout(700)
            else: await pg.wait_for_timeout(1000)
            R.append((await pg.evaluate(VIEW))['rot'])
        al = await pg.evaluate('S.nf.along'); check('Máy không báo tốc độ/hướng + xen vị trí wifi: vẫn bám đúng', abs(al - s) < 35 and max(R[6:]) - min(R[6:]) < 3 and (await cnt(pg)) == n0, [round(al), s])
        await pg.wait_for_timeout(20000); s += 220
        for i in range(5): s += 11; await fix(pg, (s, 0), 11, 90); await pg.wait_for_timeout(1000)
        al = await pg.evaluate('S.nf.along'); check('Ra khỏi hầm (mất GPS 20 giây): vào lại đúng chỗ ngay', abs(al - s) < 30 and (await cnt(pg)) == n0, [round(al), s])
        # 8b. GPS 5 lần/giây, ôm cua thật tại chỗ rẽ
        for i in range(60):
            s += 2.2 * (4 if s < 850 else 1); q, h = path(XY, s); await fix(pg, (q[0] + random.gauss(0, 2), q[1] + random.gauss(0, 2)), 11, h + random.gauss(0, 5)); await pg.wait_for_timeout(200)
        v = await pg.evaluate(VIEW); al = await pg.evaluate('S.nf.along'); check('Qua chỗ rẽ (GPS 5 lần/giây): đổi sang chỉ dẫn kế tiếp, không tìm lại đường', 'Phố E' in v['text'] and abs(al - s) < 25 and (await cnt(pg)) == n0, [v['text'], round(al), round(s)])
        # 8c. Đến nơi
        s = 2060
        for i in range(16):
            s = min(2200, s + 11); q, h = path(XY, s); await fix(pg, q, 11 if s < 2190 else 2, h); await pg.wait_for_timeout(500)
        said = await pg.evaluate('__s'); check('Đến nơi: báo đã đến và kết thúc', not await pg.evaluate('S.nav'), said[-2:])
        check('Không lỗi JavaScript (khó 1)', not pg.errs, pg.errs)
        # 8d. Đi sai đường lúc mất mạng: không đọc lặp liên tục, có mạng lại thì tìm được ngay
        pg = await new(b); await start(pg)
        for i in range(8): await fix(pg, (i * 11, 0), 11, 90); await pg.wait_for_timeout(200)
        await pg.evaluate("window.__f = window.fetch; window.fetch = (u, o) => /route/.test(u) ? Promise.reject(new TypeError('Failed to fetch')) : __f(u, o); __s.length = 0")
        for i in range(40): await fix(pg, (80, -i * 11), 11, 180); await pg.wait_for_timeout(1000)
        k = [x for x in await pg.evaluate('__s') if 'đi sai tuyến' in x]; still = await pg.evaluate("S.nav && S.routes.length > 0"); MAIN = mk(line((80, -440), (80, -1500)) + [(80, -1500)], [('depart', 'straight', 'Phố X', (80, -440), 1060), ('arrive', 'left', 'Phố X', (80, -1500), 0)], 100)
        await pg.evaluate("window.fetch = __f")
        for i in range(40, 56): await fix(pg, (80, -i * 11), 11, 180); await pg.wait_for_timeout(1000)
        check('Mất mạng lúc đi sai: giữ tuyến cũ, chỉ đọc 1 lần, có mạng là tìm được', still and len(k) == 1 and any('Đã có đường mới' in x for x in await pg.evaluate('__s')), [len(k), await pg.evaluate('S.routes[0].total')]); MAIN = old
        check('Không lỗi JavaScript (khó 2)', not pg.errs, pg.errs)
        # ---- 9. Tuyến phụ, biển báo, báo đi sai nhanh
        up = {**lo, 'way_id': 77, 'road_class': 'motorway', 'bridge': True}
        G['EDGE_OF'] = lambda p: {**lo, 'speed_limit': 50 if p[1] > P(700, 0)[1] else 60}
        A1 = [(0, 0), (500, 0)] + line((500, 0), (500, 700)) + line((500, 700), (1500, 700)) + [(1500, 700)]
        ALT.append(mk(A1, [('depart', 'straight', 'Phố A', (0, 0), 500), ('turn', 'left', 'Phố Tắt', (500, 0), 700), ('turn', 'right', 'Phố E', (500, 700), 1000), ('arrive', 'right', 'Phố E', (1500, 700), 0)], 330)['routes'][0])
        SG = [(500, 0, 'L', 90), (500, 0, 'R', 270), (650, 0, 'U', 90), (650, 0, 'S', 180), (780, 3, 'X', -1), (820, 60, 'T', -1), (900, 0, 'R', 90), (900, 300, 'O', 0)]
        async def signs(pg): await pg.evaluate("s => { S.sgnDate = ''; useSigns({date: '2099-01-01', s: s.concat(Array.from({length: 600}, (_, i) => [1000000 + i, 10000000, 'B', -1]))}); }", [[round(P(x, y)[0] * 1e5), round(P(x, y)[1] * 1e5), k, h] for x, y, k, h in SG])
        pg = await new(b); await signs(pg); await start(pg); await pg.wait_for_timeout(500)
        r = await pg.evaluate("[S.routes.length, S.routes[S.sel].signs.map(x => x.k).join(','), [...document.querySelectorAll('.altTip')].map(x => x.textContent), document.getElementById('btnAlt').textContent]")
        check('Luôn có tuyến phụ trên bản đồ khi chạy, ghi giờ chênh', r[0] == 2 and any('phút' in x for x in r[2]), r)
        check('Biển báo: đúng đường, đúng chiều (bỏ biển chiều khác, biển đường bên)', r[1] == 'L,U,X,R,O', r[1])
        seen = set()
        for i in range(66):
            e = noise(st, 5); await fix(pg, (i * 11, e[1]), 11, 90 + random.gauss(0, 5)); await pg.wait_for_timeout(260); seen |= set(await pg.evaluate("S.nav ? routeSigns(S.routes[S.sel], S.nf.along, 0).map(x => x.k) : []"))
            if i == 55: await pg.evaluate('S.altT -= 40000')
            if i == 38 and SHOT: await pg.wait_for_timeout(1200); await pg.screenshot(path=SHOT + '/tuyen_phu.png')
        said = await pg.evaluate('__s'); check('Đọc biển sắp tới', any('cấm rẽ trái' in x for x in said) and any('cấm quay đầu' in x for x in said) and any('đường sắt cắt ngang' in x for x in said), [x for x in said if 'Phía trước' in x])
        check('Hiện biển tốc độ sắp đổi', 'V' in seen, sorted(seen)); check('Qua chỗ tách: bỏ tuyến phụ đã lỡ, tự tìm tuyến phụ mới', any(abs(x['locations'][0].get('heading', 0) - 90) < 5 and x['locations'][0]['lon'] > P(300, 0)[1] for x in vreq) and await cnt(pg) == 0, len(vreq))
        check('Không lỗi JavaScript (tuyến phụ)', not pg.errs, pg.errs)
        # rẽ vào đúng tuyến phụ
        pg = await new(b); await signs(pg); await start(pg)
        for i in range(46): await fix(pg, (i * 11, 0), 11, 90); await pg.wait_for_timeout(100)
        for i in range(1, 9): await fix(pg, (500, i * 11), 11, 0); await pg.wait_for_timeout(1000)
        said = await pg.evaluate('__s'); check('Rẽ sang tuyến phụ: tự chuyển ngay, không phải hỏi mạng', any('chuyển sang tuyến phụ' in x for x in said) and await cnt(pg) == 0 and 'Phố E' in await pg.evaluate("document.getElementById('bText').textContent"), said[-2:])
        # rẽ vào đường lạ: đo thời gian báo sai
        pg = await new(b); await signs(pg); await start(pg)
        for i in range(28): await fix(pg, (i * 11, 0), 11, 90); await pg.wait_for_timeout(100)
        await pg.evaluate("window.__f = window.fetch; window.fetch = (u, o) => /route/.test(u) ? new Promise(ok => setTimeout(() => ok(__f(u, o)), 2500)) : __f(u, o)"); t = None; tilt = None
        for i in range(1, 9):
            await fix(pg, (300, -i * 8), 8, 180); await pg.wait_for_timeout(1000)
            w = await pg.evaluate("[S.offMsg, document.getElementById('banner').className, S.carRot, document.getElementById('bDist').textContent, S.rot]")
            if w[0] and t is None:
                t = i
                if SHOT: await pg.screenshot(path=SHOT + '/di_sai.png')
        check('Rẽ vào đường lạ: báo "Đi sai tuyến" trong 4 giây', t is not None and t <= 4, f'{t} giây'); await pg.wait_for_timeout(3000)
        check('Có đường mới: hết báo đỏ', not await pg.evaluate('S.offMsg') and await cnt(pg) == 1, await pg.evaluate('__s.slice(-3)'))
        # đổi tuyến bằng tay
        pg = await new(b); await start(pg); await pg.wait_for_timeout(300); await pg.click('#btnAlt'); await pg.wait_for_timeout(200); t = await pg.evaluate("[...document.querySelectorAll('#pickBox button')].map(x => x.textContent)")
        if SHOT: await pg.screenshot(path=SHOT + '/chon_tuyen.png')
        await pg.click('#pickBox button:nth-of-type(1)'); await pg.wait_for_timeout(300); check('Bấm chọn tuyến khác', 'Phố Tắt' in await pg.evaluate('S.routes[S.sel].steps[1].name') and 'phút' in t[0], t)
        # lái tự do: vẫn hiện biển theo hướng xe
        pg = await new(b); await signs(pg)
        for i in range(36): await fix(pg, (100 + i * 10, 0), 11, 90); await pg.wait_for_timeout(100)
        n = await pg.evaluate("[document.getElementById('signs').hidden, document.querySelectorAll('#signs > div').length]"); said = await pg.evaluate('__s'); check('Lái tự do: vẫn hiện và đọc biển', not n[0] and any('cấm rẽ trái' in x for x in said) and not any('cấm rẽ phải' in x for x in said), [n, said])
        if SHOT: await pg.wait_for_timeout(1200); await pg.screenshot(path=SHOT + '/bien_tu_do.png')
        check('Không lỗi JavaScript (biển)', not pg.errs, pg.errs)
        r = await pg.evaluate("""(() => { const D = Date, at = (y, h, m) => { window.Date = class extends D { constructor(...a) { a.length ? super(...a) : super(2026, 11, y, h, m); } }; }, q = v => signOn({k: 'L', v}); const o = [];
          at(23, 8, 0); o.push(q('06:00-09:00,16:00-19:30'), q('Mo-Fr 06:00-09:00'), q('weight>3.5'), q('')); at(23, 12, 0); o.push(q('06:00-09:00,16:00-19:30'), q('22:00-05:00')); at(27, 8, 0); o.push(q('Mo-Fr 06:00-09:00')); at(23, 23, 0); o.push(q('22:00-05:00')); window.Date = D; return o; })()""")
        check('Biển cấm theo giờ: chỉ báo đúng giờ', r == [True, True, False, True, False, False, False, True], r)
        # nhảy xa / mất GPS rồi có lại trên đường trên cao: không được tự báo nhầm tầng
        G['EDGE_OF'] = lambda p: lo if p[1] < P(420, 0)[1] else (lo if random.random() < .5 else up); pg = await new(b); await start(pg)
        up2 = await pg.evaluate("S.routes[0].sg.length")
        for i in range(14): e = noise(st, 5); await fix(pg, (450 + i * 13 + e[0], e[1]), 13, 90); await pg.wait_for_timeout(1000)
        said = await pg.evaluate('__s'); check('Chạy đúng tuyến sau khi GPS nhảy: không báo nhầm trên cao / bên dưới', not any('đường trên cao' in x or 'bên dưới' in x for x in said) and await cnt(pg) == 0, said[-2:]); G['EDGE_OF'] = lambda p: lo
        # nhiều xe cùng chạy, mỗi xe một kiểu nhiễu: không ai được báo sai nhầm
        async def soak(k):
            pg = await new(b); await start(pg); st = [0, 0]; s = 0; rnd = random.Random(k)
            while s < 1700:
                v = rnd.choice([6, 9, 12]); s += v; q, h = path(XY, s); st = [x * .85 + rnd.gauss(0, 8) * .53 for x in st]
                await fix(pg, (q[0] + st[0], q[1] + st[1]), v, h + rnd.gauss(0, 10), 10); await pg.wait_for_timeout(1000)
            r = [await cnt(pg), len(pg.errs)]; await pg.close(); return r
        z = await asyncio.gather(*[soak(k) for k in range(5)]); check('5 lượt chạy đúng đường, GPS nhiễu 8 m, hướng nhiễu 10 độ, ôm 2 cua: không báo sai nhầm', all(x == [0, 0] for x in z), z)
        await b.close()
    print('TONG KET:', sum(results), '/', len(results)); sys.exit(0 if all(results) else 1)
G = globals()
asyncio.run(main())
