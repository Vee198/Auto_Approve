#!/usr/bin/env node
/**
 * Dashboard รวม (แท็บ 📦 PO ค้างรับ | ⏳ วันหมดอายุ) — Node.js ไม่ใช้แพ็กเกจเสริม · 4/11/2026 รอบ 8
 * HTML ไฟล์เดียว ข้อมูลฝังในไฟล์ ไม่โหลดอะไรจากอินเทอร์เน็ต — แนบอีเมลรวมจากแท็บ PO ค้างรับ
 *   node build_dashboard.js <input.json> <output.html>
 * input.json = {generated, po:{scope, rows:[...]}, ex:{scope, warn_days, buckets, cats, kinds, rows:[...]}}
 * เรียกจาก Python: odoo/po_dashboard.py → build_combined_dashboard()
 * ส่วนหมดอายุ = cross-filter: คลิกแท่ง/ชั้นหมวดในแท่ง/legend/ช่อง heat map/การ์ดที่เก็บ/location → ทุกภาพและตารางเปลี่ยนตาม
 */
'use strict';
const fs = require('fs');

const PO_BUCKETS = [
  { label: 'ยังไม่ถึงกำหนด', color: '#16a34a', lo: null, hi: null, future: true },
  { label: 'เกิน 1–30 วัน', color: '#f59e0b', lo: 1, hi: 30 },
  { label: 'เกิน 31–60 วัน', color: '#ea580c', lo: 31, hi: 60 },
  { label: 'เกิน 61–90 วัน', color: '#dc2626', lo: 61, hi: 90 },
  { label: 'เกิน 91–180 วัน', color: '#b91c1c', lo: 91, hi: 180 },
  { label: 'เกิน 180 วันขึ้นไป', color: '#7f1d1d', lo: 181, hi: null },
  { label: 'ไม่มีวันนัด', color: '#9ca3af', none: true },
];
function poBucket(d) {
  if (d == null) return 6;
  if (d >= 0) return 0;
  const a = -d;
  for (let i = 1; i <= 5; i++) { const b = PO_BUCKETS[i]; if (a >= b.lo && (b.hi == null || a <= b.hi)) return i; }
  return 5;
}

function build(data) {
  const po = (data.po && data.po.rows || []).map(r => {
    const d = r.days == null ? null : Number(r.days);
    return { po: r.po || '', co: r.company || '', v: r.partner || '-', p: r.product || '', c: r.code || '',
      cg: r.category || 'OTHER', cl: r.category_label || '', q: Number(r.qty) || 0, val: Number(r.value) || 0, d,
      od: r.order_date || '', eta: r.eta || '', b: poBucket(d), ns: r.note_status_label || '', nt: r.note || '' };
  });
  const ex = (data.ex && data.ex.rows || []).map(r => ({
    p: r.product || '', pc: r.product_code || r.code || '', cg: r.category || 'OTHER', w: !!r.warranty,
    lot: r.lot || '', loc: r.location || '-', k: r.loc_kind || 'branch', co: r.company || '',
    q: Number(r.qty) || 0, u: r.uom || '', exp: r.exp || '', d: r.days == null ? null : Number(r.days),
    st: r.status || 'ok', val: Number(r.value) || 0, hc: r.cost_unit ? 1 : 0 }));
  const ff = data.ff || null;
  const payload = { generated: data.generated || '', po: Object.assign({}, data.po || {}, { rows: po, buckets: PO_BUCKETS }),
    ex: Object.assign({}, data.ex || {}, { rows: ex }), ff };
  const json = JSON.stringify(payload).replace(/</g, '\\u003c').replace(new RegExp('[\\u2028\\u2029]', 'g'), ' ');
  return TEMPLATE.replace('/*__DATA__*/null', () => json);
}

