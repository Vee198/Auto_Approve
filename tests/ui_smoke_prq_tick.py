# smoke test: กด "เปิดใบ + ส่งขออนุมัติ" แล้วระบบต้อง "ติ๊กใบใหม่ไว้ให้" ในตาราง Purchase Request
# (19/09/2026 — เจ้าของเป็นทั้งคนเปิดใบและคน approve จึงลดขั้นตอนให้เหลือกด Approve ทีเดียว
#  แต่ยังต้องเป็นคนกดเอง — ห้ามให้ผ่านถ้าโค้ดเผลอไป approve ให้อัตโนมัติ)
import json, threading, http.server, socketserver, urllib.parse, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent.parent / 'ui'
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8794

QUEUE = {"rows": [
    {"id": 1, "batch": "PRQ-20260919-A0R9", "company": "SLC", "code": "IN000002510",
     "inv_id": "FGP-02-G08002-02", "name": "Clindamycin cap. (Pack of 10)", "uom": "Pack of 10",
     "qty": 2, "cost": 31, "reason": "ของที่มีพอใช้อีก 71 วัน (LT 12 วัน)"}],
    "groups": [{"company": "SLC", "n": 1, "value": 62, "batches": ["PRQ-20260919-A0R9"]}], "ts": "09:41"}

# ผลการ "สร้างจริง" (ไม่ dry-run) — ได้เลขที่ PR กลับมาและส่งขออนุมัติผ่านแล้ว
CREATED = {"dry_run": False, "queued": 1, "created": 1, "failed": 0, "reported": 1, "batches": [
    {"company": "SLC", "ok": True, "dry_run": False, "pr_id": 77, "pr_name": "PR2609-0199",
     "state": "department_approve", "lines": 1, "unmatched": [], "submitted": True,
     "submit_detail": "ส่งขออนุมัติแล้ว: draft → department_approve"}]}

def pr_doc(name, ready=True):
    return {"model": "purchase.request", "kind": "PR", "id": 77, "name": name,
            "url": "https://odoo.slc-group.com/web#id=77", "company": "Aesthetic Answer Co., Ltd.",
            "partner": "Veerachai Suwatvanich", "department": "OEX-PLN-DPM", "date": "2026-09-19",
            "notes": "สร้างโดย Auto Approve Odoo จากคิว PRQ-20260919-A0R9",
            "lines": [{"name": "Clindamycin cap. (Pack of 10)", "qty": 2, "uom": "Pack of 10", "code": "FGP-02-G08002-02"}],
            "state_label": "Department Approve", "flags": [], "reason": "", "ready": ready,
            "steps": ["action_approve_dept_manager", "action_approve_head_manager"],
            "has_activity": True, "thread": None, "can_reject": True, "amount": 0, "owner": ""}

STATE = {"pending": {"po": [], "pr": []}, "approved": []}
META = {"user": "Veerachai", "uid": 2768, "odoo_url": "https://odoo.slc-group.com",
        "companies": [1, 9], "dry_run_default": False, "mail": {}}


class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

    def _j(self, o):
        b = json.dumps(o, ensure_ascii=False).encode()
        self.send_response(200); self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        p = urllib.parse.urlparse(self.path).path
        if p == '/':
            b = (HERE / 'index.html').read_bytes()
            self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b); return
        if p == '/api/meta': return self._j(META)
        if p == '/api/pending': return self._j(STATE["pending"])
        if p == '/api/pr_queue': return self._j(QUEUE)
        return self._j({})

    def do_POST(self):
        p = urllib.parse.urlparse(self.path).path
        n = int(self.headers.get('Content-Length') or 0)
        body = json.loads(self.rfile.read(n) or b'{}')
        if p == '/api/pr_create':
            # หลังสร้างสำเร็จ ใบใหม่ต้องโผล่ใน /api/pending (เหมือนของจริงที่ถูกส่งขออนุมัติแล้ว)
            if not body.get('dry_run'):
                STATE["pending"] = {"po": [], "pr": [pr_doc("PR2609-0199", ready=STATE.get("ready", True))]}
            return self._j(CREATED)
        if p == '/api/approve':
            STATE["approved"].append(body)          # ต้องถูกเรียก "เฉพาะตอนคนกดเอง" เท่านั้น
            return self._j({"results": [], "summary": {}})
        return self._j({})


