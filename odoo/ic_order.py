"""
odoo/ic_order.py — 🔁 ซื้อขายระหว่างบริษัทในเครือ (Intercompany) · เปิด "SO ฝั่งผู้ขาย (ร่าง)" + "PR ฝั่งผู้ซื้อ (ส่งขออนุมัติ)" คู่กัน

ที่มา (24/11/2026): เจ้าของ "Lumie เปิดขอซื้อของจาก SLC หรือ SLC ขอซื้อจาก Lumie ต้องเปิดทั้ง SO และ PR คู่กัน
  Lumie ไม่มี VAT แต่ SLC มี VAT · ราคา = ต้นทุน + Markup 3% (ต้นทุน 10 บาท → 10.30)"
คำตอบเจ้าของ: ทุกบริษัท (ตั้งสถานะ VAT ราย บริษัทใน dp) · ต้นทุน = standard_price ของบริษัทผู้ขาย ·
  ต้นทุนของผู้ขายที่ไม่จด VAT รวม VAT แล้วหรือยัง = ตัวเลือก (cost_incl_vat) · SO ร่าง + PR ส่งขออนุมัติ

═══ กฎเหล็ก (เหมือน pr_create.py) ═══
  ① คนเป็นคนกด (dp ปุ่ม "เปิด SO + PR") · มีโหมดตรวจก่อน (dry_run) เป็นค่าเริ่มต้น
  ② **SO สร้างเป็นใบเสนอราคา (draft) เท่านั้น — ห้าม action_confirm** ฝ่ายขายของบริษัทผู้ขายกดยืนยันเอง
     PR ฝั่งผู้ซื้อใช้ create_pr เดิม (ร่าง → action_send_request = ส่งเข้าสายอนุมัติ ไม่ใช่การอนุมัติ)
  ③ ไม่เดาชื่อฟิลด์ — fields_get ก่อน ใส่เฉพาะฟิลด์ที่มีจริง
  ④ VAT: ผู้ขายจด VAT → บรรทัด SO ใส่ภาษีขาย 7% (ไม่รวมในราคา) · ผู้ขายไม่จด VAT → **ล้างภาษีทุกบรรทัดให้ว่าง**
     (กันภาษีขายตั้งต้นของสินค้าเด้งเข้ามาเอง) แล้วอ่านกลับตรวจว่า amount_tax ตรงที่คาด

ราคา (ic_unit_price — สูตรเดียวกับ dp calc.js icPrice):
  ฐาน = ต้นทุน (ผู้ขายจด VAT: ต้นทุนไม่รวม VAT เพราะขอคืนภาษีซื้อได้)
        ผู้ขายไม่จด VAT + cost_incl_vat=False → ต้นทุน × (1 + VAT%) (VAT ที่จ่ายผู้ขายต้นทางเป็นต้นทุนจริง)
  ราคาขาย/หน่วย (ไม่รวม VAT) = ฐาน × (1 + markup%) ปัด 2 ตำแหน่ง · VAT = ราคาขาย × 7% เฉพาะผู้ขายจด VAT
  ต้นทุนของผู้ซื้อ = ราคาขาย (ผู้ซื้อจด VAT → ขอคืน VAT ได้) หรือ ราคาขาย + VAT (ผู้ซื้อไม่จด VAT)
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Callable

from .rpc import OdooRPC, OdooError
from .pr_create import CO_ID, TH_TZ, PrCreateError, create_pr, resolve_products

SO_MODEL = "sale.order"
SOL_MODEL = "sale.order.line"
DEFAULT_VAT = {"SLC": True, "Claire": True, "AAS": True, "InterLab": True, "Lumie": False, "LumieLab": True}   # 24/11: Lumie = Lumie House ไม่จด VAT · LumieLab = Lumie Lab จด VAT (เจ้าของยืนยัน)
FORBIDDEN = ("action_confirm", "action_quotation_send")      # ห้ามเรียกจากไฟล์นี้ (เทสต์ grep)


class IcError(Exception):
    pass


def r2(x: float) -> float:
    return round(float(x) + 1e-9, 2)


def ic_unit_price(cost: float, markup_pct: float, seller_vat: bool, buyer_vat: bool,
                  vat_rate: float = 7.0, cost_incl_vat: bool = True) -> dict:
    cost = max(0.0, float(cost or 0))
    base = cost if (seller_vat or cost_incl_vat) else cost * (1 + vat_rate / 100)
    unit = r2(base * (1 + float(markup_pct or 0) / 100))
    vat = round(unit * vat_rate / 100, 4) if seller_vat else 0.0
    return {"cost": cost, "base": round(base, 4), "unit": unit, "vat": vat, "unit_incl": round(unit + vat, 4),
            "buyer_cost": unit if (buyer_vat or not seller_vat) else round(unit + vat, 4)}


class _Co:
    """ตั้งบริษัทปัจจุบันของ rpc ชั่วคราว (OdooRPC._ctx ใช้ rpc.company_ids ทับ context.allowed_company_ids)"""
    def __init__(self, rpc: OdooRPC, ids: list[int]):
        self.rpc, self.ids, self.old = rpc, ids, None

    def __enter__(self):
        self.old = list(self.rpc.company_ids)
        self.rpc.company_ids = list(self.ids)

    def __exit__(self, *a):
        self.rpc.company_ids = self.old


async def _fields(rpc: OdooRPC, model: str) -> dict:
    return await rpc.call(model, "fields_get", [], {"attributes": ["type", "readonly", "required", "string", "relation"]})


def _pick(fields: dict, names: tuple) -> str | None:
    for n in names:
        if n in fields:
            return n
    return None


async def find_sale_tax(rpc: OdooRPC, company_id: int, vat_rate: float, prefer: str | None = None) -> dict | None:
    dom = [["type_tax_use", "=", "sale"], ["company_id", "=", company_id], ["amount_type", "=", "percent"],
           ["amount", "=", vat_rate], ["price_include", "=", False]]
    with _Co(rpc, [company_id]):
        rows = await rpc.search_read("account.tax", dom, ["name", "amount"], limit=20, order="sequence asc, id asc")
    if prefer:
        hit = [t for t in rows if prefer.lower() in (t.get("name") or "").lower()]
        if hit:
            return hit[0]
    return rows[0] if rows else None


async def ic_order(rpc: OdooRPC, cfg: dict, body: dict, dry_run: bool = True, uid: int | None = None,
                   progress: Callable[[str], None] | None = None) -> dict:
    say = progress or (lambda _m: None)
    icc = (cfg or {}).get("intercompany") or {}
    seller, buyer = str(body.get("seller") or ""), str(body.get("buyer") or "")
    sid, bid = CO_ID.get(seller), CO_ID.get(buyer)
    if not sid or not bid:
        raise IcError(f"ไม่รู้จักบริษัท ผู้ขาย '{seller}' / ผู้ซื้อ '{buyer}' (รู้จัก: {', '.join(CO_ID)})")
    if sid == bid:
        raise IcError("ผู้ขายกับผู้ซื้อต้องเป็นคนละบริษัท")
    vat_map = {**DEFAULT_VAT, **(body.get("vat") or {})}
    s_vat, b_vat = bool(vat_map.get(seller, True)), bool(vat_map.get(buyer, True))
    rate = float(body.get("vat_rate") or 7)
    markup = float(body.get("markup") if body.get("markup") is not None else 3)
    incl = bool(body.get("cost_incl_vat", True))
    lines_in = [l for l in (body.get("lines") or []) if float(l.get("qty") or 0) > 0]
    if not lines_in:
        raise IcError("ไม่มีรายการสินค้า (จำนวนต้องมากกว่า 0)")
    warn: list[str] = []

    # ---------- 1) สินค้าฝั่งผู้ขาย + ต้นทุนของผู้ขาย ----------
    say("จับคู่สินค้าฝั่งผู้ขาย…")
    srows = [{"id": i, "code": l.get("s_code") or l.get("code"), "inv_id": l.get("s_inv_id") or l.get("inv_id")} for i, l in enumerate(lines_in)]
    with _Co(rpc, [sid]):
        sprod = await resolve_products(rpc, srows, sid)
        pids = sorted({p["product_id"] for p in sprod.values()})
        prec = {p["id"]: p for p in await rpc.read("product.product", pids, ["standard_price", "uom_id", "display_name", "taxes_id"])} if pids else {}
    miss = [lines_in[int(k)] for k in range(len(lines_in)) if str(k) not in sprod]
    if miss:
        raise IcError("หาสินค้าในบริษัทผู้ขาย (" + seller + ") ไม่เจอ: " +
                      ", ".join(f"{m.get('s_code') or m.get('code') or '-'}/{m.get('s_inv_id') or m.get('inv_id') or '-'}" for m in miss[:10]))

    # ---------- 2) ลูกค้าใน SO = partner ของบริษัทผู้ซื้อ · ภาษีขาย ----------
    with _Co(rpc, [sid, bid]):
        co = (await rpc.read("res.company", [bid], ["partner_id", "name"]) or [{}])[0]
    partner = co.get("partner_id") or False
    if not partner:
        raise IcError(f"อ่าน partner ของบริษัท {buyer} ไม่ได้ — ต้องมีสิทธิ์ทั้ง 2 บริษัท")
    tax = None
    if s_vat:
        tax = await find_sale_tax(rpc, sid, rate, icc.get("sale_tax_name"))
        if not tax:
            raise IcError(f"ไม่พบภาษีขาย {rate:g}% (ไม่รวมในราคา) ของบริษัท {seller} ใน Odoo — ตั้ง intercompany.sale_tax_name ใน config.yaml")

    with _Co(rpc, [sid]):
        sof, solf = await _fields(rpc, SO_MODEL), await _fields(rpc, SOL_MODEL)
    tax_f = _pick(solf, ("tax_id", "tax_ids"))
    qty_f = _pick(solf, ("product_uom_qty", "product_qty"))
    uom_f = _pick(solf, ("product_uom", "product_uom_id"))
    if not qty_f:
        raise IcError("ไม่พบฟิลด์จำนวนบนบรรทัด SO (product_uom_qty)")

    # ---------- 3) ราคา ----------
    out_lines, so_lines = [], []
    tot_ex = tot_vat = 0.0
    for i, l in enumerate(lines_in):
        p = sprod[str(i)]
        pr = prec.get(p["product_id"]) or {}
        cost = float(pr.get("standard_price") or 0)
        mk = float(l["markup"]) if l.get("markup") not in (None, "") else markup   # 24/11: Markup % รายบรรทัดจาก dp (ค่าเริ่ม = ตั้งค่ากลาง 3%)
        calc = ic_unit_price(cost, mk, s_vat, b_vat, rate, incl)
        unit = calc["unit"]
        if l.get("price") not in (None, "") and cost <= 0:   # พิมพ์ราคาเองได้เฉพาะตอนไม่มีต้นทุน (มีต้นทุน = ใช้ Markup %)
            unit = r2(float(l["price"]))
            if abs(unit - calc["unit"]) > 0.005:
                warn.append(f"{l.get('code')}: ใช้ราคาที่แก้เอง {unit:,.2f} (สูตรได้ {calc['unit']:,.2f})")
        if cost <= 0 and l.get("price") in (None, ""):
            warn.append(f"{l.get('code')}: ต้นทุนใน Odoo ของ {seller} = 0 → ราคา 0 — แก้ราคาในหน้า dp ก่อนเปิดจริง")
        qty = float(l["qty"])
        vat = round(unit * rate / 100, 4) if s_vat else 0.0
        tot_ex += unit * qty
        tot_vat += vat * qty
        lv: dict[str, Any] = {"product_id": p["product_id"], qty_f: qty, "price_unit": unit}
        if uom_f and p.get("uom_id"):
            lv[uom_f] = p["uom_id"]
        if tax_f:
            lv[tax_f] = [(6, 0, [tax["id"]] if tax else [])]
        so_lines.append((0, 0, lv))
        out_lines.append({"code": l.get("code"), "markup": mk, "name": pr.get("display_name") or p.get("name"), "qty": qty,
                          "uom": (pr.get("uom_id") or [None, ""])[1], "cost": cost, "unit": unit, "vat": vat,
                          "line_ex": r2(unit * qty), "line_vat": round(vat * qty, 2), "line_incl": r2((unit + vat) * qty)})
    if not tax_f:
        warn.append("บรรทัด SO ไม่มีฟิลด์ภาษี (tax_id) — Odoo จะใช้ภาษีตั้งต้นของสินค้า ตรวจ VAT ในใบเองด้วย")
    summary = {"seller": seller, "buyer": buyer, "seller_vat": s_vat, "buyer_vat": b_vat, "vat_rate": rate,
               "markup": markup, "cost_incl_vat": incl, "partner": partner[1] if isinstance(partner, list) else partner,
               "tax": tax.get("name") if tax else None, "lines": out_lines,
               "total_ex": r2(tot_ex), "total_vat": r2(tot_vat), "total_incl": r2(tot_ex + tot_vat),
               "buyer_cost": r2(tot_ex if (b_vat or not s_vat) else tot_ex + tot_vat)}
    mks = sorted({x["markup"] for x in out_lines})
    mk_txt = f"ต้นทุน+{mks[0]:g}%" if len(mks) == 1 else "ต้นทุน+Markup ตามรายการ (" + "/".join(f"{m:g}%" for m in mks) + ")"
    vat_txt = (f"VAT {rate:g}% {tot_vat:,.2f} (ผู้ซื้อ{'ขอคืนได้' if b_vat else 'ขอคืนไม่ได้ → เป็นต้นทุน'})" if s_vat
               else f"ไม่มี VAT ({seller} ไม่ได้จด VAT)")
    user = str(body.get("user") or "dp")
    pr_note = (f"🔁 ซื้อระหว่างบริษัท จาก {seller} · ราคา{mk_txt} · รวม {tot_ex:,.2f} บาท · {vat_txt}"
               + (f" · {body.get('note')}" if body.get("note") else "") + f" · เปิดจาก dp โดย {user}")

    # ---------- 4) PR ฝั่งผู้ซื้อ (dry-run ก่อนเสมอ เพื่อรู้ว่าจับคู่ได้ครบก่อนสร้าง SO) ----------
    td = body.get("target_date") or None
    prow = [{"id": i, "code": l.get("code"), "inv_id": l.get("inv_id"), "qty": float(l["qty"]), "whs": l.get("whs") or "EKW",
             "name": out_lines[i]["name"], "target_date": td, "urgency": body.get("urgency") or "high",
             "impact": body.get("impact") or "high", "location": body.get("location") or None, "pr_note": pr_note}
            for i, l in enumerate(lines_in)]
    with _Co(rpc, [bid]):
        pr_dry = await create_pr(rpc, bid, prow, cfg, dry_run=True, note=pr_note, uid=uid, submit=True)
    if not pr_dry.get("ok") or pr_dry.get("unmatched"):
        raise IcError(f"PR ฝั่ง {buyer} เปิดไม่ได้ — " + (pr_dry.get("error") or "; ".join(u["why"] for u in pr_dry.get("unmatched", []))[:400]))

    so_vals: dict[str, Any] = {"partner_id": partner[0] if isinstance(partner, list) else partner, "company_id": sid, "order_line": so_lines}
    if "origin" in sof:
        so_vals["origin"] = f"dp IC → {buyer}"
    if "commitment_date" in sof and td:
        so_vals["commitment_date"] = f"{td} 09:00:00"
    if "note" in sof:
        so_vals["note"] = f"ขายระหว่างบริษัทในเครือให้ {buyer} · {mk_txt} · {vat_txt} · เปิดจาก dp โดย {user}"
    if dry_run:
        return {"ok": True, "dry_run": True, **summary, "warn": warn, "pr_preview": {"lines": pr_dry.get("lines"), "location": pr_dry.get("location"), "detail": pr_dry.get("detail")}}

    # ---------- 5) สร้าง SO (ร่าง) ----------
    say("สร้าง SO (ใบเสนอราคา) ฝั่งผู้ขาย…")
    ctx = {"allowed_company_ids": [sid], "company_id": sid, "default_company_id": sid}
    with _Co(rpc, [sid]):
        try:
            so_id = await rpc.call(SO_MODEL, "create", [so_vals], {"context": ctx})
        except OdooError as e:
            raise IcError(f"Odoo ปฏิเสธการสร้าง SO ฝั่ง {seller} — {e}") from e
        so = (await rpc.read(SO_MODEL, [so_id], ["name", "state", "order_line", "amount_untaxed", "amount_tax", "amount_total"]) or [{}])[0]
        # ราคา/ภาษีที่ Odoo คำนวณทับ (pricelist / ภาษีตั้งต้นของสินค้า) → เขียนกลับให้ตรงที่คาด
        fixed = 0
        sl = await rpc.read(SOL_MODEL, so.get("order_line") or [], ["product_id", "price_unit"] + ([tax_f] if tax_f else []))
        want = {lv[2]["product_id"]: lv[2] for lv in so_lines}
        for x in sl:
            w = want.get((x.get("product_id") or [None])[0])
            if not w:
                continue
            upd: dict[str, Any] = {}
            if abs(float(x.get("price_unit") or 0) - w["price_unit"]) > 0.005:
                upd["price_unit"] = w["price_unit"]
            if tax_f and sorted(x.get(tax_f) or []) != sorted(w[tax_f][0][2]):
                upd[tax_f] = w[tax_f]
            if upd:
                await rpc.call(SOL_MODEL, "write", [[x["id"]], upd], {"context": ctx})
                fixed += 1
        if fixed:
            so = (await rpc.read(SO_MODEL, [so_id], ["name", "state", "amount_untaxed", "amount_tax", "amount_total"]) or [{}])[0]
    if fixed:
        warn.append(f"Odoo ใส่ราคา/ภาษีให้เองไม่ตรง {fixed} บรรทัด — บอทแก้กลับให้แล้ว")
    if not s_vat and float(so.get("amount_tax") or 0) > 0.009:
        warn.append(f"⚠ SO มีภาษี {so.get('amount_tax')} ทั้งที่ {seller} ไม่จด VAT — เปิดใบใน Odoo ลบภาษีออก")
    if s_vat and abs(float(so.get("amount_tax") or 0) - tot_vat) > max(0.05, len(out_lines) * 0.01):
        warn.append(f"VAT ใน SO {so.get('amount_tax')} ต่างจากที่คาด {tot_vat:,.2f} (ปัดเศษรายบรรทัด/ทั้งใบ)")
    if so.get("state") not in (None, "draft", "sent"):
        warn.append(f"⚠ SO สถานะ '{so.get('state')}' ไม่ใช่ร่าง — ตรวจใน Odoo")
    so_name = so.get("name") or f"#{so_id}"

    # ---------- 6) PR ฝั่งผู้ซื้อ (ส่งขออนุมัติ) ----------
    say("เปิด PR ฝั่งผู้ซื้อ…")
    for r in prow:
        r["pr_note"] = f"SO {so_name} · " + pr_note
    try:
        with _Co(rpc, [bid]):
            pr = await create_pr(rpc, bid, prow, cfg, dry_run=False, note=f"SO {so_name} · " + pr_note, uid=uid,
                                 submit=bool(body.get("submit", True)))
    except (PrCreateError, OdooError) as e:
        return {"ok": False, "dry_run": False, **summary, "so_id": so_id, "so_name": so_name, "so": so, "warn": warn,
                "error": f"เปิด SO {so_name} (ร่าง) แล้ว แต่ PR ฝั่ง {buyer} ไม่สำเร็จ — {e} · ลบ SO ร่างใน Odoo หรือเปิด PR เองโดยอ้าง {so_name}"}
    pr_name = pr.get("pr_name")
    if pr_name and "client_order_ref" in sof:
        try:
            with _Co(rpc, [sid]):
                await rpc.call(SO_MODEL, "write", [[so_id], {"client_order_ref": pr_name}], {"context": ctx})
        except OdooError as e:
            warn.append(f"ใส่เลข PR ใน Customer Reference ของ SO ไม่ได้ — {str(e)[:120]}")
    return {"ok": bool(pr.get("ok")), "dry_run": False, **summary, "warn": warn,
            "so_id": so_id, "so_name": so_name, "so_state": so.get("state"),
            "so_amount": {"untaxed": so.get("amount_untaxed"), "tax": so.get("amount_tax"), "total": so.get("amount_total")},
            "pr_id": pr.get("pr_id"), "pr_name": pr_name, "pr_state": pr.get("state"), "pr_submit": pr.get("submit_detail"),
            "error": pr.get("error"), "at": datetime.now(TH_TZ).strftime("%Y-%m-%d %H:%M")}
