"""
odoo/dp_sync.py — ส่งข้อมูลจาก Odoo ขึ้นเว็บ dp (Demand Planning Dashboard บน Cloudflare) โดยตรง ไม่ต้องลากไฟล์

ทำไมต้องส่งจากฝั่งนี้: dp อยู่บน Cloudflare (นอกบริษัท) เข้า Odoo ของ SLC ไม่ได้ — ทางเดียวที่เข้า Odoo ได้คือ session
ในเบราว์เซอร์บนเครื่องเจ้าของ (ที่บอทนี้ใช้อยู่) → บอทดึงจาก Odoo แล้ว POST เข้า API ของ dp

**เข้าสู่ระบบ dp ได้ 2 ทาง** (10 ก.ย. 2569 เพิ่มทาง PIN เพื่อตัดขั้นตอนตั้งค่าให้เจ้าของ):
  1. **PIN** (ค่าเริ่มต้น — ไม่ต้องตั้งอะไรเพิ่มเลย): POST /api/login {pin} เอา cookie session มาใช้ยิงต่อ
     PIN ของทีม planner อยู่ที่ config.yaml → dp.pin (ค่าเริ่มต้น 111111 = ทีม Demand Planning) หรือ .env → DP_PIN
  2. **key ลับ** (ถ้าตั้งไว้จะใช้อันนี้ก่อน): header `x-import-key` เทียบกับ secret `IMPORT_KEY` บน Cloudflare
     (`npx wrangler secret put IMPORT_KEY` ในโฟลเดอร์ dp) · ฝั่งนี้เก็บใน `.env` → `DP_IMPORT_KEY`
  ถ้า key ผิด (401) จะถอยไปใช้ PIN ให้อัตโนมัติ — เจ้าของจะได้ไม่ค้างเพราะ key ไม่ตรงกัน

URL ของ dp อยู่ใน config.yaml → dp.url · endpoint ที่ใช้: POST /api/import/lots (แทนที่ทั้งชุดต่อบริษัท)
และ POST /api/import/po-dates (อัปเดตเฉพาะวันที่/เลข PO ต่อรหัส) — ฝั่ง dp สร้างตาราง sku_lots ให้เองถ้ายังไม่มี

ทั้งหมด read-only ต่อ Odoo · ฝั่ง dp เขียนเฉพาะตาราง sku_lots / คอลัมน์ pr_* ของ items (ไม่แตะ SOH/ค่าที่ทีมตั้ง)
"""
from __future__ import annotations

import os
from typing import Callable

import requests

from .expiry import DP_COMPANY

LOT_CHUNK = 300     # แถวต่อ request (dp รับได้สบาย, กัน request ใหญ่เกินไปบน Workers)
PO_CHUNK = 150      # เท่ากับที่หน้าเว็บ dp ใช้ตอนลากไฟล์


class DpSyncError(Exception):
    """ตั้งค่าไม่ครบ / dp ตอบ error · status = HTTP status ของ dp (ถ้ามี) — 409 = need_full ของโหมด delta"""

    def __init__(self, msg: str = "", status: int | None = None):
        super().__init__(msg)
        self.status = status


def dp_settings(cfg: dict) -> tuple[str, str, str]:
    """
    คืน (url, key, pin) — url จาก config.yaml → dp.url · key จาก .env DP_IMPORT_KEY (ไม่บังคับ)
    · pin จาก .env DP_PIN ถ้าไม่มีก็ config.yaml → dp.pin (ค่าเริ่มต้น 111111)
    ต้องมีอย่างน้อยอย่างใดอย่างหนึ่ง (key หรือ pin) ถึงจะส่งข้อมูลได้
    """
    dp = cfg.get("dp") or {}
    url = str(dp.get("url") or "").strip().rstrip("/")
    key = os.environ.get("DP_IMPORT_KEY", "").strip()
    pin = (os.environ.get("DP_PIN", "").strip() or str(dp.get("pin") or "").strip())
    if not url:
        raise DpSyncError("ยังไม่ได้ตั้ง URL ของ dp — ใส่ที่ config.yaml → dp.url (เช่น https://demand-planning.vee-vs.workers.dev)")
    if not key and not pin:
        raise DpSyncError("ยังไม่ได้ตั้งวิธีเข้า dp — ใส่ PIN ของทีม planner ที่ config.yaml → dp.pin (เช่น 111111) "
                          "หรือใส่ DP_IMPORT_KEY=... ใน .env (ค่าเดียวกับ secret IMPORT_KEY บน Cloudflare) แล้วเปิด RUN.bat ใหม่")
    return url, key, pin


