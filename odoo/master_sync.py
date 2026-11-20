"""
odoo/master_sync.py — ดึง "ข้อมูล Master" จาก Odoo แล้วส่งขึ้นเว็บ dp โดยตรง (แทนการอัปโหลดไฟล์ Excel รายวัน)

ทำไมถึงทำแบบนี้ได้: 17 ก.ย. 2569 รัน `discover_master_from_odoo.py` กับ Odoo จริงแล้วยืนยันว่า
ตัวเลขในไฟล์ Master ที่ทีมใช้อยู่ ดึงมาจาก Odoo ได้ครบ — ที่สำคัญคือ **"การใช้ต่อเดือน"**:

    นิยามที่ถูกคือ "ของที่ออกไปหาลูกค้า" = stock.move.line ที่ location_dest_id.usage = 'customer'
    (เทียบ 24 SKU × 13 เดือนกับไฟล์ Master จริง: มัธยฐานอัตราส่วน 1.0000 · ตรงเป๊ะรายเดือน 289/312 ช่อง = 92.6%
     ส่วนนิยาม "ออกจาก internal ทั้งหมด" เพี้ยนขึ้นเพราะรวมการตัดจ่าย/ปรับสต็อก · "โอนคลัง→สาขา" เพี้ยน 10 เท่า)

**สิ่งที่ Odoo ไม่มี และห้ามส่งไปทับของทีม**: Class (A/B/C/M/AR) ไม่มีใน Odoo เลย · MOQ ที่มีคือ
`product.supplierinfo.min_qty` ซึ่งเป็น 0/1 แทบทั้งหมด ไม่ใช่ของที่ทีมตั้ง · Type (EKW/TLH/Both/ยาควบคุม),
Remark, ACTIVE/INACTIVE ก็เป็นของทีม → endpoint ฝั่ง dp (`/api/import/odoo-master`) จึงแตะเฉพาะคอลัมน์ที่ Odoo
เป็นเจ้าของ ส่วน LT ใช้ `supplierinfo.delay` เป็น**ค่าตั้งต้นของสินค้าใหม่เท่านั้น** (ตรงกับไฟล์ Master 11/12 ตัว
ที่มีข้อมูล แต่ครึ่งหนึ่งของ SKU ไม่มีผู้ขายผูกไว้ จึงเชื่อทั้งหมดไม่ได้)

**รหัสสินค้าซ้ำข้ามบริษัทจริง** (IN000000034 = Dexamethasone ที่ Aesthetic Answer แต่เป็น Individual Single
Lashes ที่ Claire) → ทุกอย่างในไฟล์นี้แยกตามบริษัทเสมอ ห้ามรวมรหัสข้ามบริษัทเด็ดขาด

ทั้งหมด read-only ต่อ Odoo (search_read / read / read_group เท่านั้น)
"""
from __future__ import annotations

import asyncio
import re
from datetime import datetime, timedelta, timezone
from typing import Callable

from .dp_sync import DpSyncError, _client

TH = timezone(timedelta(hours=7))
MASTER_CHUNK = 120        # แถวต่อ request เข้า dp (D1 จำกัด bound parameter ต่อ statement)
DEFAULT_MONTHS = 12       # จำนวนเดือนที่ปิดแล้วที่ส่งให้ dp (dp ใช้ avgWindow 12 เดือนเป็นค่าเริ่มต้น)

# Odoo company id → ชื่อบริษัทใน dp (คอลัมน์ items.company) · ชื่อพวกนี้โผล่ในแถบเลือกบริษัทของหน้าเว็บ
DP_COMPANY = {1: "SLC", 2: "Claire", 3: "AAS", 4: "InterLab", 9: "Lumie", 15: "LumieLab"}   # 15 = Lumie Lab (เพิ่ม 20/10/2026 · เดิมชื่อชนกับ Lumie House)

# 6 ต.ค. 2569 — เจ้าของ: "EKW-CNI/RHO เป็นของไม่มีคุณภาพ รอส่งคืน Sub ไม่ต้องเอามาคำนวณรวมใน Stock on hand"
#   location ในรายการนี้ (และ location ลูกของมัน) → ช่อง soh_rho แยก **ไม่นับใน soh_ekw/soh_branch/…**
#   dp โชว์เป็น "รอคืน Supplier" ในการ์ดสต็อกเฉยๆ · แก้รายการได้ที่ config.yaml → master_sync.exclude_locations
EXCLUDE_LOCATIONS_DEFAULT = ["EKW-CNI/RHO"]


# 20 พ.ย. 2569 — เจ้าของ: location ที่ "ลงท้ายด้วย RHO หรือ SHO" (EKW-CNI/RHO, EKW-CNI/SHO) = ของส่งเคลม/รอคืน ไม่นับเป็นของพร้อมใช้
#   กฎนี้ใช้เสมอ (ไม่ต้องไล่ใส่ชื่อใน config) · EXCLUDE_LOCATIONS_DEFAULT/config ยังใช้เพิ่มชื่ออื่นได้
CLAIM_TAILS = ("RHO", "SHO")


def is_excluded_location(complete_name: str, exclude: list[str] | None) -> bool:
    """ลงท้าย/มี segment RHO หรือ SHO, ตรงชื่อเต็ม (ไม่สนตัวพิมพ์/ช่องว่างรอบ "/") หรือเป็น location ลูก เช่น "EKW-CNI/RHO/Shelf 1" """
    n = "/".join(s.strip() for s in (complete_name or "").upper().split("/"))
    import re as _re
    if any(x in CLAIM_TAILS for x in [y for y in _re.split(r"[/\- ]+", n) if y][1:]):   # ไม่นับ segment แรก (ชื่อคลัง) · ตัดคำเหมือน is_main_loc
        return True
    for p in exclude or []:
        q = "/".join(s.strip() for s in str(p or "").upper().split("/")).strip("/")
        if q and (n == q or n.startswith(q + "/")):
            return True
    return False


def dp_company_name(company_id: int, odoo_name: str = "") -> str:
    """ชื่อที่ dp ใช้ — ถ้าเจอบริษัทใหม่ที่ยังไม่ได้ map ให้ใช้คำแรกของชื่อใน Odoo กัน key ชนกัน"""
    if company_id in DP_COMPANY:
        return DP_COMPANY[company_id]
    return (odoo_name or f"CO{company_id}").split()[0][:12] or f"CO{company_id}"


def bucket_of(complete_name: str, exclude: list[str] | None = None) -> str:
    """
    location หนึ่งแห่ง → ช่อง SOH ของ dp · กฎนี้เจ้าของยืนยันเองเมื่อ 17 ก.ย. 2569 จากรายชื่อ location จริง
      ชื่อขึ้นต้น EKW  → คลัง (soh_ekw)        เช่น EKW-CNI, EKW-WHS, EKW/Stock
      TLH-PHM         → ห้องยา (soh_phm)
      ชื่อขึ้นต้น TLH  → โรงพยาบาล (soh_tlh)   เช่น TLH-OPD, TLH-IPD
      ที่เหลือ         → สาขา (soh_branch)     เช่น CPK-CNI, CLP-CNI, 1BK-CNI
    ถ้ามีสาขาใหม่เพิ่มใน Odoo จะตกมาเป็น "สาขา" อัตโนมัติ ไม่ต้องแก้โค้ด
    """
    if is_excluded_location(complete_name, exclude):
        return "soh_rho"                         # ของรอคืน Supplier — ไม่นับเป็นของพร้อมใช้
    n = (complete_name or "").upper()
    tail = n.split("/")[-1]                      # complete_name อาจเป็น "EKW-CNI/PRO"
    head = n.split("/")[0]
    if "TLH-PHM" in n:
        return "soh_phm"
    if head.startswith("EKW") or tail.startswith("EKW"):
        return "soh_ekw"
    if head.startswith("TLH") or tail.startswith("TLH"):
        return "soh_tlh"
    return "soh_branch"


def closed_months(n: int = DEFAULT_MONTHS) -> list[str]:
    """n เดือนที่ปิดแล้ว เรียงเก่า→ใหม่ (ไม่รวมเดือนปัจจุบันที่ยังไม่จบ) เช่น ['2025-10', …, '2026-08']"""
    today = datetime.now(TH)
    y, m = today.year, today.month
    out = []
    for _ in range(n):
        m -= 1
        if m == 0:
            m, y = 12, y - 1
        out.append(f"{y:04d}-{m:02d}")
    return list(reversed(out))


# ---------------------------------------------------------------------------------------------
#  ตัดการซื้อขายระหว่างกัน (6 พ.ย. 2569) — เจ้าของ: "ใน Product Move ไม่นับรายการที่ซื้อขายระหว่างกัน ดูว่ามี SO แนบไหม
#  หรือซื้อจาก Lumie ไหม ถ้าใช่ไม่ต้องนับ เพราะซื้อระหว่างกันเป็นหมื่น ทำให้ตัดสินใจผิดพลาด"
#  (ภาพ: DLO/EKW-CNI → Partners/Customers 11,000 หน่วย มี SO11953 แนบ · เทียบกับ WID/… ที่สาขาเบิกใช้จริง 50–100)
#  ใช้กับ "ยอดใช้" ทุกที่ที่ query stock.move.line ไปลูกค้า: รายเดือน (fetch_master) · MTD (fetch_mtd) · รายวัน (fetch_daily) → ต้องใช้ชุดเดียวกันเสมอ
#  ไม่งั้น Σ รายวัน ≠ รายเดือน
#    ข้อ 1 SO แนบ  : move.sale_line_id ว่าง และ picking.sale_id ว่าง (บรรทัดที่มาจากใบสั่งขาย = ขายให้ใคร ไม่ใช่การใช้ของคลินิก)
#    ข้อ 2 คู่ค้าในเครือ: partner ของใบ picking ไม่ใช่บริษัทในเครือ (res.company.partner_id ทุกบริษัท + ผู้ติดต่อลูก + ชื่อมี "Lumie")
#  ใช้ไม่ได้ (ฟิลด์ไม่มี/สิทธิ์) → ข้ามข้อนั้นพร้อม log ดัง ๆ ไม่ให้ทั้งรอบล้ม · ปิดได้ที่ config.yaml → master_sync.exclude_so / exclude_intercompany
USAGE_EXCL_CFG = {"so": True, "interco": True, "name": "lumie"}
_EXCL_CACHE: dict = {"t": 0.0, "key": None, "terms": []}


