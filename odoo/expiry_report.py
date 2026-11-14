"""
อีเมลสรุป "วันหมดอายุ" แบบเดียวกับอีเมล PO ค้างรับ (4/11/2026 รอบ 7)

เจ้าของ: "ทำให้ส่งเมลแบบ Tab PO ค้างรับ แยก Attach dashboard.html และไฟล์ — วิเคราะห์
  ① แยกตาม Category ว่าอันไหนหมดอายุ เป็นช่วง Aging (แกน X 0-30 / 31-60 / 61+ · แกน Y จำนวน)
  ② กราฟเดียวกันแต่แกน Y = Amount ③ ของหมดอายุอยู่สาขาไหน/คลัง → จะได้ Action ถูก (คืนคลัง / บดทำลาย / คืน vendor)"
ตอบคำถาม: Aging = **หมดอายุไปแล้วกี่วัน** · จำนวน = **จำนวน lot** (1 แถว = lot × ที่เก็บ — หน่วยนับปนกันจึงไม่บวกชิ้น) · **แท่งซ้อนสีตามหมวด**

- นับเฉพาะของ "หมดอายุแล้ว" ที่ **ไม่ใช่สินค้า TIP** (TIP = วันหมดประกัน ไม่ใช่ของเสีย → แยกบรรทัดบอกจำนวนไว้)
- มูลค่า = qty × ต้นทุน/หน่วย จาก expiry.attach_costs (ไม่มีต้นทุน = 0 และนับไว้บอก)
- body = การ์ด + กราฟแท่งซ้อนแนวตั้ง 2 อัน + ตารางตัวเลข + ตาราง "อยู่ที่ไหน → ทำอะไร" · รายการเต็มอยู่ใน Excel/Dashboard ที่แนบ
- กราฟในอีเมล = <table> + td height/bgcolor ล้วน (ห้าม JS/SVG — Outlook)
"""
from __future__ import annotations

import html
from datetime import datetime

from .category import CATEGORIES, OTHER, category_label

# สีต่อหมวด (คงที่ทุกที่: อีเมล / Dashboard)
CAT_COLORS = {"CSA": "#0ea5e9", "FGC": "#ec4899", "FGP": "#8b5cf6", "FGS": "#22c55e",
              "FM1": "#f59e0b", "FM2": "#ef4444", "FM3": "#14b8a6", OTHER: "#9ca3af"}
CAT_ORDER = list(CATEGORIES) + [OTHER]
# ช่วงอายุ = หมดอายุมาแล้วกี่วัน (days ติดลบ → -days)
EXP_BUCKETS = [("หมดมา 0–30 วัน", 0, 30), ("หมดมา 31–60 วัน", 31, 60), ("หมดมา 61 วันขึ้นไป", 61, None)]
KIND_LABEL = {"warehouse": "คลังกลาง", "branch": "สาขา/ห้องทรีตเมนต์", "quarantine": "Return / destroy holding"}
KIND_ACTION = {
    "branch": "ส่งคืนคลังกลาง เพื่อรวบรวมทำลาย/เคลม (สาขาไม่ควรเก็บของหมดอายุไว้)",
    "warehouse": "ย้ายเข้าที่พักรอทำลาย แล้วบดทำลาย หรือเคลม/คืน vendor",
    "quarantine": "อยู่ที่พักรอคืน/ทำลายแล้ว — เร่งปิดงานทำลาย/คืน vendor และตัดสต็อกใน Odoo",
}
KIND_ORDER = ["branch", "warehouse", "quarantine"]

# ข้อความภาษาอังกฤษสำหรับ "เนื้ออีเมล" เท่านั้น (14/11/2026 — Excel/Dashboard ยังเป็นไทย ใช้ค่าไทยข้างบน)
EXP_LABELS_EN = ["Expired 0–30 days ago", "Expired 31–60 days ago", "Expired 61+ days ago"]
KIND_LABEL_EN = {"warehouse": "Central warehouse", "branch": "Branches / treatment rooms", "quarantine": "Return / destroy holding area"}
KIND_ACTION_EN = {
    "branch": "Return to the central warehouse to be collected for destruction / claim (branches should not keep expired stock)",
    "warehouse": "Move to the destroy-holding area, then destroy, or claim / return to the vendor",
    "quarantine": "Already in the return/destroy holding area — close out the destruction / vendor return and write off the stock in Odoo",
}


