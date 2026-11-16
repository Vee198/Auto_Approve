"""
อีเมลรวม "PO ค้างรับ + วันหมดอายุ" — กดส่งที่เดียว (แท็บ 📦 PO ค้างรับ) · 4/11/2026 รอบ 8

เจ้าของ: "เวลากดส่งเมลให้กดแค่ที่เดียว ส่งสรุปทั้ง PO ค้าง และหมดอายุรวมไปด้วย กดตรง Tab PO ค้างรับเท่านั้น
เอาปุ่มตรง tab วันหมดอายุออก · Attachment มีทั้งไฟล์ของ PO ค้างรับ และหมดอายุ และ Dashboard ที่รวมกัน"
ตอบคำถาม: ส่วนหมดอายุใช้ **บริษัท + หมวดตามแท็บ PO · ทุกที่เก็บ · หมดอายุแล้ว (ปีนี้) + ใกล้หมด (≤warn_days)** · ผู้รับ = ชุดเดิมของ PO ค้างรับ
"""
from __future__ import annotations

import html
from datetime import datetime

FOOTERS = ("<p style='color:#6b7280;font-size:12px'>This email was generated automatically by the Auto Approve Odoo system — reply to the sender.</p>",
           "<p style='color:#6b7280;font-size:12px'>This email was generated automatically by the Auto Approve Odoo system (read-only) — reply to the sender.</p>")
SECTION = ("<div style='margin:{top}px 0 6px;padding:8px 12px;background:#1f4e78;color:#fff;font-size:15px;font-weight:700;"
           "border-radius:6px'>{title}</div>")


def _strip_footer(h: str) -> str:
    for f in FOOTERS:
        h = h.replace(f, "")
    return h


KIND_LABEL = {"warehouse": "Central warehouse", "branch": "Branches / treatment rooms", "quarantine": "Return / destroy holding area"}


def fefo_html(ff: dict | None) -> str:
    """ส่วนที่ 3 สั้นๆ: % หยิบถูกตาม FEFO + 10 location ที่หยิบผิดมากสุด (รายการเต็มใน Dashboard แท็บ FIFO Analysis)"""
    if not ff:
        return ""
    if ff.get("error"):
        return f"<p style='color:#6b7280'>Could not read pick data from Odoo this time ({html.escape(str(ff['error'])[:200])})</p>"
    if not ff.get("n"):
        return f"<p>No picks of lots with an expiry date in the last {ff.get('days', 90)} days</p>"
    rate = ff.get("rate") or 0
    col = "#16a34a" if rate >= 95 else "#d97706" if rate >= 80 else "#dc2626"
    td = "style='padding:5px 8px;border:1px solid #e5e7eb'"
    tdn = "style='padding:5px 8px;border:1px solid #e5e7eb;text-align:right'"
    th = "style='padding:5px 8px;border:1px solid #e5e7eb;background:#f3f4f6;text-align:left'"
    top = [l for l in ff.get("locs", []) if l.get("wrong")][:10]
    rows = "".join(f"<tr><td {td}>{html.escape(l['location'])}</td><td {td}>{KIND_LABEL.get(l['kind'], l['kind'])}</td><td {tdn}>{l['picks']:,}</td>"
                   f"<td {tdn}><b style='color:#dc2626'>{l['wrong']:,}</b></td><td {tdn}>{l['rate']}%</td></tr>" for l in top)
    return (f"<p>Last {ff['days']} days · {ff['n']:,} picks of lots with an expiry date · <b style='color:{col};font-size:16px'>picked correctly per FEFO: {rate}%</b>"
            f"  · picked wrongly <b style='color:#dc2626'>{ff['wrong']:,}</b> times"
            + (f" · older lots skipped and then left to expire: <b>{ff.get('expired_due', 0):,}</b> lots" if ff.get("expired_due") else "") + "</p>"
            + (f"<table cellpadding='0' cellspacing='0' style='border-collapse:collapse;font-size:12px'><tr><th {th}>Locations with most wrong picks</th><th {th}>Location type</th>"
               f"<th {th}>Picks</th><th {th}>Wrong</th><th {th}>% correct</th></tr>{rows}</table>" if rows else "")
            + "<p style='color:#6b7280;font-size:12px'>Moves to Virtual Locations (inventory adjustments / scrap etc.) are excluded · wrong pick = an older, not-yet-expired lot of the same product was available at the same location · "
              "Based on lots still in stock now, so the true figure may be higher · see the 🔄 FIFO Analysis tab in the Dashboard for the full list</p>")


