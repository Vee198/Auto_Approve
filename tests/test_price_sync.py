"""
tests/test_price_sync.py — ราคาซื้อรายบรรทัด PO → dp (22 ก.ย. 2569)
เจ้าของ: "ตอนกดดู SKU ใน Vendor ขอโชว์ราคาว่าขายเท่าไร ดูแนวโน้ม และเลือกดู Average/Max/Median/Min"
ตรวจ: domain ถูก (purchase/done · write_date เมื่อมี since) · unit = subtotal ÷ qty หน่วยสินค้า · แยกบริษัทตาม DP_COMPANY · ข้ามที่ไม่มีรหัส
· push ส่งเฉพาะที่มี · จำ since · ไม่มีของใหม่ = ไม่ยิงและเลื่อน since
รัน: python tests\\test_price_sync.py
"""
import asyncio, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import odoo.price_sync as ps


class FakeRPC:
    def __init__(self): self.domains = []
    async def search_read(self, model, domain, fields, limit=1000, order=None):
        assert model == "purchase.order.line"; self.domains.append(domain)
        assert ["state", "in", ["purchase", "done"]] in domain and order == "id asc"
        rows = [
            {"id": 1, "order_id": [10, "PO2601-0001"], "product_id": [100, "Needle"], "product_uom_qty": 200, "product_uom": [5, "Box"], "price_unit": 900.0, "price_subtotal": 900.0, "company_id": [1, "AA"]},
            {"id": 2, "order_id": [11, "PO2603-0002"], "product_id": [100, "Needle"], "product_uom_qty": 100, "product_uom": [1, "pc"], "price_unit": 5.0, "price_subtotal": 500.0, "company_id": [1, "AA"]},
            {"id": 3, "order_id": [12, "PO2603-0003"], "product_id": [200, "Lumie thing"], "product_uom_qty": 10, "product_uom": [1, "pc"], "price_unit": 70.0, "price_subtotal": 700.0, "company_id": [9, "Lumie"]},
            {"id": 4, "order_id": [12, "PO2603-0003"], "product_id": [300, "No code"], "product_uom_qty": 10, "product_uom": [1, "pc"], "price_unit": 1.0, "price_subtotal": 10.0, "company_id": [9, "Lumie"]},
            {"id": 5, "order_id": [13, "PO2603-0004"], "product_id": [100, "Needle"], "product_uom_qty": 1, "product_uom": [1, "pc"], "price_unit": 5.0, "price_subtotal": 5.0, "company_id": [7, "Unmapped"]},
        ]
        since = next((d[2] for d in domain if d[0] == "write_date"), None)
        return [r for r in rows if not since or r["id"] >= 3]      # จำลอง: บรรทัด 3–5 คือที่แก้หลัง since
    async def read(self, model, ids, fields):
        if model == "purchase.order":
            return [{"id": i, "name": {10: "PO2601-0001", 11: "PO2603-0002", 12: "PO2603-0003", 13: "PO2603-0004"}[i],
                     "date_order": {10: "2026-01-05 03:00:00", 11: "2026-03-05 03:00:00", 12: "2026-03-09 03:00:00", 13: "2026-03-10 03:00:00"}[i],
                     "partner_id": [77, "Vendor A"]} for i in ids]
        if model == "product.product":
            return [{"id": i, "ref_old_id": {100: "IN100", 200: "", 300: ""}[i], "default_code": {100: "D100", 200: "L200", 300: ""}[i]} for i in ids]
        raise NotImplementedError(model)


class FakeClient:
    url = "http://dp"; mode = "pin"
    def __init__(self): self.posts = []
    def post(self, path, body):
        self.posts.append((path, body)); return {"ok": True, "rows": len(body["rows"]), "changed": len(body["rows"])}


def main():
    rpc = FakeRPC()
    data = asyncio.run(ps.fetch_po_prices(rpc, None, 12))
    assert set(data) == {"SLC", "Lumie"}, data.keys()                       # บริษัท 7 ไม่ได้ map → ข้าม · ไม่เดา
    slc = {r["line_id"]: r for r in data["SLC"]}
    assert slc[1]["unit"] == 4.5 and slc[1]["price_po"] == 900.0 and slc[1]["uom_po"] == "Box", slc[1]    # 900 ÷ 200 ชิ้น = 4.5/ชิ้น ไม่ใช่ 900
    assert slc[2]["unit"] == 5.0 and slc[2]["po"] == "PO2603-0002" and slc[2]["d"] == "2026-03-05" and slc[2]["partner"] == "Vendor A"
    assert slc[1]["code"] == "IN100" and slc[1]["inv_id"] == "D100"
    lm = data["Lumie"]; assert len(lm) == 1 and lm[0]["code"] == "" and lm[0]["inv_id"] == "L200", lm   # ไม่มี ref_old_id ใช้ default_code · บรรทัด 4 ไม่มีรหัสเลย → ข้าม
    assert not any(d[0] == "write_date" for d in rpc.domains[0]), "รอบแรกต้องไม่กรอง write_date"
    data2 = asyncio.run(ps.fetch_po_prices(rpc, [1, 9], 12, since="2026-09-22 00:00:00"))
    assert ["write_date", ">=", "2026-09-22 00:00:00"] in rpc.domains[1] and ["company_id", "in", [1, 9]] in rpc.domains[1]
    assert set(data2) == {"Lumie"} and len(data2["Lumie"]) == 1, data2      # ส่วนเพิ่ม: เฉพาะที่แก้หลัง since
    # push
    with tempfile.TemporaryDirectory() as td:
        log = Path(td); cl = FakeClient()
        import odoo.dp_sync as ds; ds._client = lambda cfg: cl      # push_po_prices import _client จาก dp_sync ตอนเรียก
        res = ps.push_po_prices(data, {}, "t", log_dir=log, since_mark="2026-09-22 01:00:00")
        assert res["companies"] == {"SLC": 2, "Lumie": 1} and res["changed"] == 3 and res["since"] == "2026-09-22 01:00:00", res
        assert len(cl.posts) == 2 and all(p[0] == "/api/import/po-prices" and p[1]["final"] for p in cl.posts)
        assert ps.price_since(log) == "2026-09-22 01:00:00"
        res2 = ps.push_po_prices({}, {}, "t", log_dir=log, since_mark="2026-09-22 02:00:00")
        assert res2["skipped"] == "none" and len(cl.posts) == 2 and ps.price_since(log) == "2026-09-22 02:00:00", res2   # ไม่มีของใหม่ = ไม่ยิง แต่เลื่อนเวลา
    print("test_price_sync: 12/12 ผ่าน")


if __name__ == "__main__":
    main()
