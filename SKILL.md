---
name: auto-approve-odoo
description: บอท semi-auto ช่วย approve PR/PO/SO ใน Odoo 16 ของ SLC (Aesthetic Answer + Lumie House) ผ่าน Playwright + JSON-RPC ในเบราว์เซอร์ พร้อม Review UI, อีเมลสรุป, ปุ่มถามทีม Demand Planning, ประวัติ/export ใช้เมื่อผู้ใช้พูดถึง Auto Approve Odoo, approve PR, approve PO, confirm SO/Sale Order, Odoo approval bot, RUN.bat ของโปรเจกต์ Auto_Approve_Odoo, Review UI, ประวัติการ approve, export ประวัติ, PO ค้างรับ, วันหมดอายุของสต็อก (lot/EXP), Stock on hand หรือขอแก้/เพิ่ม feature ของบอทนี้
---

# Auto Approve Odoo

บอทรวบรวม PR/PO ที่รอ Veerachai approve ใน Odoo มาหน้าเดียว → ติ๊ก → Approve ครั้งเดียว → กดแทนผ่าน RPC ทีละใบ

โฟลเดอร์โปรเจกต์: `C:\Users\vee.vs\Desktop\Project\Auto_Approve_Odoo` (โน้ตบุ๊กเก่า) · **เครื่องที่ใช้ตอนนี้ (30/09/2026)**: `C:\Users\user\Desktop\SLC\vee_Backup\Project\Auto_Approve_Odoo\Auto_Approve` บน DESKTOP-J7SBPJN — ดู `get_device_info` ก่อนเดา path · git: `github.com/veerachai17449/Auto_Approve` (main)
**อ่าน `CLAUDE.md` ในโฟลเดอร์ก่อนแก้ทุกครั้ง** — มีข้อเท็จจริงของ Odoo (model, method, flag), กับดัก 9 ข้อ, ตารางว่าแก้ไฟล์ไหน

---

## เริ่มจากตรงนี้

**ผู้ใช้ขอรัน** → ดับเบิลคลิก `RUN.bat` (ติดตั้ง/อัปเดต package ให้เอง → เปิด Edge → login ครั้งแรก → tab Review UI)

**ไอคอนบนหน้าจอ (19/09/2026)** → ชี้มาที่ **`OPEN.bat`** ไม่ใช่ `RUN.bat` · บอทเปิดอยู่แล้ว = เปิดแค่หน้าเว็บ (ไม่เปิดบอทซ้อน) · ยังไม่เปิด = start RUN.bat ให้ · ไอคอนพัง/หาย → สั่งผู้ใช้รัน **`MAKE_SHORTCUT.bat`** ครั้งเดียว (มันพิมพ์ปลายทางของไอคอนเก่าออกมาด้วย = รู้สาเหตุทันที) · Desktop ไม่ใช่โฟลเดอร์ที่ session เข้าถึงได้ จึงอ่าน .lnk เองไม่ได้ · ไฟล์ .bat ทุกตัว **ASCII ล้วน**

| ปุ่มในหน้า UI | ทำอะไร |
|---|---|
| Dry-run | จำลอง ไม่แตะ Odoo — ใช้ทุกครั้งที่แก้โค้ด executor/collector |
| 🛍️ Sale Order (แท็บ) | ดูรายการ Sales Order ที่รอ confirm (draft/sent) · ติ๊ก + กดปุ่ม ✔ Confirm Selected = ยืนยัน (draft → sale) · เหมือน PO/PR workflow ยกเว้น SO ไม่มีปุ่ม reject |
| ☑ เลือกทั้งหมดที่พร้อม → ✔ Approve Selected | กดจริง มี modal ยืนยันในหน้า (ห้ามใช้ `confirm()`) |
| 🛒 ใบขอซื้อที่รอเปิด (อยู่ในหน้า **รอ approve** แล้ว ไม่ใช่แท็บแยก — 19/09/2026) | กด **"เปิดใบ + ส่งขออนุมัติ"** = สร้าง PR แล้วกด `action_send_request` ต่อให้เลย ใบจะไม่ค้างเป็นร่างและมาโผล่ในตาราง Purchase Request ข้างล่างทันที **แล้วระบบติ๊กใบนั้นไว้ให้เลย** (`tickJustMade()` — แถบเขียว ป้าย "ใหม่" + เลื่อนจอไปให้) เหลือกด **✔ Approve Selected** ทีเดียว · **ใบร่างไม่มีวันโผล่ในหน้า approve** เพราะหน้านั้นดูเฉพาะ state ที่รออนุมัติ · `action_send_request` ไม่ใช่การอนุมัติ จึงไม่อยู่ใน FORBIDDEN · คิวว่าง = ซ่อนกล่องเอง |
| ✖ ตีกลับ (ท้ายแถว) | (19/09/2026) ตีกลับใบนั้นพร้อมเหตุผล — **บังคับกรอกเหตุผล · ทีละใบ · ยืนยัน 2 จังหวะ · มี dry-run ให้ลองก่อน** · เบื้องหลังไม่ใช่กดปุ่มทีเดียวจบ: ปุ่ม reject ของ SLC **เปิด wizard ให้กรอกเหตุผล** → บอทกดปุ่มแล้ว `create()` wizard (`purchase.order.prepared.reject` / `purchase.request.reject.reason` / `head.manager.purchase.request.reject`) · ปุ่มที่ถูกคือ `reject_sign_prepare` **ไม่ใช่ `action_reject_rfq`** · state ปลายทางยังไม่เคยเห็นของจริง (ไม่มีใบไหนเคยถูก reject) → ตัดสินว่าสำเร็จเมื่อ state ขยับ **ห้าม hardcode cancel** · สำเร็จแล้วโพสต์เหตุผลลง chatter + นับใน "ตีกลับ" ของอีเมลสรุป/ประวัติ |
| ❓ ถาม | โพสต์คำถามลง chatter ของใบนั้น + tag ทีม → Odoo ส่งอีเมล · คำตอบโชว์ใต้เลขที่ |
| 📧 (เด้งหลัง approve) | พรีวิวอีเมลสรุปของรอบนั้น → "ส่งถึงตัวเองก่อน" / "ส่งอีเมล" — ไม่ส่งอัตโนมัติ |
| 📧 สรุปวันนี้ | สรุปทั้งวันจากประวัติ (PO กี่ใบ/รวมกี่บาท/PR กี่ใบ แยกบริษัท) เลือกวันได้ → ส่งอีเมลผู้รับชุดเดียวกัน |
| 📜 ประวัติ | กรอง + สรุปต่อบริษัท + Export Excel / CSV / พิมพ์-PDF → `exports\` |
| 📦 PO ค้างรับ | แท็บใหม่ (03/09/2026) — ตารางบรรทัด PO ที่ยังไม่รับของจริงจาก Odoo (read-only) พร้อมคอลัมน์ "เกินกำหนด (วัน)" ตัวหนา/แดงเมื่อเกิน 3 วัน · **ตัวกรอง "ปีของ PO" default = ปีปัจจุบัน** (เลือก "ทั้งหมด" ได้ถ้าอยากเห็น PO เก่าค้างจากปีก่อน) · **แสดงเฉพาะบริษัทใน `config.yaml → po_dates.companies` (ตอนนี้ Aesthetic Answer เท่านั้น)** สลับได้ที่ dropdown "บริษัท" · **ซ่อนรหัส EX (ค่าใช้จ่าย) อัตโนมัติ** มี checkbox "รวมรหัส EX" ถ้าอยากเห็น · มีปุ่ม **📤 Export ให้ dp** (เขียน `exports\po_dates_*.csv` ให้ลากเข้าเว็บ dp) และ **📧 ส่งอีเมลสรุป** (พรีวิว→ยืนยันก่อนส่งเหมือนอีเมลอื่นๆ ในระบบ ใช้ผู้รับชุดเดียวกับ `mail.summary`) — ทั้ง 2 ปุ่มใช้ปีเดียวกับที่เลือกไว้ |
| ⏳ วันหมดอายุ | แท็บใหม่ (10/09/2026) — สต็อกคงเหลือ**รายล็อต**พร้อมวันหมดอายุ สดจาก Odoo Inventory › Stock on hand (read-only) · แบ่งกลุ่ม 🔴 หมดอายุแล้ว (บนสุดเสมอ) / 🟠 ≤`expiry.warn_days` (90) / 🟡 ≤`expiry.watch_days` (180) / 🟢 ปกติ · ตัวกรอง บริษัท (`config.yaml → expiry.companies`, ตอนนี้ Aesthetic Answer ทุก location) · ช่วง (default ≤180 วัน) · Location · ค้นหา (รหัส/ชื่อ/lot) · ปุ่ม **📗 Export Excel** (3 ชีต), **📧 ส่งอีเมลสรุป** (พรีวิว→ยืนยัน ลงตารางเฉพาะหมดแล้ว+ใกล้หมด) และ **📤 Export ให้ dp** (ทุกล็อตของบริษัทที่เลือก → `exports\expiry_dp_*.csv` ลากเข้าช่อง ④ ของเว็บ dp — เพิ่ม 10 ก.ย. 2569) · โค้ด `odoo/expiry.py` — วันหมดอายุใช้ `stock.lot.expiration_date` แปลง UTC→ไทย (+7 ชม.) เท่านั้น |
| 📦 Master → dp | (17/09/2026) `odoo/master_sync.py` — `fetch_master()` ดึงต่อบริษัท: location → 4 ช่อง SOH (`bucket_of`) · `read_group` stock.quant ต่อช่อง · การใช้รายเดือน = `stock.move.line` `location_dest_id.usage='customer'` (นิยามที่พิสูจน์แล้ว **ห้ามเปลี่ยนเอง**) · PO ค้าง = `product_qty - qty_received` · `push_master()` ส่งเข้า `/api/import/odoo-master` chunk 120 ก้อนแรก replace · ตั้งค่าที่ `config.yaml → master_sync` · **ค่าที่ทีมตั้ง (Class/Type/LT/MOQ/Remark) ไม่ถูกส่งไปทับ** |
| 🤝 ประวัติ PR/PO → dp (แท็บ "ผู้ขาย") | (18/09/2026) `odoo/vendor_sync.py` — ใบ PO 24 เดือน + ใบ PR ส่งเข้า `/api/import/vendor-docs` ระดับ**หัวเอกสาร** (ไม่ส่งรายบรรทัด) · **on_time ตัดสินรายใบจากใบรับ** (แก้ 15/10/2026): ใบรับขาเข้า Done ≥1 และไม่มีใบเปิดค้าง **และ** `max(stock.picking.date_done) <= max(date_planned)` (ทั้งคู่ UTC→ไทย) — ห้ามกลับไปใช้ `purchase.order.line.date_done` · **ใบที่ยังรับไม่ครบ = `None` ห้ามนับเป็นไม่ตรงเวลา** · PR ไม่มีราคาในระบบจึงส่ง `amount=None` · `config.yaml → vendor_sync` · เป็นชุดที่ 4 ของ auto-push และ**ล้มแล้วไม่กระทบ 3 ชุดแรก** |
| 💵 ราคาซื้อรายบรรทัด PO → dp (คอลัมน์ราคา/แนวโน้มในแท็บ "ผู้ขาย") | (22/09/2026) `odoo/price_sync.py` — `purchase.order.line` state purchase/done · `unit = price_subtotal ÷ product_uom_qty` (ต่อหน่วยสินค้า ไม่รวม VAT = สูตรเดียวกับต้นทุน PO ล่าสุด) · ส่งเข้า `/api/import/po-prices` · **ส่วนเพิ่มรายวันคัดด้วย `write_date ≥ since` ห้ามใช้ `id > max_id`** (RFQ ยืนยันทีหลังจะหลุด) · `config.yaml → price_sync` · ชุดที่ 5 ของ auto-push (ก่อน vendor) ล้มแยก · เทสต์ `tests\test_price_sync.py` |
| 🔎 สำรวจ Odoo ก่อนทำ "dp ดึงตรงจาก Odoo" | (17/09/2026) `discover_master_from_odoo.py` — READ-ONLY ตอบ 4 เรื่อง: บริษัททั้งหมด, โครงสร้าง location (EKW/สาขา/TLH/PHM), field ที่อาจเก็บ Class/LT/MOQ/active (`fields_get` + คีย์เวิร์ด), และ**นิยาม "การใช้ต่อเดือน"** โดยลองคำนวณ 3 แบบจาก `stock.move.line` แล้วเทียบกับยอดจริง 13 เดือนของ 24 SKU ที่ฝังมาจากไฟล์ Master · รันแล้วได้ `logs/odoo_master_discovery.json` · **ต้องปิด RUN.bat ก่อนรัน** (ใช้ profile เบราว์เซอร์ร่วมกัน) · ผลลัพธ์คือ input ของการออกแบบฟีเจอร์จริง — อย่าเขียนฟีเจอร์ก่อนเห็นไฟล์นี้ |
| 🚀 ส่งขึ้น dp | (10/09/2026 รอบ 4) **ส่งอัตโนมัติตอนเปิด RUN.bat** — `@app.on_event("startup")` ใน `ui/server.py` → `_dp_auto_push()` ดึง lot (ทุกล็อต ตาม `expiry.companies`) + วันที่ PO (ตัวกรองเริ่มต้นของแท็บ) แล้ว POST เข้า dp · สถานะที่ `GET /api/dp/auto` โชว์เป็นป้ายข้างปุ่มทั้ง 2 แท็บ · ปุ่ม "🚀 ส่งขึ้น dp อีกครั้ง" ไว้ส่งซ้ำระหว่างวัน · **login ด้วย PIN ทีม planner (`config.yaml → dp.pin`, ค่าเริ่มต้น 111111) — ไม่ต้องตั้ง secret อะไรเลย** · ถ้ามี `.env → DP_IMPORT_KEY` จะใช้ key ก่อน และถอยมา PIN เองถ้า key ไม่ตรง (401) · ปิดได้ที่ `dp.auto_push: false` · ส่งไม่สำเร็จไม่กระทบงาน approve |
| 🌐 Publish Dashboard | สร้าง dashboard HTML (login = dropdown ผู้ใช้ + PIN จาก `config.yaml → dashboard.users`, ข้อมูลเข้ารหัส) → deploy Cloudflare Pages ด้วย wrangler (สำรอง: API ใน `.env`) · ใช้เป็น KPI ทีม Demand Planning |

---

## ข้อเท็จจริงสั้นๆ ที่ต้องจำ (รายละเอียดเต็มใน CLAUDE.md)

- **`ui/index.html` → `main` ต้องเป็น `max-width:none; width:100%` เสมอ — ห้ามใส่ `max-width` กลับ** (โดนย้อนมาแล้ว 2 ครั้ง เจ้าของสั่งเต็มจอทั้ง 17/09 และ 19/09) · แก้ไฟล์นี้ไฟล์เดียว = F5 พอ ไม่ต้องรีสตาร์ต RUN.bat

- **ห้าม approve อัตโนมัติ แม้เจ้าของจะเป็นทั้งคนเปิดใบและคน approve** (ถามแล้ว 19/09 บ่าย เจ้าของเลือกเอง
  ว่า **"ไม่ตัดขั้นตอน แค่ทำให้กดง่ายขึ้น"**) → ระบบติ๊กใบใหม่ไว้ให้ได้ แต่**คนต้องเป็นคนกด Approve เอง** เสมอ ·
  `tests/ui_smoke_prq_tick.py` มีข้อที่ assert ว่า `/api/approve` ต้องไม่ถูกเรียก **ห้ามลบข้อนั้น** ·
  ถ้ามีคนขอให้ approve ให้เลย ให้กลับไปถามเจ้าของก่อน (ดูเหตุผลเต็มใน CLAUDE.md หัวข้อ "เจ้าของเลือกแล้ว")

- **กด "เปิดใบ + ส่งขออนุมัติ" แล้วขึ้น "ต่อเว็บ dp ไม่ได้..." (19/09 บ่าย)**: ปลอดภัย — ข้อความนี้มาจาก `fetch_queue()`
  ซึ่งเป็นขั้น**แรกสุด**ของ `run_queue()` (ดึงคิวจาก dp เท่านั้น ยังไม่แตะ Odoo) ถ้าล้มตรงนี้ = **ยังไม่มี PR ถูกสร้างเลย**
  กดซ้ำได้เลย ไม่ต้องเข้าไปเช็ค Odoo ก่อน (แยกจากเคส "เปิด PR แล้วแต่รายงานกลับ dp ไม่สำเร็จ" ซึ่งข้อความจะมี
  "เปิด PR แล้วแต่..." นำหน้าเสมอ) เช็คสุขภาพ dp ได้ที่ `curl https://demand-planning.vee-vs.workers.dev/api/health?db=1`

