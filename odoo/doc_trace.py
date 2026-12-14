"""
🔎 ค้นหา PR / PO แล้วไล่ Timeline ทั้งสาย PR → อนุมัติ → PO → ยืนยัน → รับของ → บิล (18/11/2026) · read-only ล้วน

เจ้าของ (dp): "ขอ Tab ไว้ Search หา PO number, PR Number ดู Timeline ว่าจาก PR ถึงส่งของจนจบ ใช้เวลาตั้งแต่วันไหนถึงวันไหน
  Approve โดยใคร รวม Process กี่วัน — อยากรู้ว่าเปิดซื้อของไปชิ้นหนึ่ง มันไปติดตรงไหน จากใคร วันไหน เวลาไหน"
ที่มา (Odoo):
  purchase.request  — ชื่อ/สร้างโดย/วันสร้าง/state · ประวัติเปลี่ยน state (mail.tracking.value + ผู้เขียน mail.message = คนกด)
  purchase.order    — ผูกกับ PR ด้วย pr_po.pick_link_field (purchase_request_ids …) · buyer (user_id) · ประวัติ state (to approve → purchase …)
  stock.picking     — ใบรับของของ PO (purchase_id หรือ origin = เลข PO) · date_done + ใครกด Validate (tracking state → done)
  account.move      — บิลผู้ขาย (invoice_origin = เลข PO · in_invoice) ถ้ามีสิทธิ์อ่าน
  mail.activity     — งานที่ค้างอยู่บนเอกสาร = "ตอนนี้รอใคร"
เวลาทั้งหมดส่งเป็น UTC 'YYYY-MM-DD HH:MM:SS' + ฟิลด์ th (เวลาไทย) · ฝั่ง dp เรียกผ่าน /api/doc-trace (proxy มาที่ /api/doc_trace ของบอท)
"""
from __future__ import annotations

import asyncio
import time
from datetime import datetime, timedelta

from .pr_po import _fields as _fields_raw, _ids, pick_link_field

# 14/12/2026: เจ้าของ "ค้นหา PR/PO ชอบใช้ไม่ได้ มันบอกเกิน 1-2 นาที" → (1) แคช fields_get ต่อโมเดล 30 นาที (เดิมยิงซ้ำทุกครั้ง ~8 ครั้ง/การค้น)
#   (2) ส่วนที่ไม่ขึ้นต่อกันยิงพร้อมกัน (asyncio.gather) (3) ส่วนเสริม (ประวัติ state / งานค้าง / บิล) มีเพดานเวลา PART_TIMEOUT — ช้าเกิน = ข้าม + บอกในผล
_FCACHE: dict[tuple, tuple[float, dict]] = {}
FIELDS_TTL = 1800
PART_TIMEOUT = 25


async def _fields(rpc, model: str, attrs=("string", "type", "relation", "selection")) -> dict:
    k = (model, tuple(attrs))
    hit = _FCACHE.get(k)
    if hit and time.time() - hit[0] < FIELDS_TTL:
        return hit[1]
    f = await _fields_raw(rpc, model, attrs)
    if f:
        _FCACHE[k] = (time.time(), f)
    return f


async def _part(coro, default, label: str, slow: list):
    """ส่วนเสริมของ Timeline — ช้าเกิน PART_TIMEOUT วินาที หรือ error = คืนค่าว่าง แล้วจดชื่อส่วนไว้บอกผู้ใช้"""
    try:
        return await asyncio.wait_for(coro, PART_TIMEOUT)
    except asyncio.TimeoutError:
        slow.append(label)
        return default
    except Exception:  # noqa: BLE001
        return default

MAX_MATCH = 15


def _dt(v):
    if not v:
        return None
    s = str(v)
    try:
        return datetime.strptime(s[:19], "%Y-%m-%d %H:%M:%S") if len(s) > 10 else datetime.strptime(s[:10], "%Y-%m-%d")
    except ValueError:
        return None


def _th(v) -> str:
    d = _dt(v)
    return (d + timedelta(hours=7)).strftime("%Y-%m-%d %H:%M") if d else ""


