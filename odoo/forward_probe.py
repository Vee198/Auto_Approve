"""
สำรวจ "ข้อมูลที่รู้ล่วงหน้า" ใน Odoo ว่ามีพอให้ช่วยพยากรณ์ยอดเบิกไหม (22/10/2026) — อ่านอย่างเดียว ไม่ส่งอะไรขึ้น dp

คำถามที่ตอบ: ยอดที่ออกไปหาลูกค้าในแต่ละเดือน มีกี่ % ที่ "มีใบสั่ง (stock.move) เปิดค้างอยู่ก่อนต้นเดือนแล้ว"
  ถ้าสูง (เช่น >40%) = ใช้ backlog ต้นเดือนเป็นฟีเจอร์ของโมเดลได้จริงและย้อนสร้างประวัติได้ (create_date มีใน Odoo)
  ถ้าต่ำ = ยอดส่วนใหญ่เกิดแบบสั่งแล้วส่งทันที ฟีเจอร์นี้ไม่ช่วย → ไม่ต้องเสียเวลาต่อ
ผลลงไฟล์ logs/forward_probe.json + สรุปใน log (ไม่มีข้อมูลลูกค้า/ราคา มีแต่จำนวนรวมต่อบริษัท)
ทุก probe แยก try/except — model/field ไหนไม่มีก็แค่ข้าม ไม่กระทบอย่างอื่น
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable

from .master_sync import TH, _utc_range, allowed_company_ids, closed_months, dp_company_name

OUT_STATES = ["confirmed", "waiting", "partially_available", "assigned"]


def _g1(rows, key):
    return sum((r.get(key) or 0) for r in rows)


async def probe(rpc, company_ids: list[int] | None = None, months: int = 6,
                progress: Callable[[str], None] | None = None) -> dict:
    say = progress or (lambda _m: None)
    comps = await rpc.search_read("res.company", [], ["name"], limit=100, order="id asc")
    if company_ids:
        comps = [c for c in comps if c["id"] in company_ids]
    allowed = await allowed_company_ids(rpc)
    if allowed:
        comps = [c for c in comps if c["id"] in allowed]
    out: dict = {"asof": datetime.now(TH).strftime("%Y-%m-%d %H:%M"), "companies": {}, "models": {}}

    # 1) มีโมเดลที่ชื่อเกี่ยวกับ JO / job order / production ไหม (JO ของ SLC ในไฟล์ Excel มาจากไหน)
    try:
        ms = await rpc.search_read("ir.model", ["|", "|", ("model", "ilike", "job"), ("model", "ilike", "jo."),
                                                ("name", "ilike", "job")], ["model", "name"], limit=40)
        out["models"]["job_like"] = [f"{m['model']} ({m['name']})" for m in ms]
        say("โมเดลที่ชื่อคล้าย JO: " + (", ".join(out["models"]["job_like"][:8]) or "ไม่พบ"))
    except Exception as e:  # noqa: BLE001
        out["models"]["job_like_error"] = str(e).splitlines()[0][:160]

    for c in comps:
        name = dp_company_name(c["id"], c.get("name"))
        res: dict = {"known_in_advance": [], "backlog_now": {}, "so_open": {}}
        prev = list(getattr(rpc, "company_ids", None) or [])
        rpc.company_ids = [c["id"]]
        try:
            base = [["location_dest_id.usage", "=", "customer"], ["company_id", "=", c["id"]]]
            # 2) ย้อนหลัง: ยอดที่ส่งเสร็จในเดือน M แบ่งเป็น "ใบเปิดก่อนต้นเดือน" กับ "เปิดในเดือนนั้น"
            for ym in closed_months(months):
                a, b = _utc_range(ym)
                try:
                    tot = await rpc.read_group("stock.move", base + [["state", "=", "done"], ["date", ">=", a], ["date", "<", b]],
                                               ["quantity_done"], [])
                    pre = await rpc.read_group("stock.move", base + [["state", "=", "done"], ["date", ">=", a], ["date", "<", b],
                                                                     ["create_date", "<", a]], ["quantity_done"], [])
                    t, p = _g1(tot, "quantity_done"), _g1(pre, "quantity_done")
                    res["known_in_advance"].append({"month": ym, "done_qty": round(t, 1), "created_before_month_qty": round(p, 1),
                                                    "share": round(p / t, 3) if t else None})
                except Exception as e:  # noqa: BLE001
                    res["known_in_advance"].append({"month": ym, "error": str(e).splitlines()[0][:160]})
            # 3) ตอนนี้: ใบส่งของที่ยังค้าง (ยังไม่ส่ง) กี่สินค้า กี่ชิ้น
            try:
                g = await rpc.read_group("stock.move", base + [["state", "in", OUT_STATES]], ["product_uom_qty"], ["product_id"])
                res["backlog_now"] = {"products": len(g), "qty": round(_g1(g, "product_uom_qty"), 1)}
            except Exception as e:  # noqa: BLE001
                res["backlog_now"] = {"error": str(e).splitlines()[0][:160]}
            # 4) Sale Order ที่ confirm แล้วแต่ยังส่งไม่ครบ
            try:
                g = await rpc.read_group("sale.order.line", [["state", "in", ["sale", "done"]], ["company_id", "=", c["id"]],
                                                              ["qty_to_deliver", ">", 0]], ["qty_to_deliver"], ["product_id"])
                res["so_open"] = {"products": len(g), "qty": round(_g1(g, "qty_to_deliver"), 1)}
            except Exception as e:  # noqa: BLE001
                res["so_open"] = {"error": str(e).splitlines()[0][:160]}
        finally:
            rpc.company_ids = prev
        out["companies"][name] = res
        sh = [x["share"] for x in res["known_in_advance"] if x.get("share") is not None]
        say(f"[{name}] ยอดส่งที่มีใบเปิดก่อนต้นเดือน เฉลี่ย {sum(sh)/len(sh)*100:.0f}% ({len(sh)} เดือน) · "
            f"ค้างส่งตอนนี้ {res['backlog_now'].get('products', '?')} สินค้า" if sh else f"[{name}] ไม่มีข้อมูลเทียบ")
    return out
