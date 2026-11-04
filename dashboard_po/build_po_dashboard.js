#!/usr/bin/env node
/**
 * Dashboard "PO ค้างรับ" — Node.js (ไม่ใช้แพ็กเกจเสริม) · 4/11/2026
 * สร้างไฟล์ HTML ไฟล์เดียว (ข้อมูลฝังในไฟล์ · ไม่โหลดอะไรจากอินเทอร์เน็ต · เปิดในเบราว์เซอร์ได้เลย) เพื่อแนบอีเมล
 *   node build_po_dashboard.js <input.json> <output.html>
 * input.json = {scope, generated, rows:[{po,company,partner,product,code,qty,value,days,order_date,eta}]}
 * เรียกจาก Python: odoo/po_dashboard.py (ไม่มี Node = ข้าม ไม่ทำให้อีเมลล้ม)
 */
'use strict';
const fs = require('fs');

const BUCKETS = [
  { key: 'b0', label: 'ยังไม่ถึงกำหนด', color: '#16a34a', fn: d => d != null && d >= 0 },
  { key: 'b1', label: 'เกิน 1–30 วัน', color: '#f59e0b', fn: d => d != null && d < 0 && -d <= 30 },
  { key: 'b2', label: 'เกิน 31–60 วัน', color: '#ea580c', fn: d => d != null && -d > 30 && -d <= 60 },
  { key: 'b3', label: 'เกิน 61–90 วัน', color: '#dc2626', fn: d => d != null && -d > 60 && -d <= 90 },
  { key: 'b4', label: 'เกิน 91–180 วัน', color: '#b91c1c', fn: d => d != null && -d > 90 && -d <= 180 },
  { key: 'b5', label: 'เกิน 180 วันขึ้นไป', color: '#7f1d1d', fn: d => d != null && -d > 180 },
  { key: 'b6', label: 'ไม่มีวันนัด', color: '#9ca3af', fn: d => d == null },
];

function build(data) {
  const rows = (data.rows || []).map(r => ({
    po: r.po || '', co: r.company || '', v: r.partner || '-', p: r.product || '', c: r.code || '',
    cg: r.category || 'OTHER', cl: r.category_label || '', q: Number(r.qty) || 0, val: Number(r.value) || 0, d: r.days == null ? null : Number(r.days),
    od: r.order_date || '', eta: r.eta || '',
  }));
  rows.forEach(r => { const b = BUCKETS.find(b => b.fn(r.d)); r.b = b ? b.key : 'b6'; });
  const payload = {
    scope: data.scope || '', generated: data.generated || new Date().toISOString().slice(0, 16).replace('T', ' '),
    buckets: BUCKETS.map(({ key, label, color }) => ({ key, label, color })), rows,
  };
  // กัน </script> ในข้อมูลทำให้หน้าพัง
  const json = JSON.stringify(payload).replace(/</g, '\\u003c').replace(new RegExp('[\\u2028\\u2029]', 'g'), ' ');
  return TEMPLATE.replace('/*__DATA__*/null', () => json);
}

