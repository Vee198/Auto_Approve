# -*- coding: utf-8 -*-
"""
odoo/vendor_sync.py — ดึงประวัติ PR / PO รายใบจาก Odoo ส่งขึ้น dp (แท็บ "🤝 ผู้ขาย")

READ-ONLY ล้วน — เรียกแค่ search_read / read เท่านั้น ไม่กดปุ่ม ไม่เปลี่ยน state ของเอกสารใดๆ

ทำไมต้องมี: dp รู้ว่า "ใครขายสินค้าตัวไหน" อยู่แล้ว (จาก product.supplierinfo ที่มากับ master_sync)
แต่ไม่รู้ว่า **ผู้ขายรายนั้นส่งของตรงเวลาแค่ไหน / เปิด PO ไปแล้วกี่ใบ / มี PR ค้างรออนุมัติอยู่ไหม**
ไฟล์นี้เติมช่องว่างนั้น โดยส่งเป็น "ระดับหัวเอกสาร" (1 แถว = 1 ใบ) ไม่ส่งรายบรรทัด
เพราะหน้าเว็บไม่ได้ใช้รายบรรทัด และบรรทัดมีเป็นหมื่นทำให้ payload บวมเปล่าๆ

นิยาม "ส่งตรงเวลา" (on_time) — ตัดสินที่ระดับใบ **จากใบรับ (stock.picking ขาเข้า)** (แก้ 15/10/2026):
  รับครบ = มีใบรับ Done อย่างน้อย 1 ใบ และไม่มีใบรับขาเข้าที่ยังเปิดอยู่ (ไม่ใช่ done/cancel)
  วันที่ส่งจริง = max(stock.picking.date_done) ของใบรับที่ Done (UTC → เวลาไทย)
  ตรงเวลา = วันที่ส่งจริง <= max(purchase.order.line.date_planned) (UTC → เวลาไทย)
  ยังมีใบรับเปิดอยู่ / ไม่มีใบรับเลย → on_time = None (ยังตัดสินไม่ได้ ไม่เอาไปคิดเปอร์เซ็นต์)
  late_days = จำนวนวันที่เกินวันนัด (เป็นลบ = มาก่อนกำหนด)
  ⚠ เดิมใช้ purchase.order.line.date_done ทุกบรรทัด — ฟิลด์นี้ไม่ถูกเติมเมื่อรับผ่านใบรับ/backorder
    (PO2604-0425 ใบรับ Done ครบแต่ date_done ว่าง) → PO แบบนี้เคยถูกนับว่า "ยังรับไม่ครบ" ตลอด
  Odoo ที่ไม่มี stock.picking.purchase_id (ไม่ได้ลง purchase_stock) → ถอยไปใช้ date_done แบบเดิม
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

TH_TZ = timezone(timedelta(hours=7))          # เครื่องผู้ใช้ไม่มี tzdata — ห้ามใช้ ZoneInfo (ดู CLAUDE.md ข้อ 9)
DP_COMPANY = {1: "SLC", 2: "Claire", 3: "AAS", 4: "InterLab", 9: "Lumie", 15: "LumieLab"}   # 15 = Lumie Lab (เพิ่ม 20/10/2026 · เดิมชื่อชนกับ Lumie House)
CHUNK = 150
DEFAULT_MONTHS = 24
PO_LIMIT = 8000


def _d(v) -> str | None:
    """datetime/date ของ Odoo → 'YYYY-MM-DD' (ตัด 10 ตัวแรก) · False/None → None"""
    return str(v)[:10] if v else None


def _th_day(v) -> str | None:
    """datetime UTC ของ Odoo ('YYYY-MM-DD HH:MM:SS') → วันที่ไทย 'YYYY-MM-DD' · date ล้วน/False → ตัด 10 ตัว/None
    (เหมือน expiry.utc_to_th_date — ไม่บวก 7 ชม. ส่งของที่รับ 00:00–07:00 ไทยจะเพี้ยนไป 1 วัน)"""
    if not v:
        return None
    t = str(v)
    if len(t) >= 19:
        try:
            return (datetime.strptime(t[:19], "%Y-%m-%d %H:%M:%S") + timedelta(hours=7)).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return t[:10]


async def fetch_receipts(rpc, po_ids: list[int]) -> dict[int, dict] | None:
    """สรุปใบรับขาเข้าต่อ PO: {po_id: {"done": วันรับล่าสุด(ไทย)|None, "n_done": int, "n_open": int}}
    คืน None ถ้าอ่าน stock.picking ไม่ได้ (ไม่มี purchase_id) → ผู้เรียกถอยไปใช้ date_done แบบเดิม"""
    out: dict[int, dict] = {}
    try:
        for i in range(0, len(po_ids), 300):
            part = po_ids[i:i + 300]
            picks = await rpc.search_read(
                "stock.picking", [["purchase_id", "in", part], ["picking_type_code", "=", "incoming"]],
                ["purchase_id", "state", "date_done"], limit=50000)
            for pk in picks:
                pid = _m2o_id(pk.get("purchase_id"))
                if pid is None:
                    continue
                r = out.setdefault(pid, {"done": None, "n_done": 0, "n_open": 0})
                st = pk.get("state")
                if st == "done":
                    r["n_done"] += 1
                    d = _th_day(pk.get("date_done"))
                    if d and (r["done"] is None or d > r["done"]):
                        r["done"] = d
                elif st != "cancel":
                    r["n_open"] += 1
    except Exception as e:  # noqa: BLE001
        print(f"[vendor_sync] อ่านใบรับไม่ได้ ({(str(e).splitlines() or [repr(e)])[0][:120]}) — ใช้ date_done ของบรรทัดแบบเดิม")
        return None
    return out


def _cutoff(months_back: int) -> str:
    d = datetime.now(TH_TZ) - timedelta(days=int(months_back) * 31)
    return d.strftime("%Y-%m-%d 00:00:00")


def _m2o(v):
    """ค่า many2one ของ Odoo มาเป็น [id, name] หรือ False"""
    return (v[1] if isinstance(v, (list, tuple)) and len(v) > 1 else None) if v else None


def _m2o_id(v):
    return (v[0] if isinstance(v, (list, tuple)) and v else None) if v else None


async def fetch_po_docs(rpc, company_ids: list[int], months_back: int = DEFAULT_MONTHS) -> list[dict]:
    """ใบ PO ทั้งหมดในช่วงเวลา พร้อมสรุปการรับของต่อใบ"""
    dom = [["date_order", ">=", _cutoff(months_back)]]
    if company_ids:
        dom.append(["company_id", "in", list(company_ids)])
    orders = await rpc.search_read(
        "purchase.order", dom,
        ["name", "partner_id", "company_id", "state", "date_order", "amount_total"],
        limit=PO_LIMIT, order="date_order desc")
    if not orders:
        return []
    by_id = {o["id"]: o for o in orders}

    # รวมข้อมูลบรรทัดเข้าเป็นรายใบ — ดึงทีละก้อนกัน payload ใหญ่เกิน
    agg: dict[int, dict] = {}
    ids = list(by_id)
    for i in range(0, len(ids), 300):
        part = ids[i:i + 300]
        lines = await rpc.search_read(
            "purchase.order.line", [["order_id", "in", part]],
            ["order_id", "product_qty", "qty_received", "date_planned", "date_done"],
            limit=50000)
        for l in lines:
            oid = _m2o_id(l.get("order_id"))
            if oid is None:
                continue
            a = agg.setdefault(oid, dict(n=0, qty=0.0, recv=0.0, planned=None, done=None, all_done=True))
            a["n"] += 1
            a["qty"] += float(l.get("product_qty") or 0)
            a["recv"] += float(l.get("qty_received") or 0)
            p, dn = _th_day(l.get("date_planned")), _th_day(l.get("date_done"))
            if p and (a["planned"] is None or p > a["planned"]):
                a["planned"] = p
            if dn:
                if a["done"] is None or dn > a["done"]:
                    a["done"] = dn
            else:
                a["all_done"] = False

    rec = await fetch_receipts(rpc, ids)          # None = ใช้ date_done ของบรรทัดแบบเดิม
    out = []
    for oid, o in by_id.items():
        a = agg.get(oid, dict(n=0, qty=0.0, recv=0.0, planned=None, done=None, all_done=False))
        if rec is not None:
            r = rec.get(oid) or {}
            # รับครบ = มีใบรับ Done และไม่มีใบรับเปิดค้าง (backorder ที่ถูกปฏิเสธ = ไม่มีใบเปิด → นับว่าจบตามวันรับล่าสุด)
            a["all_done"] = bool(r.get("n_done")) and not r.get("n_open")
            a["done"] = r.get("done")
        on_time, late = None, None
        if a["all_done"] and a["n"] and a["done"] and a["planned"]:
            late = (datetime.strptime(a["done"], "%Y-%m-%d") - datetime.strptime(a["planned"], "%Y-%m-%d")).days
            on_time = late <= 0
        out.append(dict(
            kind="PO", doc_no=o.get("name") or str(oid), vendor=_m2o(o.get("partner_id")) or "",
            company_id=_m2o_id(o.get("company_id")), state=o.get("state") or "",
            date_order=_d(o.get("date_order")), date_planned=a["planned"],
            date_done=a["done"] if a["all_done"] else None,
            amount=float(o.get("amount_total") or 0),
            qty_ordered=round(a["qty"], 3), qty_received=round(a["recv"], 3), lines_n=a["n"],
            late_days=late, on_time=on_time))
    return out


async def fetch_pr_docs(rpc, company_ids: list[int], months_back: int = DEFAULT_MONTHS) -> list[dict]:
    """ใบ PR ในช่วงเวลา — PR ของที่นี่ไม่มีราคา (ดู CLAUDE.md) จึงไม่ส่ง amount"""
    dom = [["request_date", ">=", _cutoff(months_back)[:10]]]
    if company_ids:
        dom.append(["company_id", "in", list(company_ids)])
    try:
        rows = await rpc.search_read(
            "purchase.request", dom,
            ["name", "state", "company_id", "request_date", "vendor_id"],
            limit=PO_LIMIT, order="request_date desc")
    except Exception:
        return []          # ถ้าโครงสร้าง PR เปลี่ยน อย่าให้ทั้งรอบล้ม — PO ยังมีค่าอยู่
    return [dict(kind="PR", doc_no=r.get("name") or str(r["id"]), vendor=_m2o(r.get("vendor_id")) or "",
                 company_id=_m2o_id(r.get("company_id")), state=r.get("state") or "",
                 date_order=_d(r.get("request_date")), date_planned=None, date_done=None,
                 amount=None, qty_ordered=None, qty_received=None, lines_n=None,
                 late_days=None, on_time=None)
            for r in rows]


async def fetch_vendor_docs(rpc, company_ids=None, months_back: int = DEFAULT_MONTHS, progress=None) -> dict:
    """คืน {dp_company: [rows]} พร้อมส่งเข้า dp"""
    ids = [int(c) for c in (company_ids or DP_COMPANY.keys())]
    if progress:
        progress(f"ดึง PR/PO ย้อนหลัง {months_back} เดือน ({len(ids)} บริษัท)…")
    docs = await fetch_po_docs(rpc, ids, months_back) + await fetch_pr_docs(rpc, ids, months_back)
    out: dict[str, list[dict]] = {}
    for d in docs:
        co = DP_COMPANY.get(d.pop("company_id"))
        if not co:
            continue                    # บริษัทที่ไม่ได้ map ไว้ ข้ามไป ไม่เดา
        out.setdefault(co, []).append(d)
    if progress:
        progress("ได้ " + " · ".join(f"{k} {len(v)} ใบ" for k, v in out.items()) or "ไม่พบเอกสาร")
    return out


FULL_EVERY_DAYS = 7     # ส่งแบบลบทั้งชุดสัปดาห์ละครั้ง (ให้ใบที่ถูกลบใน Odoo หายไปจาก dp) · วันอื่นเขียนเฉพาะที่เปลี่ยน


def push_vendor_docs(data: dict, cfg: dict, note: str = "Auto_Approve_Odoo", progress=None,
                     force: bool = False, full: bool = False, log_dir=None) -> dict:
    """ส่งเข้า dp ทีละบริษัท
    กันโควตาเขียน D1 (21 ก.ย. 2569): เดิมลบ+ใส่ใหม่ทั้งชุดทุกวัน (vendor_docs มีดัชนี 3 ตัว → หลายหมื่นแถว/วัน)
      - ข้อมูลเหมือนรอบก่อนเป๊ะ → ไม่ยิงเลย (เว้นแต่ force)
      - ปกติ → mode "upsert": dp เขียนเฉพาะใบใหม่/ค่าเปลี่ยน ไม่ลบ
      - ครบ 7 วันจากรอบเต็มล่าสุด / ไม่เคยส่งเต็ม / full=True → replace ทั้งชุดแบบเดิม"""
    import hashlib
    import json as _json
    from datetime import date
    from .dp_sync import _add_written, _client, _now_th, _utc_day, load_push_state, save_push_state

    fp = hashlib.md5(_json.dumps(data, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()
    state = load_push_state(log_dir)
    last = state.get("vendor") or {}
    if not force and not full and last.get("fp") == fp:
        return {"companies": {co: len(v or []) for co, v in data.items()}, "auth": None, "skipped": "same",
                "reason": f"ประวัติ PR/PO เหมือนรอบล่าสุด ({last.get('ts', '')}) — ไม่ต้องส่งซ้ำ"}
    try:
        age = (date.fromisoformat(_utc_day()) - date.fromisoformat(last.get("full_day") or "2000-01-01")).days
    except ValueError:
        age = 9999
    do_full = full or age >= FULL_EVERY_DAYS
    mode = "replace" if do_full else "upsert"

    cl = _client(cfg)
    out = {"companies": {}, "auth": None, "mode": mode, "changed": 0}
    written = 0
    for co, rows in data.items():
        sent = co_changed = 0
        if not rows:
            if do_full:
                # ไม่มีเอกสารเลย ก็ยังต้องยิงหนึ่งครั้งเพื่อล้างของเก่าทิ้ง (replace) ไม่งั้นข้อมูลเดือนก่อนค้างหลอกตา
                cl.post("/api/import/vendor-docs", {"company": co, "rows": [], "replace": True,
                                                    "final": True, "totals": {"rows": 0}, "note": note})
        else:
            for i in range(0, len(rows), CHUNK):
                part = rows[i:i + CHUNK]
                r = cl.post("/api/import/vendor-docs", {
                    "company": co, "rows": part, "replace": do_full and i == 0, "mode": mode,
                    "final": i + CHUNK >= len(rows), "totals": {"rows": len(rows)}, "note": note})
                sent += r.get("rows", len(part))
                co_changed += int(r.get("changed") or 0)
        out["changed"] += co_changed
        written += sent * 2 if do_full else co_changed
        out["companies"][co] = sent
        if progress:
            progress(f"ส่ง {co}: {sent} ใบ ({mode})")
    out["auth"] = cl.mode
    state["vendor"] = {"fp": fp, "ts": _now_th(), "utc_day": _utc_day(), "mode": mode,
                       "full_day": _utc_day() if do_full else last.get("full_day"), "companies": out["companies"]}
    _add_written(state, written)
    save_push_state(state, log_dir)
    return out
