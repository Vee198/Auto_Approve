"""
ทดสอบ collector/executor/UI ด้วย FakeRPC ที่จำลองข้อมูลตามที่เห็นในระบบจริง (ไม่แตะ Odoo)
รัน:  python -m tests.test_mock
"""
from __future__ import annotations

import asyncio
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from odoo.collector import Collector          # noqa: E402
from odoo.executor import Executor            # noqa: E402
from odoo.rpc import OdooError                # noqa: E402
from odoo.mailer import Mailer                # noqa: E402

UID = 2768


class FakeRPC:
    def __init__(self):
        self.po = {
            17590: dict(id=17590, name="PO2608-0606", state="draft", company_id=[1, "Aesthetic Answer Co., Ltd."], partner_id=[1, "ดีเคเอสเอช - MERZ AESTHETICS"],
                        amount_untaxed=162000, amount_total=173340, date_order="2026-08-26 07:36:47",
                        user_id=[171, "Aunchalee Pincharoen"], create_uid=[171, "Aunchalee"], notes="<p>ส่งของคลังเอกมัย</p>",
                        purchase_request_ids=[], origin=False, is_manager_approval=True, is_click_head_approval=True, is_rfq=False),
            17572: dict(id=17572, name="PO2608-0588", state="draft", company_id=[9, "Lumie House Co., Ltd."], partner_id=[2, "บริษัท เมดิแคร์ (ประเทศไทย) จำกัด"],
                        amount_untaxed=100000, amount_total=110000.09, date_order="2026-08-26 06:43:15",
                        user_id=[171, "Aunchalee Pincharoen"], create_uid=[171, "Aunchalee"], notes=False,
                        purchase_request_ids=[], origin=False, is_manager_approval=True, is_click_head_approval=True, is_rfq=False),
            17000: dict(id=17000, name="PO2607-0001", state="draft", company_id=[1, "Aesthetic Answer Co., Ltd."], partner_id=[3, "Someone"],
                        amount_untaxed=1, amount_total=1, date_order="2026-07-01 00:00:00",
                        user_id=False, create_uid=[1, "x"], notes=False, purchase_request_ids=[], origin=False,
                        is_manager_approval=True, is_click_head_approval=False, is_rfq=False),   # ยังไม่ส่ง head → ไม่โชว์
            17999: dict(id=17999, name="PO2608-0999", state="draft", company_id=[1, "Aesthetic Answer Co., Ltd."], partner_id=[9, "Wiz"],
                        amount_untaxed=1, amount_total=1, date_order="2026-08-26 00:00:00", user_id=False, create_uid=[1, "x"],
                        notes=False, purchase_request_ids=[], origin=False, is_manager_approval=True, is_click_head_approval=True, is_rfq=False),
            16999: dict(id=16999, name="PO2608-0582", state="cancel", company_id=[1, "Aesthetic Answer Co., Ltd."], partner_id=[4, "บริษัท สุวรรณสยามเทรดดิ้ง จำกัด"],
                        amount_untaxed=1400, amount_total=1498, date_order="2026-08-26 01:00:00",
                        user_id=[5, "B"], create_uid=[5, "B"], notes=False, purchase_request_ids=[], origin=False,
                        is_manager_approval=True, is_click_head_approval=True, is_rfq=False),    # cancelled แต่ activity ค้าง
        }
        self.pol = [dict(id=1, order_id=[17590, ""], product_id=[1, "Belotero Volume Lidocaine [1 ml x 2]"], product_qty=48,
                         product_uom=[1, "Unit"], price_unit=3375, price_subtotal=162000)]
        self.pr = {
            12406: dict(id=12406, name="PR2608-0063", state="department_approve", company_id=[1, "Aesthetic Answer Co., Ltd."], employee_id=[1, "Jaruwat Butsana"],
                        employee_department_id=[738, "SLC / SLC-BOS / OEX-ALL / OEX-PLN-ALL / OEX-PLN-DPM"],
                        request_date="2026-08-26", urgency="medium", purchase_type=False, description="TheraFill",
                        purchase_objective=False, vendor_id=False, is_dept_manager=True, is_head_dept_manager=True),
            4513: dict(id=4513, name="PR2503-0161", state="department_approve", company_id=[1, "Aesthetic Answer Co., Ltd."], employee_id=[2, "Old Guy"],
                       employee_department_id=[738, "X / Y"], request_date="2025-03-14", urgency="high", purchase_type="1",
                       description=False, purchase_objective="test", vendor_id=False, is_dept_manager=True, is_head_dept_manager=True),
            9999: dict(id=9999, name="PR2608-0099", state="department_approve", company_id=[1, "Aesthetic Answer Co., Ltd."], employee_id=[3, "Not mine"],
                       employee_department_id=False, request_date="2026-08-20", urgency="low", purchase_type=False,
                       description=False, purchase_objective=False, vendor_id=False, is_dept_manager=False, is_head_dept_manager=False),
        }
        self.prl = [dict(id=1, product_request_id=[12406, ""], item_no=1, product_id=[34738, "[FGP-83-T23001-01] TheraFill 1 ml"],
                         amount_required=76, product_uom=[1, "Unit"], remark=False, description=False)]
        # SO: ไม่มี state อนุมัติแยก คิวมาจาก mail.activity อย่างเดียว (ดู odoo/collector.py)
        self.so = {
            11332: dict(id=11332, name="SO10029", state="draft", company_id=[4, "SLC Inter Lab Co.,Ltd."],
                        partner_id=[138999, "บริษัท เอสเทติก อานเซอร์ จำกัด"], amount_total=308.16,
                        date_order="2026-09-11 08:51:18", create_date="2026-09-11 08:51:18",
                        user_id=[585, "Natjira Boonyarangka"], so_approve_by="Natjira Boonyarangka",
                        so_approve_date="2026-09-11 08:54:47", note=False, client_order_ref=False),
            11395: dict(id=11395, name="SO10092", state="draft", company_id=[4, "SLC Inter Lab Co.,Ltd."],
                        partner_id=[606566, "บริษัท ลูมี่เฮ้าส์ จำกัด"], amount_total=1498,
                        date_order="2026-09-14 08:55:02", create_date="2026-09-14 08:55:02",
                        user_id=[585, "Natjira Boonyarangka"], so_approve_by="Natjira Boonyarangka",
                        so_approve_date="2026-09-14 08:56:19", note=False, client_order_ref=False),
            10675: dict(id=10675, name="SO09378", state="cancel", company_id=[1, "Aesthetic Answer Co., Ltd."],
                        partner_id=[603113, "บริษัท ลูมี่เฮาส์ จำกัด"], amount_total=67795.2,
                        date_order="2026-08-27 07:46:45", create_date="2026-08-27 08:09:55",
                        user_id=[2557, "Jaruwat Butsana"], so_approve_by="Jaruwat Butsana",
                        so_approve_date="2026-08-27 08:09:55", note=False, client_order_ref=False),
            10856: dict(id=10856, name="SA00868", state="draft", company_id=[7, "บริษัทที่ไม่ได้ตั้งไว้"],
                        partner_id=[598523, "MediClaire"], amount_total=790,
                        date_order="2026-09-01 06:37:13", create_date="2026-09-01 06:37:13",
                        user_id=[1619, "Tawan Smakrkarn"], so_approve_by="Tawan Smakrkarn",
                        so_approve_date="2026-09-01 06:41:17", note=False, client_order_ref=False),
        }
        self.sol = [dict(id=1, order_id=[11332, "SO10029"], product_id=[10, "[LAB001] ชุดตรวจ"], product_uom_qty=2,
                         product_uom=[1, "Unit"], price_unit=154.08, price_subtotal=308.16),
                    dict(id=2, order_id=[11395, "SO10092"], product_id=[11, "[LAB002] น้ำยา"], product_uom_qty=4,
                         product_uom=[1, "Unit"], price_unit=374.5, price_subtotal=1498)]
        self.acts = [dict(res_model="purchase.order", res_id=17590), dict(res_model="purchase.order", res_id=17572),
                     dict(res_model="purchase.order", res_id=16999), dict(res_model="purchase.request", res_id=12406),
                     dict(res_model="purchase.request", res_id=4513),
                     dict(res_model="sale.order", res_id=11332), dict(res_model="sale.order", res_id=11395),
                     dict(res_model="sale.order", res_id=10675), dict(res_model="sale.order", res_id=10856)]
        self.calls: list[tuple] = []
        self.messages = [dict(id=1, model="purchase.order", res_id=17590, message_type="comment",
                              author_id=[608106, "Veerachai"], date="2026-08-26 10:00:00", body="<p>[Auto Approve ❓] คำถาม</p><p>ซื้อทำไม</p>"),
                         dict(id=2, model="purchase.order", res_id=17590, message_type="comment",
                              author_id=[133, "Nasreen Suksawat"], date="2026-08-26 10:30:00", body="<p>ใช้กับเคส filler เดือนหน้า 30 เคสค่ะ</p>")]
        self.mails: list[dict] = []
        self.wizards: list[tuple] = []          # (wizard model, vals, context) ที่ถูกสร้างตอนตีกลับ
        self.pending_reject: tuple = ("", 0)
        self.posted: list[tuple] = []

    async def call(self, model, method, args=None, kwargs=None):
        kwargs = kwargs or {}
        if model == "mail.mail" and method == "create":
            self.mails.append({"id": len(self.mails) + 1, "state": "sent", **args[0]}); return len(self.mails)
        if model == "mail.mail" and method == "send":
            return True
        # wizard ตีกลับ: create() คือจังหวะที่ Odoo สั่ง reject จริง (ฟอร์ม wizard ไม่มีปุ่มของตัวเอง)
        if method == "create" and model in ("purchase.order.prepared.reject", "purchase.request.reject.reason",
                                            "head.manager.purchase.request.reject"):
            self.wizards.append((model, args[0], (kwargs.get("context") or {})))
            if getattr(self, "reject_breaks", False):
                raise OdooError(f"{model}.create: simulated failure")
            m, rid = self.pending_reject
            if not getattr(self, "reject_noop", False):
                ({"purchase.order": self.po}.get(m, self.pr))[rid]["state"] = "cancel"
            return len(self.wizards)
        if method == "message_post":
            self.posted.append((model, args[0][0], kwargs["body"], kwargs["partner_ids"]))
            self.messages.append(dict(id=99, model=model, res_id=args[0][0], message_type="comment",
                                      author_id=[608106, "Veerachai"], date="2026-08-26 11:00:00", body=kwargs["body"]))
            return 99
        raise NotImplementedError((model, method))

    async def search_read(self, model, domain, fields, limit=1000, order=None):
        if model == "mail.activity":
            return self.acts
        if model == "mail.message":
            m = next(d[2] for d in domain if d[0] == "model"); ids = next(d[2] for d in domain if d[0] == "res_id")
            return [x for x in self.messages if x["model"] == m and x["res_id"] in ids]
        if model == "res.partner":
            emails = next(d[2] for d in domain if d[0] == "email")
            book = {"reen.ns@slc-group.com": 133, "hongte.jb@slc-group.com": 140667, "jum.ps@slc-group.com": 174, "louis.ns@slc-group.com": 139646}
            return [{"id": book[e], "email": e} for e in emails if e in book]
        if model == "purchase.order.line":
            return self.pol
        if model == "product.request.line":
            return self.prl
        if model == "sale.order.line":
            return self.sol
        src = self.po if model == "purchase.order" else self.pr
        states = next(d[2] for d in domain if d[0] == "state")
        return [dict(r) for r in src.values() if r["state"] in states]

    async def read(self, model, ids, fields):
        if model == "mail.mail":
            return [{"id": i, "state": "sent", "failure_reason": False} for i in ids]
        src = {"purchase.order": self.po, "sale.order": self.so}.get(model, self.pr)
        return [dict(src[i]) for i in ids if i in src]

    async def read_group(self, model, domain, fields, groupby):
        return [{"partner_id": [1, "ดีเคเอสเอช - MERZ AESTHETICS"], "company_id": [1, "AA"]}]   # MERZ เป็น vendor เดิม, ที่เหลือใหม่

    async def button(self, model, method, rec_id, company_id=None):
        self.calls.append((model, method, rec_id))
        src = {"purchase.order": self.po, "sale.order": self.so}.get(model, self.pr)
        # ปุ่ม reject: คืน act_window ของ wizard (ยังไม่เปลี่ยน state — wizard.create() เป็นคนเปลี่ยน)
        wiz = {"reject_sign_prepare": "purchase.order.prepared.reject",
               "action_reject_dept_manager": "purchase.request.reject.reason",
               "action_reject_head_manager": "head.manager.purchase.request.reject"}
        if method in wiz:
            self.pending_reject = (model, rec_id)
            return {"type": "ir.actions.act_window", "res_model": wiz[method], "target": "new",
                    "context": {"active_id": rec_id, "active_model": model}}
        nxt = {"action_sign_prepare": "to verify", "action_approve_dept_manager": "head_of_approve",
               "action_approve_head_manager": "approved", "action_confirm": "sale"}
        if rec_id == 17572:
            raise OdooError("purchase.order.action_sign_prepare: You are not allowed (simulated)")
        src[rec_id]["state"] = nxt[method]
        if model == "purchase.request":
            return {"type": "ir.actions.client", "tag": "reload"}   # ตามที่ระบบจริงตอบกลับ
        if rec_id == 17999:
            src[rec_id]["state"] = "draft"   # wizard จริง: state ไม่เปลี่ยน
            return {"type": "ir.actions.act_window", "res_model": "purchase.do.sign.po"}
        return True


