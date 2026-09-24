# CLAUDE.md — Auto Approve Odoo

บริบทโปรเจกต์สำหรับ Claude (อ่านก่อนแก้อะไรทุกครั้ง) · คู่มือผู้ใช้อยู่ใน `README.md` · แบบระบบอยู่ใน `DESIGN.md`

โฟลเดอร์: `C:\Users\vee.vs\Desktop\Project\Auto_Approve_Odoo` · เจ้าของ: Veerachai (Head of Corporate Finance, SLC)

---

## โปรเจกต์นี้คืออะไร

บอท semi-auto ช่วย approve **PR / PO ใน Odoo 16** (`odoo.slc-group.com`) ของ 2 บริษัท (Aesthetic Answer id 1, Lumie House id 9)
รวบรวมใบที่รอคุณมาหน้าเดียว → ติ๊ก → Approve ครั้งเดียว → บอทกดแทนทีละใบผ่าน RPC + ตรวจ state + log
**คนยังเป็นผู้ approve** บอทไม่กดเองโดยไม่มีคนยืนยัน (หลักการข้อ 1 ห้ามละเมิด)

รัน: `RUN.bat` → เปิด Edge (profile ของบอท) → login ครั้งแรก → tab Review UI ที่ `http://127.0.0.1:8765/`

---

## ข้อเท็จจริงของระบบต้นทาง — ห้ามเดาใหม่ (ตรวจจากระบบจริง 26/08/2026)

| รายการ | ค่า |
|---|---|
| Odoo | 16.0 on-premise · XML-RPC ปิด · แต่ **JSON-RPC `/web/dataset/call_kw` ผ่าน session ใน browser ใช้ได้เต็มรูปแบบ** |
| user | uid 2768 · login `vee.vs@slc-group.com` · partner 608106 |
| PO model | `purchase.order` (custom approval flow) · line `purchase.order.line` |
| PO ปุ่ม "Confirm" ของคุณ | method `action_sign_prepare` · visible เมื่อ state ∈ {draft, sent} และ `is_manager_approval` และ `is_click_head_approval` · หลังกด state = `to verify`, stamp `x_prepared_by` · **ไม่มี wizard** (ทดสอบจริง PO2608-0605) |
| PR model | `purchase.request` (custom ไม่ใช่ OCA) · line `product.request.line` ลิงก์ผ่าน `product_request_id` · **ไม่มีราคาในระบบ → ไม่แสดงยอดเงิน PR ทุกที่ (ตัดสินใจ 27/08/2026 ห้ามเพิ่มกลับ)** |
| PR flow | `draft → department_approve → head_of_approve → approved → rfq → done` |
| PR ปุ่ม Approved ×2 | ขั้น 1 `action_approve_dept_manager` (flag `is_dept_manager`) → ขั้น 2 `action_approve_head_manager` (flag `is_head_dept_manager`) · คุณเป็นทั้ง 2 ขั้น → บอททำต่อกันในคลิกเดียว |
| ค่าที่ปุ่ม PR ตอบกลับ | `{"type":"ir.actions.client","tag":"reload"}` = แค่สั่งรีเฟรช **ไม่ใช่ wizard** — ตัดสินผลจาก state ที่เปลี่ยนจริงเท่านั้น |
| ใบที่ "รอคุณ" | 2 ชั้น: `mail.activity` ที่ `user_id = 2768` (= filter "Today Activities") **และ** state + flag ของ record |
| multi-company | ส่ง `context.allowed_company_ids=[1,9]` ทุก call · ตอนกดปุ่มเอาบริษัทของใบนั้นขึ้นตัวแรก · ไม่ต้องสลับบริษัทบนหน้าจอ |
| อีเมล | ส่งผ่าน mail server ของ Odoo (`OdooNoreply`) ด้วย `mail.mail` create+send · reply-to = อีเมลคุณ · **ไม่ใช้ SMTP/Outlook** |
| ถามทีม | `message_post` ลง chatter ของใบนั้น + `partner_ids` → Odoo ส่งอีเมลแจ้ง · marker `[Auto Approve ❓]` ใช้แยกคำถามจาก comment อื่น |
| ทีม Demand Planning | Nasreen `reen.ns` (partner 133) · Jaruwat `hongte.jb` (140667) · Patcharee `jum.ps` (174) · Nattawat `louis.ns` (139646, head approver อีกคน) |
| อีเมลสรุป | TO: reen.ns, hongte.jb, jum.ps · CC: louis.ns, katai.su, king.ap, vee.vs (ตัวเอง) — แก้ที่ `config.yaml → mail.summary` |
| บริษัทอื่นในระบบ | Claire Aesthetic 2 · Aesthetic Solution 3 · SLC Inter Lab 4 (ยังไม่ต้อง approve) |
| ยังอยู่นอก scope | `sale.order` มี activity ถึงคุณด้วย — โครงเดียวกันเพิ่มได้ |

### กับดักที่เจอมาแล้ว

1. **เครื่องบริษัทบล็อก exe ใน AppData (AppLocker 0x11C7)** → Chromium ของ Playwright รันไม่ได้ ต้องใช้ Edge ที่ติดตั้งใน Program Files (`browser: auto` ลอง msedge → chrome → chromium)
2. **`confirm()`/`alert()` ใน browser ที่ Playwright ควบคุมถูกปิดทิ้งอัตโนมัติ** → UI ต้องใช้ modal ในหน้า (`ask()` / `notify()`) เท่านั้น
3. **ค่าที่ method ตอบกลับเชื่อไม่ได้** (ข้อ reload ข้างบน) เคยทำให้ PR หยุดที่ขั้น 1 → executor ตัดสินจาก state หลังกด; `wizard_required` เฉพาะเมื่อ state ไม่เปลี่ยน **และ** ได้ `ir.actions.act_window`
4. **เพิ่มคอลัมน์ใน audit CSV กลางวัน** ทำให้คอลัมน์เพี้ยน → `Executor._log` เช็ค header ถ้าไม่ตรงจะ rename ไฟล์เดิมเป็น `_old.csv`; `History.backfill_from_csv` อ่านได้ทั้ง 2 schema
5. **ไฟล์ .bat ต้อง ASCII ล้วน** (ตรวจ: ไม่มี byte > 127)
6. Python บนเครื่อง = **3.14** → ห้ามใช้ f-string ซ้อน quote เดียวกันแบบที่ 3.11 ไม่รับ (เทสต์ในแซนด์บ็อกซ์เป็น 3.11) และห้าม `set_event_loop_policy` (deprecated)
7. Playwright persistent context: download ไม่ลงโฟลเดอร์ Downloads ของ user → export ให้เขียนไฟล์ลง `exports\` แล้ว `os.startfile` เปิดโฟลเดอร์แทน
8. **AppLocker บล็อก Rust `.pyd` ด้วย** (`cryptography` → `_rust.pyd`, `blake3`) — `ImportError: DLL load failed ... Application Control policy` → ห้ามให้ package ที่มี native DLL เป็น hard dependency; เข้ารหัส dashboard ใช้ `dashboard/aesgcm_pure.py` (AES-256-GCM Python ล้วน, เทียบ NIST + cryptography แล้วตรงทุกไบต์, 200 KB < 0.5 s) — `build.py` ลอง cryptography ก่อน ถ้าโหลดไม่ได้ค่อย fallback · ก่อนใช้ lib ใหม่ให้เช็คว่าเป็น pure Python (ดู `*.pyd` ใน site-packages)
9. **Python บน Windows ไม่มีฐานข้อมูล time zone** (`ZoneInfo("Asia/Bangkok")` → `ZoneInfoNotFoundError: No module named 'tzdata'`) → ใช้ `timezone(timedelta(hours=7))` คงที่ (ไทยไม่มี DST) ห้ามใช้ ZoneInfo ในโปรเจกต์นี้
10. **Smart App Control (Windows 11) บล็อก `RUN.bat`** (31/08/2026) — ไฟล์ที่ commit ผ่าน device bridge ติด Mark-of-the-Web (Zone.Identifier = internet) และ SAC บล็อกนามสกุลอันตราย (.bat/.cmd/.ps1) ที่มาจากอินเทอร์เน็ต
    - แก้: PowerShell ในโฟลเดอร์ → `Get-ChildItem -Recurse -File | Unblock-File` (ลบ MOTW เฉยๆ ไม่ได้ปิดระบบความปลอดภัย)
    - **ห้ามแนะนำให้ปิด Smart App Control** — ปิดแล้วเปิดกลับไม่ได้ ต้องลง Windows ใหม่ · ถ้า IT ตั้งใจเปิด ให้ผู้ใช้คุยกับ IT ก่อน
    - ทางเลี่ยงที่ไม่ต้องแตะไฟล์ .bat เลย: `.\.venv\Scripts\python.exe app.py` และ `.\.venv\Scripts\python.exe -m dashboard.build` + `... -m dashboard.deploy_cf`
    - **อย่า commit `RUN.bat` ทับถ้าไม่ได้แก้จริง** — ทุกครั้งที่เขียนทับ ไฟล์จะติด MOTW ใหม่และถูกบล็อกอีก
11. **เทสต์ที่ hardcode วันที่จะพังเองเมื่อวันเปลี่ยน** (10/09/2026: `test_po_dates` พังเพราะ ETA 2026-09-05 กลายเป็นอดีต) → ข้อมูลจำลองที่มี "เกินกำหนด/ยังไม่ถึง" ต้องคำนวณจากวันนี้ (`D(n)` ใน test_po_dates, `utc_of(n)` ใน test_expiry)
12. **datetime จาก Odoo เป็น UTC** — วันหมดอายุ/วันรับเข้า ต้อง +7 ชม. ก่อนตัดเป็นวันที่ ไม่งั้นเพี้ยน 1 วันจากที่ทีมเห็นบนหน้าจอ Odoo (`odoo/expiry.py::utc_to_th_date`) · ส่วน `date_order`/`date_planned` ใน po_dates ยังตัด 10 ตัวอักษรตรงๆ อยู่ (คลาดได้ 1 วันช่วง 00:00–07:00 ไทย — ยังไม่มีใครบ่น ถ้าจะแก้ให้แก้พร้อมเทสต์)

---

## สถาปัตยกรรม — เลือกไฟล์ให้ถูกก่อนแก้

| จะทำอะไร | แก้ไฟล์ไหน |
|---|---|
| เปิด browser / login / profile | `odoo/session.py` |
| ยิง RPC, context หลายบริษัท | `odoo/rpc.py` (`OdooRPC.call/button/_ctx`) |
| หาใบที่รอ, รายการสินค้า, flag เตือน | `odoo/collector.py` |
| กด approve, precondition, ตรวจ state, audit CSV | `odoo/executor.py` (`EXPECTED_AFTER`, `PRECOND`) |
| อีเมลสรุปหลัง approve (`build_summary`), สรุปรายวัน (`build_daily`), ปุ่มถาม, อ่านคำตอบจาก chatter | `odoo/mailer.py` |
| ประวัติต่อใบ, สรุปต่อบริษัท, export xlsx/csv, backfill | `odoo/history.py` |
| API ของหน้า UI | `ui/server.py` |
| Dashboard สาธารณะ (KPI ทีม) — สร้าง HTML + เข้ารหัส | `dashboard/build.py` + `dashboard/template.html` (JS คำนวณ KPI เองใน browser) |
| Deploy dashboard ขึ้น Cloudflare Pages — ทางหลัก **wrangler** (ผู้ใช้มี + login แล้ว), สำรอง Direct Upload API | `dashboard/deploy_cf.py` (.env: CF_PAGES_PROJECT, CF_DEPLOY=auto/wrangler/api, API ใช้ CF_API_TOKEN/CF_ACCOUNT_ID) |
| หน้า Review + ประวัติ (HTML/CSS/JS ไฟล์เดียว) | `ui/index.html` (server อ่านสดทุก request → แก้แล้ว F5 ได้เลย ไม่ต้องรันใหม่) |
| ค่าตั้ง (บริษัท, threshold, ผู้รับอีเมล, คำถามสำเร็จรูป) | `config.yaml` |
| เทสต์ไม่แตะ Odoo | `tests/test_mock.py` (`FakeRPC`) → `python -m tests.test_mock` |
| วันหมดอายุของสต็อกรายล็อต (แท็บ "⏳ วันหมดอายุ") | `odoo/expiry.py` — `fetch_expiry_rows()` (stock.quant qty>0 + lot → stock.lot.expiration_date แปลงเวลาไทย), `classify()`, `filter_rows()` (ช่วง/location/คำค้น), `summarize()`, `build_expiry_export()` (xlsx 3 ชีต, fallback csv) · `odoo/mailer.py → Mailer.build_expiry_summary()` · endpoints ใน `ui/server.py`: `GET /api/expiry`, `POST /api/export_expiry`, `GET /api/expiry_summary`, `POST /api/mail/expiry` (helper `_expiry_cfg/_expiry_filters/_expiry_fetch/_expiry_scope`) · UI: `#view-expiry` + ฟังก์ชัน `loadExpiry/renderExpiry/expiryMailDialog` (prefix `xp-`) ใน `ui/index.html` · ค่าตั้ง `config.yaml → expiry` — read-only ล้วน |
| ส่งประวัติ PR/PO รายใบขึ้น dp (แท็บ "🤝 ผู้ขาย") | `odoo/vendor_sync.py` — `fetch_po_docs()` (สรุปการรับของรายใบ + ตัดสิน on_time), `fetch_pr_docs()`, `fetch_vendor_docs()` (map company → ชื่อ dp), `push_vendor_docs()` (replace ทั้งชุดต่อบริษัท) · `config.yaml → vendor_sync` · รวมอยู่ใน `_dp_run_all` เป็นชุดที่ 4 **ครอบ try/except แยก** ล้มแล้วไม่ทำให้ 3 ชุดแรกเสีย · READ-ONLY ล้วน |
| เปิดใบขอซื้อ (PR) ร่างใน Odoo จากคิวของเว็บ dp (แท็บ "🛒 PR รอเปิด") | `odoo/pr_create.py` — `fetch_queue()`/`report_results()` (คุยกับ dp ผ่าน `DpClient`), `describe()` (อ่าน `fields_get` จริง — **ห้าม hardcode ชื่อฟิลด์**), `resolve_products()` (ref_old_id → default_code), `build_vals()` (ต่อยอดจาก `default_get`), `create_pr()` (มี `dry_run`), `run_queue()` (แยกตามบริษัท ใบละบริษัท) · endpoints `GET /api/pr_queue`, `POST /api/pr_create`, `GET /api/pr_fields` ใน `ui/server.py` · UI `#view-prq` + `loadPrQueue/prqRun/prqFields` ใน `ui/index.html` · เทสต์ `tests/test_pr_create.py` (27 ข้อ) + `tests/ui_smoke_prq.py` (12 ข้อ) · **สร้างได้อย่างเดียว ไม่ approve** |
| ส่ง lot / วันที่ PO ขึ้นเว็บ dp โดยตรง (ปุ่ม 🚀) | `odoo/dp_sync.py` — `dp_settings()` (url จาก config `dp.url`, key จาก env `DP_IMPORT_KEY` — **ห้ามอ่าน/ห้าม log ค่า key**), `push_lots()` (POST `/api/import/lots` ทีละบริษัท ก้อนละ 300 replace ก้อนแรก), `aggregate_po_dates()` + `push_po_dates()` (POST `/api/import/po-dates` ก้อนละ 150) · endpoints `GET /api/dp/status`, `POST /api/dp/push_lots`, `POST /api/dp/push_po_dates` ใน `ui/server.py` (เรียก requests ใน `asyncio.to_thread`) · ปุ่ม `#xp-push` / `#pd-push` ใน `ui/index.html` · dp ตรวจ key ที่ middleware `/api/import*` (session = "Sync Bot", role planner) |
| ดึงวันที่ PO ให้ dp / ดูสถานะ PO ค้างรับ | `odoo/po_dates.py` — `fetch_outstanding_po_lines()` (รายบรรทัดสด ใช้โดยแท็บ "📦 PO ค้างรับ") และ `build_po_dates_export()` (รวมต่อรหัส ใช้โดยปุ่ม Export/CLI, เรียก `fetch_outstanding_po_lines()` ข้างในอีกที) · `odoo/mailer.py → Mailer.build_po_dates_summary()` (อีเมลสรุป, คอลัมน์เกินกำหนดตัวหนา/แดง >3 วัน) · endpoints ใน `ui/server.py`: `GET /api/po_dates`, `POST /api/export_po_dates`, `GET /api/po_dates_summary`, `POST /api/mail/po_dates` · UI: แท็บ "📦 PO ค้างรับ" ใน `ui/index.html` (ตาราง + ปุ่ม Export + ปุ่มส่งอีเมล) · `export_po_dates.py` (CLI แยก ที่ root, สำรอง) · `check_po_dates.py` = สคริปต์ตรวจสอบ field ที่ใช้ไปครั้งเดียวตอนเริ่มงาน (ยังเก็บไว้อ้างอิง) — ทั้งหมด read-only ล้วน ไม่แตะ Odoo state |

