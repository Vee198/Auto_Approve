"""
Comment + Status ของทีมต่อบรรทัด PO ค้างรับ (4/11/2026 รอบ 13)

เจ้าของ: "ขอ text box ไว้ comment บางทีจับไม่ได้ เป็นขยะในขยะ ต้อง comment ว่าไม่ต้องยุ่งกับมัน · เพิ่ม column Status ว่าปกติแล้วหรือยัง
+ Filter Without ขยะ จะได้ส่งเมลไม่สับสน"
ตอบคำถาม: ผูก **ต่อบรรทัด PO (purchase.order.line id)** · Status = **ปกติ / กำลังตามอยู่ / ขยะ-ไม่ต้องสนใจ** ·
**ขยะ = ตัดออกจากข้อมูลที่ส่ง dp ด้วย** · Filter "ไม่รวมขยะ" **ติ๊กไว้เป็นค่าเริ่มต้น**

เก็บในเครื่อง: logs/po_notes.json  {"<line_id>": {"status", "comment", "po", "product", "by", "at"}}
- ไม่เขียนอะไรลง Odoo (บอทอ่านอย่างเดียว) · ลบได้โดยตั้ง status ปกติ + comment ว่าง
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "logs" / "po_notes.json"
STATUS = {"": "ปกติ", "follow": "กำลังตามอยู่", "junk": "ขยะ-ไม่ต้องสนใจ"}


def load(path: Path | None = None) -> dict:
    p = path or DEFAULT_PATH
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except (OSError, ValueError):
        return {}


def save_note(line_id, status: str = "", comment: str = "", po: str = "", product: str = "", by: str = "",
              path: Path | None = None) -> dict:
    """บันทึก/ลบ note ของบรรทัด · status ต้องอยู่ใน STATUS · ปกติ + comment ว่าง = ลบทิ้ง"""
    if line_id in (None, ""):
        raise ValueError("ไม่มี line_id")
    status = status if status in STATUS else ""
    comment = (comment or "").strip()[:500]
    p = path or DEFAULT_PATH
    data = load(p)
    key = str(int(line_id))
    if not status and not comment:
        data.pop(key, None)
        rec = {}
    else:
        rec = {"status": status, "comment": comment, "po": po, "product": product, "by": by,
               "at": datetime.now(timezone(timedelta(hours=7))).strftime("%Y-%m-%d %H:%M")}
        data[key] = rec
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)
    return rec


def attach(rows: list[dict], notes: dict | None = None) -> None:
    """เติม note_status / note / note_by / note_at ให้แถว (ใช้ line_id)"""
    notes = load() if notes is None else notes
    for r in rows:
        n = notes.get(str(r.get("line_id"))) or {}
        r["note_status"] = n.get("status", "")
        r["note"] = n.get("comment", "")
        r["note_by"], r["note_at"] = n.get("by", ""), n.get("at", "")
        r["note_status_label"] = STATUS.get(r["note_status"], "")


def filter_marked(rows: list[dict], hide: bool = True) -> tuple[list[dict], int]:
    """ซ่อนบรรทัดที่ทีม mark ว่า "ขยะ-ไม่ต้องสนใจ" (checkbox ในแท็บ ค่าเริ่มต้น = ซ่อน)"""
    if not hide:
        return list(rows), 0
    kept = [r for r in rows if r.get("note_status") != "junk"]
    return kept, len(rows) - len(kept)


def junk_line_ids(notes: dict | None = None) -> list[int]:
    notes = load() if notes is None else notes
    return sorted(int(k) for k, v in notes.items() if (v or {}).get("status") == "junk" and str(k).isdigit())
