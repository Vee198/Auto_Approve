# -*- coding: utf-8 -*-
"""ทดสอบ odoo/pr_create.py โดยไม่แตะ Odoo จริง — รัน:  python -m tests.test_pr_create

ครอบคลุมสิ่งที่พลาดแล้วเจ็บ:
  ① หาชื่อฟิลด์บรรทัดเอง ไม่ hardcode (fake ตั้งชื่อแปลกๆ ว่า product_request_line ไว้ดักโดยเฉพาะ)
  ② จับคู่สินค้าด้วย ref_old_id ก่อน แล้วค่อย default_code
  ③ โหมดตรวจก่อน (dry-run) ต้องไม่เขียนอะไรลง Odoo เลย
  ④ ของจริงต้องได้ใบสถานะ draft และรายงานกลับเว็บ dp ครบ
  ⑤ ฟิลด์บังคับที่เติมค่าไม่ได้ ต้อง "หยุดแล้วบอกชื่อฟิลด์" ไม่ใช่สร้างใบเสียๆ ไว้
  ⑥ บริษัทที่ไม่รู้จัก ต้องไม่ทำให้บริษัทอื่นล้มไปด้วย
  ⑦ **ห้ามมีการเรียกเมธอด approve ใดๆ** — กฎเหล็กข้อ 2 ของไฟล์นั้น
"""
from __future__ import annotations

import asyncio
import sys

from odoo import pr_create as P

ok, bad = [], []
def chk(name, cond, extra=""):
    (ok if cond else bad).append(name + ("" if cond else "  → " + str(extra)))

LINE_FIELD = "product_request_line"      # ชื่อแปลกโดยตั้งใจ — ถ้าโค้ด hardcode 'line_ids' จะพังทันที

PR_FIELDS = {
    "name":            {"type": "char", "string": "เลขที่", "required": False, "readonly": True},
    "state":           {"type": "selection", "string": "สถานะ", "required": False, "readonly": True},
    "company_id":      {"type": "many2one", "relation": "res.company", "string": "บริษัท", "required": True},
    "employee_id":     {"type": "many2one", "relation": "hr.employee", "string": "ผู้ขอ", "required": True},
    "request_date":    {"type": "date", "string": "วันที่ขอ", "required": True},
    "description":     {"type": "text", "string": "รายละเอียด", "required": False},
    "date_start":      {"type": "date", "string": "เริ่ม", "required": False},
    LINE_FIELD:        {"type": "one2many", "relation": P.LINE_MODEL, "string": "รายการ", "required": False},
}
LINE_FIELDS = {
    "product_id":      {"type": "many2one", "relation": "product.product", "string": "สินค้า", "required": True},
    "amount_required": {"type": "float", "string": "จำนวน", "required": True},
    "product_qty":     {"type": "float", "string": "จำนวน (มาตรฐาน)", "required": False},
    "product_uom_id":  {"type": "many2one", "relation": "uom.uom", "string": "หน่วย", "required": False},
    "name":            {"type": "char", "string": "คำอธิบาย", "required": False},
}

SAMPLE_ARCH = """<form>
  <header>
    <button name="action_submit_approval" type="object" string="ส่งขออนุมัติ" states="draft"/>
    <button name="action_approve_dept_manager" type="object" string="Approve (Dept)" states="department_approve"/>
    <button name="action_cancel" type="object" string="Cancel" states="draft,department_approve"/>
    <button name="print_report" type="action" string="Print"/>
  </header>
  <sheet><group><field name="name"/></group></sheet>
</form>"""

PRODUCTS = [
    {"id": 101, "ref_old_id": "IN000001290", "default_code": "FM2-79-U01003-04", "name": "Ulthera Tip", "uom_id": [1, "Shot"], "company_id": False},
    {"id": 102, "ref_old_id": "",            "default_code": "INV-ONLY-01",      "name": "เจอด้วย default_code", "uom_id": [1, "Shot"], "company_id": False},
]


