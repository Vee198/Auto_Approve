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

from .category import tag as _tag_category  # หมวดตาม Prefix รหัส Odoo (4/11/2026)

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


def is_service_code(inv_id: str) -> bool:
    """รหัส Odoo (default_code) ขึ้นต้น OSX = ค่าบริการ (Service fee / Professional servises / Maintenance / Logistics /
    Project service) — ใน Odoo ตั้งเป็น consumable ไม่ใช่ service จึงต้องดูจากรหัส (สำรวจ Odoo จริง 4/11/2026: 13 รายการ ทุกตัว OSX-xx-G00000-00)
    เจ้าของ: "สินค้าพวก Professional Service fee ไม่นับ เป็นการบริการ เอาออกไปได้" → รวมกับกลุ่ม EX ใช้ checkbox เดียวกัน"""
    return str(inv_id or "").strip().upper().startswith("OSX")


_CANCEL_FIELD: dict = {}   # cache ต่อ session: {"name": str | None}


async def cancel_flag_field(rpc) -> str | None:
    """หา boolean field "Cancelled PO" (ฟิลด์ custom ของ SLC — ติ๊กเมื่อ PO ถูกยกเลิกแต่สถานะยังเป็น Purchase Order/Locked
    เช่น PO2606-0451: Log note "No → Yes (Cancelled PO)" แล้วเปิดใหม่เป็น PO2607-0022) · 4/11/2026 รอบ 12
    หาจาก fields_get ตามป้ายชื่อ (ไม่ hardcode ชื่อ field) · ไม่เจอ/อ่านไม่ได้ = None (ไม่ตัดอะไร)"""
    if "name" in _CANCEL_FIELD:
        return _CANCEL_FIELD["name"]
    name = None
    try:
        fg = await rpc.call("purchase.order", "fields_get", [], {"attributes": ["string", "type"]})
        bools = {k: str(v.get("string") or "").strip().lower() for k, v in fg.items() if v.get("type") == "boolean"}
        exact = [k for k, s in bools.items() if s in ("cancelled po", "canceled po", "cancel po", "po cancelled", "po canceled")]
        loose = [k for k, s in bools.items() if "cancel" in s and ("po" in s.split() or "purchase" in s)]
        name = (exact or loose or [None])[0]
    except Exception as e:  # noqa: BLE001 — ไม่ cache ความล้มเหลว (รอบหน้าลองใหม่)
        print(f"[po_dates] หา field Cancelled PO ไม่ได้: {(str(e).splitlines() or [repr(e)])[0][:120]}")
        return None
    _CANCEL_FIELD["name"] = name
    if name:
        print(f"[po_dates] ตัด PO ที่ติ๊ก Cancelled PO (field {name})")
    return name


def filter_ex(rows: list[dict], include_ex: bool = False, view: bool = False) -> tuple[list[dict], int]:
    """คัดบรรทัด EX (ค่าใช้จ่าย) + OSX (ค่าบริการ) ออก และ **ตัด PO ขยะเสมอ** (is_junk — ดู fetch_outstanding_po_lines)
    คืน (บรรทัดที่เหลือ, จำนวนที่ซ่อนเพราะ EX/บริการ)  include_ex=True = ไม่กรอง EX/บริการ (ขยะยังตัดเสมอ)

    view=True (หน้าจอ/Excel/อีเมล — **ไม่ใช่ข้อมูลที่ส่ง dp**) ตัดเพิ่มตามที่เจ้าของสั่ง 4/11/2026:
      - บรรทัด "ไม่มีรหัส" (ไม่มี ref_old_id = รหัส SLC-MASTER-INV)
      - backorder ที่ค้างหลังมีใบรับ Done แล้ว (qty_received > 0) — เคส PO2610-0268: REC…0238/0239 Done + ใบ "/" Ready ค้าง
        เจ้าของเลือกเอง: "ตัด backorder '/' ที่ค้างหลังมีใบ Done แล้ว" · PO ใหม่ที่ยังไม่เคยรับเลย (ใบ "/" ใบเดียว) ยังแสดง
      dp ยังได้บรรทัดพวกนี้ (ใช้ default_code จับคู่ได้ / ยอดค้างจริงสำหรับวางแผน) — ถ้าจะตัดฝั่ง dp ด้วยต้องถามเจ้าของก่อน"""
    live = [r for r in rows if not r.get("is_junk") and not r.get("is_cancelled")]   # 4/11 รอบ 12: Cancelled PO = Yes ตัดทุกที่ (รวม dp)
    if not view:   # 4/11 รอบ 13: ข้อมูลส่ง dp ตัดบรรทัดที่ทีม mark "ขยะ" เสมอ (หน้าจอใช้ checkbox → po_notes.filter_marked)
        live = [r for r in live if r.get("note_status") != "junk"]
    if view:
        live = [r for r in live if (r.get("code") or "").strip() and not (r.get("qty_received") or 0) > 0]
    if include_ex:
        return live, 0
    kept = [r for r in live if not r.get("is_ex")]
    return kept, len(live) - len(kept)


