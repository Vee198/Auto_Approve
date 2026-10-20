r"""
Auto Approve Odoo — entry point
  1) เปิด Chromium (profile จำ login)  2) เช็ค/ทำ login  3) เปิด Review UI ที่ localhost
  4) รอคุณติ๊ก + กด Approve Selected   5) ปิดเมื่อกด "ปิดโปรแกรม" หรือ Ctrl+C

โหมดส่งขึ้น dp อย่างเดียว (เพิ่ม 21 ก.ย. 2569 — ให้ Windows Task Scheduler เรียกทุกเช้า)
    .venv\Scripts\python.exe app.py --sync-dp
  - ไม่เปิดหน้าจอ (browser headless) · ไม่เปิด Review UI · ส่ง Master/lot/วันที่ PO/ประวัติ PR-PO ขึ้น dp แล้วปิดเอง
  - ใช้โค้ดส่งชุดเดียวกับตอนเปิด RUN.bat ทุกบรรทัด (`_dp_auto_push` ใน ui/server.py) — ไม่มีสูตรที่สอง
  - เคารพ "วันละครั้ง" (logs/dp_last_auto_push.txt) · ส่งสำเร็จแล้ว เปิด RUN.bat ทีหลังจะไม่ส่งซ้ำ (กันโควตา D1)
  - ถ้าบอทเปิดค้างอยู่แล้ว → สั่งตัวที่เปิดอยู่ให้ส่งแทน (เปิดตัวที่สองจะชน port + ชน profile ของ Edge)
  - บันทึกผลลง logs/sync_dp.log · exit code 0 = สำเร็จ/ข้าม · 1 = ส่งไม่สำเร็จ · 2 = login ไม่ได้ (ต้องเปิด RUN.bat login เอง)
"""
from __future__ import annotations

import asyncio
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

import uvicorn
import yaml
from dotenv import load_dotenv

from odoo.collector import Collector
from odoo.executor import Executor
from odoo.history import History
from odoo.mailer import Mailer
from odoo.session import OdooSession
from ui.server import build_app

ROOT = Path(__file__).parent


def load_config() -> dict:
    load_dotenv(ROOT / ".env")
    cfg_path = ROOT / "config.yaml"
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
    cfg.setdefault("odoo_url", "https://odoo.slc-group.com")
    # companies: list ของ company id ที่ต้องดู (เก่า: company_id เดี่ยว)
    if "companies" not in cfg:
        cfg["companies"] = [int(cfg.get("company_id", 1))]
    cfg["companies"] = [int(c) for c in cfg["companies"]]
    cfg.setdefault("ui_port", 8765)
    cfg.setdefault("dry_run", False)
    cfg.setdefault("headless", False)
    cfg.setdefault("browser", "auto")
    cfg.setdefault("flags", {})
    cfg.setdefault("mail", {})
    # SO (Sale Order) — เพิ่ม 15/09/2026 · ตั้งบริษัทแยกจาก PR/PO ได้ เพราะ SO ที่รอเจ้าของอยู่คนละบริษัท
    so = cfg.setdefault("so", {})
    so.setdefault("enabled", True)
    so["companies"] = [int(c) for c in (so.get("companies") or cfg["companies"])]
    return cfg



# ---------------- โหมด --sync-dp (Task Scheduler) ----------------
_LAST_PUSH = ROOT / "logs" / "dp_last_auto_push.txt"      # ไฟล์เดียวกับที่ ui/server.py ใช้ — ห้ามเปลี่ยนชื่อฝั่งเดียว
_SYNC_LOG = ROOT / "logs" / "sync_dp.log"


def _pushed_today() -> bool:
    try:
        return _LAST_PUSH.read_text(encoding="utf-8").strip() == datetime.now().strftime("%Y-%m-%d")
    except Exception:  # noqa: BLE001
        return False


def _open_sync_log() -> None:
    """Task Scheduler ไม่มีหน้าจอให้ดู → เขียนทุกอย่างที่ print ลงไฟล์แทน (ตัดให้เหลือ ~500 KB ท้ายสุด)"""
    _SYNC_LOG.parent.mkdir(parents=True, exist_ok=True)
    try:
        if _SYNC_LOG.exists() and _SYNC_LOG.stat().st_size > 1_000_000:
            tail = _SYNC_LOG.read_bytes()[-500_000:]
            _SYNC_LOG.write_bytes(tail)
    except Exception:  # noqa: BLE001
        pass
    # ⚠️ ต้องมี BOM นำหน้า — PowerShell 5 (`Get-Content`) อ่านไฟล์ไม่มี BOM เป็น ANSI/cp874
    # ภาษาไทยจึงกลายเป็น "ภาษาต่างดาว" (เจ้าของเจอจริง 21 ก.ย. 2569) · เติมครั้งเดียวที่หัวไฟล์ ไม่ใช่ทุกครั้งที่เปิด
    try:
        raw = _SYNC_LOG.read_bytes() if _SYNC_LOG.exists() else b""
        if not raw.startswith(b"\xef\xbb\xbf"):
            _SYNC_LOG.write_bytes(b"\xef\xbb\xbf" + raw)
    except Exception:  # noqa: BLE001
        pass
    f = open(_SYNC_LOG, "a", encoding="utf-8", buffering=1)
    sys.stdout = f
    sys.stderr = f
    print("\n" + "=" * 60)
    print(f"[sync-dp] เริ่ม {datetime.now():%Y-%m-%d %H:%M:%S}")


