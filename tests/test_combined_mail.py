"""
อีเมลรวม PO ค้างรับ + วันหมดอายุ (ปุ่มเดียว) + Dashboard รวม 2 แท็บ — 4/11/2026 รอบ 8
รัน: python tests\\test_combined_mail.py  [dashboard.html]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from odoo import po_dashboard as pd  # noqa: E402
from odoo.category import tag  # noqa: E402
from odoo.combined_mail import build  # noqa: E402
from odoo.expiry_report import build_mail  # noqa: E402
from odoo.mailer import Mailer  # noqa: E402

PO = [tag(dict(po="PO1", company="Aesthetic Answer", partner="MERZ", product="Botox", code="IN1", inv_id="FGP-1", qty=2,
               value=120000, days=-100, late=True, order_date="2026-01-01", eta="2026-02-01"), "FGP-1", None),
      tag(dict(po="PO2", company="Aesthetic Answer", partner="G", product="Gauze", code="IN2", inv_id="FM1-1", qty=5,
               value=5000, days=10, late=False, order_date="2026-10-01", eta="2026-11-14"), "FM1-1", None)]


def ex(code, name, days, kind, loc, value):
    st = "expired" if days < 0 else "soon"
    return tag(dict(product=name, product_code=code, code="", lot="L" + str(abs(days)), location=loc, loc_kind=kind, company="AA",
                    qty=1, uom="pc", exp="2026-10-01", days=days, status=st, value=value, cost_unit=value), code, name)


EX = [ex("FGP-1", "Filler", -10, "branch", "SKV/Stock", 30000), ex("FGC-1", "Serum", -80, "warehouse", "EKW-CNI", 7000),
      ex("FM2-1", "Ulthera Tip", -5, "warehouse", "EKW-CNI", 9), ex("CSA-1", "Gloves", 30, "warehouse", "EKW-CNI", 50)]


def run():
    ok = 0
    s = build(Mailer.build_po_dates_summary(PO, 2026), build_mail(EX, 90, 180, "ทดสอบ"), 2026)
    h = s["html"]
    assert "Part 1 — Outstanding POs" in h and "Part 2 — Stock expiry" in h; ok += 1
    assert h.count("generated automatically") == 1, "footer ต้องเหลืออันเดียว"; ok += 1
    assert "Outstanding 2 POs · 125,000 ฿ (1 overdue)" in s["subject"] and "Expired 2 lots · 37,000 ฿" in s["subject"], s["subject"]; ok += 1
    assert s["stats"]["po"]["pos"] == 2 and s["stats"]["ex"]["expired"] == 2; ok += 1
    assert "<script" not in h and "<svg" not in h; ok += 1
    assert pd.build_combined_dashboard([], [], "a", "b")[0] is None; ok += 1
    s3 = build(Mailer.build_po_dates_summary(PO, 2026), build_mail(EX, 90, 180), 2026,
               {"days": 90, "n": 10, "wrong": 1, "rate": 90.0, "expired_due": 0,
                "locs": [{"location": "SKV/Stock", "kind": "branch", "picks": 10, "wrong": 1, "rate": 90.0}], "violations": []})
    assert "Part 3 — FIFO Analysis" in s3["html"] and "picked correctly per FEFO: 90.0%" in s3["html"] and s3["stats"]["ff"]["rate"] == 90.0; ok += 1
    assert pd.fefo_payload({"error": "x"}) == {"error": "x"} and pd.fefo_payload(None) is None; ok += 1
    if pd.find_node():
        out, why = pd.build_combined_dashboard(PO, EX, "PO ปี 2026", "ทดสอบ", 90)
        assert out and not why, why
        d = out.decode("utf-8")
        assert 'data-t="po"' in d and 'data-t="ex"' in d and "Heat map: Location × หมวด" in d and d.count("</script>") == 1; ok += 1
        assert "Lot ไหนหมดอายุ" in d and "https://" not in d and 'data-t="ff"' in d and "ข้อมูล ณ" in d; ok += 1
        if len(sys.argv) > 1:
            Path(sys.argv[1]).write_bytes(out)
    print(f"test_combined_mail: ผ่าน {ok}")


if __name__ == "__main__":
    run()