def ensure_dp_up(cfg: dict, log: Callable[[str], None] | None = None, wait_s: int = 60) -> None:
    """เช็คว่าเว็บ dp เปิดอยู่ (GET /api/health) ก่อนเริ่มดึง Odoo — 30/09/2026
    dp ย้ายมารันในเครื่อง (http://localhost:8787) ถ้ายังไม่เปิด → เปิด Start-Dashboard.bat ให้เอง (หน้าต่างย่อ ไม่เปิดเบราว์เซอร์)
    แล้วรอจนตอบ (สูงสุด wait_s วินาที) · หาไม่เจอ/เปิดไม่ขึ้น → DpSyncError พร้อมบอกวิธีแก้"""
    import subprocess, time
    from pathlib import Path
    from urllib.parse import urlparse
    say = log or (lambda m: None)
    url, _key, _pin = dp_settings(cfg)

    def up() -> bool:
        try:
            return requests.get(url + "/api/health", timeout=3).ok
        except Exception:  # noqa: BLE001
            return False

    if up():
        return
    host = (urlparse(url).hostname or "").lower()
    if host not in ("localhost", "127.0.0.1", "::1"):
        raise DpSyncError(f"ต่อเว็บ dp ไม่ได้ ({url}) — ตรวจว่าเครื่องที่รัน dp เปิดอยู่")
    dp = cfg.get("dp") or {}
    here = Path(__file__).resolve()
    cands = [Path(str(dp.get("local_dir"))).expanduser()] if dp.get("local_dir") else []
    cands.append(here.parents[3] / "Demand_Planning_Dashbaord" / "Demand_Planning" / "demand-planning-dashboard" / "dp")
    bat = next((c / "Start-Dashboard.bat" for c in cands if (c / "Start-Dashboard.bat").exists()), None)
    if not bat:
        raise DpSyncError("เว็บ dp ยังไม่เปิด และหา Start-Dashboard.bat ไม่เจอ — ดับเบิลคลิก Start-Dashboard.bat เอง "
                          "หรือใส่ที่อยู่โฟลเดอร์ dp ที่ config.yaml → dp.local_dir แล้วเปิด RUN.bat ใหม่")
    say(f"[dp] เว็บ dp ยังไม่เปิด — เปิดให้เอง: {bat}")
    subprocess.Popen(["cmd", "/c", "start", "DP Dashboard", "/min", str(bat), "nobrowser"], cwd=str(bat.parent))
    t0 = time.time()
    while time.time() - t0 < wait_s:
        time.sleep(2)
        if up():
            say(f"[dp] เว็บ dp พร้อมแล้ว ({int(time.time() - t0)} วินาที)")
            return
    raise DpSyncError(f"เปิด Start-Dashboard.bat แล้วแต่เว็บ dp ยังไม่ตอบภายใน {wait_s} วินาที — ดูข้อความในหน้าต่าง DP Dashboard")