def configure_usage_exclusion(master_cfg: dict | None) -> None:
    c = master_cfg or {}
    USAGE_EXCL_CFG["so"] = c.get("exclude_so", True) is not False
    USAGE_EXCL_CFG["interco"] = c.get("exclude_intercompany", True) is not False
    USAGE_EXCL_CFG["name"] = str(c.get("intercompany_name", "lumie") or "").strip().lower()
    _EXCL_CACHE["key"] = None


def usage_rule_sig() -> str:
    return f"v1|so={int(USAGE_EXCL_CFG['so'])}|ic={int(USAGE_EXCL_CFG['interco'])}|nm={USAGE_EXCL_CFG['name']}"


async def usage_exclusion(rpc, say: Callable[[str], None] | None = None) -> list:
    """เงื่อนไขเพิ่ม (AND) ให้ query ยอดใช้ → ตัดบรรทัดที่เป็นซื้อขายระหว่างกัน · cache 10 นาที"""
    import time
    say = say or (lambda _m: None)
    key = (USAGE_EXCL_CFG["so"], USAGE_EXCL_CFG["interco"], USAGE_EXCL_CFG["name"])
    if _EXCL_CACHE["key"] == key and time.time() - _EXCL_CACHE["t"] < 600:
        return list(_EXCL_CACHE["terms"])
    base = [["state", "=", "done"], ["location_dest_id.usage", "=", "customer"]]
    terms: list = []

    async def _ok(extra: list) -> bool:
        try:
            await rpc.search_read("stock.move.line", base + extra, ["id"], limit=1)
            return True
        except Exception as e:  # noqa: BLE001
            say(f"[ตัดซื้อขายระหว่างกัน] ใช้เงื่อนไขนี้ไม่ได้ ({(str(e).splitlines() or [repr(e)])[0][:100]}) — ข้ามข้อนี้")
            return False

    if USAGE_EXCL_CFG["so"]:
        so = [["move_id.sale_line_id", "=", False], ["picking_id.sale_id", "=", False]]
        if await _ok(so):
            terms += so
        elif await _ok([["move_id.sale_line_id", "=", False]]):
            terms += [["move_id.sale_line_id", "=", False]]
    if USAGE_EXCL_CFG["interco"]:
        try:
            ids: set[int] = set()
            for c in await rpc.search_read("res.company", [], ["partner_id"], limit=100):
                p = c.get("partner_id")
                if isinstance(p, (list, tuple)) and p:
                    ids.add(int(p[0]))
            nm = USAGE_EXCL_CFG["name"]
            dom: list = [["id", "child_of", sorted(ids)]] if ids else []
            if nm:
                dom = (["|"] + dom + [["name", "ilike", nm]]) if dom else [["name", "ilike", nm]]
            if dom:
                for r in await rpc.search_read("res.partner", dom, ["id"], limit=2000):
                    ids.add(int(r["id"]))
            if ids:
                ic = [["picking_id.partner_id", "not in", sorted(ids)]]
                if await _ok(ic):
                    terms += ic
                    say(f"[ตัดซื้อขายระหว่างกัน] คู่ค้าในเครือ {len(ids):,} ราย")
        except Exception as e:  # noqa: BLE001
            say(f"[ตัดซื้อขายระหว่างกัน] หาคู่ค้าในเครือไม่ได้ ({(str(e).splitlines() or [repr(e)])[0][:100]}) — ข้ามข้อนี้")
    say("[ตัดซื้อขายระหว่างกัน] ใช้เงื่อนไข: " + (("ไม่มี SO แนบ" if any("sale" in t[0] for t in terms) else "") + (" + " if any("sale" in t[0] for t in terms) and any("partner" in t[0] for t in terms) else "") + ("ไม่ใช่คู่ค้าในเครือ" if any("partner" in t[0] for t in terms) else "") or "— (ไม่ตัดอะไร)"))
    _EXCL_CACHE.update(t=time.time(), key=key, terms=list(terms))
    return list(terms)


def _utc_range(ym: str) -> tuple[str, str]:
    """'2026-01' → ช่วง UTC ที่ตรงกับเดือนนั้นตามเวลาไทย (Odoo เก็บ datetime เป็น UTC)"""
    y, m = int(ym[:4]), int(ym[5:7])
    a = datetime(y, m, 1, tzinfo=TH)
    b = datetime(y + (m == 12), (m % 12) + 1, 1, tzinfo=TH)
    f = lambda d: d.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    return f(a), f(b)


# 23/09/2026 — เจ้าของ: "ชื่อมันยังไม่ขึ้นเลย มันต้องขึ้นเป็น Needle Microfine (Size: 33G, Length: 4 mm)"
#   product.product.`name` ของ Odoo = ชื่อ template ล้วน ("Needle Microfine") ไม่มีค่า variant (Size/Length)
#   ค่า variant อยู่ใน `display_name` = "[IN000001955] [FM2-80-F02001-04] Needle Microfine (Size: 33G, Length: 4 mm)"
#   (ระบบนี้ใส่ทั้ง default_code และ ref_old_id ใน [] นำหน้า) → ตัด [...] ที่นำหน้าออกให้เหลือชื่อ + variant
#   ⚠ ชื่อที่มาจากไฟล์ Excel เดิม (seed) มี variant อยู่แล้ว จึงเคยเข้าใจผิดว่าข้อมูลครบ — ของที่บอทส่งไม่ครบ
_LEAD_CODES = re.compile(r"^(\s*\[[^\]]*\]\s*)+")


def full_product_name(p: dict) -> str:
    """
    ชื่อเต็มสำหรับ dp: display_name ตัด [รหัส] นำหน้าออก · ถ้า display_name ว่าง/สั้นกว่า name ให้ใช้ name
    20/10/2026: บางสินค้า (225 รายการ) display_name ที่ได้กลับเหลือแค่ "(Size: …)" ไม่มีชื่อสินค้า → ค้นชื่อไม่เจอ
    (เช่น "Gauze Drain Sterile") — ถ้าผลลัพธ์ขึ้นต้นด้วย "(" หรือไม่มีชื่อ template อยู่ ให้เติมชื่อ template (name / product_tmpl_id) หน้าให้
    """
    name = (p.get("name") or "").strip()
    tmpl = p.get("product_tmpl_id")
    tname = (tmpl[1] if isinstance(tmpl, (list, tuple)) and len(tmpl) > 1 else "") or ""
    tname = _LEAD_CODES.sub("", str(tname)).strip()
    base = name or tname
    dn = (p.get("display_name") or "").strip()
    out = name
    if dn:
        stripped = _LEAD_CODES.sub("", dn).strip()
        if stripped and len(stripped) >= len(name):
            out = stripped
    if base and out.startswith("(") :
        out = f"{base} {out}".strip()
    elif not out:
        out = base
    return out


def _gid(v):
    """ค่า many2one ที่ read_group คืนมา ([id, name] หรือ False) → id"""
    return v[0] if isinstance(v, (list, tuple)) and v else None


async def _read_chunked(rpc, model: str, ids: list[int], fields: list[str], size: int = 400) -> list[dict]:
    out: list[dict] = []
    for i in range(0, len(ids), size):
        out.extend(await rpc.read(model, ids[i:i + size], fields))
    return out


