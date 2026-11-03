"""
ghost_po_report.py — รายงาน "PO ผี" (ขยะที่ค้างวนในระบบ) จาก Odoo แล้วเขียนไฟล์ .csv ให้ทีมไล่เคลียร์

เจ้าของแจ้ง 03/11/2026: PO ที่ Cancel ไปแล้วยังค้างวนเวียน ทำให้ตัวเลข "PO ค้างรับ" เพี้ยน
ไฟล์นี้ **อ่านอย่างเดียว ไม่กดยกเลิกอะไรใน Odoo** — การลบขยะต้องให้คนดูแล้วกดเอง (ตรรกะอยู่ใน odoo/ghost_po.py)

วิธีรัน (ปิดหน้าต่าง RUN.bat ก่อน ถ้าเปิดอยู่ — ใช้ profile Edge ร่วมกัน):

    cd C:\\Users\\user\\Desktop\\SLC\\vee_Backup\\Project\\Auto_Approve_Odoo\\Auto_Approve
    .\\.venv\\Scripts\\python.exe ghost_po_report.py            # เกณฑ์ "ค้างเก่า" 6 เดือน (ค่าเริ่มต้น)
    .\\.venv\\Scripts\\python.exe ghost_po_report.py 12          # เปลี่ยนเกณฑ์เป็น 12 เดือน

ผลลัพธ์: exports\\ghost_po_YYYYMMDD_HHMMSS.csv — เปิดด้วย Excel แล้วไล่เคลียร์ตามคอลัมน์ kind_th
  cancelled = เข้า Odoo › Inventory › ใบรับของใบนั้น แล้วกด Cancel (นี่คือตัวที่ทำให้ตัวเลขเพี้ยน)
  orphan    = ปิดบรรทัด/ใบ PO ที่รับไม่ครบและจะไม่มีของมาแล้ว (dp ไม่นับให้อยู่แล้ว)
  stale     = ต้องให้คนตัดสิน ของจริงหรือของลืม — ระบบไม่ตัดให้เอง
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import yaml

from odoo.ghost_po import KIND_TH, fetch_ghosts, write_csv
from odoo.session import OdooSession

ROOT = Path(__file__).parent


def _arg_months() -> int:
    arg = sys.argv[1].strip() if len(sys.argv) > 1 else ""
    return int(arg) if arg.isdigit() else 6


async def main() -> None:
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8")) or {}
    odoo_url = cfg.get("odoo_url", "https://odoo.slc-group.com")
    companies = cfg.get("companies") or [int(cfg.get("company_id", 1))]
    po_cfg = cfg.get("po_dates") or {}
    only_co = [int(c) for c in (po_cfg.get("companies") or [])] or None

    session = OdooSession(odoo_url, ROOT / "profile", headless=False, browser=str(cfg.get("browser", "auto")))
    print("[ghost] เปิด browser (ใช้ profile เดิม — ถ้าเคย login ผ่าน RUN.bat แล้วไม่ต้อง login ใหม่) …")
    await session.start()
    await session.ensure_login()
    assert session.rpc and session.uid
    session.rpc.company_ids = companies
    print(f"[ghost] login เป็น uid={session.uid} {session.user_name}")
    if only_co:
        print(f"[ghost] เฉพาะบริษัท id {only_co} (ตั้งที่ config.yaml -> po_dates.companies)")

    months = _arg_months()
    print(f"[ghost] กำลังไล่ดูใบรับที่ยังเปิด + บรรทัด PO ที่รับไม่ครบ · เกณฑ์ 'ค้างเก่า' = {months} เดือน …")
    res = await fetch_ghosts(session.rpc, only_co, stale_months=months)
    chk, summary = res["checked"], res["summary"]
    print(f"[ghost] ตรวจใบรับที่ยังเปิด {chk['open_moves']:,} รายการ · บรรทัด PO ที่ยืนยันแล้ว {chk['po_lines']:,} บรรทัด")

    if not res["rows"]:
        print("[ghost] ✅ ไม่พบ PO ผีเลย — ตัวเลข PO ค้างรับเชื่อถือได้")
    else:
        print("\n[ghost] สรุปขยะที่เจอ")
        for kind in ("cancelled", "orphan", "stale"):
            s = summary.get(kind)
            if not s:
                continue
            print(f"  {kind:10s} {s['lines']:>6,} บรรทัด · {s['pos']:>4,} ใบ PO · รวม {s['qty']:>12,.0f} หน่วย  — {KIND_TH[kind]}")
        print("\n[ghost] 10 ใบที่ค้างนานที่สุด")
        for r in res["rows"][:10]:
            print(f"  {r['kind']:10s} {r['po']:<16s} {str(r['po_state']):<10s} "
                  f"{(r['code'] or r['inv_id'] or '—'):<22s} {r['qty']:>10,.0f}  "
                  f"สั่ง {r['order_date'] or '—'} ({r['age_days'] or 0:,} วัน)")
        path = write_csv(res, ROOT / "exports")
        print(f"\n[ghost] เขียนไฟล์แล้วที่ {path}")
        print("[ghost] ไล่เคลียร์ตามคอลัมน์ kind_th — 'cancelled' สำคัญสุด (ทำให้ PO ค้างเพี้ยนมากที่สุด)")

    print("[ghost] ไม่มีการแก้ไข/กดอะไรใน Odoo ทั้งสิ้น (read-only)")
    await session.close()


if __name__ == "__main__":
    asyncio.run(main())
