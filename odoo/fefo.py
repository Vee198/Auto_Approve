"""
FIFO Analysis (เกณฑ์ FEFO — หมดอายุก่อน ใช้ก่อน) · 4/11/2026 รอบ 9 · read-only ล้วน

เจ้าของ: "วิเคราะห์เรื่อง FIFO ว่ามีการหยิบสินค้าแบบ FIFO ไหม คือเอาของใกล้หมดไปใช้ก่อน"
ตอบคำถาม: เกณฑ์ **FEFO** · ย้อนหลัง **90 วัน** · นับ **ทุกการหยิบออกจากที่เก็บ** (คลังโอนไปสาขา + สาขาเบิกใช้/ขาย) · สรุปสั้นในเมล + เต็มใน Dashboard

วิธีตัดสิน (ต่อ 1 บรรทัดหยิบ = stock.move.line ที่ Done, มี lot, ออกจาก location ภายใน ไปที่อื่น):
  "หยิบผิด" เมื่อ ณ ตอนหยิบ ที่ location เดียวกัน มี lot อื่นของสินค้าเดียวกันที่
    ① วันหมดอายุ **เร็วกว่า** lot ที่หยิบ (≥ 1 วัน)  ② ตอนนั้น **ยังไม่หมดอายุ**  ③ **อยู่ที่นั่นแล้ว** (quant.in_date ≤ เวลาหยิบ)
  หลักฐานใช้ quant ที่ **ยังเหลืออยู่ตอนนี้** (lot เก่าที่ยังค้าง = ตอนหยิบมันก็อยู่) → นับต่ำกว่าจริงได้ (lot เก่าที่ถูกใช้หมดไปแล้วภายหลังจะมองไม่เห็น)
    แต่ "หยิบผิด" ที่นับได้ = ผิดจริงแน่นอน (ไม่กล่าวหาเกิน)
  บรรทัดที่ lot ไม่มีวันหมดอายุ / สินค้า TIP (วันประกัน) → ไม่นับ
"""
from __future__ import annotations

from datetime import datetime, timedelta

from .category import category_key, is_warranty

DAYS = 90


def _dt(v) -> datetime | None:
    if not v:
        return None
    s = str(v)
    try:
        return datetime.strptime(s[:19], "%Y-%m-%d %H:%M:%S") if len(s) > 10 else datetime.strptime(s[:10], "%Y-%m-%d")
    except ValueError:
        return None


def _th(d: datetime | None) -> str:
    return (d + timedelta(hours=7)).strftime("%Y-%m-%d") if d else ""


async def _read_chunked(rpc, model, ids, fields, size=2000):
    out = []
    for i in range(0, len(ids), size):
        out.extend(await rpc.read(model, ids[i:i + size], fields))
    return out


