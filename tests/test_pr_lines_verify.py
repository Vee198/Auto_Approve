"""
tests/test_pr_lines_verify.py — ยืนยันว่าบรรทัดเข้าใบจริงก่อนส่งขออนุมัติ (22/09/2026)
บทเรียน PR2609-0248: บอทสร้างใบ "1 บรรทัด" (นับเอง) แต่ Odoo ปฏิเสธ action_send_request ว่า "Atleast one product line have to be define!"
= เขียน one2many แล้ว Odoo ทิ้งเงียบๆ · ตอนนี้ create_pr อ่านใบกลับมานับบรรทัดจริง → 0 → สร้างบรรทัดตรงที่ product.request.line → นับใหม่ → ค่อยส่ง
รัน: python tests\\test_pr_lines_verify.py   (FakeRPC ล้วน ไม่แตะ Odoo)
"""
import asyncio, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import odoo.pr_create as P
from tests.test_pr_create import FakeRPC, PR_FIELDS, LINE_FIELD, QUEUE


class BuggyRPC(FakeRPC):
    """หัวใบมี one2many 2 ตัว: `line_ids` (readonly/related) มาก่อนตามลำดับ dict · ตัวจริงคือ LINE_FIELD
    และ create ของหัวใบ 'ทิ้ง' บรรทัดที่ส่งผ่าน one2many (จำลอง Odoo custom) — บรรทัดเข้าได้เฉพาะ create ที่ตารางบรรทัดตรงๆ"""
    def __init__(self, drop_o2m=True, **kw):
        super().__init__(**kw)
        self.drop_o2m = drop_o2m
        self.lines: dict[int, list[dict]] = {}
        self.extra_pr_fields = {}

    async def call(self, model, method, args=None, kwargs=None):
        if method == "fields_get" and model == P.PR_MODEL:
            self.calls.append((model, method))
            f = {"line_ids": {"type": "one2many", "relation": P.LINE_MODEL, "string": "รายการ (related)", "readonly": True, "relation_field": "product_request_id"}}
            f.update(PR_FIELDS)
            f[LINE_FIELD] = {**PR_FIELDS[LINE_FIELD], "relation_field": "product_request_id"}
            return f
        if method == "create" and model == P.PR_MODEL:
            self.calls.append((model, method))
            vals = dict(args[0]); pr_id = 55500 + len(self.created) + 1
            self.created.append(vals)
            self.lines[pr_id] = [] if self.drop_o2m else [c[2] for c in vals.get(LINE_FIELD, [])]
            return pr_id
        if method == "create" and model == P.LINE_MODEL:
            self.calls.append((model, method))
            lv = dict(args[0]); pr_id = lv.get("product_request_id")
            assert pr_id in self.lines, f"relation_field ผิด: {lv}"
            self.lines[pr_id].append(lv); return 900 + len(self.lines[pr_id])
        return await super().call(model, method, args, kwargs)

    async def read(self, model, ids, fields):
        self.calls.append((model, "read"))
        pr_id = ids[0]; n = len(self.lines.get(pr_id, []))
        rec = {"id": pr_id, "name": "PR2609-0248", "state": self.state, "company_id": [1, "AA"]}
        for f in fields:
            if f in (LINE_FIELD, "line_ids"):
                rec[f] = list(range(n))
        return [rec]


def main():
    rows = [r for r in QUEUE if r["id"] in (1, 2)]
    # 1) describe เลือกฟิลด์ที่เขียนได้ ไม่ใช่ตัว readonly ที่มาก่อน
    rpc = BuggyRPC()
    d = asyncio.run(P.describe(rpc))
    assert d["line_field"] == LINE_FIELD and [c["name"] for c in d["line_candidates"]] == ["line_ids", LINE_FIELD], d["line_candidates"]
    # 2) Odoo ทิ้งบรรทัดที่ส่งผ่าน one2many → สร้างตรงให้ → นับได้ 2 → ส่งขออนุมัติได้
    res = asyncio.run(P.create_pr(rpc, 1, rows, {}, dry_run=False, submit=True))
    assert res["ok"] and res["lines_odoo"] == 2 and res["submitted"], res
    assert ("product.request.line", "create") in rpc.calls and rpc.calls.count(("product.request.line", "create")) == 2, rpc.calls
    assert "สร้างบรรทัดตรง 2 แถว" in res["line_diag"] and "ใส่บรรทัดตรง" in res["note"], res
    assert all(lv.get("product_request_id") == res["pr_id"] for lv in rpc.lines[res["pr_id"]]), rpc.lines
    # 3) ทางปกติ (Odoo รับบรรทัดผ่าน one2many) → ไม่สร้างตรง ไม่มีหมายเหตุ
    rpc2 = BuggyRPC(drop_o2m=False)
    res2 = asyncio.run(P.create_pr(rpc2, 1, rows, {}, dry_run=False, submit=True))
    assert res2["ok"] and res2["lines_odoo"] == 2 and res2["submitted"] and ("product.request.line", "create") not in rpc2.calls, res2
    assert "ใส่บรรทัดตรง" not in res2["note"], res2
    # 4) สร้างตรงก็ไม่เข้า (relation ผิด/ถูกปฏิเสธ) → ok=False ไม่ส่งขออนุมัติ บอกให้ลบใบร่าง
    class Dead(BuggyRPC):
        async def call(self, model, method, args=None, kwargs=None):
            if method == "create" and model == P.LINE_MODEL:
                raise P.OdooError("product.request.line.create: ValidationError (simulated)")
            return await super().call(model, method, args, kwargs)
    rpc3 = Dead()
    res3 = asyncio.run(P.create_pr(rpc3, 1, rows, {}, dry_run=False, submit=True))
    assert res3["ok"] is False and not res3["submitted"] and not rpc3.buttons and "ลบใบร่าง" in res3["error"] and "PR2609-0248" in res3["error"], res3
    # 5) run_queue รายงาน failed กลับ dp พร้อมเลขใบ (ไม่ทิ้งแถวให้ค้าง queued)
    reported = []
    P.fetch_queue = lambda cfg: rows
    P.report_results = lambda cfg, results: (reported.extend(results) or {"updated": len(results)})
    rq = asyncio.run(P.run_queue(Dead(), {}, ids=[1, 2], dry_run=False, uid=1, submit=True))
    assert rq["failed"] == 2 and rq["created"] == 0 and len(reported) == 2 and all(r["status"] == "failed" and r["odoo_pr"] == "PR2609-0248" for r in reported), (rq, reported)
    print("test_pr_lines_verify: 5/5 ผ่าน")


if __name__ == "__main__":
    main()
