"""
อีเมลรวม "PO ค้างรับ + วันหมดอายุ" — กดส่งที่เดียว (แท็บ 📦 PO ค้างรับ) · 4/11/2026 รอบ 8

เจ้าของ: "เวลากดส่งเมลให้กดแค่ที่เดียว ส่งสรุปทั้ง PO ค้าง และหมดอายุรวมไปด้วย กดตรง Tab PO ค้างรับเท่านั้น
เอาปุ่มตรง tab วันหมดอายุออก · Attachment มีทั้งไฟล์ของ PO ค้างรับ และหมดอายุ และ Dashboard ที่รวมกัน"
ตอบคำถาม: ส่วนหมดอายุใช้ **บริษัท + หมวดตามแท็บ PO · ทุกที่เก็บ · หมดอายุแล้ว (ปีนี้) + ใกล้หมด (≤warn_days)** · ผู้รับ = ชุดเดิมของ PO ค้างรับ
"""
from __future__ import annotations

from datetime import datetime

FOOTERS = ("<p style='color:#6b7280;font-size:12px'>อีเมลนี้สร้างอัตโนมัติจากระบบ Auto Approve Odoo — ตอบกลับได้ที่ผู้ส่ง</p>",
           "<p style='color:#6b7280;font-size:12px'>อีเมลนี้สร้างอัตโนมัติจากระบบ Auto Approve Odoo (อ่านข้อมูลอย่างเดียว) — ตอบกลับได้ที่ผู้ส่ง</p>")
SECTION = ("<div style='margin:{top}px 0 6px;padding:8px 12px;background:#1f4e78;color:#fff;font-size:15px;font-weight:700;"
           "border-radius:6px'>{title}</div>")


def _strip_footer(h: str) -> str:
    for f in FOOTERS:
        h = h.replace(f, "")
    return h


def build(po: dict, ex: dict, year: int | None = None) -> dict:
    """po = Mailer.build_po_dates_summary(...) · ex = expiry_report.build_mail(...) → {subject, html, stats}"""
    now = datetime.now()
    ps, xs = po.get("stats", {}), ex.get("stats", {})
    html = (SECTION.format(top=0, title="📦 ส่วนที่ 1 — PO ค้างรับ") + _strip_footer(po.get("html", ""))
            + SECTION.format(top=22, title="⏳ ส่วนที่ 2 — วันหมดอายุของสต็อก") + _strip_footer(ex.get("html", ""))
            + "<p style='color:#6b7280;font-size:12px;margin-top:16px'>📎 ไฟล์แนบ: Excel PO ค้างรับ · Excel วันหมดอายุ · Dashboard (.html เปิดในเบราว์เซอร์ มี 2 แท็บ)"
              "<br>อีเมลนี้สร้างอัตโนมัติจากระบบ Auto Approve Odoo (อ่านข้อมูลอย่างเดียว) — ตอบกลับได้ที่ผู้ส่ง</p>")
    subject = (f"[สรุป PO ค้างรับ + วันหมดอายุ{f' ปี {year}' if year else ''}] "
               f"PO ค้าง {ps.get('pos', 0):,} PO · {float(ps.get('value') or 0):,.0f} ฿"
               + (f" (เกินกำหนด {ps.get('late_pos', 0):,} PO)" if ps.get("late_pos") else "")
               + f" | หมดอายุ {xs.get('expired', 0):,} lot"
               + (f" · {float(xs.get('value') or 0):,.0f} ฿" if xs.get("value") else "")
               + f" — {now:%d/%m/%Y}")
    return {"subject": subject, "html": html, "stats": {"po": ps, "ex": xs}}
