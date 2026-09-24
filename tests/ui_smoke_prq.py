# smoke test หน้า UI แท็บ "🛒 PR รอเปิด" — เสิร์ฟ index.html จริง + API ปลอม
import json, threading, http.server, socketserver, urllib.parse, pathlib, sys
HERE = pathlib.Path(__file__).resolve().parent.parent / 'ui'
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8792   # เปลี่ยนพอร์ตได้ถ้าพอร์ตเดิมถูกจองค้าง
QUEUE = {"rows": [
  {"id":1,"batch":"PRQ-20260918-AB12","company":"SLC","code":"IN000001290","inv_id":"FM2-79-U01003-04",
   "name":"Ulthera Tip (Volume: 2400 SH, Depth: 3.0)","uom":"Shot","qty":188502,"cost":120,
   "reason":"ของที่มีพอใช้อีก 9 วัน (LT 15 วัน) · AI คาดเดือนหน้าใช้ 127,157 Shot (+1% เทียบเฉลี่ย 12 เดือน) · เหลือ 40,000 + PO ค้าง 0"},
  {"id":2,"batch":"PRQ-20260918-AB12","company":"Lumie","code":"IN000002188","inv_id":"FGC-00-S01034-03",
   "name":"SLC Tranexamic Acid Gel (Volume: 450ml)","uom":"g","qty":53364,"cost":8,"reason":"ของที่มีพอใช้อีก 6 วัน"}],
  "groups":[{"company":"SLC","n":1,"value":22620240,"batches":["PRQ-20260918-AB12"]},
            {"company":"Lumie","n":1,"value":426912,"batches":["PRQ-20260918-AB12"]}], "ts":"11:20"}
DRY = {"dry_run":True,"queued":2,"created":2,"failed":0,"batches":[
  {"company":"SLC","ok":True,"dry_run":True,"lines":1,"unmatched":[],"vals":{"company_id":1,"_lines_total":1}},
  {"company":"Lumie","ok":True,"dry_run":True,"lines":1,"unmatched":[{"id":2,"code":"IN000002188"}],"vals":{"company_id":9,"_lines_total":1}}]}
FIELDS = {"line_field":"product_request_line","pr_required":["company_id","employee_id","request_date"],
          "line_required":["product_id","amount_required"],
          "pr_labels":{"company_id":"บริษัท","employee_id":"ผู้ขอ","request_date":"วันที่ขอ"},
          "line_labels":{"product_id":"สินค้า","amount_required":"จำนวน"}}
META = {"user":"Veerachai","uid":2768,"odoo_url":"https://odoo.slc-group.com","companies":[1,9],"dry_run_default":False,"mail":{}}
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*a): pass
    def _j(self,o):
        b=json.dumps(o,ensure_ascii=False).encode()
        self.send_response(200); self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        p=urllib.parse.urlparse(self.path).path
        if p=='/': 
            b=(HERE/'index.html').read_bytes()
            self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b); return
        if p=='/api/meta': return self._j(META)
        if p=='/api/pending': return self._j({"po":[],"pr":[]})
        if p=='/api/pr_queue': return self._j(QUEUE)
        if p=='/api/pr_fields': return self._j(FIELDS)
        return self._j({})
    def do_POST(self):
        p=urllib.parse.urlparse(self.path).path
        n=int(self.headers.get('Content-Length') or 0); self.rfile.read(n)
        if p=='/api/pr_create': return self._j(DRY)
        return self._j({})
srv=socketserver.TCPServer(('127.0.0.1',PORT),H); srv.allow_reuse_address=True
threading.Thread(target=srv.serve_forever,daemon=True).start()

from playwright.sync_api import sync_playwright
ok=bad=0
def chk(c,m):
    global ok,bad
    if c: ok+=1; print('  ✓',m)
    else: bad+=1; print('  ✗',m)
with sync_playwright() as pw:
    b=pw.chromium.launch(); pg=b.new_page(viewport={'width':1500,'height':1000})
    errs=[]; pg.on('pageerror',lambda e:errs.append(str(e)))
    pg.on('console',lambda m: errs.append('console: '+m.text) if m.type=='error' else None)
    pg.goto(f'http://127.0.0.1:{PORT}/'); pg.wait_for_timeout(900)
    # 19/09/2026: แท็บ "🛒 PR รอเปิด" ถูกยุบมาเป็นกล่อง #sec-prq บนสุดของหน้า "รอ approve" แล้ว
    chk(pg.is_visible('#sec-prq'),'กล่อง "ใบขอซื้อที่รอเปิด" โชว์อยู่ในหน้ารอ approve')
    chk(pg.is_visible('#sec-po'),'ตาราง PO/PR ของหน้ารอ approve ยังอยู่หน้าเดียวกัน')
    chk('Ulthera' in pg.content(),'แสดงรายการจากคิว')
    chk('2 รายการ' in pg.inner_text('#prq-cnt'),'จำนวนรายการในคิวถูก')
    chk(pg.is_checked('#prq-dry'),'ค่าเริ่มต้นคือโหมดตรวจก่อน (ไม่เขียนจริง)')
    n=len(pg.query_selector_all('.prq-sel:checked')); chk(n==2,f'ติ๊กไว้ทุกแถวตั้งแต่ต้น ({n})')
    pg.click('#prq-go'); pg.wait_for_selector('#modal-bg:visible', timeout=4000)
    chk('ไม่เขียนอะไรลง Odoo' in pg.inner_text('#modal-body'),'ยืนยันบอกชัดว่าเป็นโหมดตรวจ')
    pg.click('#modal-ok'); pg.wait_for_timeout(900)
    chk('ยังไม่มีอะไรถูกเขียนลง Odoo' in pg.content(),'ผลลัพธ์บอกว่าไม่ได้เขียนจริง')
    chk('จับคู่สินค้าไม่ได้' in pg.content(),'เตือนรายการที่จับคู่สินค้าไม่ได้')
    pg.click('#modal-ok'); pg.wait_for_timeout(400)
    pg.click('#prq-fields'); pg.wait_for_timeout(900)
    chk('product_request_line' in pg.content(),'ปุ่มตรวจโครงสร้างโชว์ชื่อฟิลด์จริง')
    pg.click('#modal-ok'); pg.wait_for_timeout(300)
    pg.screenshot(path='/tmp/bot_prq.png', full_page=True)
    chk(not errs,'ไม่มี JS error'+((' → '+' | '.join(errs[:3])) if errs else ''))
    b.close()
srv.shutdown()
print(f'\nสรุป: ผ่าน {ok} · ไม่ผ่าน {bad}')
sys.exit(1 if bad else 0)