ข้อมูล runtime (ไม่ commit): `profile\` (session Edge) · `logs\approve_YYYYMMDD.csv` (audit รายขั้น) · `logs\history.jsonl` (ประวัติต่อใบ) · `exports\`

### กฎที่ต้องรักษา

- ทุก step ของ approve: **อ่าน state ใหม่ก่อนกด** → เช็ค `PRECOND` → กด → **อ่าน state หลังกด** เทียบ `EXPECTED_AFTER` → log
- ทำ**ทีละใบ** ไม่ batch id — ใบหนึ่ง error ต้องไม่ล้มใบอื่น
- อะไรที่ทำหลัง approve แล้ว (อีเมล, ประวัติ, chatter) ต้องครอบ try/except ห้ามทำให้การ approve ล้ม
- อีเมลทุกแบบ (สรุปหลัง approve, สรุปวันนี้) **ไม่ส่งอัตโนมัติ** — มีหน้าต่างพรีวิวให้คนกดส่งทุกครั้ง มี "ส่งถึงตัวเองก่อน" ให้ทดสอบ
- ห้ามอ่าน/stage `.env` · ห้าม hardcode รหัสผ่าน · ห้ามเสนอวิธีที่ต้องเก็บรหัสผ่านเป็นค่าเริ่มต้น
- ทดสอบ UI ด้วย Playwright เสมอ: เช็ค `pageerror` ให้สะอาด + screenshot ดูด้วยตา (ดู `/tmp/ui_smoke*.py` ในแชต / หรือเขียนใหม่จาก `tests/test_mock.py`)
- ส่งไฟล์กลับเครื่องผู้ใช้ด้วย `device_commit_files` ทุกครั้งที่แก้ (ผู้ใช้เรียกว่า "deploy") แล้วบอกว่าต้องรัน RUN.bat ใหม่ไหม (แก้ Python = ต้องรันใหม่ · แก้ index.html = F5 พอ)

---

## Dashboard (เพิ่ม 27/08/2026)

- **ใครเข้าดูได้กำหนดใน `config.yaml` → `dashboard.users`** (ชื่อ + PIN) · หน้า login เป็น **dropdown** ที่ชื่อมาจาก `BLOB.users[].user` (ชื่ออยู่นอกส่วนเข้ารหัส, PIN ไม่เคยอยู่ในหน้า) · จำผู้ใช้ล่าสุดไว้ใน localStorage · ปัจจุบันเหลือคนเดียว: "Demand Planning Management" (PIN 123456) — ผู้ใช้สั่งลบ "Demand Planning" ออกเพราะชื่อซ้ำซ้อนกัน 27/08/2026 · เพิ่ม/แก้ user ต้อง **Publish ใหม่** ถึงจะมีผล
- **ธีม (27/08/2026)**: โทนโลโก้ SLC `#2eaeca` · พาสเทลไล่เฉด (ฟ้า/ชมพู/มิ้นต์) · การ์ดกระจกมีเงาวาว · ผีเสื้อ SVG (`<symbol id="bfly">`) ลอยพื้นหลัง + ใต้ปุ่ม login · โลโก้ฝังเป็น data-URI ใน `template.html` (ไม่มีไฟล์แนบ — static site ต้องพึ่งตัวเอง) · ผู้บริหารเป็นผู้หญิง ผู้ใช้ขอ "หรู น่ารัก"
- **สีกราฟห้ามเปลี่ยนมั่ว** — ผ่าน validator ของ skill `dataviz` ครบ 6 ข้อแล้ว: light `--s1:#0d92b4` (PO) / `--s2:#e56a42` (PR) บนพื้น #fbfeff · dark `#1fa0c0` / `#dd6a45` บนพื้น #16242a · ถ้าจะแก้สี ต้องรัน `node scripts/validate_palette.js` ใหม่ (teal คู่กับชมพูสอบตก protan — เลยใช้คู่ teal/ส้มอมชมพู)
- static HTML ไฟล์เดียว · ข้อมูล = `slim_records(history)` เข้ารหัส AES-256-GCM · data key ห่อด้วย PBKDF2-SHA256(`user.lower():pin`, 300k iters) ต่อ user
  → โฮสต์สาธารณะได้ แต่ **PIN 6 หลักคือจุดอ่อน** (brute-force offline ได้ในหลักชั่วโมง) ถ้าข้อมูลอ่อนไหวขึ้นให้แนะนำ PIN ยาวขึ้น หรือครอบด้วย Cloudflare Access
- lead time ใช้ `requested_at` (เวลา `mail.activity` ถูกสร้างถึงผู้ approve) → `ts`; ถ้าไม่มีใช้ `created_at` (create_date ของเอกสาร) · "เตรียม→ส่ง" = created → requested (KPI ฝั่งทีม)
- record เก่าก่อน 27/08 ไม่มี requested_at (activity ถูกลบเมื่อ done) → `History.enrich_created` เติมได้แค่ created_at
- เครื่องผู้ใช้ไม่มี Node/wrangler มาก่อน → `RUN.bat cf-setup` ติดตั้ง wrangler ลง `node_modules` ในโปรเจกต์ + `npx wrangler login`; รองรับ Node portable ที่ `Desktop\tools\node` (AppLocker อนุญาต Desktop — venv python รันได้อยู่แล้ว)
- Publish = build + deploy · deploy ลอง wrangler ก่อน (`wrangler pages deploy dashboard/dist --project-name <proj>`) ถ้าไม่มี wrangler ใช้ API (.env) ถ้าไม่มีทั้งคู่ build อย่างเดียวแล้วบอกให้ลากไฟล์ไปวางเอง · ผู้ใช้มี Cloudflare + wrangler อยู่แล้ว (จากโปรเจกต์ Daily_sale) · project ชื่อ `slc-approve-dashboard` (ผู้ใช้สร้างเองด้วย `wrangler pages project create`)
- ผู้ใช้ตั้งใจใช้เป็น **KPI วัดทีม Demand Planning** — ตัวเลขต้องบอกนิยามชัดทุกที่ (median, ช่วงเวลา, ที่มา)
- `slim_records` ทำ 2 อย่างที่ห้ามถอด: (1) **ตัด amount ของ PR ทิ้งเสมอ** (log เก่ามี "ยอดประมาณ" ค้างอยู่จริง เช่น PR2608-0315 = 140,187) (2) **นับใบละครั้ง** — dedupe ตาม (บริษัท, ชนิด, เลขที่) เก็บผลที่ดีกว่า/เวลาเร็วกว่า เพราะเอกสารเดิมถูกกด approve ซ้ำได้ในหลายรอบของวัน (history.jsonl เก็บทุกครั้งไว้เพื่อ audit — ห้าม dedupe ที่ตัว log)
- `RUN.bat dashboard` = build → deploy · ถ้าไม่พบ Pages project ตัว deploy จะ `wrangler pages project create` ให้อัตโนมัติแล้วลองใหม่ 1 ครั้ง · ถ้า deploy ล้ม จะเปิดโฟลเดอร์ `dashboard\dist` ให้ลากไฟล์ไปวางใน Cloudflare เอง
- **522 บน `*.pages.dev` = project มีอยู่แต่ยังไม่เคย deploy สำเร็จสักครั้ง** — ไม่ใช่ปัญหาเครือข่าย/DNS ให้ไปดูว่า `dashboard/dist/index.html` ถูกสร้างและอัปโหลดจริงหรือยัง

