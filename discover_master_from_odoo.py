"""
discover_master_from_odoo.py — สคริปต์สำรวจ (READ-ONLY) เตรียมเปลี่ยน Demand Planning Dashboard (dp)
จาก "อัปโหลดไฟล์ Master Excel" เป็น "ดึงจาก Odoo ตรงๆ"

**ไม่กดปุ่มอะไรใน Odoo ไม่แก้ข้อมูลใดๆ** — เรียกแค่ fields_get / search_read / read / read_group เท่านั้น

ตอบ 4 คำถามที่ยังไม่รู้ ก่อนจะลงมือเขียนฟีเจอร์จริง:
  1) Odoo มีกี่บริษัท ชื่ออะไรบ้าง (เจ้าของบอกว่าเอาทุกบริษัท)
  2) โครงสร้าง location (คลัง EKW / สาขา / รพ. TLH / PHM) หน้าตาเป็นยังไง — เพื่อรวม SOH ให้ตรงกับคอลัมน์ในไฟล์ Master
  3) ค่าที่ทีมตั้งเองในไฟล์ Excel (Class A/B/C, LT, MOQ, Supplier, ACTIVE/INACTIVE, Type EKW/TLH) มีใน Odoo ไหม
  4) **"การใช้ต่อเดือน" ควรนับจาก stock move แบบไหน** — ลองคำนวณ 3 นิยามแล้วเทียบกับตัวเลขจริงในไฟล์ Master
     ให้เห็นกับตาว่าอันไหนตรง (นี่คือคำถามสำคัญที่สุด เพราะ AVG/ROP/สีสถานะทั้งแอปใช้ตัวเลขนี้)

วิธีรัน — **ปิดหน้าต่าง RUN.bat ก่อน** (ใช้ profile เบราว์เซอร์ร่วมกัน เปิดพร้อมกันไม่ได้):

    cd "C:\\Users\\vee.vs\\Desktop\\Project\\Auto_Approve_Odoo"
    .\\.venv\\Scripts\\python.exe discover_master_from_odoo.py

ใช้เวลาประมาณ 1-3 นาที ผลลัพธ์: พิมพ์สรุปในหน้าต่างดำ + เขียนไฟล์เต็มที่ logs\\odoo_master_discovery.json
ส่งไฟล์ JSON นั้นกลับมาให้ Claude อ่านต่อ แล้วจะออกแบบ/เขียนฟีเจอร์จริงได้เลย
"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from odoo.session import OdooSession

ROOT = Path(__file__).parent
TH = timezone(timedelta(hours=7))

# ---- ตัวอย่างจากไฟล์ Master จริง (สร้างด้วย parser ตัวเดียวกับที่ dp ใช้ ไม่ได้พิมพ์เอง) ----
# u = ยอดใช้รายเดือนตาม months (เดือนที่ปิดแล้ว เรียงเก่า→ใหม่) · cls/lt/moq/whs_type = ค่าที่ทีมตั้งในชีท
MASTER = json.loads(r"""
{
 "months": [
  "2025-07",
  "2025-08",
  "2025-09",
  "2025-10",
  "2025-11",
  "2025-12",
  "2026-01",
  "2026-02",
  "2026-03",
  "2026-04",
  "2026-05",
  "2026-06",
  "2026-07"
 ],
 "asOf": "2026-08-26",
 "items": [
  {
   "code": "IN000001290",
   "inv_id": "FM2-79-U01003-04",
   "name": "Ulthera Tip (Volume: 2400 SH, Depth: 3.0",
   "whs_type": "EKW",
   "cls": "A",
   "lt": 15,
   "moq": null,
   "uom": "Shot",
   "soh": 190611,
   "po_out": 110587,
   "u": [
    136885,
    132295,
    136439,
    151515,
    163843,
    162113,
    129150,
    101832,
    111746,
    101054,
    115894,
    100556,
    143102
   ]
  },
  {
   "code": "IN000000246",
   "inv_id": "FM1-80-C08001-06",
   "name": "Steam Plus class 5 Sterilizing Intergrat",
   "whs_type": "TLH",
   "cls": "C",
   "lt": 12,
   "moq": null,
   "uom": "pc",
   "soh": 4000,
   "po_out": 5000,
   "u": [
    5000,
    2000,
    4000,
    4000,
    2000,
    0,
    10000,
    4000,
    5000,
    5000,
    4000,
    4000,
    6000
   ]
  },
  {
   "code": "IN000002157",
   "inv_id": "FGC-00-S01045-03",
   "name": "SLC Phyto Hya Serum (Volume: 200 ml)",
   "whs_type": "EKW",
   "cls": "C2",
   "lt": 50,
   "moq": null,
   "uom": "g",
   "soh": 2529,
   "po_out": 4200,
   "u": [
    1321,
    1511,
    1678,
    1362,
    1509,
    1783,
    1670,
    1546,
    1416,
    1465,
    1483,
    1361,
    1585
   ]
  },
  {
   "code": "IN000000305",
   "inv_id": "FM1-80-T06001-06",
   "name": "Blue Pad gel",
   "whs_type": "Both",
   "cls": "AR-C",
   "lt": 12,
   "moq": 10,
   "uom": "pc",
   "soh": 532,
   "po_out": 360,
   "u": [
    729,
    606,
    749,
    853,
    715,
    799,
    842,
    752,
    842,
    784,
    885,
    960,
    804
   ]
  },
  {
   "code": "IN000000034",
   "inv_id": "FGP-82-L04001-00",
   "name": "Dexamethasone inj. (Volume: 1 ml, Streng",
   "whs_type": "Both",
   "cls": "B",
   "lt": 12,
   "moq": null,
   "uom": "Unit",
   "soh": 568,
   "po_out": 450,
   "u": [
    418,
    376,
    386,
    380,
    379,
    427,
    377,
    368,
    309,
    262,
    390,
    361,
    433
   ]
  },
  {
   "code": "IN000000427",
   "inv_id": "FM1-80-M13018-06",
   "name": "3M Cold/Hot pack gel",
   "whs_type": "Both",
   "cls": "AR-C",
   "lt": 12,
   "moq": null,
   "uom": "pc",
   "soh": 156,
   "po_out": 150,
   "u": [
    217,
    151,
    218,
    242,
    189,
    227,
    170,
    259,
    225,
    233,
    207,
    227,
    257
   ]
  },
  {
   "code": "IN000000195",
   "inv_id": "FM1-80-M13014-06",
   "name": "Sterile-Strip (Size: 1/2\"X 4\", Model: R1",
   "whs_type": "Both",
   "cls": "C",
   "lt": 12,
   "moq": null,
   "uom": "pc",
   "soh": 360,
   "po_out": 300,
   "u": [
    134,
    128,
    229,
    87,
    79,
    114,
    160,
    65,
    260,
    162,
    109,
    326,
    243
   ]
  },
  {
   "code": "IN000000237",
   "inv_id": "FM1-80-F05002-06",
   "name": "Aperture Drape Body Cover (Size: 250cm x",
   "whs_type": "TLH",
   "cls": "AR-C",
   "lt": 21,
   "moq": null,
   "uom": "Unit",
   "soh": 112,
   "po_out": 80,
   "u": [
    158,
    82,
    115,
    138,
    96,
    98,
    112,
    121,
    129,
    120,
    130,
    142,
    126
   ]
  },
  {
   "code": "IN000002445",
   "inv_id": "FGS-01-W02009-02",
   "name": "Chelated Magnesium tab. (Pack of 10) (Vo",
   "whs_type": "EKW",
   "cls": "B3",
   "lt": 21,
   "moq": null,
   "uom": "Pack of 10",
   "soh": 174,
   "po_out": 0,
   "u": [
    39,
    96,
    52,
    88,
    105,
    97,
    140,
    105,
    107,
    107,
    113,
    110,
    100
   ]
  },
  {
   "code": "IN000002341",
   "inv_id": "FGS-01-C15003-00",
   "name": "Multi-Mineral tab. (Volume: 100 Tablets ",
   "whs_type": "EKW",
   "cls": "B3",
   "lt": 21,
   "moq": null,
   "uom": "Tablet",
   "soh": 420,
   "po_out": 0,
   "u": [
    60,
    190,
    60,
    50,
    20,
    10,
    0,
    90,
    20,
    80,
    110,
    130,
    90
   ]
  },
  {
   "code": "IN000001300",
   "inv_id": "FM2-79-T04003-04",
   "name": "Flx Treatment Tip (Volume: 900 REP, Size",
   "whs_type": "EKW",
   "cls": "A",
   "lt": 12,
   "moq": null,
   "uom": "Unit",
   "soh": 159,
   "po_out": 0,
   "u": [
    90,
    68,
    79,
    92,
    75,
    54,
    56,
    39,
    43,
    39,
    31,
    26,
    29
   ]
  },
  {
   "code": "IN000000177",
   "inv_id": "FM1-80-M13003-06",
   "name": "Micropore (Size: 1/2\", Color: white)",
   "whs_type": "Both",
   "cls": "AR-C",
   "lt": 12,
   "moq": null,
   "uom": "pc",
   "soh": 139,
   "po_out": 96,
   "u": [
    33,
    27,
    47,
    32,
    33,
    45,
    27,
    59,
    44,
    16,
    74,
    104,
    40
   ]
  },
  {
   "code": "FGS-02-P14004-04",
   "inv_id": "FGS-02-P14004-04",
   "name": "Pharma Nord Bio-Quinone Q10 Softgel (Pac",
   "whs_type": "EKW",
   "cls": "B3",
   "lt": 21,
   "moq": null,
   "uom": "Pack of 30",
   "soh": 163,
   "po_out": 0,
   "u": [
    27,
    35,
    19,
    42,
    32,
    30,
    37,
    38,
    47,
    56,
    63,
    37,
    43
   ]
  },
  {
   "code": "IN000001896",
   "inv_id": "FM2-79-E02056-04",
   "name": "PDS Round 2/0 [W9125]",
   "whs_type": "TLH",
   "cls": "AR-B1",
   "lt": 12,
   "moq": null,
   "uom": "pc",
   "soh": 93,
   "po_out": 0,
   "u": [
    17,
    17,
    34,
    45,
    26,
    25,
    24,
    30,
    35,
    37,
    48,
    47,
    45
   ]
  },
  {
   "code": "IN000000087",
   "inv_id": "FGP-01-S28014-00",
   "name": "Onsia tab. (Strength: 8 mg)",
   "whs_type": "Both",
   "cls": "B",
   "lt": 12,
   "moq": null,
   "uom": "Pack of 10",
   "soh": 81,
   "po_out": 0,
   "u": [
    27,
    33,
    27,
    20,
    19,
    20,
    18,
    18,
    28,
    28,
    17,
    33,
    20
   ]
  },
  {
   "code": "IN000000036",
   "inv_id": "FGP-90-S28006-00",
   "name": "DiaZepam tab. (Strength: 5 mg)",
   "whs_type": "Both",
   "cls": "B2",
   "lt": 12,
   "moq": null,
   "uom": "Tablet",
   "soh": 2664,
   "po_out": 0,
   "u": [
    5,
    2,
    3,
    26,
    4,
    5,
    1,
    0,
    118,
    4,
    27,
    31,
    26
   ]
  },
  {
   "code": "IN000002474",
   "inv_id": "FGS-01-P14001-02",
   "name": "Pharma Nord Bio-Pycnogenol tab. (Pack of",
   "whs_type": "EKW",
   "cls": "B3",
   "lt": 21,
   "moq": null,
   "uom": "Pack of 30",
   "soh": 80,
   "po_out": 0,
   "u": [
    3,
    4,
    1,
    5,
    6,
    13,
    24,
    21,
    28,
    24,
    33,
    29,
    13
   ]
  },
  {
   "code": "IN000001821",
   "inv_id": "FM2-79-E02053-04",
   "name": "PROLENE 5/0 [8934H]",
   "whs_type": "TLH",
   "cls": "AR-B1",
   "lt": 12,
   "moq": null,
   "uom": "pc",
   "soh": 67,
   "po_out": 0,
   "u": [
    15,
    7,
    11,
    8,
    10,
    19,
    17,
    17,
    16,
    8,
    16,
    8,
    12
   ]
  },
  {
   "code": "IN000001777",
   "inv_id": "FM3-79-A12001-03",
   "name": "Allied Silicone Block (Size: 50 Duro, Mo",
   "whs_type": "TLH",
   "cls": "S1",
   "lt": 30,
   "moq": null,
   "uom": "Unit",
   "soh": 23,
   "po_out": 0,
   "u": [
    10,
    12,
    8,
    10,
    4,
    6,
    10,
    10,
    20,
    5,
    17,
    10,
    0
   ]
  },
  {
   "code": "IN000002541",
   "inv_id": "FGS-01-W02044-02",
   "name": "Thyroid Extract tab. (Volume: 100 Tablet",
   "whs_type": "EKW",
   "cls": "B3",
   "lt": 21,
   "moq": null,
   "uom": "Unit",
   "soh": 25,
   "po_out": 0,
   "u": [
    1,
    2,
    5,
    6,
    15,
    5,
    10,
    7,
    10,
    8,
    8,
    5,
    5
   ]
  },
  {
   "code": "FGP-24-W02052-00",
   "inv_id": "FGP-24-W02052-00",
   "name": "Testosterone Gel (Volume: 35 g, Strength",
   "whs_type": "EKW",
   "cls": "B3",
   "lt": 21,
   "moq": null,
   "uom": "pc",
   "soh": 17,
   "po_out": 0,
   "u": [
    6,
    6,
    9,
    4,
    8,
    8,
    5,
    4,
    5,
    3,
    2,
    4,
    2
   ]
  },
  {
   "code": "IN000002128",
   "inv_id": "FM2-79-E02069-04",
   "name": "Stratafix 50CM - 3/0 [SXPP1A428]",
   "whs_type": "TLH",
   "cls": "AR-B1",
   "lt": 12,
   "moq": null,
   "uom": "pc",
   "soh": 20,
   "po_out": 0,
   "u": [
    5,
    2,
    3,
    2,
    2,
    7,
    7,
    6,
    6,
    0,
    0,
    6,
    0
   ]
  },
  {
   "code": "IN000002023",
   "inv_id": "FM1-79-A04021-04",
   "name": "Compression Panty Girdle (Size: 85.0)",
   "whs_type": "TLH",
   "cls": "C2",
   "lt": 35,
   "moq": null,
   "uom": "Unit",
   "soh": 7,
   "po_out": 0,
   "u": [
    8,
    2,
    7,
    4,
    3,
    0,
    0,
    3,
    2,
    2,
    0,
    1,
    2
   ]
  },
  {
   "code": "IN000001196",
   "inv_id": "FGC-00-S01054-00",
   "name": "SLC Cleansing Solution (Aquadeep4) (Volu",
   "whs_type": "EKW",
   "cls": "C2",
   "lt": 50,
   "moq": null,
   "uom": "Unit",
   "soh": 10,
   "po_out": 8,
   "u": [
    2,
    4,
    2,
    0,
    2,
    3,
    1,
    2,
    1,
    0,
    3,
    3,
    0
   ]
  }
 ]
}
""")

# ---- field ที่อยากรู้ว่ามีใน Odoo ไหม (เดาชื่อไว้หลายแบบ เพราะ SLC อาจตั้งเอง) ----
FIELD_HINTS = ["class", "abc", "grade", "segment", "lead", "delay", "moq", "min_qty", "minimum",
               "reorder", "safety", "active", "categ", "tag", "type", "warehouse", "remark", "note", "ref_old"]
SAMPLE_FIELD_GUESSES = ["default_code", "ref_old_id", "name", "active", "type", "detailed_type", "categ_id",
                        "uom_id", "uom_name", "standard_price", "list_price", "product_tag_ids", "seller_ids",
                        "purchase_ok", "sale_ok", "tracking", "company_id", "barcode", "weight", "volume"]


def th_month_utc_range(ym: str) -> tuple[str, str]:
    """'2026-01' → ช่วงเวลา UTC ที่ตรงกับเดือนนั้นตามเวลาไทย (Odoo เก็บ datetime เป็น UTC)"""
    y, m = int(ym[:4]), int(ym[5:7])
    start_th = datetime(y, m, 1, tzinfo=TH)
    end_th = datetime(y + (m == 12), (m % 12) + 1, 1, tzinfo=TH)
    f = lambda d: d.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    return f(start_th), f(end_th)


async def main() -> None:
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8")) or {}
    odoo_url = cfg.get("odoo_url", "https://odoo.slc-group.com")

    session = OdooSession(odoo_url, ROOT / "profile", headless=False, browser=str(cfg.get("browser", "auto")))
    print("[discover] เปิด browser (ใช้ profile เดิม ถ้าเคย login แล้วไม่ต้อง login ใหม่) ...")
    await session.start()
    await session.ensure_login()
    rpc = session.rpc
    assert rpc is not None
    out: dict = {"ran_at": datetime.now(TH).strftime("%Y-%m-%d %H:%M:%S"), "odoo_url": odoo_url,
                 "master_months": MASTER["months"], "master_asof": MASTER["asOf"]}

    # ---------- 1) บริษัท ----------
    comps = await rpc.search_read("res.company", [], ["name"], limit=50, order="id asc")
    out["companies"] = comps
    rpc.company_ids = [c["id"] for c in comps]          # ให้เห็นข้อมูลทุกบริษัท
    print(f"\n[1] บริษัทใน Odoo: {len(comps)} แห่ง")
    for c in comps:
        print(f"      id={c['id']:<4} {c['name']}")

    # ---------- 2) location ----------
    locs = await rpc.search_read("stock.location", [["usage", "=", "internal"]],
                                 ["complete_name", "usage", "company_id", "warehouse_id"], limit=3000, order="complete_name asc")
    out["locations_internal"] = locs
    print(f"\n[2] location ที่เป็น internal: {len(locs)} แห่ง (ตัวอย่าง 25 แรก)")
    for l in locs[:25]:
        co = l["company_id"][1] if l.get("company_id") else "-"
        print(f"      id={l['id']:<6} {l['complete_name'][:55]:<55} | {co[:22]}")
    whs = await rpc.search_read("stock.warehouse", [], ["name", "code", "company_id", "lot_stock_id"], limit=100)
    out["warehouses"] = whs
    print(f"    คลัง (stock.warehouse): {[(w['id'], w['code'], w['name']) for w in whs]}")

    # ---------- 3) field ของสินค้า ----------
    res = {}
    for model in ("product.template", "product.product", "product.supplierinfo", "stock.move.line", "stock.move"):
        try:
            fg = await rpc.call(model, "fields_get", [[], ["string", "type", "relation", "store"]], {})
            res[model] = {k: {"label": v.get("string"), "type": v.get("type"), "rel": v.get("relation")} for k, v in fg.items()}
        except Exception as e:  # noqa: BLE001
            res[model] = {"__error__": str(e)}
    out["fields"] = res
    print("\n[3] field ที่น่าจะเก็บค่าที่ทีมตั้งเอง (Class / LT / MOQ / active):")
    for model in ("product.template", "product.product", "product.supplierinfo"):
        hits = sorted(k for k in res.get(model, {}) if any(h in k.lower() for h in FIELD_HINTS))
        print(f"    {model}: {len(res.get(model, {}))} fields — ที่เข้าข่าย {len(hits)} ตัว")
        for k in hits[:40]:
            print(f"      {k:<34} {res[model][k]['type']:<12} {str(res[model][k]['label'])[:38]}")

    # ---------- 4) หา product จากรหัสตัวอย่าง ----------
    codes = [it["code"] for it in MASTER["items"]]
    invs = [it["inv_id"] for it in MASTER["items"]]
    prods = await rpc.search_read("product.product", ["|", ["ref_old_id", "in", codes], ["default_code", "in", invs]],
                                  [f for f in SAMPLE_FIELD_GUESSES], limit=500)
    out["sample_products"] = prods
    by_code = {p.get("ref_old_id"): p for p in prods if p.get("ref_old_id")}
    by_inv = {p.get("default_code"): p for p in prods if p.get("default_code")}
    print(f"\n[4] รหัสตัวอย่าง {len(codes)} ตัว → เจอใน Odoo {len(prods)} รายการ")
    missing = [c for c in codes if c not in by_code]
    if missing:
        print(f"    หาไม่เจอด้วย ref_old_id: {missing}")

    pid_of, ids = {}, []
    for it in MASTER["items"]:
        p = by_code.get(it["code"]) or by_inv.get(it["inv_id"])
        if p:
            pid_of[it["code"]] = p["id"]
            ids.append(p["id"])

    # supplierinfo (ผู้ขาย / LT / MOQ)
    if ids:
        si = await rpc.search_read("product.supplierinfo", [["product_id", "in", ids]],
                                   ["product_id", "partner_id", "delay", "min_qty", "price", "company_id"], limit=500)
        out["supplierinfo_by_product"] = si
        print(f"    product.supplierinfo ที่ผูกกับสินค้าตัวอย่าง: {len(si)} แถว (ตัวอย่าง 5)")
        for s in si[:5]:
            print(f"      {s['product_id'][1][:34]:<34} ผู้ขาย {str(s.get('partner_id') and s['partner_id'][1])[:22]:<22} delay={s.get('delay')} min_qty={s.get('min_qty')}")

    # ---------- 5) SOH ปัจจุบันของสินค้าตัวอย่าง (Inventory > Report > Stock on hand = stock.quant) ----------
    if ids:
        quants = await rpc.search_read("stock.quant",
                                       [["product_id", "in", ids], ["location_id.usage", "=", "internal"]],
                                       ["product_id", "location_id", "quantity", "reserved_quantity", "company_id"],
                                       limit=20000, order="id asc")
        out["sample_quants"] = quants
        print(f"\n[5] stock.quant ของสินค้าตัวอย่าง: {len(quants)} แถว")
        agg: dict = {}
        for q in quants:
            agg.setdefault(q["product_id"][0], 0.0)
            agg[q["product_id"][0]] += q.get("quantity") or 0.0
        print(f"    เทียบ SOH รวมทุก location: Odoo (วันนี้) กับไฟล์ Master (ณ {MASTER['asOf']})")
        print("    * ตัวเลขไม่ต้องตรงเป๊ะ เพราะคนละวัน — ดูแค่ว่า 'ระดับใกล้เคียงกันไหม' พอ")
        print(f"      {'รหัส':<18}{'Odoo':>12}{'Master':>12}{'ต่าง %':>9}  ชื่อ")
        for it in MASTER["items"]:
            pid = pid_of.get(it["code"])
            o = agg.get(pid, 0) if pid else None
            m = it.get("soh") or 0
            pct = (f"{(o - m) / m * 100:+.0f}%" if (o is not None and m) else "-")
            print(f"      {it['code']:<18}{(f'{o:,.0f}' if o is not None else '-'):>12}{m:>12,.0f}{pct:>9}  {it['name'][:26]}")

    # ---------- 6) การใช้ต่อเดือน: ลอง 3 นิยาม แล้วเทียบกับ Master ----------
    qty_field = "qty_done" if "qty_done" in res.get("stock.move.line", {}) else (
        "quantity" if "quantity" in res.get("stock.move.line", {}) else None)
    out["move_line_qty_field"] = qty_field
    print(f"\n[6] คำนวณ 'การใช้ต่อเดือน' จาก stock.move.line (ฟิลด์จำนวน = {qty_field})")
    if not ids or not qty_field:
        print("    ข้าม (ไม่มีสินค้าตัวอย่าง หรือหาฟิลด์จำนวนไม่เจอ)")
    else:
        DEFS = {
            "A_ออกจากสต็อกจริง": [["location_id.usage", "=", "internal"], ["location_dest_id.usage", "!=", "internal"]],
            "B_โอนภายใน(คลัง→สาขา)": [["location_id.usage", "=", "internal"], ["location_dest_id.usage", "=", "internal"]],
            "C_ไปหาลูกค้า": [["location_dest_id.usage", "=", "customer"]],
        }
        usage: dict = {k: {} for k in DEFS}
        for ym in MASTER["months"]:
            a, b = th_month_utc_range(ym)
            for key, extra in DEFS.items():
                dom = [["state", "=", "done"], ["product_id", "in", ids], ["date", ">=", a], ["date", "<", b]] + extra
                try:
                    g = await rpc.read_group("stock.move.line", dom, [qty_field], ["product_id"])
                except Exception as e:  # noqa: BLE001
                    print(f"    ! read_group ล้ม ({key} {ym}): {e}")
                    g = []
                for row in g:
                    pid = row["product_id"][0] if row.get("product_id") else None
                    if pid:
                        usage[key].setdefault(pid, {})[ym] = row.get(qty_field) or 0
            print(f"    ...{ym} เสร็จ")
        out["usage_candidates"] = {k: {str(p): v for p, v in d.items()} for k, d in usage.items()}

        print("\n    === เทียบยอดรวม 13 เดือน: Master กับแต่ละนิยาม ===")
        print(f"    {'รหัส':<14}{'Master':>12}{'A ออกจริง':>12}{'B โอนภายใน':>13}{'C ลูกค้า':>11}  ชื่อ")
        score = {k: [] for k in DEFS}
        for it in MASTER["items"]:
            pid = pid_of.get(it["code"])
            m = sum(it["u"])
            cells = []
            for k in DEFS:
                v = sum((usage[k].get(pid) or {}).values()) if pid else 0
                cells.append(v)
                if m > 0 and pid:
                    score[k].append(v / m)
            print(f"    {it['code']:<14}{m:>12,.0f}{cells[0]:>12,.0f}{cells[1]:>13,.0f}{cells[2]:>11,.0f}  {it['name'][:26]}")
        print("\n    === ดูรายเดือนของ 3 รหัสที่ใช้เยอะสุด (จังหวะขึ้นลงตรงกันไหม) ===")
        for it in MASTER["items"][:3]:
            pid = pid_of.get(it["code"])
            print(f"    {it['code']} — {it['name'][:40]}")
            print("      เดือน   " + "".join(f"{ym[2:]:>10}" for ym in MASTER["months"]))
            print("      Master  " + "".join(f"{v:>10,.0f}" for v in it["u"]))
            for k in DEFS:
                row = (usage[k].get(pid) or {}) if pid else {}
                print(f"      {k[:7]:<8}" + "".join(f"{row.get(ym, 0):>10,.0f}" for ym in MASTER["months"]))

        print("\n    อัตราส่วนเฉลี่ย (ยิ่งใกล้ 1.00 ยิ่งตรงกับที่ทีมใช้อยู่):")
        for k, arr in score.items():
            if arr:
                arr2 = sorted(arr)
                med = arr2[len(arr2) // 2]
                print(f"      {k:<26} เฉลี่ย {sum(arr)/len(arr):>6.2f}   มัธยฐาน {med:>6.2f}   (จาก {len(arr)} รหัส)")
        out["usage_score"] = {k: {"mean": (sum(v)/len(v) if v else None), "n": len(v)} for k, v in score.items()}

    # ---------- เขียนไฟล์ ----------
    (ROOT / "logs").mkdir(exist_ok=True)
    p = ROOT / "logs" / "odoo_master_discovery.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"\n[เสร็จ] เขียนผลเต็มไว้ที่ {p}")
    print("        ส่งไฟล์นี้กลับมาให้ Claude เพื่อออกแบบฟีเจอร์จริงต่อได้เลย")
    await session.close()


if __name__ == "__main__":
    asyncio.run(main())
