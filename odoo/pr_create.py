"""
odoo/pr_create.py — เปิด "ใบขอซื้อ (PR)" ใน Odoo จากคิวที่เว็บ dp ส่งมา · **สร้างเป็นร่าง (draft) เท่านั้น**

ที่มาของฟีเจอร์ (18/09/2026): เจ้าของสั่งว่า "AI ประเมินแล้วว่าสินค้า xxx ขายแน่นอน ให้มีปุ่มกดเปิด PR อัตโนมัติใน Odoo"

═══ กฎเหล็กของไฟล์นี้ (ห้ามละเมิด — เป็นหลักการข้อ 1 ของทั้งโปรเจกต์) ═══
  ① **คนเป็นคนกด** ไฟล์นี้ไม่มีใครเรียกเองอัตโนมัติ ต้องมีคนกดปุ่มในหน้า Review เท่านั้น
  ② **สร้างได้อย่างเดียว ไม่ approve** — ห้ามเรียก action_approve_* / action_confirm / button อะไรก็ตามจากไฟล์นี้
     PR ที่เปิดจะอยู่สถานะ draft และต้องผ่านสายอนุมัติปกติของบริษัทเหมือน PR ที่คนพิมพ์เอง
  ③ **ไม่เดาชื่อฟิลด์** — อ่านโครงสร้างจริงด้วย fields_get + default_get ทุกครั้ง
     ถ้าเจอฟิลด์บังคับที่เติมค่าให้ไม่ได้ ให้ "หยุดแล้วบอกชื่อฟิลด์" ดีกว่าสร้างใบเสียๆ ไว้ในระบบ
  ④ **มีโหมดตรวจก่อน (dry-run)** ที่คำนวณค่าทุกอย่างแล้วไม่เขียนอะไรเลย — เป็นค่าเริ่มต้นของปุ่มในหน้าจอ

การจับคู่สินค้า: dp.code = Odoo product.product.ref_old_id (รหัส SLC-MASTER-INV)
                 dp.inv_id = Odoo product.product.default_code — ใช้เป็นตัวสำรองถ้า ref_old_id ไม่เจอ
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from .rpc import OdooRPC, OdooError
from .dp_sync import DpClient, DpSyncError, dp_settings

TH_TZ = timezone(timedelta(hours=7))          # Windows ไม่มีฐานข้อมูล time zone — ห้ามใช้ ZoneInfo (ดู CLAUDE.md ข้อ 9)

PR_MODEL = "purchase.request"
LINE_MODEL = "product.request.line"
# ชื่อบริษัทฝั่ง dp → id ของ Odoo (ตรงข้ามกับ DP_COMPANY ใน expiry.py)
CO_ID = {"SLC": 1, "Claire": 2, "AAS": 3, "InterLab": 4, "Lumie": 9, "LumieLab": 15}
# เมธอดที่ห้ามเรียกจากไฟล์นี้เด็ดขาด — มีไว้ให้เทสต์ grep เจอ และให้คนอ่านโค้ดเห็นเจตนา
FORBIDDEN = ("action_approve_dept_manager", "action_approve_head_manager", "action_sign_prepare", "button_confirm")

# ปุ่ม "ส่งขออนุมัติ" ของใบร่าง — ยืนยันจากฟอร์มจริง 19/09/2026 (read-only):
#   <button name="action_send_request" string="Prepared By"
#           attrs="{'invisible': [('state','not in',['draft'])]}"/>   ← ปุ่ม object ตัวเดียวที่โผล่ตอน draft
# **ไม่ใช่การอนุมัติ** — เป็นการที่ "ผู้ขอ" ส่งใบของตัวเองเข้าสายอนุมัติ จึงไม่อยู่ใน FORBIDDEN
# ป้ายบนปุ่มเขียนว่า "Prepared By" ซึ่งซ้ำกับปุ่มคนละตัวของ PO/SO — **ยึดชื่อ method ห้ามยึดป้าย**
# ไม่มี wizard (ต่างจากปุ่ม Reject ที่มี 3 wizard) → เรียกทีเดียวจบ แต่ยังตัดสินจาก state หลังกดเสมอ
SUBMIT_METHOD = "action_send_request"
SUBMIT_EXPECTED = "department_approve"   # คาดไว้เฉย ๆ — ตัดสินจริงจาก "state เปลี่ยนไหม" ไม่ได้ hardcode
# ชื่อฟิลด์ "จำนวน" บนบรรทัด PR ต่างกันไปตามโมดูล — ของ SLC ใช้ `amount_required` (เห็นจากข้อมูลจริงใน tests/test_mock.py)
# แต่ถ้าวันหนึ่งเปลี่ยนเป็น product_qty ก็ต้องยังทำงานได้ → เติมทุกตัวที่มีจริงและไม่ readonly
QTY_FIELDS = ("amount_required", "product_qty", "product_uom_qty", "qty", "quantity")
UOM_FIELDS = ("product_uom_id", "product_uom", "uom_id")
# 22/09/2026 ค่ำ — สาเหตุจริงของ "Atleast one product line have to be define!" (PR2609-0248/0250/0251):
#   บรรทัดเข้าใบครบ (Odoo นับได้ 1) แต่ปุ่ม action_send_request นับเฉพาะบรรทัดที่มี **Delivery Location**
#   (`product.request.line.location_id` — many2many ไป stock.location · ฟอร์มไม่ได้ mark required · fields_get ก็ไม่บอก)
#   พิสูจน์กับใบจริง: เติม location_id = EKW-WHS ให้บรรทัดของ PR2609-0251 แล้วกดปุ่มซ้ำ → department_approve ทันที
#   → บอทต้องเติม location_id ทุกบรรทัด · เลือกแบบ "ดูจากใบที่คนเปิดล่าสุดของบริษัทนั้น" (ไม่ hardcode id)
LOC_FIELD = "location_id"
HDR_PICK_FIELDS = ("urgency", "impact", "priority")   # ฟอร์มบังคับ (required ใน arch) แต่ default_get ไม่ให้ค่า → เอาค่าที่ใบล่าสุดของบริษัทใช้
# 23/09/2026: dp ส่ง "รายละเอียดใบ" มากับแถวคิว (คนกรอกในกล่องเปิด PR ของเว็บ dp — เจ้าของขอ Date=Today · Urgency/Impact=High ·
#   Target date=Today+LT แก้ได้ · Delivery Location=EKW-WHS · Note "สินค้าเร่งด่วนพิเศษ" + target date)
#   คอลัมน์ใน pr_queue: urgency · impact · target_date (YYYY-MM-DD) · location (ชื่อคลังตาม complete_name/name) · pr_note
#   กฎ: ค่าจากคิว "ชนะ" ค่าที่เดาจากใบล่าสุด (HDR_PICK_FIELDS/recent_choices) แต่ **ยังไม่เดาชื่อฟิลด์** — ใส่เฉพาะฟิลด์ที่ fields_get บอกว่ามีจริงและไม่ readonly
#   และค่าของ selection ต้องแปลงผ่านรายการ selection จริงของฟิลด์ (_sel_key) · แถวเก่าที่ไม่มีค่า → ทำแบบเดิมทุกอย่าง
DETAIL_LEVELS = ("high", "medium", "low")
LINE_DATE_FIELDS = ("date_required",)            # "Request Date" ของบรรทัด = Target date ที่คนกรอก (ชื่อที่ยืนยันจาก fields_get 19/09)
HDR_TARGET_FIELDS = ("date_required", "date_planned", "target_date", "date_end")   # หัวใบบางโมดูลมีวันที่ต้องการของ — เติมเฉพาะที่มีจริง


class PrCreateError(Exception):
    """สร้าง PR ไม่ได้ — ข้อความในนี้เอาไปโชว์ให้ผู้ใช้อ่านได้เลย"""


# ───────────────────────── คิวจากเว็บ dp ─────────────────────────
def _client(cfg: dict) -> DpClient:
    url, key, pin = dp_settings(cfg)
    return DpClient(url, key, pin).connect()


def fetch_queue(cfg: dict) -> list[dict]:
    """ดึงรายการที่รออยู่ในคิวของ dp (status = queued) — เรียงเก่าไปใหม่"""
    cl = _client(cfg)
    j = cl.get("/api/import/pr-queue?status=queued&limit=800")
    rows = j.get("rows") or []
    return sorted(rows, key=lambda r: r.get("id") or 0)


def report_results(cfg: dict, results: list[dict]) -> dict:
    """ส่งผลกลับ dp — results = [{id, status: done|failed|sent, odoo_pr, msg}]"""
    if not results:
        return {"updated": 0}
    cl = _client(cfg)
    return cl.post("/api/import/pr-queue/result", {"results": results})


# ───────────────────────── อ่านโครงสร้างจริงของ Odoo ─────────────────────────
async def describe(rpc: OdooRPC) -> dict:
    """
    อ่านโครงสร้าง purchase.request / product.request.line จากระบบจริง
    คืน {line_field, pr_required, line_required, pr_fields, line_fields}
      line_field = ชื่อฟิลด์ one2many บนหัว PR ที่ชี้ไปยังบรรทัด (ไม่เดา — หาเอาจาก relation จริง)
    """
    pr_f = await rpc.call(PR_MODEL, "fields_get", [[]], {"attributes": ["string", "type", "required", "relation", "readonly", "relation_field", "selection"]})
    ln_f = await rpc.call(LINE_MODEL, "fields_get", [[]], {"attributes": ["string", "type", "required", "relation", "readonly"]})
    # 22/09/2026: PR2609-0248 ถูกสร้างเป็นร่าง "1 บรรทัด" (ตามที่บอทนับเอง) แต่ Odoo ปฏิเสธ action_send_request ว่า
    # "Atleast one product line have to be define!" = บรรทัดไม่ได้เข้าใบจริง → หัว PR อาจมี one2many ไปยัง product.request.line
    # มากกว่า 1 ฟิลด์ (ตัวที่เจอตัวแรกอาจเป็น related/computed ที่เขียนแล้ว Odoo เงียบๆ ทิ้ง) จึงเก็บ "ทุกตัว" ไว้ตรวจหลังสร้าง
    # และเลือกตัวที่เขียนได้ (ไม่ readonly) และมี relation_field ก่อน
    cands = [{"name": n, "string": m.get("string"), "readonly": bool(m.get("readonly")), "relation_field": m.get("relation_field")}
             for n, m in pr_f.items() if m.get("type") == "one2many" and m.get("relation") == LINE_MODEL]
    # ฟิลด์ที่อยู่บนฟอร์มจริง (คนกรอกเอง) = ฟิลด์ที่ปุ่มส่งขออนุมัติตรวจ — ให้คะแนนสูงสุด (อ่านอย่างเดียว ไม่บังคับต้องได้)
    on_form: list[str] = []
    if len(cands) > 1:
        try:
            view = await rpc.call(PR_MODEL, "get_view", [], {"view_type": "form"})
        except OdooError:
            try:
                view = await rpc.call(PR_MODEL, "fields_view_get", [], {"view_type": "form"})
            except OdooError:
                view = None
        arch = (view or {}).get("arch") or ""
        on_form = [c["name"] for c in cands if f'name="{c["name"]}"' in arch]
    for c in cands:
        c["on_form"] = c["name"] in on_form
    ranked = sorted(cands, key=lambda c: (not c["on_form"], c["readonly"], not c["relation_field"]))
    pick = ranked[0] if ranked else None
    line_field = pick["name"] if pick else None
    req = lambda d: sorted(k for k, v in d.items() if v.get("required") and not v.get("readonly"))
    return {"line_field": line_field, "line_candidates": cands, "pr_required": req(pr_f), "line_required": req(ln_f),
            "pr_fields": pr_f, "line_fields": ln_f}


# 19/09/2026: เจ้าของขอ "กดเปิด PR แล้วให้ไปโผล่หน้ารอ Approve เลย" — ตอนนี้บอทสร้างได้แค่สถานะ draft
# (ตามกฎเหล็กข้อ 2) ต้องมีคนกด "ส่งขออนุมัติ" ในหน้า Odoo เองก่อน ถึงจะขยับไป department_approve
# ยังไม่รู้ "ชื่อเมธอด" ของปุ่มส่งขออนุมัติจริง (โมดูลนี้ custom ไม่ใช่ OCA — เดาไม่ได้ ต้องอ่านจากระบบจริงเหมือนฟิลด์อื่นๆ
# ที่ผ่านมา — บทเรียนจาก assigned_to: เดาแล้วพังมาแล้ว 2 รอบ) ฟังก์ชันนี้จึง **อ่านอย่างเดียว ไม่เรียกอะไรทั้งนั้น**
# ดึง arch ของฟอร์ม purchase.request มาหาปุ่ม type="object" ที่โชว์ตอน state=draft แล้วคืนชื่อเมธอด+ป้ายให้ดูก่อน
async def draft_buttons(rpc: OdooRPC) -> dict:
    """
    คืน {buttons:[{name, string, states, forbidden}], view_note}
    buttons = ปุ่ม type="object" บนฟอร์ม purchase.request ที่โชว์ตอน state=draft (หรือไม่ระบุ states เลย = โชว์เสมอ)
    forbidden=True ถ้าเมธอดนั้นอยู่ใน FORBIDDEN อยู่แล้ว (กันเผื่อ — ไม่ควรมีตัวไหน True)
    """
    import xml.etree.ElementTree as ET

    view = None
    view_note = ""
    try:
        view = await rpc.call(PR_MODEL, "get_view", [], {"view_type": "form"})
    except OdooError:
        try:
            view = await rpc.call(PR_MODEL, "fields_view_get", [], {"view_type": "form"})
        except OdooError as e:
            raise PrCreateError(f"อ่านฟอร์ม {PR_MODEL} ไม่ได้ทั้ง get_view และ fields_view_get — {e}") from e
    arch = (view or {}).get("arch") or ""
    if not arch:
        raise PrCreateError(f"Odoo ไม่ส่ง arch ของฟอร์ม {PR_MODEL} กลับมา — ตรวจสิทธิ์อ่าน ir.ui.view")
    try:
        root = ET.fromstring(arch)
    except ET.ParseError as e:
        return {"buttons": [], "view_note": f"parse arch ไม่ได้ ({e}) — arch ยาว {len(arch)} ตัวอักษร ให้ส่งไปดูตรงๆ"}

    seen: dict[str, dict] = {}
    for btn in root.iter("button"):
        name = btn.get("name")
        if not name or btn.get("type") != "object":
            continue
        states = btn.get("states") or ""
        # โชว์เฉพาะปุ่มที่เกี่ยวกับ draft: ระบุ states แล้วมี draft อยู่ในนั้น หรือไม่ระบุ states เลย (แปลว่าโชว์ทุก state)
        if states and "draft" not in [s.strip() for s in states.split(",")]:
            continue
        if name not in seen:
            seen[name] = {"name": name, "string": btn.get("string") or "", "states": states or "(ทุก state)",
                          "forbidden": name in FORBIDDEN}
    return {"buttons": sorted(seen.values(), key=lambda b: b["name"]), "view_note": view_note}


# 18/11/2026: เจ้าของ — "ตอนเปิด PR พิมพ์ Note ใน dp แล้วไม่ขึ้นแท็บ Notes ใน Odoo" → เดิมเขียนลง `description` เท่านั้น
#   (ถ้าโมดูลนี้ไม่มี description หรือแท็บ Notes เป็นฟิลด์อื่น ข้อความจะหายเงียบ) · หา "ฟิลด์ของแท็บ Notes" จากระบบจริง ไม่เดา:
#   1) config.yaml → pr_create.note_field  2) arch ฟอร์ม: <page> ที่ string มี note/หมายเหตุ → <field> ตัวแรกที่เป็น text/html/char เขียนได้
#   3) ชื่อที่พบบ่อย (description, note, notes, remark …) ที่เป็น text/html เขียนได้ · อ่านอย่างเดียว · จำผลไว้ต่อ process
NOTE_FIELD_CANDS = ("description", "note", "notes", "remark", "remarks", "internal_note", "comment", "comments", "reason")
_NOTE_FIELD_CACHE: dict = {}


async def find_note_field(rpc: OdooRPC, pr_fields: dict, forced: str | None = None) -> dict:
    """คืน {field, type, src} หรือ {field: None, src: เหตุผล}"""
    ok = lambda n: n in pr_fields and pr_fields[n].get("type") in ("text", "html", "char") and not pr_fields[n].get("readonly")
    if forced:
        return {"field": forced, "type": (pr_fields.get(forced) or {}).get("type"), "src": "config pr_create.note_field"} if forced in pr_fields \
            else {"field": None, "src": f"config pr_create.note_field = {forced} แต่ไม่มีฟิลด์นี้ใน {PR_MODEL}"}
    if "v" in _NOTE_FIELD_CACHE:
        return _NOTE_FIELD_CACHE["v"]
    res = None
    try:
        import xml.etree.ElementTree as ET
        try:
            view = await rpc.call(PR_MODEL, "get_view", [], {"view_type": "form"})
        except OdooError:
            view = await rpc.call(PR_MODEL, "fields_view_get", [], {"view_type": "form"})
        root = ET.fromstring((view or {}).get("arch") or "<form/>")
        for pg in root.iter("page"):
            lbl = (pg.get("string") or pg.get("name") or "").lower()
            if "note" in lbl or "หมายเหตุ" in lbl or "remark" in lbl:
                for fe in pg.iter("field"):
                    n = fe.get("name")
                    if n and ok(n):
                        res = {"field": n, "type": pr_fields[n].get("type"), "src": f"แท็บ “{pg.get('string') or pg.get('name')}” ในฟอร์ม"}
                        break
            if res:
                break
    except Exception:  # noqa: BLE001 — อ่าน arch ไม่ได้ → ใช้ชื่อที่พบบ่อยแทน
        res = None
    if not res:
        n = next((c for c in NOTE_FIELD_CANDS if ok(c) and pr_fields[c].get("type") in ("text", "html")), None)
        res = {"field": n, "type": (pr_fields.get(n) or {}).get("type"), "src": "ชื่อฟิลด์ที่พบบ่อย"} if n else {"field": None, "src": "หาไม่เจอ — ตั้ง pr_create.note_field ใน config.yaml (ดู /api/pr_fields)"}
    _NOTE_FIELD_CACHE["v"] = res
    return res


def _note_val(text: str, ftype: str | None) -> str:
    if ftype == "html":
        import html as _h
        return "".join(f"<p>{_h.escape(line) or '<br/>'}</p>" for line in text.split("\n"))
    return text


async def resolve_products(rpc: OdooRPC, rows: list[dict], company_id: int) -> dict[str, dict]:
    """
    หา product.product ของแต่ละแถวในคิว · คืน {queue_id: {product_id, uom_id, name, matched_by}}
    แถวที่หาไม่เจอจะไม่อยู่ใน dict (ผู้เรียกต้องรายงานเป็น failed)
    """
    codes = sorted({(r.get("code") or "").strip() for r in rows if r.get("code")})
    invs = sorted({(r.get("inv_id") or "").strip() for r in rows if r.get("inv_id")})
    dom_co = ["|", ("company_id", "=", False), ("company_id", "=", company_id)]
    found: dict[str, dict] = {}
    for field, keys in (("ref_old_id", codes), ("default_code", invs)):
        if not keys:
            continue
        for i in range(0, len(keys), 200):
            part = keys[i:i + 200]
            recs = await rpc.search_read(
                "product.product", [(field, "in", part)] + dom_co,
                ["ref_old_id", "default_code", "name", "uom_id", "company_id"], limit=1000)
            for p in recs:
                k = (p.get(field) or "").strip()
                if k and k not in found:
                    found[k] = {"product_id": p["id"], "uom_id": (p.get("uom_id") or [None])[0],
                                "name": p.get("name") or "", "matched_by": field}
    out: dict[str, dict] = {}
    for r in rows:
        hit = found.get((r.get("code") or "").strip()) or found.get((r.get("inv_id") or "").strip())
        if hit:
            out[str(r["id"])] = hit
    return out


# ───────────────────────── ค่าที่ใบของคนใช้ล่าสุด (Delivery Location / urgency…) ─────────────────────────
def _most_common(vals: list) -> Any:
    cnt: dict = {}
    for v in vals:
        if v in (None, False, "", []):
            continue
        k = v if not isinstance(v, list) else tuple(v)
        cnt[k] = cnt.get(k, 0) + 1
    if not cnt:
        return None
    best = max(cnt.items(), key=lambda kv: kv[1])[0]
    return list(best) if isinstance(best, tuple) else best


def _sel_key(meta: dict, want: str | None) -> Any:
    """แปลงค่าที่คนเลือกใน dp (high/medium/low) เป็น key ของ selection จริงของฟิลด์ — เทียบทั้ง key และป้าย (ไม่สนตัวพิมพ์)
    fields_get ไม่ส่ง selection มา (เช่น FakeRPC/รุ่นเก่า) → คืน want ตรงๆ (ค่าที่ dp ใช้เป็น key มาตรฐานของโมดูล PR: เห็นจากใบจริง 22/09 = medium/high)"""
    if not want:
        return None
    w = str(want).strip().lower()
    sel = (meta or {}).get("selection")
    if not sel:
        return w
    for pair in sel:
        try:
            k, lbl = pair[0], pair[1]
        except (TypeError, IndexError, KeyError):
            continue
        if str(k).lower() == w or str(lbl).strip().lower() == w or str(lbl).strip().lower().startswith(w):
            return k
    return None          # ฟิลด์นี้ไม่มีค่านี้ให้เลือก → ไม่ใส่ (ปล่อยให้วิธีเดิมจากใบล่าสุดทำงาน)


def _iso_date(v: Any) -> str | None:
    """รับเฉพาะ YYYY-MM-DD ที่เป็นวันจริง — อย่างอื่นคืน None (ไม่เดา)"""
    if not v:
        return None
    t = str(v).strip()[:10]
    try:
        datetime.strptime(t, "%Y-%m-%d")
    except ValueError:
        return None
    return t


def queue_detail(rows: list[dict]) -> dict:
    """สรุป "รายละเอียดใบ" จากแถวคิวของบริษัทเดียวกัน (ใบเดียว): urgency/impact/location = ค่าที่พบบ่อยสุดในชุด ·
    target = ต่ำสุด–สูงสุด (ใช้ในหมายเหตุ) · notes = ข้อความ Note ไม่ซ้ำ · ต่อบรรทัดยังใช้ target_date ของแถวตัวเอง"""
    lv = lambda k: _most_common([str(r.get(k) or "").strip().lower() for r in rows if str(r.get(k) or "").strip().lower() in DETAIL_LEVELS])
    targets = sorted({d for d in (_iso_date(r.get("target_date")) for r in rows) if d})
    notes: list[str] = []
    for r in rows:
        n = str(r.get("pr_note") or "").strip()
        if n and n not in notes:
            notes.append(n)
    return {"urgency": lv("urgency"), "impact": lv("impact"),
            "location": _most_common([str(r.get("location") or "").strip() for r in rows]) or None,
            "targets": targets, "notes": notes,
            "any": any(r.get(k) for r in rows for k in ("urgency", "impact", "target_date", "location", "pr_note"))}


async def recent_choices(rpc: OdooRPC, company_id: int, desc: dict, cfg: dict | None = None, whs: str | None = None,
                         want_loc: str | None = None) -> dict:
    """
    23/09/2026: want_loc = ชื่อ Delivery Location ที่คนกรอกในเว็บ dp (เช่น EKW-WHS) — ค้นด้วย complete_name แล้ว name ในบริษัทนั้น (หรือกลาง)
      เจอ = ใช้ก่อนทุกทาง (location_src="จากคิว dp") · ไม่เจอ = บอกใน location_miss แล้วถอยไปทางเดิม (config → ใบล่าสุด → คลังบริษัท)

    ดูใบขอซื้อ/บรรทัดที่ "คน" เปิดล่าสุดของบริษัทนี้ แล้วเอาค่าที่ใช้บ่อยสุดมาเป็นแบบ — ไม่ hardcode id ใด ๆ
    คืน {location_id, location_name, location_src, hdr:{urgency,…}} · ทุกอย่างครอบ try/except: หาไม่ได้ = None (ไม่ล้ม)
    ลำดับ Delivery Location: config.yaml → pr_queue.location[<company_id หรือชื่อ dp>] (ชื่อ complete_name)
      → บรรทัด PR ล่าสุด 80 บรรทัดของบริษัท (ถ้า dp ส่ง whs=TLH มาและมี location ชื่อขึ้นต้น TLH ในชุดนั้น ใช้ตัวนั้น)
      → stock.warehouse ของบริษัท (lot_stock_id) เป็นทางสุดท้าย
    """
    out: dict[str, Any] = {"location_id": None, "location_name": None, "location_src": None, "hdr": {}}
    ctx = {"allowed_company_ids": [company_id], "company_id": company_id}
    lf = (desc.get("line_fields") or {}).get(LOC_FIELD) or {}
    if lf.get("relation") == "stock.location" and not lf.get("readonly"):
        # 0) ชื่อคลังที่คนกรอกในเว็บ dp (23/09/2026) — ชนะ config/ใบล่าสุด · ค้น complete_name ก่อน แล้ว name (เช่น "EKW-WHS" อาจเป็น name ของ "EKW/WHS")
        if want_loc and str(want_loc).strip():
            wl = str(want_loc).strip()
            try:
                hit = await rpc.search_read("stock.location", [["complete_name", "=", wl], ["company_id", "in", [company_id, False]]],
                                            ["complete_name"], limit=1)
                if not hit:
                    hit = await rpc.search_read("stock.location", [["name", "=", wl], ["company_id", "in", [company_id, False]]],
                                                ["complete_name"], limit=1)
                if hit:
                    out.update(location_id=hit[0]["id"], location_name=hit[0]["complete_name"], location_src="จากคิว dp (ที่คนกรอก)")
                else:
                    out["location_miss"] = wl
            except Exception as e:      # noqa: BLE001
                out["location_miss"] = wl
                out["location_err"] = str(e)[:200]
        # 1) config override
        want = None
        loc_cfg = ((cfg or {}).get("pr_queue") or {}).get("location") or {}
        for k, v in loc_cfg.items():
            if str(k) == str(company_id) or CO_ID.get(str(k)) == company_id:
                want = str(v).strip()
        try:
            if want and not out["location_id"]:
                hit = await rpc.search_read("stock.location", [["complete_name", "=", want], ["company_id", "in", [company_id, False]]],
                                            ["complete_name"], limit=1)
                if hit:
                    out.update(location_id=hit[0]["id"], location_name=hit[0]["complete_name"], location_src="config")
            if not out["location_id"]:
                lines = await rpc.call(LINE_MODEL, "search_read",
                                       [[["company_id", "=", company_id], [LOC_FIELD, "!=", False]]],
                                       {"fields": [LOC_FIELD], "limit": 80, "order": "id desc", "context": ctx})
                ids = []
                for l in lines:
                    v = l.get(LOC_FIELD)
                    if isinstance(v, list) and v:
                        ids.append(v[0] if isinstance(v[0], int) else v[0])
                    elif isinstance(v, int):
                        ids.append(v)
                if ids:
                    uniq = sorted(set(ids))
                    names = {r["id"]: r.get("complete_name") or "" for r in await rpc.read("stock.location", uniq, ["complete_name"])}
                    pick = None
                    if whs and str(whs).upper().startswith("TLH"):
                        tl = [i for i in ids if str(names.get(i, "")).upper().startswith("TLH")]
                        pick = _most_common(tl)
                    if not pick:
                        pick = _most_common(ids)
                    out.update(location_id=pick, location_name=names.get(pick), location_src=f"ใบล่าสุดของบริษัท ({len(lines)} บรรทัด)")
            if not out["location_id"]:
                wh = await rpc.search_read("stock.warehouse", [["company_id", "=", company_id]], ["lot_stock_id", "name"], limit=1)
                if wh and wh[0].get("lot_stock_id"):
                    out.update(location_id=wh[0]["lot_stock_id"][0], location_name=wh[0]["lot_stock_id"][1], location_src="คลังของบริษัท (stock.warehouse)")
        except Exception as e:      # noqa: BLE001 — หาไม่ได้ต้องไม่ทำให้การเปิดใบล้ม แค่บอกไว้ในผล
            out["location_err"] = str(e)[:200]
    # ค่าหัวใบที่ฟอร์มบังคับแต่ default_get ไม่ให้ (urgency/impact/priority) — เอาจากใบล่าสุดของบริษัท
    pf = desc.get("pr_fields") or {}
    hdr_names = [n for n in HDR_PICK_FIELDS if n in pf and not pf[n].get("readonly")]
    if hdr_names:
        try:
            prs = await rpc.call(PR_MODEL, "search_read", [[["company_id", "=", company_id], ["state", "not in", ["draft", "cancel", "rejected"]]]],
                                 {"fields": hdr_names, "limit": 40, "order": "id desc", "context": ctx})
            for n in hdr_names:
                v = _most_common([p.get(n) for p in prs])
                if v is not None:
                    out["hdr"][n] = v[0] if isinstance(v, list) else v
        except Exception as e:      # noqa: BLE001
            out["hdr_err"] = str(e)[:200]
    return out


# ───────────────────────── ประกอบค่าและสร้างจริง ─────────────────────────
def _pick_default(defaults: dict, meta: dict, name: str) -> Any:
    v = defaults.get(name)
    if isinstance(v, (list, tuple)) and v:        # many2one ที่ default_get คืนเป็น [id, name]
        return v[0]
    return v


async def build_vals(rpc: OdooRPC, company_id: int, rows: list[dict], products: dict[str, dict],
                     desc: dict, note: str = "", uid: int | None = None, choices: dict | None = None,
                     detail: dict | None = None) -> dict:
    """
    ประกอบ dict ที่จะส่งเข้า create() — ยังไม่เขียนอะไรลง Odoo
    ค่าเริ่มต้นทุกตัวมาจาก default_get ของ Odoo เอง (เหมือนเปิดฟอร์มเปล่าบนหน้าจอ) แล้วเติมเฉพาะที่จำเป็น
    """
    if not desc.get("line_field"):
        raise PrCreateError(f"หาฟิลด์บรรทัดบน {PR_MODEL} ไม่เจอ (ต้องเป็น one2many ไปยัง {LINE_MODEL}) — "
                            "โครงสร้าง Odoo อาจเปลี่ยน ให้แจ้งผู้ดูแลก่อนใช้ปุ่มนี้")
    ctx = {"allowed_company_ids": [company_id], "company_id": company_id, "default_company_id": company_id}
    # 19/09/2026: เจอจาก error จริง — Odoo ปฏิเสธ create() เพราะ `assigned_to` แม้ fields_get ไม่ได้บอกว่า required
    # (แปลว่าบังคับด้วยกลไกอื่นที่ fields_get มองไม่เห็น เช่น onchange/constrain) → เพิ่มเข้าไปในชุดที่ "ลองขอ default
    # จาก Odoo เอง" เหมือน requested_by · ถ้าฟิลด์นี้ไม่มีจริงในระบบ `n in desc["pr_fields"]` ด้านล่างจะกรองทิ้งเอง ปลอดภัย
    hdr_names = sorted(set(desc["pr_required"]) | {"date_start", "requested_by", "assigned_to", "company_id", "picking_type_id", "description"})
    hdr_names = [n for n in hdr_names if n in desc["pr_fields"]]
    defaults = await rpc.call(PR_MODEL, "default_get", [hdr_names], {"context": ctx})

    today = datetime.now(TH_TZ).strftime("%Y-%m-%d")
    vals: dict[str, Any] = {}
    for n in hdr_names:
        v = _pick_default(defaults, desc["pr_fields"][n], n)
        if v not in (None, False, "", []):
            vals[n] = v
    vals["company_id"] = company_id
    if "date_start" in desc["pr_fields"]:
        vals.setdefault("date_start", today)
    if "description" in desc["pr_fields"]:
        vals["description"] = (note or "จาก Demand Planning Dashboard (DP-Forecast)")[:1000]
    # 22/09/2026: urgency/impact/priority — ฟอร์มบังคับ (required ใน arch) แต่ default_get ว่าง → ใช้ค่าที่ใบล่าสุดของบริษัทใช้
    for n, v in ((choices or {}).get("hdr") or {}).items():
        if n in desc["pr_fields"] and not vals.get(n):
            vals[n] = v
    # 23/09/2026: ค่าที่คนกรอกในเว็บ dp ชนะ — urgency/impact (แปลงผ่าน selection จริง) · target date หัวใบ (ถ้าโมดูลมีฟิลด์) · Note ลง description
    detail = detail or {}
    for n in ("urgency", "impact"):
        pf = desc["pr_fields"].get(n)
        if pf and not pf.get("readonly") and detail.get(n):
            k = _sel_key(pf, detail[n])
            if k is not None:
                vals[n] = k
    targets = detail.get("targets") or []
    if targets:
        for n in HDR_TARGET_FIELDS:
            pf = desc["pr_fields"].get(n)
            if pf and not pf.get("readonly") and pf.get("type") in ("date", "datetime"):
                vals[n] = targets[-1] if pf.get("type") == "date" else targets[-1] + " 00:00:00"   # หัวใบ = วันที่ต้องการของ "ช้าสุด" ในชุด (บรรทัดมีของตัวเอง)
    nf = (desc.get("note_field") or {}).get("field")
    if (detail.get("notes") or targets) and (nf or "description" in desc["pr_fields"]):
        head = list(detail.get("notes") or [])
        if targets:
            tline = f"Target date: {targets[0]}" if len(targets) == 1 else f"Target date: {targets[0]} – {targets[-1]} (ดูรายบรรทัด)"
            if not any(targets[0] in h for h in head):     # dp ใส่วันที่ไว้ใน Note แล้ว → ไม่ซ้ำ
                head.append(tline)
        if nf and nf != "description":
            # 18/11/2026: แท็บ Notes เป็นคนละฟิลด์กับ description → Notes = เฉพาะที่คนพิมพ์ (+ Target date) · description = เหตุผลระบบเหมือนเดิม
            vals[nf] = _note_val("\n".join(head)[:2000], (desc.get("note_field") or {}).get("type"))
        else:
            vals["description"] = _note_val(("\n".join(head) + "\n" + (note or "จาก Demand Planning Dashboard (DP-Forecast)"))[:1000],
                                            (desc["pr_fields"].get("description") or {}).get("type"))

    # 19/09/2026 (รอบ 2): ลองขอ default_get แล้วยัง create() พังเรื่อง assigned_to อยู่ดี — แปลว่า default_get
    # ของ Odoo เครื่องนี้คืนค่าว่างให้ฟิลด์นี้ (ไม่ได้ไม่มีฟิลด์ แค่ไม่มี default) ต้องเติมเอง แต่ **ห้ามเดามั่ว**:
    # เติมได้เฉพาะกรณีที่รู้แน่ชัดว่าปลอดภัย คือฟิลด์นี้ชี้ไปยัง res.users (แปลว่าเป็น "ใครดูแลใบนี้") ซึ่งค่าที่ถูกต้อง
    # ที่สุดคือคนที่กำลังกดปุ่มอยู่จริง (uid ของ session ที่ login ไว้) ไม่ใช่ค่าที่เดาขึ้นมาเอง
    if "assigned_to" in desc["pr_fields"] and not vals.get("assigned_to"):
        af = desc["pr_fields"]["assigned_to"]
        if af.get("relation") == "res.users" and uid:
            vals["assigned_to"] = uid
        else:
            raise PrCreateError(
                f"Odoo ต้องการฟิลด์ 'assigned_to' ({af.get('string') or 'Assigned To'}) แต่หาเองไม่ได้ปลอดภัย "
                f"(relation={af.get('relation') or 'ไม่รู้'}{', ไม่รู้ uid ผู้ใช้ปัจจุบัน' if not uid else ''}) — "
                "กรุณาแจ้งผู้ดูแลว่าฟิลด์นี้ชี้ไปโมเดลอะไร จะได้เติมให้ถูกต้อง"
            )

    # บรรทัด
    ln_names = sorted(set(desc["line_required"]) | {"product_id", "name", "date_required"} | set(QTY_FIELDS) | set(UOM_FIELDS))
    ln_names = [n for n in ln_names if n in desc["line_fields"]]
    ln_defaults = await rpc.call(LINE_MODEL, "default_get", [ln_names], {"context": ctx})
    lines = []
    for r in rows:
        p = products.get(str(r["id"]))
        if not p:
            continue
        lv: dict[str, Any] = {}
        for n in ln_names:
            v = _pick_default(ln_defaults, desc["line_fields"][n], n)
            if v not in (None, False, "", []):
                lv[n] = v
        lv["product_id"] = p["product_id"]
        qty = float(r.get("qty") or 0)
        qty_set = [n for n in QTY_FIELDS if n in desc["line_fields"] and not desc["line_fields"][n].get("readonly")]
        if not qty_set:
            raise PrCreateError(f"หาฟิลด์ 'จำนวน' บน {LINE_MODEL} ไม่เจอ (ลองแล้ว: {', '.join(QTY_FIELDS)}) — "
                                "กดปุ่ม 🔍 ตรวจโครงสร้าง เพื่อดูชื่อฟิลด์จริง แล้วแจ้งผู้ดูแล")
        for n in qty_set:
            lv[n] = qty
        if p.get("uom_id"):
            for n in UOM_FIELDS:
                if n in desc["line_fields"] and not desc["line_fields"][n].get("readonly"):
                    lv[n] = p["uom_id"]
        if "name" in desc["line_fields"]:
            lv["name"] = (r.get("name") or p["name"])[:200]
        if "date_required" in desc["line_fields"]:
            lv.setdefault("date_required", today)
        # 23/09/2026: Target date ที่คนกรอก → Request Date ของบรรทัด (แถวไหนไม่มี = วันนี้ เหมือนเดิม)
        td = _iso_date(r.get("target_date"))
        if td:
            for n in LINE_DATE_FIELDS:
                lfm = desc["line_fields"].get(n)
                if lfm and not lfm.get("readonly"):
                    lv[n] = td if lfm.get("type") != "datetime" else td + " 00:00:00"
        # 22/09/2026: Delivery Location — ปุ่มส่งขออนุมัติของ SLC นับเฉพาะบรรทัดที่มี location_id (ดูหมายเหตุที่ LOC_FIELD)
        loc = (choices or {}).get("location_id")
        if loc and LOC_FIELD in desc["line_fields"] and not desc["line_fields"][LOC_FIELD].get("readonly"):
            lv[LOC_FIELD] = [(6, 0, [loc])] if desc["line_fields"][LOC_FIELD].get("type") == "many2many" else loc
        lines.append((0, 0, lv))
    if not lines:
        raise PrCreateError("ไม่มีบรรทัดที่จับคู่สินค้าใน Odoo ได้เลย")
    vals[desc["line_field"]] = lines

    # ตรวจฟิลด์บังคับที่ยังว่าง — บอกชื่อให้ชัด ดีกว่าปล่อยให้ Odoo ตอบ error ที่อ่านไม่รู้เรื่อง
    missing = [n for n in desc["pr_required"] if n in desc["pr_fields"] and n != desc["line_field"] and not vals.get(n)]
    if missing:
        labels = ", ".join(f"{n} ({desc['pr_fields'][n].get('string') or ''})" for n in missing)
        raise PrCreateError("ฟิลด์บังคับของใบขอซื้อยังว่าง และ Odoo ไม่มีค่าเริ่มต้นให้: " + labels +
                            " — ต้องให้คนกรอกในหน้า Odoo ก่อน หรือแจ้งผู้ดูแลให้ตั้งค่าเริ่มต้นให้ผู้ใช้คนนี้")
    ln_missing = sorted({n for n in desc["line_required"] if n in desc["line_fields"]
                         for lv in (l[2] for l in lines) if not lv.get(n)})
    if ln_missing:
        labels = ", ".join(f"{n} ({desc['line_fields'][n].get('string') or ''})" for n in ln_missing)
        raise PrCreateError("ฟิลด์บังคับของ*บรรทัด*ใบขอซื้อยังว่าง: " + labels +
                            " — กดปุ่ม 🔍 ตรวจโครงสร้าง แล้วแจ้งผู้ดูแล")
    return vals


async def create_pr(rpc: OdooRPC, company_id: int, rows: list[dict], cfg: dict | None = None,
                    dry_run: bool = True, note: str = "", uid: int | None = None,
                    progress: Callable[[str], None] | None = None, submit: bool = False) -> dict:
    """
    สร้าง PR **หนึ่งใบ** ต่อการเรียกหนึ่งครั้ง (รวมทุกบรรทัดของบริษัทนั้น)
    คืน {ok, dry_run, pr_id, pr_name, state, lines, unmatched:[{id, code, why}], vals, submitted, submit_detail}
    dry_run=True → คำนวณครบทุกอย่างแต่ไม่เขียนอะไรลง Odoo
    submit=True  → หลังสร้างเสร็จกด `action_send_request` ต่อให้เลย (ร่าง → รออนุมัติ) **ไม่ใช่การอนุมัติ**
    """
    if progress:
        progress("อ่านโครงสร้างใบขอซื้อจาก Odoo…")
    desc = await describe(rpc)
    desc["note_field"] = await find_note_field(rpc, desc["pr_fields"], ((cfg or {}).get("pr_create") or {}).get("note_field"))
    if progress:
        progress(f"จับคู่สินค้า {len(rows)} รายการ…")
    products = await resolve_products(rpc, rows, company_id)
    unmatched = [{"id": r["id"], "code": r.get("code"), "inv_id": r.get("inv_id"),
                  "why": f"หาสินค้าในบริษัทนี้ไม่เจอ — ลองแล้วทั้ง ref_old_id={r.get('code') or '(ไม่มี)'} "
                         f"และ default_code={r.get('inv_id') or '(ไม่มี)'}"}
                 for r in rows if str(r["id"]) not in products]
    matched = [r for r in rows if str(r["id"]) in products]
    if not matched:
        detail = " · ".join(f"{u['code'] or '-'}/{u['inv_id'] or '-'}" for u in unmatched[:10])
        return {"ok": False, "dry_run": dry_run,
                "error": f"จับคู่สินค้าไม่ได้เลยสักรายการ ({len(unmatched)} รายการ) — รหัส(ref_old_id)/inv_id(default_code) ที่ลองแล้ว: {detail}",
                "unmatched": unmatched, "lines": 0}

    whs = _most_common([str(r.get("whs") or "") for r in matched])
    detail = queue_detail(matched)                       # 23/09/2026: Urgency/Impact/Target date/Location/Note ที่คนกรอกในเว็บ dp
    choices = await recent_choices(rpc, company_id, desc, cfg, whs=whs, want_loc=detail.get("location"))
    vals = await build_vals(rpc, company_id, matched, products, desc, note, uid=uid, choices=choices, detail=detail)
    loc_note = (f"Delivery Location = {choices.get('location_name')} (จาก{choices.get('location_src')})" if choices.get("location_id")
                else ("⚠ ไม่มี Delivery Location ให้บรรทัด — ปุ่มส่งขออนุมัติของ Odoo จะปฏิเสธ (หาไม่เจอ: " + str(choices.get("location_err") or "ไม่มีใบเก่าของบริษัทนี้ให้ดูเป็นแบบ") + ")"
                      if LOC_FIELD in desc["line_fields"] else ""))
    if choices.get("location_miss") and choices.get("location_id"):
        loc_note += f" · ⚠ ไม่พบคลังชื่อ “{choices['location_miss']}” ที่คนกรอกใน dp — ใช้คลังนี้แทน"
    elif choices.get("location_miss"):
        loc_note += f" · ⚠ ไม่พบคลังชื่อ “{choices['location_miss']}” ที่คนกรอกใน dp"
    detail_note = ""
    if detail.get("any"):
        bits = []
        for n in ("urgency", "impact"):
            if detail.get(n):
                bits.append(f"{n.capitalize()} {vals.get(n) if n in vals else '(ฟิลด์นี้ไม่มี/ไม่มีค่านี้ใน Odoo — ใช้ค่าเดิม)'}")
        if detail.get("targets"):
            t = detail["targets"]
            bits.append("Target date " + (t[0] if len(t) == 1 else f"{t[0]} – {t[-1]}") + " (Request Date ของบรรทัด)")
        if detail.get("notes"):
            nfi = desc.get("note_field") or {}
            bits.append("Note: " + " | ".join(detail["notes"])[:160] + (f" → ช่อง {nfi['field']} ({nfi.get('src')})" if nfi.get("field") else f" → ⚠ ไม่มีช่อง Note ({nfi.get('src')})"))
        detail_note = " · ".join(bits)
    if dry_run:
        return {"ok": True, "dry_run": True, "pr_id": None, "pr_name": None, "state": None,
                "lines": len(matched), "unmatched": unmatched, "vals": _slim(vals, desc["line_field"]),
                "location": loc_note, "detail": detail_note, "submitted": False,
                "submit_detail": ("จะกด ส่งขออนุมัติ (" + SUBMIT_METHOD + ") ต่อให้ด้วย" if submit else "")}

    if progress:
        progress("สร้างใบขอซื้อ (ร่าง)…")
    ctx = {"allowed_company_ids": [company_id], "company_id": company_id}
    try:
        pr_id = await rpc.call(PR_MODEL, "create", [vals], {"context": ctx})
    except OdooError as e:
        raise PrCreateError(f"Odoo ปฏิเสธการสร้างใบขอซื้อ — {e}") from e
    # อ่านกลับเพื่อ "ยืนยันจากสถานะจริง" (บทเรียนเดิม: ค่าที่ method ตอบกลับเชื่อไม่ได้)
    rec = (await rpc.read(PR_MODEL, [pr_id], ["name", "state", "company_id"]) or [{}])[0]
    state = rec.get("state")
    if state and state != "draft":
        # ไม่ควรเกิด — แต่ถ้าเกิด ต้องรู้ทันที เพราะแปลว่ามี automation ฝั่ง Odoo ดันใบไปข้างหน้าเอง
        note_state = f" ⚠️ สถานะที่ได้คือ '{state}' ไม่ใช่ draft — ตรวจใบนี้ในหน้า Odoo ด้วย"
    else:
        note_state = ""
    out = {"ok": True, "dry_run": False, "pr_id": pr_id, "pr_name": rec.get("name") or f"#{pr_id}",
           "state": state, "lines": len(matched), "unmatched": unmatched, "note": note_state,
           "location": loc_note, "detail": detail_note, "submitted": False, "submit_detail": ""}
    # ── ยืนยันว่าบรรทัดเข้าใบจริง (22/09/2026 — บทเรียน PR2609-0248: สร้างแล้ว "1 บรรทัด" แต่ใน Odoo ว่างเปล่า) ──
    fix = await _verify_lines(rpc, pr_id, vals, desc, company_id)
    out.update(lines_odoo=fix["count"], line_diag=fix["diag"])
    if fix["count"] == 0:
        out["ok"] = False
        out["error"] = (f"เปิดใบร่าง {out['pr_name']} แล้ว แต่ใส่บรรทัดสินค้าเข้าใบไม่ได้ (Odoo นับได้ 0 บรรทัด) — ไม่ส่งขออนุมัติ · "
                        f"ให้ลบใบร่างนี้ใน Odoo แล้วส่งภาพ/ข้อความนี้ให้ Claude ดู · รายละเอียด: {fix['diag']}")
        out["submit_detail"] = out["error"]
        return out
    if fix.get("fixed"):
        out["note"] += f" · ใส่บรรทัดตรงที่ตารางบรรทัดให้ ({fix['count']} บรรทัด) เพราะเขียนผ่านฟิลด์ {desc['line_field']} แล้ว Odoo ไม่รับ"
    if not submit:
        return out

    # ── ส่งขออนุมัติต่อทันที (ใบร่างจะไม่โผล่ในหน้า "รอ approve" เพราะหน้านั้นดูเฉพาะ
    #    state department_approve / head_of_approve — เจ้าของขอให้กดครั้งเดียวจบ 19/09/2026) ──
    if progress:
        progress("ส่งขออนุมัติ…")
    try:
        ret = await rpc.button(PR_MODEL, SUBMIT_METHOD, pr_id, company_id=company_id)
    except OdooError as e:
        out["submit_detail"] = f"เปิดใบแล้ว (ร่าง) แต่ส่งขออนุมัติไม่สำเร็จ — {e} · กดปุ่มในหน้า Odoo เองได้"
        if "product line" in str(e).lower():
            out["submit_detail"] += (f" · [บรรทัดที่บอทนับจาก Odoo: {out.get('lines_odoo')} — {out.get('line_diag')}] · "
                                     f"ปุ่มนี้นับเฉพาะบรรทัดที่มี Delivery Location → {loc_note or 'ฟิลด์ location_id ไม่มีบนบรรทัด'} · "
                                     "แก้ใน Odoo: เปิดใบ → ใส่ Delivery Location ทุกบรรทัด → กด Prepared By")
        return out
    after = (await rpc.read(PR_MODEL, [pr_id], ["state"]) or [{}])[0].get("state")
    if after and after != state:
        out["submitted"] = True
        out["state"] = after
        out["submit_detail"] = f"ส่งขออนุมัติแล้ว: {state} → {after}"
    elif isinstance(ret, dict) and ret.get("type") == "ir.actions.act_window":
        out["submit_detail"] = (f"ปุ่มส่งขออนุมัติเปิดหน้าต่างให้กรอกเพิ่ม ({ret.get('res_model', '')}) "
                                f"— ต้องกดในหน้า Odoo เอง · ใบยังเป็นร่าง")
    else:
        out["submit_detail"] = f"กดส่งขออนุมัติแล้วแต่ state ยังเป็น '{after}' เท่าเดิม — เปิดใบใน Odoo เช็กด้วยตา"
    return out


async def _verify_lines(rpc: OdooRPC, pr_id: int, vals: dict, desc: dict, company_id: int) -> dict:
    """อ่านใบกลับมานับบรรทัดจริงในทุกฟิลด์ one2many ที่ชี้ไป product.request.line
    0 บรรทัด → ลองสร้างบรรทัดตรงที่ตารางบรรทัด (product.request.line.create พร้อม relation_field = pr_id) แล้วนับใหม่
    คืน {count, diag, fixed} · FakeRPC ที่ read ไม่คืนฟิลด์บรรทัดเลย = ตรวจไม่ได้ ถือว่าผ่าน (count = จำนวนที่ส่ง)"""
    cands = desc.get("line_candidates") or ([{"name": desc["line_field"], "relation_field": None}] if desc.get("line_field") else [])
    names = [c["name"] for c in cands]
    sent = len(vals.get(desc.get("line_field") or "", []))
    if not names:
        return {"count": sent, "diag": "ไม่พบฟิลด์บรรทัดบนหัวใบ", "fixed": False}
    rec = (await rpc.read(PR_MODEL, [pr_id], names) or [{}])[0]
    if not any(n in rec for n in names):
        return {"count": sent, "diag": "อ่านฟิลด์บรรทัดกลับไม่ได้ (ข้ามการตรวจ)", "fixed": False}
    counts = {n: len(rec.get(n) or []) for n in names}
    diag = " · ".join(f"{n}={counts[n]}" + (" (บนฟอร์ม)" if c.get("on_form") else "") + (" (readonly)" if c.get("readonly") else "") for n, c in zip(names, cands))
    if max(counts.values()) > 0:
        # ใส่รายละเอียดบรรทัดที่ Odoo เห็นจริงลง diag (สินค้า/จำนวน) — ถ้าปุ่มยังบอกว่าไม่มีบรรทัด จะได้รู้ว่าใบมีบรรทัดแบบไหนอยู่
        try:
            ids = next(rec.get(n) for n in names if rec.get(n))
            want = [f for f in ("product_id", *QTY_FIELDS, LOC_FIELD) if f in (desc.get("line_fields") or {})]
            lrec = await rpc.read(LINE_MODEL, list(ids)[:5], want)
            diag += " · บรรทัดจริง: " + "; ".join(", ".join(f"{k}={(v[1] if isinstance(v, (list, tuple)) else v)}" for k, v in r.items() if k != "id") for r in lrec)
        except Exception:  # noqa: BLE001
            pass
        return {"count": max(counts.values()), "diag": diag, "fixed": False}
    # เขียนผ่าน one2many แล้ว Odoo ทิ้งเงียบๆ → สร้างบรรทัดตรง
    rel = next((c["relation_field"] for c in cands if c.get("relation_field")), None) or "product_request_id"   # ชื่อจากข้อเท็จจริง CLAUDE.md (ตรวจ 26/08/2026)
    made = 0
    ctx = {"allowed_company_ids": [company_id], "company_id": company_id}
    for cmd in vals.get(desc["line_field"], []):
        lv = dict(cmd[2]) if isinstance(cmd, (list, tuple)) and len(cmd) == 3 else None
        if not lv:
            continue
        try:
            await rpc.call(LINE_MODEL, "create", [{**lv, rel: pr_id}], {"context": ctx})
            made += 1
        except OdooError as e:
            return {"count": 0, "diag": f"{diag} · สร้างบรรทัดตรงด้วย {rel}={pr_id} ไม่ผ่าน: {e}", "fixed": False}
    rec2 = (await rpc.read(PR_MODEL, [pr_id], names) or [{}])[0]
    counts2 = {n: len(rec2.get(n) or []) for n in names}
    return {"count": max(counts2.values()), "fixed": made > 0 and max(counts2.values()) > 0,
            "diag": f"{diag} → สร้างบรรทัดตรง {made} แถวผ่าน {rel}: " + " · ".join(f"{n}={counts2[n]}" for n in names)}


def _slim(vals: dict, line_field: str) -> dict:
    """ย่อ vals ให้พอโชว์ในหน้าจอ (ตัดบรรทัดเหลือ 5 อันแรก)"""
    out = {k: v for k, v in vals.items() if k != line_field}
    out[line_field] = [l[2] for l in vals.get(line_field, [])][:5]
    out["_lines_total"] = len(vals.get(line_field, []))
    return out


async def run_queue(rpc: OdooRPC, cfg: dict, ids: list[int] | None = None, dry_run: bool = True,
                    uid: int | None = None, progress: Callable[[str], None] | None = None,
                    submit: bool = True) -> dict:
    """
    ทำทั้งรอบ: ดึงคิว → แยกตามบริษัท → สร้าง PR ร่างบริษัทละใบ → รายงานผลกลับ dp
    ids = เลือกเฉพาะบางแถว (None = ทุกแถวที่ queued)
    submit=True (ค่าเริ่มต้น) → เปิดใบแล้วกดส่งขออนุมัติต่อเลย ใบจะได้ไปโผล่ในหน้า "รอ approve" ไม่ค้างเป็นร่าง
    คืน {batches:[...], queued, created, failed, dry_run}
    """
    rows = fetch_queue(cfg)
    if ids:
        keep = set(int(i) for i in ids)
        rows = [r for r in rows if int(r["id"]) in keep]
    if not rows:
        return {"batches": [], "queued": 0, "created": 0, "failed": 0, "dry_run": dry_run}

    by_co: dict[str, list[dict]] = {}
    for r in rows:
        by_co.setdefault(str(r.get("company") or "SLC"), []).append(r)

    batches, results = [], []
    created = failed = 0
    for co, items in by_co.items():
        cid = CO_ID.get(co)
        if not cid:
            batches.append({"company": co, "ok": False, "error": f"ไม่รู้จักบริษัท '{co}' ในฝั่ง Odoo", "lines": len(items)})
            failed += len(items)
            if not dry_run:
                results += [{"id": r["id"], "status": "failed", "msg": f"ไม่รู้จักบริษัท {co}"} for r in items]
            continue
        note = f"สร้างโดย Auto Approve Odoo จากคิว {items[0].get('batch')} ของเว็บ Demand Planning (ค่าพยากรณ์ DP-Forecast)"
        try:
            res = await create_pr(rpc, cid, items, cfg, dry_run=dry_run, note=note, uid=uid,
                                  progress=progress, submit=submit)
        except (PrCreateError, OdooError) as e:
            batches.append({"company": co, "ok": False, "error": str(e), "lines": len(items)})
            failed += len(items)
            if not dry_run:
                results += [{"id": r["id"], "status": "failed", "msg": str(e)[:300]} for r in items]
            continue
        res["company"] = co
        batches.append(res)
        un = {u["id"] for u in res.get("unmatched", [])}
        if not dry_run and res.get("ok"):
            for r in items:
                if r["id"] in un:
                    results.append({"id": r["id"], "status": "failed", "msg": "หาสินค้าใน Odoo ไม่เจอ"})
                    failed += 1
                else:
                    results.append({"id": r["id"], "status": "done", "odoo_pr": res.get("pr_name"),
                                    "msg": f"เปิดเป็นร่างแล้ว{res.get('note') or ''}"})
                    created += 1
        elif dry_run:
            created += res.get("lines", 0)
            failed += len(un)
        elif not res.get("ok"):
            # 22/09/2026: สร้างใบได้แต่บรรทัดไม่เข้า → รายงาน failed กลับ dp พร้อมเลขใบ (คนจะได้ไปลบใบร่างเปล่าใน Odoo)
            results += [{"id": r["id"], "status": "failed", "odoo_pr": res.get("pr_name"), "msg": str(res.get("error") or "")[:300]} for r in items]
            failed += len(items)
    reported = 0
    if results:
        try:
            reported = int((report_results(cfg, results) or {}).get("updated") or 0)
        except DpSyncError as e:
            batches.append({"company": "-", "ok": False, "error": f"เปิด PR แล้วแต่รายงานกลับเว็บ dp ไม่สำเร็จ: {e}"})
    return {"batches": batches, "queued": len(rows), "created": created, "failed": failed,
            "reported": reported, "dry_run": dry_run}