def _nm(v) -> str:
    return v[1] if isinstance(v, (list, tuple)) and len(v) > 1 else (v or "") if isinstance(v, str) else ""


def _sel(fields: dict, name: str = "state") -> dict:
    return {k: str(l) for k, l in (fields.get(name, {}).get("selection") or [])}


async def _safe(coro, default):
    try:
        return await coro
    except Exception:  # noqa: BLE001 — โมเดล/ฟิลด์ไม่มีหรือไม่มีสิทธิ์ → ข้ามส่วนนั้น
        return default


async def _state_history(rpc, model: str, ids: list[int]) -> dict[int, list[dict]]:
    """{res_id: [{ts, who, old, new}]} จาก mail.tracking.value ของฟิลด์ state (เรียงเวลา)"""
    if not ids:
        return {}
    tf = await _fields(rpc, "mail.tracking.value", ("type", "relation"))
    fld = "field_id" if "field_id" in tf else ("field" if "field" in tf else None)
    if not fld or "mail_message_id" not in tf:
        return {}
    vals = await _safe(rpc.search_read("mail.tracking.value",
                                       [["mail_message_id.model", "=", model], ["mail_message_id.res_id", "in", ids], [fld + ".name", "=", "state"]],
                                       ["mail_message_id", "old_value_char", "new_value_char", "create_date"], limit=5000, order="id asc"), [])
    if not vals:
        return {}
    mids = sorted({v["mail_message_id"][0] for v in vals if v.get("mail_message_id")})
    msgs = {m["id"]: m for m in await _safe(rpc.read("mail.message", mids, ["res_id", "date", "author_id"]), [])}
    out: dict[int, list[dict]] = {}
    for v in vals:
        m = msgs.get((v.get("mail_message_id") or [0])[0])
        if not m:
            continue
        out.setdefault(m["res_id"], []).append({"ts": m.get("date") or v.get("create_date"), "who": _nm(m.get("author_id")),
                                                "old": v.get("old_value_char") or "", "new": v.get("new_value_char") or ""})
    for k in out:
        out[k].sort(key=lambda e: str(e["ts"]))
    return out


async def _activities(rpc, model: str, ids: list[int]) -> dict[int, list[dict]]:
    if not ids:
        return {}
    acts = await _safe(rpc.search_read("mail.activity", [["res_model", "=", model], ["res_id", "in", ids]],
                                       ["res_id", "user_id", "summary", "activity_type_id", "date_deadline", "create_date"], limit=500), [])
    out: dict[int, list[dict]] = {}
    for a in acts:
        out.setdefault(a["res_id"], []).append({"user": _nm(a.get("user_id")), "what": a.get("summary") or _nm(a.get("activity_type_id")),
                                                "deadline": a.get("date_deadline") or "", "since": a.get("create_date") or "", "since_th": _th(a.get("create_date"))})
    return out


def _want(fields: dict, names) -> list[str]:
    return [f for f in names if f in fields]


async def search(rpc, q: str) -> dict:
    """หาเอกสารที่ชื่อ (เลข) ตรง/คล้าย q · คืน {matches:[{model, id, name, state, date}]}"""
    q = (q or "").strip()
    if len(q) < 3:
        return {"matches": []}
    out = []
    pairs = (("purchase.request", "PR"), ("purchase.order", "PO"))
    res = await asyncio.gather(*[_safe(rpc.search_read(m, [["name", "ilike", q]], ["name", "state", "create_date", "company_id"], limit=MAX_MATCH, order="id desc"), [])
                                 for m, _k in pairs])
    for (model, kind), rows in zip(pairs, res):
        out += [{"model": model, "kind": kind, "id": r["id"], "name": r["name"], "state": r.get("state"), "company": _nm(r.get("company_id")),
                 "created_th": _th(r.get("create_date")), "exact": r["name"].strip().lower() == q.lower()} for r in rows]
    out.sort(key=lambda m: (not m["exact"], m["kind"], m["name"]))
    return {"matches": out[:MAX_MATCH]}


