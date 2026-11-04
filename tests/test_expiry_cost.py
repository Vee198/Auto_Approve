"""
⏳ วันหมดอายุ → Export Excel: ต้นทุน/หน่วย + มูลค่าคงเหลือ (3 พ.ย. 2569)
ต้นทุน: standard_price (ต่อบริษัท) → avg_cost → PO ล่าสุด · ไม่มี = ว่าง · rpc.company_ids ต้องถูกคืนค่าเดิม
รัน: python tests\\test_expiry_cost.py
"""
import asyncio
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from odoo.expiry import attach_costs, build_expiry_export  # noqa: E402


class RPC:
    def __init__(self):
        self.company_ids = [1, 9]
        self.seen = []

    async def read(self, model, ids, fields):
        self.seen.append(list(self.company_ids))
        if model == "product.product":
            cid = self.company_ids[0]
            data = {(1, 10): (100.0, 0), (1, 11): (0, 55.5), (1, 12): (0, 0), (1, 13): (0, 0), (9, 10): (0, 0)}
            return [dict(id=i, standard_price=data.get((cid, i), (0, 0))[0], avg_cost=data.get((cid, i), (0, 0))[1]) for i in ids]
        if model == "purchase.order":
            return [dict(id=i, date_order="2026-10-01 00:00:00", name=f"PO{i}") for i in ids]
        raise AssertionError(model)

    async def search_read(self, model, domain, fields, limit=None, order=None):
        assert model == "purchase.order.line"
        cid = [d for d in domain if d[0] == "company_id"][0][2]
        if cid == 1:   # สินค้า 12 มี PO ล่าสุด 20 บาท/หน่วย · 13 ไม่มีอะไรเลย
            return [dict(product_id=[12, "x"], price_subtotal=200.0, product_uom_qty=10, order_id=[7, "PO7"])]
        return []


ROWS = [
    dict(company_id=1, product_id=10, qty=3, status="expired", exp="2026-10-31", uom="pc"),
    dict(company_id=1, product_id=11, qty=2, status="soon", exp="2026-11-20", uom="pc"),
    dict(company_id=1, product_id=12, qty=5, status="ok", exp="2027-11-20", uom="Unit"),
    dict(company_id=1, product_id=13, qty=1, status="ok", exp="2027-12-20", uom="pc"),
    dict(company_id=9, product_id=10, qty=4, status="ok", exp="2027-12-20", uom="pc"),   # สินค้าเดียวกันคนละบริษัท ต้นทุนแยก
]


def run():
    ok = 0
    rpc = RPC()
    rows = [dict(r) for r in ROWS]
    summ = asyncio.run(attach_costs(rpc, rows))
    assert rpc.company_ids == [1, 9], "ต้องคืน company_ids เดิม"; ok += 1
    assert all(len(c) == 1 for c in rpc.seen), "อ่านต้นทุนทีละบริษัท"; ok += 1
    got = [(r["cost_unit"], r["cost_src"], r["value"]) for r in rows]
    assert got == [(100.0, "std", 300.0), (55.5, "avg", 111.0), (20.0, "po", 100.0), (None, "", None), (None, "", None)], got; ok += 1
    assert summ == {"with_cost": 3, "no_cost": 2, "value": 511.0}, summ; ok += 1
    with tempfile.TemporaryDirectory() as d:
        res = build_expiry_export(rows, Path(d), "test")
        assert res["value"] == 511.0 and res["value_expired"] == 300.0 and res["value_soon"] == 111.0 and res["no_cost"] == 2, res; ok += 1
        from openpyxl import load_workbook
        wb = load_workbook(res["path"])
        heads = [c.value for c in wb["รายการ"][2]]
        i = heads.index("ต้นทุน/หน่วย (บาท)")
        assert heads[i - 1] == "หน่วย" and heads[i + 1] == "มูลค่าคงเหลือ (บาท)" and heads[i + 2] == "ที่มาต้นทุน"; ok += 1
        assert "มูลค่ารวม (บาท)" in [c.value for c in wb["สรุปต่อหน่วยนับ"][1]]; ok += 1
    print(f"test_expiry_cost: ผ่าน {ok}/7")


if __name__ == "__main__":
    run()