def category_label_en(c: str) -> str:
    """ป้ายหมวดสำหรับอีเมล — OTHER ใช้อังกฤษ ที่เหลือใช้ป้ายเดิม (ชื่ออังกฤษอยู่แล้ว เช่น "FGP · FG – Pharmaceutical")"""
    return "Other / no category code" if c == OTHER else category_label(c)


def bucket_of(days) -> int | None:
    """index ของ EXP_BUCKETS สำหรับแถวที่หมดอายุแล้ว (days < 0) · ยังไม่หมด/ไม่มีวัน = None"""
    if days is None or days >= 0:
        return None
    ago = -int(days)
    for i, (_l, lo, hi) in enumerate(EXP_BUCKETS):
        if ago >= lo and (hi is None or ago <= hi):
            return i
    return len(EXP_BUCKETS) - 1


def _val(r) -> float:
    return float(r.get("value") or 0)


def analyze(rows: list[dict]) -> dict:
    """ตัวเลขทั้งหมดที่อีเมล/Dashboard ใช้"""
    exp = [r for r in rows if r.get("status") == "expired" and not r.get("warranty")]
    war = [r for r in rows if r.get("status") == "expired" and r.get("warranty")]
    soon = [r for r in rows if r.get("status") == "soon" and not r.get("warranty")]
    nb = len(EXP_BUCKETS)
    mat = {c: {"n": [0] * nb, "v": [0.0] * nb} for c in CAT_ORDER}
    for r in exp:
        b = bucket_of(r.get("days"))
        c = r.get("category") or OTHER
        c = c if c in mat else OTHER
        if b is not None:
            mat[c]["n"][b] += 1
            mat[c]["v"][b] += _val(r)
    cats = [c for c in CAT_ORDER if sum(mat[c]["n"])]
    kinds = {}
    for k in KIND_ORDER:
        rs = [r for r in exp if (r.get("loc_kind") or "branch") == k]
        kinds[k] = {"n": len(rs), "v": round(sum(_val(r) for r in rs), 2)}
    locs: dict[str, dict] = {}
    for r in exp:
        name = r.get("location") or "-"
        d = locs.setdefault(name, {"location": name, "kind": r.get("loc_kind") or "branch", "company": r.get("company") or "",
                                   "n": 0, "v": 0.0})
        d["n"] += 1
        d["v"] += _val(r)
    loc_list = sorted(locs.values(), key=lambda d: (-d["v"], -d["n"]))
    return {"expired": exp, "warranty": war, "soon": soon, "mat": mat, "cats": cats, "kinds": kinds, "locs": loc_list,
            "n": len(exp), "v": round(sum(_val(r) for r in exp), 2),
            "no_cost": sum(1 for r in exp if not r.get("cost_unit")),
            "has_cost": any("cost_unit" in r for r in rows)}


def _stacked(title: str, cats: list[str], series: dict, fmt, height: int = 150) -> str:
    """กราฟแท่งซ้อนแนวตั้ง (แกน X = ช่วงอายุ · ซ้อนสีตามหมวด) — series = {cat: [ค่าต่อช่วง]}"""
    tot = [sum(series[c][i] for c in cats) for i in range(len(EXP_BUCKETS))]
    vmax = max(tot + [0]) or 1
    cols, labs = [], []
    for i, (label, _lo, _hi) in enumerate(EXP_BUCKETS):
        bar_h = int(round(height * tot[i] / vmax)) if tot[i] > 0 else 0
        segs = []
        for c in reversed(cats):                       # หมวดแรกอยู่ล่างสุด
            v = series[c][i]
            if v <= 0 or not tot[i]:
                continue
            h = max(1, int(round(bar_h * v / tot[i])))
            segs.append(f"<tr><td width='64' height='{h}' bgcolor='{CAT_COLORS[c]}' title='{c}: {fmt(v)}' "
                        f"style='background:{CAT_COLORS[c]};font-size:0;line-height:0'>&nbsp;</td></tr>")
        bar = f"<table align='center' cellpadding='0' cellspacing='0'>{''.join(segs)}</table>" if segs else ""
        cols.append(f"<td width='120' align='center' valign='bottom' height='{height + 22}' style='padding:0 8px'>"
                    f"<div style='font-size:12px;font-weight:700;color:#111827;padding-bottom:3px'>{fmt(tot[i])}</div>{bar}</td>")
        labs.append(f"<td width='120' align='center' style='padding:5px 4px;font-size:11px;color:#374151'>{EXP_LABELS_EN[i]}</td>")
    legend = " ".join(f"<span style='white-space:nowrap;margin-right:10px'><span style='display:inline-block;width:10px;height:10px;"
                      f"background:{CAT_COLORS[c]}'>&nbsp;</span> {c}</span>" for c in cats)
    return (f"<p style='margin:14px 0 4px'><b>{title}</b></p>"
            "<table cellpadding='0' cellspacing='0' style='border-collapse:collapse'>"
            f"<tr>{''.join(cols)}</tr>"
            f"<tr><td colspan='{len(EXP_BUCKETS)}' height='1' bgcolor='#9ca3af' style='background:#9ca3af;font-size:0;line-height:0'></td></tr>"
            f"<tr>{''.join(labs)}</tr></table>"
            f"<div style='font-size:11px;color:#374151;margin-top:4px'>{legend}</div>")


