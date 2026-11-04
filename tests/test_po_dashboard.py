"""
Dashboard PO ค้างรับ (Node.js) แนบอีเมล — 4/11/2026
รัน: python tests\\test_po_dashboard.py   (ใส่ path ต่อท้ายเพื่อเซฟ HTML ไว้เปิดดู · ไม่มี Node = ข้ามเทสต์ที่ใช้ Node)
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from odoo import po_dashboard as pd  # noqa: E402

ROWS = [dict(po="PO1", company="Aesthetic Answer", partner="MERZ", product="Toxin </script> A", code="IN1", category="FGP", category_label="FGP · FG – Pharmaceutical", qty=2, value=120000, days=-200, order_date="2026-01-01", eta="2026-02-01"),
        dict(po="PO1", company="Aesthetic Answer", partner="MERZ", product="Filler", code="IN2", qty=1, value=5000, days=-200, order_date="2026-01-01", eta="2026-02-01"),
        dict(po="PO2", company="Lumie", partner="G & Co", product="Mask", code="IN3", qty=10, value=50000, days=-45, order_date="2026-03-01", eta="2026-03-20"),
        dict(po="PO3", company="Lumie", partner="X", product="Serum", code="IN4", qty=3, value=8000, days=5, order_date="2026-10-01", eta="2026-11-09"),
        dict(po="PO4", company="Lumie", partner="Y", product="Cream", code="IN5", qty=3, value=3000, days=None, order_date="2026-10-01", eta="")]


def run():
    ok = 0
    assert pd.build_po_dashboard([], "x") == (None, "ไม่มีข้อมูล"); ok += 1
    assert pd.build_po_dashboard(ROWS, "x", node="/nonexistent/node")[0] is None; ok += 1     # Node เรียกไม่ได้ = ข้าม ไม่ throw
    node = pd.find_node()
    if not node:
        print(f"test_po_dashboard: ไม่พบ Node — ผ่าน {ok} (ข้ามเทสต์ที่ต้องใช้ Node)")
        return
    html, why = pd.build_po_dashboard(ROWS, "PO ปี 2026 · ทุกบริษัท")
    assert html and not why, why; ok += 1
    s = html.decode("utf-8")
    assert "PO ปี 2026" in s and "เกิน 180 วันขึ้นไป" in s and "Vendor — คลิกเพื่อยืด/หุบ" in s; ok += 1
    assert s.count("</script>") == 1, "ข้อมูลที่มี </script> ต้องถูก escape"; ok += 1
    assert "http://" not in s.replace("http://www.w3.org", "") and "https://" not in s, "ห้ามโหลดจากเน็ต"; ok += 1
    m = re.search(r"const D=(\{.*?\});\nconst \$=", s, re.S)
    import json
    d = json.loads(m.group(1))
    assert len(d["rows"]) == 5 and {r["b"] for r in d["rows"]} == {"b0", "b2", "b5", "b6"}, {r["b"] for r in d["rows"]}; ok += 1
    assert {r["cg"] for r in d["rows"]} == {"FGP", "OTHER"} and "id=\"cat\"" in s; ok += 1       # หมวด + ตัวกรองหมวดใน Dashboard
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_bytes(html)
    print(f"test_po_dashboard: ผ่าน {ok}/8")


if __name__ == "__main__":
    run()