async def main():
    rpc = FakeRPC()
    mailer = Mailer(rpc, 608106, "vee.vs@slc-group.com", "Veerachai Suwatvanich")
    col = Collector(rpc, UID, "https://odoo.slc-group.com", [1, 9], {"amount_threshold": 100000, "stale_days": 14, "new_vendor": True}, mailer=mailer,
                    so_cfg={"enabled": True, "companies": [1, 4]})
    data = await col.collect()
    # thread: ถามแล้ว + ตอบแล้ว
    t = next(d for d in data["po"] if d["name"] == "PO2608-0606")["thread"]
    assert t["asked"]["text"].startswith("คำถาม") and t["answered"]["by"] == "Nasreen Suksawat" and "30 เคส" in t["answered"]["text"]
    assert next(d for d in data["po"] if d["name"] == "PO2608-0588")["thread"] is None
    # ask → message_post พร้อม partner ของทีม
    r = await mailer.ask("purchase.order", 17572, "ทำไมจำนวนเท่านี้", ["reen.ns@slc-group.com", "hongte.jb@slc-group.com"])
    assert rpc.posted[-1][3] == [133, 140667] and "ทำไมจำนวนเท่านี้" in rpc.posted[-1][2]
    # summary
    docs = {(d["model"], d["id"]): d for k in data for d in data[k]}
    fake_results = [{"model": "purchase.order", "id": 17590, "name": "PO2608-0606", "ok": True, "steps": []},
                    {"model": "purchase.order", "id": 17572, "name": "PO2608-0588", "ok": True, "steps": []},
                    {"model": "purchase.request", "id": 12406, "name": "PR2608-0063", "ok": True, "steps": []},
                    {"model": "purchase.order", "id": 16999, "name": "PO2608-0582", "ok": False, "steps": [{"result": "skipped"}]}]
    sm = Mailer.build_summary(fake_results, docs)
    assert sm["stats"] == {"po": 2, "pr": 1, "so": 0, "total": 283340.09, "so_total": 0,
                           "companies": ["Aesthetic Answer Co., Ltd.", "Lumie House Co., Ltd."]}, sm["stats"]
    assert "Lumie House" in sm["html"] and "PO2608-0582 (skipped)" in sm["html"] and "283,340.09" in sm["subject"]
    res = await mailer.send_mail(sm["subject"], sm["html"], ["a@x.com"], ["b@x.com"])
    assert res["state"] == "sent" and rpc.mails[-1]["email_cc"] == "b@x.com" and rpc.mails[-1]["reply_to"] == "vee.vs@slc-group.com"
    daily = Mailer.build_daily([
        {"ts": "2026-08-27T09:00:00", "company": "Aesthetic Answer Co., Ltd.", "kind": "PO", "name": "PO-1", "partner": "V1", "owner": "B", "amount": 1000.5, "result": "ok", "lines": []},
        {"ts": "2026-08-27T09:05:00", "company": "Lumie House Co., Ltd.", "kind": "PO", "name": "PO-2", "partner": "V2", "owner": "B", "amount": 2000, "result": "ok", "lines": []},
        {"ts": "2026-08-27T09:06:00", "company": "Aesthetic Answer Co., Ltd.", "kind": "PR", "name": "PR-1", "partner": "J", "owner": "DPM", "amount": None, "result": "ok", "lines": [{"product": "X", "qty": 3}]},
        {"ts": "2026-08-27T09:07:00", "company": "Aesthetic Answer Co., Ltd.", "kind": "PO", "name": "PO-3", "partner": "V3", "owner": "B", "amount": 99, "result": "skipped", "lines": []},
    ], "2026-08-27", "Veerachai")
    assert daily["stats"] == {"po": 2, "pr": 1, "so": 0, "rejected": 0, "total": 3000.5, "so_total": 0, "failed": 1,
                              "companies": ["Aesthetic Answer Co., Ltd.", "Lumie House Co., Ltd."]}, daily["stats"]
    assert "27/08/2026" in daily["subject"] and "3,000.50" in daily["subject"] and "PO-3 (skipped)" in daily["html"]
    assert "No documents approved" in Mailer.build_daily([], "2026-08-27")["html"]
    print("daily OK:", daily["subject"])
    print("mailer OK:", sm["subject"])
    # ---------------- SO (Sale Order) — เพิ่ม 15/09/2026 ----------------
    so_names = {d["name"]: d for d in data["so"]}
    # เอาเฉพาะใบที่มี activity ถึงเรา และอยู่ในบริษัทที่ตั้งไว้ (1, 4) → SA00868 ของบริษัท 7 ต้องหลุดออก
    assert set(so_names) == {"SO10029", "SO10092", "SO09378"}, so_names.keys()
    a = so_names["SO10029"]
    assert a["kind"] == "SO" and a["model"] == "sale.order" and a["ready"] and a["steps"] == ["action_confirm"]
    assert a["partner"].startswith("บริษัท เอสเทติก") and a["owner"] == "Natjira Boonyarangka"
    assert a["amount"] == 308.16 and a["state_label"] == "Quotation" and a["has_activity"]
    assert a["department"] == "Natjira Boonyarangka"        # ช่อง "Prepare by" ที่พนักงานขายเซ็นไว้
    assert a["lines"] and a["lines"][0]["qty"] == 2 and "cids=4," in a["url"]
    # ใบที่ถูก cancel ไปแล้วแต่ activity ยังค้าง → โชว์ไว้แต่กดไม่ได้
    assert not so_names["SO09378"]["ready"] and "Cancelled" in so_names["SO09378"]["reason"]
    assert so_names["SO09378"]["steps"] == []
    # ปิด SO ใน config → ไม่ดึงเลย
    col_off = Collector(rpc, UID, "https://odoo.slc-group.com", [1, 9], {}, so_cfg={"enabled": False, "companies": [1, 4]})
    assert (await col_off.collect())["so"] == []
    print("SO OK:", sorted(so_names))

    po_names = {d["name"]: d for d in data["po"]}
    pr_names = {d["name"]: d for d in data["pr"]}
    assert set(po_names) == {"PO2608-0606", "PO2608-0588", "PO2608-0582", "PO2608-0999"}, po_names.keys()
    assert po_names["PO2608-0606"]["ready"] and po_names["PO2608-0606"]["lines"][0]["qty"] == 48
    assert po_names["PO2608-0588"]["company"].startswith("Lumie") and "cids=9,1" in po_names["PO2608-0588"]["url"]
    assert "cids=1,9" in po_names["PO2608-0606"]["url"]
    assert not po_names["PO2608-0582"]["ready"] and "Cancelled" in po_names["PO2608-0582"]["reason"]
    assert "ยอด ≥ 100,000" in po_names["PO2608-0606"]["flags"]
    assert any("vendor ใหม่" in f for f in po_names["PO2608-0588"]["flags"])
    assert set(pr_names) == {"PR2608-0063", "PR2503-0161"}
    assert pr_names["PR2608-0063"]["steps"] == ["action_approve_dept_manager", "action_approve_head_manager"]
    assert pr_names["PR2608-0063"]["amount"] is None   # PR ไม่มีราคาในระบบ — ไม่แสดงยอด
    assert any("ค้าง" in f for f in pr_names["PR2503-0161"]["flags"])
    print("collector OK:", {k: [d["name"] for d in v] for k, v in data.items()})

    with tempfile.TemporaryDirectory() as tmp:
        # dry-run: ไม่มีการเรียก button
        ex = Executor(rpc, Path(tmp), "Veerachai", dry_run=True)
        res = await ex.approve_many([{"model": "purchase.order", "id": 17590, "steps": ["action_sign_prepare"]}])
        assert res[0]["steps"][0]["result"] == "dry_run" and not rpc.calls
        # จริง: PO ok, PO error, PR 2 ขั้น
        ex = Executor(rpc, Path(tmp), "Veerachai", dry_run=False)
        res = await ex.approve_many([
            {"model": "purchase.order", "id": 17590, "steps": ["action_sign_prepare"]},
            {"model": "purchase.order", "id": 17572, "steps": ["action_sign_prepare"]},
            {"model": "purchase.request", "id": 12406, "steps": ["action_approve_dept_manager", "action_approve_head_manager"]},
            {"model": "purchase.order", "id": 16999, "steps": ["action_sign_prepare"]},   # cancelled → skipped
            {"model": "purchase.order", "id": 17999, "steps": ["action_sign_prepare"]},   # wizard จริง
            {"model": "sale.order", "id": 11332, "steps": ["action_confirm"]},             # SO: draft → sale
            {"model": "sale.order", "id": 10675, "steps": ["action_confirm"]},             # SO ที่ถูก cancel → skipped
        ])
        r = {x["name"]: x for x in res}
        assert r["PO2608-0606"]["ok"] and r["PO2608-0606"]["steps"][0]["state_after"] == "to verify"
        assert not r["PO2608-0588"]["ok"] and r["PO2608-0588"]["steps"][0]["result"] == "error"
        assert r["PR2608-0063"]["ok"] and [s["result"] for s in r["PR2608-0063"]["steps"]] == ["ok", "ok"]
        assert rpc.pr[12406]["state"] == "approved"
        assert r["PO2608-0582"]["steps"][0]["result"] == "skipped"
        assert r["PO2608-0999"]["steps"][0]["result"] == "wizard_required"
        # SO: กด Confirm จริง → state เป็น sale · ใบที่ cancel ไปแล้วต้องถูกข้าม ไม่ใช่ error
        assert r["SO10029"]["ok"] and r["SO10029"]["steps"][0]["state_after"] == "sale"
        assert rpc.so[11332]["state"] == "sale" and ("sale.order", "action_confirm", 11332) in rpc.calls
        assert r["SO09378"]["steps"][0]["result"] == "skipped" and rpc.so[10675]["state"] == "cancel"
        log = next(Path(tmp).glob("approve_*.csv")).read_text(encoding="utf-8-sig")
        assert log.count("\n") == 1 + 1 + 8   # header + dry + 8 steps
        print("executor OK:", {k: [s["result"] for s in v["steps"]] for k, v in r.items()})

        # ---------------- Reject (19/09/2026) — 2 จังหวะ: กดปุ่ม → สร้าง wizard พร้อมเหตุผล ----------------
        rpc.po[17590]["state"] = "draft"            # คืนใบให้กลับมาอยู่ขั้นที่ตีกลับได้
        rpc.pr[12406]["state"] = "department_approve"
        rpc.calls.clear(); rpc.wizards.clear()

        # dry-run: ต้องไม่ยิงอะไรเข้า Odoo เลย
        exd = Executor(rpc, Path(tmp), "Veerachai", dry_run=True)
        d = await exd.reject_one("purchase.order", 17590, "ราคาสูงกว่าที่เคยซื้อ")
        assert d["steps"][0]["result"] == "dry_run" and not rpc.calls and not rpc.wizards, d
        assert "purchase.order.prepared.reject" in d["steps"][0]["detail"]

        ex = Executor(rpc, Path(tmp), "Veerachai", dry_run=False)
        # เหตุผลว่าง → error ตั้งแต่ยังไม่แตะ Odoo (เจ้าของสั่งให้บังคับกรอก)
        blank = await ex.reject_one("purchase.order", 17590, "   ")
        assert not blank["ok"] and "เหตุผล" in blank["steps"][0]["detail"] and not rpc.calls

        # PO: draft + flag ครบ → ปุ่ม reject_sign_prepare + wizard purchase.order.prepared.reject
        rej = await ex.reject_one("purchase.order", 17590, "ราคาสูงกว่าที่เคยซื้อ ขอเทียบ 3 เจ้า")
        assert rej["ok"] and rej["action"] == "reject" and rej["steps"][0]["result"] == "ok", rej
        assert ("purchase.order", "reject_sign_prepare", 17590) in rpc.calls
        wm, vals, wctx = rpc.wizards[-1]
        assert wm == "purchase.order.prepared.reject" and vals["reject_reason"].startswith("ราคาสูง")
        assert wctx["active_id"] == 17590 and wctx["active_model"] == "purchase.order"
        assert rpc.po[17590]["state"] == "cancel" and "draft → cancel" in rej["steps"][0]["detail"]

        # PR ขั้น department_approve → ต้องเลือกปุ่มของขั้นนั้น ไม่ใช่ของ head
        rj2 = await ex.reject_one("purchase.request", 12406, "ของยังมีในสต็อก")
        assert rj2["ok"] and ("purchase.request", "action_reject_dept_manager", 12406) in rpc.calls
        assert rpc.wizards[-1][0] == "purchase.request.reject.reason"
        # ...และขั้น head_of_approve ต้องได้ wizard คนละตัว
        rpc.pr[12406]["state"] = "head_of_approve"; rpc.calls.clear()
        rj3 = await ex.reject_one("purchase.request", 12406, "ซ้ำกับใบก่อนหน้า")
        assert ("purchase.request", "action_reject_head_manager", 12406) in rpc.calls
        assert rpc.wizards[-1][0] == "head.manager.purchase.request.reject" and rj3["ok"]

        # ใบที่ถูกยกเลิกไปแล้ว → skipped ไม่ใช่ error และต้องไม่ยิงปุ่ม
        rpc.calls.clear()
        sk = await ex.reject_one("purchase.order", 16999, "เหตุผลอะไรก็ได้")
        assert sk["steps"][0]["result"] == "skipped" and not rpc.calls, sk

        # wizard พัง → ต้องบอกชัดว่า "กดปุ่มแล้วแต่บันทึกเหตุผลไม่สำเร็จ" (ใบอาจค้างครึ่งทาง)
        rpc.po[17590]["state"] = "draft"; rpc.reject_breaks = True
        bad = await ex.reject_one("purchase.order", 17590, "ลองพัง")
        assert not bad["ok"] and "บันทึกเหตุผลไม่สำเร็จ" in bad["steps"][0]["detail"], bad
        rpc.reject_breaks = False

        # กดแล้ว state ไม่ขยับ → unexpected_state (ห้ามรายงานว่าสำเร็จ)
        rpc.po[17590]["state"] = "draft"; rpc.reject_noop = True
        noop = await ex.reject_one("purchase.order", 17590, "ลองไม่ขยับ")
        assert noop["steps"][0]["result"] == "unexpected_state" and not noop["ok"], noop
        rpc.reject_noop = False
        print("reject OK:", rej["steps"][0]["detail"][:60])
        print("--- audit log ---\n" + log)