class DpClient:
    """
    ตัวเชื่อมกับ dp หนึ่งรอบการส่ง — ถือ requests.Session ไว้ (cookie ของ dp อยู่ในนี้ ถ้า login ด้วย PIN)
    ใช้ key ก่อนถ้ามี · ถ้า dp ตอบ 401 แปลว่า key ไม่ตรงกับ Cloudflare → ถอยไป login ด้วย PIN ให้เอง
    """

    def __init__(self, url: str, key: str = "", pin: str = ""):
        self.url, self.key, self.pin = url, key, pin
        self.s = requests.Session()
        self.mode = ""          # key | pin
        self.team = ""          # ชื่อทีมที่ dp ตอบกลับมาตอน login (ไว้โชว์ในหน้า UI)

    def _login_pin(self) -> None:
        if not self.pin:
            raise DpSyncError("dp ปฏิเสธ key (401) และไม่มี PIN สำรอง — ตั้ง config.yaml → dp.pin หรือแก้ DP_IMPORT_KEY ใน .env ให้ตรงกับ IMPORT_KEY บน Cloudflare")
        try:
            r = self.s.post(f"{self.url}/api/login", json={"pin": self.pin}, timeout=30)
        except requests.RequestException as e:
            raise DpSyncError(f"ต่อเว็บ dp ไม่ได้ ({self.url}) — {e}") from e
        if r.status_code == 401:
            raise DpSyncError("dp ปฏิเสธ PIN — แก้ config.yaml → dp.pin ให้เป็น PIN ของทีม planner (ทีม Demand Planning)")
        if r.status_code >= 400:
            raise DpSyncError(f"login dp ไม่สำเร็จ ({r.status_code}) — {r.text[:150]}")
        info = {}
        try:
            info = r.json()
        except ValueError:
            pass
        if info.get("role") and info["role"] != "planner":
            raise DpSyncError(f"PIN นี้เป็นทีม '{info.get('team')}' ซึ่งดูได้อย่างเดียว — ต้องใช้ PIN ของทีม planner")
        self.team = info.get("team") or ""
        self.mode = "pin"

    def connect(self) -> "DpClient":
        if self.key:
            self.mode = "key"
        else:
            self._login_pin()
        return self

    def get(self, path: str, timeout: int = 60) -> dict:
        """อ่านข้อมูลจาก dp (ใช้กับคิวเปิด PR) — ใช้ key/PIN ชุดเดียวกับ post()"""
        headers = {"content-type": "application/json"}
        if self.mode == "key":
            headers["x-import-key"] = self.key
        try:
            r = self.s.get(f"{self.url}{path}", headers=headers, timeout=timeout)
        except requests.RequestException as e:
            raise DpSyncError(f"ต่อเว็บ dp ไม่ได้ ({self.url}) — {e}") from e
        if r.status_code == 401 and self.mode == "key":
            self._login_pin()
            return self.get(path, timeout)
        if r.status_code == 401:
            raise DpSyncError("dp ปฏิเสธการเข้าใช้ (401) — ตรวจ PIN ที่ config.yaml → dp.pin")
        if r.status_code >= 400:
            raise DpSyncError(f"dp ตอบ {r.status_code}: {r.text[:200]}")
        try:
            return r.json()
        except ValueError:
            raise DpSyncError(f"dp ตอบกลับไม่ใช่ JSON ({r.status_code})")

    def post(self, path: str, body: dict, timeout: int = 90) -> dict:
        headers = {"content-type": "application/json"}
        if self.mode == "key":
            headers["x-import-key"] = self.key
        try:
            r = self.s.post(f"{self.url}{path}", json=body, headers=headers, timeout=timeout)
        except requests.RequestException as e:
            raise DpSyncError(f"ต่อเว็บ dp ไม่ได้ ({self.url}) — {e}") from e
        if r.status_code == 401 and self.mode == "key":
            self._login_pin()          # key ไม่ตรง → ใช้ PIN แทน แล้วยิงซ้ำ (mode เปลี่ยนแล้วจึงไม่วนซ้ำ)
            return self.post(path, body, timeout)
        if r.status_code == 401:
            raise DpSyncError("dp ปฏิเสธการเข้าใช้ (401) — ตรวจ PIN ที่ config.yaml → dp.pin")
        if r.status_code == 403:
            raise DpSyncError("dp ตอบ 403 — PIN ที่ใช้เป็นทีมที่ดูได้อย่างเดียว ต้องใช้ PIN ของทีม planner")
        try:
            j = r.json()
        except ValueError:
            j = {}
        if r.status_code >= 400 or j.get("error"):
            msg = j.get("message") or j.get("error") or r.text[:200]
            if _is_quota_msg(str(j.get("error") or "") + " " + str(msg)):
                raise DpSyncError(QUOTA_HELP, r.status_code)
            raise DpSyncError(f"dp ตอบ {r.status_code}: {msg}", r.status_code)
        return j


