"""
📗 Export Excel แท็บ PO ค้างรับ — คอลัมน์เหมือนตารางในแอป (3 พ.ย. 2569)
รัน: python tests\\test_po_report.py
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from odoo.po_dates import REPORT_COLS, build_po_report  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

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
    # 14/11/2026: ชีต "Stale candidates" (เกินกำหนด > 90 วัน เรียงตาม Buyer) + "Stale by buyer" + ตัวเลข stale ใน res
    rows = [dict(r) for r in ROWS]
    rows[0].update(buyer="Zed", value=1000.0)
    rows.append(dict(po="PO2501-0009", company="Aesthetic Answer Co., Ltd.", partner="C", product="Old", code="X", inv_id="X", qty=1, qty_ordered=1,
                     qty_received=0, order_date="2025-01-05", eta="2025-02-01", days=-400, buyer="Alice", value=3000.0))
    rows.append(dict(po="PO2501-0010", company="Aesthetic Answer Co., Ltd.", partner="C", product="Old2", code="X", inv_id="X", qty=1, qty_ordered=1,
                     qty_received=0, order_date="2025-01-05", eta="2025-02-01", days=-400, value=500.0))     # ไม่มี Buyer
    with tempfile.TemporaryDirectory() as d:
        res = build_po_report(rows, Path(d), "x", 90)
        assert res["stale"]["pos"] == 3 and res["stale"]["lines"] == 3 and res["stale"]["value"] == 4500.0, res["stale"]; ok += 1
        wb = load_workbook(res["path"])
        assert wb.sheetnames[-2:] == ["Stale candidates", "Stale by buyer"], wb.sheetnames; ok += 1
        ss = wb["Stale candidates"]
        order = [ss.cell(row=r, column=1).value for r in range(3, ss.max_row + 1)]
        assert order == ["Alice", "Zed", "(ไม่ระบุ)"], order; ok += 1          # เรียงตาม Buyer · ไม่ระบุไปท้าย
        sb = wb["Stale by buyer"]
        assert [c.value for c in sb[2]] == ["Zed", 1, 1, 1000.0] or sb.cell(row=2, column=1).value == "Alice", [c.value for c in sb[2]]; ok += 1
        assert build_po_report(rows, Path(d), "x", 500)["stale"]["pos"] == 0; ok += 1      # เกณฑ์ 500 วัน = ไม่มี
        res0 = build_po_report([rows[1]], Path(d), "x", 90)
        assert res0["stale"]["pos"] == 0 and load_workbook(res0["path"])["Stale candidates"].max_row == 2; ok += 1
    print(f"test_po_report: ผ่าน {ok}/13")


if __name__ == "__main__":
    run()
