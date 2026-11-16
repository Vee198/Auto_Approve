#!/usr/bin/env node
/**
 * [รอบ 18 · 14/11/2026: ธีม SLC + โลโก้ + สวิตช์ภาษา ไทย/English — ดู CLAUDE.md] Dashboard รวม (แท็บ 📦 PO ค้างรับ | ⏳ วันหมดอายุ | 🔄 FIFO) — Node.js ไม่ใช้แพ็กเกจเสริม · 4/11/2026 รอบ 8
 * HTML ไฟล์เดียว ข้อมูลฝังในไฟล์ ไม่โหลดอะไรจากอินเทอร์เน็ต — แนบอีเมลรวมจากแท็บ PO ค้างรับ
 *   node build_dashboard.js <input.json> <output.html>
 * input.json = {generated, po:{scope, rows:[...]}, ex:{scope, warn_days, buckets, cats, kinds, rows:[...]}}
 * เรียกจาก Python: odoo/po_dashboard.py → build_combined_dashboard()
 * ส่วนหมดอายุ = cross-filter: คลิกแท่ง/ชั้นหมวดในแท่ง/legend/ช่อง heat map/การ์ดที่เก็บ/location → ทุกภาพและตารางเปลี่ยนตาม
 */
'use strict';
const fs = require('fs');
const path = require('path');

// โลโก้ SLC (slc_logo.png ข้างไฟล์นี้) ฝังเป็น data URI — ไม่มีไฟล์ = ใช้ภาพโปร่งใส 1px (Dashboard ยังเปิดได้)
function logoURI() {
  try { return 'data:image/png;base64,' + fs.readFileSync(path.join(__dirname, 'slc_logo.png')).toString('base64'); }
  catch (e) { return 'data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw=='; }
}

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
  const kp = data.kp || null;
  const payload = { generated: data.generated || '', po: Object.assign({}, data.po || {}, { rows: po, buckets: PO_BUCKETS }),
    ex: Object.assign({}, data.ex || {}, { rows: ex }), ff, kp };
  const json = JSON.stringify(payload).replace(/</g, '\\u003c').replace(new RegExp('[\\u2028\\u2029]', 'g'), ' ');
  const logo = logoURI();
  return TEMPLATE.replace('/*__DATA__*/null', () => json).split('/*__LOGO__*/').join(logo);
}