def _client(cfg: dict) -> DpClient:
    url, key, pin = dp_settings(cfg)
    return DpClient(url, key, pin).connect()


# ============================================================================================
#  ตัวกันเปลืองโควตาเขียนของ Cloudflare D1 (สร้างใหม่ 21 ก.ย. 2569 — ของเดิม 15–17 ก.ย. หายไปตอนไฟล์นี้ถูกย้อนเวอร์ชัน)
# --------------------------------------------------------------------------------------------
#  เหตุการณ์: D1 แผนฟรีเขียนได้ 100,000 แถว/วัน แต่การส่ง lot แบบ "ลบทั้งบริษัทแล้วใส่ใหม่" ~12,600 ล็อต
#  กินไปรอบเดียว ~120,000 แถว (D1 นับดัชนีทุกตัวเป็นอีกแถว — sku_lots มี PK + ดัชนี 3 ตัว) → อีเมลเตือนทุกวัน
#  และถ้าโควตาหมดกลางทาง ตาราง sku_lots จะเหลือครึ่งเดียว (ลบไปแล้วแต่ใส่กลับไม่ครบ) จนถึง 07:00 วันรุ่งขึ้น
#
#  วิธี: จำ "ชุดที่ส่งขึ้นไปแล้ว" ไว้ในเครื่อง (logs/dp_lots_snapshot.json) แล้วส่งเฉพาะ
#     - ล็อตใหม่ / ค่าเปลี่ยน  → rows
#     - ล็อตที่หายไป          → prune
#  พร้อม base_fp (ลายนิ้วมือชุดที่ dp ควรถืออยู่) — ถ้า dp ถือชุดอื่น (เคยมีคนลากไฟล์ทับ ฯลฯ) dp ตอบ 409 need_full
#  แล้วบอทถอยไปส่งทั้งชุดให้เอง · dp รุ่นเก่าที่ไม่รู้จัก delta (คำตอบไม่มี "pruned") → ส่งทั้งชุดและไม่จำ snapshot
#  สเปกทั้งหมดอยู่ในเทสต์ tests/test_mock.py ส่วน "ตัวกันเปลืองโควตา D1" — แก้โค้ดนี้ต้องให้เทสต์นั้นผ่าน
# ============================================================================================
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
D1_DAILY_WRITE_LIMIT = 100_000
_STATE_FILE = "dp_push.json"
_SNAP_FILE = "dp_lots_snapshot.json"
_LOT_VALS = ("product", "qty", "reserved", "exp", "mfg", "in_date")


def _utc_day() -> str:
    """โควตา D1 รีเซ็ตเที่ยงคืน UTC (= 07:00 น. ไทย) จึงนับวันแบบ UTC"""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _now_th() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return {}


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def load_push_state(log_dir: Path | None = None) -> dict:
    return _read_json(Path(log_dir or LOG_DIR) / _STATE_FILE)


def save_push_state(state: dict, log_dir: Path | None = None) -> None:
    _write_json(Path(log_dir or LOG_DIR) / _STATE_FILE, state)


def load_snapshot(log_dir: Path | None = None) -> dict:
    """{company: {"fp": str, "rows": {key: [ค่า...]}}} — ว่าง = ยังไม่เคยส่งแบบที่ dp จำ fp ได้"""
    return _read_json(Path(log_dir or LOG_DIR) / _SNAP_FILE)


def _save_snapshot(snap: dict, log_dir: Path | None = None) -> None:
    _write_json(Path(log_dir or LOG_DIR) / _SNAP_FILE, snap)


def _add_written(state: dict, n: int) -> None:
    days = state.setdefault("days", {})
    day = _utc_day()
    days[day] = int(days.get(day, 0)) + int(n)
    for k in sorted(days)[:-14]:          # เก็บแค่ 14 วันล่าสุด
        days.pop(k, None)


