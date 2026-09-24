"""
check_po_dates.py — สคริปต์ตรวจสอบ (READ-ONLY) เตรียมทำฟีเจอร์ "ดึงวันที่ส่งของ PO จาก Odoo"
ให้ Demand Planning Dashboard (โปรเจกต์ dp)

ไม่กดปุ่มอะไรใน Odoo ทั้งสิ้น ไม่เปลี่ยน state ของเอกสารใดๆ — เรียกแค่ fields_get / search_read / read
(เมธอด read-only ของ Odoo) เพื่อหา:
  1) ชื่อ field ที่เก็บ "วันที่ของควรมาส่ง" (Scheduled Date) ของ PO แต่ละบรรทัด — คาดว่าคือ date_planned
     แต่ยังไม่เคยตรวจสอบจริงกับระบบของ SLC (custom approval flow อาจเพิ่ม/เปลี่ยนชื่อ field)
  2) field ที่เก็บ "รหัสสินค้า" ของ product.product ใน Odoo แล้วลองเทียบกับตัวอย่างรหัสที่ใช้ใน
     Demand Planning Dashboard (ทั้งแบบ SLC-MASTER-INV และ New Inventory ID) ว่าตรงกันไหม

วิธีรัน (ต้องปิดหน้าต่าง Auto_Approve_Odoo/RUN.bat ก่อน ถ้ากำลังเปิดอยู่ — ใช้ profile Edge ร่วมกัน
เปิดพร้อมกัน 2 ตัวจะ error เพราะ Playwright ล็อก profile ไว้):

    cd C:\\Users\\vee.vs\\Desktop\\Project\\Auto_Approve_Odoo
    .\\.venv\\Scripts\\python.exe check_po_dates.py

ผลลัพธ์จะพิมพ์ในหน้าต่างดำ และเขียนไฟล์เต็มไว้ที่ logs\\po_date_check.json — ส่งไฟล์นั้น
(หรือแคปข้อความในหน้าต่างดำ) กลับมาให้ Claude อ่านต่อเพื่อออกแบบฟีเจอร์จริงได้เลย
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import yaml

from odoo.session import OdooSession

ROOT = Path(__file__).parent

# รหัสสินค้าตัวอย่างจาก Demand Planning Dashboard เอาไว้เทียบว่า Odoo เก็บรหัสแบบเดียวกันไหม
KNOWN_DP_CODES_SAMPLE = ["IN000000577", "IN000002160", "IN000002462", "IN000000329", "IN000000356"]  # SLC-MASTER-INV
KNOWN_DP_INV_ID_SAMPLE = ["FM3-79-M02130-03", "FM1-79-A49010-04", "FM2-79-C25002-04", "FM2-79-C25001-04"]  # New Inventory ID


async def main() -> None:
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8")) or {}
    odoo_url = cfg.get("odoo_url", "https://odoo.slc-group.com")
    companies = cfg.get("companies") or [int(cfg.get("company_id", 1))]

    session = OdooSession(odoo_url, ROOT / "profile", headless=False, browser=str(cfg.get("browser", "auto")))
    print("[check] เปิด browser (ใช้ profile เดิม — ถ้าเคย login ผ่าน RUN.bat แล้วไม่ต้อง login ใหม่) …")
    await session.start()
    await session.ensure_login()
    assert session.rpc and session.uid
    session.rpc.company_ids = companies
    print(f"[check] login เป็น uid={session.uid} {session.user_name}\n")

    out: dict = {}

    # 1) field ที่เกี่ยวกับวันที่ใน purchase.order.line (บรรทัดสินค้าใน PO)
    print("=== 1) field ที่มีคำว่า date/plan ใน purchase.order.line ===")
    pol_fields = await session.rpc.call("purchase.order.line", "fields_get", [], {"attributes": ["string", "type"]})
    pol_date_fields = {k: v for k, v in pol_fields.items() if "date" in k.lower() or "plan" in k.lower()}
    for k, v in sorted(pol_date_fields.items()):
        print(f"  {k:28s} ({v.get('type'):10s})  {v.get('string')}")
    out["po_line_date_fields"] = {k: {"type": v.get("type"), "label": v.get("string")} for k, v in pol_date_fields.items()}

    # 2) field ที่เกี่ยวกับวันที่ใน purchase.order (หัวใบ)
    print("\n=== 2) field ที่มีคำว่า date/plan ใน purchase.order (หัวใบ) ===")
    po_fields = await session.rpc.call("purchase.order", "fields_get", [], {"attributes": ["string", "type"]})
    po_date_fields = {k: v for k, v in po_fields.items() if "date" in k.lower() or "plan" in k.lower()}
    for k, v in sorted(po_date_fields.items()):
        print(f"  {k:28s} ({v.get('type'):10s})  {v.get('string')}")
    out["po_header_date_fields"] = {k: {"type": v.get("type"), "label": v.get("string")} for k, v in po_date_fields.items()}

    # 3) ตัวอย่าง PO ที่ "ยืนยันแล้ว" (state=purchase คือสั่งจริงแล้ว รอของเข้า) 5 ใบล่าสุด พร้อมทุก field วันที่ที่เจอ
    print("\n=== 3) ตัวอย่าง PO ที่ยืนยันแล้ว (state=purchase) 5 ใบล่าสุด — เทียบ field วันที่ ===")
    header_date_keys = list(po_date_fields.keys())
    pos = await session.rpc.search_read(
        "purchase.order",
        [["state", "=", "purchase"], ["company_id", "in", companies]],
        ["name", "state", "partner_id", "date_order"] + header_date_keys,
        limit=5, order="date_order desc")
    out["sample_confirmed_pos"] = pos
    for p in pos:
        extra = "  ".join(f"{k}={p.get(k)}" for k in header_date_keys)
        print(f"  {p['name']}  vendor={p.get('partner_id')}  date_order={p.get('date_order')}  {extra}")

    if pos:
        po_ids = [p["id"] for p in pos]
        line_date_keys = list(pol_date_fields.keys())
        lines = await session.rpc.search_read(
            "purchase.order.line", [["order_id", "in", po_ids]],
            ["order_id", "product_id", "product_qty"] + line_date_keys, limit=40)
        out["sample_po_lines"] = lines
        print("\n  รายการสินค้าในใบตัวอย่าง (พร้อมวันที่ต่อบรรทัดที่เจอ):")
        for l in lines[:20]:
            extra = "  ".join(f"{k}={l.get(k)}" for k in line_date_keys)
            print(f"    order={l['order_id']}  product={l.get('product_id')}  qty={l.get('product_qty')}  {extra}")
    else:
        print("  (ไม่เจอ PO ที่ state=purchase เลย ในบริษัทที่ตั้งไว้ — ลองเช็ค companies ใน config.yaml)")

    # 4) field รหัสสินค้าใน Odoo (product.product) + ลองเทียบกับตัวอย่างรหัสจาก dp
    print("\n=== 4) field รหัสสินค้าใน Odoo (product.product) เทียบกับ SKU code ใน dp ===")
    prod_fields = await session.rpc.call("product.product", "fields_get", [], {"attributes": ["string", "type"]})
    code_fields = {k: v for k, v in prod_fields.items()
                   if any(s in k.lower() for s in ["code", "ref", "master", "inv", "barcode"])}
    print("  field ที่น่าจะเป็นรหัสสินค้า:")
    for k, v in sorted(code_fields.items()):
        print(f"    {k:24s} ({v.get('type')})  {v.get('string')}")
    out["product_code_fields"] = {k: {"type": v.get("type"), "label": v.get("string")} for k, v in code_fields.items()}

    sample_codes = KNOWN_DP_CODES_SAMPLE + KNOWN_DP_INV_ID_SAMPLE
    match_results: dict = {}
    for field in ["default_code"] + [k for k in code_fields if k != "default_code"]:
        try:
            found = await session.rpc.search_read("product.product", [[field, "in", sample_codes]],
                                                   ["id", field, "name"], limit=20)
        except Exception as e:  # noqa: BLE001 — field อาจ compute ไม่ได้ผ่าน search, ข้ามไปเฉยๆ
            print(f"  (ข้าม {field}: {str(e).splitlines()[0][:120]})")
            continue
        print(f"  ค้นด้วย {field}: เจอ {len(found)}/{len(sample_codes)} รายการตัวอย่าง")
        for f in found:
            print(f"    {f.get(field)}  →  {f.get('name')}")
        match_results[field] = found
    out["code_field_matches"] = match_results

    (ROOT / "logs").mkdir(exist_ok=True)
    report_path = ROOT / "logs" / "po_date_check.json"
    report_path.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"\n[check] เขียนรายงานเต็มไว้ที่ {report_path}")
    print("[check] ส่งไฟล์นี้ (หรือแคปข้อความด้านบน) กลับมาให้ Claude อ่านต่อได้เลย ไม่มีการแก้ไข/กดอะไรใน Odoo ทั้งสิ้น")

    await session.close()


if __name__ == "__main__":
    asyncio.run(main())
