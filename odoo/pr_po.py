"""
KPI "ระยะเวลาเปิด PO หลังมี PR" (PR → PO lead time) — 16/11/2026 รอบ 19 · read-only ล้วน

เจ้าของ: "KPI ที่วัดระยะเวลาการเปิดจาก PR ไป PO ว่ากี่วัน เอาไว้ด่าจัดซื้อ — ทำเป็นอีก tab และอยู่ใน Body mail เลย"
คำตอบจากเจ้าของ (16/11/2026): แสดง **ทั้ง 2 แบบ** · แยกตาม **Buyer** · ตั้ง **เป้า SLA** (default 7 วัน) · แสดง **PR ที่ยังไม่เปิด PO (ค้าง)** · ช่วง = **ปีปัจจุบัน**

นิยาม (วัดเป็นวันปฏิทิน ทศนิยม 1 ตำแหน่ง):
  A  PR สร้าง (purchase.request.create_date)  → PO สร้าง (purchase.order.create_date ใบแรกที่ผูกกับ PR นั้น · ไม่นับ PO ที่ cancel)
  B  PR approved ครบทุกขั้น                   → PO สร้าง   (ไม่รวมเวลารอผู้บริหารอนุมัติ จึงเป็นธรรมกับจัดซื้อ)
  SLA วัดกับ B (ถ้าหาวันที่ approved ไม่ได้ → ใช้ A และติดป้าย basis="created")
  ค้าง = PR state approved ที่ยังไม่มี PO (ไม่ cancel) → นับอายุตั้งแต่ approved (ถ้าไม่มีวันที่ approved ใช้วันสร้าง PR)
  Buyer = purchase.order.user_id ของ PO ใบแรก · PR ที่ยังไม่มี PO = ยังไม่มี Buyer (แสดงในตารางค้างแยกต่างหาก)

ตัวเชื่อม PR↔PO: ใช้ `purchase.order.purchase_request_ids` (ฟิลด์ที่ collector.py อ่านอยู่แล้ว) · ถ้าไม่มี → หาจาก fields_get เอง
  (ฟิลด์ใน purchase.order ที่ชี้ purchase.request) · ถ้ายังไม่เจอ = {"error"} อีเมล/Dashboard ไปต่อโดยบอกเหตุผล
  ตั้งเองได้ใน config.yaml → pr_po.link_field (ชื่อฟิลด์ใน purchase.order)
วันที่ PR approved: config pr_po.approved_field → ฟิลด์วันที่ใน purchase.request ที่ชื่อ/ป้ายมีคำว่า approv (ใช้ค่ามากสุด = ขั้นสุดท้าย)
  → ไม่มี = อ่านจากประวัติ tracking ของ state (mail.tracking.value) ตอนเปลี่ยนเป็น "approved" → ไม่มี = B เป็น None
ตรวจว่าเจออะไรบ้าง: เปิด http://127.0.0.1:8765/api/pr_po_diag (read-only)
"""
from __future__ import annotations

import re
import statistics
from datetime import datetime, timedelta

SLA_DAYS = 7
OK_STATES = ("approved", "rfq", "done")          # PR ที่ผ่านการอนุมัติครบแล้ว = เป็นงานของจัดซื้อ
WAIT_STATES = ("draft", "department_approve", "head_of_approve")   # ยังรอคนอนุมัติ = ยังไม่ใช่งานจัดซื้อ
BUCKETS = [("0–3", 0, 3), ("4–7", 4, 7), ("8–14", 8, 14), ("15–30", 15, 30), ("31+", 31, None)]   # label, lo, hi (วัน, จำนวนเต็มปัดลง)


def _dt(v) -> datetime | None:
    if not v:
        return None
    s = str(v)
    try:
        return datetime.strptime(s[:19], "%Y-%m-%d %H:%M:%S") if len(s) > 10 else datetime.strptime(s[:10], "%Y-%m-%d")
    except ValueError:
        return None


def _th(d: datetime | None) -> str:
    return (d + timedelta(hours=7)).strftime("%Y-%m-%d") if d else ""


def _days(a: datetime | None, b: datetime | None) -> float | None:
    """b − a เป็นวัน (ทศนิยม 1) · ต่ำกว่า 0 = 0 (PO ถูกเปิดก่อน approved ครบ)"""
    if not a or not b:
        return None
    return round(max(0.0, (b - a).total_seconds() / 86400), 1)


