"""
odoo/expiry.py — แกนกลางของฟีเจอร์ "⏳ วันหมดอายุ" (สต็อกคงเหลือรายล็อตพร้อมวันหมดอายุ จาก Odoo Inventory > Stock on hand)

ใช้ร่วมกัน 3 ทาง (เหมือน po_dates.py):
  1) แท็บ "⏳ วันหมดอายุ" ใน Review UI (ui/server.py: GET /api/expiry)
  2) ปุ่ม "📗 Export Excel" ในแท็บเดียวกัน (POST /api/export_expiry) → exports\\expiry_YYYYMMDD_HHMMSS.xlsx
  3) ปุ่ม "📧 ส่งอีเมลสรุป" (GET /api/expiry_summary พรีวิว / POST /api/mail/expiry ส่งจริง — คนกดยืนยันก่อนเสมอ)

READ-ONLY ล้วน — เรียกแค่ search_read / read เท่านั้น ไม่กดปุ่ม ไม่เปลี่ยน state ใดๆ ใน Odoo

ข้อเท็จจริงจากการสำรวจ 10/09/2026 (Claude-in-Chrome, read-only):
  - stock.quant 1 แถว = สินค้า × location × lot  · กรอง location_id.usage = internal, quantity > 0, lot_id ตั้งค่า
    (ณ วันสำรวจ 13,141 แถว ทุกแถวมีวันหมดอายุ · หมดอายุแล้วแต่ยังมีของ 884 แถว ส่วนใหญ่อยู่ EKW-CNI/RHO และ /SHO)
  - วันหมดอายุที่เชื่อถือได้ = **stock.lot.expiration_date** (datetime UTC) — ห้ามใช้ stock.quant.expiration_date
    ตรงๆ เพราะแถวที่ไม่มี lot มีค่าขยะ "2026-07-06 05:18:xx" ค้างอยู่ (เหมือนมี script เขียนทับตอน migrate)
    · stock.quant.expiry_date (custom, related lot_id.expiration_date, ไม่ stored) ให้ค่าเดียวกับ lot จึงไม่ต้องใช้
  - Odoo เก็บ datetime เป็น UTC → หน้าจอ Odoo แสดงเวลาไทย (+7) · "2026-04-29 17:00:00" ใน DB = 30/04/2026 บนหน้าจอ
    → แปลง +7 ชม. ก่อนตัดเป็นวันที่ ไม่งั้นวันหมดอายุจะเพี้ยนไป 1 วันจากที่ทีมเห็นใน Odoo
  - stock.lot ยังมี use_date (Best before), removal_date, alert_date, manufacturing_date (date ไม่ใช่ datetime)
  - product.product.ref_old_id = รหัส SLC-MASTER-INV (ตรงกับ dp) · default_code = รหัส Odoo เช่น FGP-83-J01005-00
  - สินค้าของ Lumie House (company 9) เป็นคนละ product.product กับของ Aesthetic Answer แม้ default_code เดียวกัน
"""
from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .category import categories_in, category_label, tag  # noqa: F401  (หมวดตาม Prefix + กฎ TIP = Warranty)

TH_TZ = timezone(timedelta(hours=7))  # เครื่องผู้ใช้ไม่มี tzdata (ดู CLAUDE.md) ห้ามใช้ ZoneInfo

DEFAULT_WARN_DAYS = 90     # ≤ ค่านี้ = "ใกล้หมดอายุ" (ส้ม/ตัวหนา) — เจ้าของเลือก 10/09/2026, แก้ได้ที่ config.yaml → expiry.warn_days
DEFAULT_WATCH_DAYS = 180   # ≤ ค่านี้ = "เฝ้าระวัง" (เหลือง) — config.yaml → expiry.watch_days
STATUS_LABEL = {"expired": "หมดอายุแล้ว", "soon": "ใกล้หมดอายุ", "watch": "เฝ้าระวัง", "ok": "ปกติ"}
# สินค้า TIP (Ulthera Tip ฯลฯ) = ไม่หมดอายุแต่มีวันหมดประกัน → ใช้คำว่า Warranty Expire (4/11/2026)
WARRANTY_STATUS_LABEL = {"expired": "หมดประกัน", "soon": "ใกล้หมดประกัน", "watch": "เฝ้าระวัง (ประกัน)", "ok": "ปกติ"}


def status_label(r: dict) -> str:
    """ป้ายสถานะของแถว — แถว warranty (ชื่อมี TIP) ใช้คำว่า "หมดประกัน/ใกล้หมดประกัน" แทน "หมดอายุ" """
    st = r.get("status")
    return (WARRANTY_STATUS_LABEL if r.get("warranty") else STATUS_LABEL).get(st, st)


STATUS_ORDER = {"expired": 0, "soon": 1, "watch": 2, "ok": 3}