def test_aesgcm_pure():
    """ตัวเข้ารหัส Python ล้วน (ใช้เมื่อ AppLocker บล็อก cryptography) ต้องตรง NIST vector + ตรงกับ cryptography ถ้ามี"""
    import secrets
    from dashboard.aesgcm_pure import aes_gcm_encrypt, pbkdf2_sha256
    # NIST SP 800-38D test case 14 (AES-256, key/iv/pt = 0)
    assert aes_gcm_encrypt(bytes(32), bytes(12), bytes(16)).hex() == \
        "cea7403d4d606b6e074ec5d3baf39d18" "d0d1c8a799996bf0265b98b5d48ab919"
    assert aes_gcm_encrypt(bytes(32), bytes(12), b"").hex() == "530f8afbc74536b9a963b4f1c4cb738b"
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except Exception:
        print("aesgcm_pure OK (NIST only — cryptography โหลดไม่ได้บนเครื่องนี้)")
        return
    for n in (0, 1, 15, 16, 17, 33, 1000, 4097):
        k, iv, pt, aad = secrets.token_bytes(32), secrets.token_bytes(12), secrets.token_bytes(n), secrets.token_bytes(7)
        assert aes_gcm_encrypt(k, iv, pt) == AESGCM(k).encrypt(iv, pt, None)
        assert aes_gcm_encrypt(k, iv, pt, aad) == AESGCM(k).encrypt(iv, pt, aad)
    assert len(pbkdf2_sha256(b"demand planning:123456", secrets.token_bytes(16), 1000)) == 32
    print("aesgcm_pure OK (ตรงกับ cryptography ทุกไบต์)")


