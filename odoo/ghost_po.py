"""
odoo/ghost_po.py — หา "PO ผี" (ขยะที่ค้างวนในระบบ ทำให้ตัวเลข PO ค้างรับของ dp เพี้ยน)

เจ้าของแจ้ง 03/11/2026: "มันจะมีพวก PO ผี ที่มัน Cancel ไปแล้ว แต่ยังค้างวนเวียนในระบบ ไอพวกนี้คือขยะ"
ตัวอย่างที่ส่งมา: PO2506-0180 สถานะ CANCELLED (ยกเลิกตั้งแต่ 16/09/2025) แต่ยังวนอยู่ในรายการ

หลักฐานที่ทำให้เชื่อว่าเป็นปัญหาจริง (ไม่ใช่ความรู้สึก):
  dp เคยขึ้นข้อความว่า "Odoo ว่าค้าง 17,000 Unit แต่ยืนยันด้วยเลข PO ได้ 3,000" — ส่วนต่าง 14,000
  คือยอดที่มาจาก `master_sync.po_out` (นับจาก stock.move) แต่ไม่ผ่าน `po_dates.fetch_outstanding_po_lines`
  (ซึ่งกรอง order_id.state in purchase/done อยู่แล้ว) → ส่วนต่างนั้นแหละคือ PO ผี

READ-ONLY ล้วน — search_read / read เท่านั้น **ไม่กดยกเลิกอะไรใน Odoo** (การลบขยะต้องให้คนตัดสินใจและกดเอง)

แยกขยะเป็น 3 ชนิด เพราะวิธีแก้ต่างกัน:
  A) cancelled — ใบ PO ถูกยกเลิก (หรือยังไม่ยืนยัน: draft/sent/to approve) **แต่ใบรับ (stock.move) ยังเปิดค้างอยู่**
     → Odoo ยังนับเป็น "ของกำลังจะมา" ตลอดไป · นี่คือตัวที่ทำให้ po_out เพี้ยนมากที่สุด
     วิธีแก้ที่ต้นทาง: เข้า Odoo › Inventory › ใบรับของใบนั้น แล้วกด Cancel
  B) orphan — บรรทัด PO ที่ยืนยันแล้ว รับของไม่ครบ **แต่ไม่มีใบรับเปิดเหลือแล้ว** (ปิด/ยกเลิกใบรับไปหมด)
     → ของส่วนที่เหลือจะไม่มีวันมา แต่สูตรเก่า (Σ product_qty − qty_received) ยังนับเป็นของค้าง
     (เคสเดิม 20/10/2026: Xeomin dp โชว์ค้าง 2,000 ทั้งที่จริง 1,000)
     วิธีแก้ที่ต้นทาง: ปิดบรรทัด/ใบ PO นั้นใน Odoo หรือปล่อยไว้ก็ได้ — ตอนนี้ dp ไม่นับแล้ว
  C) stale — ใบ PO ยืนยันแล้ว ใบรับยังเปิดจริง **แต่สั่งมานานเกินเกณฑ์** (ค่าเริ่มต้น 6 เดือน)
     → ของจริงหรือของลืม ต้องให้คนตัดสิน · **ไม่ตัดออกอัตโนมัติ** รายงานอย่างเดียว

ใช้ที่ไหน:
  - `ghost_po_report.py` (root) — รันเดี่ยว เขียน CSV ให้ทีมจัดซื้อไล่เคลียร์
  - `master_sync.py` — ใช้แค่ค่าคงที่ LIVE_PO_STATES / OPEN_MOVE_STATES เพื่อกรองชนิด A ออกจาก po_out
"""
from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path

TH_TZ = timezone(timedelta(hours=7))   # เครื่องผู้ใช้ไม่มี tzdata (ดู CLAUDE.md) ห้ามใช้ ZoneInfo

# ใบ PO ที่ถือว่า "มีผลจริง" — นอกเหนือจากนี้ (cancel / draft / sent / to approve) = ของยังไม่ถูกสั่งจริง
LIVE_PO_STATES = ["purchase", "done"]
# stock.move ที่ยัง "เปิด" = ของยังไม่เข้าคลังและยังไม่ถูกยกเลิก (ตรงกับใบรับที่ยังไม่ Validate)
OPEN_MOVE_STATES = ["waiting", "confirmed", "partially_available", "assigned"]
KIND_TH = {"cancelled": "ใบ PO ยกเลิก/ยังไม่ยืนยัน แต่ใบรับยังเปิด",
           "orphan": "รับไม่ครบ แต่ไม่มีใบรับเหลือแล้ว",
           "stale": "ใบรับยังเปิดจริง แต่สั่งมานานเกินเกณฑ์"}


def _num(x) -> float | int:
    x = float(x or 0)
    return int(x) if x.is_integer() else round(x, 4)


def _m2o(v, idx=0):
    """ค่า many2one ของ Odoo = [id, name] · คืน id (idx=0) หรือ name (idx=1) · ไม่มี = None/''"""
    if isinstance(v, (list, tuple)) and len(v) > idx:
        return v[idx]
    return None if idx == 0 else ""


def _days_since(date_str: str) -> int | None:
    if not date_str:
        return None
    try:
        d = datetime.strptime(str(date_str)[:10], "%Y-%m-%d")
    except ValueError:
        return None
    return (datetime.now(TH_TZ).replace(tzinfo=None) - d).days


