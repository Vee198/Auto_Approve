"""
tests/test_master_cost.py — ต้นทุนต่อหน่วยจาก Odoo (21 ก.ย. 2569)
เจ้าของ: "รายการ SKU ใส่ต้นทุนต่อหน่วยลงไปด้วยได้ไหม ใน Odoo น่าจะมี explore หาและใส่ให้หน่อย"
ลำดับ std → avg → PO ล่าสุด (ต่อหน่วยสินค้า ไม่รวม VAT) → ราคาผู้ขาย (เฉพาะหน่วยตรงกัน) · cost_src บอกที่มาเสมอ
รัน: python tests\\test_master_cost.py
"""
import asyncio, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import odoo.master_sync as m

MONTHS = ["2026-08"]


class FakeRPC:
    company_ids = [1]

    async def search_read(self, model, domain, fields, limit=1000, order=None):
        if model == "stock.location":
            return [{"id": 8, "complete_name": "EKW-CNI"}]
        if model == "product.supplierinfo":
            return [{"product_id": [13, "P13"], "partner_id": [9, "Vendor X"], "delay": 10, "sequence": 1, "price": 7.5, "product_uom": [1, "pc"]},
                    {"product_id": [14, "P14"], "partner_id": [9, "Vendor X"], "delay": 10, "sequence": 1, "price": 900, "product_uom": [5, "Box"]}]
        if model == "purchase.order.line":
            assert order == "id desc" and ["state", "in", ["purchase", "done"]] in domain
            # pid 12: ซื้อ 2 ครั้ง — บรรทัด id สูงกว่า (ล่าสุด) ต้องชนะ · ซื้อเป็นกล่อง 10 ชิ้น 1,000 บาท → 100/ชิ้น
            return [{"id": 502, "product_id": [12, "P12"], "price_subtotal": 1000.0, "product_uom_qty": 10, "order_id": [70, "PO2609-0002"]},
                    {"id": 401, "product_id": [12, "P12"], "price_subtotal": 5000.0, "product_uom_qty": 10, "order_id": [60, "PO2608-0001"]},
                    {"id": 300, "product_id": [11, "P11"], "price_subtotal": 999.0, "product_uom_qty": 1, "order_id": [50, "PO2607-0009"]}]
        raise NotImplementedError(model)

    async def read_group(self, model, domain, fields, groupby):
        if model == "stock.quant":
            return [{"product_id": [i, f"P{i}"], "quantity": 1} for i in (10, 11, 12, 13, 14)]
        if model == "purchase.order.line":
            return []
        return []

    async def read(self, model, ids, fields):
        if model == "product.product":
            data = {10: (55.0, 0), 11: (0, 42.5), 12: (0, 0), 13: (0, 0), 14: (0, 0)}
            return [{"id": i, "ref_old_id": f"IN{i}", "default_code": f"D{i}", "name": f"P{i}", "uom_name": "pc",
                     "standard_price": data[i][0], "avg_cost": data[i][1]} for i in ids]
        if model == "purchase.order":
            return [{"id": i, "date_order": {70: "2026-09-15 03:00:00", 60: "2026-08-01 03:00:00", 50: "2026-07-01 03:00:00"}[i],
                     "name": {70: "PO2609-0002", 60: "PO2608-0001", 50: "PO2607-0009"}[i]} for i in ids]
        raise NotImplementedError(model)


def main():
    rows = {r["code"]: r for r in asyncio.run(m._fetch_company_master(FakeRPC(), 1, MONTHS))}
    a = rows["IN10"]; assert (a["cost"], a["cost_src"]) == (55.0, "std"), a          # standard_price ชนะทุกอย่าง
    b = rows["IN11"]; assert (b["cost"], b["cost_src"]) == (42.5, "avg"), b          # ไม่มี std → avg_cost (แม้มี PO 999)
    assert b["cost_po"] == 999.0 and b["cost_po_date"] == "2026-07-01" and b["cost_po_ref"] == "PO2607-0009", b   # PO เก็บแยกเสมอ
    c = rows["IN12"]; assert (c["cost"], c["cost_src"]) == (100.0, "po"), c          # PO ล่าสุด (id 502) ÷ จำนวนหน่วยสินค้า = 100 ไม่ใช่ 500
    assert c["cost_po_date"] == "2026-09-15", c
    d = rows["IN13"]; assert (d["cost"], d["cost_src"]) == (7.5, "vendor"), d        # ราคาผู้ขาย หน่วย pc ตรงกัน
    e = rows["IN14"]; assert (e["cost"], e["cost_src"]) == (0, ""), e                # ราคาผู้ขายเป็นต่อ Box ≠ pc → ไม่ใช้ (กันราคากล่องกลายเป็นต่อชิ้น)
    print("test_master_cost: 6/6 ผ่าน")


if __name__ == "__main__":
    main()