const TEMPLATE = `<!doctype html>
<html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PO ค้างรับ · วันหมดอายุ · FIFO — Dashboard</title>
<style>
/* ===== SLC theme (รอบ 18 · 14/11/2026) — เขียวฟ้าโลโก้ SLC + ทองแชมเปญ + กระจกฝ้า แสง/เงา ===== */
:root{--bg:#f1f9fb;--panel:#ffffff;--line:#d9ebf1;--text:#12303b;--muted:#5d7885;--bad:#d1334a;--warn:#c98512;--good:#12975f;--hover:#e8f6fa;--war:#6d4bd8;--acc:#2caac9;--sel:#1b8fae;
 --teal:#2caac9;--teal2:#168aa8;--navy:#0d3a4d;--gold:#c9a24b;--gold2:#f3e2a6;--glow:rgba(44,170,201,.38);--thbg:linear-gradient(180deg,#f4fcfe,#e3f4f9);
 --shadow:0 1px 0 rgba(255,255,255,.95) inset,0 12px 30px rgba(22,120,150,.10),0 2px 6px rgba(22,120,150,.07);--hdr:linear-gradient(135deg,rgba(255,255,255,.93),rgba(222,246,251,.90) 55%,rgba(244,236,255,.88))}
@media (prefers-color-scheme:dark){:root{--bg:#06131a;--panel:#0d2230;--line:#1d3a4a;--text:#e3f1f6;--muted:#8fb0bd;--bad:#ff7d8f;--warn:#f3bf56;--good:#4fe0a2;--hover:#12313f;--war:#b9a2ff;--acc:#52c9e6;--sel:#52c9e6;
 --navy:#bfeaf5;--gold:#e0bb63;--gold2:#f6e7b4;--glow:rgba(82,201,230,.35);--thbg:linear-gradient(180deg,#12303e,#0d2430);
 --shadow:0 1px 0 rgba(255,255,255,.05) inset,0 14px 34px rgba(0,0,0,.45),0 0 0 1px rgba(82,201,230,.05);--hdr:linear-gradient(135deg,rgba(11,32,44,.94),rgba(10,40,54,.90) 55%,rgba(30,22,52,.88))}}
*{box-sizing:border-box}
body{margin:0;color:var(--text);font:14px/1.5 "Segoe UI",Tahoma,sans-serif;background-color:var(--bg);background-attachment:fixed;
 background-image:radial-gradient(900px 440px at 6% -6%,rgba(44,170,201,.22),transparent 62%),radial-gradient(800px 420px at 100% 0%,rgba(190,160,240,.16),transparent 62%),radial-gradient(760px 520px at 55% 112%,rgba(243,226,166,.20),transparent 62%);position:relative;min-height:100vh}
body::before{content:"";position:fixed;right:-60px;bottom:-40px;width:560px;height:560px;background:url(/*__LOGO__*/) no-repeat center/contain;opacity:.055;pointer-events:none;z-index:0;filter:saturate(1.2)}
header,main,footer{position:relative;z-index:1}
header{padding:12px 24px 0;background:var(--hdr);backdrop-filter:blur(12px) saturate(1.3);-webkit-backdrop-filter:blur(12px) saturate(1.3);position:sticky;top:0;z-index:5;border-bottom:1px solid rgba(44,170,201,.28);box-shadow:0 10px 34px rgba(22,120,150,.14),0 1px 0 rgba(255,255,255,.7) inset}
header::after{content:"";position:absolute;left:0;right:0;bottom:-2px;height:2px;background:linear-gradient(90deg,transparent,var(--gold) 18%,var(--gold2) 50%,var(--gold) 82%,transparent);opacity:.9;box-shadow:0 0 12px rgba(201,162,75,.55)}
.top{display:flex;justify-content:space-between;align-items:center;gap:14px;flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:14px}
.logo{height:50px;width:auto;filter:drop-shadow(0 3px 8px var(--glow)) drop-shadow(0 0 1px rgba(255,255,255,.9))}
.ttl{display:flex;flex-direction:column;gap:1px}
h1{margin:0;font:600 21px/1.2 Georgia,"Palatino Linotype","Times New Roman","Segoe UI",serif;letter-spacing:.3px;background:linear-gradient(100deg,var(--navy),var(--teal2) 45%,var(--teal) 70%,#8f7bd8);-webkit-background-clip:text;background-clip:text;color:transparent;text-shadow:0 1px 14px rgba(44,170,201,.18)}
.brandline{font-size:11px;letter-spacing:3px;text-transform:uppercase;color:var(--gold);font-weight:600;text-shadow:0 0 10px rgba(201,162,75,.35)}
.right{display:flex;align-items:flex-end;flex-direction:column;gap:6px}
.lang{display:inline-flex;border:1px solid rgba(44,170,201,.45);border-radius:999px;padding:2px;background:rgba(255,255,255,.55);box-shadow:0 2px 10px rgba(44,170,201,.18),inset 0 1px 0 rgba(255,255,255,.8)}
@media (prefers-color-scheme:dark){.lang{background:rgba(12,36,48,.7)}}
.lang button{border:0;border-radius:999px;background:transparent;color:var(--muted);padding:3px 14px;font-weight:700;font-size:12px;letter-spacing:.3px;cursor:pointer;transition:all .2s}
.lang button.on{background:linear-gradient(135deg,var(--teal),var(--teal2));color:#fff;box-shadow:0 3px 12px var(--glow)}
.lang button:not(.on):hover{color:var(--text);background:var(--hover)}
.asof{text-align:right;font-size:12.5px;color:var(--muted);line-height:1.35}.asof b{color:var(--text);font-size:14px}
.asof .src{font-size:11px;color:var(--teal2);font-style:italic;opacity:.95}
.sub{color:var(--muted);font-size:12px}
.tabs{display:flex;gap:6px;margin-top:10px}
.tabs button{border:1px solid var(--line);border-bottom:none;border-radius:12px 12px 0 0;background:rgba(255,255,255,.55);padding:9px 20px;font-weight:700;cursor:pointer;color:var(--muted);transition:all .2s;letter-spacing:.2px}
@media (prefers-color-scheme:dark){.tabs button{background:rgba(13,34,48,.6)}}
.tabs button:hover{color:var(--text);background:var(--hover)}
.tabs button.on{background:var(--panel);color:var(--navy);box-shadow:inset 0 3px 0 var(--teal),0 -6px 18px var(--glow);border-color:rgba(44,170,201,.4)}
main{padding:20px 24px 8px;max-width:1340px;margin:0 auto}section{display:none}section.on{display:block;animation:rise .35s ease both}
@keyframes rise{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
.tiles{display:flex;gap:14px;flex-wrap:wrap;margin-bottom:16px}
.tile{position:relative;overflow:hidden;background:linear-gradient(160deg,var(--panel),var(--hover));border:1px solid var(--line);border-radius:16px;padding:12px 18px;min-width:190px;cursor:pointer;box-shadow:var(--shadow);transition:transform .2s,box-shadow .25s,border-color .2s}
.tile::before{content:"";position:absolute;left:0;top:0;bottom:0;width:4px;background:linear-gradient(180deg,var(--teal),var(--gold));opacity:.85}
.tile::after{content:"";position:absolute;top:-60%;left:-40%;width:35%;height:220%;background:linear-gradient(100deg,transparent,rgba(255,255,255,.55),transparent);transform:translateX(-120%) rotate(18deg);transition:transform .8s ease;pointer-events:none}
.tile:hover{transform:translateY(-3px);border-color:rgba(44,170,201,.55);box-shadow:var(--shadow),0 10px 28px var(--glow)}.tile:hover::after{transform:translateX(520%) rotate(18deg)}
.tile.sel{border-color:var(--teal);box-shadow:0 0 0 3px rgba(44,170,201,.25),0 12px 32px var(--glow),var(--shadow)}
.tile .big{display:block;font-size:24px;font-weight:800;letter-spacing:.2px;text-shadow:0 2px 10px rgba(44,170,201,.14)}
.card{position:relative;background:var(--panel);border:1px solid var(--line);border-radius:18px;padding:16px 18px;margin-bottom:18px;box-shadow:var(--shadow)}
.card::before{content:"";position:absolute;left:22px;right:22px;top:0;height:2px;background:linear-gradient(90deg,transparent,var(--teal),var(--gold),var(--teal),transparent);opacity:.7;border-radius:2px}
.card h2{margin:0 0 10px;font-size:14.5px;letter-spacing:.2px}.card h2::before{content:"◆";color:var(--gold);margin-right:8px;font-size:9px;vertical-align:middle;text-shadow:0 0 8px rgba(201,162,75,.6)}
.chart{display:flex;align-items:flex-end;gap:16px;height:228px;border-bottom:1px solid var(--muted);padding:6px 10px 0;background:repeating-linear-gradient(180deg,transparent 0 41px,rgba(44,170,201,.10) 41px 42px)}
.col{flex:1;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;height:100%;cursor:pointer;border-radius:8px;transition:background .2s}
.col:hover{background:var(--hover)}.col.on{background:var(--hover);outline:2px solid var(--sel);box-shadow:0 0 18px var(--glow)}.col.dim{opacity:.35}
.col .n{font-size:12px;font-weight:700}.bar{position:relative;width:56%;max-width:84px;border-radius:7px 7px 0 0;box-shadow:0 8px 18px rgba(0,0,0,.16),0 0 14px rgba(255,255,255,.12) inset;transition:filter .2s}
.bar::after,.gb .b::after{content:"";position:absolute;inset:0;border-radius:inherit;background:linear-gradient(90deg,rgba(255,255,255,.42),rgba(255,255,255,0) 42%,rgba(0,0,0,.12));pointer-events:none}
.col:hover .bar{filter:brightness(1.12) saturate(1.1)}
.grp{flex:1;display:flex;align-items:flex-end;justify-content:center;gap:3px;height:100%;border-radius:8px;padding:0 4px}.grp.on{background:var(--hover);outline:2px solid var(--sel)}.grp.dim{opacity:.35}
.gb{flex:1;max-width:46px;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;height:100%;cursor:pointer}
.gb .lbl{font-size:10px;font-weight:700;white-space:nowrap;margin-bottom:2px}.gb .b{position:relative;width:100%;border-radius:5px 5px 0 0;box-shadow:0 6px 14px rgba(0,0,0,.15)}.gb:hover .b{filter:brightness(1.15)}.gb.sel .b{outline:2px solid var(--text)}.gb.dim{opacity:.3}
.labs{display:flex;gap:16px;padding:0 10px}.labs div{flex:1;text-align:center;font-size:11px;color:var(--muted);padding-top:5px;cursor:pointer}
.legend{font-size:12px;margin-top:10px}.legend span{margin-right:12px;white-space:nowrap;cursor:pointer}.legend i{display:inline-block;width:10px;height:10px;margin-right:4px;border-radius:3px;box-shadow:0 0 6px rgba(0,0,0,.2)}.legend span.sel{font-weight:700;text-decoration:underline}
table{border-collapse:collapse;width:100%}th,td{padding:7px 9px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{font-size:12px;color:var(--teal2);font-weight:700;position:sticky;top:0;background:var(--thbg);cursor:pointer;user-select:none;z-index:1;letter-spacing:.2px;box-shadow:0 1px 0 var(--line)}th:hover{color:var(--navy)}.num{text-align:right;white-space:nowrap}
.row{cursor:pointer;transition:background .15s}.row:hover{background:var(--hover)}.row.sel{background:var(--hover);box-shadow:inset 3px 0 0 var(--sel)}
.kh td{background:var(--hover)}.bad{color:var(--bad);font-weight:700}.warn{color:var(--warn);font-weight:700}.good{color:var(--good);font-weight:700}.war{color:var(--war)}
.tag{display:inline-block;padding:0 7px;border-radius:9px;font-size:11px;background:var(--hover);border:1px solid var(--line)}
input,select,button{background:var(--panel);color:var(--text);border:1px solid var(--line);border-radius:10px;padding:6px 10px;font:inherit;transition:border-color .2s,box-shadow .2s}
input:focus,select:focus{outline:none;border-color:var(--teal);box-shadow:0 0 0 3px rgba(44,170,201,.22)}button{cursor:pointer}
#x-all:hover{border-color:var(--teal);box-shadow:0 0 12px var(--glow)}
.bar-row{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:10px}.scroll{max-height:620px;overflow:auto;border-radius:10px}
.scroll::-webkit-scrollbar{width:10px;height:10px}.scroll::-webkit-scrollbar-thumb{background:linear-gradient(180deg,var(--teal),var(--teal2));border-radius:8px;border:2px solid var(--panel)}
.chips{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin:-4px 0 14px;min-height:22px}.chip{background:linear-gradient(135deg,var(--teal),var(--teal2));color:#fff;border-radius:14px;padding:2px 12px;font-size:12px;cursor:pointer;box-shadow:0 3px 10px var(--glow)}
.hm td,.hm th{text-align:center;padding:4px 6px;font-size:12px;border:1px solid var(--line)}.hm th.l,.hm td.l{text-align:left;white-space:nowrap}
.hm td.c{cursor:pointer;min-width:62px}.hm td.c:hover{outline:2px solid var(--text)}.hm td.sel{outline:3px solid var(--sel)}
.act{font-size:12px;color:var(--muted);font-weight:400}.hb{height:14px;border-radius:4px;display:inline-block;vertical-align:middle;box-shadow:0 2px 6px rgba(0,0,0,.15)}
footer{text-align:center;padding:18px 0 28px;color:var(--gold);font-size:11px;letter-spacing:4px;text-transform:uppercase;font-weight:600;text-shadow:0 0 10px rgba(201,162,75,.35)}
footer::before{content:"";display:block;width:120px;height:1px;margin:0 auto 12px;background:linear-gradient(90deg,transparent,var(--gold),transparent)}
@media (max-width:760px){header{padding:10px 14px 0}.logo{height:40px}h1{font-size:17px}main{padding:14px}.right{align-items:flex-start}}
@media (prefers-reduced-motion:reduce){section.on{animation:none}.tile,.tile::after{transition:none}}

</style></head><body>
<header><div class="top"><div class="brand"><img class="logo" src="/*__LOGO__*/" alt="SLC"><div class="ttl"><h1>PO ค้างรับ · วันหมดอายุ · FIFO</h1><div class="brandline">SLC · DPM Team</div></div></div>
<div class="right"><div class="lang" role="group" aria-label="Language"><button type="button" data-l="th">ไทย</button><button type="button" data-l="en">English</button></div><div class="asof" id="asof"></div></div></div>
<div class="tabs"><button data-t="po" class="on">📦 PO ค้างรับ</button><button data-t="ex">⏳ วันหมดอายุ</button><button data-t="ff">🔄 FIFO Analysis</button><button data-t="kp">⏱ PR → PO</button></div></header>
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
<section id="s-kp">
  <div class="chips" id="k-chips"></div>
  <div class="tiles" id="k-tiles"></div>
  <div class="card"><h2>จำนวน PR แยกตามระยะเวลาที่ใช้เปิด PO <span class="sub">— คลิกแท่ง = กรอง · นับจาก PR approved ครบ → PO ถูกสร้าง (วัน)</span></h2><div id="k-bars"></div></div>
  <div class="card"><h2>แยกตาม Buyer <span class="sub">— เรียงตามค่าเฉลี่ยวัน (มาก→น้อย) · คลิกแถว = กรอง</span></h2><div class="scroll" style="max-height:420px" id="k-buyer"></div></div>
  <div class="card"><h2>PR ที่ approved แล้วแต่ยังไม่เปิด PO (ค้าง) <span class="sub">— เรียงตามอายุที่รอ</span></h2><div class="scroll" style="max-height:420px" id="k-pend"></div></div>
  <div class="card"><h2>รายใบ PR → PO</h2><div class="bar-row"><input id="k-q" placeholder="ค้นหา PR / PO / Buyer / Vendor / ผู้ขอ" size="34"><span class="sub" id="k-cnt"></span></div><div class="scroll"><table id="k-dt"></table></div></div>
  <div class="sub" id="k-note"></div>
</section>
</main>
<footer>SLC Group · DPM Team</footer>
<script>
const D=/*__DATA__*/null;
const $=s=>document.querySelector(s),esc=x=>String(x==null?'':x).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const baht=v=>Number(v||0).toLocaleString('th-TH',{maximumFractionDigits:0}),num=v=>Math.round(v).toLocaleString();
const short=v=>v>=1e6?(v/1e6).toFixed(v>=1e7?0:1)+'M':v>=1e3?Math.round(v/1e3)+'K':String(Math.round(v));
document.querySelectorAll('.tabs button').forEach(b=>b.onclick=()=>{document.querySelectorAll('.tabs button').forEach(x=>x.classList.toggle('on',x===b));
  document.querySelectorAll('section').forEach(s=>s.classList.toggle('on',s.id==='s-'+b.dataset.t));});
/* ---------- เรียงได้ทุกตาราง (รอบ 16): คลิกหัวคอลัมน์ = เรียง · คลิกซ้ำ = สลับ ▲/▼ · ว่าง/ไม่มีค่า อยู่ท้ายเสมอ ---------- */
const SO={};
function th(id,k,label,cls,desc){const s=SO[id],on=s&&s.k===k;return '<th data-s="'+id+'" data-k="'+k+'"'+(desc?' data-d="-1"':'')+(cls?' class="'+cls+'"':'')+TT(' title="คลิกเพื่อเรียง">')+label+(on?(s.d>0?' ▲':' ▼'):'')+'</th>';}
function ord(id,arr,get){const s=SO[id],g=s&&get[s.k];if(!g)return arr;
  return arr.slice().sort((a,b)=>{const x=g(a),y=g(b),nx=x==null||x==='',ny=y==null||y==='';if(nx||ny)return nx-ny;
    return (typeof x==='number'&&typeof y==='number'?x-y:String(x).localeCompare(String(y),'th',{numeric:true}))*s.d;});}
document.addEventListener('click',e=>{const t=e.target.closest&&e.target.closest('th[data-s]');if(!t)return;const id=t.dataset.s,k=t.dataset.k,s=SO[id];
  SO[id]=s&&s.k===k?{k:k,d:-s.d}:{k:k,d:t.dataset.d?-1:1};({p:pRender,x:xRender,f:fRender,k:kRender})[id[0]]();});
const PQG={po:q=>q.po,co:q=>q.co,items:q=>q.items[0],val:q=>q.val,d:q=>q.d==null?null:-q.d},STR={expired:0,soon:1,watch:2,ok:3};
function chips(el,list,onX,onAll,hint){el.innerHTML=list.length?TT('<span class="sub">กรองอยู่:</span>')+list.map(c=>'<span class="chip" data-k="'+c[0]+'">'+esc(c[1])+' ✕</span>').join('')+TT('<span class="chip" data-k="*" style="background:var(--muted)">ล้างทั้งหมด</span>'):'<span class="sub">'+hint+'</span>';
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
const pCardLbl={get late(){return TT('เกินกำหนดแล้ว')},get o90(){return TT('เกิน 90 วัน')},get ok(){return TT('ยังไม่ถึงกำหนด/ไม่มีวันนัด')}};
function pBase(skipB){return P.rows.filter(r=>(skipB||PF.b<0||r.b===PF.b)&&(!PF.card||pCard[PF.card](r))&&($('#p-co').value===''||r.co===$('#p-co').value)&&($('#p-cat').value===''||r.cg===$('#p-cat').value));}
function pTileBase(){return P.rows.filter(r=>(PF.b<0||r.b===PF.b)&&($('#p-co').value===''||r.co===$('#p-co').value)&&($('#p-cat').value===''||r.cg===$('#p-cat').value));}
function pRender(){
  const co=$('#p-co'),cat=$('#p-cat');
  if(!co.options.length){co.innerHTML=TT('<option value="">ทุกบริษัท</option>')+[...new Set(P.rows.map(r=>r.co))].sort().map(c=>'<option>'+esc(c)+'</option>').join('');
    const cl={};P.rows.forEach(r=>cl[r.cg]=r.cl||r.cg);cat.innerHTML=TT('<option value="">ทุกหมวด</option>')+Object.keys(cl).sort().map(k=>'<option value="'+esc(k)+'">'+esc(cl[k])+'</option>').join('');}
  co.options[0].textContent=TT('ทุกบริษัท');cat.options[0].textContent=TT('ทุกหมวด');
  const ch=[];if(PF.card)ch.push(['card',pCardLbl[PF.card]]);if(PF.b>=0)ch.push(['b',P.buckets[PF.b].label]);if(co.value)ch.push(['co',co.value]);if(cat.value)ch.push(['cat',cat.value]);
  chips($('#p-chips'),ch,k=>{if(k==='b')PF.b=-1;else if(k==='card')PF.card='';else $('#p-'+k).value='';pRender();},()=>{PF.b=-1;PF.card='';co.value='';cat.value='';$('#p-q').value='';pRender();},TT('คลิกการ์ด / แท่งกราฟ เพื่อกรอง — ทุกส่วนในแท็บนี้เปลี่ยนตาม'));
  const tb=pTileBase(),sm=rs=>baht(rs.reduce((a,r)=>a+r.val,0))+' ฿';
  const late=tb.filter(pCard.late),o90=tb.filter(pCard.o90),okr=tb.filter(pCard.ok);
  $('#p-tiles').innerHTML=tile(TT('มูลค่าค้างรับทั้งหมด'),sm(tb),nPO(tb)+' PO','','',!PF.card)+tile(TT('ยังไม่ถึงกำหนด / ไม่มีวันนัด'),sm(okr),nPO(okr)+' PO','color:var(--good)','ok',PF.card==='ok')+
    tile(TT('เกินกำหนดแล้ว'),sm(late),nPO(late)+' PO','color:var(--bad)','late',PF.card==='late')+tile(TT('เกิน 90 วัน'),sm(o90),nPO(o90)+TT(' PO — น่าจะต้องตามจัดซื้อ'),'color:var(--bad)','o90',PF.card==='o90');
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
  $('#p-vt').innerHTML='<thead><tr>'+th('pv','v','Vendor')+th('pv','n','PO','num',1)+th('pv','over',TT('เกินกำหนด (฿)'),'num',1)+th('pv','all',TT('มูลค่าทั้งหมด (฿)'),'num',1)+'</tr></thead><tbody>'+vs.map(o=>{const op=pOpen.has(o.v),ps=ord('pq',Object.values(o.pos).sort((a,b)=>(a.d==null)-(b.d==null)||a.d-b.d),PQG);
    return '<tr class="row" data-v="'+esc(o.v)+'"><td>'+(op?'▾':'▸')+' '+esc(o.v)+'</td><td class="num">'+ps.length+'</td><td class="num'+(o.over?' bad':'')+'">'+baht(o.over)+'</td><td class="num">'+baht(o.all)+'</td></tr>'+
    (op?'<tr><td colspan="4"><table><thead><tr>'+th('pq','po',TT('เลข PO'))+th('pq','co',TT('บริษัท'))+th('pq','items',TT('สินค้า'))+th('pq','val',TT('มูลค่า (฿)'),'num',1)+th('pq','d',TT('เกินกำหนด (วัน)'),'num',1)+'</tr></thead><tbody>'+ps.map(q=>'<tr><td>'+esc(q.po)+'</td><td>'+esc(q.co)+'</td><td>'+esc(q.items.slice(0,3).join(', '))+(q.items.length>3?' … +'+(q.items.length-3):'')+'</td><td class="num">'+baht(q.val)+'</td><td class="num'+(q.d!=null&&q.d<0?' bad':'')+'">'+(q.d==null?'-':q.d<0?-q.d:0)+'</td></tr>').join('')+'</tbody></table></td></tr>':'');}).join('')+'</tbody>';
  document.querySelectorAll('#p-vt .row').forEach(tr=>tr.onclick=()=>{const k=tr.dataset.v;pOpen.has(k)?pOpen.delete(k):pOpen.add(k);pRender();});
  const t=$('#p-q').value.trim().toLowerCase();let dr=rs.filter(r=>!t||[r.po,r.v,r.p,r.c,r.co,r.nt].join(' ').toLowerCase().includes(t));
  dr.sort((a,b)=>{const x=a[pKey],y=b[pKey];return (x==null)-(y==null)||(x>y?1:x<y?-1:0)*pDir;});$('#p-cnt').textContent=dr.length+TT(' รายการ');
  const cols=[['po',TT('เลข PO')],['co',TT('บริษัท')],['v','Vendor'],['p',TT('สินค้า')],['c',TT('รหัส')],['cg',TT('หมวด')],['q',TT('ค้างรับ')],['val',TT('มูลค่า (฿)')],['od',TT('วันที่สั่ง')],['eta',TT('คาดว่าของเข้า')],['d',TT('เกินกำหนด (วัน)')],['nt',TT('สถานะทีม / Comment')]];
  $('#p-dt').innerHTML='<thead><tr>'+cols.map(c=>'<th data-k="'+c[0]+'">'+c[1]+(pKey===c[0]?(pDir>0?' ▲':' ▼'):'')+'</th>').join('')+'</tr></thead><tbody>'+dr.slice(0,1500).map(r=>'<tr><td>'+esc(r.po)+'</td><td>'+esc(r.co)+'</td><td>'+esc(r.v)+'</td><td>'+esc(r.p)+'</td><td>'+esc(r.c)+'</td><td title="'+esc(r.cl)+'">'+esc(r.cg)+'</td><td class="num">'+r.q+'</td><td class="num">'+baht(r.val)+'</td><td>'+esc(r.od)+'</td><td>'+esc(r.eta||'-')+'</td><td class="num'+(r.d!=null&&r.d<-3?' bad':'')+'">'+(r.d==null?'-':r.d<0?-r.d:0)+'</td><td>'+(r.ns&&r.ns!==TT('ปกติ')?'<span class="tag">'+esc(r.ns)+'</span> ':'')+esc(r.nt)+'</td></tr>').join('')+'</tbody>';
  document.querySelectorAll('#p-dt th').forEach(th=>th.onclick=()=>{const k=th.dataset.k;if(pKey===k)pDir=-pDir;else{pKey=k;pDir=1;}pRender();});
}
$('#p-q').oninput=pRender;$('#p-vsort').onchange=pRender;$('#p-co').onchange=pRender;$('#p-cat').onchange=pRender;

/* ---------------- ⏳ วันหมดอายุ (cross-filter) ---------------- */
const X=D.ex,CAT={},KIND={};(X.cats||[]).forEach(c=>CAT[c.key]=c);(X.kinds||[]).forEach(k=>KIND[k.key]=k);
const ST={get expired(){return TT('หมดอายุแล้ว')},get soon(){return TT('ใกล้หมดอายุ')},get watch(){return TT('เฝ้าระวัง')},get ok(){return TT('ปกติ')}},STW={get expired(){return TT('หมดประกัน')},get soon(){return TT('ใกล้หมดประกัน')},get watch(){return TT('เฝ้าระวัง (ประกัน)')},get ok(){return TT('ปกติ')}};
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
    '</div><div class="labs">'+X.buckets.map((b,i)=>{const tot=cats.reduce((a,c)=>a+val(i,c.key),0);return '<div data-i="'+i+TT('" title="คลิก = กรองช่วงนี้"><b>')+esc(b.label)+TT('</b><br>รวม ')+f(tot)+'</div>';}).join('')+'</div><div class="legend">'+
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
  $('#x-hminfo').textContent=locs.length+' location × '+cats.length+TT(' หมวด');
  if(!locs.length){$('#x-heat').innerHTML=TT('<div class="sub">ไม่มีข้อมูลในตัวกรองนี้</div>');return;}
  const col=v=>{const a=0.12+0.88*Math.sqrt(v/mx);return 'background:rgba(220,38,38,'+a.toFixed(2)+');color:'+(a>0.55?'#fff':'inherit');};
  $('#x-heat').innerHTML='<table class="hm"><thead><tr>'+th('xh','l','Location','l')+th('xh','k',TT('ที่เก็บ'),'l')+cats.map(c=>th('xh','c:'+c.key,'<span style="color:'+c.color+'">■</span> '+c.key,'',1)).join('')+th('xh','n',TT('รวม lot'),'',1)+th('xh','v',TT('รวม ฿'),'',1)+'</tr></thead><tbody>'+
    locs.map(l=>'<tr><td class="l'+(F.loc===l?' sel':'')+'" style="cursor:pointer" data-l="'+esc(l)+'">'+esc(l)+'</td><td class="l sub">'+esc((KIND[lt[l].k]||{}).label||'')+'</td>'+cats.map(c=>{const n=cell[l+'|'+c.key];
      return '<td class="'+(n?'c':'e')+(F.loc===l&&F.cat===c.key?' sel':'')+'" data-l="'+esc(l)+'" data-c="'+c.key+'" style="'+(n?col(n):'')+'" title="'+esc(l)+' · '+esc(c.label)+(n?': '+n+' lot':'')+'">'+(n||'')+'</td>';}).join('')+
      '<td class="num">'+lt[l].n+'</td><td class="num">'+baht(lt[l].v)+'</td></tr>').join('')+'</tbody></table>';
  document.querySelectorAll('#x-heat td.c').forEach(td=>td.onclick=()=>{const l=td.dataset.l,c=td.dataset.c;if(F.loc===l&&F.cat===c){F.loc='';F.cat='';}else{F.loc=l;F.cat=c;xOpen.add(l);}xRender();});
  document.querySelectorAll('#x-heat td.l[data-l]').forEach(td=>td.onclick=()=>setF('loc',td.dataset.l));
}
function xRender(){
  const s=$('#x-st').value,ch=[];if(F.b>=0)ch.push(['b',X.buckets[F.b].label]);if(F.cat)ch.push(['cat',(CAT[F.cat]||{}).label||F.cat]);if(F.kind)ch.push(['kind',(KIND[F.kind]||{}).label]);if(F.loc)ch.push(['loc',F.loc]);
  if(s!=='expired')ch.push(['st',TT('สถานะ: ')+$('#x-st').selectedOptions[0].textContent]);
  chips($('#x-chips'),ch,k=>{if(k==='st')$('#x-st').value='expired';else F[k]=k==='b'?-1:'';xRender();},()=>{F.b=-1;F.cat='';F.kind='';F.loc='';$('#x-st').value='expired';$('#x-q').value='';xRender();},TT('คลิกการ์ด / แท่งกราฟ / heat map / location เพื่อกรอง — ทุกส่วนในแท็บนี้เปลี่ยนตาม'));
  const allK=xf('kind'),sum=rs=>baht(rs.reduce((a,r)=>a+r.val,0))+' ฿',kt=k=>allK.filter(r=>r.k===k);
  const soon=X.rows.filter(r=>r.st==='soon'&&!r.w),war=X.rows.filter(r=>r.st==='expired'&&r.w);
  $('#x-tiles').innerHTML=tile(TT('ของหมดอายุทั้งหมด'),allK.length.toLocaleString()+' lot',sum(allK),'color:var(--bad)','*',!F.kind&&s==='expired')+
    (X.kinds||[]).map(k=>tile(esc(k.label),kt(k.key).length.toLocaleString()+' lot',sum(kt(k.key)),'',k.key,F.kind===k.key)).join('')+
    tile(TT('ใกล้หมดอายุ (≤')+X.warn_days+TT(' วัน)'),soon.length+' lot',sum(soon),'color:var(--warn)','soon',s==='soon')+tile(TT('สินค้า TIP หมดประกัน'),war.length+' lot',TT('Warranty Expire — ไม่นับเป็นของหมดอายุ'),'color:var(--war)','war',s==='war');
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
  $('#x-cnt').textContent=L.length.toLocaleString()+' lot · '+dr.length.toLocaleString()+TT(' ที่เก็บ · ')+sum(dr);
  const kl={};(X.kinds||[]).forEach(k=>kl[k.key]=k);
  let h='<thead><tr>'+th('xd','lot','Lot / Location')+th('xd','p',TT('สินค้า'))+th('xd','cg',TT('หมวด'))+th('xd','q',TT('คงเหลือ'),'num',1)+th('xd','exp',TT('วันหมดอายุ / Warranty'))+th('xd','d',TT('เหลือ (วัน)'),'num')+th('xd','v',TT('มูลค่า (฿)'),'num',1)+th('xd','st',TT('สถานะ'))+'</tr></thead><tbody>',shown=0;
  L.forEach(o=>{if(shown++>2000)return;const op=xAll||xOpen.has(o.key);
    h+='<tr class="row" data-l="'+esc(o.key)+'"><td><b>'+(op?'▾':'▸')+' '+esc(o.lot)+'</b> <span class="sub">'+o.rs.length+TT(' ที่เก็บ</span></td><td>')+esc(o.p)+' <span class="sub">('+esc(o.pc)+')</span>'+(o.w?' <span class="tag war">🛡 Warranty Expire</span>':'')+'</td><td>'+esc(o.cg)+'</td><td class="num"><b>'+(Math.round(o.q*100)/100)+' '+esc(o.u)+'</b></td><td>'+esc(o.exp||'-')+'</td><td class="num'+(o.d!=null&&o.d<0?' bad':'')+'">'+(o.d==null?'-':o.d)+'</td><td class="num"><b>'+(o.hc?baht(o.v):'-')+'</b></td><td class="'+(o.w?'war':o.st==='expired'?'bad':o.st==='soon'?'warn':'')+'">'+(o.w?STW:ST)[o.st]+'</td></tr>';
    if(op)o.rs.slice().sort((a,b)=>b.q-a.q).forEach(r=>{const k=kl[r.k]||{};
      h+='<tr style="background:#fafbfc"><td style="padding-left:30px">📍 '+esc(r.loc)+' <span class="sub">'+esc(r.co)+'</span></td><td colspan="2"><span class="sub">'+esc(k.label||'')+(k.action?' · 👉 '+esc(k.action):'')+'</span></td><td class="num">'+r.q+' '+esc(r.u)+'</td><td></td><td></td><td class="num">'+(r.hc?baht(r.val):'-')+'</td><td></td></tr>';});});
  $('#x-dt').innerHTML=L.length?h+'</tbody>':TT('<tbody><tr><td class="sub">ไม่มีรายการในตัวกรองนี้ 🎉</td></tr></tbody>');
  document.querySelectorAll('#x-dt .row').forEach(tr=>tr.onclick=()=>{const l=tr.dataset.l;xOpen.has(l)?xOpen.delete(l):xOpen.add(l);xRender();});
  $('#x-all').textContent=xAll?TT('หุบทั้งหมด'):TT('ยืดทั้งหมด');
}
$('#x-q').oninput=xRender;$('#x-st').onchange=xRender;$('#x-all').onclick=()=>{xAll=!xAll;if(!xAll)xOpen.clear();xRender();};

/* ---------------- 🔄 FIFO Analysis (FEFO) ---------------- */
const FF=D.ff,G={loc:'',prod:'',kind:''};
function fRender(){
  if(!FF||FF.error){$('#f-tiles').innerHTML='<div class="sub">'+esc(FF&&FF.error?TT('อ่านข้อมูลการหยิบจาก Odoo ไม่ได้: ')+FF.error:TT('ไม่มีข้อมูล FIFO ในไฟล์นี้'))+'</div>';return;}
  const ch=[];if(G.kind)ch.push(['kind',(KIND[G.kind]||{}).label||G.kind]);if(G.loc)ch.push(['loc',G.loc]);if(G.prod)ch.push(['prod',G.prod]);
  chips($('#f-chips'),ch,k=>{G[k]='';fRender();},()=>{G.loc='';G.prod='';G.kind='';$('#f-q').value='';fRender();},TT('คลิกการ์ด / location / สินค้า เพื่อกรอง'));
  const VI=$('#f-virt').checked,lp=l=>l.picks+(VI?(l.picks_v||0):0),lw=l=>l.wrong+(VI?(l.wrong_v||0):0),lr=l=>lp(l)?Math.round(1000*(lp(l)-lw(l))/lp(l))/10:null;
  const locs=FF.locs.filter(l=>(!G.kind||l.kind===G.kind)&&lp(l)>0).sort((a,b)=>lw(b)-lw(a)||(lr(a)??100)-(lr(b)??100)),V=FF.violations.filter(v=>(VI||!v.virtual)&&(!G.kind||v.kind===G.kind)&&(!G.loc||v.location===G.loc)&&(!G.prod||v.product===G.prod));
  const n=locs.filter(l=>!G.loc||l.location===G.loc).reduce((a,l)=>a+lp(l),0),w=locs.filter(l=>!G.loc||l.location===G.loc).reduce((a,l)=>a+lw(l),0),rate=n?(100*(n-w)/n):null;
  const kk=k=>FF.locs.filter(l=>l.kind===k),kr=k=>{const a=kk(k),p=a.reduce((s,l)=>s+lp(l),0),x=a.reduce((s,l)=>s+lw(l),0);return p?Math.round(1000*(p-x)/p)/10+'%':'-';};
  $('#f-tiles').innerHTML=tile(TT('หยิบถูกตาม FEFO'),rate==null?'-':rate.toFixed(1)+'%',n.toLocaleString()+TT(' ครั้งที่หยิบ (มี lot+วันหมดอายุ) · ')+FF.days+TT(' วัน'),rate==null?'':rate>=95?'color:var(--good)':rate>=80?'color:var(--warn)':'color:var(--bad)','*',!G.kind&&!G.loc&&!G.prod)+
    tile(TT('หยิบผิด'),w.toLocaleString()+TT(' ครั้ง'),TT('หยิบ lot ที่หมดช้ากว่า ทั้งที่ lot ที่หมดก่อนอยู่ตรงนั้น'),'color:var(--bad)','*',false)+
    (X.kinds||[]).map(k=>tile(esc(k.label),kr(k.key),kk(k.key).reduce((s,l)=>s+lw(l),0)+TT(' ครั้งผิด จาก ')+kk(k.key).reduce((s,l)=>s+lp(l),0),'',k.key,G.kind===k.key)).join('')+
    tile(TT('lot เก่าที่หมดอายุไปแล้ว'),((VI?FF.expired_due_all:FF.expired_due)||0)+' lot',TT('เคยถูกข้ามตอนหยิบ แล้วหมดอายุคาที่ — เสียหายจากการไม่ FEFO'),'color:var(--bad)','*',false);
  document.querySelectorAll('#f-tiles .tile').forEach(t=>t.onclick=()=>{const k=t.dataset.k;if(k==='*'){G.kind='';G.loc='';G.prod='';}else G.kind=G.kind===k?'':k;fRender();});
  const L=ord('fl',locs,{location:l=>l.location,kind:l=>(KIND[l.kind]||{}).label||l.kind,picks:lp,wrong:lw,rate:lr});
  $('#f-loc').innerHTML=L.length?'<table><thead><tr>'+th('fl','location','Location')+th('fl','kind',TT('ที่เก็บ'))+th('fl','picks',TT('หยิบ'),'num',1)+th('fl','wrong',TT('ผิด'),'num',1)+th('fl','rate',TT('% หยิบถูก'))+'</tr></thead><tbody>'+L.map(l=>{const rr=lr(l),r=rr==null?0:rr,c=r>=95?'var(--good)':r>=80?'var(--warn)':'var(--bad)';
    return '<tr class="row'+(G.loc===l.location?' sel':'')+'" data-l="'+esc(l.location)+'"><td>'+esc(l.location)+'</td><td class="sub">'+esc((KIND[l.kind]||{}).label||l.kind)+'</td><td class="num">'+lp(l)+'</td><td class="num'+(lw(l)?' bad':'')+'">'+lw(l)+'</td><td><span class="hb" style="width:'+Math.max(2,Math.round(r*1.6))+'px;background:'+c+'"></span> <b>'+(rr==null?'-':rr+'%')+'</b></td></tr>';}).join('')+'</tbody></table>':TT('<div class="sub">ไม่มีการหยิบในตัวกรองนี้</div>');
  document.querySelectorAll('#f-loc .row').forEach(tr=>tr.onclick=()=>{const l=tr.dataset.l;G.loc=G.loc===l?'':l;fRender();});
  const pm={};V.forEach(v=>{const o=pm[v.product]=pm[v.product]||{p:v.product,c:v.code,n:0,locs:new Set()};o.n++;o.locs.add(v.location);});
  const PR=ord('fp',Object.values(pm).sort((a,b)=>b.n-a.n).slice(0,30),{p:o=>o.p,n:o=>o.n,l:o=>o.locs.size}),pmx=Math.max(1,...PR.map(p=>p.n));
  $('#f-prod').innerHTML=PR.length?'<table><thead><tr>'+th('fp','p',TT('สินค้า'))+th('fp','n',TT('หยิบผิด (ครั้ง)'),'num',1)+th('fp','l',TT('กี่ location'),'num',1)+'</tr></thead><tbody>'+PR.map(p=>'<tr class="row'+(G.prod===p.p?' sel':'')+'" data-p="'+esc(p.p)+'"><td>'+esc(p.p)+' <span class="sub">('+esc(p.c)+')</span></td><td class="num"><span class="hb" style="width:'+Math.round(120*p.n/pmx)+'px;background:var(--bad)"></span> '+p.n+'</td><td class="num">'+p.locs.size+'</td></tr>').join('')+'</tbody></table>':TT('<div class="sub">ไม่มีการหยิบผิดในตัวกรองนี้ 🎉</div>');
  document.querySelectorAll('#f-prod .row').forEach(tr=>tr.onclick=()=>{const p=tr.dataset.p;G.prod=G.prod===p?'':p;fRender();});
  const t=$('#f-q').value.trim().toLowerCase(),dv=V.filter(v=>!t||[v.product,v.code,v.lot,v.older_lot,v.location,v.ref].join(' ').toLowerCase().includes(t));
  $('#f-cnt').textContent=dv.length.toLocaleString()+TT(' ครั้ง')+(dv.length>2000?TT(' (แสดง 2,000 แรก)'):'');
  const dvs=ord('fd',dv,{date:v=>v.date,location:v=>v.location,dest:v=>v.dest,product:v=>v.product,lot:v=>v.lot,older:v=>v.older_lot,gap:v=>v.gap,qty:v=>v.qty,ref:v=>v.ref});
  $('#f-dt').innerHTML='<thead><tr>'+th('fd','date',TT('วันที่หยิบ'))+th('fd','location',TT('จาก Location'))+th('fd','dest',TT('ไปที่'))+th('fd','product',TT('สินค้า'))+th('fd','lot',TT('Lot ที่หยิบ (หมดอายุ)'))+th('fd','older',TT('Lot ที่ควรหยิบ (หมดอายุ)'))+th('fd','gap',TT('หมดก่อน (วัน)'),'num',1)+th('fd','qty',TT('จำนวน'),'num',1)+th('fd','ref',TT('เอกสาร'))+'</tr></thead><tbody>'+
    dvs.slice(0,2000).map(v=>'<tr><td>'+esc(v.date)+'</td><td>'+esc(v.location)+'</td><td class="sub">'+esc(v.dest)+(v.virtual?' <span class="tag">Virtual</span>':'')+'</td><td>'+esc(v.product)+' <span class="sub">('+esc(v.code)+')</span></td><td>'+esc(v.lot)+' <span class="sub">('+esc(v.exp)+')</span></td><td><b>'+esc(v.older_lot)+'</b> <span class="sub">('+esc(v.older_exp)+')</span>'+(v.older_expired_now?TT(' <span class="tag bad">หมดอายุแล้ว</span>'):'')+'</td><td class="num bad">'+v.gap+'</td><td class="num">'+v.qty+'</td><td class="sub">'+esc(v.ref)+'</td></tr>').join('')+'</tbody>';
  $('#f-note').textContent=TT('เกณฑ์ FEFO: ณ เวลาที่หยิบ ที่ location เดียวกัน มี lot ของสินค้าเดียวกันที่หมดอายุก่อน (≥1 วัน) ยังไม่หมดอายุ และอยู่ที่นั่นแล้ว = หยิบผิด · ใช้ lot ที่ยังค้างอยู่ตอนนี้เป็นหลักฐาน จึงอาจนับต่ำกว่าจริง (lot เก่าที่ถูกใช้หมดไปทีหลังจะมองไม่เห็น) แต่ที่นับได้คือผิดจริง · ไม่นับสินค้า TIP และ lot ที่ไม่มีวันหมดอายุ');
}
$('#f-q').oninput=fRender;$('#f-virt').onchange=fRender;

/* ---------------- ⏱ PR → PO (รอบ 19 · 16/11/2026) — ระยะเวลาเปิด PO หลังมี PR · วัดกับ SLA ---------------- */
const KP=D.kp,K={b:-1,buyer:'',over:false},KC=['#16a34a','#65a30d','#f59e0b','#ea580c','#b91c1c'];
function kRender(){
  const T=$('#k-tiles');
  if(!KP||KP.error){T.innerHTML='<div class="sub">'+esc(KP&&KP.error?TT('คำนวณ KPI PR → PO ไม่ได้: ')+KP.error:TT('ไม่มีข้อมูล PR → PO ในไฟล์นี้'))+'</div>';return;}
  const S=KP.sla,bk=KP.buckets,bi=r=>{if(r.d==null)return -1;const d=Math.floor(r.d);return bk.findIndex(b=>d>=b.lo&&(b.hi==null||d<=b.hi));};
  const base=KP.rows.filter(r=>(!K.buyer||r.buyer===K.buyer)&&(!K.over||r.over)),rs=base.filter(r=>K.b<0||bi(r)===K.b);
  const ch=[];if(K.b>=0)ch.push(['b',bk[K.b].label+TT(' วัน')]);if(K.buyer)ch.push(['buyer',K.buyer]);if(K.over)ch.push(['over',TT('เกิน SLA')]);
  chips($('#k-chips'),ch,k=>{if(k==='b')K.b=-1;else if(k==='buyer')K.buyer='';else K.over=false;kRender();},()=>{K.b=-1;K.buyer='';K.over=false;$('#k-q').value='';kRender();},TT('คลิกการ์ด / แท่งกราฟ / Buyer เพื่อกรอง'));
  const av=a=>a.length?Math.round(10*a.reduce((x,y)=>x+y,0)/a.length)/10:null,md=a=>{if(!a.length)return null;const s=a.slice().sort((x,y)=>x-y),m=s.length>>1;return Math.round(10*(s.length%2?s[m]:(s[m-1]+s[m])/2))/10;};
  const dv=rs.map(r=>r.d).filter(v=>v!=null),dc=rs.map(r=>r.d_create).filter(v=>v!=null),ov=rs.filter(r=>r.over).length,pct=dv.length?Math.round(1000*ov/dv.length)/10:null;
  const f1=v=>v==null?'-':v.toLocaleString(undefined,{maximumFractionDigits:1}),pc=pct==null?'':pct<=10?'color:var(--good)':pct<=30?'color:var(--warn)':'color:var(--bad)';
  T.innerHTML=tile(TT('เฉลี่ย PR approved → เปิด PO'),f1(av(dv))+TT(' วัน'),TT('มัธยฐาน ')+f1(md(dv))+TT(' · นานสุด ')+f1(dv.length?Math.max(...dv):null)+' · '+rs.length.toLocaleString()+' PR','','*',(K.b<0&&!K.buyer&&!K.over))+
    tile(TT('ทันเป้า ≤ ')+S+TT(' วัน'),pct==null?'-':(Math.round(10*(100-pct))/10)+'%',TT('เกินเป้า ')+ov.toLocaleString()+' PR ('+(pct==null?'-':pct)+'%)',pc,'over',K.over)+
    tile(TT('เฉลี่ย PR สร้าง → เปิด PO'),f1(av(dc))+TT(' วัน'),TT('รวมเวลารออนุมัติ · มัธยฐาน ')+f1(md(dc)),'','*',false)+
    tile(TT('PR approved แล้วยังไม่เปิด PO'),KP.stats.pending_n.toLocaleString()+' PR',TT('เกิน ')+S+TT(' วัน')+' '+KP.stats.pending_over.toLocaleString()+TT(' · เก่าสุด ')+f1(KP.stats.pending_oldest)+TT(' วัน'),KP.stats.pending_n?'color:var(--bad)':'color:var(--good)','pend',false);
  T.querySelectorAll('.tile').forEach(t=>t.onclick=()=>{const k=t.dataset.k;if(k==='*'){K.b=-1;K.buyer='';K.over=false;}else if(k==='over')K.over=!K.over;else if(k==='pend'){const e=$('#k-pend');if(e)e.scrollIntoView({behavior:'smooth',block:'center'});return;}kRender();});
  const cnt=bk.map(()=>0);base.forEach(r=>{const i=bi(r);if(i>=0)cnt[i]++;});
  bars($('#k-bars'),bk.map((b,i)=>({label:b.label+TT(' วัน'),v:cnt[i],color:KC[i]||'#b91c1c'})),K.b<0?[]:[K.b],v=>v.toLocaleString(),i=>{K.b=K.b===i?-1:i;kRender();});
  const B=ord('kb',KP.buyers.filter(b=>b.avg!=null),{buyer:b=>b.buyer,n:b=>b.n,avg:b=>b.avg,med:b=>b.med,max:b=>b.max,ac:b=>b.avg_create,pct:b=>b.over_pct}),bmx=Math.max(1,...B.map(b=>b.avg));
  $('#k-buyer').innerHTML=B.length?'<table><thead><tr>'+th('kb','buyer','Buyer')+th('kb','n','PR','num',1)+th('kb','avg',TT('เฉลี่ย (วัน) approved→PO'),'num',1)+th('kb','med',TT('มัธยฐาน'),'num',1)+th('kb','max',TT('นานสุด'),'num',1)+th('kb','ac',TT('เฉลี่ย (วัน) สร้าง→PO'),'num',1)+th('kb','pct',TT('% เกิน ')+S+TT(' วัน'))+'</tr></thead><tbody>'+B.map(b=>{const c=(b.over_pct||0)>30?'var(--bad)':(b.over_pct||0)>10?'var(--warn)':'var(--good)';
    return '<tr class="row'+(K.buyer===b.buyer?' sel':'')+'" data-b="'+esc(b.buyer)+'"><td>'+esc(b.buyer)+'</td><td class="num">'+b.n+'</td><td class="num"><span class="hb" style="width:'+Math.max(2,Math.round(70*b.avg/bmx))+'px;background:'+c+'"></span> <b>'+f1(b.avg)+'</b></td><td class="num">'+f1(b.med)+'</td><td class="num">'+f1(b.max)+'</td><td class="num">'+f1(b.avg_create)+'</td><td><b style="color:'+c+'">'+(b.over_pct==null?'-':b.over_pct+'%')+'</b> <span class="sub">('+b.over+')</span></td></tr>';}).join('')+'</tbody></table>':'<div class="sub">'+TT('ไม่มีข้อมูล')+'</div>';
  document.querySelectorAll('#k-buyer .row').forEach(tr=>tr.onclick=()=>{const b=tr.dataset.b;K.buyer=K.buyer===b?'':b;kRender();});
  const PD=ord('kp',KP.pending,{pr:p=>p.pr,company:p=>p.company,req:p=>p.requester,ap:p=>p.approved||p.created,age:p=>p.age});
  $('#k-pend').innerHTML=PD.length?'<table><thead><tr>'+th('kp','pr','PR')+th('kp','company',TT('บริษัท'))+th('kp','req',TT('ผู้ขอ'))+th('kp','ap',TT('วันที่ approved'))+th('kp','age',TT('รอมาแล้ว (วัน)'),'num',1)+'</tr></thead><tbody>'+PD.slice(0,500).map(p=>'<tr><td>'+esc(p.pr)+'</td><td>'+esc(p.company)+'</td><td>'+esc(p.requester)+'</td><td>'+esc(p.approved||p.created)+(p.approved?'':' <span class="tag">'+TT('นับจากวันสร้าง')+'</span>')+'</td><td class="num'+(p.over?' bad':'')+'">'+f1(p.age)+'</td></tr>').join('')+'</tbody></table>':'<div class="sub">'+TT('ไม่มี PR ค้าง 🎉')+'</div>';
  const t=$('#k-q').value.trim().toLowerCase(),dr=rs.filter(r=>!t||[r.pr,r.po,r.buyer,r.vendor,r.requester,r.company].join(' ').toLowerCase().includes(t));
  $('#k-cnt').textContent=dr.length.toLocaleString()+' PR'+(dr.length>2000?TT(' (แสดง 2,000 แรก)'):'');
  const DS=ord('kd',dr,{pr:r=>r.pr,company:r=>r.company,req:r=>r.requester,buyer:r=>r.buyer,po:r=>r.po,vendor:r=>r.vendor,cr:r=>r.created,ap:r=>r.approved,pd:r=>r.po_date,dc:r=>r.d_create,da:r=>r.d});
  $('#k-dt').innerHTML='<thead><tr>'+th('kd','pr','PR')+th('kd','company',TT('บริษัท'))+th('kd','req',TT('ผู้ขอ'))+th('kd','buyer','Buyer')+th('kd','po','PO')+th('kd','vendor','Vendor')+th('kd','cr',TT('PR สร้าง'))+th('kd','ap',TT('PR approved'))+th('kd','pd',TT('PO สร้าง'))+th('kd','dc',TT('วัน สร้าง→PO'),'num',1)+th('kd','da',TT('วัน approved→PO'),'num',1)+'</tr></thead><tbody>'+
    DS.slice(0,2000).map(r=>'<tr><td>'+esc(r.pr)+'</td><td>'+esc(r.company)+'</td><td>'+esc(r.requester)+'</td><td>'+esc(r.buyer||'-')+'</td><td>'+esc(r.po)+'</td><td>'+esc(r.vendor)+'</td><td>'+esc(r.created)+'</td><td>'+esc(r.approved||'-')+'</td><td>'+esc(r.po_date)+'</td><td class="num">'+f1(r.d_create)+'</td><td class="num'+(r.over?' bad':'')+'"><b>'+f1(r.d)+'</b>'+(r.basis==='created'?' <span class="tag">'+TT('จากวันสร้าง')+'</span>':'')+'</td></tr>').join('')+'</tbody>';
  $('#k-note').textContent=TT('นิยาม: วันปฏิทิน · เป้า SLA ')+S+TT(' วัน นับจาก PR approved ครบทุกขั้น → PO ถูกสร้าง (PO ใบแรกที่ผูกกับ PR · ไม่นับ PO ที่ยกเลิก) · Buyer = เจ้าของ PO ใบแรก · PR ที่ยังรออนุมัติ ')+(KP.waiting_approval||0)+TT(' ใบ ไม่นับ')+(KP.approved_src==='none'?TT(' · ⚠ หาวัน approved ไม่เจอ จึงนับจากวันสร้าง PR'):'')+TT(' · ข้อมูลปี ')+(KP.year||'-');
}
$('#k-q').oninput=kRender;

/* ---------------- 🌐 ภาษา ไทย / English (รอบ 18 · 14/11/2026) ----------------
   ข้อความไทยในโค้ดห่อด้วย TT('…') → ถ้าเป็น English หาคำแปลจากตาราง EN (ไม่เจอ = คงเดิม · ข้อมูลจริง เช่น ชื่อ Vendor/สินค้า/Comment ไม่ถูกแตะ)
   ข้อความ static ใน HTML: เก็บต้นฉบับไทยไว้ที่ node แล้วสลับ · จำภาษาที่เลือกไว้ในเบราว์เซอร์ (localStorage — ใช้ไม่ได้ก็ไม่เป็นไร) */
const EN={" (แสดง 2,000 แรก)": " (showing the first 2,000)", " \\u003cspan class=\\"tag bad\\">หมดอายุแล้ว\\u003c/span>": " \\u003cspan class=\\"tag bad\\">Expired\\u003c/span>", " PO — น่าจะต้องตามจัดซื้อ": " PO — likely needs purchasing follow-up", " title=\\"คลิกเพื่อเรียง\\">": " title=\\"Click to sort\\">", " · ข้อมูลฝังในไฟล์นี้ (ไม่ต้องใช้อินเทอร์เน็ต)": " · data is embedded in this file (no internet needed)", " · วันหมดอายุ: ": " · Expiry: ", " ครั้ง": " times", " ครั้งที่หยิบ (มี lot+วันหมดอายุ) · ": " picks (lots with an expiry date) · ", " ครั้งผิด จาก ": " wrong out of ", " ที่เก็บ · ": " locations · ", " ที่เก็บ\\u003c/span>\\u003c/td>\\u003ctd>": " locations\\u003c/span>\\u003c/td>\\u003ctd>", " รายการ": " items", " วัน": " days", " วัน)": " days)", " หมวด": " categories", "\\" title=\\"คลิก = กรองช่วงนี้\\">\\u003cb>": "\\" title=\\"Click = filter this period\\">\\u003cb>", "\\u003c/b>\\u003cbr>รวม ": "\\u003c/b>\\u003cbr>Total ", "% หยิบถูก": "% picked correctly", "\\u003cdiv class=\\"sub\\">ไม่มีการหยิบผิดในตัวกรองนี้ 🎉\\u003c/div>": "\\u003cdiv class=\\"sub\\">No wrong picks under this filter 🎉\\u003c/div>", "\\u003cdiv class=\\"sub\\">ไม่มีการหยิบในตัวกรองนี้\\u003c/div>": "\\u003cdiv class=\\"sub\\">No picks under this filter\\u003c/div>", "\\u003cdiv class=\\"sub\\">ไม่มีข้อมูลในตัวกรองนี้\\u003c/div>": "\\u003cdiv class=\\"sub\\">No data under this filter\\u003c/div>", "\\u003coption value=\\"\\">ทุกบริษัท\\u003c/option>": "\\u003coption value=\\"\\">All companies\\u003c/option>", "\\u003coption value=\\"\\">ทุกหมวด\\u003c/option>": "\\u003coption value=\\"\\">All categories\\u003c/option>", "\\u003cspan class=\\"chip\\" data-k=\\"*\\" style=\\"background:var(--muted)\\">ล้างทั้งหมด\\u003c/span>": "\\u003cspan class=\\"chip\\" data-k=\\"*\\" style=\\"background:var(--muted)\\">Clear all\\u003c/span>", "\\u003cspan class=\\"sub\\">กรองอยู่:\\u003c/span>": "\\u003cspan class=\\"sub\\">Filtering:\\u003c/span>", "\\u003ctbody>\\u003ctr>\\u003ctd class=\\"sub\\">ไม่มีรายการในตัวกรองนี้ 🎉\\u003c/td>\\u003c/tr>\\u003c/tbody>": "\\u003ctbody>\\u003ctr>\\u003ctd class=\\"sub\\">No items under this filter 🎉\\u003c/td>\\u003c/tr>\\u003c/tbody>", "Lot ที่ควรหยิบ (หมดอายุ)": "Lot that should be picked (expiry)", "Lot ที่หยิบ (หมดอายุ)": "Lot picked (expiry)", "Warranty Expire — ไม่นับเป็นของหมดอายุ": "Warranty Expire — not counted as expired stock", "lot เก่าที่หมดอายุไปแล้ว": "Older lots already expired", "กี่ location": "No. of locations", "ของหมดอายุทั้งหมด": "All expired stock", "ข้อมูล ณ \\u003cb>": "Data as of \\u003cb>", "ดึงจาก Odoo ด้วย Python Scraping": "Pulled from Odoo via Python scraping", "คงเหลือ": "On hand", "คลิก = กรองช่วงนี้": "Click = filter this period", "คลิกการ์ด / location / สินค้า เพื่อกรอง": "Click a card / location / product to filter", "คลิกการ์ด / แท่งกราฟ / heat map / location เพื่อกรอง — ทุกส่วนในแท็บนี้เปลี่ยนตาม": "Click a card / bar / heat map / location to filter — everything in this tab updates", "คลิกการ์ด / แท่งกราฟ เพื่อกรอง — ทุกส่วนในแท็บนี้เปลี่ยนตาม": "Click a card / bar to filter — everything in this tab updates", "คลิกเพื่อเรียง": "Click to sort", "คาดว่าของเข้า": "Expected arrival", "ค้นหา PO / vendor / สินค้า / รหัส": "Search PO / vendor / product / code", "ค้นหา lot / สินค้า / รหัส / location": "Search lot / product / code / location", "ค้นหา สินค้า / lot / location / เลขเอกสาร": "Search product / lot / location / document no.", "ค้างรับ": "Outstanding", "จาก Location": "From location", "จำนวน": "Qty", "ที่เก็บ": "Location type", "บริษัท": "Company", "ปกติ": "Normal", "ผิด": "Wrong", "มูลค่า (฿)": "Value (฿)", "มูลค่าค้างรับทั้งหมด": "Total outstanding value", "มูลค่าทั้งหมด (฿)": "Total value (฿)", "ยังไม่ถึงกำหนด / ไม่มีวันนัด": "Not yet due / no due date", "ยังไม่ถึงกำหนด/ไม่มีวันนัด": "Not yet due / no due date", "ยืดทั้งหมด": "Expand all", "หุบทั้งหมด": "Collapse all", "รวม lot": "Total lots", "รวม ฿": "Total ฿", "รหัส": "Code", "วันที่สั่ง": "Order date", "วันที่หยิบ": "Pick date", "วันหมดอายุ / Warranty": "Expiry / Warranty", "สถานะ": "Status", "สถานะ: ": "Status: ", "สถานะทีม / Comment": "Team status / Comment", "สินค้า": "Product", "สินค้า TIP หมดประกัน": "TIP products past warranty", "หมดก่อน (วัน)": "Expires earlier (days)", "หมดประกัน": "Warranty expired", "หมดอายุแล้ว": "Expired", "หมวด": "Category", "หยิบ": "Picks", "หยิบ lot ที่หมดช้ากว่า ทั้งที่ lot ที่หมดก่อนอยู่ตรงนั้น": "Picked a lot that expires later although an earlier-expiring lot was right there", "หยิบถูกตาม FEFO": "Picked correctly per FEFO", "หยิบผิด": "Wrong picks", "หยิบผิด (ครั้ง)": "Wrong picks (times)", "อ่านข้อมูลการหยิบจาก Odoo ไม่ได้: ": "Could not read pick data from Odoo: ", "เกณฑ์ FEFO: ณ เวลาที่หยิบ ที่ location เดียวกัน มี lot ของสินค้าเดียวกันที่หมดอายุก่อน (≥1 วัน) ยังไม่หมดอายุ และอยู่ที่นั่นแล้ว = หยิบผิด · ใช้ lot ที่ยังค้างอยู่ตอนนี้เป็นหลักฐาน จึงอาจนับต่ำกว่าจริง (lot เก่าที่ถูกใช้หมดไปทีหลังจะมองไม่เห็น) แต่ที่นับได้คือผิดจริง · ไม่นับสินค้า TIP และ lot ที่ไม่มีวันหมดอายุ": "FEFO rule: at pick time, at the same location, an earlier-expiring lot (≥1 day earlier) of the same product that had not yet expired and was already there = wrong pick · evidence is the lots still in stock now, so the count may be lower than the truth (old lots that were fully used up later are invisible) but every counted case is a genuine miss · TIP products and lots without an expiry date are excluded", "เกิน 90 วัน": "Over 90 days", "เกินกำหนด (วัน)": "Days overdue", "เกินกำหนด (฿)": "Overdue (฿)", "เกินกำหนดแล้ว": "Overdue", "เคยถูกข้ามตอนหยิบ แล้วหมดอายุคาที่ — เสียหายจากการไม่ FEFO": "Skipped at pick time, then expired in place — loss from not following FEFO", "เฝ้าระวัง": "Watch", "เฝ้าระวัง (ประกัน)": "Watch (warranty)", "เลข PO": "PO no.", "เหลือ (วัน)": "Days left", "เอกสาร": "Document", "ใกล้หมดประกัน": "Warranty expiring soon", "ใกล้หมดอายุ": "Expiring soon", "ใกล้หมดอายุ (≤": "Expiring soon (≤", "ไปที่": "To", "ไม่มีข้อมูล FIFO ในไฟล์นี้": "No FIFO data in this file", "ยังไม่ถึงกำหนด": "Not yet due", "เกิน 1–30 วัน": "Overdue 1–30 days", "เกิน 31–60 วัน": "Overdue 31–60 days", "เกิน 61–90 วัน": "Overdue 61–90 days", "เกิน 91–180 วัน": "Overdue 91–180 days", "เกิน 180 วันขึ้นไป": "Overdue 180+ days", "ไม่มีวันนัด": "No due date", "หมดมา 0–30 วัน": "Expired 0–30 days ago", "หมดมา 31–60 วัน": "Expired 31–60 days ago", "หมดมา 61 วันขึ้นไป": "Expired 61+ days ago", "คลังกลาง": "Central warehouse", "สาขา/ห้องทรีตเมนต์": "Branches / treatment rooms", "พักรอคืน/ทำลาย": "Return / destroy holding", "ส่งคืนคลังกลาง เพื่อรวบรวมทำลาย/เคลม (สาขาไม่ควรเก็บของหมดอายุไว้)": "Return to the central warehouse to be collected for destruction / claim (branches should not keep expired stock)", "ย้ายเข้าที่พักรอทำลาย แล้วบดทำลาย หรือเคลม/คืน vendor": "Move to the destroy-holding area, then destroy, or claim / return to the vendor", "อยู่ที่พักรอคืน/ทำลายแล้ว — เร่งปิดงานทำลาย/คืน vendor และตัดสต็อกใน Odoo": "Already in the return/destroy holding area — close out the destruction / vendor return and write off the stock in Odoo", "อื่นๆ / ไม่มีรหัสหมวด": "Other / no category code", "กำลังตามอยู่": "Following up", "ขยะ-ไม่ต้องสนใจ": "Junk – ignore", "PO ค้างรับ · วันหมดอายุ · FIFO — Dashboard": "Outstanding POs · Expiry · FIFO — Dashboard", "PO ค้างรับ · วันหมดอายุ · FIFO": "Outstanding POs · Expiry · FIFO", "ทุกบริษัท": "All companies", "ทุกหมวด": "All categories", "📦 PO ค้างรับ": "📦 Outstanding POs", "⏳ วันหมดอายุ": "⏳ Expiry", "มูลค่า PO ค้างรับ (฿) แยกตามช่วงอายุ": "Outstanding PO value (฿) by aging", "— คลิกแท่ง = กรอง": "— click a bar to filter", "จำนวน PO ค้างรับ แยกตามช่วงอายุ": "Outstanding PO count by aging", "Vendor — คลิกเพื่อยืด/หุบดู PO": "Vendor — click to expand / collapse POs", "เรียงตามมูลค่าที่เกินกำหนด": "Sort by overdue value", "เรียงตามมูลค่าทั้งหมด": "Sort by total value", "เรียงตามจำนวน PO": "Sort by number of POs", "รายละเอียดรายบรรทัด": "Line details", "จำนวน lot ที่หมดอายุ แยกตามช่วงที่หมดมาแล้ว × หมวด": "Expired lots by time since expiry × category", "— คลิกแท่ง = กรองช่วง+หมวด · คลิกชื่อช่วง = กรองช่วง": "— click a bar = filter period + category · click a period name = filter period", "มูลค่าของหมดอายุ (฿) แยกตามช่วงที่หมดมาแล้ว × หมวด": "Expired stock value (฿) by time since expiry × category", "Heat map: Location × หมวด (จำนวน lot)": "Heat map: Location × category (lots)", "— สีเข้ม = lot เยอะ · คลิกช่อง = กรอง": "— darker = more lots · click a cell to filter", "Lot ไหนหมดอายุ · เป็นสินค้าอะไร · อยู่ที่ไหน → ควรทำอะไร": "Which lots expire · what product · where → what to do", "— คลิกแถว Lot เพื่อดูยอดคงเหลือแยกตาม Location": "— click a lot row to see stock by location", "หมดอายุแล้ว (ไม่รวม TIP)": "Expired (excl. TIP)", "ปกติ (ยังไม่ใกล้หมด)": "Normal (not expiring soon)", "สินค้า TIP (Warranty Expire)": "TIP products (Warranty Expire)", "ทุกสถานะ (ทุก lot)": "All statuses (all lots)", "1 lot = สินค้า × lot × ที่เก็บ (หน่วยนับปนกันจึงไม่บวกชิ้น) · มูลค่า = คงเหลือ × ต้นทุน/หน่วย · กราฟ/heat map นับเฉพาะของหมดอายุที่ไม่ใช่สินค้า TIP (TIP = วันหมดประกัน)": "1 lot = product × lot × location (units of measure differ so pieces are not summed) · value = on hand × unit cost · charts / heat map count only expired stock that is not a TIP product (TIP = warranty expiry date)", "รวม Virtual Location": "Include Virtual Locations", "(ปลายทาง \\"Virtual Locations/…\\" เช่น ปรับยอดตรวจนับ Inventory adjustment, Scrap — ไม่ใช่การหยิบไปใช้ ค่าเริ่มต้นจึงไม่นับ)": "(destination \\"Virtual Locations/…\\", e.g. Inventory adjustment, Scrap — not a pick for use, so excluded by default)", "% หยิบถูก (FEFO) ราย location": "% picked correctly (FEFO) by location", "— เรียงตามจำนวนครั้งที่หยิบผิด · คลิกแถว = กรอง": "— sorted by number of wrong picks · click a row to filter", "สินค้าที่หยิบผิดบ่อยสุด": "Products most often picked wrongly", "— คลิก = กรอง": "— click = filter", "รายการหยิบผิด — หยิบ lot ที่หมดช้ากว่า ทั้งที่มี lot ที่หมดก่อนอยู่ในที่เดียวกัน": "Wrong picks — a lot expiring later was picked although an earlier-expiring lot was at the same location"};
Object.assign(EN,{"จำนวน PR แยกตามระยะเวลาที่ใช้เปิด PO": "PRs by time taken to open the PO", "— คลิกแท่ง = กรอง · นับจาก PR approved ครบ → PO ถูกสร้าง (วัน)": "— click a bar = filter · counted from final PR approval → PO created (days)", "แยกตาม Buyer": "By buyer", "— เรียงตามค่าเฉลี่ยวัน (มาก→น้อย) · คลิกแถว = กรอง": "— sorted by average days (high→low) · click a row = filter", "PR ที่ approved แล้วแต่ยังไม่เปิด PO (ค้าง)": "Approved PRs with no PO yet (pending)", "— เรียงตามอายุที่รอ": "— sorted by waiting time", "รายใบ PR → PO": "PR → PO detail", "ค้นหา PR / PO / Buyer / Vendor / ผู้ขอ": "Search PR / PO / Buyer / Vendor / Requester", "คำนวณ KPI PR → PO ไม่ได้: ": "Could not compute the PR → PO KPI: ", "ไม่มีข้อมูล PR → PO ในไฟล์นี้": "No PR → PO data in this file", "เกิน SLA": "Over SLA", "คลิกการ์ด / แท่งกราฟ / Buyer เพื่อกรอง": "Click a card / bar / buyer to filter", "เฉลี่ย PR approved → เปิด PO": "Avg PR approved → PO opened", "มัธยฐาน ": "Median ", " · นานสุด ": " · longest ", "ทันเป้า ≤ ": "Within target ≤ ", "เกินเป้า ": "Over target: ", "เฉลี่ย PR สร้าง → เปิด PO": "Avg PR created → PO opened", "รวมเวลารออนุมัติ · มัธยฐาน ": "includes approval waiting · median ", "PR approved แล้วยังไม่เปิด PO": "Approved PRs without a PO", "เกิน ": "Over ", " · เก่าสุด ": " · oldest ", "เฉลี่ย (วัน) approved→PO": "Avg days approved→PO", "มัธยฐาน": "Median", "นานสุด": "Longest", "เฉลี่ย (วัน) สร้าง→PO": "Avg days created→PO", "% เกิน ": "% over ", "ไม่มีข้อมูล": "No data", "ผู้ขอ": "Requester", "วันที่ approved": "Approved on", "รอมาแล้ว (วัน)": "Waiting (days)", "นับจากวันสร้าง": "from creation date", "ไม่มี PR ค้าง 🎉": "No pending PRs 🎉", "PR สร้าง": "PR created", "PO สร้าง": "PO created", "วัน สร้าง→PO": "Days created→PO", "วัน approved→PO": "Days approved→PO", "จากวันสร้าง": "from creation date", "นิยาม: วันปฏิทิน · เป้า SLA ": "Definition: calendar days · target ", " วัน นับจาก PR approved ครบทุกขั้น → PO ถูกสร้าง (PO ใบแรกที่ผูกกับ PR · ไม่นับ PO ที่ยกเลิก) · Buyer = เจ้าของ PO ใบแรก · PR ที่ยังรออนุมัติ ": " days from final PR approval → PO created (first PO linked to the PR · cancelled POs ignored) · Buyer = owner of the first PO · PRs still waiting for approval: ", " ใบ ไม่นับ": " (not counted)", " · ⚠ หาวัน approved ไม่เจอ จึงนับจากวันสร้าง PR": " · ⚠ approval date not found, so counted from PR creation date", " · ข้อมูลปี ": " · data year "});
let LANG='th';
const TT=s=>LANG==='en'&&Object.prototype.hasOwnProperty.call(EN,s)?EN[s]:s;
const TTW=s=>{const m=String(s).match(/^(\\s*)([\\s\\S]*?)(\\s*)$/);return m[1]+TT(m[2])+m[3];};
function staticNodes(){const out=[],w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;while(n=w.nextNode()){if(/[฀-๿]/.test(n.nodeValue)||n.__o!==undefined)out.push(n);}return out;}
let STATIC=null;
function applyStatic(){
  if(!STATIC){STATIC=staticNodes().filter(n=>!n.parentNode.closest('#p-chips,#p-tiles,#p-ch-v,#p-ch-n,#p-vt,#p-dt,#x-chips,#x-tiles,#x-ch-n,#x-ch-v,#x-heat,#x-dt,#f-chips,#f-tiles,#f-loc,#f-prod,#f-dt,#k-chips,#k-tiles,#k-bars,#k-buyer,#k-pend,#k-dt,#asof'));
    STATIC.forEach(n=>n.__o=n.nodeValue);
    document.querySelectorAll('[placeholder],[title]').forEach(e=>{if(/[฀-๿]/.test((e.getAttribute('placeholder')||'')+(e.getAttribute('title')||''))){e.__oa={p:e.getAttribute('placeholder'),t:e.getAttribute('title')};}});}
  STATIC.forEach(n=>{n.nodeValue=LANG==='en'?TTW(n.__o):n.__o;});
  document.querySelectorAll('[placeholder],[title]').forEach(e=>{if(e.__oa){if(e.__oa.p!=null)e.setAttribute('placeholder',TT(e.__oa.p));}});
  document.title=TT('PO ค้างรับ · วันหมดอายุ · FIFO — Dashboard');document.documentElement.lang=LANG==='en'?'en':'th';
  document.querySelectorAll('.lang button').forEach(b=>b.classList.toggle('on',b.dataset.l===LANG));
}
function paintAsof(){
  $('#asof').innerHTML=TT('ข้อมูล ณ <b>')+esc(D.generated)+'</b><div class="src">'+esc(TT('ดึงจาก Odoo ด้วย Python Scraping'))+'</div>';
  $('#asof').title='PO: '+(D.po.scope||'-')+TT(' · วันหมดอายุ: ')+(D.ex.scope||'-')+TT(' · ข้อมูลฝังในไฟล์นี้ (ไม่ต้องใช้อินเทอร์เน็ต)');
}
function refreshLabels(){[P.buckets,X.buckets,X.cats,X.kinds].forEach(a=>(a||[]).forEach(o=>{if(o.th===undefined){o.th=o.label;o.ath=o.action;}o.label=TT(o.th);if(o.ath!==undefined)o.action=TT(o.ath);}));}
function setLang(l,save){LANG=l==='en'?'en':'th';if(save){try{localStorage.setItem('slc_dash_lang',LANG);}catch(e){}}
  applyStatic();paintAsof();refreshLabels();pRender();xRender();fRender();kRender();}
document.querySelectorAll('.lang button').forEach(b=>b.onclick=()=>setLang(b.dataset.l,true));
(function(){let l=null;try{l=localStorage.getItem('slc_dash_lang');}catch(e){}
  if(l!=='th'&&l!=='en')l=/^th/i.test(navigator.language||'')?'th':'en';   // ไม่เคยเลือก: เบราว์เซอร์ภาษาไทย = ไทย · อื่นๆ = English
  LANG=l;applyStatic();paintAsof();refreshLabels();})();

pRender();xRender();fRender();kRender();
</script></body></html>`;

if (require.main === module) {
  const [, , inp, out] = process.argv;
  if (!inp || !out) { console.error('usage: node build_dashboard.js input.json output.html'); process.exit(2); }
  const data = JSON.parse(fs.readFileSync(inp, 'utf8'));
  fs.writeFileSync(out, build(data), 'utf8');
  console.log('OK ' + out + ' po=' + ((data.po || {}).rows || []).length + ' ex=' + ((data.ex || {}).rows || []).length);
}
module.exports = { build };
