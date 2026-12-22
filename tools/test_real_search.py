# Tìm địa chỉ với máy chủ bản đồ THẬT (chạy trên GitHub Actions, cần http.server cổng 8000)
import asyncio, time
from playwright.async_api import async_playwright
Q = ["chợ Phú Lộc Phú Ninh Việt Trì Phú Thọ", "chợ Phú Lộc Phù Ninh Phú Thọ", "Yên Nhân Yên Mô Ninh Bình", "yen nhan yen mo ninh binh", "Tràng An Ninh Bình", "bệnh viện Bạch Mai Hà Nội",
     "sân bay Nội Bài", "ga Hà Nội", "bến xe Giáp Bát", "chợ Rồng Nam Định", "12 Nguyễn Trãi Hà Nội", "25 Lê Duẩn Hà Nội", "120 Trần Hưng Đạo Ninh Bình", "Quảng Xương Thanh Hóa", "chùa Bái Đính", "xóm Chùa Yên Nhân Yên Mô Ninh Bình", "Phú Lộc Phù Ninh", "Nguyễn Trãi Hà Nội", "chợ Đồng Xuân", "Phú Lộc", "xã Khánh Thượng Yên Mô Ninh Bình", "Việt Trì Phú Thọ"]
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        c = await b.new_context(viewport={"width": 1024, "height": 520}, locale="vi-VN", user_agent="Mozilla/5.0 (Linux; Android 6.0) AppleWebKit/537.36 Chrome/57.0.2987.132 Safari/537.36 DanDuongViet/1.0 (Android navigation app)")
        pg = await c.new_page(); await pg.goto("http://localhost:8000/index.html"); await pg.wait_for_timeout(2000)
        await pg.evaluate("S.sim = 1; onPos({coords:{latitude:21.22, longitude:105.80, accuracy:5, speed:0}})")
        for q in Q:
            t = time.time(); await pg.evaluate("q => { S.activeInput='to'; document.getElementById('sugg').innerHTML=''; const i=document.getElementById('inTo'); i.value=q; onSearchInput({target:i, delay:0}); }", q)
            r = []
            while time.time() - t < 20:
                await pg.wait_for_timeout(200); r = await pg.evaluate("[...document.querySelectorAll('#sugg div')].map(d => d.innerText.split(String.fromCharCode(10)).join(' / '))")
                if r and "Đang tìm" not in r[0]: break
            print(f"TIM [{q}] {time.time()-t:.1f}s"); [print("TIM    ", x) for x in r[:4]]
            await pg.wait_for_timeout(1500)
        await b.close()
asyncio.run(main())
