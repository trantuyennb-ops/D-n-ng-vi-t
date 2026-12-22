# Tạo assets/xa_vn.json: xã/phường CŨ (trước 7/2025) + tọa độ + tên xã MỚI, để tìm được địa chỉ cũ mà bản đồ đã bỏ tên.
# Nguồn: gói PyPI vietnamadminunits 1.0.4 (giấy phép MIT, © 2025 Tran Ngoc Minh Hieu). Chạy: pip download vietnamadminunits==1.0.4 --no-deps, giải nén, rồi
#   python3 tools/wards.py <thư mục vietnamadminunits/data>
import json, sqlite3, sys, os
from collections import Counter
src = sys.argv[1]
db = sqlite3.connect(os.path.join(src, 'dataset.db')); cv = json.load(open(os.path.join(src, 'converter_2025.json')))
new = {(p, w): (n, la, lo) for p, w, n, la, lo in db.execute('select provinceKey, wardKey, ward, wardLat, wardLon from admin_units')}
to_new = {}
for p, d in cv['DICT_PROVINCE_WARD_NO_DIVIDED'].items():
    for w, olds in d.items():
        for o in olds: to_new[o] = (p, w)
for p, d in cv['DICT_PROVINCE_WARD_DIVIDED'].items():
    for o, l in d.items():
        for x in l:
            if x['isDefaultNewWard']: to_new[o] = (p, x['newWardKey'])
rows = [r for r in db.execute('select provinceKey, districtKey, wardKey, provinceShort, district, ward, wardShort, wardLat, wardLon, districtLat, districtLon from admin_units_legacy') if r[5]]
dup = Counter((r[7], r[8]) for r in rows)
provs, dists, out, miss, rough = [], [], [], 0, 0
for pk, dk, wk, p, d, w, ws, la, lo, dla, dlo in rows:
    if ws.replace(' ', '').isdigit(): continue  # "Phường 12": để máy chủ bản đồ lo
    n = new.get(to_new.get(f'{pk}_{dk}_{wk}'))
    miss += n is None
    if la is None or (la, lo) == (dla, dlo) or dup[(la, lo)] > 1:  # tọa độ không riêng cho xã -> dùng tâm xã mới
        if not n: continue
        la, lo = n[1], n[2]; rough += 1
    if p not in provs: provs.append(p)
    k = [d, provs.index(p)]
    if k not in dists: dists.append(k)
    out.append([w, dists.index(k), round(la, 4), round(lo, 4), n[0] if n and n[0] != w else 0])
json.dump({'p': provs, 'd': dists, 'w': out}, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app/src/main/assets/xa_vn.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
print('xã:', len(out), '| không rõ xã mới:', miss, '| dùng tâm xã mới:', rough)
