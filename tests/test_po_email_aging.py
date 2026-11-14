"""
อีเมลสรุป PO ค้างรับ: การ์ดยอดรวม + กราฟแท่งแนวตั้ง 2 อัน (มูลค่า ฿ / จำนวน PO) แยกช่วงอายุ — แก้ 4/11/2026 รอบ 4
เนื้ออีเมลไม่มีตารางรายบรรทัด (อยู่ในไฟล์แนบ) · นับเป็น PO ไม่ใช่บรรทัด · send_mail แนบไฟล์ได้
รัน: python tests\\test_po_email_aging.py   (ใส่ path ต่อท้ายเพื่อเซฟ HTML ไว้เปิดดู)
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from odoo.mailer import Mailer  # noqa: E402

ROWS = [dict(po="PO1", partner="MERZ", value=120000, days=-200, late=True, qty=1),
        dict(po="PO1", partner="MERZ", value=0, days=-200, late=True, qty=1),      # PO เดียวกัน 2 บรรทัด = นับ 1 PO
        dict(po="PO2", partner="G", value=50000, days=-45, late=True, qty=1),
        dict(po="PO3", partner="G", value=10000, days=-30, late=True, qty=1),
        dict(po="PO4", partner="X", value=8000, days=5, late=False, qty=1),
        dict(po="PO5", partner="Y", value=3000, days=None, late=False, qty=1)]


class FakeRPC:
    def __init__(self):
        self.calls = []

    async def call(self, model, method, args=None, kw=None):
        self.calls.append((model, method, args, kw))
        return 77 if model == "ir.attachment" else 5

    async def read(self, model, ids, fields):
        return [{"state": "sent", "failure_reason": ""}]


def run():
    ok = 0
    h = Mailer.po_aging_html(ROWS)
    for label in ["Not yet due", "Overdue 0–30 days", "Overdue 31–60 days", "Overdue 60+ days", "No due date"]:
        assert label in h, label
    ok += 1
    assert "191,000 ฿" in h and "180,000 ฿" in h, "ยอดรวม 191,000 / เกินกำหนด 180,000"; ok += 1
    assert h.count("by aging") == 2 and "Outstanding PO value (฿)" in h and "Outstanding PO count" in h; ok += 1   # 2 กราฟ
    assert ">120,000<" in h and ">10,000<" in h and ">50,000<" in h; ok += 1                  # ค่าเหนือแท่ง กราฟมูลค่า
    assert "height='150' bgcolor='#dc2626'" in h and "valign='bottom'" in h; ok += 1           # แท่งสูงสุดสูงเต็ม 150px แนวตั้ง ชิดล่าง
    assert not __import__("re").search(r"\d\s*lines", h), "ไม่เอาจำนวนบรรทัด"; ok += 1
    assert "PO1" not in h and "<th>" not in h, "ไม่มีตารางรายละเอียดใน body"; ok += 1
    s = Mailer.build_po_dates_summary(ROWS, 2026)
    st = s["stats"]
    assert st["pos"] == 5 and st["late_pos"] == 3 and st["late_gt3_pos"] == 3 and st["value"] == 191000 and st["lines"] == 6, st; ok += 1
    assert "5 PO" in s["subject"] and "lines" not in s["subject"] and "Excel file attached" in s["html"]; ok += 1
    assert "<script" not in s["html"] and "<svg" not in s["html"]; ok += 1                    # อีเมลห้ามพึ่ง JS/SVG
    assert "Overview" not in Mailer.build_po_dates_summary([], 2026)["html"]; ok += 1
    # ส่งพร้อมไฟล์แนบ: ir.attachment ถูกสร้าง (base64) แล้วผูกกับ mail.mail ผ่าน attachment_ids
    rpc = FakeRPC()
    m = Mailer.__new__(Mailer)
    m.rpc, m.my_email, m.me = rpc, "a@b.c", 1
    asyncio.run(m.send_mail("s", "<p>x</p>", ["t@b.c"], ["c@b.c"], attachments=[("po.xlsx", b"abc", "application/x")]))
    att = [c for c in rpc.calls if c[0] == "ir.attachment"][0]
    assert att[2][0]["datas"] == "YWJj" and att[2][0]["name"] == "po.xlsx"
    mail = [c for c in rpc.calls if c[0] == "mail.mail" and c[1] == "create"][0]
    assert mail[2][0]["attachment_ids"] == [(6, 0, [77])]; ok += 1
    rpc2 = FakeRPC()
    m.rpc = rpc2
    asyncio.run(m.send_mail("s", "<p>x</p>", ["t@b.c"]))                                        # ไม่แนบ = เหมือนเดิม
    assert not any(c[0] == "ir.attachment" for c in rpc2.calls)
    assert "attachment_ids" not in [c for c in rpc2.calls if c[1] == "create"][0][2][0]; ok += 1
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(s["html"], encoding="utf-8")
    s2 = Mailer.build_po_dates_summary(ROWS, 2026)
    assert "Remark:" in s2["html"] and "cancelled but not removed" in s2["html"] and "DPM Team" in s2["html"]; ok += 1
    assert "Remark:" not in Mailer.build_po_dates_summary([], 2026)["html"]; ok += 1      # ไม่มีรายการ = ไม่ต้องมี remark
    # 14/11/2026: ตัวเลข PO เกินกำหนด > 90 วัน ใน remark (ROWS: PO1 ค้าง 200 วัน มูลค่า 120,000 จากทั้งหมด 191,000)
    assert "More than 90 days past the promised delivery date: 1 POs" in s2["html"] and "120,000 ฿" in s2["html"] and "62.8% of the outstanding" in s2["html"]; ok += 1
    assert s2["stats"]["stale"]["pos"] == 1 and s2["stats"]["stale"]["value"] == 120000, s2["stats"]["stale"]; ok += 1
    s3 = Mailer.build_po_dates_summary(ROWS, 2026, stale_days=300)
    assert "past the promised delivery date" not in s3["html"] and "Remark:" in s3["html"]; ok += 1    # ไม่มีรายการเกินเกณฑ์ = ไม่โชว์ตัวเลข แต่ remark ยังอยู่
    print(f"test_po_email_aging: ผ่าน {ok}/18")


if __name__ == "__main__":
    run()