const TEMPLATE = `<!doctype html>
<html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PO ค้างรับ · วันหมดอายุ · FIFO — Dashboard</title>
<style>
:root{--bg:#f6f7f9;--panel:#fff;--line:#e5e7eb;--text:#111827;--muted:#6b7280;--bad:#dc2626;--warn:#d97706;--good:#16a34a;--hover:#f3f4f6;--war:#6d28d9;--acc:#1d4ed8;--sel:#1d4ed8}
@media (prefers-color-scheme:dark){:root{--bg:#0f1115;--panel:#181b21;--line:#2a2f38;--text:#e5e7eb;--muted:#9ca3af;--bad:#f87171;--warn:#fbbf24;--good:#4ade80;--hover:#20242c;--war:#a78bfa;--acc:#60a5fa;--sel:#60a5fa}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.45 "Segoe UI",Tahoma,sans-serif}
header{padding:14px 20px 0;border-bottom:1px solid var(--line);background:var(--panel);position:sticky;top:0;z-index:5}
.top{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap}h1{margin:0;font-size:18px}
.asof{text-align:right;font-size:13px;color:var(--muted)}.asof b{color:var(--text);font-size:14px}
.sub{color:var(--muted);font-size:12px}
.tabs{display:flex;gap:4px;margin-top:10px}.tabs button{border:1px solid var(--line);border-bottom:none;border-radius:8px 8px 0 0;background:var(--bg);padding:8px 16px;font-weight:600;cursor:pointer;color:var(--muted)}
.tabs button.on{background:var(--panel);color:var(--text);box-shadow:inset 0 3px 0 var(--acc)}
main{padding:16px 20px;max-width:1300px;margin:0 auto}section{display:none}section.on{display:block}
.tiles{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:14px}.tile{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:10px 16px;min-width:180px;cursor:pointer}
.tile:hover{background:var(--hover)}.tile.sel{outline:2px solid var(--sel)}.tile .big{display:block;font-size:22px;font-weight:700}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px;margin-bottom:14px}.card h2{margin:0 0 8px;font-size:14px}
.chart{display:flex;align-items:flex-end;gap:14px;height:220px;border-bottom:1px solid var(--muted);padding:6px 10px 0}
.col{flex:1;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;height:100%;cursor:pointer;border-radius:4px}
.col:hover{background:var(--hover)}.col.on{background:var(--hover);outline:2px solid var(--sel)}.col.dim{opacity:.35}
.col .n{font-size:12px;font-weight:700}.bar{width:56%;max-width:80px;border-radius:3px 3px 0 0}
.grp{flex:1;display:flex;align-items:flex-end;justify-content:center;gap:3px;height:100%;border-radius:4px;padding:0 4px}.grp.on{background:var(--hover);outline:2px solid var(--sel)}.grp.dim{opacity:.35}
.gb{flex:1;max-width:46px;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;height:100%;cursor:pointer}
.gb .lbl{font-size:10px;font-weight:700;white-space:nowrap;margin-bottom:2px}.gb .b{width:100%;border-radius:3px 3px 0 0}.gb:hover .b{filter:brightness(1.15)}.gb.sel .b{outline:2px solid var(--text)}.gb.dim{opacity:.3}
.labs{display:flex;gap:14px;padding:0 10px}.labs div{flex:1;text-align:center;font-size:11px;color:var(--muted);padding-top:4px;cursor:pointer}
.legend{font-size:12px;margin-top:8px}.legend span{margin-right:12px;white-space:nowrap;cursor:pointer}.legend i{display:inline-block;width:10px;height:10px;margin-right:4px}.legend span.sel{font-weight:700;text-decoration:underline}
table{border-collapse:collapse;width:100%}th,td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{font-size:12px;color:var(--muted);position:sticky;top:0;background:var(--panel);cursor:pointer;user-select:none;z-index:1}.num{text-align:right;white-space:nowrap}
.row{cursor:pointer}.row:hover{background:var(--hover)}.row.sel{background:var(--hover);box-shadow:inset 3px 0 0 var(--sel)}
.kh td{background:var(--hover)}.bad{color:var(--bad);font-weight:700}.warn{color:var(--warn);font-weight:700}.good{color:var(--good);font-weight:700}.war{color:var(--war)}
.tag{display:inline-block;padding:0 6px;border-radius:8px;font-size:11px;background:var(--hover)}
input,select,button{background:var(--panel);color:var(--text);border:1px solid var(--line);border-radius:6px;padding:6px 8px;font:inherit}button{cursor:pointer}
.bar-row{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:8px}.scroll{max-height:620px;overflow:auto}
.chips{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin:-4px 0 12px;min-height:22px}.chip{background:var(--acc);color:#fff;border-radius:12px;padding:2px 10px;font-size:12px;cursor:pointer}
.hm td,.hm th{text-align:center;padding:4px 6px;font-size:12px;border:1px solid var(--line)}.hm th.l,.hm td.l{text-align:left;white-space:nowrap}
.hm td.c{cursor:pointer;min-width:62px}.hm td.c:hover{outline:2px solid var(--text)}.hm td.sel{outline:3px solid var(--sel)}
.act{font-size:12px;color:var(--muted);font-weight:400}.hb{height:14px;border-radius:3px;display:inline-block;vertical-align:middle}
</style></head><body>
<header><div class="top"><h1>📊 PO ค้างรับ · วันหมดอายุ · FIFO</h1><div class="asof" id="asof"></div></div>
<div class="tabs"><button data-t="po" class="on">📦 PO ค้างรับ</button><button data-t="ex">⏳ วันหมดอายุ</button><button data-t="ff">🔄 FIFO Analysis</button></div></header>
<main>
<section id="s-po" class="on">
  <div class="chips" id="p-chips"></div>
  <div class="tiles" id="p-tiles"></div>
  <div class="card"><h2>มูลค่า PO ค้างรับ (฿) แยกตามช่วงอายุ <span class="sub">— คลิกแท่ง = กรอง</span></h2><div id="p-ch-v"></div></div>
  <div class="card"><h2>จำนวน PO ค้างรับ แยกตามช่วงอายุ</h2><div id="p-ch-n"></div></div>
  <div class="card"><h2>Vendor — คลิกเพื่อยืด/หุบดู PO</h2><div class="bar-row"><select id="p-vsort"><option value="over">เรียงตามมูลค่าที่เกินกำหนด</option><option value="all">เรียงตามมูลค่าทั้งหมด</option><option value="po">เรียงตามจำนวน PO</option></select><span class="sub" id="p-vinfo"></span></div>
    <div class="scroll" style="max-height:480px"><table id="p-vt"></table></div></div>
  <div class="card"><h2>รายละเอียดรายบรรทัด</h2><div class="bar-row"><input id="p-q" placeholder="ค้นหา PO / vendor / สินค้า / รหัส" size="34"><select id="p-co"></select><select id="p-cat"></select><span class="sub" id="p-cnt"></span></div>
    <div class="scroll"><table id="p-dt"></table></div></div>
</section>
<section id="s-ex">
  <div class="chips" id="x-chips"></div>
  <div class="tiles" id="x-tiles"></div>
  <div class="card"><h2>จำนวน lot ที่หมดอายุ แยกตามช่วงที่หมดมาแล้ว × หมวด <span class="sub">— คลิกแท่ง = กรองช่วง+หมวด · คลิกชื่อช่วง = กรองช่วง</span></h2><div id="x-ch-n"></div></div>
  <div class="card"><h2>มูลค่าของหมดอายุ (฿) แยกตามช่วงที่หมดมาแล้ว × หมวด</h2><div id="x-ch-v"></div></div>
  <div class="card"><h2>Heat map: Location × หมวด (จำนวน lot) <span class="sub">— สีเข้ม = lot เยอะ · คลิกช่อง = กรอง</span></h2><div class="sub" id="x-hminfo" style="margin-bottom:6px"></div><div class="scroll" style="max-height:520px" id="x-heat"></div></div>
  <div class="card"><h2>Lot ไหนหมดอายุ · เป็นสินค้าอะไร · อยู่ที่ไหน → ควรทำอะไร <span class="sub">— คลิกแถว Lot เพื่อดูยอดคงเหลือแยกตาม Location</span></h2>
    <div class="bar-row"><input id="x-q" placeholder="ค้นหา lot / สินค้า / รหัส / location" size="34">
    <select id="x-st"><option value="expired">หมดอายุแล้ว (ไม่รวม TIP)</option><option value="soon">ใกล้หมดอายุ</option><option value="watch">เฝ้าระวัง</option><option value="ok">ปกติ (ยังไม่ใกล้หมด)</option><option value="war">สินค้า TIP (Warranty Expire)</option><option value="">ทุกสถานะ (ทุก lot)</option></select>
    <button id="x-all">ยืดทั้งหมด</button><span class="sub" id="x-cnt"></span></div>
    <div class="scroll"><table id="x-dt"></table></div></div>
  <div class="sub">1 lot = สินค้า × lot × ที่เก็บ (หน่วยนับปนกันจึงไม่บวกชิ้น) · มูลค่า = คงเหลือ × ต้นทุน/หน่วย · กราฟ/heat map นับเฉพาะของหมดอายุที่ไม่ใช่สินค้า TIP (TIP = วันหมดประกัน)</div>
</section>
<section id="s-ff">
  <div class="bar-row"><label style="cursor:pointer"><input type="checkbox" id="f-virt"> รวม Virtual Location <span class="sub">(ปลายทาง "Virtual Locations/…" เช่น ปรับยอดตรวจนับ Inventory adjustment, Scrap — ไม่ใช่การหยิบไปใช้ ค่าเริ่มต้นจึงไม่นับ)</span></label></div>
  <div class="chips" id="f-chips"></div>
  <div class="tiles" id="f-tiles"></div>
  <div class="card"><h2>% หยิบถูก (FEFO) ราย location <span class="sub">— เรียงตามจำนวนครั้งที่หยิบผิด · คลิกแถว = กรอง</span></h2><div class="scroll" style="max-height:520px" id="f-loc"></div></div>
  <div class="card"><h2>สินค้าที่หยิบผิดบ่อยสุด <span class="sub">— คลิก = กรอง</span></h2><div class="scroll" style="max-height:420px" id="f-prod"></div></div>
  <div class="card"><h2>รายการหยิบผิด — หยิบ lot ที่หมดช้ากว่า ทั้งที่มี lot ที่หมดก่อนอยู่ในที่เดียวกัน</h2><div class="bar-row"><input id="f-q" placeholder="ค้นหา สินค้า / lot / location / เลขเอกสาร" size="34"><span class="sub" id="f-cnt"></span></div><div class="scroll"><table id="f-dt"></table></div></div>
  <div class="sub" id="f-note"></div>
</section>
</main>
<script>
const D=/*__DATA__*/null;
const $=s=>document.querySelector(s),esc=x=>String(x==null?'':x).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const baht=v=>Number(v||0).toLocaleString('th-TH',{maximumFractionDigits:0}),num=v=>Math.round(v).toLocaleString();
const short=v=>v>=1e6?(v/1e6).toFixed(v>=1e7?0:1)+'M':v>=1e3?Math.round(v/1e3)+'K':String(Math.round(v));
$('#asof').innerHTML='ข้อมูล ณ <b>'+esc(D.generated)+'</b>';
$('#asof').title='PO: '+(D.po.scope||'-')+' · วันหมดอายุ: '+(D.ex.scope||'-')+' · ข้อมูลฝังในไฟล์นี้ (ไม่ต้องใช้อินเทอร์เน็ต)';
document.querySelectorAll('.tabs button').forEach(b=>b.onclick=()=>{document.querySelectorAll('.tabs button').forEach(x=>x.classList.toggle('on',x===b));
  document.querySelectorAll('section').forEach(s=>s.classList.toggle('on',s.id==='s-'+b.dataset.t));});
/* ---------- เรียงได้ทุกตาราง (รอบ 16): คลิกหัวคอลัมน์ = เรียง · คลิกซ้ำ = สลับ ▲/▼ · ว่าง/ไม่มีค่า อยู่ท้ายเสมอ ---------- */
const SO={};
function th(id,k,label,cls,desc){const s=SO[id],on=s&&s.k===k;return '<th data-s="'+id+'" data-k="'+k+'"'+(desc?' data-d="-1"':'')+(cls?' class="'+cls+'"':'')+' title="คลิกเพื่อเรียง">'+label+(on?(s.d>0?' ▲':' ▼'):'')+'</th>';}
function ord(id,arr,get){const s=SO[id],g=s&&get[s.k];if(!g)return arr;
  return arr.slice().sort((a,b)=>{const x=g(a),y=g(b),nx=x==null||x==='',ny=y==null||y==='';if(nx||ny)return nx-ny;
    return (typeof x==='number'&&typeof y==='number'?x-y:String(x).localeCompare(String(y),'th',{numeric:true}))*s.d;});}
document.addEventListener('click',e=>{const t=e.target.closest&&e.target.closest('th[data-s]');if(!t)return;const id=t.dataset.s,k=t.dataset.k,s=SO[id];
  SO[id]=s&&s.k===k?{k:k,d:-s.d}:{k:k,d:t.dataset.d?-1:1};({p:pRender,x:xRender,f:fRender})[id[0]]();});
const PQG={po:q=>q.po,co:q=>q.co,items:q=>q.items[0],val:q=>q.val,d:q=>q.d==null?null:-q.d},STR={expired:0,soon:1,watch:2,ok:3};
function chips(el,list,onX,onAll,hint){el.innerHTML=list.length?'<span class="sub">กรองอยู่:</span>'+list.map(c=>'<span class="chip" data-k="'+c[0]+'">'+esc(c[1])+' ✕</span>').join('')+'<span class="chip" data-k="*" style="background:var(--muted)">ล้างทั้งหมด</span>':'<span class="sub">'+hint+'</span>';
  el.querySelectorAll('.chip').forEach(c=>c.onclick=()=>c.dataset.k==='*'?onAll():onX(c.dataset.k));}
function tile(t,big,sub,style,key,sel){return '<div class="tile'+(sel?' sel':'')+'" data-k="'+key+'"><span class="sub">'+t+'</span><span class="big" style="'+(style||'')+'">'+big+'</span><span class="sub">'+sub+'</span></div>';}
function bars(el,items,sel,f,onClick){const mx=Math.max(...items.map(i=>i.v),1),H=170;
  el.innerHTML='<div class="chart">'+items.map((i,k)=>'<div class="col'+(sel.includes(k)?' on':sel.length?' dim':'')+'" data-i="'+k+'" title="'+esc(i.label)+': '+f(i.v)+'"><div class="n">'+f(i.v)+'</div><div class="bar" style="height:'+(i.v>0?Math.max(2,Math.round(H*i.v/mx)):0)+'px;background:'+i.color+'"></div></div>').join('')+
  '</div><div class="labs">'+items.map(i=>'<div>'+esc(i.label)+'</div>').join('')+'</div>';
  el.querySelectorAll('.col').forEach(c=>c.onclick=()=>onClick(+c.dataset.i));}

/* ---------------- 📦 PO ค้างรับ ---------------- */
const P=D.po,PF={b:-1,card:''};let pOpen=new Set(),pKey='d',pDir=1;
const nPO=rs=>new Set(rs.map(r=>r.po)).size;
const pCard={late:r=>r.d!=null&&r.d<0,o90:r=>r.d!=null&&r.d<-90,ok:r=>r.d==null||r.d>=0};
const pCardLbl={late:'เกินกำหนดแล้ว',o90:'เกิน 90 วัน',ok:'ยังไม่ถึงกำหนด/ไม่มีวันนัด'};
function pBase(skipB){return P.rows.filter(r=>(skipB||PF.b<0||r.b===PF.b)&&(!PF.card||pCard[PF.card](r))&&($('#p-co').value===''||r.co===$('#p-co').value)&&($('#p-cat').value===''||r.cg===$('#p-cat').value));}
function pTileBase(){return P.rows.filter(r=>(PF.b<0||r.b===PF.b)&&($('#p-co').value===''||r.co===$('#p-co').value)&&($('#p-cat').value===''||r.cg===$('#p-cat').value));}
function pRender(){
  const co=$('#p-co'),cat=$('#p-cat');
  if(!co.options.length){co.innerHTML='<option value="">ทุกบริษัท</option>'+[...new Set(P.rows.map(r=>r.co))].sort().map(c=>'<option>'+esc(c)+'</option>').join('');
    const cl={};P.rows.forEach(r=>cl[r.cg]=r.cl||r.cg);cat.innerHTML='<option value="">ทุกหมวด</option>'+Object.keys(cl).sort().map(k=>'<option value="'+esc(k)+'">'+esc(cl[k])+'</option>').join('');}
  const ch=[];if(PF.card)ch.push(['card',pCardLbl[PF.card]]);if(PF.b>=0)ch.push(['b',P.buckets[PF.b].label]);if(co.value)ch.push(['co',co.value]);if(cat.value)ch.push(['cat',cat.value]);
  chips($('#p-chips'),ch,k=>{if(k==='b')PF.b=-1;else if(k==='card')PF.card='';else $('#p-'+k).value='';pRender();},()=>{PF.b=-1;PF.card='';co.value='';cat.value='';$('#p-q').value='';pRender();},'คลิกการ์ด / แท่งกราฟ เพื่อกรอง — ทุกส่วนในแท็บนี้เปลี่ยนตาม');
  const tb=pTileBase(),sm=rs=>baht(rs.reduce((a,r)=>a+r.val,0))+' ฿';
  const late=tb.filter(pCard.late),o90=tb.filter(pCard.o90),okr=tb.filter(pCard.ok);
  $('#p-tiles').innerHTML=tile('มูลค่าค้างรับทั้งหมด',sm(tb),nPO(tb)+' PO','','',!PF.card)+tile('ยังไม่ถึงกำหนด / ไม่มีวันนัด',sm(okr),nPO(okr)+' PO','color:var(--good)','ok',PF.card==='ok')+
    tile('เกินกำหนดแล้ว',sm(late),nPO(late)+' PO','color:var(--bad)','late',PF.card==='late')+tile('เกิน 90 วัน',sm(o90),nPO(o90)+' PO — น่าจะต้องตามจัดซื้อ','color:var(--bad)','o90',PF.card==='o90');
  document.querySelectorAll('#p-tiles .tile').forEach(t=>t.onclick=()=>{const k=t.dataset.k;PF.card=PF.card===k?'':k;pRender();});
  const all=pBase(true);
  const it=P.buckets.map((b,i)=>{const rs=all.filter(r=>r.b===i);return{label:b.label,color:b.color,v:rs.reduce((a,r)=>a+r.val,0),n:nPO(rs)}});
  const click=i=>{PF.b=PF.b===i?-1:i;pRender();},sel=PF.b>=0?[PF.b]:[];
  bars($('#p-ch-v'),it,sel,baht,click);bars($('#p-ch-n'),it.map(i=>Object.assign({},i,{v:i.n})),sel,num,click);
  const rs=pBase(false),vm={};
  rs.forEach(r=>{const o=vm[r.v]=vm[r.v]||{v:r.v,all:0,over:0,pos:{}};o.all+=r.val;if(r.d!=null&&r.d<0)o.over+=r.val;
    const q=o.pos[r.po]=o.pos[r.po]||{po:r.po,co:r.co,val:0,d:null,items:[]};q.val+=r.val;if(r.d!=null&&(q.d==null||r.d<q.d))q.d=r.d;q.items.push(r.p);});
  const sk=$('#p-vsort').value,vs0=Object.values(vm).sort((a,b)=>sk==='all'?b.all-a.all:sk==='po'?Object.keys(b.pos).length-Object.keys(a.pos).length:b.over-a.over);
  const vs=ord('pv',vs0,{v:o=>o.v,n:o=>Object.keys(o.pos).length,over:o=>o.over,all:o=>o.all});$('#p-vinfo').textContent=vs.length+' vendor';
  $('#p-vt').innerHTML='<thead><tr>'+th('pv','v','Vendor')+th('pv','n','PO','num',1)+th('pv','over','เกินกำหนด (฿)','num',1)+th('pv','all','มูลค่าทั้งหมด (฿)','num',1)+'</tr></thead><tbody>'+vs.map(o=>{const op=pOpen.has(o.v),ps=ord('pq',Object.values(o.pos).sort((a,b)=>(a.d==null)-(b.d==null)||a.d-b.d),PQG);
    return '<tr class="row" data-v="'+esc(o.v)+'"><td>'+(op?'▾':'▸')+' '+esc(o.v)+'</td><td class="num">'+ps.length+'</td><td class="num'+(o.over?' bad':'')+'">'+baht(o.over)+'</td><td class="num">'+baht(o.all)+'</td></tr>'+
    (op?'<tr><td colspan="4"><table><thead><tr>'+th('pq','po','เลข PO')+th('pq','co','บริษัท')+th('pq','items','สินค้า')+th('pq','val','มูลค่า (฿)','num',1)+th('pq','d','เกินกำหนด (วัน)','num',1)+'</tr></thead><tbody>'+ps.map(q=>'<tr><td>'+esc(q.po)+'</td><td>'+esc(q.co)+'</td><td>'+esc(q.items.slice(0,3).join(', '))+(q.items.length>3?' … +'+(q.items.length-3):'')+'</td><td class="num">'+baht(q.val)+'</td><td class="num'+(q.d!=null&&q.d<0?' bad':'')+'">'+(q.d==null?'-':q.d<0?-q.d:0)+'</td></tr>').join('')+'</tbody></table></td></tr>':'');}).join('')+'</tbody>';
  document.querySelectorAll('#p-vt .row').forEach(tr=>tr.onclick=()=>{const k=tr.dataset.v;pOpen.has(k)?pOpen.delete(k):pOpen.add(k);pRender();});
  const t=$('#p-q').value.trim().toLowerCase();let dr=rs.filter(r=>!t||[r.po,r.v,r.p,r.c,r.co,r.nt].join(' ').toLowerCase().includes(t));
  dr.sort((a,b)=>{const x=a[pKey],y=b[pKey];return (x==null)-(y==null)||(x>y?1:x<y?-1:0)*pDir;});$('#p-cnt').textContent=dr.length+' รายการ';
  const cols=[['po','เลข PO'],['co','บริษัท'],['v','Vendor'],['p','สินค้า'],['c','รหัส'],['cg','หมวด'],['q','ค้างรับ'],['val','มูลค่า (฿)'],['od','วันที่สั่ง'],['eta','คาดว่าของเข้า'],['d','เกินกำหนด (วัน)'],['nt','สถานะทีม / Comment']];
  $('#p-dt').innerHTML='<thead><tr>'+cols.map(c=>'<th data-k="'+c[0]+'">'+c[1]+(pKey===c[0]?(pDir>0?' ▲':' ▼'):'')+'</th>').join('')+'</tr></thead><tbody>'+dr.slice(0,1500).map(r=>'<tr><td>'+esc(r.po)+'</td><td>'+esc(r.co)+'</td><td>'+esc(r.v)+'</td><td>'+esc(r.p)+'</td><td>'+esc(r.c)+'</td><td title="'+esc(r.cl)+'">'+esc(r.cg)+'</td><td class="num">'+r.q+'</td><td class="num">'+baht(r.val)+'</td><td>'+esc(r.od)+'</td><td>'+esc(r.eta||'-')+'</td><td class="num'+(r.d!=null&&r.d<-3?' bad':'')+'">'+(r.d==null?'-':r.d<0?-r.d:0)+'</td><td>'+(r.ns&&r.ns!=='ปกติ'?'<span class="tag">'+esc(r.ns)+'</span> ':'')+esc(r.nt)+'</td></tr>').join('')+'</tbody>';
  document.querySelectorAll('#p-dt th').forEach(th=>th.onclick=()=>{const k=th.dataset.k;if(pKey===k)pDir=-pDir;else{pKey=k;pDir=1;}pRender();});
}
$('#p-q').oninput=pRender;$('#p-vsort').onchange=pRender;$('#p-co').onchange=pRender;$('#p-cat').onchange=pRender;

/* ---------------- ⏳ วันหมดอายุ (cross-filter) ---------------- */
const X=D.ex,CAT={},KIND={};(X.cats||[]).forEach(c=>CAT[c.key]=c);(X.kinds||[]).forEach(k=>KIND[k.key]=k);
const ST={expired:'หมดอายุแล้ว',soon:'ใกล้หมดอายุ',watch:'เฝ้าระวัง',ok:'ปกติ'},STW={expired:'หมดประกัน',soon:'ใกล้หมดประกัน',watch:'เฝ้าระวัง (ประกัน)',ok:'ปกติ'};
const xb=d=>{if(d==null||d>=0)return -1;const a=-d;for(let i=0;i<X.buckets.length;i++){const b=X.buckets[i];if(a>=b.lo&&(b.hi==null||a<=b.hi))return i;}return X.buckets.length-1;};
X.rows.forEach(r=>r.b=r.st==='expired'&&!r.w?xb(r.d):-1);
const F={b:-1,cat:'',kind:'',loc:''};let xOpen=new Set(),xAll=false;
const EXP=X.rows.filter(r=>r.b>=0);
function xf(skip){return EXP.filter(r=>(skip==='b'||F.b<0||r.b===F.b)&&(skip==='cat'||!F.cat||r.cg===F.cat)&&(skip==='kind'||!F.kind||r.k===F.kind)&&(skip==='loc'||!F.loc||r.loc===F.loc));}
function setF(k,v){F[k]=F[k]===v?(k==='b'?-1:''):v;if(k==='loc'&&F.loc)xOpen.add(F.loc);xRender();}
function grouped(el,metric,f){  // แท่งเรียงข้างกัน: กลุ่ม = ช่วงอายุ · แท่งในกลุ่ม = หมวด · มี data label
  const rs=xf('b').filter(r=>true),rs2=EXP.filter(r=>(!F.kind||r.k===F.kind)&&(!F.loc||r.loc===F.loc)),cats=(X.cats||[]).filter(c=>rs2.some(r=>r.cg===c.key));
  const m=r=>metric==='v'?r.val:1,val=(i,c)=>rs2.filter(r=>r.b===i&&r.cg===c).reduce((a,r)=>a+m(r),0);
  let mx=1;X.buckets.forEach((_,i)=>cats.forEach(c=>mx=Math.max(mx,val(i,c.key))));const H=175;
  el.innerHTML='<div class="chart">'+X.buckets.map((b,i)=>'<div class="grp'+(F.b===i&&!F.cat?' on':F.b>=0&&F.b!==i?' dim':'')+'">'+cats.map(c=>{const v=val(i,c.key),s=F.b===i&&F.cat===c.key,dim=(F.cat&&F.cat!==c.key);
      return '<div class="gb'+(s?' sel':'')+(dim?' dim':'')+'" data-i="'+i+'" data-c="'+c.key+'" title="'+esc(b.label)+' · '+esc(c.label)+': '+f(v)+'"><div class="lbl">'+(v>0?(metric==='v'?short(v):num(v)):'')+'</div><div class="b" style="height:'+(v>0?Math.max(2,Math.round(H*v/mx)):0)+'px;background:'+c.color+'"></div></div>';}).join('')+'</div>').join('')+
    '</div><div class="labs">'+X.buckets.map((b,i)=>{const tot=cats.reduce((a,c)=>a+val(i,c.key),0);return '<div data-i="'+i+'" title="คลิก = กรองช่วงนี้"><b>'+esc(b.label)+'</b><br>รวม '+f(tot)+'</div>';}).join('')+'</div><div class="legend">'+
    cats.map(c=>'<span data-c="'+c.key+'" class="'+(F.cat===c.key?'sel':'')+'"><i style="background:'+c.color+'"></i>'+esc(c.label)+'</span>').join('')+'</div>';
  el.querySelectorAll('.gb').forEach(g=>g.onclick=()=>{const i=+g.dataset.i,c=g.dataset.c;if(F.b===i&&F.cat===c){F.b=-1;F.cat='';}else{F.b=i;F.cat=c;}xRender();});
  el.querySelectorAll('.labs div').forEach(d=>d.onclick=()=>{const i=+d.dataset.i;F.cat='';F.b=F.b===i?-1:i;xRender();});
  el.querySelectorAll('.legend span').forEach(s=>s.onclick=()=>setF('cat',s.dataset.c));
}
function heat(){
  const base=EXP.filter(r=>(F.b<0||r.b===F.b)&&(!F.kind||r.k===F.kind));
  const cats=(X.cats||[]).filter(c=>base.some(r=>r.cg===c.key)),cell={},lt={};
  base.forEach(r=>{const k=r.loc+'|'+r.cg;cell[k]=(cell[k]||0)+1;const t=lt[r.loc]=lt[r.loc]||{n:0,v:0,k:r.k};t.n++;t.v+=r.val;});
  const hg={l:l=>l,k:l=>(KIND[lt[l].k]||{}).label||'',n:l=>lt[l].n,v:l=>lt[l].v};cats.forEach(c=>hg['c:'+c.key]=l=>cell[l+'|'+c.key]||0);
  const locs=ord('xh',Object.keys(lt).sort((a,b)=>lt[b].n-lt[a].n||lt[b].v-lt[a].v),hg),mx=Math.max(1,...Object.values(cell));
  $('#x-hminfo').textContent=locs.length+' location × '+cats.length+' หมวด';
  if(!locs.length){$('#x-heat').innerHTML='<div class="sub">ไม่มีข้อมูลในตัวกรองนี้</div>';return;}
  const col=v=>{const a=0.12+0.88*Math.sqrt(v/mx);return 'background:rgba(220,38,38,'+a.toFixed(2)+');color:'+(a>0.55?'#fff':'inherit');};
  $('#x-heat').innerHTML='<table class="hm"><thead><tr>'+th('xh','l','Location','l')+th('xh','k','ที่เก็บ','l')+cats.map(c=>th('xh','c:'+c.key,'<span style="color:'+c.color+'">■</span> '+c.key,'',1)).join('')+th('xh','n','รวม lot','',1)+th('xh','v','รวม ฿','',1)+'</tr></thead><tbody>'+
    locs.map(l=>'<tr><td class="l'+(F.loc===l?' sel':'')+'" style="cursor:pointer" data-l="'+esc(l)+'">'+esc(l)+'</td><td class="l sub">'+esc((KIND[lt[l].k]||{}).label||'')+'</td>'+cats.map(c=>{const n=cell[l+'|'+c.key];
      return '<td class="'+(n?'c':'e')+(F.loc===l&&F.cat===c.key?' sel':'')+'" data-l="'+esc(l)+'" data-c="'+c.key+'" style="'+(n?col(n):'')+'" title="'+esc(l)+' · '+esc(c.label)+(n?': '+n+' lot':'')+'">'+(n||'')+'</td>';}).join('')+
      '<td class="num">'+lt[l].n+'</td><td class="num">'+baht(lt[l].v)+'</td></tr>').join('')+'</tbody></table>';
  document.querySelectorAll('#x-heat td.c').forEach(td=>td.onclick=()=>{const l=td.dataset.l,c=td.dataset.c;if(F.loc===l&&F.cat===c){F.loc='';F.cat='';}else{F.loc=l;F.cat=c;xOpen.add(l);}xRender();});
  document.querySelectorAll('#x-heat td.l[data-l]').forEach(td=>td.onclick=()=>setF('loc',td.dataset.l));
}
function xRender(){
  const s=$('#x-st').value,ch=[];if(F.b>=0)ch.push(['b',X.buckets[F.b].label]);if(F.cat)ch.push(['cat',(CAT[F.cat]||{}).label||F.cat]);if(F.kind)ch.push(['kind',(KIND[F.kind]||{}).label]);if(F.loc)ch.push(['loc',F.loc]);
  if(s!=='expired')ch.push(['st','สถานะ: '+$('#x-st').selectedOptions[0].textContent]);
  chips($('#x-chips'),ch,k=>{if(k==='st')$('#x-st').value='expired';else F[k]=k==='b'?-1:'';xRender();},()=>{F.b=-1;F.cat='';F.kind='';F.loc='';$('#x-st').value='expired';$('#x-q').value='';xRender();},'คลิกการ์ด / แท่งกราฟ / heat map / location เพื่อกรอง — ทุกส่วนในแท็บนี้เปลี่ยนตาม');
  const allK=xf('kind'),sum=rs=>baht(rs.reduce((a,r)=>a+r.val,0))+' ฿',kt=k=>allK.filter(r=>r.k===k);
  const soon=X.rows.filter(r=>r.st==='soon'&&!r.w),war=X.rows.filter(r=>r.st==='expired'&&r.w);
  $('#x-tiles').innerHTML=tile('ของหมดอายุทั้งหมด',allK.length.toLocaleString()+' lot',sum(allK),'color:var(--bad)','*',!F.kind&&s==='expired')+
    (X.kinds||[]).map(k=>tile(esc(k.label),kt(k.key).length.toLocaleString()+' lot',sum(kt(k.key)),'',k.key,F.kind===k.key)).join('')+
    tile('ใกล้หมดอายุ (≤'+X.warn_days+' วัน)',soon.length+' lot',sum(soon),'color:var(--warn)','soon',s==='soon')+tile('สินค้า TIP หมดประกัน',war.length+' lot','Warranty Expire — ไม่นับเป็นของหมดอายุ','color:var(--war)','war',s==='war');
  document.querySelectorAll('#x-tiles .tile').forEach(t=>t.onclick=()=>{const k=t.dataset.k;
    if(k==='soon'||k==='war'){$('#x-st').value=$('#x-st').value===k?'expired':k;xRender();$('#x-dt').scrollIntoView({behavior:'smooth',block:'start'});}
    else if(k==='*'){F.kind='';$('#x-st').value='expired';xRender();} else setF('kind',k);});
  grouped($('#x-ch-n'),'n',num);grouped($('#x-ch-v'),'v',baht);heat();
  // ตารางรวม: Lot (ตัวตั้ง: รวมยอดคงเหลือทุกที่เก็บ) → ยืด/หุบ → Location
  const t=$('#x-q').value.trim().toLowerCase();
  let dr=s==='expired'?xf():X.rows.filter(r=>(!s||(s==='war'?r.w:(r.st===s&&!r.w)))&&(!F.cat||r.cg===F.cat)&&(!F.kind||r.k===F.kind)&&(!F.loc||r.loc===F.loc));
  dr=dr.filter(r=>!t||[r.p,r.pc,r.lot,r.loc].join(' ').toLowerCase().includes(t));
  const lots={};dr.forEach(r=>{const key=(r.pc||r.p)+'|'+(r.lot||'-');const o=lots[key]=lots[key]||{key:key,lot:r.lot||'-',p:r.p,pc:r.pc,cg:r.cg,u:r.u,w:r.w,st:r.st,exp:r.exp,d:r.d,q:0,v:0,hc:false,rs:[]};
    o.q+=(+r.q||0);o.v+=(+r.val||0);o.hc=o.hc||!!r.hc;o.rs.push(r);if(r.d!=null&&(o.d==null||r.d<o.d)){o.d=r.d;o.exp=r.exp;}if(r.st==='expired')o.st='expired';});
  const L=ord('xd',Object.values(lots).sort((a,b)=>b.v-a.v||(a.d==null)-(b.d==null)||a.d-b.d),{lot:o=>o.lot,p:o=>o.p,cg:o=>o.cg,q:o=>o.q,exp:o=>o.exp,d:o=>o.d,v:o=>o.hc?o.v:null,st:o=>STR[o.st]});
  $('#x-cnt').textContent=L.length.toLocaleString()+' lot · '+dr.length.toLocaleString()+' ที่เก็บ · '+sum(dr);
  const kl={};(X.kinds||[]).forEach(k=>kl[k.key]=k);
  let h='<thead><tr>'+th('xd','lot','Lot / Location')+th('xd','p','สินค้า')+th('xd','cg','หมวด')+th('xd','q','คงเหลือ','num',1)+th('xd','exp','วันหมดอายุ / Warranty')+th('xd','d','เหลือ (วัน)','num')+th('xd','v','มูลค่า (฿)','num',1)+th('xd','st','สถานะ')+'</tr></thead><tbody>',shown=0;
  L.forEach(o=>{if(shown++>2000)return;const op=xAll||xOpen.has(o.key);
    h+='<tr class="row" data-l="'+esc(o.key)+'"><td><b>'+(op?'▾':'▸')+' '+esc(o.lot)+'</b> <span class="sub">'+o.rs.length+' ที่เก็บ</span></td><td>'+esc(o.p)+' <span class="sub">('+esc(o.pc)+')</span>'+(o.w?' <span class="tag war">🛡 Warranty Expire</span>':'')+'</td><td>'+esc(o.cg)+'</td><td class="num"><b>'+(Math.round(o.q*100)/100)+' '+esc(o.u)+'</b></td><td>'+esc(o.exp||'-')+'</td><td class="num'+(o.d!=null&&o.d<0?' bad':'')+'">'+(o.d==null?'-':o.d)+'</td><td class="num"><b>'+(o.hc?baht(o.v):'-')+'</b></td><td class="'+(o.w?'war':o.st==='expired'?'bad':o.st==='soon'?'warn':'')+'">'+(o.w?STW:ST)[o.st]+'</td></tr>';
    if(op)o.rs.slice().sort((a,b)=>b.q-a.q).forEach(r=>{const k=kl[r.k]||{};
      h+='<tr style="background:#fafbfc"><td style="padding-left:30px">📍 '+esc(r.loc)+' <span class="sub">'+esc(r.co)+'</span></td><td colspan="2"><span class="sub">'+esc(k.label||'')+(k.action?' · 👉 '+esc(k.action):'')+'</span></td><td class="num">'+r.q+' '+esc(r.u)+'</td><td></td><td></td><td class="num">'+(r.hc?baht(r.val):'-')+'</td><td></td></tr>';});});
  $('#x-dt').innerHTML=L.length?h+'</tbody>':'<tbody><tr><td class="sub">ไม่มีรายการในตัวกรองนี้ 🎉</td></tr></tbody>';
  document.querySelectorAll('#x-dt .row').forEach(tr=>tr.onclick=()=>{const l=tr.dataset.l;xOpen.has(l)?xOpen.delete(l):xOpen.add(l);xRender();});
  $('#x-all').textContent=xAll?'หุบทั้งหมด':'ยืดทั้งหมด';
}
$('#x-q').oninput=xRender;$('#x-st').onchange=xRender;$('#x-all').onclick=()=>{xAll=!xAll;if(!xAll)xOpen.clear();xRender();};

/* ---------------- 🔄 FIFO Analysis (FEFO) ---------------- */
const FF=D.ff,G={loc:'',prod:'',kind:''};
function fRender(){
  if(!FF||FF.error){$('#f-tiles').innerHTML='<div class="sub">'+esc(FF&&FF.error?'อ่านข้อมูลการหยิบจาก Odoo ไม่ได้: '+FF.error:'ไม่มีข้อมูล FIFO ในไฟล์นี้')+'</div>';return;}
  const ch=[];if(G.kind)ch.push(['kind',(KIND[G.kind]||{}).label||G.kind]);if(G.loc)ch.push(['loc',G.loc]);if(G.prod)ch.push(['prod',G.prod]);
  chips($('#f-chips'),ch,k=>{G[k]='';fRender();},()=>{G.loc='';G.prod='';G.kind='';$('#f-q').value='';fRender();},'คลิกการ์ด / location / สินค้า เพื่อกรอง');
  const VI=$('#f-virt').checked,lp=l=>l.picks+(VI?(l.picks_v||0):0),lw=l=>l.wrong+(VI?(l.wrong_v||0):0),lr=l=>lp(l)?Math.round(1000*(lp(l)-lw(l))/lp(l))/10:null;
  const locs=FF.locs.filter(l=>(!G.kind||l.kind===G.kind)&&lp(l)>0).sort((a,b)=>lw(b)-lw(a)||(lr(a)??100)-(lr(b)??100)),V=FF.violations.filter(v=>(VI||!v.virtual)&&(!G.kind||v.kind===G.kind)&&(!G.loc||v.location===G.loc)&&(!G.prod||v.product===G.prod));
  const n=locs.filter(l=>!G.loc||l.location===G.loc).reduce((a,l)=>a+lp(l),0),w=locs.filter(l=>!G.loc||l.location===G.loc).reduce((a,l)=>a+lw(l),0),rate=n?(100*(n-w)/n):null;
  const kk=k=>FF.locs.filter(l=>l.kind===k),kr=k=>{const a=kk(k),p=a.reduce((s,l)=>s+lp(l),0),x=a.reduce((s,l)=>s+lw(l),0);return p?Math.round(1000*(p-x)/p)/10+'%':'-';};
  $('#f-tiles').innerHTML=tile('หยิบถูกตาม FEFO',rate==null?'-':rate.toFixed(1)+'%',n.toLocaleString()+' ครั้งที่หยิบ (มี lot+วันหมดอายุ) · '+FF.days+' วัน',rate==null?'':rate>=95?'color:var(--good)':rate>=80?'color:var(--warn)':'color:var(--bad)','*',!G.kind&&!G.loc&&!G.prod)+
    tile('หยิบผิด',w.toLocaleString()+' ครั้ง','หยิบ lot ที่หมดช้ากว่า ทั้งที่ lot ที่หมดก่อนอยู่ตรงนั้น','color:var(--bad)','*',false)+
    (X.kinds||[]).map(k=>tile(esc(k.label),kr(k.key),kk(k.key).reduce((s,l)=>s+lw(l),0)+' ครั้งผิด จาก '+kk(k.key).reduce((s,l)=>s+lp(l),0),'',k.key,G.kind===k.key)).join('')+
    tile('lot เก่าที่หมดอายุไปแล้ว',((VI?FF.expired_due_all:FF.expired_due)||0)+' lot','เคยถูกข้ามตอนหยิบ แล้วหมดอายุคาที่ — เสียหายจากการไม่ FEFO','color:var(--bad)','*',false);
  document.querySelectorAll('#f-tiles .tile').forEach(t=>t.onclick=()=>{const k=t.dataset.k;if(k==='*'){G.kind='';G.loc='';G.prod='';}else G.kind=G.kind===k?'':k;fRender();});
  const L=ord('fl',locs,{location:l=>l.location,kind:l=>(KIND[l.kind]||{}).label||l.kind,picks:lp,wrong:lw,rate:lr});
  $('#f-loc').innerHTML=L.length?'<table><thead><tr>'+th('fl','location','Location')+th('fl','kind','ที่เก็บ')+th('fl','picks','หยิบ','num',1)+th('fl','wrong','ผิด','num',1)+th('fl','rate','% หยิบถูก')+'</tr></thead><tbody>'+L.map(l=>{const rr=lr(l),r=rr==null?0:rr,c=r>=95?'var(--good)':r>=80?'var(--warn)':'var(--bad)';
    return '<tr class="row'+(G.loc===l.location?' sel':'')+'" data-l="'+esc(l.location)+'"><td>'+esc(l.location)+'</td><td class="sub">'+esc((KIND[l.kind]||{}).label||l.kind)+'</td><td class="num">'+lp(l)+'</td><td class="num'+(lw(l)?' bad':'')+'">'+lw(l)+'</td><td><span class="hb" style="width:'+Math.max(2,Math.round(r*1.6))+'px;background:'+c+'"></span> <b>'+(rr==null?'-':rr+'%')+'</b></td></tr>';}).join('')+'</tbody></table>':'<div class="sub">ไม่มีการหยิบในตัวกรองนี้</div>';
  document.querySelectorAll('#f-loc .row').forEach(tr=>tr.onclick=()=>{const l=tr.dataset.l;G.loc=G.loc===l?'':l;fRender();});
  const pm={};V.forEach(v=>{const o=pm[v.product]=pm[v.product]||{p:v.product,c:v.code,n:0,locs:new Set()};o.n++;o.locs.add(v.location);});
  const PR=ord('fp',Object.values(pm).sort((a,b)=>b.n-a.n).slice(0,30),{p:o=>o.p,n:o=>o.n,l:o=>o.locs.size}),pmx=Math.max(1,...PR.map(p=>p.n));
  $('#f-prod').innerHTML=PR.length?'<table><thead><tr>'+th('fp','p','สินค้า')+th('fp','n','หยิบผิด (ครั้ง)','num',1)+th('fp','l','กี่ location','num',1)+'</tr></thead><tbody>'+PR.map(p=>'<tr class="row'+(G.prod===p.p?' sel':'')+'" data-p="'+esc(p.p)+'"><td>'+esc(p.p)+' <span class="sub">('+esc(p.c)+')</span></td><td class="num"><span class="hb" style="width:'+Math.round(120*p.n/pmx)+'px;background:var(--bad)"></span> '+p.n+'</td><td class="num">'+p.locs.size+'</td></tr>').join('')+'</tbody></table>':'<div class="sub">ไม่มีการหยิบผิดในตัวกรองนี้ 🎉</div>';
  document.querySelectorAll('#f-prod .row').forEach(tr=>tr.onclick=()=>{const p=tr.dataset.p;G.prod=G.prod===p?'':p;fRender();});
  const t=$('#f-q').value.trim().toLowerCase(),dv=V.filter(v=>!t||[v.product,v.code,v.lot,v.older_lot,v.location,v.ref].join(' ').toLowerCase().includes(t));
  $('#f-cnt').textContent=dv.length.toLocaleString()+' ครั้ง'+(dv.length>2000?' (แสดง 2,000 แรก)':'');
  const dvs=ord('fd',dv,{date:v=>v.date,location:v=>v.location,dest:v=>v.dest,product:v=>v.product,lot:v=>v.lot,older:v=>v.older_lot,gap:v=>v.gap,qty:v=>v.qty,ref:v=>v.ref});
  $('#f-dt').innerHTML='<thead><tr>'+th('fd','date','วันที่หยิบ')+th('fd','location','จาก Location')+th('fd','dest','ไปที่')+th('fd','product','สินค้า')+th('fd','lot','Lot ที่หยิบ (หมดอายุ)')+th('fd','older','Lot ที่ควรหยิบ (หมดอายุ)')+th('fd','gap','หมดก่อน (วัน)','num',1)+th('fd','qty','จำนวน','num',1)+th('fd','ref','เอกสาร')+'</tr></thead><tbody>'+
    dvs.slice(0,2000).map(v=>'<tr><td>'+esc(v.date)+'</td><td>'+esc(v.location)+'</td><td class="sub">'+esc(v.dest)+(v.virtual?' <span class="tag">Virtual</span>':'')+'</td><td>'+esc(v.product)+' <span class="sub">('+esc(v.code)+')</span></td><td>'+esc(v.lot)+' <span class="sub">('+esc(v.exp)+')</span></td><td><b>'+esc(v.older_lot)+'</b> <span class="sub">('+esc(v.older_exp)+')</span>'+(v.older_expired_now?' <span class="tag bad">หมดอายุแล้ว</span>':'')+'</td><td class="num bad">'+v.gap+'</td><td class="num">'+v.qty+'</td><td class="sub">'+esc(v.ref)+'</td></tr>').join('')+'</tbody>';
  $('#f-note').textContent='เกณฑ์ FEFO: ณ เวลาที่หยิบ ที่ location เดียวกัน มี lot ของสินค้าเดียวกันที่หมดอายุก่อน (≥1 วัน) ยังไม่หมดอายุ และอยู่ที่นั่นแล้ว = หยิบผิด · ใช้ lot ที่ยังค้างอยู่ตอนนี้เป็นหลักฐาน จึงอาจนับต่ำกว่าจริง (lot เก่าที่ถูกใช้หมดไปทีหลังจะมองไม่เห็น) แต่ที่นับได้คือผิดจริง · ไม่นับสินค้า TIP และ lot ที่ไม่มีวันหมดอายุ';
}
$('#f-q').oninput=fRender;$('#f-virt').onchange=fRender;
pRender();xRender();fRender();
</script></body></html>`;

if (require.main === module) {
  const [, , inp, out] = process.argv;
  if (!inp || !out) { console.error('usage: node build_dashboard.js input.json output.html'); process.exit(2); }
  const data = JSON.parse(fs.readFileSync(inp, 'utf8'));
  fs.writeFileSync(out, build(data), 'utf8');
  console.log('OK ' + out + ' po=' + ((data.po || {}).rows || []).length + ' ex=' + ((data.ex || {}).rows || []).length);
}
module.exports = { build };
