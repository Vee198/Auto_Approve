"""
หมวดสินค้า (Category) จาก Prefix ของรหัส Odoo (product.product.default_code) + กฎ TIP = Warranty Expire — 4/11/2026

เจ้าของให้ตาราง Prefix: CSA · FGC · FGP · FGS · FM1 · FM2 · FM3 — ดูจากรหัสสินค้า เช่น FGP-83-P26001-01 → FGP (FG – Pharmaceutical)
รหัสที่ไม่ขึ้นต้นด้วย 7 ตัวนี้ (เช่น IN…, EX…, OSX…, ว่าง) → "อื่นๆ" (OTHER) ไม่เดา
สินค้าชื่อมีคำว่า TIP/TIPS (เช่น Ulthera Tip) = ของไม่หมดอายุแต่มี "วันหมดประกัน" ใน Odoo → ใช้คำว่า Warranty Expire
"""
from __future__ import annotations

import re

CATEGORIES = {   # prefix → (ชื่อ, ตัวอย่าง)
    "CSA": ("Consumables Aesthetic", "Gown, Gloves"),
    "FGC": ("FG – Cosmeceutical", "Gel, Cream, Serum"),
    "FGP": ("FG – Pharmaceutical", "Botox, Filler"),
    "FGS": ("FG – Supplements", "I-Yezz, Magnesium tab"),
    "FM1": ("Medical Device Class I", "Cotton Buds, Gauze"),
    "FM2": ("Medical Device Class II", "Tips & its components"),
    "FM3": ("Medical Device Class III", "Silicone, Endotine"),
}
OTHER = "OTHER"
OTHER_LABEL = "อื่นๆ / ไม่มีรหัสหมวด"
_TIP = re.compile(r"\btips?\b", re.I)


def category_key(product_code: str | None) -> str:
    """prefix ของรหัส Odoo → CSA/FGC/FGP/FGS/FM1/FM2/FM3 · ไม่ตรง = OTHER (ไม่สนตัวพิมพ์/ช่องว่างหัวท้าย)"""
    code = (product_code or "").strip().upper()
    head = re.split(r"[-_\s]", code, maxsplit=1)[0] if code else ""
    return head if head in CATEGORIES else OTHER


def category_label(key: str) -> str:
    """ป้ายสำหรับ UI/Excel/อีเมล เช่น "FGP · FG – Pharmaceutical" """
    return f"{key} · {CATEGORIES[key][0]}" if key in CATEGORIES else OTHER_LABEL


def is_warranty(name: str | None) -> bool:
    """ชื่อสินค้ามีคำว่า TIP/TIPS (ทั้งคำ ไม่สนตัวพิมพ์): "Ulthera Tip" ✓ · "Tips & its components" ✓ · "Tipton" ✗ · "Multipack" ✗"""
    return bool(_TIP.search(name or ""))


def tag(row: dict, product_code: str | None, name: str | None) -> dict:
    """เติม category / category_label (และ warranty ถ้ามีชื่อ) ลงแถว — คืนแถวเดิม"""
    k = category_key(product_code)
    row["category"], row["category_label"] = k, category_label(k)
    if name is not None:
        row["warranty"] = is_warranty(name)
    return row


def filter_category(rows: list[dict], cat) -> list[dict]:
    """cat = None / "" / "all" = ทุกหมวด · "FGP" หรือ "FGP,FGC" หรือ list = เฉพาะหมวดที่เลือก ("OTHER" = รายการไม่มีหมวด)"""
    if not cat or str(cat).strip().lower() in ("all", "ทั้งหมด"):
        return list(rows)
    keep = {str(c).strip().upper() for c in (cat if isinstance(cat, (list, tuple, set)) else str(cat).split(",")) if str(c).strip()}
    return [r for r in rows if (r.get("category") or OTHER) in keep]


def categories_in(rows: list[dict]) -> list[dict]:
    """หมวดที่มีจริงในชุดข้อมูล (เรียงตามลำดับตาราง · OTHER ท้ายสุด) → [{key,label,n}] ให้ UI สร้าง dropdown"""
    n: dict[str, int] = {}
    for r in rows:
        k = r.get("category") or OTHER
        n[k] = n.get(k, 0) + 1
    order = list(CATEGORIES) + [OTHER]
    return [{"key": k, "label": category_label(k), "n": n[k]} for k in order if k in n]
