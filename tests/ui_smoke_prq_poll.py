"""
tests/ui_smoke_prq_poll.py — แถว 🛒 จากคิว dp ในตาราง Purchase Request + เช็คคิวเองทุก 1 นาที + ✖ ยกเลิก (22/09/2026)
เจ้าของ: "ฉันกดสร้าง PR ไปแล้ว มันไม่เห็นเด้งไปหา Auto Approve เลย" — แถวอยู่ในคิว dp แล้ว แต่กล่องโหลดเฉพาะตอนเปิดหน้า/สลับแท็บ/กด ⟳
รัน: python tests\\ui_smoke_prq_poll.py [port]  (เสิร์ฟ ui/index.html + API ปลอม · Playwright clock เร่งเวลา · ไม่แตะ Odoo/dp)
"""
import json, threading, sys, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from playwright.sync_api import sync_playwright
from pathlib import Path
HTML=(Path(__file__).resolve().parent.parent/'ui'/'index.html').read_bytes()
STATE={'rows':[], 'fail':False}
class H(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def _j(self,o,code=200):
        b=json.dumps(o).encode(); self.send_response(code); self.send_header('content-type','application/json'); self.send_header('content-length',str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        p=self.path.split('?')[0]
        if p=='/': self.send_response(200); self.send_header('content-type','text/html; charset=utf-8'); self.end_headers(); self.wfile.write(HTML); return
        if p=='/api/meta': return self._j({'user':'u','uid':1,'odoo_url':'x','dry_run_default':True,'companies':[]})
        if p=='/api/pending': return self._j({'po':[],'pr':[],'so':[],'ts':'now','companies':[]})
        if p=='/api/dp/auto': return self._j({'status':'idle'})
        if p=='/api/prq_auto': return self._j({'enabled':True,'status':'idle','ts':'12:00','names':[],'n_ok':0,'n_fail':0,'poll_seconds':60})
        if p=='/api/pr_queue':
            if STATE['fail']: return self._j({'error':'ต่อเว็บ dp ไม่ได้ (test)'},400)
            rows=STATE['rows']; return self._j({'rows':rows,'groups':[{'company':'SLC','n':len(rows),'value':0,'batches':[]}] if rows else [],'ts':'12:00'})
        return self._j({})
    def do_POST(self):
        n=int(self.headers.get('content-length') or 0); body=json.loads(self.rfile.read(n) or b'{}') if n else {}
        if self.path=='/api/prq_cancel':
            STATE['cancelled']=body.get('ids',[]); STATE['rows']=[r for r in STATE['rows'] if r['id'] not in STATE['cancelled']]
            return self._j({'ok':True,'ids':STATE['cancelled']})
        return self._j({})
PORT=int(sys.argv[1]) if len(sys.argv)>1 else 8798
srv=HTTPServer(('127.0.0.1',PORT),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
ok=bad=0
def chk(c,m):
    global ok,bad
    if c: ok+=1; print('  ✓',m)
    else: bad+=1; print('  ✗',m)
with sync_playwright() as pw:
    br=pw.chromium.launch(); pg=br.new_page(); errs=[]; pg.on('pageerror',lambda e: errs.append(str(e)))
    pg.clock.install()
    pg.goto(f'http://127.0.0.1:{PORT}/'); pg.wait_for_timeout(800)
    chk(pg.locator('tr.qrow').count()==0 and pg.locator('#pr-qbar').evaluate('e=>getComputedStyle(e).display')=='none','คิวว่าง → ไม่มีแถว 🛒 และไม่มีแถบปุ่ม')
    chk(not pg.title().startswith('('),'title ไม่มีตัวนับ')
    STATE['rows']=[{'id':7,'batch':'PRQ-1','company':'SLC','code':'FGP-83','name':'PLANITI','qty':1,'uom':'Unit','reason':'[หน้า SKU] สั่ง 1','cost':5000,'status':'queued'}]
    pg.clock.run_for(61000); pg.wait_for_timeout(800)
    chk(pg.locator('#tbl-pr tr.qrow').count()==1 and pg.locator('#pr-qbar').evaluate('e=>getComputedStyle(e).display')!='none','ผ่านไป 60 วิ มีของใหม่ → แถว 🛒 โผล่ในตาราง Purchase Request + แถบปุ่ม')
    chk('มีรายการใหม่จาก dp 1' in pg.inner_text('#prq-new'),'ป้าย 🆕 มีรายการใหม่ 1')
    chk(pg.title().startswith('(1) '),'title ขึ้น (1)')
    chk('PLANITI' in pg.inner_text('#tbl-pr tr.qrow') and 'รอเปิดใบ' in pg.inner_text('#tbl-pr tr.qrow') and '[หน้า SKU]' in pg.inner_text('#tbl-pr tr.qrow'),'แถว 🛒 มีชื่อ/สถานะ/เหตุผล')
    chk('แถวสีฟ้า' in pg.inner_text('#prq-auto') and 'รอบอทเปิดใบ' in pg.inner_text('tr.qrow'),'บรรทัดอธิบายแถว 🛒 + สถานะ "รอบอทเปิดใบ" เมื่อโหมดอัตโนมัติเปิด')
    # ✖ ยกเลิกรายการ (22/09/2026)
    chk(pg.locator('#prq-cancel').count()==1 and pg.locator('.qx').count()==1 and pg.locator('.qgo').count()==1,'มีปุ่ม ✖ ยกเลิกที่ติ๊ก + ✖/🛒 รายแถว')
    pg.click('.qx'); pg.wait_for_timeout(300)
    chk(pg.locator('#modal-bg').evaluate('e=>getComputedStyle(e).display')=='flex' and 'ไม่มีอะไรเกิดขึ้นใน Odoo' in pg.inner_text('#modal-bg'),'กดแล้วถามยืนยันก่อน + บอกว่าไม่แตะ Odoo')
    pg.click('#modal-cancel'); pg.wait_for_timeout(200)
    chk(STATE.get('cancelled') is None,'กดยกเลิกในกล่องยืนยัน → ไม่ยิง API')
    pg.click('.qx'); pg.wait_for_timeout(300); pg.click('#modal-ok'); pg.wait_for_timeout(800)
    chk(STATE.get('cancelled')==[7],'ยืนยัน → POST /api/prq_cancel ids [7]')
    chk(pg.locator('tr.qrow').count()==0,'ยกเลิกแล้วคิวว่าง → แถว 🛒 หาย')
    STATE['fail']=True; pg.clock.run_for(61000); pg.wait_for_timeout(800)
    chk('ไม่สำเร็จ' in pg.inner_text('#prq-err') and 'dp.pin' in pg.inner_text('#prq-err'),'โหลดไม่สำเร็จ → บอกสาเหตุใต้หัวตาราง (ไม่ซ่อนเงียบ)')
    STATE['fail']=False; STATE['rows']=[]; pg.clock.run_for(61000); pg.wait_for_timeout(800)
    chk(pg.locator('tr.qrow').count()==0 and not pg.title().startswith('('),'คิวว่างอีกครั้ง → ไม่มีแถว + title กลับ')
    chk(not errs,f'ไม่มี JS error {errs[:2]}')
    br.close()
print(f'ผ่าน {ok} · ตก {bad}'); sys.exit(1 if bad else 0)