# ประเภทของ location — ตอบคำถาม "ของกองนี้เป็นงานของใคร" (สำรวจจริง 15/09/2026: ของหมดอายุ 876 แถว
# อยู่คลังกลาง EKW-CNI แค่ 5 แถว · อยู่ที่พักรอคืน/ทำลาย (…/RHO, …/SHO) 575 แถว · อยู่สาขา/ห้องทรีตเมนต์ 281 แถว)
# ถ้าส่งอีเมลรวมหมดไปหาจัดซื้อ = ส่งงานที่ไม่ใช่ของเขา 871 จาก 876 แถว
DEFAULT_LOC_KINDS = {"warehouse": ["EKW-CNI"], "quarantine": ["/RHO", "/SHO"]}
LOC_KIND_LABEL = {"warehouse": "คลังกลาง", "quarantine": "พักรอคืน/ทำลาย", "branch": "สาขา/ห้องทรีตเมนต์"}
LOC_KIND_ORDER = ["warehouse", "branch", "quarantine"]


def classify_location(name: str, kinds: dict | None = None) -> str:
    """ชื่อ location → warehouse / quarantine / branch
    เช็ค quarantine ก่อนเสมอ เพราะ "EKW-CNI/RHO" ขึ้นต้นด้วยชื่อคลังกลางแต่เป็นที่พักของรอทำลาย"""
    k = kinds or DEFAULT_LOC_KINDS
    n = (name or "").strip()
    if any(pat in n for pat in (k.get("quarantine") or [])):
        return "quarantine"
    if any(n == pat or n.startswith(pat + "/") or n == pat for pat in (k.get("warehouse") or [])):
        return "warehouse"
    return "branch"


def _today() -> datetime:
    return datetime.now(TH_TZ).replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)


def utc_to_th_date(value) -> str | None:
    """datetime string จาก Odoo (UTC, 'YYYY-MM-DD HH:MM:SS') → วันที่ไทย 'YYYY-MM-DD' (+7 ชม.) · False/None → None
    ค่าที่เป็น date ล้วน ('YYYY-MM-DD') คืนตามเดิม"""
    if not value:
        return None
    s = str(value)
    if len(s) <= 10:
        return s[:10]
    try:
        d = datetime.strptime(s[:19], "%Y-%m-%d %H:%M:%S") + timedelta(hours=7)
    except ValueError:
        return s[:10]
    return d.strftime("%Y-%m-%d")


def classify(days: int | None, warn_days: int = DEFAULT_WARN_DAYS, watch_days: int = DEFAULT_WATCH_DAYS) -> str:
    """days = จำนวนวันที่เหลือก่อนหมดอายุ (ลบ = หมดแล้ว) → expired / soon / watch / ok (None = ok เพราะไม่มีวันหมดอายุ)"""
    if days is None:
        return "ok"
    if days < 0:
        return "expired"
    if days <= warn_days:
        return "soon"
    if days <= watch_days:
        return "watch"
    return "ok"


def filter_companies(rows: list[dict], company_ids: list[int] | None) -> tuple[list[dict], int]:
    """เก็บเฉพาะบริษัทที่ระบุ (None/[] = ทุกบริษัท) — คืน (แถวที่เหลือ, จำนวนที่ซ่อน) · ตั้งค่าที่ config.yaml → expiry.companies"""
    if not company_ids:
        return list(rows), 0
    ids = {int(c) for c in company_ids}
    kept = [r for r in rows if r.get("company_id") in ids]
    return kept, len(rows) - len(kept)


def companies_in(rows: list[dict]) -> list[dict]:
    """[{id, name, n}] สำหรับ dropdown บริษัทในหน้า UI (สร้างจากข้อมูลจริง ไม่ hardcode)"""
    seen: dict[int, dict] = {}
    for r in rows:
        cid = r.get("company_id")
        if cid is None:
            continue
        cur = seen.setdefault(cid, {"id": cid, "name": r.get("company") or str(cid), "n": 0})
        cur["n"] += 1
    return sorted(seen.values(), key=lambda c: c["id"])


def locations_in(rows: list[dict]) -> list[dict]:
    """[{name, n}] location ที่มีในข้อมูล เรียงตามชื่อ — ให้หน้า UI ทำ dropdown"""
    seen: dict[str, int] = {}
    for r in rows:
        seen[r.get("location") or ""] = seen.get(r.get("location") or "", 0) + 1
    return [{"name": k, "n": v} for k, v in sorted(seen.items())]


def row_key(r: dict) -> str:
    """กุญแจประจำแถว (สินค้า × lot × location) ใช้ผูกสถานะการตรวจสอบกับ Warehouse — ดู odoo/expiry_check.py
    ใช้ id ของ Odoo เป็นหลักเพราะคงที่ข้ามการรีเฟรช (quant_id ไม่คงที่ — Odoo รวม/แยก quant ได้)
    ถ้าไม่มี id (ข้อมูลเก่า/เทสต์) ถอยมาใช้ข้อความ"""
    pid, lid, locid = r.get("product_id"), r.get("lot_id"), r.get("location_id")
    if pid and lid and locid:
        return f"{pid}:{lid}:{locid}"
    return "t:{}|{}|{}".format(r.get("product_code") or r.get("code") or "", r.get("lot") or "", r.get("location") or "")


def expired_year_of(r: dict) -> int | None:
    """ปี ค.ศ. ของวันหมดอายุ (None ถ้าไม่มีวันหมดอายุ)"""
    exp = str(r.get("exp") or "")
    try:
        return int(exp[:4])
    except ValueError:
        return None


