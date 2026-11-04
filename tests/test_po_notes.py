"""
สถานะ (ทีม) + Comment ต่อบรรทัด PO ค้างรับ (4/11/2026 รอบ 13) — logs/po_notes.json
รัน: python tests\\test_po_notes.py
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from odoo.po_dates import filter_ex  # noqa: E402
from odoo.po_notes import attach, filter_marked, junk_line_ids, load, save_note  # noqa: E402


def run():
    ok = 0
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "logs" / "po_notes.json"
        save_note(11, "junk", "ขยะในขยะ ไม่ต้องยุ่ง", "PO2606-0329", "Claire Pad", "Vee", path=p)
        save_note(12, "follow", "รอ vendor ตอบ", "PO2608-0593", "Tip", "Vee", path=p)
        save_note(13, "weird", "", path=p)                                  # status แปลก → ปกติ + comment ว่าง = ไม่เก็บ
        n = load(p)
        assert set(n) == {"11", "12"} and n["11"]["status"] == "junk" and n["11"]["by"] == "Vee" and n["11"]["at"]; ok += 1
        save_note(12, "", "", path=p)                                       # ล้าง = ลบ
        assert set(load(p)) == {"11"}; ok += 1
        rows = [dict(po="A", line_id=11, code="IN1"), dict(po="B", line_id=12, code="IN2"), dict(po="C", line_id=None, code="IN3")]
        attach(rows, load(p))
        assert rows[0]["note_status"] == "junk" and rows[0]["note_status_label"] == "ขยะ-ไม่ต้องสนใจ" and rows[1]["note_status"] == ""; ok += 1
        assert [r["po"] for r in filter_marked(rows, True)[0]] == ["B", "C"] and filter_marked(rows, False)[1] == 0; ok += 1
        assert [r["po"] for r in filter_ex(rows)[0]] == ["B", "C"]; ok += 1            # ส่ง dp ตัดขยะเสมอ
        assert [r["po"] for r in filter_ex(rows, view=True)[0]] == ["A", "B", "C"]; ok += 1   # หน้าจอ: ใช้ checkbox แทน
        assert junk_line_ids(load(p)) == [11]; ok += 1
        try:
            save_note(None, "junk", "x", path=p)
            raise AssertionError("ต้อง error")
        except ValueError:
            ok += 1
    print(f"test_po_notes: ผ่าน {ok}")


if __name__ == "__main__":
    run()