def hidden_counts(rows: list[dict], include_ex: bool = False) -> dict:
    """จำนวนที่ถูกตัดแยกเหตุผล (ลำดับเดียวกับ filter_ex(view=True)) — ใช้บรรทัดนับของแท็บ"""
    live = [r for r in rows if not r.get("is_junk") and not r.get("is_cancelled")]
    no_code = [r for r in live if not (r.get("code") or "").strip()]
    rest = [r for r in live if (r.get("code") or "").strip()]
    partial = [r for r in rest if (r.get("qty_received") or 0) > 0]
    rest = [r for r in rest if not (r.get("qty_received") or 0) > 0]
    return {"junk": sum(1 for r in rows if r.get("is_junk")), "cancelled": sum(1 for r in rows if r.get("is_cancelled") and not r.get("is_junk")),
            "no_code": len(no_code), "partial": len(partial),
            "ex": 0 if include_ex else sum(1 for r in rest if r.get("is_ex"))}


def count_cancelled(rows: list[dict]) -> int:
    """จำนวนบรรทัดของ PO ที่ติ๊ก Cancelled PO (ตัดเสมอ) — โชว์ในบรรทัดนับของแท็บ"""
    return sum(1 for r in rows if r.get("is_cancelled") and not r.get("is_junk"))


def count_junk(rows: list[dict]) -> int:
    """จำนวนบรรทัดขยะที่ถูกตัด (ใบรับค้างทั้งที่รับครบแล้ว) — โชว์ในบรรทัดนับของแท็บ"""
    return sum(1 for r in rows if r.get("is_junk"))