def filter_rows(rows: list[dict], horizon: str = "watch", location: str | None = None, q: str | None = None,
                expired_scope: str = "year", loc_kind=None, active=None, category=None) -> list[dict]:
    """
    ตัวกรองที่หน้า UI / Export / อีเมล ใช้ร่วมกัน
      horizon: "expired" = เฉพาะหมดอายุแล้ว · "soon" = หมดอายุแล้ว + ≤ warn_days · "watch" (ค่าเริ่มต้น) = + ≤ watch_days · "all" = ทุกแถว
      location: ชื่อ location (ตรงตัว) หรือ None = ทุก location
      q: ค้นหาแบบ contains (ไม่สนตัวพิมพ์) ในรหัส / ชื่อสินค้า / เลข lot
      expired_scope: "year" (ค่าเริ่มต้น) = กลุ่ม "หมดอายุแล้ว" เอาเฉพาะที่หมดอายุ**ในปีปัจจุบัน** · "all" = เอาของเก่าทุกปีด้วย
        (เจ้าของสั่ง 11/09/2026: "เอาแค่เฉพาะปัจจุบันก็พอ" — ของที่หมดอายุปีก่อนๆ ส่วนใหญ่อยู่ location พักของรอทำลาย
         ไม่ใช่งานที่ต้องไล่ตอนนี้ · ยังดูได้โดยติ๊ก "รวมของเก่า" ในหน้าจอ)
      active: กรองตามสถานะที่ทีม Demand Planning ตั้งไว้ (มาจาก dp ไม่ใช่ Odoo — ดู attach_active())
        "active" = เฉพาะที่ยังใช้อยู่ · "INACTIVE" = เฉพาะที่ทีมเลิกใช้แล้ว · "unknown" = ไม่มีในไฟล์ Master
        None/"" = ไม่กรอง · รับ list ได้ด้วย (เผื่อหน้าจอทำเป็น checkbox ติ๊กหลายอัน)
    """
    from .category import filter_category
    rows = filter_category(rows, category)   # หมวดตาม Prefix รหัส Odoo (CSA/FGC/FGP/FGS/FM1/FM2/FM3) — ว่าง = ทุกหมวด
    hz = horizon or "watch"
    keep = {"expired": {"expired"}, "soon": {"expired", "soon"}, "watch": {"expired", "soon", "watch"}}.get(hz)
    # loc_kind รับได้ทั้งค่าเดียว ("branch") และหลายค่า (["warehouse", "branch"]) — หน้าจอเป็น checkbox ติ๊กได้หลายอัน
    if loc_kind:
        kinds_keep = {loc_kind} if isinstance(loc_kind, str) else set(loc_kind)
        kinds_keep = {k for k in kinds_keep if k} or None
    else:
        kinds_keep = None
    if active:
        act_keep = {active} if isinstance(active, str) else set(active)
        act_keep = {a for a in act_keep if a} or None
    else:
        act_keep = None
    # horizon "all" = "ทุกล็อต" จริงๆ — ไม่ตัดของเก่าทิ้ง (dp export ใช้ทางนี้ ต้องได้ครบทุกล็อต)
    year_only = hz != "all" and (expired_scope or "year") != "all"
    this_year = _today().year
    out = []
    ql = (q or "").strip().lower()
    for r in rows:
        if keep is not None and r.get("status") not in keep:
            continue
        if year_only and r.get("status") == "expired":
            y = expired_year_of(r)
            if y is not None and y < this_year:
                continue
        if location and r.get("location") != location:
            continue
        if kinds_keep is not None and r.get("loc_kind") not in kinds_keep:
            continue
        if act_keep is not None and (r.get("active") or "unknown") not in act_keep:
            continue
        if ql and not any(ql in str(r.get(k) or "").lower() for k in ("code", "product_code", "product", "lot")):
            continue
        out.append(r)
    return out


def filter_excluded(rows: list[dict], codes=None, name_contains=None) -> tuple[list[dict], int]:
    """ตัดสินค้าที่ทีมไม่ใช้แล้วออก ตาม config.yaml → expiry.exclude_codes / expiry.exclude_name_contains
    คืน (แถวที่เหลือ, จำนวนที่ตัดออก) · ค่าว่าง = ไม่ตัดอะไรเลย (ค่าเริ่มต้น — ไม่ซ่อนข้อมูลโดยไม่มีคนสั่ง)
    เทียบ code ทั้ง ref_old_id (SLC-MASTER-INV) และ default_code (รหัส Odoo) แบบไม่สนตัวพิมพ์"""
    cs = {str(c).strip().lower() for c in (codes or []) if str(c).strip()}
    ns = [str(n).strip().lower() for n in (name_contains or []) if str(n).strip()]
    if not cs and not ns:
        return list(rows), 0
    kept = []
    for r in rows:
        code_hit = cs and ((r.get("code") or "").lower() in cs or (r.get("product_code") or "").lower() in cs)
        name_hit = ns and any(n in (r.get("product") or "").lower() for n in ns)
        if code_hit or name_hit:
            continue
        kept.append(r)
    return kept, len(rows) - len(kept)


