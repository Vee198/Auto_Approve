"""
export_po_dates.py — ดึง "วันที่คาดว่าของเข้า" ของ PO ที่ยังค้างส่งจริงจาก Odoo แล้วเขียนไฟล์ .csv
ให้ Demand Planning Dashboard (โปรเจกต์ dp) ลากเข้าเมนู "อัปเดตข้อมูล" → ช่อง "③ อัปเดตวันที่ PO จาก Odoo"

**วิธีที่ง่ายกว่า**: ถ้าเปิดโปรแกรมผ่าน RUN.bat อยู่แล้ว ไม่ต้องรันไฟล์นี้เลย — กดปุ่ม "📤 Export วันที่ PO"
ในหน้า Review UI ได้เลย (ทำงานเหมือนกันทุกอย่าง แค่ไม่ต้องเปิด browser ใหม่/พิมพ์คำสั่งเอง)

ไฟล์นี้มีไว้สำหรับรันแยกผ่าน command line (เช่น ตั้ง schedule ให้รันเองตอนกลางคืน) — READ-ONLY ล้วน
เรียกแค่ search_read / read (เมธอด read-only ของ Odoo) ไม่กดปุ่มใดๆ ไม่เปลี่ยน state ของเอกสารใดๆ ทั้งสิ้น
เหมือน check_po_dates.py ที่ตรวจสอบไปก่อนหน้านี้ (ตรรกะจริงอยู่ใน odoo/po_dates.py ใช้ร่วมกับปุ่มในหน้า UI)

วิธีรัน (ต้องปิดหน้าต่าง RUN.bat ก่อน ถ้ากำลังเปิดอยู่ — ใช้ profile Edge ร่วมกัน):

    cd C:\\Users\\vee.vs\\Desktop\\Project\\Auto_Approve_Odoo
    .\\.venv\\Scripts\\python.exe export_po_dates.py             # เฉพาะ PO ปีปัจจุบัน (ค่าเริ่มต้น)
    .\\.venv\\Scripts\\python.exe export_po_dates.py 2025        # เลือกปีเอง
    .\\.venv\\Scripts\\python.exe export_po_dates.py all         # ทุกปี (PO เก่าค้างจะโผล่มาด้วย)

ผลลัพธ์: ไฟล์ exports\\po_dates_YYYYMMDD_HHMMSS.csv — ลากไฟล์นี้ไปวางที่ช่อง "③ อัปเดตวันที่ PO จาก Odoo"
ในเมนู "อัปเดตข้อมูล" ของ dp ได้เลย (ไม่ต้องแก้ไฟล์ก่อน)
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import yaml

from odoo.po_dates import build_po_dates_export, current_year
from odoo.session import OdooSession

ROOT = Path(__file__).parent


def _arg_year() -> int | None:
    """อ่านปีจาก command line — ไม่ใส่ = ปีปัจจุบัน, 'all' = ทุกปี"""
    arg = sys.argv[1].strip().lower() if len(sys.argv) > 1 else ""
    if arg in ("all", "ทั้งหมด"):
        return None
    if arg.isdigit():
        return int(arg)
    return current_year()


async def main() -> None:
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8")) or {}
    odoo_url = cfg.get("odoo_url", "https://odoo.slc-group.com")
    companies = cfg.get("companies") or [int(cfg.get("company_id", 1))]

    session = OdooSession(odoo_url, ROOT / "profile", headless=False, browser=str(cfg.get("browser", "auto")))
    print("[export] เปิด browser (ใช้ profile เดิม — ถ้าเคย login ผ่าน RUN.bat แล้วไม่ต้อง login ใหม่) …")
    await session.start()
    await session.ensure_login()
    assert session.rpc and session.uid
    session.rpc.company_ids = companies
    print(f"[export] login เป็น uid={session.uid} {session.user_name}\n")

    year = _arg_year()
    print(f"[export] กำลังดึงบรรทัด PO ที่ยังค้างส่ง (state=purchase, ยังไม่รับของ) — "
          f"{f'เฉพาะ PO ปี {year}' if year else 'ทุกปี'} …")
    po_cfg = cfg.get("po_dates") or {}
    only_co = [int(c) for c in (po_cfg.get("companies") or [])] or None
    if only_co:
        print(f"[export] เฉพาะบริษัท id {only_co} (ตั้งที่ config.yaml -> po_dates.companies)")
    res = await build_po_dates_export(session.rpc, ROOT / "exports", year, False, only_co)

    if not res["path"]:
        print("[export] ไม่มีบรรทัด PO ค้างส่งเลย — ไม่ต้องเขียนไฟล์")
    else:
        print(f"\n[export] พบ {res['lines']} บรรทัด → รวมได้ {res['codes']} รหัสสินค้า")
        if res["skipped_no_code"] or res["skipped_no_eta"]:
            print(f"  ⚠ ข้าม {res['skipped_no_code']} บรรทัด (ไม่มีรหัส SLC-MASTER-INV / ref_old_id), "
                  f"{res['skipped_no_eta']} บรรทัด (ไม่มีวันที่คาดว่าของเข้า)")
        print(f"[export] เขียนไฟล์แล้วที่ {res['path']}")
        print(f"[export] ในจำนวนนี้ {res['late']} รหัสมีวันที่คาดว่าของเข้าเลยวันนี้ไปแล้ว (เกินกำหนดส่ง)")
        print("[export] ลากไฟล์นี้ไปวางที่เมนู \"อัปเดตข้อมูล\" ช่อง \"③ อัปเดตวันที่ PO จาก Odoo\" ในเว็บ dp ได้เลย")
    print("[export] ไม่มีการแก้ไข/กดอะไรใน Odoo ทั้งสิ้น (read-only)")

    await session.close()


if __name__ == "__main__":
    asyncio.run(main())