def qty_left(line: dict, open_by_line: dict | None) -> float:
    """ยอดที่ยังรอรับจริง = min(ยอดใน move ขาเข้าที่ยังเปิด, สั่ง − รับแล้ว) · ไม่มีข้อมูล move → สั่ง − รับแล้ว"""
    left = max(0.0, float(line.get("product_qty") or 0) - float(line.get("qty_received") or 0))
    if open_by_line is not None and line.get("id") in open_by_line:
        left = min(left, float(open_by_line[line["id"]]))
    return left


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
    fields = ["order_id", "product_id", "product_qty", "qty_received", "date_planned", "price_subtotal"]
    # 15/10/2026: เดิมกรอง date_done = False → บรรทัดที่รับครบแล้วผ่านใบรับ/backorder ยังโผล่ (PO2604-0425)
    # 04/11/2026: นับเฉพาะ **move ขาเข้าคลังจริง** (location_dest_id.usage = internal) ที่ยังไม่ done/cancel
    #   เดิมนับ move_ids ทั้งหมด → ใบ **คืนของ (Return, คลัง → Partners/Vendors)** ที่ค้างเป็นร่างถูกนับเป็น "ค้างรับ"
    #   เคสจริง PO2602-0114 Ulthera Tip ค้างรับ 2,355 = ใบคืน "/" (confirmed) ที่ซ้ำกับ RET/EKW-WHS-2608-0025 ที่ Done ไปแล้ว
    #   (ใบคืนของที่นี่ picking_type_code = incoming ด้วย → ดูจาก location ปลายทางเท่านั้นถึงจะแยกได้)
    #   และ "ค้างรับ" = min(ยอดใน move ขาเข้าที่เปิดอยู่, สั่ง − รับแล้ว) · ≤ 0 = **ขยะ** (รับครบแล้วแต่ใบรับค้าง) → is_junk
    open_by_line: dict[int, float] | None = None
    open_picks: dict[int, set] = {}      # 4/11/2026 รอบ 11: ใบรับค้างต่อบรรทัด (ใช้ตัดใบ "/" ขยะ — ดู attach_receipt_bill)
    try:
        mvs = await rpc.search_read(
            "stock.move",
            [["purchase_line_id", "!=", False], ["state", "not in", ["done", "cancel"]],
             ["purchase_line_id.order_id.state", "in", ["purchase", "done"]],
             ["location_dest_id.usage", "=", "internal"]]
            + [["purchase_line_id." + d[0], d[1], d[2]] for d in year_dom],
            ["purchase_line_id", "product_uom_qty", "picking_id"], limit=20000)
        open_by_line = {}
        for m in mvs:
            lid = m["purchase_line_id"][0] if m.get("purchase_line_id") else None
            if lid:
                open_by_line[lid] = open_by_line.get(lid, 0.0) + float(m.get("product_uom_qty") or 0)
                pk = m.get("picking_id")
                open_picks.setdefault(lid, set()).add(pk[1] if pk else "/")   # ชื่อใบรับที่ยังค้าง ("/" = ยังไม่ Validate)
        ids = sorted(open_by_line)
        lines = []
        for i in range(0, len(ids), 1000):
            lines.extend(await rpc.read("purchase.order.line", ids[i:i + 1000], fields))
        lines.sort(key=lambda l: str(l.get("date_planned") or "9999"))
    except Exception as e:  # noqa: BLE001 — อ่าน stock.move ไม่ได้ → ถอยไปวิธี 15/10 (move_ids ของบรรทัด)
        print(f"[po_dates] อ่าน move ขาเข้าไม่ได้ ({(str(e).splitlines() or [repr(e)])[0][:120]}) — ใช้ move_ids ของบรรทัดแทน")
        open_by_line = None
        lines = None
    if lines is None:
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
    try:   # 4/11/2026: currency_rate ไว้แปลงมูลค่าเป็นบาท (PO สกุลต่างประเทศ) — โมดูลไม่มีฟิลด์ → ถือว่าเป็นบาท
        orders = await rpc.read("purchase.order", order_ids, ["name", "date_order", "partner_id", "company_id", "currency_rate"])
    except Exception:  # noqa: BLE001
        orders = await rpc.read("purchase.order", order_ids, ["name", "date_order", "partner_id", "company_id"])
    order_by_id = {o["id"]: o for o in orders}
    cf = await cancel_flag_field(rpc)
    if cf:
        try:
            for o in await rpc.read("purchase.order", order_ids, [cf]):
                if o.get(cf) and o["id"] in order_by_id:
                    order_by_id[o["id"]]["_cancelled"] = True
        except Exception as e:  # noqa: BLE001
            print(f"[po_dates] อ่าน {cf} ไม่ได้: {(str(e).splitlines() or [repr(e)])[0][:120]}")

    try:   # 14/11/2026: ผู้ซื้อ (Buyer = user_id ของ PO) ไว้จัดกลุ่มชีต "Stale candidates" — อ่านไม่ได้ = ว่าง ไม่กระทบส่วนอื่น
        for o in await rpc.read("purchase.order", order_ids, ["user_id"]):
            if o.get("user_id") and o["id"] in order_by_id:
                order_by_id[o["id"]]["_buyer"] = o["user_id"][1]
    except Exception as e:  # noqa: BLE001
        print(f"[po_dates] อ่าน Buyer (user_id) ไม่ได้: {(str(e).splitlines() or [repr(e)])[0][:120]}")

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
            # EX* = ค่าใช้จ่าย · OSX* (รหัส Odoo) = ค่าบริการ — ไม่ใช่สินค้าคงคลัง ซ่อนด้วย checkbox เดียวกัน (ดู filter_ex)
            "is_ex": is_expense_code(code) or is_service_code(prod.get("default_code")),
            "is_service": is_service_code(prod.get("default_code")),
            "po": order.get("name") or (l["order_id"][1] if l.get("order_id") else ""),
            "po_id": l["order_id"][0] if l.get("order_id") else None,
            "line_id": l.get("id"),
            "is_cancelled": bool(order.get("_cancelled")),     # ติ๊ก "Cancelled PO" ใน Odoo — ตัดทุกที่ (filter_ex)
            "open_picks": sorted(open_picks.get(l.get("id"), set())),
            "company": order["company_id"][1] if order.get("company_id") else "",
            "company_id": order["company_id"][0] if order.get("company_id") else None,
            "partner": order["partner_id"][1] if order.get("partner_id") else "",
            "buyer": order.get("_buyer") or "",
            "code": code,
            "inv_id": (prod.get("default_code") or "").strip(),   # 20/10/2026: dp จับคู่ SKU ที่ไม่มี ref_old_id ด้วย default_code
            "product": prod.get("name") or (l["product_id"][1] if l.get("product_id") else ""),
            # จำนวนที่ยังไม่ได้รับจริง (สั่ง − รับแล้ว) · ไม่ติดลบ · แสดงยอดสั่ง/รับแยกไว้ให้ดูด้วย
            "qty": _num(qty_left(l, open_by_line)),
            "is_junk": qty_left(l, open_by_line) <= 0,       # ใบรับค้างแต่รับครบแล้ว / เหลือ 0 → ไม่ใช่ของที่กำลังมา
            "qty_ordered": _num(l.get("product_qty")),
            "qty_received": _num(l.get("qty_received")),
            # มูลค่าค้างรับ (บาท ไม่รวม VAT) = ราคาต่อหน่วยในบรรทัด PO × ยอดค้างรับ ÷ อัตราแลกเปลี่ยนของใบ — ใช้ใน Aging (4/11/2026)
            "value": round((float(l.get("price_subtotal") or 0) / float(l.get("product_qty") or 1)) * qty_left(l, open_by_line)
                           / (float(order.get("currency_rate") or 1) or 1), 2) if float(l.get("product_qty") or 0) else 0.0,
            "order_date": str(order["date_order"])[:10] if order.get("date_order") else "",
            "eta": eta,
            "days": days,
            "late": bool(days is not None and days < 0),
        })
    for r in out:
        _tag_category(r, r.get("inv_id"), None)      # category / category_label (CSA/FGC/FGP/FGS/FM1/FM2/FM3 · ไม่ตรง = OTHER)
    from .po_notes import attach as _attach_notes
    _attach_notes(out)                                 # 4/11 รอบ 13: Status/Comment ของทีม (logs/po_notes.json)
    try:
        await attach_receipt_bill(rpc, out)
    except Exception as e:  # noqa: BLE001 — อ่านใบรับ/บิลไม่ได้ = ไม่ตัด (ghost=False) แต่หน้าจอยังทำงาน
        print(f"[po_dates] อ่านใบรับ Done / Vendor Bill ไม่ได้ ({(str(e).splitlines() or [repr(e)])[0][:120]}) — ไม่ตัดใบ '/'")
    out.sort(key=lambda r: r["eta"] or "9999-99-99")
    return out