## ยอดเงิน — PO เท่านั้น

- PO ใช้ `amount_total` (รวม VAT) จาก Odoo ตรงๆ — โชว์ในตาราง, อีเมลสรุป, ประวัติ/Excel, และเป็นฐานของ flag `amount_threshold`
- **PR ไม่มียอดเงิน** (ระบบไม่เก็บราคาใน `product.request.line`) — เคยทำ "ยอดประมาณ" จากราคาซื้อล่าสุดแล้วผู้ใช้สั่งเอาออก (27/08/2026) ให้ PR แสดงแค่ผู้ขอ/แผนก/รายการ/จำนวน
  ถ้าจะทำเรื่องยอด PR อีกต้องถามผู้ใช้ก่อน ห้ามเพิ่มกลับเอง

---

## ประวัติการตัดสินใจ

| วันที่ | เรื่อง |
|---|---|
| 26/08/2026 | เลือก Playwright + RPC-in-browser แทน Selenium/scraping · ทดสอบ Confirm PO จริง 1 ใบเพื่อยืนยัน method |
| 26/08/2026 | MVP ใช้งานจริง: PO 11 ใบ + PR ผ่าน · เปลี่ยน Chromium → Edge (AppLocker) · modal แทน confirm() |
| 26/08/2026 | เพิ่ม multi-company, อีเมลสรุป (ผ่าน Odoo), ปุ่ม ❓ ถาม (chatter), ประวัติ + export |
| 27/08/2026 | สร้าง CLAUDE.md / SKILL.md · เพิ่ม CC อีเมลสรุป (katai.su, king.ap, vee.vs) |
| 27/08/2026 | ทำ "ยอดประมาณ PR" (จากราคาซื้อล่าสุด/vendor/ต้นทุน) แล้ว**ถอดออก**ตามคำสั่งผู้ใช้ — PR ไม่แสดงยอดเงิน เหลือแค่ PO |
| 27/08/2026 | เพิ่มปุ่ม 📧 สรุปวันนี้ — รวมทุกรอบของวันจาก `history.jsonl` (API `/api/daily`, `/api/mail/daily`) ผู้รับชุดเดียวกับ `mail.summary` |
| 27/08/2026 | เพิ่ม 🌐 Dashboard (Cloudflare Pages, login user+PIN เข้ารหัสฝั่ง client) · เก็บ `created_at`/`requested_at` ในประวัติเพื่อ lead time · user แรก "Demand Planning" / PIN 123456 |
| 31/08/2026 | Smart App Control บนเครื่องเริ่มบล็อก RUN.bat (MOTW) — แก้ด้วย Unblock-File, ไม่ปิด SAC |
| 27/08/2026 | ใส่โลโก้ SLC + ธีมพาสเทล/ผีเสื้อ/เงาวาว ตามคำขอผู้ใช้ (ผู้บริหารเป็นผู้หญิง) · สีกราฟใหม่ผ่าน dataviz validator |
| 27/08/2026 | login dashboard เปลี่ยนเป็น dropdown ผู้ใช้ · เพิ่ม user "Demand Planning Management" (PIN 123456) ตามที่ผู้ใช้ขอ |
| 27/08/2026 | AppLocker บล็อก `cryptography` → เขียน `dashboard/aesgcm_pure.py` แทน, ถอด cryptography/blake3 ออกจาก requirements · ZoneInfo พังบน Windows → ใช้ UTC+7 คงที่ |
| 03/09/2026 (ดึก) | เจ้าของขอเพิ่ม: (1) แท็บ **"📦 PO ค้างรับ"** ในหน้า Review UI แสดงรายบรรทัด PO ที่ยังไม่รับของ (ดึงสดจาก Odoo ทุกครั้งที่เปิดแท็บ) แทนที่ปุ่ม export เดี่ยวๆ เดิม (2) คอลัมน์ "เกินกำหนด (วัน)" นับจากวันนี้ ตัวหนา+สีแดงเมื่อเกิน 3 วัน — ทั้งในตารางของแท็บและในอีเมลสรุป (3) ปุ่ม **"📧 ส่งอีเมลสรุป"** ในแท็บเดียวกัน ใช้ mail loop เดียวกับ PR/PO approve (`Mailer.send_mail` + พรีวิว/ยืนยัน/ส่งถึงตัวเองก่อน แบบเดียวกับ `dailyDialog()`) ผู้รับชุดเดียวกับ `mail.summary` → refactor `odoo/po_dates.py` เพิ่ม `fetch_outstanding_po_lines()` (รายบรรทัด ให้ทั้งแท็บและอีเมลใช้) โดย `build_po_dates_export()` เดิมเรียกมันแทนที่จะดึงเอง (ตรรกะรวมต่อรหัสเหมือนเดิมทุกอย่าง ไม่กระทบไฟล์ CSV ที่ dp อ่าน) เพิ่ม `Mailer.build_po_dates_summary()`, endpoint `GET /api/po_dates` (แท็บ), `GET /api/po_dates_summary` + `POST /api/mail/po_dates` (พรีวิว/ส่งอีเมล) ลบปุ่ม `#export-po` เดี่ยวๆ เดิมออกจาก header (ย้ายเข้าไปในแท็บใหม่เป็น `#pd-export`) — ทดสอบผ่านหมด: unit test เพิ่มใน `tests/test_mock.py::test_po_dates` (รวม `build_po_dates_summary`, boundary case เกินกำหนดแต่ไม่ถึง 3 วัน), integration test ผ่าน FastAPI TestClient (endpoint ใหม่ทั้ง 2), Playwright smoke (คลิกแท็บ, เช็ค `pageerror` สะอาด, screenshot ตัวเลข "33" ขึ้นตัวหนา/แดงจริง, เปิด-ปิด modal ส่งอีเมล) — **ยังไม่เคยรันกับ Odoo สดจริงเลยสักทาง** (เหมือนฟีเจอร์ po_dates เดิมทั้งหมด) |
| 03/09/2026 | เริ่มงานใหม่: "ดึงวันที่ส่งของ PO จาก Odoo" ให้โปรเจกต์ Demand Planning Dashboard (dp) — เจ้าของอยากให้ dp แจ้งเตือนอัตโนมัติเมื่อ PO ใกล้/เกินกำหนดส่ง (นับจาก "วันที่สั่ง + Lead time" เทียบ today) เลือกให้โค้ดที่คุยกับ Odoo อยู่ในโปรเจกต์นี้ (ไม่ใช่ dp) เพราะมี session/RPC เข้า Odoo แก้ AppLocker/Edge ไว้แล้ว ข้อมูลจะส่งเข้า dp แบบ export ไฟล์แล้วลากเข้าหน้า "อัปเดตข้อมูล" (ไม่ใช่ยิง API ตรงระหว่าง 2 โปรแกรม) — เพิ่ม `check_po_dates.py` (read-only, ไม่กดปุ่ม/ไม่เปลี่ยน state อะไรเลย) เพื่อตรวจก่อนว่า Odoo เก็บ field วันที่ scheduled ของ PO line ชื่ออะไรจริง (คาดว่า `date_planned` แต่ไม่เคยยืนยัน) และรหัสสินค้า Odoo (`default_code`?) ตรงกับ SKU code/New Inventory ID ที่ dp ใช้ไหม |
| 03/09/2026 (เย็น) | เจ้าของรัน `check_po_dates.py` สำเร็จ — ยืนยัน `purchase.order.line.date_planned` = Expected Arrival, `date_done` = Effective Date (ว่าง=ยังไม่รับ), `product.product.ref_old_id` = ตรงกับ SLC-MASTER-INV ของ dp เป๊ะ 5/5 → เขียนตรรกะ export จริงเป็นโมดูลกลาง `odoo/po_dates.py` (`build_po_dates_export()`): ดึง `purchase.order.line` ที่ `order_id.state=purchase` และ `date_done` ว่าง, map รหัสผ่าน `ref_old_id`, รวมต่อรหัสโดยเลือก ETA เร็วที่สุด, เขียน CSV คอลัมน์ `code,po,qty,order_date,eta` ลง `exports\` — ฝั่ง dp เพิ่มคอลัมน์ `pr_eta` ใหม่ (แยกจาก `pr_date` เดิม) + endpoint partial-update เฉพาะจุด + ช่องลากไฟล์แยกต่างหากในหน้า "อัปเดตข้อมูล" (ดูรายละเอียดที่ CLAUDE.md ของ dp) |
| 03/09/2026 (ค่ำ) | เจ้าของขอ "ทำ UI ให้ใช้ง่ายขึ้น ไม่ต้องพิมพ์คำสั่งเอง" → เพิ่มปุ่ม **"📤 Export วันที่ PO"** ในหน้า Review UI (`ui/index.html`/`ui/server.py` endpoint ใหม่ `POST /api/export_po_dates`) เรียก `build_po_dates_export()` ตัวเดียวกันโดยใช้ session ที่ login ค้างอยู่แล้ว (ไม่ต้องเปิด browser ใหม่/ไม่ต้อง login ซ้ำ) — `export_po_dates.py` (CLI) ยังอยู่เป็นทางเลือกสำรอง (เช่นถ้าอยากตั้ง schedule รันเอง) แต่ทั้งคู่เรียกตรรกะเดียวกันจาก `odoo/po_dates.py` ไม่ซ้ำโค้ด · เพิ่มเทสต์ `test_po_dates()` ใน `tests/test_mock.py` (FakeRPC จำลอง PO ค้างส่ง 5 บรรทัด ครอบคลุมเคส: รวม qty รหัสเดียวกัน, เกินกำหนด, ไม่มีรหัส, ไม่มี ETA, ไม่มี PO ค้างเลย) รันผ่านหมดแล้วในแซนด์บ็อกซ์ (`python -m tests.test_mock`) พร้อม integration test แยกยิง endpoint จริงผ่าน FastAPI TestClient — **ปุ่มในหน้า UI นี้ก็ยังไม่เคยกดจริงกับ Odoo สดเหมือนกัน** (ทดสอบได้แค่ logic กับ FakeRPC ในแซนด์บ็อกซ์) ให้เจ้าของลองกดปุ่มดูก่อนถือว่าจบงานทั้งหมด |

| 03/09/2026 (ดึก รอบ 2) | เจ้าของขอเพิ่ม **ตัวกรองปี** ในแท็บ "📦 PO ค้างรับ" — "เอาแค่ปี 2026 พอ เดี๋ยวจัดซื้อช๊อก น้องในทีมก็จะช๊อกด้วย" (ใน Odoo มี PO เก่าค้างจากปีก่อนๆ ที่ไม่เคยถูกปิด ถ้าโชว์หมดจะดูน่าตกใจเกินจริง) → `fetch_outstanding_po_lines(rpc, year)` / `build_po_dates_export(rpc, out_dir, year)` เพิ่ม domain `order_id.date_order` ช่วงปีนั้น · **default = ปีปัจจุบัน** ทุกทาง (dropdown ในแท็บ, endpoint, CLI) เลือก "ทั้งหมด" ได้ถ้าอยากเห็นของเก่า · ปุ่ม Export + อีเมลสรุปใช้ปีเดียวกับที่เลือกไว้ในหน้าจอ (อีเมลเขียนขอบเขตไว้ในหัวข้อ/เนื้อ เช่น "[PO ค้างรับ ปี 2026]") · CLI: `export_po_dates.py 2025` / `export_po_dates.py all` · **ยืนยันกับเจ้าของแล้วว่า "status รอส่ง" = สิ่งที่ระบบทำอยู่แล้ว** (state=purchase + `date_done` ว่าง) ไม่ต้องเพิ่ม field ใหม่ (เคยคิดจะดึง `qty_received` มาแยก "รับบางส่วน" — เจ้าของบอกไม่ต้อง อย่าเพิ่มเองโดยไม่ถาม) |
| 04/09/2026 | เจ้าของรันแท็บ "📦 PO ค้างรับ" กับ Odoo จริงแล้ว (ส่งภาพตารางอีเมลมาให้ดู — ข้อมูลจริงออกถูกต้อง) แล้วสั่งเพิ่ม: **กรองรหัสขึ้นต้น `EX` ออก** ("ไม่เกี่ยวกับทีมฉัน") — `EX*` ใน Odoo = รายการค่าใช้จ่าย (Miscellaneous, Ad. Media, IT Equipment Repair, Building Improvements, Furniture & Fixtures) ไม่ใช่สินค้าคงคลัง → เพิ่ม `is_expense_code()` + `filter_ex()` ใน `odoo/po_dates.py`, ทุกแถวมี field `is_ex`, **กรองที่ฝั่ง Python ไม่ใช่ domain ของ Odoo** (Odoo ไม่มี operator `not =like` สำหรับ prefix ที่เชื่อถือได้ — อย่าไปเดา domain) · default = ซ่อน ทั้งตาราง/CSV/อีเมล มี checkbox "รวมรหัส EX" ให้เปิดดูได้ และบรรทัดนับโชว์ "ซ่อนค่าใช้จ่าย (EX) n" · export คืน `skipped_ex` เพิ่ม · **ยังเหลือกรณีรหัสว่าง** (Down Payment, ครุภัณฑ์, ค่าซ่อม — Odoo ไม่ผูก ref_old_id) ที่ยังโชว์อยู่ ถามเจ้าของไว้แล้วรอคำตอบ อย่าเพิ่งกรองเองเพราะสินค้าใหม่จริงๆ ที่ยังไม่ผูกรหัสก็รหัสว่างเหมือนกัน |
| 18/09/2026 | เจ้าของได้โจทย์จากทีมจัดซื้อ: **Galderma ให้ส่วนลดถ้าสั่งก่อนสิ้นไตรมาส** → ทำแท็บ "🤝 ผู้ขาย" ใน dp (คะแนนผู้ขาย + ประวัติ PR/PO + เครื่องคิดดีล) · ฝั่งนี้เพิ่ม `odoo/vendor_sync.py` ดึง **ใบ PO 24 เดือน + ใบ PR** แล้วสรุปเป็นรายใบส่งเข้า `POST /api/import/vendor-docs` ของ dp · **นิยาม "ส่งตรงเวลา"**: รับครบทุกบรรทัดแล้วและ `max(date_done) <= max(date_planned)` — ใบที่ยังรับไม่ครบให้ `on_time = None` **ห้ามนับเป็นไม่ตรงเวลา** · PR ไม่มีราคาในระบบ (ดูหัวข้อ "ยอดเงิน") จึงส่ง `amount = None` · ทดสอบ FakeRPC 15 ข้อ + ยิงเข้า wrangler dev จริง · **ยังไม่ได้รันกับ Odoo จริง** รอบแรกที่เปิด RUN.bat จะเป็นการรันจริงครั้งแรก ให้ถามผลก่อนสรุปว่าเรียบร้อย |
| 17/09/2026 (รอบ 2) | รันสำรวจแล้วได้คำตอบครบ → เขียนฟีเจอร์จริง: `odoo/master_sync.py` ดึง **SOH แยกที่เก็บ + การใช้ 12 เดือน + PO ค้าง + ต้นทุน/ผู้ขาย** ทุกบริษัท (5 บริษัท) ส่งเข้า `POST /api/import/odoo-master` ของ dp · **การใช้ = `stock.move.line` ปลายทาง `usage='customer'`** (พิสูจน์แล้วตรง 92.6% รายเดือนกับไฟล์ Master) · `bucket_of()` แปลงชื่อ location → ช่อง SOH (EKW*/TLH-PHM/TLH*/ที่เหลือ = สาขา) ตามกฎที่เจ้าของยืนยัน · `config.yaml → master_sync` · รวมใน auto-push ตอนเปิด RUN.bat ผ่าน `_dp_run_all()` ลำดับ **Master → lot → วันที่ PO** + ปุ่ม "🔄 ส่งทั้งหมดขึ้น dp อีกครั้ง" (`/api/dp/push_all`) · ทดสอบ E2E FakeRPC 2 บริษัท → wrangler dev ผ่านครบ 7 ข้อ · **ยังไม่ได้รันกับ Odoo จริง** — รอบแรกที่เจ้าของเปิด RUN.bat จะเป็นการรันจริงครั้งแรก ให้ถามผล/ดู `untouched` ก่อนสรุปว่าเรียบร้อย |
| 17/09/2026 | เจ้าของสั่ง "เปลี่ยน route จาก upload Excel เป็น Direct retrieve จาก Odoo" ให้ dp + เอา**ทุกบริษัท** · ชี้ว่าข้อมูลอยู่ที่ Inventory → Report → **Stock on hand** (= `stock.quant` ที่เราดึงอยู่แล้ว) · **ตอบเรื่อง parquet: ไม่ทำ** — บอทดึงจาก Odoo แล้ว POST เข้า D1 ตรงๆ ไม่มีไฟล์กลาง จึงไม่มีอะไรให้แปลง/sync ผิด · เจ้าของเลือก 3 ข้อ: (ก) **ให้สำรวจ Odoo ก่อนแล้วเสนอ** ว่า "การใช้ต่อเดือน" ควรนับ move แบบไหน (ข) ค่าที่ทีมตั้งเอง (Class/Type/LT/MOQ/Remark) → **seed เข้า dp ครั้งเดียวแล้วแก้ในเว็บ** เลิกอัปโหลด Excel ถาวร (ค) sync ตอนเปิด RUN.bat · เขียน `discover_master_from_odoo.py` (READ-ONLY: fields_get/search_read/read/read_group) ฝังตัวอย่าง 24 SKU + ยอดใช้ 13 เดือนจากไฟล์ Master จริง (สร้างด้วย `parseMaster` ของ dp เอง) แล้วเทียบกับ 3 นิยาม: A ออกจาก internal จริง · B โอนภายใน (คลัง→สาขา) · C ไปหาลูกค้า — **ยังไม่ได้รันกับ Odoo จริง รอเจ้าของรันแล้วส่ง `logs/odoo_master_discovery.json` กลับมา** ห้ามเขียนฟีเจอร์จริงก่อนเห็นผลไฟล์นี้ |
| 10/09/2026 (รอบ 4) | เจ้าของบอก "อยากให้ One stop ดูได้ทันที จะ Upload ก็แค่ 2 ไฟล์ Master" + ยังไม่ได้ตั้ง IMPORT_KEY/migration (คำสั่งที่ให้ไปมีคอมเมนต์ `:: …` ซึ่งพังบน PowerShell) → **ตัด 2 ขั้นตอนที่ติดออกทั้งคู่**: (1) ฝั่ง dp `ensureLotsTable()` สร้างตาราง `sku_lots` เองใน `/api/import/lots` — ไม่ต้องรัน migration 006 อีก (2) `dp_sync.DpClient` login ด้วย **PIN ทีม planner** (`config.yaml → dp.pin`) ผ่าน `POST /api/login` แทน `x-import-key` — ไม่ต้องตั้ง secret บน Cloudflare · key ยังใช้ได้ถ้าตั้งไว้ (ใช้ก่อน + fallback มา PIN เองถ้า 401) · เจ้าของเลือก "ส่งอัตโนมัติตอนเปิด RUN.bat" → `@app.on_event("startup")` ใน `ui/server.py` (`dp.auto_push`, `dp.auto_push_delay`) + `GET /api/dp/auto` + ป้ายสถานะข้างปุ่ม · ปุ่มเปลี่ยนชื่อเป็น "🚀 ส่งขึ้น dp อีกครั้ง" · ทดสอบ E2E แบบ **ศูนย์ขั้นตอน** แล้ว: DROP TABLE sku_lots + ไม่มี `.dev.vars` → เปิดบอท → ข้อมูลถึง dp ครบ (`imports` ขึ้นชื่อทีม "Demand Planning" ไม่ใช่ Sync Bot เพราะ login ด้วย PIN) |
| 10/09/2026 (รอบ 3) | เจ้าของถาม "ทำไม lot ดึง auto จาก Odoo ไม่ได้" → อธิบายว่า dp (Cloudflare) เข้า Odoo ไม่ได้ ต้องให้เครื่องเจ้าของส่ง → เจ้าของเลือก "ปุ่มเดียวส่งทั้ง Lot และวันที่ PO" → เพิ่ม `odoo/dp_sync.py` + ปุ่ม 🚀 ส่งขึ้น dp ทั้ง 2 แท็บ + `config.yaml → dp.url` + `.env → DP_IMPORT_KEY` (เพิ่มใน `.env.example`) · ทดสอบ E2E จริงกับ dp wrangler dev (IMPORT_KEY ผ่าน `.dev.vars` ชั่วคราว) ผ่าน · **ยังไม่ได้ตั้ง IMPORT_KEY บน Cloudflare จริง** — เจ้าของต้องรัน `npx wrangler secret put IMPORT_KEY` เอง (ดู README หัวข้อ 🚀) · ตัวเลือก "sync อัตโนมัติทุกครั้งที่เปิด RUN.bat" เจ้าของไม่ได้เลือก อย่าทำเอง |
| 10/09/2026 (รอบ 2) | เจ้าของอยากเห็น lot/วันหมดอายุ**ในเว็บ dp ด้วย** ("โชว์ในโปรแกรมนี้เลย … มี Lot ไรบ้าง หมดอายุตอนไหน") → เพิ่มปุ่ม "📤 Export ให้ dp" ในแท็บ ⏳ วันหมดอายุ (`build_expiry_dp_export`, `POST /api/export_expiry_dp`) แบบเดียวกับ PO ค้างรับ · ฝั่ง dp ทำครบ (migration 006, import ช่อง ④, คอลัมน์, drawer) · เทสต์ `test_expiry` เพิ่มเคส export dp |
| 10/09/2026 | เจ้าของขอ feature "ดูวันหมดอายุของสินค้า" จากหน้า Inventory › Stock on hand (แยกจำนวน/lot/EXP ได้) → สำรวจ read-only แล้วถาม 4 ข้อ (ที่อยู่ / location / เกณฑ์ / ของหมดอายุ) ได้คำตอบ: แท็บใหม่ใน Auto_Approve_Odoo · ทุก location SLC · 90 วัน · แยกกลุ่ม "หมดอายุแล้ว" → เพิ่ม `odoo/expiry.py`, `Mailer.build_expiry_summary`, 4 endpoints, แท็บ "⏳ วันหมดอายุ" (กรองบริษัท/ช่วง/location/ค้นหา + Export Excel 3 ชีต + อีเมลสรุปแบบพรีวิว), `config.yaml → expiry`, `tests/test_mock.py::test_expiry`, README · **แก้เทสต์ `test_po_dates` ให้วันที่จำลองคิดจากวันนี้** (เดิม hardcode 2026-09-05/09-20 ทำให้พังเองเมื่อวันเปลี่ยน) · ข้อเท็จจริงอยู่ในหัวข้อ "ข้อเท็จจริงเรื่อง lot / วันหมดอายุ" |
| 08/09/2026 | เจ้าของขอ "explore ว่า Odoo มีข้อมูล utilize/capacity ของ warehouse ไหม ถ้ามีดึงออกมา" → สำรวจ read-only ผ่าน Claude-in-Chrome (fields_get / search_count / read_group) พบว่า**ไม่มีข้อมูลความจุเลย** (storage category / putaway / package type / volume / weight ว่างหมด) จึงดึงสิ่งที่ใกล้ที่สุดแทน: สต็อกต่อ location 143 แห่ง, สต็อกรายรหัสในคลัง EKW 1,645 แถว, reordering rules 213 กฎ → `exports\Odoo_Warehouse_Capacity_Check_20260908.xlsx` · ข้อเท็จจริงทั้งหมดอยู่ในหัวข้อ "ข้อเท็จจริงเรื่องคลัง/สต็อกใน Odoo" · ไม่ได้แก้โค้ดโปรเจกต์ |
| 04/09/2026 (รอบ 2) | เจ้าของสั่งเพิ่ม: **กรองบริษัท Lumie House (id 9) ออกจากแท็บ PO ค้างรับ** ("ไม่เกี่ยวกับทีมฉัน") — ทีม Demand Planning ดูแลเฉพาะ Aesthetic Answer (id 1) · ทำเป็น **ค่าตั้งใน `config.yaml → po_dates.companies: [1]`** ไม่ hardcode ในโค้ด (เผื่อวันหลังเปลี่ยนใจ/เพิ่มบริษัท แก้ไฟล์เดียวจบ ไม่ต้องแก้โค้ด) + dropdown "บริษัท" ในหน้าจอไว้สลับดูชั่วคราว (รายชื่อสร้างจากข้อมูลจริงที่ดึงมา ไม่ได้ hardcode ชื่อบริษัทใน UI) · `filter_companies()`/`companies_in()` ใน `odoo/po_dates.py` กรองฝั่ง Python เหมือน EX · มีผลกับทั้งตาราง/CSV ที่ส่งให้ dp/อีเมลสรุป/CLI · บรรทัดนับโชว์ "ซ่อนบริษัทอื่น n" · **หมายเหตุ: `companies: [1, 9]` ที่หัวไฟล์ config เป็นคนละตัวกัน** (บริษัทที่ต้อง approve — ห้ามไปแก้ตัวนั้น เดี๋ยว PO/PR ของ Lumie หายจากหน้า approve) · จัดแถวตัวกรอง (บริษัท/ปี/EX) ลงมาเป็น `.filterbar` ใต้หัวข้อ เพราะยัดใน h2 แล้วป้ายตัดบรรทัดมั่ว · เจ้าของขอให้เขียน**ค่าตั้งทั้งหมดลง `README.md` ด้วย** ("เผื่อมาแก้เองง่ายๆ") → หัวข้อ "ตั้งค่า (config.yaml)" เขียนใหม่เป็นตารางครบทุกค่า + ตัวอย่าง YAML + คำเตือนเรื่อง `companies` 2 ที่ และเพิ่มหัวข้อ "📦 PO ค้างรับ" ในคู่มือ — **ต่อไปเพิ่มค่าตั้งใหม่ใน config.yaml เมื่อไหร่ ให้เพิ่มแถวในตารางนั้นทุกครั้ง** |

## ข้อเท็จจริงเรื่อง lot / วันหมดอายุ (สำรวจ 10/09/2026 — read-only ผ่าน Claude-in-Chrome) → ฟีเจอร์ "⏳ วันหมดอายุ"

เจ้าของเจอหน้า Inventory › Stock on hand (`action=474 model=stock.quant`) แยกจำนวนต่อ lot + EXP ได้ (ตัวอย่าง FGP-83-J01005-00 Juvederm Skinvive) ขอเป็น feature

| เรื่อง | ผล |
|---|---|
| `stock.quant` | 1 แถว = product × location × lot(+package) · domain ที่ใช้: `location_id.usage=internal`, `quantity>0`, `lot_id!=False` → ณ 10/09/2026 = **13,141 แถว ทุกแถวมีวันหมดอายุ** (quant ทั้งหมด 77,751 แถวรวมที่ qty=0 — ห้ามลืมกรอง qty>0 ไม่งั้น quant เก่าว่างๆ ทะลักมา 5 เท่า) |
| วันหมดอายุที่เชื่อถือได้ | **`stock.lot.expiration_date`** (datetime UTC) เท่านั้น · `stock.quant.expiration_date` (stored, related) มีค่าขยะ `2026-07-06 05:18:xx` ในแถวที่ไม่มี lot (เหมือนมี script เขียนทับตอน migrate) — **ห้ามใช้ตรงๆ** · `stock.quant.expiry_date` (custom, related lot ไม่ stored) = ค่าเดียวกับ lot |
| เวลา | Odoo เก็บ UTC หน้าจอโชว์ไทย: DB `2026-04-29 17:00:00` = หน้าจอ 30/04/2026 → `utc_to_th_date()` บวก 7 ชม. ก่อนตัดวันที่ (มีเทสต์เคสนี้) · `manufacturing_date` เป็น date ไม่ต้องแปลง · `in_date` เป็น datetime ต้องแปลง |
| field อื่นบน lot | `use_date` (Best before), `removal_date`, `alert_date`, `product_expiry_alert`, `manufacturing_date` · ในข้อมูลจริง expiration/use/removal มักเท่ากัน |
| สินค้า | `product.product.tracking='lot'` 2,885 ตัว · `use_expiration_date=True` 3,438 ตัว · **Lumie (company 9) เป็นคนละ product.product กับ Aesthetic Answer แม้ default_code เดียวกัน** (เช่น FGP-83-J01005-00 มี id 26404 ของ co.1 และ 34500 ของ co.9) และของ Lumie ไม่มี `ref_old_id` |
| สถานะ ณ 10/09/2026 | หมดอายุแล้วแต่ยังมีของ **884 แถว / 340 สินค้า** — ส่วนใหญ่อยู่ `EKW-CNI/RHO` (227 แถว 541k ชิ้น) และ `EKW-CNI/SHO` (349 แถว) = location พักของรอคืน/ทำลาย · หมดใน 30 วัน 76, 31–90 วัน 212, 91–180 วัน 612 |
| ตัดสินใจของเจ้าของ (10/09/2026) | (1) เป็นแท็บใหม่ใน Auto_Approve_Odoo (ไม่ใช่ dp) (2) ทุก location ของ SLC — กรองบริษัทด้วย `config.yaml → expiry.companies: [1]` (3) เกณฑ์เตือน **90 วัน** = ส้ม/ตัวหนา (`expiry.warn_days`), 180 วัน = เหลือง (`expiry.watch_days`) (4) ของหมดอายุแล้วแสดง**แยกกลุ่ม "หมดอายุแล้ว" สีแดงบนสุดเสมอ** ไม่ซ่อน |
| ส่งต่อให้ dp (10 ก.ย. 2569 รอบ 2) | ปุ่ม **📤 Export ให้ dp** ในแท็บ → `build_expiry_dp_export()` เขียน `exports\expiry_dp_*.csv` (คอลัมน์ company=SLC/Lumie จาก `DP_COMPANY`, code=ref_old_id, product_code=default_code, product, lot, location, qty, reserved, exp, mfg, in_date) **ทุกล็อตของบริษัทที่เลือก ไม่สนช่วง/location** เพราะ dp แทนที่ข้อมูลทั้งชุดต่อบริษัท · endpoint `POST /api/export_expiry_dp` · ฝั่ง dp: ตาราง `sku_lots` (migration 006) + ช่อง ④ ในหน้าอัปเดตข้อมูล + คอลัมน์ "หมดอายุ (lot)" + การ์ดใน drawer — ดู CLAUDE.md ของ dp · dp จับคู่ด้วย code ก่อน ไม่เจอค่อยใช้ product_code (= inv_id ของ dp) จึงต้องส่งทั้ง 2 รหัสเสมอ |
| การทำงาน | ดึง quant ทั้งหมด (limit 50,000) → read `stock.lot` และ `product.product` เป็นก้อนละ 2,000 id → คำนวณ `days`/`status` ฝั่ง Python → กรองบริษัท/ช่วง/location/คำค้นฝั่ง Python (`filter_rows`) · หน้าเว็บแสดงสูงสุด 2,500 แถว (`XP_MAX_ROWS`) ที่เหลือให้ Export · อีเมลลงตารางเฉพาะ expired+soon สูงสุด 400 แถว (`max_rows`) |
| ยังไม่เคยรันกับ Odoo สดจากในโปรแกรม | logic ทดสอบกับ FakeExpiryRPC (`tests/test_mock.py::test_expiry`) + Playwright smoke ผ่านหมด · ข้อมูลจริงเคยดึงผ่าน Claude-in-Chrome แล้วเท่านั้น → ถ้าเจ้าของบอกว่าเปิดแท็บแล้ว ให้ถามว่าจำนวนแถว/วันหมดอายุตรงกับหน้า Stock on hand ไหม (โดยเฉพาะวันที่ +7 ชม.) |

## ข้อเท็จจริงเรื่องคลัง/สต็อกใน Odoo (สำรวจ 08/09/2026 — read-only ผ่าน Claude-in-Chrome)

เจ้าของถาม "Odoo มีข้อมูล utilize/capacity ของ warehouse ไหม" → **ไม่มีเลย** ตรวจครบแล้ว อย่าไปหาซ้ำ:

| เรื่อง | ผล |
|---|---|
| `stock.storage.category` / `.capacity` / `stock.putaway.rule` / `stock.package.type` | **0 record ทั้งหมด** — Odoo 16 มีระบบความจุ แต่ SLC ไม่เคยตั้ง |
| `product.product.volume` / `weight` | ว่างทุกตัว (0 จาก 4,932) |
| `stock.location.posx/posy/posz`, `storage_category_id` | ว่างทุก location |
| field custom บน `stock.location` | `is_branch`, `branch_id`, `bu_type_location_ids` (→ `bu.type.location.bu_type_id`: Surgical / Non-Surgical / Hair / Wellness), `analytic_*` — เรื่อง BU/บัญชี ไม่ใช่ความจุ · **ไม่มี `x_` field** ใน product.template / stock.location / stock.warehouse / stock.quant |
| `stock.warehouse` | 2 คลัง: id 1 `EKW` (Aesthetic Answer, lot_stock `EKW/Stock` id 8) · id 9 `Lumie` (Lumie House, `Lumie/Stock` id 4639) — **ทั้ง 2 lot_stock ว่างเปล่า** สต็อกจริงอยู่ใน location แบบแบน |
| `stock.location` usage=internal | 143 location ชื่อแบบ `<สาขา>-CNI` (คลินิก) / `-HCN` (Hair) / `-SRN` (Wellness) / `-LUM` (Lumie ในสาขา) / `EKW-CNI` (**คลังกลางหลัก** 1,011 SKU มูลค่า ~76 ล้าน) / `EKW-CNI/RHO`, `/SHO` / `EKW-WHS` / `EKW-CA0x/CQ0x` (ตู้) / `TLH-*` (รพ.) / `ORD-JOB-*`, `*-EMG-*` (กล่อง/ตู้ OR) / `CAR1-3` (รถ) · Lumie ใช้ชื่อ location ซ้ำกับ SLC (`EKW-CA01` มีทั้ง company 1 และ 9) → **ต้องกรอง company_id เสมอ** |
| `stock.quant` | 77,751 แถว (internal) · `read_group` ต่อ `location_id` / `(location_id, product_id)` ใช้ได้ · มูลค่า: `stock.quant.value` ไม่ stored (group ไม่ได้) ใช้ qty × `product.standard_price` แทน — standard_price เป็นค่าต่อบริษัท ดึงในบริบท company 1 จะได้ 0 สำหรับสินค้า Lumie |
| `stock.warehouse.orderpoint` | 746 กฎ ทั้งหมด company 1 ที่ `EKW-CNI` (ยกเว้น 2 ที่ TLH-HOS) · 533 กฎ min=max=0 (auto-generated) · **213 กฎตั้งจริง** = เพดานต่อ SKU ตัวเดียวที่ Odoo มี (เทียบได้กับ WHS Max Capacity คอลัมน์ AQ ในชีตทีม / `whs_max` ใน dp) · ณ 8 ก.ย. 69: ต่ำกว่า min 98, เกิน max 51 |
| `stock.location.last_inventory_date` | มี 68/143 — สาขานับ 27–30 ส.ค. 69, EKW-CNI 8 ก.ย. 69, TLH-* หลายจุดค้างตั้งแต่ เม.ย. 68 |
| อื่นๆ | `stock.lot` 20,356 · `stock.quant.package` 55 · `stock.multi.location` (custom, 25,643 แถว) = แค่คู่ picking↔location ไม่มีอะไรเพิ่ม |

ส่งมอบเป็น `exports\Odoo_Warehouse_Capacity_Check_20260908.xlsx` (5 ชีต: สรุป / คลัง & Location มีคอลัมน์สีเหลืองให้กรอกความจุเองแล้วคำนวณ % / สต็อกคลัง EKW รายรหัส 1,645 แถว / Reordering Rules 213 / แหล่งที่มา) — ถ้าเจ้าของอยาก refresh เป็นประจำ ค่อยเขียน `check_warehouse.py` ตามแบบ `check_po_dates.py` (ยังไม่ได้ทำ ไม่ได้ขอ)

**วิธีดึงข้อมูลก้อนใหญ่ผ่าน Claude-in-Chrome (บทเรียน 08/09/2026)**: `javascript_tool` คืนผลได้ ~1,000 ตัวอักษร → เก็บผลใน `window.__D` แล้วเขียนเป็น `<article><pre>` ลง `document.body` แล้วอ่านด้วย `get_page_text` (เพดาน ~50 KB/ครั้ง; ถ้าเกิน ~49.5 KB ระบบจะเซฟลงไฟล์ให้แทนที่จะโชว์ในแชต — เติมบรรทัด PAD ให้ถึง ~50.6 KB จงใจ แล้ว parse จากไฟล์ ประหยัด context มาก) · ใช้ตัวคั่น `|` ไม่ใช่ tab (get_page_text ยุบ tab เป็นช่องว่าง) · เสร็จแล้ว navigate กลับ `/web` แล้วปิดแท็บ

## ✖ Reject (ตีกลับพร้อมเหตุผล) — ทำแล้ว 19/09/2026

เจ้าของขอปุ่ม Reject ในหน้า "รอ approve" · **สำรวจ Odoo จริงก่อนเขียน (read-only ไม่ได้กดปุ่มใดๆ)** แล้วพบว่า reject **ไม่เหมือน approve**

| ข้อเท็จจริง (ยืนยันจากระบบจริง) | ผลต่อการออกแบบ |
|---|---|
| ปุ่ม Reject ทุกตัว**เปิด wizard ให้กรอกเหตุผลก่อน** — `purchase.order.prepared.reject`, `purchase.request.reject.reason`, `head.manager.purchase.request.reject` (ทุกตัวมีฟิลด์เดียว `reject_reason` text) | ต้องทำ **2 จังหวะ**: กดปุ่ม → ได้ `act_window` → `create()` wizard พร้อมเหตุผล · `_run_step()` เดิมทำไม่ได้ (มันตีว่า act_window = `wizard_required` แล้วหยุด) |
| ฟอร์ม wizard **ไม่มีปุ่มใน arch เลย** (`<form><group><field name="reject_reason"/></group></form>`) | แปลว่าใช้ปุ่ม Save & Close มาตรฐาน → ตรรกะ reject อยู่ใน `create()` ของ wizard |
| ปุ่มของ **ขั้นที่เจ้าของกด** คือ `reject_sign_prepare` (PO) — เงื่อนไข `state in draft,sent` + `is_manager_approval` + `is_click_head_approval` **ตรงกับปุ่ม approve เป๊ะ** | **`action_reject_rfq` ไม่ใช่ปุ่มของเจ้าของ** (อันนั้น `state=to approve` + `is_final_approval`) — CLAUDE.md เดิมเดาผิดไว้ ลบออกแล้ว |
| PR: `action_reject_dept_manager` (dept) / `action_reject_head_manager` (head) เงื่อนไขเท่ากับปุ่ม approve ของขั้นนั้น | เลือกปุ่มตาม `state` ปัจจุบัน — `executor.reject_step_for()` |
| **ยังไม่มีใบไหนในระบบเคยถูก reject เลย** (`is_rejected=true` 0 ใบ · `x_refuse_notes` ไม่ว่าง 0 ใบ) | **ไม่รู้ state ปลายทางแน่ชัด** และห้ามกดจริงเพื่อทดลอง → โค้ดตัดสินว่าสำเร็จเมื่อ **state ขยับออกจากเดิม** แล้วรายงาน state ที่ได้จริง **ห้าม hardcode ว่าเป็น cancel** |

**ที่เจ้าของเลือกไว้ (19/09/2026)**: เหตุผล**บังคับกรอก** · **ทีละใบ** เหตุผลของใครของมัน (ไม่ทำแบบติ๊กหลายใบ) · หลังสำเร็จให้**โพสต์เหตุผลลง chatter** ของใบนั้น + **นับรวมในอีเมลสรุปและประวัติ**

**ชิ้นส่วน**: `odoo/executor.py` (`REJECT_STEP`, `REJECT_WIZARD`, `PRECOND_REJECT`, `reject_step_for()`, `reject_one()/_reject_step()/reject_many()`) · `odoo/collector.py` (`can_reject` ต่อใบ) · `odoo/models.py` (`PendingDoc.can_reject`) · `odoo/mailer.py` (`REJECT_MARK`, `post_reject()`) · `odoo/history.py` (`action`/`reason` + คอลัมน์ "ตีกลับ" ในสรุป/Excel) · `ui/server.py` (`POST /api/reject`) · `ui/index.html` (`.rej`, `rejectDialog()`, `notifyHtml()`)

**กับดักที่ต้องระวังถ้าแก้ต่อ**
- ถ้า `create()` wizard ล้มหลังจากกดปุ่มไปแล้ว ใบอาจ**ค้างครึ่งทาง** → โค้ดรายงานเป็น `error` พร้อมข้อความ "กดปุ่มแล้วแต่บันทึกเหตุผลไม่สำเร็จ" **อย่าเปลี่ยนให้เงียบ**
- โพสต์ chatter ล้ม **ไม่ทำให้การตีกลับเป็นโมฆะ** (ใบถูกตีกลับใน Odoo ไปแล้ว) → รายงานแยกเป็น `post_error`
- SO ยังตีกลับไม่ได้ (`REJECT_STEP` ไม่มี `sale.order`) — และแท็บ SO ปิดอยู่ด้วย
- **ครั้งแรกที่ใช้จริง ควรกด dry-run ก่อน** (มี checkbox ในกล่อง) แล้วค่อยกดจริงกับใบที่ตั้งใจจะตีกลับอยู่แล้ว เพราะ state ปลายทางยังไม่เคยเห็นของจริง

## ⚠ ชุดเทสต์ล้มอยู่ก่อนแล้ว (พบ 19/09/2026 — ไม่เกี่ยวกับ Reject)

`odoo/dp_sync.py` บนเครื่องเจ้าของ**ถูกย้อนกลับไปเป็นเวอร์ชันก่อน 15/09/2026** (หายทั้ง `push_lots(force=...)`/โหมด delta
กันโควตา D1 และ `fetch_sku_status()`/`DpClient.get()`/`DpEndpointMissing`) น่าจะตอนเขียนทับเพื่อเพิ่ม master_sync/vendor_sync
แต่ `tests/test_mock.py` ยังมีเทสต์ของฟีเจอร์เหล่านั้นอยู่ → `python -m tests.test_mock` **ล้ม 2 จุด**:
`push_lots() got an unexpected keyword argument 'force'` และ `module 'odoo.dp_sync' has no attribute 'fetch_sku_status'`
ตัวกรอง Active/INACTIVE ในแท็บวันหมดอายุก็ถูกถอดออกจาก `ui/server.py` + `ui/index.html` แล้วด้วย (เหลือ helper กำพร้าใน `odoo/expiry.py`)
**ยังไม่ได้แก้ — รอเจ้าของตัดสินว่าจะเอาของเดิมกลับมาหรือจะลบเทสต์ทิ้ง** · งานรอบนี้จึงรันเทสต์เฉพาะส่วน collector/executor/reject/mailer

## ไอคอนบนหน้าจอ: `OPEN.bat` + `MAKE_SHORTCUT.bat` (19/09/2026)

เจ้าของบอกว่ากดไอคอน "Auto Approve" บน Desktop แล้วไม่ทำงาน ต้องเข้าโฟลเดอร์ไปดับเบิลคลิก `RUN.bat` เองทุกครั้ง

`RUN.bat` เองไม่ได้พัง — มี `cd /d "%~dp0"` อยู่แล้ว จึงรันจากที่ไหนก็ได้ · ปัญหาอยู่ที่ตัว **ทางลัด (.lnk)** เอง
(ปลายทางเก่าค้าง/ย้ายโฟลเดอร์ หรือ .lnk ติด Mark-of-the-Web แล้วโดน Smart App Control บล็อกเงียบ ๆ — เคยเจอกับ `RUN.bat` มาแล้ว 12/09/2026)
**Desktop ไม่ใช่โฟลเดอร์ที่ session เข้าถึงได้** จึงอ่าน .lnk ตรง ๆ ไม่ได้ → ให้สคริปต์รายงานปลายทางเก่าออกมาเองแทน

| ไฟล์ | หน้าที่ |
|---|---|
| `OPEN.bat` | ไอคอนควรชี้มาที่นี่ **ไม่ใช่ `RUN.bat`** — เช็คก่อนว่าบอทเปิดอยู่ไหม (`GET /api/meta` ผ่าน PowerShell) · เปิดอยู่ → เปิดหน้าเว็บในเบราว์เซอร์ปกติเฉย ๆ · ยังไม่เปิด → `start` RUN.bat ให้ · **กันเปิดบอทซ้อนกันหลายตัว** ซึ่งของเดิมทำได้ (ชน port + ชน profile เบราว์เซอร์) |
| `MAKE_SHORTCUT.bat` | รันครั้งเดียว — **พิมพ์ปลายทางของไอคอนเก่าออกมาให้ดูก่อน** (คำตอบว่าทำไมมันพัง) แล้วสร้าง/ซ่อม `%USERPROFILE%\Desktop\Auto Approve.lnk` ใหม่ · สร้างจาก WScript.Shell ในเครื่อง = ไม่มี Mark-of-the-Web |

อ่าน port จาก `config.yaml → ui_port` ไม่ hardcode · **ทั้งสองไฟล์ ASCII ล้วน** (ภาษาไทยใน .bat เพี้ยนบน console cp874 — กฎเดิมของ `RUN.bat`)

## รวมหน้า "PR รอเปิด" เข้าหน้า "รอ approve" + ส่งขออนุมัติให้เลย (19/09/2026)

เจ้าของ: *"มันไม่ขึ้นในหน้ารอ Approve อ่ะ ... เอาจริง ตัดหน้า PR รอเปิด แล้วให้มันยิงมาหน้ารอ Approve ทีเดียวเลยก็ได้ จะได้ไม่ซับซ้อน"*

**ทำไมใบที่เปิดถึงไม่เคยโผล่**: `create_pr()` สร้างใบเป็น **`draft`** แต่หน้า "รอ approve" ดูเฉพาะ
`purchase.request` ที่ state ∈ `department_approve` / `head_of_approve` (หรือมี activity ถึงเจ้าของ)
→ ใบร่างจึงไม่มีวันโผล่ ไม่ว่าจะรีเฟรชกี่ครั้ง **ไม่ใช่บั๊กของหน้า approve**

**ที่แก้**
- `odoo/pr_create.py` — `SUBMIT_METHOD = "action_send_request"` (ยืนยันจากฟอร์มจริง: ปุ่ม object **ตัวเดียว** ที่โผล่ตอน draft,
  `attrs="{'invisible': [('state','not in',['draft'])]}"`, ป้ายบนปุ่มเขียนว่า "Prepared By" — **ยึดชื่อ method ห้ามยึดป้าย**)
  · `create_pr(..., submit=)` / `run_queue(..., submit=True)` · ไม่มี wizard ต่างจากปุ่ม Reject → เรียกทีเดียวจบ
  · **ไม่ใส่ใน `FORBIDDEN`** เพราะไม่ใช่การอนุมัติ — เป็นการที่ผู้ขอส่งใบของตัวเองเข้าสายอนุมัติ
  · ตัดสินจาก **state เปลี่ยนไหม** ไม่ hardcode `department_approve` · ปุ่มเปิด wizard / state ไม่ขยับ / Odoo ปฏิเสธ → `submitted=False` พร้อมข้อความบอกว่าใบค้างเป็นร่าง
- `ui/server.py` — `/api/pr_create` รับ `submit` (ค่าเริ่มต้น `True`)
- `ui/index.html` — **ลบแท็บ `🛒 PR รอเปิด` ทิ้ง** ย้ายกล่องมาเป็น `#sec-prq` บนสุดของหน้า "รอ approve"
  · `PRQ_N` คุมการโชว์ (คิวว่าง = ซ่อนกล่อง ไม่ให้รกหน้าจอ) · ปุ่มเปลี่ยนเป็น **"🛒 เปิดใบ + ส่งขออนุมัติ"**
  · กดเสร็จรีเฟรชทั้งคิวและตาราง approve (`loadPrQueue()` + `load()`) ใบใหม่จึงโผล่ในตาราง Purchase Request ทันที
  · กัน `j.groups` ไม่มาแล้วหน้าพัง (`(j.groups || [])`) — กล่องนี้อยู่บนหน้าหลักแล้ว exception จะกวนทั้งหน้า