async def trace(rpc, q: str, cfg: dict | None = None, pick: str | None = None) -> dict:
    """q = เลข PR/PO (บางส่วนได้) · pick = 'purchase.order:123' เลือกตัวที่จะไล่ (ถ้าเจอหลายใบ)"""
    cfg = cfg or {}
    found = (await search(rpc, q))["matches"]
    if not found:
        return {"q": q, "matches": [], "error": "ไม่พบ PR/PO ที่ตรงกับ “%s”" % q}
    sel = None
    if pick and ":" in pick:
        m, i = pick.split(":", 1)
        sel = next((x for x in found if x["model"] == m and str(x["id"]) == i), None)
    sel = sel or next((x for x in found if x["exact"]), None) or (found[0] if len(found) == 1 else None)
    if not sel:
        return {"q": q, "matches": found, "need_pick": True}
    slow: list[str] = []
    prf, pof, spf = await asyncio.gather(_fields(rpc, "purchase.request"), _fields(rpc, "purchase.order"), _fields(rpc, "stock.picking"))
    link = pick_link_field(pof, (cfg.get("pr_po") or {}).get("link_field"))
    pr_ids: list[int] = []
    po_ids: list[int] = []
    if sel["model"] == "purchase.request":
        pr_ids = [sel["id"]]
        if link:
            po_ids = [p["id"] for p in await _safe(rpc.search_read("purchase.order", [[link, "in", pr_ids]], ["id"], limit=50), [])]
    else:
        po_ids = [sel["id"]]
        if link:
            p = await _safe(rpc.read("purchase.order", po_ids, [link]), [])
            pr_ids = sorted({i for r in p for i in _ids(r.get(link))})
    pr_sel, po_sel = _sel(prf), _sel(pof)
    async def _none():
        return []
    prs, pos = await asyncio.gather(
        _safe(rpc.read("purchase.request", pr_ids, _want(prf, ["name", "state", "create_date", "create_uid", "employee_id", "employee_department_id",
                                                              "request_date", "urgency", "company_id", "line_ids"])), []) if pr_ids else _none(),
        _safe(rpc.read("purchase.order", po_ids, _want(pof, ["name", "state", "create_date", "create_uid", "user_id", "partner_id", "date_order",
                                                            "date_approve", "date_planned", "amount_total", "currency_id", "company_id", "order_line"])), []) if po_ids else _none())
    po_names = [p["name"] for p in pos]
    pk_dom = [["purchase_id", "in", po_ids]] if "purchase_id" in spf else [["origin", "in", po_names]]
    picks, bills = await asyncio.gather(
        _safe(rpc.search_read("stock.picking", pk_dom, _want(spf, ["name", "state", "create_date", "scheduled_date", "date_done", "origin",
                                                                  "purchase_id", "picking_type_id", "location_dest_id"]), limit=100, order="id asc"), []) if po_ids else _none(),
        _part(rpc.search_read("account.move", [["invoice_origin", "in", po_names], ["move_type", "=", "in_invoice"]],
                              ["name", "state", "create_date", "invoice_date", "create_uid", "payment_state", "amount_total"], limit=50, order="id asc"), [], "บิลผู้ขาย", slow) if po_names else _none())
    pk_sel = _sel(spf)
    pk_ids = [p["id"] for p in picks]
    pk_open = [p["id"] for p in picks if p.get("state") not in ("done", "cancel")]
    h_pr, h_po, h_pk, a_pr, a_po, a_pk = await asyncio.gather(
        _part(_state_history(rpc, "purchase.request", pr_ids), {}, "ประวัติอนุมัติ PR", slow),
        _part(_state_history(rpc, "purchase.order", po_ids), {}, "ประวัติอนุมัติ PO", slow),
        _part(_state_history(rpc, "stock.picking", pk_ids), {}, "ประวัติรับของ", slow),
        _part(_activities(rpc, "purchase.request", pr_ids), {}, "งานค้าง PR", slow),
        _part(_activities(rpc, "purchase.order", po_ids), {}, "งานค้าง PO", slow),
        _part(_activities(rpc, "stock.picking", pk_open), {}, "งานค้างรับของ", slow))
    ev: list[dict] = []

    def add(ts, doc, kind, step, label, who="", extra=""):
        if ts:
            ev.append({"ts": str(ts)[:19], "th": _th(ts), "doc": doc, "kind": kind, "step": step, "label": label, "who": who or "", "extra": extra})

    docs = []
    for p in prs:
        add(p.get("create_date"), p["name"], "PR", "pr_create", "สร้าง PR", _nm(p.get("create_uid")) or _nm(p.get("employee_id")),
            _nm(p.get("employee_department_id")))
        for e in h_pr.get(p["id"], []):
            add(e["ts"], p["name"], "PR", "pr_state", f"{e['old'] or '—'} → {e['new']}", e["who"])
        docs.append({"kind": "PR", "name": p["name"], "state": p.get("state"), "state_lbl": pr_sel.get(p.get("state"), p.get("state")),
                     "by": _nm(p.get("employee_id")) or _nm(p.get("create_uid")), "dept": _nm(p.get("employee_department_id")),
                     "created_th": _th(p.get("create_date")), "lines": len(p.get("line_ids") or []), "company": _nm(p.get("company_id")),
                     "waiting": a_pr.get(p["id"], [])})
    for p in pos:
        add(p.get("create_date"), p["name"], "PO", "po_create", "สร้าง PO (RFQ)", _nm(p.get("create_uid")), "ผู้ขาย " + _nm(p.get("partner_id")))
        for e in h_po.get(p["id"], []):
            add(e["ts"], p["name"], "PO", "po_state", f"{e['old'] or '—'} → {e['new']}", e["who"])
        if p.get("date_approve") and not any(e["new"] and po_sel.get("purchase", "Purchase Order").lower() == e["new"].lower() for e in h_po.get(p["id"], [])):
            add(p.get("date_approve"), p["name"], "PO", "po_confirm", "ยืนยัน PO (date_approve)", "")
        docs.append({"kind": "PO", "name": p["name"], "state": p.get("state"), "state_lbl": po_sel.get(p.get("state"), p.get("state")),
                     "buyer": _nm(p.get("user_id")), "vendor": _nm(p.get("partner_id")), "amount": p.get("amount_total"),
                     "created_th": _th(p.get("create_date")), "approved_th": _th(p.get("date_approve")), "planned_th": _th(p.get("date_planned")),
                     "lines": len(p.get("order_line") or []), "company": _nm(p.get("company_id")), "waiting": a_po.get(p["id"], [])})
    for k in picks:
        add(k.get("create_date"), k["name"], "GR", "gr_create", "สร้างใบรับของ", "", "นัด " + _th(k.get("scheduled_date")))
        hk = h_pk.get(k["id"], [])
        for e in hk:
            add(e["ts"], k["name"], "GR", "gr_state", f"{e['old'] or '—'} → {e['new']}", e["who"])
        if k.get("date_done") and not any(pk_sel.get("done", "Done").lower() == (e["new"] or "").lower() for e in hk):
            add(k.get("date_done"), k["name"], "GR", "gr_done", "รับของเสร็จ (Validate)", "")
        docs.append({"kind": "GR", "name": k["name"], "state": k.get("state"), "state_lbl": pk_sel.get(k.get("state"), k.get("state")),
                     "po": _nm(k.get("purchase_id")) or k.get("origin") or "", "scheduled_th": _th(k.get("scheduled_date")), "done_th": _th(k.get("date_done")),
                     "dest": _nm(k.get("location_dest_id")), "waiting": a_pk.get(k["id"], [])})
    for b in bills:
        add(b.get("create_date"), b["name"] or "(บิลร่าง)", "BILL", "bill_create", "สร้างบิลผู้ขาย", _nm(b.get("create_uid")), "วันที่บิล " + str(b.get("invoice_date") or "–"))
        docs.append({"kind": "BILL", "name": b["name"] or "(ร่าง)", "state": b.get("state"), "state_lbl": b.get("state"), "pay": b.get("payment_state"),
                     "amount": b.get("amount_total"), "created_th": _th(b.get("create_date")), "waiting": []})
    ev.sort(key=lambda e: e["ts"])
    for i, e in enumerate(ev):
        prev = _dt(ev[i - 1]["ts"]) if i else None
        e["gap_h"] = round((_dt(e["ts"]) - prev).total_seconds() / 3600, 1) if prev else None

    # ---- milestones / สรุป ----
    def first(pred):
        return next((e for e in ev if pred(e)), None)

    def last(pred):
        return next((e for e in reversed(ev) if pred(e)), None)
    appr_lbl = pr_sel.get("approved", "Approved").lower()
    conf_lbl = po_sel.get("purchase", "Purchase Order").lower()
    done_lbl = pk_sel.get("done", "Done").lower()
    ms = {
        "pr_create": first(lambda e: e["step"] == "pr_create"),
        "pr_approved": last(lambda e: e["kind"] == "PR" and e["step"] == "pr_state" and e["label"].lower().endswith(appr_lbl)),
        "po_create": first(lambda e: e["step"] == "po_create"),
        "po_confirm": first(lambda e: e["kind"] == "PO" and (e["step"] == "po_confirm" or (e["step"] == "po_state" and e["label"].lower().endswith(conf_lbl)))),
        "gr_first": first(lambda e: e["kind"] == "GR" and (e["step"] == "gr_done" or (e["step"] == "gr_state" and e["label"].lower().endswith(done_lbl)))),
    }
    open_picks = [k for k in picks if k.get("state") not in ("done", "cancel")]
    ms["gr_last"] = None if open_picks else last(lambda e: e["kind"] == "GR" and (e["step"] == "gr_done" or (e["step"] == "gr_state" and e["label"].lower().endswith(done_lbl))))
    ms = {k: ({"ts": v["ts"], "th": v["th"], "who": v["who"], "doc": v["doc"]} if v else None) for k, v in ms.items()}
    start = ev[0]["ts"] if ev else None
    finished = bool(ms["gr_last"])
    end = ms["gr_last"]["ts"] if finished else None
    now = datetime.utcnow()
    total_days = round(((_dt(end) if end else now) - _dt(start)).total_seconds() / 86400, 1) if start else None
    order = ["pr_create", "pr_approved", "po_create", "po_confirm", "gr_first", "gr_last"]
    steps = []
    labels = {"pr_create": "PR สร้าง → อนุมัติครบ", "pr_approved": "อนุมัติ PR → เปิด PO", "po_create": "เปิด PO → ยืนยัน PO",
              "po_confirm": "ยืนยัน PO → รับของครั้งแรก", "gr_first": "รับของครั้งแรก → รับครบ"}
    for a, b in zip(order, order[1:]):
        if ms[a] or ms[b]:
            da, db = _dt(ms[a]["ts"]) if ms[a] else None, _dt(ms[b]["ts"]) if ms[b] else None
            steps.append({"key": a, "label": labels[a], "from_th": ms[a]["th"] if ms[a] else "", "to_th": ms[b]["th"] if ms[b] else "",
                          "days": round((db - da).total_seconds() / 86400, 1) if da and db else None,
                          "open_days": round((now - da).total_seconds() / 86400, 1) if da and not db else None})
    # ---- ตอนนี้ติดที่ไหน ----
    stuck = None
    if not finished:
        waits = [dict(w, doc=d["name"], kind=d["kind"]) for d in docs for w in d.get("waiting") or []]
        lastev = ev[-1] if ev else None
        cur = next((d for d in docs[::-1] if d["kind"] in ("GR", "PO", "PR") and d.get("state") not in ("done", "cancel")), None)
        stuck = {"doc": cur["name"] if cur else (lastev["doc"] if lastev else ""), "state": cur["state_lbl"] if cur else "",
                 "since_th": lastev["th"] if lastev else "", "days": round((now - _dt(lastev["ts"])).total_seconds() / 86400, 1) if lastev else None,
                 "last": lastev["label"] if lastev else "", "last_who": lastev["who"] if lastev else "", "waiting": waits}
    return {"q": q, "matches": found, "selected": sel, "link_field": link, "docs": docs, "events": ev, "milestones": ms, "steps": steps,
            "start_th": _th(start), "end_th": _th(end) if end else "", "finished": finished, "total_days": total_days, "stuck": stuck,
            "generated_th": (now + timedelta(hours=7)).strftime("%Y-%m-%d %H:%M"), "partial": slow}