def kp_html(kp: dict | None) -> str:
    """ส่วนที่ 4: KPI ระยะเวลาเปิด PO หลังมี PR (PR → PO) · ตัวเลขล้วน ไม่ใส่อารมณ์ — เจ้าของเอาไปใช้คุยกับจัดซื้อเอง (16/11/2026 รอบ 19)"""
    if not kp:
        return ""
    if kp.get("error"):
        return f"<p style='color:#6b7280'>Could not compute the PR → PO KPI this time ({html.escape(str(kp['error'])[:240])})</p>"
    st, sla = kp.get("stats", {}), kp.get("sla", 7)
    if not st.get("n") and not st.get("pending_n"):
        return f"<p>No approved PRs created in {kp.get('year') or 'the period'} yet</p>"
    td = "style='padding:5px 8px;border:1px solid #e5e7eb'"
    tdn = "style='padding:5px 8px;border:1px solid #e5e7eb;text-align:right'"
    th = "style='padding:5px 8px;border:1px solid #e5e7eb;background:#f3f4f6;text-align:left'"
    pr = st.get("primary", {})
    pct = st.get("over_pct")
    col = "#16a34a" if (pct or 0) <= 10 else "#d97706" if (pct or 0) <= 30 else "#dc2626"
    appr_note = "" if kp.get("approved_src") != "none" else " · ⚠ final-approval date not found, so days are counted from PR creation"
    head = (f"<p>PRs created {kp.get('year') or ''} that already have a PO: <b>{st['n']:,}</b> · "
            f"average <b style='font-size:16px'>{pr.get('avg')}</b> days from PR approval to PO creation "
            f"(median {pr.get('med')} · longest {pr.get('max')})"
            f" · within the {sla}-day target: <b style='color:{col};font-size:16px'>{round(100 - pct, 1)}%</b> "
            f"({st['over']:,} PRs over {sla} days)</p>" if st.get("n") else "")
    cr = st.get("created", {})
    if st.get("n") and cr.get("avg") is not None:
        head += (f"<p style='margin:2px 0'>For reference, PR <i>creation</i> → PO creation: average <b>{cr['avg']}</b> days "
                 f"(median {cr['med']} · longest {cr['max']}) — includes time waiting for approvals</p>")
    brows = "".join(
        f"<tr><td {td}>{html.escape(b['buyer'])}</td><td {tdn}>{b['n']:,}</td><td {tdn}><b>{b['avg']}</b></td><td {tdn}>{b['med']}</td>"
        f"<td {tdn}>{b['max']}</td><td {tdn}>{b['avg_create'] if b['avg_create'] is not None else '-'}</td>"
        f"<td {tdn}><b style='color:{'#dc2626' if (b['over_pct'] or 0) > 30 else '#d97706' if (b['over_pct'] or 0) > 10 else '#16a34a'}'>{b['over_pct']}%</b> ({b['over']})</td></tr>"
        for b in kp.get("buyers", []) if b.get("avg") is not None)
    btab = (f"<table cellpadding='0' cellspacing='0' style='border-collapse:collapse;font-size:12px;margin-top:6px'><tr><th {th}>Buyer</th><th {th}>PRs</th>"
            f"<th {th}>Avg days (approved→PO)</th><th {th}>Median</th><th {th}>Longest</th><th {th}>Avg days (created→PO)</th><th {th}>Over {sla} days</th></tr>{brows}</table>"
            if brows else "")
    pend = kp.get("pending", [])[:10]
    prow = "".join(f"<tr><td {td}>{html.escape(p['pr'])}</td><td {td}>{html.escape(_short_co(p['company']))}</td><td {td}>{html.escape(p['requester'])}</td>"
                   f"<td {td}>{p['approved'] or p['created']}</td><td {tdn}><b style='color:{'#dc2626' if p['over'] else '#111827'}'>{p['age']}</b></td></tr>" for p in pend)
    ptab = (f"<p style='margin:12px 0 2px'><b>Approved PRs with no PO yet: {st.get('pending_n', 0):,}</b>"
            f" ({st.get('pending_over', 0):,} older than {sla} days · oldest {st.get('pending_oldest')} days) — top {len(pend)} by age:</p>"
            f"<table cellpadding='0' cellspacing='0' style='border-collapse:collapse;font-size:12px'><tr><th {th}>PR</th><th {th}>Company</th><th {th}>Requester</th>"
            f"<th {th}>Approved on</th><th {th}>Days waiting</th></tr>{prow}</table>" if pend else "")
    return (head + btab + ptab
            + f"<p style='color:#6b7280;font-size:12px'>Days are calendar days · target {sla} days from final PR approval to PO creation · buyer = the owner of the first PO linked to the PR · "
              f"PRs still waiting for approval ({kp.get('waiting_approval', 0):,}) are not counted{appr_note} · full list and filters: ⏱ PR → PO tab in the Dashboard</p>")