- XML-RPC ปิด แต่ `/web/dataset/call_kw` ผ่าน session ใน browser ใช้ได้ → **ไม่ scrape HTML**
- PO "Confirm" = `purchase.order.action_sign_prepare` → state `to verify`
- PR "Approved" ×2 = `action_approve_dept_manager` → `action_approve_head_manager` → state `approved` (บอททำต่อกันในคลิกเดียว)
- ตัดสินผลจาก **state หลังกด** เท่านั้น — ค่าที่ method คืน (`ir.actions.client reload`) เชื่อไม่ได้
- **6 บริษัท (20/10/2026)**: 1 Aesthetic Answer · 2 Claire Aesthetic · 3 Aesthetic Solution · 4 SLC Inter Lab · 9 Lumie House · 15 Lumie Lab → `context.allowed_company_ids` · app.py ตัดบริษัทที่ account ไม่มีสิทธิ์ออกเอง (ไม่งั้นทุก call ล้ม)
- **PR ไม่มียอดเงิน** (ระบบไม่เก็บราคา) — ยอดเงินแสดงเฉพาะ PO · เคยทำยอดประมาณแล้วผู้ใช้สั่งถอด ห้ามเพิ่มกลับโดยไม่ถาม
- เครื่องผู้ใช้: Python 3.14, AppLocker บล็อก AppData → ใช้ Edge (`browser: auto`) · บล็อก Rust `.pyd` ด้วย (cryptography, blake3) → ใช้เฉพาะ pure-Python lib; เข้ารหัส dashboard = `dashboard/aesgcm_pure.py` · ไม่มี tzdata → เวลาไทยใช้ `timezone(timedelta(hours=7))` ห้าม ZoneInfo
- Dashboard: `dashboard/build.py` (AES-GCM + PBKDF2 ต่อ user) · `dashboard/deploy_cf.py` (Cloudflare Pages Direct Upload) · lead time จาก `requested_at`/`created_at` ในประวัติ
- **lot/วันหมดอายุ (10/09/2026)**: `stock.quant` กรอง `usage=internal, quantity>0, lot_id!=False` (13,141 แถว) · วันหมดอายุเชื่อได้เฉพาะ `stock.lot.expiration_date` (UTC → +7 ชม.) — `stock.quant.expiration_date` มีค่าขยะในแถวไม่มี lot ห้ามใช้ · ของหมดอายุแล้วแต่ยังมีในระบบ 884 แถว ส่วนใหญ่ที่ `EKW-CNI/RHO`, `/SHO` · สินค้า Lumie เป็นคนละ product.product กับ SLC แม้รหัสเดียวกัน
- **คลัง/สต็อก (สำรวจ 08/09/2026)**: Odoo **ไม่มีข้อมูลความจุ (capacity) เลย** — storage category / putaway / package type / volume / weight ว่างหมด อย่าไปหาซ้ำ · ที่มีคือ `stock.quant` ต่อ location (143 internal location, คลังหลัก = `EKW-CNI` ไม่ใช่ `EKW/Stock`) และ `stock.warehouse.orderpoint` min/max 213 กฎ · Lumie ใช้ชื่อ location ซ้ำกับ SLC → กรอง `company_id` เสมอ · รายละเอียดเต็ม + วิธีดึงข้อมูลก้อนใหญ่ผ่าน Claude-in-Chrome อยู่ใน CLAUDE.md หัวข้อ "ข้อเท็จจริงเรื่องคลัง/สต็อกใน Odoo"

---

## เมื่อผู้ใช้ขอเพิ่ม/แก้ feature — ลำดับงาน

1. อ่าน `CLAUDE.md` → เลือกไฟล์จากตาราง "เลือกไฟล์ให้ถูกก่อนแก้"
2. ถ้าต้องรู้ field/method ของ Odoo เพิ่ม → เจาะผ่าน Claude-in-Chrome ด้วย `fetch('/web/dataset/call_kw')` ใน tab ที่ login อยู่ (`fields_get`, `get_views` ดู `modifiers` ของปุ่ม, `search_read`) — **ห้ามกดปุ่มที่เปลี่ยน state ใน Odoo เองโดยไม่ถามผู้ใช้**
3. แก้โค้ด → เพิ่มเคสใน `tests/test_mock.py` (`FakeRPC`) → `python -m tests.test_mock`
   - ถ้าผู้ใช้สั่ง "เอาออก" ให้ถอดออกทุกชั้น: collector / models / UI / mailer / history / print / tests — อย่าเหลือคอลัมน์ว่าง
4. ทดสอบ UI ด้วย Playwright headless กับ `build_app()` + FakeRPC: เช็ค `pageerror` สะอาด + screenshot ดูด้วยตา
5. **Deploy** = `device_commit_files` ทุกไฟล์ที่แก้ลงโฟลเดอร์โปรเจกต์ แล้วบอกผู้ใช้: แก้ Python → รัน RUN.bat ใหม่ · แก้แค่ `ui/index.html` → F5 พอ
6. อัปเดต `CLAUDE.md` (ประวัติการตัดสินใจ / กับดักใหม่), `SKILL.md` (ถ้าข้อเท็จจริงสั้นๆ เปลี่ยน) และ `README.md` ถ้ามีปุ่ม/พฤติกรรมใหม่ — ผู้ใช้จะสั่ง "update skill.md and claude.md" ทุกครั้ง
   - **ถ้าเพิ่มค่าตั้งใหม่ใน `config.yaml` ต้องเพิ่มแถวในตาราง "ตั้งค่า (config.yaml)" ของ `README.md` ด้วยเสมอ** (เจ้าของสั่งไว้ 04/09/2026 — เขาใช้ตารางนั้นแก้ค่าเองโดยไม่ต้องเปิดโค้ด)

---

## เมื่อผู้ใช้บอกว่า "กดแล้วเงียบ / ไม่มีอะไรเกิดขึ้น"

1. ดูหน้าต่างดำ (console ของ RUN.bat) — มี traceback ไหม
2. ดู `logs\approve_YYYYMMDD.csv` บรรทัดล่าสุด — `result` เป็นอะไร (`skipped` = state เปลี่ยนไปก่อน, `error` = Odoo ปฏิเสธ, `wizard_required` = ต้องกดบนหน้าจอ)
3. ถ้าไม่มีบรรทัดใหม่เลย → UI ไม่ได้ยิง request: มักเป็น dialog native (`confirm/alert`) ที่ Playwright ปิดทิ้ง → ใช้ `ask()/notify()` แทน
4. ถ้า RPC ตอบ HTML แทน JSON → session หมด → ปิดโปรแกรม รัน RUN.bat ใหม่แล้ว login

## เมื่อผู้ใช้บอกว่า "ยอดไม่ตรง"

- PO ใช้ `amount_total` (รวม VAT) จาก Odoo ตรงๆ
- PR ไม่มียอดในระบบ — ยอดจริงจะอยู่ที่ PO ที่ออกตามมา
- ประวัติ: `partial` = ทำไปบางขั้น (เช่น PR ขั้น 1) ยังไม่จบ ไม่นับในสรุป

---

## ฟีเจอร์: ดึงวันที่ส่งของ PO ให้ Demand Planning Dashboard (เสร็จแล้ว 03/09/2026 — รอเจ้าของกดปุ่ม/รันจริงครั้งแรก)

โปรเจกต์พี่น้อง `dp` (Demand Planning Dashboard) มี auto-detect "PO ใกล้/เกินกำหนดส่ง" อยู่แล้ว เดิมพึ่งคอลัมน์ Excel ที่คนกรอกเอง ตอนนี้ดึงวันที่จริงจาก Odoo ได้แล้ว — โค้ดที่คุยกับ Odoo อยู่ที่นี่ (โปรเจกต์นี้) ส่งข้อมูลไป dp แบบ export ไฟล์ให้เจ้าของลากเข้าหน้า "อัปเดตข้อมูล" ของ dp เอง (ไม่ยิง API ตรงระหว่าง 2 โปรแกรม)

- `check_po_dates.py` — สคริปต์ตรวจสอบ **read-only ล้วน** ที่เจ้าของรันไปแล้ว ยืนยัน field จริง: `purchase.order.line.date_planned` (Expected Arrival), `date_done` (Effective Date — ⚠ เชื่อไม่ได้ว่ารับแล้ว: ไม่ถูกเติมเมื่อรับผ่านใบรับ/backorder ดูหัวข้อ 15/10/2026), `product.product.ref_old_id` (ตรงกับ SKU code ของ dp เป๊ะ) — เก็บไว้เป็นหลักฐานอ้างอิง ไม่ต้องรันซ้ำอีกเว้นแต่สงสัยว่า field เปลี่ยน
- **`odoo/po_dates.py`** (`build_po_dates_export()`) — ตรรกะ export จริงตัวเดียว (read-only, ไม่กดปุ่ม/ไม่เปลี่ยน state ใน Odoo เลย) ดึงบรรทัด PO ที่ `order_id.state=purchase` และ **ใบรับยังไม่ Done ครบ** (`move_ids.state not in done/cancel` — เลิกใช้ `date_done` แล้ว 15/10/2026) จำนวน = สั่ง − รับแล้ว รวมต่อรหัสสินค้าโดยเลือกวันที่คาดว่าของเข้าเร็วที่สุด เขียนไฟล์ `exports\po_dates_YYYYMMDD_HHMMSS.csv` (คอลัมน์ `code,po,qty,order_date,eta`)
- **วิธีใช้ที่ง่ายที่สุด (แนะนำ)**: เปิดแท็บ **"📦 PO ค้างรับ"** ในหน้า Review UI — เห็นตารางบรรทัด PO ค้างรับสดจาก Odoo ทันที (ไม่ต้องกดอะไรก่อน) แล้วเลือกกด **"📤 Export ให้ dp"** (เขียน `exports\po_dates_*.csv` ให้ลากเข้าเมนู "อัปเดตข้อมูล" ช่อง "③ อัปเดตวันที่ PO จาก Odoo" ของ dp) หรือ **"📧 ส่งอีเมลสรุป"** (พรีวิว HTML ในหน้าเว็บก่อนเสมอ มี "ส่งถึงตัวเองก่อน" ให้ทดสอบ เหมือนอีเมลอื่นในระบบ — **ไม่ส่งอัตโนมัติ**)
- `export_po_dates.py` (CLI แยก ที่ root โปรเจกต์) ยังใช้ได้เหมือนเดิมถ้าอยากรันแบบพิมพ์คำสั่งเอง (เช่น ตั้ง schedule) — เรียกตรรกะเดียวกันจาก `odoo/po_dates.py` ผลลัพธ์เหมือนกันทุกอย่าง · รับปีเป็น argument: ไม่ใส่ = ปีปัจจุบัน, `export_po_dates.py 2025` = ปีนั้น, `export_po_dates.py all` = ทุกปี (แต่ยังไม่มี CLI สำหรับส่งอีเมล เฉพาะแท็บใน UI เท่านั้น ถ้าเจ้าของอยากได้ให้ถามก่อนทำ)
- **ตัวกรองบริษัท (04/09/2026)**: ทีม Demand Planning ดูแลเฉพาะ **Aesthetic Answer (id 1)** — Lumie House (id 9) ไม่เกี่ยว เจ้าของสั่งกรองออก · ตั้งที่ **`config.yaml → po_dates.companies: [1]`** (ใส่ `[1, 9]` = ดูทั้งคู่, `[]`/ลบทิ้ง = ทุกบริษัท) มีผลกับตาราง + CSV + อีเมล + CLI พร้อมกัน · ในหน้าจอมี dropdown "บริษัท" สลับดูชั่วคราวได้ · **อย่าสับสนกับ `companies: [1, 9]` ที่หัวไฟล์ config** ซึ่งเป็นบริษัทที่บอทต้อง approve — ถ้าไปแก้ตัวนั้น PO/PR ของ Lumie จะหายจากหน้า approve ด้วย
- **ตัวกรองรหัส EX (04/09/2026)**: รหัสสินค้าที่ขึ้นต้นด้วย `EX` ใน Odoo = รายการ**ค่าใช้จ่าย** (Miscellaneous, Ad. Media, IT Equipment Repair, Building Improvements, Furniture & Fixtures) ไม่ใช่สินค้าคงคลัง เจ้าของสั่งให้ซ่อน default ทุกที่ (ตาราง + CSV ที่ส่งให้ dp + อีเมลสรุป) — มี checkbox "รวมรหัส EX" ในแท็บถ้าอยากเห็น · ตรรกะอยู่ที่ `is_expense_code()`/`filter_ex()` ใน `odoo/po_dates.py` (กรองฝั่ง Python ไม่ใช่ Odoo domain) · หมายเหตุ: บรรทัดที่**ไม่มีรหัสเลย** (Down Payment, ครุภัณฑ์, ค่าซ่อม) ยังแสดงอยู่ — ยังไม่ได้กรองเพราะสินค้าใหม่ที่ยังไม่ผูก `ref_old_id` ก็รหัสว่างเหมือนกัน ถ้าเจ้าของยืนยันค่อยเพิ่มตัวกรอง
- **ตัวกรองปี (03/09/2026)**: default ทุกทางคือ **ปีปัจจุบัน** — เจ้าของขอเองเพราะ Odoo มี PO เก่าค้างจากปีก่อนๆ ที่ไม่เคยปิด ถ้าโชว์หมดทีมจัดซื้อ/ทีม Demand Planning จะตกใจโดยไม่จำเป็น · กรองด้วย `order_id.date_order` (วันที่สั่ง) ซึ่งตรงกับเลข PO ที่เข้ารหัสปีอยู่แล้ว (PO2609-xxxx = ปี 2026 เดือน 09) · ถ้าเจ้าของถามหา PO เก่า ให้บอกว่าเลือก "ทั้งหมด" ในช่อง "ปีของ PO" ได้เลย ไม่ต้องแก้โค้ด
- **`odoo/mailer.py` → `Mailer.build_po_dates_summary(rows)`** (เพิ่ม 03/09/2026) — สร้าง HTML อีเมลสรุป PO ค้างรับจาก `fetch_outstanding_po_lines()` โดยตรง (ไม่ผ่านการรวมต่อรหัสแบบ export) คอลัมน์ "เกินกำหนด (วัน)" ใช้ `<b style='color:#dc2626'>` เฉพาะแถวที่เกิน 3 วัน (ตามคำขอเจ้าของ) · เรียกจาก `GET /api/po_dates_summary` (พรีวิว) และ `POST /api/mail/po_dates` (ส่งจริง — ดึงข้อมูลสดจาก Odoo ใหม่อีกครั้งตอนกดส่ง กันข้อมูลเก่าจากตอนเปิดหน้าค้าง) ทั้งคู่ใช้ผู้รับชุดเดียวกับ `mail.summary` ใน `config.yaml`
- **ยังไม่เคยรันกับ Odoo สดจริงเลยสักทาง** (ปุ่ม export, ปุ่มส่งอีเมล, CLI) — ทดสอบแค่ logic กับ FakeRPC ในแซนด์บ็อกซ์ (`tests/test_mock.py::test_po_dates` รวมเทสต์ `build_po_dates_summary` แล้ว) + integration test ผ่าน FastAPI TestClient + Playwright smoke ทุกตัวผ่านหมด แต่เป็นข้อมูลจำลองทั้งหมด เพราะ Claude ไม่มี Odoo ให้ทดสอบจากฝั่งนี้ ถ้าเจ้าของบอกว่ากด/รันแล้ว ให้ถามผล (จำนวนบรรทัด/รหัสที่ได้, ตัวเลขเกินกำหนดตรงไหม, อีเมลไปถึงจริงไหม) ก่อนถือว่าฟีเจอร์นี้ใช้งานได้จริง 100%
- ถ้าเจ้าของขอปรับ (เช่น เปลี่ยนเกณฑ์เลือก PO ต่อรหัส, เพิ่ม limit เกิน 5000 บรรทัด, เปลี่ยนเกณฑ์ "เกิน 3 วัน" เป็นค่าอื่น) แก้ที่ `odoo/po_dates.py` (ดึง/คำนวณ days) หรือ `odoo/mailer.py` (เกณฑ์ตัวหนา/แดงในอีเมล — ปัจจุบัน hardcode `> 3` ทั้งฝั่งอีเมลและฝั่งตาราง `ui/index.html`) — อย่าลืมเพิ่ม/แก้เคสใน `tests/test_mock.py::test_po_dates` ด้วยตามธรรมเนียมโปรเจกต์นี้