async def attach_receipt_bill(rpc, rows: list[dict]) -> None:
    """4/11/2026 รอบ 11 — เจ้าของ: "ในหน้า Transfer ไม่เอา Reference = '/' (ไม่มีเลข) และ Status ≠ Done มันน่าจะเป็นขยะ
    ทำ checkbox ให้เลือก · ดูร่วมกับ Vendor Bill ด้วย เช่น PO2603-0166 Bill มี 2 แต่ Receipt มี 3 (1 ใบไม่ Done) ซึ่งสอดคล้องกัน"
    เติมต่อแถว: done_receipts (ใบรับเข้าคลังที่ Done ของ PO นั้น — ไม่นับใบคืนของ) · bills (Vendor Bill in_invoice ที่ posted)
      · ghost = ใบรับที่ค้างของบรรทัดนี้ **ทุกใบเป็น "/"** (ยังไม่เคย Validate) และ PO มีใบรับ Done ≥ 1 และ Bill ≥ 1 และ Bill ≥ ใบรับ Done
        (= ทุกครั้งที่รับของจริงถูกวางบิลครบแล้ว ใบ "/" ที่เหลือคือ backorder ค้างที่ไม่มีใครรับ)
    PO ที่ยังไม่เคยรับเลย (ใบ "/" ใบเดียว ไม่มี Done) → ghost=False เสมอ (ของกำลังมาจริง)"""
    po_ids = sorted({r["po_id"] for r in rows if r.get("po_id")})
    if not po_ids:
        return
    done: dict[int, list] = {}
    for i in range(0, len(po_ids), 500):
        for p in await rpc.search_read("stock.picking", [["purchase_id", "in", po_ids[i:i + 500]], ["state", "=", "done"],
                                                         ["location_dest_id.usage", "=", "internal"]],
                                       ["name", "purchase_id"], limit=20000):
            if p.get("purchase_id"):
                done.setdefault(p["purchase_id"][0], []).append(p["name"])
    orders = []
    for i in range(0, len(po_ids), 500):
        orders += await rpc.read("purchase.order", po_ids[i:i + 500], ["invoice_ids"])
    inv_ids = sorted({x for o in orders for x in (o.get("invoice_ids") or [])})
    moves = {}
    for i in range(0, len(inv_ids), 1000):
        for m in await rpc.read("account.move", inv_ids[i:i + 1000], ["name", "state", "move_type"]):
            moves[m["id"]] = m
    bills: dict[int, list] = {}
    for o in orders:
        bills[o["id"]] = [moves[x]["name"] for x in (o.get("invoice_ids") or [])
                          if x in moves and moves[x].get("state") == "posted" and moves[x].get("move_type") == "in_invoice"]
    for r in rows:
        pid = r.get("po_id")
        d, b = done.get(pid, []), bills.get(pid, [])
        r["done_receipts"], r["bills"] = len(d), len(b)
        r["done_names"], r["bill_names"] = d, b
        picks = r.get("open_picks") or []
        r["ghost"] = bool(picks) and all(p in ("/", "", None) for p in picks) and len(d) >= 1 and len(b) >= 1 and len(b) >= len(d)