# ---------------------------------------------------------------------------------------------
#  ต้นทุนต่อหน่วย (21 ก.ย. 2569) — เจ้าของ: "รายการ SKU ใส่ต้นทุนต่อหน่วยลงไปด้วยได้ไหม ใน Odoo น่าจะมี"
#  ตรวจ backup 6 ก.ย.: SKU ที่ใช้งานอยู่ **275/1,246 (SLC) และ 68/150 (Lumie) ไม่มีต้นทุน** เพราะ Odoo `standard_price` = 0
#  ลำดับที่ใช้ (บอกที่มาใน cost_src เสมอ — กฎที่มาที่ไป):
#     std    = product.standard_price  (ช่อง Cost บนฟอร์มสินค้า ต่อบริษัท)
#     avg    = product.avg_cost        (ต้นทุนเฉลี่ยจาก stock valuation)
#     po     = purchase.order.line ล่าสุดที่ยืนยันแล้ว: price_subtotal ÷ product_uom_qty = ต่อ 1 หน่วยสินค้า (ไม่รวม VAT
#              และไม่ขึ้นกับหน่วยซื้อ เช่น ซื้อเป็นกล่องแต่ระบบนับเป็นชิ้น) ← ของจริงที่จ่ายล่าสุด
#     vendor = product.supplierinfo.price เฉพาะเมื่อหน่วยของผู้ขายตรงกับหน่วยสินค้า (ไม่งั้นราคาต่อกล่องจะกลายเป็นต่อชิ้น)
#  read-only ทั้งหมด · ล้มส่วนไหนก็ข้ามส่วนนั้น ไม่ให้ Master ทั้งรอบล้ม
# ---------------------------------------------------------------------------------------------
async def fetch_last_po_cost(rpc, pids: list[int], company_id: int, say) -> dict[int, dict]:
    """คืน {pid: {unit, date, ref}} จากบรรทัด PO ล่าสุด (state purchase/done) ต่อสินค้า — หน่วย = หน่วยสินค้า"""
    out: dict[int, dict] = {}
    if not pids:
        return out
    try:
        lines: list[dict] = []
        for i in range(0, len(pids), 500):
            lines.extend(await rpc.search_read(
                "purchase.order.line",
                [["product_id", "in", pids[i:i + 500]], ["state", "in", ["purchase", "done"]],
                 ["company_id", "=", company_id], ["product_uom_qty", ">", 0]],
                ["product_id", "price_subtotal", "product_uom_qty", "order_id"], limit=20000, order="id desc"))
        first: dict[int, dict] = {}
        for l in lines:                                   # id desc → บรรทัดแรกที่เจอ = ล่าสุด
            pid = _gid(l.get("product_id"))
            if pid and pid not in first and (l.get("product_uom_qty") or 0) > 0:
                first[pid] = l
        oids = sorted({_gid(l.get("order_id")) for l in first.values() if _gid(l.get("order_id"))})
        odate: dict[int, str] = {}
        oname: dict[int, str] = {}
        for o in await _read_chunked(rpc, "purchase.order", oids, ["date_order", "name"]):
            odate[o["id"]] = (o.get("date_order") or "")[:10]
            oname[o["id"]] = o.get("name") or ""
        for pid, l in first.items():
            unit = round(float(l["price_subtotal"]) / float(l["product_uom_qty"]), 4)
            if unit > 0:
                oid = _gid(l.get("order_id"))
                out[pid] = {"unit": unit, "date": odate.get(oid) or None, "ref": oname.get(oid) or None}
        say(f"ต้นทุนจาก PO ล่าสุด {len(out):,} สินค้า (จาก {len(lines):,} บรรทัด)")
    except Exception as e:  # noqa: BLE001
        say(f"อ่านราคาจาก PO ไม่ได้ (ข้ามไป): {str(e)[:120]}")
    return out


def pick_cost(p: dict, po: dict | None, vprice: tuple | None) -> tuple[float, str]:
    """เลือกต้นทุนตามลำดับ std → avg → po → vendor · คืน (cost, cost_src) · ไม่มีเลย = (0, '')"""
    std = float(p.get("standard_price") or 0)
    if std > 0:
        return std, "std"
    avg = float(p.get("avg_cost") or 0)
    if avg > 0:
        return round(avg, 4), "avg"
    if po and (po.get("unit") or 0) > 0:
        return po["unit"], "po"
    if vprice and vprice[0] > 0 and (not vprice[1] or vprice[1] == (p.get("uom_name") or "")):
        return vprice[0], "vendor"
    return 0, ""


async def fetch_company_master(rpc, company_id: int, months: list[str],
                               progress: Callable[[str], None] | None = None,
                               exclude_locations: list[str] | None = None) -> list[dict]:
    """
    ดึง Master ของบริษัทเดียว — สลับ rpc.company_ids เป็นบริษัทนั้นชั่วคราว แล้ว **คืนค่าเดิมเสมอ** (try/finally)

    ⚠️ บั๊ก 21/09/2026: เดิมตั้ง `rpc.company_ids = [company_id]` แล้วไม่คืน · rpc ตัวนี้ใช้ร่วมกับหน้ารอ Approve
       หลัง auto-push ขึ้น dp ตอนเปิดโปรแกรม rpc จึงค้างอยู่ที่บริษัทสุดท้าย (Lumie House) →
       หน้ารอ Approve เห็นแค่เอกสาร Lumie และกด Approve PR บริษัทอื่นแล้วโดน
       "purchase.request.read: Due to security restrictions … multi-company issue"
    """
    prev = list(getattr(rpc, "company_ids", None) or [])
    rpc.company_ids = [company_id]        # กัน context หลุดไปเห็นของบริษัทอื่น
    try:
        return await _fetch_company_master(rpc, company_id, months, progress, exclude_locations)
    finally:
        rpc.company_ids = prev


