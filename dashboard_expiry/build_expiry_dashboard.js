#!/usr/bin/env node
/**
 * Dashboard "วันหมดอายุ" — Node.js (ไม่ใช้แพ็กเกจเสริม) · 4/11/2026 รอบ 7
 * HTML ไฟล์เดียว ข้อมูลฝังในไฟล์ ไม่โหลดอะไรจากอินเทอร์เน็ต — แนบอีเมลจากแท็บ ⏳ วันหมดอายุ
 *   node build_expiry_dashboard.js <input.json> <output.html>
 * input.json = {scope, generated, warn_days, buckets:[{label,lo,hi}], cats:[{key,label,color}], kinds:[{key,label,action}], rows:[...]}
 * เรียกจาก Python: odoo/po_dashboard.py → build_expiry_dashboard()
 */
'use strict';
const fs = require('fs');

function build(data) {
  const rows = (data.rows || []).map(r => ({
    p: r.product || '', pc: r.product_code || r.code || '', cg: r.category || 'OTHER', w: !!r.warranty,
    lot: r.lot || '', loc: r.location || '-', k: r.loc_kind || 'branch', co: r.company || '',
    q: Number(r.qty) || 0, u: r.uom || '', exp: r.exp || '', d: r.days == null ? null : Number(r.days),
    st: r.status || 'ok', val: Number(r.value) || 0, hc: r.cost_unit ? 1 : 0,
  }));
  const payload = Object.assign({}, data, { rows });
  const json = JSON.stringify(payload).replace(/</g, '\\u003c').replace(new RegExp('[\\u2028\\u2029]', 'g'), ' ');
  return TEMPLATE.replace('/*__DATA__*/null', () => json);
}

