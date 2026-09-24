---
name: auto-approve-odoo
description: บอท semi-auto ช่วย approve PR/PO ใน Odoo 16 ของ SLC (Aesthetic Answer + Lumie House) ผ่าน Playwright + JSON-RPC ในเบราว์เซอร์ พร้อม Review UI, อีเมลสรุป, ปุ่มถามทีม Demand Planning, ประวัติ/export ใช้เมื่อผู้ใช้พูดถึง Auto Approve Odoo, approve PR, approve PO, Odoo approval bot, RUN.bat ของโปรเจกต์ Auto_Approve_Odoo, Review UI, ประวัติการ approve, export ประวัติ, PO ค้างรับ, วันหมดอายุของสต็อก (lot/EXP), Stock on hand หรือขอแก้/เพิ่ม feature ของบอทนี้
---

# Auto Approve Odoo

บอทรวบรวม PR/PO ที่รอ Veerachai approve ใน Odoo มาหน้าเดียว → ติ๊ก → Approve ครั้งเดียว → กดแทนผ่าน RPC ทีละใบ

โฟลเดอร์โปรเจกต์: `C:\Users\vee.vs\Desktop\Project\Auto_Approve_Odoo`
**อ่าน `CLAUDE.md` ในโฟลเดอร์ก่อนแก้ทุกครั้ง** — มีข้อเท็จจริงของ Odoo (model, method, flag), กับดัก 9 ข้อ, ตารางว่าแก้ไฟล์ไหน

---

## เริ่มจากตรงนี้

**ผู้ใช้ขอรัน** → ดับเบิลคลิก `RUN.bat` (ติดตั้ง/อัปเดต package ให้เอง → เปิด Edge → login ครั้งแรก → tab Review UI)

**ไอคอนบนหน้าจอ (19/09/2026)** → ชี้มาที่ **`OPEN.bat`** ไม่ใช่ `RUN.bat` · บอทเปิดอยู่แล้ว = เปิดแค่หน้าเว็บ (ไม่เปิดบอทซ้อน) · ยังไม่เปิด = start RUN.bat ให้ · ไอคอนพัง/หาย → สั่งผู้ใช้รัน **`MAKE_SHORTCUT.bat`** ครั้งเดียว (มันพิมพ์ปลายทางของไอคอนเก่าออกมาด้วย = รู้สาเหตุทันที) · Desktop ไม่ใช่โฟลเดอร์ที่ session เข้าถึงได้ จึงอ่าน .lnk เองไม่ได้ · ไฟล์ .bat ทุกตัว **ASCII ล้วน**