---

## ความปลอดภัย

- **ห้ามอ่าน ห้าม stage `.env`** (ถ้ามี) · ห้าม hardcode รหัสผ่าน · `profile\` มี session ของ Edge ห้ามแชร์
- คนต้องกดยืนยันก่อนทุกการกระทำที่เปลี่ยนแปลง Odoo หรือส่งอีเมล — ห้ามทำให้ "อัตโนมัติเต็มรูปแบบ" แม้ผู้ใช้จะขอ ให้เสนอ rule-based + ยืนยันแทน
- ไฟล์ .bat ต้อง ASCII ล้วน

## ไฟล์อ้างอิง

| ไฟล์ | ใช้เมื่อ |
|---|---|
| `CLAUDE.md` | ข้อเท็จจริง Odoo, กับดัก, ตารางไฟล์, ประวัติการตัดสินใจ, งานค้าง |
| `README.md` | คู่มือผู้ใช้ ปุ่มทุกปุ่ม ผลลัพธ์ต่อใบ วิธีแก้ปัญหา |
| `DESIGN.md` | แบบระบบ + ผล discovery ครั้งแรก |


## 🛒 แท็บ "PR รอเปิด" — เปิดใบขอซื้อจากคิวของเว็บ dp (18 ก.ย. 2569)
โมเดล AI ในโปรเจกต์ `ml` คัดของที่ "ขายแน่นอน" → เว็บ dp ให้คนติ๊กส่งเข้าคิว → บอทแท็บนี้ให้คนกดอีกจังหวะ → เปิด `purchase.request` สถานะ **ร่าง**

ไฟล์: `odoo/pr_create.py` · endpoints `GET /api/pr_queue`, `POST /api/pr_create`, `GET /api/pr_fields` · UI `#view-prq`

**กฎที่ห้ามละเมิด**
1. คนกดเสมอ (2 จังหวะ: ที่เว็บ dp + ที่บอท) · ไม่มีการเรียกอัตโนมัติ และ **ห้ามเอาเข้า `_dp_run_all`**
2. **สร้างได้อย่างเดียว ห้าม approve** — `FORBIDDEN` + เทสต์ grep โค้ดจริง ถ้าเพิ่มเข้าไปเทสต์จะแดง
3. ห้าม hardcode ชื่อฟิลด์ — ใช้ `fields_get`/`default_get` · ฟิลด์บังคับเติมไม่ได้ให้หยุดแล้วบอกชื่อ
4. dry-run เป็นค่าเริ่มต้นของปุ่ม

**สถานะจริง (19 ก.ย. 2569)**: 🔍 ตรวจโครงสร้าง รันแล้ว — `line_field=product_request_ids` (หาเองถูก), หัวใบบังคับแค่ `name`,
บรรทัดไม่บังคับเลย · รอบแรก dry-run จับคู่สินค้าไม่เจอ → ปรับ error ให้โชว์รหัสที่ลองแล้ว · รอบสองกดสร้างจริง (ไม่ dry-run)
จับคู่ผ่านแต่ Odoo ปฏิเสธ `create()` เพราะ `assigned_to` (fields_get ไม่บอกว่า required แต่ Odoo บังคับอยู่ดี — ไม่มีขยะ
ค้างใน Odoo เพราะ exception ทำให้ rollback) → เพิ่ม `assigned_to` เข้าไปในชุดฟิลด์ที่ขอ `default_get` จาก Odoo (ไม่เดาค่า
เอง) + `odoo/rpc.py` แนบ traceback ท้ายๆ ต่อท้าย error message ให้ debug ง่ายขึ้น (ดู CLAUDE.md หัวข้อ "ผลตรวจกับ Odoo จริง")
รอเจ้าของติ๊ก "ตรวจก่อน" แล้วกดใหม่ก่อนค่อยลองสร้างจริงอีกครั้ง

**เทสต์** (ทั้งหมดผ่าน ณ 19/09/2569): `python -m tests.test_pr_create` (43) ·
`python tests\ui_smoke_prq.py` (11) · `python tests\ui_smoke_prq_tick.py` (14 — ติ๊กใบใหม่ + กันการ approve อัตโนมัติ) ·
`python -m tests.test_mock` (ของเดิม ต้องยังผ่าน) · 2 ไฟล์ smoke รับเลขพอร์ตต่อท้ายได้ถ้าพอร์ตเดิมค้าง

## กฎจากบั๊ก 21/09/2569 (รายละเอียดใน CLAUDE.md)
- `rpc.company_ids` เป็นของร่วมทั้งโปรแกรม — ใครสลับต้องคืนค่าใน `try/finally` (master_sync เคยทิ้งค้าง → approve บริษัทอื่นไม่ได้) · เทสต์ `python tests\test_master_sync_ctx.py`
- บอทส่งขึ้น dp ด้วย PIN ทีม "Sync Bot (Auto Approve)" ใน `dp/src/pins.js` = `config.yaml → dp.pin` · เปลี่ยน PIN คนได้ไม่กระทบบอท · ห้ามพิมพ์ค่า PIN ในแชต
- ข้อความป๊อปอัปที่มี HTML ของเรา → `notifyHtml` + `esc()` ส่วนที่มาจากภายนอก

## ⏰ `app.py --sync-dp` — Task Scheduler ส่งขึ้น dp ทุกเช้า (21 ก.ย. 2569, รายละเอียดใน CLAUDE.md)
- เรียก `.venv\Scripts\pythonw.exe app.py --sync-dp` ตรงๆ **ไม่ทำ .bat ใหม่** (MOTW → Smart App Control บล็อก)
- ใช้ `_dp_auto_push`/`_dp_run_all` ตัวเดิมผ่าน startup event — **ห้ามเขียนโค้ดส่งชุดที่สอง**
- headless · login รอ 60 วิ · ข้าม backfill ประวัติ · เคารพ `logs\dp_last_auto_push.txt` (ส่งแล้ว = ไม่เปิด Odoo เลย)
- บอทเปิดค้างอยู่ → `POST /api/dp/push_all` ให้ตัวนั้นส่ง (ห้ามเปิดตัวที่สอง: ชน port + profile)
- log `logs\sync_dp.log` · exit 0 สำเร็จ/ข้าม · 1 ส่งไม่ได้ · 2 login ไม่ได้ (เปิด RUN.bat login ใหม่)
- Task ต้องเป็นแบบ "รันตอน user login อยู่" เท่านั้น · ตั้งหลายเวลาได้ (8/10/13 น.) รอบหลังเป็น no-op
- **เจ้าของเลือกให้รันผ่าน AURA** (`_FinanceDailyBots\RunAllBots.ps1` → บอท "dp Stock Sync") ไม่ใช่ Task แยก
- **บอท AURA ตัวที่ 6 "dp Forecast Monthly"** (23 ก.ย.) = `ml\monthly_forecast.py` รันโมเดลพยากรณ์เดือนละครั้งต่อจาก dp Stock Sync · อ่าน PIN จาก `config.yaml → dp.pin` ของโปรเจกต์นี้ — เปลี่ยน PIN ที่นี่กระทบทั้ง 2 บอท
- `logs\sync_dp.log` ต้องมี UTF-8 BOM (PowerShell 5 ไม่งั้นอ่านไทยเพี้ยน) · อ่านด้วย `Get-Content logs\sync_dp.log -Encoding UTF8 -Tail 20`

## 🚨 D1 เขียนเกินลิมิต — delta ของ lot + upsert ของ vendor (21 ก.ย. 2569, รายละเอียดใน CLAUDE.md)
- `push_lots` ส่งเฉพาะที่เปลี่ยน (snapshot `logs\dp_lots_snapshot.json` รูปแบบ `v: 2`) · ไม่มี snapshot → **adopt** อ่านจาก dp แล้ว diff
- **ห้ามกลับไปลบ+ใส่ทั้งชุดทุกวัน** — ~12,600 ล็อต × ดัชนี 4 ตัว ≈ 120,000 แถว = เกินโควตาในรอบเดียว
- `vendor_sync` upsert ทุกวัน · replace ทุก 7 วัน · ข้อมูลเดิม = ไม่ยิงเลย (lot/PO/vendor)
- เปลี่ยนสเปก → แก้ `tests/test_mock.py` ส่วน "ตัวกันเปลืองโควตา D1" + `tests\e2e_dp_delta.py` ด้วย
- **ก่อนแก้ `odoo/dp_sync.py` ให้ stage ไฟล์สดจากเครื่องเสมอ** (ไฟล์นี้เคยถูกย้อนมาแล้ว — ต้นเหตุของรอบนี้)

## 🏬 การเบิกรายสาขา (21 ก.ย. 2569) — `master_sync.py`
- `read_group` การใช้ต่อเดือน group ด้วย `["product_id", "location_id"]` → แถวละ `branches` · `usage` = Σ ทุกสาขา (เท่าเดิม)
- ห้ามใช้โอนคลัง→สาขาเป็น demand · เทสต์ `python tests\test_master_branches.py`
- 💰 ต้นทุน (22 ก.ย.): `pick_cost()` std → avg → PO ล่าสุด → vendor (หน่วยตรง) · ส่ง `cost_src` เสมอ · เทสต์ `tests\test_master_cost.py`

## 🛒 กล่องคิว PR จาก dp เช็คเองทุก 1 นาที (22/09/2026)
- เจ้าของกดเปิด PR จาก dp แล้ว "ไม่เด้ง" — แถวอยู่ในคิว dp จริง · กล่องใน `ui/index.html` เดิมโหลดเฉพาะตอนเปิดหน้า/สลับแท็บ/⟳ และซ่อน error
- แก้: `prqStartPoll()` 60 วิ (อ่านอย่างเดียว) · ป้าย 🆕 + title `(N)` เมื่อมี id ใหม่ · โหลดล้ม = โชว์กล่องพร้อมสาเหตุ · F5 พอ · เทสต์ `tests\ui_smoke_prq_poll.py`