# สถานะที่ "ทีม Demand Planning" ตั้งไว้ (คอลัมน์ Type ในไฟล์ Master → dp.items.active)
# **ไม่มีใน Odoo** — ตรวจแล้ว 17/09/2026: product.active / sale_ok / purchase_ok เป็น true หมด แม้ตัวที่ทีมเลิกใช้
ACTIVE_LABEL = {"active": "ใช้อยู่", "INACTIVE": "เลิกใช้แล้ว (INACTIVE)", "unknown": "ไม่มีในไฟล์ Master"}
ACTIVE_ORDER = ["active", "INACTIVE", "unknown"]


def attach_active(rows: list[dict], status_map: dict) -> int:
    """ใส่ field `active` ให้ทุกแถวจากแผนที่ {รหัส: "active"|"INACTIVE"} ที่ดึงมาจาก dp
    จับคู่ด้วย code (SLC-MASTER-INV) ก่อน ถ้าไม่เจอค่อยใช้ product_code (New Inventory ID)
    — ไฟล์ Master เก็บรหัสสองชุดคนละคอลัมน์และ 80% ไม่เท่ากัน จึงต้องลองทั้งคู่
    แถวที่ไม่เจอในแผนที่ = "unknown" (มีของในสต็อกแต่ไม่อยู่ในไฟล์ Master ของทีม)
    คืนจำนวนแถวที่จับคู่ได้"""
    hit = 0
    for r in rows:
        st = ""
        for key in (r.get("code"), r.get("product_code")):
            k = str(key or "").strip()
            if k and k in status_map:
                st = status_map[k]
                break
        r["active"] = st or "unknown"
        r["active_label"] = ACTIVE_LABEL.get(r["active"], "")
        hit += 1 if st else 0
    return hit


def count_by_active(rows: list[dict]) -> dict:
    """นับแถวตามสถานะ ใช้โชว์ข้างตัวกรอง — {"active": n, "INACTIVE": n, "unknown": n}"""
    out = {k: 0 for k in ACTIVE_ORDER}
    for r in rows:
        k = r.get("active") or "unknown"
        out[k] = out.get(k, 0) + 1
    return out


def count_by_kind(rows: list[dict]) -> dict:
    """นับแถวตามประเภทที่เก็บ เรียงตาม LOC_KIND_ORDER — ใช้เป็นข้อมูลกราฟวงกลม (ของกองนี้เป็นงานของใคร)"""
    out = {k: 0 for k in LOC_KIND_ORDER}
    for r in rows:
        k = r.get("loc_kind") or "branch"
        out[k] = out.get(k, 0) + 1
    return out


def count_old_expired(rows: list[dict]) -> int:
    """จำนวนแถวที่หมดอายุ**ก่อน**ปีปัจจุบัน (ที่ถูกซ่อนเมื่อ expired_scope="year") — เอาไปบอกผู้ใช้ว่าซ่อนอยู่กี่แถว"""
    this_year = _today().year
    n = 0
    for r in rows:
        if r.get("status") != "expired":
            continue
        y = expired_year_of(r)
        if y is not None and y < this_year:
            n += 1
    return n


def summarize(rows: list[dict]) -> dict:
    """นับจำนวนแถว/จำนวนชิ้นต่อสถานะ → {"rows": n, "qty": q, "by_status": {expired: {rows, qty}, ...}, "lots": n, "products": n}"""
    by: dict[str, dict] = {s: {"rows": 0, "qty": 0.0} for s in STATUS_ORDER}
    for r in rows:
        s = by.setdefault(r.get("status") or "ok", {"rows": 0, "qty": 0.0})
        s["rows"] += 1
        s["qty"] += float(r.get("qty") or 0)
    by_uom: dict[str, dict] = {}
    for r in rows:
        u = by_uom.setdefault(r.get("uom") or "?", {"rows": 0, "qty": 0.0})
        u["rows"] += 1
        u["qty"] += float(r.get("qty") or 0)
    for v in by_uom.values():
        v["qty"] = round(v["qty"], 3)
    by_kind = {k: 0 for k in LOC_KIND_ORDER}
    for r in rows:
        by_kind[r.get("loc_kind") or "branch"] = by_kind.get(r.get("loc_kind") or "branch", 0) + 1
    return {"rows": len(rows), "qty": round(sum(float(r.get("qty") or 0) for r in rows), 3), "by_status": by,
            "by_uom": dict(sorted(by_uom.items(), key=lambda kv: -kv[1]["rows"])), "by_kind": by_kind,
            "lots": len({r.get("lot_id") for r in rows}), "products": len({r.get("product_id") for r in rows})}


async def _read_chunked(rpc, model: str, ids: list[int], fields: list[str], size: int = 2000) -> list[dict]:
    out: list[dict] = []
    for i in range(0, len(ids), size):
        out.extend(await rpc.read(model, ids[i:i + size], fields))
    return out


