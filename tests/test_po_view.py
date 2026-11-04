"""
แท็บ PO ค้างรับ รอบ 2 (4/11/2026): ซ่อนไม่มีรหัส · ซ่อน backorder ที่รับไปบางส่วนแล้ว (view เท่านั้น) · มูลค่าค้างรับ (บาท)
รัน: python tests\\test_po_view.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from odoo.po_dates import fetch_outstanding_po_lines, filter_ex, hidden_counts  # noqa: E402

ROWS = [
    dict(po="A", code="IN1", qty_received=0, is_ex=False, is_junk=False),     # ปกติ → แสดง
    dict(po="B", code="", qty_received=0, is_ex=False, is_junk=False),        # ไม่มีรหัส → ซ่อน (view)
    dict(po="PO2610-0268", code="IN2", qty_received=50, is_ex=False, is_junk=False),   # backorder หลังรับบางส่วน → ซ่อน (view)
    dict(po="D", code="EX9", qty_received=0, is_ex=True, is_junk=False),      # EX → ซ่อน (ไม่ติ๊ก)
    dict(po="E", code="IN3", qty_received=10, is_ex=False, is_junk=True),     # ขยะ → ตัดเสมอ
]


class RPC:
    async def search_read(self, model, domain, fields, limit=None, order=None):
        return [dict(purchase_line_id=[1, "x"], product_uom_qty=4)]

    async def read(self, model, ids, fields):
        if model == "purchase.order.line":
            return [dict(id=1, order_id=[100, "PO"], product_id=[10, "P"], product_qty=10, qty_received=0,
                         date_planned="2026-01-01 00:00:00", price_subtotal=1000.0)]
        if model == "purchase.order":
            return [dict(id=100, name="PO", date_order="2026-01-01 00:00:00", partner_id=[1, "V"], company_id=[1, "AA"],
                         currency_rate=0.03)]   # USD: 1 บาท = 0.03 USD
        return [dict(id=10, ref_old_id="IN1", default_code="X", name="P")]


def run():
    ok = 0
    kept, _ = filter_ex(ROWS, view=True)
    assert [r["po"] for r in kept] == ["A"]; ok += 1
    kept, _ = filter_ex(ROWS)                                   # dp (view=False) ยังได้ไม่มีรหัส + backorder
    assert [r["po"] for r in kept] == ["A", "B", "PO2610-0268"]; ok += 1
    assert hidden_counts(ROWS) == {"junk": 1, "cancelled": 0, "no_code": 1, "partial": 1, "ex": 1}; ok += 1
    rows = asyncio.run(fetch_outstanding_po_lines(RPC(), 2026))
    # ราคา 100 USD/หน่วย × ค้าง 4 = 400 USD ÷ 0.03 = 13,333.33 บาท
    assert abs(rows[0]["value"] - 13333.33) < 0.01, rows[0]["value"]; ok += 1
    print(f"test_po_view: ผ่าน {ok}/4")


if __name__ == "__main__":
    run()