async def _fetch_company_master(rpc, company_id: int, months: list[str],
                                progress: Callable[[str], None] | None = None,
                                exclude_locations: list[str] | None = None) -> list[dict]:
    """
    ดึงข้อมูล Master ของบริษัทเดียวจาก Odoo → list ของแถวที่พร้อมส่งเข้า dp
    แต่ละแถว: {code, inv_id, name, uom, supplier, cost, soh_ekw, soh_branch, soh_tlh, soh_phm,
               po_out_ekw, po_out_tlh, usage:[…ตาม months], whs_guess, lt_guess}
    """
    say = progress or (lambda _m: None)
    # (rpc.company_ids ถูกตั้งเป็น [company_id] โดย fetch_company_master แล้ว — ห้ามตั้งเองในนี้)

    # ---------- 1) location → ช่อง SOH ----------
    locs = await rpc.search_read("stock.location",
                                 [["usage", "=", "internal"], ["company_id", "=", company_id]],
                                 ["complete_name"], limit=5000, order="id asc")
    excl = EXCLUDE_LOCATIONS_DEFAULT if exclude_locations is None else list(exclude_locations)
    buckets: dict[str, list[int]] = {"soh_ekw": [], "soh_branch": [], "soh_tlh": [], "soh_phm": [], "soh_rho": []}
    for l in locs:
        buckets[bucket_of(l.get("complete_name") or "", excl)].append(l["id"])
    say(f"location {len(locs)} แห่ง (คลัง {len(buckets['soh_ekw'])} · สาขา {len(buckets['soh_branch'])} · รพ. {len(buckets['soh_tlh'])} · ห้องยา {len(buckets['soh_phm'])}"
        f" · ไม่นับ/รอคืน Supplier {len(buckets['soh_rho'])})")

    # ---------- 2) SOH ต่อช่อง (stock.quant = Inventory › Report › Stock on hand) ----------
    # 23/09/2026 — เจ้าของ: "ใน Odoo Available แค่ 2 แต่โปรแกรมโชว์ 6 ควรโชว์แค่ Available" (Motiva Ergonomix: On hand 6 · Reserved 4 · Available 2)
    #   เดิมส่ง `quantity` = On Hand (รวมของที่ถูกจองไว้ในใบเบิก/ใบส่งที่ยังไม่เสร็จ) → ตัวเลข "เหลือ" สูงกว่าของที่หยิบได้จริง
    #   ใหม่: soh_* = quantity − reserved_quantity = **Available** ตามที่หน้า Stock on hand ของ Odoo โชว์ (ไม่ต่ำกว่า 0 ต่อสินค้า)
    #   และส่ง `reserved` (Σ reserved_quantity ทุกที่เก็บ) แยกไป ให้ dp โชว์ "จองแล้ว" ไว้เทียบกลับเป็น On hand ได้ (ที่มาที่ไป)
    soh: dict[int, dict[str, float]] = {}
    reserved: dict[int, float] = {}
    # 5 ต.ค. 2569 — เจ้าของ: "สาขาเอาของไปตุน ของในคลังไม่มี ต้องสั่งของเข้ามาติดคลัง" → dp ต้องรู้ว่า "สาขาไหน" ถือของ
    #   ช่องที่ไม่ใช่คลังหลัก (soh_branch / soh_phm) group เพิ่มด้วย location_id → branch_stock {complete_name: Available}
    #   ยอดรวมต่อสินค้ายังเท่าเดิมทุกตัว (Σ location = ค่าเดิม — เทสต์คุม) · เรียก Odoo เท่าเดิม แค่ผลต่อครั้งใหญ่ขึ้น
    #   Available ต่อ location ไม่ต่ำกว่า 0 แล้วค่อยรวม (เดิมรวมก่อนแล้วตัด 0 — ต่างกันเฉพาะ location ที่จองเกินของ ซึ่ง Odoo ไม่ยอมให้เกิด)
    by_loc_soh: dict[int, dict[str, float]] = {}
    loc_name0 = {l["id"]: (l.get("complete_name") or f"LOC-{l['id']}") for l in locs}
    for key, loc_ids in buckets.items():
        if not loc_ids:
            continue
        gb = ["product_id", "location_id"] if key in ("soh_branch", "soh_phm") else ["product_id"]
        try:
            g = await rpc.read_group("stock.quant", [["location_id", "in", loc_ids], ["quantity", "!=", 0]],
                                     ["quantity", "reserved_quantity"], gb)
        except Exception as e:  # noqa: BLE001 — โมดูลไม่มี reserved_quantity → ถอยไป On hand แบบเดิม (บอกใน log)
            say(f"อ่าน reserved_quantity ไม่ได้ ({str(e)[:80]}) — ใช้ On hand แทน Available")
            g = await rpc.read_group("stock.quant", [["location_id", "in", loc_ids], ["quantity", "!=", 0]],
                                     ["quantity"], gb)
        for row in g:
            pid = _gid(row.get("product_id"))
            if pid:
                q = row.get("quantity") or 0
                rsv = row.get("reserved_quantity") or 0
                av = max(0.0, q - rsv)
                if len(gb) == 1:
                    soh.setdefault(pid, {})[key] = av
                else:
                    sp = soh.setdefault(pid, {})
                    sp[key] = sp.get(key, 0) + av
                    if av > 0:
                        lid = _gid(row.get("location_id"))
                        ln = loc_name0.get(lid) or (row.get("location_id")[1] if isinstance(row.get("location_id"), (list, tuple)) and len(row["location_id"]) > 1 else f"LOC-{lid}")
                        bs = by_loc_soh.setdefault(pid, {})
                        bs[ln] = bs.get(ln, 0) + av
                if rsv and key != "soh_rho":          # ของรอคืน Supplier ไม่นับทั้ง Available และจอง
                    reserved[pid] = reserved.get(pid, 0) + rsv
    say(f"SOH (Available = On hand − จอง) {len(soh):,} สินค้า · มีของถูกจอง {len(reserved):,} สินค้า")

    # ---------- 3) การใช้ต่อเดือน = ของที่ออกไปหาลูกค้า · แยกตาม "ที่เบิกออก" (สาขา) ด้วย ----------
    # 21 ก.ย. 2569 เจ้าของขอ "ดู demand จากการเบิกของแต่ละสาขา" → group เพิ่มด้วย location_id (ต้นทางของ move)
    # move ที่ปลายทางเป็นลูกค้า ต้นทางคือ location ของสาขาที่ให้บริการ (CLP-CNI, 1BK-HCN, …) จึงได้รายสาขาโดยไม่ต้องดึงเพิ่ม
    # ยอดรวมต่อสินค้า = Σ ทุก location → ตัวเลข "การใช้" เดิม**ต้องไม่เปลี่ยน**เลย (เทสต์คุมไว้)
    loc_name = {l["id"]: (l.get("complete_name") or f"LOC-{l['id']}") for l in locs}
    usage: dict[int, dict[str, float]] = {}
    by_loc: dict[int, dict[str, dict[str, float]]] = {}     # pid → loc_name → {ym: qty}
    excl = await usage_exclusion(rpc, say)                  # 6/11/2026: ตัดซื้อขายระหว่างกัน (SO แนบ / คู่ค้าในเครือ)
    for ym in months:
        a, b = _utc_range(ym)
        g = await rpc.read_group("stock.move.line",
                                 [["state", "=", "done"], ["location_dest_id.usage", "=", "customer"],
                                  ["date", ">=", a], ["date", "<", b], ["company_id", "=", company_id]] + excl,
                                 ["qty_done"], ["product_id", "location_id"])
        n_pid = set()
        for row in g:
            pid = _gid(row.get("product_id"))
            if not pid:
                continue
            q = row.get("qty_done") or 0
            n_pid.add(pid)
            u = usage.setdefault(pid, {})
            u[ym] = u.get(ym, 0) + q
            lid = _gid(row.get("location_id"))
            lname = loc_name.get(lid) or (row.get("location_id")[1] if isinstance(row.get("location_id"), (list, tuple)) and len(row["location_id"]) > 1 else f"LOC-{lid}")
            bl = by_loc.setdefault(pid, {}).setdefault(lname, {})
            bl[ym] = bl.get(ym, 0) + q
        say(f"การใช้ {ym}: {len(n_pid):,} สินค้า ({len(g):,} สินค้า×สาขา)")

    # ---------- 4) PO ค้างรับ (จำนวนที่สั่งแล้วแต่ของยังไม่เข้า) ----------
    # 20 ต.ค. 2569: เจ้าของพบ Xeomin dp โชว์ PO ค้าง 2,000 แต่ใน Odoo มีใบรับของรอรับแค่ 1,000 (PO2610-0381)
    #   สาเหตุ: วิธีเดิม = Σ(product_qty − qty_received) ของ "ทุกบรรทัด PO" ที่ state=purchase/done รวมกันทั้งประวัติ
    #   บรรทัดเก่าที่ปิดไปแล้วแต่รับไม่ครบ/ไม่เคยกดรับ (เช่น ยกเลิกยอดที่เหลือ, แก้ qty หลังรับ) จะค้างสะสมเป็น "PO ค้าง" ปลอม
    #   วิธีใหม่ = ของที่ Odoo "รอรับจริง": stock.move จากบรรทัด PO (purchase_line_id) ที่ state ไม่ใช่ done/cancel/draft
    #   ตรงกับที่ผู้ใช้เห็นในใบรับของ (Receipt) ที่ยังไม่ Validate · ถ้าอ่านไม่ได้ → ถอยไปใช้วิธีเดิม
    # 03/11/2026 (PO ผี) — เจ้าของ: "พวก PO ที่ Cancel ไปแล้ว แต่ยังค้างวนเวียนในระบบ ไอพวกนี้คือขยะ"
    #   รากของปัญหา: ยกเลิก **ใบ PO** แต่ไม่ได้ยกเลิก **ใบรับ (picking/stock.move)** → move ยังเป็น
    #   waiting/confirmed/assigned ตลอดไป · query เดิมนับ move พวกนี้ด้วยเพราะดูแค่ state ของ move ไม่ได้ดู state ของใบ PO
    #   หลักฐาน: dp ขึ้นว่า "Odoo ว่าค้าง 17,000 แต่ยืนยันด้วยเลข PO ได้ 3,000" — ส่วนต่าง 14,000 คือพวกนี้
    #   (po_dates.fetch_outstanding_po_lines กรอง order_id.state อยู่แล้ว จึงได้แค่ของจริง 3,000)
    #   ตัวเลขที่ตัดออกพิมพ์ให้เห็นทุกรอบ (ghost_qty) · รายละเอียดรายใบดูด้วย ghost_po_report.py
    from odoo.ghost_po import LIVE_PO_STATES, OPEN_MOVE_STATES
    from odoo.po_dates import cancel_flag_field
    cf = await cancel_flag_field(rpc)   # 4/11/2026 รอบ 12: PO ที่ติ๊ก "Cancelled PO" (ยกเลิกแต่สถานะยัง Locked) = ของไม่มา
    po_out_lines: dict[int, float] = {}
    try:
        g = await rpc.read_group("purchase.order.line",
                                 [["order_id.state", "in", LIVE_PO_STATES], ["company_id", "=", company_id]]
                                 + ([["order_id." + cf, "!=", True]] if cf else []),
                                 ["product_qty", "qty_received"], ["product_id"])
        for row in g:
            pid = _gid(row.get("product_id"))
            if pid:
                left = (row.get("product_qty") or 0) - (row.get("qty_received") or 0)
                if left > 0:
                    po_out_lines[pid] = left
    except Exception as e:  # noqa: BLE001
        say(f"อ่าน PO ค้างรับ (แบบบรรทัด PO) ไม่ได้: {e}")
    po_out: dict[int, float] = {}
    try:
        mv_dom = [["purchase_line_id", "!=", False],
                  ["state", "in", OPEN_MOVE_STATES],
                  ["company_id", "=", company_id],
                  # 4/11/2026: ขาเข้าคลังเท่านั้น — ใบคืนของ (Return → Partners/Vendors) ที่ค้างเป็นร่างเคยถูกนับเป็น "ของกำลังมา"
                  #   (PO2602-0114 Ulthera Tip 2,355) · ใบคืนของที่นี่ picking_type_code = incoming จึงต้องดู location ปลายทาง
                  ["location_dest_id.usage", "=", "internal"]]
        # ★ กันผี: ต้องเป็นใบ PO ที่ "สั่งจริง" เท่านั้น (ยกเลิก/ยังไม่ยืนยัน = ของไม่ได้กำลังมา)
        g = await rpc.read_group("stock.move", mv_dom + [["purchase_line_id.order_id.state", "in", LIVE_PO_STATES]]
                                 + ([["purchase_line_id.order_id." + cf, "!=", True]] if cf else []),
                                 ["product_qty"], ["product_id"])
        for row in g:
            pid = _gid(row.get("product_id"))
            q = row.get("product_qty") or 0
            if pid and q > 0:
                po_out[pid] = q
        # 4/11/2026 รอบ 13: บรรทัดที่ทีม mark "ขยะ-ไม่ต้องสนใจ" ในแท็บ PO ค้างรับ (logs/po_notes.json) = ของไม่มา → หักออก
        try:
            from odoo.po_notes import junk_line_ids
            jl = junk_line_ids()
            if jl:
                gj = await rpc.read_group("stock.move", mv_dom + [["purchase_line_id", "in", jl]], ["product_qty"], ["product_id"])
                cut = 0.0
                for row in gj:
                    pid = _gid(row.get("product_id"))
                    if pid in po_out:
                        q = float(row.get("product_qty") or 0)
                        po_out[pid] = max(0.0, po_out[pid] - q)
                        cut += q
                po_out = {p: q for p, q in po_out.items() if q > 0}
                if cut:
                    say(f"   🗑 หักบรรทัดที่ทีม mark ขยะ {len(jl):,} บรรทัด รวม {cut:,.0f} หน่วย")
        except Exception as e:  # noqa: BLE001
            say(f"   อ่าน po_notes (บรรทัดขยะ) ไม่ได้: {e}")
        # รายงานว่าตัดผีออกไปเท่าไร — ถ้าตัวเลขนี้โตขึ้นเรื่อย ๆ แปลว่าทีมยกเลิก PO โดยไม่ยกเลิกใบรับ
        try:
            gh = await rpc.read_group("stock.move", mv_dom + [["purchase_line_id.order_id.state", "not in", LIVE_PO_STATES]],
                                      ["product_qty"], ["product_id"])
            ghost_q = sum(float(r.get("product_qty") or 0) for r in gh)
            if ghost_q > 0:
                say(f"   🧹 ตัด PO ผีออก {len(gh):,} สินค้า รวม {ghost_q:,.0f} หน่วย "
                    f"(ใบ PO ยกเลิก/ยังไม่ยืนยัน แต่ใบรับยังเปิดค้าง) — ดูรายใบ: ghost_po_report.py")
        except Exception as e:  # noqa: BLE001 — รายงานเฉย ๆ ล้มได้ ไม่กระทบตัวเลขหลัก
            say(f"   (นับ PO ผีไม่ได้: {e})")
        diff = sorted(((abs(po_out.get(p, 0) - po_out_lines.get(p, 0)), p) for p in set(po_out) | set(po_out_lines)), reverse=True)
        n_diff = sum(1 for d, _ in diff if d > 0.5)
        say(f"PO ค้างรับ: ใช้ใบรับของที่ยังรอ (stock.move) · ต่างจากวิธีเดิม {n_diff:,} สินค้า")
        for d, p in diff[:8]:
            if d > 0.5:
                say(f"   product_id {p}: รอรับจริง {po_out.get(p, 0):,.0f} · วิธีเดิม {po_out_lines.get(p, 0):,.0f}")
    except Exception as e:  # noqa: BLE001 — ไม่มี PO ก็ยังส่ง SOH/การใช้ได้ ไม่ต้องล้มทั้งรอบ
        say(f"อ่านใบรับของที่รอไม่ได้ ใช้วิธีเดิม (ผลรวมบรรทัด PO): {e}")
        po_out = po_out_lines
    say(f"PO ค้างรับ {len(po_out):,} สินค้า")

    # ---------- 5) รายละเอียดสินค้า ----------
    pids = sorted(set(soh) | set(usage) | set(po_out))
    if not pids:
        return []
    # standard_price = "Cost" บนฟอร์มสินค้า (ต่อบริษัท) · avg_cost = ต้นทุนเฉลี่ยจาก stock valuation (มีในระบบนี้ — ตรวจ discovery 17 ก.ย.)
    # ถ้าอ่าน avg_cost ไม่ได้ (โมดูลเปลี่ยน) ถอยไปอ่านแค่ standard_price — ห้ามให้ Master ทั้งรอบล้มเพราะต้นทุน
    try:
        prods = await _read_chunked(rpc, "product.product", pids,
                                    ["ref_old_id", "default_code", "name", "display_name", "product_tmpl_id", "uom_name", "standard_price", "avg_cost"])
    except Exception as e:  # noqa: BLE001
        say(f"อ่าน avg_cost ไม่ได้ ({str(e)[:80]}) — ใช้ standard_price อย่างเดียว")
        prods = await _read_chunked(rpc, "product.product", pids,
                                    ["ref_old_id", "default_code", "name", "display_name", "product_tmpl_id", "uom_name", "standard_price"])
    say(f"อ่านรายละเอียดสินค้า {len(prods):,} รายการ")
    po_cost = await fetch_last_po_cost(rpc, pids, company_id, say)

    # LT + ผู้ขาย (ใช้เป็นค่าตั้งต้นของสินค้าใหม่เท่านั้น)
    lt_of: dict[int, int] = {}
    vendor_of: dict[int, str] = {}
    vprice_of: dict[int, float] = {}          # ราคาในรายการผู้ขาย (ใช้เป็นต้นทุนสำรองลำดับสุดท้าย — ต้องหน่วยเดียวกับสินค้า)
    try:
        si = await rpc.search_read("product.supplierinfo",
                                   [["product_id", "in", pids], ["company_id", "in", [company_id, False]]],
                                   ["product_id", "partner_id", "delay", "sequence", "price", "product_uom"], limit=20000, order="sequence asc, id asc")
        for s in si:
            pid = _gid(s.get("product_id"))
            if pid and pid not in lt_of:            # แถวแรก = ผู้ขายลำดับแรก
                if s.get("delay"):
                    lt_of[pid] = int(s["delay"])
                if s.get("partner_id"):
                    vendor_of[pid] = s["partner_id"][1]
                if (s.get("price") or 0) > 0:
                    vprice_of[pid] = (float(s["price"]), s.get("product_uom")[1] if isinstance(s.get("product_uom"), (list, tuple)) else "")
    except Exception as e:  # noqa: BLE001
        say(f"อ่านผู้ขาย/LT ไม่ได้ (ข้ามไป): {e}")

    rows = []
    for p in prods:
        pid = p["id"]
        code = (p.get("ref_old_id") or "").strip() or (p.get("default_code") or "").strip()
        if not code:
            continue                                  # ไม่มีรหัสเลย = จับคู่กับ dp ไม่ได้ ข้ามไป
        s = soh.get(pid, {})
        ekw, tlh = s.get("soh_ekw", 0), s.get("soh_tlh", 0)
        cost, cost_src = pick_cost(p, po_cost.get(pid), vprice_of.get(pid))
        rows.append({
            "code": code,
            "inv_id": (p.get("default_code") or "").strip(),
            "name": full_product_name(p),          # 23/09/2026: ชื่อ + variant (Size/Length/Volume) จาก display_name
            "uom": p.get("uom_name") or "",
            "supplier": vendor_of.get(pid, ""),
            "cost": cost, "cost_src": cost_src,
            # ต้นทุนจาก PO ล่าสุด + วันที่ (เก็บแยกเสมอ ให้หน้าเว็บโชว์ "ซื้อล่าสุดเท่าไร" ได้ แม้ cost หลักจะมาจาก Odoo)
            "cost_po": (po_cost.get(pid) or {}).get("unit"), "cost_po_date": (po_cost.get(pid) or {}).get("date"),
            "cost_po_ref": (po_cost.get(pid) or {}).get("ref"),
            "soh_ekw": ekw, "soh_branch": s.get("soh_branch", 0),
            "soh_tlh": tlh, "soh_phm": s.get("soh_phm", 0),
            "soh_rho": s.get("soh_rho", 0),         # 6/10/2026: ของใน location ที่ไม่นับ (EKW-CNI/RHO รอคืน Supplier) — แยกไว้โชว์เฉยๆ
            "reserved": round(reserved.get(pid, 0), 3),   # 23/09/2026: ของที่ถูกจองไว้ (On hand = Σ soh_* + reserved)
            # dp เก็บ PO ค้างแยก EKW/TLH แต่ Odoo ให้มาเป็นก้อนเดียวต่อสินค้า → ลงช่อง EKW ช่องเดียว
            # (หน้าเว็บบวก 2 ช่องอยู่แล้ว ตัวเลขรวมจึงถูก) ไม่ได้แยกเพราะ PO ไม่ได้ผูกกับคลังปลายทางใน Odoo
            "po_out_ekw": po_out.get(pid, 0), "po_out_tlh": 0,
            "usage": [round(usage.get(pid, {}).get(ym, 0), 3) for ym in months],
            # การเบิกรายสาขา (location ต้นทางของ move ที่ไปหาลูกค้า) — เก็บเฉพาะสาขาที่มียอด · ลำดับเดือนเดียวกับ usage
            "branches": {ln: [round(m.get(ym, 0), 3) for ym in months]
                         for ln, m in sorted(by_loc.get(pid, {}).items()) if any(m.values())},
            # 5 ต.ค. 2569: สต็อก (Available) แยกต่อ location ของสาขา/ห้องยา — dp ใช้หา "สาขาตุน · คลังขาด" · เก็บเฉพาะที่มีของ
            "branch_stock": {ln: round(q, 3) for ln, q in sorted(by_loc_soh.get(pid, {}).items()) if q > 0},
            # ใช้เฉพาะตอน INSERT สินค้าใหม่ที่ dp ยังไม่รู้จัก — ของเดิมไม่ถูกแตะ
            "whs_guess": "Both" if (ekw > 0 and tlh > 0) else ("TLH" if tlh > 0 and ekw == 0 else "EKW"),
            "lt_guess": lt_of.get(pid),
        })
    return rows