const TEMPLATE = `<!doctype html>
<html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PO ค้างรับ — Aging Dashboard</title>
<style>
:root{--bg:#f6f7f9;--panel:#fff;--line:#e5e7eb;--text:#111827;--muted:#6b7280;--bad:#dc2626;--accent:#1d4ed8;--hover:#f3f4f6}
@media (prefers-color-scheme:dark){:root{--bg:#0f1115;--panel:#181b21;--line:#2a2f38;--text:#e5e7eb;--muted:#9ca3af;--bad:#f87171;--accent:#60a5fa;--hover:#20242c}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.45 "Segoe UI",Tahoma,sans-serif}
header{padding:16px 20px;border-bottom:1px solid var(--line);background:var(--panel)}h1{margin:0;font-size:18px}.sub{color:var(--muted);font-size:12px}
main{padding:16px 20px;max-width:1280px;margin:0 auto}
.tiles{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:14px}.tile{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:10px 16px;min-width:200px}
.tile .big{display:block;font-size:22px;font-weight:700}.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px;margin-bottom:14px}
.card h2{margin:0 0 8px;font-size:14px}.grid{display:flex;gap:16px;flex-wrap:wrap}.grid>*{flex:1;min-width:320px}
.chart{display:flex;align-items:flex-end;gap:8px;height:190px;border-bottom:1px solid var(--muted);padding-top:6px}
.col{flex:1;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;height:100%;cursor:pointer;border-radius:4px}
.col:hover,.col.on{background:var(--hover)}.col .n{font-size:11px;font-weight:700}.col .bar{width:60%;max-width:44px;border-radius:3px 3px 0 0;min-height:0}
.labs{display:flex;gap:8px}.labs div{flex:1;text-align:center;font-size:10px;color:var(--muted);padding-top:4px}
table{border-collapse:collapse;width:100%}th,td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{font-size:12px;color:var(--muted);position:sticky;top:0;background:var(--panel);cursor:pointer;user-select:none}.num{text-align:right;white-space:nowrap}
.vrow{cursor:pointer}.vrow:hover{background:var(--hover)}.sub-t{margin:4px 0 8px 22px;width:calc(100% - 22px)}
.bad{color:var(--bad);font-weight:700}.pill{display:inline-block;padding:1px 8px;border-radius:10px;background:var(--hover);font-size:12px;margin-right:6px}
input,select{background:var(--panel);color:var(--text);border:1px solid var(--line);border-radius:6px;padding:6px 8px;font:inherit}
.bar-row{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:8px}button{cursor:pointer;border:1px solid var(--line);background:var(--panel);color:var(--text);border-radius:6px;padding:6px 10px}
.scroll{max-height:560px;overflow:auto}
</style></head><body>
<header><h1>📦 PO ค้างรับ — Aging Dashboard</h1><div class="sub" id="meta"></div></header>
<main>
<div class="tiles" id="tiles"></div>
<div class="grid">
  <div class="card"><h2>มูลค่า PO ค้างรับ (฿) แยกตามช่วงอายุ</h2><div id="ch-v"></div></div>
  <div class="card"><h2>จำนวน PO ค้างรับ แยกตามช่วงอายุ</h2><div id="ch-n"></div></div>
</div>
<div class="sub" style="margin:-6px 0 10px">คลิกแท่งเพื่อกรองช่วงอายุ · คลิกอีกครั้งเพื่อยกเลิก · ช่วงอายุนับจากวันนัดส่งเทียบวันที่สร้างไฟล์ · PO ที่มีหลายสินค้าอยู่คนละช่วงจะนับในทุกช่วงที่มี</div>
<div class="card"><h2>Vendor — คลิกเพื่อยืด/หุบดู PO</h2><div class="bar-row"><select id="vsort"><option value="over">เรียงตามมูลค่าที่เกินกำหนด</option><option value="all">เรียงตามมูลค่าทั้งหมด</option><option value="po">เรียงตามจำนวน PO</option></select><span class="sub" id="vinfo"></span><button id="vall">ยืดทั้งหมด</button></div>
  <div class="scroll" style="max-height:480px"><table id="vt"></table></div></div>
<div class="card"><h2>รายละเอียดรายบรรทัด</h2><div class="bar-row"><input id="q" placeholder="ค้นหา PO / vendor / สินค้า / รหัส" size="34"><select id="co"></select><select id="cat"></select><span class="sub" id="cnt"></span><button id="clr">ล้างตัวกรอง</button></div>
  <div class="scroll"><table id="dt"></table></div></div>
</main>
<script>
const D=/*__DATA__*/null;
const $=s=>document.querySelector(s),esc=x=>String(x==null?'':x).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const baht=v=>Number(v||0).toLocaleString('th-TH',{maximumFractionDigits:0});
let fb=null,fv=null,sortKey='d',sortDir=1,vOpen=new Set(),vAll=false;
const base=()=>D.rows.filter(r=>(!fb||r.b===fb)&&($('#co').value===''||r.co===$('#co').value)&&($('#cat').value===''||r.cg===$('#cat').value));
const nPO=rs=>new Set(rs.map(r=>r.po)).size;
function chart(el,items,f){const mx=Math.max(...items.map(i=>i.v),1),H=150;
  el.innerHTML='<div class="chart">'+items.map(i=>'<div class="col'+(fb===i.key?' on':'')+'" data-k="'+i.key+'" title="'+esc(i.label)+': '+f(i.v)+'"><div class="n">'+f(i.v)+'</div><div class="bar" style="height:'+(i.v>0?Math.max(2,Math.round(H*i.v/mx)):0)+'px;background:'+i.color+'"></div></div>').join('')+'</div><div class="labs">'+items.map(i=>'<div>'+esc(i.label)+'</div>').join('')+'</div>';
  el.querySelectorAll('.col').forEach(c=>c.onclick=()=>{fb=fb===c.dataset.k?null:c.dataset.k;render();});}
function render(){
  const all=D.rows,late=all.filter(r=>r.d!=null&&r.d<0);
  $('#meta').textContent=D.scope+' · สร้างเมื่อ '+D.generated+' · ข้อมูลฝังในไฟล์นี้ (ไม่ต้องใช้อินเทอร์เน็ต)';
  $('#tiles').innerHTML=[['มูลค่าค้างรับทั้งหมด',baht(all.reduce((a,r)=>a+r.val,0))+' ฿',nPO(all)+' PO',''],
    ['เกินกำหนดแล้ว',baht(late.reduce((a,r)=>a+r.val,0))+' ฿',nPO(late)+' PO','color:var(--bad)'],
    ['เกิน 90 วัน',baht(all.filter(r=>r.d!=null&&r.d<-90).reduce((a,r)=>a+r.val,0))+' ฿',nPO(all.filter(r=>r.d!=null&&r.d<-90))+' PO — น่าจะต้องตามจัดซื้อ','color:var(--bad)']]
    .map(t=>'<div class="tile"><span class="sub">'+t[0]+'</span><span class="big" style="'+t[3]+'">'+t[1]+'</span><span class="sub">'+t[2]+'</span></div>').join('');
  const co=$('#co');if(!co.options.length){co.innerHTML='<option value="">ทุกบริษัท</option>'+[...new Set(all.map(r=>r.co))].sort().map(c=>'<option>'+esc(c)+'</option>').join('');co.onchange=render;}
  const cat=$('#cat');if(!cat.options.length){const cl={};all.forEach(r=>cl[r.cg]=r.cl||r.cg);cat.innerHTML='<option value="">ทุกหมวด</option>'+Object.keys(cl).sort().map(k=>'<option value="'+esc(k)+'">'+esc(cl[k])+'</option>').join('');cat.onchange=render;}
  const inCo=all.filter(r=>($('#co').value===''||r.co===$('#co').value)&&($('#cat').value===''||r.cg===$('#cat').value));
  const items=D.buckets.map(b=>{const rs=inCo.filter(r=>r.b===b.key);return{key:b.key,label:b.label,color:b.color,v:rs.reduce((a,r)=>a+r.val,0),n:nPO(rs)}});
  chart($('#ch-v'),items,baht);chart($('#ch-n'),items.map(i=>({...i,v:i.n})),baht);
  // vendor
  const rs=base(),vm={};
  rs.forEach(r=>{const o=vm[r.v]=vm[r.v]||{v:r.v,all:0,over:0,pos:{}};o.all+=r.val;if(r.d!=null&&r.d<0)o.over+=r.val;
    const q=o.pos[r.po]=o.pos[r.po]||{po:r.po,co:r.co,val:0,d:null,items:[]};q.val+=r.val;if(r.d!=null&&(q.d==null||r.d<q.d))q.d=r.d;q.items.push(r.p+(r.c?' ('+r.c+')':''));});
  const sk=$('#vsort').value,vs=Object.values(vm).sort((a,b)=>sk==='all'?b.all-a.all:sk==='po'?Object.keys(b.pos).length-Object.keys(a.pos).length:b.over-a.over);
  $('#vinfo').textContent=vs.length+' vendor'+(fb?' · กรอง: '+D.buckets.find(b=>b.key===fb).label:'');
  $('#vt').innerHTML='<thead><tr><th>Vendor</th><th class="num">PO</th><th class="num">เกินกำหนด (฿)</th><th class="num">มูลค่าทั้งหมด (฿)</th></tr></thead><tbody>'+vs.map(o=>{
    const op=vAll||vOpen.has(o.v),ps=Object.values(o.pos).sort((a,b)=>(a.d==null)-(b.d==null)||a.d-b.d);
    return '<tr class="vrow" data-v="'+esc(o.v)+'"><td>'+(op?'▾':'▸')+' '+esc(o.v)+'</td><td class="num">'+ps.length+'</td><td class="num'+(o.over?' bad':'')+'">'+baht(o.over)+'</td><td class="num">'+baht(o.all)+'</td></tr>'
    +(op?'<tr><td colspan="4"><table class="sub-t"><thead><tr><th>เลข PO</th><th>บริษัท</th><th>สินค้า</th><th class="num">มูลค่า (฿)</th><th class="num">เกินกำหนด (วัน)</th></tr></thead><tbody>'
      +ps.map(q=>'<tr><td>'+esc(q.po)+'</td><td>'+esc(q.co)+'</td><td>'+esc(q.items.slice(0,3).join(', '))+(q.items.length>3?' … +'+(q.items.length-3):'')+'</td><td class="num">'+baht(q.val)+'</td><td class="num'+(q.d!=null&&q.d<0?' bad':'')+'">'+(q.d==null?'-':q.d<0?-q.d:0)+'</td></tr>').join('')+'</tbody></table></td></tr>':'');}).join('')+'</tbody>';
  document.querySelectorAll('.vrow').forEach(tr=>tr.onclick=()=>{const k=tr.dataset.v;vOpen.has(k)?vOpen.delete(k):vOpen.add(k);render();});
  // detail
  const t=$('#q').value.trim().toLowerCase();
  let dr=rs.filter(r=>!t||[r.po,r.v,r.p,r.c,r.co].join(' ').toLowerCase().includes(t));
  dr.sort((a,b)=>{const x=a[sortKey],y=b[sortKey];return (x==null)-(y==null)||(x>y?1:x<y?-1:0)*sortDir;});
  $('#cnt').textContent=dr.length+' รายการ';
  const cols=[['po','เลข PO'],['co','บริษัท'],['v','Vendor'],['p','สินค้า'],['c','รหัส'],['cg','หมวด'],['q','ค้างรับ'],['val','มูลค่า (฿)'],['od','วันที่สั่ง'],['eta','คาดว่าของเข้า'],['d','เกินกำหนด (วัน)']];
  $('#dt').innerHTML='<thead><tr>'+cols.map(c=>'<th data-k="'+c[0]+'">'+c[1]+(sortKey===c[0]?(sortDir>0?' ▲':' ▼'):'')+'</th>').join('')+'</tr></thead><tbody>'
    +dr.slice(0,1500).map(r=>'<tr><td>'+esc(r.po)+'</td><td>'+esc(r.co)+'</td><td>'+esc(r.v)+'</td><td>'+esc(r.p)+'</td><td>'+esc(r.c)+'</td><td title="'+esc(r.cl)+'">'+esc(r.cg)+'</td><td class="num">'+r.q+'</td><td class="num">'+baht(r.val)+'</td><td>'+esc(r.od)+'</td><td>'+esc(r.eta||'-')+'</td><td class="num'+(r.d!=null&&r.d<-3?' bad':'')+'">'+(r.d==null?'-':r.d<0?-r.d:0)+'</td></tr>').join('')+'</tbody>';
  document.querySelectorAll('#dt th').forEach(th=>th.onclick=()=>{const k=th.dataset.k;if(sortKey===k)sortDir=-sortDir;else{sortKey=k;sortDir=1;}render();});
}
$('#q').oninput=render;$('#vsort').onchange=render;
$('#clr').onclick=()=>{fb=null;$('#q').value='';$('#co').value='';$('#cat').value='';render();};
$('#vall').onclick=()=>{vAll=!vAll;$('#vall').textContent=vAll?'หุบทั้งหมด':'ยืดทั้งหมด';vOpen.clear();render();};
render();
</script></body></html>`;

if (require.main === module) {
  const [, , inp, out] = process.argv;
  if (!inp || !out) { console.error('usage: node build_po_dashboard.js input.json output.html'); process.exit(2); }
  const data = JSON.parse(fs.readFileSync(inp, 'utf8'));
  fs.writeFileSync(out, build(data), 'utf8');
  console.log('OK ' + out + ' rows=' + (data.rows || []).length);
}
module.exports = { build, BUCKETS };