async def fetch_fefo(rpc, company_ids: list[int] | None = None, days: int = DAYS, kind_of=None) -> dict:
    """อ่านบรรทัดหยิบ + lot + quant ปัจจุบัน แล้ววิเคราะห์ (analyze) · kind_of(location name) → warehouse/branch/quarantine"""
    since = (datetime.utcnow() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    dom = [["state", "=", "done"], ["date", ">=", since], ["lot_id", "!=", False],
           ["location_id.usage", "=", "internal"]]
    if company_ids:
        dom.append(["company_id", "in", list(company_ids)])
    base_f = ["date", "product_id", "lot_id", "location_id", "location_dest_id", "reference"]
    try:
        lines = await rpc.search_read("stock.move.line", dom, base_f + ["qty_done"], limit=100000, order="date asc")
    except Exception:  # noqa: BLE001 — Odoo รุ่นที่ไม่มี qty_done
        lines = await rpc.search_read("stock.move.line", dom, base_f + ["quantity"], limit=100000, order="date asc")
    lines = [l for l in lines if l.get("location_id") and l.get("location_dest_id") and l["location_id"][0] != l["location_dest_id"][0]]
    pids = sorted({l["product_id"][0] for l in lines if l.get("product_id")})
    qdom = [["location_id.usage", "=", "internal"], ["quantity", ">", 0], ["lot_id", "!=", False]]
    quants = []
    if pids:
        for i in range(0, len(pids), 1000):
            quants += await rpc.search_read("stock.quant", qdom + [["product_id", "in", pids[i:i + 1000]]],
                                            ["product_id", "lot_id", "location_id", "quantity", "in_date"], limit=100000)
    lot_ids = sorted({l["lot_id"][0] for l in lines} | {q["lot_id"][0] for q in quants if q.get("lot_id")})
    lots = {l["id"]: l for l in await _read_chunked(rpc, "stock.lot", lot_ids, ["name", "expiration_date"])} if lot_ids else {}
    prods = {p["id"]: p for p in await _read_chunked(rpc, "product.product", pids, ["default_code", "name"])} if pids else {}
    return analyze(lines, quants, lots, prods, days, kind_of)


def analyze(lines, quants, lots, prods, days: int = DAYS, kind_of=None) -> dict:
    kind_of = kind_of or (lambda _n: "branch")
    by_pl: dict[tuple, list] = {}
    for q in quants:
        lot = lots.get(q["lot_id"][0]) if q.get("lot_id") else None
        exp = _dt(lot and lot.get("expiration_date"))
        if not exp:
            continue
        by_pl.setdefault((q["product_id"][0], q["location_id"][0]), []).append(
            {"lot_id": q["lot_id"][0], "lot": lot.get("name") or "", "exp": exp, "in": _dt(q.get("in_date")), "qty": q.get("quantity") or 0})
    picks, viol = [], []
    for l in lines:
        lot = lots.get(l["lot_id"][0], {})
        exp = _dt(lot.get("expiration_date"))
        prod = prods.get(l["product_id"][0], {})
        name = prod.get("name") or l["product_id"][1]
        if not exp or is_warranty(name):
            continue
        t = _dt(l.get("date"))
        if not t:
            continue
        loc_id, loc = l["location_id"][0], l["location_id"][1]
        better = [c for c in by_pl.get((l["product_id"][0], loc_id), [])
                  if c["lot_id"] != l["lot_id"][0] and (exp - c["exp"]).days >= 1 and c["exp"] > t and (c["in"] is None or c["in"] <= t)]
        b = min(better, key=lambda c: c["exp"]) if better else None
        row = {"date": _th(t), "location": loc, "kind": kind_of(loc), "dest": l["location_dest_id"][1],
               "product": name, "code": prod.get("default_code") or "", "category": category_key(prod.get("default_code")),
               "lot": lot.get("name") or l["lot_id"][1], "exp": _th(exp), "qty": float(l.get("qty_done") or l.get("quantity") or 0),
               "ref": l.get("reference") or "", "ok": b is None,
               "virtual": str(l["location_dest_id"][1] or "").strip().lower().startswith("virtual locations")}
        if b:
            row.update({"older_lot": b["lot"], "older_exp": _th(b["exp"]), "gap": (exp - b["exp"]).days,
                        "older_qty": b["qty"], "older_expired_now": b["exp"] < datetime.utcnow()})
            viol.append(row)
        picks.append(row)
    # 4/11/2026 รอบ 10: ปลายทาง "Virtual Locations/…" (ปรับยอดตรวจนับ, scrap ฯลฯ) ไม่ใช่การหยิบไปใช้ — ค่าเริ่มต้นไม่นับ
    # ตัวเลขหลัก (n/wrong/rate/locs.picks/wrong) = ไม่รวม virtual · *_all / picks_v / wrong_v = ส่วนที่รวม (Dashboard มี checkbox)
    locs: dict[str, dict] = {}
    for r in picks:
        d = locs.setdefault(r["location"], {"location": r["location"], "kind": r["kind"], "picks": 0, "wrong": 0, "picks_v": 0, "wrong_v": 0})
        sfx = "_v" if r["virtual"] else ""
        d["picks" + sfx] += 1
        d["wrong" + sfx] += 0 if r["ok"] else 1
    for d in locs.values():
        d["rate"] = round(100 * (d["picks"] - d["wrong"]) / d["picks"], 1) if d["picks"] else None
        pa, wa = d["picks"] + d["picks_v"], d["wrong"] + d["wrong_v"]
        d["rate_all"] = round(100 * (pa - wa) / pa, 1) if pa else None
    real = [r for r in picks if not r["virtual"]]
    n, w = len(real), sum(1 for r in real if not r["ok"])
    na, wa = len(picks), len(viol)
    return {"days": days, "picks": picks, "violations": viol, "n": n, "wrong": w,
            "rate": round(100 * (n - w) / n, 1) if n else None,
            "n_all": na, "wrong_all": wa, "rate_all": round(100 * (na - wa) / na, 1) if na else None,
            "locs": sorted(locs.values(), key=lambda d: (-d["wrong"], d["rate"] if d["rate"] is not None else 100, -d["wrong_v"])),
            "expired_due": len({(r["older_lot"], r["location"]) for r in viol if r.get("older_expired_now") and not r["virtual"]}),
            "expired_due_all": len({(r["older_lot"], r["location"]) for r in viol if r.get("older_expired_now")})}
