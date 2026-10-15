"""
ส่งอีเมล/ถามคำถามผ่าน Odoo เอง (mail server ของ Odoo) — ไม่ต้องตั้ง SMTP/Outlook
  - summary : สร้าง mail.mail แล้วสั่งส่ง (อีเมลสรุปหลัง approve)
  - ask     : message_post ลง chatter ของ PR/PO พร้อม tag ผู้รับ → Odoo ส่งอีเมลแจ้งให้ และคำตอบกลับมาอยู่ในใบนั้น
  - threads : ดึงคำถาม/คำตอบล่าสุดของแต่ละใบมาแสดงในหน้า Review
"""
from __future__ import annotations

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

        parts = [f"<p>สรุปรายการที่ approve ผ่าน Auto Approve Odoo เมื่อ {now:%d/%m/%Y %H:%M}</p>"]
        for co, v in by_co.items():
            parts.append(f"<h3 style='margin:14px 0 4px'>{html.escape(co)}</h3>")
            if v["po"]:
                parts.append("<b>Purchase Order</b> (Confirm)<table border='1' cellpadding='4' cellspacing='0' "
                             "style='border-collapse:collapse;font-size:13px'><tr><th>เลขที่</th><th>Vendor</th>"
                             "<th>Buyer</th><th>รายการ</th><th style='text-align:right'>ยอดรวม (฿)</th></tr>")
                for d in v["po"]:
                    items = "; ".join(f"{l['product']} ×{l['qty']:g}" for l in (d.get("lines") or [])[:3])
                    if len(d.get("lines") or []) > 3:
                        items += f" … (+{len(d['lines']) - 3})"
                    parts.append(f"<tr><td>{html.escape(d['name'])}</td><td>{html.escape(d.get('partner', ''))}</td>"
                                 f"<td>{html.escape(d.get('owner', ''))}</td><td>{html.escape(items)}</td>"
                                 f"<td style='text-align:right'>{fmt(float(d.get('amount') or 0))}</td></tr>")
                parts.append(f"<tr><td colspan='4' style='text-align:right'><b>รวม PO {len(v['po'])} ใบ</b></td>"
                             f"<td style='text-align:right'><b>{fmt(v['po_total'])}</b></td></tr></table>")
            if v["pr"]:
                parts.append("<b>Purchase Request</b> (Approved Dept + Head)<table border='1' cellpadding='4' cellspacing='0' "
                             "style='border-collapse:collapse;font-size:13px'><tr><th>เลขที่</th><th>ผู้ขอ</th><th>แผนก</th><th>รายการ</th></tr>")
                for d in v["pr"]:
                    items = "; ".join(f"{l['product']} ×{l['qty']:g}" for l in (d.get("lines") or [])[:3])
                    dept = (d.get("department") or "").split(" / ")[-1]
                    parts.append(f"<tr><td>{html.escape(d['name'])}</td><td>{html.escape(d.get('partner', ''))}</td>"
                                 f"<td>{html.escape(dept)}</td><td>{html.escape(items)}</td></tr>")
                parts.append(f"<tr><td colspan='4'><b>รวม PR {len(v['pr'])} ใบ</b></td></tr></table>")
            if v["so"]:
                parts.append("<b>Sale Order</b> (Confirm)<table border='1' cellpadding='4' cellspacing='0' "
                             "style='border-collapse:collapse;font-size:13px'><tr><th>เลขที่</th><th>ลูกค้า</th>"
                             "<th>พนักงานขาย</th><th>รายการ</th><th style='text-align:right'>ยอดรวม (฿)</th></tr>")
                for d in v["so"]:
                    items = "; ".join(f"{l['product']} ×{l['qty']:g}" for l in (d.get("lines") or [])[:3])
                    if len(d.get("lines") or []) > 3:
                        items += f" … (+{len(d['lines']) - 3})"
                    parts.append(f"<tr><td>{html.escape(d['name'])}</td><td>{html.escape(d.get('partner', ''))}</td>"
                                 f"<td>{html.escape(d.get('owner', ''))}</td><td>{html.escape(items)}</td>"
                                 f"<td style='text-align:right'>{fmt(float(d.get('amount') or 0))}</td></tr>")
                parts.append(f"<tr><td colspan='4' style='text-align:right'><b>รวม SO {len(v['so'])} ใบ</b></td>"
                             f"<td style='text-align:right'><b>{fmt(v['so_total'])}</b></td></tr></table>")
        if len(by_co) > 1:
            parts.append(f"<p><b>รวมทุกบริษัท: PO {n_po} ใบ = {fmt(grand)} ฿, PR {n_pr} ใบ"
                         + (f", SO {n_so} ใบ = {fmt(so_grand)} ฿" if n_so else "") + "</b></p>")
        if failed:
            parts.append("<p style='color:#b45309'><b>ไม่สำเร็จ / ข้าม:</b> " +
                         ", ".join(f"{html.escape(r['name'])} ({r['steps'][-1]['result'] if r.get('steps') else '-'})" for r in failed) + "</p>")
        parts.append("<p style='color:#6b7280;font-size:12px'>อีเมลนี้สร้างอัตโนมัติจากระบบ Auto Approve Odoo — ตอบกลับได้ที่ผู้ส่ง</p>")

        co_short = ", ".join(f"{_short_co(co)} PO {len(v['po'])}/PR {len(v['pr'])}"
                             + (f"/SO {len(v['so'])}" if v["so"] else "") for co, v in by_co.items())
        subject = (f"[Approved] PO {n_po} ใบ ({fmt(grand)} ฿) / PR {n_pr} ใบ"
                   + (f" / SO {n_so} ใบ ({fmt(so_grand)} ฿)" if n_so else "")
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

        parts = [f"<p>สรุปการ approve ประจำวันที่ <b>{d_th}</b> (ผ่าน Auto Approve Odoo โดย {html.escape(user_name)})</p>",
                 "<table border='1' cellpadding='5' cellspacing='0' style='border-collapse:collapse;font-size:13px'>"
                 "<tr><th>บริษัท</th><th>PO (ใบ)</th><th style='text-align:right'>ยอด PO (฿)</th><th>PR (ใบ)</th>"
                 "<th>SO (ใบ)</th><th style='text-align:right'>ยอด SO (฿)</th></tr>"]
        for co, v in by_co.items():
            parts.append(f"<tr><td>{html.escape(co)}</td><td style='text-align:center'>{len(v['po'])}</td>"
                         f"<td style='text-align:right'>{fmt(v['po_total'])}</td><td style='text-align:center'>{len(v['pr'])}</td>"
                         f"<td style='text-align:center'>{len(v['so'])}</td><td style='text-align:right'>{fmt(v['so_total'])}</td></tr>")
        parts.append(f"<tr><td><b>รวม</b></td><td style='text-align:center'><b>{n_po}</b></td>"
                     f"<td style='text-align:right'><b>{fmt(grand)}</b></td><td style='text-align:center'><b>{n_pr}</b></td>"
                     f"<td style='text-align:center'><b>{n_so}</b></td><td style='text-align:right'><b>{fmt(so_grand)}</b></td></tr></table>")
        for co, v in by_co.items():
            parts.append(f"<h3 style='margin:14px 0 4px'>{html.escape(co)}</h3>")
            if v["po"]:
                parts.append("<b>Purchase Order</b><table border='1' cellpadding='4' cellspacing='0' style='border-collapse:collapse;font-size:12px'>"
                             "<tr><th>เวลา</th><th>เลขที่</th><th>Vendor</th><th>Buyer</th><th style='text-align:right'>ยอดรวม (฿)</th></tr>")
                for r in sorted(v["po"], key=lambda x: x.get("ts", "")):
                    parts.append(f"<tr><td>{r.get('ts', '')[11:16]}</td><td>{html.escape(r.get('name', ''))}</td>"
                                 f"<td>{html.escape(r.get('partner') or '')}</td><td>{html.escape(r.get('owner') or '')}</td>"
                                 f"<td style='text-align:right'>{fmt(float(r.get('amount') or 0))}</td></tr>")
                parts.append("</table>")
            if v["pr"]:
                parts.append("<b>Purchase Request</b><table border='1' cellpadding='4' cellspacing='0' style='border-collapse:collapse;font-size:12px'>"
                             "<tr><th>เวลา</th><th>เลขที่</th><th>ผู้ขอ</th><th>แผนก</th><th>รายการ</th></tr>")
                for r in sorted(v["pr"], key=lambda x: x.get("ts", "")):
                    items = "; ".join(f"{l.get('product')} ×{l.get('qty'):g}" for l in (r.get("lines") or [])[:3] if l.get("qty") is not None)
                    parts.append(f"<tr><td>{r.get('ts', '')[11:16]}</td><td>{html.escape(r.get('name', ''))}</td>"
                                 f"<td>{html.escape(r.get('partner') or '')}</td><td>{html.escape(r.get('owner') or '')}</td><td>{html.escape(items)}</td></tr>")
                parts.append("</table>")
            if v["so"]:
                parts.append("<b>Sale Order</b><table border='1' cellpadding='4' cellspacing='0' style='border-collapse:collapse;font-size:12px'>"
                             "<tr><th>เวลา</th><th>เลขที่</th><th>ลูกค้า</th><th>พนักงานขาย</th><th style='text-align:right'>ยอดรวม (฿)</th></tr>")
                for r in sorted(v["so"], key=lambda x: x.get("ts", "")):
                    parts.append(f"<tr><td>{r.get('ts', '')[11:16]}</td><td>{html.escape(r.get('name', ''))}</td>"
                                 f"<td>{html.escape(r.get('partner') or '')}</td><td>{html.escape(r.get('owner') or '')}</td>"
                                 f"<td style='text-align:right'>{fmt(float(r.get('amount') or 0))}</td></tr>")
                parts.append("</table>")
            if v["rej"]:
                parts.append("<b>ตีกลับ (ไม่อนุมัติ)</b><table border='1' cellpadding='4' cellspacing='0' style='border-collapse:collapse;font-size:12px'>"
                             "<tr><th>เวลา</th><th>ประเภท</th><th>เลขที่</th><th>Vendor / ผู้ขอ</th><th>เหตุผล</th></tr>")
                for r in sorted(v["rej"], key=lambda x: x.get("ts", "")):
                    parts.append(f"<tr><td>{r.get('ts', '')[11:16]}</td><td>{html.escape(r.get('kind') or '')}</td>"
                                 f"<td>{html.escape(r.get('name', ''))}</td><td>{html.escape(r.get('partner') or '')}</td>"
                                 f"<td>{html.escape(str(r.get('reason') or ''))}</td></tr>")
                parts.append("</table>")
        if failed:
            parts.append("<p style='color:#b45309'><b>ไม่สำเร็จ / ข้าม:</b> " +
                         ", ".join(f"{html.escape(r.get('name', ''))} ({r.get('result')})" for r in failed) + "</p>")
        if not records:
            parts.append("<p>— วันนี้ยังไม่มีรายการที่ approve ผ่านระบบ —</p>")
        parts.append("<p style='color:#6b7280;font-size:12px'>อีเมลนี้สร้างอัตโนมัติจากระบบ Auto Approve Odoo — ตอบกลับได้ที่ผู้ส่ง</p>")
        co_short = ", ".join(f"{_short_co(co)} PO {len(v['po'])}/PR {len(v['pr'])}" for co, v in by_co.items()) or "ไม่มีรายการ"
        subject = (f"[Daily Approve] {d_th} — PO {n_po} ใบ ({fmt(grand)} ฿) / PR {n_pr} ใบ"
                   + (f" · ตีกลับ {n_rej} ใบ" if n_rej else "")
                   + (f" / SO {n_so} ใบ ({fmt(so_grand)} ฿)" if n_so else "") + f" — {co_short}")
        return {"subject": subject, "html": "".join(parts),
                "stats": {"po": n_po, "pr": n_pr, "so": n_so, "rejected": n_rej, "total": round(grand, 2),
                          "so_total": round(so_grand, 2), "failed": len(failed), "companies": list(by_co)}}

    # ------------------------------------------------------------ po dates (PO ค้างรับ)
    @staticmethod
    def build_po_dates_summary(rows: list[dict], year: int | None = None) -> dict:
        """
        สรุปอีเมล "PO ค้างรับ" จาก po_dates.fetch_outstanding_po_lines() (state=purchase, ใบรับยังไม่ Done ครบ — แก้ 15/10/2026)
        คอลัมน์ "เกินกำหนด (วัน)" ขึ้น <b> สีแดงเมื่อเกิน 3 วัน (ตามที่เจ้าของขอ 03/09/2026)
        แถวเรียงตาม eta เร็วสุดก่อนอยู่แล้ว (มาจาก fetch_outstanding_po_lines) → รายการเกินกำหนดมากสุดลอยขึ้นบน
        year: ปีของ PO ที่กรองมา (แสดงในหัวข้อ/เนื้ออีเมลให้ผู้รับรู้ขอบเขต) — None = ทุกปี
        คืน {"subject", "html", "stats": {lines, late, late_gt3}}
        """
        now = datetime.now()
        late_rows = [r for r in rows if r.get("late")]
        n_late_gt3 = sum(1 for r in late_rows if -(r.get("days") or 0) > 3)
        scope = f"PO ปี {year}" if year else "PO ทุกปี"

        parts = [f"<p>สรุปสถานะ PO ที่ยังค้างรับ (ยังไม่ได้รับของ) — <b>{scope}</b> · ข้อมูล ณ {now:%d/%m/%Y %H:%M}"
                 f" — ทั้งหมด {len(rows)} บรรทัด"
                 + (f", เกินกำหนดแล้ว {len(late_rows)} บรรทัด" if late_rows else "") + "</p>"]
        if not rows:
            parts.append("<p>— ไม่มี PO ที่ยังค้างรับตอนนี้ —</p>")
        else:
            parts.append("<table border='1' cellpadding='4' cellspacing='0' style='border-collapse:collapse;font-size:13px'>"
                         "<tr><th>เลขที่ PO</th><th>บริษัท</th><th>Vendor</th><th>สินค้า</th><th>รหัส</th>"
                         "<th style='text-align:right'>ค้างรับ</th><th>วันที่สั่ง</th><th>คาดว่าของเข้า</th><th>เกินกำหนด (วัน)</th></tr>")
            for r in rows:
                days = r.get("days")
                overdue = "" if days is None else (str(-days) if days < 0 else "0")
                bold_red = days is not None and days < 0 and -days > 3
                cell = f"<b style='color:#dc2626'>{overdue}</b>" if bold_red else overdue
                parts.append(f"<tr><td>{html.escape(r.get('po') or '')}</td><td>{html.escape(_short_co(r.get('company') or ''))}</td>"
                             f"<td>{html.escape(r.get('partner') or '')}</td><td>{html.escape(r.get('product') or '')}</td>"
                             f"<td>{html.escape(r.get('code') or '')}</td><td style='text-align:right'>{r.get('qty') or 0:g}</td>"
                             f"<td>{html.escape(r.get('order_date') or '')}</td><td>{html.escape(r.get('eta') or '-')}</td>"
                             f"<td style='text-align:center'>{cell}</td></tr>")
            parts.append("</table>")
        parts.append("<p style='color:#6b7280;font-size:12px'>อีเมลนี้สร้างอัตโนมัติจากระบบ Auto Approve Odoo — ตอบกลับได้ที่ผู้ส่ง</p>")

        subject = (f"[PO ค้างรับ{f' ปี {year}' if year else ''}] {len(rows)} บรรทัด"
                   + (f" — เกินกำหนด {len(late_rows)} ({n_late_gt3} เกิน 3 วัน)" if late_rows else " — ไม่มีเกินกำหนด")
                   + f" — {now:%d/%m/%Y}")
        return {"subject": subject, "html": "".join(parts),
                "stats": {"lines": len(rows), "late": len(late_rows), "late_gt3": n_late_gt3}}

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
            return txt + (f" · อีก {len(items) - top} หน่วย" if len(items) > top else "")

        kinds = {"warehouse": "คลังกลาง", "branch": "สาขา/ห้องทรีตเมนต์", "quarantine": "ที่พักของรอคืน/ทำลาย"}
        bk: dict[str, int] = {}
        for r in rows:
            bk[r.get("loc_kind") or "branch"] = bk.get(r.get("loc_kind") or "branch", 0) + 1
        kind_line = " · ".join(f"{lbl} {bk[k]}" for k, lbl in kinds.items() if bk.get(k))
        # เตือนคนกดส่ง: ถ้ามีของที่พักรอทำลาย/ของสาขาปนอยู่ อย่าเพิ่งส่งไปหาจัดซื้อทั้งก้อน
        warn = ""
        if bk.get("quarantine") or bk.get("branch"):
            warn = ("<p style='background:#fef3c7;border:1px solid #fde68a;padding:8px;border-radius:6px;font-size:13px'>"
                    "⚠️ รายการนี้ไม่ได้อยู่ที่คลังกลางทั้งหมด — "
                    + html.escape(kind_line)
                    + "<br>ของที่ <b>พักรอคืน/ทำลาย</b> และของที่ <b>สาขา</b> ถืออยู่ ไม่ใช่งานจัดซื้อ "
                      "ถ้าจะส่งหาจัดซื้อ ให้กรอง \"ที่เก็บ = คลังกลาง\" ในแท็บ ⏳ วันหมดอายุ ก่อนส่ง</p>")

        parts = [f"<p>สรุปสต็อกคงเหลือรายล็อตตามวันหมดอายุ{(' — <b>' + html.escape(scope) + '</b>') if scope else ''}"
                 f" · ข้อมูล ณ {now:%d/%m/%Y %H:%M} (จาก Odoo Inventory › Stock on hand)<br>"
                 f"<b style='color:#dc2626'>หมดอายุแล้ว {len(expired)} รายการ ({_uom_brief(expired)})</b> · "
                 f"<b style='color:#d97706'>ใกล้หมดอายุ (≤{warn_days} วัน) {len(soon)} รายการ ({_uom_brief(soon)})</b> · "
                 f"เฝ้าระวัง (≤{watch_days} วัน) {n_watch} รายการ" + (f" · ปกติ {n_ok} รายการ" if n_ok else "")
                 + (f"<br>ที่เก็บ: {html.escape(kind_line)}" if kind_line else "") + "</p>", warn]

        def _table(title: str, rs: list[dict], color: str, budget: int) -> int:
            if not rs:
                parts.append(f"<p><b>{title}</b>: ไม่มี 🎉</p>")
                return 0
            shown = rs[:budget]
            parts.append(f"<p><b style='color:{color}'>{title} — {len(rs)} รายการ</b></p>"
                         "<table border='1' cellpadding='4' cellspacing='0' style='border-collapse:collapse;font-size:13px'>"
                         "<tr><th>สินค้า</th><th>รหัส</th><th>Lot</th><th>Location</th><th>บริษัท</th>"
                         "<th style='text-align:right'>จำนวน</th><th>หน่วย</th><th>วันหมดอายุ</th><th>เหลือ (วัน)</th></tr>")
            for r in shown:
                d = r.get("days")
                cell = "" if d is None else (f"<b style='color:#dc2626'>-{-d}</b>" if d < 0 else (f"<b style='color:#d97706'>{d}</b>" if d <= warn_days else str(d)))
                parts.append(f"<tr><td>{html.escape(r.get('product') or '')}</td>"
                             f"<td>{html.escape(r.get('product_code') or r.get('code') or '')}</td>"
                             f"<td>{html.escape(str(r.get('lot') or ''))}</td><td>{html.escape(r.get('location') or '')}"
                             f"<br><span style='color:#6b7280;font-size:11px'>{html.escape(kinds.get(r.get('loc_kind') or 'branch', ''))}</span></td>"
                             f"<td>{html.escape(_short_co(r.get('company') or ''))}</td>"
                             f"<td style='text-align:right'>{float(r.get('qty') or 0):g}</td>"
                             f"<td>{html.escape(r.get('uom') or '')}</td>"
                             f"<td>{html.escape(r.get('exp') or '-')}</td><td style='text-align:center'>{cell}</td></tr>")
            parts.append("</table>")
            if len(rs) > budget:
                parts.append(f"<p style='color:#6b7280;font-size:12px'>… แสดง {budget} จาก {len(rs)} รายการ (ที่เหลือดูในไฟล์ Excel จากแท็บ ⏳ วันหมดอายุ)</p>")
            return len(shown)

        shown = _table("หมดอายุแล้ว", expired, "#dc2626", max_rows)
        shown += _table(f"ใกล้หมดอายุ (≤{warn_days} วัน)", soon, "#d97706", max(0, max_rows - shown))
        parts.append("<p style='color:#6b7280;font-size:12px'>อีเมลนี้สร้างอัตโนมัติจากระบบ Auto Approve Odoo (อ่านข้อมูลอย่างเดียว) — ตอบกลับได้ที่ผู้ส่ง</p>")
        subject = (f"[วันหมดอายุ{(' ' + scope) if scope else ''}] หมดอายุแล้ว {len(expired)} · ใกล้หมดอายุ ≤{warn_days} วัน {len(soon)}"
                   f" — {now:%d/%m/%Y}")
        return {"subject": subject, "html": "".join(parts),
                "stats": {"rows": len(rows), "expired": len(expired), "soon": len(soon), "watch": n_watch, "ok": n_ok,
                          "shown": shown, "truncated": max(0, len(expired) + len(soon) - shown)}}

    async def send_mail(self, subject: str, body_html: str, to: list[str], cc: list[str] | None = None) -> dict:
        """สร้าง mail.mail แล้วสั่งส่งทันที คืน {id, state}"""
        vals = {
            "subject": subject,
            "body_html": body_html,
            "email_to": ", ".join(to),
            "email_cc": ", ".join(cc or []),
            "reply_to": self.my_email,
            "author_id": self.me,
            "auto_delete": False,
        }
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
