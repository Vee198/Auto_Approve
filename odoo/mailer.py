"""
ส่งอีเมล/ถามคำถามผ่าน Odoo เอง (mail server ของ Odoo) — ไม่ต้องตั้ง SMTP/Outlook
  - summary : สร้าง mail.mail แล้วสั่งส่ง (อีเมลสรุปหลัง approve)
  - ask     : message_post ลง chatter ของ PR/PO พร้อม tag ผู้รับ → Odoo ส่งอีเมลแจ้งให้ และคำตอบกลับมาอยู่ในใบนั้น
  - threads : ดึงคำถาม/คำตอบล่าสุดของแต่ละใบมาแสดงในหน้า Review
"""
from __future__ import annotations

import base64
import html
import re
from collections import defaultdict
from datetime import datetime

from .rpc import OdooError, OdooRPC

ASK_MARK = "[Auto Approve ❓]"   # ใส่หน้า body ของคำถาม เพื่อแยกจาก comment ทั่วไป
REJECT_MARK = "[Auto Approve ✖]"   # ป้ายนำหน้าข้อความ "ตีกลับ" ใน chatter — คู่กับ ASK_MARK


def _short_co(name: str) -> str:
    return re.sub(r"\s*Co\.,?\s*Ltd\.?$", "", name, flags=re.I).strip()


def _strip(s: str | bool, n: int = 300) -> str:
    if not s:
        return ""
    t = re.sub(r"<[^>]+>", " ", str(s)).replace("&nbsp;", " ")
    t = html.unescape(re.sub(r"\s+", " ", t)).strip()
    return t[:n] + ("…" if len(t) > n else "")


