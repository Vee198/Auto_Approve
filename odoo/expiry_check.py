"""
odoo/expiry_check.py — สถานะ "ตรวจกับ Warehouse" ของแต่ละล็อตในแท็บ ⏳ วันหมดอายุ

ทำไมต้องมี: ของหมดอายุที่ยังค้างในระบบต้องไล่ถาม Warehouse ทีละล็อตว่า "ของยังอยู่จริงไหม"
ถ้าอยู่ → ทำลาย + ตัดบัญชี · ถ้าไม่อยู่ → ปรับสต็อกให้ตรงความจริง
งานนี้กินเวลาหลายวันและทำหลายรอบ จึงต้องจำไว้ว่าแถวไหนทำถึงไหนแล้ว (เจ้าของสั่ง 11/09/2026)

เก็บที่ `logs\\expiry_check.json` — ไฟล์เดียว JSON {key: {status, note, ts, ...}}
  key = odoo.expiry.row_key(row) = "product_id:lot_id:location_id" (คงที่ข้ามการรีเฟรช)
  เก็บ product/lot/location/exp ติดไปด้วย เพื่อให้อ่านไฟล์ย้อนหลังรู้เรื่องแม้ของหลุดจาก Odoo ไปแล้ว

READ-ONLY ต่อ Odoo — ไฟล์นี้เป็นบันทึกฝั่งเราล้วนๆ ไม่เขียนอะไรกลับเข้า Odoo
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

TH_TZ = timezone(timedelta(hours=7))

# สถานะที่กดได้ (เรียงตามลำดับงานจริง) — "" = ล้างสถานะ
STATUS = {
    "sent": "ส่งให้ Warehouse แล้ว",
    "present": "ยืนยันแล้ว: ยังมีของ",
    "missing": "ยืนยันแล้ว: ของหาย",
    "done": "ทำลาย/ตัดบัญชีแล้ว",
}
STATUS_ORDER = ["sent", "present", "missing", "done"]


def _now() -> str:
    return datetime.now(TH_TZ).strftime("%Y-%m-%d %H:%M:%S")


class ExpiryCheck:
    """บันทึกสถานะการตรวจสอบต่อล็อต (อ่าน/เขียนไฟล์เดียว — ข้อมูลหลักร้อย–หลักพันแถว เล็กมาก)"""

    def __init__(self, log_dir: Path):
        self.path = Path(log_dir) / "expiry_check.json"
        self._data: dict[str, dict] | None = None

    # ------------------------------------------------------------------ อ่าน/เขียน
    def load(self) -> dict[str, dict]:
        if self._data is None:
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                self._data = raw if isinstance(raw, dict) else {}
            except (OSError, ValueError):
                self._data = {}
        return self._data

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self._data or {}, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.path)   # เขียนทับแบบ atomic กันไฟล์พังถ้าปิดโปรแกรมกลางคัน

    # ------------------------------------------------------------------ ใช้งาน
    def get(self, key: str) -> dict | None:
        return self.load().get(key)

    def mark(self, rows: list[dict], status: str, note: str = "", by: str = "") -> dict:
        """ตั้งสถานะให้หลายแถวพร้อมกัน — rows = แถวจาก fetch_expiry_rows (ต้องมี key ครบ)
        status = "" → ลบสถานะทิ้ง · คืน {updated, cleared, status}"""
        from .expiry import row_key

        data = self.load()
        status = (status or "").strip()
        if status and status not in STATUS:
            raise ValueError(f"สถานะไม่รู้จัก: {status}")
        updated = cleared = 0
        ts = _now()
        for r in rows:
            k = row_key(r)
            if not status:
                if data.pop(k, None) is not None:
                    cleared += 1
                continue
            prev = data.get(k) or {}
            data[k] = {
                "status": status, "note": note or prev.get("note") or "", "ts": ts, "by": by or prev.get("by") or "",
                # ข้อมูลอ่านประกอบ (ไม่ได้ใช้จับคู่) เผื่อเปิดไฟล์ดูย้อนหลังหรือของหลุดจาก Odoo ไปแล้ว
                "product": r.get("product") or "", "product_code": r.get("product_code") or r.get("code") or "",
                "lot": r.get("lot") or "", "location": r.get("location") or "", "exp": r.get("exp") or "",
                "qty": r.get("qty") or 0, "company": r.get("company") or "",
                "first_ts": prev.get("first_ts") or ts,
            }
            updated += 1
        self._data = data
        self._save()
        return {"updated": updated, "cleared": cleared, "status": status}

    def attach(self, rows: list[dict]) -> list[dict]:
        """ใส่ field `check` = {status, label, note, ts} ลงในแต่ละแถว (None ถ้ายังไม่เคยตั้ง) — คืน list เดิม"""
        from .expiry import row_key

        data = self.load()
        for r in rows:
            m = data.get(row_key(r))
            r["key"] = row_key(r)
            r["check"] = {**m, "label": STATUS.get(m.get("status", ""), "")} if m else None
        return rows

    def summarize(self, rows: list[dict]) -> dict:
        """นับแถวตามสถานะการตรวจ → {"none": n, "sent": n, ...} (ใช้โชว์บนหัวตาราง)"""
        out = {"none": 0, **{s: 0 for s in STATUS_ORDER}}
        for r in rows:
            c = r.get("check") or {}
            s = c.get("status") or "none"
            out[s] = out.get(s, 0) + 1
        return out
