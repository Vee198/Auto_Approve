"""
ใบรับ "/" ค้าง + Vendor Bill (4/11/2026 รอบ 11) — เคส PO2603-0166: ใบรับ Done 2 · Bill 2 · ใบ "/" Ready 1 → ghost
รัน: python tests\\test_po_ghost.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from odoo.po_dates import attach_receipt_bill, filter_ghost  # noqa: E402


class RPC:
    async def search_read(self, model, domain, fields, limit=None, order=None):
        assert model == "stock.picking" and ["state", "=", "done"] in domain and ["location_dest_id.usage", "=", "internal"] in domain
        return [{"name": "REC/EKW-WHS-2604-0162", "purchase_id": [1, "PO2603-0166"]}, {"name": "REC/EKW-WHS-2605-0114", "purchase_id": [1, "x"]},
                {"name": "REC/1", "purchase_id": [3, "x"]}, {"name": "REC/2", "purchase_id": [3, "x"]}]

    async def read(self, model, ids, fields):
        if model == "purchase.order":
            inv = {1: [11, 12], 2: [], 3: [13], 4: [14]}
            return [{"id": i, "invoice_ids": inv.get(i, [])} for i in ids]
        if model == "account.move":
            mv = {11: ("PP-2605-0280", "posted", "in_invoice"), 12: ("PP-2604-0167", "posted", "in_invoice"),
                  13: ("PP-1", "posted", "in_invoice"), 14: ("PP-2", "draft", "in_invoice")}
            return [{"id": i, "name": mv[i][0], "state": mv[i][1], "move_type": mv[i][2]} for i in ids if i in mv]
        raise AssertionError(model)


def run():
    ok = 0
    rows = [dict(po="PO2603-0166", po_id=1, open_picks=["/"]),                 # Done 2 · Bill 2 · "/" → ghost
            dict(po="PO-NEW", po_id=2, open_picks=["/"]),                     # ยังไม่เคยรับ → ไม่ใช่ ghost
            dict(po="PO-BILL-LESS", po_id=3, open_picks=["/"]),               # Done 2 · Bill 1 → บิลยังไม่ครบ → ไม่ตัด
            dict(po="PO-NAMED", po_id=1, open_picks=["REC/EKW-WHS-2611-0001"]),  # ใบค้างมีเลขแล้ว → ไม่ตัด
            dict(po="PO-DRAFTBILL", po_id=4, open_picks=["/"]),               # ไม่มี Done · บิล draft → ไม่ตัด
            dict(po="PO-NOINFO", po_id=1, open_picks=[])]                     # ไม่มีข้อมูลใบค้าง → ไม่ตัด
    asyncio.run(attach_receipt_bill(RPC(), rows))
    assert [r["ghost"] for r in rows] == [True, False, False, False, False, False], [r["ghost"] for r in rows]; ok += 1
    assert rows[0]["done_receipts"] == 2 and rows[0]["bills"] == 2 and rows[0]["bill_names"] == ["PP-2605-0280", "PP-2604-0167"]; ok += 1
    assert rows[2]["done_receipts"] == 2 and rows[2]["bills"] == 1 and rows[4]["bills"] == 0; ok += 1
    kept, n = filter_ghost(rows, True)
    assert n == 1 and "PO2603-0166" not in [r["po"] for r in kept]; ok += 1
    assert filter_ghost(rows, False) == (rows, 0); ok += 1
    print(f"test_po_ghost: ผ่าน {ok}")


if __name__ == "__main__":
    run()