async def fetch_master(rpc, company_ids: list[int] | None = None, months_back: int = DEFAULT_MONTHS,
                       progress: Callable[[str], None] | None = None,
                       exclude_locations: list[str] | None = None) -> dict:
    """
    ดึง Master ของทุกบริษัทที่ระบุ (ไม่ระบุ = ทุกบริษัทใน Odoo)
    คืน {"months": [...], "companies": {dp_name: {"company_id": id, "rows": [...]}}}
    """
    say = progress or (lambda _m: None)
    comps = await rpc.search_read("res.company", [], ["name"], limit=100, order="id asc")
    if company_ids:
        comps = [c for c in comps if c["id"] in company_ids]
    # 24/09/2026: เปลี่ยน account แล้วล้ม "Access to unauthorized or invalid companies" —
    # res.company อ่านได้ทุกบริษัท แต่ user ใช้งานได้แค่บางบริษัท → ตัดบริษัทที่ user ไม่มีสิทธิ์ออกก่อน
    allowed = await allowed_company_ids(rpc)
    if allowed:
        skipped = [c for c in comps if c["id"] not in allowed]
        comps = [c for c in comps if c["id"] in allowed]
        for c in skipped:
            say(f"[{dp_company_name(c['id'], c.get('name'))}] ข้าม — account นี้ไม่มีสิทธิ์บริษัทนี้ใน Odoo")
    months = closed_months(months_back)
    out: dict = {"months": months, "companies": {}, "failed": {}}
    for c in comps:
        name = dp_company_name(c["id"], c.get("name"))
        say(f"[{name}] เริ่มดึงจาก Odoo …")
        try:
            rows = await fetch_company_master(rpc, c["id"], months, progress=lambda m, n=name: say(f"[{n}] {m}"),
                                              exclude_locations=exclude_locations)
        except Exception as e:  # noqa: BLE001 — บริษัทเดียวล้ม ห้ามทำให้บริษัทอื่นไม่ได้ส่ง
            msg = (str(e).splitlines() or [repr(e)])[0][:200]
            say(f"[{name}] ข้าม — ดึงไม่สำเร็จ: {msg}")
            out["failed"][name] = msg
            continue
        # 19 ต.ค. 2569 — บั๊ก: Odoo มีบริษัทที่ชื่อขึ้นต้น "Lumie" อยู่ 2 บริษัท (id 9 ที่ map ไว้ + อีกบริษัทที่ยังไม่ map)
        #   dp_company_name() ตัดคำแรกของชื่อ → ได้ "Lumie" เหมือนกัน → บริษัทที่ 2 (0 สินค้า) เขียนทับ Lumie ตัวจริงใน out["companies"]
        #   → dp ไม่เคยได้ข้อมูล Lumie จากบอทเลย (ค้างที่ชีท 8 ก.ย.) · แก้: ชื่อชนกัน → ถ้าไม่มีสินค้าให้ข้าม, ถ้ามีให้ต่อท้าย -<id>
        if name in out["companies"]:
            if not rows:
                say(f"[{name}] บริษัท id {c['id']} ({c.get('name')}) ชื่อซ้ำกับที่ดึงไว้แล้วและไม่มีสินค้า — ข้าม (ไม่เขียนทับ)")
                continue
            name = f"{name}-{c['id']}"
            say(f"[{name}] ชื่อซ้ำ → ใช้ชื่อ {name} แทน")
        out["companies"][name] = {"company_id": c["id"], "odoo_name": c.get("name"), "rows": rows}
        say(f"[{name}] ได้ {len(rows):,} สินค้า")
    if not out["companies"] and out["failed"]:
        raise RuntimeError("ดึง Master ไม่ได้สักบริษัท: " + "; ".join(f"{k}: {v}" for k, v in out["failed"].items()))
    return out


