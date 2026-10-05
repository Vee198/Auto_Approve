"""
odoo/asset_sync.py — เครื่องมือแพทย์ (Accounting › Assets) ที่ "Running" อยู่สาขาไหน → ส่งขึ้น dp (6 ต.ค. 2569)

เจ้าของ: "แต่ละเครื่องมีอยู่สาขาไหนบ้าง เข้าไปดูที่ Accounting > Assets > Asset name และเอา Status ที่เป็น Running เท่านั้น
          เช่นเครื่อง MPT ทีม Operation บอกจะให้ Stock ทุกสาขา 27 สาขา แต่เครื่องจริงมีแค่ 20 เครื่อง
          ก็ไม่มีประโยชน์ที่จะซื้อ 27 หัว"

Odoo 16 ของ SLC ใช้โมดูล OCA account_asset_management (หน้าจอมีคอลัมน์ Asset Profile / Status Running·Close·Removed)
  → model `account.asset` · state: draft | open (= "Running") | close | removed
  · สาขา = Analytic ของ asset เช่น "[1BK] One Bangkok" → รหัสในวงเล็บ "1BK" = prefix ของ location ใน Odoo (1BK-CNI)
    dp จับคู่กับสต็อก/การเบิกรายสาขาด้วยรหัสนี้
  · ฟิลด์ analytic ต่างกันตามรุ่นโมดูล (analytic_distribution ใน 16 · account_analytic_id ในรุ่นเก่า) → ถาม fields_get ก่อนเสมอ

dp เป็นคนจับคู่ "เครื่อง ↔ หัว" เอง (ตารางตั้งค่าในหน้า 🔧 หัว · เครื่อง) — บอทส่งรายชื่อ asset ที่ Running ทั้งหมดไปเฉยๆ
ทั้งหมด read-only ต่อ Odoo (fields_get / search_read / read เท่านั้น)
"""
from __future__ import annotations

import re
from typing import Callable

from .dp_sync import _client
from .master_sync import allowed_company_ids, dp_company_name

ASSET_MODEL = "account.asset"
ANALYTIC_FIELDS = ("analytic_distribution", "account_analytic_id", "analytic_account_id")
_BR_RX = re.compile(r"^\s*\[([^\]]+)\]")


def branch_of(analytic_name: str) -> str:
    """'[1BK] One Bangkok' → '1BK' · ไม่มีวงเล็บ → '' (dp จะนับเป็น "ไม่รู้สาขา")"""
    m = _BR_RX.match(analytic_name or "")
    return m.group(1).strip().upper() if m else ""


def _m2o_name(v) -> str:
    return v[1] if isinstance(v, (list, tuple)) and len(v) > 1 else ""


async def _fetch_company_assets(rpc, company_id: int, say) -> list[dict]:
    fields = await rpc.call(ASSET_MODEL, "fields_get", [], {"attributes": ["type", "relation"]})
    an_field = next((f for f in ANALYTIC_FIELDS if f in fields), None)
    want = [f for f in ("name", "code", "state", "profile_id", "date_start", "purchase_value") if f in fields]
    if an_field:
        want.append(an_field)
    dom = [["state", "=", "open"]]
    if "company_id" in fields:
        dom.append(["company_id", "=", company_id])
    recs = await rpc.search_read(ASSET_MODEL, dom, want, limit=10000, order="id asc")

    # analytic_distribution = {"<analytic id>": เปอร์เซ็นต์} → อ่านชื่อ analytic ทีเดียว · เลือกตัวที่ % มากสุด
    an_names: dict[int, str] = {}
    if an_field == "analytic_distribution":
        ids = sorted({int(k) for r in recs for k in (r.get(an_field) or {}).keys() if str(k).isdigit()})
        if ids:
            for a in await rpc.read("account.analytic.account", ids, ["display_name", "name", "code"]):
                an_names[a["id"]] = a.get("display_name") or (f"[{a['code']}] {a.get('name') or ''}" if a.get("code") else a.get("name") or "")

    out = []
    for r in recs:
        if an_field == "analytic_distribution":
            dist = r.get(an_field) or {}
            best = max(dist.items(), key=lambda kv: kv[1] or 0)[0] if dist else None
            analytic = an_names.get(int(best), "") if best is not None and str(best).isdigit() else ""
        else:
            analytic = _m2o_name(r.get(an_field)) if an_field else ""
        out.append({
            "code": (r.get("code") or "").strip() or f"ID{r['id']}",
            "name": (r.get("name") or "").strip(),
            "state": r.get("state") or "",
            "profile": _m2o_name(r.get("profile_id")),
            "analytic": analytic,
            "branch": branch_of(analytic),
            "start": r.get("date_start") or None,
        })
    nb = sum(1 for x in out if not x["branch"])
    say(f"asset Running {len(out):,} รายการ" + (f" · ไม่รู้สาขา (analytic ไม่มี [รหัส]) {nb:,}" if nb else "")
        + ("" if an_field else " · ⚠ ไม่พบฟิลด์ analytic ใน account.asset"))
    return out


async def fetch_assets(rpc, company_ids: list[int] | None = None,
                       progress: Callable[[str], None] | None = None) -> dict:
    """คืน {"companies": {dp_name: [rows]}, "failed": {...}} · บริษัทที่ไม่มีสิทธิ์ข้ามไป · บริษัทเดียวล้มไม่ลามบริษัทอื่น"""
    say = progress or (lambda _m: None)
    comps = await rpc.search_read("res.company", [], ["name"], limit=100, order="id asc")
    if company_ids:
        comps = [c for c in comps if c["id"] in company_ids]
    allowed = await allowed_company_ids(rpc)
    if allowed:
        comps = [c for c in comps if c["id"] in allowed]
    out: dict = {"companies": {}, "failed": {}}
    prev = list(getattr(rpc, "company_ids", None) or [])
    try:
        for c in comps:
            name = dp_company_name(c["id"], c.get("name"))
            rpc.company_ids = [c["id"]]          # แบบเดียวกับ master_sync — คืนค่าเดิมเสมอ (rpc ใช้ร่วมกับหน้ารอ Approve)
            try:
                out["companies"][name] = await _fetch_company_assets(rpc, c["id"], lambda m, n=name: say(f"[{n}] {m}"))
            except Exception as e:  # noqa: BLE001
                msg = str(e).splitlines()[0][:200]
                out["failed"][name] = msg
                say(f"[{name}] ข้าม — อ่าน asset ไม่ได้: {msg}")
    finally:
        rpc.company_ids = prev
    return out


def push_assets(data: dict, cfg: dict, note: str = "Auto_Approve_Odoo",
                progress: Callable[[str], None] | None = None) -> dict:
    """ส่งทีละบริษัท — dp แทนที่รายการ asset ของบริษัทนั้นทั้งชุด (ตารางเล็ก หลักร้อยแถว)
    บริษัทที่ไม่มี asset Running เลย (รายการว่าง) ก็ส่ง เพื่อให้ dp ล้างของเก่า"""
    say = progress or (lambda _m: None)
    cl = _client(cfg)
    out = {"companies": {}, "rows": 0}
    for name, rows in (data.get("companies") or {}).items():
        res = cl.post("/api/import/assets", {"company": name, "rows": rows, "note": note}, timeout=60)
        out["companies"][name] = int(res.get("rows") or len(rows))
        out["rows"] += len(rows)
        say(f"{name}: ส่ง asset {len(rows):,} รายการ")
    return out