async def fetch_ghosts(rpc, company_ids: list[int] | None = None, stale_months: int = 6,
                       limit: int = 20000) -> dict:
    """คืน {'rows': [...], 'summary': {kind: {'lines': n, 'qty': q}}, 'checked': {...}}

    rows แต่ละแถว: {kind, po, po_state, company, partner, code, inv_id, product, qty,
                    order_date, age_days, move_state, picking}
    qty = จำนวนที่ยัง "ค้าง" ตามวิธีนั้น (A/C = product_qty ของ move · B = สั่ง − รับแล้ว)
    """
    cutoff = (datetime.now(TH_TZ) - timedelta(days=int(stale_months) * 30)).strftime("%Y-%m-%d")
    co_move = [["company_id", "in", company_ids]] if company_ids else []
    co_line = [["order_id.company_id", "in", company_ids]] if company_ids else []

    # ---- 1) ใบรับที่ยังเปิดอยู่ทั้งหมด (ไม่กรอง state ของใบ PO — จะได้เห็นทั้งของจริงและของผี) ----
    moves = await rpc.search_read(
        "stock.move",
        [["purchase_line_id", "!=", False], ["state", "in", OPEN_MOVE_STATES]] + co_move,
        ["purchase_line_id", "product_id", "product_qty", "state", "picking_id"], limit=limit)
    open_line_ids = {_m2o(m.get("purchase_line_id")) for m in moves if m.get("purchase_line_id")}
    open_line_ids.discard(None)

    # ---- 2) บรรทัด PO ที่ยืนยันแล้วแต่รับไม่ครบ (ไว้หาชนิด B) ----
    po_lines = await rpc.search_read(
        "purchase.order.line",
        [["order_id.state", "in", LIVE_PO_STATES]] + co_line,
        ["order_id", "product_id", "product_qty", "qty_received"], limit=limit)

    # ---- 3) อ่านหัวใบ PO + สินค้า ครั้งเดียว ----
    line_ids = sorted(open_line_ids)
    lines_of_move = {l["id"]: l for l in await rpc.read(
        "purchase.order.line", line_ids, ["order_id", "product_id", "product_qty", "qty_received"])} if line_ids else {}
    order_ids = sorted({_m2o(l.get("order_id")) for l in list(lines_of_move.values()) + po_lines
                        if l.get("order_id")} - {None})
    orders = {o["id"]: o for o in await rpc.read(
        "purchase.order", order_ids, ["name", "state", "date_order", "partner_id", "company_id"])} if order_ids else {}
    prod_ids = sorted({_m2o(x.get("product_id")) for x in moves + po_lines if x.get("product_id")} - {None})
    prods = {p["id"]: p for p in await rpc.read(
        "product.product", prod_ids, ["ref_old_id", "default_code", "name"])} if prod_ids else {}

    def base(order, prod_id, qty):
        p = prods.get(prod_id, {})
        od = str(order.get("date_order") or "")[:10]
        return {"po": order.get("name") or "", "po_state": order.get("state") or "",
                "company": _m2o(order.get("company_id"), 1), "partner": _m2o(order.get("partner_id"), 1),
                "code": (p.get("ref_old_id") or "").strip(), "inv_id": (p.get("default_code") or "").strip(),
                "product": p.get("name") or "", "qty": _num(qty),
                "order_date": od, "age_days": _days_since(od)}

    rows: list[dict] = []
    # ---- A) ใบ PO ยกเลิก/ยังไม่ยืนยัน แต่ใบรับยังเปิด ----  และ  ---- C) เปิดจริงแต่เก่าเกิน ----
    for m in moves:
        lid = _m2o(m.get("purchase_line_id"))
        line = lines_of_move.get(lid) or {}
        order = orders.get(_m2o(line.get("order_id"))) or {}
        if not order:
            continue
        r = base(order, _m2o(m.get("product_id")), m.get("product_qty"))
        r.update(move_state=m.get("state") or "", picking=_m2o(m.get("picking_id"), 1))
        if order.get("state") not in LIVE_PO_STATES:
            r["kind"] = "cancelled"
            rows.append(r)
        elif r["order_date"] and r["order_date"] < cutoff:
            r["kind"] = "stale"
            rows.append(r)

    # ---- B) รับไม่ครบ แต่ไม่มีใบรับเปิดเหลือแล้ว ----
    for l in po_lines:
        left = float(l.get("product_qty") or 0) - float(l.get("qty_received") or 0)
        if left <= 0.0001 or l["id"] in open_line_ids:
            continue
        order = orders.get(_m2o(l.get("order_id"))) or {}
        if not order:
            continue
        r = base(order, _m2o(l.get("product_id")), left)
        r.update(kind="orphan", move_state="", picking="")
        rows.append(r)

    summary: dict[str, dict] = {}
    for r in rows:
        s = summary.setdefault(r["kind"], {"lines": 0, "qty": 0.0, "pos": set()})
        s["lines"] += 1
        s["qty"] += float(r["qty"] or 0)
        s["pos"].add(r["po"])
    for s in summary.values():
        s["pos"] = len(s["pos"])
    rows.sort(key=lambda r: (r["kind"], -(r["age_days"] or 0), r["po"]))
    return {"rows": rows, "summary": summary,
            "checked": {"open_moves": len(moves), "po_lines": len(po_lines),
                        "stale_cutoff": cutoff, "stale_months": int(stale_months)}}


FIELDS = ["kind", "kind_th", "po", "po_state", "company", "partner", "code", "inv_id",
          "product", "qty", "order_date", "age_days", "move_state", "picking"]


def write_csv(res: dict, out_dir: Path) -> Path | None:
    """เขียน exports\\ghost_po_YYYYMMDD_HHMMSS.csv — ไม่มีขยะเลยก็ไม่เขียนไฟล์ (คืน None)"""
    rows = res.get("rows") or []
    if not rows:
        return None
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"ghost_po_{datetime.now(TH_TZ).strftime('%Y%m%d_%H%M%S')}.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({**{k: r.get(k, "") for k in FIELDS}, "kind_th": KIND_TH.get(r["kind"], r["kind"])})
    return path