async def allowed_company_ids(rpc) -> set[int] | None:
    """บริษัทที่ account ที่ login อยู่ใช้งานได้จริง · None = หาไม่ได้ (ไม่กรอง ทำแบบเดิม)"""
    try:
        info = await rpc.session_info()
        ac = ((info or {}).get("user_companies") or {}).get("allowed_companies") or {}
        ids = {int(k) for k in ac.keys()} if isinstance(ac, dict) else {int(x[0]) for x in ac}
        if ids:
            return ids
        uid = (info or {}).get("uid")
        if uid:
            u = await rpc.read("res.users", [int(uid)], ["company_ids"])
            if u and u[0].get("company_ids"):
                return {int(x) for x in u[0]["company_ids"]}
    except Exception:  # noqa: BLE001
        pass
    return None


def push_master(data: dict, cfg: dict, note: str = "Auto_Approve_Odoo",
                progress: Callable[[str], None] | None = None) -> dict:
    """
    ส่งผลจาก fetch_master() เข้า dp — แยกส่งทีละบริษัท, ก้อนแรก replace=True (ล้างตัวเลขฝั่ง Odoo ให้เป็น 0 ก่อน
    สินค้าที่ Odoo ไม่ส่งมา = ไม่มีของ/ไม่มีการใช้จริง) · คืนสรุปต่อบริษัท
    """
    say = progress or (lambda _m: None)
    cl = _client(cfg)
    months = data["months"]
    started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    out = {"companies": {}, "rows": 0, "url": cl.url, "auth": cl.mode, "months": len(months)}
    for name, blk in data["companies"].items():
        rows = blk["rows"]
        if not rows:
            say(f"{name}: ไม่มีข้อมูล ข้าม")
            continue
        upd = ins = 0
        untouched = None
        for i in range(0, len(rows), MASTER_CHUNK):
            chunk = rows[i:i + MASTER_CHUNK]
            res = cl.post("/api/import/odoo-master", {
                "company": name, "months": months, "rows": chunk,
                "replace": i == 0, "final": i + MASTER_CHUNK >= len(rows),
                "startedAt": started, "totals": {"rows": len(rows)}, "note": note}, timeout=120)
            upd += int(res.get("updated") or 0)
            ins += int(res.get("inserted") or 0)
            if res.get("untouched") is not None:
                untouched = res["untouched"]
            say(f"{name}: ส่งแล้ว {min(len(rows), i + MASTER_CHUNK):,}/{len(rows):,}")
        out["companies"][name] = {"rows": len(rows), "updated": upd, "inserted": ins, "untouched": untouched}
        out["rows"] += len(rows)
    out["auth"] = cl.mode
    return out


# ============================================================
#  📚 แค็ตตาล็อกสินค้าทั้งหมดจาก Odoo (20/10/2026) — ให้ช่องค้นหา dp ค้นเจอ "ทุกรหัส/ทุกชื่อ"
# ============================================================
# เจ้าของ: "SKU มันไม่ครบ ค้นรหัส/ชื่อไม่เจอ" (เช่น Lafullan) — Master ส่งเฉพาะสินค้าที่มีสต็อก/ยอดใช้/PO ค้างในรอบ
#   สินค้าที่ไม่ขยับเลยจึงไม่มีใน dp · ชุดนี้ส่งแค่ รหัส+ชื่อ ของสินค้าทุกตัวที่มี default_code (ไม่สร้างแถว SKU ใน dp)
CATALOG_CHUNK = 1500


async def fetch_catalog(rpc, company_ids: list[int] | None = None,
                        progress: Callable[[str], None] | None = None) -> dict:
    """คืน {dp_name: [{code, inv_id, name}]} — อ่านอย่างเดียว (search_read) · บริษัทไหนล้มก็ข้าม"""
    say = progress or (lambda _m: None)
    comps = await rpc.search_read("res.company", [], ["name"], limit=100, order="id asc")
    if company_ids:
        comps = [c for c in comps if c["id"] in company_ids]
    allowed = await allowed_company_ids(rpc)
    if allowed:
        comps = [c for c in comps if c["id"] in allowed]
    out: dict[str, list[dict]] = {}
    for c in comps:
        name = dp_company_name(c["id"], c.get("name"))
        prev = list(getattr(rpc, "company_ids", None) or [])
        rpc.company_ids = [c["id"]]
        try:
            rows: list[dict] = []
            off = 0
            while True:
                part = await rpc.call("product.product", "search_read", [[["default_code", "!=", False]]],
                                      {"fields": ["ref_old_id", "default_code", "name", "display_name", "product_tmpl_id"],
                                       "limit": 2000, "offset": off, "order": "id asc"})
                for p in part:
                    inv = (p.get("default_code") or "").strip()
                    code = (p.get("ref_old_id") or "").strip() or inv
                    if code:
                        rows.append({"code": code, "inv_id": inv, "name": full_product_name(p)})
                if len(part) < 2000:
                    break
                off += 2000
        except Exception as e:  # noqa: BLE001
            say(f"[{name}] แค็ตตาล็อก: ข้าม — {(str(e).splitlines() or [repr(e)])[0][:160]}")
            continue
        finally:
            rpc.company_ids = prev
        if name in out:                       # ชื่อซ้ำ (เช่น Lumie 2 บริษัท) → รวมเข้าชุดเดิม ไม่เขียนทับ
            out[name].extend(rows)
        else:
            out[name] = rows
        say(f"[{name}] แค็ตตาล็อก {len(rows):,} รหัส")
    return out


def push_catalog(data: dict, cfg: dict, note: str = "Auto_Approve_Odoo",
                 progress: Callable[[str], None] | None = None) -> dict:
    """ส่งแค็ตตาล็อกเข้า dp (POST /api/import/catalog) — แต่ละบริษัทแทนที่ทั้งชุด · บริษัทที่ไม่มีแถวไม่ส่ง (กันล้างของเดิม)"""
    say = progress or (lambda _m: None)
    cl = _client(cfg)
    out = {"companies": {}, "rows": 0}
    for name, rows in data.items():
        if not rows:
            continue
        seen: dict[str, dict] = {}
        for r in rows:
            seen[r["code"]] = r
        rows = list(seen.values())
        for i in range(0, len(rows), CATALOG_CHUNK):
            cl.post("/api/import/catalog", {"company": name, "rows": rows[i:i + CATALOG_CHUNK],
                                           "replace": i == 0, "note": note}, timeout=120)
        out["companies"][name] = len(rows)
        out["rows"] += len(rows)
        say(f"{name} {len(rows):,} รหัส")
    return out


# ============================================================
#  📅 การใช้ "เดือนปัจจุบัน ถึงวันนี้" (MTD) — ให้กราฟรายเดือนของ dp มีเดือนล่าสุด (21/10/2026)
# ============================================================
# เจ้าของ: "ทำไม trend สุดแค่กันยายน ตอนนี้ตุลาคมแล้ว — ขอ Actual กับ Forecast เต็มเดือนให้เลือกได้"
#   Master ส่งเฉพาะเดือนที่ปิดแล้ว (การใช้ในเดือนนี้ยังไม่จบ จึงไม่ปนเข้า AVG/ROP — ถูกต้องแล้ว ห้ามเปลี่ยน)
#   ชุดนี้ส่ง "ยอดเบิกตั้งแต่วันที่ 1 ถึงตอนนี้" แยกต่างหาก ใช้โชว์บนกราฟอย่างเดียว · นิยามเดียวกับการใช้รายเดือน
#   (stock.move.line done → ปลายทางลูกค้า) · อ่านอย่างเดียว