def _sync_via_running_bot(port: int, cfg: dict) -> int | None:
    """ถ้าบอทเปิดอยู่แล้ว ให้ตัวนั้นส่งแทน · คืน None ถ้าบอทไม่ได้เปิด"""
    base = f"http://127.0.0.1:{port}"
    try:
        urllib.request.urlopen(base + "/api/meta", timeout=3).read()
    except Exception:  # noqa: BLE001
        return None
    print(f"[sync-dp] บอทเปิดอยู่แล้วที่ {base} — ให้ตัวที่เปิดอยู่ส่งแทน (ไม่เปิดตัวที่สองซ้อน)")
    once = (cfg.get("dp") or {}).get("auto_push_once_a_day", True)
    if once and _pushed_today():
        print("[sync-dp] วันนี้ส่งขึ้น dp ไปแล้ว — ข้าม")
        return 0
    req = urllib.request.Request(base + "/api/dp/push_all", data=b"{}", method="POST",
                                 headers={"content-type": "application/json"})
    try:
        body = json.loads(urllib.request.urlopen(req, timeout=1800).read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        print(f"[sync-dp] ส่งไม่สำเร็จ: {e.read().decode('utf-8', 'replace')[:500]}")
        return 1
    except Exception as e:  # noqa: BLE001
        print(f"[sync-dp] ส่งไม่สำเร็จ: {e}")
        return 1
    if body.get("status") in ("ok", "partial"):     # partial = Master ล้มแต่ชุดอื่นส่งแล้ว (30/09/2026)
        _LAST_PUSH.parent.mkdir(parents=True, exist_ok=True)
        _LAST_PUSH.write_text(datetime.now().strftime("%Y-%m-%d"), encoding="utf-8")
        print("[sync-dp] สำเร็จ (ผ่านบอทที่เปิดอยู่)")
        return 0
    print(f"[sync-dp] ผลไม่ใช่ ok: {body}")
    return 1


async def main(sync_only: bool = False) -> int:
    cfg = load_config()
    if sync_only:
        rc = _sync_via_running_bot(int(cfg["ui_port"]), cfg)
        if rc is not None:
            return rc
        once = (cfg.get("dp") or {}).get("auto_push_once_a_day", True)
        if once and _pushed_today():
            print("[sync-dp] วันนี้ส่งขึ้น dp ไปแล้ว — ไม่ต้องเปิด Odoo เลย")
            return 0
    # โหมด sync-dp ไม่มีคนนั่งดู → ซ่อนหน้าต่าง browser เสมอ (ใช้ profile เดิม = cookie login เดิม)
    session = OdooSession(cfg["odoo_url"], ROOT / "profile", headless=True if sync_only else bool(cfg["headless"]),
                          browser=str(cfg["browser"]))
    quit_event = asyncio.Event()

    print("[app] เปิด browser …")
    await session.start()
    if sync_only:
        try:
            await session.ensure_login(timeout_s=60)      # ไม่มีคนมาพิมพ์รหัส อย่ารอ 5 นาที
        except Exception as e:  # noqa: BLE001
            print(f"[sync-dp] login Odoo ไม่ได้ ({e}) — session หมดอายุ: เปิด RUN.bat ตามปกติแล้ว login ใหม่ 1 ครั้ง "
                  "(หรือใส่ ODOO_USER/ODOO_PASS ใน .env)")
            await session.close()
            return 2
    else:
        await session.ensure_login()
    assert session.rpc and session.uid
    # allowed_company_ids ต้องครอบทุกบริษัทที่จะอ่าน ไม่งั้น Odoo ตอบ "Access to unauthorized or invalid companies"
    all_co = list(dict.fromkeys(cfg["companies"] + (cfg["so"]["companies"] if cfg["so"]["enabled"] else [])))
    # 20/10/2026: เพิ่มเป็น 6 บริษัท — ถ้ามีบริษัทที่ account ไม่มีสิทธิ์ปนอยู่ Odoo จะปฏิเสธ "ทุก" call
    # ("Access to unauthorized or invalid companies") → ตัดออกก่อน แล้วบอกในหน้าต่างดำ
    from odoo.master_sync import allowed_company_ids
    allowed = await allowed_company_ids(session.rpc)
    if allowed:
        dropped = [c for c in all_co if c not in allowed]
        if dropped:
            print(f"[app] ! account นี้ไม่มีสิทธิ์บริษัท id {dropped} ใน Odoo — ข้ามบริษัทเหล่านี้ (ขอสิทธิ์จาก IT แล้วเปิดใหม่)")
            all_co = [c for c in all_co if c in allowed]
            cfg["companies"] = [c for c in cfg["companies"] if c in allowed]
            cfg["so"]["companies"] = [c for c in cfg["so"]["companies"] if c in allowed]
    session.rpc.company_ids = all_co
    names = await session.rpc.read("res.company", all_co, ["name"])
    print("[app] บริษัท:", ", ".join(f"{c['name']} (id {c['id']})" for c in names))

    await session.load_profile()
    mailer = Mailer(session.rpc, session.partner_id, session.user_email, session.user_name) if session.partner_id else None
    if mailer:
        print(f"[app] อีเมล: reply-to {session.user_email} | สรุปถึง {cfg['mail'].get('summary', {}).get('to', [])} "
              f"| ถามถึง {cfg['mail'].get('ask', {}).get('to', [])}")
    collector = Collector(session.rpc, session.uid, cfg["odoo_url"], cfg["companies"], cfg["flags"], mailer=mailer,
                          so_cfg=cfg["so"])

    def executor_factory(dry_run: bool) -> Executor:
        return Executor(session.rpc, ROOT / "logs", session.user_name, dry_run=dry_run)

    history = History(ROOT / "logs")
    try:
        n = 0 if sync_only else await history.backfill_from_csv(session.rpc, session.user_name)
        if n:
            print(f"[app] นำเข้าประวัติเก่าจาก audit CSV {n} ใบ → logs/history.jsonl")
        n = 0 if sync_only else await history.enrich_created(session.rpc)
        if n:
            print(f"[app] เติมเวลาสร้างเอกสารให้ประวัติเก่า {n} ใบ")
    except Exception as e:  # noqa: BLE001
        print(f"[app] backfill ประวัติไม่สำเร็จ (ข้ามไป): {e}")

    state = {"session": session, "collector": collector, "executor_factory": executor_factory,
             "config": cfg, "quit_event": quit_event, "mailer": mailer, "history": history,
             "sync_only": sync_only}   # โหมด --sync-dp: ไม่เปิดใบขอซื้อจากคิว dp ให้เอง (ไม่มีคนนั่งดู · ปล่อยให้รอบ RUN.bat ปกติทำ)
    app = build_app(state)

    port = int(cfg["ui_port"])
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    server_task = asyncio.create_task(server.serve())

    # รอ server พร้อม แล้วเปิด Review UI เป็น tab ใหม่ใน browser เดียวกัน
    while not server.started:
        await asyncio.sleep(0.1)

    if sync_only:
        # startup event ของ ui/server.py สร้าง dp_auto_task ให้เอง (โค้ดส่งตัวเดียวกับตอนเปิด RUN.bat)
        rc = 1
        try:
            for _ in range(100):
                if state.get("dp_auto_task"):
                    break
                await asyncio.sleep(0.1)
            task = state.get("dp_auto_task")
            if task is None:
                print("[sync-dp] ไม่พบงานส่งขึ้น dp (dp_auto_task) — ui/server.py เปลี่ยนไป?")
            else:
                await task
                st = state.get("dp_auto") or {}
                status = st.get("status")
                print(f"[sync-dp] สถานะ: {status} {st.get('error') or ''}".rstrip())
                rc = 0 if status in ("ok", "partial", "skipped", "off") else 1
        finally:
            server.should_exit = True
            if not server_task.done():
                await server_task
            await session.close()
        print(f"[sync-dp] จบ {datetime.now():%H:%M:%S} · exit {rc}")
        return rc

    ui_page = await session.context.new_page()
    await ui_page.goto(f"http://127.0.0.1:{port}/")
    await ui_page.bring_to_front()
    print(f"[app] Review UI พร้อมที่ http://127.0.0.1:{port}/  (กด 'ปิดโปรแกรม' ในหน้า UI หรือ Ctrl+C เพื่อออก)")

    # รอจนกว่าจะสั่งปิด หรือ browser ถูกปิด
    browser_closed = asyncio.Event()
    session.context.on("close", lambda *_: browser_closed.set())
    await asyncio.wait([asyncio.create_task(quit_event.wait()),
                        asyncio.create_task(browser_closed.wait()),
                        server_task],                       # Ctrl+C → uvicorn หยุดเอง
                       return_when=asyncio.FIRST_COMPLETED)

    print("[app] กำลังปิด …")
    server.should_exit = True
    if not server_task.done():
        await server_task
    await session.close()
    return 0


if __name__ == "__main__":
    if sys.platform == "win32" and sys.version_info < (3, 8):   # ตั้งแต่ 3.8 Windows ใช้ Proactor เป็น default อยู่แล้ว
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    sync_only = "--sync-dp" in sys.argv[1:]
    if sync_only:
        _open_sync_log()
    code = 0
    try:
        code = asyncio.run(main(sync_only)) or 0
    except KeyboardInterrupt:
        pass
    except Exception as e:  # noqa: BLE001
        if not sync_only:
            raise
        import traceback
        traceback.print_exc()
        print(f"[sync-dp] ล้ม: {e}")
        code = 1
    if sync_only:
        sys.exit(code)