def _short_co(name: str) -> str:
    return str(name or "").replace("Aesthetic Answer", "AA").replace("Aesthetic Solution", "AS").replace("Claire Aesthetic", "Claire").replace("SLC Inter Lab", "SLC Lab")


def build(po: dict, ex: dict, year: int | None = None, ff: dict | None = None, kp: dict | None = None) -> dict:
    """po = Mailer.build_po_dates_summary(...) · ex = expiry_report.build_mail(...) · ff = fefo.analyze(...) · kp = pr_po.analyze(...) → {subject, html, stats}"""
    now = datetime.now()
    ps, xs = po.get("stats", {}), ex.get("stats", {})
    html = (SECTION.format(top=0, title="📦 Part 1 — Outstanding POs") + _strip_footer(po.get("html", ""))
            + SECTION.format(top=22, title="⏳ Part 2 — Stock expiry") + _strip_footer(ex.get("html", ""))
            + (SECTION.format(top=22, title="🔄 Part 3 — FIFO Analysis (first expired, first out)") + fefo_html(ff) if ff else "")
            + (SECTION.format(top=22, title="⏱ Part 4 — PR → PO lead time (purchasing KPI)") + kp_html(kp) if kp else "")
            + "<p style='color:#6b7280;font-size:12px;margin-top:16px'>📎 Attachments: Excel (outstanding POs) · Excel (expiry) · Dashboard (.html with 4 tabs, open in a browser; use the Thai / English switch at the top right)"
              "<br>This email was generated automatically by the Auto Approve Odoo system (read-only) — reply to the sender.</p>")
    subject = (f"[Outstanding POs + Expiry summary{f' {year}' if year else ''}] "
               f"Outstanding {ps.get('pos', 0):,} POs · {float(ps.get('value') or 0):,.0f} ฿"
               + (f" ({ps.get('late_pos', 0):,} overdue)" if ps.get("late_pos") else "")
               + f" | Expired {xs.get('expired', 0):,} lots"
               + (f" · {float(xs.get('value') or 0):,.0f} ฿" if xs.get("value") else "")
               + (f" | PR→PO avg {kp['stats']['primary']['avg']} days" if kp and not kp.get("error") and kp.get("stats", {}).get("n") else "")
               + f" — {now:%d/%m/%Y}")
    fs = {k: ff.get(k) for k in ("n", "wrong", "rate", "expired_due")} if ff and not ff.get("error") else {}
    ks = ({k: kp["stats"].get(k) for k in ("n", "over", "over_pct", "pending_n")} | {"avg": kp["stats"]["primary"]["avg"]}) if kp and not kp.get("error") else {}
    return {"subject": subject, "html": html, "stats": {"po": ps, "ex": xs, "ff": fs, "kp": ks}}