- `tests/test_pr_create.py` — ด่านเดิม "ห้ามกดปุ่มอะไรเลย" **แคบลงเป็น "กดได้เฉพาะ `action_send_request`"** (ยัง assert ว่าห้ามแตะ `FORBIDDEN`)
  เพิ่ม 6 เคส: submit=False / submit=True / dry-run ไม่กด / Odoo ปฏิเสธ / ปุ่มเปิด wizard / state ไม่ขยับ → **43 ผ่าน 0 ตก**
- ทดสอบหน้าจอจริงด้วย Playwright headless: ไม่มี JS error, แท็บหายจริง, กล่องโชว์/ซ่อนถูกตอนสลับแท็บ

**ยังไม่ยืนยัน**: ใบที่ส่งขออนุมัติแล้วจะมาอยู่ในคิวของ *เจ้าของ* หรือไม่ ขึ้นกับ `is_dept_manager` ของแผนกนั้น —
ถ้ากดแล้วไม่เห็นใบในตาราง Purchase Request แปลว่าใบนั้นไปรอที่ approver คนอื่น ไม่ใช่โปรแกรมพัง

### กด "🛒 เปิดใบ + ส่งขออนุมัติ" แล้วขึ้น "ไม่สำเร็จ — ต่อเว็บ dp ไม่ได้..." (19/09/2569 บ่าย)

