"""
Dashboard "PO ค้างรับ" เป็นไฟล์ HTML ไฟล์เดียว สร้างด้วย Node.js แล้วแนบอีเมล (4/11/2026)

Python ดึง/กรองข้อมูล (po_dates.filter_ex view=True ชุดเดียวกับตาราง/อีเมล) → เขียน JSON ชั่วคราว →
เรียก `node dashboard_po/build_po_dashboard.js in.json out.html` → อ่านผลเป็น bytes
- ไม่มี Node / Node ล้ม / เกินเวลา = คืน (None, เหตุผล) → ผู้เรียกส่งเมลต่อโดยไม่แนบ ห้ามทำให้อีเมลล้ม
- ไฟล์ไม่โหลดอะไรจากอินเทอร์เน็ต (บริษัทห้ามเอาข้อมูลออกนอก) — ข้อมูลฝังในไฟล์
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "dashboard_po" / "build_po_dashboard.js"
FIELDS = ("po", "company", "partner", "product", "code", "qty", "value", "days", "order_date", "eta", "category", "category_label")


def find_node() -> str | None:
    """หา node.exe: PATH ก่อน แล้วที่ติดตั้งมาตรฐานของ Windows"""
    p = shutil.which("node")
    if p:
        return p
    for c in (r"C:\Program Files\nodejs\node.exe", r"C:\Program Files (x86)\nodejs\node.exe"):
        if Path(c).exists():
            return c
    return None


def build_po_dashboard(rows: list[dict], scope: str = "", node: str | None = None, timeout: int = 40) -> tuple[bytes | None, str]:
    """คืน (html_bytes, "") ถ้าสำเร็จ · (None, เหตุผล) ถ้าข้าม/ล้ม"""
    if not rows:
        return None, "ไม่มีข้อมูล"
    node = node or find_node()
    if not node:
        return None, "ไม่พบ Node.js (node) บนเครื่อง"
    if not SCRIPT.exists():
        return None, f"ไม่พบสคริปต์ {SCRIPT.name}"
    data = {"scope": scope, "generated": datetime.now().strftime("%d/%m/%Y %H:%M"),
            "rows": [{k: r.get(k) for k in FIELDS} for r in rows]}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "in.json", Path(tmp) / "out.html"
            src.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            pr = subprocess.run([node, str(SCRIPT), str(src), str(dst)], capture_output=True, timeout=timeout)
            if pr.returncode != 0 or not dst.exists():
                err = (pr.stderr or pr.stdout or b"").decode("utf-8", "replace").strip().splitlines()
                return None, "Node ล้มเหลว: " + (err[-1] if err else f"exit {pr.returncode}")
            return dst.read_bytes(), ""
    except subprocess.TimeoutExpired:
        return None, "Node ใช้เวลานานเกินไป"
    except Exception as e:  # noqa: BLE001  (AppLocker บล็อก ฯลฯ)
        return None, f"เรียก Node ไม่ได้: {(str(e).splitlines() or [repr(e)])[0]}"
