"""
PO ที่ติ๊ก "Cancelled PO" (ยกเลิกแต่สถานะยัง Locked เช่น PO2606-0451) — ตัดทุกที่ รวม dp · 4/11/2026 รอบ 12
รัน: python tests\\test_po_cancelled.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from odoo import po_dates  # noqa: E402
from odoo.po_dates import cancel_flag_field, count_cancelled, filter_ex, hidden_counts  # noqa: E402


class RPC:
    def __init__(self, fields):
        self.fields = fields

    async def call(self, model, method, args=None, kw=None):
        assert model == "purchase.order" and method == "fields_get"
        return self.fields


def run():
    ok = 0
    po_dates._CANCEL_FIELD.clear()
    f = asyncio.run(cancel_flag_field(RPC({"x_studio_cancelled_po": {"string": "Cancelled PO", "type": "boolean"},
                                           "locked": {"string": "Locked", "type": "boolean"}})))
    assert f == "x_studio_cancelled_po"; ok += 1
    po_dates._CANCEL_FIELD.clear()
    assert asyncio.run(cancel_flag_field(RPC({"is_cancel": {"string": "PO Cancel Request", "type": "boolean"}}))) == "is_cancel"; ok += 1
    po_dates._CANCEL_FIELD.clear()
    assert asyncio.run(cancel_flag_field(RPC({"locked": {"string": "Locked", "type": "boolean"}}))) is None; ok += 1
    po_dates._CANCEL_FIELD.clear()

    class Bad:
        async def call(self, *a, **k):
            raise RuntimeError("no access")
    assert asyncio.run(cancel_flag_field(Bad())) is None and "name" not in po_dates._CANCEL_FIELD; ok += 1   # ล้ม = ไม่ cache
    rows = [dict(po="PO2606-0451", code="IN1", is_cancelled=True), dict(po="PO2", code="IN2"), dict(po="PO3", code="IN3", is_junk=True)]
    assert [r["po"] for r in filter_ex(rows)[0]] == ["PO2"] and [r["po"] for r in filter_ex(rows, view=True)[0]] == ["PO2"]; ok += 1   # dp + หน้าจอ
    assert count_cancelled(rows) == 1 and hidden_counts(rows)["cancelled"] == 1 and hidden_counts(rows)["junk"] == 1; ok += 1
    print(f"test_po_cancelled: ผ่าน {ok}")


if __name__ == "__main__":
    run()
