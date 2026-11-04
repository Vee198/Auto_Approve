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
      od: r.order_date || '', eta: r.eta || '', b: poBucket(d) };
  });
  const ex = (data.ex && data.ex.rows || []).map(r => ({
    p: r.product || '', pc: r.product_code || r.code || '', cg: r.category || 'OTHER', w: !!r.warranty,
    lot: r.lot || '', loc: r.location || '-', k: r.loc_kind || 'branch', co: r.company || '',
    q: Number(r.qty) || 0, u: r.uom || '', exp: r.exp || '', d: r.days == null ? null : Number(r.days),
    st: r.status || 'ok', val: Number(r.value) || 0, hc: r.cost_unit ? 1 : 0 }));
  const payload = { generated: data.generated || '', po: Object.assign({}, data.po || {}, { rows: po, buckets: PO_BUCKETS }),
    ex: Object.assign({}, data.ex || {}, { rows: ex }) };
  const json = JSON.stringify(payload).replace(/</g, '\\u003c').replace(new RegExp('[\\u2028\\u2029]', 'g'), ' ');
  return TEMPLATE.replace('/*__DATA__*/null', () => json);
}

const TEMPLATE = `<!doctype html>
<html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PO ค้างรับ & วันหมดอายุ — Dashboard</title>
<style>
:root{--bg:#f6f7f9;--panel:#fff;--line:#e5e7eb;--text:#111827;--muted:#6b7280;--bad:#dc2626;--warn:#d97706;--hover:#f3f4f6;--war:#6d28d9;--acc:#1d4ed8;--sel:#1d4ed8}
@media (prefers-color-scheme:dark){:root{--bg:#0f1115;--panel:#181b21;--line:#2a2f38;--text:#e5e7eb;--muted:#9ca3af;--bad:#f87171;--warn:#fbbf24;--hover:#20242c;--war:#a78bfa;--acc:#60a5fa;--sel:#60a5fa}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.45 "Segoe UI",Tahoma,sans-serif}
header{padding:14px 20px 0;border-bottom:1px solid var(--line);background:var(--panel);position:sticky;top:0;z-index:5}
h1{margin:0;font-size:18px}.sub{color:var(--muted);font-size:12px}
.tabs{display:flex;gap:4px;margin-top:10px}.tabs button{border:1px solid var(--line);border-bottom:none;border-radius:8px 8px 0 0;background:var(--bg);padding:8px 16px;font-weight:600;cursor:pointer;color:var(--muted)}
.tabs button.on{background:var(--panel);color:var(--text);box-shadow:inset 0 3px 0 var(--acc)}
main{padding:16px 20px;max-width:1300px;margin:0 auto}section{display:none}section.on{display:block}
.tiles{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:14px}.tile{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:10px 16px;min-width:190px}
.tile.click{cursor:pointer}.tile.click:hover{background:var(--hover)}.tile.sel{outline:2px solid var(--sel)}
.tile .big{display:block;font-size:22px;font-weight:700}.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px;margin-bottom:14px}
.card h2{margin:0 0 8px;font-size:14px}
.chart{display:flex;align-items:flex-end;gap:14px;height:210px;border-bottom:1px solid var(--muted);padding:6px 10px 0}
.col{flex:1;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;height:100%;cursor:pointer;border-radius:4px}
.col:hover{background:var(--hover)}.col.on{background:var(--hover);outline:2px solid var(--sel)}.col.dim{opacity:.35}
.col .n{font-size:12px;font-weight:700}.bar{width:56%;max-width:80px;border-radius:3px 3px 0 0}
.stack{width:50%;max-width:90px;display:flex;flex-direction:column-reverse}.seg{cursor:pointer}.seg:hover{filter:brightness(1.15)}.seg.sel{outline:2px solid var(--text)}
.labs{display:flex;gap:14px;padding:0 10px}.labs div{flex:1;text-align:center;font-size:11px;color:var(--muted);padding-top:4px}
.legend{font-size:12px;margin-top:8px}.legend span{margin-right:12px;white-space:nowrap;cursor:pointer}.legend i{display:inline-block;width:10px;height:10px;margin-right:4px}
.legend span.off{opacity:.3}.legend span.sel{font-weight:700;text-decoration:underline}
table{border-collapse:collapse;width:100%}th,td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{font-size:12px;color:var(--muted);position:sticky;top:0;background:var(--panel);cursor:pointer;user-select:none}.num{text-align:right;white-space:nowrap}
.row{cursor:pointer}.row:hover{background:var(--hover)}.row.sel{background:var(--hover);box-shadow:inset 3px 0 0 var(--sel)}
.bad{color:var(--bad);font-weight:700}.warn{color:var(--warn);font-weight:700}.war{color:var(--war)}
.tag{display:inline-block;padding:0 6px;border-radius:8px;font-size:11px;background:var(--hover)}
input,select,button{background:var(--panel);color:var(--text);border:1px solid var(--line);border-radius:6px;padding:6px 8px;font:inherit}button{cursor:pointer}
.bar-row{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:8px}.scroll{max-height:560px;overflow:auto}
.chips{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin:-4px 0 12px}.chip{background:var(--acc);color:#fff;border-radius:12px;padding:2px 10px;font-size:12px;cursor:pointer}
.hm td,.hm th{text-align:center;padding:4px 6px;font-size:12px;border:1px solid var(--line)}.hm th.l,.hm td.l{text-align:left;white-space:nowrap}
.hm td.c{cursor:pointer;min-width:62px}.hm td.c:hover{outline:2px solid var(--text)}.hm td.sel{outline:3px solid var(--sel)}
.act{font-size:12px;color:var(--muted)}
</style></head><body>
<header><h1>📊 PO ค้างรับ & วันหมดอายุ</h1><div class="sub" id="meta"></div>
<div class="tabs"><button data-t="po" class="on">📦 PO ค้างรับ</button><button data-t="ex">⏳ วันหมดอายุ</button></div></header>
<main>
<section id="s-po" class="on">
  <div class="tiles" id="p-tiles"></div>
  <div class="card"><h2>มูลค่า PO ค้างรับ (฿) แยกตามช่วงอายุ <span class="sub">— คลิกแท่ง = กรอง</span></h2><div id="p-ch-v"></div></div>
  <div class="card"><h2>จำนวน PO ค้างรับ แยกตามช่วงอายุ</h2><div id="p-ch-n"></div></div>
  <div class="card"><h2>Vendor — คลิกเพื่อยืด/หุบดู PO</h2><div class="bar-row"><select id="p-vsort"><option value="over">เรียงตามมูลค่าที่เกินกำหนด</option><option value="all">เรียงตามมูลค่าทั้งหมด</option><option value="po">เรียงตามจำนวน PO</option></select><span class="sub" id="p-vinfo"></span></div>
    <div class="scroll" style="max-height:480px"><table id="p-vt"></table></div></div>
  <div class="card"><h2>รายละเอียดรายบรรทัด</h2><div class="bar-row"><input id="p-q" placeholder="ค้นหา PO / vendor / สินค้า / รหัส" size="34"><select id="p-co"></select><select id="p-cat"></select><span class="sub" id="p-cnt"></span><button id="p-clr">ล้างตัวกรอง</button></div>
    <div class="scroll"><table id="p-dt"></table></div></div>
</section>
<section id="s-ex">
  <div class="chips" id="x-chips"></div>
  <div class="tiles" id="x-tiles"></div>
  <div class="card"><h2>จำนวน lot ที่หมดอายุ แยกตามหมวด × ช่วงที่หมดมาแล้ว <span class="sub">— คลิกแท่ง = กรองช่วง · คลิกสีในแท่ง = กรองช่วง+หมวด</span></h2><div id="x-ch-n"></div></div>
  <div class="card"><h2>มูลค่าของหมดอายุ (฿) แยกตามหมวด × ช่วงที่หมดมาแล้ว</h2><div id="x-ch-v"></div></div>
  <div class="card"><h2>Heat map: Location × หมวด <span class="sub">— สีเข้ม = มูลค่าสูง · ตัวเลข = lot · คลิกช่อง = กรอง</span></h2><div class="bar-row"><select id="x-hm"><option value="v">ระบายสีตามมูลค่า</option><option value="n">ระบายสีตามจำนวน lot</option></select><span class="sub" id="x-hminfo"></span></div><div class="scroll" style="max-height:520px" id="x-heat"></div></div>
  <div class="card"><h2>อยู่ที่ไหน → ควรทำอะไร <span class="sub">— คลิก location = กรอง</span></h2><div id="x-kind"></div></div>
  <div class="card"><h2>Lot ไหนหมดอายุ · เป็นสินค้าอะไร · อยู่ที่ไหน</h2><div class="bar-row"><input id="x-q" placeholder="ค้นหา สินค้า / รหัส / lot / location" size="34">
    <select id="x-st"><option value="expired">หมดอายุแล้ว (ไม่รวม TIP)</option><option value="soon">ใกล้หมดอายุ</option><option value="war">สินค้า TIP (Warranty Expire)</option><option value="">ทุกสถานะ</option></select><span class="sub" id="x-cnt"></span></div>
    <div class="scroll"><table id="x-dt"></table></div></div>
  <div class="sub">1 lot = สินค้า × lot × ที่เก็บ (หน่วยนับปนกันจึงไม่บวกชิ้น) · มูลค่า = คงเหลือ × ต้นทุน/หน่วย · กราฟ/heat map/การ์ด นับเฉพาะของหมดอายุที่ไม่ใช่สินค้า TIP (TIP = วันหมดประกัน)</div>
</section>
</main>
<script>
const D=/*__DATA__*/null;
const $=s=>document.querySelector(s),esc=x=>String(x==null?'':x).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const baht=v=>Number(v||0).toLocaleString('th-TH',{maximumFractionDigits:0}),num=v=>Math.round(v).toLocaleString();
$('#meta').textContent='สร้างเมื่อ '+D.generated+' · PO: '+(D.po.scope||'-')+' · วันหมดอายุ: '+(D.ex.scope||'-')+' · ข้อมูลฝังในไฟล์นี้ (ไม่ต้องใช้อินเทอร์เน็ต)';
document.querySelectorAll('.tabs button').forEach(b=>b.onclick=()=>{document.querySelectorAll('.tabs button').forEach(x=>x.classList.toggle('on',x===b));
  document.querySelectorAll('section').forEach(s=>s.classList.toggle('on',s.id==='s-'+b.dataset.t));});
function bars(el,items,sel,f,onClick){const mx=Math.max(...items.map(i=>i.v),1),H=170;
  el.innerHTML='<div class="chart">'+items.map((i,k)=>'<div class="col'+(sel===k?' on':'')+'" data-i="'+k+'" title="'+esc(i.label)+': '+f(i.v)+'"><div class="n">'+f(i.v)+'</div><div class="bar" style="height:'+(i.v>0?Math.max(2,Math.round(H*i.v/mx)):0)+'px;background:'+i.color+'"></div></div>').join('')+
  '</div><div class="labs">'+items.map(i=>'<div>'+esc(i.label)+'</div>').join('')+'</div>';
  el.querySelectorAll('.col').forEach(c=>c.onclick=()=>onClick(+c.dataset.i));}

/* ---------------- PO ค้างรับ ---------------- */
const P=D.po;let pb=-1,pOpen=new Set(),pKey='d',pDir=1;
const nPO=rs=>new Set(rs.map(r=>r.po)).size;
function pBase(skipB){return P.rows.filter(r=>(skipB||pb<0||r.b===pb)&&($('#p-co').value===''||r.co===$('#p-co').value)&&($('#p-cat').value===''||r.cg===$('#p-cat').value));}
function pRender(){
  const co=$('#p-co'),cat=$('#p-cat');
  if(!co.options.length){co.innerHTML='<option value="">ทุกบริษัท</option>'+[...new Set(P.rows.map(r=>r.co))].sort().map(c=>'<option>'+esc(c)+'</option>').join('');
    const cl={};P.rows.forEach(r=>cl[r.cg]=r.cl||r.cg);cat.innerHTML='<option value="">ทุกหมวด</option>'+Object.keys(cl).sort().map(k=>'<option value="'+esc(k)+'">'+esc(cl[k])+'</option>').join('');}
  const all=pBase(true),late=all.filter(r=>r.d!=null&&r.d<0),o90=all.filter(r=>r.d!=null&&r.d<-90);
  $('#p-tiles').innerHTML=[['มูลค่าค้างรับทั้งหมด',baht(all.reduce((a,r)=>a+r.val,0))+' ฿',nPO(all)+' PO',''],['เกินกำหนดแล้ว',baht(late.reduce((a,r)=>a+r.val,0))+' ฿',nPO(late)+' PO','color:var(--bad)'],
    ['เกิน 90 วัน',baht(o90.reduce((a,r)=>a+r.val,0))+' ฿',nPO(o90)+' PO — น่าจะต้องตามจัดซื้อ','color:var(--bad)']]
    .map(t=>'<div class="tile"><span class="sub">'+t[0]+'</span><span class="big" style="'+t[3]+'">'+t[1]+'</span><span class="sub">'+t[2]+'</span></div>').join('');
  const it=P.buckets.map((b,i)=>{const rs=all.filter(r=>r.b===i);return{label:b.label,color:b.color,v:rs.reduce((a,r)=>a+r.val,0),n:nPO(rs)}});
  const click=i=>{pb=pb===i?-1:i;pRender();};
  bars($('#p-ch-v'),it,pb,baht,click);bars($('#p-ch-n'),it.map(i=>Object.assign({},i,{v:i.n})),pb,num,click);
  const rs=pBase(false),vm={};
  rs.forEach(r=>{const o=vm[r.v]=vm[r.v]||{v:r.v,all:0,over:0,pos:{}};o.all+=r.val;if(r.d!=null&&r.d<0)o.over+=r.val;
    const q=o.pos[r.po]=o.pos[r.po]||{po:r.po,co:r.co,val:0,d:null,items:[]};q.val+=r.val;if(r.d!=null&&(q.d==null||r.d<q.d))q.d=r.d;q.items.push(r.p);});
  const sk=$('#p-vsort').value,vs=Object.values(vm).sort((a,b)=>sk==='all'?b.all-a.all:sk==='po'?Object.keys(b.pos).length-Object.keys(a.pos).length:b.over-a.over);
  $('#p-vinfo').textContent=vs.length+' vendor'+(pb>=0?' · กรอง: '+P.buckets[pb].label:'');
  $('#p-vt').innerHTML='<thead><tr><th>Vendor</th><th class="num">PO</th><th class="num">เกินกำหนด (฿)</th><th class="num">มูลค่าทั้งหมด (฿)</th></tr></thead><tbody>'+vs.map(o=>{const op=pOpen.has(o.v),ps=Object.values(o.pos).sort((a,b)=>(a.d==null)-(b.d==null)||a.d-b.d);
    return '<tr class="row" data-v="'+esc(o.v)+'"><td>'+(op?'▾':'▸')+' '+esc(o.v)+'</td><td class="num">'+ps.length+'</td><td class="num'+(o.over?' bad':'')+'">'+baht(o.over)+'</td><td class="num">'+baht(o.all)+'</td></tr>'+
    (op?'<tr><td colspan="4"><table><thead><tr><th>เลข PO</th><th>บริษัท</th><th>สินค้า</th><th class="num">มูลค่า (฿)</th><th class="num">เกินกำหนด (วัน)</th></tr></thead><tbody>'+ps.map(q=>'<tr><td>'+esc(q.po)+'</td><td>'+esc(q.co)+'</td><td>'+esc(q.items.slice(0,3).join(', '))+(q.items.length>3?' … +'+(q.items.length-3):'')+'</td><td class="num">'+baht(q.val)+'</td><td class="num'+(q.d!=null&&q.d<0?' bad':'')+'">'+(q.d==null?'-':q.d<0?-q.d:0)+'</td></tr>').join('')+'</tbody></table></td></tr>':'');}).join('')+'</tbody>';
  document.querySelectorAll('#p-vt .row').forEach(tr=>tr.onclick=()=>{const k=tr.dataset.v;pOpen.has(k)?pOpen.delete(k):pOpen.add(k);pRender();});
  const t=$('#p-q').value.trim().toLowerCase();let dr=rs.filter(r=>!t||[r.po,r.v,r.p,r.c,r.co].join(' ').toLowerCase().includes(t));
  dr.sort((a,b)=>{const x=a[pKey],y=b[pKey];return (x==null)-(y==null)||(x>y?1:x<y?-1:0)*pDir;});$('#p-cnt').textContent=dr.length+' รายการ';
  const cols=[['po','เลข PO'],['co','บริษัท'],['v','Vendor'],['p','สินค้า'],['c','รหัส'],['cg','หมวด'],['q','ค้างรับ'],['val','มูลค่า (฿)'],['od','วันที่สั่ง'],['eta','คาดว่าของเข้า'],['d','เกินกำหนด (วัน)']];
  $('#p-dt').innerHTML='<thead><tr>'+cols.map(c=>'<th data-k="'+c[0]+'">'+c[1]+(pKey===c[0]?(pDir>0?' ▲':' ▼'):'')+'</th>').join('')+'</tr></thead><tbody>'+dr.slice(0,1500).map(r=>'<tr><td>'+esc(r.po)+'</td><td>'+esc(r.co)+'</td><td>'+esc(r.v)+'</td><td>'+esc(r.p)+'</td><td>'+esc(r.c)+'</td><td title="'+esc(r.cl)+'">'+esc(r.cg)+'</td><td class="num">'+r.q+'</td><td class="num">'+baht(r.val)+'</td><td>'+esc(r.od)+'</td><td>'+esc(r.eta||'-')+'</td><td class="num'+(r.d!=null&&r.d<-3?' bad':'')+'">'+(r.d==null?'-':r.d<0?-r.d:0)+'</td></tr>').join('')+'</tbody>';
  document.querySelectorAll('#p-dt th').forEach(th=>th.onclick=()=>{const k=th.dataset.k;if(pKey===k)pDir=-pDir;else{pKey=k;pDir=1;}pRender();});
}
$('#p-q').oninput=pRender;$('#p-vsort').onchange=pRender;$('#p-co').onchange=pRender;$('#p-cat').onchange=pRender;
$('#p-clr').onclick=()=>{pb=-1;$('#p-q').value='';$('#p-co').value='';$('#p-cat').value='';pRender();};

/* ---------------- วันหมดอายุ (cross-filter) ---------------- */
const X=D.ex,CAT={},KIND={};(X.cats||[]).forEach(c=>CAT[c.key]=c);(X.kinds||[]).forEach(k=>KIND[k.key]=k);
const ST={expired:'หมดอายุแล้ว',soon:'ใกล้หมดอายุ',watch:'เฝ้าระวัง',ok:'ปกติ'},STW={expired:'หมดประกัน',soon:'ใกล้หมดประกัน',watch:'เฝ้าระวัง (ประกัน)',ok:'ปกติ'};
const xb=d=>{if(d==null||d>=0)return -1;const a=-d;for(let i=0;i<X.buckets.length;i++){const b=X.buckets[i];if(a>=b.lo&&(b.hi==null||a<=b.hi))return i;}return X.buckets.length-1;};
X.rows.forEach(r=>r.b=r.st==='expired'&&!r.w?xb(r.d):-1);
const F={b:-1,cat:'',kind:'',loc:''},hide=new Set();let xKey='val',xDir=-1;
const EXP=X.rows.filter(r=>r.b>=0);
// แถวหมดอายุที่ผ่านตัวกรองทุกมิติ ยกเว้นมิติ skip (ให้ภาพของมิตินั้นยังเห็นตัวเลือกอื่นเพื่อคลิกสลับได้)
function xf(skip){return EXP.filter(r=>!hide.has(r.cg)&&(skip==='b'||F.b<0||r.b===F.b)&&(skip==='cat'||!F.cat||r.cg===F.cat)&&(skip==='kind'||!F.kind||r.k===F.kind)&&(skip==='loc'||!F.loc||r.loc===F.loc));}
function setF(k,v){F[k]=F[k]===v?(k==='b'?-1:''):v;xRender();}
function stacked(el,metric,f){
  const rs=xf('b'),cats=(X.cats||[]).filter(c=>EXP.some(r=>r.cg===c.key));
  const m=r=>metric==='v'?r.val:1,tot=X.buckets.map((_,i)=>rs.filter(r=>r.b===i).reduce((a,r)=>a+m(r),0)),mx=Math.max(...tot,1),H=170;
  el.innerHTML='<div class="chart">'+X.buckets.map((b,i)=>'<div class="col'+(F.b===i?' on':F.b>=0?' dim':'')+'" data-i="'+i+'"><div class="n">'+f(tot[i])+'</div><div class="stack" style="height:'+Math.round(H*tot[i]/mx)+'px">'+
    cats.filter(c=>!hide.has(c.key)).map(c=>{const v=rs.filter(r=>r.b===i&&r.cg===c.key).reduce((a,r)=>a+m(r),0);
      return v>0?'<div class="seg'+(F.cat===c.key&&F.b===i?' sel':'')+'" data-i="'+i+'" data-c="'+c.key+'" title="'+esc(c.label)+' · '+esc(b.label)+': '+f(v)+'" style="background:'+c.color+';height:'+(100*v/tot[i])+'%"></div>':'';}).join('')+'</div></div>').join('')+
    '</div><div class="labs">'+X.buckets.map(b=>'<div>'+esc(b.label)+'</div>').join('')+'</div><div class="legend">'+
    cats.map(c=>'<span data-c="'+c.key+'" class="'+(hide.has(c.key)?'off':'')+(F.cat===c.key?' sel':'')+'" title="คลิก = กรองหมวด · ดับเบิลคลิก = ซ่อน/แสดง"><i style="background:'+c.color+'"></i>'+esc(c.label)+'</span>').join('')+'</div>';
  el.querySelectorAll('.col').forEach(c=>c.onclick=()=>setF('b',+c.dataset.i));
  el.querySelectorAll('.seg').forEach(s=>s.onclick=e=>{e.stopPropagation();const i=+s.dataset.i,c=s.dataset.c;if(F.b===i&&F.cat===c){F.b=-1;F.cat='';}else{F.b=i;F.cat=c;}xRender();});
  el.querySelectorAll('.legend span').forEach(s=>{s.onclick=()=>setF('cat',s.dataset.c);s.ondblclick=()=>{const k=s.dataset.c;hide.has(k)?hide.delete(k):hide.add(k);if(F.cat===k)F.cat='';xRender();};});
}
function heat(){
  const metric=$('#x-hm').value,base=EXP.filter(r=>!hide.has(r.cg)&&(F.b<0||r.b===F.b)&&(!F.kind||r.k===F.kind));
  const cats=(X.cats||[]).filter(c=>base.some(r=>r.cg===c.key)),cell={},lt={};
  base.forEach(r=>{const k=r.loc+'|'+r.cg,o=cell[k]=cell[k]||{n:0,v:0};o.n++;o.v+=r.val;const t=lt[r.loc]=lt[r.loc]||{n:0,v:0,k:r.k};t.n++;t.v+=r.val;});
  const locs=Object.keys(lt).sort((a,b)=>lt[b][metric]-lt[a][metric]||lt[b].n-lt[a].n),mx=Math.max(1,...Object.values(cell).map(o=>o[metric]));
  $('#x-hminfo').textContent=locs.length+' location × '+cats.length+' หมวด';
  if(!locs.length){$('#x-heat').innerHTML='<div class="sub">ไม่มีข้อมูลในตัวกรองนี้</div>';return;}
  const col=v=>{if(!v)return '';const a=0.12+0.88*Math.sqrt(v/mx);return 'background:rgba(220,38,38,'+a.toFixed(2)+');color:'+(a>0.55?'#fff':'inherit');};
  $('#x-heat').innerHTML='<table class="hm"><thead><tr><th class="l">Location</th><th class="l">ที่เก็บ</th>'+cats.map(c=>'<th title="'+esc(c.label)+'"><span style="color:'+c.color+'">■</span> '+c.key+'</th>').join('')+'<th>รวม lot</th><th>รวม ฿</th></tr></thead><tbody>'+
    locs.map(l=>'<tr><td class="l'+(F.loc===l?' sel':'')+'" style="cursor:pointer" data-l="'+esc(l)+'">'+esc(l)+'</td><td class="l sub">'+esc((KIND[lt[l].k]||{}).label||'')+'</td>'+cats.map(c=>{const o=cell[l+'|'+c.key];
      return '<td class="'+(o?'c':'e')+(F.loc===l&&F.cat===c.key?' sel':'')+'" data-l="'+esc(l)+'" data-c="'+c.key+'" style="'+(o?col(o[metric]):'')+'" title="'+esc(l)+' · '+esc(c.label)+(o?': '+o.n+' lot · '+baht(o.v)+' ฿':'')+'">'+(o?o.n:'')+'</td>';}).join('')+
      '<td class="num">'+lt[l].n+'</td><td class="num">'+baht(lt[l].v)+'</td></tr>').join('')+'</tbody></table>';
  document.querySelectorAll('#x-heat td.c').forEach(td=>td.onclick=()=>{const l=td.dataset.l,c=td.dataset.c;if(F.loc===l&&F.cat===c){F.loc='';F.cat='';}else{F.loc=l;F.cat=c;}xRender();});
  document.querySelectorAll('#x-heat td.l[data-l]').forEach(td=>td.onclick=()=>setF('loc',td.dataset.l));
}
function xRender(){
  const chips=[];if(F.b>=0)chips.push(['b',X.buckets[F.b].label]);if(F.cat)chips.push(['cat',(CAT[F.cat]||{}).label||F.cat]);if(F.kind)chips.push(['kind',(KIND[F.kind]||{}).label]);if(F.loc)chips.push(['loc',F.loc]);
  $('#x-chips').innerHTML=chips.length?'<span class="sub">กรองอยู่:</span>'+chips.map(c=>'<span class="chip" data-k="'+c[0]+'">'+esc(c[1])+' ✕</span>').join('')+'<span class="chip" data-k="all" style="background:var(--muted)">ล้างทั้งหมด</span>':'<span class="sub">คลิกกราฟ / heat map / การ์ดที่เก็บ / location เพื่อกรอง — ทุกส่วนในหน้านี้เปลี่ยนตาม</span>';
  document.querySelectorAll('#x-chips .chip').forEach(c=>c.onclick=()=>{const k=c.dataset.k;if(k==='all'){F.b=-1;F.cat='';F.kind='';F.loc='';hide.clear();}else F[k]=k==='b'?-1:'';xRender();});
  const all=xf(),allK=xf('kind'),sum=rs=>baht(rs.reduce((a,r)=>a+r.val,0))+' ฿';
  const soon=X.rows.filter(r=>r.st==='soon'&&!r.w),war=X.rows.filter(r=>r.st==='expired'&&r.w);
  const kt=k=>allK.filter(r=>r.k===k);
  $('#x-tiles').innerHTML='<div class="tile"><span class="sub">ของหมดอายุ (ตามตัวกรอง)</span><span class="big" style="color:var(--bad)">'+all.length.toLocaleString()+' lot</span><span class="sub">'+sum(all)+'</span></div>'+
    (X.kinds||[]).map(k=>'<div class="tile click'+(F.kind===k.key?' sel':'')+'" data-k="'+k.key+'" title="คลิก = กรองที่เก็บนี้"><span class="sub">'+esc(k.label)+'</span><span class="big">'+kt(k.key).length.toLocaleString()+' lot</span><span class="sub">'+sum(kt(k.key))+'</span></div>').join('')+
    '<div class="tile"><span class="sub">ใกล้หมดอายุ (≤'+X.warn_days+' วัน)</span><span class="big" style="color:var(--warn)">'+soon.length+' lot</span><span class="sub">'+sum(soon)+'</span></div>'+
    '<div class="tile"><span class="sub">สินค้า TIP หมดประกัน</span><span class="big" style="color:var(--war)">'+war.length+' lot</span><span class="sub">Warranty Expire — ไม่นับเป็นของหมดอายุ</span></div>';
  document.querySelectorAll('#x-tiles .tile.click').forEach(t=>t.onclick=()=>setF('kind',t.dataset.k));
  stacked($('#x-ch-n'),'n',num);stacked($('#x-ch-v'),'v',baht);heat();
  // where -> action
  const rsL=xf('loc');let h='<table><thead><tr><th>Location</th><th>บริษัท</th><th class="num">lot</th><th class="num">มูลค่า (฿)</th><th class="num">หมดมานานสุด (วัน)</th></tr></thead><tbody>';
  (X.kinds||[]).forEach(k=>{const rs=rsL.filter(r=>r.k===k.key);if(!rs.length)return;
    h+='<tr><td colspan="5" style="background:var(--hover)"><b>'+esc(k.label)+'</b> — '+rs.length+' lot · '+sum(rs)+'<div class="act">👉 '+esc(k.action)+'</div></td></tr>';
    const lm={};rs.forEach(r=>{const o=lm[r.loc]=lm[r.loc]||{loc:r.loc,co:r.co,n:0,v:0,mx:0};o.n++;o.v+=r.val;o.mx=Math.max(o.mx,-r.d);});
    Object.values(lm).sort((a,b)=>b.v-a.v||b.n-a.n).forEach(o=>{h+='<tr class="row'+(F.loc===o.loc?' sel':'')+'" data-l="'+esc(o.loc)+'"><td>'+esc(o.loc)+'</td><td>'+esc(o.co)+'</td><td class="num">'+o.n+'</td><td class="num">'+baht(o.v)+'</td><td class="num bad">'+o.mx+'</td></tr>';});});
  $('#x-kind').innerHTML=rsL.length?h+'</tbody></table>':'<div class="sub">ไม่มีของหมดอายุในตัวกรองนี้ 🎉</div>';
  document.querySelectorAll('#x-kind .row').forEach(tr=>tr.onclick=()=>setF('loc',tr.dataset.l));
  // lot table
  const s=$('#x-st').value,t=$('#x-q').value.trim().toLowerCase();
  let dr=s==='expired'?all:X.rows.filter(r=>(!s||(s==='war'?r.w:(r.st===s&&!r.w)))&&(!F.cat||r.cg===F.cat)&&(!F.kind||r.k===F.kind)&&(!F.loc||r.loc===F.loc));
  dr=dr.filter(r=>!t||[r.p,r.pc,r.lot,r.loc].join(' ').toLowerCase().includes(t));
  dr.sort((a,b)=>{const x=a[xKey],y=b[xKey];return (x==null)-(y==null)||(x>y?1:x<y?-1:0)*xDir;});
  $('#x-cnt').textContent=dr.length.toLocaleString()+' lot'+(dr.length>2000?' (แสดง 2,000 แรก)':'')+' · '+sum(dr);
  const cols=[['lot','Lot'],['p','สินค้า'],['cg','หมวด'],['loc','อยู่ที่ (Location)'],['k','ที่เก็บ'],['q','จำนวน'],['exp','วันหมดอายุ / Warranty'],['d','เหลือ (วัน)'],['val','มูลค่า (฿)'],['st','สถานะ']];
  $('#x-dt').innerHTML='<thead><tr>'+cols.map(c=>'<th data-k="'+c[0]+'">'+c[1]+(xKey===c[0]?(xDir>0?' ▲':' ▼'):'')+'</th>').join('')+'</tr></thead><tbody>'+
    dr.slice(0,2000).map(r=>'<tr><td><b>'+esc(r.lot)+'</b></td><td>'+esc(r.p)+' <span class="sub">('+esc(r.pc)+')</span>'+(r.w?' <span class="tag war">🛡 Warranty Expire</span>':'')+'</td><td>'+esc(r.cg)+'</td><td>'+esc(r.loc)+'</td><td>'+esc((KIND[r.k]||{}).label||r.k)+'</td><td class="num">'+r.q+' '+esc(r.u)+'</td><td>'+esc(r.exp||'-')+'</td><td class="num'+(r.d!=null&&r.d<0?' bad':'')+'">'+(r.d==null?'-':r.d)+'</td><td class="num">'+(r.hc?baht(r.val):'-')+'</td><td class="'+(r.w?'war':r.st==='expired'?'bad':r.st==='soon'?'warn':'')+'">'+(r.w?STW:ST)[r.st]+'</td></tr>').join('')+'</tbody>';
  document.querySelectorAll('#x-dt th').forEach(th=>th.onclick=()=>{const k=th.dataset.k;if(xKey===k)xDir=-xDir;else{xKey=k;xDir=k==='val'?-1:1;}xRender();});
}
$('#x-q').oninput=xRender;$('#x-st').onchange=xRender;$('#x-hm').onchange=xRender;
pRender();xRender();
if(!P.rows.length&&X.rows.length)document.querySelector('.tabs button[data-t="ex"]').click();
</script></body></html>`;

if (require.main === module) {
  const [, , inp, out] = process.argv;
  if (!inp || !out) { console.error('usage: node build_dashboard.js input.json output.html'); process.exit(2); }
  const data = JSON.parse(fs.readFileSync(inp, 'utf8'));
  fs.writeFileSync(out, build(data), 'utf8');
  console.log('OK ' + out + ' po=' + ((data.po || {}).rows || []).length + ' ex=' + ((data.ex || {}).rows || []).length);
}
module.exports = { build };