class FakeRPC:
    """เลียนแบบ OdooRPC เท่าที่ pr_create ใช้ · เก็บทุกการเรียกไว้ตรวจย้อนหลัง"""

    def __init__(self, defaults=None, fail_create=None, extra_pr_fields=None, view_arch=None, fail_get_view=False):
        self.calls: list[tuple[str, str]] = []
        self.created: list[dict] = []
        self.defaults = defaults if defaults is not None else {"request_date": "2026-09-18", "employee_id": [7, "Veerachai"]}
        self.fail_create = fail_create
        self.extra_pr_fields = extra_pr_fields or {}
        self.view_arch = view_arch if view_arch is not None else SAMPLE_ARCH
        self.fail_get_view = fail_get_view     # จำลอง Odoo เก่าที่ไม่มี get_view (ต้องถอยไป fields_view_get)
        self.buttons: list[tuple] = []         # ปุ่มที่ถูกกด — ต้องมีได้แค่ action_send_request เท่านั้น
        self.state = "draft"                   # state ของใบที่เพิ่งสร้าง (เปลี่ยนเมื่อกดส่งขออนุมัติ)
        self.submit_raises = False             # จำลองกดปุ่มแล้ว Odoo ปฏิเสธ
        self.submit_wizard = False             # จำลองปุ่มเปิด wizard แทนที่จะเปลี่ยน state
        self.submit_noop = False               # จำลองกดแล้ว state ไม่ขยับ

    async def call(self, model, method, args=None, kwargs=None):
        self.calls.append((model, method))
        if method == "fields_get":
            if model == P.PR_MODEL:
                return {**PR_FIELDS, **self.extra_pr_fields}
            return dict(LINE_FIELDS)
        if method == "default_get":
            want = args[0]
            if model == P.PR_MODEL:
                return {k: v for k, v in self.defaults.items() if k in want}
            return {}
        if method == "create":
            if self.fail_create:
                raise P.OdooError(self.fail_create)
            self.created.append(args[0])
            return 55500 + len(self.created)
        if method == "search_read":
            domain = args[0]
            field, _op, keys = domain[0]
            return [p for p in PRODUCTS if (p.get(field) or "") in keys]
        if method == "get_view":
            if self.fail_get_view:
                raise P.OdooError("get_view: Invalid Action (จำลอง Odoo เวอร์ชันเก่า)")
            return {"arch": self.view_arch}
        if method == "fields_view_get":
            return {"arch": self.view_arch}
        raise AssertionError(f"ไม่ควรถูกเรียก: {model}.{method}")

    async def search_read(self, model, domain, fields, limit=1000, order=None):
        return await self.call(model, "search_read", [domain], {"fields": fields})

    async def read(self, model, ids, fields):
        self.calls.append((model, "read"))
        return [{"id": ids[0], "name": "PR2609-0777", "state": self.state, "company_id": [1, "Aesthetic Answer"]}]

    async def button(self, model, method, rec_id, company_id=None):
        # ด่านความปลอดภัย: pr_create กดได้ปุ่มเดียวคือ "ส่งขออนุมัติ" — ห้ามแตะปุ่มอนุมัติใด ๆ
        assert method not in P.FORBIDDEN, f"pr_create ห้ามกดปุ่มอนุมัติ: {method}"
        assert method == P.SUBMIT_METHOD, f"pr_create กดได้เฉพาะ {P.SUBMIT_METHOD} ไม่ใช่ {method}"
        self.buttons.append((model, method, rec_id))
        if self.submit_raises:
            raise P.OdooError("purchase.request.action_send_request: not allowed (simulated)")
        if self.submit_wizard:
            return {"type": "ir.actions.act_window", "res_model": "some.wizard"}
        if not self.submit_noop:
            self.state = "department_approve"
        return True