def _ids(v) -> list[int]:
    """many2many/one2many = [id,…] · many2one = [id, "ชื่อ"] · False = []"""
    if not v:
        return []
    if isinstance(v, int):
        return [v]
    if len(v) == 2 and isinstance(v[0], int) and isinstance(v[1], str):
        return [v[0]]
    return [x for x in v if isinstance(x, int)]


def _chunks(ids: list, size: int = 800):
    for i in range(0, len(ids), size):
        yield ids[i:i + size]


async def _fields(rpc, model: str, attrs=("string", "type", "relation", "selection")) -> dict:
    try:
        return await rpc.call(model, "fields_get", [], {"attributes": list(attrs)})
    except Exception:  # noqa: BLE001 — โมเดลไม่มี/ไม่มีสิทธิ์
        return {}


def pick_link_field(po_fields: dict, forced: str | None = None) -> str | None:
    """ฟิลด์ใน purchase.order ที่ชี้ไป purchase.request · ตั้งใน config ก่อน → purchase_request_ids → ชื่ออื่นที่ relation ตรง"""
    if forced and forced in po_fields:
        return forced
    if "purchase_request_ids" in po_fields and po_fields["purchase_request_ids"].get("relation") == "purchase.request":
        return "purchase_request_ids"
    cands = [n for n, m in po_fields.items() if m.get("relation") == "purchase.request" and m.get("type") in ("many2many", "one2many", "many2one")]
    cands.sort(key=lambda n: (0 if "request" in n else 1, n))
    return cands[0] if cands else None


def pick_approved_fields(pr_fields: dict, forced: str | None = None) -> list[str]:
    """ฟิลด์วันที่ใน purchase.request ที่น่าจะเป็นวัน approve (ทุกขั้น) — ใช้ค่ามากสุดต่อใบ = ขั้นสุดท้าย"""
    if forced and forced in pr_fields:
        return [forced]
    out = []
    for n, m in pr_fields.items():
        if m.get("type") not in ("date", "datetime"):
            continue
        txt = (n + " " + str(m.get("string") or "")).lower()
        if re.search(r"approv|อนุมัติ", txt) and not re.search(r"reject|cancel", txt):
            out.append(n)
    return sorted(out)


async def _tracked_approved(rpc, pr_ids: list[int], pr_fields: dict) -> dict[int, datetime]:
    """วัน approved จากประวัติ chatter: mail.tracking.value ของฟิลด์ state ที่เปลี่ยนเป็นป้าย 'approved' (ใช้ครั้งสุดท้าย)"""
    sel = dict(pr_fields.get("state", {}).get("selection") or [])
    label = str(sel.get("approved") or "Approved").strip().lower()
    tf = await _fields(rpc, "mail.tracking.value", ("type", "relation"))
    fld = "field_id" if "field_id" in tf else ("field" if "field" in tf else None)
    if not fld or "mail_message_id" not in tf:
        return {}
    out: dict[int, datetime] = {}
    for ch in _chunks(pr_ids):
        try:
            vals = await rpc.search_read(
                "mail.tracking.value",
                [["mail_message_id.model", "=", "purchase.request"], ["mail_message_id.res_id", "in", ch], [fld + ".name", "=", "state"]],
                ["mail_message_id", "new_value_char", "create_date"], limit=100000, order="id asc")
        except Exception:  # noqa: BLE001
            return out
        hit = [v for v in vals if str(v.get("new_value_char") or "").strip().lower() == label and v.get("mail_message_id")]
        if not hit:
            continue
        msgs = {m["id"]: m for m in await rpc.read("mail.message", sorted({v["mail_message_id"][0] for v in hit}), ["res_id", "date"])}
        for v in hit:
            m = msgs.get(v["mail_message_id"][0])
            t = _dt(m and m.get("date")) or _dt(v.get("create_date"))
            if m and t and (m["res_id"] not in out or t > out[m["res_id"]]):
                out[m["res_id"]] = t
    return out


async def diagnose(rpc, cfg: dict | None = None) -> dict:
    """ตรวจว่าโมดูลเจอฟิลด์เชื่อม/วัน approved หรือไม่ (read-only) — ใช้กับ /api/pr_po_diag"""
    cfg = cfg or {}
    pof, prf = await _fields(rpc, "purchase.order"), await _fields(rpc, "purchase.request")
    link = pick_link_field(pof, cfg.get("link_field"))
    appr = pick_approved_fields(prf, cfg.get("approved_field"))
    return {"link_field": link, "link_candidates": {n: m.get("relation") for n, m in pof.items() if m.get("relation") == "purchase.request"},
            "approved_fields": appr, "approved_candidates": {n: m.get("string") for n, m in prf.items() if m.get("type") in ("date", "datetime")},
            "state_selection": prf.get("state", {}).get("selection"), "pr_has_fields": sorted(prf)[:400]}