def build_mail(rows: list[dict], warn_days: int = 90, watch_days: int = 180, scope: str = "") -> dict:
    """คืน {subject, html, stats} — body สรุปอย่างเดียว รายการเต็มอยู่ในไฟล์แนบ"""
    a = analyze(rows)
    now = datetime.now()
    money = lambda v: f"{v:,.0f}"                 # noqa: E731
    cnt = lambda v: f"{int(v):,}"                 # noqa: E731
    th = "style='padding:5px 8px;border:1px solid #e5e7eb;background:#f3f4f6;text-align:left'"
    td = "style='padding:5px 8px;border:1px solid #e5e7eb'"
    tdn = "style='padding:5px 8px;border:1px solid #e5e7eb;text-align:right;white-space:nowrap'"
    parts = [f"<p>Summary of expired stock{(' — <b>' + html.escape(scope) + '</b>') if scope else ''} · data as of {now:%d/%m/%Y %H:%M} (Odoo Stock on hand)"
             "<br><span style='color:#6b7280'>Full lot-level details are in the attached Excel file and Dashboard (.html)</span></p>"]
    if not a["n"]:
        parts.append("<p>— No expired stock in the selected range —</p>")
    else:
        cards = [("Expired stock (excl. TIP products)", "#dc2626", f"{a['n']:,} lot", (money(a["v"]) + " ฿") if a["has_cost"] else "No cost data"),
                 ("At branches / treatment rooms", "#ea580c", f"{a['kinds']['branch']['n']:,} lot", money(a["kinds"]["branch"]["v"]) + " ฿"),
                 ("In central warehouse", "#1d4ed8", f"{a['kinds']['warehouse']['n']:,} lot", money(a["kinds"]["warehouse"]["v"]) + " ฿"),
                 ("Return / destroy holding", "#6b7280", f"{a['kinds']['quarantine']['n']:,} lot", money(a["kinds"]["quarantine"]["v"]) + " ฿")]
        parts.append("<table cellpadding='0' cellspacing='0' style='margin:8px 0 4px'><tr>" + "".join(
            f"<td style='padding:10px 14px;border:1px solid #e5e7eb;background:#f9fafb'><div style='font-size:12px;color:#6b7280'>{t}</div>"
            f"<div style='font-size:20px;font-weight:700;color:{c}'>{n}</div><div style='font-size:12px;color:#6b7280'>{v}</div></td><td width='8'></td>"
            for t, c, n, v in cards) + "</tr></table>")
        cats = a["cats"]
        parts.append(_stacked("Expired lots by category × time since expiry", cats, {c: a["mat"][c]["n"] for c in cats}, cnt))
        parts.append(_stacked("Expired stock value (฿) by category × time since expiry", cats, {c: a["mat"][c]["v"] for c in cats}, money))
        # ตารางตัวเลข
        hdr = "".join(f"<th {th}>{html.escape(l)}</th>" for l in EXP_LABELS_EN)
        trs = []
        for c in cats:
            m = a["mat"][c]
            cells = "".join(f"<td {tdn}>{m['n'][i]:,} lot<br><span style='color:#6b7280'>{money(m['v'][i])} ฿</span></td>" for i in range(len(EXP_BUCKETS)))
            trs.append(f"<tr><td {td}><span style='color:{CAT_COLORS[c]}'>■</span> {html.escape(category_label_en(c))}</td>{cells}"
                       f"<td {tdn}><b>{sum(m['n']):,} lot</b><br><b>{money(sum(m['v']))} ฿</b></td></tr>")
        parts.append("<table cellpadding='0' cellspacing='0' style='border-collapse:collapse;font-size:12px;margin-top:8px'>"
                     f"<tr><th {th}>Category</th>{hdr}<th {th}>Total</th></tr>{''.join(trs)}</table>")
        # อยู่ที่ไหน → ทำอะไร
        parts.append("<p style='margin:16px 0 4px'><b>Where the expired stock is → what to do</b></p>")
        krows = "".join(f"<tr><td {td}><b>{KIND_LABEL_EN[k]}</b></td><td {tdn}>{a['kinds'][k]['n']:,}</td><td {tdn}>{money(a['kinds'][k]['v'])}</td>"
                        f"<td {td}>{KIND_ACTION_EN[k]}</td></tr>" for k in KIND_ORDER if a["kinds"][k]["n"])
        parts.append("<table cellpadding='0' cellspacing='0' style='border-collapse:collapse;font-size:12px'>"
                     f"<tr><th {th}>Location type</th><th {th}>Lots</th><th {th}>Value (฿)</th><th {th}>Recommended action</th></tr>{krows}</table>")
        top = a["locs"][:15]
        lrows = "".join(f"<tr><td {td}>{html.escape(d['location'])}</td><td {td}>{KIND_LABEL_EN.get(d['kind'], d['kind'])}</td>"
                        f"<td {tdn}>{d['n']:,}</td><td {tdn}>{money(d['v'])}</td></tr>" for d in top)
        parts.append(f"<p style='margin:12px 0 4px;font-size:12px'><b>Locations with the most expired stock</b> (sorted by value · {len(top)} of {len(a['locs'])})</p>"
                     "<table cellpadding='0' cellspacing='0' style='border-collapse:collapse;font-size:12px'>"
                     f"<tr><th {th}>Location</th><th {th}>Type</th><th {th}>Lots</th><th {th}>Value (฿)</th></tr>{lrows}</table>")
    notes = ["1 lot = product × lot × location (units of measure differ — Shot/Unit/ml/Pack — so piece counts are not summed)",
             "Value = quantity on hand × unit cost (product Cost → average cost → latest PO)"]
    if a["no_cost"]:
        notes.append(f"{a['no_cost']:,} lots have no cost in the system (counted as lots but not in value)")
    if a["warranty"]:
        notes.append(f"{len(a['warranty']):,} TIP-product lots past Warranty Expire are listed separately and not counted as expired stock")
    if a["soon"]:
        notes.append(f"A further {len(a['soon']):,} lots expire soon (≤{warn_days} days) — see the attachments")
    parts.append("<p style='color:#6b7280;font-size:12px;margin-top:10px'>" + " · ".join(html.escape(n) for n in notes) + "</p>")
    parts.append("<p style='color:#6b7280;font-size:12px'>This email was generated automatically by the Auto Approve Odoo system (read-only) — reply to the sender.</p>")
    subject = (f"[Expiry{(' ' + scope) if scope else ''}] {a['n']:,} lots expired"
               + (f" · {a['v']:,.0f} ฿" if a["has_cost"] and a["n"] else "")
               + f" (branches {a['kinds']['branch']['n']:,} · warehouse {a['kinds']['warehouse']['n']:,} · awaiting destruction {a['kinds']['quarantine']['n']:,})"
               + f" — {now:%d/%m/%Y}")
    return {"subject": subject, "html": "".join(parts),
            "stats": {"expired": a["n"], "value": a["v"], "warranty": len(a["warranty"]), "soon": len(a["soon"]),
                      "branch": a["kinds"]["branch"]["n"], "warehouse": a["kinds"]["warehouse"]["n"],
                      "quarantine": a["kinds"]["quarantine"]["n"], "no_cost": a["no_cost"], "rows": len(rows)}}
