"""
KPI PR → PO (16/11/2026 รอบ 19) — ไม่ต่อ Odoo จริง ใช้ rpc ปลอม
รัน: python tests\\test_pr_po.py  [dashboard.html]
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from odoo import po_dashboard as pd  # noqa: E402
from odoo import pr_po  # noqa: E402
from odoo.combined_mail import build, kp_html  # noqa: E402
from odoo.mailer import Mailer  # noqa: E402
from odoo.expiry_report import build_mail  # noqa: E402

PRF = {"name": {}, "state": {"selection": [["approved", "Approved"]]}, "company_id": {}, "create_date": {"type": "datetime"},
       "employee_id": {}, "head_approve_date": {"type": "datetime", "string": "Head approved on"}, "dept_approve_date": {"type": "datetime", "string": "Dept approve date"}}
POF = {"purchase_request_ids": {"type": "many2many", "relation": "purchase.request"}, "other": {"type": "char"}}


def prs():
    c = lambda i, st, cr, ha=None, da=None: {"id": i, "name": f"PR{i}", "state": st, "company_id": [1, "Aesthetic Answer"], "create_date": cr,
                                             "employee_id": [9, "Som"], "head_approve_date": ha, "dept_approve_date": da}
    return [c(1, "approved", "2026-10-01 03:00:00", "2026-10-03 03:00:00", "2026-10-02 03:00:00"),   # PO หลัง approved 3 วัน (สร้าง→PO 5)
            c(2, "done", "2026-10-01 03:00:00", "2026-10-02 03:00:00", "2026-10-01 09:00:00"),       # 12 วัน
            c(3, "approved", "2026-10-10 03:00:00", "2026-10-12 03:00:00"),                           # ค้าง (ไม่มี PO)
            c(4, "head_of_approve", "2026-11-01 03:00:00"),                                           # รออนุมัติ — ไม่นับ
            c(5, "cancel", "2026-10-01 03:00:00"),
            c(6, "done", "2026-10-01 03:00:00", "2026-10-05 03:00:00"),                               # done แต่ไม่มี PO ผูก = unlinked
            ]


def pos():
    return [{"id": 11, "name": "PO11", "user_id": [5, "Buyer A"], "partner_id": [1, "MERZ"], "create_date": "2026-10-06 03:00:00", "purchase_request_ids": [1]},
            {"id": 12, "name": "PO12", "user_id": [6, "Buyer B"], "partner_id": [2, "G"], "create_date": "2026-10-14 03:00:00", "purchase_request_ids": [2]},
            {"id": 13, "name": "PO13", "user_id": [6, "Buyer B"], "partner_id": [2, "G"], "create_date": "2026-10-20 03:00:00", "purchase_request_ids": [2]}]   # PO ใบหลัง ไม่ใช่ใบแรก


class FakeRPC:
    async def call(self, model, method, args=None, kwargs=None):
        assert method == "fields_get"
        return {"purchase.order": POF, "purchase.request": PRF}.get(model, {})

    async def search_read(self, model, dom, fields, limit=0, order=None):
        if model == "purchase.request":
            return prs()
        if model == "purchase.order":
            return pos()
        return []


def run():
    ok = 0
    assert pr_po.pick_link_field(POF) == "purchase_request_ids" and pr_po.pick_link_field({"x": {"type": "many2one", "relation": "purchase.request"}}) == "x"; ok += 1
    assert pr_po.pick_link_field({"a": {"type": "char"}}) is None and pr_po.pick_link_field(POF, "nope") == "purchase_request_ids" and pr_po.pick_link_field(POF, "other") == "other"; ok += 1
    assert pr_po.pick_approved_fields(PRF) == ["dept_approve_date", "head_approve_date"]; ok += 1
    assert pr_po._ids([3, "x"]) == [3] and pr_po._ids([1, 2]) == [1, 2] and pr_po._ids(False) == [] and pr_po._ids(7) == [7]; ok += 1
    kp = asyncio.run(pr_po.fetch_pr_po(FakeRPC(), 2026, None, {"sla_days": 7}))
    assert not kp.get("error"), kp; ok += 1
    r1 = next(r for r in kp["rows"] if r["pr"] == "PR1")
    assert r1["d_appr"] == 3.0 and r1["d_create"] == 5.0 and r1["d"] == 3.0 and r1["buyer"] == "Buyer A" and not r1["over"] and r1["basis"] == "approved", r1; ok += 1
    r2 = next(r for r in kp["rows"] if r["pr"] == "PR2")
    assert r2["po"] == "PO12" and r2["d_appr"] == 12.0 and r2["over"] and r2["buyer"] == "Buyer B", r2; ok += 1   # ใช้ PO ใบแรก · วัน approved = ค่ามากสุดของทุกขั้น
    st = kp["stats"]
    assert st["n"] == 2 and st["over"] == 1 and st["over_pct"] == 50.0 and st["pending_n"] == 1, st; ok += 1
    assert kp["waiting_approval"] == 1 and kp["unlinked"] == 1 and all(r["pr"] != "PR5" for r in kp["rows"]); ok += 1
    assert kp["pending"][0]["pr"] == "PR3" and kp["pending"][0]["basis"] == "approved"; ok += 1
    assert [b["buyer"] for b in kp["buyers"]] == ["Buyer B", "Buyer A"]; ok += 1                                  # เรียงเฉลี่ยมาก→น้อย
    # ไม่มีวัน approved → ใช้วันสร้าง ติดป้าย basis=created
    kp2 = pr_po.analyze([dict(p, head_approve_date=None, dept_approve_date=None) for p in prs()], pos(), "purchase_request_ids", ["head_approve_date", "dept_approve_date"], {}, "none", 2026, 7)
    assert all(r["basis"] == "created" and r["d_appr"] is None for r in kp2["rows"]) and kp2["pending"][0]["basis"] == "created"; ok += 1
    # tracking fallback
    kp3 = pr_po.analyze(prs(), pos(), "purchase_request_ids", [], {1: pr_po._dt("2026-10-04 03:00:00")}, "tracking", 2026, 7)
    assert next(r for r in kp3["rows"] if r["pr"] == "PR1")["d_appr"] == 2.0; ok += 1
    # ไม่มีฟิลด์เชื่อม → error ชัดเจน
    class NoLink(FakeRPC):
        async def call(self, model, method, args=None, kwargs=None):
            return {"purchase.order": {"x": {"type": "char"}}, "purchase.request": PRF}.get(model, {})
    assert "ไม่เจอ" in asyncio.run(pr_po.fetch_pr_po(NoLink(), 2026))["error"]; ok += 1
    # ส่วน payload / เมล
    pl = pr_po.kp_payload(kp)
    assert pl["buckets"][0]["n"] == 1 and pl["buckets"][2]["n"] == 1 and pl["buckets"][4]["n"] == 0 and sum(b["n"] for b in pl["buckets"]) == 2 and pr_po.kp_payload({"error": "x", "sla": 7}) == {"error": "x", "sla": 7} and pr_po.kp_payload(None) is None; ok += 1
    h = kp_html(kp)
    assert "Buyer B" in h and "Approved PRs with no PO yet: 1" in h and "within the 7-day target" in h and "50.0%" in h; ok += 1
    assert "Could not compute" in kp_html({"error": "boom", "sla": 7}) and kp_html(None) == ""; ok += 1
    po = [dict(po="PO1", company="Aesthetic Answer", partner="MERZ", product="Botox", code="IN1", inv_id="FGP-1", qty=2, value=120000, days=-100, late=True, order_date="2026-01-01", eta="2026-02-01")]
    from odoo.category import tag
    po = [tag(po[0], "FGP-1", None)]
    s = build(Mailer.build_po_dates_summary(po, 2026), build_mail([], 90, 180, "t"), 2026, None, kp)
    assert "Part 4 — PR → PO lead time" in s["html"] and "PR→PO avg" in s["subject"] and s["stats"]["kp"]["n"] == 2 and s["stats"]["kp"]["over"] == 1; ok += 1
    assert "Part 4" not in build(Mailer.build_po_dates_summary(po, 2026), build_mail([], 90, 180, "t"), 2026)["html"]; ok += 1
    if pd.find_node():
        out, why = pd.build_combined_dashboard(po, [], "PO ปี 2026", "t", 90, kp=kp)
        assert out and not why, why
        d = out.decode("utf-8")
        assert 'data-t="kp"' in d and 'id="s-kp"' in d and d.count("</script>") == 1 and "https://" not in d; ok += 1
        if len(sys.argv) > 1:
            Path(sys.argv[1]).write_bytes(out)
    print(f"test_pr_po: ผ่าน {ok}")


if __name__ == "__main__":
    run()