QUEUE = [
    {"id": 1, "batch": "PRQ-TEST-0001", "company": "SLC", "code": "IN000001290", "inv_id": "FM2-79-U01003-04",
     "name": "Ulthera Tip (Volume: 2400 SH)", "uom": "Shot", "qty": 1200, "cost": 120, "reason": "ของจะหมดใน 9 วัน"},
    {"id": 2, "batch": "PRQ-TEST-0001", "company": "SLC", "code": "NOT-IN-ODOO", "inv_id": "INV-ONLY-01",
     "name": "เจอด้วย default_code", "uom": "Shot", "qty": 50, "cost": 10, "reason": "ทดสอบ fallback"},
    {"id": 3, "batch": "PRQ-TEST-0001", "company": "SLC", "code": "GHOST-999", "inv_id": "GHOST-999",
     "name": "ไม่มีใน Odoo", "uom": "Unit", "qty": 5, "cost": 1, "reason": "ทดสอบจับคู่ไม่ได้"},
]
CFG = {"dp": {"url": "https://example.invalid", "pin": "111111"}}


def patch_dp(reported: list):
    P.fetch_queue = lambda cfg: [dict(r) for r in QUEUE]                      # type: ignore[assignment]
    P.report_results = lambda cfg, results: (reported.extend(results), {"updated": len(results)})[1]   # type: ignore[assignment]


