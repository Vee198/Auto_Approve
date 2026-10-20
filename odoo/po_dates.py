"""
odoo/po_dates.py — แกนกลางของฟีเจอร์ "ดูสถานะ PO ค้างรับ / ดึงวันที่ส่งของ PO ให้ Demand Planning Dashboard (dp)"

ใช้ร่วมกัน 3 ทาง:
  1) แท็บ "📦 PO ค้างรับ" ใน Review UI (ui/server.py: GET /api/po_dates) — ดูรายละเอียดทีละบรรทัดสดจาก Odoo
  2) ปุ่ม "📤 Export CSV ให้ dp" ในแท็บเดียวกัน (POST /api/export_po_dates) — สร้างไฟล์ให้ลากเข้า dp
  3) export_po_dates.py ที่ root โปรเจกต์ — รันเดี่ยวผ่าน CLI (เปิด browser/login เอง, ทางเลือกสำรอง)

READ-ONLY ล้วน — เรียกแค่ search_read / read (เมธอด read-only ของ Odoo) เท่านั้น ไม่กดปุ่มใดๆ ไม่เปลี่ยน state
ของเอกสารใดๆ ใน Odoo ทั้งสิ้น

อาศัยผลตรวจสอบจาก check_po_dates.py (logs/po_date_check.json) ที่ยืนยันแล้วว่า:
  - purchase.order.line.date_planned  = วันที่ Odoo คาดว่าของจะเข้า (Expected Arrival) ต่อบรรทัด
  - purchase.order.line.date_done     = วันที่รับของจริง (Effective Date)
    ⚠ 15/10/2026: **ใช้ตัดสินว่า "รับแล้ว" ไม่ได้** — PO2604-0425 รับครบ 2 ใบ (REC/EKW-WHS-2607-0006 + backorder -0039
    สถานะ Done ทั้งคู่) แต่บรรทัดยังโผล่ในแท็บ PO ค้างรับ = date_done ของบรรทัดไม่ถูกเติมเมื่อรับผ่านใบรับ/backorder
    → ตอนนี้ "ค้างรับ" = บรรทัดที่ยังมี **stock.move ขาเข้าที่ยังไม่ Done/Cancel** (move_ids.state) — ตัวเดียวกับที่ทำให้
      ปุ่ม Receipt ของ PO ยังมีใบรับเปิดอยู่ · จำนวนที่โชว์ = product_qty − qty_received (ยอดที่ยังไม่ได้รับจริง)
  - product.product.ref_old_id        = รหัสสินค้าแบบ SLC-MASTER-INV — ตรงกับ items.code ของ dp เป๊ะ
"""
from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path

TH_TZ = timezone(timedelta(hours=7))  # เครื่องผู้ใช้ไม่มี tzdata (ดู CLAUDE.md) ห้ามใช้ ZoneInfo


def _num(x) -> float | int:
    """จำนวนเต็มคืน int (CSV/dp เห็น 80 ไม่ใช่ 80.0 เหมือนเดิม) · มีเศษคืน float"""
    x = float(x or 0)
    return int(x) if x.is_integer() else round(x, 4)


def _today_str() -> str:
    return datetime.now(TH_TZ).strftime("%Y-%m-%d")


def current_year() -> int:
    """ปีปัจจุบัน (เวลาไทย) — ใช้เป็นค่าเริ่มต้นของตัวกรองปีทุกที่"""
    return datetime.now(TH_TZ).year


def is_expense_code(code: str) -> bool:
    """
    รหัสสินค้าขึ้นต้นด้วย EX = รายการ "ค่าใช้จ่าย" ใน Odoo (Miscellaneous, Ad. Media, IT Equipment Repair,
    Building Improvements, Furniture & Fixtures ฯลฯ) ไม่ใช่สินค้าคงคลัง — ไม่เกี่ยวกับทีม Demand Planning
    เจ้าของสั่งกรองออกทุกที่เมื่อ 04/09/2026 (default ซ่อน แต่ยังเปิดดูได้ถ้าอยาก)
    """
    return str(code or "").strip().upper().startswith("EX")