| ปุ่มในหน้า UI | ทำอะไร |
|---|---|
| Dry-run | จำลอง ไม่แตะ Odoo — ใช้ทุกครั้งที่แก้โค้ด executor/collector |
| ☑ เลือกทั้งหมดที่พร้อม → ✔ Approve Selected | กดจริง มี modal ยืนยันในหน้า (ห้ามใช้ `confirm()`) |
| 🛒 ใบขอซื้อที่รอเปิด (อยู่ในหน้า **รอ approve** แล้ว ไม่ใช่แท็บแยก — 19/09/2026) | กด **"เปิดใบ + ส่งขออนุมัติ"** = สร้าง PR แล้วกด `action_send_request` ต่อให้เลย ใบจะไม่ค้างเป็นร่างและมาโผล่ในตาราง Purchase Request ข้างล่างทันที · **ใบร่างไม่มีวันโผล่ในหน้า approve** เพราะหน้านั้นดูเฉพาะ state ที่รออนุมัติ · `action_send_request` ไม่ใช่การอนุมัติ จึงไม่อยู่ใน FORBIDDEN · คิวว่าง = ซ่อนกล่องเอง |
| ✖ ตีกลับ (ท้ายแถว) | (19/09/2026) ตีกลับใบนั้นพร้อมเหตุผล — **บังคับกรอกเหตุผล · ทีละใบ · ยืนยัน 2 จังหวะ · มี dry-run ให้ลองก่อน** · เบื้องหลังไม่ใช่กดปุ่มทีเดียวจบ: ปุ่ม reject ของ SLC **เปิด wizard ให้กรอกเหตุผล** → บอทกดปุ่มแล้ว `create()` wizard (`purchase.order.prepared.reject` / `purchase.request.reject.reason` / `head.manager.purchase.request.reject`) · ปุ่มที่ถูกคือ `reject_sign_prepare` **ไม่ใช่ `action_reject_rfq`** · state ปลายทางยังไม่เคยเห็นของจริง (ไม่มีใบไหนเคยถูก reject) → ตัดสินว่าสำเร็จเมื่อ state ขยับ **ห้าม hardcode cancel** · สำเร็จแล้วโพสต์เหตุผลลง chatter + นับใน "ตีกลับ" ของอีเมลสรุป/ประวัติ |
| ❓ ถาม | โพสต์คำถามลง chatter ของใบนั้น + tag ทีม → Odoo ส่งอีเมล · คำตอบโชว์ใต้เลขที่ |
| 📧 (เด้งหลัง approve) | พรีวิวอีเมลสรุปของรอบนั้น → "ส่งถึงตัวเองก่อน" / "ส่งอีเมล" — ไม่ส่งอัตโนมัติ |
| 📧 สรุปวันนี้ | สรุปทั้งวันจากประวัติ (PO กี่ใบ/รวมกี่บาท/PR กี่ใบ แยกบริษัท) เลือกวันได้ → ส่งอีเมลผู้รับชุดเดียวกัน |
| 📜 ประวัติ | กรอง + สรุปต่อบริษัท + Export Excel / CSV / พิมพ์-PDF → `exports\` |
| 📦 PO ค้างรับ | แท็บใหม่ (03/09/2026) — ตารางบรรทัด PO ที่ยังไม่รับของจริงจาก Odoo (read-only) พร้อมคอลัมน์ "เกินกำหนด (วัน)" ตัวหนา/แดงเมื่อเกิน 3 วัน · **ตัวกรอง "ปีของ PO" default = ปีปัจจุบัน** (เลือก "ทั้งหมด" ได้ถ้าอยากเห็น PO เก่าค้างจากปีก่อน) · **แสดงเฉพาะบริษัทใน `config.yaml → po_dates.companies` (ตอนนี้ Aesthetic Answer เท่านั้น)** สลับได้ที่ dropdown "บริษัท" · **ซ่อนรหัส EX (ค่าใช้จ่าย) อัตโนมัติ** มี checkbox "รวมรหัส EX" ถ้าอยากเห็น · มีปุ่ม **📤 Export ให้ dp** (เขียน `exports\po_dates_*.csv` ให้ลากเข้าเว็บ dp) และ **📧 ส่งอีเมลสรุป** (พรีวิว→ยืนยันก่อนส่งเหมือนอีเมลอื่นๆ ในระบบ ใช้ผู้รับชุดเดียวกับ `mail.summary`) — ทั้ง 2 ปุ่มใช้ปีเดียวกับที่เลือกไว้ |
| ⏳ วันหมดอายุ | แท็บใหม่ (10/09/2026) — สต็อกคงเหลือ**รายล็อต**พร้อมวันหมดอายุ สดจาก Odoo Inventory › Stock on hand (read-only) · แบ่งกลุ่ม 🔴 หมดอายุแล้ว (บนสุดเสมอ) / 🟠 ≤`expiry.warn_days` (90) / 🟡 ≤`expiry.watch_days` (180) / 🟢 ปกติ · ตัวกรอง บริษัท (`config.yaml → expiry.companies`, ตอนนี้ Aesthetic Answer ทุก location) · ช่วง (default ≤180 วัน) · Location · ค้นหา (รหัส/ชื่อ/lot) · ปุ่ม **📗 Export Excel** (3 ชีต), **📧 ส่งอีเมลสรุป** (พรีวิว→ยืนยัน ลงตารางเฉพาะหมดแล้ว+ใกล้หมด) และ **📤 Export ให้ dp** (ทุกล็อตของบริษัทที่เลือก → `exports\expiry_dp_*.csv` ลากเข้าช่อง ④ ของเว็บ dp — เพิ่ม 10 ก.ย. 2569) · โค้ด `odoo/expiry.py` — วันหมดอายุใช้ `stock.lot.expiration_date` แปลง UTC→ไทย (+7 ชม.) เท่านั้น |
| 📦 Master → dp | (17/09/2026) `odoo/master_sync.py` — `fetch_master()` ดึงต่อบริษัท: location → 4 ช่อง SOH (`bucket_of`) · `read_group` stock.quant ต่อช่อง · การใช้รายเดือน = `stock.move.line` `location_dest_id.usage='customer'` (นิยามที่พิสูจน์แล้ว **ห้ามเปลี่ยนเอง**) · PO ค้าง = `product_qty - qty_received` · `push_master()` ส่งเข้า `/api/import/odoo-master` chunk 120 ก้อนแรก replace · ตั้งค่าที่ `config.yaml → master_sync` · **ค่าที่ทีมตั้ง (Class/Type/LT/MOQ/Remark) ไม่ถูกส่งไปทับ** |
| 🤝 ประวัติ PR/PO → dp (แท็บ "ผู้ขาย") | (18/09/2026) `odoo/vendor_sync.py` — ใบ PO 24 เดือน + ใบ PR ส่งเข้า `/api/import/vendor-docs` ระดับ**หัวเอกสาร** (ไม่ส่งรายบรรทัด) · **on_time ตัดสินรายใบ**: รับครบทุกบรรทัด **และ** `max(date_done) <= max(date_planned)` · **ใบที่ยังรับไม่ครบ = `None` ห้ามนับเป็นไม่ตรงเวลา** · PR ไม่มีราคาในระบบจึงส่ง `amount=None` · `config.yaml → vendor_sync` · เป็นชุดที่ 4 ของ auto-push และ**ล้มแล้วไม่กระทบ 3 ชุดแรก** |
| 🔎 สำรวจ Odoo ก่อนทำ "dp ดึงตรงจาก Odoo" | (17/09/2026) `discover_master_from_odoo.py` — READ-ONLY ตอบ 4 เรื่อง: บริษัททั้งหมด, โครงสร้าง location (EKW/สาขา/TLH/PHM), field ที่อาจเก็บ Class/LT/MOQ/active (`fields_get` + คีย์เวิร์ด), และ**นิยาม "การใช้ต่อเดือน"** โดยลองคำนวณ 3 แบบจาก `stock.move.line` แล้วเทียบกับยอดจริง 13 เดือนของ 24 SKU ที่ฝังมาจากไฟล์ Master · รันแล้วได้ `logs/odoo_master_discovery.json` · **ต้องปิด RUN.bat ก่อนรัน** (ใช้ profile เบราว์เซอร์ร่วมกัน) · ผลลัพธ์คือ input ของการออกแบบฟีเจอร์จริง — อย่าเขียนฟีเจอร์ก่อนเห็นไฟล์นี้ |
| 🚀 ส่งขึ้น dp | (10/09/2026 รอบ 4) **ส่งอัตโนมัติตอนเปิด RUN.bat** — `@app.on_event("startup")` ใน `ui/server.py` → `_dp_auto_push()` ดึง lot (ทุกล็อต ตาม `expiry.companies`) + วันที่ PO (ตัวกรองเริ่มต้นของแท็บ) แล้ว POST เข้า dp · สถานะที่ `GET /api/dp/auto` โชว์เป็นป้ายข้างปุ่มทั้ง 2 แท็บ · ปุ่ม "🚀 ส่งขึ้น dp อีกครั้ง" ไว้ส่งซ้ำระหว่างวัน · **login ด้วย PIN ทีม planner (`config.yaml → dp.pin`, ค่าเริ่มต้น 111111) — ไม่ต้องตั้ง secret อะไรเลย** · ถ้ามี `.env → DP_IMPORT_KEY` จะใช้ key ก่อน และถอยมา PIN เองถ้า key ไม่ตรง (401) · ปิดได้ที่ `dp.auto_push: false` · ส่งไม่สำเร็จไม่กระทบงาน approve |
| 🌐 Publish Dashboard | สร้าง dashboard HTML (login = dropdown ผู้ใช้ + PIN จาก `config.yaml → dashboard.users`, ข้อมูลเข้ารหัส) → deploy Cloudflare Pages ด้วย wrangler (สำรอง: API ใน `.env`) · ใช้เป็น KPI ทีม Demand Planning |

---

## ข้อเท็จจริงสั้นๆ ที่ต้องจำ (รายละเอียดเต็มใน CLAUDE.md)

- **`ui/index.html` → `main` ต้องเป็น `max-width:none; width:100%` เสมอ — ห้ามใส่ `max-width` กลับ** (โดนย้อนมาแล้ว 2 ครั้ง เจ้าของสั่งเต็มจอทั้ง 17/09 และ 19/09) · แก้ไฟล์นี้ไฟล์เดียว = F5 พอ ไม่ต้องรีสตาร์ต RUN.bat

- **กด "เปิดใบ + ส่งขออนุมัติ" แล้วขึ้น "ต่อเว็บ dp ไม่ได้..." (19/09 บ่าย)**: ปลอดภัย — ข้อความนี้มาจาก `fetch_queue()`
  ซึ่งเป็นขั้น**แรกสุด**ของ `run_queue()` (ดึงคิวจาก dp เท่านั้น ยังไม่แตะ Odoo) ถ้าล้มตรงนี้ = **ยังไม่มี PR ถูกสร้างเลย**
  กดซ้ำได้เลย ไม่ต้องเข้าไปเช็ค Odoo ก่อน (แยกจากเคส "เปิด PR แล้วแต่รายงานกลับ dp ไม่สำเร็จ" ซึ่งข้อความจะมี
  "เปิด PR แล้วแต่..." นำหน้าเสมอ) เช็คสุขภาพ dp ได้ที่ `curl https://demand-planning.vee-vs.workers.dev/api/health?db=1`

