"""
ดึงรายการ PO / PR / SO ที่รอคุณ approve
ใช้ 2 ชั้นเช็คกัน: (1) state + visibility flag ของ record  (2) mail.activity ที่ assign ถึงคุณ

**SO ต่างจาก PO/PR** (ตรวจกับระบบจริง 15/09/2026, read-only): `sale.order` ของ SLC **ไม่มี state อนุมัติแยก**
มีแค่ draft → sale ตามมาตรฐาน Odoo · ปุ่มคัสตอม "Prepared By" (`action_prepared_by`, เงื่อนไข `is_click_prepare_by`)
เป็นของ "ผู้จัดทำ" ซึ่งพนักงานขายเซ็นไปก่อนแล้ว (ช่อง `so_approve_by` บนฟอร์มชื่อ "Prepare by") — ไม่ใช่ของเจ้าของบอท
→ **ไม่มี flag ใดบอกได้ว่าใบไหน "รอเจ้าของ"** ตัวเดียวที่เชื่อได้คือ `mail.activity` ชนิด "Sale Approval" (id 126) ที่ส่งถึง uid
จึงเก็บ SO แบบ **activity-only** (draft/sent ทั้งหมดมี 64 ใบ แต่ที่ส่งถึงเจ้าของจริงมีแค่ 4 — ถ้าเอาทั้งหมดจะจมใบค้างเก่า)
และปุ่มที่กดคือ **Confirm มาตรฐาน** (`action_confirm`, draft → sale) — เจ้าของยืนยันเองเมื่อ 15/09/2026
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

# เวลาไทย = UTC+7 คงที่ (ไม่มี DST) → ไม่ใช้ ZoneInfo เพราะ Python บน Windows ไม่มีฐานข้อมูล tz (ต้อง pip tzdata)
TZ = timezone(timedelta(hours=7), "Asia/Bangkok")


def _local(dt_utc: str | bool) -> str:
    """Odoo เก็บ datetime เป็น UTC ('YYYY-MM-DD HH:MM:SS') → ISO เวลาไทย"""
    if not dt_utc:
        return ""
    try:
        return datetime.strptime(str(dt_utc)[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).astimezone(TZ).isoformat(timespec="seconds")[:19]
    except ValueError:
        return ""

from .executor import reject_step_for
from .models import Line, PendingDoc
from .rpc import OdooRPC

PO_STATE_LABEL = {"draft": "RFQ", "sent": "RFQ Sent", "to verify": "To Verify",
                  "to approve": "To Approve", "purchase": "Purchase Order",
                  "done": "Locked", "cancel": "Cancelled"}
PR_STATE_LABEL = {"draft": "Draft", "department_approve": "รอ Dept Manager",
                  "head_of_approve": "รอ Head of Dept", "approved": "Approved",
                  "rfq": "RFQ", "done": "Done", "cancel": "Cancel"}
SO_STATE_LABEL = {"draft": "Quotation", "sent": "Quotation Sent", "sale": "Sales Order",
                  "done": "Locked", "cancel": "Cancelled"}

# --- PO ---------------------------------------------------------------------
PO_PENDING_STATES = ["draft", "sent"]
PO_FIELDS = ["name", "state", "company_id", "partner_id", "amount_untaxed", "amount_total", "date_order", "create_date",
             "user_id", "create_uid", "notes", "purchase_request_ids", "origin",
             "is_manager_approval", "is_click_head_approval", "is_rfq"]
PO_LINE_FIELDS = ["order_id", "product_id", "product_qty", "product_uom", "price_unit", "price_subtotal"]

# --- PR ---------------------------------------------------------------------
PR_PENDING_STATES = ["department_approve", "head_of_approve"]
PR_FIELDS = ["name", "state", "company_id", "employee_id", "employee_department_id", "request_date", "create_date",
             "urgency", "purchase_type", "description", "purchase_objective", "vendor_id",
             "is_dept_manager", "is_head_dept_manager"]
PR_LINE_FIELDS = ["product_request_id", "item_no", "product_id", "amount_required",
                  "product_uom", "remark", "description"]

# --- SO ---------------------------------------------------------------------
SO_PENDING_STATES = ["draft", "sent"]           # กด Confirm ได้เฉพาะ 2 state นี้
SO_FIELDS = ["name", "state", "company_id", "partner_id", "amount_total", "date_order", "create_date",
             "user_id", "so_approve_by", "so_approve_date", "note", "client_order_ref"]
SO_LINE_FIELDS = ["order_id", "product_id", "product_uom_qty", "product_uom", "price_unit", "price_subtotal"]


def _m2o(v) -> str:
    return v[1] if isinstance(v, (list, tuple)) and len(v) > 1 else ""


def _strip_html(s: str | bool) -> str:
    if not s:
        return ""
    import re
    return re.sub(r"<[^>]+>", " ", str(s)).replace("&nbsp;", " ").strip()


class Collector:
    def __init__(self, rpc: OdooRPC, uid: int, odoo_url: str, company_ids: list[int], flag_cfg: dict, mailer=None,
                 so_cfg: dict | None = None):
        self.rpc = rpc
        self.mailer = mailer   # ถ้ามี → ดึงสถานะคำถาม/คำตอบจาก chatter
        self.uid = uid
        self.odoo_url = odoo_url.rstrip("/")
        self.company_ids = list(company_ids)            # บริษัทของ PO/PR
        self.flag_cfg = flag_cfg or {}
        so = so_cfg or {}
        # SO ตั้งบริษัทแยกได้ (เจ้าของเลือก 15/09/2026) — SO ที่รอเขาอยู่คนละบริษัทกับ PR/PO
        self.so_enabled = bool(so.get("enabled", True))
        self.so_company_ids = [int(c) for c in (so.get("companies") or company_ids)]

    def _url(self, model: str, rec_id: int, company_id: int) -> str:
        # cids = บริษัทของใบนั้นก่อน ตามด้วยบริษัทอื่นที่อนุญาต → เปิดแล้วเห็น record ทันที
        cids = ",".join(str(c) for c in [company_id] + [c for c in self.company_ids if c != company_id])
        return f"{self.odoo_url}/web#id={rec_id}&model={model}&view_type=form&cids={cids}"

    async def my_activities(self) -> dict[str, set[int]]:
        acts = await self.rpc.search_read(
            "mail.activity",
            [["user_id", "=", self.uid], ["res_model", "in", ["purchase.order", "purchase.request", "sale.order"]]],
            ["res_model", "res_id", "activity_type_id", "date_deadline", "create_date"], limit=2000)
        out: dict[str, set[int]] = defaultdict(set)
        self.activity_created: dict[tuple[str, int], str] = {}   # เวลาที่งานถูกส่งถึงคุณ (เริ่มรอ)
        for a in acts:
            out[a["res_model"]].add(a["res_id"])
            key = (a["res_model"], a["res_id"])
            t = _local(a.get("create_date"))
            if t and (key not in self.activity_created or t < self.activity_created[key]):
                self.activity_created[key] = t
        return out

    # ------------------------------------------------------------------ PO
    async def collect_po(self, act_ids: set[int]) -> list[PendingDoc]:
        recs = await self.rpc.search_read(
            "purchase.order",
            [["state", "in", PO_PENDING_STATES], ["company_id", "in", self.company_ids]],
            PO_FIELDS, limit=2000, order="date_order desc")
        # ใบที่มี activity ถึงคุณแต่ state ไม่อยู่ในกลุ่มรอ → เอามาโชว์ในกลุ่ม "ต้องดูเอง"
        extra_ids = [i for i in act_ids if i not in {r["id"] for r in recs}]
        extras = await self.rpc.read("purchase.order", extra_ids, PO_FIELDS) if extra_ids else []

        docs: list[PendingDoc] = []
        for r in recs + extras:
            ready_flag = r["state"] in PO_PENDING_STATES and bool(r.get("is_manager_approval")) \
                and bool(r.get("is_click_head_approval"))
            has_act = r["id"] in act_ids
            if r["state"] == "cancel":
                continue  # 18/12/2026: เจ้าของสั่งซ่อนใบ PO ที่ Cancelled ทั้งแถว (ไม่แตะ activity ใน Odoo)
            if not ready_flag and not has_act:
                continue  # ไม่เกี่ยวกับคุณ
            d = PendingDoc(
                kind="PO", model="purchase.order", id=r["id"], name=r["name"],
                state=r["state"], state_label=PO_STATE_LABEL.get(r["state"], r["state"]),
                company=_m2o(r.get("company_id")), company_id=(r.get("company_id") or [0])[0],
                partner=_m2o(r["partner_id"]), amount=r.get("amount_total"),
                date=(r.get("date_order") or "")[:10], owner=_m2o(r.get("user_id")) or _m2o(r.get("create_uid")),
                notes=_strip_html(r.get("notes")), url=self._url("purchase.order", r["id"], (r.get("company_id") or [0])[0]),
                steps=["action_sign_prepare"], ready=ready_flag, has_activity=has_act,
                # ปุ่มตีกลับของ PO ใช้เงื่อนไขเดียวกับปุ่ม approve เป๊ะ (ยืนยันจาก attrs ของปุ่มจริง 19/09/2026)
                can_reject=bool(ready_flag and reject_step_for("purchase.order", r["state"])),
                created_at=_local(r.get("create_date")),
                requested_at=getattr(self, "activity_created", {}).get(("purchase.order", r["id"]), ""),
            )
            if not ready_flag:
                d.reason = f"state={d.state_label}" + ("" if r.get("is_click_head_approval") else ", ยังไม่ถูกส่ง Head Approval")
            elif not has_act:
                d.flags.append("ไม่มี activity ถึงคุณ (อาจเป็นของ approver คนอื่น)")
            docs.append(d)

        await self._attach_po_lines(docs)
        await self._flag_po(docs)
        return docs

    async def _attach_po_lines(self, docs: list[PendingDoc]) -> None:
        ids = [d.id for d in docs]
        if not ids:
            return
        lines = await self.rpc.search_read("purchase.order.line", [["order_id", "in", ids]],
                                           PO_LINE_FIELDS, limit=5000)
        by_order: dict[int, list[Line]] = defaultdict(list)
        for l in lines:
            by_order[l["order_id"][0]].append(Line(
                product=_m2o(l["product_id"]), qty=l["product_qty"], uom=_m2o(l["product_uom"]),
                price_unit=l["price_unit"], subtotal=l["price_subtotal"]))
        for d in docs:
            d.lines = by_order.get(d.id, [])

    async def _flag_po(self, docs: list[PendingDoc]) -> None:
        thr = float(self.flag_cfg.get("amount_threshold", 0) or 0)
        stale = int(self.flag_cfg.get("stale_days", 0) or 0)
        # vendor ใหม่ = ไม่เคยมี PO state purchase/done มาก่อน
        partner_names = {d.partner for d in docs if d.partner}
        known: set[str] = set()
        if partner_names and self.flag_cfg.get("new_vendor", True):
            grp = await self.rpc.read_group(
                "purchase.order",
                [["state", "in", ["purchase", "done"]], ["partner_id.name", "in", list(partner_names)]],
                ["partner_id", "company_id"], ["partner_id", "company_id"])
            known = {(_m2o(g["partner_id"]), (g.get("company_id") or [0])[0]) for g in grp}
        today = date.today()
        for d in docs:
            if thr and d.amount and d.amount >= thr:
                d.flags.append(f"ยอด ≥ {thr:,.0f}")
            if d.partner and (d.partner, d.company_id) not in known and self.flag_cfg.get("new_vendor", True):
                d.flags.append("vendor ใหม่ (ไม่เคยมี PO สำเร็จในบริษัทนี้)")
            if stale and d.date:
                try:
                    age = (today - datetime.strptime(d.date, "%Y-%m-%d").date()).days
                    if age >= stale:
                        d.flags.append(f"ค้าง {age} วัน")
                except ValueError:
                    pass
            if not d.lines:
                d.flags.append("ไม่มีรายการสินค้า")

    # ------------------------------------------------------------------ PR
    async def collect_pr(self, act_ids: set[int]) -> list[PendingDoc]:
        recs = await self.rpc.search_read(
            "purchase.request",
            [["state", "in", PR_PENDING_STATES], ["company_id", "in", self.company_ids]],
            PR_FIELDS, limit=3000, order="request_date desc")
        extra_ids = [i for i in act_ids if i not in {r["id"] for r in recs}]
        extras = await self.rpc.read("purchase.request", extra_ids, PR_FIELDS) if extra_ids else []

        docs: list[PendingDoc] = []
        for r in recs + extras:
            st = r["state"]
            steps: list[str] = []
            if st == "department_approve" and r.get("is_dept_manager"):
                steps.append("action_approve_dept_manager")
                if r.get("is_head_dept_manager"):
                    steps.append("action_approve_head_manager")
            elif st == "head_of_approve" and r.get("is_head_dept_manager"):
                steps.append("action_approve_head_manager")
            has_act = r["id"] in act_ids
            if not steps and not has_act:
                continue
            d = PendingDoc(
                kind="PR", model="purchase.request", id=r["id"], name=r["name"],
                state=st, state_label=PR_STATE_LABEL.get(st, st),
                company=_m2o(r.get("company_id")), company_id=(r.get("company_id") or [0])[0],
                partner=_m2o(r.get("employee_id")), department=_m2o(r.get("employee_department_id")),
                date=r.get("request_date") or "", owner=_m2o(r.get("vendor_id")),
                notes=" ".join(x for x in [str(r.get("purchase_objective") or ""), str(r.get("description") or "")] if x).strip(),
                url=self._url("purchase.request", r["id"], (r.get("company_id") or [0])[0]),
                steps=steps, ready=bool(steps), has_activity=has_act,
                # PR ตีกลับได้เฉพาะขั้นที่เราเป็น approver จริง — flag เดียวกับปุ่ม approve ของขั้นนั้น
                can_reject=bool(reject_step_for("purchase.request", st) and (
                    (st == "department_approve" and r.get("is_dept_manager"))
                    or (st == "head_of_approve" and r.get("is_head_dept_manager")))),
                created_at=_local(r.get("create_date")),
                requested_at=getattr(self, "activity_created", {}).get(("purchase.request", r["id"]), ""),
            )
            if r.get("urgency") == "high":
                d.flags.append("Urgency: HIGH")
            if not steps:
                d.reason = f"state={d.state_label} หรือคุณไม่ใช่ approver ของใบนี้"
            docs.append(d)

        await self._attach_pr_lines(docs)
        stale = int(self.flag_cfg.get("stale_days", 0) or 0)
        today = date.today()
        for d in docs:
            if stale and d.date:
                try:
                    age = (today - datetime.strptime(d.date, "%Y-%m-%d").date()).days
                    if age >= stale:
                        d.flags.append(f"ค้าง {age} วัน")
                except ValueError:
                    pass
            if not d.lines:
                d.flags.append("ไม่มีรายการสินค้า")
        return docs

    async def _attach_pr_lines(self, docs: list[PendingDoc]) -> None:
        ids = [d.id for d in docs]
        if not ids:
            return
        lines = await self.rpc.search_read("product.request.line", [["product_request_id", "in", ids]],
                                           PR_LINE_FIELDS, limit=5000, order="item_no")
        by_req: dict[int, list[Line]] = defaultdict(list)
        for l in lines:
            by_req[l["product_request_id"][0]].append(Line(
                product=_m2o(l["product_id"]) or str(l.get("description") or ""),
                qty=l["amount_required"], uom=_m2o(l["product_uom"]),
                remark=str(l.get("remark") or "")))
        for d in docs:
            d.lines = by_req.get(d.id, [])

    # ------------------------------------------------------------------ SO
    async def collect_so(self, act_ids: set[int]) -> list[PendingDoc]:
        """SO = เฉพาะใบที่มี activity ถึงเรา (ดูเหตุผลที่หัวไฟล์) — ใบ draft/sent ที่ไม่มี activity ไม่ใช่งานของเรา"""
        if not self.so_enabled or not act_ids:
            return []
        recs = await self.rpc.read("sale.order", sorted(act_ids), SO_FIELDS)
        docs: list[PendingDoc] = []
        for r in recs:
            co_id = (r.get("company_id") or [0])[0]
            if self.so_company_ids and co_id not in self.so_company_ids:
                continue                       # ใบของบริษัทที่ไม่ได้ตั้งไว้ใน config → ไม่ใช่ขอบเขตของเรา
            st = r["state"]
            ready = st in SO_PENDING_STATES    # ไม่มี flag ให้เช็ค — Odoo ตัดสินจาก state อย่างเดียว
            d = PendingDoc(
                kind="SO", model="sale.order", id=r["id"], name=r["name"],
                state=st, state_label=SO_STATE_LABEL.get(st, st),
                company=_m2o(r.get("company_id")), company_id=co_id,
                partner=_m2o(r.get("partner_id")), amount=r.get("amount_total"),
                date=(r.get("date_order") or "")[:10],
                owner=_m2o(r.get("user_id")),      # พนักงานขายเจ้าของใบ
                department=str(r.get("so_approve_by") or ""),   # ช่อง "Prepare by" บนฟอร์ม (พนักงานขายเซ็นไว้)
                notes=_strip_html(r.get("note")) or str(r.get("client_order_ref") or ""),
                url=self._url("sale.order", r["id"], co_id),
                steps=["action_confirm"] if ready else [], ready=ready, has_activity=True,
                created_at=_local(r.get("create_date")),
                requested_at=getattr(self, "activity_created", {}).get(("sale.order", r["id"]), ""),
            )
            if not ready:
                # เจอจริงตอนตรวจ 15/09/2026: มี activity ค้างบนใบที่ถูก cancel ไปแล้ว 2 ใบ — โชว์ไว้ให้เห็นว่าเคลียร์ได้
                d.reason = f"state={d.state_label} — กด Confirm ไม่ได้ (ปิด activity ใน Odoo ได้เลย)"
            docs.append(d)

        await self._attach_so_lines(docs)
        stale = int(self.flag_cfg.get("stale_days", 0) or 0)
        thr = float(self.flag_cfg.get("amount_threshold", 0) or 0)
        today = date.today()
        for d in docs:
            if thr and d.amount and d.amount >= thr:
                d.flags.append(f"ยอด ≥ {thr:,.0f}")
            if stale and d.date:
                try:
                    age = (today - datetime.strptime(d.date, "%Y-%m-%d").date()).days
                    if age >= stale:
                        d.flags.append(f"ค้าง {age} วัน")
                except ValueError:
                    pass
            if not d.lines:
                d.flags.append("ไม่มีรายการสินค้า")
        return docs

    async def _attach_so_lines(self, docs: list[PendingDoc]) -> None:
        ids = [d.id for d in docs]
        if not ids:
            return
        lines = await self.rpc.search_read("sale.order.line", [["order_id", "in", ids]], SO_LINE_FIELDS, limit=5000)
        by_order: dict[int, list[Line]] = defaultdict(list)
        for l in lines:
            by_order[l["order_id"][0]].append(Line(
                product=_m2o(l["product_id"]), qty=l["product_uom_qty"], uom=_m2o(l["product_uom"]),
                price_unit=l["price_unit"], subtotal=l["price_subtotal"]))
        for d in docs:
            d.lines = by_order.get(d.id, [])

    # ------------------------------------------------------------------ all
    async def collect(self) -> dict:
        acts = await self.my_activities()
        po = await self.collect_po(acts.get("purchase.order", set()))
        pr = await self.collect_pr(acts.get("purchase.request", set()))
        try:
            so = await self.collect_so(acts.get("sale.order", set()))
        except Exception as e:  # noqa: BLE001 — SO เป็นของใหม่ ห้ามให้ล้มทั้งหน้า Review
            print(f"[collector] ดึง SO ไม่ได้: {e}")
            so = []
        if self.mailer:
            for model, docs in (("purchase.order", po), ("purchase.request", pr), ("sale.order", so)):
                try:
                    th = await self.mailer.threads(model, [d.id for d in docs])
                except Exception as e:  # noqa: BLE001 — ไม่ให้เรื่อง chatter ทำให้หน้า Review ล่ม
                    print(f"[collector] อ่าน chatter {model} ไม่ได้: {e}")
                    th = {}
                for d in docs:
                    t = th.get(d.id)
                    d.thread = t if t and t.get("asked") else None
        return {"po": [d.to_dict() for d in po], "pr": [d.to_dict() for d in pr], "so": [d.to_dict() for d in so]}