เจ้าของกดปุ่มแล้วเจอ modal แดง `ต่อเว็บ dp ไม่ได้ (https://demand-planning.vee-vs.workers.dev) — ('Connection aborted.', RemoteDisconnected(...))`
**ตรวจแล้ว: ปลอดภัย ไม่มี PR ค้างครึ่งๆ กลางๆ ใน Odoo** — เพราะ `run_queue()` เรียก `fetch_queue(cfg)` (ดึงคิวจาก dp)
**เป็นบรรทัดแรกสุด ก่อนจะแตะ Odoo เลยสักครั้ง** (`fetch_queue` → `_client(cfg)` → `DpClient.connect()`/`.get()` ล้วนๆ)
ถ้าคอนเน็กชันไปหา dp พังตรงนี้ exception จะพุ่งขึ้นไปให้ `/api/pr_create` จับแล้วตอบ 400 ทันที **โดยยังไม่ได้เรียก `create_pr()`
สักครั้งเดียว** ต่างจากกรณี "เปิด PR แล้วแต่รายงานกลับ dp ไม่สำเร็จ" (ซึ่งข้อความจะมีคำว่า "เปิด PR แล้วแต่..." นำหน้าเสมอ —
ข้อความที่เจ้าของเจอไม่มีคำนี้ แปลว่าเป็นเคสแรก)
→ **กดปุ่มซ้ำได้เลย ไม่ต้องเช็ค Odoo ก่อนว่ามีใบซ้ำไหม** (เช็ค `curl https://demand-planning.vee-vs.workers.dev/api/health?db=1`
แล้วก็ตอบ 200 ปกติ — แปลว่าเป็นอาการสะดุดชั่วครู่ของ connection ไม่ใช่ dp ล่ม/โควตาเต็ม)
**ถ้าเกิดซ้ำบ่อย** ให้เช็คโควตา D1 ของ dp ก่อน (`/api/health?db=1` จะมี error ต่อท้ายชื่อ query ถ้าชนโควตา — ดู dp/CLAUDE.md
หัวข้อ "D1 แผนฟรีมีลิมิต")