async def fetch_mtd(rpc, company_ids: list[int] | None = None,
                    progress: Callable[[str], None] | None = None) -> dict:
    """คืน {"month": "YYYY-MM", "asof": "YYYY-MM-DD", "companies": {dp_name: [{code, inv_id, qty}]}}"""
    say = progress or (lambda _m: None)
    now = datetime.now(TH)
    ym = f"{now.year:04d}-{now.month:02d}"
    a, _b = _utc_range(ym)
    b = now.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    comps = await rpc.search_read("res.company", [], ["name"], limit=100, order="id asc")
    if company_ids:
        comps = [c for c in comps if c["id"] in company_ids]
    allowed = await allowed_company_ids(rpc)
    if allowed:
        comps = [c for c in comps if c["id"] in allowed]
    out: dict = {"month": ym, "asof": now.strftime("%Y-%m-%d"), "companies": {}}
    excl = await usage_exclusion(rpc, say)                  # 6/11/2026: ตัดซื้อขายระหว่างกัน — ชุดเดียวกับรายเดือน/รายวัน
    for c in comps:
        name = dp_company_name(c["id"], c.get("name"))
        prev = list(getattr(rpc, "company_ids", None) or [])
        rpc.company_ids = [c["id"]]
        try:
            g = await rpc.read_group("stock.move.line",
                                     [["state", "=", "done"], ["location_dest_id.usage", "=", "customer"],
                                      ["date", ">=", a], ["date", "<", b], ["company_id", "=", c["id"]]] + excl,
                                     ["qty_done"], ["product_id"])
            qty: dict[int, float] = {}
            for row in g:
                pid = _gid(row.get("product_id"))
                if pid:
                    qty[pid] = qty.get(pid, 0) + (row.get("qty_done") or 0)
            prods = await _read_chunked(rpc, "product.product", sorted(qty), ["ref_old_id", "default_code"]) if qty else []
        except Exception as e:  # noqa: BLE001
            say(f"[{name}] MTD: ข้าม — {str(e).splitlines()[0][:160]}")
            continue
        finally:
            rpc.company_ids = prev
        rows = []
        for p in prods:
            inv = (p.get("default_code") or "").strip()
            code = (p.get("ref_old_id") or "").strip() or inv
            q = round(qty.get(p["id"], 0), 3)
            if code and q:
                rows.append({"code": code, "inv_id": inv, "qty": q})
        out["companies"].setdefault(name, []).extend(rows)
        say(f"[{name}] ยอดเบิก {ym} ถึงวันนี้ {len(rows):,} สินค้า")
    return out


def push_mtd(data: dict, cfg: dict, note: str = "Auto_Approve_Odoo") -> dict:
    """ส่ง MTD เข้า dp (POST /api/import/mtd) — แต่ละบริษัทแทนที่ทั้งชุด · ส่งแม้ไม่มีแถว (เดือนใหม่เริ่ม = ล้างของเดือนก่อน)"""
    cl = _client(cfg)
    out = {"companies": {}, "month": data["month"], "asof": data["asof"]}
    for name, rows in data["companies"].items():
        seen: dict[str, dict] = {}
        for r in rows:
            if r["code"] in seen:
                seen[r["code"]]["qty"] = round(seen[r["code"]]["qty"] + r["qty"], 3)
            else:
                seen[r["code"]] = dict(r)
        rows = list(seen.values())
        for i in range(0, max(len(rows), 1), 1500):
            cl.post("/api/import/mtd", {"company": name, "month": data["month"], "asof": data["asof"],
                                        "rows": rows[i:i + 1500], "replace": i == 0, "note": note}, timeout=120)
        out["companies"][name] = len(rows)
    return out


# ============================================================
#  ยอดเบิกรายวันต่อสินค้า (6 พ.ย. 2569) — กราฟรายสัปดาห์/รายวันใน dp (กดแท่งเดือนเพื่อเจาะลง)
# ============================================================
# เจ้าของ: "เพิ่มกราฟราย week and day แบบ interactive" · ตอบคำถาม: ย้อนหลัง 24 เดือน · นิยามเดียวกับรายเดือนเป๊ะ
#   นิยาม = stock.move.line state=done · location_dest_id.usage=customer · company_id · วันที่ตาม **เวลาไทย** (UTC+7)
#   → Σ รายวันของเดือนหนึ่ง = ยอดใช้รายเดือนของ dp (read_group ด้านบนตัดเดือนด้วย _utc_range ตามเวลาไทยเหมือนกัน)
# ดึงด้วย search_read แบ่งหน้าด้วย id (keyset) แล้วรวมเป็นวันในฝั่ง Python — ไม่พึ่ง read_group `date:day`
#   (ป้ายวันที่ของ Odoo ขึ้นกับภาษา/เวอร์ชัน แปลงผิดง่าย) · อ่านอย่างเดียว · ส่งเฉพาะวันที่มียอด (dp ถือว่าวันที่ไม่มี = 0)
# รอบแรก (หรือครบ 30 วันจากรอบเต็มล่าสุด) = เต็ม DAILY_MONTHS เดือน · รอบอื่น = เฉพาะ DAILY_RECENT_DAYS วันล่าสุด (dp ลบช่วงนั้นแล้วใส่ใหม่)
DAILY_MONTHS = 24
DAILY_RECENT_DAYS = 60
DAILY_FULL_EVERY_DAYS = 30
DAILY_PAGE = 5000