def filter_ghost(rows: list[dict], hide: bool = True) -> tuple[list[dict], int]:
    """ตัดบรรทัด ghost (ใบรับ "/" ค้าง ทั้งที่ PO มีใบรับ Done + Vendor Bill ครบแล้ว) — checkbox ในแท็บ (ค่าเริ่มต้น = ตัด)
    ใช้เฉพาะหน้าจอ/Excel/อีเมล/Dashboard · **ข้อมูลที่ส่ง dp ไม่ตัด**"""
    if not hide:
        return list(rows), 0
    kept = [r for r in rows if not r.get("ghost")]
    return kept, len(rows) - len(kept)


def drop_stale_slash(rows: list[dict], months: int = 3, today: str | None = None) -> tuple[list[dict], int]:
    """6/11/2026 — ตัด "PO ผีเก่า" ออกจากข้อมูลที่ส่ง dp: บรรทัดที่ **สั่งมานานเกิน N เดือน** และ **ใบรับที่ค้างทุกใบ Reference = "/"**
    (ยังไม่เคย Validate = ไม่ใช่ Done) — เจ้าของ: "PO ที่ค้างนานเกิน 3 เดือน, Reference = "/", Status ไม่ใช่ Done เอาออกให้หมด"
    · ต้องครบทั้ง 3 เงื่อนไข: มีใบรับค้างและทุกใบเป็น "/" (ถ้ามีใบ REC/… ที่ค้างจริงสักใบ = ไม่ตัด) · อายุนับจากวันสั่ง (order_date) · 1 เดือน = 30 วัน
    · ไม่มี order_date/ไม่มี open_picks = ไม่ตัด (ไม่มีหลักฐานว่าเป็นขยะ) · months<=0 = ปิด
    ใช้เฉพาะข้อมูลที่ส่ง dp (วันที่ PO + PO ค้างรายบรรทัด) · แท็บ PO ค้างรับของบอทยังมี checkbox ghost เดิม"""
    if not months or int(months) <= 0:
        return list(rows), 0
    t = datetime.strptime(today or _today_str(), "%Y-%m-%d")
    cutoff = (t - timedelta(days=30 * int(months))).strftime("%Y-%m-%d")   # 1 เดือน = 30 วัน (3 เดือน = 90 วัน) · สั่งก่อนวันนี้ = เก่าเกินเกณฑ์
    kept = []
    for r in rows:
        od = str(r.get("order_date") or "")[:10]
        picks = r.get("open_picks") or []
        if od and od < cutoff and picks and all(p in ("/", "", None) for p in picks):
            continue
        kept.append(r)
    return kept, len(rows) - len(kept)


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