- XML-RPC ปิด แต่ `/web/dataset/call_kw` ผ่าน session ใน browser ใช้ได้ → **ไม่ scrape HTML**
- PO "Confirm" = `purchase.order.action_sign_prepare` → state `to verify`
- PR "Approved" ×2 = `action_approve_dept_manager` → `action_approve_head_manager` → state `approved` (บอททำต่อกันในคลิกเดียว)
- ตัดสินผลจาก **state หลังกด** เท่านั้น — ค่าที่ method คืน (`ir.actions.client reload`) เชื่อไม่ได้
- 2 บริษัท: Aesthetic Answer id 1, Lumie House id 9 → `context.allowed_company_ids`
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

- `check_po_dates.py` — สคริปต์ตรวจสอบ **read-only ล้วน** ที่เจ้าของรันไปแล้ว ยืนยัน field จริง: `purchase.order.line.date_planned` (Expected Arrival), `date_done` (Effective Date — ว่าง=ยังไม่รับของ), `product.product.ref_old_id` (ตรงกับ SKU code ของ dp เป๊ะ) — เก็บไว้เป็นหลักฐานอ้างอิง ไม่ต้องรันซ้ำอีกเว้นแต่สงสัยว่า field เปลี่ยน
- **`odoo/po_dates.py`** (`build_po_dates_export()`) — ตรรกะ export จริงตัวเดียว (read-only, ไม่กดปุ่ม/ไม่เปลี่ยน state ใน Odoo เลย) ดึงบรรทัด PO ที่ `order_id.state=purchase` และ `date_done` ว่าง (ยังไม่รับของ) รวมต่อรหัสสินค้าโดยเลือกวันที่คาดว่าของเข้าเร็วที่สุด เขียนไฟล์ `exports\po_dates_YYYYMMDD_HHMMSS.csv` (คอลัมน์ `code,po,qty,order_date,eta`)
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

**เทสต์**: `python -m tests.test_pr_create` (27) · `python tests\ui_smoke_prq.py` (12)