def quota_today(log_dir: Path | None = None) -> dict:
    """แถวที่บอทนี้ส่งขึ้น dp วันนี้ (นับแบบ logical: ใส่/แก้ 1 · ลบ 1 · ส่งทั้งชุด = 2 ต่อล็อต)
    **ไม่รวม** ดัชนีที่ D1 นับเพิ่ม และไม่รวมที่หน้าเว็บเขียนเอง — ใช้ดูแนวโน้ม ไม่ใช่ตัวเลขบิล"""
    st = load_push_state(log_dir)
    day = _utc_day()
    w = int((st.get("days") or {}).get(day, 0))
    return {"day": day, "written": w, "limit": D1_DAILY_WRITE_LIMIT, "left": D1_DAILY_WRITE_LIMIT - w}


def _lot_key(r: dict) -> str:
    return "\x1f".join(str(r.get(k) or "").strip() for k in ("code", "product_code", "lot", "location"))


def _lot_vals(r: dict) -> list:
    out = []
    for k in _LOT_VALS:
        v = r.get(k)
        if k in ("qty", "reserved"):
            v = float(v or 0)
        out.append(v if v not in ("",) else None)
    return out


def _fp_of(rows_by_key: dict) -> str:
    h = hashlib.md5()
    for k in sorted(rows_by_key):
        h.update(k.encode("utf-8"))
        h.update(json.dumps(rows_by_key[k], ensure_ascii=False, sort_keys=True).encode("utf-8"))
    return h.hexdigest()


def _is_quota_msg(msg: str) -> bool:
    m = (msg or "").lower()
    return "d1" in m and ("exceeded" in m or "limit" in m) and ("write" in m or "read" in m or "row" in m)


QUOTA_HELP = ("โควตาของ Cloudflare D1 วันนี้หมดแล้ว (แผนฟรีเขียนได้ 100,000 แถว/วัน) — ข้อมูลเดิมบนเว็บ dp ยังอยู่ครบ "
              "รอรีเซ็ตเวลา 07:00 น. (เที่ยงคืน UTC) แล้วส่งใหม่ หรืออัปเกรด Workers Paid ($5/เดือน) ถ้าเกิดบ่อย")


def _adopt_from_dp(cl: "DpClient", co: str) -> dict | None:
    """อ่านล็อตทั้งหมดของบริษัทจาก dp มาทำเป็น snapshot ชั่วคราว · อ่านไม่ได้/ว่าง → None (ไปส่งทั้งชุดแทน)"""
    from urllib.parse import quote
    try:
        j = cl.get(f"/api/lots?company={quote(co)}&days=all", timeout=120)
    except Exception:  # noqa: BLE001 — อ่านไม่ได้ด้วยเหตุใดก็ตาม = ไปทางส่งทั้งชุดแบบเดิม (ปลอดภัยกว่า)
        return None
    rows = j.get("rows") if isinstance(j, dict) else None
    if not rows or j.get("error"):
        return None
    m = {_lot_key(r): _lot_vals(r) for r in rows if (r.get("company") or co) == co}
    return {"v": 2, "fp": _fp_of(m), "rows": m} if m else None


