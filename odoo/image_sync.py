# -*- coding: utf-8 -*-
"""
odoo/image_sync.py — รูปสินค้าจาก Odoo → เว็บ dp (กล่องรูปในหน้ารายละเอียด SKU)  (23/09/2026)

เจ้าของ: *"ฉันเห็นใน odoo มันมีรูปด้วย เอารูปมาใส่ได้ไหม"* (ภาพที่ส่งมา = ใบรับของ REC/EKW-WHS-2509-0103 มีรูปแนบ 4 รูป)

READ-ONLY ล้วน — search_read/read + ดึงรูปผ่าน /web/image ของ Odoo (ย่อขนาดฝั่ง Odoo) ไม่เขียนอะไรใน Odoo

หลักการ (กันทับของคน + กันโควตา D1):
  1. ถาม dp ก่อนว่า SKU ไหน **ยังไม่มีรูป**  GET /api/import/sku-images/missing?company=SLC  → ทำเฉพาะพวกนี้
  2. ต่อ SKU: หา product.product ด้วย ref_old_id (= dp.code) แล้ว default_code (= dp.inv_id) — ลำดับเดียวกับ pr_create
     2a. สินค้ามีรูปเอง (image_1920 != False) → /web/image?model=product.product&id=..&field=image_1024&width=360&height=360   src = "product"
     2b. ไม่มี → รูปที่แนบใน **ใบรับของที่รับครบแล้ว** (stock.picking incoming/done ที่มี stock.move ของสินค้านี้ · ล่าสุดก่อน)
         ir.attachment mimetype image/* ของใบนั้น → เอารูป**แรก** (id น้อยสุด) ของใบล่าสุด   src = "receipt <ชื่อใบ>"
         ⚠ รูปแนบใบรับของอาจเป็นรูปเอกสาร/ใบส่งของ ไม่ใช่ตัวสินค้าเสมอ (ภาพ 23/09 มี 2 รูปสินค้า 2 รูปเอกสาร) — dp จึงติดป้าย "รูปจาก Odoo (แนบในใบรับของ)"
         ให้ทีมเปลี่ยนรูปทับได้ (dp ไม่ให้บอทเขียนทับรูปที่มีอยู่แล้ว)
  3. ส่ง POST /api/import/sku-images ทีละ 20 รูป (data URL ≤ 400KB ต่อรูป — dp ปฏิเสธถ้าเกิน)
  4. จำรหัสที่ "หาไม่เจอ/ไม่มีรูปเลย" ใน logs\image_sync_skip.json ไว้ RETRY_DAYS วัน (จะได้ไม่ค้นซ้ำทุกเช้า)
  5. จำกัด max_per_run รูปต่อรอบ (config.yaml → image_sync.max_per_run · ค่าเริ่มต้น 150) — รอบแรกของหลักพัน SKU จะทยอยครบใน ~1–2 สัปดาห์

config.yaml → image_sync: {enabled: true, companies: [], max_per_run: 150, receipts: true}
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable

from .dp_sync import DpSyncError, _client

DP_COMPANY = {1: "SLC", 2: "Claire", 3: "AAS", 4: "InterLab", 9: "Lumie", 15: "LumieLab"}   # 15 = Lumie Lab (เพิ่ม 20/10/2026 · เดิมชื่อชนกับ Lumie House)
CO_ID = {v: k for k, v in DP_COMPANY.items()}
CHUNK = 20                 # รูปต่อ 1 POST (≤ 400KB × 20 = 8MB)
MAX_DATAURL = 400_000      # ตรงกับที่ dp ตรวจ (src/index.js /api/import/sku-images)
RETRY_DAYS = 30
IMG_W = IMG_H = 360        # เท่ากับ shrinkImage(f, 360) ที่หน้าเว็บใช้ตอนคนอัปโหลดเอง
SKIP_FILE = Path(__file__).resolve().parent.parent / "logs" / "image_sync_skip.json"

# ดึงรูปผ่าน browser session เดียวกับ JSON-RPC (cookie login เดิม) — Odoo ย่อขนาดให้ตาม width/height
# ตอบ 200 แต่เป็น placeholder (สินค้าไม่มีรูป) จะไม่เกิด เพราะเรากรอง image_1920 != False ก่อน
_JS_FETCH_IMG = """
async (url) => {
  const r = await fetch(url, {credentials: 'same-origin'});
  if (!r.ok) return {__error: 'HTTP ' + r.status};
  const ct = r.headers.get('content-type') || '';
  if (!ct.startsWith('image/')) return {__error: 'not image: ' + ct};
  const b = await r.blob();
  const data = await new Promise(res => { const fr = new FileReader(); fr.onload = () => res(fr.result); fr.readAsDataURL(b); });
  return {data, ct, size: b.size};
}
"""


def _load_skip() -> dict:
    try:
        return json.loads(SKIP_FILE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _save_skip(d: dict) -> None:
    try:
        SKIP_FILE.parent.mkdir(parents=True, exist_ok=True)
        SKIP_FILE.write_text(json.dumps(d, ensure_ascii=False, indent=0), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


def _skipped(skip: dict, co: str, code: str) -> bool:
    ts = (skip.get(co) or {}).get(code)
    return bool(ts) and (time.time() - float(ts)) < RETRY_DAYS * 86400


async def fetch_image(rpc, url: str) -> str | None:
    """ดึงรูปเป็น data URL ผ่านหน้า browser ของบอท · None ถ้าไม่ใช่รูป/ใหญ่เกิน/ล้ม (ไม่โยน)"""
    fetcher = getattr(rpc, "fetch_image", None)          # FakeRPC ในเทสต์ / ทางลัด
    try:
        out = await fetcher(url) if fetcher else await rpc.page.evaluate(_JS_FETCH_IMG, url)
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(out, dict) or "__error" in out or not out.get("data"):
        return None
    data = str(out["data"])
    if not data.startswith("data:image/") or len(data) > MAX_DATAURL:
        return None
    return data


async def resolve_products(rpc, company_id: int, rows: list[dict]) -> dict[str, dict]:
    """dp.code → {product_id, has_img} · จับ ref_old_id ก่อน แล้ว default_code (เหมือน pr_create.resolve_products)"""
    ctx_dom = ["|", ["company_id", "=", company_id], ["company_id", "=", False]]
    codes = sorted({str(r.get("code") or "").strip() for r in rows if r.get("code")})
    invs = sorted({str(r.get("inv_id") or "").strip() for r in rows if r.get("inv_id")})
    found: dict[str, dict] = {}
    by_ref: dict[str, dict] = {}
    by_def: dict[str, dict] = {}
    for fld, keys, bucket in (("ref_old_id", codes, by_ref), ("default_code", invs, by_def)):
        for i in range(0, len(keys), 300):
            part = keys[i:i + 300]
            prods = await rpc.search_read("product.product", [[fld, "in", part]] + ctx_dom,
                                          ["ref_old_id", "default_code"], limit=2000)   # **ห้ามอ่าน image_* ตรงๆ** — base64 เต็มทุกตัว payload บวมเป็น MB
            for p in prods:
                bucket.setdefault(str(p.get(fld) or "").strip(), p)
    for r in rows:
        code = str(r.get("code") or "").strip()
        p = by_ref.get(code) or by_def.get(str(r.get("inv_id") or "").strip())
        if p:
            found[code] = {"product_id": p["id"], "has_img": False}
    # สินค้าตัวไหน "มีรูปเอง" — ถามเป็น domain (Odoo ค้น ir.attachment ให้ ไม่ต้องโหลดรูป) · ล้ม = ถือว่าไม่มีรูปเอง → ไปทางใบรับของ
    ids = sorted({v["product_id"] for v in found.values()})
    with_img: set[int] = set()
    for i in range(0, len(ids), 300):
        try:
            hit = await rpc.search_read("product.product", [["id", "in", ids[i:i + 300]], ["image_1920", "!=", False]], ["id"], limit=2000)
            with_img.update(h["id"] for h in hit)
        except Exception:  # noqa: BLE001
            pass
    for v in found.values():
        v["has_img"] = v["product_id"] in with_img
    return found


async def receipt_attachment(rpc, company_id: int, product_id: int) -> tuple[int | None, str]:
    """รูปแนบในใบรับของที่รับครบแล้ว (ล่าสุดก่อน) ของสินค้านี้ → (attachment_id, ชื่อใบ) · ไม่มี = (None, '')"""
    try:
        moves = await rpc.search_read("stock.move",
                                      [["product_id", "=", product_id], ["state", "=", "done"],
                                       ["picking_id.picking_type_id.code", "=", "incoming"], ["company_id", "=", company_id]],
                                      ["picking_id"], limit=8, order="date desc")
    except Exception:  # noqa: BLE001
        return None, ""
    pick_ids: list[int] = []
    names: dict[int, str] = {}
    for m in moves:
        v = m.get("picking_id")
        if isinstance(v, (list, tuple)) and v and v[0] not in names:
            pick_ids.append(v[0]); names[v[0]] = v[1] if len(v) > 1 else str(v[0])
    for pid in pick_ids:                                   # ใบล่าสุดก่อน · ใบไหนมีรูปก็เอาใบนั้น
        try:
            atts = await rpc.search_read("ir.attachment",
                                         [["res_model", "=", "stock.picking"], ["res_id", "=", pid], ["mimetype", "ilike", "image/"]],
                                         ["id", "mimetype"], limit=1, order="id asc")
        except Exception:  # noqa: BLE001
            continue
        if atts:
            return atts[0]["id"], names.get(pid, "")
    return None, ""


async def fetch_images(rpc, company_id: int, rows: list[dict], receipts: bool = True, limit: int = 150,
                       progress: Callable[[str], None] | None = None, skip: dict | None = None, co: str = "") -> dict:
    """คืน {rows: [{code, inv_id, image, src}], no_image: [codes], unmatched: [codes]}"""
    say = progress or (lambda _m: None)
    skip = skip if skip is not None else {}
    todo = [r for r in rows if not _skipped(skip, co, str(r.get("code") or ""))][:max(0, int(limit))]
    say(f"ต้องหารูป {len(rows):,} SKU · รอบนี้ทำ {len(todo):,} (ข้ามที่เคยหาไม่เจอใน {RETRY_DAYS} วัน {len(rows) - len(todo):,})")
    prods = await resolve_products(rpc, company_id, todo)
    out: dict[str, Any] = {"rows": [], "no_image": [], "unmatched": []}
    for i, r in enumerate(todo, 1):
        code = str(r.get("code") or "").strip()
        p = prods.get(code)
        if not p:
            out["unmatched"].append(code); continue
        data = src = None
        if p["has_img"]:
            data = await fetch_image(rpc, f"/web/image?model=product.product&id={p['product_id']}&field=image_1024&width={IMG_W}&height={IMG_H}")
            src = "product"
        if not data and receipts:
            att_id, pick = await receipt_attachment(rpc, company_id, p["product_id"])
            if att_id:
                data = await fetch_image(rpc, f"/web/image?model=ir.attachment&id={att_id}&width={IMG_W}&height={IMG_H}")
                src = f"receipt {pick}".strip()
        if data:
            out["rows"].append({"code": code, "inv_id": r.get("inv_id"), "image": data, "src": src})
        else:
            out["no_image"].append(code)
        if i % 25 == 0:
            say(f"ดึงแล้ว {i:,}/{len(todo):,} · ได้รูป {len(out['rows']):,}")
    return out


def push_images(company: str, rows: list[dict], cfg: dict, note: str = "Auto_Approve_Odoo") -> dict:
    """POST ทีละ CHUNK รูป · คืน {rows, written, skipped, unknown}"""
    cl = _client(cfg)
    tot = {"rows": 0, "written": 0, "skipped": 0, "unknown": 0}
    for i in range(0, len(rows), CHUNK):
        part = rows[i:i + CHUNK]
        res = cl.post("/api/import/sku-images", {"company": company, "rows": part, "final": i + CHUNK >= len(rows), "note": note}, timeout=180)
        for k in tot:
            tot[k] += int(res.get(k) or 0)
    return tot


async def sync_images(rpc, cfg: dict, note: str = "Auto_Approve_Odoo", progress: Callable[[str], None] | None = None,
                      icfg: dict | None = None) -> dict:
    """ทั้งรอบ: ถาม dp ว่าขาดรูปไหน → ดึงจาก Odoo → ส่งกลับ · ต่อบริษัทที่ map ไว้ · คืนสรุปต่อบริษัท"""
    say = progress or (lambda _m: None)
    icfg = icfg if icfg is not None else (cfg.get("image_sync") or {})
    limit = int(icfg.get("max_per_run", 150) or 150)
    receipts = bool(icfg.get("receipts", True))
    want = [int(x) for x in (icfg.get("companies") or [])]
    cl = _client(cfg)
    skip = _load_skip()
    out: dict[str, Any] = {"companies": {}, "written": 0}
    for cid, co in DP_COMPANY.items():
        if want and cid not in want:
            continue
        try:
            miss = cl.get(f"/api/import/sku-images/missing?company={co}")
        except DpSyncError as e:
            out["companies"][co] = {"error": str(e)}; say(f"[{co}] ถาม dp ไม่ได้: {e}"); continue
        rows = miss.get("rows") or []
        if not rows:
            out["companies"][co] = {"missing": 0, "fetched": 0, "written": 0}; continue
        got = await fetch_images(rpc, cid, rows, receipts=receipts, limit=limit, progress=lambda m, c=co: say(f"[{c}] {m}"), skip=skip, co=co)
        res = push_images(co, got["rows"], cfg, note) if got["rows"] else {"written": 0, "skipped": 0, "unknown": 0}
        now = time.time()
        skip.setdefault(co, {})
        for c in got["no_image"] + got["unmatched"]:
            skip[co][c] = now
        for r in got["rows"]:
            skip[co].pop(r["code"], None)
        out["companies"][co] = {"missing": len(rows), "fetched": len(got["rows"]), "no_image": len(got["no_image"]),
                                "unmatched": len(got["unmatched"]), **res}
        out["written"] += int(res.get("written") or 0)
        say(f"[{co}] ขาดรูป {len(rows):,} · ได้จาก Odoo {len(got['rows']):,} · เขียนลง dp {res.get('written', 0):,} แถว · ไม่มีรูปใน Odoo {len(got['no_image']):,} · จับคู่ไม่ได้ {len(got['unmatched']):,}")
    _save_skip(skip)
    return out