## ⚠ งานหายเพราะแก้ไฟล์ชนกันระหว่าง session (เกิดซ้ำ 2 ครั้งแล้ว)

| ครั้ง | หายอะไร |
|---|---|
| ~17–18/09 | `odoo/dp_sync.py` ถูกย้อนเป็นเวอร์ชันก่อน 15/09 — หายทั้งโหมด delta กันโควตา D1 (`push_lots(force=...)`) และ `fetch_sku_status()` · ตัวกรอง Active/INACTIVE ในแท็บวันหมดอายุก็ถูกถอดจาก UI ไปด้วย · `tests/test_mock.py` ยังมีเทสต์ของฟีเจอร์เหล่านั้น → ชุดเทสต์เต็มล้ม 2 จุด **ยังไม่ได้แก้** |
| 19/09 01:42 | ฝั่ง **UI ของ Reject หายทั้งชุด** — `ui/index.html` ไม่เหลือ `rejectDialog()`/ปุ่ม `.rej`/`notifyHtml`, `ui/server.py` ไม่เหลือ `POST /api/reject` (ฝั่ง Python `executor/collector/models/mailer/history` รอดหมด) → **กู้คืนแล้ว 19/09 รอบนี้** |

**กติกาสำหรับ session ถัดไป**: ก่อนแก้ `ui/index.html` หรือ `ui/server.py` ให้ **stage ไฟล์สดจากเครื่องเจ้าของก่อนเสมอ**
แล้วแก้ทับของสด — ห้ามใช้สำเนาเก่าใน scratchpad · และเช็ค `mtimeMs` ก่อน/หลัง ถ้าขยับระหว่างทางแปลว่ามีอีก session แก้อยู่

