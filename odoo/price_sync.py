"""
odoo/price_sync.py — ราคาซื้อรายบรรทัด PO ต่อสินค้า/ผู้ขาย → dp (22 ก.ย. 2569)

เจ้าของ: "ตอนกดดู SKU ใน Vendor ขอโชว์ราคาด้วยว่าสินค้าที่ Vendor นี้ขายราคาเท่าไร อยากดูสถิติว่าราคาขึ้น/ลง/stable
          และกดเลือกดู Average, Max, Median, Min"
→ dp ต้องมี "ประวัติราคาต่อบรรทัด" (vendor_docs เก็บแค่รายใบ ไม่มีราคาต่อสินค้า · items.cost_po มีแค่ใบล่าสุดใบเดียว)

ที่มาของราคา: purchase.order.line (state = purchase/done เท่านั้น — RFQ ยังต่อรองอยู่ ไม่ใช่ราคาที่จ่ายจริง)
  unit  = price_subtotal ÷ product_uom_qty   → ราคาต่อ 1 "หน่วยสินค้า" (หน่วยเดียวกับที่ dp นับ) ไม่รวม VAT ไม่ขึ้นกับหน่วยซื้อ
  price_po = price_unit ต่อหน่วยซื้อ (กล่อง/แพ็ค) เก็บไว้ให้ดูประกอบ · uom_po = ชื่อหน่วยซื้อ
  ตรรกะเดียวกับ master_sync.fetch_last_po_cost (ต้นทุน/หน่วยแหล่ง "PO ล่าสุด") — สองที่นี้ต้องให้ตัวเลขตรงกัน

กันโควตาเขียน D1 (กฎ 21 ก.ย. 2569 — endpoint รายวันห้ามลบ+ใส่ทั้งชุด):
  - ส่งเฉพาะบรรทัดที่ write_date ใหม่กว่ารอบก่อน (เผื่อย้อน 1 ชม.) · จำใน logs/dp_push.json → prices.since (เวลา UTC)
    ⚠️ ไม่ใช้ "id > max_id" — บรรทัด RFQ ได้ id ตั้งแต่วันสร้าง แต่เพิ่งกลายเป็น purchase ทีหลัง จะหลุดถ้าคัดด้วย id
    (state ของบรรทัดเป็น related+store จาก order → ยืนยันใบเมื่อไร write_date ของบรรทัดขยับตาม)
  - รอบแรกดึงย้อนหลัง config price_sync.months (ค่าเริ่มต้น 12) · ไม่มีบรรทัดใหม่ = ไม่ยิงเลย
  - dp upsert ด้วย WHERE ค่าเปลี่ยนจริง (ส่งซ้ำค่าเดิม = ไม่นับ) · ตาราง po_prices มี PK + ดัชนี 1 ตัว = ~2 แถว/บรรทัด
  - จะส่งทั้งชุดใหม่ (เช่น dp ถูกล้าง) ให้ลบคีย์ prices ใน logs/dp_push.json แล้วเปิด RUN.bat — ปุ่ม 🔄 ส่งทั้งหมดขึ้น dp อีกครั้ง ก็ยังส่งแค่ส่วนเพิ่ม
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from .vendor_sync import DP_COMPANY, _cutoff, _d, _m2o, _m2o_id

CHUNK = 200
DEFAULT_MONTHS = 12
LINE_LIMIT = 60000


async def _read_chunked(rpc, model: str, ids: list[int], fields: list[str], size: int = 500) -> list[dict]:
    out: list[dict] = []
    for i in range(0, len(ids), size):
        out.extend(await rpc.read(model, ids[i:i + size], fields))
    return out


async def fetch_po_prices(rpc, company_ids=None, months_back: int = DEFAULT_MONTHS, since: str | None = None,
                          progress: Callable[[str], None] | None = None) -> dict[str, list[dict]]:
    """คืน {dp_company: [row]} · row = {line_id, code, inv_id, po, partner, d, qty, unit, uom_po, price_po}
    since = 'YYYY-MM-DD HH:MM:SS' (UTC) → เอาเฉพาะบรรทัดที่ write_date >= since (ส่วนเพิ่มรายวัน) · None = ทั้งช่วงเดือน
    บริษัทที่ไม่ได้ map ใน DP_COMPANY ข้าม ไม่เดา"""
    ids = [int(c) for c in (company_ids or DP_COMPANY.keys())]
    dom = [["state", "in", ["purchase", "done"]], ["product_uom_qty", ">", 0],
           ["order_id.date_order", ">=", _cutoff(months_back)], ["company_id", "in", ids]]
    if since:
        dom.append(["write_date", ">=", since])
    if progress:
        progress(f"ดึงราคาซื้อรายบรรทัด PO ย้อนหลัง {months_back} เดือน{f' (ที่แก้หลัง {since} UTC)' if since else ''}…")
    lines = await rpc.search_read(
        "purchase.order.line", dom,
        ["order_id", "product_id", "product_uom_qty", "product_uom", "price_unit", "price_subtotal", "company_id"],
        limit=LINE_LIMIT, order="id asc")
    if not lines:
        return {}
    oids = sorted({_m2o_id(l.get("order_id")) for l in lines if _m2o_id(l.get("order_id"))})
    pids = sorted({_m2o_id(l.get("product_id")) for l in lines if _m2o_id(l.get("product_id"))})
    orders = {o["id"]: o for o in await _read_chunked(rpc, "purchase.order", oids, ["name", "date_order", "partner_id"])}
    products = {p["id"]: p for p in await _read_chunked(rpc, "product.product", pids, ["ref_old_id", "default_code"])}
    out: dict[str, list[dict]] = {}
    skipped = 0
    for l in lines:
        co = DP_COMPANY.get(_m2o_id(l.get("company_id")))
        o = orders.get(_m2o_id(l.get("order_id")) or -1) or {}
        p = products.get(_m2o_id(l.get("product_id")) or -1) or {}
        code = (p.get("ref_old_id") or "").strip()
        inv = (p.get("default_code") or "").strip()
        qty = float(l.get("product_uom_qty") or 0)
        if not co or not (code or inv) or qty <= 0:
            skipped += 1
            continue
        out.setdefault(co, []).append({
            "line_id": int(l["id"]), "code": code, "inv_id": inv,
            "po": o.get("name") or _m2o(l.get("order_id")) or "", "partner": _m2o(o.get("partner_id")) or "",
            "d": _d(o.get("date_order")), "qty": qty,
            "unit": round(float(l.get("price_subtotal") or 0) / qty, 4),
            "uom_po": _m2o(l.get("product_uom")) or "", "price_po": float(l.get("price_unit") or 0),
        })
    if progress:
        per = " · ".join(f"{k} {len(v):,}" for k, v in out.items())
        progress(f"ราคาซื้อ {sum(len(v) for v in out.values()):,} บรรทัด ({per}) · ข้าม {skipped:,} (ไม่มีรหัส/บริษัทไม่ได้ map)")
    return out


def price_since(log_dir: Path | None = None) -> str | None:
    """เวลา (UTC) ที่ควรดึงต่อจากรอบก่อน — None = ยังไม่เคยส่ง (ดึงทั้งช่วงเดือนที่ตั้ง)"""
    from .dp_sync import load_push_state
    return (load_push_state(log_dir).get("prices") or {}).get("since") or None


def _since_mark() -> str:
    """เวลาเริ่มรอบนี้ − 1 ชม. (UTC) เผื่อบรรทัดที่กำลังถูกแก้ระหว่างดึง — ส่งซ้ำไม่เป็นไร dp นับเฉพาะที่ค่าเปลี่ยน"""
    return (datetime.now(timezone.utc) - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")


def push_po_prices(data: dict, cfg: dict, note: str = "Auto_Approve_Odoo", progress=None, log_dir=None,
                   since_mark: str | None = None) -> dict:
    """ส่ง {company: [rows]} เข้า dp (POST /api/import/po-prices) · จำเวลารอบนี้ไว้เป็น since ของรอบหน้า
    คืน {companies:{co:n}, changed, since, skipped?, reason?} · ต้องเรียก mark = _since_mark() **ก่อน** fetch แล้วส่งมาทาง since_mark"""
    from .dp_sync import _add_written, _client, _now_th, _utc_day, load_push_state, save_push_state

    total = sum(len(v or []) for v in data.values())
    state = load_push_state(log_dir)
    last = state.get("prices") or {}
    mark = since_mark or _since_mark()
    if not total:
        if last.get("since"):                      # ไม่มีของใหม่ → เลื่อนเวลาไปข้างหน้าได้ (รอบหน้าจะได้ไม่ดึงช่วงเดิมซ้ำ)
            state["prices"] = {**last, "since": mark, "ts": _now_th(), "rows": 0, "changed": 0}
            save_push_state(state, log_dir)
        return {"companies": {}, "changed": 0, "since": mark, "skipped": "none",
                "reason": f"ไม่มีบรรทัด PO ใหม่/แก้ตั้งแต่ {last.get('since') or 'รอบแรก'} — ไม่ต้องส่ง"}
    cl = _client(cfg)
    out = {"companies": {}, "changed": 0, "auth": cl.mode, "since": mark}
    for co, rows in data.items():
        if not rows:
            continue
        changed = 0
        for i in range(0, len(rows), CHUNK):
            part = rows[i:i + CHUNK]
            r = cl.post("/api/import/po-prices", {"company": co, "rows": part, "final": i + CHUNK >= len(rows),
                                                  "totals": {"rows": len(rows)}, "note": note})
            changed += int(r.get("changed") or 0)
            if progress:
                progress(f"{co} {min(len(rows), i + CHUNK):,}/{len(rows):,}")
        out["companies"][co] = len(rows)
        out["changed"] += changed
    state["prices"] = {"since": mark, "ts": _now_th(), "utc_day": _utc_day(), "rows": total, "changed": out["changed"], "url": cl.url}
    _add_written(state, out["changed"])
    save_push_state(state, log_dir)
    return out
