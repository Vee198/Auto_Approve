"""
อีเมลวันหมดอายุแบบเดียวกับ PO ค้างรับ (4/11/2026 รอบ 7): สรุป + แท่งซ้อนตามหมวด × ช่วงที่หมดมาแล้ว (lot / ฿)
+ อยู่ที่ไหน → Action · Dashboard HTML (Node) · TIP (Warranty) ไม่นับเป็นของหมดอายุ
รัน: python tests\\test_expiry_mail.py  [ไฟล์ html อีเมล] [ไฟล์ dashboard]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from odoo.category import tag  # noqa: E402
from odoo.expiry_report import analyze, bucket_of, build_mail  # noqa: E402
from odoo import po_dashboard as pd  # noqa: E402


def mk(code, name, days, kind, loc, value, status=None, cost=True):
    st = status or ("expired" if days < 0 else "soon" if days <= 90 else "watch")
    r = dict(product=name, product_code=code, code="", lot="L" + str(abs(days)), location=loc, loc_kind=kind, company="Aesthetic Answer",
             qty=3, uom="pc", exp="2026-10-01", days=days, status=st, value=value if cost else None, cost_unit=(value / 3) if cost else None)
    return tag(r, code, name)


ROWS = [mk("FGP-1", "Botox", -10, "branch", "SKV/Stock", 30000),
        mk("FGP-2", "Filler", -45, "warehouse", "EKW-CNI", 50000),
        mk("FGC-1", "Serum", -100, "quarantine", "EKW-CNI/RHO", 2000),
        mk("FM1-1", "Gauze", -5, "branch", "SKV/Stock", 100, cost=False),
        mk("FM2-1", "Ulthera Tip", -20, "warehouse", "EKW-CNI", 99999),       # TIP = Warranty → ไม่นับ
        mk("CSA-1", "Gloves", 20, "warehouse", "EKW-CNI", 500)]                # ใกล้หมด


def run():
    ok = 0
    assert [bucket_of(d) for d in (-1, -30, -31, -60, -61, -400, 0, 5, None)] == [0, 0, 1, 1, 2, 2, None, None, None]; ok += 1
    a = analyze(ROWS)
    assert a["n"] == 4 and a["v"] == 82000 and len(a["warranty"]) == 1 and len(a["soon"]) == 1, a["n"]; ok += 1
    assert a["mat"]["FGP"]["n"] == [1, 1, 0] and a["mat"]["FGC"]["v"] == [0, 0, 2000] and a["cats"] == ["FGC", "FGP", "FM1"]; ok += 1
    assert a["kinds"]["branch"] == {"n": 2, "v": 30000} and a["kinds"]["warehouse"]["n"] == 1 and a["no_cost"] == 1; ok += 1
    assert a["locs"][0]["location"] == "EKW-CNI" and a["locs"][0]["v"] == 50000; ok += 1
    m = build_mail(ROWS, 90, 180, "ทดสอบ")
    h = m["html"]
    assert "Expired 0–30 days ago" in h and "Expired 31–60 days ago" in h and "Expired 61+ days ago" in h; ok += 1
    assert "Expired lots by category" in h and "Expired stock value (฿)" in h and "#8b5cf6" in h; ok += 1        # 2 กราฟ + สีหมวด FGP
    assert "Return to the central warehouse" in h and "destroy" in h and "SKV/Stock" in h; ok += 1                            # อยู่ที่ไหน → Action
    assert "Ulthera Tip" not in h and "past Warranty Expire" in h and "1 lots have no cost" in h; ok += 1
    assert "<script" not in h and "<svg" not in h and "4 lots expired" in m["subject"] and "82,000 ฿" in m["subject"]; ok += 1
    assert "No expired stock" in build_mail([], 90, 180)["html"]; ok += 1
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(h, encoding="utf-8")
    if pd.find_node():
        out, why = pd.build_expiry_dashboard(ROWS, "ทดสอบ", 90)
        assert out and not why, why
        s = out.decode("utf-8")
        assert "Expiry Dashboard" in s and "ส่งคืนคลังกลาง" in s and s.count("</script>") == 1 and "https://" not in s; ok += 1
        if len(sys.argv) > 2:
            Path(sys.argv[2]).write_bytes(out)
    assert pd.build_expiry_dashboard(ROWS, "x", node="/nonexistent/node")[0] is None; ok += 1
    print(f"test_expiry_mail: ผ่าน {ok}")


if __name__ == "__main__":
    run()