# ============================================================
#  📦 ค้นจากชื่อสินค้า: ของชิ้นนี้มี PR / PO ค้างไหม · Lot ล่าสุดเข้าครบหรือยัง (18/11/2026) · read-only
# ============================================================
# เจ้าของ: "อยากได้ Tab ที่ Search ชื่อ Product แล้วรู้เลยว่าของชิ้นนี้มีเปิด PR ไปไหม หรือไม่มีเลย เป็น PO ยัง
#   เช่น Nabota 200 U แล้วรู้เลยว่า Lot ล่าสุดเข้ามาครบแล้ว จะสั่งใหม่ก็เปิดเพิ่ม"
# ที่มา: product.product (ชื่อ/รหัส) → product.request.line (+หัว purchase.request) → purchase.order.line (+หัว PO, ยอดสั่ง/รับแล้ว)
#   → stock.move ขาเข้า (picking type incoming, done) + stock.move.line (lot) · ย้อนหลัง days วัน (ค่าตั้งต้น 365)
PR_LINE_MODEL = "product.request.line"
PR_QTY_FIELDS = ("amount_required", "product_qty", "product_uom_qty", "qty", "quantity")
PR_WAIT = ("draft", "department_approve", "head_of_approve")
PO_WAIT = ("draft", "sent", "to approve")


