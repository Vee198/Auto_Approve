# -*- coding: utf-8 -*-
"""E2E: โหมด delta ของการส่ง lot ขึ้น dp — ยิงเข้า dp ตัวจริงที่รันในเครื่อง (wrangler dev) ไม่ใช่ของจำลอง (21 ก.ย. 2569)
    (หน้าต่าง 1) cd ...\\demand-planning-dashboard\\dp  →  npx wrangler dev --local --port 8807
    (หน้าต่าง 2) cd ...\\Auto_Approve_Odoo         →  .venv\\Scripts\\python.exe tests\\e2e_dp_delta.py <โฟลเดอร์ dp> [พอร์ต]
⚠️ ห้ามชี้ไปที่เว็บจริงบน Cloudflare — เทสต์นี้เขียน/ลบข้อมูลบริษัทสมมติ E2EDELTA
"""
import sys, re, json, tempfile, pathlib, subprocess, os
DP_DIR = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path('../Demand_Planning_Dashbaord/demand-planning-dashboard/dp')
PORT = sys.argv[2] if len(sys.argv) > 2 else '8807'
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
os.environ["DP_IMPORT_KEY"] = ""; os.environ["DP_PIN"] = ""
from odoo import dp_sync
PIN = re.search(r"pin:\s*'(\d+)'[^}]*role:\s*'planner'", (DP_DIR / 'src' / 'pins.js').read_text(encoding='utf-8')).group(1)
cfg = {"dp": {"url": f"http://127.0.0.1:{PORT}", "pin": PIN}}
g = pathlib.Path(tempfile.mkdtemp())
ok = bad = 0
def chk(c, m):
    global ok, bad
    print(('  ✓ ' if c else '  ✗ ') + m); ok += bool(c); bad += not c
def q(sql):
    o = subprocess.run(['npx.cmd' if os.name == 'nt' else 'npx','wrangler','d1','execute','demand-planning','--local','--json','--command',sql], cwd=str(DP_DIR), shell=(os.name == 'nt'), capture_output=True, text=True).stdout
    return json.loads(o)[0]['results']
CO = 'E2EDELTA'
def R(i, qty=10): return {"company": CO, "code": f"E{i:05d}", "product_code": f"PE{i}", "product": "x", "lot": f"LT{i}", "location": "WH/Stock", "qty": qty, "reserved": 0, "exp": "2027-03-01", "mfg": None, "in_date": None}
rows = [R(i) for i in range(1000)]
r1 = dp_sync.push_lots(rows, cfg, log_dir=g)
chk(r1["modes"] == {CO: "replace"} and r1["written"] == 2000, f"ครั้งแรก (ยังไม่มี snapshot) ส่งทั้งชุด: {r1['modes']} written={r1['written']}")
chk(q(f"SELECT COUNT(*) n FROM sku_lots WHERE company='{CO}'")[0]['n'] == 1000, "ใน dp มีครบ 1,000 ล็อต")
r2 = dp_sync.push_lots(rows, cfg, log_dir=g)
chk(r2.get("skipped") == "same", "ครั้งที่สองข้อมูลเดิม → ไม่ยิงเลย")
rows2 = [dict(x) for x in rows[:-3]] + [R(5000), R(5001)]
rows2[10]["qty"] = 77
r3 = dp_sync.push_lots(rows2, cfg, log_dir=g)
chk(r3["modes"] == {CO: "delta"} and r3["changed"] == 3 and r3["pruned"] == 3 and r3["written"] == 6,
    f"delta: แก้ 1 + ใหม่ 2 + หาย 3 = เขียน 6 (ไม่ใช่ 2,000): {r3['modes']} changed={r3['changed']} pruned={r3['pruned']} written={r3['written']}")
n = q(f"SELECT COUNT(*) n FROM sku_lots WHERE company='{CO}'")[0]['n']
chk(n == 999, f"ใน dp เหลือ 999 ล็อต ({n})")
chk(q(f"SELECT qty FROM sku_lots WHERE company='{CO}' AND code='E00010'")[0]['qty'] == 77, "จำนวนที่แก้ขึ้นไปจริง")
chk(not q(f"SELECT 1 FROM sku_lots WHERE company='{CO}' AND code='E00999'"), "ล็อตที่หายไปถูกลบจริง")
# จำลองมีคนลากไฟล์ทับใน dp (fp ใน dp ไม่ตรง) → ต้องถอยไปส่งทั้งชุดเอง
import requests
s = requests.Session(); s.post(cfg["dp"]["url"] + "/api/login", json={"pin": PIN})
s.post(cfg["dp"]["url"] + "/api/import/lots", json={"company": CO, "rows": [R(1)], "replace": True, "final": True})
rows3 = [dict(x) for x in rows2]; rows3[0]["qty"] = 5
r4 = dp_sync.push_lots(rows3, cfg, log_dir=g)
chk(r4["modes"] == {CO: "replace"}, f"dp ถูกทับจากที่อื่น → 409 → ส่งทั้งชุดซ่อมเอง ({r4['modes']})")
chk(q(f"SELECT COUNT(*) n FROM sku_lots WHERE company='{CO}'")[0]['n'] == 999, "หลังซ่อม dp กลับมาครบ 999")
rows4 = [dict(x) for x in rows3]; rows4[1]["qty"] = 6
r5 = dp_sync.push_lots(rows4, cfg, log_dir=g)
chk(r5["modes"] == {CO: "delta"} and r5["written"] == 1, f"หลังซ่อมแล้วกลับมาใช้ delta ได้ ({r5['modes']} written={r5['written']})")
print("quota_today:", dp_sync.quota_today(g))
q(f"DELETE FROM sku_lots WHERE company='{CO}'")
print(f"ผ่าน {ok} · ไม่ผ่าน {bad}")

print("\n— adopt: เครื่องใหม่/snapshot หาย แต่ dp มีข้อมูลอยู่แล้ว —")
ok=bad=0
g2 = pathlib.Path(tempfile.mkdtemp())
base = [R(i) for i in range(800)]
dp_sync.push_lots(base, cfg, log_dir=g2)               # ตั้งต้น: dp มี 800 ล็อต
g3 = pathlib.Path(tempfile.mkdtemp())                   # เครื่องที่ไม่มี snapshot
chg = [dict(x) for x in base[:-2]] + [R(9000)]; chg[3]["qty"] = 1
r = dp_sync.push_lots(chg, cfg, log_dir=g3)
chk(r["modes"] == {CO: "delta"} and r["written"] == 4, f"ไม่มี snapshot → อ่านจาก dp แล้วส่งเฉพาะที่ต่าง (แก้1 ใหม่1 ลบ2 = 4) ไม่ใช่ 1,598: {r['modes']} written={r['written']}")
chk(q(f"SELECT COUNT(*) n FROM sku_lots WHERE company='{CO}'")[0]['n'] == 799, "dp ถูกต้อง 799 ล็อต")
r = dp_sync.push_lots([dict(x) for x in chg], cfg, log_dir=g3)
chk(r.get("skipped") == "same", "รอบต่อไปใช้ snapshot ปกติ")
q(f"DELETE FROM sku_lots WHERE company='{CO}'")
print(f"adopt: ผ่าน {ok} · ไม่ผ่าน {bad}")