# ------------------------------------------------------------------ รายงาน Excel หน้าตาเหมือนตารางในแอป (3 พ.ย. 2569)
# เจ้าของ: "ตอน Export Report PO ค้างรับออกมา หน้าตาไม่เหมือนในแอปเลย เอาให้ Column เหมือนใน App"
# ปุ่ม 📤 Export ให้ dp เดิม = CSV รวมต่อรหัส (code,po,qty,order_date,eta) สำหรับลากเข้า dp — **ไม่แตะ** (รูปแบบผูกกับ dp)
# ไฟล์นี้ = รายบรรทัดเหมือนตารางแท็บ 📦 PO ค้างรับ ทุกแถว ทุกคอลัมน์ เรียงเหมือนกัน (eta เร็วสุดก่อน)
REPORT_COLS = [("po", "เลขที่ PO"), ("company", "บริษัท"), ("partner", "Vendor"), ("product", "สินค้า"),
               ("code", "รหัส SLC-MASTER-INV"), ("inv_id", "รหัส Odoo"), ("category_label", "หมวด (Category)"), ("qty", "ค้างรับ"),
               ("qty_ordered", "สั่ง"), ("qty_received", "รับแล้ว"), ("value", "มูลค่าค้างรับ (บาท)"), ("order_date", "วันที่สั่ง"),
               ("eta", "คาดว่าของเข้า"), ("overdue", "เกินกำหนด (วัน)"),
               ("note_status_label", "สถานะ (ทีม)"), ("note", "Comment")]


def _short_company(name: str) -> str:
    """ตัด "Co., Ltd." ท้ายชื่อ ให้เหมือนป้ายบริษัทในแอป (coShort ใน ui/index.html)"""
    import re
    return re.sub(r"\s*Co\.,?\s*Ltd\.?$", "", str(name or ""), flags=re.I).strip()


def report_row(r: dict) -> dict:
    """แถวของรายงาน — คอลัมน์ "เกินกำหนด (วัน)" คิดแบบเดียวกับตาราง: เกิน = จำนวนวัน, ยังไม่ถึง = 0, ไม่มี ETA = ว่าง"""
    days = r.get("days")
    return {**r, "company": _short_company(r.get("company")),
            "overdue": None if days is None else (-days if days < 0 else 0)}


STALE_COLS = [("buyer", "Buyer (ผู้ซื้อ)"), ("po", "เลขที่ PO"), ("company", "บริษัท"), ("partner", "Vendor"), ("product", "สินค้า"),
              ("inv_id", "รหัส Odoo"), ("qty", "ค้างรับ"), ("value", "มูลค่าค้างรับ (บาท)"), ("order_date", "วันที่สั่ง"),
              ("eta", "คาดว่าของเข้า"), ("overdue", "เกินกำหนด (วัน)"), ("note_status_label", "สถานะ (ทีม)"), ("note", "Comment")]


