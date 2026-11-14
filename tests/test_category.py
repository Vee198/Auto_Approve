"""
หมวดสินค้าตาม Prefix รหัส Odoo + กฎ TIP = Warranty Expire (4/11/2026)
รัน: python tests\\test_category.py
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from odoo.category import categories_in, category_key, category_label, filter_category, is_warranty, tag  # noqa: E402
from odoo.expiry import build_expiry_export, filter_rows, status_label  # noqa: E402
from odoo.mailer import Mailer  # noqa: E402


def mk(code, name, status="expired", days=-5, **kw):
    r = dict(product_code=code, code="", product=name, status=status, days=days, exp="2026-10-01", lot="L1", location="EKW-CNI",
             loc_kind="warehouse", company="Aesthetic Answer", company_id=1, product_id=1, qty=2, uom="pc", lot_id=1)
    r.update(kw)
    return tag(r, code, name)


def run():
    ok = 0
    for code, k in [("CSA-01-X", "CSA"), ("FGC-83-J01005-00", "FGC"), ("FGP-83-P26001-01", "FGP"), ("FGS-1", "FGS"),
                    ("FM1-02", "FM1"), ("FM2-79-U03008-04", "FM2"), ("FM3-5", "FM3"), (" fgp-1 ", "FGP"),
                    ("IN000000254", "OTHER"), ("OSX-1", "OTHER"), ("EX1", "OTHER"), ("", "OTHER"), (None, "OTHER"), ("FGPX-1", "OTHER")]:
        assert category_key(code) == k, (code, category_key(code)); ok += 1
    assert category_label("FGP") == "FGP · FG – Pharmaceutical" and "อื่น" in category_label("OTHER"); ok += 1
    for n, w in [("Ulthera Tip", True), ("ULTHERA TIPS", True), ("Tips & its components", True), ("Tipton", False), ("Multipack", False), ("Botox 100U", False), ("", False)]:
        assert is_warranty(n) is w, n; ok += 1
    rows = [mk("FGP-1", "Botox"), mk("FM2-1", "Ulthera Tip", status="soon", days=30), mk("FM2-2", "Gauze"), mk("IN1", "Misc", status="watch", days=100)]
    assert [r["category"] for r in rows] == ["FGP", "FM2", "FM2", "OTHER"]; ok += 1
    assert rows[1]["warranty"] and not rows[0]["warranty"]; ok += 1
    assert [r["product"] for r in filter_category(rows, "FM2")] == ["Ulthera Tip", "Gauze"]; ok += 1
    assert len(filter_category(rows, "FGP,OTHER")) == 2 and len(filter_category(rows, "")) == 4 and len(filter_category(rows, "all")) == 4; ok += 1
    assert [c["key"] for c in categories_in(rows)] == ["FGP", "FM2", "OTHER"] and categories_in(rows)[1]["n"] == 2; ok += 1
    assert len(filter_rows(rows, "all", category="FM2")) == 2 and len(filter_rows(rows, "all")) == 4; ok += 1
    assert status_label(rows[1]) == "ใกล้หมดประกัน" and status_label(rows[0]) == "หมดอายุแล้ว" and status_label(mk("FM2-9", "Tip", "expired")) == "หมดประกัน"; ok += 1
    with tempfile.TemporaryDirectory() as d:
        res = build_expiry_export(rows, Path(d), "ทดสอบ")
        from openpyxl import load_workbook
        wb = load_workbook(res["path"])
        assert "สรุปต่อหมวด" in wb.sheetnames; ok += 1
        ws = wb["รายการ"]
        heads = [c.value for c in ws[2]]
        assert "หมวด (Category)" in heads and "ชนิดวันที่" in heads and "วันหมดอายุ / Warranty Expire" in heads, heads; ok += 1
        by = {r[heads.index("สินค้า")]: r for r in ws.iter_rows(min_row=3, values_only=True)}
        assert by["Ulthera Tip"][heads.index("ชนิดวันที่")] == "Warranty Expire" and by["Ulthera Tip"][heads.index("สถานะ")] == "ใกล้หมดประกัน"; ok += 1
        assert by["Botox"][heads.index("ชนิดวันที่")] == "Expiry" and by["Botox"][heads.index("หมวด (Category)")] == "FGP · FG – Pharmaceutical"; ok += 1
        assert all("status_text" not in r for r in rows); ok += 1           # คีย์ชั่วคราวไม่หลุดไปกับแถว
    s = Mailer.build_expiry_summary(rows)
    assert "[Warranty Expire]" in s["html"] and "By category" in s["html"] and "FGP 1" in s["html"] and "TIP products" in s["html"]; ok += 1
    print(f"test_category: ผ่าน {ok}")


if __name__ == "__main__":
    run()