async def fetch_expiry_rows(rpc, warn_days: int = DEFAULT_WARN_DAYS, watch_days: int = DEFAULT_WATCH_DAYS,
                            loc_kinds: dict | None = None) -> list[dict]:
    """
    ดึงสต็อกคงเหลือรายล็อตทั้งหมด (ทุก location ภายใน, quantity > 0, มี lot) พร้อมวันหมดอายุจาก stock.lot
    คืน list เรียงตามวันหมดอายุ (หมดแล้ว/ใกล้สุดก่อน) แต่ละแถว:
      {quant_id, company_id, company, product_id, code, product_code, product, lot_id, lot, location_id, location,
       qty, reserved, in_date, mfg, exp, use_date, removal_date, days, status}
      - code = ref_old_id (SLC-MASTER-INV, "" ถ้าไม่มี) · product_code = default_code
      - exp / in_date / use_date / removal_date = วันที่ไทย "YYYY-MM-DD" (แปลงจาก UTC แล้ว) หรือ None
      - days = วันที่เหลือก่อนหมดอายุ (ลบ = หมดแล้ว) · status = expired / soon / watch / ok
    หมายเหตุ: rpc.company_ids ต้องถูกตั้งไว้แล้ว (context.allowed_company_ids) ไม่งั้นจะเห็นแค่บริษัทเดียว
    """
    quants = await rpc.search_read(
        "stock.quant",
        [["location_id.usage", "=", "internal"], ["quantity", ">", 0], ["lot_id", "!=", False]],
        ["product_id", "location_id", "lot_id", "quantity", "reserved_quantity", "in_date", "company_id"],
        limit=50000, order="id asc")
    if not quants:
        return []

    lot_ids = sorted({q["lot_id"][0] for q in quants if q.get("lot_id")})
    lots = await _read_chunked(rpc, "stock.lot", lot_ids,
                               ["name", "expiration_date", "use_date", "removal_date", "manufacturing_date"])
    lot_by_id = {l["id"]: l for l in lots}

    product_ids = sorted({q["product_id"][0] for q in quants if q.get("product_id")})
    products = await _read_chunked(rpc, "product.product", product_ids, ["ref_old_id", "default_code", "name", "uom_id"])
    product_by_id = {p["id"]: p for p in products}

    today = _today()
    out = []
    for q in quants:
        lot = lot_by_id.get(q["lot_id"][0], {}) if q.get("lot_id") else {}
        prod = product_by_id.get(q["product_id"][0], {}) if q.get("product_id") else {}
        exp = utc_to_th_date(lot.get("expiration_date"))
        days = (datetime.strptime(exp, "%Y-%m-%d") - today).days if exp else None
        out.append(tag({
            "quant_id": q["id"],
            "company_id": q["company_id"][0] if q.get("company_id") else None,
            "company": q["company_id"][1] if q.get("company_id") else "",
            "product_id": q["product_id"][0] if q.get("product_id") else None,
            "code": (prod.get("ref_old_id") or "").strip(),
            "product_code": (prod.get("default_code") or "").strip(),
            "product": prod.get("name") or (q["product_id"][1] if q.get("product_id") else ""),
            # หน่วยนับ — **จำเป็น** เพราะ SLC ใช้หลายหน่วยปนกัน (Shot / Unit / pc / g / ml / Pack of N ...)
            # ตัวเลข "จำนวน" ของคนละหน่วยห้ามบวกกัน ดู summarize()["by_uom"]
            "uom": (prod.get("uom_id") or [None, ""])[1] if prod.get("uom_id") else "",
            "lot_id": q["lot_id"][0] if q.get("lot_id") else None,
            "lot": lot.get("name") or (q["lot_id"][1] if q.get("lot_id") else ""),
            "location_id": q["location_id"][0] if q.get("location_id") else None,
            "location": q["location_id"][1] if q.get("location_id") else "",
            "loc_kind": classify_location(q["location_id"][1] if q.get("location_id") else "", loc_kinds),
            "qty": q.get("quantity") or 0,
            "reserved": q.get("reserved_quantity") or 0,
            "in_date": utc_to_th_date(q.get("in_date")),
            "mfg": utc_to_th_date(lot.get("manufacturing_date")),
            "exp": exp,
            "use_date": utc_to_th_date(lot.get("use_date")),
            "removal_date": utc_to_th_date(lot.get("removal_date")),
            "days": days,
            "status": classify(days, warn_days, watch_days),
        }, prod.get("default_code"), prod.get("name") or (q["product_id"][1] if q.get("product_id") else "")))
    out.sort(key=lambda r: (r["exp"] or "9999-99-99", r["location"], r["product"]))
    return out


# company id ใน Odoo → ชื่อบริษัทที่ dp ใช้เป็นกุญแจ (dp แยกข้อมูล SLC / Lumie ด้วยคำนี้ ดู CLAUDE.md ของ dp)
DP_COMPANY = {1: "SLC", 2: "Claire", 3: "AAS", 4: "InterLab", 9: "Lumie", 15: "LumieLab"}   # ครบทุกบริษัท 20/10/2026 (เดิม 1,9 · บริษัทอื่นถูกเดาเป็น SLC ใน dp_sync.push_lots)
DP_LOT_COLUMNS = ["company", "code", "product_code", "product", "lot", "location", "qty", "reserved", "exp", "mfg", "in_date"]