async def fetch_pr_po(rpc, year: int | None = None, company_ids: list[int] | None = None, cfg: dict | None = None) -> dict:
    """อ่าน PR (สร้างในปีนั้น) + PO ที่ผูก แล้วคำนวณ KPI (analyze) · อ่านไม่ได้/หาตัวเชื่อมไม่เจอ → {"error": ...}"""
    cfg = cfg or {}
    sla = int(cfg.get("sla_days") or SLA_DAYS)
    pof, prf = await _fields(rpc, "purchase.order"), await _fields(rpc, "purchase.request")
    link = pick_link_field(pof, cfg.get("link_field"))
    if not link:
        return {"error": "หา field เชื่อม PR↔PO ใน purchase.order ไม่เจอ — ตั้ง pr_po.link_field ใน config.yaml (ดู /api/pr_po_diag)", "sla": sla, "year": year}
    dom: list = [["state", "!=", "cancel"]]
    if year:
        dom += [["create_date", ">=", f"{int(year) - 1}-12-31 17:00:00"], ["create_date", "<=", f"{int(year)}-12-31 16:59:59"]]   # ปีตามเวลาไทย (UTC+7)
    if company_ids:
        dom.append(["company_id", "in", list(company_ids)])
    want = [f for f in ("name", "state", "company_id", "create_date", "request_date", "employee_id", "employee_department_id", "urgency") if f in prf]
    appr_fields = [f for f in pick_approved_fields(prf, cfg.get("approved_field")) if f not in want]
    prs = await rpc.search_read("purchase.request", dom, want + appr_fields, limit=50000, order="id asc")
    pr_ids = [p["id"] for p in prs]
    pos: list[dict] = []
    for ch in _chunks(pr_ids):
        pos += await rpc.search_read("purchase.order", [[link, "in", ch], ["state", "!=", "cancel"]],
                                     ["name", "state", "company_id", "partner_id", "user_id", "create_date", "date_order", link], limit=100000)
    tracked: dict[int, datetime] = {}
    src = "field:" + ",".join(pick_approved_fields(prf, cfg.get("approved_field"))) if appr_fields else "tracking"
    ok_ids = [p["id"] for p in prs if p.get("state") in OK_STATES]
    if not appr_fields and ok_ids:
        tracked = await _tracked_approved(rpc, ok_ids, prf)
        if not tracked:
            src = "none"
    return analyze(prs, pos, link, appr_fields, tracked, src, year, sla)


def analyze(prs: list[dict], pos: list[dict], link: str, appr_fields: list[str], tracked: dict, src: str, year, sla: int = SLA_DAYS) -> dict:
    """prs/pos = ผลอ่านจาก Odoo (ทดสอบได้โดยไม่ต่อ Odoo) → payload ของแท็บ/เมล"""
    now = datetime.utcnow()
    first_po: dict[int, dict] = {}
    for o in pos:
        t = _dt(o.get("create_date"))
        if not t:
            continue
        for pid in _ids(o.get(link)):
            if pid not in first_po or t < first_po[pid]["_t"]:
                first_po[pid] = {**o, "_t": t}
    rows, pending, waiting, unlinked = [], [], 0, 0
    for p in prs:
        st = p.get("state")
        if st == "cancel":
            continue
        created = _dt(p.get("create_date"))
        cands = [_dt(p.get(f)) for f in appr_fields]
        appr = max([c for c in cands if c], default=None) or tracked.get(p["id"])
        co = (p.get("company_id") or [0, ""])[1] if isinstance(p.get("company_id"), (list, tuple)) else ""
        emp = (p.get("employee_id") or [0, ""])[1] if isinstance(p.get("employee_id"), (list, tuple)) else ""
        po = first_po.get(p["id"])
        if po:
            da, db = _days(created, po["_t"]), _days(appr, po["_t"])
            prim = db if db is not None else da
            rows.append({"pr": p.get("name") or "", "company": co, "requester": emp, "state": st,
                         "buyer": (po.get("user_id") or [0, ""])[1] if isinstance(po.get("user_id"), (list, tuple)) else "",
                         "po": po.get("name") or "", "vendor": (po.get("partner_id") or [0, ""])[1] if isinstance(po.get("partner_id"), (list, tuple)) else "",
                         "created": _th(created), "approved": _th(appr), "po_date": _th(po["_t"]),
                         "d_create": da, "d_appr": db, "d": prim, "basis": "approved" if db is not None else "created",
                         "over": prim is not None and prim > sla})
        elif st == "approved":
            base = appr or created
            age = round(max(0.0, (now - base).total_seconds() / 86400), 1) if base else None
            pending.append({"pr": p.get("name") or "", "company": co, "requester": emp, "state": st, "created": _th(created),
                            "approved": _th(appr), "age": age, "basis": "approved" if appr else "created", "over": age is not None and age > sla})
        elif st in WAIT_STATES:
            waiting += 1
        else:
            unlinked += 1      # rfq/done แต่หา PO ที่ผูกไม่เจอ = ข้อมูลไม่ครบ (ไม่นับเข้า KPI)
    pending.sort(key=lambda r: -(r["age"] or 0))
    return {"year": year, "sla": sla, "link_field": link, "approved_src": src, "generated": (now + timedelta(hours=7)).strftime("%d/%m/%Y %H:%M"),
            "rows": rows, "pending": pending, "buyers": buyer_stats(rows, pending, sla), "stats": overall(rows, pending, sla),
            "waiting_approval": waiting, "unlinked": unlinked}


