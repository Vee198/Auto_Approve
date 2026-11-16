"""
Dashboard HTML ไฟล์เดียว สร้างด้วย Node.js แล้วแนบอีเมล (4/11/2026)
  - PO ค้างรับ  : dashboard_po/build_po_dashboard.js          → build_po_dashboard()
  - วันหมดอายุ : dashboard_expiry/build_expiry_dashboard.js  → build_expiry_dashboard()  (รอบ 7)
  - **รวม (ใช้จริงตั้งแต่รอบ 8)**: dashboard_combined/build_dashboard.js → build_combined_dashboard()  แท็บ PO | วันหมดอายุ

Python กรองข้อมูล (ชุดเดียวกับตาราง/อีเมล) → เขียน JSON ชั่วคราว → `node <script> in.json out.html` → อ่าน bytes
- ไม่มี Node / Node ล้ม / เกินเวลา = คืน (None, เหตุผล) → ผู้เรียกส่งเมลต่อโดยไม่แนบ ห้ามทำให้อีเมลล้ม
- ไฟล์ไม่โหลดอะไรจากอินเทอร์เน็ต (บริษัทห้ามเอาข้อมูลออกนอก) — ข้อมูลฝังในไฟล์
- save_dir (เช่น exports\\) = เก็บสำเนาไว้ในเครื่องด้วย (เจ้าของถาม "dashboard เก็บไว้ไหน" — เดิมไม่เก็บ)
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "dashboard_po" / "build_po_dashboard.js"
EXPIRY_SCRIPT = ROOT / "dashboard_expiry" / "build_expiry_dashboard.js"
FIELDS = ("po", "company", "partner", "product", "code", "qty", "value", "days", "order_date", "eta", "category", "category_label", "note_status_label", "note")
EXPIRY_FIELDS = ("product", "product_code", "code", "category", "category_label", "warranty", "lot", "location", "loc_kind",
                 "company", "qty", "uom", "exp", "days", "status", "value", "cost_unit")


def find_node() -> str | None:
    """หา node.exe: PATH ก่อน แล้วที่ติดตั้งมาตรฐานของ Windows"""
    p = shutil.which("node")
    if p:
        return p
    for c in (r"C:\Program Files\nodejs\node.exe", r"C:\Program Files (x86)\nodejs\node.exe"):
        if Path(c).exists():
            return c
    return None


def run_node(script: Path, data: dict, node: str | None = None, timeout: int = 40) -> tuple[bytes | None, str]:
    node = node or find_node()
    if not node:
        return None, "ไม่พบ Node.js (node) บนเครื่อง"
    if not script.exists():
        return None, f"ไม่พบสคริปต์ {script.name}"
    try:
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "in.json", Path(tmp) / "out.html"
            src.write_text(json.dumps(data, ensure_ascii=False, default=str), encoding="utf-8")
            pr = subprocess.run([node, str(script), str(src), str(dst)], capture_output=True, timeout=timeout)
            if pr.returncode != 0 or not dst.exists():
                err = (pr.stderr or pr.stdout or b"").decode("utf-8", "replace").strip().splitlines()
                return None, "Node ล้มเหลว: " + (err[-1] if err else f"exit {pr.returncode}")
            return dst.read_bytes(), ""
    except subprocess.TimeoutExpired:
        return None, "Node ใช้เวลานานเกินไป"
    except Exception as e:  # noqa: BLE001  (AppLocker บล็อก ฯลฯ)
        return None, f"เรียก Node ไม่ได้: {(str(e).splitlines() or [repr(e)])[0]}"


def _save(data: bytes | None, save_dir: Path | None, prefix: str, fixed: bool = False) -> str:
    """เก็บสำเนาไว้ใน save_dir (exports\\) — คืน path หรือ "" (เก็บไม่ได้ไม่เป็นไร)
    fixed=True → ชื่อคงที่ <prefix>.html เขียนทับของเดิม (Dashboard รวม · 4/11/2026 รอบ 17 — ไม่เอาไฟล์ทีละเวลาเป็นกอง)"""
    if not data or not save_dir:
        return ""
    try:
        save_dir.mkdir(parents=True, exist_ok=True)
        p = save_dir / (f"{prefix}.html" if fixed else f"{prefix}_{datetime.now():%Y%m%d_%H%M%S}.html")
        p.write_bytes(data)
        return str(p)
    except OSError:
        return ""


def build_po_dashboard(rows: list[dict], scope: str = "", node: str | None = None, timeout: int = 40,
                       save_dir: Path | None = None) -> tuple[bytes | None, str]:
    """คืน (html_bytes, "") ถ้าสำเร็จ · (None, เหตุผล) ถ้าข้าม/ล้ม"""
    if not rows:
        return None, "ไม่มีข้อมูล"
    data = {"scope": scope, "generated": datetime.now().strftime("%d/%m/%Y %H:%M"),
            "rows": [{k: r.get(k) for k in FIELDS} for r in rows]}
    out, why = run_node(SCRIPT, data, node, timeout)
    _save(out, save_dir, "po_dashboard")
    return out, why


def build_expiry_dashboard(rows: list[dict], scope: str = "", warn_days: int = 90, node: str | None = None,
                           timeout: int = 60, save_dir: Path | None = None) -> tuple[bytes | None, str]:
    """Dashboard วันหมดอายุ (แท่งซ้อนตามหมวด × ช่วงที่หมดมาแล้ว · อยู่ที่ไหน→Action · รายการเต็ม)"""
    if not rows:
        return None, "ไม่มีข้อมูล"
    from .expiry_report import CAT_COLORS, EXP_BUCKETS, KIND_ACTION, KIND_LABEL
    from .category import CATEGORIES, OTHER, category_label
    data = {"scope": scope, "generated": datetime.now().strftime("%d/%m/%Y %H:%M"), "warn_days": warn_days,
            "buckets": [{"label": l, "lo": lo, "hi": hi} for l, lo, hi in EXP_BUCKETS],
            "cats": [{"key": k, "label": category_label(k), "color": CAT_COLORS[k]} for k in list(CATEGORIES) + [OTHER]],
            "kinds": [{"key": k, "label": KIND_LABEL[k], "action": KIND_ACTION[k]} for k in ("branch", "warehouse", "quarantine")],
            "rows": [{k: r.get(k) for k in EXPIRY_FIELDS} for r in rows]}
    out, why = run_node(EXPIRY_SCRIPT, data, node, timeout)
    _save(out, save_dir, "expiry_dashboard")
    return out, why


from .pr_po import kp_payload  # noqa: E402  (รอบ 19)


def fefo_payload(ff: dict | None, cap: int = 5000) -> dict | None:
    """ผล fefo.analyze → ข้อมูลแท็บ 🔄 FIFO Analysis (ไม่ฝังบรรทัดหยิบทั้งหมด — เฉพาะที่ผิด สูงสุด cap แถว + สถิติต่อ location)"""
    if not ff:
        return None
    if ff.get("error"):
        return {"error": ff["error"]}
    v = sorted(ff.get("violations", []), key=lambda r: r.get("date") or "", reverse=True)[:cap]
    return {k: ff.get(k) for k in ("days", "n", "wrong", "rate", "expired_due", "locs", "n_all", "wrong_all", "rate_all", "expired_due_all")} | {"violations": v}


COMBINED_SCRIPT = ROOT / "dashboard_combined" / "build_dashboard.js"


def build_combined_dashboard(po_rows: list[dict], exp_rows: list[dict], po_scope: str = "", exp_scope: str = "",
                             warn_days: int = 90, node: str | None = None, timeout: int = 60,
                             save_dir: Path | None = None, ff: dict | None = None, kp: dict | None = None) -> tuple[bytes | None, str]:
    """Dashboard รวมไฟล์เดียว (รอบ 19: kp = KPI PR→PO แท็บที่ 4) แท็บ 📦 PO ค้างรับ | ⏳ วันหมดอายุ (4/11/2026 รอบ 8 — แทนการแนบ 2 ไฟล์แยก)
    เก็บสำเนา exports\\dashboard_YYYYMMDD_HHMMSS.html"""
    if not po_rows and not exp_rows:
        return None, "ไม่มีข้อมูล"
    from .expiry_report import CAT_COLORS, EXP_BUCKETS, KIND_ACTION, KIND_LABEL
    from .category import CATEGORIES, OTHER, category_label
    data = {"generated": datetime.now().strftime("%d/%m/%Y %H:%M"),
            "po": {"scope": po_scope, "rows": [{k: r.get(k) for k in FIELDS} for r in po_rows]},
            "ex": {"scope": exp_scope, "warn_days": warn_days,
                   "buckets": [{"label": l, "lo": lo, "hi": hi} for l, lo, hi in EXP_BUCKETS],
                   "cats": [{"key": k, "label": category_label(k), "color": CAT_COLORS[k]} for k in list(CATEGORIES) + [OTHER]],
                   "kinds": [{"key": k, "label": KIND_LABEL[k], "action": KIND_ACTION[k]} for k in ("branch", "warehouse", "quarantine")],
                   "rows": [{k: r.get(k) for k in EXPIRY_FIELDS} for r in exp_rows]},
            "ff": fefo_payload(ff), "kp": kp_payload(kp)}
    out, why = run_node(COMBINED_SCRIPT, data, node, timeout)
    _save(out, save_dir, "dashboard", fixed=True)
    return out, why