## 🤖 บอทเปิดใบขอซื้อจากคิว dp ให้เอง (22/09/2026 บ่าย — เจ้าของสั่ง "ให้มันวิ่งลง Odoo เลย")
- `ui/server.py → _prq_auto_loop` ทุก 60 วิ: แถวใหม่ในคิว → `run_queue(dry_run=False, submit=True)` · จำ id ใน `logs\prq_auto_done.json` (เปิดได้ครั้งเดียว กันซ้ำเมื่อรายงานกลับ dp ไม่ผ่าน) · ล้ม = ไม่ลองซ้ำเอง
- **ไม่ approve ให้** — เจ้าของกด Approve เอง (กฎเหล็กยังอยู่ · ขอ approve อัตโนมัติต้องถามใหม่)
- ปิด: `config.yaml → pr_queue.auto_create: false` · โหมด --sync-dp ไม่ทำ · `GET /api/prq_auto` สถานะ · UI ติ๊กใบใหม่ให้ (`tickJustMade`)
- เทสต์ `tests\test_prq_auto.py` (8) · ต้องรีสตาร์ท RUN.bat (แก้ server.py + app.py)
- ✖ ยกเลิกในคิว (22/09 เย็น): `POST /api/prq_cancel` → dp `/api/pr-queue/cancel` · ปุ่มหัวกล่อง + รายแถว · ask() ก่อน · จด cancelled ใน prq_auto_done · "ปิดอยู่" ในบรรทัดสถานะ = ยังไม่รีสตาร์ท RUN.bat
- 22/09 เย็น: แถวคิว dp อยู่**ในตาราง Purchase Request** (`tr.qrow` สีฟ้า · `queueRowsHtml()` · ปุ่ม 🛒/✖ รายแถว + `#pr-qbar` หัวตาราง · `.qsel` แยกจาก `.sel`) — กล่อง `#sec-prq` ไม่มีแล้ว
- 🐞 22/09 เย็น: ใบร่างเปิดได้แต่ "ไม่มีบรรทัด" (PR2609-0248) → `_verify_lines()` อ่านนับจริงหลัง create · 0 → สร้างบรรทัดตรงด้วย relation_field · ยัง 0 → ok=False ไม่ส่งขออนุมัติ + รายงาน failed · ดู `line_diag` ก่อนเดา · เทสต์ `test_pr_lines_verify.py`
- ✅ **22/09 ค่ำ สาเหตุจริง = Delivery Location**: บรรทัดเข้าใบครบ (`line_diag` นับได้ 1) แต่ `action_send_request` นับเฉพาะบรรทัดที่มี `location_id` (many2many stock.location · ไม่ required ที่ไหนเลย) · พิสูจน์: เติม EKW-WHS ให้บรรทัด PR2609-0251 แล้วกดซ้ำ → department_approve
  → `recent_choices()` เอา location จากใบล่าสุดของบริษัท (whs=TLH เลือกที่ขึ้นต้น TLH · override `pr_queue.location` · fallback stock.warehouse) + urgency/impact/priority จากใบล่าสุด · ผล/ป๊อปอัป/log มีบรรทัด 📍 · เทสต์ `tests\test_pr_location.py` (8) · **รีสตาร์ท RUN.bat**

## 📝 ชื่อเต็ม + 🖼 รูปสินค้า → dp (23/09/2026 รอบ 2 — รายละเอียดใน CLAUDE.md)
- `master_sync.full_product_name()` ใช้ `display_name` ตัด `[รหัส]` นำหน้า → dp ได้ชื่อ + variant (Size/Length/Volume) · `name` เดิมของ Odoo ไม่มี variant
- `odoo/image_sync.py` ชุดที่ 6 ใน `_dp_run_all`: ถาม dp ว่าขาดรูปไหน → รูปการ์ดสินค้า (image_1920 != False) → ไม่มีก็รูปแนบใบรับของล่าสุด → POST เฉพาะที่ขาด · `config.yaml → image_sync` · เทสต์ `tests\test_image_sync.py` (6) · **รีสตาร์ท RUN.bat หลัง deploy dp**

## 📦 SOH = Available (On hand − Reserved) (23/09/2026 รอบ 3 — รายละเอียดใน CLAUDE.md)
- `master_sync.py` read_group stock.quant `quantity, reserved_quantity` → `soh_* = max(0, q − reserved)` + `reserved` รวม · fallback On hand ถ้าไม่มีฟิลด์ · เทสต์ `tests\test_master_available.py` (2) · รีสตาร์ท RUN.bat

## 🔌 ไม่ส่งขึ้น dp หลังย้ายเครื่อง (30/09/2026 — รายละเอียดใน CLAUDE.md)
- สาเหตุ: `_FinanceDailyBots\Finance_Daily\RunAllBots.ps1` ชี้ path เครื่องเก่า (`C:\Users\vee.vs\...`) → AURA "ไม่พบไฟล์" ทุกเช้า · แก้ด้วย PowerShell ที่เจ้าของรันเอง **ห้าม commit .ps1 ผ่าน bridge** (MOTW)
- ย้ายเครื่อง/เปลี่ยน path เมื่อไร → เช็ค 2 ที่นี้เสมอ: RunAllBots.ps1 (dp Stock Sync + dp Forecast Monthly) และ shortcut OPEN.bat
- หลักฐานการส่งอยู่ที่ **`logs\dp_push.log`** (ทุกบรรทัด `[dp]` มีเวลา) · อ่านก่อนเดาเสมอ
- Master ล้ม → ส่งชุดที่เหลือต่อ สถานะ `partial` (นับว่าส่งแล้ววันนี้) · ไม่ return ทิ้งทั้งชุดแบบเดิม
- **กัน dp บวม**: ให้ส่งอัตโนมัติเครื่องเดียว (`config.yaml → dp.auto_push_hosts`) — 2 เครื่องสลับส่ง = snapshot ไม่ตรง → 409 → replace ~120k แถว/วัน
- git: ขึ้นเกือบทุกอย่าง ยกเว้น `.env` / `profile/` / `.venv/` / `node_modules/` / `logs/dp_lots_snapshot.json` / `logs/dp_last_auto_push.txt` / ไฟล์ >10MB


## 6 ต.ค. 2569 — RHO ไม่นับ + Assets Running → dp
- `master_sync.exclude_locations` (config) ค่าตั้งต้น `EKW-CNI/RHO` → ช่อง `soh_rho` แยก ไม่อยู่ใน soh_ekw/branch · ของจองใน RHO ไม่นับ
- `odoo/asset_sync.py` ดึง `account.asset` state=open → `{code,name,profile,analytic,branch}` (branch = [รหัส] ของ analytic) → dp `/api/import/assets` · ขั้นใน `_dp_run_all` หลัง Master · `config.yaml → asset_sync`
- เทสต์ `test_master_rho.py` · `test_asset_sync.py`

## 📦 PO ค้างรับ ตัดสินจากใบรับ ไม่ใช่ `date_done` (15/10/2026 — รายละเอียดใน CLAUDE.md)
- เจ้าของเจอ PO2604-0425 ใบรับ Done ครบ 2 ใบ (REC/EKW-WHS-2607-0006 + backorder -0039) แต่ยังโผล่ในแท็บ → `purchase.order.line.date_done` ไม่ถูกเติม **ห้ามใช้ตัดสินว่ารับแล้ว**
- `po_dates.fetch_outstanding_po_lines()` domain ใหม่ `["move_ids.state","not in",["done","cancel"]]` · ไม่มี move_ids → ถอยไปกรอง `qty_received < product_qty`
- แถวมี `qty` = สั่ง − รับแล้ว (ใช้ในแท็บ/CSV/อีเมล/dp `pr_qty`) + `qty_ordered`, `qty_received` · UI คอลัมน์ "ค้างรับ" + บรรทัดเล็ก "สั่ง · รับแล้ว"
- เทสต์ `python tests\test_po_dates_received.py` (4) + `test_mock.test_po_dates` · รีสตาร์ท RUN.bat
- ✅ เจ้าของยืนยันแล้ว: PO2604-0425 หายจากแท็บ (15/10/2026)
- ✅ `vendor_sync.py` (on_time แท็บผู้ขาย) แก้เป็นใบรับแล้ว — `fetch_receipts()` · เทสต์ `python tests\test_vendor_ontime.py` (6)

## 20 ต.ค. 2569 — ส่ง "PO ค้างรับรายบรรทัด" ขึ้น dp (ให้ dp ตรงกับหน้า 📦 PO ที่ยังค้างรับ)
- `po_dates.fetch_outstanding_po_lines` เพิ่มคีย์ `inv_id` (default_code) ในแต่ละแถว
- `dp_sync.push_open_pos(rows, companies, cfg)` → POST `/api/import/open-pos` ต่อบริษัท (ชื่อตาม master_sync.DP_COMPANY, replace ทั้งชุด, ส่งแม้ไม่มีแถว)
- `ui/server.py _dp_run_all` เพิ่มขั้น "PO ค้างรับรายบรรทัด" (ใช้ all_rows ที่ดึงไว้แล้ว, ตัด EX*, try/except ไม่กระทบขั้นอื่น; dp รุ่นเก่าไม่มี endpoint → log เตือนแล้วไปต่อ)
- เมื่อแก้ master_sync (r26) เปลี่ยนชื่อบริษัทซ้ำ (Lumie) ใช้ `ชื่อ-{id}` — push_open_pos ใช้ id→ชื่อ จาก DP_COMPANY โดยตรงจึงไม่ชนกัน
- ใช้: เปิด RUN.bat ใหม่ → กด 🔄 "ส่งทั้งหมดขึ้น dp อีกครั้ง"
- (แก้ต่อ) `po_dates` นับ PO ที่ state = purchase **หรือ done (Locked)** — เดิมนับแค่ purchase ทำให้ PO ที่ถูกล็อกแต่ใบรับยังค้าง (เช่น Xeomin PO2610-0381) หายจากหน้าบอทและ dp
- (20 ต.ค. แก้ชื่อสินค้าหาย) `master_sync.full_product_name`: สินค้า ~225 รายการ display_name เหลือแค่ "(Size: …)" → ค้นชื่อเช่น Gauze Drain Sterile ไม่เจอ · ตอนนี้ถ้าผลขึ้นต้นด้วย "(" จะเติมชื่อ template (name / product_tmpl_id) นำหน้า — ต้องกด 🔄 ส่งใหม่ถึงจะแก้ชื่อใน dp
- **20 ต.ค. 2569 แค็ตตาล็อกสินค้าทั้งหมด:** `master_sync.fetch_catalog` (product.product ที่มี default_code ทุกบริษัท, อ่านอย่างเดียว) + `push_catalog` → dp `/api/import/catalog` (รหัส+ชื่อ ไม่สร้าง SKU) · `ui/server.py _dp_run_all` เพิ่มขั้นหลังขั้น PO ค้างรับ (try/except) — ให้ช่องค้นหา dp หาสินค้าที่ไม่มีสต็อก/ยอดใช้เจอ

## 🏢 ครบ 6 บริษัท (20/10/2026 — รายละเอียดใน CLAUDE.md)
- `config.yaml → companies` + `so.companies` = `[1, 2, 3, 4, 9, 15]` · หน้ารอ approve PR/PO/SO ดึงทุกบริษัท · `po_dates`/`expiry` ยัง `[1]` ตามเดิม (เจ้าของเลือก)
- Lumie Lab = **id 15** · ชื่อบน dp **`LumieLab`** (เพิ่มใน `DP_COMPANY` ของ master_sync / vendor_sync / image_sync / expiry + `pr_create.CO_ID`) — ห้ามปล่อยให้ `dp_company_name()` เดาจากคำแรก (ชนกับ Lumie House)
- เพิ่มบริษัทใหม่ครั้งหน้า: config `companies` + `so.companies` + `DP_COMPANY` ทุกไฟล์ (grep `DP_COMPANY`) + `pr_create.CO_ID` + ตารางใน CLAUDE.md
- รีสตาร์ท RUN.bat แล้วดูบรรทัด `[app] บริษัท: …` ต้องครบ 6 · `[app] ! account นี้ไม่มีสิทธิ์บริษัท id …` = ขอสิทธิ์ Odoo
- **22 ต.ค. 2569 ยอดเบิกเดือนปัจจุบัน (MTD):** `master_sync.fetch_mtd` (stock.move.line done → ลูกค้า ตั้งแต่วันที่ 1 ถึงตอนรัน, group ต่อสินค้า, อ่านอย่างเดียว) + `push_mtd` → dp `/api/import/mtd` · `ui/server.py _dp_run_all` เพิ่มขั้นหลังแค็ตตาล็อก (try/except — ไม่กระทบขั้นอื่น) · ใช้โชว์แท่ง Actual เดือนนี้บนกราฟใน dp เท่านั้น ไม่ปนเข้า usage/AVG

## 📗 Export Excel แท็บ PO ค้างรับ (3/11/2026 — รายละเอียดใน CLAUDE.md)
- ปุ่ม `#pd-xlsx` → `POST /api/export_po_report` → `po_dates.build_po_report()` → `exports\po_outstanding_*.xlsx` คอลัมน์เหมือนตาราง (`REPORT_COLS`) · ตัวกรองเดียวกับตาราง
- ปุ่ม 📤 Export ให้ dp = CSV รวมต่อรหัสสำหรับ dp **ห้ามเปลี่ยนรูปแบบ** · ถ้าเจ้าของบ่นว่า "export ไม่เหมือนแอป" = เปิดไฟล์ผิดปุ่ม
- เทสต์ `python tests\test_po_report.py` (7)

## 💰 วันหมดอายุ Export Excel มีต้นทุน/มูลค่า (3/11/2026 — รายละเอียดใน CLAUDE.md)
- `expiry.attach_costs()` (std → avg → PO ล่าสุด · ทีละบริษัท + คืน company_ids) เรียกเฉพาะใน `/api/export_expiry` · คอลัมน์ ต้นทุน/หน่วย · มูลค่าคงเหลือ · ที่มาต้นทุน + มูลค่าในชีตสรุป
- ไม่มีต้นทุน = ว่าง ห้ามใส่ 0 · เทสต์ `python tests\test_expiry_cost.py` (7)


## 🧹 3 พ.ย. 2569 — PO ผี (ใบยกเลิกแต่ใบรับยังเปิด) ทำให้ "PO ค้างรับ" เพี้ยน

**เจ้าของแจ้ง**: "มันจะมีพวก PO ผี ที่มัน Cancel ไปแล้ว แต่ยังค้างวนเวียนในระบบ ไอพวกนี้คือขยะ เอามันออกไป"
ตัวอย่างที่ส่งมา: **PO2506-0180** สถานะ CANCELLED (ยกเลิก 16/09/2025) แต่ยังวนอยู่ · สินค้าเป็นรหัส EX (ค่าใช้จ่าย)

### รากของปัญหา (ยืนยันจากโค้ด ไม่ใช่เดา)
`master_sync.py` นับ PO ค้างจาก `stock.move` ที่ state ∈ waiting/confirmed/partially_available/assigned
แต่ **ไม่เคยดู state ของใบ PO เลย** · ใน Odoo ถ้ายกเลิก **ใบ PO** โดยไม่ยกเลิก **ใบรับ (picking)**
move จะค้างเป็น assigned ตลอดไป → ถูกนับเป็น "ของกำลังจะมา" ไม่มีวันหาย
- หลักฐานตรงกับที่ dp เคยขึ้นเตือน: **"Odoo ว่าค้าง 17,000 Unit แต่ยืนยันด้วยเลข PO ได้ 3,000"**
  ส่วนต่าง 14,000 คือผีพวกนี้ — เพราะ `po_dates.fetch_outstanding_po_lines` (ตัวที่ dp ใช้จริง)
  กรอง `order_id.state in [purchase, done]` อยู่แล้ว จึงได้แต่ของจริง 3,000