async def test_po_dates():
    """odoo/po_dates.py (แท็บ 📦 PO ค้างรับ + ปุ่ม 📤 Export CSV / export_po_dates.py) — ไม่แตะ Odoo จริง"""
    from datetime import datetime, timedelta, timezone

    from odoo.po_dates import (build_po_dates_export, companies_in, current_year, fetch_outstanding_po_lines,
                               filter_companies, filter_ex)

    # วันที่ในข้อมูลจำลองคิดจาก "วันนี้" (เวลาไทย) — เทสต์นี้เคยพังเองเมื่อวันเปลี่ยน (10/09/2026) เพราะเคย hardcode วันที่ไว้
    _today = datetime.now(timezone(timedelta(hours=7))).replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
    D = lambda n: (_today + timedelta(days=n)).strftime("%Y-%m-%d")  # noqa: E731
    ETA_A, ETA_A2, ETA_LATE, ETA_NOCODE, ETA_EX = D(10), D(15), D(-40), D(2), D(5)

    class FakePoDatesRPC:
        """domain_seen = domain ล่าสุดที่ถูกยิง (ใช้เช็คว่าตัวกรองปีถูกใส่เข้าไปจริง)"""
        domain_seen: list = []

        async def search_read(self, model, domain, fields, limit=1000, order=None):
            assert model == "purchase.order.line"
            FakePoDatesRPC.domain_seen = domain
            assert domain[:2] == [["order_id.state", "in", ["purchase", "done"]], ["move_ids.state", "not in", ["done", "cancel"]]]  # 15/10/2026 เลิกใช้ date_done
            return [
                dict(id=1, order_id=[100, "PO2609-0001"], product_id=[10, "[IN000000001] widget"], product_qty=50, date_planned=ETA_A + " 00:00:00"),
                dict(id=2, order_id=[101, "PO2609-0002"], product_id=[10, "[IN000000001] widget"], product_qty=30, date_planned=ETA_A2 + " 00:00:00"),  # รหัสเดียวกัน วันหลัง -> รวม qty ไม่แทนที่วันที่
                dict(id=3, order_id=[102, "PO2609-0003"], product_id=[11, "[IN000000002] gadget"], product_qty=20, date_planned=ETA_LATE + " 00:00:00"),  # เกินกำหนดแล้ว
                dict(id=4, order_id=[103, "PO2609-0004"], product_id=[12, "no ref_old_id"], product_qty=5, date_planned=ETA_NOCODE + " 00:00:00"),  # ไม่มีรหัส -> ข้าม (แต่ยังโชว์ในแท็บได้)
                dict(id=5, order_id=[104, "PO2609-0005"], product_id=[13, "[IN000000003] no-eta"], product_qty=5, date_planned=False),  # ไม่มี ETA -> ข้าม (แต่ยังโชว์ในแท็บได้)
                dict(id=6, order_id=[105, "PO2609-0006"], product_id=[14, "Miscellaneous"], product_qty=200, date_planned=ETA_EX + " 00:00:00"),  # รหัส EX = ค่าใช้จ่าย -> กรองออก default
            ]

        async def read(self, model, ids, fields):
            if model == "purchase.order":
                data = {100: dict(name="PO2609-0001", date_order="2026-08-20 00:00:00", partner_id=[1, "Vendor A"], company_id=[1, "Aesthetic Answer Co., Ltd."]),
                        101: dict(name="PO2609-0002", date_order="2026-08-25 00:00:00", partner_id=[1, "Vendor A"], company_id=[1, "Aesthetic Answer Co., Ltd."]),
                        102: dict(name="PO2609-0003", date_order="2026-07-15 00:00:00", partner_id=[2, "Vendor B"], company_id=[9, "Lumie House Co., Ltd."]),
                        103: dict(name="PO2609-0004", date_order="2026-08-28 00:00:00", partner_id=[2, "Vendor B"], company_id=[1, "Aesthetic Answer Co., Ltd."]),
                        104: dict(name="PO2609-0005", date_order="2026-08-29 00:00:00", partner_id=[1, "Vendor A"], company_id=[1, "Aesthetic Answer Co., Ltd."]),
                        105: dict(name="PO2609-0006", date_order="2026-08-30 00:00:00", partner_id=[3, "Vendor C"], company_id=[1, "Aesthetic Answer Co., Ltd."])}
                return [dict(id=i, **data[i]) for i in ids]
            if model == "product.product":
                data = {10: dict(ref_old_id="IN000000001", default_code="FM1-1", name="widget"),
                        11: dict(ref_old_id="IN000000002", default_code="FM1-2", name="gadget"),
                        12: dict(ref_old_id="", default_code="FM1-3", name="no-code-product"),
                        13: dict(ref_old_id="IN000000003", default_code="FM1-4", name="no-eta"),
                        14: dict(ref_old_id="EX000000082", default_code="EX1-1", name="Miscellaneous")}
                return [dict(id=i, **data[i]) for i in ids]
            raise NotImplementedError(model)

    # แท็บ "📦 PO ค้างรับ" — ดูรายบรรทัด ต้องเห็นครบทั้ง 5 แถว (แม้แถวที่ export จะข้าม)
    all_rows = await fetch_outstanding_po_lines(FakePoDatesRPC())
    assert len(all_rows) == 6
    assert len(FakePoDatesRPC.domain_seen) == 2   # ไม่ส่ง year = ไม่มีเงื่อนไขปีเพิ่ม

    # ตัวกรองรหัส EX (ค่าใช้จ่าย) — เจ้าของสั่ง 04/09/2026 ให้ default ซ่อน ไม่เกี่ยวกับทีม Demand Planning
    rows, hidden = filter_ex(all_rows)
    assert hidden == 1 and len(rows) == 5 and all(not r["is_ex"] for r in rows)
    assert next(r for r in all_rows if r["po"] == "PO2609-0006")["is_ex"] is True
    assert filter_ex(all_rows, include_ex=True) == (all_rows, 0)

    # ตัวกรองบริษัท (เจ้าของสั่ง 04/09/2026: เอา Lumie House id 9 ออก ไม่เกี่ยวกับทีม Demand Planning)
    assert companies_in(all_rows) == [{"id": 1, "name": "Aesthetic Answer Co., Ltd.", "n": 5},
                                      {"id": 9, "name": "Lumie House Co., Ltd.", "n": 1}], companies_in(all_rows)
    only_aa, hidden_co = filter_companies(all_rows, [1])
    assert hidden_co == 1 and all(r["company_id"] == 1 for r in only_aa)
    assert not any(r["po"] == "PO2609-0003" for r in only_aa)      # ใบของ Lumie หายไปแล้ว
    assert filter_companies(all_rows, None) == (all_rows, 0) and filter_companies(all_rows, []) == (all_rows, 0)

    # ตัวกรองปี (เจ้าของขอ 3 ก.ย. 2569 — default ในหน้า UI/CLI คือปีปัจจุบัน กัน PO เก่าค้างจากปีก่อนโผล่มา)
    await fetch_outstanding_po_lines(FakePoDatesRPC(), 2026)
    assert FakePoDatesRPC.domain_seen[2:] == [["order_id.date_order", ">=", "2026-01-01 00:00:00"],
                                              ["order_id.date_order", "<=", "2026-12-31 23:59:59"]], FakePoDatesRPC.domain_seen
    assert current_year() == datetime.now(timezone(timedelta(hours=7))).year
    by_po = {r["po"]: r for r in rows}
    assert by_po["PO2609-0003"]["late"] and by_po["PO2609-0003"]["days"] < 0 and by_po["PO2609-0003"]["company"] == "Lumie House Co., Ltd."
    assert not by_po["PO2609-0001"]["late"] and by_po["PO2609-0001"]["partner"] == "Vendor A"
    assert by_po["PO2609-0004"]["code"] == ""          # ไม่มี ref_old_id -> โชว์ในแท็บได้ แต่ code ว่าง
    assert by_po["PO2609-0005"]["eta"] is None and by_po["PO2609-0005"]["days"] is None  # ไม่มี ETA
    assert rows[0]["eta"] <= rows[1]["eta"]            # เรียงตาม eta เร็วสุดก่อน (เผื่อ None ไปท้าย)

    # ปุ่ม export CSV ให้ dp — ใช้ fetch_outstanding_po_lines ตัวเดียวกันแล้วรวมต่อรหัส
    with tempfile.TemporaryDirectory() as tmp:
        res = await build_po_dates_export(FakePoDatesRPC(), Path(tmp), company_ids=[1])
        assert res["skipped_company"] == 1 and res["codes"] == 1   # เหลือแค่ IN000000001 ของ Aesthetic Answer
        assert "IN000000002" not in Path(res["path"]).read_text(encoding="utf-8-sig")   # ของ Lumie ไม่หลุดลงไฟล์

        res = await build_po_dates_export(FakePoDatesRPC(), Path(tmp))
        assert res["lines"] == 5 and res["codes"] == 2 and res["skipped_no_code"] == 1 and res["skipped_no_eta"] == 1
        assert res["skipped_ex"] == 1, res           # EX ไม่หลุดลงไฟล์ CSV ที่ส่งให้ dp
        assert "EX000000082" not in Path(res["path"]).read_text(encoding="utf-8-sig")
        assert res["late"] == 1, res   # เฉพาะ IN000000002 (ETA วันนี้-40) เกินกำหนดแล้ว
        csv_rows = Path(res["path"]).read_text(encoding="utf-8-sig").strip().split("\n")
        assert csv_rows[0] == "code,po,qty,order_date,eta"
        assert f"IN000000001,PO2609-0001,80,2026-08-20,{ETA_A}" in csv_rows   # รวม qty 50+30, ใช้ PO/วันที่ของ ETA เร็วสุด
        assert f"IN000000002,PO2609-0003,20,2026-07-15,{ETA_LATE}" in csv_rows
    # ไม่มี PO ค้างส่งเลย -> ไม่เขียนไฟล์, แท็บก็โชว์ list ว่าง
    class EmptyRPC:
        async def search_read(self, *a, **kw): return []
    assert await fetch_outstanding_po_lines(EmptyRPC()) == []
    res2 = await build_po_dates_export(EmptyRPC(), Path(tempfile.gettempdir()))
    assert res2["path"] is None and res2["codes"] == 0
    print("po_dates OK:", res)

    # อีเมลสรุป "PO ค้างรับ" (Mailer.build_po_dates_summary) — คอลัมน์ "เกินกำหนด (วัน)" ตัวหนา-แดงเฉพาะเกิน 3 วัน
    summ = Mailer.build_po_dates_summary(rows, 2026)
    assert {k: summ["stats"][k] for k in ("lines", "late", "late_gt3")} == {"lines": 5, "late": 1, "late_gt3": 1}, summ["stats"]
    assert summ["stats"]["late_pos"] == 1 and summ["stats"]["late_gt3_pos"] == 1
    assert "EX000000082" not in summ["html"]   # อีเมลสรุปก็ต้องไม่มีรายการค่าใช้จ่าย
    # 4/11/2026: รายละเอียดรายบรรทัดย้ายไปไฟล์แนบ Excel — body มีแต่สรุป + กราฟ
    assert "PO2609-0003" not in summ["html"] and "Overview" in summ["html"] and "Excel file attached" in summ["html"]
    assert "over 3 days" in summ["subject"] and "2026" in summ["subject"] and "POs of year 2026" in summ["html"]
    assert "POs of all years" in Mailer.build_po_dates_summary(rows)["html"]   # ไม่ระบุปี = ทุกปี
    # ขอบเขต: เกินกำหนดแล้วแต่ยังไม่ถึง 3 วัน -> เลขธรรมดา ไม่ตัวหนา/แดง
    boundary_rows = [
        {"po": "PO-B1", "company": "A", "partner": "V", "code": "C1", "product": "P1", "qty": 1, "order_date": "2026-09-01", "eta": "2026-09-01", "days": -2, "late": True},
        {"po": "PO-B2", "company": "A", "partner": "V", "code": "C2", "product": "P2", "qty": 1, "order_date": "2026-09-01", "eta": "2026-09-10", "days": 7, "late": False},
    ]
    b = Mailer.build_po_dates_summary(boundary_rows)
    assert {k: b["stats"][k] for k in ("lines", "late", "late_gt3")} == {"lines": 2, "late": 1, "late_gt3": 0}, b["stats"]
    assert b["stats"]["late_pos"] == 1 and b["stats"]["late_gt3_pos"] == 0
    assert "No outstanding POs right now" in Mailer.build_po_dates_summary([])["html"]
    print("po_dates mailer OK:", summ["subject"])


