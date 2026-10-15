"""
แท็บ "🤝 ผู้ขาย" (dp) — "ส่งตรงเวลา" ตัดสินจากใบรับ ไม่ใช่ purchase.order.line.date_done (15/10/2026)
เคสจริง: PO2604-0425 ใบรับ REC/EKW-WHS-2607-0006 (Done 02/07) + backorder -0039 (Done 21/07) แต่ date_done ของบรรทัดว่าง
รัน: python tests\\test_vendor_ontime.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import odoo.vendor_sync as vs  # noqa: E402

ORDERS = [
    dict(id=1, name="PO2604-0425", partner_id=[5, "พิรานันท์"], company_id=[1, "AA"], state="purchase", date_order="2026-04-27 03:00:00", amount_total=1000),
    dict(id=2, name="PO-ONTIME", partner_id=[6, "B"], company_id=[1, "AA"], state="purchase", date_order="2026-05-01 03:00:00", amount_total=1),
    dict(id=3, name="PO-OPEN", partner_id=[6, "B"], company_id=[1, "AA"], state="purchase", date_order="2026-05-01 03:00:00", amount_total=1),
    dict(id=4, name="PO-NORECEIPT", partner_id=[6, "B"], company_id=[1, "AA"], state="purchase", date_order="2026-05-01 03:00:00", amount_total=1),
]
LINES = [
    dict(order_id=[1, "PO2604-0425"], product_qty=450, qty_received=450, date_planned="2026-06-24 17:00:00", date_done=False),  # = 25/06 ไทย
    dict(order_id=[2, "PO-ONTIME"], product_qty=10, qty_received=10, date_planned="2026-06-10 17:00:00", date_done=False),     # = 11/06 ไทย
    dict(order_id=[3, "PO-OPEN"], product_qty=10, qty_received=4, date_planned="2026-06-10 17:00:00", date_done="2026-06-05 03:00:00"),
    dict(order_id=[4, "PO-NORECEIPT"], product_qty=10, qty_received=0, date_planned="2026-06-10 17:00:00", date_done=False),
]
PICKS = [
    dict(purchase_id=[1, "PO2604-0425"], state="done", date_done="2026-07-02 03:47:28"),
    dict(purchase_id=[1, "PO2604-0425"], state="done", date_done="2026-07-21 07:01:21"),
    dict(purchase_id=[2, "PO-ONTIME"], state="done", date_done="2026-06-10 18:30:00"),   # 11/06 01:30 ไทย = วันนัดพอดี → ตรงเวลา
    dict(purchase_id=[2, "PO-ONTIME"], state="cancel", date_done=False),
    dict(purchase_id=[3, "PO-OPEN"], state="done", date_done="2026-06-05 03:00:00"),
    dict(purchase_id=[3, "PO-OPEN"], state="assigned", date_done=False),              # backorder ยังไม่รับ
]


class RPC:
    def __init__(self, no_picking=False):
        self.no_picking = no_picking

    async def search_read(self, model, domain, fields, limit=1000, order=None):
        if model == "purchase.order":
            return ORDERS
        if model == "purchase.order.line":
            return LINES
        if model == "stock.picking":
            if self.no_picking:
                raise RuntimeError("Invalid field 'purchase_id' on model 'stock.picking'")
            assert ["picking_type_code", "=", "incoming"] in domain
            return PICKS
        raise AssertionError(model)


def run():
    ok = 0
    by = {d["doc_no"]: d for d in asyncio.run(vs.fetch_po_docs(RPC(), [1], 24))}
    a = by["PO2604-0425"]
    assert a["date_done"] == "2026-07-21" and a["date_planned"] == "2026-06-25", a; ok += 1
    assert a["on_time"] is False and a["late_days"] == 26, a; ok += 1
    b = by["PO-ONTIME"]
    assert b["on_time"] is True and b["late_days"] == 0, b; ok += 1          # เวลาไทย + ใบ cancel ไม่นับเป็นใบเปิด
    assert by["PO-OPEN"]["on_time"] is None and by["PO-OPEN"]["date_done"] is None; ok += 1   # date_done บรรทัดมีค่าแต่ใบรับยังเปิด
    assert by["PO-NORECEIPT"]["on_time"] is None; ok += 1

    by = {d["doc_no"]: d for d in asyncio.run(vs.fetch_po_docs(RPC(no_picking=True), [1], 24))}
    assert by["PO-OPEN"]["on_time"] is True and by["PO2604-0425"]["on_time"] is None, "fallback = date_done แบบเดิม"; ok += 1
    print(f"test_vendor_ontime: ผ่าน {ok}/6")


if __name__ == "__main__":
    run()