- **ดังนั้นตัวเลขที่ dp ใช้วางแผน (po_out จาก `open_po_lines`) สะอาดอยู่แล้ว** — ที่เพี้ยนคือ `po_out_odoo`
  (เลขดิบจาก master_sync) ที่เอาไปโชว์ในข้อความเตือน และจะถูกใช้จริงถ้าวันไหนบอทไม่ได้ส่ง open-pos
- **ไม่กระทบ ML**: โมเดลเทรนจากประวัติการใช้ (JO/usage) ล้วน ไม่มีฟีเจอร์ PO เลย (ดู `ml/panel.py`)
  PO ผีทำให้ **แผนซื้อ** เพี้ยน (คิดว่าของกำลังมาเลยไม่สั่ง) ไม่ได้ทำให้ accuracy ตก — ห้ามบอกเจ้าของสลับกัน

### ที่แก้
- **ใหม่ `odoo/ghost_po.py`** — ค่าคงที่ร่วม `LIVE_PO_STATES` / `OPEN_MOVE_STATES` + `fetch_ghosts()` + `write_csv()`
  แยกขยะ 3 ชนิดเพราะวิธีแก้ต่างกัน:
  | ชนิด | นิยาม | วิธีเคลียร์ |
  |---|---|---|
  | `cancelled` | ใบ PO ยกเลิก/ยังไม่ยืนยัน (cancel·draft·sent·to approve) **แต่ใบรับยังเปิด** | Odoo › Inventory › ใบรับนั้น → Cancel |
  | `orphan` | ใบยืนยันแล้ว รับไม่ครบ **แต่ไม่มีใบรับเปิดเหลือ** (เคส Xeomin 20/10/2026) | ปิดบรรทัด/ใบ PO · dp ไม่นับให้อยู่แล้ว |
  | `stale` | ใบรับเปิดจริง แต่สั่งเกิน N เดือน (ตั้งต้น 6) | **คนตัดสิน — ระบบไม่ตัดให้เอง** |
- **`odoo/master_sync.py`** บล็อก "4) PO ค้างรับ": เพิ่มด่าน `["purchase_line_id.order_id.state", "in", LIVE_PO_STATES]`
  ใน query หลัก + query นับผีคู่กัน (`not in`) แล้ว `say()` ว่าตัดออกกี่หน่วยทุกรอบ ·
  fallback เปลี่ยน `["state", ...]` → `["order_id.state", "in", LIVE_PO_STATES]` ให้ชัด (ค่าเท่าเดิม — `line.state` เป็น related)
  **ถ้าเลขที่ตัดออกโตขึ้นเรื่อย ๆ = ทีมยกเลิก PO โดยไม่ยกเลิกใบรับ ต้องไปคุยกับจัดซื้อ ไม่ใช่แก้โค้ดเพิ่ม**
- **ใหม่ `ghost_po_report.py`** (root) — รันเดี่ยว READ-ONLY เขียน `exports\ghost_po_*.csv`
  `.\.venv\Scripts\python.exe ghost_po_report.py` (หรือใส่จำนวนเดือนต่อท้ายเพื่อเปลี่ยนเกณฑ์ stale)
- **ไม่แตะ `po_dates.py`** — กรอง `order_id.state` ถูกอยู่แล้ว · **ไม่แตะ `fetch_last_po_cost`** — ใช้
  `purchase.order.line.state` ซึ่ง related กับ `order_id.state` ใบยกเลิกไม่หลุดเข้ามาอยู่แล้ว

### ⚠️ ข้อห้าม
- **ห้ามให้บอทกดยกเลิกใบรับ/ใบ PO เอง** ทุกอย่างในรอบนี้ read-only — การลบขยะต้องมีคนดูแล้วกด
- `po_dates.fetch_outstanding_po_lines` ยังกรอง **ปีปัจจุบัน** เป็นค่าเริ่มต้น → PO ปีก่อนที่ยังเปิดจริงจะไม่เข้า dp
  (ตั้งใจแต่แรก กันตกใจ) แต่แปลว่า "ยอดที่ยืนยันได้" อาจต่ำกว่าความจริงนิดหน่อย — **ยังไม่ได้ถามเจ้าของว่าจะเปลี่ยนไหม**

### ทดสอบแล้ว (Odoo จำลอง — ไม่แตะ Odoo จริง)
- `ghost_po`: ใบยกเลิก + ยังไม่ยืนยัน → `cancelled` ✓ · รับไม่ครบไม่มี move → `orphan` ✓ · เปิดจริงแต่เก่า → `stale` ✓ ·
  **PO ของจริงไม่ติดแม้แต่ใบเดียว** ✓ · move ที่ done/cancel ไม่ถูกดึง ✓ · ยอดรวมถูก ✓ · ไม่มีขยะ = ไม่เขียนไฟล์ ✓
- `master_sync` domain: ของจริง 1,650 ผ่าน · ผี 1,100 ถูกตัด (เดิมนับรวม 2,750) ✓

## 🔎 PO ค้างรับ: ตัดใบคืนของ / ขยะ / ค่าบริการ (4/11/2026 — รายละเอียดใน CLAUDE.md)
- นับจาก `stock.move` ขาเข้าคลัง (`location_dest_id.usage = internal`) เท่านั้น — **ใบคืนของ (Return) ของ SLC มี picking_type_code = incoming** แยกด้วย code ไม่ได้
- ค้างรับ = min(move เปิด, สั่ง − รับแล้ว) · ≤0 = `is_junk` ตัดเสมอ · รหัส Odoo `OSX*` = ค่าบริการ รวมใน checkbox EX
- ชื่อใบรับ "/" = ปกติ (ยังไม่ Validate) ไม่ใช่ขยะ · `master_sync` PO ค้างก็กรอง usage internal แล้ว
- เทสต์ `python tests\test_po_dates_moves.py` (8) · บอทห้ามกด Cancel ใบรับ/ใบคืนเอง

## 📊 PO ค้างรับ รอบ 2 (4/11/2026 — รายละเอียดใน CLAUDE.md)
- `filter_ex(..., view=True)` ซ่อนไม่มีรหัส + backorder ที่รับไปบางส่วนแล้ว (qty_received>0) — เฉพาะหน้าจอ/Excel/อีเมล · **dp ใช้ view=False**
- ห้ามตีความ "ตัด '/' + ไม่ใช่ Done" ตรงตัว: ใบรับค้างทุกใบไม่ Done และเกือบทั้งหมดชื่อ "/" (ได้เลขตอน Validate)
- กล่อง Aging `#pd-aging` (renderAging, ฝั่ง browser) · แถวมี `value` บาทไม่รวม VAT (÷ currency_rate) · Excel มีคอลัมน์มูลค่า
- เทสต์ `python tests\test_po_view.py` (4)

## 📧 อีเมล PO ค้างรับมีกราฟ Aging (4/11/2026 — รายละเอียดใน CLAUDE.md)
- `Mailer.po_aging_html()` การ์ดยอด + แท่ง 5 ช่วง (ยังไม่ถึง / 0–30 / 31–60 / 60+ / ไม่มีวันนัด) · กราฟในอีเมล = table + bgcolor เท่านั้น ห้าม JS/SVG
- เทสต์ `python tests\test_po_email_aging.py` (7)

## 📧 อีเมล PO ค้างรับ รอบ 4 (4/11/2026 — รายละเอียดใน CLAUDE.md)
- body = สรุป + กราฟแท่ง**แนวตั้ง** 2 อัน (มูลค่า ฿ / จำนวน PO แยกช่วงอายุ) · **นับเป็น PO ไม่ใช่บรรทัด** · ตารางรายบรรทัดย้ายไปเป็น**ไฟล์ Excel แนบ** (`Mailer.send_mail(attachments=...)` → `ir.attachment`)
- CC เพิ่มผ่าน `config.yaml → mail.po_dates.cc_extra` (ตอนนี้ nan.aa@slc-group.com) เฉพาะอีเมล PO ค้างรับ
- เทสต์ `python tests\test_po_email_aging.py` (13)
- กล่อง Aging ในแท็บ PO ค้างรับก็เป็นกราฟแท่งแนวตั้ง 2 อัน (`vchart()`) นับเป็น PO แล้วเช่นกัน

## 📊 Vendor ยืด/หุบ + Dashboard HTML (Node.js) แนบอีเมล PO ค้างรับ (4/11/2026 — รายละเอียดใน CLAUDE.md)
- แท็บ PO ค้างรับ: คลิก vendor ในตาราง "Vendor ที่ค้างเกินกำหนดมากสุด" = ยืด/หุบดู PO
- `dashboard_po/build_po_dashboard.js` (Node, ไม่ใช้แพ็กเกจ) สร้าง HTML ไฟล์เดียวไม่พึ่งเน็ต · `odoo/po_dashboard.py` เรียก node · ไม่มี Node = ข้าม (อีเมลไม่ล้ม) · แนบพร้อม Excel ตอนกดส่งอีเมลเท่านั้น
- เทสต์ `python tests\test_po_dashboard.py` (7)

## 🏷️ หมวดสินค้า (Category) ตาม Prefix + TIP = Warranty Expire (4/11/2026 — รายละเอียดใน CLAUDE.md)
- `odoo/category.py`: prefix ของ **default_code** (CSA/FGC/FGP/FGS/FM1/FM2/FM3, อื่น = OTHER) · ชื่อมี TIP/TIPS ทั้งคำ = warranty
- แท็บ ⏳ วันหมดอายุ: dropdown/คอลัมน์หมวด · TIP แสดง "หมดประกัน/ใกล้หมดประกัน" + ป้าย 🛡 Warranty Expire · Excel มีคอลัมน์ ชนิดวันที่/หมวด + ชีต "สรุปต่อหมวด" · อีเมลมีหมวดและป้าย
- แท็บ 📦 PO ค้างรับ: dropdown/คอลัมน์หมวด · Excel 14 คอลัมน์ · Dashboard กรองหมวดได้ · ส่ง dp ไม่เปลี่ยน
- เทสต์ `python tests\test_category.py` (35)

## ⏳📧 อีเมลวันหมดอายุ = สรุป + แท่งซ้อนตามหมวด + ที่เก็บ→Action + แนบ Excel/Dashboard (4/11/2026 — รายละเอียดใน CLAUDE.md)
- `odoo/expiry_report.py` (analyze/build_mail) · Aging = หมดมาแล้ว 0–30/31–60/61+ วัน · Y = lot / ฿ · ไม่นับสินค้า TIP · Action: สาขา→คืนคลัง · คลัง→บดทำลาย/คืน vendor · พักรอทำลาย→เร่งปิดงาน
- Dashboard Node `dashboard_expiry/build_expiry_dashboard.js` · ทุก Dashboard ที่ส่งเมล **เก็บสำเนาใน `exports\`**
- เทสต์ `python tests\test_expiry_mail.py` (13)

## 📧📊 ส่งเมลปุ่มเดียว PO + หมดอายุ · Dashboard รวม 2 แท็บ (4/11/2026 รอบ 8 — รายละเอียดใน CLAUDE.md)
- ปุ่มเดียวที่แท็บ PO ค้างรับ (แท็บวันหมดอายุไม่มีปุ่มเมลแล้ว) · หมดอายุใช้บริษัท/หมวดเดียวกับแท็บ PO · horizon soon · ผู้รับชุด PO
- แนบ: Excel PO · Excel หมดอายุ · `dashboard_YYYYMMDD.html` จาก `dashboard_combined/build_dashboard.js` (สำเนาใน exports\)
- Dashboard หมดอายุ cross-filter (แท่ง/ชั้นหมวด/legend/การ์ดที่เก็บ/heat map Location×หมวด/location) + ตาราง Lot
- เทสต์ `python tests\test_combined_mail.py` (8)

## 🔄 Dashboard รอบ 9 + FIFO Analysis (4/11/2026 — รายละเอียดใน CLAUDE.md)
- การ์ดคลิกกรองได้ทุกแท็บ · "ข้อมูล ณ" มุมขวา · หมดอายุ: แท่งเรียงข้างกัน+data label · heat map นับ lot อย่างเดียว · ตาราง Lot รวม location ยืด/หุบ + Action
- `odoo/fefo.py`: FEFO 90 วัน จาก stock.move.line Done + quant ปัจจุบัน (หลักฐาน lot เก่าที่ยังค้าง → นับต่ำได้ ไม่กล่าวหาเกิน) · แท็บ 🔄 FIFO Analysis + ส่วนที่ 3 ในอีเมลรวม
- เทสต์ `python tests\test_fefo.py` (8) · `test_combined_mail` (10)
- FIFO: ค่าเริ่มต้นไม่นับปลายทาง "Virtual Locations/…" (ปรับยอดตรวจนับ/Scrap) · Dashboard มี checkbox "รวม Virtual Location" · อีเมลใช้แบบไม่รวมเสมอ (4/11/2026 รอบ 10)

## 🧾 PO ค้างรับ: ซ่อนใบรับ "/" ค้าง + ดูคู่ Vendor Bill (4/11/2026 รอบ 11 — รายละเอียดใน CLAUDE.md)
- `attach_receipt_bill` / `filter_ghost` ใน `odoo/po_dates.py` · ghost = ใบค้างทุกใบเป็น "/" + มีใบรับ Done ≥1 + Bill posted ≥ ใบรับ Done · checkbox `#pd-ghost` ค่าเริ่มต้น = ซ่อน · ส่ง dp ไม่ตัด
- เทสต์ `python tests\test_po_ghost.py` (5)

## 🚫 PO ที่ติ๊ก "Cancelled PO" = ตัดทุกที่รวม dp (4/11/2026 รอบ 12)
- `po_dates.cancel_flag_field` หา boolean field ตามป้ายจาก fields_get · `is_cancelled` ตัดใน `filter_ex` เสมอ · master_sync เพิ่ม domain · เทสต์ `test_po_cancelled.py` (6)

## 📝 สถานะ (ทีม) / Comment ต่อบรรทัด PO ค้างรับ (4/11/2026 รอบ 13 — รายละเอียดใน CLAUDE.md)
- `odoo/po_notes.py` → `logs/po_notes.json` (ไม่แตะ Odoo) · ปกติ / กำลังตามอยู่ / ขยะ-ไม่ต้องสนใจ · `POST /api/po_note`
- checkbox "ไม่รวมรายการที่ทีม mark ขยะ" (ค่าเริ่มต้นติ๊ก) · ขยะตัดจาก dp เสมอ (filter_ex view=False + master_sync) · Excel/Dashboard มีคอลัมน์ comment
- เทสต์ `python tests\test_po_notes.py` (8)

