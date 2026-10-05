"""
tests/test_master_rho.py — location ที่ไม่นับใน Stock on hand (6 ต.ค. 2569)
เจ้าของ: "EKW-CNI/RHO เป็นของไม่มีคุณภาพ รอส่งคืน Sub ไม่ต้องเอามาคำนวณรวมใน Stock on hand"
  1. EKW-CNI/RHO (+ location ลูก) → soh_rho · ไม่อยู่ใน soh_ekw · ของจองใน RHO ไม่นับใน reserved
  2. EKW-CNI/PRO ยังเป็นคลัง (soh_ekw) ตามเดิม · exclude_locations=[] = ปิดการตัด (นับรวมแบบเดิม)
รัน: python tests\\test_master_rho.py
"""
import asyncio, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import odoo.master_sync as m

LOCS = [{"id": 8, "complete_name": "EKW-CNI"}, {"id": 9, "complete_name": "EKW-CNI/RHO"},
        {"id": 10, "complete_name": "EKW-CNI/RHO/Shelf A"}, {"id": 11, "complete_name": "EKW-CNI/PRO"},
        {"id": 21, "complete_name": "CLP-CNI"}]
QTY = {8: (100, 5), 9: (40, 3), 10: (2, 0), 11: (7, 0), 21: (9, 1)}     # loc → (quantity, reserved)


class FakeRPC:
    company_ids = [1]

    async def search_read(self, model, domain, fields, limit=1000, order=None):
        if model == "stock.location":
            return LOCS
        return []

    async def read_group(self, model, domain, fields, groupby):
        if model == "stock.quant":
            ids = next(d[2] for d in domain if d[0] == "location_id")
            if groupby == ["product_id"]:
                q = sum(QTY[i][0] for i in ids); r = sum(QTY[i][1] for i in ids)
                return [{"product_id": [10, "A"], "quantity": q, "reserved_quantity": r}]
            return [{"product_id": [10, "A"], "location_id": [i, ""], "quantity": QTY[i][0], "reserved_quantity": QTY[i][1]} for i in ids]
        return []

    async def read(self, model, ids, fields):
        return [{"id": i, "ref_old_id": f"IN{i}", "default_code": f"D{i}", "name": f"P{i}", "uom_name": "Shot", "standard_price": 1} for i in ids]


def main():
    assert m.bucket_of("EKW-CNI/RHO", ["EKW-CNI/RHO"]) == "soh_rho"
    assert m.bucket_of("ekw-cni / rho / x", ["EKW-CNI/RHO"]) == "soh_rho"
    assert m.bucket_of("EKW-CNI/RHOX", ["EKW-CNI/RHO"]) == "soh_ekw"       # ชื่อขึ้นต้นเหมือนแต่ไม่ใช่ location ลูก
    assert m.bucket_of("EKW-CNI/RHO") == "soh_ekw"                       # ไม่ส่งรายการ = กฎเดิม
    r = asyncio.run(m._fetch_company_master(FakeRPC(), 1, []))[0]
    assert r["soh_ekw"] == (100 - 5) + 7, r
    assert r["soh_rho"] == (40 - 3) + 2, r
    assert r["soh_branch"] == 8 and r["reserved"] == 6, r
    r0 = asyncio.run(m._fetch_company_master(FakeRPC(), 1, [], exclude_locations=[]))[0]
    assert r0["soh_ekw"] == 95 + 37 + 2 + 7 and r0["soh_rho"] == 0, r0
    print("OK test_master_rho 7 ข้อ")


if __name__ == "__main__":
    main()