def build_expiry_dp_export(rows: list[dict], out_dir: Path) -> dict:
    """
    เขียนไฟล์ exports\\expiry_dp_YYYYMMDD_HHMMSS.csv ให้ลากเข้าเว็บ dp (หน้า "อัปเดตข้อมูล" ช่อง "④ Lot / วันหมดอายุ จาก Odoo")
    rows = ทุกล็อตที่มีของ (ผ่านตัวกรองบริษัทแล้ว — ไม่กรองช่วง/location เพราะ dp ต้องการภาพรวมทั้งหมด)
    คอลัมน์: company (SLC/Lumie), code (SLC-MASTER-INV = items.code ของ dp), product_code (default_code = New Inventory ID ของ dp),
             product, lot, location, qty, reserved, exp, mfg, in_date  — วันที่เป็นเวลาไทย YYYY-MM-DD แล้ว
    คืน {path, rows, companies: {SLC: n, Lumie: n}, no_code}  (path=None ถ้าไม่มีแถว) · no_code = แถวที่ไม่มีทั้ง 2 รหัส (dp จับคู่ไม่ได้)
    """
    res = {"path": None, "rows": len(rows), "companies": {}, "no_code": 0}
    if not rows:
        return res
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(TH_TZ).strftime("%Y%m%d_%H%M%S")
    p = out_dir / f"expiry_dp_{ts}.csv"
    with p.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(DP_LOT_COLUMNS)
        for r in rows:
            co = DP_COMPANY.get(r.get("company_id"), r.get("company") or "")
            res["companies"][co] = res["companies"].get(co, 0) + 1
            if not (r.get("code") or r.get("product_code")):
                res["no_code"] += 1
            w.writerow([co, r.get("code") or "", r.get("product_code") or "", r.get("product") or "", r.get("lot") or "",
                        r.get("location") or "", r.get("qty") or 0, r.get("reserved") or 0, r.get("exp") or "", r.get("mfg") or "",
                        r.get("in_date") or ""])
    res["path"] = str(p)
    return res


# ------------------------------------------------------------------ ต้นทุนต่อหน่วย / มูลค่าคงเหลือ (3 พ.ย. 2569)
# เจ้าของ: "ขอเพิ่ม Column Amount Per unit ฉันอยากรู้ว่าต้นทุนมันจมไปเท่าไร" → ใช้เฉพาะตอน Export Excel (ไม่กระทบแท็บ/อีเมล/dp)
# ต้นทุนเลือกแบบเดียวกับ master_sync.pick_cost: Cost บนฟอร์มสินค้า (standard_price ต่อบริษัท) → ต้นทุนเฉลี่ย (avg_cost)
#   → ราคาซื้อ PO ล่าสุด (master_sync.fetch_last_po_cost) · ไม่มีเลย = ว่าง (ไม่เดา 0)
# standard_price เป็นค่า "ต่อบริษัท" → อ่านทีละบริษัทโดยสลับ rpc.company_ids แล้ว **คืนค่าเดิมเสมอ** (try/finally — บั๊ก 21/09)
COST_SRC_LABEL = {"std": "Cost ในสินค้า", "avg": "ต้นทุนเฉลี่ย", "po": "PO ล่าสุด", "": "ไม่มีต้นทุน"}


async def attach_costs(rpc, rows: list[dict], progress=None) -> dict:
    """เติม cost_unit / cost_src / value (= qty × cost_unit) ให้ทุกแถว · คืน {with_cost, no_cost, value}"""
    from .master_sync import fetch_last_po_cost
    say = progress or (lambda _m: None)
    by_co: dict[int, set] = {}
    for r in rows:
        if r.get("company_id") and r.get("product_id"):
            by_co.setdefault(int(r["company_id"]), set()).add(int(r["product_id"]))
    cost: dict[tuple[int, int], tuple[float, str]] = {}
    prev = list(getattr(rpc, "company_ids", None) or [])
    try:
        for cid, pids in by_co.items():
            rpc.company_ids = [cid]
            ids = sorted(pids)
            try:
                prods = await _read_chunked(rpc, "product.product", ids, ["standard_price", "avg_cost"])
            except Exception:  # noqa: BLE001 — ไม่มี avg_cost → ใช้ standard_price อย่างเดียว
                prods = await _read_chunked(rpc, "product.product", ids, ["standard_price"])
            for pr in prods:
                std, avg = float(pr.get("standard_price") or 0), float(pr.get("avg_cost") or 0)
                if std > 0:
                    cost[(cid, pr["id"])] = (std, "std")
                elif avg > 0:
                    cost[(cid, pr["id"])] = (round(avg, 4), "avg")
            missing = [pid for pid in ids if (cid, pid) not in cost]
            if missing:
                po = await fetch_last_po_cost(rpc, missing, cid, say)
                for pid, v in po.items():
                    cost[(cid, pid)] = (float(v["unit"]), "po")
    finally:
        rpc.company_ids = prev
    total, n_cost = 0.0, 0
    for r in rows:
        cu, src = cost.get((int(r.get("company_id") or 0), int(r.get("product_id") or 0)), (None, ""))
        r["cost_unit"] = round(cu, 4) if cu else None
        r["cost_src"] = src
        r["value"] = round(float(r.get("qty") or 0) * cu, 2) if cu else None
        if cu:
            n_cost += 1
            total += r["value"]
    return {"with_cost": n_cost, "no_cost": len(rows) - n_cost, "value": round(total, 2)}