## 🔍 แท็บวันหมดอายุ รอบ 14 (4/11/2026)
- location ยืด/หุบ + เรียงคอลัมน์ + ค้นหาชื่อสินค้าแบบใกล้เคียง (`meta.products`, `xpFuzzy`) · ทุกแท็บ zoom อัตโนมัติตามจอ + ปุ่ม A−/A+

## รอบ 15 (4/11/2026) — Dashboard แท็บ ⏳ ตาราง Lot เป็นตัวตั้ง
- `dashboard_combined/build_dashboard.js`: ตาราง "Lot ไหนหมดอายุ..." เปลี่ยนเป็น **Lot (สินค้า×เลข lot) เป็นแถวหลัก** รวมคงเหลือ/มูลค่า/วันหมดอายุที่ใกล้สุด/สถานะทุกที่เก็บ → คลิกแถวเพื่อยืดเป็น 📍 Location (จำนวนต่อที่เก็บ + ประเภท + action) · key ยืด/หุบ = `สินค้า|lot` (`xOpen`)
- แก้บั๊กหุบไม่ได้: เดิมถ้ามีข้อความในช่องค้นหา location ที่มี ≤20 lot ถูกบังคับเปิดค้าง (`t&&o.rs.length<=20`) — เอาออกแล้ว
- ไม่มีการเปลี่ยน Python/ข้อมูล; ไม่ต้อง deploy (ไฟล์ node เรียกตอนกดส่งเมล)
- แก้ (ผู้ใช้เทียบ Odoo: Auto Approve เห็น 67 / 1 lot แต่ Odoo 184 / 2 lot): Dashboard ได้เฉพาะ lot ≤warn_days จึงไม่เห็น lot ที่ยังไม่ใกล้หมด → `_combined_collect` ดึงทุก lot (`ex_all`, ไม่รวมของหมดอายุปีก่อน) ส่งเข้า Dashboard; อีเมล/Excel/กราฟ/การ์ดยังใช้ `ex_rows` (≤warn_days) เหมือนเดิม · dropdown สถานะเพิ่ม "เฝ้าระวัง"/"ปกติ"/"ทุกสถานะ (ทุก lot)"
- ส่วนต่างที่เหลือกับ Odoo อธิบายได้: Stock On Hand รวมของไม่มี lot (ระบบไม่นับ, quant ต้อง lot_id) และทุกบริษัท (ระบบกรองบริษัทตามแท็บ PO) + Available vs On hand


## รอบ 16 (4/11/2026) — เรียงได้ทุกตาราง
- Dashboard (`dashboard_combined/build_dashboard.js`): helper กลาง `SO` / `th(id,key,label,cls,desc)` / `ord(id,arr,getters)` + click delegate บน `th[data-s]` → คลิกหัวคอลัมน์ = เรียง, ซ้ำ = สลับ ▲/▼ (คอลัมน์ตัวเลขคลิกแรก = มาก→น้อย) · ค่าว่างอยู่ท้ายเสมอ · re-render ตามตัวแรกของ id (p→pRender, x→xRender, f→fRender)
  ตารางที่เรียงได้: Vendor (`pv`) + PO ใต้ vendor (`pq`) · PO ทุกบรรทัด (`#p-dt` เดิม) · Lot/Location (`xd`, เรียงที่ระดับ Lot) · Heat map (`xh` ทุกคอลัมน์รวมหมวด) · FIFO: location (`fl`), สินค้าหยิบผิด (`fp`), รายการหยิบผิด (`fd`, เรียงก่อนตัด 2,000 แถว)
- UI หลัก `ui/index.html`: ตาราง PO ค้างรับ เรียงได้ (`PD_SORT`, `pdSortBy`, `pdSorted`, `pdTh`) — เรียงเฉพาะที่แสดงบนจอ ไม่กระทบ Excel/อีเมล · แท็บวันหมดอายุเรียงได้อยู่แล้ว (รอบ 14)
- ไม่เปลี่ยน Python/ข้อมูล · ไม่ต้อง deploy (ต้อง restart RUN.bat + Ctrl+F5 เพื่อให้ UI ใหม่ · Dashboard ใหม่เมื่อกดส่งเมลครั้งถัดไป)
- ยังไม่เรียง: ตารางในแท็บ Review/PR (รอ approve) และ Log — ถามเจ้าของแล้วว่าต้องการไหม


## รอบ 17 (4/11/2026) — ปุ่ม "📊 สร้าง Dashboard" + ไฟล์เดียวเขียนทับ
- แท็บ 📦 PO ค้างรับ: ปุ่ม `#pd-dash` → `POST /api/dashboard/generate` (`_combined_collect` + `build_combined_dashboard`) สร้าง Dashboard รวม (PO | หมดอายุ | FIFO) **โดยไม่ส่งเมล** ใช้ตัวกรองเดียวกับตาราง (ปี/บริษัท/หมวด/ค่าใช้จ่าย/ซ่อน "/"/ซ่อนขยะ) → เขียนทับ `exports\dashboard.html` แล้ว `os.startfile` เปิดในเบราว์เซอร์ (Windows) · ใช้เวลาเท่าตอนส่งเมล (ดึง Odoo + FIFO)
- `odoo/po_dashboard.py::_save(..., fixed=True)`: Dashboard รวมใช้ชื่อคงที่ `dashboard.html` (ทั้งปุ่มนี้และตอนส่งเมล) — ไม่มีไฟล์ `dashboard_YYYYMMDD_HHMMSS.html` เป็นกองอีก · ไฟล์เก่าที่มีเวลาลบเองได้ · ชื่อไฟล์แนบอีเมลยังเป็น `dashboard_YYYYMMDD.html` · Dashboard เดี่ยวรุ่นเก่า (po_/expiry_dashboard) ยังตั้งชื่อมีเวลา (ใช้แค่ในเทสต์)
- ถ้าไม่มี Node.js → แจ้งผิดพลาดพร้อมเหตุผล · ไม่ต้อง deploy (restart RUN.bat + Ctrl+F5)


## 📧 5 พ.ย. 2569 — AURA Manual (เลิก Auto run) + ส่งเมล dashboard.html หลัง dp Stock Sync (รายละเอียดใน CLAUDE.md)
- **เลิก Auto run 08:00** — `Setup.ps1` ลบ task `AURA_FinanceDailyBots` · รันเองด้วย shortcut "AURA - Run Finance Bots" เท่านั้น · ข้อความเก่า "ส่ง dp ทุกเช้า / Task Scheduler" ล้าสมัย
- **บอทตัวที่ 5 dp Stock Sync สำเร็จ → ส่งเมลแนบ `exports\dashboard.html`** ให้ 4 ทีม (DPM/Purchasing/Operation/Warehouse) — To: hongte.jb · reen.ns · nan.aa · CC: louis.ns · katai.su · jum.ps · king.ap · fern.tt · yai.pa · vee.vs · por.kh · non.at · body ให้แจ้งกลับ vee.vs@slc-group.com
- ไม่เช็กว่าไฟล์อัปเดตวันนี้ (ไฟล์อัปเดตทุกบ่าย → ที่ส่งเช้า = ข้อมูลเมื่อวาน) · ผู้รับตั้งใน `RunAllBots.ps1` (`$DashMailTo/$DashMailCc`) ไม่ใช่ `config.yaml`
- `.ps1` ที่เขียนผ่าน bridge → ต้องให้เจ้าของ `Unblock-File` (MOTW/Smart App Control) · ยังไม่เคยรันจริง


---
## 6 พ.ย. 2569 — ยอดเบิกรายวันต่อสินค้า → dp (กราฟรายสัปดาห์/รายวัน)

เจ้าของขอกราฟ week/day ใน dp (กดแท่งเดือนเพื่อเจาะลง) · ตอบคำถาม: ย้อน 24 เดือน · นิยามเดียวกับรายเดือน
- `odoo/master_sync.py`: `fetch_daily` / `push_daily` / `daily_plan` / `daily_mark_full` · อ่านอย่างเดียว
  - นิยาม = stock.move.line done → location_dest_id.usage=customer → ต่อ company · **วันที่ตามเวลาไทย** (UTC+7) (`_th_day`) → Σ รายวันของเดือน = usage รายเดือน (ทดสอบแล้ว รวมเคส UTC 31 ต.ค. 18:30 = ไทย 1 พ.ย.)
  - ดึงด้วย **search_read แบ่งหน้าด้วย id (keyset, 5,000/หน้า) ทีละเดือน** แล้วรวมวันใน Python — **ไม่ใช้ read_group `date:day`** เพราะป้ายวันที่ Odoo ขึ้นกับภาษา/เวอร์ชัน
  - 2 product_id ที่ code เดียวกัน (ref_old_id) รวมเป็นแถวเดียว (เหมือน push_mtd) · ส่งเฉพาะวันที่มียอด
  - **โหมด**: รอบเต็ม = `months` (ค่าเริ่ม 24) เดือน เมื่อยังไม่มี `logs/daily_sync.json` หรือรอบเต็มล่าสุดเกิน 30 วัน หรือ `DP_DAILY_FULL=1` · รอบปกติ = 60 วันล่าสุด (dp `replace` ช่วงนั้นแล้วใส่ใหม่ → แก้ย้อนหลังได้)
- `ui/server.py _dp_run_all`: เพิ่มขั้น "ยอดเบิกรายวัน" ต่อจาก MTD (try/except — ล้มแล้วไม่กระทบขั้นอื่น · `st["daily_error"]`) · config เสริม `master_sync.daily: {enabled: true, months: 24, recent_days: 60}` (ไม่ใส่ก็ใช้ค่าเริ่ม)
- push: dp `/api/import/daily` ก้อนละ 500 สินค้า · ก้อนแรก `replace` (ไม่มีแถวเลยก็ส่งก้อนว่างเพื่อล้างช่วงนั้น)
- ทดสอบ `test_daily.py` (RPC จำลอง): keyset หลายหน้า · วันเวลาไทย · รวมรหัสซ้ำ · Σ วัน = Σ เดือน · daily_plan 4 กรณี · push chunk/replace ✓ — **ยังไม่ได้ทดสอบกับ Odoo จริง** (รอบแรกดู log `[dp/daily]` ว่ากี่บรรทัด/เดือน และใช้เวลาเท่าไร)
- ⚠ รอบแรกย้อน 24 เดือนอาจนาน (25 หน้าต่างเดือน × หลายหน้า) — ปล่อยให้รันจนจบ · ถ้าอยากข้าม ตั้ง `master_sync.daily.enabled: false`


## 6 พ.ย. 2569 — ยอดใช้ใน dp ต่ำกว่า Product Moves (กำลังตรวจ · ยังไม่แก้นิยาม)
เจ้าของ: Nabota Botox 200U (FGP-83-N03001-02, Lumie) ใน Product Moves ใช้ ~460 unit/วัน (ต.ค.) · พ.ย. ~400/วัน สูงสุด 1,250 แต่ dp โชว์ AVG 2,583/เดือน (86/วัน)
- นิยามปัจจุบัน (master_sync ข้อ 3 + fetch_daily): stock.move.line done · `location_dest_id.usage = customer` · company_id ของบริษัทนั้น · **รวม `qty_done` ตามหน่วยของบรรทัด ไม่แปลงหน่วย**
- จุดที่น่าจะทำให้ต่ำ (ยังไม่ยืนยัน): (1) คลินิก Lumie ตัดของใช้ไปที่ location ที่ไม่ใช่ customer (Consumption / Production / Inventory adjustment) · (2) บางบรรทัดใช้หน่วย "ขวด" แต่บอทรวมเป็น Unit โดยไม่แปลง · (3) ยอดอยู่ในบริษัทอื่น (Lumie Lab id 15) · (4) Product Moves ที่เจ้าของดูรวมการโอนภายใน (คลัง→สาขา) ด้วย
- **เครื่องมือ:** `diag_usage.py [รหัส] [เดือน]` (read-only) → ตารางต่อเดือน: dp นับ (ดิบ/แปลงหน่วย) · ออกไปลูกค้าทุกบริษัท · ตัด/ใช้ภายใน · โอนภายใน · รับเข้า + รายละเอียด ต้นทาง→ปลายทาง×หน่วย · CSV ที่ exports\diag_usage_*.csv
- **ห้ามเปลี่ยนนิยามยอดใช้ทั้งระบบจนกว่าจะเห็นผล diag** — นิยามเดิมพิสูจน์ไว้กับ Master SLC 92.6% แต่ยังไม่เคยพิสูจน์กับ Lumie


### 6 พ.ย. 2569 — ผล diag_usage.py: บอทนับยอดใช้ถูกต้อง (ปัญหาอยู่ที่ calc.js ของ dp)
FGP-83-N03001-02: Lumie House ต.ค. 7,750 + AA 1,650 = 9,400 ตรงกับที่ dp นับ · ไม่มีตัดใช้ภายใน/ปรับสต็อก · หน่วยเดียวกัน · การโอนภายใน (EKW→สาขา) 148,000 ไม่ใช่การใช้ จึงถูกที่ไม่นับ → **ห้ามแก้นิยามยอดใช้ใน master_sync/fetch_daily** · ต้นเหตุ AVG ต่ำ = dp หารเดือนว่างก่อนเริ่มขาย (แก้ใน dp calc.js แล้ว) · `diag_usage.py` เก็บไว้ใช้ตรวจ SKU อื่นได้


