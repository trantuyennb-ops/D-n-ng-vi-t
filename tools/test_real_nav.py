# Lái thử giả lập trên TUYẾN ĐƯỜNG THẬT với máy chủ thật (chạy trên GitHub Actions, cần http.server cổng 8000)
import asyncio, json, math, random
from playwright.async_api import async_playwright
random.seed(5)
DRIVES = [('VD3 tren cao', (20.9570, 105.8480), (21.0420, 105.7790), .4), ('Noi thanh HN', (21.0030, 105.8200), (21.0370, 105.8490), .3), ('Yen Mo - Ninh Binh', (20.1221, 106.0409), (20.2540, 105.9750), .3), ('Ninh Binh - Ha Noi', (20.2540, 105.9750), (20.9800, 105.8410), .5)]
def hav(a, b): return math.hypot((a[0] - b[0]) * 111320, (a[1] - b[1]) * 111320 * math.cos(math.radians(a[0])))
VIEW = """(() => { const t = new DOMMatrix(getComputedStyle(map.getContainer()).transform), c = document.getElementById('car').getBoundingClientRect(); return {rot: Math.atan2(t.b, t.a) * 180 / Math.PI, x: c.left, y: c.top, d: document.getElementById('bDist').textContent, t: document.getElementById('bText').textContent, lim: document.getElementById('lim').hidden ? '-' : document.getElementById('limV').textContent + (document.getElementById('lim').classList.contains('est') ? '~' : ''), along: S.nf && S.nf.along}; })()"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for name, A, B, start in DRIVES:
            c = await b.new_context(viewport={"width": 1024, "height": 520}, locale="vi-VN", user_agent="Mozilla/5.0 (Linux; Android 6.0) AppleWebKit/537.36 Chrome/57.0.2987.132 Safari/537.36 DanDuongViet/1.0 (Android navigation app)")
            pg = await c.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e))); n = {'r': 0}
            pg.on('request', lambda q: n.__setitem__('r', n['r'] + ('/route' in q.url)))
            await pg.goto("http://localhost:8000/index.html"); await pg.evaluate("window.__s = []; window.say = t => { if (t) __s.push(t); }; window.__rt = 0; { const o = route; route = (...a) => { if (S.nav) __rt++; return o(...a); }; }")
            fix = lambda q, v, h: pg.evaluate("([a,b,s,h]) => onPos({coords:{latitude:a, longitude:b, accuracy:8, speed:s, heading:h}})", [q[0], q[1], v, h % 360])
            await fix(A, 0, 0); await pg.evaluate("setDest({lat:%f, lng:%f, name:'Dich'})" % B)
            await pg.wait_for_selector('#sheet:not([hidden])', timeout=60000); await pg.wait_for_timeout(9000)
            r = await pg.evaluate("(() => { const r = S.routes[S.sel]; let a = 0, z = 0; const L = {}; for (let i = 0; i < r.sgTo && i < r.coords.length - 1; i++) { const d = r.cum[i+1] - r.cum[i], q = limitOf(r.sg[i]); z += d; if (r.sg[i]) a += d; const k = q.lim ? q.lim + (q.exact ? '' : '~') : '-'; L[k] = Math.round((L[k] || 0) + d); } return {n: S.routes.length, total: r.total, khop: a / z, L, co: r.coords, cum: r.cum, val: r.val, sg: r.signs.map(x => [Math.round(x.along), x.k, x.v]), alts: S.routes.map((x, i) => [i === S.sel ? '*' : '', Math.round(x.duration / 60) + 'ph', (x.distance / 1000).toFixed(1) + 'km', x.turns + 're', x.tags.join('/')].join(' ')), date: S.sgnDate}; })()")
            print(f"\nNAV [{name}] {r['n']} tuyen, {r['total']/1000:.1f} km, khop duong {r['khop']*100:.0f}%, toc do theo met {r['L']}")
            print('NAV   may chu moi:', r['val'], '| cac tuyen:', r['alts'], '| bien bao', r['date'], len(r['sg']), r['sg'][:40])
            co, cum = r['co'], r['cum']; s = start * min(r['total'], 14000); i = 0; e = [0, 0]; V = []; v = 13
            def at(s):
                k = 0
                while k < len(cum) - 2 and cum[k + 1] < s: k += 1
                t = (s - cum[k]) / max(.01, cum[k + 1] - cum[k]); a, z = co[k], co[k + 1]
                return [a[0] + (z[0] - a[0]) * t, a[1] + (z[1] - a[1]) * t], math.degrees(math.atan2((z[1] - a[1]) * math.cos(math.radians(a[0])), z[0] - a[0]))
            q, h = at(s); await fix(q, v, h); await pg.evaluate("beginNav(false)"); n0 = 0; bad = 0
            for i in range(60):
                s += v; q, h = at(s); e = [x * .8 + random.gauss(0, 5) * .6 for x in e]
                await fix((q[0] + e[0] / 111320, q[1] + e[1] / 104000), v, h + random.gauss(0, 5)); await pg.wait_for_timeout(1000)
                w = await pg.evaluate(VIEW); w['s'] = s; V.append(w)
                if not bad and await pg.evaluate('__rt'): bad = i
            err = [abs(w['along'] - w['s']) for w in V[5:] if w['along'] is not None] if not bad else []
            print('NAV   xe dung yen:', max(w['x'] for w in V[3:]) - min(w['x'] for w in V[3:]) < 3, '| lech quang duong TB/max:', (round(sum(err) / len(err)), round(max(err))) if err else '-', '| tim lai duong:', await pg.evaluate('__rt'), '| so lan hoi may chu:', n['r'], '| loi JS:', errs)
            last = None
            for w in V:
                if (w['t'], w['lim']) != last: last = (w['t'], w['lim']); print('NAV    ', round(w['s']), w['d'], '|', w['t'], '| bien', w['lim'])
            print('NAV   doc:', await pg.evaluate('__s'))
            try: await pg.screenshot(path='shots/nav_%s.png' % name.replace(' ', '_'))
            except Exception as x: print(x)
            print('NAV   tuyen phu luc chay:', await pg.evaluate("S.routes.map((x, i) => i === S.sel ? '*' : diffText(altDiff(x)) + ' ' + x.tags.join('/') + ' tach sau ' + Math.round(x.splitMain - S.nf.along) + 'm')"))
            # re ngang ra khoi tuyen: do thoi gian bao sai va co duong moi
            q, h = at(s); hh = h + 90; told = got = None
            for i in range(1, 16):
                q = [q[0] + 8 * math.cos(math.radians(hh)) / 111320, q[1] + 8 * math.sin(math.radians(hh)) / 104000]
                await fix(q, 8, hh); await pg.wait_for_timeout(1000)
                w = await pg.evaluate("[!!S.offMsg, __rt, S.routes.length, __s.slice(-2)]")
                if w[1] and not told: told = i; 
                if told and not w[0] and not got: got = i; print('NAV   di sai: bao sau', told, 'giay, co duong moi sau', got, 'giay,', w[2], 'tuyen', w[3])
            if not got: print('NAV   di sai:', told, w)
            await pg.wait_for_timeout(2500); await pg.screenshot(path='shots/sai_%s.png' % name.replace(' ', '_'))
            await c.close()
        await b.close()
asyncio.run(main())