srv = socketserver.TCPServer(('127.0.0.1', PORT), H); srv.allow_reuse_address = True
threading.Thread(target=srv.serve_forever, daemon=True).start()

from playwright.sync_api import sync_playwright
ok = bad = 0
def chk(c, m):
    global ok, bad
    if c: ok += 1; print('  ✓', m)
    else: bad += 1; print('  ✗', m)

with sync_playwright() as pw:
    b = pw.chromium.launch(); pg = b.new_page(viewport={'width': 1500, 'height': 1000})
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.on('console', lambda m: errs.append('console: ' + m.text) if m.type == 'error' else None)
    pg.goto(f'http://127.0.0.1:{PORT}/'); pg.wait_for_timeout(900)

    chk(pg.is_visible('#sec-prq'), 'กล่อง "ใบขอซื้อที่รอเปิด" อยู่ในหน้ารอ approve (ไม่ใช่แท็บแยก)')
    chk('ติ๊กใบนั้นไว้ให้เลย' in pg.inner_text('#sec-prq'), 'คำอธิบายบอกว่าจะติ๊กใบใหม่ให้')
    chk('ไม่มีการ approve ให้อัตโนมัติ' in pg.inner_text('#sec-prq'), 'ยังประกาศชัดว่าไม่ approve ให้เอง')

    pg.uncheck('#prq-dry')                                     # โหมดสร้างจริง
    pg.click('#prq-go'); pg.wait_for_selector('#modal-bg:visible', timeout=4000)
    chk('ส่งขออนุมัติ' in pg.inner_text('#modal-body'), 'หน้ายืนยันบอกว่าจะส่งขออนุมัติต่อ')
    pg.click('#modal-ok'); pg.wait_for_timeout(1200)           # → modal "ผลการเปิดใบขอซื้อ"
    chk('PR2609-0199' in pg.inner_text('#modal-body'), 'ผลลัพธ์โชว์เลขที่ PR ที่ได้')
    pg.click('#modal-ok'); pg.wait_for_timeout(1500)           # → modal "ติ๊กใบใหม่ไว้ให้แล้ว"

    chk(pg.is_visible('#modal-bg'), 'มีหน้าต่างแจ้งหลังรีเฟรช')
    chk('ติ๊กใบใหม่ไว้ให้แล้ว' in pg.inner_text('#modal-title'), 'แจ้งว่าติ๊กใบใหม่ไว้ให้แล้ว')
    chk('Approve Selected' in pg.inner_text('#modal-body'), 'บอกให้ไปกด Approve Selected เอง')
    pg.click('#modal-ok'); pg.wait_for_timeout(400)

    box = pg.query_selector('.sel[data-kind="pr"][data-id="77"]')
    chk(box is not None and box.is_checked(), 'ใบใหม่ถูกติ๊กไว้ในตาราง Purchase Request')
    chk(len(pg.query_selector_all('tr.just-made')) == 1, 'แถวใบใหม่ถูกไฮไลต์ (class just-made)')
    chk('เลือก 1 รายการ' in pg.inner_text('#selcount'), 'ตัวนับรายการที่เลือกอัปเดตถูก')
    chk(not pg.is_disabled('#approve'), 'ปุ่ม Approve Selected กดได้แล้ว')
    chk(len(STATE["approved"]) == 0, '**ยังไม่มีการเรียก /api/approve** — ระบบไม่ approve ให้เอง (กฎเหล็กข้อ 1)')

    pg.screenshot(path='/tmp/bot_prq_tick.png', full_page=True)
    chk(not errs, 'ไม่มี JS error' + ((' → ' + ' | '.join(errs[:3])) if errs else ''))
    b.close()

srv.shutdown()
print(f'\nสรุป: ผ่าน {ok} · ไม่ผ่าน {bad}')
sys.exit(1 if bad else 0)