def push_lots(rows: list[dict], cfg: dict, note: str = "Auto_Approve_Odoo", progress: Callable[[str], None] | None = None,
              force: bool = False, full: bool = False, daily: bool = False, log_dir: Path | None = None) -> dict:
    """
    ส่งล็อตขึ้น dp ทีละบริษัท — **ส่งเฉพาะที่เปลี่ยน** (delta) ถ้าทำได้
      force=True  ไม่ข้ามเพราะ "ข้อมูลชุดเดิม" (แต่ถ้าไม่มีอะไรเปลี่ยน delta ก็ไม่ยิงอยู่ดี)
      full=True   บังคับส่งทั้งชุด (ลบแล้วใส่ใหม่) — ใช้ซ่อมเมื่อสงสัยว่า dp กับเครื่องไม่ตรงกัน
      daily=True  วันนี้ (UTC) ส่งไปแล้ว → ข้ามทั้งหมด
    คืน {companies, rows, no_code, url, auth, written, changed, pruned, modes, [skipped, reason, dp_old]}
    """
    by_co: dict[str, list[dict]] = {}
    no_code = 0
    for r in rows:
        if not (r.get("code") or r.get("product_code")):
            no_code += 1
            continue
        co = DP_COMPANY.get(r.get("company_id"), r.get("company") or "SLC")
        by_co.setdefault(co, []).append({
            "company": co, "code": r.get("code") or "", "product_code": r.get("product_code") or "", "product": r.get("product") or "",
            "lot": r.get("lot") or "", "location": r.get("location") or "", "qty": r.get("qty") or 0, "reserved": r.get("reserved") or 0,
            "exp": r.get("exp"), "mfg": r.get("mfg"), "in_date": r.get("in_date")})
    companies = {co: len(v) for co, v in by_co.items()}
    total = sum(companies.values())
    cur = {co: {_lot_key(x): _lot_vals(x) for x in items} for co, items in by_co.items()}
    fps = {co: _fp_of(m) for co, m in cur.items()}
    all_fp = hashlib.md5(json.dumps(fps, sort_keys=True).encode("utf-8")).hexdigest()

    state = load_push_state(log_dir)
    last = state.get("lots") or {}
    base = {"companies": companies, "rows": total, "no_code": no_code}
    if daily and not force and last.get("utc_day") == _utc_day():
        return {**base, "skipped": "daily", "reason": "วันนี้ส่ง lot ขึ้น dp ไปแล้ว (ตั้งไว้วันละครั้ง)", "written": 0}
    if not force and not full and last.get("fp") == all_fp:
        return {**base, "skipped": "same", "reason": f"ข้อมูล lot เหมือนรอบที่ส่งล่าสุด ({last.get('ts', '')}) — ไม่ต้องส่งซ้ำ", "written": 0}

    snap = load_snapshot(log_dir)
    out = {**base, "url": "", "auth": "", "written": 0, "changed": 0, "pruned": 0, "modes": {}}
    cl: DpClient | None = None

    def client() -> DpClient:
        nonlocal cl
        if cl is None:
            cl = _client(cfg)
            out["url"] = cl.url
        return cl

    for co, items in by_co.items():
        prev = snap.get(co) if not full else None
        mode = "replace"
        adopt = False
        # v=2 = รูปแบบ snapshot ของรุ่นนี้ · ไฟล์จากรุ่นก่อน (17 ก.ย.) หน้าตาไม่เหมือนกัน → ไม่ใช้
        if not (prev and prev.get("v") == 2 and prev.get("fp") and isinstance(prev.get("rows"), dict)) and not full:
            # ไม่มี snapshot ที่ใช้ได้ → อ่านล็อตที่ dp ถืออยู่จริง (อ่านถูก: โควตาอ่าน 5 ล้านแถว/วัน) แล้วคิด diff จากนั้น
            # แทนการลบ+ใส่ทั้งชุด ~120,000 แถว (ครั้งแรกหลัง deploy จะได้ไม่ชนโควตาอีกรอบ)
            prev = _adopt_from_dp(client(), co)
            adopt = prev is not None
        if prev and prev.get("fp") and isinstance(prev.get("rows"), dict):
            old = prev["rows"]
            send = [x for x in items if old.get(_lot_key(x)) != _lot_vals(x)]
            gone = [k for k in old if k not in cur[co]]
            if not send and not gone:
                out["modes"][co] = "nochange"
                continue
            prune = [dict(zip(("code", "product_code", "lot", "location"), k.split("\x1f"))) for k in gone]
            try:
                chunks = [send[i:i + LOT_CHUNK] for i in range(0, len(send), LOT_CHUNK)] or [[]]
                for n, chunk in enumerate(chunks):
                    last_chunk = n == len(chunks) - 1
                    res_d = client().post("/api/import/lots", {
                        "company": co, "mode": "delta", "base_fp": prev["fp"], "adopt": adopt, "rows": chunk,
                        "prune": prune if last_chunk else [], "replace": False, "final": last_chunk,
                        "fp": fps[co], "totals": {"rows": len(items)}, "note": note})
                    if "pruned" not in (res_d or {}):
                        # dp รุ่นเก่า (ยังไม่ได้ deploy) ไม่รู้จัก delta → ไม่ได้ลบล็อตที่หายไป → ต้องส่งทั้งชุดให้ถูกต้องก่อน
                        raise DpSyncError("dp รุ่นเก่าไม่รองรับ delta", 409)
                    if progress:
                        progress(f"{co}: delta {min(len(send), (n + 1) * LOT_CHUNK)}/{len(send)} · ลบ {len(prune)}")
                mode = "delta"
                written = len(send) + len(prune)
                out["changed"] += len(send)
                out["pruned"] += len(prune)
            except DpSyncError as e:
                if getattr(e, "status", None) != 409:
                    raise
                mode = "replace"            # dp ถือชุดอื่นอยู่ → ถอยไปส่งทั้งชุด (ครั้งแรกหลัง deploy ก็เข้าทางนี้)
        dp_old = False
        if mode == "replace":
            res = {}
            for i in range(0, len(items), LOT_CHUNK):
                chunk = items[i:i + LOT_CHUNK]
                res = client().post("/api/import/lots", {
                    "company": co, "mode": "replace", "rows": chunk, "replace": i == 0,
                    "final": i + LOT_CHUNK >= len(items), "fp": fps[co], "totals": {"rows": len(items)}, "note": note})
                if progress:
                    progress(f"{co}: ทั้งชุด {min(len(items), i + LOT_CHUNK)}/{len(items)}")
            written = len(items) * 2
            dp_old = "pruned" not in (res or {})
        out["modes"][co] = mode
        out["written"] += written
        # จดทีละบริษัททันทีที่สำเร็จ — ถ้าบริษัทถัดไปล้ม ของที่ส่งแล้วไม่ต้องส่งซ้ำ
        if dp_old:
            out["dp_old"] = True
            snap.pop(co, None)          # dp ไม่จำ fp → รอบหน้าต้องส่งทั้งชุดอีก ห้ามจำ snapshot
        else:
            snap[co] = {"v": 2, "fp": fps[co], "rows": cur[co], "ts": _now_th()}
        _save_snapshot(snap, log_dir)
        _add_written(state, written)
        save_push_state(state, log_dir)

    out["auth"] = cl.mode if cl else ""
    state["lots"] = {"fp": all_fp, "ts": _now_th(), "utc_day": _utc_day(), "rows": total, "written": out["written"],
                     "changed": out["changed"], "pruned": out["pruned"], "companies": companies, "modes": out["modes"],
                     "url": out["url"]}
    if any(m == "replace" for m in out["modes"].values()):
        state["lots"]["full_day"] = _utc_day()
    save_push_state(state, log_dir)
    return out