def filter_companies(rows: list[dict], company_ids: list[int] | None) -> tuple[list[dict], int]:
    """
    เก็บเฉพาะบรรทัดของบริษัทที่ระบุ (company_ids=None หรือ [] = ทุกบริษัท) — คืน (บรรทัดที่เหลือ, จำนวนที่ซ่อน)
    เจ้าของสั่ง 04/09/2026 ให้ default เหลือแค่ Aesthetic Answer (id 1) เพราะ Lumie House (id 9)
    ไม่เกี่ยวกับทีม Demand Planning — ตั้งค่าได้ที่ config.yaml → po_dates.companies (ไม่ต้องแก้โค้ด)
    """
    if not company_ids:
        return list(rows), 0
    ids = {int(c) for c in company_ids}
    kept = [r for r in rows if r.get("company_id") in ids]
    return kept, len(rows) - len(kept)


def companies_in(rows: list[dict]) -> list[dict]:
    """สรุปบริษัทที่มีอยู่ในข้อมูลดิบ [{id, name, n}] — ใช้สร้าง dropdown ในหน้า UI"""
    seen: dict[int, dict] = {}
    for r in rows:
        cid = r.get("company_id")
        if cid is None:
            continue
        cur = seen.setdefault(cid, {"id": cid, "name": r.get("company") or str(cid), "n": 0})
        cur["n"] += 1
    return sorted(seen.values(), key=lambda c: c["id"])


def filter_ex(rows: list[dict], include_ex: bool = False) -> tuple[list[dict], int]:
    """คัดบรรทัดรหัส EX ออก — คืน (บรรทัดที่เหลือ, จำนวนที่ซ่อน)  include_ex=True = ไม่กรอง"""
    if include_ex:
        return list(rows), 0
    kept = [r for r in rows if not r.get("is_ex")]
    return kept, len(rows) - len(kept)


