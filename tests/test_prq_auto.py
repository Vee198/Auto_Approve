"""
tests/test_prq_auto.py — เปิดใบขอซื้อจากคิว dp ให้เอง (22/09/2026 เจ้าของ: "ให้มันวิ่งลง Odoo เลย")
ตรวจ: รอบอัตโนมัติเรียก run_queue ด้วย dry_run=False/submit=True เฉพาะแถวที่ยังไม่เคยลอง · จำ id ลง logs/prq_auto_done.json
· แถวที่เคยลอง (แม้ล้ม/ยัง queued บน dp) ไม่ถูกเปิดซ้ำ · /api/prq_auto บอกสถานะ/ชื่อใบ · โหมด sync-dp และ auto_create:false ไม่ทำอะไร
· **ห้ามเรียก approve** (ตรวจว่า run_queue คือสิ่งเดียวที่ถูกเรียก)
รัน: python tests\\test_prq_auto.py   (ไม่แตะ Odoo/dp — stub ทั้งหมด)
"""
import asyncio, json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import odoo.pr_create as prc
from fastapi.testclient import TestClient
from ui.server import build_app

DONE = ROOT / "logs" / "prq_auto_done.json"
CALLS = []
QUEUE = [{"id": 7, "company": "SLC", "code": "FGP-83", "batch": "PRQ-1"}, {"id": 6, "company": "SLC", "code": "IN2510", "batch": "PRQ-0"}]


def fake_fetch_queue(cfg):
    return list(QUEUE)


async def fake_run_queue(rpc, cfg, ids=None, dry_run=True, uid=None, progress=None, submit=True):
    CALLS.append({"ids": sorted(ids or []), "dry_run": dry_run, "submit": submit})
    return {"batches": [{"company": "SLC", "ok": True, "pr_name": f"PR2609-{len(CALLS):04d}", "lines": len(ids or []), "submitted": True}],
            "queued": len(ids or []), "created": len(ids or []), "failed": 0, "dry_run": dry_run}


class Sess:
    rpc = object(); uid = 2768; user_name = "t"; user_email = "t@x"


def make(cfg_extra=None, sync_only=False):
    cfg = {"ui_port": 8765, "companies": [1, 9], "dp": {"url": "http://dp", "pin": "0"}, "pr_queue": {"auto_create": True, "poll_seconds": 30, "first_delay": 0}}
    cfg.update(cfg_extra or {})
    state = {"session": Sess(), "collector": None, "executor_factory": None, "config": cfg, "quit_event": asyncio.Event(),
             "mailer": None, "history": None, "sync_only": sync_only}
    return state, build_app(state)


def main():
    prc.fetch_queue = fake_fetch_queue; prc.run_queue = fake_run_queue
    forbidden = []
    import odoo.executor as ex
    for name in dir(ex):
        if "approve" in name.lower() and callable(getattr(ex, name)):
            forbidden.append(name)
    if DONE.exists():
        DONE.unlink()
    # 1) รอบแรก: เปิดทั้ง 2 แถว จริง (dry_run=False, submit=True)
    state, app = make()
    with TestClient(app) as c:
        for _ in range(40):
            time.sleep(0.1)
            if CALLS: break
        assert CALLS == [{"ids": [6, 7], "dry_run": False, "submit": True}], CALLS
        time.sleep(0.3)
        j = c.get("/api/prq_auto").json()
        assert j["enabled"] and j["status"] == "ok" and j["n_ok"] == 2 and j["names"] == ["PR2609-0001"], j
        done = json.loads(DONE.read_text(encoding="utf-8"))
        assert set(done) == {"6", "7"} and done["7"]["code"] == "FGP-83", done
        state["quit_event"].set()
    # 2) เปิดโปรแกรมใหม่ คิวบน dp ยังมี 6,7 ค้าง (สมมติรายงานกลับไม่ผ่าน) → ห้ามเปิดซ้ำ · แถวใหม่ 8 เท่านั้นที่ถูกเปิด
    QUEUE.append({"id": 8, "company": "SLC", "code": "NEW", "batch": "PRQ-2"})
    state, app = make()
    with TestClient(app) as c:
        for _ in range(40):
            time.sleep(0.1)
            if len(CALLS) >= 2: break
        assert CALLS[-1] == {"ids": [8], "dry_run": False, "submit": True}, CALLS
        time.sleep(0.2)
        assert set(json.loads(DONE.read_text(encoding="utf-8"))) == {"6", "7", "8"}
        state["quit_event"].set()
    # 3) ปิดด้วย config / โหมด sync-dp → ไม่เรียกอะไรเลย
    n = len(CALLS)
    for extra, sync in [({"pr_queue": {"auto_create": False}}, False), (None, True)]:
        state, app = make(extra, sync)
        with TestClient(app) as c:
            time.sleep(0.4)
            j = c.get("/api/prq_auto").json()
            assert not j["enabled"] and j["status"] == "off", j
            state["quit_event"].set()
    assert len(CALLS) == n, "ปิดแล้วต้องไม่เรียก run_queue"
    # 3b) ปุ่มยกเลิก: POST /api/prq_cancel → dp /api/pr-queue/cancel + จำ id ไว้ไม่ให้รอบอัตโนมัติเปิด
    import odoo.dp_sync as ds
    posted = []
    class FakeCl:
        def post(self, path, body): posted.append((path, body)); return {"ok": True, "cancelled": len(body["ids"])}
    ds._client = lambda cfg: FakeCl()
    state, app = make({"pr_queue": {"auto_create": False}})
    with TestClient(app) as c:
        r = c.post("/api/prq_cancel", json={"ids": [6]}).json()
        assert r.get("ok") and posted == [("/api/pr-queue/cancel", {"ids": [6]})], (r, posted)
        assert json.loads(DONE.read_text(encoding="utf-8"))["6"].get("cancelled"), "ต้องจำ id ที่ยกเลิก"
        assert c.post("/api/prq_cancel", json={"ids": []}).status_code == 400
        state["quit_event"].set()
    # 4) ไม่มีการเรียก approve ใดๆ จาก loop นี้ (ตรวจซอร์ส)
    src = (ROOT / "ui" / "server.py").read_text(encoding="utf-8")
    seg = src[src.index("_prq_auto_once"):src.index("def prq_auto_status")]
    assert "approve" not in seg.lower().replace("ยังไม่ approve", "").replace("ไม่ approve", "").replace("กด approve", "").replace("รอ approve", ""), "loop เปิดใบต้องไม่แตะ approve"
    DONE.unlink(missing_ok=True)
    print("test_prq_auto: 11/11 ผ่าน")


if __name__ == "__main__":
    main()