def stale_candidates(rows: list[dict], days: int = 90) -> list[dict]:
    """บรรทัดที่เกินวันนัดส่งมาแล้ว > days วัน = ผู้สมัครเป็น "PO ที่ยกเลิกไปแล้วแต่ไม่ได้ลบในระบบ" (14/11/2026)
    คืนแถวแบบ report_row (มี overdue) เรียงตาม Buyer (ว่างไปท้าย) แล้วเกินกำหนดมาก→น้อย"""
    out = [report_row(r) for r in rows]
    out = [r for r in out if (r["overdue"] or 0) > days]
    out.sort(key=lambda r: ((r.get("buyer") or "~").lower(), -(r["overdue"] or 0), r.get("po") or ""))
    return out


def stale_stats(rows: list[dict], days: int = 90) -> dict:
    """{pos, lines, value, total_value, pct} ของ PO ที่เกินกำหนด > days วัน (ใช้ทั้งอีเมลและ Excel — ตัวเลขเดียวกัน)"""
    st = stale_candidates(rows, days)
    total = sum(float(r.get("value") or 0) for r in rows)
    v = sum(float(r.get("value") or 0) for r in st)
    return {"pos": len({r.get("po") for r in st}), "lines": len(st), "value": round(v, 2),
            "total_value": round(total, 2), "pct": round(v / total * 100, 1) if total else 0.0, "days": days}