def build_expiry_export(rows: list[dict], out_dir: Path, scope: str = "", warn_days: int = DEFAULT_WARN_DAYS,
                        watch_days: int = DEFAULT_WATCH_DAYS) -> dict:
    """
    เขียนไฟล์ exports\\expiry_YYYYMMDD_HHMMSS.xlsx (3 ชีต: รายการ / สรุปต่อ location / สรุปต่อสินค้า)
    ถ้าไม่มี openpyxl จะเขียน .csv แทน (ชีตรายการอย่างเดียว) · rows = แถวที่ผ่านตัวกรองแล้ว (filter_rows)
    คืน {path, rows, expired, soon, watch, format}  (path=None ถ้าไม่มีแถว)
    """
    for r in rows:                      # ป้ายภาษาไทยของประเภทที่เก็บ ใช้ในไฟล์ Excel
        r["loc_kind_label"] = LOC_KIND_LABEL.get(r.get("loc_kind") or "branch", "")
        r["date_kind"] = "Warranty Expire" if r.get("warranty") else "Expiry"   # TIP = วันหมดประกัน (4/11/2026)
        r["status_text"] = status_label(r)
    summ = summarize(rows)
    vsum = lambda st=None: round(sum(float(r.get("value") or 0) for r in rows if st is None or r.get("status") == st), 2)   # noqa: E731
    res = {"path": None, "rows": len(rows), "format": None,
           "expired": summ["by_status"]["expired"]["rows"], "soon": summ["by_status"]["soon"]["rows"],
           "watch": summ["by_status"]["watch"]["rows"],
           # มูลค่า = None ถ้าไม่ได้เรียก attach_costs (อ่านต้นทุนไม่ได้) — อย่าโชว์ 0 บาทหลอกตา
           **({"value": vsum(), "value_expired": vsum("expired"), "value_soon": vsum("soon")} if any("cost_unit" in r for r in rows)
              else {"value": None, "value_expired": None, "value_soon": None}),
           "no_cost": sum(1 for r in rows if "cost_unit" in r and not r.get("cost_unit"))}
    for r in rows:
        r["cost_src_label"] = COST_SRC_LABEL.get(r.get("cost_src") or "", "") if "cost_src" in r else ""
    if not rows:
        return res
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(TH_TZ).strftime("%Y%m%d_%H%M%S")
    cols = [("status", "สถานะ"), ("days", "เหลือ (วัน)"), ("exp", "วันหมดอายุ / Warranty Expire"), ("date_kind", "ชนิดวันที่"), ("code", "รหัส SLC-MASTER-INV"),
            ("product_code", "รหัส Odoo"), ("category_label", "หมวด (Category)"), ("product", "สินค้า"), ("lot", "Lot"), ("location", "Location"), ("loc_kind_label", "ประเภทที่เก็บ"),
            ("company", "บริษัท"), ("active_label", "สถานะสินค้า (ทีม DP)"), ("qty", "จำนวน"), ("uom", "หน่วย"), ("cost_unit", "ต้นทุน/หน่วย (บาท)"), ("value", "มูลค่าคงเหลือ (บาท)"), ("cost_src_label", "ที่มาต้นทุน"), ("reserved", "จองแล้ว"), ("mfg", "วันผลิต"),
            ("in_date", "วันรับเข้า"), ("use_date", "Best before"), ("removal_date", "Removal date")]
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError:
        p = out_dir / f"expiry_{ts}.csv"
        with p.open("w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow([h for _, h in cols])
            for r in rows:
                w.writerow([r.get("status_text") if k == "status" else (r.get(k) if r.get(k) is not None else "") for k, _ in cols])
        res.update({"path": str(p), "format": "csv"})
        return res

    p = out_dir / f"expiry_{ts}.xlsx"
    wb = Workbook()
    head_font, head_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F4E78")
    fills = {"expired": PatternFill("solid", fgColor="FEE2E2"), "soon": PatternFill("solid", fgColor="FFEDD5"),
             "watch": PatternFill("solid", fgColor="FEF9C3")}
    now = datetime.now(TH_TZ)

    ws = wb.active
    ws.title = "รายการ"
    ws.append([f"สต็อกคงเหลือรายล็อต + วันหมดอายุ — {scope or 'ทั้งหมด'}",
               f"ดึงจาก Odoo (stock.quant + stock.lot.expiration_date, เวลาไทย) {now:%d/%m/%Y %H:%M}",
               f"เกณฑ์: ใกล้หมดอายุ ≤ {warn_days} วัน · เฝ้าระวัง ≤ {watch_days} วัน",
               "หน่วยนับปนกัน (Shot / Unit / pc / g / ml / Pack of N ...) — ห้ามบวกคอลัมน์ 'จำนวน' ข้ามหน่วย ดูชีต 'สรุปต่อหน่วยนับ'",
               (f"มูลค่าคงเหลือรวม {res['value']:,.2f} บาท (หมดอายุแล้ว {res['value_expired']:,.2f} · ใกล้หมดอายุ {res['value_soon']:,.2f})"
                + (f" · {res['no_cost']} แถวไม่มีต้นทุนในระบบ (ไม่นับในยอด)" if res["no_cost"] else "")) if res["value"] is not None
               else "อ่านต้นทุนจาก Odoo ไม่ได้รอบนี้ — คอลัมน์มูลค่าว่าง"])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([h for _, h in cols])
    for c in ws[2]:
        c.font, c.fill = head_font, head_fill
        c.alignment = Alignment(vertical="center")
    for r in rows:
        ws.append([r.get("status_text") if k == "status" else (r.get(k) if r.get(k) is not None else "")
                   for k, _ in cols])
        f = fills.get(r.get("status"))
        if f:
            for c in ws[ws.max_row][:3]:
                c.fill = f
    keys = [k for k, _ in cols]
    for k, w in {"status": 14, "days": 10, "exp": 16, "date_kind": 16, "code": 20, "product_code": 20, "category_label": 30, "product": 46, "lot": 16,
                 "location": 16, "loc_kind_label": 22, "company": 10, "active_label": 12, "qty": 12, "uom": 12}.items():
        ws.column_dimensions[get_column_letter(keys.index(k) + 1)].width = w
    for k, w, fmt in (("cost_unit", 16, "#,##0.00"), ("value", 18, "#,##0.00"), ("cost_src_label", 14, None)):
        ci = keys.index(k) + 1
        ws.column_dimensions[get_column_letter(ci)].width = w
        if fmt:
            for (cell,) in ws.iter_rows(min_row=3, min_col=ci, max_col=ci):
                cell.number_format = fmt
    ws.freeze_panes = "A3"
    ws.auto_filter.ref = f"A2:{get_column_letter(len(cols))}{ws.max_row}"

    def _sheet(title: str, key: str, label: str, widths: list[int]):
        w2 = wb.create_sheet(title)
        w2.append([label, "แถว (lot×location)", "หมดอายุแล้ว (แถว)", "หมดอายุแล้ว (ชิ้น)", f"≤{warn_days} วัน (แถว)",
                   f"≤{warn_days} วัน (ชิ้น)", f"≤{watch_days} วัน (แถว)", "จำนวนรวม (ชิ้น)", "หมดอายุใกล้สุด",
                   "มูลค่ารวม (บาท)", "มูลค่าหมดอายุแล้ว (บาท)", f"มูลค่า ≤{warn_days} วัน (บาท)"])
        for c in w2[1]:
            c.font, c.fill = head_font, head_fill
        agg: dict[str, dict] = {}
        for r in rows:
            k = r.get(key) or ""
            a = agg.setdefault(k, {"n": 0, "exp_n": 0, "exp_q": 0.0, "soon_n": 0, "soon_q": 0.0, "watch_n": 0, "qty": 0.0, "min": None,
                                   "v": 0.0, "v_exp": 0.0, "v_soon": 0.0})
            a["n"] += 1
            v = float(r.get("value") or 0)
            a["v"] += v
            a["v_exp"] += v if r.get("status") == "expired" else 0
            a["v_soon"] += v if r.get("status") == "soon" else 0
            a["qty"] += float(r.get("qty") or 0)
            if r.get("status") == "expired":
                a["exp_n"] += 1; a["exp_q"] += float(r.get("qty") or 0)
            elif r.get("status") == "soon":
                a["soon_n"] += 1; a["soon_q"] += float(r.get("qty") or 0)
            elif r.get("status") == "watch":
                a["watch_n"] += 1
            if r.get("exp") and (a["min"] is None or r["exp"] < a["min"]):
                a["min"] = r["exp"]
        for k, a in sorted(agg.items(), key=lambda kv: (-(kv[1]["exp_n"] + kv[1]["soon_n"]), kv[0])):
            w2.append([k, a["n"], a["exp_n"], a["exp_q"], a["soon_n"], a["soon_q"], a["watch_n"], a["qty"], a["min"] or "",
                       round(a["v"], 2), round(a["v_exp"], 2), round(a["v_soon"], 2)])
            for cell in w2[w2.max_row][9:12]:
                cell.number_format = "#,##0.00"
        for i, w in enumerate(widths + [18, 20, 18], 1):
            w2.column_dimensions[get_column_letter(i)].width = w
        w2.freeze_panes = "A2"
        w2.auto_filter.ref = w2.dimensions

    _sheet("สรุปต่อ location", "location", "Location", [22, 16, 16, 16, 14, 14, 14, 16, 14])
    for r in rows:   # ชีตสรุปต่อสินค้าใช้ "รหัส + ชื่อ" เป็นกุญแจ (สินค้าเดียวกันคนละบริษัทจะแยกกัน)
        r["_pkey"] = f"{r.get('product_code') or r.get('code') or ''} {r.get('product') or ''}".strip()
    _sheet("สรุปต่อสินค้า", "_pkey", "สินค้า", [60, 16, 16, 16, 14, 14, 14, 16, 14])
    _sheet("สรุปต่อหน่วยนับ", "uom", "หน่วยนับ", [22, 16, 16, 16, 14, 14, 14, 16, 14])
    _sheet("สรุปต่อหมวด", "category_label", "หมวด (Category)", [34, 16, 16, 16, 14, 14, 14, 16, 14])   # Prefix CSA/FGC/FGP/FGS/FM1/FM2/FM3 (4/11/2026)
    _sheet("สรุปต่อประเภทที่เก็บ", "loc_kind_label", "ประเภทที่เก็บ", [24, 16, 16, 16, 14, 14, 14, 16, 14])   # ยอดรวมมีความหมายเฉพาะภายในหน่วยเดียวกัน
    for r in rows:
        r.pop("_pkey", None)
        r.pop("cost_src_label", None)
        r.pop("status_text", None)
    wb.save(p)
    res.update({"path": str(p), "format": "xlsx"})
    return res