async def product_search(rpc, q: str, limit: int = 20) -> list[dict]:
    q = (q or "").strip()
    toks = [t for t in q.split() if t]
    if not toks:
        return []
    pf = await _fields(rpc, "product.product")
    dom_name = [["name", "ilike", t] for t in toks]
    doms = [dom_name, [["default_code", "ilike", q]]]
    if "ref_old_id" in pf:
        doms.append([["ref_old_id", "ilike", q]])
    want = _want(pf, ["display_name", "name", "default_code", "ref_old_id", "uom_id", "company_id"])
    seen, out = set(), []
    for d in doms:
        for p in await _safe(rpc.search_read("product.product", d, want, limit=limit, order="id desc"), []):
            if p["id"] in seen:
                continue
            seen.add(p["id"])
            out.append({"id": p["id"], "name": p.get("display_name") or p.get("name"), "code": p.get("default_code") or "",
                        "ref": p.get("ref_old_id") or "", "uom": _nm(p.get("uom_id")), "company": _nm(p.get("company_id"))})
    ql = q.lower()
    out.sort(key=lambda p: (not (p["code"].lower() == ql or p["ref"].lower() == ql), len(p["name"] or "")))
    return out[:limit]


async def product_trace(rpc, q: str, cfg: dict | None = None, pick: str | None = None, days: int = 365) -> dict:
    cfg = cfg or {}
    now = datetime.utcnow()
    since = (now - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    if pick:
        prods = await _safe(rpc.read("product.product", [int(pick)], ["display_name", "default_code", "uom_id"]), [])
        found = [{"id": p["id"], "name": p.get("display_name"), "code": p.get("default_code") or "", "uom": _nm(p.get("uom_id"))} for p in prods]
        sel = found[0] if found else None
    else:
        found = await product_search(rpc, q)
        ql = (q or "").strip().lower()
        exact = [p for p in found if p["code"].lower() == ql or p["ref"].lower() == ql]
        sel = exact[0] if len(exact) == 1 else (found[0] if len(found) == 1 else None)
    if not found:
        return {"q": q, "matches": [], "error": "ไม่พบสินค้าที่ชื่อ/รหัสตรงกับ “%s”" % q}
    if not sel:
        return {"q": q, "matches": found, "need_pick": True}
    pid = sel["id"]
    # ---- PR lines ----
    lf = await _fields(rpc, PR_LINE_MODEL)
    rel = next((n for n, m in lf.items() if m.get("type") == "many2one" and m.get("relation") == "purchase.request"), None)
    qf = next((f for f in PR_QTY_FIELDS if f in lf), None)
    prl = await _safe(rpc.search_read(PR_LINE_MODEL, [["product_id", "=", pid], ["create_date", ">=", since]],
                                      [f for f in (rel, qf, "create_date") if f], limit=200, order="id desc"), []) if rel else []
    pr_ids = sorted({_ids(l.get(rel))[0] for l in prl if _ids(l.get(rel))})
    prf = await _fields(rpc, "purchase.request")
    prs = {p["id"]: p for p in await _safe(rpc.read("purchase.request", pr_ids, _want(prf, ["name", "state", "create_date", "employee_id", "company_id"])), [])} if pr_ids else {}
    pr_sel = _sel(prf)
    # ---- PO lines ----
    pol = await _safe(rpc.search_read("purchase.order.line", [["product_id", "=", pid], ["create_date", ">=", since]],
                                      ["order_id", "product_qty", "qty_received", "date_planned", "state", "product_uom", "create_date"], limit=200, order="id desc"), [])
    po_ids = sorted({_ids(l.get("order_id"))[0] for l in pol if _ids(l.get("order_id"))})
    pof = await _fields(rpc, "purchase.order")
    link = pick_link_field(pof, (cfg.get("pr_po") or {}).get("link_field"))
    pos = {p["id"]: p for p in await _safe(rpc.read("purchase.order", po_ids, _want(pof, ["name", "state", "date_order", "date_approve", "partner_id", "user_id", "company_id"] + ([link] if link else []))), [])} if po_ids else {}
    po_sel = _sel(pof)
    pr2po: dict[int, list[str]] = {}
    for p in pos.values():
        for i in _ids(p.get(link)) if link else []:
            pr2po.setdefault(i, []).append(p["name"])
    # ---- receipts (incoming done) ----
    smf = await _fields(rpc, "stock.move")
    rdom = [["product_id", "=", pid], ["state", "=", "done"], ["date", ">=", since]]
    rdom.append(["picking_code", "=", "incoming"] if "picking_code" in smf else ["picking_type_id.code", "=", "incoming"])
    qty_f = "quantity" if "quantity" in smf and "quantity_done" not in smf else ("quantity_done" if "quantity_done" in smf else "product_uom_qty")
    moves = await _safe(rpc.search_read("stock.move", rdom, _want(smf, ["date", qty_f, "product_uom_qty", "picking_id", "origin", "location_dest_id", "purchase_line_id"]),
                                        limit=50, order="date desc"), [])
    mlots: dict[int, list[str]] = {}
    if moves:
        mlf = await _fields(rpc, "stock.move.line")
        for ml in await _safe(rpc.search_read("stock.move.line", [["move_id", "in", [m["id"] for m in moves]]], _want(mlf, ["move_id", "lot_id", "lot_name", "expiration_date"]), limit=500), []):
            nm = _nm(ml.get("lot_id")) or ml.get("lot_name") or ""
            if nm:
                mlots.setdefault(_ids(ml.get("move_id"))[0], []).append(nm)
    # ---- assemble ----
    pr_rows = []
    for l in prl:
        p = prs.get(_ids(l.get(rel))[0]) if _ids(l.get(rel)) else None
        if not p:
            continue
        st = p.get("state")
        conv = pr2po.get(p["id"], [])
        status = ("ยกเลิก" if st == "cancel" else f"มี PO แล้ว ({', '.join(conv)})" if conv else "รออนุมัติ" if st in PR_WAIT
                  else "อนุมัติแล้ว — ยังไม่เปิด PO" if st == "approved" else pr_sel.get(st, st))
        pr_rows.append({"name": p["name"], "state": st, "state_lbl": pr_sel.get(st, st), "qty": l.get(qf) if qf else None, "created_th": _th(p.get("create_date")),
                        "by": _nm(p.get("employee_id")), "company": _nm(p.get("company_id")), "pos": conv, "status": status,
                        "open": st not in ("cancel", "done", "rfq") and not conv})
    po_rows = []
    for l in pol:
        p = pos.get(_ids(l.get("order_id"))[0]) if _ids(l.get("order_id")) else None
        if not p:
            continue
        st, oq, rq = p.get("state"), float(l.get("product_qty") or 0), float(l.get("qty_received") or 0)
        out = max(0.0, oq - rq)
        status = ("ยกเลิก" if st == "cancel" else "รอยืนยัน PO" if st in PO_WAIT else "รับครบแล้ว" if out <= 1e-9 else f"ค้างรับ {round(out, 2):g}" if rq > 0 else "ยังไม่ได้รับของ")
        po_rows.append({"name": p["name"], "state": st, "state_lbl": po_sel.get(st, st), "ordered": oq, "received": rq, "outstanding": round(out, 3),
                        "uom": _nm(l.get("product_uom")), "vendor": _nm(p.get("partner_id")), "buyer": _nm(p.get("user_id")),
                        "date_th": _th(p.get("date_order")), "planned_th": _th(l.get("date_planned")), "company": _nm(p.get("company_id")),
                        "status": status, "open": st not in ("cancel",) and (st in PO_WAIT or out > 1e-9)})
    rc_rows = [{"date_th": _th(m.get("date")), "qty": m.get(qty_f) or m.get("product_uom_qty"), "picking": _nm(m.get("picking_id")), "origin": m.get("origin") or "",
                "dest": _nm(m.get("location_dest_id")), "lots": sorted(set(mlots.get(m["id"], [])))} for m in moves]
    open_po = [r for r in po_rows if r["open"] and r["state"] not in PO_WAIT]
    wait_po = [r for r in po_rows if r["open"] and r["state"] in PO_WAIT]
    open_pr = [r for r in pr_rows if r["open"]]
    last = rc_rows[0] if rc_rows else None
    if open_po:
        tot = round(sum(r["outstanding"] for r in open_po), 3)
        verdict = {"k": "po_open", "txt": f"🚚 มี PO ค้างรับ {tot:g} {open_po[0]['uom']} ({', '.join(r['name'] for r in open_po)}) — ของกำลังมา ยังไม่ต้องเปิดใหม่ (ตามเร่งผู้ขายแทน)"}
    elif wait_po:
        verdict = {"k": "po_wait", "txt": f"⏳ มี PO รอยืนยัน ({', '.join(r['name'] for r in wait_po)}) — ยังไม่ต้องเปิด PR ใหม่ ตามให้ยืนยัน PO"}
    elif open_pr:
        verdict = {"k": "pr_open", "txt": f"📝 มี PR ค้าง ({', '.join(r['name'] + ' · ' + r['status'] for r in open_pr)}) — ยังไม่ต้องเปิดซ้ำ ตามให้อนุมัติ/เปิด PO"}
    elif last:
        verdict = {"k": "clear", "txt": f"✅ ไม่มี PR/PO ค้าง — ของเข้าครั้งล่าสุด {last['date_th']} จำนวน {last['qty']:g}{(' · Lot ' + ', '.join(last['lots'])) if last['lots'] else ''} → ถ้าจะสั่งใหม่ เปิด PR ได้เลย"}
    else:
        verdict = {"k": "none", "txt": f"⚪ ไม่มีการเปิด PR/PO และไม่มีของเข้าในรอบ {days} วัน — ถ้าต้องใช้ เปิด PR ใหม่ได้"}
    return {"q": q, "matches": found, "product": sel, "days": days, "verdict": verdict, "prs": pr_rows, "pos": po_rows, "receipts": rc_rows,
            "last_receipt": last, "generated_th": (now + timedelta(hours=7)).strftime("%Y-%m-%d %H:%M")}