async def test_expiry():
    """odoo/expiry.py (แท็บ ⏳ วันหมดอายุ + Export Excel + อีเมลสรุป) — ไม่แตะ Odoo จริง"""
    from datetime import datetime, timedelta, timezone

    from odoo.expiry import (build_expiry_export, classify, companies_in, fetch_expiry_rows, filter_companies,
                             filter_rows, locations_in, summarize, utc_to_th_date)

    th_today = datetime.now(timezone(timedelta(hours=7))).replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
    # Odoo เก็บ UTC: วันที่ไทย D เที่ยงคืน = "D-1 17:00:00" ใน DB → ต้องกลับมาเป็น D หลังแปลง
    def utc_of(days_from_today: int) -> str:
        return (th_today + timedelta(days=days_from_today) - timedelta(hours=7)).strftime("%Y-%m-%d %H:%M:%S")
    def th_of(days_from_today: int) -> str:
        return (th_today + timedelta(days=days_from_today)).strftime("%Y-%m-%d")

    assert utc_to_th_date("2026-04-29 17:00:00") == "2026-04-30"   # เคสจริง: lot 1001816452 หน้าจอ Odoo โชว์ 30/04/2026
    assert utc_to_th_date("2026-04-29 16:59:59") == "2026-04-29"
    assert utc_to_th_date("2024-05-01") == "2024-05-01" and utc_to_th_date(False) is None and utc_to_th_date(None) is None
    assert [classify(d) for d in (-1, 0, 90, 91, 180, 181, None)] == ["expired", "soon", "soon", "watch", "watch", "ok", "ok"]
    assert classify(45, warn_days=30, watch_days=60) == "watch"

    class FakeExpiryRPC:
        domain_seen: list = []
        read_calls: list = []

        async def search_read(self, model, domain, fields, limit=1000, order=None):
            assert model == "stock.quant"
            FakeExpiryRPC.domain_seen = domain
            assert domain == [["location_id.usage", "=", "internal"], ["quantity", ">", 0], ["lot_id", "!=", False]]
            return [
                dict(id=1, product_id=[10, "[FGP-83-J01005-00] Juvederm Skinvive"], location_id=[513, "EKW-CNI"], lot_id=[100, "1002893514"], quantity=2, reserved_quantity=0, in_date="2025-08-07 17:00:00", company_id=[1, "Aesthetic Answer Co., Ltd."]),   # หมดแล้ว 10 วัน
                dict(id=2, product_id=[10, "[FGP-83-J01005-00] Juvederm Skinvive"], location_id=[494, "CLP-CNI"], lot_id=[101, "1003020894"], quantity=1, reserved_quantity=0, in_date="2026-01-08 17:00:00", company_id=[1, "Aesthetic Answer Co., Ltd."]),   # เหลือ 30 วัน = soon
                dict(id=3, product_id=[11, "[FM2-79-U01003-04] Ulthera Tip"], location_id=[513, "EKW-CNI"], lot_id=[102, "L-UT-1"], quantity=2400, reserved_quantity=100, in_date="2026-03-01 03:00:00", company_id=[1, "Aesthetic Answer Co., Ltd."]),   # เหลือ 150 วัน = watch
                dict(id=4, product_id=[12, "[FGP-83-A03002-00] Allergan Botox"], location_id=[4700, "EKW-LUM"], lot_id=[103, "BTX-9"], quantity=500, reserved_quantity=0, in_date="2026-06-01 03:00:00", company_id=[9, "Lumie House Co., Ltd."]),   # เหลือ 400 วัน = ok, บริษัท Lumie
                dict(id=5, product_id=[13, "no-exp"], location_id=[513, "EKW-CNI"], lot_id=[104, "NOEXP"], quantity=7, reserved_quantity=0, in_date=False, company_id=[1, "Aesthetic Answer Co., Ltd."]),   # lot ไม่มีวันหมดอายุ → ok/ไม่มีวันที่
            ]

        async def read(self, model, ids, fields):
            FakeExpiryRPC.read_calls.append((model, list(ids)))
            if model == "stock.lot":
                data = {100: dict(name="1002893514", expiration_date=utc_of(-10), use_date=utc_of(-10), removal_date=utc_of(-10), manufacturing_date="2024-10-01"),
                        101: dict(name="1003020894", expiration_date=utc_of(30), use_date=False, removal_date=utc_of(30), manufacturing_date="2024-11-01"),
                        102: dict(name="L-UT-1", expiration_date=utc_of(150), use_date=False, removal_date=False, manufacturing_date=False),
                        103: dict(name="BTX-9", expiration_date=utc_of(400), use_date=False, removal_date=False, manufacturing_date=False),
                        104: dict(name="NOEXP", expiration_date=False, use_date=False, removal_date=False, manufacturing_date=False)}
                return [dict(id=i, **data[i]) for i in ids]
            if model == "product.product":
                # หน่วยนับปนกันเหมือนของจริง (ตรวจ 15/09/2026: Shot 941 แถว / Unit 5,282 / pc 4,895 / g / ml / Pack of N ...)
                data = {10: dict(ref_old_id="IN000002533", default_code="FGP-83-J01005-00", name="Juvederm Skinvive [1 ml x 2]", uom_id=[1, "Shot"]),
                        11: dict(ref_old_id="IN000001290", default_code="FM2-79-U01003-04", name="Ulthera Tip", uom_id=[2, "Unit"]),
                        12: dict(ref_old_id=False, default_code="FGP-83-A03002-00", name="Allergan Botox", uom_id=[3, "pc"]),
                        13: dict(ref_old_id="", default_code="X-1", name="no-exp - Old", uom_id=False)}
                return [dict(id=i, **data[i]) for i in ids]
            raise NotImplementedError(model)

    rows = await fetch_expiry_rows(FakeExpiryRPC())
    assert len(rows) == 5 and [r["status"] for r in rows] == ["expired", "soon", "watch", "ok", "ok"], [(r["lot"], r["status"]) for r in rows]
    by_lot = {r["lot"]: r for r in rows}
    assert by_lot["1002893514"]["exp"] == th_of(-10) and by_lot["1002893514"]["days"] == -10 and by_lot["1002893514"]["mfg"] == "2024-10-01"
    assert by_lot["1002893514"]["in_date"] == "2025-08-08"   # UTC 17:00 → วันถัดไปตามเวลาไทย
    assert by_lot["1003020894"]["days"] == 30 and by_lot["1003020894"]["code"] == "IN000002533" and by_lot["1003020894"]["product_code"] == "FGP-83-J01005-00"
    assert by_lot["L-UT-1"]["reserved"] == 100 and by_lot["L-UT-1"]["mfg"] is None
    assert by_lot["BTX-9"]["company_id"] == 9 and by_lot["BTX-9"]["code"] == ""   # ไม่มี ref_old_id → code ว่าง แต่ product_code ยังมี
    assert by_lot["NOEXP"]["exp"] is None and by_lot["NOEXP"]["days"] is None and by_lot["NOEXP"]["status"] == "ok"
    assert rows[-1]["lot"] == "NOEXP"   # ไม่มีวันหมดอายุไปท้ายสุด
    assert any(m == "stock.lot" for m, _ in FakeExpiryRPC.read_calls) and any(m == "product.product" for m, _ in FakeExpiryRPC.read_calls)

    # ตัวกรองบริษัท (config.yaml → expiry.companies = [1]) + dropdown
    only_aa, hidden = filter_companies(rows, [1])
    assert hidden == 1 and all(r["company_id"] == 1 for r in only_aa)
    assert companies_in(rows) == [{"id": 1, "name": "Aesthetic Answer Co., Ltd.", "n": 4}, {"id": 9, "name": "Lumie House Co., Ltd.", "n": 1}]
    assert [l["name"] for l in locations_in(only_aa)] == ["CLP-CNI", "EKW-CNI"] and locations_in(only_aa)[1]["n"] == 3
    # ตัวกรองช่วง / location / คำค้น
    assert [r["lot"] for r in filter_rows(only_aa, "expired")] == ["1002893514"]
    assert [r["lot"] for r in filter_rows(only_aa, "soon")] == ["1002893514", "1003020894"]
    assert [r["lot"] for r in filter_rows(only_aa, "watch")] == ["1002893514", "1003020894", "L-UT-1"]   # ค่าเริ่มต้นของหน้าจอ
    assert len(filter_rows(only_aa, "all")) == 4
    assert [r["lot"] for r in filter_rows(only_aa, "all", location="EKW-CNI")] == ["1002893514", "L-UT-1", "NOEXP"]
    assert [r["lot"] for r in filter_rows(only_aa, "all", q="ulthera")] == ["L-UT-1"]       # ค้นชื่อ ไม่สนตัวพิมพ์
    assert [r["lot"] for r in filter_rows(only_aa, "all", q="j01005")] == ["1002893514", "1003020894"]   # ค้นรหัส Odoo
    assert [r["lot"] for r in filter_rows(only_aa, "all", q="1003020")] == ["1003020894"]   # ค้นเลข lot บางส่วน
    s = summarize(filter_rows(only_aa, "watch"))
    assert s["rows"] == 3 and s["by_status"]["expired"] == {"rows": 1, "qty": 2.0} and s["by_status"]["soon"]["qty"] == 1.0 and s["lots"] == 3 and s["products"] == 2

    # Export Excel (3 ชีต) + กรณีไม่มีแถว
    with tempfile.TemporaryDirectory() as tmp:
        res = build_expiry_export(filter_rows(only_aa, "watch"), Path(tmp), "ทดสอบ")
        assert res["rows"] == 3 and res["expired"] == 1 and res["soon"] == 1 and res["watch"] == 1 and res["format"] == "xlsx", res
        from openpyxl import load_workbook
        wb = load_workbook(res["path"])
        assert wb.sheetnames == ["รายการ", "สรุปต่อ location", "สรุปต่อสินค้า", "สรุปต่อหน่วยนับ", "สรุปต่อประเภทที่เก็บ"]
        ws = wb["รายการ"]
        assert ws["A2"].value == "สถานะ" and ws["A3"].value == "หมดอายุแล้ว" and ws["G3"].value == "1002893514" and ws["C3"].value == th_of(-10)
        hdr = [c.value for c in ws[2]]
        assert hdr[hdr.index("จำนวน") + 1] == "หน่วย", hdr          # หน่วยนับต้องอยู่ติดกับจำนวนเสมอ (กันคนอ่านผิดหน่วย)
        assert ws.cell(3, hdr.index("หน่วย") + 1).value == "Shot"
        assert ws.cell(3, hdr.index("ประเภทที่เก็บ") + 1).value == "คลังกลาง"
        loc = {ws2.cell(r, 1).value: [ws2.cell(r, c).value for c in range(2, 10)] for ws2 in [wb["สรุปต่อ location"]] for r in range(2, ws2.max_row + 1)}
        assert loc["EKW-CNI"][:3] == [2, 1, 2.0] and loc["CLP-CNI"][3:5] == [1, 1.0], loc   # EKW-CNI: 2 แถว หมดอายุ 1 (2 ชิ้น) · CLP-CNI: soon 1 (1 ชิ้น)
        assert wb["สรุปต่อสินค้า"].max_row == 3   # Juvederm + Ulthera
        empty = build_expiry_export([], Path(tmp))
        assert empty["path"] is None and empty["rows"] == 0
        # Export ให้ dp (ทุกล็อต ไม่กรองช่วง) — company id → SLC/Lumie, มีทั้ง code (SLC-MASTER-INV) และ product_code (default_code)
        from odoo.expiry import build_expiry_dp_export
        dp = build_expiry_dp_export(rows, Path(tmp))
        assert dp["rows"] == 5 and dp["companies"] == {"SLC": 4, "Lumie": 1} and dp["no_code"] == 0, dp
        lines = Path(dp["path"]).read_text(encoding="utf-8-sig").strip().split("\n")
        assert lines[0] == "company,code,product_code,product,lot,location,qty,reserved,exp,mfg,in_date"
        assert f"SLC,IN000002533,FGP-83-J01005-00,Juvederm Skinvive [1 ml x 2],1002893514,EKW-CNI,2,0,{th_of(-10)},2024-10-01,2025-08-08" in lines
        assert any(l.startswith("Lumie,,FGP-83-A03002-00,Allergan Botox,BTX-9,EKW-LUM,500,0,") for l in lines)   # Lumie ไม่มี ref_old_id → code ว่าง ใช้ product_code
        assert build_expiry_dp_export([], Path(tmp))["path"] is None
    print("expiry OK:", res)

    # --- "เอาแค่เฉพาะปัจจุบัน" (11/09/2026): กลุ่มหมดอายุแล้ว แสดงเฉพาะที่หมดอายุ "ปีนี้" เว้นแต่ผู้ใช้ติ๊กขอดูของเก่า ---
    from odoo.expiry import count_old_expired, expired_year_of, row_key
    old_row = {**by_lot["1002893514"], "lot": "OLD-2565", "lot_id": 900, "exp": f"{th_today.year - 2}-01-31",
               "days": -900, "status": "expired"}
    mixed = only_aa + [old_row]
    assert expired_year_of(old_row) == th_today.year - 2 and count_old_expired(mixed) == 1
    assert [r["lot"] for r in filter_rows(mixed, "expired")] == ["1002893514"]                       # ค่าเริ่มต้น = ปีนี้เท่านั้น
    assert [r["lot"] for r in filter_rows(mixed, "expired", expired_scope="all")] == ["1002893514", "OLD-2565"]
    assert "OLD-2565" not in [r["lot"] for r in filter_rows(mixed, "watch")]                         # มีผลกับทุก horizon...
    assert "OLD-2565" in [r["lot"] for r in filter_rows(mixed, "all")]                               # ...ยกเว้น "ทุกล็อต" (dp export ต้องได้ครบ)
    assert row_key(by_lot["1002893514"]) == "10:100:513"                                             # product_id:lot_id:location_id
    assert row_key({"product_code": "X", "lot": "L", "location": "A"}) == "t:X|L|A"                  # ไม่มี id → ถอยมาใช้ข้อความ

    # --- สถานะ "ตรวจกับ Warehouse" ต่อล็อต (logs\\expiry_check.json) — ติ๊กแล้วจำไว้ข้ามการรีเฟรช ---
    from odoo.expiry_check import STATUS, ExpiryCheck
    with tempfile.TemporaryDirectory() as tmp:
        chk = ExpiryCheck(Path(tmp))
        picked = [by_lot["1002893514"], by_lot["1003020894"]]
        assert chk.mark(picked, "sent", note="ฝากเช็คหน่อย", by="Veerachai") == {"updated": 2, "cleared": 0, "status": "sent"}
        assert chk.mark([by_lot["1002893514"]], "present")["updated"] == 1        # เปลี่ยนสถานะทับของเดิมได้
        again = ExpiryCheck(Path(tmp))                                           # อ่านจากไฟล์ใหม่ = จำได้จริง ไม่ได้อยู่แค่ในหน่วยความจำ
        rows2 = again.attach([dict(r) for r in only_aa])
        by2 = {r["lot"]: r for r in rows2}
        assert by2["1002893514"]["check"]["status"] == "present" and by2["1002893514"]["check"]["label"] == STATUS["present"]
        assert by2["1002893514"]["check"]["note"] == "ฝากเช็คหน่อย"              # note เดิมไม่หายตอนเปลี่ยนสถานะ
        assert by2["1003020894"]["check"]["status"] == "sent" and by2["1003020894"]["check"]["by"] == "Veerachai"
        assert by2["L-UT-1"]["check"] is None and by2["L-UT-1"]["key"] == row_key(by_lot["L-UT-1"])
        assert again.summarize(rows2) == {"none": 2, "sent": 1, "present": 1, "missing": 0, "done": 0}
        assert again.mark([by_lot["1002893514"]], "") == {"updated": 0, "cleared": 1, "status": ""}
        assert ExpiryCheck(Path(tmp)).get(row_key(by_lot["1002893514"])) is None
        try:
            again.mark(picked, "ไม่มีสถานะนี้")
        except ValueError:
            pass
        else:
            raise AssertionError("สถานะที่ไม่รู้จักต้อง raise ValueError")
    # --- หน่วยนับ (15/09/2026): ห้ามบวกจำนวนข้ามหน่วย ---
    from odoo.expiry import filter_excluded
    assert by_lot["1002893514"]["uom"] == "Shot" and by_lot["L-UT-1"]["uom"] == "Unit" and by_lot["NOEXP"]["uom"] == ""
    su = summarize(only_aa)["by_uom"]
    assert su["Shot"] == {"rows": 2, "qty": 3.0} and su["Unit"] == {"rows": 1, "qty": 2400.0}, su
    assert list(su)[0] == "Shot"                                  # เรียงตามจำนวนแถวมากไปน้อย
    assert "pc" not in su                                         # Botox เป็นของ Lumie ถูกกรองบริษัทออกไปแล้ว

    # --- ตัดสินค้าที่เลิกใช้ (config.yaml → expiry.exclude_*) ---
    assert filter_excluded(rows, None, None) == (rows, 0)          # ไม่ตั้งค่า = ไม่ตัดอะไรเลย
    kept, cut = filter_excluded(rows, ["FM2-79-U01003-04"], None)
    assert cut == 1 and all(r["product_code"] != "FM2-79-U01003-04" for r in kept)
    kept, cut = filter_excluded(rows, ["in000002533"], None)       # เทียบ ref_old_id ได้ด้วย ไม่สนตัวพิมพ์
    assert cut == 2, cut
    kept, cut = filter_excluded(rows, None, ["- old"])             # กรองด้วยคำในชื่อ
    assert cut == 1 and all("- Old" not in r["product"] for r in kept)
    # --- ประเภทที่เก็บ (15/09/2026): คลังกลาง / พักรอคืน-ทำลาย / สาขา — กันส่งของที่ไม่ใช่งานจัดซื้อไปหาจัดซื้อ ---
    from odoo.expiry import DEFAULT_LOC_KINDS, classify_location
    assert classify_location("EKW-CNI") == "warehouse"
    assert classify_location("EKW-CNI/RHO") == "quarantine" and classify_location("EKW-CNI/SHO") == "quarantine"
    assert classify_location("TLH-HOS/SHO") == "quarantine"        # ที่พักของของโรงพยาบาลก็นับเป็น quarantine
    assert classify_location("CLP-CNI") == "branch" and classify_location("") == "branch"
    assert classify_location("EKW-CNI", {"warehouse": ["ABC"], "quarantine": []}) == "branch"   # ตั้งค่าเองได้
    assert by_lot["1002893514"]["loc_kind"] == "warehouse" and by_lot["1003020894"]["loc_kind"] == "branch"
    assert summarize(only_aa)["by_kind"] == {"warehouse": 3, "branch": 1, "quarantine": 0}
    assert [r["lot"] for r in filter_rows(only_aa, "all", loc_kind="branch")] == ["1003020894"]
    assert len(filter_rows(only_aa, "all", loc_kind="warehouse")) == 3
    # ติ๊กได้หลายประเภท (checkbox) — เจ้าของใช้ "คลังกลาง + สาขา" เพื่อได้เฉพาะของที่ยังอยู่ในพื้นที่ทำงาน
    assert len(filter_rows(only_aa, "all", loc_kind=["warehouse", "branch"])) == 4
    assert len(filter_rows(only_aa, "all", loc_kind=["quarantine"])) == 0
    assert len(filter_rows(only_aa, "all", loc_kind=[])) == 4          # ไม่ติ๊กอะไรเลย = เอาทุกที่เก็บ
    from odoo.expiry import count_by_kind
    assert count_by_kind(only_aa) == {"warehouse": 3, "branch": 1, "quarantine": 0}
    assert DEFAULT_LOC_KINDS["quarantine"] == ["/RHO", "/SHO"]
    print("expiry loc_kind OK")
    print("expiry uom/exclude OK")

    # ---- สถานะ Active / INACTIVE จาก dp (17/09/2026) — Odoo ไม่มีข้อมูลนี้ ต้องไปถาม dp ----
    from odoo.expiry import ACTIVE_LABEL, attach_active, count_by_active

    act_rows = [
        {"code": "IN000001986", "product_code": "FM2-79-U03008-04", "product": "DEMA BOOSTER", "status": "expired", "loc_kind": "branch"},
        {"code": "", "product_code": "FGC-01-S01031-03", "product": "Sunscreen", "status": "expired", "loc_kind": "warehouse"},
        {"code": "IN000000001", "product_code": "FM9-99-X99999-99", "product": "ของที่ไม่มีในไฟล์ Master", "status": "soon", "loc_kind": "branch"},
    ]
    # แผนที่จาก dp: จับคู่ได้ทั้งรหัส SLC-MASTER-INV และ New Inventory ID (ไฟล์ Master เก็บคนละคอลัมน์ 80% ไม่เท่ากัน)
    smap = {"IN000001986": "INACTIVE", "FM2-79-U03008-04": "INACTIVE", "FGC-01-S01031-03": "active"}
    hit = attach_active(act_rows, smap)
    assert hit == 2 and [r["active"] for r in act_rows] == ["INACTIVE", "active", "unknown"], act_rows
    assert act_rows[0]["active_label"] == ACTIVE_LABEL["INACTIVE"]
    assert count_by_active(act_rows) == {"active": 1, "INACTIVE": 1, "unknown": 1}
    # จับคู่ด้วย product_code ได้ด้วย แม้ code จะว่าง
    assert act_rows[1]["active"] == "active"
    # ตัวกรอง
    assert [r["product"] for r in filter_rows(act_rows, "all", active="INACTIVE")] == ["DEMA BOOSTER"]
    assert [r["product"] for r in filter_rows(act_rows, "all", active=["active", "unknown"])] == ["Sunscreen", "ของที่ไม่มีในไฟล์ Master"]
    assert len(filter_rows(act_rows, "all", active=None)) == 3          # ไม่กรอง = ครบ
    assert len(filter_rows(act_rows, "all", active=[])) == 3            # ติ๊กว่างก็ไม่กรอง
    # กรองร่วมกับ horizon: INACTIVE + เฉพาะหมดอายุ
    assert len(filter_rows(act_rows, "expired", expired_scope="all", active="INACTIVE")) == 1

    # fetch_sku_status: dp รุ่นเก่าที่ยังไม่มี endpoint → DpEndpointMissing (ไม่ใช่ error งงๆ)
    import os as _os
    from unittest import mock as _mock
    from odoo import dp_sync as _dps

    class _Resp:
        def __init__(self, code, payload=None, text=""):
            self.status_code, self._p, self.text = code, payload or {}, text
        def json(self):
            if self._p is None: raise ValueError("no json")
            return self._p

    class _S:
        code = 200
        payload = {"rows": [{"company": "SLC", "code": "IN000001986", "inv_id": "FM2-79-U03008-04", "active": "INACTIVE"},
                            {"company": "SLC", "code": "CSA-05-G00071-00", "inv_id": "CSA-05-G00071-00", "active": "EKW"},
                            {"company": "Lumie", "code": "IN000001986", "inv_id": "FM2-79-U03008-04", "active": "EKW"}], "n": 3}
        def post(self, url, json=None, headers=None, timeout=None):
            return _Resp(200, {"team": "Demand Planning", "role": "planner"})
        def get(self, url, headers=None, timeout=None):
            return _Resp(_S.code, _S.payload if _S.code == 200 else None, "not found")

    with _mock.patch.object(_dps.requests, "Session", _S), _mock.patch.dict(_os.environ, {"DP_IMPORT_KEY": "", "DP_PIN": ""}):
        _S.code = 200
        res = _dps.fetch_sku_status({"dp": {"url": "https://dp.example", "pin": "111111"}})
        # รหัสซ้ำข้ามบริษัท (SLC = INACTIVE, Lumie = EKW) → ให้ "ยังใช้อยู่" ชนะ กันบอกผิดว่าเลิกใช้
        assert res["map"]["IN000001986"] == "active" and res["map"]["FM2-79-U03008-04"] == "active", res["map"]
        assert res["map"]["CSA-05-G00071-00"] == "active" and res["n"] == 3
        _S.code = 404
        try:
            _dps.fetch_sku_status({"dp": {"url": "https://dp.example", "pin": "111111"}})
            raise AssertionError("ต้องโยน DpEndpointMissing")
        except _dps.DpEndpointMissing:
            pass
    print("expiry active/INACTIVE OK")
    # --- SOH export (15/09/2026): ยอดต่อสินค้า × location สำหรับแทนการ export มือเข้าไฟล์ Master ---
    from odoo.soh import build_soh_export, fetch_soh_rows, summarize_soh

    class FakeSohRPC(FakeExpiryRPC):
        async def search_read(self, model, domain, fields, limit=1000, order=None):
            assert model == "stock.quant"
            assert domain == [["location_id.usage", "=", "internal"]], domain   # SOH ต้องไม่กรอง lot/qty
            base = await FakeExpiryRPC.search_read(self, model,
                [["location_id.usage", "=", "internal"], ["quantity", ">", 0], ["lot_id", "!=", False]], fields)
            for r in base:
                r["available_quantity"] = r["quantity"] - r["reserved_quantity"]
            # แถวไม่มี lot (SOH ต้องนับด้วย) + แถวว่างที่ต้องถูกตัดทิ้ง
            base.append(dict(id=90, product_id=[11, "Ulthera Tip"], location_id=[513, "EKW-CNI"], lot_id=False,
                             quantity=5, reserved_quantity=0, available_quantity=5, in_date=False,
                             company_id=[1, "Aesthetic Answer Co., Ltd."]))
            base.append(dict(id=91, product_id=[11, "Ulthera Tip"], location_id=[999, "CLP-CNI"], lot_id=False,
                             quantity=0, reserved_quantity=0, available_quantity=0, in_date=False,
                             company_id=[1, "Aesthetic Answer Co., Ltd."]))
            return base

    soh = await fetch_soh_rows(FakeSohRPC(), [1])
    by = {(r["product_code"], r["location"]): r for r in soh}
    assert all(r["company_id"] == 1 for r in soh), "ต้องกรองบริษัทตาม config"
    assert ("FM2-79-U01003-04", "CLP-CNI") not in by                     # แถว qty=0 ต้องถูกตัดทิ้ง
    ulthera = by[("FM2-79-U01003-04", "EKW-CNI")]
    assert ulthera["qty"] == 2405 and ulthera["lots"] == 2               # รวม lot L-UT-1 (2400) + แถวไม่มี lot (5)
    assert ulthera["loc_kind"] == "warehouse" and ulthera["uom"] == "Unit"
    assert by[("FGP-83-J01005-00", "EKW-CNI")]["available"] == 2         # available = qty - reserved
    assert summarize_soh(soh)["by_kind"]["warehouse"]["rows"] >= 1
    with tempfile.TemporaryDirectory() as tmp:
        near = filter_rows(only_aa, "soon", expired_scope="all")
        r = build_soh_export(soh, Path(tmp), near, 90)
        assert r["format"] == "xlsx" and r["rows"] == len(soh) and r["near_rows"] == len(near), r
        from openpyxl import load_workbook
        wb2 = load_workbook(r["path"])
        assert wb2.sheetnames == ["SOH (รายละเอียด)", "SOH (สรุปต่อรหัส)", "Near Expired"]
        hdr = [c.value for c in wb2["SOH (รายละเอียด)"][2]]
        assert hdr[hdr.index("Available Quantity") - 1] == "ประเภทที่เก็บ"
        assert build_soh_export([], Path(tmp))["path"] is None
    print("soh OK:", summarize_soh(soh))
    print("expiry check OK")

    # อีเมลสรุป — หมดอายุแล้ว/ใกล้หมดลงตาราง (แดง/ส้ม), เฝ้าระวังนับแต่ไม่ลงตาราง, ตัดที่ max_rows
    summ = Mailer.build_expiry_summary(filter_rows(only_aa, "watch"), 90, 180, "ทดสอบ")
    assert summ["stats"] == {"rows": 3, "expired": 1, "soon": 1, "watch": 1, "ok": 0, "shown": 2, "truncated": 0}, summ["stats"]
    assert "<b style='color:#dc2626'>-10</b>" in summ["html"] and "<b style='color:#d97706'>30</b>" in summ["html"]
    assert "L-UT-1" not in summ["html"]   # แถวเฝ้าระวังไม่ลงตาราง (แค่นับ)
    assert "Expired 1" in summ["subject"] and "≤90 days 1" in summ["subject"] and "ทดสอบ" in summ["subject"]
    trunc = Mailer.build_expiry_summary(filter_rows(only_aa, "soon"), 90, 180, max_rows=1)
    assert trunc["stats"]["shown"] == 1 and trunc["stats"]["truncated"] == 1 and "showing 1 of 1" not in trunc["html"] and "1003020894" not in trunc["html"]
    none = Mailer.build_expiry_summary([], 90, 180)
    assert none["stats"]["expired"] == 0 and "none 🎉" in none["html"]
    print("expiry mailer OK:", summ["subject"])

    # ---- ส่งขึ้น dp โดยตรง (odoo/dp_sync.py) — จำลอง HTTP ไม่ยิงเน็ตจริง ----
    import os
    from unittest import mock
    from odoo import dp_sync
    from odoo.dp_sync import DpSyncError, aggregate_po_dates, dp_settings, push_lots, push_po_dates

    cfg = {"dp": {"url": "https://dp.example/", "pin": "111111"}}
    NOENV = {"DP_IMPORT_KEY": "", "DP_PIN": ""}
    # ตัวกันเปลืองโควตา D1 จำลายนิ้วมือข้อมูลไว้ใน logs\dp_push.json — เทสต์ต้องใช้โฟลเดอร์ชั่วคราวของตัวเอง
    # และส่ง force=True ในเคสเดิม ๆ (ส่งข้อมูลชุดเดิมซ้ำหลายรอบ) ไม่งั้นรอบที่ 2 จะถูกข้าม
    dpdir = Path(tempfile.mkdtemp(prefix="dp_state_"))
    def PL(rows_, cfg_=None, **kw):   # push_lots แบบบังคับส่ง "ทั้งชุด" เสมอ ลงโฟลเดอร์ชั่วคราว (เคสเดิมก่อนมีโหมด delta)
        kw.setdefault("full", True)
        return push_lots(rows_, cfg_ or cfg, force=True, log_dir=dpdir, **kw)

    class Resp:
        def __init__(self, code=200, payload=None, text=""):
            self.status_code, self._p, self.text = code, (payload if payload is not None else {"ok": True, "rowsUpdated": 2}), text
        def json(self): return self._p

    class FakeSession:
        """แทน requests.Session — เก็บทุก call ไว้ตรวจ · login คืน role ตาม LOGIN_ROLE"""
        login_role = "planner"
        key_ok = True          # False = dp ตอบ 401 ให้ทาง header key (จำลอง key ไม่ตรง)
        delta_ready = True     # False = จำลอง dp ที่ยังไม่ได้ deploy รุ่นรองรับ delta
        lots_fp: dict = {}     # ลายนิ้วมือชุด lot ต่อบริษัทที่ "dp จำลอง" ถืออยู่ (= lotsMeta[company].fp ของจริง)
        calls: list = []
        def post(self, url, json=None, headers=None, timeout=None):
            FakeSession.calls.append((url, json, dict(headers or {})))
            if url.endswith("/api/login"):
                if json.get("pin") != "111111":
                    return Resp(401, {"error": "PIN ไม่ถูกต้อง"})
                return Resp(200, {"team": "Demand Planning", "role": FakeSession.login_role})
            if (headers or {}).get("x-import-key") and not FakeSession.key_ok:
                return Resp(401, {"error": "unauthorized"})
            if url.endswith("/api/import/lots"):
                # จำลอง dp รุ่นใหม่: เช็ค base_fp ในโหมด delta แล้วตอบ pruned/mode กลับมา
                co_ = str(json.get("company") or "SLC")
                if json.get("mode") == "delta" and str(json.get("base_fp") or "") != str(FakeSession.lots_fp.get(co_, "")):
                    return Resp(409, {"error": "need_full", "message": "ข้อมูลไม่ตรง"})
                if json.get("final"):
                    FakeSession.lots_fp[co_] = str(json.get("fp") or "")
                if not FakeSession.delta_ready:          # จำลอง worker รุ่นเก่า: ไม่มี pruned ในคำตอบ
                    return Resp(200, {"ok": True, "upserted": len(json.get("rows") or [])})
                return Resp(200, {"ok": True, "upserted": len(json.get("rows") or []),
                                  "pruned": len(json.get("prune") or []), "mode": json.get("mode") or "replace"})
            return Resp()

    def reset(role="planner", key_ok=True, delta_ready=True, lots_fp=None):
        FakeSession.calls = []; FakeSession.login_role = role; FakeSession.key_ok = key_ok
        FakeSession.delta_ready = delta_ready
        if lots_fp is not None:
            FakeSession.lots_fp = dict(lots_fp) if isinstance(lots_fp, dict) else {"SLC": lots_fp, "Lumie": lots_fp}

    # --- dp_settings: ต้องมี url เสมอ · ต้องมี key หรือ pin อย่างน้อยหนึ่ง ---
    with mock.patch.dict(os.environ, NOENV):
        try:
            dp_settings({"dp": {"pin": "111111"}}); raise AssertionError("ต้อง error เมื่อไม่มี url")
        except DpSyncError as e:
            assert "dp.url" in str(e)
        try:
            dp_settings({"dp": {"url": "https://dp.example"}}); raise AssertionError("ต้อง error เมื่อไม่มีทั้ง key และ pin")
        except DpSyncError as e:
            assert "dp.pin" in str(e) and "DP_IMPORT_KEY" in str(e)
        assert dp_settings(cfg) == ("https://dp.example", "", "111111")      # ตัด / ท้าย url · pin จาก config
    with mock.patch.dict(os.environ, {"DP_IMPORT_KEY": "k123", "DP_PIN": "222222"}):
        assert dp_settings(cfg) == ("https://dp.example", "k123", "222222")  # .env ชนะ config

    with mock.patch.object(dp_sync.requests, "Session", FakeSession):
        # --- ทางปกติ: ไม่มี key เลย → login ด้วย PIN แล้วยิงด้วย cookie (ไม่มี header key) ---
        with mock.patch.dict(os.environ, NOENV):
            reset()
            rows_lots = [dict(r) for r in rows] + [dict(rows[0], code="", product_code="", lot="NOCODE")]
            res = PL(rows_lots)
            assert {k: res[k] for k in ("companies", "rows", "no_code", "url", "auth", "written")} == {
                "companies": {"SLC": 4, "Lumie": 1}, "rows": 5, "no_code": 1, "url": "https://dp.example", "auth": "pin",
                "written": 10}, res      # written = 5 ล็อต × 2 (ลบ+ใส่) = แถวที่ D1 นับ
            assert FakeSession.calls[0][0] == "https://dp.example/api/login" and FakeSession.calls[0][1] == {"pin": "111111"}
            assert [c[0] for c in FakeSession.calls[1:]] == ["https://dp.example/api/import/lots"] * 2
            assert "x-import-key" not in FakeSession.calls[1][2]
            slc = next(c[1] for c in FakeSession.calls[1:] if c[1]["company"] == "SLC")
            assert slc["replace"] is True and slc["final"] is True and slc["totals"] == {"rows": 4} and len(slc["rows"]) == 4
            assert slc["rows"][0]["lot"] == "1002893514" and slc["rows"][0]["exp"] == th_of(-10) and slc["rows"][0]["code"] == "IN000002533"

            # PIN ของทีมที่ดูได้อย่างเดียว → ไม่ยอมส่ง (กันข้อมูลหายเงียบๆ)
            reset(role="viewer")
            try:
                PL(rows); raise AssertionError("ต้อง error เมื่อ PIN ไม่ใช่ planner")
            except DpSyncError as e:
                assert "planner" in str(e)

            # PIN ผิด → ข้อความบอกที่แก้
            reset()
            try:
                PL(rows, {"dp": {"url": "https://dp.example", "pin": "999999"}}); raise AssertionError("ต้อง error เมื่อ PIN ผิด")
            except DpSyncError as e:
                assert "dp.pin" in str(e)

            # chunking: 700 แถว → 3 request (replace เฉพาะก้อนแรก, final เฉพาะก้อนสุดท้าย)
            reset()
            PL([dict(rows[0], lot=f"L{i}") for i in range(700)])
            imp = [c for c in FakeSession.calls if c[0].endswith("/api/import/lots")]
            assert [(c[1]["replace"], c[1]["final"], len(c[1]["rows"])) for c in imp] == [(True, False, 300), (False, False, 300), (False, True, 100)]

        # --- มี key → ใช้ header ไม่ต้อง login ---
        with mock.patch.dict(os.environ, {"DP_IMPORT_KEY": "k123", "DP_PIN": ""}):
            reset()
            res = PL(rows)
            assert res["auth"] == "key" and not any(c[0].endswith("/api/login") for c in FakeSession.calls)
            assert FakeSession.calls[0][2]["x-import-key"] == "k123"

            # key ไม่ตรงกับ Cloudflare (401) → ถอยไป login ด้วย PIN ให้เอง แล้วส่งต่อจนจบ
            reset(key_ok=False)
            res = PL(rows)
            assert res["auth"] == "pin" and any(c[0].endswith("/api/login") for c in FakeSession.calls), FakeSession.calls
            assert res["rows"] == 4 + 1

        # --- วันที่ PO: รวมต่อรหัส เลือก ETA เร็วสุด รวม qty · ข้ามไม่มีรหัส/ไม่มี ETA ---
        po_rows = [
            {"code": "IN1", "po": "PO-1", "qty": 50, "order_date": "2026-08-20", "eta": "2026-09-20"},
            {"code": "IN1", "po": "PO-2", "qty": 30, "order_date": "2026-08-25", "eta": "2026-09-25"},
            {"code": "IN2", "po": "PO-3", "qty": 20, "order_date": "2026-07-15", "eta": "2026-08-01"},
            {"code": "", "po": "PO-4", "qty": 5, "order_date": "2026-08-28", "eta": "2026-09-05"},
            {"code": "IN3", "po": "PO-5", "qty": 5, "order_date": "2026-08-29", "eta": None},
        ]
        agg = aggregate_po_dates(po_rows)
        assert agg == [{"code": "IN2", "pr_po": "PO-3", "pr_qty": 20, "pr_date": "2026-07-15", "pr_eta": "2026-08-01"},
                       {"code": "IN1", "pr_po": "PO-1", "pr_qty": 80, "pr_date": "2026-08-20", "pr_eta": "2026-09-20"}], agg
        with mock.patch.dict(os.environ, NOENV):
            reset()
            res = push_po_dates(po_rows, cfg, force=True, log_dir=dpdir)
            assert {k: res[k] for k in ("codes", "rowsUpdated", "url", "auth", "written")} == {
                "codes": 2, "rowsUpdated": 2, "url": "https://dp.example", "auth": "pin", "written": 2}, res
            imp = [c for c in FakeSession.calls if c[0].endswith("/api/import/po-dates")]
            assert len(imp) == 1 and len(imp[0][1]["items"]) == 2

            # dp ตอบ error → DpSyncError พร้อมข้อความจาก dp
            class BadSession(FakeSession):
                def post(self, url, json=None, headers=None, timeout=None):
                    if url.endswith("/api/login"):
                        return Resp(200, {"team": "Demand Planning", "role": "planner"})
                    return Resp(500, {"error": "D1_ERROR: something broke"})
            with mock.patch.object(dp_sync.requests, "Session", BadSession):
                try:
                    PL(rows); raise AssertionError("ต้อง error")
                except DpSyncError as e:
                    assert "500" in str(e) and "something broke" in str(e)

        # ---- ตัวกันเปลืองโควตา D1 (15 ก.ย. 2569): ข้อมูลเดิม = ไม่ส่งซ้ำ / auto ส่งวันละครั้ง ----
        with mock.patch.dict(os.environ, NOENV):
            from odoo.dp_sync import quota_today, load_push_state

            g = Path(tempfile.mkdtemp(prefix="dp_guard_"))
            reset()
            first = push_lots(rows, cfg, log_dir=g)                 # รอบแรก: ไม่มีบันทึกเดิม → ส่งจริง
            assert not first.get("skipped") and first["rows"] == 5 and first["written"] == 10, first
            assert len([c for c in FakeSession.calls if c[0].endswith("/api/import/lots")]) == 2   # SLC + Lumie

            # รอบที่ 2 ข้อมูลชุดเดิมเป๊ะ → ต้องไม่ยิงเข้า dp เลยแม้แต่ login
            reset()
            again = push_lots(rows, cfg, log_dir=g)
            assert again["skipped"] == "same" and "ไม่ต้องส่งซ้ำ" in again["reason"], again
            assert FakeSession.calls == [], FakeSession.calls      # ไม่ต่อเน็ตเลย = ไม่กินโควตา
            assert again["rows"] == 5 and again["companies"] == {"SLC": 4, "Lumie": 1}

            # force=True แต่ข้อมูลไม่เปลี่ยนเลย → ข้ามตัวกัน "ไม่ส่งซ้ำ" ได้ก็จริง แต่ delta ไม่มีอะไรจะส่ง = ไม่ยิงสักนัด
            reset()
            forced = push_lots(rows, cfg, force=True, log_dir=g)
            assert set(forced["modes"].values()) == {"nochange"} and forced["written"] == 0, forced
            assert not any(c[0].endswith("/api/import/lots") for c in FakeSession.calls)

            # เพิ่มล็อตใหม่ 1 แถว → โหมด delta ส่งแค่แถวเดียว (ไม่ใช่ 5 แถว × 2 = 10)
            reset()
            changed = push_lots(rows + [dict(rows[0], lot="NEWLOT")], cfg, log_dir=g)
            assert changed["modes"]["SLC"] == "delta" and changed["changed"] == 1 and changed["pruned"] == 0, changed
            assert changed["written"] == 1 and changed["rows"] == 6, changed
            sent = [c for c in FakeSession.calls if c[0].endswith("/api/import/lots")]
            assert len(sent) == 1 and len(sent[0][1]["rows"]) == 1 and sent[0][1]["mode"] == "delta", sent
            assert sent[0][1]["replace"] is False and sent[0][1]["final"] is True and sent[0][1]["fp"], sent[0][1]

            # เอาล็อตนั้นออก → delta สั่งลบเฉพาะแถวนั้น (prune) ไม่ใช่ลบทั้งชุดแล้วใส่ใหม่
            reset()
            back = push_lots(rows, cfg, log_dir=g)
            assert back["modes"]["SLC"] == "delta" and back["changed"] == 0 and back["pruned"] == 1, back
            pr = [c[1]["prune"] for c in FakeSession.calls if c[0].endswith("/api/import/lots")]
            assert len(pr) == 1 and len(pr[0]) == 1 and pr[0][0]["lot"] == "NEWLOT", pr

            # แก้จำนวนของล็อตเดิม → ส่งแค่แถวนั้นแถวเดียว (แถวอื่นค่าเท่าเดิมจึงไม่ถูกแตะ)
            reset()
            qty = push_lots([dict(r) for r in rows[:-1]] + [dict(rows[-1], qty=999)], cfg, log_dir=g)
            assert qty["changed"] == 1 and qty["pruned"] == 0 and qty["written"] == 1, qty

            # dp บอกว่าข้อมูลไม่ตรงกัน (409 need_full) → ถอยไปส่งใหม่ทั้งชุดเอง ไม่ใช่โยน error ใส่หน้าเจ้าของ
            reset(lots_fp="ของใครไม่รู้")   # ทั้งสองบริษัทไม่ตรงกับที่บอทจำ
            heal = push_lots(rows, cfg, log_dir=g)
            # Lumie ไม่มีอะไรเปลี่ยนจึงไม่ได้ยิงเลย → ไม่รู้ตัวว่า dp เพี้ยน (ยอมรับได้ ประหยัดกว่า · ซ่อมได้ด้วยติ๊ก "ส่งใหม่ทั้งชุด")
            assert heal["modes"] == {"SLC": "replace", "Lumie": "nochange"} and heal["written"] == 4 * 2, heal
            assert any(c[1].get("replace") for c in FakeSession.calls if c[0].endswith("/api/import/lots"))

            # dp ที่ยังไม่ได้ deploy รุ่นรองรับ delta (คำตอบไม่มี pruned) → ห้ามจำ snapshot ไว้ใช้รอบหน้าเด็ดขาด
            g2 = Path(tempfile.mkdtemp(prefix="dp_old_"))
            reset(delta_ready=False, lots_fp={})
            old_dp = push_lots(rows, cfg, log_dir=g2)
            assert old_dp.get("dp_old") is True and old_dp["modes"]["SLC"] == "replace", old_dp
            assert dp_sync.load_snapshot(g2) == {}, "dp รุ่นเก่า = ต้องไม่เก็บ snapshot"
            reset(delta_ready=False, lots_fp={})
            again2 = push_lots(rows, cfg, force=True, log_dir=g2)
            assert again2["modes"]["SLC"] == "replace" and again2.get("dp_old") is True, again2

            # ตัวนับโควตาต่อวัน: สะสมเฉพาะรอบที่ส่งจริง (10 เต็ม + 0 + 1 + 1 + 1 + 8 ซ่อม = 21)
            q = quota_today(g)
            assert q["limit"] == 100_000 and q["written"] == 21 and q["left"] == 100_000 - 21, q
            assert q["day"] == dp_sync._utc_day()

            # daily=True (ตัวกันเก่า สำหรับคนที่ยังอยากล็อกวันละรอบ): วันนี้ส่งไปแล้ว → ข้าม ไม่ยิงเลย
            reset()
            daily = push_lots(rows + [dict(rows[0], lot="ANOTHER")], cfg, daily=True, log_dir=g)
            assert daily["skipped"] == "daily" and FakeSession.calls == [], daily

            # ...แต่ถ้าเป็นคนละวัน (UTC) ต้องกลับมาส่งได้ตามปกติ
            st = load_push_state(g); st["lots"]["utc_day"] = "2000-01-01"
            dp_sync.save_push_state(st, g)
            reset()
            nextday = push_lots(rows + [dict(rows[0], lot="ANOTHER")], cfg, daily=True, log_dir=g)
            assert not nextday.get("skipped") and nextday["changed"] == 1, nextday

            # โควตา D1 หมด → ต้องแปลงเป็นข้อความที่เจ้าของอ่านรู้เรื่อง ไม่ใช่ D1_ERROR ดิบ
            class QuotaSession(FakeSession):
                def post(self, url, json=None, headers=None, timeout=None):
                    if url.endswith("/api/login"):
                        return Resp(200, {"team": "Demand Planning", "role": "planner"})
                    return Resp(500, {"error": "D1_ERROR: Your account has exceeded D1's free tier daily row write limit."})
            with mock.patch.object(dp_sync.requests, "Session", QuotaSession):
                try:
                    push_lots(rows, cfg, force=True, log_dir=g); raise AssertionError("ต้อง error")
                except DpSyncError as e:
                    assert "โควตา" in str(e) and "07:00" in str(e) and "$5" in str(e), str(e)
            # ส่งไม่สำเร็จต้องไม่ถูกจดเป็น "ส่งแล้ว" (ไม่งั้นรอบหน้าจะถูกข้ามทั้งที่ dp ยังไม่ได้ข้อมูล)
            assert quota_today(g)["written"] == 22, quota_today(g)
        print("dp quota guard OK:", quota_today(g))
    print("dp_sync OK:", res)


if __name__ == "__main__":
    test_aesgcm_pure()
    asyncio.run(main())
    asyncio.run(test_po_dates())
    asyncio.run(test_expiry())
