"""
diag_usage.py — ตรวจว่า "ยอดใช้" ของ dp ตรงกับ Product Moves ใน Odoo ไหม (อ่านอย่างเดียว)

เจ้าของแจ้ง 6 พ.ย. 2569: Nabota Botox 200U (FGP-83-N03001-02, Lumie) ใน Product Moves ใช้ ~460 unit/วัน (ต.ค.)
แต่ dp บอกเฉลี่ย 86 unit/วัน — ต้องรู้ก่อนว่าส่วนต่างไปอยู่ไหน ก่อนแก้นิยามยอดใช้ของทั้งระบบ

dp นับยอดใช้ = stock.move.line ที่ state=done · ปลายทาง (location_dest_id) usage = 'customer' · company ของบริษัทนั้น
              · จำนวน = qty_done ตามหน่วยของบรรทัด (ยังไม่แปลงหน่วย)
สคริปต์นี้ดึง "ทุก" การเคลื่อนไหวที่ done ของรหัสที่ระบุ แล้วแยกตาม เดือน × บริษัท × ต้นทาง → ปลายทาง × หน่วย
บอกด้วยว่าแถวไหน dp นับ / ไม่นับ และแปลงเป็นหน่วยหลักของสินค้าให้ด้วย

วิธีรัน (ปิดหน้าต่าง RUN.bat ก่อน — ใช้ profile Edge ร่วมกัน):

    cd C:\\Users\\user\\Desktop\\SLC\\vee_Backup\\Project\\Auto_Approve_Odoo\\Auto_Approve
    .\\.venv\\Scripts\\python.exe diag_usage.py                       # FGP-83-N03001-02 ย้อน 3 เดือน
    .\\.venv\\Scripts\\python.exe diag_usage.py FGP-83-N03001-02 6    # ระบุรหัส + จำนวนเดือน

ผลลัพธ์: แสดงสรุปบนจอ + exports\\diag_usage_<รหัส>_YYYYMMDD_HHMMSS.csv (ส่งไฟล์นี้หรือภาพหน้าจอให้ Claude)
ไม่มีการแก้ไข/กดอะไรใน Odoo ทั้งสิ้น
"""
from __future__ import annotations

import asyncio
import csv
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from odoo.master_sync import DP_COMPANY
from odoo.session import OdooSession

ROOT = Path(__file__).parent
TH = timezone(timedelta(hours=7))
PAGE = 2000


def _args() -> tuple[str, int]:
    code = sys.argv[1].strip() if len(sys.argv) > 1 and sys.argv[1].strip() else "FGP-83-N03001-02"
    m = sys.argv[2].strip() if len(sys.argv) > 2 else ""
    return code, int(m) if m.isdigit() else 3


def _m2o(v):
    return (v[0], v[1]) if isinstance(v, (list, tuple)) and v else (None, "")