## 6 พ.ย. 2569 (รอบ 13) — ตัด PO ค้างเก่า (>3 เดือน + ใบรับ "/" + ไม่ Done) ออกจากข้อมูลที่ส่ง dp
เจ้าของ (การ์ด "PO ค้าง" ใน drawer dp ยังโชว์ PO2607-0052 / PO2608-0030 / PO2608-0029 ที่ "รับของแล้ว (ยังไม่กดใน Odoo)"): *"PO ที่ค้างนานเกิน 3 เดือน, Reference = "/", Status ไม่ใช่ Done เอาออกให้หมด"*
- **ใหม่ `po_dates.drop_stale_slash(rows, months=3)`** — ตัดบรรทัดที่ครบทั้ง 3 ข้อ: (1) สั่งเกิน N เดือน (1 เดือน = 30 วัน → 3 เดือน = 90 วัน นับจาก `order_date`) (2) มีใบรับค้าง (`open_picks`) และ **ทุกใบ = "/"** (3) ใบเหล่านั้นไม่ Done (ใบที่ค้างอยู่ไม่ Done โดยนิยามอยู่แล้ว) · ถ้ามีใบเลขจริง (REC/…) ค้างสักใบ = ไม่ตัด · ไม่มี order_date / ไม่มี open_picks = ไม่ตัด
- **ต่างจาก ghost เดิม (รอบ 11)**: ghost ต้อง Done+Bill ครบ และตัดเฉพาะหน้าจอบอท · ข้อนี้ **ไม่ดู Bill** และตัดจาก **ข้อมูลที่ส่ง dp** (วันที่ PO + PO ค้างรายบรรทัด → ตัวเลข "PO ค้าง" / แผนซื้อ / การ์ด PO / แท็บตาม PO ของ dp) · แท็บ PO ค้างรับของบอทยังมี checkbox ghost เหมือนเดิม
- ใช้ใน `ui/server.py`: `_drop_stale()` ครอบ 3 จุด — `/api/dp/push_po_dates`, `_dp_run_all` ตอนส่ง `po_rows` และ `_open_rows` · log `[dp] ตัด PO ค้างเก่า … ออก N บรรทัด` ทุกรอบ (ถ้าเลขโตเรื่อย ๆ = คลังไม่ Validate/Cancel ใบรับ → คุยกับคลัง ไม่ใช่แก้โค้ด)
- ตั้งค่า: `config.yaml → dp.open_po_drop_slash_months` (ไม่ใส่ = 3 · 0 = ปิด)
- ทดสอบ: สั่ง 14/7, 6/8, 5/8 + ใบ "/" → ตัด · สั่ง 21/10 → อยู่ · ใบ "/"+REC/ → อยู่ · ใบ REC/ ล้วน → อยู่ · ไม่มีวันสั่ง/ไม่มีใบ → อยู่ · months=0 → ไม่ตัด
- **วิธีให้ dp เห็นผล:** เปิด RUN.bat ใหม่ → หน้า Export กด 🔄 ส่งข้อมูลทั้งหมดขึ้น dp (แต่ละบริษัทแทนที่ทั้งชุด PO ค้างเก่าจึงหายเอง) · ยังไม่ได้ตรวจกับ Odoo จริง


## 🔁 9 พ.ย. 2569 — ตัด "ซื้อขายระหว่างกัน" (SO แนบ / คู่ค้าในเครือ) ออกจากยอดใช้
เจ้าของ (ภาพ Product Move: `DLO/EKW-CNI-…` → Partners/Customers **11,000 หน่วย มี SO11953** เทียบกับ `WID/…` สาขาเบิกใช้จริง 50–100): *"ไม่นับรายการที่ซื้อขายระหว่างกัน ดูว่ามี SO แนบไหม หรือซื้อจาก Lumie ไหม ถ้าใช่ไม่ต้องนับ เพราะซื้อระหว่างกันเป็นหมื่น ทำให้ตัดสินใจผิดพลาด"*
- **ที่มาของปัญหา:** นิยามยอดใช้ = `stock.move.line` done → `location_dest_id.usage = customer` — การขายให้บริษัทในเครือผ่าน SO ก็ไปที่ Customers เหมือนกัน จึงถูกนับเป็น "ใช้" (เป็นหมื่นหน่วย/ครั้ง) → AVG/ROP/แนะนำสั่งพุ่ง (ตรงข้ามกับเคส Nabota ที่ต่ำเกิน)
- **`master_sync.usage_exclusion(rpc, say)`** คืนเงื่อนไขเพิ่ม (AND) ใช้กับ **ทั้ง 3 จุด**: รายเดือน `_fetch_company_master` · ยอดสะสมเดือนนี้ `fetch_mtd` · รายวัน `fetch_daily` → **ต้องใช้ชุดเดียวกันเสมอ** ไม่งั้น Σ รายวัน ≠ รายเดือน (การ์ดตรวจใน dp จะขึ้น ⚠) · ถ้าเพิ่มที่ query ยอดใช้ใหม่ต้องใส่ `+ excl` ด้วย
  - ข้อ 1 **SO แนบ**: `move_id.sale_line_id = False` และ `picking_id.sale_id = False`
  - ข้อ 2 **คู่ค้าในเครือ**: `picking_id.partner_id not in {res.company.partner_id ทุกบริษัท + ผู้ติดต่อลูก (child_of) + res.partner ที่ชื่อมี "lumie"}` (Odoo `not in` รวมแถวที่ไม่มี picking/partner ไว้ด้วย → ใบเบิก WID ที่ไม่มีคู่ค้าไม่หลุด)
  - ก่อนใช้ทดสอบเงื่อนไขกับ Odoo ด้วย query `limit=1` — ฟิลด์ไม่มี/สิทธิ์ไม่พอ = ข้ามข้อนั้นและ log `[ตัดซื้อขายระหว่างกัน] ใช้เงื่อนไขนี้ไม่ได้ …` (ไม่ให้ทั้งรอบล้ม) · log ทุกรอบบอกว่าใช้ข้อไหนอยู่ + จำนวนคู่ค้าในเครือ · cache 10 นาที
  - **ตั้งค่า** `config.yaml → master_sync`: `exclude_so: true|false` · `exclude_intercompany: true|false` · `intercompany_name: "lumie"` (ไม่ใส่ = เปิดทั้งคู่) · `configure_usage_exclusion()` ถูกเรียกต้น `_dp_run_all`
- **บังคับดึงรายวันใหม่ทั้งหมดอัตโนมัติ:** `daily_sync.json` เก็บ `rule` (`usage_rule_sig()`: v1|so|ic|ชื่อ) — กติกาเปลี่ยน (หรือไฟล์เดิมไม่มี rule) → `daily_plan` เป็น full 24 เดือนอีกรอบ (ไม่งั้นรายวันเก่ากว่า 60 วันใน dp ยังมียอดซื้อขายกันค้าง) · รอบแรกหลังอัปเดตจึงนานกว่าปกติ
- **เครื่องมือตรวจ:** `diag_usage.py [รหัส] [เดือน]` แยกเป็น `นับ` / `ตัด:SO แนบ` / `ตัด:คู่ค้าในเครือ` / `ไม่นับ` + คอลัมน์ "ตัดซื้อขายกัน" ต่อเดือน
- **ข้อควรระวัง (ถามเจ้าของแล้ว):** ข้อ 1 ตัด **ทุก SO** — ถ้า SLC/Lumie มีขายลูกค้าภายนอกผ่าน SO ด้วยก็ถูกตัดไปด้วย (ยอดใช้ที่ dp ใช้วางแผนคือการเบิก WID ของสาขา/คลินิก) · ถ้าต้องการตัดเฉพาะ SO ที่ขายให้บริษัทในเครือ ให้ตั้ง `exclude_so: false` แล้วพึ่งข้อ 2 (คู่ค้าในเครือ) อย่างเดียว
- **ยังไม่ได้ตรวจกับ Odoo จริง** — ทดสอบด้วย FakeRPC (SO แนบ 11,000 · Lumie 7,000 ถูกตัด · คู่ค้าภายนอก/ไม่มีคู่ค้านับ · ปิดกติกา = นับทุกอย่าง · ฟิลด์ sale_id ไม่มี = ถอยไปใช้ sale_line) → ให้เจ้าของรัน `diag_usage.py` เทียบ ก่อน/หลัง แล้วเปิด RUN.bat + 🔄 ส่งทั้งหมดขึ้น dp
- **ผลต่อ dp:** AVG/สถานะของ SKU ที่เคยถูกซื้อขายกันดันยอดจะ**ลดลง** (ถูกต้องขึ้น) · master push แทนที่ `usage_json` เองทั้งชุด


## 📧 14 พ.ย. 2569 — เมลสรุปเป็นอังกฤษ + CC ผู้บริหาร + CC nan.aa ในเมล Approve (รายละเอียดใน CLAUDE.md)
- **CC:** `[Approved]` รายครั้ง = `summary.cc` + `cc_approve_extra` (nan.aa) **ไม่ CC ผู้บริหาร** · สรุปวันนี้ / วันหมดอายุ = `summary.cc` + `cc_exec` (nisa, drsteven, fern.tt) · เมลรวม PO ค้างรับ+หมดอายุ = `summary.cc` + `po_dates.cc_extra` + `cc_exec` · AURA ทั้ง 2 ฉบับ + ผู้บริหาร · "ส่งหาตัวเอง" CC ว่างเสมอ · ตั้งค่าที่ `config.yaml → mail.summary.cc_approve_extra / cc_exec` (ฟังก์ชัน `_mail_cc(kind, mcfg)` ใน `ui/server.py`)
- **ภาษา:** เนื้อ + หัวเรื่องอีเมลสรุปทุกชนิด (รวม AURA) เป็นอังกฤษ · **Excel / `dashboard.html` / หน้า UI / chatter ask-reject ยังเป็นไทย**
- **กฎเวลาแก้ต่อ:** (1) ข้อความอังกฤษของเมลวันหมดอายุใช้ค่าคงที่ชุด `*_EN` ใน `expiry_report.py` — ห้ามแก้ชุดไทยที่ Dashboard ใช้ (2) footer ใน `combined_mail.FOOTERS` ต้องตรงกับ footer ใน `mailer.py` / `expiry_report.py` เป๊ะ (3) `_expiry_scope(..., en=True)` เฉพาะเนื้อ/หัวเรื่องอีเมล (4) `RunAllBots.ps1` ต้องคง UTF-8 มี BOM + CRLF แล้ว `Unblock-File`
- **ยังไม่ได้ทดสอบกับ Odoo/Outlook จริง** — ให้ลองพรีวิว/ส่งหาตัวเองก่อน


## 📧 14 พ.ย. 2569 (รอบ 2) — Remark ท้ายสรุป PO ค้างรับ (PO ยกเลิกแล้วแต่ไม่ลบในระบบ)
- `Mailer.PO_STALE_NOTE` ต่อท้ายส่วนกราฟของ `build_po_dates_summary` (ไม่มีแถว = ไม่แสดง) · เมลรวมได้ผ่านส่วนที่ 1 อัตโนมัติ · แก้ข้อความที่ค่าคงที่เดียวนี้ · น้ำเสียงสุภาพ ไม่จิก ลงท้ายให้ติดต่อ DPM Team – Veerachai (รายละเอียดใน CLAUDE.md)


## 📧 14 พ.ย. 2569 (รอบ 3) — ตัวเลข PO ค้างเกิน N วันในเมล + ชีต "Stale candidates" (รายละเอียดใน CLAUDE.md)
- Stale = เกิน ETA มาแล้ว > `po_dates.stale_days` (config, default 90) วัน · เป็น "ผู้สมัคร" ไม่ใช่ข้อเท็จจริงว่ายกเลิกแล้ว
- เมล: `Mailer.stale_note_html(stale, days)` (Remark + บรรทัดตัวเลข PO/฿/% ถ้ามี) · Excel: `build_po_report(..., stale_days)` เพิ่มชีต "Stale candidates" (เรียง Buyer) + "Stale by buyer" · Buyer = `purchase.order.user_id` (อ่านไม่ได้ = "(ไม่ระบุ)") · ตัวเลขเมล/Excel มาจาก `po_dates.stale_stats` ที่เดียว

## Dashboard SLC theme + Thai/English (รอบ 18 · 14/11/2026)
`dashboard_combined/build_dashboard.js` + `slc_logo.png` (ข้างสคริปต์) · ปุ่ม ไทย/English (localStorage `slc_dash_lang`, default ตาม browser) · ข้อความไทยใหม่ใน JS ต้อง `TT('…')` + เพิ่มใน dict `EN` · ห้ามแปลข้อมูลจริง · regex ในเทมเพลตใช้ `\\s` · มุมขวาบนมีบรรทัด "ดึงจาก Odoo ด้วย Python Scraping" · ห้ามเปลี่ยนชื่อ class ที่ JS ใช้

## KPI PR → PO (รอบ 19 · 16/11/2026)
`odoo/pr_po.py` (read-only) · ตัวหลัก = PR approved ครบ → PO ใบแรกสร้าง (B) วัดกับ `pr_po.sla_days` (7) · อ้างอิง = PR สร้าง → PO (A) · ค้าง = PR approved ไม่มี PO · Buyer = `purchase.order.user_id` · ตัวเชื่อม `purchase.order.purchase_request_ids` (หาเองถ้าไม่มี) · วัน approved หาจากฟิลด์ approv* แล้ว chatter · ตรวจที่ `/api/pr_po_diag` · เมลส่วน 4 `combined_mail.kp_html` · แท็บ `kp` ใน `build_dashboard.js` (แก้ไฟล์นี้ตรงๆ — `mk_dash.py` เลิกใช้) · ข้อความไทยใหม่ต้อง `TT()` + `Object.assign(EN,…)`


## 18 พ.ย. 2569 — 🔀 Product Move (ของเข้า/ออกคลังหลัก EKW รายวัน) → dp กราฟในหน้า SKU
- เจ้าของ (dp): "ขอกราฟ Product Move แบบ Outgoing กับ Incoming ว่าของเข้า-ออกคลังตอนไหน จำนวนเท่าไร" · ตอบคำถาม: ต้องเป็น stock.move จริงจาก Odoo.
- `odoo/master_sync.py` ท้ายไฟล์: `MOVES_DAYS=120` · `is_main_loc(name)` = ขึ้นต้น EKW และไม่มี segment RHO/SHO (ตรงกับ dp รอบ 41) · `move_kind(src_main, dst_main, src_usage, dst_usage)` → in_po (supplier) / in_tr (internal, transit) / in_adj · out_use (customer) / out_tr / out_ret (supplier) / out_adj · ย้ายภายในคลังหลัก = ไม่นับ · `fetch_moves()` search_read stock.move.line state=done + `'|' location_id.complete_name =ilike EKW% , location_dest_id.complete_name =ilike EKW%` แบ่งเดือน keyset (MOVES_PAGE 5000) → อ่าน stock.location (complete_name, usage) → รวม (สินค้า, วันเวลาไทย, kind) → code = ref_old_id หรือ default_code · `push_moves()` → dp `POST /api/import/moves` (ก้อนแรก replace ช่วง ≥ from).
- `ui/server.py` ขั้นส่ง dp: บล็อกใหม่หลัง "ยอดเบิกรายวัน" ก่อน forward_probe · config `master_sync.moves: {enabled: true, days: 120, prefix: EKW}` (ไม่ใส่ = ค่าตั้งต้น) · error → log `[dp] ! ส่ง Product Move ไม่สำเร็จ` ไม่กระทบขั้นอื่น · log `[dp/moves] …`.
- ต้องใช้ dp รุ่น 18 พ.ย. 2569 (sw dp-v116) ขึ้นไป (มี endpoint) · อ่านอย่างเดียวจาก Odoo · ทดสอบ: py_compile + unit is_main_loc/move_kind เท่านั้น — รอบแรกกับ Odoo จริงให้ดู log จำนวนบรรทัด/สินค้า.


