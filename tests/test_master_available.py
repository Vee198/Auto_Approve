"""
tests/test_master_available.py — SOH ที่ส่งให้ dp = Available (On hand − Reserved) (23/09/2026)
เจ้าของ: "ใน Odoo Available แค่ 2 แต่โปรแกรมโชว์ 6 ควรโชว์แค่ Available" — Motiva Ergonomix: On hand 6 · Reserved 4 · Available 2
ตรวจ: soh_* = quantity − reserved_quantity (ไม่ต่ำกว่า 0) · reserved = Σ ทุกช่อง · โมดูลไม่มี reserved_quantity → ถอยไป On hand ไม่ล้ม
รัน: python tests\\test_master_available.py
"""
import asyncio, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import odoo.master_sync as m
from tests.test_master_cost import FakeRPC, MONTHS


class RsvRPC(FakeRPC):
    def __init__(self, no_reserved=False):
        self.no_reserved = no_reserved; self.asked = []

    async def search_read(self, model, domain, fields, limit=1000, order=None):
        if model == "stock.location":
            return [{"id": 8, "complete_name": "EKW-CNI"}, {"id": 9, "complete_name": "TLH-HOS"}]
        return await super().search_read(model, domain, fields, limit, order)

    async def read_group(self, model, domain, fields, groupby):
        if model == "stock.quant":
            self.asked.append(list(fields))
            if "reserved_quantity" in fields and self.no_reserved:
                raise Exception("Invalid field 'reserved_quantity'")
            locs = domain[0][2]
            if 8 in locs:      # EKW: P10 on hand 6 จอง 4 → 2 · P11 จองเกิน on hand (data เพี้ยน) → 0 · P12 ไม่จอง
                rows = [{"product_id": [10, "P10"], "quantity": 6, "reserved_quantity": 4},
                        {"product_id": [11, "P11"], "quantity": 3, "reserved_quantity": 5},
                        {"product_id": [12, "P12"], "quantity": 7, "reserved_quantity": 0}]
            else:
                rows = [{"product_id": [10, "P10"], "quantity": 10, "reserved_quantity": 1}]   # TLH: P10 อีก 10 จอง 1 → 9
            if "reserved_quantity" not in fields:      # Odoo คืนเฉพาะฟิลด์ที่ขอ
                rows = [{k: v for k, v in r.items() if k != "reserved_quantity"} for r in rows]
            return rows
        return await super().read_group(model, domain, fields, groupby)


def main():
    rows = {r["code"]: r for r in asyncio.run(m._fetch_company_master(RsvRPC(), 1, MONTHS))}
    a = rows["IN10"]; assert (a["soh_ekw"], a["soh_tlh"], a["reserved"]) == (2, 9, 5), a         # Available 6−4=2 · 10−1=9 · จองรวม 5
    b = rows["IN11"]; assert (b["soh_ekw"], b["reserved"]) == (0, 5), b                        # จองเกิน on hand → 0 ไม่ติดลบ
    c = rows["IN12"]; assert (c["soh_ekw"], c["reserved"]) == (7, 0), c                        # ไม่มีจอง = On hand เดิม
    print("  ✓ soh_* = On hand − Reserved (ไม่ติดลบ) · reserved รวมทุกช่อง")
    rpc = RsvRPC(no_reserved=True)
    rows = {r["code"]: r for r in asyncio.run(m._fetch_company_master(rpc, 1, MONTHS))}
    assert rows["IN10"]["soh_ekw"] == 6 and rows["IN10"]["reserved"] == 0 and any("reserved_quantity" in f for f in rpc.asked), rows["IN10"]
    print("  ✓ โมดูลไม่มี reserved_quantity → ถอยไป On hand ไม่ล้ม")
    print("test_master_available: 2/2 ผ่าน")


if __name__ == "__main__":
    main()