async def main() -> None:
    code, months = _args()
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8")) or {}
    odoo_url = cfg.get("odoo_url", "https://odoo.slc-group.com")
    companies = cfg.get("companies") or [int(cfg.get("company_id", 1))]

    session = OdooSession(odoo_url, ROOT / "profile", headless=False, browser=str(cfg.get("browser", "auto")))
    print("[diag] เปิด browser (ใช้ profile เดิม) …")
    await session.start()
    await session.ensure_login()
    rpc = session.rpc
    assert rpc and session.uid
    rpc.company_ids = companies
    print(f"[diag] login uid={session.uid} · บริษัทที่เห็น {companies}")

    # ---- 1) หาสินค้า (รหัสเดียวกันอาจมีหลายบริษัท) ----
    prods = await rpc.search_read("product.product",
                                  ["|", ["ref_old_id", "=", code], ["default_code", "=", code]],
                                  ["id", "display_name", "uom_id", "company_id", "default_code", "ref_old_id"], limit=50)
    if not prods:
        print(f"[diag] ❌ ไม่พบสินค้ารหัส {code}")
        await session.close()
        return
    pids = [p["id"] for p in prods]
    for p in prods:
        print(f"[diag] สินค้า id={p['id']} {p['display_name']} · หน่วยหลัก {_m2o(p['uom_id'])[1]} · บริษัท {_m2o(p.get('company_id'))[1] or '(ทุกบริษัท)'}")
    puom = {p["id"]: _m2o(p["uom_id"])[0] for p in prods}

    # ---- 2) ดึง move line ที่ done ทั้งหมดของสินค้าในช่วง (keyset ตาม id) ----
    now = datetime.now(TH)
    y, m = now.year, now.month - (months - 1)
    while m <= 0:
        y, m = y - 1, m + 12
    start = datetime(y, m, 1, tzinfo=TH).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    lines, last = [], 0
    while True:
        part = await rpc.search_read("stock.move.line",
                                     [["product_id", "in", pids], ["state", "=", "done"], ["date", ">=", start], ["id", ">", last]],
                                     ["id", "date", "qty_done", "product_uom_id", "product_id", "company_id",
                                      "location_id", "location_dest_id", "reference", "picking_id", "move_id"],
                                     limit=PAGE, order="id asc")
        lines += part
        if len(part) < PAGE:
            break
        last = part[-1]["id"]
    print(f"[diag] move line ที่ done ตั้งแต่ {y}-{m:02d}: {len(lines):,} บรรทัด")

    # ---- 3) ข้อมูลประกอบ: usage ของ location + factor ของหน่วย ----
    loc_ids = sorted({_m2o(l["location_id"])[0] for l in lines} | {_m2o(l["location_dest_id"])[0] for l in lines} - {None})
    locs = {}
    for i in range(0, len(loc_ids), 200):
        for r in await rpc.read("stock.location", loc_ids[i:i + 200], ["complete_name", "usage"]):
            locs[r["id"]] = r
    uom_ids = sorted({_m2o(l["product_uom_id"])[0] for l in lines} | set(puom.values()) - {None})
    uoms = {r["id"]: r for r in await rpc.read("uom.uom", uom_ids, ["name", "factor"])} if uom_ids else {}

    # ---- 3b) ซื้อขายระหว่างกัน (6 พ.ย. 2569): SO แนบ / คู่ค้าในเครือ → บอทไม่นับ (ดู master_sync.usage_exclusion) ----
    from odoo.master_sync import USAGE_EXCL_CFG
    pick_ids = sorted({_m2o(l.get("picking_id"))[0] for l in lines} - {None})
    move_ids = sorted({_m2o(l.get("move_id"))[0] for l in lines} - {None})
    picks, sale_line = {}, {}
    for i in range(0, len(pick_ids), 200):
        try:
            for r in await rpc.read("stock.picking", pick_ids[i:i + 200], ["partner_id", "origin", "sale_id"]):
                picks[r["id"]] = r
        except Exception:  # noqa: BLE001
            for r in await rpc.read("stock.picking", pick_ids[i:i + 200], ["partner_id", "origin"]):
                picks[r["id"]] = r
    for i in range(0, len(move_ids), 200):
        try:
            for r in await rpc.read("stock.move", move_ids[i:i + 200], ["sale_line_id"]):
                sale_line[r["id"]] = r.get("sale_line_id")
        except Exception:  # noqa: BLE001
            break
    ic_ids: set[int] = set()
    for c in await rpc.search_read("res.company", [], ["partner_id"], limit=100):
        if _m2o(c.get("partner_id"))[0]:
            ic_ids.add(_m2o(c["partner_id"])[0])
    nm = USAGE_EXCL_CFG.get("name") or "lumie"
    dom = [["id", "child_of", sorted(ic_ids)]] if ic_ids else []
    dom = (["|"] + dom + [["name", "ilike", nm]]) if dom else [["name", "ilike", nm]]
    for r in await rpc.search_read("res.partner", dom, ["id"], limit=2000):
        ic_ids.add(r["id"])

    def excl_reason(l):
        pk = picks.get(_m2o(l.get("picking_id"))[0]) or {}
        if sale_line.get(_m2o(l.get("move_id"))[0]) or _m2o(pk.get("sale_id"))[0]:
            return "SO แนบ"
        if _m2o(pk.get("partner_id"))[0] in ic_ids:
            return "คู่ค้าในเครือ"
        return ""

    def to_base(q, line_uom, pid):
        a, b = uoms.get(line_uom), uoms.get(puom.get(pid))
        if not a or not b or not a.get("factor") or not b.get("factor"):
            return q
        return q * b["factor"] / a["factor"]          # Odoo: qty_base = qty / line.factor * base.factor

    # ---- 4) รวมกลุ่ม ----
    groups: dict[tuple, dict] = {}
    for l in lines:
        d = datetime.strptime(l["date"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).astimezone(TH)
        cid, cname = _m2o(l.get("company_id"))
        sid, did = _m2o(l["location_id"])[0], _m2o(l["location_dest_id"])[0]
        s, t = locs.get(sid, {}), locs.get(did, {})
        uid_, uname = _m2o(l["product_uom_id"])
        why = excl_reason(l) if t.get("usage") == "customer" else ""
        counted = (t.get("usage") == "customer") and (cid in DP_COMPANY) and not why
        k = (d.strftime("%Y-%m"), cname, s.get("usage", "?"), s.get("complete_name", "?"),
             t.get("usage", "?"), t.get("complete_name", "?"), uname, "นับ" if counted else ("ตัด:" + why if why else "ไม่นับ"))
        g = groups.setdefault(k, {"n": 0, "qty": 0.0, "base": 0.0, "ref": l.get("reference") or "", "days": set()})
        g["n"] += 1
        g["qty"] += l.get("qty_done") or 0
        g["base"] += to_base(l.get("qty_done") or 0, uid_, l["product_id"][0])
        g["days"].add(d.date())

    # ---- 5) สรุปบนจอ ----
    print("\n[diag] สรุปต่อเดือน (หน่วยหลักของสินค้า)")
    by_m: dict[str, dict] = {}
    for k, g in groups.items():
        x = by_m.setdefault(k[0], {"dp": 0.0, "dp_raw": 0.0, "out_cust": 0.0, "consume": 0.0, "internal": 0.0, "in": 0.0})
        su, du = k[2], k[4]
        if k[7] == "นับ":
            x["dp"] += g["base"]
            x["dp_raw"] += g["qty"]
        if du == "customer":
            x["out_cust"] += g["base"]
            if str(k[7]).startswith("ตัด:"):
                x["interco"] = x.get("interco", 0.0) + g["base"]
        elif su == "internal" and du not in ("internal", "transit"):
            x["consume"] += g["base"]
        elif su == "internal" and du in ("internal", "transit"):
            x["internal"] += g["base"]
        elif du == "internal":
            x["in"] += g["base"]
    print("  (คอลัมน์ 'ตัดซื้อขายกัน' = ออกไปลูกค้าแต่มี SO แนบ / คู่ค้าในเครือ → บอทไม่นับ)")
    print(f"  {'เดือน':8s} {'dp นับ(ดิบ)':>12s} {'dp นับ(แปลงหน่วย)':>18s} {'→ลูกค้าทุกบ.':>13s} {'ตัด/ใช้ภายใน':>13s} {'โอนภายใน':>12s} {'รับเข้า':>10s} {'ตัดซื้อขายกัน':>14s}")
    for ym in sorted(by_m):
        x = by_m[ym]
        print(f"  {ym:8s} {x['dp_raw']:>12,.0f} {x['dp']:>18,.0f} {x['out_cust']:>13,.0f} {x['consume']:>13,.0f} {x['internal']:>12,.0f} {x['in']:>10,.0f} {x.get('interco', 0):>14,.0f}")

    print("\n[diag] รายละเอียด (เรียงตามเดือน แล้วจำนวนมาก→น้อย) — 'ไม่นับ' ที่ตัวเลขใหญ่คือจุดที่ต้องดู")
    rows = sorted(groups.items(), key=lambda kv: (kv[0][0], -kv[1]["base"]))
    for k, g in rows[:80]:
        print(f"  {k[0]} {k[7]:14s} {k[1][:18]:18s} {k[2]:>9s}:{k[3][:28]:28s} → {k[4]:>9s}:{k[5][:28]:28s} "
              f"{k[6]:>8s} {g['qty']:>9,.0f} = {g['base']:>9,.0f} หน่วยหลัก ({g['n']} บรรทัด · เช่น {g['ref']})")

    out = ROOT / "exports" / f"diag_usage_{code}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    out.parent.mkdir(exist_ok=True)
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["month", "company", "src_usage", "src", "dst_usage", "dst", "line_uom", "dp_counts",
                    "lines", "days", "qty_line_uom", "qty_base_uom", "sample_ref"])
        for k, g in rows:
            w.writerow([*k, g["n"], len(g["days"]), round(g["qty"], 3), round(g["base"], 3), g["ref"]])
    print(f"\n[diag] เขียนไฟล์แล้วที่ {out}")
    print("[diag] ไม่มีการแก้ไข/กดอะไรใน Odoo ทั้งสิ้น (read-only)")
    await session.close()


if __name__ == "__main__":
    asyncio.run(main())