class Mailer:
    def __init__(self, rpc: OdooRPC, my_partner_id: int, my_email: str, my_name: str):
        self.rpc = rpc
        self.me = my_partner_id
        self.my_email = my_email
        self.my_name = my_name
        self._partner_cache: dict[str, int] = {}

    # ------------------------------------------------------------ partners
    async def partner_ids(self, emails: list[str]) -> list[int]:
        need = [e for e in emails if e and e not in self._partner_cache]
        if need:
            rows = await self.rpc.search_read("res.partner", [["email", "in", need]], ["email"], limit=100)
            for r in rows:
                self._partner_cache[(r["email"] or "").lower()] = r["id"]
        missing = [e for e in emails if e.lower() not in self._partner_cache]
        if missing:
            raise OdooError(f"ไม่พบ partner ใน Odoo สำหรับอีเมล: {missing}")
        return [self._partner_cache[e.lower()] for e in emails]

    # ------------------------------------------------------------ summary
    @staticmethod
    def build_summary(results: list[dict], docs_by_key: dict[tuple, dict]) -> dict:
        """
        results  : ผลจาก Executor.approve_many
        docs_by_key : {(model, id): doc dict จาก collector} ใช้เติม vendor/ยอด/บริษัท
        คืน {"subject", "html", "text", "stats"}
        """
        ok = [r for r in results if r.get("ok")]
        failed = [r for r in results if not r.get("ok")]
        by_co: dict[str, dict] = defaultdict(lambda: {"po": [], "pr": [], "so": [], "po_total": 0.0, "so_total": 0.0})
        for r in ok:
            d = docs_by_key.get((r["model"], int(r["id"])), {})
            co = d.get("company") or "-"
            if r["model"] == "purchase.order":
                by_co[co]["po"].append(d | {"name": r["name"]})
                by_co[co]["po_total"] += float(d.get("amount") or 0)
            elif r["model"] == "sale.order":
                by_co[co]["so"].append(d | {"name": r["name"]})
                by_co[co]["so_total"] += float(d.get("amount") or 0)
            else:
                by_co[co]["pr"].append(d | {"name": r["name"]})
        now = datetime.now()
        n_po = sum(len(v["po"]) for v in by_co.values())
        n_pr = sum(len(v["pr"]) for v in by_co.values())
        n_so = sum(len(v["so"]) for v in by_co.values())
        grand = sum(v["po_total"] for v in by_co.values())
        so_grand = sum(v["so_total"] for v in by_co.values())
        fmt = lambda x: f"{x:,.2f}"  # noqa: E731

        parts = [f"<p>Summary of documents approved via Auto Approve Odoo on {now:%d/%m/%Y %H:%M}</p>"]
        for co, v in by_co.items():
            parts.append(f"<h3 style='margin:14px 0 4px'>{html.escape(co)}</h3>")
            if v["po"]:
                parts.append("<b>Purchase Order</b> (Confirm)<table border='1' cellpadding='4' cellspacing='0' "
                             "style='border-collapse:collapse;font-size:13px'><tr><th>No.</th><th>Vendor</th>"
                             "<th>Buyer</th><th>Items</th><th style='text-align:right'>Total (฿)</th></tr>")
                for d in v["po"]:
                    items = "; ".join(f"{l['product']} ×{l['qty']:g}" for l in (d.get("lines") or [])[:3])
                    if len(d.get("lines") or []) > 3:
                        items += f" … (+{len(d['lines']) - 3})"
                    parts.append(f"<tr><td>{html.escape(d['name'])}</td><td>{html.escape(d.get('partner', ''))}</td>"
                                 f"<td>{html.escape(d.get('owner', ''))}</td><td>{html.escape(items)}</td>"
                                 f"<td style='text-align:right'>{fmt(float(d.get('amount') or 0))}</td></tr>")
                parts.append(f"<tr><td colspan='4' style='text-align:right'><b>PO total: {len(v['po'])}</b></td>"
                             f"<td style='text-align:right'><b>{fmt(v['po_total'])}</b></td></tr></table>")
            if v["pr"]:
                parts.append("<b>Purchase Request</b> (Approved Dept + Head)<table border='1' cellpadding='4' cellspacing='0' "
                             "style='border-collapse:collapse;font-size:13px'><tr><th>No.</th><th>Requester</th><th>Department</th><th>Items</th></tr>")
                for d in v["pr"]:
                    items = "; ".join(f"{l['product']} ×{l['qty']:g}" for l in (d.get("lines") or [])[:3])
                    dept = (d.get("department") or "").split(" / ")[-1]
                    parts.append(f"<tr><td>{html.escape(d['name'])}</td><td>{html.escape(d.get('partner', ''))}</td>"
                                 f"<td>{html.escape(dept)}</td><td>{html.escape(items)}</td></tr>")
                parts.append(f"<tr><td colspan='4'><b>PR total: {len(v['pr'])}</b></td></tr></table>")
            if v["so"]:
                parts.append("<b>Sale Order</b> (Confirm)<table border='1' cellpadding='4' cellspacing='0' "
                             "style='border-collapse:collapse;font-size:13px'><tr><th>No.</th><th>Customer</th>"
                             "<th>Salesperson</th><th>Items</th><th style='text-align:right'>Total (฿)</th></tr>")
                for d in v["so"]:
                    items = "; ".join(f"{l['product']} ×{l['qty']:g}" for l in (d.get("lines") or [])[:3])
                    if len(d.get("lines") or []) > 3:
                        items += f" … (+{len(d['lines']) - 3})"
                    parts.append(f"<tr><td>{html.escape(d['name'])}</td><td>{html.escape(d.get('partner', ''))}</td>"
                                 f"<td>{html.escape(d.get('owner', ''))}</td><td>{html.escape(items)}</td>"
                                 f"<td style='text-align:right'>{fmt(float(d.get('amount') or 0))}</td></tr>")
                parts.append(f"<tr><td colspan='4' style='text-align:right'><b>SO total: {len(v['so'])}</b></td>"
                             f"<td style='text-align:right'><b>{fmt(v['so_total'])}</b></td></tr></table>")
        if len(by_co) > 1:
            parts.append(f"<p><b>All companies: PO {n_po} = {fmt(grand)} ฿, PR {n_pr}"
                         + (f", SO {n_so} = {fmt(so_grand)} ฿" if n_so else "") + "</b></p>")
        if failed:
            parts.append("<p style='color:#b45309'><b>Failed / skipped:</b> " +
                         ", ".join(f"{html.escape(r['name'])} ({r['steps'][-1]['result'] if r.get('steps') else '-'})" for r in failed) + "</p>")
        parts.append("<p style='color:#6b7280;font-size:12px'>This email was generated automatically by the Auto Approve Odoo system — reply to the sender.</p>")

        co_short = ", ".join(f"{_short_co(co)} PO {len(v['po'])}/PR {len(v['pr'])}"
                             + (f"/SO {len(v['so'])}" if v["so"] else "") for co, v in by_co.items())
        subject = (f"[Approved] PO {n_po} ({fmt(grand)} ฿) / PR {n_pr}"
                   + (f" / SO {n_so} ({fmt(so_grand)} ฿)" if n_so else "")
                   + f" — {now:%d/%m/%Y %H:%M} — {co_short}")
        return {"subject": subject, "html": "".join(parts),
                "stats": {"po": n_po, "pr": n_pr, "so": n_so, "total": round(grand, 2),
                          "so_total": round(so_grand, 2), "companies": list(by_co)}}

    @staticmethod
    def build_daily(records: list[dict], day: str, user_name: str = "") -> dict:
        """
        สรุปรายวันจากประวัติ (logs/history.jsonl) — records = ผลจาก History.load(date_from=day, date_to=day)
        คืน {"subject", "html", "stats"} · ยอดเงินเฉพาะ PO (PR ไม่มีราคาในระบบ)
        """
        ok = [r for r in records if r.get("result") == "ok"]
        failed = [r for r in records if r.get("result") != "ok"]
        by_co: dict[str, dict] = defaultdict(lambda: {"po": [], "pr": [], "so": [], "rej": [], "po_total": 0.0, "so_total": 0.0})
        for r in ok:
            co = r.get("company") or "-"
            if r.get("action") == "reject":
                by_co[co]["rej"].append(r)      # ตีกลับ — แยกตารางของตัวเอง ห้ามเอาไปรวมกับยอดที่อนุมัติ
                continue
            if r.get("kind") == "PO":
                by_co[co]["po"].append(r)
                by_co[co]["po_total"] += float(r.get("amount") or 0)
            elif r.get("kind") == "SO":
                by_co[co]["so"].append(r)
                by_co[co]["so_total"] += float(r.get("amount") or 0)
            else:
                by_co[co]["pr"].append(r)
        n_po = sum(len(v["po"]) for v in by_co.values())
        n_pr = sum(len(v["pr"]) for v in by_co.values())
        n_so = sum(len(v["so"]) for v in by_co.values())
        n_rej = sum(len(v["rej"]) for v in by_co.values())
        grand = sum(v["po_total"] for v in by_co.values())
        so_grand = sum(v["so_total"] for v in by_co.values())
        fmt = lambda x: f"{x:,.2f}"  # noqa: E731
        d_th = datetime.strptime(day, "%Y-%m-%d").strftime("%d/%m/%Y")

        parts = [f"<p>Daily approval summary for <b>{d_th}</b> (via Auto Approve Odoo, by {html.escape(user_name)})</p>",
                 "<table border='1' cellpadding='5' cellspacing='0' style='border-collapse:collapse;font-size:13px'>"
                 "<tr><th>Company</th><th>PO (docs)</th><th style='text-align:right'>PO total (฿)</th><th>PR (docs)</th>"
                 "<th>SO (docs)</th><th style='text-align:right'>SO total (฿)</th></tr>"]
        for co, v in by_co.items():
            parts.append(f"<tr><td>{html.escape(co)}</td><td style='text-align:center'>{len(v['po'])}</td>"
                         f"<td style='text-align:right'>{fmt(v['po_total'])}</td><td style='text-align:center'>{len(v['pr'])}</td>"
                         f"<td style='text-align:center'>{len(v['so'])}</td><td style='text-align:right'>{fmt(v['so_total'])}</td></tr>")
        parts.append(f"<tr><td><b>Total</b></td><td style='text-align:center'><b>{n_po}</b></td>"
                     f"<td style='text-align:right'><b>{fmt(grand)}</b></td><td style='text-align:center'><b>{n_pr}</b></td>"
                     f"<td style='text-align:center'><b>{n_so}</b></td><td style='text-align:right'><b>{fmt(so_grand)}</b></td></tr></table>")
        for co, v in by_co.items():
            parts.append(f"<h3 style='margin:14px 0 4px'>{html.escape(co)}</h3>")
            if v["po"]:
                parts.append("<b>Purchase Order</b><table border='1' cellpadding='4' cellspacing='0' style='border-collapse:collapse;font-size:12px'>"
                             "<tr><th>Time</th><th>No.</th><th>Vendor</th><th>Buyer</th><th style='text-align:right'>Total (฿)</th></tr>")
                for r in sorted(v["po"], key=lambda x: x.get("ts", "")):
                    parts.append(f"<tr><td>{r.get('ts', '')[11:16]}</td><td>{html.escape(r.get('name', ''))}</td>"
                                 f"<td>{html.escape(r.get('partner') or '')}</td><td>{html.escape(r.get('owner') or '')}</td>"
                                 f"<td style='text-align:right'>{fmt(float(r.get('amount') or 0))}</td></tr>")
                parts.append("</table>")
            if v["pr"]:
                parts.append("<b>Purchase Request</b><table border='1' cellpadding='4' cellspacing='0' style='border-collapse:collapse;font-size:12px'>"
                             "<tr><th>Time</th><th>No.</th><th>Requester</th><th>Department</th><th>Items</th></tr>")
                for r in sorted(v["pr"], key=lambda x: x.get("ts", "")):
                    items = "; ".join(f"{l.get('product')} ×{l.get('qty'):g}" for l in (r.get("lines") or [])[:3] if l.get("qty") is not None)
                    parts.append(f"<tr><td>{r.get('ts', '')[11:16]}</td><td>{html.escape(r.get('name', ''))}</td>"
                                 f"<td>{html.escape(r.get('partner') or '')}</td><td>{html.escape(r.get('owner') or '')}</td><td>{html.escape(items)}</td></tr>")
                parts.append("</table>")
            if v["so"]:
                parts.append("<b>Sale Order</b><table border='1' cellpadding='4' cellspacing='0' style='border-collapse:collapse;font-size:12px'>"
                             "<tr><th>Time</th><th>No.</th><th>Customer</th><th>Salesperson</th><th style='text-align:right'>Total (฿)</th></tr>")
                for r in sorted(v["so"], key=lambda x: x.get("ts", "")):
                    parts.append(f"<tr><td>{r.get('ts', '')[11:16]}</td><td>{html.escape(r.get('name', ''))}</td>"
                                 f"<td>{html.escape(r.get('partner') or '')}</td><td>{html.escape(r.get('owner') or '')}</td>"
                                 f"<td style='text-align:right'>{fmt(float(r.get('amount') or 0))}</td></tr>")
                parts.append("</table>")
            if v["rej"]:
                parts.append("<b>Returned (not approved)</b><table border='1' cellpadding='4' cellspacing='0' style='border-collapse:collapse;font-size:12px'>"
                             "<tr><th>Time</th><th>Type</th><th>No.</th><th>Vendor / Requester</th><th>Reason</th></tr>")
                for r in sorted(v["rej"], key=lambda x: x.get("ts", "")):
                    parts.append(f"<tr><td>{r.get('ts', '')[11:16]}</td><td>{html.escape(r.get('kind') or '')}</td>"
                                 f"<td>{html.escape(r.get('name', ''))}</td><td>{html.escape(r.get('partner') or '')}</td>"
                                 f"<td>{html.escape(str(r.get('reason') or ''))}</td></tr>")
                parts.append("</table>")
        if failed:
            parts.append("<p style='color:#b45309'><b>Failed / skipped:</b> " +
                         ", ".join(f"{html.escape(r.get('name', ''))} ({r.get('result')})" for r in failed) + "</p>")
        if not records:
            parts.append("<p>— No documents approved through the system today —</p>")
        parts.append("<p style='color:#6b7280;font-size:12px'>This email was generated automatically by the Auto Approve Odoo system — reply to the sender.</p>")
        co_short = ", ".join(f"{_short_co(co)} PO {len(v['po'])}/PR {len(v['pr'])}" for co, v in by_co.items()) or "no documents"
        subject = (f"[Daily Approve] {d_th} — PO {n_po} ({fmt(grand)} ฿) / PR {n_pr}"
                   + (f" · Returned {n_rej}" if n_rej else "")
                   + (f" / SO {n_so} ({fmt(so_grand)} ฿)" if n_so else "") + f" — {co_short}")
        return {"subject": subject, "html": "".join(parts),
                "stats": {"po": n_po, "pr": n_pr, "so": n_so, "rejected": n_rej, "total": round(grand, 2),
                          "so_total": round(so_grand, 2), "failed": len(failed), "companies": list(by_co)}}

    # ------------------------------------------------------------ po dates (PO ค้างรับ)
    @staticmethod
    def build_po_dates_summary(rows: list[dict], year: int | None = None, stale_days: int = 90) -> dict:
        """
        สรุปอีเมล "PO ค้างรับ" จาก po_dates.fetch_outstanding_po_lines() (state=purchase, ใบรับยังไม่ Done ครบ — แก้ 15/10/2026)
        4/11/2026 รอบ 4: เนื้ออีเมลมีแต่ "สรุปภาพรวม" (การ์ด + กราฟแท่งแนวตั้ง 2 อัน: มูลค่า / จำนวน PO แยกช่วงอายุ)
        ไม่มีตารางรายบรรทัดแล้ว — รายละเอียดอยู่ในไฟล์ Excel แนบ (po_dates.build_po_report) · นับเป็น "จำนวน PO" ไม่ใช่บรรทัด
        year: ปีของ PO ที่กรองมา (แสดงในหัวข้อ/เนื้ออีเมลให้ผู้รับรู้ขอบเขต) — None = ทุกปี
        คืน {"subject", "html", "stats": {lines, late, late_gt3, value, pos, late_pos, late_gt3_pos}}
        """
        now = datetime.now()
        late_rows = [r for r in rows if r.get("late")]
        gt3_rows = [r for r in late_rows if -(r.get("days") or 0) > 3]
        n_late_gt3 = len(gt3_rows)
        pos = len({r.get("po") for r in rows})
        late_pos = len({r.get("po") for r in late_rows})
        gt3_pos = len({r.get("po") for r in gt3_rows})
        value = round(sum(float(r.get("value") or 0) for r in rows), 2)
        scope = f"POs of year {year}" if year else "POs of all years"
        from .po_dates import stale_stats
        stale = stale_stats(rows, stale_days)

        parts = [f"<p>Status of outstanding POs (goods not yet received) — <b>{scope}</b> · data as of {now:%d/%m/%Y %H:%M}"
                 f" — {pos} POs in total"
                 + (f", {late_pos} POs overdue" if late_rows else "")
                 + "<br><span style='color:#6b7280'>Line-level details are in the Excel file attached to this email</span></p>"]
        if not rows:
            parts.append("<p>— No outstanding POs right now —</p>")
        else:
            parts.append(Mailer.po_aging_html(rows))
            parts.append(Mailer.stale_note_html(stale, stale_days))   # 14/11/2026: remark + ตัวเลข PO เกิน N วัน ให้ผู้บริหารเห็นปัญหา PO ยกเลิกแล้วแต่ไม่ลบ
        parts.append("<p style='color:#6b7280;font-size:12px'>This email was generated automatically by the Auto Approve Odoo system — reply to the sender.</p>")

        subject = (f"[Outstanding POs{f' {year}' if year else ''}] {pos} POs"
                   + (f" · {value:,.0f} ฿" if rows else "")
                   + (f" — {late_pos} overdue ({gt3_pos} over 3 days)" if late_rows else " — none overdue")
                   + f" — {now:%d/%m/%Y}")
        return {"subject": subject, "html": "".join(parts),
                "stats": {"lines": len(rows), "late": len(late_rows), "late_gt3": n_late_gt3, "value": value,
                          "pos": pos, "late_pos": late_pos, "late_gt3_pos": gt3_pos, "stale": stale}}

    # Remark ท้ายสรุป PO ค้างรับ (เจ้าของสั่ง 14/11/2026: สั้น สุภาพ ไม่จิก แต่ให้ผู้บริหารรู้ปัญหา) — แก้ข้อความที่นี่ที่เดียว
    @staticmethod
    def stale_note_html(stale: dict | None = None, days: int = 90) -> str:
        """กล่อง Remark ท้ายสรุป PO ค้างรับ + (ถ้ามี) ตัวเลข PO ที่เกินกำหนด > days วัน — table+bgcolor (Outlook-safe)"""
        fig = ""
        if stale and stale.get("pos"):
            fig = (f"<br><b>More than {days} days past the promised delivery date: {stale['pos']:,} POs · {stale['value']:,.0f} ฿ "
                   f"({stale['pct']:g}% of the outstanding value above)</b> — the most likely candidates. "
                   "The attached Excel lists them by buyer (sheet &ldquo;Stale candidates&rdquo;).")
        return (
            "<table cellpadding='0' cellspacing='0' width='100%' style='margin:14px 0 4px'><tr>"
            "<td bgcolor='#fef3c7' style='background:#fef3c7;border:1px solid #fde68a;padding:10px 12px;font-size:13px;color:#78350f'>"
            "<b>Remark:</b> Some POs that have been outstanding for a long time may actually have been cancelled but not removed "
            "(cancelled / deleted) in the system. These stale records inflate the outstanding figures above and may lead to "
            "inaccurate planning decisions. We kindly ask the teams concerned to review and clear them in the system. "
            "If you have any questions, please contact <b>DPM Team &ndash; Veerachai</b>."
            + fig + "</td></tr></table>")

    # ช่วงอายุสำหรับอีเมล (4/11/2026 — เจ้าของ: "ส่งสรุปว่า PO ค้างเท่าไร เป็น Bar chart แยก Aging 0-30, 31-60, 60+")
    # นับจากวันนัดส่ง (eta) เทียบวันนี้ · หยาบกว่ากล่องในแท็บ (7 ช่วง) ตั้งใจให้อ่านในอีเมลง่าย
    PO_EMAIL_BUCKETS = [
        ("Not yet due", "#16a34a", lambda d: d is not None and d >= 0),
        ("Overdue 0–30 days", "#f59e0b", lambda d: d is not None and 0 < -d <= 30),
        ("Overdue 31–60 days", "#ea580c", lambda d: d is not None and 30 < -d <= 60),
        ("Overdue 60+ days", "#dc2626", lambda d: d is not None and -d > 60),
        ("No due date", "#9ca3af", lambda d: d is None),
    ]

    @staticmethod
    def _vbar_chart(title: str, items: list[tuple[str, str, float]], fmt, height: int = 150) -> str:
        """กราฟแท่งแนวตั้ง (แกน X = ช่วงอายุ, แกน Y = ค่า) — <table> + td height(px)/bgcolor ล้วน ไม่ใช้ JS/SVG/รูป
        (Outlook ไม่รับ CSS height บน div แต่รับ height attribute ของ td) · แท่งชิดขอบล่างด้วย valign=bottom
        items = [(ป้าย, สี, ค่า)] · fmt(ค่า) → ข้อความเหนือแท่ง"""
        vmax = max([v for _, _, v in items] + [0]) or 1
        w = 84
        tops, bars, labs = [], [], []
        for label, color, v in items:
            h = max(int(round(height * v / vmax)), 2) if v > 0 else 0
            bar = (f"<table align='center' cellpadding='0' cellspacing='0'><tr>"
                   f"<td width='46' height='{h}' bgcolor='{color}' style='background:{color};font-size:0;line-height:0'>&nbsp;</td>"
                   f"</tr></table>") if h else ""
            bars.append(f"<td width='{w}' align='center' valign='bottom' height='{height + 20}' style='padding:0 4px'>"
                        f"<div style='font-size:12px;font-weight:700;color:#111827;padding-bottom:3px'>{fmt(v)}</div>{bar}</td>")
            labs.append(f"<td width='{w}' align='center' valign='top' style='padding:5px 4px;font-size:11px;color:#374151'>{label}</td>")
        n = len(items)
        return (f"<p style='margin:14px 0 4px'><b>{title}</b></p>"
                "<table cellpadding='0' cellspacing='0' style='border-collapse:collapse;font-size:12px'>"
                f"<tr>{''.join(bars)}</tr>"
                f"<tr><td colspan='{n}' height='1' bgcolor='#9ca3af' style='background:#9ca3af;font-size:0;line-height:0'></td></tr>"
                f"<tr>{''.join(labs)}</tr></table>")

    @staticmethod
    def po_aging_html(rows: list[dict]) -> str:
        """สรุปยอด + กราฟแท่งแนวตั้ง 2 อัน แยกช่วงอายุ (มูลค่า ฿ / จำนวน PO) — ทำด้วย <table> + bgcolor ล้วน
        (อีเมลไม่รัน JS/SVG ได้ไม่ทุกโปรแกรม · Outlook แสดง td height/bgcolor ได้ทั้ง Outlook / Gmail / มือถือ)"""
        total_v = sum(float(r.get("value") or 0) for r in rows)
        late = [r for r in rows if r.get("days") is not None and r["days"] < 0]
        late_v = sum(float(r.get("value") or 0) for r in late)
        bk = []
        for label, color, fn in Mailer.PO_EMAIL_BUCKETS:
            rs = [r for r in rows if fn(r.get("days"))]
            bk.append((label, color, len({r.get("po") for r in rs}), sum(float(r.get("value") or 0) for r in rs)))
        cards = (
            "<table cellpadding='0' cellspacing='0' style='margin:8px 0 4px'><tr>"
            + "".join(
                f"<td style='padding:10px 16px;border:1px solid #e5e7eb;border-radius:6px;background:#f9fafb'>"
                f"<div style='font-size:12px;color:#6b7280'>{t}</div>"
                f"<div style='font-size:20px;font-weight:700;color:{col}'>{v:,.0f} ฿</div>"
                f"<div style='font-size:12px;color:#6b7280'>{n}</div></td><td width='10'></td>"
                for t, col, v, n in [
                    ("Total outstanding PO value", "#1d4ed8", total_v, f"{len({r.get('po') for r in rows})} PO"),
                    ("Overdue", "#dc2626", late_v, f"{len({r.get('po') for r in late})} PO"),
                ])
            + "</tr></table>")
        chart_v = Mailer._vbar_chart("Outstanding PO value (฿) by aging", [(l, c, v) for l, c, _n, v in bk], lambda v: f"{v:,.0f}")
        chart_n = Mailer._vbar_chart("Outstanding PO count by aging", [(l, c, n) for l, c, n, _v in bk], lambda v: f"{int(v):,}")
        note = ("<p style='color:#6b7280;font-size:12px;margin:8px 0 0'>Aging is counted from the promised delivery date versus today · value = unit purchase price on the PO (excl. VAT, converted to THB) × quantity still outstanding"
                " · A PO whose products fall in different buckets is counted in every bucket it has · expenses/services (EX/OSX), lines without a product code and partially received backorders are excluded (per the tab filters)</p>")
        return "<p style='margin:12px 0 4px'><b>Overview</b></p>" + cards + chart_v + chart_n + note

    # ------------------------------------------------------------ expiry (⏳ วันหมดอายุ)
    @staticmethod
    def build_expiry_summary(rows: list[dict], warn_days: int = 90, watch_days: int = 180, scope: str = "",
                             max_rows: int = 400) -> dict:
        """
        สรุปอีเมล "วันหมดอายุ" จาก expiry.fetch_expiry_rows() ที่ผ่าน filter_rows() แล้ว
        แสดง 2 ส่วน: "หมดอายุแล้ว" (แถวสีแดง ตัวหนา) และ "ใกล้หมดอายุ ≤ warn_days วัน" (ส้ม) · แถว "เฝ้าระวัง"/ปกติ
        นับในหัวอีเมลแต่ไม่ลงตาราง (กันอีเมลยาวเป็นหมื่นบรรทัด) · ถ้ายังเกิน max_rows จะตัดแล้วบอกจำนวนที่ตัด
        คืน {"subject", "html", "stats": {rows, expired, soon, watch, ok, shown, truncated}}
        """
        now = datetime.now()
        expired = [r for r in rows if r.get("status") == "expired"]
        soon = [r for r in rows if r.get("status") == "soon"]
        n_watch = sum(1 for r in rows if r.get("status") == "watch")
        n_ok = len(rows) - len(expired) - len(soon) - n_watch
        def _uom_brief(rs: list[dict], top: int = 3) -> str:
            """แจกแจงจำนวนตามหน่วยนับ — SLC ใช้หลายหน่วย (Shot/Unit/pc/g/ml/Pack of N) ห้ามบวกรวมกันเป็น "ชิ้น" """
            agg: dict[str, float] = {}
            for r in rs:
                agg[r.get("uom") or "?"] = agg.get(r.get("uom") or "?", 0.0) + float(r.get("qty") or 0)
            items = sorted(agg.items(), key=lambda kv: -kv[1])
            txt = " · ".join(f"{v:g} {html.escape(u)}" for u, v in items[:top])
            return txt + (f" · {len(items) - top} more units" if len(items) > top else "")

        kinds = {"warehouse": "Central warehouse", "branch": "Branches / treatment rooms", "quarantine": "Return / destroy holding area"}
        bk: dict[str, int] = {}
        for r in rows:
            bk[r.get("loc_kind") or "branch"] = bk.get(r.get("loc_kind") or "branch", 0) + 1
        kind_line = " · ".join(f"{lbl} {bk[k]}" for k, lbl in kinds.items() if bk.get(k))
        # เตือนคนกดส่ง: ถ้ามีของที่พักรอทำลาย/ของสาขาปนอยู่ อย่าเพิ่งส่งไปหาจัดซื้อทั้งก้อน
        warn = ""
        if bk.get("quarantine") or bk.get("branch"):
            warn = ("<p style='background:#fef3c7;border:1px solid #fde68a;padding:8px;border-radius:6px;font-size:13px'>"
                    "⚠️ Not all of these items are in the central warehouse — "
                    + html.escape(kind_line)
                    + "<br>Items in the <b>return/destroy holding area</b> and items held by <b>branches</b> are not a purchasing task. "
                      "To send this to purchasing, filter \"Location type = central warehouse\" in the ⏳ Expiry tab first</p>")

        # แยกตามหมวด (Prefix รหัส Odoo) เฉพาะแถวที่หมดอายุ/ใกล้หมด + จำนวนแถว Warranty Expire (สินค้า TIP)
        cat_n: dict[str, int] = {}
        for r in expired + soon:
            cat_n[r.get("category") or "OTHER"] = cat_n.get(r.get("category") or "OTHER", 0) + 1
        cat_line = " · ".join(f"{k} {v}" for k, v in sorted(cat_n.items(), key=lambda kv: -kv[1]))
        n_war = sum(1 for r in expired + soon if r.get("warranty"))
        parts = [f"<p>Stock on hand by lot and expiry date{(' — <b>' + html.escape(scope) + '</b>') if scope else ''}"
                 f" · data as of {now:%d/%m/%Y %H:%M} (Odoo Inventory › Stock on hand)<br>"
                 f"<b style='color:#dc2626'>Expired: {len(expired)} items ({_uom_brief(expired)})</b> · "
                 f"<b style='color:#d97706'>Expiring soon (≤{warn_days} days): {len(soon)} items ({_uom_brief(soon)})</b> · "
                 f"Watch (≤{watch_days} days): {n_watch} items" + (f" · OK: {n_ok} items" if n_ok else "")
                 + (f"<br>Location type: {html.escape(kind_line)}" if kind_line else "")
                 + (f"<br>By category (expired + expiring soon): {html.escape(cat_line)}" if cat_line else "")
                 + (f"<br><span style='color:#7c3aed'>{n_war} rows are TIP products — their date is the Warranty Expire date, not a product expiry date</span>" if n_war else "")
                 + "</p>", warn]

        def _table(title: str, rs: list[dict], color: str, budget: int) -> int:
            if not rs:
                parts.append(f"<p><b>{title}</b>: none 🎉</p>")
                return 0
            shown = rs[:budget]
            parts.append(f"<p><b style='color:{color}'>{title} — {len(rs)} items</b></p>"
                         "<table border='1' cellpadding='4' cellspacing='0' style='border-collapse:collapse;font-size:13px'>"
                         "<tr><th>Product</th><th>Code</th><th>Category</th><th>Lot</th><th>Location</th><th>Company</th>"
                         "<th style='text-align:right'>Qty</th><th>UoM</th><th>Expiry date</th><th>Days left</th></tr>")
            for r in shown:
                d = r.get("days")
                cell = "" if d is None else (f"<b style='color:#dc2626'>-{-d}</b>" if d < 0 else (f"<b style='color:#d97706'>{d}</b>" if d <= warn_days else str(d)))
                wtag = (" <span style='color:#7c3aed;font-size:11px'>[Warranty Expire]</span>" if r.get("warranty") else "")   # TIP = วันหมดประกัน
                parts.append(f"<tr><td>{html.escape(r.get('product') or '')}{wtag}</td>"
                             f"<td>{html.escape(r.get('product_code') or r.get('code') or '')}</td>"
                             f"<td>{html.escape(r.get('category') or '-')}</td>"
                             f"<td>{html.escape(str(r.get('lot') or ''))}</td><td>{html.escape(r.get('location') or '')}"
                             f"<br><span style='color:#6b7280;font-size:11px'>{html.escape(kinds.get(r.get('loc_kind') or 'branch', ''))}</span></td>"
                             f"<td>{html.escape(_short_co(r.get('company') or ''))}</td>"
                             f"<td style='text-align:right'>{float(r.get('qty') or 0):g}</td>"
                             f"<td>{html.escape(r.get('uom') or '')}</td>"
                             f"<td>{html.escape(r.get('exp') or '-')}</td><td style='text-align:center'>{cell}</td></tr>")
            parts.append("</table>")
            if len(rs) > budget:
                parts.append(f"<p style='color:#6b7280;font-size:12px'>… showing {budget} of {len(rs)} items (see the rest in the Excel export from the ⏳ Expiry tab)</p>")
            return len(shown)

        shown = _table("Expired", expired, "#dc2626", max_rows)
        shown += _table(f"Expiring soon (≤{warn_days} days)", soon, "#d97706", max(0, max_rows - shown))
        parts.append("<p style='color:#6b7280;font-size:12px'>This email was generated automatically by the Auto Approve Odoo system (read-only) — reply to the sender.</p>")
        subject = (f"[Expiry{(' ' + scope) if scope else ''}] Expired {len(expired)} · Expiring ≤{warn_days} days {len(soon)}"
                   f" — {now:%d/%m/%Y}")
        return {"subject": subject, "html": "".join(parts),
                "stats": {"rows": len(rows), "expired": len(expired), "soon": len(soon), "watch": n_watch, "ok": n_ok,
                          "shown": shown, "truncated": max(0, len(expired) + len(soon) - shown)}}

    async def send_mail(self, subject: str, body_html: str, to: list[str], cc: list[str] | None = None,
                        attachments: list[tuple[str, bytes, str]] | None = None) -> dict:
        """สร้าง mail.mail แล้วสั่งส่งทันที คืน {id, state}
        attachments = [(ชื่อไฟล์, bytes, mimetype)] → สร้าง ir.attachment (แบบเดียวกับตัวแนบของ composer) แล้วผูกกับ mail.mail (4/11/2026)"""
        att_ids: list[int] = []
        for name, data, mime in attachments or []:
            att_ids.append(await self.rpc.call("ir.attachment", "create", [{
                "name": name, "datas": base64.b64encode(data).decode("ascii"), "mimetype": mime,
                "res_model": "mail.compose.message", "res_id": 0, "type": "binary"}]))
        vals = {
            "subject": subject,
            "body_html": body_html,
            "email_to": ", ".join(to),
            "email_cc": ", ".join(cc or []),
            "reply_to": self.my_email,
            "author_id": self.me,
            "auto_delete": False,
        }
        if att_ids:
            vals["attachment_ids"] = [(6, 0, att_ids)]
        mail_id = await self.rpc.call("mail.mail", "create", [vals])
        try:
            await self.rpc.call("mail.mail", "send", [[mail_id]], {"raise_exception": True})
        except OdooError as e:
            raise OdooError(f"Odoo ส่งอีเมลไม่สำเร็จ: {e}") from e
        st = (await self.rpc.read("mail.mail", [mail_id], ["state", "failure_reason"]))[0]
        if st["state"] != "sent":
            raise OdooError(f"mail.mail #{mail_id} state={st['state']} {st.get('failure_reason') or ''}")
        return {"id": mail_id, "state": st["state"]}

    # ------------------------------------------------------------ ask
    async def ask(self, model: str, rec_id: int, question: str, to_emails: list[str]) -> dict:
        """โพสต์คำถามลง chatter ของใบนั้น + tag ผู้รับ (Odoo ส่งอีเมลแจ้งเอง)"""
        pids = await self.partner_ids(to_emails)
        body = f"<p><b>{ASK_MARK} คำถามจาก {html.escape(self.my_name)}</b></p><p>{html.escape(question).replace(chr(10), '<br>')}</p>" \
               f"<p style='color:#6b7280'>ตอบกลับในใบนี้ได้เลย (กด Send message) แล้วผมจะ approve ต่อครับ</p>"
        msg_id = await self.rpc.call(model, "message_post", [[rec_id]], {
            "body": body, "partner_ids": pids, "message_type": "comment",
            "subtype_xmlid": "mail.mt_comment"})
        return {"message_id": msg_id, "partners": pids}

    async def post_reject(self, model: str, rec_id: int, reason: str, to_emails: list[str] | None = None) -> dict:
        """โพสต์เหตุผลที่ตีกลับลง chatter ของใบนั้น + tag ทีม (Odoo ส่งอีเมลแจ้งคนขอเอง) — เจ้าของเลือกไว้ 19/09/2026
        ใช้ทางเดียวกับปุ่ม "❓ ถาม" ที่ใช้งานได้ดีอยู่แล้ว · ล้มเหลวไม่ทำให้การตีกลับเป็นโมฆะ (ตีกลับไปแล้วใน Odoo)"""
        pids = await self.partner_ids(to_emails or [])
        body = (f"<p><b>{REJECT_MARK} ตีกลับโดย {html.escape(self.my_name)}</b></p>"
                f"<p>{html.escape(reason).replace(chr(10), '<br>')}</p>"
                f"<p style='color:#6b7280'>แก้ไขตามนี้แล้วส่งกลับมาใหม่ได้ครับ</p>")
        msg_id = await self.rpc.call(model, "message_post", [[rec_id]], {
            "body": body, "partner_ids": pids, "message_type": "comment",
            "subtype_xmlid": "mail.mt_comment"})
        return {"message_id": msg_id, "partners": pids}

    async def threads(self, model: str, ids: list[int]) -> dict[int, dict]:
        """คืน {res_id: {asked: {...}|None, answered: {...}|None, unread_count}} จากข้อความ comment/email ในใบ"""
        if not ids:
            return {}
        msgs = await self.rpc.search_read(
            "mail.message",
            [["model", "=", model], ["res_id", "in", ids], ["message_type", "in", ["comment", "email"]]],
            ["res_id", "body", "author_id", "date"], limit=5000, order="date asc")
        out: dict[int, dict] = {}
        for m in msgs:
            rid = m["res_id"]
            t = out.setdefault(rid, {"asked": None, "answered": None, "replies": 0})
            author_id = (m.get("author_id") or [0, ""])[0]
            author = (m.get("author_id") or [0, ""])[1]
            body = _strip(m.get("body"))
            if author_id == self.me and ASK_MARK in (m.get("body") or ""):
                t["asked"] = {"date": m["date"], "text": body.replace(ASK_MARK, "").strip()}
                t["answered"] = None
                t["replies"] = 0
            elif t["asked"] and author_id != self.me and m["date"] >= t["asked"]["date"]:
                t["answered"] = {"date": m["date"], "by": author, "text": body}
                t["replies"] += 1
        return out