## 18 พ.ย. 2569 (2) — 🔎 /api/doc_trace: Timeline PR → อนุมัติ → PO → ยืนยัน → รับของ → บิล (ให้แท็บ "ค้นหา PR/PO" ของ dp)
- `odoo/doc_trace.py` ใหม่ (read-only): `search(rpc, q)` (purchase.request + purchase.order name ilike ≤15 ใบ, exact มาก่อน) · `trace(rpc, q, cfg, pick)` → เลือกใบ (exact / pick 'model:id' / เจอใบเดียว · หลายใบ = need_pick) → PR↔PO ผ่าน `pr_po.pick_link_field` (config `pr_po.link_field`) → stock.picking (`purchase_id` หรือ `origin`) → account.move (in_invoice, invoice_origin) → ประวัติ state ทุกเอกสาร (`mail.tracking.value` [field_id|field].name = state + `mail.message.author_id/date`) → `mail.activity` (รอใคร) → events (เวลา UTC + th) · milestones · steps (วัน) · stuck · total_days.
- `ui/server.py`: `GET /api/doc_trace?q=&pick=` (ใต้ lock · error = JSON 500). dp เรียกผ่าน `GET /api/doc-trace` (proxy ไป `DP_BOT_URL` ค่าตั้งต้น http://127.0.0.1:8765) — บอทต้องเปิดอยู่ + login Odoo.
- ทดสอบ: rpc จำลองใน scratchpad เท่านั้น (ยังไม่ได้รันกับ Odoo จริง) · ส่วนที่อ่านไม่ได้ (ไม่มีสิทธิ์/ไม่มีโมเดล) ข้ามเงียบ.


## 18 พ.ย. 2569 (3) — Note จาก dp → แท็บ Notes ของใบ PR (find_note_field)
- ปัญหา: Note ที่พิมพ์ในกล่องเปิด PR ของ dp ไม่ขึ้นแท็บ Notes ใน Odoo — เดิม build_vals เขียนเฉพาะ `description`.
- `odoo/pr_create.py`: `find_note_field()` (config `pr_create.note_field` → arch ฟอร์ม page Notes/หมายเหตุ → ชื่อที่พบบ่อย) + `_note_val()` (html → `<p>` ต่อบรรทัด) · `create_pr` เก็บ `desc["note_field"]` · ฟิลด์ Notes ≠ description: Notes = ข้อความคนพิมพ์ + Target date · description = เหตุผลระบบเหมือนเดิม · ผลลัพธ์ (detail) บอกช่องที่ลง/เหตุผลถ้าหาไม่เจอ.
- `ui/server.py` `/api/pr_fields` เพิ่ม `note_field`. ถ้าเดาผิด: ตั้ง `pr_create: {note_field: <ชื่อฟิลด์>}` ใน config.yaml.


## 18 พ.ย. 2569 (4) — 📦 /api/product_trace: ค้นชื่อสินค้า → PR / PO / ของเข้าล่าสุด (ให้แท็บ "สินค้านี้สั่งไปหรือยัง" ของ dp)
- `odoo/doc_trace.py` เพิ่ม `product_search()` + `product_trace(rpc, q, cfg, pick, days=365)`: product.request.line (many2one → purchase.request หาจาก fields_get) · purchase.order.line (+หัว PO, PR link) · stock.move incoming done + stock.move.line lot · verdict po_open / po_wait / pr_open / clear / none. read-only.
- `ui/server.py`: `GET /api/product_trace?q=&pick=&days=` (30–730 วัน · ใต้ lock). dp เรียกผ่าน `/api/prod-trace`.
- ทดสอบ rpc จำลองเท่านั้น — รอบแรกกับ Odoo จริงให้ลองค้นสินค้าที่รู้ผล (เช่น Nabota 200 U).


## 19 พ.ย. 2569 — /api/doc_trace + /api/product_trace ไม่รอ lock นาน (ตอบ 503 busy)
- ปัญหา: dp ขึ้น "ติดต่อบอทไม่ได้" ทั้งที่บอทเปิดอยู่ — เพราะคำขอค้นหารอ `lock` ขณะบอทส่งข้อมูลขึ้น dp/ดึง approve (หลายนาที) จน dp ตัดที่ 90 วิ.
- `ui/server.py`: `_lock_or_busy(timeout=10)` (asyncio.wait_for(lock.acquire())) + `_BUSY()` → 503 `{busy, error}` · ใช้ใน 2 endpoint ค้นหา (release ใน finally). endpoint อื่นใช้ `async with lock` เหมือนเดิม.


## 20 พ.ย. 2569 — location ลงท้าย RHO/SHO → soh_rho ทุกที่ (ไม่ต้องใส่ชื่อใน config)
- `master_sync.py`: เพิ่ม `CLAIM_TAILS=("RHO","SHO")`; `is_excluded_location()` ตรวจ segment RHO/SHO (ยกเว้น segment แรก = ชื่อคลัง · แยกด้วย `[/\- ]` ตรงกับ `is_main_loc`) ก่อนเทียบรายการใน config · `bucket_of()` เรียกเสมอ (เดิมข้ามถ้า exclude ว่าง) → ของใน EKW-CNI/RHO และ EKW-CNI/SHO ไป `soh_rho` ไม่นับ `soh_ekw` / จอง.
- ไม่โดน: EKW-CNI/SOH, EKW-CNI/ROH, EKW-CNI/PRO, location ชื่อ "SHO" เดี่ยวๆ. ต้อง **ปิด/เปิด RUN.bat** แล้วซิงก์ Master ใหม่ถึงจะมีผล. dp รอบ 56 กันตัดซ้ำเอง.


## 24 พ.ย. 2569 — 🔁 ซื้อขายระหว่างบริษัทในเครือ: `odoo/ic_order.py` + `POST /api/ic_order`
- dp (#/ic) → `POST /api/ic_order` body {seller, buyer, lines:[{code, inv_id, s_code, s_inv_id, qty, whs, name, price?}], markup, vat:{co:bool}, vat_rate, cost_incl_vat, note, target_date, user, dry_run, submit}. รอ lock ≤30 วิ ไม่ได้ = 503 busy.
- ขั้นตอน `ic_order()`: ①`resolve_products` ฝั่งผู้ขาย (s_code=ref_old_id / s_inv_id=default_code) + อ่าน `standard_price` ใน context บริษัทผู้ขาย ②ลูกค้าใน SO = `res.company.partner_id` ของผู้ซื้อ ③ภาษีขาย: `account.tax` type sale, percent, amount=VAT%, ไม่รวมในราคา ของบริษัทผู้ขาย (ตั้งชื่อที่ต้องการได้ `intercompany.sale_tax_name` ใน config.yaml) — ผู้ขายไม่จด VAT = ใส่ `tax_id [(6,0,[])]` ล้างภาษีตั้งต้น ④ราคา `ic_unit_price` (ตรงกับ dp calc.js icPrice) ⑤**PR dry-run ก่อนเสมอ** (create_pr ของผู้ซื้อ) จับคู่ไม่ครบ = หยุดก่อนสร้าง SO ⑥สร้าง `sale.order` (draft · origin "dp IC → ผู้ซื้อ" · note · commitment_date) → อ่านบรรทัดกลับ ราคา/ภาษีที่ Odoo ใส่ทับไม่ตรง = write แก้กลับ · ตรวจ amount_tax ⑦`create_pr(..., submit=True)` ผู้ซื้อ (Note มีเลข SO + ราคา + VAT) ⑧เขียนเลข PR ลง `client_order_ref` ของ SO.
- กฎ: **ไม่เรียก action_confirm ของ SO** (FORBIDDEN) · PR ส่งขออนุมัติ = action_send_request เดิม (ไม่ใช่อนุมัติ) · ตั้ง `rpc.company_ids` ชั่วคราวด้วย `_Co` (OdooRPC._ctx ทับ allowed_company_ids) แล้วคืนค่าเดิม · SO สำเร็จแต่ PR ล้ม → คืน ok=false + เลข SO ให้คนลบ/เปิด PR เอง.
- ทดสอบ mock RPC: SLC→Lumie 10×10 บาท = 10.30 + VAT 0.721 (รวม 110.21) ใส่ภาษี 7% · Lumie→SLC = 10.30 ไม่มีภาษี (ต้นทุนยังไม่รวม VAT → 11.02) · ราคา Odoo ทับ → แก้กลับ · ผู้ขาย=ผู้ซื้อ / หาสินค้าไม่เจอ → IcError. **ยังไม่ได้รันกับ Odoo จริง** — ต้องมีสิทธิ์ทั้ง 2 บริษัท + สิทธิ์ Sales ในบริษัทผู้ขาย.


## 24 พ.ย. 2569 (2) — ic_order: Markup % รายบรรทัด + Lumie Lab จด VAT
- บรรทัดจาก dp มี `markup` → `mk = line.markup` (ไม่ส่ง = body.markup) ใช้กับ `ic_unit_price` · out_lines มี `markup` · Note PR/SO = "ต้นทุน+X%" หรือ "Markup ตามรายการ (3%/5%)".
- `price` ที่ dp ส่งใช้เฉพาะสินค้าที่ต้นทุนใน Odoo = 0 (มีต้นทุน = ใช้ Markup เสมอ).
- `DEFAULT_VAT["LumieLab"] = True` (Lumie Lab จด VAT · Lumie = Lumie House ไม่จด — เจ้าของยืนยัน). เทสต์ mock: SLC→Lumie markup 5% = 10.50 + VAT 0.735.


## 14 ธ.ค. 2569 — ค้นหา PR/PO ไม่ติด lock (แท็บที่ 2) · เปิดแท็บ Odoo ใหม่เองเมื่อถูกปิด · doc_trace เร็วขึ้น
- ปัญหา (เจ้าของ): "ค้นหา PR PO ชอบใช้ไม่ได้ บอกเกิน 1-2 นาที" — `/api/doc_trace` + `/api/product_trace` ใช้ lock เดียวกับงานยาว (ส่งขึ้น dp ทุกเช้า ~5 นาที, ดึง approve) → 503 busy / dp ตัด 90 วิ · log: 27/11, 8/12, 11/12 "Page.evaluate: Target page, context or browser has been closed" (แท็บ/หน้าต่าง Odoo ของบอทถูกปิด → พังจนเปิด RUN.bat ใหม่).
- `odoo/session.py`: `page_alive()` · **`ensure_page()`** แท็บหลักปิด → `context.new_page()` + goto /web + `rpc.page = page` (คง company_ids) + ensure_login(120) · browser ทั้งตัวปิด → stop pw + `start()` ใหม่ (profile เดิม) + ensure_login · **`ro_rpc()`** แท็บที่ 2 ใน context เดิม (goto `/web/static/img/favicon.ico` ให้ได้ origin) → OdooRPC แยก — งานอ่านอย่างเดียวไม่ชนงานบนแท็บหลัก. ทดสอบกับ Odoo จำลอง + Chromium จริง: ro แท็บค้นได้ · ปิดแท็บหลัก → เปิดใหม่ · ปิด browser → เปิดใหม่ + login.
- `ui/server.py`: `_ro_job(key, fn)` — แคชผล 3 นาที (ไม่แคช error/need_pick/partial) · `ro_lock` ทีละคำค้น รอ ≤ 15 วิ · เพดานทั้งงาน 70 วิ (dp ตัด 90) · ช้า/คิวยาว = 503 `busy` (dp ลองใหม่ให้เอง) · เปิดแท็บที่ 2 ไม่ได้ → ถอยไปแท็บหลักแบบ `_lock_or_busy` เดิม · `_dp_run_all` เรียก `ensure_page()` ก่อนเริ่มส่ง.
- `odoo/doc_trace.py`: `_fields` แคช fields_get 30 นาที (`_FCACHE`) · `search` ยิง PR/PO พร้อมกัน · `trace`: fields 3 โมเดลพร้อมกัน · PR/PO อ่านพร้อมกัน · ใบรับของ + บิลพร้อมกัน · ประวัติ state 3 ชุด + งานค้าง 3 ชุดพร้อมกัน · ส่วนเสริม (บิล/ประวัติ/งานค้าง) เพดาน `PART_TIMEOUT` 25 วิ ช้าเกิน = ข้าม + คืน `partial: [ชื่อส่วน]`. ทดสอบ mock (ทุก call 0.2 วิ, tracking ช้า 3 วิ): จบ ~2 วิ · partial ถูก · fields_get ครั้งที่ 2 = 0 call.
- แท็บที่ 2 จะโผล่ในหน้าต่าง browser ของบอท (favicon Odoo) — ปิดได้ บอทเปิดใหม่ให้เองตอนค้นหาครั้งถัดไป.

## 18 ธ.ค. 2569 — จำกัดบริษัท: Aesthetic Answer (1) + Lumie House (9) + Lumie Lab (15) (รายละเอียดใน CLAUDE.md)
- เจ้าของสั่งให้ใช้เฉพาะ 2 บริษัทนี้ → `config.yaml`: `companies`, `so.companies`, `master_sync/asset_sync/vendor_sync/price_sync/image_sync.companies` = `[1, 9]` · `po_dates` / `expiry` ยัง `[1]` ตามเดิม
- **หัวข้อ "ครบ 6 บริษัท (20/10/2026)" ด้านบนเป็นประวัติ ไม่ใช่สถานะปัจจุบัน** · แก้บริษัทที่ config เท่านั้น ไม่ต้องแก้โค้ด · แก้แล้วต้องรัน RUN.bat ใหม่
- **อัปเดต 18/12/2569 (ต่อ)**: เพิ่ม **Lumie Lab (15)** → ใช้ 3 บริษัท `[1, 9, 15]` ใน `companies`, `so.companies` และ sync ทั้ง 5 ตัว · `po_dates`/`expiry` ยัง `[1]` · รัน RUN.bat ใหม่
- **18/12/2569 (บ่าย)**: ซ่อนป้าย Flag `state=Cancelled` ของ **PO** ในตารางรอ approve (`odoo/collector.py → collect_po`: ข้าม `d.reason` เมื่อ `state == "cancel"`) · PR/SO ยังมีป้ายเดิม · รัน RUN.bat ใหม่ (รายละเอียดใน CLAUDE.md)
- **18/12/2569 (บ่าย รอบ 2)**: ซ่อนป้ายสถานะ `Cancelled` ของ **PO** ในคอลัมน์สถานะด้วย (`ui/index.html` ~บรรทัด 403) · แก้ index.html = F5 พอ · PR/SO ยังโชว์ป้ายเดิม (รายละเอียดใน CLAUDE.md)
- **18/12/2569 (บ่าย รอบ 3)**: ซ่อนใบ **PO ที่ Cancelled ทั้งแถว** (`collector.collect_po` → `continue` เมื่อ `state == "cancel"`) · แทนที่การซ่อนป้ายของรอบก่อน (ย้อนแล้ว) · PR/SO ไม่เปลี่ยน · รัน RUN.bat ใหม่ (รายละเอียดใน CLAUDE.md)