## 🚫 ห้ามใส่ `max-width` กลับเข้า `main` (โดนย้อนมาแล้ว 2 ครั้ง)

`ui/index.html` → `main { padding:16px 16px 80px; max-width:none; margin:0; width:100% }`

เจ้าของสั่งให้เต็มจอครั้งแรก **17/09/2026** แล้ว `max-width:1500px; margin:0 auto` ถูกเขียนกลับเข้ามาตอนมี session อื่นแก้ไฟล์นี้
เขาจึงต้องสั่งซ้ำอีกรอบ **19/09/2026** ("จอไม่เต็ม ทำให้เต็มหน่อย")

**เหตุผลที่ต้องเต็มจอ** — จอเขา 1920 กว้าง ถ้าคาไว้ 1500 จะเหลือขอบว่างข้างละ 200px+ ขณะที่ตาราง
"📦 PO ค้างรับ" และ "⏳ วันหมดอายุ" มีสิบกว่าคอลัมน์ (สินค้า/lot/location/จำนวน/หน่วย/วันผลิต/วันหมดอายุ/เหลือ/รับเข้า/ตรวจแล้ว)
พอถูกบีบจะตัดคำจนอ่านไม่ออก · ทุกแท็บใช้ `<main>` ก้อนเดียวกัน แก้ที่เดียวจบ
ตารางที่ยาวเกินจอให้เลื่อนในกล่องตัวเอง (`overflow-x:auto`) ไม่ใช่ดันทั้งหน้าให้เลื่อนซ้ายขวา

**แก้แค่ `ui/index.html` → กด F5 พอ ไม่ต้องรีสตาร์ต RUN.bat** (server อ่านไฟล์ใหม่ทุก request)

## งานที่ยังค้าง / ไอเดีย

- **(08/09/2026) ความจุคลัง**: Odoo ไม่มีข้อมูล capacity — ถ้าเจ้าของอยากได้ % utilization ต้องเลือกทาง: (ก) ให้ IT/คลังตั้ง Storage Category + ความจุต่อ location ใน Odoo (ข) กรอกความจุเองในไฟล์ Excel ที่ส่งไป (ค) ใช้ WHS Max Capacity ต่อ SKU ใน dp (`whs_max`) เทียบ SOH · รอเจ้าของตัดสินใจก่อน อย่าเพิ่งเขียนสคริปต์