def _month_windows(start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
    """ตัดช่วง [start, end) ตามต้นเดือนเวลาไทย — ให้แต่ละ query ไม่ใหญ่เกินไป"""
    out, cur = [], start
    while cur < end:
        nxt = datetime(cur.year + (cur.month == 12), (cur.month % 12) + 1, 1, tzinfo=TH)
        out.append((cur, min(nxt, end)))
        cur = nxt
    return out


def _utc_str(d: datetime) -> str:
    return d.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _th_day(utc_str: str) -> str:
    """'2026-10-31 18:30:00' (UTC) → '2026-11-01' (วันที่ตามเวลาไทย)"""
    d = datetime.strptime(utc_str[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).astimezone(TH)
    return d.strftime("%Y-%m-%d")


def daily_plan(state_file, months: int = DAILY_MONTHS, recent_days: int = DAILY_RECENT_DAYS,
               full_every: int = DAILY_FULL_EVERY_DAYS, force_full: bool = False) -> dict:
    """ตัดสินว่ารอบนี้ดึงเต็มหรือเฉพาะล่าสุด → {"full": bool, "months": n, "since": 'YYYY-MM-DD'|None}"""
    import json
    now = datetime.now(TH)
    last = None
    rule_ok = False
    try:
        _st = json.loads(state_file.read_text(encoding="utf-8"))
        last = datetime.strptime(_st.get("last_full", ""), "%Y-%m-%d").replace(tzinfo=TH)
        rule_ok = _st.get("rule") == usage_rule_sig()      # กติกาตัดซื้อขายระหว่างกันเปลี่ยน → ยอดย้อนหลังใน dp ต้องดึงใหม่ทั้งหมด
    except Exception:  # noqa: BLE001 — ไม่มีไฟล์/อ่านไม่ออก = ยังไม่เคยดึงเต็ม
        last = None
    full = force_full or last is None or not rule_ok or (now - last).days >= full_every
    return {"full": full, "months": months,
            "since": None if full else (now - timedelta(days=recent_days)).strftime("%Y-%m-%d")}


def daily_mark_full(state_file) -> None:
    import json
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps({"last_full": datetime.now(TH).strftime("%Y-%m-%d"), "rule": usage_rule_sig()}), encoding="utf-8")


async def fetch_daily(rpc, company_ids: list[int] | None = None, months: int = DAILY_MONTHS, since: str | None = None,
                      progress: Callable[[str], None] | None = None) -> dict:
    """คืน {"from": 'YYYY-MM-DD', "asof": 'YYYY-MM-DD', "full": bool, "companies": {dp_name: [{code, inv_id, days:[[d, qty],…]}]}}
    since=None → เต็ม `months` เดือน (ต้นเดือนที่ย้อนไป) · since='YYYY-MM-DD' → ตั้งแต่วันนั้น"""
    say = progress or (lambda _m: None)
    now = datetime.now(TH)
    if since:
        start = datetime.strptime(since, "%Y-%m-%d").replace(tzinfo=TH)
    else:
        y, m = now.year, now.month - months
        while m <= 0:
            m += 12
            y -= 1
        start = datetime(y, m, 1, tzinfo=TH)
    comps = await rpc.search_read("res.company", [], ["name"], limit=100, order="id asc")
    if company_ids:
        comps = [c for c in comps if c["id"] in company_ids]
    allowed = await allowed_company_ids(rpc)
    if allowed:
        comps = [c for c in comps if c["id"] in allowed]
    out: dict = {"from": start.strftime("%Y-%m-%d"), "asof": now.strftime("%Y-%m-%d"), "full": since is None, "companies": {}}
    excl = await usage_exclusion(rpc, say)                  # 6/11/2026: ตัดซื้อขายระหว่างกัน — ชุดเดียวกับรายเดือน/MTD
    for c in comps:
        name = dp_company_name(c["id"], c.get("name"))
        prev = list(getattr(rpc, "company_ids", None) or [])
        rpc.company_ids = [c["id"]]
        acc: dict[tuple[int, str], float] = {}
        try:
            for wa, wb in _month_windows(start, now):
                last_id, n_lines = 0, 0
                while True:
                    rows = await rpc.search_read(
                        "stock.move.line",
                        [["state", "=", "done"], ["location_dest_id.usage", "=", "customer"],
                         ["date", ">=", _utc_str(wa)], ["date", "<", _utc_str(wb)],
                         ["company_id", "=", c["id"]], ["id", ">", last_id]] + excl,
                        ["product_id", "date", "qty_done"], limit=DAILY_PAGE, order="id asc")
                    if not rows:
                        break
                    for r in rows:
                        pid = _gid(r.get("product_id"))
                        if not pid or not r.get("date"):
                            continue
                        k = (pid, _th_day(r["date"]))
                        acc[k] = acc.get(k, 0) + (r.get("qty_done") or 0)
                    n_lines += len(rows)
                    last_id = rows[-1]["id"]
                    if len(rows) < DAILY_PAGE:
                        break
                say(f"[{name}] รายวัน {wa.strftime('%Y-%m')}: {n_lines:,} บรรทัด")
            pids = sorted({p for p, _ in acc})
            prods = await _read_chunked(rpc, "product.product", pids, ["ref_old_id", "default_code"]) if pids else []
        except Exception as e:  # noqa: BLE001
            say(f"[{name}] รายวัน: ข้าม — {str(e).splitlines()[0][:160]}")
            continue
        finally:
            rpc.company_ids = prev
        by_code: dict[str, dict] = {}
        pinfo = {p["id"]: p for p in prods}
        for (pid, day), q in acc.items():
            p = pinfo.get(pid)
            if not p:
                continue
            inv = (p.get("default_code") or "").strip()
            code = (p.get("ref_old_id") or "").strip() or inv
            q = round(q, 3)
            if not code or not q:
                continue
            e = by_code.setdefault(code, {"code": code, "inv_id": inv, "_d": {}})
            e["_d"][day] = round(e["_d"].get(day, 0) + q, 3)      # รหัสเดียวหลาย product → รวมกัน (เหมือน push_mtd)
        rows_out = [{"code": e["code"], "inv_id": e["inv_id"], "days": sorted([d, q] for d, q in e["_d"].items())} for e in by_code.values()]
        out["companies"].setdefault(name, []).extend(rows_out)
        say(f"[{name}] ยอดเบิกรายวัน {out['from']} ถึง {out['asof']}: {len(rows_out):,} สินค้า · {sum(len(r['days']) for r in rows_out):,} วัน-สินค้า")
    return out


def push_daily(data: dict, cfg: dict, note: str = "Auto_Approve_Odoo", chunk: int = 500) -> dict:
    """ส่งรายวันเข้า dp (POST /api/import/daily) — บริษัทละหลายก้อน · ก้อนแรก replace (ลบวัน ≥ from ของบริษัทนั้นแล้วใส่ใหม่)"""
    cl = _client(cfg)
    out = {"companies": {}, "from": data["from"], "asof": data["asof"], "full": data.get("full", False)}
    for name, rows in data["companies"].items():
        for i in range(0, max(len(rows), 1), chunk):
            cl.post("/api/import/daily", {"company": name, "from": data["from"], "replace": i == 0,
                                          "rows": rows[i:i + chunk], "note": note, "quiet": i > 0}, timeout=180)
        out["companies"][name] = {"codes": len(rows), "days": sum(len(r["days"]) for r in rows)}
    return out


# ============================================================
#  🔀 Product Move — ของเข้า/ออกคลังหลัก EKW รายวัน (17 พ.ย. 2569) → dp กราฟ Incoming/Outgoing ในหน้า SKU
# ============================================================
# เจ้าของ: "ขอกราฟไว้ดู Product Move แบบ Outgoing กับ Incoming ว่าของเข้า-ออกคลังตอนไหน จำนวนเท่าไร" (ตอบ: ต้องเป็น stock.move จริงจาก Odoo)
#   อ่าน stock.move.line state=done ที่ต้นทาง "หรือ" ปลายทางเป็น location ขึ้นต้น EKW · คลังหลัก = ขึ้นต้น EKW และไม่มี segment RHO/SHO
#   (ตรงกับ dp รอบ 41) · นับเฉพาะที่ข้ามเขตคลังหลัก (EKW→EKW ภายในไม่นับ · EKW → EKW-CNI/SHO นับเป็นออก)
#   kind ตาม usage ของอีกฝั่ง: เข้า in_po (supplier) · in_tr (internal/transit) · in_adj (อื่นๆ) / ออก out_use (customer) · out_tr (internal/transit) · out_ret (supplier) · out_adj (อื่นๆ)
#   ทุกรอบดึงย้อน MOVES_DAYS วัน แล้ว dp ลบช่วงนั้นแทนที่ทั้งชุด (ไม่ต้องจำสถานะ) · อ่านอย่างเดียว
MOVES_DAYS = 120
MOVES_PAGE = 5000
_MAIN_PREFIX = "EKW"
_MAIN_EXCL_SEG = ("RHO", "SHO")


def is_main_loc(complete_name: str, prefix: str = _MAIN_PREFIX, excl: tuple = _MAIN_EXCL_SEG) -> bool:
    import re as _re
    n = (complete_name or "").strip().upper()
    if not n.startswith(prefix.upper()):
        return False
    segs = [x for x in _re.split(r"[/\- ]+", n) if x]
    return not any(x in excl for x in segs)


def move_kind(src_main: bool, dst_main: bool, src_usage: str, dst_usage: str) -> str | None:
    if src_main == dst_main:
        return None
    if dst_main:   # เข้า
        return "in_po" if src_usage == "supplier" else "in_tr" if src_usage in ("internal", "transit") else "in_adj"
    return ("out_use" if dst_usage == "customer" else "out_tr" if dst_usage in ("internal", "transit")
            else "out_ret" if dst_usage == "supplier" else "out_adj")


async def fetch_moves(rpc, company_ids: list[int] | None = None, days: int = MOVES_DAYS,
                      progress: Callable[[str], None] | None = None, prefix: str = _MAIN_PREFIX) -> dict:
    """คืน {"from", "asof", "companies": {dp_name: [{code, inv_id, days:[[d, kind, qty], …]}]}}"""
    say = progress or (lambda _m: None)
    now = datetime.now(TH)
    start = (now - timedelta(days=days)).replace(hour=0, minute=0, second=0, microsecond=0)
    comps = await rpc.search_read("res.company", [], ["name"], limit=100, order="id asc")
    if company_ids:
        comps = [c for c in comps if c["id"] in company_ids]
    allowed = await allowed_company_ids(rpc)
    if allowed:
        comps = [c for c in comps if c["id"] in allowed]
    out: dict = {"from": start.strftime("%Y-%m-%d"), "asof": now.strftime("%Y-%m-%d"), "companies": {}}
    loc_cache: dict[int, tuple[str, str]] = {}
    for c in comps:
        name = dp_company_name(c["id"], c.get("name"))
        prev = list(getattr(rpc, "company_ids", None) or [])
        rpc.company_ids = [c["id"]]
        acc: dict[tuple[int, str, str], float] = {}
        try:
            raw = []
            for wa, wb in _month_windows(start, now):
                last_id = 0
                while True:
                    rows = await rpc.search_read(
                        "stock.move.line",
                        [["state", "=", "done"], ["date", ">=", _utc_str(wa)], ["date", "<", _utc_str(wb)],
                         ["company_id", "=", c["id"]], ["id", ">", last_id],
                         "|", ["location_id.complete_name", "=ilike", prefix + "%"], ["location_dest_id.complete_name", "=ilike", prefix + "%"]],
                        ["product_id", "date", "qty_done", "location_id", "location_dest_id"], limit=MOVES_PAGE, order="id asc")
                    if not rows:
                        break
                    raw.extend(rows)
                    last_id = rows[-1]["id"]
                    if len(rows) < MOVES_PAGE:
                        break
                say(f"[{name}] Product Move {wa.strftime('%Y-%m')}: สะสม {len(raw):,} บรรทัด")
            need = sorted({_gid(r.get(f)) for r in raw for f in ("location_id", "location_dest_id")} - set(loc_cache) - {None})
            if need:
                for l in await _read_chunked(rpc, "stock.location", need, ["complete_name", "usage"]):
                    loc_cache[l["id"]] = (l.get("complete_name") or "", l.get("usage") or "")
            for r in raw:
                pid = _gid(r.get("product_id")); s = _gid(r.get("location_id")); t = _gid(r.get("location_dest_id"))
                if not pid or not r.get("date") or s is None or t is None:
                    continue
                sn, su = loc_cache.get(s, ("", "")); tn, tu = loc_cache.get(t, ("", ""))
                k = move_kind(is_main_loc(sn, prefix), is_main_loc(tn, prefix), su, tu)
                if not k:
                    continue
                key = (pid, _th_day(r["date"]), k)
                acc[key] = acc.get(key, 0) + (r.get("qty_done") or 0)
            pids = sorted({p for p, _, _ in acc})
            prods = await _read_chunked(rpc, "product.product", pids, ["ref_old_id", "default_code"]) if pids else []
        except Exception as e:  # noqa: BLE001
            say(f"[{name}] Product Move: ข้าม — {str(e).splitlines()[0][:160]}")
            continue
        finally:
            rpc.company_ids = prev
        pinfo = {p["id"]: p for p in prods}
        by_code: dict[str, dict] = {}
        for (pid, day, k), q in acc.items():
            p = pinfo.get(pid)
            if not p:
                continue
            inv = (p.get("default_code") or "").strip()
            code = (p.get("ref_old_id") or "").strip() or inv
            if not code or not round(q, 3):
                continue
            e = by_code.setdefault(code, {"code": code, "inv_id": inv, "_d": {}})
            e["_d"][(day, k)] = round(e["_d"].get((day, k), 0) + q, 3)
        rows_out = [{"code": e["code"], "inv_id": e["inv_id"], "days": sorted([d, k, q] for (d, k), q in e["_d"].items())} for e in by_code.values()]
        out["companies"][name] = rows_out
        say(f"[{name}] Product Move {out['from']} ถึง {out['asof']}: {len(rows_out):,} สินค้า · {sum(len(r['days']) for r in rows_out):,} รายการ-วัน")
    return out


def push_moves(data: dict, cfg: dict, note: str = "Auto_Approve_Odoo", chunk: int = 500) -> dict:
    """ส่งเข้า dp (POST /api/import/moves) — ก้อนแรก replace (ลบวัน ≥ from ของบริษัทนั้น) · บริษัทที่ไม่มีแถวก็ส่ง (ล้างช่วงนั้น)"""
    cl = _client(cfg)
    out = {"companies": {}, "from": data["from"], "asof": data["asof"]}
    for name, rows in data["companies"].items():
        for i in range(0, max(len(rows), 1), chunk):
            cl.post("/api/import/moves", {"company": name, "from": data["from"], "asof": data["asof"], "replace": i == 0,
                                          "rows": rows[i:i + chunk], "note": note, "quiet": i > 0}, timeout=180)
        out["companies"][name] = {"codes": len(rows), "n": sum(len(r["days"]) for r in rows)}
    return out