async def main():
    reported: list = []
    patch_dp(reported)

    # ① + ② โครงสร้างและการจับคู่สินค้า
    rpc = FakeRPC()
    desc = await P.describe(rpc)
    chk("หาฟิลด์บรรทัดเองได้ ไม่ hardcode", desc["line_field"] == LINE_FIELD, desc["line_field"])
    chk("รู้ว่าฟิลด์ไหนบังคับกรอก", set(desc["pr_required"]) == {"company_id", "employee_id", "request_date"}, desc["pr_required"])
    prods = await P.resolve_products(rpc, QUEUE, 1)
    chk("จับคู่ด้วย ref_old_id", prods.get("1", {}).get("matched_by") == "ref_old_id", prods.get("1"))
    chk("ถอยไปใช้ default_code เมื่อ ref_old_id ไม่เจอ", prods.get("2", {}).get("matched_by") == "default_code", prods.get("2"))
    chk("ของที่ไม่มีใน Odoo ต้องไม่ถูกจับคู่มั่ว", "3" not in prods)

    # draft_buttons — หาปุ่ม "ส่งขออนุมัติ" จริง อ่านอย่างเดียว (19/09/2026)
    rpc = FakeRPC()
    b = await P.draft_buttons(rpc)
    names = {x["name"] for x in b["buttons"]}
    chk("draft_buttons เจอปุ่มที่โชว์ตอน draft", names == {"action_submit_approval", "action_cancel"}, names)
    chk("draft_buttons ไม่เอาปุ่มที่ไม่โชว์ตอน draft (dept_manager)", "action_approve_dept_manager" not in names, names)
    chk("draft_buttons ไม่เอาปุ่ม type=action (ไม่ใช่ปุ่มเรียกเมธอด)", "print_report" not in names, names)
    chk("draft_buttons ไม่เรียกอะไรใน Odoo เลย นอกจาก get_view", set(m for _, m in rpc.calls) == {"get_view"}, rpc.calls)
    sub = next(x for x in b["buttons"] if x["name"] == "action_submit_approval")
    chk("draft_buttons บอกป้ายปุ่มด้วย", sub["string"] == "ส่งขออนุมัติ", sub)
    chk("draft_buttons ไม่ติด forbidden ผิดตัว", sub["forbidden"] is False, sub)

    # ถอยไป fields_view_get ถ้า get_view ใช้ไม่ได้ (Odoo เวอร์ชันเก่า)
    rpc = FakeRPC(fail_get_view=True)
    b = await P.draft_buttons(rpc)
    chk("draft_buttons ถอยไป fields_view_get ได้เมื่อ get_view พัง", {x["name"] for x in b["buttons"]} == {"action_submit_approval", "action_cancel"})

    # ถ้าปุ่มที่เจอดันชื่อซ้ำกับ FORBIDDEN ต้องติดธงเตือนไว้ (ไม่ควรเกิด แต่กันไว้)
    rpc = FakeRPC(view_arch=SAMPLE_ARCH.replace("action_submit_approval", "action_sign_prepare"))
    b = await P.draft_buttons(rpc)
    hit = next(x for x in b["buttons"] if x["name"] == "action_sign_prepare")
    chk("draft_buttons ติดธง forbidden ถ้าเจอปุ่มที่ห้ามเรียกอยู่แล้ว", hit["forbidden"] is True, hit)

    # ③ dry-run ต้องไม่เขียนอะไร
    rpc = FakeRPC()
    res = await P.run_queue(rpc, CFG, dry_run=True)
    chk("dry-run ไม่เรียก create", not any(m == "create" for _, m in rpc.calls), rpc.calls)
    chk("dry-run ไม่แจ้งกลับ dp (ยังไม่มีอะไรเกิดขึ้นจริง)", reported == [], reported)
    b = res["batches"][0]
    chk("dry-run บอกจำนวนบรรทัดที่จะเปิด", b["lines"] == 2, b)
    chk("dry-run บอกตัวที่จับคู่ไม่ได้", [u["id"] for u in b["unmatched"]] == [3], b.get("unmatched"))
    chk("dry-run โชว์ค่าที่จะส่งให้ Odoo ดูได้", b["vals"]["company_id"] == 1 and b["vals"]["_lines_total"] == 2, b.get("vals"))

    # ④ ของจริง
    reported.clear()
    rpc = FakeRPC()
    # submit=False ตรงนี้โดยตั้งใจ — ก้อนนี้ตรวจ "การสร้างใบ" ล้วน ๆ ส่วนการส่งขออนุมัติมีเทสต์ของตัวเองท้ายไฟล์
    res = await P.run_queue(rpc, CFG, dry_run=False, submit=False)
    chk("สร้างใบเดียวต่อบริษัท", len(rpc.created) == 1, len(rpc.created))
    vals = rpc.created[0]
    chk("บรรทัดถูกส่งในฟิลด์ที่ค้นเจอ", LINE_FIELD in vals and len(vals[LINE_FIELD]) == 2, list(vals))
    line0 = vals[LINE_FIELD][0][2]
    chk("บรรทัดมี product_id จริง", line0["product_id"] == 101, line0)
    chk("จำนวนที่บังคับกรอกถูกเติม (amount_required)", line0.get("amount_required") == 1200, line0)
    chk("ค่าเริ่มต้นจาก Odoo ถูกใช้ (employee_id)", vals.get("employee_id") == 7, vals.get("employee_id"))
    chk("ยืนยันสถานะ draft จากการอ่านกลับ (ยังไม่ส่งขออนุมัติ)", res["batches"][0]["state"] == "draft", res["batches"][0])
    chk("แจ้งผลกลับ dp ครบทุกแถว", len(reported) == 3, reported)
    chk("แถวที่จับคู่ไม่ได้ถูกแจ้งเป็น failed", [r["status"] for r in reported if r["id"] == 3] == ["failed"], reported)
    chk("แถวที่สำเร็จมีเลขที่ PR ติดไป", all(r.get("odoo_pr") == "PR2609-0777" for r in reported if r["status"] == "done"), reported)
    chk("นับสำเร็จ/ไม่สำเร็จถูก", res["created"] == 2 and res["failed"] == 1, res)

    # ⑦ ห้ามมีการ approve
    called = {m for _, m in rpc.calls}
    chk("ไม่เคยเรียกเมธอด approve ใดๆ", not (called & set(P.FORBIDDEN)), called & set(P.FORBIDDEN))
    src = open("odoo/pr_create.py", encoding="utf-8").read()
    body = "\n".join(l for l in src.splitlines() if "FORBIDDEN" not in l)
    chk("ในโค้ดไม่มีการเรียกปุ่ม approve เลย", not any(f'"{m}"' in body or f"'{m}'" in body for m in P.FORBIDDEN))

    # ⑤ ฟิลด์บังคับที่เติมไม่ได้ → ต้องบอกชื่อ
    reported.clear()
    rpc = FakeRPC(defaults={})          # Odoo ไม่มีค่าเริ่มต้นให้เลย
    res = await P.run_queue(rpc, CFG, dry_run=False)
    b = res["batches"][0]
    chk("ฟิลด์บังคับว่าง → ไม่สร้างใบ", not rpc.created, rpc.created)
    chk("ฟิลด์บังคับว่าง → บอกชื่อฟิลด์ให้ชัด", (not b["ok"]) and "employee_id" in b["error"], b.get("error"))
    chk("ฟิลด์บังคับว่าง → แจ้ง dp ว่า failed", all(r["status"] == "failed" for r in reported) and len(reported) == 3, reported)

    # ⑥ บริษัทที่ไม่รู้จัก
    reported.clear()
    P.fetch_queue = lambda cfg: [{**QUEUE[0], "id": 9, "company": "ดาวอังคาร"}, dict(QUEUE[0])]   # type: ignore[assignment]
    rpc = FakeRPC()
    res = await P.run_queue(rpc, CFG, dry_run=False)
    kinds = {b["company"]: b["ok"] for b in res["batches"]}
    chk("บริษัทแปลกปลอมล้มอย่างเดียว ไม่ลากบริษัทอื่นล้มด้วย", kinds.get("ดาวอังคาร") is False and kinds.get("SLC") is True, kinds)

    # Odoo ปฏิเสธ create
    reported.clear()
    P.fetch_queue = lambda cfg: [dict(QUEUE[0])]      # type: ignore[assignment]
    rpc = FakeRPC(fail_create="ValidationError: ไม่มีสิทธิ์สร้างใบขอซื้อ")
    res = await P.run_queue(rpc, CFG, dry_run=False)
    chk("Odoo ปฏิเสธ → รายงาน failed พร้อมข้อความ", (not res["batches"][0]["ok"]) and "ไม่มีสิทธิ์" in res["batches"][0]["error"], res["batches"][0])

    # ⑧ assigned_to ไม่มี default จาก Odoo (เจอจากปัญหาจริง 19/09) แต่ชี้ไปยัง res.users
    #    → เติมด้วย uid ของคนที่กำลังกดปุ่มอยู่จริง ไม่ใช่เดาเอง
    reported.clear()
    P.fetch_queue = lambda cfg: [dict(QUEUE[0])]      # type: ignore[assignment]
    rpc = FakeRPC(extra_pr_fields={
        "assigned_to": {"type": "many2one", "relation": "res.users", "string": "Assigned To", "required": False},
    })
    res = await P.run_queue(rpc, CFG, dry_run=False, uid=2768)
    chk("assigned_to (res.users) ไม่มี default → เติมด้วย uid ของคนกดปุ่ม",
        bool(rpc.created) and rpc.created[0].get("assigned_to") == 2768, rpc.created)

    # assigned_to ชี้ไปโมเดลอื่นที่ไม่รู้จัก (ไม่ใช่ res.users) → ต้องหยุดแล้วบอกชื่อฟิลด์ ห้ามเดาค่า
    reported.clear()
    P.fetch_queue = lambda cfg: [dict(QUEUE[0])]      # type: ignore[assignment]
    rpc = FakeRPC(extra_pr_fields={
        "assigned_to": {"type": "many2one", "relation": "hr.employee", "string": "Assigned To", "required": False},
    })
    res = await P.run_queue(rpc, CFG, dry_run=False, uid=2768)
    b = res["batches"][0]
    chk("assigned_to ชี้โมเดลที่ไม่รู้จัก → ไม่สร้างใบ ไม่เดาค่า",
        (not rpc.created) and (not b["ok"]) and "assigned_to" in b["error"], b.get("error"))

    # ───────── ส่งขออนุมัติต่อหลังเปิดใบ (19/09/2026) — ใบร่างไม่โผล่ในหน้า "รอ approve" ─────────
    # ปุ่มที่ถูกต้องคือ action_send_request (ยืนยันจากฟอร์มจริง: ปุ่ม object ตัวเดียวที่โผล่ตอน draft)
    P.fetch_queue = lambda cfg: [dict(QUEUE[0])]      # type: ignore[assignment]
    rpc = FakeRPC()
    res = await P.run_queue(rpc, CFG, dry_run=False, uid=2768, submit=False)
    b = res["batches"][0]
    chk("submit=False → ไม่กดปุ่มอะไรเลย ใบค้างเป็นร่าง",
        (not rpc.buttons) and b["state"] == "draft" and not b["submitted"], (rpc.buttons, b.get("state")))

    P.fetch_queue = lambda cfg: [dict(QUEUE[0])]      # type: ignore[assignment]
    rpc = FakeRPC()
    res = await P.run_queue(rpc, CFG, dry_run=False, uid=2768, submit=True)
    b = res["batches"][0]
    chk("submit=True → กด action_send_request 1 ครั้ง แล้ว state ขยับเป็นรออนุมัติ",
        len(rpc.buttons) == 1 and rpc.buttons[0][0] == P.PR_MODEL and rpc.buttons[0][1] == "action_send_request"
        and b["submitted"] and b["state"] == "department_approve", (rpc.buttons, b))

    # dry-run ต้องไม่กดปุ่ม แม้สั่ง submit=True
    P.fetch_queue = lambda cfg: [dict(QUEUE[0])]      # type: ignore[assignment]
    rpc = FakeRPC()
    res = await P.run_queue(rpc, CFG, dry_run=True, uid=2768, submit=True)
    chk("dry-run + submit=True → ยังไม่กดปุ่ม ไม่สร้างใบ", (not rpc.buttons) and (not rpc.created), rpc.buttons)

    # Odoo ปฏิเสธตอนกดส่ง → ใบยังถูกสร้างแล้ว ต้องบอกตรง ๆ ว่าใบค้างเป็นร่าง
    P.fetch_queue = lambda cfg: [dict(QUEUE[0])]      # type: ignore[assignment]
    rpc = FakeRPC(); rpc.submit_raises = True
    res = await P.run_queue(rpc, CFG, dry_run=False, uid=2768, submit=True)
    b = res["batches"][0]
    chk("กดส่งขออนุมัติไม่ผ่าน → ok แต่ submitted=False และบอกว่าใบยังเป็นร่าง",
        b["ok"] and (not b["submitted"]) and "ส่งขออนุมัติไม่สำเร็จ" in b["submit_detail"], b.get("submit_detail"))

    # ปุ่มเปิด wizard → ห้ามรายงานว่าส่งแล้ว
    P.fetch_queue = lambda cfg: [dict(QUEUE[0])]      # type: ignore[assignment]
    rpc = FakeRPC(); rpc.submit_wizard = True
    res = await P.run_queue(rpc, CFG, dry_run=False, uid=2768, submit=True)
    b = res["batches"][0]
    chk("ปุ่มเปิด wizard → submitted=False และบอกให้ไปกดในหน้า Odoo",
        (not b["submitted"]) and "หน้าต่าง" in b["submit_detail"], b.get("submit_detail"))

    # กดแล้ว state ไม่ขยับ → ห้ามบอกว่าสำเร็จ
    P.fetch_queue = lambda cfg: [dict(QUEUE[0])]      # type: ignore[assignment]
    rpc = FakeRPC(); rpc.submit_noop = True
    res = await P.run_queue(rpc, CFG, dry_run=False, uid=2768, submit=True)
    b = res["batches"][0]
    chk("กดแล้ว state ไม่ขยับ → submitted=False",
        (not b["submitted"]) and "เท่าเดิม" in b["submit_detail"], b.get("submit_detail"))

    print("\n".join("  ✓ " + s for s in ok))
    if bad:
        print("\n".join("  ✗ " + s for s in bad))
    print(f"\nสรุป: ผ่าน {len(ok)} · ไม่ผ่าน {len(bad)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