def aggregate_po_dates(rows: list[dict]) -> list[dict]:
    """
    รวมบรรทัด PO ค้างรับ (po_dates.fetch_outstanding_po_lines ผ่านตัวกรองแล้ว) ต่อรหัสสินค้า — ตรรกะเดียวกับไฟล์ CSV ที่ dp อ่าน:
    เลือก ETA เร็วสุดต่อรหัส, รวม qty ทุกบรรทัดของรหัสนั้น · ข้ามบรรทัดที่ไม่มีรหัสหรือไม่มี ETA
    คืน list ของ {code, pr_po, pr_qty, pr_date, pr_eta} เรียงตาม ETA
    """
    by_code: dict[str, dict] = {}
    for r in rows:
        if not r.get("code") or not r.get("eta"):
            continue
        cur = by_code.get(r["code"])
        if cur is None or r["eta"] < cur["pr_eta"]:
            by_code[r["code"]] = {"code": r["code"], "pr_po": r.get("po") or "", "pr_qty": r.get("qty") or 0, "pr_date": r.get("order_date") or None, "pr_eta": r["eta"]}
        else:
            cur["pr_qty"] += r.get("qty") or 0
    return sorted(by_code.values(), key=lambda x: x["pr_eta"])


def push_po_dates(rows: list[dict], cfg: dict, note: str = "Auto_Approve_Odoo", progress: Callable[[str], None] | None = None,
                  force: bool = False, log_dir: Path | None = None) -> dict:
    """ส่งวันที่ PO ค้างรับต่อรหัสเข้า dp (POST /api/import/po-dates) — คืน {codes, rowsUpdated, url, auth, written}
    ข้อมูลชุดเดิมกับรอบที่แล้ว → ไม่ยิง (skipped) เว้นแต่ force=True"""
    items = aggregate_po_dates(rows)
    fp = hashlib.md5(json.dumps(items, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()
    state = load_push_state(log_dir)
    last = state.get("po") or {}
    if not force and last.get("fp") == fp:
        return {"codes": len(items), "rowsUpdated": 0, "written": 0, "url": last.get("url", ""), "auth": "",
                "skipped": "same", "reason": f"วันที่ PO เหมือนรอบล่าสุด ({last.get('ts', '')}) — ไม่ต้องส่งซ้ำ"}
    cl = _client(cfg)
    updated = 0
    for i in range(0, len(items), PO_CHUNK):
        res = cl.post("/api/import/po-dates", {"items": items[i:i + PO_CHUNK], "note": note})
        updated += int(res.get("rowsUpdated") or 0)
        if progress:
            progress(f"{min(len(items), i + PO_CHUNK)}/{len(items)}")
    written = len(items)
    state["po"] = {"fp": fp, "ts": _now_th(), "utc_day": _utc_day(), "codes": len(items), "written": written, "url": cl.url}
    _add_written(state, written)
    save_push_state(state, log_dir)
    return {"codes": len(items), "rowsUpdated": updated, "url": cl.url, "auth": cl.mode, "written": written}

def push_open_pos(rows: list[dict], companies: list[str], cfg: dict, note: str = "Auto_Approve_Odoo",
                  progress: Callable[[str], None] | None = None) -> dict:
    """
    ส่ง "PO ค้างรับ" รายบรรทัด (po_dates.fetch_outstanding_po_lines — ตัวเดียวกับแท็บ 📦 PO ค้างรับของบอท: ใบรับยังไม่ Done)
    ขึ้น dp (POST /api/import/open-pos) — เพิ่ม 20 ต.ค. 2569 ให้ตัวเลข "PO ค้าง" ใน dp ตรงกับหน้าบอท/Odoo
    (เดิม dp ประมาณเองจาก qty_received ของใบ PO + ผลรวมทุกบรรทัด → ได้ PO ค้างปลอม เช่น Xeomin 2,000 ทั้งที่จริง 1,000)

    แต่ละบริษัทแทนที่ทั้งชุด (replace) — ส่งแม้ไม่มีแถว (= ไม่มี PO ค้างเลย) เพื่อล้างของเก่า
    ชื่อบริษัทใน dp ใช้ตาม master_sync.DP_COMPANY (บริษัทที่ไม่ได้ map ข้าม)
    คืน {companies: {dp_name: n}, written}
    """
    from odoo.master_sync import DP_COMPANY
    cl = _client(cfg)
    by_co: dict[str, list[dict]] = {c: [] for c in companies}
    for r in rows:
        name = DP_COMPANY.get(r.get("company_id"))
        if not name or name not in by_co:
            continue
        by_co[name].append({k: r.get(k) for k in ("po", "partner", "code", "inv_id", "product", "qty", "qty_ordered", "qty_received", "order_date", "eta")})
    out: dict[str, int] = {}
    for name, rs in by_co.items():
        res = cl.post("/api/import/open-pos", {"company": name, "rows": rs, "replace": True, "note": note})
        out[name] = int(res.get("rows") or len(rs))
        if progress:
            progress(f"{name} {out[name]:,} บรรทัด")
    return {"companies": out, "written": sum(out.values()), "url": cl.url}