- ทดสอบส่งอีเมลสรุปจริง (กด "ส่งถึงตัวเองก่อน") — ยังไม่เคยส่งจริง ถ้า `mail.mail` ติด record rule ให้สลับไป `message_post` บน channel/record
- ยังไม่ได้ตรวจว่า notification ของน้องแต่ละคนเป็น email หรือ in-Odoo
- Sale Order approval (activity ค้าง 2–5 ใบ) ถ้าต้องการ
- **PO ค้างรับ (แท็บ + export + อีเมล) — เขียนเสร็จแล้วทั้งหมด รอเจ้าของเปิดแท็บ/กดปุ่มจริงครั้งแรก**: เปิดแท็บ "📦 PO ค้างรับ" ในหน้า Review UI (เปิดจาก RUN.bat ตามปกติ ต้องรัน RUN.bat ใหม่ก่อนเพราะแก้ Python ด้วย ไม่ใช่แค่ `ui/index.html`) จะเห็นตารางสด กดปุ่ม "📤 Export ให้ dp" ได้ไฟล์ `exports\po_dates_YYYYMMDD_HHMMSS.csv` ให้ลากเข้าเมนู "อัปเดตข้อมูล" ช่อง "③ อัปเดตวันที่ PO จาก Odoo" ของ dp เหมือนเดิม หรือกดปุ่ม "📧 ส่งอีเมลสรุป" จะพรีวิวก่อนแล้วค่อยส่งจริง (มี "ส่งถึงตัวเองก่อน" ให้ทดสอบ) ถ้าเจ้าของถามความคืบหน้า/บอกว่าลองแล้ว ให้ถามผล (ตัวเลขในตารางตรงกับที่รู้อยู่แล้วไหม, คอลัมน์เกินกำหนดถูกไหม, อีเมลไปถึงจริงไหม) ก่อนสรุปว่าใช้งานได้จริง — ถ้าพบว่า field/รหัสสินค้าไม่ตรงกับที่ `check_po_dates.py` เคยยืนยันไว้ (เช่น product ใหม่ไม่มี `ref_old_id`) ตัวส่งออก CSV จะข้ามรายการนั้นไปเฉยๆ (นับรวมใน `skipped_no_code`/`skipped_no_eta`) ไม่ error ทั้งไฟล์ แต่แท็บ/อีเมลยังโชว์บรรทัดนั้นอยู่ (แค่ไม่มีรหัสให้ดู) — ดูรายละเอียดฝั่ง dp ที่ `CLAUDE.md` ของโปรเจกต์ `Demand_Planning_Dashbaord\demand-planning-dashboard\dp`
- ถ้าจำนวนบรรทัด PO ที่ยังค้างส่งเกิน 5000 (limit ที่ตั้งไว้ใน `odoo/po_dates.py`) ต้องเพิ่ม `limit` ในนั้น (มีผลทั้งปุ่มใน UI และ CLI เพราะใช้ไฟล์เดียวกัน)

## หมายเหตุสภาพแวดล้อมเครื่องเจ้าของ
- **เจ้าของรันคำสั่งใน PowerShell** (prompt `PS C:\…>`) — ห้ามใส่คอมเมนต์ `:: …` ท้ายคำสั่งที่ให้เขาก๊อป (PowerShell ส่ง `::` เป็น argument / ตีความ `(…)` เป็น subexpression แล้วล้มทั้งบรรทัด) เขียนคำสั่งเปล่าๆ แล้วอธิบายนอก code block


---

## 🛒 เปิดใบขอซื้อ (PR) จากคิวของเว็บ dp (18 ก.ย. 2569)

เจ้าของสั่ง: *"AI ประเมินแล้วว่าสินค้า xxx ของขายแน่นอน ให้มี Feature ปุ่มกดเปิด PR อัตโนมัติใน Odoo"*

### สายงานเต็ม
```
เว็บ dp "🛒 เสนอซื้อ (AI)" → คนติ๊ก [กดครั้งที่ 1] → ตาราง pr_queue ของ dp
      → บอทแท็บ "🛒 PR รอเปิด" ดึงมาโชว์ → คนตรวจ [กดครั้งที่ 2] → purchase.request สถานะ draft
      → รายงานเลขที่ PR กลับเว็บ dp
```

### กฎเหล็กของ `odoo/pr_create.py` (เขียนไว้หัวไฟล์ด้วย — อย่าแก้ให้หย่อนลง)
1. **คนเป็นคนกดเสมอ** ไม่มีใครเรียกไฟล์นี้อัตโนมัติ (ไม่อยู่ใน `_dp_run_all` และจะไม่เอาเข้าไป)
2. **สร้างได้อย่างเดียว ไม่ approve** — ค่าคงที่ `FORBIDDEN` ระบุเมธอดที่ห้ามเรียก และ `tests/test_pr_create.py`
   grep ตัวไฟล์จริงเพื่อยืนยันว่าไม่มีชื่อพวกนั้นในโค้ด **ถ้าเพิ่มการ approve เข้าไป เทสต์จะแดงทันที — ตั้งใจให้เป็นแบบนั้น**
3. **ห้ามเดาชื่อฟิลด์** ใช้ `fields_get` + `default_get` ทุกครั้ง · ถ้าฟิลด์บังคับเติมไม่ได้ ต้อง **หยุดแล้วบอกชื่อฟิลด์**
4. **มีโหมดตรวจก่อน (dry-run)** และเป็นค่าเริ่มต้นของ checkbox ในหน้าจอ

### ข้อเท็จจริงที่ค้นได้แล้ว / ที่ยังต้องยืนยันกับระบบจริง
- `dp.code` = `product.product.ref_old_id` (SLC-MASTER-INV) · `dp.inv_id` = `default_code` — จับคู่ ref_old_id ก่อน แล้ว fallback
- ฟิลด์ "จำนวน" บน `product.request.line` ของ SLC คือ **`amount_required`** (เห็นจากข้อมูลจริงใน `tests/test_mock.py`)
  `QTY_FIELDS` ใน pr_create จึงเติมทุกชื่อที่มีจริงและไม่ readonly (`amount_required`, `product_qty`, …) — เจอเพราะเทสต์ ไม่ใช่เพราะเดาถูก
- ถ้า Odoo มี automation ดันใบไปพ้น draft เอง `create_pr()` จะติดหมายเหตุเตือนไว้ในผลลัพธ์ (ตัดสินจาก state ที่อ่านกลับ ไม่เชื่อค่าที่ method คืน — บทเรียนเดิมข้อ 3)

### ผลตรวจกับ Odoo จริง (19 ก.ย. 2569)
- **🔍 ตรวจโครงสร้าง รันแล้ว** — `describe()` เจอ `line_field = product_request_ids` เอง (ไม่ต้อง hardcode ตรงตามที่ออกแบบไว้)
  · หัวใบบังคับแค่ `name` (Request Reference) · บรรทัดไม่มีฟิลด์บังคับเลย — เบากว่าที่เผื่อไว้
- **dry-run รอบแรก (SLC, Nebulizer Mask Set, code=FM2-73-D07003-05, inv_id=IN000000283) → ล้มเหลว: "SLC — จับคู่สินค้าไม่ได้เลยสักรายการ"**
  แปลว่า `resolve_products()` หา `product.product` ที่ `ref_old_id=FM2-73-D07003-05` หรือ `default_code=IN000000283`
  ในบริษัท SLC (company_id=1) ไม่เจอเลยทั้งคู่ — **ยังไม่รู้สาเหตุแน่ชัด** (รูปแบบรหัสไม่ตรง / สินค้านี้ยังไม่ผูก `ref_old_id`
  ในบริษัทนี้ / `company_id` ของ product ไม่ใช่ 1 และไม่ใช่ False ก็ได้ — มีตัวอย่างคล้ายกันมาก่อนแล้วที่ Lumie/Aesthetic Answer
  คนละ `product.product` กันแม้ `default_code` เดียวกัน ดู "สินค้า" ด้านบน)
  **แก้ไปแล้ว (19 ก.ย.)**: เดิม error โชว์แค่ข้อความรวมๆ ไม่บอกรหัสที่ลอง — เพิ่ม `inv_id` เข้า `unmatched` list ใน
  `pr_create.py` + ใส่รหัสที่ลองแล้วทั้งคู่ (ref_old_id/default_code) ลงในข้อความ error โดยตรง + แก้ `ui/index.html`
  ให้โชว์รายละเอียด `unmatched` แม้ตอน `ok=false` (เดิมโชว์แค่ `b.error` ตัวเดียว ข้อมูลที่มีอยู่แล้วไม่ถูกเอามาแสดง)
  → **รอบหน้าที่เจ้าของกด dry-run ซ้ำ จะเห็นรหัสที่ลองแล้วตรงๆ ในป็อปอัป** ใช้เทียบกับ Odoo จริงได้เลยว่าปัญหาอยู่ตรงไหน
  (ทดสอบผ่าน `tests/test_pr_create.py` 27 ข้อ + `tests/ui_smoke_prq.py` 12 ข้อ แล้ว — ไม่กระทบ logic เดิม)
- **รอบที่สอง (19 ก.ย. เวลา 08:08) — เจ้าของกด "เปิดใบขอซื้อ (ร่าง)" แบบ**ไม่ติ๊ก dry-run**(สร้างจริงเลย ไม่ใช่ตรวจก่อน)**:
  จับคู่สินค้าผ่านคราวนี้ (ไม่มี "unmatched" ให้เห็นแล้ว — แสดงว่าปัญหารอบแรกอาจเป็นข้อมูลชั่วคราวหรือคนละสาเหตุ ยังไม่ชัวร์ 100%
  เพราะไม่ได้เทียบข้อมูล Odoo ตรงๆ) แต่ Odoo **ปฏิเสธตอน `create()`**: `purchase.request.create: assigned_to`
  — fields_get ไม่ได้บอกว่า `assigned_to` required (เลยไม่อยู่ใน `hdr_names` เดิม) แต่ Odoo ดันปฏิเสธ แปลว่าบังคับด้วย
  กลไกอื่นที่ fields_get มองไม่เห็น (onchange/constrain หรือ business logic ที่ custom ไว้)
  **สิ่งที่ยืนยันได้แล้ว**: create() ที่ throw exception ไม่ได้ทิ้งใบร่างค้างไว้ใน Odoo (Odoo rollback transaction เอง) —
  ปลอดภัย ไม่มีขยะตกค้าง และบอทก็รายงาน dp ว่า failed ถูกต้อง (ไม่ใช่ done ปลอม)
  **แก้ไปแล้ว (19 ก.ย.)**:
  1. เพิ่ม `assigned_to` เข้าไปในชุดฟิลด์ที่ `build_vals()` ขอ `default_get` จาก Odoo (เหมือน `requested_by`) — **ไม่ได้เดาค่า
     เอง** แค่ขอให้ Odoo บอก default ของมันมาเผื่อมี (เช่น current user) ถ้าฟิลด์นี้ไม่มีจริงในระบบ โค้ดกรองทิ้งเองอัตโนมัติ
  2. `odoo/rpc.py`: error message เดิมสั้นเกินไป (โชว์แค่ `assigned_to` เฉยๆ ไม่รู้ว่าพังเพราะอะไร) — เพิ่มการแนบ
     traceback ท้ายๆ จาก Odoo (`__debug`, มีเฉพาะตอน Odoo เปิด developer mode) ต่อท้ายข้อความ error เพื่อให้เห็นบรรทัด
     จริงที่พังโดยไม่ต้องขอให้เจ้าของเปิด dev mode เอง
  3. `ui/index.html`: เพิ่ม `white-space:pre-wrap` ให้กล่องผลลัพธ์ (`.res`) จะได้ขึ้นบรรทัดใหม่ถูกต้องเวลามี traceback หลายบรรทัด
  ทดสอบผ่านครบ (27+12+เทสต์เดิม `test_mock.py`) ยังไม่กระทบ logic
  → **ขั้นต่อไป: ให้เจ้าของติ๊ก "ตรวจก่อน (ไม่เขียนจริง)" แล้วกดใหม่ก่อน** (ยังไม่ต้องสร้างจริงจนกว่าจะเห็นว่า `assigned_to`
  มีค่าใน dry-run แล้ว) ถ้ายัง error อยู่ รอบนี้ข้อความจะยาวขึ้นมีบรรทัด traceback ให้เห็นด้วย ส่งภาพมาดูได้เลย

### เทสต์
```
python -m tests.test_pr_create      # 27 ข้อ — ไม่แตะ Odoo, ไม่แตะเน็ต
python tests\ui_smoke_prq.py        # 12 ข้อ — เสิร์ฟ ui/index.html จริง + API ปลอม + Playwright
python -m tests.test_mock           # ของเดิม ต้องยังผ่าน
```