async def fetch_outstanding_po_lines(rpc, year: int | None = None) -> list[dict]:
    """
    ดึงบรรทัด PO ที่ "ยืนยันแล้ว" (state=purchase) และ "ยังมีใบรับเปิดอยู่" (move_ids.state ไม่ใช่ done/cancel) จาก Odoo
    พร้อมรายละเอียดครบต่อบรรทัด — ใช้แสดงในแท็บ "📦 PO ค้างรับ" ของ Review UI

    year: กรองเฉพาะ PO ที่ "วันที่สั่ง" (order_id.date_order) อยู่ในปีนั้น (None = ทุกปี)
      เจ้าของขอให้ default เป็นปีปัจจุบัน (3 ก.ย. 2569) เพราะใน Odoo มี PO เก่าค้างจากปีก่อนๆ
      ที่ไม่เคยถูกปิด ถ้าโชว์หมดทีมจัดซื้อ/ทีม Demand Planning จะตกใจโดยไม่จำเป็น
      (เลข PO ของที่นี่เข้ารหัสปีอยู่แล้ว เช่น PO2609-0001 = ปี 2026 เดือน 09 → กรองด้วยวันที่สั่งได้ผลตรงกัน)

    คืน list เรียงตาม eta (เร็วสุดก่อน ไม่มี eta ไปท้ายสุด) แต่ละแถว:
      {po, company, partner, code, product, qty, order_date, eta, days, late}
      - code: รหัส SLC-MASTER-INV (ref_old_id) — "" ถ้าสินค้านั้นไม่มีรหัสนี้ผูกไว้ใน Odoo
      - eta: "YYYY-MM-DD" หรือ None ถ้า Odoo ยังไม่ระบุวันที่คาดว่าของเข้าสำหรับบรรทัดนี้
      - days: จำนวนวันจากวันนี้ถึง eta (ลบ = เกินกำหนดแล้ว) — None ถ้า eta เป็น None
      - late: True ถ้า days < 0

    หมายเหตุ: rpc.company_ids ต้องถูกตั้งไว้แล้วก่อนเรียกฟังก์ชันนี้ (ปกติตั้งครั้งเดียวตอน login)
    """
    year_dom = []
    if year:
        year_dom = [["order_id.date_order", ">=", f"{int(year)}-01-01 00:00:00"],
                    ["order_id.date_order", "<=", f"{int(year)}-12-31 23:59:59"]]
    fields = ["order_id", "product_id", "product_qty", "qty_received", "date_planned"]
    # 15/10/2026: เดิมกรอง date_done = False → บรรทัดที่รับครบแล้วผ่านใบรับ/backorder ยังโผล่ (PO2604-0425)
    # ใหม่: ยังมีใบรับเปิดอยู่ (move ที่ยังไม่ done/cancel) = ของยังมาไม่ครบจริง · ใบรับ Done หมด/ถูกยกเลิก = ไม่มีอะไรต้องรอแล้ว
    try:
        lines = await rpc.search_read(
            "purchase.order.line",
            [["order_id.state", "in", ["purchase", "done"]], ["move_ids.state", "not in", ["done", "cancel"]]] + year_dom,
            fields, limit=5000, order="date_planned asc")
    except Exception as e:  # noqa: BLE001 — เผื่อ Odoo ไม่มี move_ids (ไม่ได้ลง purchase_stock) → ถอยไปเทียบจำนวนรับ
        print(f"[po_dates] กรองด้วยใบรับไม่ได้ ({(str(e).splitlines() or [repr(e)])[0][:120]}) — ใช้ จำนวนรับ < จำนวนสั่ง แทน")
        lines = await rpc.search_read(
            "purchase.order.line", [["order_id.state", "in", ["purchase", "done"]]] + year_dom,
            fields, limit=5000, order="date_planned asc")
        lines = [l for l in lines if float(l.get("qty_received") or 0) < float(l.get("product_qty") or 0)]
    if not lines:
        return []

    order_ids = sorted({l["order_id"][0] for l in lines if l.get("order_id")})
    orders = await rpc.read("purchase.order", order_ids, ["name", "date_order", "partner_id", "company_id"])
    order_by_id = {o["id"]: o for o in orders}

    product_ids = sorted({l["product_id"][0] for l in lines if l.get("product_id")})
    products = await rpc.read("product.product", product_ids, ["ref_old_id", "default_code", "name"])
    product_by_id = {p["id"]: p for p in products}

    today = _today_str()
    out = []
    for l in lines:
        order = order_by_id.get(l["order_id"][0], {}) if l.get("order_id") else {}
        prod = product_by_id.get(l["product_id"][0], {}) if l.get("product_id") else {}
        eta_raw = l.get("date_planned")
        eta = str(eta_raw)[:10] if eta_raw else None
        days = (datetime.strptime(eta, "%Y-%m-%d") - datetime.strptime(today, "%Y-%m-%d")).days if eta else None
        code = (prod.get("ref_old_id") or "").strip()
        out.append({
            "is_ex": is_expense_code(code),   # EX* = ค่าใช้จ่าย ไม่ใช่สินค้าคงคลัง (ดู filter_ex)
            "po": order.get("name") or (l["order_id"][1] if l.get("order_id") else ""),
            "company": order["company_id"][1] if order.get("company_id") else "",
            "company_id": order["company_id"][0] if order.get("company_id") else None,
            "partner": order["partner_id"][1] if order.get("partner_id") else "",
            "code": code,
            "inv_id": (prod.get("default_code") or "").strip(),   # 20/10/2026: dp จับคู่ SKU ที่ไม่มี ref_old_id ด้วย default_code
            "product": prod.get("name") or (l["product_id"][1] if l.get("product_id") else ""),
            # จำนวนที่ยังไม่ได้รับจริง (สั่ง − รับแล้ว) · ไม่ติดลบ · แสดงยอดสั่ง/รับแยกไว้ให้ดูด้วย
            "qty": _num(max(0.0, float(l.get("product_qty") or 0) - float(l.get("qty_received") or 0))),
            "qty_ordered": _num(l.get("product_qty")),
            "qty_received": _num(l.get("qty_received")),
            "order_date": str(order["date_order"])[:10] if order.get("date_order") else "",
            "eta": eta,
            "days": days,
            "late": bool(days is not None and days < 0),
        })
    out.sort(key=lambda r: r["eta"] or "9999-99-99")
    return out


