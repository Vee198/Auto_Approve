"""
tests/test_master_branches.py — การเบิกรายสาขา (21 ก.ย. 2569)
เจ้าของ: "ดึง Demand ของ Inventory ใน Odoo ได้ไหม อยากดูจากการเบิกของแต่ละสาขา"
สิ่งที่ต้องไม่พัง:
  1. ยอด "การใช้" รวมต่อสินค้า (usage) ต้องเท่าเดิมเป๊ะ = Σ ทุกสาขา — ไม่งั้น ROP/AVG ทั้งเว็บเพี้ยน
  2. branches มีเฉพาะสาขาที่มียอด · ลำดับเดือนเดียวกับ usage · ชื่อสาขาเป็น complete_name ของ location
  3. read_group ต้อง group ด้วย ["product_id", "location_id"] (ไม่ดึง move รายแถว — หลายแสนแถว)
รัน: python tests\\test_master_branches.py
"""
import asyncio, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import odoo.master_sync as m

MONTHS = ["2026-06", "2026-07", "2026-08"]
LOCS = [{"id": 8, "complete_name": "EKW-CNI"}, {"id": 21, "complete_name": "CLP-CNI"}, {"id": 22, "complete_name": "1BK-HCN"}]
# (pid, loc, ym) → qty
MOVES = {(10, 21, "2026-06"): 5, (10, 22, "2026-06"): 2, (10, 21, "2026-07"): 7, (10, 8, "2026-08"): 1,
         (11, 22, "2026-08"): 3.5}


class FakeRPC:
    company_ids = [1]
    groupbys = []

    async def search_read(self, model, domain, fields, limit=1000, order=None):
        if model == "stock.location":
            return LOCS
        if model == "product.supplierinfo":
            return []
        raise NotImplementedError(model)

    async def read_group(self, model, domain, fields, groupby):
        if model == "stock.quant":
            return [{"product_id": [10, "A"], "quantity": 100}]
        if model == "purchase.order.line":
            return []
        assert model == "stock.move.line"
        FakeRPC.groupbys.append(list(groupby))
        a = next(d[2] for d in domain if d[0] == "date" and d[1] == ">=")
        ym = m.closed_months  # noqa — ใช้แค่ให้ linter เงียบ
        # หาเดือนจากช่วง UTC ที่ส่งมา
        month = next(y for y in MONTHS if m._utc_range(y)[0] == a)
        out = {}
        for (pid, loc, y), q in MOVES.items():
            if y == month:
                out[(pid, loc)] = out.get((pid, loc), 0) + q
        return [{"product_id": [pid, f"P{pid}"], "location_id": [loc, next(l["complete_name"] for l in LOCS if l["id"] == loc)],
                 "qty_done": q} for (pid, loc), q in out.items()]

    async def read(self, model, ids, fields):
        assert model == "product.product"
        return [{"id": i, "ref_old_id": f"IN{i}", "default_code": f"D{i}", "name": f"P{i}", "uom_name": "Unit", "standard_price": 1}
                for i in ids]


def main():
    rows = asyncio.run(m._fetch_company_master(FakeRPC(), 1, MONTHS))
    by = {r["code"]: r for r in rows}
    a, b = by["IN10"], by["IN11"]
    assert a["usage"] == [7, 7, 1], a["usage"]                       # Σ ทุกสาขา = ยอดเดิม
    assert a["branches"] == {"1BK-HCN": [2, 0, 0], "CLP-CNI": [5, 7, 0], "EKW-CNI": [0, 0, 1]}, a["branches"]
    assert all(sum(v[i] for v in a["branches"].values()) == a["usage"][i] for i in range(3)), "รายสาขารวมไม่เท่ายอดรวม"
    assert b["usage"] == [0, 0, 3.5] and b["branches"] == {"1BK-HCN": [0, 0, 3.5]}, (b["usage"], b["branches"])
    assert all(g == ["product_id", "location_id"] for g in FakeRPC.groupbys) and len(FakeRPC.groupbys) == 3, FakeRPC.groupbys
    print("test_master_branches: 5/5 ผ่าน")


if __name__ == "__main__":
    main()