def build_po_report(rows: list[dict], out_dir: Path, scope: str = "", stale_days: int = 90) -> dict:
    """
    เขียน exports\\po_outstanding_YYYYMMDD_HHMMSS.xlsx — คอลัมน์/ลำดับ/การเน้นสีเหมือนตารางในแอป
    rows = แถวที่ผ่านตัวกรองบริษัท/ปี/EX แล้ว (ชุดเดียวกับที่ตารางโชว์) · ไม่มี openpyxl → .csv
    คืน {path, rows, late, late_gt3, format}  (path=None ถ้าไม่มีแถว)
    """
    out = [report_row(r) for r in rows]
    late = sum(1 for r in out if (r["overdue"] or 0) > 0)
    gt3 = sum(1 for r in out if (r["overdue"] or 0) > 3)
    res = {"path": None, "rows": len(out), "late": late, "late_gt3": gt3, "format": None, "stale": stale_stats(rows, stale_days)}
    if not out:
        return res
    out_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(TH_TZ)
    ts = now.strftime("%Y%m%d_%H%M%S")
    val = lambda r, k: "" if r.get(k) is None else r.get(k)   # noqa: E731
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
    except ImportError:
        path = out_dir / f"po_outstanding_{ts}.csv"
        with path.open("w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow([h for _, h in REPORT_COLS])
            for r in out:
                w.writerow([val(r, k) for k, _ in REPORT_COLS])
        res.update(path=str(path), format="csv")
        return res

    path = out_dir / f"po_outstanding_{ts}.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "PO ค้างรับ"
    ws.append([f"PO ที่ยังค้างรับ — {scope or 'ทั้งหมด'}",
               f"ดึงจาก Odoo {now:%d/%m/%Y %H:%M} · ทั้งหมด {len(out)} บรรทัด · เกินกำหนด {late} · เกิน 3 วัน {gt3}"])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([h for _, h in REPORT_COLS])
    head_font, head_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F4E78")
    for cell in ws[2]:
        cell.font, cell.fill = head_font, head_fill
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    late_fill = PatternFill("solid", fgColor="FFF7ED")            # แถวเกินกำหนด = พื้นส้มอ่อน เหมือนในแอป
    red = Font(bold=True, color="DC2626")
    nums = {"qty", "qty_ordered", "qty_received", "value"}
    od_col = [k for k, _ in REPORT_COLS].index("overdue") + 1
    for r in out:
        ws.append([val(r, k) for k, _ in REPORT_COLS])
        row = ws[ws.max_row]
        for i, (k, _) in enumerate(REPORT_COLS):
            if k in nums:
                row[i].number_format = "#,##0.00"
        if (r["overdue"] or 0) > 0:
            for cell in row:
                cell.fill = late_fill
        if (r["overdue"] or 0) > 3:                                # ตัวหนาแดงเมื่อเกิน 3 วัน (กติกาเดียวกับตาราง/อีเมล)
            ws.cell(row=ws.max_row, column=od_col).font = red
    for col, w in zip("ABCDEFGHIJKLMNOP", [14, 18, 34, 46, 18, 22, 30, 11, 11, 11, 16, 12, 13, 12, 16, 40]):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A3"
    ws.auto_filter.ref = f"A2:P{ws.max_row}"
    # ── 14/11/2026: ชีต "Stale candidates" — เกินกำหนด > stale_days วัน เรียงตาม Buyer ให้ทีมไล่ตรวจ/ลบ PO ที่ยกเลิกแล้วแต่ค้างในระบบ
    st = stale_candidates(rows, stale_days)
    ss = wb.create_sheet("Stale candidates")
    ss.append([f"PO ค้างรับเกินกำหนด > {stale_days} วัน — ผู้สมัครเป็น PO ที่ยกเลิกแล้วแต่ไม่ได้ลบ/ยกเลิกในระบบ (เรียงตาม Buyer)",
               f"{res['stale']['pos']} PO · {len(st)} บรรทัด · {res['stale']['value']:,.0f} ฿ ({res['stale']['pct']:g}% ของมูลค่าค้างรับ) · "
               "ทีมที่เกี่ยวข้องโปรดตรวจและลบ/ยกเลิกในระบบหากไม่มีการรับของแล้ว · สอบถาม DPM Team - Veerachai"])
    ss["A1"].font = Font(bold=True, size=13)
    ss.append([h for _, h in STALE_COLS])
    for cell in ss[2]:
        cell.font, cell.fill = head_font, head_fill
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    for r in st:
        ss.append([("(ไม่ระบุ)" if k == "buyer" and not r.get(k) else val(r, k)) for k, _ in STALE_COLS])
        row = ss[ss.max_row]
        for i, (k, _) in enumerate(STALE_COLS):
            if k in ("qty", "value"):
                row[i].number_format = "#,##0.00"
        ss.cell(row=ss.max_row, column=[k for k, _ in STALE_COLS].index("overdue") + 1).font = red
    for col, w in zip("ABCDEFGHIJKLM", [22, 14, 18, 34, 46, 18, 11, 16, 12, 13, 12, 16, 40]):
        ss.column_dimensions[col].width = w
    ss.freeze_panes = "A3"
    ss.auto_filter.ref = f"A2:M{max(ss.max_row, 2)}"
    # สรุปต่อ Buyer
    by: dict[str, dict] = {}
    for r in st:
        b = by.setdefault(r.get("buyer") or "(ไม่ระบุ)", {"pos": set(), "lines": 0, "value": 0.0})
        b["pos"].add(r.get("po")); b["lines"] += 1; b["value"] += float(r.get("value") or 0)
    sb = wb.create_sheet("Stale by buyer")
    sb.append(["Buyer (ผู้ซื้อ)", "จำนวน PO", "จำนวนบรรทัด", "มูลค่าค้างรับ (บาท)"])
    for cell in sb[1]:
        cell.font, cell.fill = head_font, head_fill
    for name, b in sorted(by.items(), key=lambda kv: -kv[1]["value"]):
        sb.append([name, len(b["pos"]), b["lines"], round(b["value"], 2)])
        sb.cell(row=sb.max_row, column=4).number_format = "#,##0.00"
    for col, w in zip("ABCD", [28, 12, 14, 20]):
        sb.column_dimensions[col].width = w
    wb.save(path)
    res.update(path=str(path), format="xlsx")
    return res