def _agg(vals: list[float]) -> dict:
    return {"avg": round(sum(vals) / len(vals), 1), "med": round(statistics.median(vals), 1), "max": round(max(vals), 1)} if vals else {"avg": None, "med": None, "max": None}


def overall(rows: list[dict], pending: list[dict], sla: int) -> dict:
    prim = [r["d"] for r in rows if r["d"] is not None]
    ca = [r["d_create"] for r in rows if r["d_create"] is not None]
    ap = [r["d_appr"] for r in rows if r["d_appr"] is not None]
    over = sum(1 for v in prim if v > sla)
    old = max([p["age"] for p in pending if p["age"] is not None], default=None)
    return {"n": len(rows), "primary": _agg(prim), "created": _agg(ca), "approved": _agg(ap), "n_approved": len(ap),
            "over": over, "over_pct": round(100 * over / len(prim), 1) if prim else None,
            "pending_n": len(pending), "pending_over": sum(1 for p in pending if p["over"]), "pending_oldest": old}


def buyer_stats(rows: list[dict], pending: list[dict], sla: int) -> list[dict]:
    by: dict[str, list[dict]] = {}
    for r in rows:
        by.setdefault(r.get("buyer") or "(ไม่ระบุ)", []).append(r)
    out = []
    for b, rs in by.items():
        prim = [r["d"] for r in rs if r["d"] is not None]
        ca = [r["d_create"] for r in rs if r["d_create"] is not None]
        over = sum(1 for v in prim if v > sla)
        out.append({"buyer": b, "n": len(rs), "avg": _agg(prim)["avg"], "med": _agg(prim)["med"], "max": _agg(prim)["max"],
                    "avg_create": _agg(ca)["avg"], "over": over, "over_pct": round(100 * over / len(prim), 1) if prim else None})
    out.sort(key=lambda d: (-(d["avg"] if d["avg"] is not None else -1), d["buyer"]))
    return out


def bucket_counts(rows: list[dict]) -> list[dict]:
    res = [{"label": l, "lo": lo, "hi": hi, "n": 0} for l, lo, hi in BUCKETS]
    for r in rows:
        if r["d"] is None:
            continue
        d = int(r["d"])
        for b in res:
            if d >= b["lo"] and (b["hi"] is None or d <= b["hi"]):
                b["n"] += 1
                break
    return res


def kp_payload(kp: dict | None, cap: int = 6000) -> dict | None:
    """ผล analyze → ข้อมูลแท็บ ⏱ PR→PO (จำกัดแถวรายใบ cap แถว ใหม่สุดก่อน)"""
    if not kp:
        return None
    if kp.get("error"):
        return {"error": kp["error"], "sla": kp.get("sla")}
    rows = sorted(kp["rows"], key=lambda r: r.get("po_date") or "", reverse=True)[:cap]
    return {"year": kp.get("year"), "sla": kp["sla"], "approved_src": kp.get("approved_src"), "generated": kp.get("generated"),
            "rows": rows, "pending": kp["pending"][:cap], "buyers": kp["buyers"], "stats": kp["stats"],
            "buckets": bucket_counts(kp["rows"]), "waiting_approval": kp.get("waiting_approval", 0), "unlinked": kp.get("unlinked", 0)}