async def build_po_dates_export(rpc, out_dir: Path, year: int | None = None, include_ex: bool = False,
                                company_ids: list[int] | None = None) -> dict:
    """
    รวมผลจาก fetch_outstanding_po_lines() ต่อรหัสสินค้า (เลือกวันที่คาดว่าของเข้าเร็วที่สุด = เร่งด่วนสุด
    ต่อรหัส, รวมจำนวนคงค้างทุกบรรทัดของรหัสนั้น) เขียนไฟล์ exports\\po_dates_YYYYMMDD_HHMMSS.csv
    (คอลัมน์: code, po, qty, order_date, eta) ให้ dp อ่าน

    year: กรองเฉพาะ PO ปีนั้นตามวันที่สั่ง (None = ทุกปี) — ส่งต่อให้ fetch_outstanding_po_lines()
    include_ex: True = รวมรหัส EX (ค่าใช้จ่าย) ด้วย · default False = กรองออก (dp ไม่มีรหัสพวกนี้อยู่แล้ว)
    company_ids: เก็บเฉพาะบริษัทเหล่านี้ (None/[] = ทุกบริษัท) — ปกติส่งค่าจาก config.yaml → po_dates.companies

    คืน dict: {path, lines, codes, late, skipped_no_code, skipped_no_eta, skipped_ex, skipped_company}
    (path เป็น None ถ้าไม่มี PO ค้างส่งเลย — ไม่มีไฟล์ถูกเขียน)
    """
    all_rows = await fetch_outstanding_po_lines(rpc, year)
    in_co, skipped_company = filter_companies(all_rows, company_ids)
    rows, skipped_ex = filter_ex(in_co, include_ex)
    if not rows:
        return {"path": None, "lines": 0, "codes": 0, "late": 0, "skipped_no_code": 0,
                "skipped_no_eta": 0, "skipped_ex": skipped_ex, "skipped_company": skipped_company}

    by_code: dict[str, dict] = {}
    skipped_no_code = 0
    skipped_no_eta = 0
    for r in rows:
        if not r["code"]:
            skipped_no_code += 1; continue
        if r["eta"] is None:
            skipped_no_eta += 1; continue
        cur = by_code.get(r["code"])
        if cur is None or r["eta"] < cur["eta"]:
            by_code[r["code"]] = {"code": r["code"], "po": r["po"], "order_date": r["order_date"], "eta": r["eta"], "qty": r["qty"]}
        else:
            cur["qty"] += r["qty"]  # รวมจำนวนคงค้างของรหัสเดียวกันจากบรรทัด/PO อื่น ๆ ด้วย

    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(TH_TZ).strftime("%Y%m%d_%H%M%S")
    out_path = out_dir / f"po_dates_{ts}.csv"
    with out_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["code", "po", "qty", "order_date", "eta"])
        for row in sorted(by_code.values(), key=lambda r: r["eta"]):
            w.writerow([row["code"], row["po"], row["qty"], row["order_date"], row["eta"]])

    today = _today_str()
    late = sum(1 for r in by_code.values() if r["eta"] < today)
    return {"path": str(out_path), "lines": len(rows), "codes": len(by_code), "late": late,
            "skipped_no_code": skipped_no_code, "skipped_no_eta": skipped_no_eta,
            "skipped_ex": skipped_ex, "skipped_company": skipped_company}