const TEMPLATE = `<!doctype html>
<html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>วันหมดอายุ — Expiry Dashboard</title>
<style>
:root{--bg:#f6f7f9;--panel:#fff;--line:#e5e7eb;--text:#111827;--muted:#6b7280;--bad:#dc2626;--warn:#d97706;--hover:#f3f4f6;--war:#6d28d9}
@media (prefers-color-scheme:dark){:root{--bg:#0f1115;--panel:#181b21;--line:#2a2f38;--text:#e5e7eb;--muted:#9ca3af;--bad:#f87171;--warn:#fbbf24;--hover:#20242c;--war:#a78bfa}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.45 "Segoe UI",Tahoma,sans-serif}
header{padding:16px 20px;border-bottom:1px solid var(--line);background:var(--panel)}h1{margin:0;font-size:18px}.sub{color:var(--muted);font-size:12px}
main{padding:16px 20px;max-width:1300px;margin:0 auto}
.tiles{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:14px}.tile{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:10px 16px;min-width:190px}
.tile .big{display:block;font-size:22px;font-weight:700}.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px;margin-bottom:14px}
.card h2{margin:0 0 8px;font-size:14px}.grid{display:flex;gap:16px;flex-wrap:wrap}.grid>*{flex:1;min-width:340px}
.chart{display:flex;align-items:flex-end;gap:18px;height:200px;border-bottom:1px solid var(--muted);padding:6px 10px 0}
.col{flex:1;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;height:100%;cursor:pointer;border-radius:4px}
.col:hover,.col.on{background:var(--hover)}.col .n{font-size:12px;font-weight:700}.stack{width:56%;max-width:70px;display:flex;flex-direction:column-reverse}
.labs{display:flex;gap:18px;padding:0 10px}.labs div{flex:1;text-align:center;font-size:11px;color:var(--muted);padding-top:4px}
.legend{font-size:12px;margin-top:6px}.legend span{margin-right:10px;white-space:nowrap;cursor:pointer}.legend i{display:inline-block;width:10px;height:10px;margin-right:3px}
.legend span.off{opacity:.35}
table{border-collapse:collapse;width:100%}th,td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{font-size:12px;color:var(--muted);position:sticky;top:0;background:var(--panel);cursor:pointer;user-select:none}.num{text-align:right;white-space:nowrap}
.row{cursor:pointer}.row:hover{background:var(--hover)}.bad{color:var(--bad);font-weight:700}.warn{color:var(--warn);font-weight:700}
.tag{display:inline-block;padding:0 6px;border-radius:8px;font-size:11px;background:var(--hover)}.war{color:var(--war)}
input,select,button{background:var(--panel);color:var(--text);border:1px solid var(--line);border-radius:6px;padding:6px 8px;font:inherit}button{cursor:pointer}
.bar-row{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:8px}.scroll{max-height:560px;overflow:auto}
.act{font-size:12px;color:var(--muted)}
</style></head><body>
<header><h1>⏳ วันหมดอายุ — Expiry Dashboard</h1><div class="sub" id="meta"></div></header>
<main>
<div class="tiles" id="tiles"></div>
<div class="grid">
  <div class="card"><h2>จำนวน lot ที่หมดอายุ แยกตามหมวด × ช่วงที่หมดมาแล้ว</h2><div id="ch-n"></div></div>
  <div class="card"><h2>มูลค่าของหมดอายุ (฿) แยกตามหมวด × ช่วงที่หมดมาแล้ว</h2><div id="ch-v"></div></div>
</div>
<div class="sub" style="margin:-6px 0 10px">คลิกแท่ง = กรองช่วงอายุ · คลิกหมวดใน legend = ซ่อน/แสดงหมวด · นับเฉพาะของหมดอายุที่ไม่ใช่สินค้า TIP (TIP = วันหมดประกัน แยกไว้) · 1 lot = สินค้า × lot × ที่เก็บ</div>
<div class="card"><h2>ของหมดอายุอยู่ที่ไหน → ควรทำอะไร <span class="sub">(คลิก location เพื่อดูรายการ)</span></h2><div id="kind"></div></div>
<div class="card"><h2>รายการทั้งหมด</h2><div class="bar-row"><input id="q" placeholder="ค้นหา สินค้า / รหัส / lot / location" size="34">
  <select id="fst"><option value="">ทุกสถานะ</option><option value="expired">หมดอายุแล้ว</option><option value="soon">ใกล้หมดอายุ</option><option value="watch">เฝ้าระวัง</option><option value="ok">ปกติ</option><option value="war">เฉพาะสินค้า TIP (Warranty)</option></select>
  <select id="fcat"></select><select id="fk"></select><span class="sub" id="cnt"></span><button id="clr">ล้างตัวกรอง</button></div>
  <div class="scroll"><table id="dt"></table></div></div>
</main>
<script>
const D=/*__DATA__*/null;
const $=s=>document.querySelector(s),esc=x=>String(x==null?'':x).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const baht=v=>Number(v||0).toLocaleString('th-TH',{maximumFractionDigits:0});
const CAT={};D.cats.forEach(c=>CAT[c.key]=c);const KIND={};D.kinds.forEach(k=>KIND[k.key]=k);
const ST={expired:'หมดอายุแล้ว',soon:'ใกล้หมดอายุ',watch:'เฝ้าระวัง',ok:'ปกติ'},STW={expired:'หมดประกัน',soon:'ใกล้หมดประกัน',watch:'เฝ้าระวัง (ประกัน)',ok:'ปกติ'};
const bucketOf=d=>{if(d==null||d>=0)return -1;const a=-d;for(let i=0;i<D.buckets.length;i++){const b=D.buckets[i];if(a>=b.lo&&(b.hi==null||a<=b.hi))return i;}return D.buckets.length-1;};
D.rows.forEach(r=>r.b=r.st==='expired'&&!r.w?bucketOf(r.d):-1);
let fb=-1,hidden=new Set(),open=new Set(),sortKey='d',sortDir=1;
const EXP=()=>D.rows.filter(r=>r.b>=0&&!hidden.has(r.cg));
function stacked(el,metric,f){
  const cats=D.cats.filter(c=>D.rows.some(r=>r.b>=0&&r.cg===c.key)),ex=EXP();
  const tot=D.buckets.map((_,i)=>ex.filter(r=>r.b===i).reduce((a,r)=>a+(metric==='v'?r.val:1),0)),mx=Math.max(...tot,1),H=160;
  el.innerHTML='<div class="chart">'+D.buckets.map((b,i)=>{const h=Math.round(H*tot[i]/mx);
    return '<div class="col'+(fb===i?' on':'')+'" data-i="'+i+'"><div class="n">'+f(tot[i])+'</div><div class="stack" style="height:'+h+'px">'+
    cats.filter(c=>!hidden.has(c.key)).map(c=>{const v=ex.filter(r=>r.b===i&&r.cg===c.key).reduce((a,r)=>a+(metric==='v'?r.val:1),0);
      return v>0?'<div title="'+esc(c.label)+': '+f(v)+'" style="background:'+c.color+';height:'+(tot[i]?(100*v/tot[i]):0)+'%"></div>':'';}).join('')+'</div></div>';}).join('')+
    '</div><div class="labs">'+D.buckets.map(b=>'<div>'+esc(b.label)+'</div>').join('')+'</div><div class="legend">'+
    cats.map(c=>'<span data-c="'+c.key+'" class="'+(hidden.has(c.key)?'off':'')+'"><i style="background:'+c.color+'"></i>'+esc(c.label)+'</span>').join('')+'</div>';
  el.querySelectorAll('.col').forEach(c=>c.onclick=()=>{const i=+c.dataset.i;fb=fb===i?-1:i;render();});
  el.querySelectorAll('.legend span').forEach(s=>s.onclick=()=>{const k=s.dataset.c;hidden.has(k)?hidden.delete(k):hidden.add(k);render();});
}
function render(){
  const all=D.rows,ex=EXP().filter(r=>fb<0||r.b===fb),war=all.filter(r=>r.w&&r.st==='expired'),soon=all.filter(r=>r.st==='soon'&&!r.w);
  $('#meta').textContent=(D.scope||'')+' · สร้างเมื่อ '+D.generated+' · ข้อมูลฝังในไฟล์นี้ (ไม่ต้องใช้อินเทอร์เน็ต)';
  const kv=k=>ex.filter(r=>r.k===k);
  $('#tiles').innerHTML=[['ของหมดอายุ'+(fb>=0?' ('+D.buckets[fb].label+')':''),ex.length.toLocaleString()+' lot',baht(ex.reduce((a,r)=>a+r.val,0))+' ฿','color:var(--bad)'],
    ['อยู่สาขา/ห้องทรีตเมนต์',kv('branch').length+' lot',baht(kv('branch').reduce((a,r)=>a+r.val,0))+' ฿ — ส่งคืนคลัง',''],
    ['อยู่คลังกลาง',kv('warehouse').length+' lot',baht(kv('warehouse').reduce((a,r)=>a+r.val,0))+' ฿ — ทำลาย/คืน vendor',''],
    ['พักรอคืน/ทำลาย',kv('quarantine').length+' lot',baht(kv('quarantine').reduce((a,r)=>a+r.val,0))+' ฿ — เร่งปิดงาน',''],
    ['ใกล้หมดอายุ (≤'+D.warn_days+' วัน)',soon.length+' lot',baht(soon.reduce((a,r)=>a+r.val,0))+' ฿','color:var(--warn)'],
    ['สินค้า TIP หมดประกัน',war.length+' lot','Warranty Expire — ไม่นับเป็นของหมดอายุ','color:var(--war)']]
    .map(t=>'<div class="tile"><span class="sub">'+t[0]+'</span><span class="big" style="'+t[3]+'">'+t[1]+'</span><span class="sub">'+t[2]+'</span></div>').join('');
  stacked($('#ch-n'),'n',v=>Math.round(v).toLocaleString());stacked($('#ch-v'),'v',baht);
  // where → action
  let h='<table><thead><tr><th>Location</th><th>บริษัท</th><th class="num">lot</th><th class="num">มูลค่า (฿)</th><th class="num">หมดมานานสุด (วัน)</th></tr></thead><tbody>';
  D.kinds.forEach(k=>{const rs=ex.filter(r=>r.k===k.key);if(!rs.length)return;
    h+='<tr><td colspan="5" style="background:var(--hover)"><b>'+esc(k.label)+'</b> — '+rs.length+' lot · '+baht(rs.reduce((a,r)=>a+r.val,0))+' ฿<div class="act">👉 '+esc(k.action)+'</div></td></tr>';
    const lm={};rs.forEach(r=>{const o=lm[r.loc]=lm[r.loc]||{loc:r.loc,co:r.co,n:0,v:0,mx:0,rs:[]};o.n++;o.v+=r.val;o.mx=Math.max(o.mx,-r.d);o.rs.push(r);});
    Object.values(lm).sort((a,b)=>b.v-a.v||b.n-a.n).forEach(o=>{const op=open.has(o.loc);
      h+='<tr class="row" data-l="'+esc(o.loc)+'"><td>'+(op?'▾':'▸')+' '+esc(o.loc)+'</td><td>'+esc(o.co)+'</td><td class="num">'+o.n+'</td><td class="num">'+baht(o.v)+'</td><td class="num bad">'+o.mx+'</td></tr>';
      if(op)h+='<tr><td colspan="5"><table><thead><tr><th>สินค้า</th><th>หมวด</th><th>Lot</th><th class="num">จำนวน</th><th>วันหมดอายุ</th><th class="num">หมดมาแล้ว (วัน)</th><th class="num">มูลค่า (฿)</th></tr></thead><tbody>'+
        o.rs.sort((a,b)=>a.d-b.d).map(r=>'<tr><td>'+esc(r.p)+' <span class="sub">('+esc(r.pc)+')</span></td><td>'+esc(r.cg)+'</td><td>'+esc(r.lot)+'</td><td class="num">'+r.q+' '+esc(r.u)+'</td><td>'+esc(r.exp)+'</td><td class="num bad">'+(-r.d)+'</td><td class="num">'+(r.hc?baht(r.val):'-')+'</td></tr>').join('')+'</tbody></table></td></tr>';});});
  $('#kind').innerHTML=ex.length?h+'</tbody></table>':'<div class="sub">ไม่มีของหมดอายุในตัวกรองนี้ 🎉</div>';
  document.querySelectorAll('#kind .row').forEach(tr=>tr.onclick=()=>{const l=tr.dataset.l;open.has(l)?open.delete(l):open.add(l);render();});
  // detail
  const fc=$('#fcat'),fk=$('#fk');
  if(!fc.options.length){fc.innerHTML='<option value="">ทุกหมวด</option>'+D.cats.filter(c=>all.some(r=>r.cg===c.key)).map(c=>'<option value="'+c.key+'">'+esc(c.label)+'</option>').join('');
    fk.innerHTML='<option value="">ทุกที่เก็บ</option>'+D.kinds.map(k=>'<option value="'+k.key+'">'+esc(k.label)+'</option>').join('');}
  const t=$('#q').value.trim().toLowerCase(),fs=$('#fst').value;
  let dr=all.filter(r=>(!fs||(fs==='war'?r.w:r.st===fs))&&(!fc.value||r.cg===fc.value)&&(!fk.value||r.k===fk.value)&&(!t||[r.p,r.pc,r.lot,r.loc].join(' ').toLowerCase().includes(t)));
  dr.sort((a,b)=>{const x=a[sortKey],y=b[sortKey];return (x==null)-(y==null)||(x>y?1:x<y?-1:0)*sortDir;});
  $('#cnt').textContent=dr.length.toLocaleString()+' แถว'+(dr.length>2000?' (แสดง 2,000 แรก)':'');
  const cols=[['st','สถานะ'],['p','สินค้า'],['cg','หมวด'],['lot','Lot'],['loc','Location'],['k','ที่เก็บ'],['q','จำนวน'],['exp','วันหมดอายุ / Warranty'],['d','เหลือ (วัน)'],['val','มูลค่า (฿)']];
  $('#dt').innerHTML='<thead><tr>'+cols.map(c=>'<th data-k="'+c[0]+'">'+c[1]+(sortKey===c[0]?(sortDir>0?' ▲':' ▼'):'')+'</th>').join('')+'</tr></thead><tbody>'+
    dr.slice(0,2000).map(r=>'<tr><td class="'+(r.w?'war':r.st==='expired'?'bad':r.st==='soon'?'warn':'')+'">'+(r.w?STW:ST)[r.st]+'</td><td>'+esc(r.p)+' <span class="sub">('+esc(r.pc)+')</span>'+(r.w?' <span class="tag war">🛡 Warranty Expire</span>':'')+'</td><td>'+esc(r.cg)+'</td><td>'+esc(r.lot)+'</td><td>'+esc(r.loc)+'</td><td>'+esc((KIND[r.k]||{}).label||r.k)+'</td><td class="num">'+r.q+' '+esc(r.u)+'</td><td>'+esc(r.exp||'-')+'</td><td class="num'+(r.d!=null&&r.d<0?' bad':'')+'">'+(r.d==null?'-':r.d)+'</td><td class="num">'+(r.hc?baht(r.val):'-')+'</td></tr>').join('')+'</tbody>';
  document.querySelectorAll('#dt th').forEach(th=>th.onclick=()=>{const k=th.dataset.k;if(sortKey===k)sortDir=-sortDir;else{sortKey=k;sortDir=1;}render();});
}
$('#q').oninput=render;$('#fst').onchange=render;$('#fcat').onchange=render;$('#fk').onchange=render;
$('#clr').onclick=()=>{fb=-1;hidden.clear();$('#q').value='';$('#fst').value='';$('#fcat').value='';$('#fk').value='';render();};
render();
</script></body></html>`;

if (require.main === module) {
  const [, , inp, out] = process.argv;
  if (!inp || !out) { console.error('usage: node build_expiry_dashboard.js input.json output.html'); process.exit(2); }
  const data = JSON.parse(fs.readFileSync(inp, 'utf8'));
  fs.writeFileSync(out, build(data), 'utf8');
  console.log('OK ' + out + ' rows=' + (data.rows || []).length);
}
module.exports = { build };
