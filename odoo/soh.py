"""
odoo/soh.py — "Stock on hand" ต่อสินค้า × location จาก Odoo (สำหรับแทนการ export มือเข้าไฟล์ Master)

ทำไมต้องมี: เจ้าของอัปเดตไฟล์ `5_Inventory Management EKW_HOS*.xlsx` ทุกวัน โดย export จาก Odoo แล้ววางลงชีต
`SOH` / `Near Expired` ซึ่งเป็น pivot — ไฟล์นี้ดึงข้อมูลดิบชุดเดียวกันมาให้ตรงๆ จะได้ไม่ต้องเข้า Odoo ไป export เอง

**ขอบเขตที่ทำได้จริง (ตรวจแล้ว 15/09/2026)** — อ่าน CLAUDE.md หัวข้อ "ไขแล้ว: ไฟล์ Stock On Hand ของเจ้าของ" ก่อนแก้
  - ยอดต่อ (สินค้า × location) ของเรา **ตรงกับไฟล์ของเจ้าของ** เมื่อรวมเป็นก้อน `Warehouse` (EKW-CNI) / `PHM` (TLH-PHM) /
    `TLH-Branch` (TLH-OPS) / `Branch` (ที่เหลือ) — ทดสอบตรงหลายสิบรหัส
  - **แต่ยังจับคู่ไม่ได้ 100%**: คอลัมน์ `TLH` ในไฟล์เป็น 0 ทุกแถว ขณะที่ Odoo มีของใน `TLH-OPD/ERD/CSD/ORD…`
    และบางรหัสยอดของห้องพวกนี้ไปโผล่ในคอลัมน์ `TLH-Branch` บางรหัสหายไปเลย → **ยังไม่รู้กติกา "Shop Type" ที่ pivot ใช้**
    จึง **ไม่ปั้นคอลัมน์ให้เหมือน pivot** (เดาแล้วตัวเลขเพี้ยนอันตรายกว่าไม่ทำ) — ออกเป็น "รายละเอียดต่อ location" ให้เอาไป pivot เอง
    ถ้าวันหลังได้ไฟล์ต้นทางที่มีคอลัมน์ Shop Type มา ค่อยเพิ่มชีตที่ map ตรงๆ

READ-ONLY ล้วน — search_read / read เท่านั้น
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from .expiry import LOC_KIND_LABEL, TH_TZ, classify_location

# stock.quant ทั้งหมดที่ location ภายใน (ไม่กรอง lot เพราะ SOH นับของที่ไม่มี lot ด้วย)
SOH_DOMAIN = [["location_id.usage", "=", "internal"]]


async def _read_chunked(rpc, model: str, ids: list[int], fields: list[str], size: int = 2000) -> list[dict]:
    out: list[dict] = []
    for i in range(0, len(ids), size):
        out.extend(await rpc.read(model, ids[i:i + size], fields))
    return out


async def fetch_soh_rows(rpc, company_ids: list[int] | None = None, loc_kinds: dict | None = None) -> list[dict]:
    """
    ยอดคงเหลือต่อ (สินค้า × location) — 1 แถวต่อ 1 คู่ (รวมทุก lot ของคู่นั้นเข้าด้วยกัน)
    คืน [{company_id, company, code, product_code, product, uom, location, loc_kind, loc_kind_label,
          qty, available, reserved, lots}]
      - qty = quantity (ของที่มีอยู่)  · available = quantity - reserved (ตัวที่ pivot ของเจ้าของใช้: "Sum of Available Quantity")
      - ตัดแถวที่ทั้ง qty และ available เป็น 0 ทิ้ง (Odoo เก็บ quant เปล่าไว้เยอะมาก ~5 เท่า)
    """
    quants = await rpc.search_read(
        "stock.quant", SOH_DOMAIN,
        ["product_id", "location_id", "quantity", "reserved_quantity", "available_quantity", "company_id"],
        limit=200000, order="id asc")
    if not quants:
        return []

    product_ids = sorted({q["product_id"][0] for q in quants if q.get("product_id")})
    products = await _read_chunked(rpc, "product.product", product_ids, ["ref_old_id", "default_code", "name", "uom_id"])
    pmap = {p["id"]: p for p in products}

    keep = {int(c) for c in company_ids} if company_ids else None
    agg: dict[tuple, dict] = {}
    for q in quants:
        cid = q["company_id"][0] if q.get("company_id") else None
        if keep is not None and cid not in keep:
            continue
        pid = q["product_id"][0] if q.get("product_id") else None
        loc = q["location_id"][1] if q.get("location_id") else ""
        key = (pid, q["location_id"][0] if q.get("location_id") else None)
        prod = pmap.get(pid, {})
        row = agg.get(key)
        if row is None:
            kind = classify_location(loc, loc_kinds)
            row = agg[key] = {
                "company_id": cid, "company": q["company_id"][1] if q.get("company_id") else "",
                "product_id": pid, "code": (prod.get("ref_old_id") or "").strip(),
                "product_code": (prod.get("default_code") or "").strip(),
                "product": prod.get("name") or (q["product_id"][1] if q.get("product_id") else ""),
                "uom": (prod.get("uom_id") or [None, ""])[1] if prod.get("uom_id") else "",
                "location": loc, "loc_kind": kind, "loc_kind_label": LOC_KIND_LABEL.get(kind, ""),
                "qty": 0.0, "available": 0.0, "reserved": 0.0, "lots": 0,
            }
        row["qty"] += float(q.get("quantity") or 0)
        row["available"] += float(q.get("available_quantity") or 0)
        row["reserved"] += float(q.get("reserved_quantity") or 0)
        row["lots"] += 1

    out = [r for r in agg.values() if round(r["qty"], 3) or round(r["available"], 3)]
    for r in out:
        for k in ("qty", "available", "reserved"):
            r[k] = round(r[k], 3)
    out.sort(key=lambda r: (r["product_code"] or r["code"] or "", r["location"]))
    return out


def summarize_soh(rows: list[dict]) -> dict:
    """{rows, products, locations, by_kind: {kind: {rows, qty}}} — ใช้โชว์ตอนกดปุ่มว่าได้อะไรมาบ้าง"""
    by: dict[str, dict] = {}
    for r in rows:
        b = by.setdefault(r.get("loc_kind") or "branch", {"rows": 0, "qty": 0.0})
        b["rows"] += 1
        b["qty"] += float(r.get("available") or 0)
    for v in by.values():
        v["qty"] = round(v["qty"], 3)
    return {"rows": len(rows), "products": len({r["product_id"] for r in rows}),
            "locations": len({r["location"] for r in rows}), "by_kind": by}


# คอลัมน์ในชีต "SOH (รายละเอียด)" — เรียงให้เอาไปทำ pivot ต่อได้ทันที
SOH_COLS = [("company", "บริษัท"), ("code", "SLC-MASTER-INV"), ("product_code", "Product code"),
            ("product", "สินค้า"), ("uom", "หน่วย"), ("location", "Location"),
            ("loc_kind_label", "ประเภทที่เก็บ"), ("available", "Available Quantity"),
            ("qty", "On Hand"), ("reserved", "จองแล้ว"), ("lots", "จำนวน lot")]


def build_soh_export(rows: list[dict], out_dir: Path, near_rows: list[dict] | None = None,
                     warn_days: int = 90) -> dict:
    """
    เขียน exports\\soh_YYYYMMDD_HHMMSS.xlsx
      ชีต 1 "SOH (รายละเอียด)"     — 1 แถว = สินค้า × location (เอาไป pivot เองได้ตรงๆ)
      ชีต 2 "SOH (สรุปต่อรหัส)"    — pivot ต่อรหัส × ประเภทที่เก็บ (คลังกลาง / สาขา / พักรอคืน-ทำลาย) + รวม
      ชีต 3 "Near Expired"        — เฉพาะล็อตที่หมดอายุแล้ว/เหลือ ≤ warn_days วัน (ถ้าส่ง near_rows มา)
    คืน {path, rows, products, format}
    """
    res = {"path": None, "rows": len(rows), "products": len({r["product_id"] for r in rows}) if rows else 0,
           "format": None, "near_rows": len(near_rows or [])}
    if not rows:
        return res
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(TH_TZ).strftime("%Y%m%d_%H%M%S")
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError:                       # ไม่มี openpyxl → csv ชีตแรกอย่างเดียว
        import csv
        p = out_dir / f"soh_{ts}.csv"
        with p.open("w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow([h for _, h in SOH_COLS])
            for r in rows:
                w.writerow([r.get(k, "") for k, _ in SOH_COLS])
        res.update(path=str(p), format="csv")
        return res

    wb = Workbook()
    head_font, head_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F4E78")
    now = datetime.now(TH_TZ)

    ws = wb.active
    ws.title = "SOH (รายละเอียด)"
    ws.append([f"Stock on hand ต่อสินค้า × location — ดึงจาก Odoo {now:%d/%m/%Y %H:%M}",
               "Available Quantity = ของที่มี − ที่จองไว้ (ตัวเดียวกับที่ชีต SOH ในไฟล์ Master ใช้)",
               "หน่วยนับปนกัน (Shot / Unit / pc / g / ml …) — ห้ามบวกข้ามหน่วย"])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([h for _, h in SOH_COLS])
    for c in ws[2]:
        c.font, c.fill = head_font, head_fill
    for r in rows:
        ws.append([r.get(k, "") for k, _ in SOH_COLS])
    for i, wdt in enumerate([18, 16, 20, 46, 10, 18, 18, 18, 14, 12, 11], 1):
        ws.column_dimensions[get_column_letter(i)].width = wdt
    ws.freeze_panes = "A3"
    ws.auto_filter.ref = f"A2:{get_column_letter(len(SOH_COLS))}{ws.max_row}"

    # ---- สรุปต่อรหัส × ประเภทที่เก็บ ----
    kinds = ["warehouse", "branch", "quarantine"]
    w2 = wb.create_sheet("SOH (สรุปต่อรหัส)")
    w2.append(["Product code", "SLC-MASTER-INV", "สินค้า", "หน่วย"] + [LOC_KIND_LABEL[k] for k in kinds] + ["รวม"])
    for c in w2[1]:
        c.font, c.fill = head_font, head_fill
    agg: dict[str, dict] = {}
    for r in rows:
        k = r["product_code"] or r["code"] or r["product"]
        a = agg.setdefault(k, {"code": r["code"], "product": r["product"], "uom": r["uom"],
                               **{x: 0.0 for x in kinds}})
        a[r["loc_kind"]] += float(r.get("available") or 0)
    for k, a in sorted(agg.items()):
        vals = [round(a[x], 3) for x in kinds]
        w2.append([k, a["code"], a["product"], a["uom"]] + vals + [round(sum(vals), 3)])
    for i, wdt in enumerate([20, 16, 46, 10, 14, 14, 18, 14], 1):
        w2.column_dimensions[get_column_letter(i)].width = wdt
    w2.freeze_panes = "A2"
    w2.auto_filter.ref = w2.dimensions

    # ---- Near Expired (ใช้เกณฑ์เดียวกับแท็บ ⏳ วันหมดอายุ = expiry.warn_days) ----
    if near_rows:
        w3 = wb.create_sheet("Near Expired")
        w3.append([f"หมดอายุแล้ว + เหลือ ≤ {warn_days} วัน — เกณฑ์เดียวกับแท็บ ⏳ วันหมดอายุ (config.yaml → expiry.warn_days)"])
        w3["A1"].font = Font(bold=True, size=12)
        cols = [("product_code", "Product code"), ("code", "SLC-MASTER-INV"), ("product", "สินค้า"), ("uom", "หน่วย"),
                ("lot", "Lot"), ("location", "Location"), ("loc_kind_label", "ประเภทที่เก็บ"),
                ("qty", "จำนวน"), ("exp", "วันหมดอายุ"), ("days", "เหลือ (วัน)")]
        w3.append([h for _, h in cols])
        for c in w3[2]:
            c.font, c.fill = head_font, head_fill
        for r in near_rows:
            r = {**r, "loc_kind_label": LOC_KIND_LABEL.get(r.get("loc_kind") or "branch", "")}
            w3.append([r.get(k, "") for k, _ in cols])
        for i, wdt in enumerate([20, 16, 46, 10, 22, 18, 18, 14, 14, 12], 1):
            w3.column_dimensions[get_column_letter(i)].width = wdt
        w3.freeze_panes = "A3"
        w3.auto_filter.ref = f"A2:{get_column_letter(len(cols))}{w3.max_row}"

    p = out_dir / f"soh_{ts}.xlsx"
    wb.save(p)
    res.update(path=str(p), format="xlsx")
    return res
