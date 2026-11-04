"""
📗 Export Excel แท็บ PO ค้างรับ — คอลัมน์เหมือนตารางในแอป (3 พ.ย. 2569)
รัน: python tests\\test_po_report.py
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from odoo.po_dates import REPORT_COLS, build_po_report  # noqa: E402

ROWS = [
    dict(po="PO2602-0114", company="Aesthetic Answer Co., Ltd.", partner="MERZ", product="Ulthera Tip", code="IN000001288",
         inv_id="FGP-1", qty=2355, qty_ordered=16800, qty_received=14445, order_date="2026-02-05", eta="2026-02-05", days=-271),
    dict(po="PO2610-0001", company="Aesthetic Answer Co., Ltd.", partner="B", product="Gel", code="", inv_id="",
         qty=10, qty_ordered=10, qty_received=0, order_date="2026-10-30", eta="2026-11-02", days=-1),
    dict(po="PO2610-0002", company="Aesthetic Answer Co., Ltd.", partner="B", product="Cream", code="IN2", inv_id="X",
         qty=5, qty_ordered=5, qty_received=0, order_date="2026-10-30", eta=None, days=None),
]


def run():
    ok = 0
    heads = [h for _, h in REPORT_COLS]
    assert heads == ["เลขที่ PO", "บริษัท", "Vendor", "สินค้า", "รหัส SLC-MASTER-INV", "รหัส Odoo", "หมวด (Category)", "ค้างรับ",
                     "สั่ง", "รับแล้ว", "มูลค่าค้างรับ (บาท)", "วันที่สั่ง", "คาดว่าของเข้า", "เกินกำหนด (วัน)", "สถานะ (ทีม)", "Comment"]; ok += 1
    with tempfile.TemporaryDirectory() as d:
        res = build_po_report(ROWS, Path(d), "ปี 2026 · Aesthetic Answer")
        assert res["rows"] == 3 and res["late"] == 2 and res["late_gt3"] == 1, res; ok += 1
        from openpyxl import load_workbook
        ws = load_workbook(res["path"]).active
        assert [c.value for c in ws[2]] == heads; ok += 1
        r3 = [c.value for c in ws[3]]
        assert r3[0] == "PO2602-0114" and r3[1] == "Aesthetic Answer" and r3[7] == 2355 and r3[13] == 271, r3; ok += 1
        assert ws.cell(row=3, column=14).font.bold and ws.cell(row=4, column=14).font.bold is not True; ok += 1  # แดงเฉพาะ >3 วัน
        assert ws.cell(row=5, column=14).value in (None, "") and ws.cell(row=5, column=13).value in (None, ""); ok += 1   # ไม่มี ETA = ว่าง
        assert build_po_report([], Path(d))["path"] is None; ok += 1
    print(f"test_po_report: ผ่าน {ok}/7")


if __name__ == "__main__":
    run()
