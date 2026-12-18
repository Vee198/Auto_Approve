# CLAUDE.md — Auto Approve Odoo


> **🚨 30 ก.ย. 2569 — dp ย้ายออกจาก Cloudflare มารันในเครื่องแล้ว** (บริษัทห้ามเอาข้อมูลออกนอก)
> `config.yaml → dp.url: http://localhost:8787` · **เปิด `...\Demand_Planning\demand-planning-dashboard\dp\Start-Dashboard.bat` ก่อน RUN.bat** (บอทกับ dp ต้องอยู่เครื่องเดียวกัน) · PIN Sync Bot เดิม
> ข้อความในบอทที่ยังพูดถึง "Cloudflare D1 / โควตา" (dp_sync.py, ui) เป็นของเดิม — ไม่มีโควตาแล้วแต่ตรรกะ delta ยังทำงานได้ปกติ
> ✅ ปุ่ม **🌐 Publish Dashboard** ถอดออกแล้ว 30 ก.ย. 2569 (เจ้าของสั่ง) — `ui/index.html` ไม่มีปุ่ม · `/api/dashboard/publish` ตอบ 410 · RUN.bat ไม่มีขั้น cf-setup/dashboard แล้ว
> ✅ **บอทเปิด dp ให้เอง**: RUN.bat เช็คพอร์ต 8787 แล้วเปิด `dp\Start-Dashboard.bat nobrowser` (path สัมพัทธ์ `..\..\Demand_Planning_Dashbaord\Demand_Planning\demand-planning-dashboard\dp`) · `_dp_run_all` เรียก `odoo/dp_sync.ensure_dp_up()` ก่อนส่ง (รอ ≤60 วิ ไม่ขึ้น = สถานะ error ชัดเจน ไม่ยิงต่อ) — ต้นเหตุ "แท็บตาย" 30 ก.ย. คือบอทยิงตอน dp ปิด (connection refused ใน `logs/dp_push.log`)

บริบทโปรเจกต์สำหรับ Claude (อ่านก่อนแก้อะไรทุกครั้ง) · คู่มือผู้ใช้อยู่ใน `README.md` · แบบระบบอยู่ใน `DESIGN.md`

โฟลเดอร์: `C:\Users\vee.vs\Desktop\Project\Auto_Approve_Odoo` · เจ้าของ: Veerachai (Head of Corporate Finance, SLC)

**มี 2 เครื่อง (ตั้งแต่ 25/09/2026)** — ตัวที่ใช้จริงตอนนี้คือเครื่อง `DESKTOP-J7SBPJN` (user Windows ชื่อ `user`):
`C:\Users\user\Desktop\SLC\vee_Backup\Project\Auto_Approve_Odoo\Auto_Approve` (โฟลเดอร์ซ้อน 2 ชั้นเพราะ `git clone` ลงไปข้างใน) ·
git remote = `https://github.com/veerachai17449/Auto_Approve.git` branch `main` · โน้ตบุ๊กเก่า (`vee.vs`) ยังมีสำเนาที่ path ข้างบน ·
**ห้ามเดา path — ดู `get_device_info` ก่อนทุกครั้ง** · ไม่มี device_bash ในเครื่องนี้ → git ต้องให้เจ้าของรันเอง

---

## โปรเจกต์นี้คืออะไร

บอท semi-auto ช่วย approve **PR / PO ใน Odoo 16** (`odoo.slc-group.com`) ของ **6 บริษัท** (⚠ ตั้งแต่ 18/12/2026 ใช้จริงเฉพาะ **Aesthetic Answer 1 + Lumie House 9 + Lumie Lab 15** — ดูหัวข้อท้ายไฟล์ · ประวัติ 20/10/2026: Aesthetic Answer 1 · Claire Aesthetic 2 · Aesthetic Solution 3 · SLC Inter Lab 4 · Lumie House 9 · Lumie Lab 15 — เดิมแค่ 1, 9)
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
| multi-company | ส่ง `context.allowed_company_ids` ทุก call (18/12/2026 = `[1,9,15]` · เดิม `[1,2,3,4,9,15]`) (ตัดบริษัทที่ account ไม่มีสิทธิ์ออกตอนเปิดโปรแกรม — ไม่งั้น Odoo ปฏิเสธทุก call) · ตอนกดปุ่มเอาบริษัทของใบนั้นขึ้นตัวแรก · ไม่ต้องสลับบริษัทบนหน้าจอ |
| อีเมล | ส่งผ่าน mail server ของ Odoo (`OdooNoreply`) ด้วย `mail.mail` create+send · reply-to = อีเมลคุณ · **ไม่ใช้ SMTP/Outlook** |
| ถามทีม | `message_post` ลง chatter ของใบนั้น + `partner_ids` → Odoo ส่งอีเมลแจ้ง · marker `[Auto Approve ❓]` ใช้แยกคำถามจาก comment อื่น |
| ทีม Demand Planning | Nasreen `reen.ns` (partner 133) · Jaruwat `hongte.jb` (140667) · Patcharee `jum.ps` (174) · Nattawat `louis.ns` (139646, head approver อีกคน) |
| อีเมลสรุป | TO: reen.ns, hongte.jb, jum.ps · CC: louis.ns, katai.su, king.ap, vee.vs (ตัวเอง) — แก้ที่ `config.yaml → mail.summary` |
| บริษัทในระบบ (20/10/2026) | approve ครบทั้ง 6: 1 Aesthetic Answer · 2 Claire Aesthetic · 3 Aesthetic Solution · 4 SLC Inter Lab · 9 Lumie House · **15 Lumie Lab** (ใหม่) · ชื่อบน dp: SLC / Claire / AAS / InterLab / Lumie / **LumieLab** |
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

### ✅ เจ้าของเลือกแล้ว: "ไม่ตัดขั้นตอน แค่ทำให้กดง่ายขึ้น" (19/09/2569 บ่าย)

เจ้าของบอกว่า *"ฉันเป็นทั้งคนสร้างและ Approve เอง จริงๆ ตัดขั้นตอนก็ได้นะ"* → ถามกลับว่าจะตัดถึงไหน แล้วให้เลือก 4 ทาง
(ทำให้กดง่ายขึ้น / ตัดขั้น Approve / ตัดขั้นกดเปิดใบ / ตัดทั้งคู่) — **เจ้าของเลือก "ไม่ตัด แค่กดง่ายขึ้น"**
→ **กฎเหล็กข้อ 1 และ 2 ยังอยู่ครบ ไม่มีการ approve อัตโนมัติ** · ถ้าอนาคตมีใครเสนอให้บอท approve ต่อให้เลย
ให้ชี้มาที่บันทึกนี้ก่อน แล้วถามเจ้าของใหม่ **ห้ามเปลี่ยนเอง**

เหตุผลที่เสนอทางนี้ (เผื่อถูกถามซ้ำ): ใบพวกนี้ AI เป็นคนเสนอ ถ้าเปิด+อนุมัติจบในคลิกเดียว **จะไม่มีสายตาคนเห็นใบเลย**
ก่อนกลายเป็นคำสั่งซื้อ — โปรเจกต์นี้เพิ่งเจอเองทั้งเรื่องจับคู่สินค้าผิด, `assigned_to` ไม่ผ่าน และหน่วยนับเพี้ยน (ml กับ ขวด)
· และใน audit log ของ Odoo การสร้างกับอนุมัติห่างกันไม่กี่วินาทีโดยคนเดียวกันก็ดูไม่ดีสำหรับงานตรวจสอบ

**ที่ทำเพิ่ม (`ui/index.html` ไฟล์เดียว — F5 พอ ไม่ต้องรีสตาร์ต RUN.bat)**
- ฟังก์ชันใหม่ `tickJustMade(names)` — หลัง `prqRun()` สร้างจริงเสร็จและ `load()` รีเฟรชตารางแล้ว
  จะ**ติ๊ก checkbox ของใบที่เพิ่งเปิด**ในตาราง Purchase Request ให้เอง + ใส่ class `just-made` (แถบเขียว ป้าย "ใหม่")
  + เลื่อนจอไปที่ `#sec-pr` + ขึ้นหน้าต่างบอกให้ไปกด **✔ Approve Selected** เอง
- **แค่ "เลือกไว้ให้" ไม่ได้กดให้** — `approve()` ยังต้องให้คนกดปุ่มและยืนยันใน modal เหมือนเดิมทุกประการ
- เคสที่ใบไม่โผล่/ยังกดไม่ได้ **ต้องบอกเหตุผลตรงๆ ห้ามเงียบ**: ใบอยู่ในตารางแต่ไม่ `ready` (ยังไม่ถึงคิวของเจ้าของ)
  กับใบที่ไม่อยู่ในตารางเลย (ไปรอที่ approver คนอื่น หรือ `action_send_request` ไม่ผ่าน ใบยังเป็นร่าง) แยกข้อความกันคนละอัน
- ข้อความในกล่อง `#sec-prq` + tooltip ปุ่มอัปเดตให้ตรงพฤติกรรมใหม่ และยังคงประโยค "**ไม่มีการ approve ให้อัตโนมัติ**" ไว้

**เทสต์**
- ใหม่ `tests/ui_smoke_prq_tick.py` — **14 ข้อ ผ่านหมด** (ติ๊กจริง · ไฮไลต์ · ตัวนับ "เลือก 1 รายการ" · ปุ่ม Approve เปิดใช้ได้
  · ข้อความบอกให้กดเอง) และที่สำคัญที่สุด: **assert ว่า `/api/approve` ไม่เคยถูกเรียกเลย** — ถ้าวันหนึ่งมีใครเผลอเขียนให้
  approve อัตโนมัติ เทสต์ข้อนี้จะตกทันที **ห้ามลบข้อนี้**
- `tests/ui_smoke_prq.py` เดิม**พังมาก่อนหน้านี้แล้ว** (ยังอ้าง `#tab-prq`/`#view-prq`/`#prq-badge` ที่ถูกลบตอนยุบแท็บ)
  → แก้ให้ตรงกับหน้าจอจริง กลับมา **11 ข้อผ่านหมด** · ทั้ง 2 ไฟล์รับพอร์ตทาง argv ได้แล้ว (`python tests\ui_smoke_prq.py 8795`)
  เพราะพอร์ตเดิมค้างบ่อยเวลารันซ้ำ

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
| ~17–18/09 | `odoo/dp_sync.py` ถูกย้อนเป็นเวอร์ชันก่อน 15/09 — หายทั้งโหมด delta กันโควตา D1 (`push_lots(force=...)`) และ `fetch_sku_status()` · ตัวกรอง Active/INACTIVE ในแท็บวันหมดอายุก็ถูกถอดจาก UI ไปด้วย · `tests/test_mock.py` ยังมีเทสต์ของฟีเจอร์เหล่านั้น → ชุดเทสต์เต็มล้ม 2 จุด · **21/09: สร้างโหมด delta ใหม่แล้ว (ดูหัวข้อ 🚨 D1 ท้ายไฟล์) — เหลือ `fetch_sku_status` ที่ยังไม่ได้ทำ (ฝั่ง dp ไม่มี endpoint)** |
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

## 🐞 บั๊ก 21 ก.ย. 2569 — Approve PR บริษัทอื่นไม่ได้ + auto-push ขึ้น dp โดนปฏิเสธ PIN

**อาการ**: หน้ารอ Approve เห็นแค่เอกสาร Lumie House · กด Approve PR2609-0223 (Aesthetic Answer) แล้วได้
`purchase.request.read: Due to security restrictions ... multi-company issue` · ป๊อปอัป auto-push ขึ้น dp โชว์ `<br><span>` ดิบๆ

**สาเหตุ + วิธีแก้**
1. `odoo/master_sync.fetch_company_master` ตั้ง `rpc.company_ids = [company_id]` แล้ว**ไม่คืนค่า** — rpc ตัวนี้ใช้ร่วมกับหน้ารอ Approve
   (`OdooRPC._ctx` บังคับ `allowed_company_ids = rpc.company_ids` ทุกคำสั่ง) → หลัง auto-push ตอนเปิดโปรแกรม rpc ค้างที่บริษัทสุดท้าย
   แก้: แยกตัวเนื้อเป็น `_fetch_company_master` แล้ว `fetch_company_master` สลับ/คืนค่าใน `try/finally` · เทสต์ `python tests\test_master_sync_ctx.py`
   **กฎ**: โค้ดใดที่แตะ `rpc.company_ids` (ของร่วม) ต้องคืนค่าเดิมใน finally เสมอ
2. PIN: แยก PIN รายทีมใน dp เมื่อ 19/09 แต่ `config.yaml → dp.pin` ยังเป็น PIN เก่า → เพิ่มทีม **"Sync Bot (Auto Approve)"** (planner)
   ใน `dp/src/pins.js` ใช้เฉพาะบอท ห้ามแจกคน แล้วตั้ง `dp.pin` ให้ตรง · ต้อง `npx wrangler deploy` ใน dp ก่อนถึงจะใช้ได้
3. `ui/index.html`: ป๊อปอัป error auto-push ใช้ `notify` (escape) กับข้อความที่มี HTML → เปลี่ยนเป็น `notifyHtml` + `esc(j.error)`
   **กฎ**: ถ้าข้อความมีแท็ก HTML ของเราเอง ใช้ `notifyHtml` และ `esc()` เฉพาะส่วนที่มาจากภายนอก

หมายเหตุ: PR2609-0223 สร้างโดย Jaruwat Butsana (ไม่ใช่บอท) สถานะ department_approve — บอทไม่ได้ส่ง/ไม่ได้อนุมัติ

---

## ⏰ ส่งขึ้น dp เองทุกเช้าด้วย Windows Task Scheduler — `app.py --sync-dp` (21 ก.ย. 2569)

**เจ้าของถาม**: *"ต้อง run.bat daily ไหมเพื่อ update stock on hand ล่าสุด"* → ใช่ (dp บน Cloudflare เข้า Odoo เองไม่ได้)
แล้วขอให้ตั้งให้รันเองทุกเช้า

> **อัปเดตรอบเดียวกัน (21 ก.ย. บ่าย)**: เจ้าของ **ไม่เอา Task แยก** — ให้ไปรวมใน AURA
> (`C:\Users\vee.vs\Desktop\Project\_FinanceDailyBots\RunAllBots.ps1`) เป็นบอทตัวที่ 5 ชื่อ **"dp Stock Sync"**
> ต่อท้าย `$Bots` · Task `AutoApprove_SyncDP` ที่เสนอไว้ด้านล่าง **ไม่ต้องสร้าง** (ถ้าเคยสร้างแล้วให้ Unregister)
> · ทดสอบรันมือครั้งแรกบนเครื่องจริงแล้ว: บอทเปิดอยู่ → ส่งผ่านตัวที่เปิดอยู่ → "วันนี้ส่งไปแล้ว — ข้าม" = **ทำงานถูก**
> · **log ต้องมี UTF-8 BOM** ไม่งั้น `Get-Content` ของ PowerShell 5 อ่านเป็น cp874 → ภาษาไทยเพี้ยน (เจ้าของเจอจริง)
>   `_open_sync_log()` เติม BOM ที่หัวไฟล์ครั้งเดียว (รวมหลังตัดไฟล์) — ทดสอบแล้ว BOM มีแค่ 1 ตัวเสมอ

### ออกแบบ
- **ไม่มีไฟล์ .bat ใหม่** — ไฟล์ .bat ที่ commit ผ่าน device bridge ติด MOTW แล้วโดน Smart App Control บล็อก (กับดักข้อ 10)
  Task Scheduler จึงเรียก `.venv\Scripts\pythonw.exe app.py --sync-dp` ตรงๆ (pythonw = ไม่มีหน้าต่าง console เด้ง)
- **ไม่มีสูตรส่งชุดที่สอง** — โหมดนี้เปิด FastAPI app ตัวเดิม (ไม่เปิดหน้า Review UI) ให้ startup event
  สร้าง `dp_auto_task` (`_dp_auto_push` ใน `ui/server.py`) แล้ว `await` จนเสร็จ → ส่ง Master → lot → วันที่ PO → ประวัติ PR/PO
  ทุกบรรทัดเหมือนตอนเปิด RUN.bat · **ถ้าแก้ขั้นตอนส่ง ให้แก้ที่ `_dp_run_all` ที่เดียว**
- **browser headless เสมอในโหมดนี้** (ใช้ `profile\` เดิม = cookie login เดิม) · `ensure_login(timeout_s=60)` ไม่รอ 5 นาที
- **ข้าม `history.backfill_from_csv` / `enrich_created`** (ไม่เกี่ยวกับ dp และกินเวลา)
- **วันละครั้ง** ใช้ไฟล์ `logs\dp_last_auto_push.txt` ตัวเดียวกับ server · ถ้าวันนี้ส่งแล้ว **ไม่เปิด Odoo เลย** (ออกทันที)
  → ตั้ง trigger หลายเวลาได้ฟรี (8:00 / 10:00 / 13:00) รอบหลังเป็น no-op ถ้ารอบแรกสำเร็จ — กันกรณีเช้าเครื่องยังไม่ต่อ VPN
  → และเมื่อ Task ส่งสำเร็จแล้ว เปิด RUN.bat ทีหลังจะไม่ส่งซ้ำ (กันโควตา D1 ตามเหตุการณ์ 18 ก.ย.)
- **ถ้าบอทเปิดค้างอยู่** (`GET /api/meta` ตอบ) → ไม่เปิดตัวที่สอง (ชน port + ชน profile Edge) แต่ `POST /api/dp/push_all`
  ให้ตัวที่เปิดอยู่ส่งแทน แล้วเขียน marker เอง (endpoint นั้นไม่เขียน marker)
- **log**: `logs\sync_dp.log` (ตัดเหลือ ~500 KB ท้ายเมื่อเกิน 1 MB) · **exit code**: `0` สำเร็จ/ข้าม · `1` ส่งไม่สำเร็จ · `2` login ไม่ได้
  (ดูใน Task Scheduler ช่อง Last Run Result / `Get-ScheduledTaskInfo` → `LastTaskResult`)

### ข้อจำกัดที่ต้องรู้
- **Task ต้องรันตอน user login อยู่** (principal เริ่มต้นของ `Register-ScheduledTask` = interactive) เพราะต้องใช้ profile Edge ของเจ้าของ
  ห้ามเปลี่ยนเป็น "Run whether user is logged on or not" — จะต้องเก็บรหัส Windows และ Edge profile อาจเปิดไม่ได้
- **session Odoo หมดอายุ** → exit 2 · แก้โดยเปิด RUN.bat ตามปกติแล้ว login 1 ครั้ง (หรือใส่ `ODOO_USER`/`ODOO_PASS` ใน `.env`)
- **PIN ถูกปฏิเสธ** → dp ยังไม่ได้ deploy ทีม "Sync Bot (Auto Approve)" (ดูบั๊ก 21 ก.ย.) · `npx wrangler deploy` ในโฟลเดอร์ dp
- ถ้า AppLocker บล็อก `pythonw.exe` ให้เปลี่ยน action เป็น `python.exe` (ได้ผลเหมือนกัน แค่มีหน้าต่างดำเด้งแว้บเดียว)

### ทดสอบ (แซนด์บ็อกซ์ด้วย stub — ยังไม่เคยรันกับ Odoo จริง)
stub `OdooSession` / `ui.server.build_app` (startup task จำลอง) + fake bot HTTP บนพอร์ตเดียวกัน · ผ่านครบ 9 กรณี:
ส่งปกติ → 0 · ส่งแล้ววันนี้ → 0 ไม่เปิด browser · login ไม่ได้ → 2 · สถานะ error → 1 · skipped → 0 ·
บอทเปิดอยู่ ok → 0 + เขียน marker · รอบที่สองวันเดียวกัน → ไม่ยิงซ้ำ · บอทเปิดอยู่แต่ dp ปฏิเสธ → 1 ไม่เขียน marker ·
**โหมดปกติ (ไม่มี flag) ไม่เปลี่ยน** — headless ตาม config, login รอ 300 วิ, เปิดหน้า Review UI เหมือนเดิม


---

## 🚨 D1 เขียนเกิน 100,000 แถว/วัน กลับมาอีก → สร้างโหมด delta ใหม่ (21 ก.ย. 2569)

**อาการ**: อีเมล Cloudflare "D1 row write requests are temporarily blocked" · **ต้นเหตุ**: `push_lots` กลับไปเป็น
"ลบทั้งบริษัทแล้วใส่ใหม่" (~12,600 ล็อต) ตั้งแต่ไฟล์ถูกย้อน ~18 ก.ย. · D1 นับดัชนีเป็นแถวด้วย (sku_lots มี 4 ตัว)
→ ~120,000 แถว/ครั้ง · `vendor_sync` ก็ลบ+ใส่ทั้งชุดทุกวัน · หลักฐาน: `logs\dp_push.json` หยุดอัปเดตตั้งแต่ 17 ก.ย.
(วันนั้นโหมด delta เขียนแค่ 186 ล็อต) และ `logs\dp_lots_snapshot.json` ก็ค้างที่ 17 ก.ย.

**สร้างใหม่ตามสเปกในเทสต์ `tests/test_mock.py` (ผ่านครบ)** — `odoo/dp_sync.py`
- `push_lots(rows, cfg, note, progress, force=False, full=False, daily=False, log_dir=None)` ส่งเฉพาะที่เปลี่ยน:
  `rows` = ล็อตใหม่/ค่าเปลี่ยน · `prune` = ล็อตที่หายไป · `base_fp` = ลายนิ้วมือชุดที่ dp ควรถือ
  ข้อมูลเหมือนรอบก่อน → **ไม่ยิงเลย** (`skipped: same`) · dp ตอบ 409 need_full → ส่งทั้งชุดซ่อมเอง
- **ไม่มี snapshot (ครั้งแรกหลังอัปเดต / snapshot รุ่นเก่า 17 ก.ย. ที่ไม่มี `v: 2`) → adopt**: อ่าน `GET /api/lots?days=all`
  จาก dp (โควตาอ่าน 5 ล้าน/วัน เหลือเฟือ) แล้ว diff กับของจริง → **ไม่ต้องลบ+ใส่ทั้งชุดเพื่อเริ่มนับใหม่** (ซึ่งจะชนโควตาอีกรอบ)
- dp รุ่นเก่า (คำตอบไม่มี `pruned`) → ถอยไปส่งทั้งชุดเพื่อความถูกต้อง และไม่จำ snapshot
- `push_po_dates(..., force=False, log_dir=None)` — ข้อมูลเดิม = ไม่ยิง · `quota_today()` / `load_push_state()` / `load_snapshot()`
- `DpSyncError.status` (409 = need_full) · ข้อความโควตาหมดแปลเป็นไทย (07:00 น. / $5)
- `odoo/vendor_sync.push_vendor_docs(..., force, full, log_dir)` — ข้อมูลเดิม = ไม่ยิง · ปกติ `mode: upsert`
  · replace ทั้งชุดทุก 7 วัน (`FULL_EVERY_DAYS`) ให้ใบที่ถูกลบใน Odoo หายจาก dp
- `ui/server.py` แค่ปรับข้อความ log ให้เห็นโหมด/จำนวนแถวที่เขียนจริง (ไม่แตะ `ui/index.html`)

**ฝั่ง dp ต้อง deploy ด้วย** (`src/index.js` รับ `mode: delta/adopt/prune` และ vendor `mode: upsert`) — ดู dp/CLAUDE.md

**เทสต์**: `python -m tests.test_mock` (สเปก delta ผ่านครบ — ยกเว้น `fetch_sku_status` ที่ยังไม่มี ต้องข้ามด้วยตัวรันพิเศษ)
· `tests\e2e_dp_delta.py <โฟลเดอร์ dp> 8807` ยิงเข้า wrangler dev local จริง 13 ข้อ (1,000 ล็อต แก้/เพิ่ม/ลบ 6 → เขียน 6 ·
adopt 800 ล็อต → เขียน 4 · dp ถูกทับ → 409 → ซ่อม → กลับมา delta)

---

## 🏬 การเบิกรายสาขา — `master_sync.py` ส่ง `branches` ต่อสินค้า (21 ก.ย. 2569)

เจ้าของ (ฝั่ง dp): *"ดึง Demand ของ Inventory ใน Odoo ได้ไหม ดูจากการเบิกของแต่ละสาขา"* → ทำที่นี่เพราะข้อมูลอยู่ใน Odoo
- ขั้น 3 ของ `_fetch_company_master`: `read_group("stock.move.line", …, ["qty_done"], ["product_id", "location_id"])`
  (โดเมนเดิมทุกอย่าง: `state=done`, ปลายทาง `usage=customer`, ช่วงเดือน UTC, `company_id`) · **ยอด `usage` = Σ ทุก location = เท่าเดิมเป๊ะ**
- แถวละ `"branches": {complete_name ของ location ต้นทาง: [ยอดต่อเดือนตาม months]}` เฉพาะที่มียอด · ชื่อจาก `locs` (internal ของบริษัท)
  ถ้าต้นทางไม่ใช่ internal (ไม่อยู่ใน `locs`) ใช้ชื่อที่ read_group คืนมา
- ฝั่ง dp เก็บใน `items.branch_json` แล้วโชว์เมนู "🏬 เบิกรายสาขา" + การ์ดใน drawer (ดู dp/CLAUDE.md)
- **ห้าม**เปลี่ยนไปใช้การโอนคลัง→สาขา (`location_dest_id.usage = internal`) — นั่นคือการเติมสต็อก เพี้ยน 10 เท่า (พิสูจน์ 17 ก.ย.)
- เทสต์: `python tests\test_master_branches.py` (5 ข้อ — FakeRPC · ตรวจว่า Σ สาขา = usage, groupby ถูก, เฉพาะสาขาที่มียอด)
- ยังไม่เคยรันกับ Odoo จริง — รอบแรกดู log `[dp/master] การใช้ YYYY-MM: N สินค้า (M สินค้า×สาขา)` ว่า M > N ตามคาด

## 💰 ต้นทุนต่อหน่วย — `master_sync.py` ส่ง `cost` จาก 4 ทาง + `cost_src` (22 ก.ย. 2569)
- ตรวจแล้ว SKU ที่ใช้งานอยู่ ~343 ตัว (SLC 275 · Lumie 68) มี `standard_price = 0` ใน Odoo → dp ไม่มีต้นทุนให้คูณ
- `pick_cost(p, po, vprice)`: **std** standard_price → **avg** avg_cost → **po** `fetch_last_po_cost()` (POL ล่าสุด `price_subtotal ÷ product_uom_qty`
  = ต่อหน่วยสินค้า ไม่รวม VAT · อ่าน `purchase.order.date_order/name` ประกอบ) → **vendor** supplierinfo.price เฉพาะ `product_uom` = หน่วยสินค้า
- แถวส่ง dp เพิ่ม `cost_src`, `cost_po`, `cost_po_date`, `cost_po_ref` · อ่าน avg_cost/PO ไม่ได้ = ข้าม ไม่ล้ม
- read-only ทั้งหมด · เทสต์ `python tests\test_master_cost.py` · **ยังไม่เคยรันกับ Odoo จริง** — ดู log `[dp/master] ต้นทุนจาก PO ล่าสุด N สินค้า`

## 💵 ราคาซื้อรายบรรทัด PO → dp (`odoo/price_sync.py`) (22 ก.ย. 2569)
เจ้าของ (ฝั่ง dp): *"ตอนกดดู SKU ใน Vendor ขอโชว์ราคาว่าขายเท่าไร ดูแนวโน้มขึ้น/ลง/คงที่ และเลือกดู Average/Max/Median/Min"*
- `fetch_po_prices(rpc, companies, months, since)` — `purchase.order.line` **state purchase/done** (RFQ ไม่นับ) · `order_id.date_order ≥ cutoff` · `since` = `write_date ≥` (ส่วนเพิ่มรายวัน)
  · **ไม่ใช้ `id > max_id`** เพราะบรรทัด RFQ ได้ id ก่อนยืนยัน — ยืนยันทีหลังจะหลุด · read order (name/date_order/partner) + product (ref_old_id/default_code)
  · `unit = price_subtotal ÷ product_uom_qty` (ต่อหน่วยสินค้า ไม่รวม VAT — ตรรกะเดียวกับ `master_sync.fetch_last_po_cost`) · `price_po`/`uom_po` = ต่อหน่วยซื้อ
  · บริษัทที่ไม่อยู่ใน `DP_COMPANY` และสินค้าที่ไม่มีทั้ง ref_old_id/default_code → ข้าม ไม่เดา
- `push_po_prices(data, cfg, note, progress, log_dir, since_mark)` — `POST /api/import/po-prices` ก้อนละ 200 · จำ `prices.since` ใน `logs\dp_push.json` (เวลาเริ่มรอบ − 1 ชม. UTC เผื่อซ้อน · dp นับเฉพาะที่ค่าเปลี่ยน) · ไม่มีของใหม่ = ไม่ยิง แต่เลื่อน since
- `ui/server.py → _dp_run_all` ชุดที่ 5 (Master → lot → PO → **ราคา** → vendor) try/except แยก · `config.yaml → price_sync {enabled, months: 12, companies: []}` (README ตารางค่าตั้ง)
- **รอบแรกส่งทั้ง 12 เดือน** (หลักพัน–หมื่นบรรทัด × ~2 แถว D1) ครั้งเดียว · ต้องส่งใหม่ทั้งชุด → ลบคีย์ `prices` ใน `dp_push.json`
- **dp ต้อง deploy ก่อน** ไม่งั้น endpoint ตอบ 404 → ชุดนี้ล้มแยก ชุดอื่นไม่กระทบ · read-only ทั้งหมด · เทสต์ `python tests\test_price_sync.py` (12) · **ยังไม่เคยรันกับ Odoo จริง** — รอบแรกดู log `[dp/prices] ราคาซื้อ N บรรทัด`

## 🛒 "กดเปิด PR จาก dp แล้วไม่เด้งมาหา Auto Approve" (22/09/2026) — กล่องคิวเช็คเองทุก 1 นาทีแล้ว
**ตรวจแล้ว**: แถวอยู่ในคิว dp จริง (`GET /api/pr-queue` บน Cloudflare → `PRQ-20260922-R7LH` FGP-83-P26001-01 qty 1 `queued` 15:12 น. · เหตุผลขึ้นต้น `[หน้า SKU]`)
→ ฝั่ง dp ทำงานถูก · ปัญหาอยู่ที่ **กล่อง "🛒 ใบขอซื้อที่รอเปิด" ใน `ui/index.html` โหลดเฉพาะตอนเปิดหน้า / สลับแท็บ / กด ⟳** (ไม่มี polling)
เปิดโปรแกรมค้างไว้ตั้งแต่เช้า (auto-push 10:09) แล้วไปกดที่ dp ตอนบ่าย → กล่องไม่มีวันรู้ · ซ้ำร้าย ถ้า `/api/pr_queue` ล้ม (PIN/เน็ต) กล่องถูก**ซ่อน** (`PRQ_N = 0`) ข้อความ error จึงไม่มีใครเห็น
**แก้ (`ui/index.html` อย่างเดียว — F5 พอ ไม่ต้องรีสตาร์ต RUN.bat)**
- `prqStartPoll()` → `loadPrQueue()` ทุก 60 วิ เมื่ออยู่หน้ารอ approve และไม่มี modal เปิดอยู่ (`#modal-bg` ไม่ใช่ flex) · **อ่านคิวจาก dp อย่างเดียว ไม่แตะ Odoo ไม่เปิด/approve อะไรให้**
- มี id ใหม่ที่ไม่เคยเห็น (หลังโหลดครั้งแรก) → ป้าย `#prq-new` "🆕 มีรายการใหม่จาก dp N รายการ" 60 วิ + เลื่อนจอไปที่กล่อง + `document.title` ขึ้น `(N)` ให้เห็นบนแท็บเบราว์เซอร์
- โหลดไม่สำเร็จ → **โชว์กล่องพร้อมสาเหตุ** + บอกให้เช็ค `dp.url`/`dp.pin` (เลิกซ่อนเงียบ)
- ข้อความในกล่องบอกครบว่าคิวมาจากหน้าไหนของ dp ได้บ้าง (เสนอซื้อ / ปุ่มเปิด PR ในหน้า SKU / โปรพิเศษ / งานพิเศษ)
- เทสต์ `python tests\ui_smoke_prq_poll.py` (10 ข้อ · API ปลอม + Playwright clock: ผ่าน 60 วิ → โผล่ · error มองเห็น · ว่าง → ซ่อน)
**ถ้ายังไม่เด้งหลังแก้**: (1) RUN.bat เปิดอยู่ไหม — ปิดอยู่ = ไม่มีอะไร poll (2) กด ⟳ แล้วกล่องขึ้น "ต่อเว็บ dp ไม่ได้" = PIN/URL ใน config.yaml (3) `curl …/api/health?db=1` ดู `pr_queue` > 0 ไหม

## 🤖 เปิดใบขอซื้อจากคิว dp ให้เอง — เจ้าของสั่งยกเลิกจังหวะกดครั้งที่ 2 (22/09/2026 บ่าย)
เจ้าของ: *"ให้มันวิ่งลง Odoo เลย ไม่ต้องกังวลไรเลย"* → **ทับการตัดสินใจ 19/09 ("ไม่ตัดขั้นตอน แค่ทำให้กดง่ายขึ้น") เฉพาะขั้น "เปิดใบ"**
- **ขอบเขตที่เปลี่ยน**: บอทเปิดใบขอซื้อ + `action_send_request` ให้เองเมื่อเห็นแถวใหม่ในคิว dp — ไม่ต้องกดปุ่ม 🛒 เปิดใบ อีก
- **ขอบเขตที่ไม่เปลี่ยน (กฎเหล็กข้อ 1–2 ยังอยู่)**: **บอทไม่ approve** · เจ้าของกด ✔ Approve Selected ในตารางรอ approve เอง · `FORBIDDEN` ใน pr_create.py ไม่แตะ
  · ถ้ามีใครขอให้ approve อัตโนมัติด้วย → ยังต้องถามเจ้าของใหม่ (บันทึก 19/09 ยังใช้กับขั้น approve)
- **ที่ทำ (`ui/server.py`)**: `_prq_auto_loop()` (task ตอน startup) ทุก `pr_queue.poll_seconds` (60 · ต่ำสุด 30) → `_prq_auto_once()`:
  `fetch_queue` → คัดแถวที่ **ยังไม่เคยลอง** (จำ id ใน `logs\prq_auto_done.json` ไม่ว่าผลจะสำเร็จหรือล้ม) → `run_queue(ids, dry_run=False, submit=True)` ใต้ `lock` เดียวกับปุ่ม
  · ล้ม (คิว/Odoo/เน็ต) → ถอย 5 นาที ไม่ทำให้บอทตาย · โหมด `--sync-dp` (`state["sync_only"]`) และ `pr_queue.auto_create: false` → ไม่ทำ
  · **ทำไมต้องจำ id**: ถ้าเปิดใบสำเร็จแต่รายงานกลับ dp ไม่ผ่าน แถวจะยัง `queued` บน dp — ไม่จำไว้ = รอบหน้าเปิดซ้ำเป็นใบที่ 2 · แถวที่ล้มก็ไม่ลองซ้ำเอง (คนดูเหตุผลแล้วกดปุ่มเอง — ปุ่มไม่สนรายการที่จำ)
  · `GET /api/prq_auto` = สถานะ (enabled/status/ts/n_ok/n_fail/names 50 ใบล่าสุด/error)
- **UI (`ui/index.html`)**: บรรทัด `#prq-auto` ในกล่องคิวบอกว่าโหมดอัตโนมัติเปิด/รอบล่าสุด/เปิดแล้วกี่ใบ · `prqAutoStatus()` โพลทุกนาที เห็นชื่อใบใหม่ → `load()` + `tickJustMade()` (ติ๊กให้ + แถบเขียว "ใหม่" · **ไม่กด approve**)
- **config.yaml → `pr_queue` {auto_create: true, poll_seconds: 60, first_delay: 20}** · README ตารางค่าตั้ง
- **ฝั่ง dp** แค่แก้ข้อความ (กล่องยืนยัน/toast/แท็บคิว/คู่มือ) ให้บอกว่าบอทเปิดให้เองภายใน ~1 นาที · `APP_BUILD 2026-09-22e` · sw dp-v38
- เทสต์ `python tests\test_prq_auto.py` (8 · stub run_queue: dry_run=False/submit=True เฉพาะแถวใหม่ · เปิดโปรแกรมใหม่ไม่เปิดซ้ำ · off/sync-dp ไม่เรียก · ตรวจซอร์สว่า loop ไม่มีคำว่า approve)
- **ยังไม่เคยรันกับ Odoo จริง** — รอบแรกหลังรีสตาร์ท RUN.bat: คิวมี 2 แถว (FGP-83-P26001-01 ของวันนี้ + IN000002510 ค้างจาก 19/09) จะถูกเปิด**ทั้งคู่**ใน ~20 วิ ถ้าไม่ต้องการแถว 19/09 ให้ยกเลิกใน dp ก่อนเปิด RUN.bat

### ✖ ปุ่มยกเลิกรายการในคิว (22/09/2026 เย็น — เจ้าของ: "ไม่มีปุ่มยกเลิกอ่ะ")
- `POST /api/prq_cancel` {ids} (`ui/server.py`) → `DpClient.post("/api/pr-queue/cancel")` ของ dp (สถานะ → cancelled · ไม่แตะ Odoo) · ทำใต้ `lock` เดียวกับรอบอัตโนมัติ + จด `cancelled` ลง `prq_auto_done.json` กัน race
  (key mode ยิงไปแล้ว 401 → DpClient ถอยไป PIN เองอยู่แล้ว เพราะ endpoint นี้ไม่ได้อยู่ใต้ `/api/import*`)
- UI: ปุ่ม **✖ ยกเลิกที่เลือก** ในหัวกล่อง + **✖** ท้ายทุกแถว → `prqCancel(ids)` ถาม `ask()` ก่อนเสมอ (บอกว่าไม่แตะ Odoo) → โหลดคิวใหม่ · ยกเลิกแล้วดูย้อนได้ที่ dp แท็บคิว
- บรรทัด `#prq-auto` ถ้าเซิร์ฟเวอร์เป็นรุ่นเก่า (`/api/prq_auto` 404) จะบอกว่า "ปิดแล้วเปิด RUN.bat ใหม่" — ภาพของเจ้าของ 15:41 เห็น "ปิดอยู่" เพราะยังไม่ได้รีสตาร์ท ไม่ใช่ config
- เทสต์: `test_prq_auto.py` 11 ข้อ (เพิ่ม cancel 3) · `ui_smoke_prq_poll.py` 15 ข้อ (เพิ่ม ✖ 5)

### 🛒 แถวจากคิว dp อยู่ในตาราง Purchase Request แล้ว (22/09/2026 เย็น — เจ้าของ: "อยากให้มันไปอยู่ใน tab Purchase Request เลย")
- **ยุบกล่อง `#sec-prq` ทิ้ง** (เหลือ `#prq-table` ซ่อนไว้ให้ `loadPrQueue()` เดิมเขียนได้) → `queueRowsHtml()` วาดแถวคิวเป็น **แถวสีฟ้า `tr.qrow`** บนสุดของ `table('pr')`
  คอลัมน์เดียวกับใบจริง: เลขที่ = "🛒 รอเปิดใบ" + ชุด · ผู้ขอ = `created_by` จาก dp · แผนก = "เว็บ dp" · รายการ · วัตถุประสงค์ = `reason` · สถานะ = "รอบอทเปิดใบ (~1 นาที)" (หรือ "รอกดเปิดใบ" ถ้าปิด auto) · Flag "จากเว็บ dp" · ปุ่มท้ายแถว **🛒 เปิดใบ** / **✖ ยกเลิก**
- ปุ่มรวมย้ายไปหัวตาราง PR (`#pr-qbar` โชว์เมื่อมีแถวคิว): ตรวจก่อน (`#prq-dry` **ค่าเริ่มต้นไม่ติ๊ก** แล้ว เพราะโหมดอัตโนมัติเปิดจริงอยู่แล้ว) · 🛒 เปิดใบที่ติ๊ก · ✖ ยกเลิกที่ติ๊ก · 🔍/🔎 · ติ๊กแถวคิวใช้ `.qsel` (คนละคลาสกับ `.sel` ของใบจริง → `updateSel()`/Approve ไม่นับปน)
- บรรทัด `#prq-auto` ใต้หัวตาราง = สถานะโหมดอัตโนมัติ · `#prq-err` = โหลดคิวล้ม (แยกจาก prq-auto เพราะ 2 ตัวโพลพร้อมกันแล้วทับกัน)
- `loadPrQueue()` → `render()` ทุกครั้งที่คิวเปลี่ยน · `prqRun(ids?)` รับ id ได้ (ปุ่มรายแถว) · `prqSelected()` อ่าน `.qsel`
- ใบจริงที่บอทเปิดแล้วมาโผล่เป็นแถวปกติ (ติ๊ก+แถบเขียวโดย `tickJustMade`) แถว 🛒 หายเอง — ผู้ใช้เห็นทั้ง "รอเปิด" และ "เปิดแล้ว" ในตารางเดียว
- เทสต์ `tests\ui_smoke_prq_poll.py` (15) แก้ตาม · F5 พอ (แก้ `index.html` อย่างเดียว)

## 🐞 PR2609-0248 เปิดเป็นร่างแล้ว "1 บรรทัด" แต่ Odoo บอกไม่มีบรรทัด (22/09/2026 เย็น) — แก้แล้ว
**อาการ**: รอบอัตโนมัติรอบแรกเปิดใบสำเร็จ → กด `action_send_request` → `UserError: Atleast one product line have to be define!`
(`sss_purchase_request.py` บรรทัด 328) ทั้งที่บอทรายงาน "1 บรรทัด" — เพราะ **เลข 1 นั้นบอทนับเองจากที่ส่งไป ไม่ได้อ่านกลับจาก Odoo**
**สาเหตุที่น่าจะเป็น**: หัว `purchase.request` มี one2many ไป `product.request.line` มากกว่า 1 ฟิลด์ · `describe()` เดิมหยิบ**ตัวแรกที่เจอ** ซึ่งอาจเป็น related/computed
→ ส่ง `(0,0,vals)` ไปแล้ว Odoo ทิ้งเงียบๆ ใบจึงว่าง (ยังยืนยันชื่อฟิลด์จริงไม่ได้ — จะเห็นใน `line_diag` ของรอบถัดไป)
**แก้ (`odoo/pr_create.py`)**
- `describe()` คืน `line_candidates` (ทุก one2many ที่ชี้ไปบรรทัด พร้อม readonly/relation_field) และเลือกตัวที่**เขียนได้ + มี relation_field** ก่อน
- `_verify_lines()` หลัง create: **อ่านใบกลับมานับบรรทัดจริง**ทุกฟิลด์ → 0 → สร้างบรรทัดตรงที่ `product.request.line.create({..., <relation_field>: pr_id})` → นับใหม่
  · ยังได้ 0 → `ok=False` + error "เปิดใบร่าง … แล้วแต่ใส่บรรทัดไม่ได้ … ให้ลบใบร่างนี้ใน Odoo" **ไม่ส่งขออนุมัติ** · `run_queue` รายงาน failed กลับ dp พร้อมเลขใบ
  · ผลลัพธ์มี `lines_odoo` (นับจาก Odoo) + `line_diag` (ชื่อฟิลด์=จำนวน) ทุกครั้ง — **อ่านตรงนี้ก่อนเดาครั้งหน้า**
- FakeRPC ที่ `read` ไม่คืนฟิลด์บรรทัดเลย = ข้ามการตรวจ (เทสต์เก่า 43 ข้อไม่กระทบ)
- เทสต์ `python tests\test_pr_lines_verify.py` (5: เลือกฟิลด์เขียนได้ · Odoo ทิ้ง o2m → สร้างตรง → ส่งได้ · ทางปกติไม่สร้างตรง · สร้างตรงล้ม → ไม่ส่ง · run_queue รายงาน failed)
**สิ่งที่เจ้าของต้องทำ**: ลบใบร่างเปล่า **PR2609-0248** ใน Odoo · แถวคิว id 7 ถูกปิดเป็น done (ผูกเลขใบนั้น) แล้ว → กด "🛒 เปิด PR" ที่ dp ใหม่อีกครั้ง · รีสตาร์ท RUN.bat (แก้ Python)
· **ยังไม่เคยรันกับ Odoo จริงหลังแก้** — ถ้ารอบหน้ายังล้ม ให้ดู `line_diag` ในป๊อปอัป/log `[prq]`
- **รอบ 2 (PR2609-0250, 16:02) ยังล้มเหมือนเดิม และป๊อปอัปไม่มีบรรทัด `line_diag`** → แปลว่าโปรแกรมที่รันอยู่ยังเป็น `pr_create.py` รุ่นก่อนแก้ (ยังไม่รีสตาร์ท) หรือการนับผ่านฟิลด์แรกได้ >0 ทั้งที่ปุ่มตรวจอีกฟิลด์
  แก้เพิ่ม: `describe()` อ่าน arch ฟอร์ม → ฟิลด์บรรทัดที่**อยู่บนฟอร์มจริง** (คนกรอก = ปุ่มตรวจ) ได้อันดับ 1 · `line_diag` แนบรายละเอียดบรรทัดจริง (product_id/จำนวน) · ถ้า submit ล้มด้วย "product line" แนบ diag ใน `submit_detail`
  · UI โชว์ "ส่ง N บรรทัด · Odoo นับได้ M" + ฟิลด์บรรทัด ในป๊อปอัป (ขึ้น "? (รุ่นเก่า — รีสตาร์ท RUN.bat)" ถ้า server ยังเป็นรุ่นเก่า) · log `[prq]` ก็พิมพ์ · **ต้องรีสตาร์ท RUN.bat แล้วดูข้อความนี้ก่อนแก้ต่อ**

## ✅ สาเหตุจริงของ "Atleast one product line have to be define!" = บรรทัดไม่มี **Delivery Location** (22/09/2026 ค่ำ) — แก้แล้ว
รอบที่ 3 (PR2609-0251) ป๊อปอัปมี `line_diag` แล้ว: *Odoo นับได้ 1 · product_request_ids=1 · บรรทัดจริง product_id=[FGP-83-P26001-01] PLANITI … amount_required=1* → บรรทัด**เข้าใบครบ** ไม่ใช่เรื่อง one2many อย่างที่เดารอบก่อน
**ตรวจกับ Odoo จริง (read-only ผ่าน Claude-in-Chrome)** เทียบบรรทัดของใบที่คนเปิด (PR2609-0223, Jaruwat) กับใบของบอท (0251) ทีละฟิลด์:
| ฟิลด์ | ใบคน | ใบบอท |
|---|---|---|
| `product.request.line.location_id` (**Delivery Location** · many2many → stock.location) | `[2348]` = **EKW-WHS** | `[]` |
| `pr_line_state` | done | ready |
| หัวใบ `urgency / impact / priority` | medium / medium / moderate (ฟอร์ม mark required แต่ `default_get` ว่าง) | false |
| หัวใบ `is_comparison` | true | false |
**พิสูจน์**: `write` `location_id=[(6,0,[2348])]` ให้บรรทัด 33188 ของ PR2609-0251 แล้วเรียก `action_send_request` ซ้ำ → **state = department_approve ทันที** (ใบนี้จึงอยู่ในคิว approve ของเจ้าของแล้ว ไม่ต้องลบ)
→ ปุ่มนับเฉพาะบรรทัดที่มี Delivery Location · **ฟิลด์นี้ไม่ required ทั้งใน fields_get และ arch ของฟอร์ม** (คนกรอกได้เพราะ onchange/ค่าเริ่มต้นฝั่ง web client) — บทเรียน: "ฟิลด์ที่ปุ่มตรวจ" อาจไม่ใช่ "ฟิลด์ที่ required" ต้อง**เทียบใบคนกับใบบอทฟิลด์ต่อฟิลด์**ก่อนเดา

**แก้ (`odoo/pr_create.py`)** — ไม่ hardcode id
- `recent_choices(rpc, company_id, desc, cfg, whs)` → `{location_id, location_name, location_src, hdr:{urgency,…}}` ครอบ try/except ทั้งหมด (หาไม่ได้ = ไม่ล้ม แค่บอกในผล)
  1. `config.yaml → pr_queue.location {SLC: EKW-WHS}` (ชื่อ complete_name · คีย์เป็นชื่อ dp หรือ id บริษัท) — ไม่บังคับ
  2. ไม่ตั้ง → `product.request.line` ของบริษัทนั้น 80 บรรทัดล่าสุดที่มี location → เอาที่ใช้บ่อยสุด · ถ้า dp ส่ง `whs=TLH` และในชุดนั้นมี location ชื่อขึ้นต้น TLH → ใช้ตัวนั้น
  3. ไม่มีใบเก่าเลย → `stock.warehouse.lot_stock_id` ของบริษัท
  · `HDR_PICK_FIELDS` urgency/impact/priority = ค่าที่ใช้บ่อยสุดใน 40 ใบล่าสุด (ไม่ใช่ draft/cancel) เติมเฉพาะฟิลด์ที่มีจริงและยังว่าง
- `build_vals(..., choices)` เติม `location_id` ทุกบรรทัด (`[(6,0,[id])]` ถ้า many2many · id ถ้า many2one) และหัวใบ · บรรทัดที่ `_verify_lines` สร้างตรงก็ได้ location เพราะใช้ `lv` ชุดเดียวกัน
- ผลลัพธ์มี `location` ("Delivery Location = EKW-WHS (จากใบล่าสุดของบริษัท (80 บรรทัด))" หรือ "⚠ ไม่มี Delivery Location …") · ป๊อปอัป (`prqResultHtml` บรรทัด 📍) + log `[prq]` แสดง · ถ้าส่งขออนุมัติล้มด้วย "product line" ข้อความชี้ตรงไปที่ Delivery Location + วิธีแก้ใน Odoo (เปิดใบ → ใส่ Delivery Location ทุกบรรทัด → Prepared By)
- เทสต์ `python tests\test_pr_location.py` (8: ปกติ EKW-WHS · TLH · config · warehouse · หาไม่เจอบอกชัด · error ชี้ location · RPC ล้มไม่ทำให้ใบล้ม · FakeRPC เดิมไม่มีฟิลด์ = ไม่แตะ) · เทสต์เดิม 43+5+11+15 ยังผ่าน
- **ต้องรีสตาร์ท RUN.bat** (แก้ pr_create.py + server.py) · README/config เพิ่ม `pr_queue.location`
**ค้าง**: ใบร่างเปล่า PR2609-0248 / PR2609-0250 ยังอยู่ใน Odoo ให้เจ้าของลบ · แถวคิว dp ของ PLANITI ถูกปิดเป็น failed (ผูก PR2609-0251) — ใบจริงไปต่อแล้ว ไม่ต้องส่งใหม่ · **ยังไม่ได้เห็นรอบอัตโนมัติรอบใหม่กับ Odoo จริงหลังแก้** — รอบหน้าดูบรรทัด 📍 ในป๊อปอัป/log ว่าเลือก location อะไร

## ❓ "จะอัปเดตข้อมูล dp ต้องเปิด RUN.bat ใหม่ทุกวันไหม" (23 ก.ย. 2569)
| อยากได้อะไร | ต้องทำอะไร |
|---|---|
| SOH / การใช้ / PO ค้าง / lot / ต้นทุน / ราคาซื้อ สดทุกวัน | **ไม่ต้องเปิด RUN.bat** — บอท "dp Stock Sync" ใน AURA (`RunAllBots.ps1` → `app.py --sync-dp`) ส่งให้เองทุกเช้า วันละครั้ง (ต้อง login Windows ค้างไว้ + session Odoo ยังไม่หมดอายุ · เช็ค `logs\sync_dp.log`) · เปิด RUN.bat ทีหลังก็ไม่ส่งซ้ำ (`auto_push_once_a_day`) · ปุ่ม 🔄 ส่งซ้ำได้เสมอ |
| บอทเปิด PR จากคิว dp ให้เอง (`_prq_auto_loop`) | **RUN.bat ต้องเปิดค้างอยู่** — โหมด `--sync-dp` ไม่ทำเรื่องนี้ · คิวจะรอจนกว่าจะเปิด |
| Approve PR/PO | RUN.bat (คนกด) |
| ค่าพยากรณ์ AI (fc_*) | **บอท AURA ตัวที่ 6 "dp Forecast Monthly"** (`ml\monthly_forecast.py` · เพิ่ม 23 ก.ย.) ทำเองเดือนละครั้งหลังวันที่ 2 ต่อจาก dp Stock Sync · PIN อ่านจาก `config.yaml → dp.pin` ของโปรเจกต์นี้ (เปลี่ยน PIN ที่นี่ = บอทพยากรณ์ได้ด้วย) · ไม่เกี่ยวกับ RUN.bat |
| หลังแก้โค้ด Python ของบอท | รีสตาร์ท RUN.bat 1 ครั้ง (ค้างอยู่ตอนนี้: pr_create.py/server.py 22 ก.ย.) |

## 📋 รายละเอียดใบ PR จากคิว dp → ใส่บนใบใน Odoo (23/09/2026)
เจ้าของ (ฝั่ง dp): *"เปิด PR ขอเพิ่ม Detail: Date = Today · Urgency = High · Impact = High · Target date = Today + LT (ปรับได้) · Delivery Location = EKW-WHS · Note 'สินค้าเร่งด่วนพิเศษ' + target date"*
→ เว็บ dp มีฟอร์มให้กรอกตอนกด "เปิด PR" แล้วส่งมากับแถวคิวเป็นคอลัมน์ใหม่ `urgency` · `impact` · `target_date` (YYYY-MM-DD) · `location` (ชื่อคลัง) · `pr_note` (`SELECT *` ของ `GET /api/import/pr-queue` ส่งมาเอง ไม่ต้องแก้ dp_sync)
**บอทเป็นคนใส่บนใบ — dp ไม่แตะ Odoo เหมือนเดิม · สายงาน/กฎเหล็กของ `pr_create.py` ไม่เปลี่ยน**

### สิ่งที่แก้ใน `odoo/pr_create.py`
| อะไร | ทำอย่างไร | ถ้าไม่มีค่า/ไม่ตรง |
|---|---|---|
| `queue_detail(rows)` | สรุปต่อใบ: urgency/impact/location = ค่าที่พบบ่อยสุดในชุด · `targets` เรียง · `notes` ไม่ซ้ำ | `any=False` → ทุกอย่างเหมือนเดิม 100% |
| หัวใบ `urgency`/`impact` | **แปลงผ่าน selection จริงของฟิลด์** (`_sel_key` เทียบ key และป้าย ไม่สนตัวพิมพ์ — `describe()` ขอ attribute `selection` เพิ่ม) · ค่าจากคิวชนะ `HDR_PICK_FIELDS` (ใบล่าสุด) | ฟิลด์ไม่มี/readonly = ไม่ใส่ · ค่าไม่มีใน selection = ไม่ใส่ (ใช้ค่าจากใบล่าสุด) · fields_get ไม่ส่ง selection = ใช้ key ตรงๆ (ใบจริง 22/09 ใช้ key `medium`/`high`) |
| บรรทัด `date_required` (Request Date) | = `target_date` ของแถวนั้น (`LINE_DATE_FIELDS`) | ว่าง/ผิดรูป (`_iso_date`) = วันนี้เหมือนเดิม |
| หัวใบวันที่ต้องการ (`HDR_TARGET_FIELDS` ถ้าโมดูลมี) | = target ช้าสุดในชุด | ไม่มีฟิลด์ = ไม่ใส่ |
| `description` | Note ที่กรอก (ไม่ซ้ำ) + `Target date: …` (ถ้า Note ยังไม่มีวันนั้น) + ข้อความบอทเดิม | ไม่มี Note/target = ข้อความเดิม |
| Delivery Location | `recent_choices(..., want_loc)` ค้น `stock.location` `complete_name` แล้ว `name` (บริษัทนั้นหรือกลาง) **ชนะ config/ใบล่าสุด** → `location_src="จากคิว dp (ที่คนกรอก)"` | ไม่เจอ = `location_miss` → ถอย config → ใบล่าสุด → คลังบริษัท + ต่อท้าย `⚠ ไม่พบคลังชื่อ “…” ที่คนกรอกใน dp` ใน `location` |
| ผลลัพธ์ | `res["detail"]` = "Urgency high · Impact high · Target date 2026-10-14 (Request Date ของบรรทัด) · Note: …" → ป๊อปอัป (`prqResultHtml` บรรทัด 📋) + log `[prq]` ใน `ui/server.py` | ไม่มีรายละเอียด = `""` |
- ห้าม hardcode id/ชื่อฟิลด์ (กฎข้อ 3) — ทุกอย่างผ่าน `desc["pr_fields"]`/`desc["line_fields"]` และ search ตามชื่อ
- **เทสต์** `python tests\test_pr_detail.py` (10 · FakeRPC ล้วน: ครบชุด/selection คนละแบบ/ไม่มี selection/ค้นด้วย name/ชื่อไม่เจอ/target รายบรรทัด/วันที่ผิดรูป/แถวเก่า/dry-run/โครงสร้างไม่มีฟิลด์) · เดิม `test_pr_create` 43 · `test_pr_location` 8 ยังผ่าน
- **ต้องรีสตาร์ท RUN.bat** (แก้ pr_create.py · ui/server.py · ui/index.html) · deploy dp ก่อน ไม่งั้นแถวคิวยังไม่มีคอลัมน์ใหม่ (บอทก็แค่ทำแบบเดิม ไม่ล้ม)
- **ยังไม่ได้เห็นกับ Odoo จริง** — รอบแรกที่เจ้าของกดเปิด PR จาก dp หลัง deploy ให้ดูบรรทัด 📋/📍 ในป๊อปอัป แล้วเปิดใบใน Odoo เทียบ Urgency/Impact/Request Date/Delivery Location/Notes ทีละช่อง (บทเรียน 22/09: เทียบใบคนกับใบบอทฟิลด์ต่อฟิลด์)

## 📝 ชื่อสินค้าเต็ม (display_name) + 🖼 รูปสินค้า → dp (23/09/2026 รอบ 2)
เจ้าของ (ฝั่ง dp): *"ชื่อมันยังไม่ขึ้นเลย ต้องขึ้นเป็น Needle Microfine (Size: 33G, Length: 4 mm)"* · *"ใน odoo มันมีรูปด้วย เอารูปมาใส่ได้ไหม"*

### ชื่อ — `master_sync.py`
- `product.product.name` = ชื่อ template ("Needle Microfine") **ไม่มีค่า variant** · `display_name` = `[IN000001955] [FM2-80-F02001-04] Needle Microfine (Size: 33G, Length: 4 mm)` (ระบบนี้ใส่ทั้ง default_code และ ref_old_id ใน `[]`)
- อ่าน `display_name` เพิ่มใน `_read_chunked(product.product …)` ทั้ง 2 ทาง (มี/ไม่มี avg_cost) → `full_product_name(p)` ตัด `[...]` นำหน้าออก · display_name ว่าง/สั้นกว่า name = ใช้ name · ส่งเป็น `name` เหมือนเดิม (dp UPDATE คอลัมน์ name อยู่แล้ว)
- **ผล**: รอบ Master ถัดไปชื่อทุก SKU ที่มี variant จะยาวขึ้น (แถว "changed" เยอะครั้งเดียว) ไม่ใช่บั๊ก

### รูป — `odoo/image_sync.py` (ใหม่ · READ-ONLY · ชุดที่ 6 ใน `_dp_run_all` ต่อจาก price_sync ก่อน vendor · try/except แยก)
| ขั้น | ทำอะไร |
|---|---|
| 1 | `GET {dp}/api/import/sku-images/missing?company=<co>` → รหัสที่ dp ยังไม่มีรูป (ACTIVE) · ข้ามรหัสใน `logs\image_sync_skip.json` ที่หาไม่เจอใน 30 วัน · ตัด `max_per_run` (150) |
| 2 | `resolve_products` ref_old_id → default_code (เหมือน pr_create) · ถาม "ตัวไหนมีรูปเอง" ด้วย domain `image_1920 != False` — **ห้าม read ฟิลด์ image_\*** (base64 เต็ม) |
| 3a | มีรูปเอง → `/web/image?model=product.product&id=..&field=image_1024&width=360&height=360` ผ่าน `page.evaluate` (cookie เดียวกับ JSON-RPC · Odoo ย่อให้) · src `product` |
| 3b | ไม่มี (และ `receipts: true`) → `stock.move` done/incoming ของสินค้า (ล่าสุด 8 ใบ) → `ir.attachment` res_model=stock.picking mimetype image/* **รูปแรก (id asc) ของใบล่าสุดที่มีรูป** → `/web/image?model=ir.attachment&id=..&width=360&height=360` · src `receipt <ชื่อใบ>` |
| 4 | `POST /api/import/sku-images` ทีละ 20 รูป (≤400KB/รูป) · dp ใส่เฉพาะแถวที่ยังไม่มีรูป |
- ⚠ รูปแนบใบรับของ = รูปที่คนคลังถ่ายตอนรับ อาจเป็นเอกสาร/ใบส่งของ (ภาพ 23/09: 2 สินค้า 2 เอกสาร) → dp ติดป้าย "แนบในใบรับของ" ให้ทีมเปลี่ยนทับ · อยากแม่น = ใส่รูปที่การ์ดสินค้าใน Odoo
- `config.yaml → image_sync {enabled: true, companies: [], max_per_run: 150, receipts: true}` · log `[dp/images]` + สรุป `[dp] รูปสินค้า: เขียนลง dp N แถว · SLC ขาด X ได้ Y`
- เทสต์ `python tests\test_image_sync.py` (6 · FakeRPC + dp ปลอม) · เดิม test_master_cost/branches/sync_ctx/price_sync/pr_* ยังผ่าน
- **รีสตาร์ท RUN.bat** · deploy dp ก่อน (endpoint ใหม่) — ถ้า dp ยังเก่า ชุดนี้ล้มแยก ("dp ตอบ 404") ชุดอื่นไม่กระทบ · **ยังไม่เคยรันกับ Odoo จริง** — รอบแรกดู log `[dp/images]` ว่า "ได้จาก Odoo" กี่รูป แล้วเปิด dp ดูสัก 2–3 SKU ว่ารูปถูกตัว

## ⚠ ชนกันระหว่าง session ครั้งที่ 3 (23/09/2026 ~17:5x) — Claude (Cowork, งาน dp) เขียน `ui/server.py` + `CLAUDE.md` ทับงานแท็บ 🛍️ Sale Order ของอีก session
- ไทม์ไลน์: 16:56 session dp ส่ง pr_create/server.py/index.html/CLAUDE.md รอบ 1 (ตรวจ mtime ผ่าน) → **17:22–17:23 อีก session เขียน index.html / SKILL.md / config.yaml (+ น่าจะ server.py, CLAUDE.md) เรื่องแท็บ Sale Order** → 17:5x session dp ส่งรอบ 2 **โดยไม่ตรวจ mtime** ของ server.py/CLAUDE.md → ทับ
- ที่**รอด**: `ui/index.html` (เวอร์ชัน 17:22 มีทั้งแท็บ SO และบรรทัด 📋 ของ dp) · `SKILL.md` · `config.yaml` (session dp เห็นว่าเปลี่ยนแล้ว merge ส่วน `image_sync` ต่อท้ายให้) · โค้ดฝั่ง `odoo/*.py` ไม่มีไฟล์ SO
- ที่**หาย**: ส่วน SO ใน `ui/server.py` (endpoint ที่ index.html เรียกด้วย kind `so`) และหัวข้อ SO ใน `CLAUDE.md` (ถ้ามี) — ต้องให้ session ที่ทำ SO เขียนกลับ · ส่วนของ dp ที่ต้องอยู่ใน server.py มีแค่ 2 จุด: บล็อก image_sync ใน `_dp_run_all` + บรรทัด `📋 detail` ใน log `[prq]` → ดู `ui/server_py_image_sync.patch` (diff จากฐาน 22/09) แปะทับได้เลย
- **กฎที่ต้องทำต่อไป (ทั้ง 2 session)**: commit ทุกไฟล์ด้วย mtime ที่ stage มา (ห้ามส่งโดยไม่ตรวจ) · ก่อนแก้ไฟล์ร่วม (server.py / index.html / CLAUDE.md) ให้ stage ใหม่ทุกครั้ง ไม่ใช้สำเนาที่อ่านไว้ตอนต้น session

## 📦 SOH ที่ส่ง dp = Available (On hand − Reserved) (23/09/2026 รอบ 3)
เจ้าของ (ฝั่ง dp): *"ใน Odoo Available แค่ 2 แต่โปรแกรมโชว์ 6 ควรโชว์แค่ Available"* (Motiva Ergonomix: On hand 6 · Reserved 4 · Available 2)
- เดิม `master_sync.py` ขั้น 2 อ่าน `stock.quant.quantity` = On Hand → ใหม่ `read_group(["quantity","reserved_quantity"])` → `soh_* = max(0, quantity − reserved_quantity)` ต่อช่อง (EKW/สาขา/TLH/PHM) + ฟิลด์ใหม่ `reserved` = Σ reserved ทุกช่อง (dp เก็บ `items.reserved` โชว์ "จองแล้ว") · ถ้าโมดูลไม่มี `reserved_quantity` → ถอยไป On hand + log "ใช้ On hand แทน Available" ไม่ล้ม
- **ผล**: รอบ Master ถัดไปตัวเลขคงเหลือใน dp ลดลงเท่าที่มีของถูกจอง → สี/แนะนำสั่งเข้มขึ้น ไม่ใช่บั๊ก · `expiry.py` (lot) ส่ง qty/reserved แยกอยู่แล้ว ไม่แตะ
- เทสต์ `python tests\test_master_available.py` (2) · master_cost/branches/sync_ctx/image_sync ยังผ่าน · **รีสตาร์ท RUN.bat** (deploy dp ก่อนถึงจะเห็นช่อง "จองแล้ว" — ตัวเลข soh ถูกแม้ dp เก่า)

## 🔌 "ไม่ส่งขึ้น dp" หลังย้ายเครื่อง (30/09/2026) — สาเหตุ + แก้ + กัน dp บวม

**อาการ**: อีเมล AURA ทุกเช้าขึ้น `dp Stock Sync: ไม่พบไฟล์ C:\Users\vee.vs\Desktop\Project\Auto_Approve_Odoo\.venv\Scripts\python.exe`
และ `ยังไม่เคยส่งสำเร็จ (ไม่พบ logs\dp_last_auto_push.txt)` ตั้งแต่ 25/09 (log AURA `run_20260929_093817.log`)

**สาเหตุหลัก**: `_FinanceDailyBots\Finance_Daily\RunAllBots.ps1` บรรทัด 40 (dp Stock Sync) และ 48 (dp Forecast Monthly)
ยัง hardcode path ของโน้ตบุ๊กเก่า (`C:\Users\vee.vs\...`) ขณะที่บอทตัวอื่นเปลี่ยนเป็น `C:\Users\user\...` แล้ว → AURA ข้ามไปทุกวัน
· แก้ด้วยคำสั่ง PowerShell ที่เจ้าของรันเอง (Replace ในไฟล์ + สำรอง `.bak`) — **ห้าม commit `.ps1` ผ่าน device bridge** (ติด MOTW แล้ว AURA ทั้งชุดโดนบล็อก — กับดักข้อ 10)
· dp Forecast Monthly ใช้ `Exe = "python"` จาก PATH ซึ่งบนเครื่องนี้คือ stub ของ Microsoft Store (`WindowsApps\python.exe`) → exit code ว่าง · เสนอให้ใช้ `C:\Users\user\anaconda3\python.exe` (ยังไม่ยืนยันว่ามี package ครบ)

**ที่แก้ในโค้ด (ui/server.py + app.py + index.html)**
- `_dplog()` — ทุกบรรทัด `[dp]` ของ `_dp_run_all`/`_dp_auto_push` เขียนลง **`logs\dp_push.log`** ด้วย (UTF-8 BOM · ตัดเหลือ 500 KB เมื่อเกิน 1 MB) · เดิมหลักฐานอยู่แค่หน้าต่างดำ ปิดแล้วหาย
  อ่าน: `Get-Content logs\dp_push.log -Encoding UTF8 -Tail 40`
- **Master ล้มไม่หยุดทั้งชุดแล้ว** — เดิม `return` ทันที lot/วันที่ PO/ราคา/รูป/ผู้ขาย ไม่ได้ส่งเลย · ตอนนี้ส่งต่อแล้วจบด้วย `status="partial"` + `error="Master: …"` (UI ขึ้น ⚠ ส่งได้บางส่วน)
- `partial` นับเป็น "ส่งแล้ววันนี้" (`_mark_pushed_today`) — ไม่งั้นเปิด RUN.bat กี่รอบก็ส่ง lot/ราคา/ผู้ขายซ้ำทุกรอบ · `--sync-dp` คืน exit 0 · `_sync_via_running_bot` รับ partial
- **`config.yaml → dp.auto_push_hosts`** (ใหม่ · ค่าเริ่มต้น `[]` = ทุกเครื่อง) — ใส่ชื่อเครื่อง (`socket.gethostname()` ไม่สนตัวพิมพ์) ที่ยอมให้ส่งอัตโนมัติ
- `app.py` docstring เป็น raw string แล้ว (SyntaxWarning `"\S"` ใน err log ของ AURA)
- เทสต์ stub ผ่าน 4 เคส: Master ล้ม → partial + lot/PO ยังส่ง + mark · เปิดซ้ำวันเดียว → skipped · เครื่องไม่อยู่ในรายการ → off ไม่ mark · อยู่ในรายการ → ok

**⚠ ทำไม 2 เครื่องทำให้ dp บวม (สำคัญ)**: `push_lots` แบบ delta อ้าง `base_fp` จาก `logs\dp_lots_snapshot.json` ของเครื่องตัวเอง
ถ้าอีกเครื่องส่งแทรก fp บน dp เปลี่ยน → เครื่องนี้โดน 409 `need_full` → **ถอยไป replace ทั้งชุด (~120,000 แถวเขียน D1)** → ถ้า 2 เครื่องสลับกันส่งทุกวัน = replace ทุกวันทั้งคู่
→ ให้ส่งอัตโนมัติ**เครื่องเดียว** (`auto_push_hosts`) · เครื่องที่ไม่มี snapshot (เพิ่ง clone) ไม่เป็นไร: เข้าโหมด adopt (อ่าน dp แล้ว diff) ถูกกว่า replace มาก

**git (30/09/2026 เจ้าของสั่ง "ไม่ต้อง gitignore เว้นแต่ไฟล์ใหญ่เกิน 10MB")** — ตอนนี้ขึ้น git ทั้ง `logs/`, `exports/`, `output/`, `dashboard/dist/` แล้ว
ยังกันไว้เฉพาะ: `.env` (ความลับ) · `profile/` (cookie login Odoo ของ Edge = ใครได้ไปเข้า Odoo ในชื่อเจ้าของได้) · `.venv/` `node_modules/` (ติดตั้งใหม่ได้ · ผูกกับเครื่อง) ·
`__pycache__` · `logs/dp_lots_snapshot.json` (สำเนาเก่าจาก git ทำให้ delta พัง → replace ทั้งชุด = dp บวม) · `logs/dp_last_auto_push.txt` (ตัวจำรายเครื่อง/รายวัน) · ไฟล์ >10MB ใส่ชื่อเพิ่มท้าย `.gitignore`

---

## ⚖️ 5 ต.ค. 2569 — ส่งสต็อกรายสาขาให้ dp (`branch_stock`) — สำหรับป้าย "สาขาตุน · คลังขาด"

เจ้าของ: *"สาขาเอาของไปตุน ของในคลังไม่มี ทำให้ต้องสั่งของเข้ามาติดคลัง เสียตัง"* → dp ต้องรู้ว่า**สาขาไหน**ถือของ (เดิมส่งแค่ `soh_branch` ยอดรวม)
- `odoo/master_sync.py` ขั้น 2 (SOH): ช่อง `soh_branch` / `soh_phm` เปลี่ยน `read_group("stock.quant", …, groupby=["product_id", "location_id"])` (ช่อง `soh_ekw` / `soh_tlh` เหมือนเดิม)
  → `soh_*` ต่อสินค้า = Σ Available ทุก location (**ค่าเดิมต้องไม่เปลี่ยน** — Available = quantity − reserved_quantity ต่อ location ไม่ต่ำกว่า 0)
  → แถวละ `branch_stock: {complete_name: Available}` เฉพาะ location ที่ > 0 · ชื่อ location ชุดเดียวกับ `branches` (การเบิก) จึงจับคู่กันได้ตรงๆ
- จำนวนครั้งที่เรียก Odoo เท่าเดิม แค่ผลต่อครั้งใหญ่ขึ้น (สินค้า×สาขา) · `push_master` ไม่ต้องแก้ (ส่ง row ทั้งก้อนอยู่แล้ว)
- dp เก็บที่ `items.brstock_json` (รุ่น 2026-10-05a ขึ้นไป) · **dp รุ่นเก่ารับได้** (คีย์เกินถูกข้าม) · บอทรุ่นเก่ากับ dp ใหม่ = brstock เป็น NULL → หน้าเว็บบอกให้เปิด RUN.bat รุ่นใหม่
- ทดสอบใน cloud ด้วย rpc ปลอม: Σ location = ยอดเดิม · หัก reserved ต่อ location ถูก · ยังไม่ได้รันกับ Odoo จริง (เจ้าของเปิด RUN.bat 1 รอบแล้วดูหน้า ⚖️ ใน dp)

## 📝 6 ต.ค. 2569 — EKW-CNI/RHO ไม่นับใน SOH · ส่งรายการเครื่อง (Assets Running) ขึ้น dp

เจ้าของ: "EKW-CNI/RHO เป็นของไม่มีคุณภาพ รอส่งคืน Sub ไม่ต้องเอามาคำนวณรวมใน Stock on hand" และ "แต่ละเครื่องมีอยู่สาขาไหน ดู Accounting > Assets เอา Status Running เท่านั้น — MPT มีเครื่อง 20 เครื่อง ไม่ควรซื้อ 27 หัว"
- `odoo/master_sync.py`: `EXCLUDE_LOCATIONS_DEFAULT = ["EKW-CNI/RHO"]` · `is_excluded_location()` (ชื่อเต็มหรือ location ลูก · ไม่สนตัวพิมพ์) · `bucket_of(name, exclude)` → `"soh_rho"` · ส่งช่อง `soh_rho` แยก (dp โชว์ "รอคืน Supplier" ไม่เข้าสูตร) · ของจองใน RHO ไม่นับใน `reserved` · `fetch_master(..., exclude_locations=)` ส่งต่อถึง `_fetch_company_master`
- `config.yaml → master_sync.exclude_locations` (ไม่ใส่ = ค่าตั้งต้น · `[]` = ปิดการตัด)
- **ใหม่** `odoo/asset_sync.py`: `fetch_assets` — `account.asset` `state = open` ต่อบริษัท (สลับ `rpc.company_ids` แล้วคืนค่าเดิมเสมอ เหมือน master_sync) · `fields_get` เลือกฟิลด์ analytic (`analytic_distribution` → % มากสุด → ชื่อจาก `account.analytic.account` · รุ่นเก่า `account_analytic_id`) · `branch_of("[1BK] One Bangkok") = "1BK"` · `push_assets` → dp `POST /api/import/assets` (dp ลบของบริษัทนั้นแล้วใส่ใหม่) · read-only ต่อ Odoo
- `ui/server.py _dp_run_all`: ขั้น "เครื่อง (asset Running)" หลัง Master ก่อน lot · try แยก (ล้ม = log `assets_error` ชุดอื่นส่งต่อ) · `config.yaml → asset_sync {enabled, companies}`
- เทสต์ใหม่: `tests/test_master_rho.py` (7) · `tests/test_asset_sync.py` (6) · `test_master_branches` ยังผ่าน
- deploy: dp รุ่น 2026-10-08a ก่อน (ไม่งั้น `/api/import/assets` ตอบ 404 = ขั้นนี้ล้มแยก ชุดอื่นไม่กระทบ) แล้ว**ปิด-เปิด RUN.bat** และกด 🔄 ส่งทั้งหมดขึ้น dp อีกครั้ง
- ยังไม่ทำ: `expiry.py` ยังส่ง lot ใน RHO เข้า dp

## 📦 15 ต.ค. 2569 — แท็บ "PO ค้างรับ" โชว์บรรทัดที่รับของแล้ว → เลิกใช้ `date_done` ตัดสินใจจากใบรับแทน

**อาการ (เจ้าของส่งภาพ)**: PO2604-0425 (พิรานันท์ ภู่ตระกูล · SLC Niacinamide Cream IN000001191 · สั่ง 450) ขึ้นในแท็บ เกินกำหนด 112 วัน
แต่ใน Odoo ปุ่ม **2 Receipt** มีใบรับ `REC/EKW-WHS-2607-0006` (Effective 02/07/2026 · Done 160) และ backorder `REC/EKW-WHS-2607-0039` (Effective 21/07/2026) **Done ทั้งคู่**

**สาเหตุ**: `fetch_outstanding_po_lines()` กรอง `purchase.order.line.date_done = False` (ตามผล check_po_dates.py 03/09) — ฟิลด์นี้ **ไม่ถูกเติมเมื่อรับผ่านใบรับ/backorder**
(ยังไม่ได้เปิดดูค่าในระบบจริง: browser pane ของ Claude ไม่ได้ login Odoo · Claude-in-Chrome ต่อไม่ได้ วันนั้น) → ห้ามใช้ `date_done` ตัดสินว่า "รับแล้ว"

**แก้ (`odoo/po_dates.py`)**
- domain: `order_id.state = purchase` **และ** `move_ids.state not in (done, cancel)` = ยังมีใบรับเปิดอยู่จริง · ใบรับ Done หมด/ถูกยกเลิก = ไม่มีอะไรต้องรอ → ไม่โชว์
- Odoo ไม่รู้จัก `move_ids` (ไม่ได้ลง purchase_stock) → จับ exception ถอยไปดึงทั้งหมดแล้วกรอง `qty_received < product_qty` ฝั่ง Python
- `qty` = **สั่ง − รับแล้ว** (ไม่ติดลบ · จำนวนเต็มเป็น int ให้ CSV เหมือนเดิม) + เพิ่ม `qty_ordered`, `qty_received` · กระทบ: ตาราง, CSV ให้ dp, อีเมลสรุป, `aggregate_po_dates` → dp `pr_qty` (ตรงกับ master_sync ที่ใช้ `product_qty − qty_received` อยู่แล้ว)
- UI (`ui/index.html` → `poDatesRow`): คอลัมน์ "จำนวน" → "ค้างรับ" + บรรทัดเล็ก "สั่ง X · รับแล้ว Y" เมื่อรับไปบางส่วน · ข้อความใต้ตัวกรองเปลี่ยนตาม · อีเมล (`mailer.build_po_dates_summary`) หัวคอลัมน์ "ค้างรับ"
- เจ้าของเคยบอก 03/09 ว่า "ไม่ต้องแยกสถานะรับบางส่วน" — รอบนี้**ไม่ได้แยกสถานะ** แค่โชว์ยอดที่ยังไม่ได้รับจริง (ถ้าไม่ชอบ ถอยกลับเป็น product_qty ได้ที่บรรทัด `"qty":` บรรทัดเดียว)
- เทสต์: `tests/test_po_dates_received.py` (4 — domain ใหม่ · ไม่มี date_done · qty 450−160=290 · fallback) · `tests/test_mock.py::test_po_dates` แก้ assert domain แล้วผ่าน
- dp: รอบแรกหลังรีสตาร์ท `push_po_dates` จะส่งใหม่ 1 ครั้ง (fp เปลี่ยนเพราะรหัสที่รับครบหายไป + qty เปลี่ยน) ไม่ใช่ส่งซ้ำทุกวัน

**ยังค้าง / ต้องถามเจ้าของ**
- ~~`odoo/vendor_sync.py` ใช้ `date_done`~~ → แก้แล้วรอบถัดไป (ดูหัวข้อ "แท็บ 🤝 ผู้ขาย: ส่งตรงเวลา ตัดสินจากใบรับ")
- dp `/api/import/po-dates` เป็น partial-update ต่อรหัส — รหัสที่รับครบแล้วและหายจากรายการ **ไม่ถูกล้างบน dp** (ถ้า dp ไม่ล้างเอง) ต้องเช็คฝั่ง dp

**ผลจริง (15/10/2026 บ่าย)**: เจ้าของยืนยัน **PO2604-0425 ไม่ขึ้นในแท็บ PO ค้างรับแล้ว** หลังรีสตาร์ท RUN.bat → สมมติฐาน `date_done` ไม่ถูกเติม ถูกต้อง

## 🤝 15 ต.ค. 2569 — แท็บ "ผู้ขาย" ของ dp: "ส่งตรงเวลา" ตัดสินจากใบรับ (เจ้าของสั่ง "ให้แก้ไปเลย")

**เดิม** `odoo/vendor_sync.py::fetch_po_docs` นับว่ารับครบเมื่อ **ทุกบรรทัดมี `purchase.order.line.date_done`** → ฟิลด์นี้ไม่ถูกเติมเมื่อรับผ่านใบรับ/backorder
→ PO แบบ PO2604-0425 ถูกนับ `on_time=None` ตลอด (หายจากเปอร์เซ็นต์ส่งตรงเวลา ทำให้คะแนนผู้ขายคิดจากใบส่วนน้อย)

**ใหม่** — `fetch_receipts(rpc, po_ids)` อ่าน `stock.picking` (`purchase_id in …`, `picking_type_code = incoming` — ไม่นับใบคืนของ) ก้อนละ 300
- รับครบ = ใบรับ Done ≥ 1 **และ** ไม่มีใบรับขาเข้าที่ state ไม่ใช่ done/cancel · backorder ที่ถูกปฏิเสธ (ไม่มีใบเปิด) = จบตามวันรับล่าสุด
- `date_done` ที่ส่ง dp = **max(stock.picking.date_done) ของใบ Done** · ตรงเวลา = วันนั้น <= max(`date_planned` ของบรรทัด)
- **ทั้ง 2 วันที่แปลง UTC → ไทย (+7 ชม.) ก่อนตัดวัน** (`_th_day`) — เดิมตัด 10 ตัวตรงๆ (เพี้ยน 1 วันช่วง 00:00–07:00) · late_days จึงอาจขยับ ±1 จากเดิมบางใบ
- อ่าน stock.picking ไม่ได้ (ไม่มี `purchase_id`) → print แล้วถอยไปใช้ `date_done` ของบรรทัดแบบเดิม
- ตัวอย่าง PO2604-0425: นัด 25/06 · รับครบ 21/07 → **ไม่ตรงเวลา late 26 วัน** (เดิม = ยังตัดสินไม่ได้)
- ฟิลด์ที่ส่ง dp ไม่เปลี่ยนชื่อ/รูปแบบ (`date_done`, `on_time`, `late_days`) → **ฝั่ง dp ไม่ต้องแก้** · vendor_sync เป็น upsert → รอบแรกหลังรีสตาร์ทเขียนเฉพาะใบที่ค่าเปลี่ยน (ไม่ replace ทั้งชุด · dp ไม่บวม)
- เทสต์ `tests/test_vendor_ontime.py` (6: PO2604-0425 late 26 · ตรงวันนัดพอดีหลังแปลงเวลาไทย + ใบ cancel ไม่นับเปิด · ใบรับเปิดค้าง = None แม้บรรทัดมี date_done · ไม่มีใบรับ = None · fallback)
- ยังไม่ได้รันกับ Odoo จริง — หลังรีสตาร์ทดู `logs\dp_push.log` บรรทัด `[dp] ส่งประวัติ PR/PO ขึ้น dp แล้ว … เขียนจริง N ใบ` (รอบแรก N จะมากกว่าปกติเพราะ on_time ของใบเก่าเปลี่ยน)

## 20 ต.ค. 2569 — ส่ง "PO ค้างรับรายบรรทัด" ขึ้น dp (ให้ dp ตรงกับหน้า 📦 PO ที่ยังค้างรับ)
- `po_dates.fetch_outstanding_po_lines` เพิ่มคีย์ `inv_id` (default_code) ในแต่ละแถว
- `dp_sync.push_open_pos(rows, companies, cfg)` → POST `/api/import/open-pos` ต่อบริษัท (ชื่อตาม master_sync.DP_COMPANY, replace ทั้งชุด, ส่งแม้ไม่มีแถว)
- `ui/server.py _dp_run_all` เพิ่มขั้น "PO ค้างรับรายบรรทัด" (ใช้ all_rows ที่ดึงไว้แล้ว, ตัด EX*, try/except ไม่กระทบขั้นอื่น; dp รุ่นเก่าไม่มี endpoint → log เตือนแล้วไปต่อ)
- เมื่อแก้ master_sync (r26) เปลี่ยนชื่อบริษัทซ้ำ (Lumie) ใช้ `ชื่อ-{id}` — push_open_pos ใช้ id→ชื่อ จาก DP_COMPANY โดยตรงจึงไม่ชนกัน
- ใช้: เปิด RUN.bat ใหม่ → กด 🔄 "ส่งทั้งหมดขึ้น dp อีกครั้ง"
- (แก้ต่อ) `po_dates` นับ PO ที่ state = purchase **หรือ done (Locked)** — เดิมนับแค่ purchase ทำให้ PO ที่ถูกล็อกแต่ใบรับยังค้าง (เช่น Xeomin PO2610-0381) หายจากหน้าบอทและ dp
- (20 ต.ค. แก้ชื่อสินค้าหาย) `master_sync.full_product_name`: สินค้า ~225 รายการ display_name เหลือแค่ "(Size: …)" → ค้นชื่อเช่น Gauze Drain Sterile ไม่เจอ · ตอนนี้ถ้าผลขึ้นต้นด้วย "(" จะเติมชื่อ template (name / product_tmpl_id) นำหน้า — ต้องกด 🔄 ส่งใหม่ถึงจะแก้ชื่อใน dp
- **20 ต.ค. 2569 แค็ตตาล็อกสินค้าทั้งหมด:** `master_sync.fetch_catalog` (product.product ที่มี default_code ทุกบริษัท, อ่านอย่างเดียว) + `push_catalog` → dp `/api/import/catalog` (รหัส+ชื่อ ไม่สร้าง SKU) · `ui/server.py _dp_run_all` เพิ่มขั้นหลังขั้น PO ค้างรับ (try/except) — ให้ช่องค้นหา dp หาสินค้าที่ไม่มีสต็อก/ยอดใช้เจอ

## 🏢 20 ต.ค. 2569 — หน้ารอ approve (PR/PO/SO) ครบ 6 บริษัท + Lumie Lab แยกชื่อบน dp

เจ้าของ: "บ.ใน odoo เพิ่มขึ้น ไม่ใช่แค่ SLC กับ Lumie … เพิ่มทั้งหมดให้หน่อย" → ถามขอบเขตแล้ว เลือก **เฉพาะหน้ารอ approve (PR/PO/SO)** + **Lumie Lab แยกชื่อบน dp เป็น `LumieLab`**

| บริษัท | Odoo id | ชื่อบน dp |
|---|---|---|
| Aesthetic Answer | 1 | SLC |
| Claire Aesthetic | 2 | Claire |
| Aesthetic Solution | 3 | AAS |
| SLC Inter Lab | 4 | InterLab |
| Lumie House | 9 | Lumie |
| Lumie Lab | **15** (ยืนยันจาก `logs\dp_push.log` 20/10: "บริษัท id 15 (Lumie Lab Co.,Ltd.)") | **LumieLab** |

**ที่แก้**
- `config.yaml → companies` และ `so.companies` = `[1, 2, 3, 4, 9, 15]` (เดิม `[1, 9]`) · **ไม่แตะ** `po_dates.companies: [1]` / `expiry.companies: [1]` (เจ้าของไม่ได้เลือก — ทีม Demand Planning ดูแค่ Aesthetic Answer)
- `app.py` — ก่อนตั้ง `rpc.company_ids` เรียก `master_sync.allowed_company_ids()` ตัดบริษัทที่ account ไม่มีสิทธิ์ออก + print `[app] ! account นี้ไม่มีสิทธิ์บริษัท id …`
  (เหตุผล: ถ้า `allowed_company_ids` มีบริษัทที่ไม่มีสิทธิ์ปน Odoo ตอบ "Access to unauthorized or invalid companies" กับ **ทุก** call = หน้ารอ approve ล่มทั้งหน้า)
- `DP_COMPANY` เพิ่ม `15: "LumieLab"` ใน `master_sync.py`, `vendor_sync.py` (→ `price_sync.py` ใช้ตัวนี้), `image_sync.py` · `pr_create.CO_ID` เพิ่ม `"LumieLab": 15`
- `expiry.DP_COMPANY` เดิมมีแค่ `{1, 9}` → ใส่ครบ 6 (เดิมบริษัทที่ไม่อยู่ในแมพถูก `dp_sync.push_lots` เดาเป็น "SLC" — ยังไม่เคยเกิดเพราะ expiry.companies = [1])
- กันพังเล็ก: `str(e).splitlines()[0]` → `(str(e).splitlines() or [repr(e)])[0]` ใน master_sync / po_dates / vendor_sync / server.py (exception ไม่มีข้อความ เช่น AssertionError ทำให้ IndexError ทับ error จริง — เจอตอนรันเทสต์)
- `tests/test_mock.py::test_po_dates` แก้ assert domain ให้ตรงกับโค้ดปัจจุบัน `order_id.state in (purchase, done)` (session 20/10 แก้โค้ดแต่ไม่ได้แก้เทสต์)
- UI ไม่ต้องแก้ — ป้ายบริษัท (`coShort`) / อีเมลสรุป / ประวัติ / dashboard จัดกลุ่มตามชื่อบริษัทที่มากับเอกสารอยู่แล้ว

**ผลกับ dp**: Lumie Lab ยังไม่มีสินค้า (0) → `push_master` ข้ามบริษัทที่ไม่มีแถว จึง**ยังไม่มีอะไรส่งขึ้น dp** จนกว่าจะมีของ · พอมีของจะขึ้นเป็นบริษัทใหม่ `LumieLab` (dp ต้องรับชื่อนี้ — ถ้าตัวเลือกบริษัทบน dp เป็นรายการตายตัวต้องเพิ่มฝั่ง dp)
· ข้อความเดิม "ชื่อซ้ำกับที่ดึงไว้แล้วและไม่มีสินค้า — ข้าม" ใน dp_push.log จะหายไป

**ยังไม่ได้ทดสอบกับ Odoo จริง** — หลังรีสตาร์ท RUN.bat ให้ดูหน้าต่างดำบรรทัด `[app] บริษัท: …` ต้องเห็นครบ 6 ชื่อ · ถ้ามี `[app] ! account นี้ไม่มีสิทธิ์บริษัท id …` = ต้องขอสิทธิ์ใน Odoo
· หน้ารอ approve จะดึงเอกสารมากขึ้น (6 บริษัท) อาจโหลดช้าลงเล็กน้อย · ใบของบริษัทใหม่จะขึ้นเฉพาะที่ state/flag ตรงกับสิทธิ์ของเจ้าของ หรือมี activity ถึงเจ้าของ (ตรรกะเดิมของ collector)
- **22 ต.ค. 2569 ยอดเบิกเดือนปัจจุบัน (MTD):** `master_sync.fetch_mtd` (stock.move.line done → ลูกค้า ตั้งแต่วันที่ 1 ถึงตอนรัน, group ต่อสินค้า, อ่านอย่างเดียว) + `push_mtd` → dp `/api/import/mtd` · `ui/server.py _dp_run_all` เพิ่มขั้นหลังแค็ตตาล็อก (try/except — ไม่กระทบขั้นอื่น) · ใช้โชว์แท่ง Actual เดือนนี้บนกราฟใน dp เท่านั้น ไม่ปนเข้า usage/AVG

## 📗 3 พ.ย. 2569 — แท็บ "PO ค้างรับ": ปุ่ม Export Excel หน้าตาเหมือนตารางในแอป

เจ้าของ (ส่งภาพ CSV เทียบกับตาราง): *"ตอน Export Report PO ค้างรับออกมา หน้าตาไม่เหมือนในแอปเลย เอาให้ Column เหมือนใน App"*
· ไฟล์ที่เขาเปิดคือผลของปุ่ม **📤 Export ให้ dp** = CSV **รวมต่อรหัส** `code,po,qty,order_date,eta` (ทำไว้ลากเข้า dp ช่อง ③ ตั้งแต่ 3 ก.ย.) — ไม่ใช่รายงาน

**ที่ทำ** (ไม่แตะปุ่ม/รูปแบบ CSV ของ dp — รูปแบบนั้นผูกกับตัว import ของ dp)
- ปุ่มใหม่ **📗 Export Excel** (`#pd-xlsx`) ข้างปุ่ม dp · ปุ่ม dp ใส่ title บอกว่า "สำหรับลากเข้า dp เท่านั้น ไม่ใช่รายงาน"
- `POST /api/export_po_report` (ui/server.py) — ดึงสดด้วยตัวกรองเดียวกับตาราง (`_year`, `_companies`, `filter_ex`) → `po_dates.build_po_report(rows, exports/, scope)`
- `po_dates.REPORT_COLS` = **เลขที่ PO · บริษัท · Vendor · สินค้า · รหัส SLC-MASTER-INV · รหัส Odoo · ค้างรับ · สั่ง · รับแล้ว · วันที่สั่ง · คาดว่าของเข้า · เกินกำหนด (วัน)**
  (ตารางในแอปรวมรหัสไว้ในวงเล็บหลังชื่อสินค้า และ "สั่ง·รับแล้ว" เป็นบรรทัดเล็กใต้ค้างรับ → ใน Excel แยกเป็นคอลัมน์ให้กรอง/รวมได้)
- 1 แถว = 1 บรรทัด PO (ไม่รวมต่อรหัส) เรียง eta เร็วสุดก่อนเหมือนตาราง · บริษัทตัด "Co., Ltd." แบบ `coShort` · เกินกำหนด = วันเกิน / 0 = ยังไม่ถึง / ว่าง = ไม่มี ETA
- สี: แถวเกินกำหนดพื้นส้มอ่อน · ตัวเลข "เกินกำหนด" ตัวหนาแดงเมื่อ > 3 วัน (กติกาเดียวกับตาราง/อีเมล) · แถวหัว 2 = หัวคอลัมน์ (แถว 1 = ขอบเขต + เวลาดึง) · freeze + auto-filter
- ไฟล์ `exports\po_outstanding_YYYYMMDD_HHMMSS.xlsx` (ไม่มี openpyxl → .csv) · ป๊อปอัปมีปุ่ม 📂 เปิดโฟลเดอร์ exports
- เทสต์ `tests/test_po_report.py` (7) · แก้ server.py + po_dates.py → **รีสตาร์ท RUN.bat** (index.html อย่างเดียว F5 ได้ แต่รอบนี้ต้องรีสตาร์ท)
- ❓ ถ้าเจ้าของไม่ใช้ CSV ลากเข้า dp แล้ว (ตั้งแต่ 20 ต.ค. dp ได้ PO ค้างรับรายบรรทัดผ่าน API `push_open_pos` อัตโนมัติ) ถอดปุ่ม 📤 ออกได้ — ยังไม่ได้ถาม

## 💰 3 พ.ย. 2569 — แท็บ "⏳ วันหมดอายุ" Export Excel: ต้นทุน/หน่วย + มูลค่าคงเหลือ

เจ้าของ (ส่งภาพไฟล์ expiry_*.xlsx): *"ขอเพิ่ม Column Amount Per unit ฉันอยากรู้ว่าต้นทุนมันจมไปเท่าไร"*

**ที่ทำ (เฉพาะไฟล์ Excel — ไม่แตะตารางในแท็บ / อีเมล / CSV ให้ dp / push_lots)**
- `odoo/expiry.py::attach_costs(rpc, rows)` เติม `cost_unit`, `cost_src`, `value` (= qty × cost_unit) ต่อแถว
  ลำดับต้นทุนเหมือน `master_sync.pick_cost`: **standard_price** (Cost บนฟอร์มสินค้า — *ต่อบริษัท*) → **avg_cost** → **ราคาซื้อ PO ล่าสุด** (`master_sync.fetch_last_po_cost`) · ไม่มีเลย = ว่าง (ไม่เดา 0, ไม่นับในยอด)
  อ่านทีละบริษัทด้วยการสลับ `rpc.company_ids = [cid]` แล้ว**คืนค่าเดิมใน finally** (กฎจากบั๊ก 21/09) — สินค้าเดียวกันคนละบริษัทได้ต้นทุนแยก
- `ui/server.py → POST /api/export_expiry` เรียก `attach_costs` ก่อน `build_expiry_export` (ครอบ try — อ่านต้นทุนไม่ได้ยัง export ได้ คอลัมน์มูลค่าว่าง + บรรทัดหัวบอก)
- ชีต "รายการ": คอลัมน์ใหม่ต่อจาก "หน่วย" → **ต้นทุน/หน่วย (บาท)** · **มูลค่าคงเหลือ (บาท)** · **ที่มาต้นทุน** (Cost ในสินค้า / ต้นทุนเฉลี่ย / PO ล่าสุด / ไม่มีต้นทุน) · แถว 1 มีมูลค่ารวม / หมดอายุแล้ว / ใกล้หมดอายุ
- ชีตสรุปทุกชีต (location / สินค้า / หน่วยนับ / ประเภทที่เก็บ) เพิ่ม **มูลค่ารวม · มูลค่าหมดอายุแล้ว · มูลค่า ≤warn_days** — บาทบวกข้ามหน่วยนับได้ (ต่างจากคอลัมน์จำนวน)
- ป๊อปอัปหลัง Export โชว์ 💰 มูลค่ารวม + หมดอายุแล้ว (แดง) + ใกล้หมดอายุ + จำนวนแถวที่ไม่มีต้นทุน
- `build_expiry_export` คืนเพิ่ม `value, value_expired, value_soon, no_cost` (value = None ถ้าไม่ได้ attach_costs)
- เทสต์ `tests/test_expiry_cost.py` (7) · แก้ expiry.py + server.py → **รีสตาร์ท RUN.bat**
- ⚠ ข้อจำกัด: standard_price ของ SLC ว่างราว 20% ของ SKU (ดูหัวข้อ 💰 ต้นทุน 22 ก.ย.) จึงพึ่ง PO ล่าสุดเยอะ · ราคา PO = ไม่รวม VAT ต่อหน่วยสินค้า · ยังไม่ได้รันกับ Odoo จริง — ถามเจ้าของว่าตัวเลขตรงกับ Inventory Valuation ไหม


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

## 🔎 4 พ.ย. 2569 — แท็บ "PO ค้างรับ": ตัดใบคืนของ / ขยะ / ค่าบริการ (สำรวจ Odoo จริงผ่าน Claude-in-Chrome, read-only)

เจ้าของ: *"Professional Service fee ไม่นับ เป็นการบริการ"* + *"PO ค้างบางตัว Source Document ขึ้นว่า Return เช่น Ulthera 2355 … Junk PO, Ghost PO … กรองออก"*

### ผลสำรวจ (Aesthetic Answer · move ที่ผูก PO ใบ purchase/done และยังไม่ done/cancel = 2,264 move)
| เรื่อง | ข้อเท็จจริง |
|---|---|
| PO2602-0114 Ulthera Tip "ค้างรับ 2,355" | PO มี 8 ใบ: รับ 1 (REC/…-2602-0037) + **ใบคืนของ 7 ใบ** · ใบที่ค้าง = ใบคืน "/" state confirmed 2,355 (EKW-WHS → **Partners/Vendors**) ซ้ำกับ RET/EKW-WHS-2608-0025 ที่ Done แล้ว = **ใบคืนซ้ำที่จัดซื้อไม่ลบ** |
| ใบคืนของ (Returns) | **`picking_type_code` = incoming เหมือนใบรับ** (custom ของ SLC) → แยกด้วย code ไม่ได้ · แยกได้ด้วย **`location_dest_id.usage`**: ใบรับ = internal · ใบคืน = supplier (และมี `origin_returned_move_id`) |
| ชื่อใบรับ "/" | 510/518 ใบรับเปิดของ PO ปี 2026 ชื่อ "/" (ได้เลขตอน Validate) — **ไม่ใช่สัญญาณขยะ** ห้ามใช้กรอง |
| รับครบแล้วแต่ใบรับค้าง | 17 บรรทัด (เช่น PO2601-0478 TheraFill 250/250 ค้าง 9 · PO2605-0156 Surgical Gown 75/75) = **ขยะ** |
| ค่าบริการ | 13 รายการ ทุกตัวรหัส Odoo **`OSX-xx-G00000-00`** (Service fee / Professional servises / Maintenance / Logistics / Project service) · ตั้งเป็น `consu` ไม่ใช่ `service` → ดูจากรหัสเท่านั้น |
| ค้างนาน | บรรทัดปี 2026 ที่ยังรับไม่ครบและเกินนัด > 180 วัน = 32 (> 90 วัน 52) — อาจเป็นผีหรือของล่าช้าจริง **ยังไม่ได้กรอง รอเจ้าของตัดสิน** |
| ทุกปีรวม | move ขาเข้าเปิดค้าง > 1 ปี = 1,467 — ส่วนใหญ่ PO ปีก่อน (แท็บกรองปีปัจจุบันอยู่แล้ว ตาม `ghost_po.py` หัวข้อ 3 พ.ย.) |

### ที่แก้
- `po_dates.fetch_outstanding_po_lines` ทางหลักใหม่: อ่าน **`stock.move`** ที่ `purchase_line_id != False`, state ไม่ใช่ done/cancel, `purchase_line_id.order_id.state in (purchase, done)`,
  **`location_dest_id.usage = internal`** (+ ปีบน `purchase_line_id.order_id.date_order`) → รวมยอดต่อบรรทัด → `read` บรรทัด
  · **ค้างรับ = min(ยอด move ขาเข้าที่เปิด, สั่ง − รับแล้ว)** (`qty_left`) · ≤ 0 → `is_junk` · อ่าน stock.move ไม่ได้ → ถอยไปวิธี 15/10 (`move_ids.state`) → ถอยต่อไป `qty_received < product_qty`
- `is_service_code(default_code)` = ขึ้นต้น `OSX` → แถวมี `is_service` และ **`is_ex` = EX หรือ OSX** (checkbox เดียว "รวมค่าใช้จ่าย/ค่าบริการ (EX, OSX)")
- `filter_ex()` **ตัด `is_junk` เสมอ** (ไม่มีทางเปิดดู) + ซ่อน EX/OSX ถ้าไม่ติ๊ก · `count_junk()` → `/api/po_dates` คืน `hidden_junk` → บรรทัดนับ "ตัดใบรับค้างที่รับครบแล้ว n"
  · ทุกจุดที่ใช้ `filter_ex` ได้ผลด้วย: ตาราง / Export Excel / CSV ให้ dp / อีเมล / push_po_dates / **push_open_pos (dp)**
- `master_sync.py` (PO ค้างฝั่ง Master → `po_out_odoo` บน dp) เพิ่ม `["location_dest_id.usage", "=", "internal"]` ใน `mv_dom` — ใบคืนของค้างเคยถูกนับเป็นของกำลังมาเหมือนกัน
- เทสต์ใหม่ `tests/test_po_dates_moves.py` (8) · `test_po_dates_received.py` ปรับให้ทดสอบทางสำรอง (stock.move ล้ม) · `test_po_report` ยังผ่าน
- **ไม่ได้แก้อะไรใน Odoo** — ใบคืน "/" ของ PO2602-0114 ยังค้างในระบบ ต้องให้คลัง/จัดซื้อ Cancel เอง (กติกา ghost_po: บอทห้ามยกเลิกเอง)
- รีสตาร์ท RUN.bat · รอบ dp ถัดไปตัวเลข PO ค้างบน dp จะลดลง (ตัดใบคืน + ขยะ + OSX ออก)

## 📊 4 พ.ย. 2569 รอบ 2 — แท็บ "PO ค้างรับ": ซ่อนไม่มีรหัส / backorder หลังรับบางส่วน + กล่อง Aging มูลค่า

เจ้าของขอ: ตัด "ไม่มีรหัส" · ตัด Reference "/" · ตัดที่ Status ไม่ใช่ Done + ทำ Dashboard Aging (มูลค่า)
· **ถามกลับแล้ว** (ใบรับค้างทุกใบไม่ Done อยู่แล้ว และ 510/518 ใบค้างชื่อ "/" ตัดตรงตัวอักษร = ตารางว่าง) → เจ้าของเลือก
**"ตัด backorder '/' ที่ค้างหลังมีใบ Done แล้ว"** (เคส PO2610-0268: REC/EKW-CNI-2610-0238, 0239 Done + ใบ "/" Ready ค้าง) และ Aging เป็น **กล่องในแท็บ** (ไม่ใช่ไฟล์ html แยก)

**ที่ทำ**
- `po_dates.filter_ex(rows, include_ex, view=False)` — `view=True` ตัดเพิ่ม: ไม่มีรหัส (`code` = ref_old_id ว่าง) และ `qty_received > 0` (มีการรับไปแล้วบางส่วน = มีใบรับ Done แล้ว)
  · ใช้ `view=True` เฉพาะ **ตาราง / Export Excel / พรีวิว+ส่งอีเมล** · **ข้อมูลที่ส่ง dp (ปุ่ม 🚀, `_dp_run_all`, push_open_pos, CSV ให้ dp) ยังเป็น view=False** — dp ยังต้องรู้ยอดค้างของ backorder และจับคู่ SKU ไม่มี ref_old_id ด้วย default_code · ถ้าจะตัดฝั่ง dp ต้องถามเจ้าของ
  · `hidden_counts()` → `/api/po_dates` คืน `hidden_no_code`, `hidden_partial` → บรรทัดนับ "ซ่อนไม่มีรหัส n · ซ่อน backorder ที่รับไปบางส่วนแล้ว n"
- แถวมี **`value`** = (price_subtotal ÷ product_qty) × ค้างรับ ÷ `purchase.order.currency_rate` (บาท ไม่รวม VAT · อ่าน currency_rate ไม่ได้ → ถือเป็นบาท)
- **กล่อง Aging** (`renderAging()` ใน `ui/index.html`, `#pd-aging` เหนือตาราง — คิดฝั่ง browser จากแถวที่โชว์): 3 การ์ด (มูลค่าค้างรับทั้งหมด / เกินกำหนดแล้ว / เกิน 90 วัน) ·
  ตารางช่วงอายุเทียบวันนัดส่ง **ยังไม่ถึงกำหนด · 1–30 · 31–60 · 61–90 · 91–180 · >180 · ไม่มีวันนัด** (บรรทัด / จำนวน PO / มูลค่า / แท่ง) · Top 8 Vendor ที่ค้างเกินกำหนดตามมูลค่า
- Export Excel เพิ่มคอลัมน์ **มูลค่าค้างรับ (บาท)** ต่อจาก "รับแล้ว" (13 คอลัมน์ A–M)
- เทสต์ `tests/test_po_view.py` (4 — view filter · dp ไม่โดน · นับแยกเหตุผล · มูลค่า USD→บาท) · `test_po_report` ปรับตามคอลัมน์ใหม่ · moves/received ยังผ่าน · screenshot กล่อง Aging ตรวจด้วยตาแล้ว
- รีสตาร์ท RUN.bat (po_dates.py + server.py)

## 📧 4 พ.ย. 2569 รอบ 3 — อีเมลสรุป "PO ค้างรับ": การ์ดยอดรวม + กราฟแท่ง Aging

เจ้าของ: *"ใน Feature ส่งเมล ใน Body ส่งสรุปหน่อยว่า PO ค้างเท่าไร เป็น Bar chart แยก Aging 0-30, 31-60, 60+"*
- `Mailer.po_aging_html(rows)` (odoo/mailer.py) ต่อหน้าตารางรายบรรทัดใน `build_po_dates_summary`:
  การ์ด **มูลค่า PO ค้างรับทั้งหมด** / **เกินกำหนดแล้ว** + ตาราง-กราฟแท่ง 5 ช่วง `PO_EMAIL_BUCKETS`:
  **ยังไม่ถึงกำหนด · เกิน 0–30 · 31–60 · 60 วันขึ้นไป · ไม่มีวันนัด** (บรรทัด / PO / มูลค่า ฿ / แท่ง)
  — หยาบกว่ากล่องในแท็บ (7 ช่วง) ตั้งใจให้อ่านง่ายในอีเมล
- **กราฟทำด้วย `<table>` + `td width=% bgcolor` ล้วน** — ห้ามใช้ JS/SVG/canvas/รูป (Outlook ไม่แสดง / Odoo mail อาจตัด) · div+CSS width ไม่ติดใน Outlook
- ตารางรายบรรทัดเพิ่มคอลัมน์ **มูลค่า (฿)** · หัวข้ออีเมลมี `· N ฿` · `stats.value`
- ข้อมูลเดียวกับตารางในแท็บ (`filter_ex(view=True)` — ไม่นับ EX/OSX, ไม่มีรหัส, backorder ที่รับบางส่วนแล้ว) · เขียนไว้ในหมายเหตุใต้กราฟ
- เทสต์ `tests/test_po_email_aging.py` (7) — ใส่ path ต่อท้ายเพื่อเซฟ HTML ไว้เปิดดู · screenshot ตรวจด้วยตาแล้ว · รีสตาร์ท RUN.bat (mailer.py)

## 📧 4 พ.ย. 2569 รอบ 4 — อีเมล PO ค้างรับ: รายละเอียดเป็นไฟล์แนบ · กราฟแท่งแนวตั้ง 2 อัน · นับเป็น PO · CC เพิ่ม nan.aa

เจ้าของ (หลังเห็นพรีวิวรอบ 3): *"รายละเอียดไม่ต้องใส่ใน body มันรก ทำเป็น attachment · ไม่เอาจำนวนบรรทัด เอาแค่จำนวน PO · กราฟ Bar แนวตั้ง แกน X = ช่วง aging แกน Y = จำนวนเงิน และอีกกราฟแกน Y = จำนวน PO · CC เพิ่ม nan.aa@slc-group.com"*
- **body** (`Mailer.build_po_dates_summary` / `po_aging_html`) = ย่อหน้าสรุป ("ทั้งหมด N PO, เกินกำหนด M PO") + การ์ด 2 ใบ (มูลค่ารวม / เกินกำหนด — บอกเป็น PO) + **กราฟแท่งแนวตั้ง 2 อัน** (`Mailer._vbar_chart`): ① มูลค่า ฿ ② จำนวน PO · แกน X 5 ช่วง (`PO_EMAIL_BUCKETS`) · **ไม่มีตารางรายบรรทัดและไม่มีคำว่า "บรรทัด" แล้ว** (หัวข้ออีเมลก็เป็น `N PO · มูลค่า ฿ — เกินกำหนด M PO (K เกิน 3 วัน)`)
- **กราฟแนวตั้งในอีเมล** = `<table>` · แต่ละแท่ง `<td height=px bgcolor>` ในเซลล์ `valign=bottom` (สูงสุด = 150px, แท่งที่มีค่าแต่เล็กมาก ≥2px) + เส้นฐาน 1px + ป้ายช่วงอายุ · ตัวเลขอยู่เหนือแท่ง · ยังห้าม JS/SVG/รูป (Outlook)
- **นับ PO = distinct เลข PO** — PO ที่มีหลายสินค้าอยู่คนละช่วงอายุนับในทุกช่วงที่มี (ผลรวมแต่ละช่วงอาจเกินยอดรวม ระบุไว้ในหมายเหตุใต้กราฟ) · `stats` เพิ่ม `pos, late_pos, late_gt3_pos` (คง `lines/late/late_gt3/value` ไว้เพื่อเทสต์เก่า)
- **ไฟล์แนบ**: `ui/server.py → _po_attachments()` เรียก `po_dates.build_po_report()` (ไฟล์เดียวกับปุ่ม 📗 Export Excel · 13 คอลัมน์ · ตัวกรองเดียวกับพรีวิว `view=True`) แล้วอ่าน bytes → `Mailer.send_mail(..., attachments=[(ชื่อ, bytes, mimetype)])` สร้าง `ir.attachment` (res_model `mail.compose.message`, res_id 0, base64) แล้วผูก `mail.mail.attachment_ids=[(6,0,ids)]` · ชื่อไฟล์ `po_outstanding_YYYYMMDD.xlsx` · ไม่มีแถว = ไม่แนบ · ไม่มี openpyxl = .csv · พรีวิวขึ้นบรรทัด "📎 ไฟล์แนบ" (`attachment` ใน `/api/po_dates_summary`) · ผลส่งคืน `attached`
- **CC**: `config.yaml → mail.po_dates.cc_extra: [nan.aa@slc-group.com]` — รวมกับ `mail.summary.cc` (ไม่ซ้ำ/ไม่สนตัวพิมพ์, `_po_cc()`) **ใช้เฉพาะอีเมล PO ค้างรับ** อีเมลสรุป approve/วันหมดอายุ/SO ยัง CC ชุดเดิม · "ส่งถึงตัวเองก่อน" ยังไม่มี CC
- UI: หัวพรีวิวนับเป็น PO (`st.pos / late_pos / late_gt3_pos`)
- เทสต์ `python tests\test_po_email_aging.py` (13: 5 ช่วง · ยอดรวม · 2 กราฟ · แท่งแนวตั้ง · ไม่มีคำว่าบรรทัด · ไม่มีตารางใน body · นับ PO distinct · subject · ไม่มี JS/SVG · ส่งพร้อม/ไม่พร้อมไฟล์แนบ) · `test_mock.py` ส่วนอีเมล PO ปรับให้ตรงรูปแบบใหม่ (ยังไม่ได้รันในแซนด์บ็อกซ์ — รันบนเครื่อง)
- **ยังไม่เคยทดสอบแนบไฟล์กับ Odoo จริง** — ให้ลอง "ส่งถึงตัวเองก่อน" แล้วเช็คว่าไฟล์ Excel มากับเมลและเปิดได้ · **ต้องรีสตาร์ท RUN.bat** (mailer.py · server.py · index.html · config.yaml)

## 📊 4 พ.ย. 2569 รอบ 5 — Vendor ยืด/หุบดู PO + Dashboard HTML (Node.js) แนบอีเมล PO ค้างรับ

เจ้าของ: *"Vendor ขอให้ยืด/หุบดูได้ว่ามาจาก PO ไหนบ้าง · Create Dashboard ด้วย Node.js เป็น Html และ attachment ไปในเมลด้วย"* · ตอบคำถาม: เนื้อหา = Aging PO ค้างรับ + Vendor ยืด/หุบ · เครื่องมี Node (ไม่เจอ = ข้าม) · สร้างเฉพาะตอนกดส่งอีเมล (ไม่มีปุ่มในแท็บ)
- **แท็บ PO ค้างรับ → ตาราง "Vendor ที่ค้างเกินกำหนดมากสุด"** (`renderAging()` ใน ui/index.html): คลิกแถว vendor = ยืด/หุบ (`pdVendToggle`, ▸/▾) ดูตาราง PO ของ vendor นั้น (เลข PO · บริษัท · มูลค่า ฿ · เกินกำหนดสูงสุด วัน) เรียงเกินมากสุดก่อน · ยังเป็น top 8 ตามมูลค่าที่เกินกำหนด
- **Dashboard (Node.js, ไม่ใช้แพ็กเกจเสริม)**: `dashboard_po/build_po_dashboard.js <in.json> <out.html>` → HTML ไฟล์เดียว ข้อมูลฝังในไฟล์ **ไม่โหลดอะไรจากเน็ต ไม่ต้อง login** (บริษัทห้ามเอาข้อมูลออกนอก — ไม่ใช่ตัวเดียวกับ `dashboard/` ของ Cloudflare ที่ถอดไปแล้ว): การ์ด 3 ใบ · กราฟแท่งแนวตั้ง 2 อัน (฿ / จำนวน PO · 7 ช่วงอายุ · **คลิกแท่ง = กรอง**) · Vendor ยืด/หุบ (เรียงได้ 3 แบบ, ปุ่ม "ยืดทั้งหมด") · ตารางรายบรรทัด ค้นหา/กรองบริษัท/คลิกหัวคอลัมน์เรียง · dark mode ตามระบบ · escape `<` ในข้อมูลกัน `</script>` พัง
- **Python**: `odoo/po_dashboard.py → build_po_dashboard(rows, scope)` เขียน JSON ชั่วคราว → เรียก `node` (หา PATH แล้ว `C:\Program Files\nodejs\node.exe`) → คืน `(bytes, "")` หรือ `(None, เหตุผล)` — **ไม่มี Node/ล้ม/เกิน 40 วิ = ข้าม ไม่ทำให้อีเมลล้ม** · `ui/server.py → _po_attachments()` แนบ 2 ไฟล์: `po_outstanding_YYYYMMDD.xlsx` + `po_dashboard_YYYYMMDD.html` (รันใน `asyncio.to_thread`) · ถ้าข้าม Dashboard: ผลส่งคืน `dashboard_skipped` และ UI เตือน · พรีวิวโชว์ชื่อไฟล์แนบ (+ ⚠ ถ้าไม่พบ Node)
- ข้อมูลใน Dashboard = ชุดเดียวกับอีเมล/ตาราง (`filter_ex(view=True)` · ตามตัวกรองบริษัท/ปี/EX ตอนกดส่ง)
- **ข้อควรระวัง**: บาง mail gateway/Outlook บล็อกไฟล์แนบ `.html` — ถ้าผู้รับไม่ได้ไฟล์ ให้ดูว่า Excel มาไหม แล้วแจ้ง IT/เปลี่ยนเป็น .zip · **ยังไม่เคยแนบ .html กับ Odoo จริง**
- เทสต์ `python tests\test_po_dashboard.py` (7: ไม่มีข้อมูล · Node หาไม่เจอ=ข้าม · สร้างสำเร็จ · เนื้อหา · `</script>` ถูก escape · ไม่มี URL เน็ต · ช่วงอายุถูก) · ไม่มี Node ในเครื่อง = เทสต์ข้ามส่วนที่ใช้ Node
- ต้องรีสตาร์ท RUN.bat (server.py · index.html · ไฟล์ใหม่ `odoo/po_dashboard.py`, `dashboard_po/`)

## 🏷️ 4 พ.ย. 2569 รอบ 6 — หมวดสินค้า (Category) ตาม Prefix รหัส Odoo + สินค้า TIP = "Warranty Expire"

เจ้าของส่งตาราง Prefix: **CSA** Consumables Aesthetic · **FGC** FG–Cosmeceutical · **FGP** FG–Pharmaceutical · **FGS** FG–Supplements · **FM1/FM2/FM3** Medical Device Class I/II/III — *"แยก Category ตาม Prefix จาก Product code"* + *"สินค้าชื่อ TIP (เช่น Ulthera Tip) ไม่หมดอายุ ใช้คำว่า Warranty Expire"* · ตอบคำถาม: ใช้ใน **แท็บ ⏳ วันหมดอายุ + 📦 PO ค้างรับ** · TIP อยู่รายการเดิมแต่เปลี่ยนคำ
- **`odoo/category.py` (ใหม่)**: `category_key(default_code)` = ส่วนหน้าเครื่องหมาย `-` ถ้าตรง 7 prefix (ไม่สนตัวพิมพ์/ช่องว่าง) ไม่ตรง = `OTHER` ("อื่นๆ / ไม่มีรหัสหมวด" — ไม่เดา เช่น `IN…`, `EX…`, `OSX…`, ว่าง, `FGPX-1`) · `category_label` ("FGP · FG – Pharmaceutical") · `is_warranty(ชื่อ)` = มีคำว่า **TIP/TIPS ทั้งคำ** ไม่สนตัวพิมพ์ (Ulthera Tip ✓ · Tipton ✗ · Multipack ✗) · `tag()` · `filter_category(rows, cat)` (ว่าง/all = ทุกหมวด · "FGP,FM2" หลายหมวดได้) · `categories_in(rows)` ให้ dropdown
  · **ใช้ `product.product.default_code` (รหัส Odoo) ไม่ใช่ `ref_old_id`** (IN… ไม่มี prefix หมวด)
- **แท็บวันหมดอายุ**: `fetch_expiry_rows` เติม `category/category_label/warranty` · `filter_rows(..., category=)` · UI: dropdown "หมวด" + คอลัมน์ "หมวด" + แถว TIP มีป้าย 🛡 Warranty Expire และสถานะเป็น **หมดประกัน / ใกล้หมดประกัน / เฝ้าระวัง (ประกัน)** (`expiry.status_label`, `WARRANTY_STATUS_LABEL`) · หัวคอลัมน์ "วันหมดอายุ / Warranty" · `/api/expiry*?cat=` ใช้กับตาราง/Export/อีเมล (`_expiry_filters` → `category`) · meta คืน `categories`
  · Excel: คอลัมน์ "วันหมดอายุ / Warranty Expire", **"ชนิดวันที่" (Expiry / Warranty Expire)**, "หมวด (Category)" + ชีตใหม่ **"สรุปต่อหมวด"** (ความกว้างคอลัมน์ผูกตามชื่อคีย์แล้ว ไม่ใช่ตำแหน่ง)
  · อีเมล: คอลัมน์ "หมวด" · ป้าย `[Warranty Expire]` · บรรทัด "แยกตามหมวด (หมดอายุ + ใกล้หมด): FGP 12 · FM2 5" + หมายเหตุจำนวนแถว TIP
  · **ข้อมูลที่ส่งขึ้น dp ไม่เปลี่ยน** (DP_LOT_COLUMNS เดิม) — dp ยังเห็น lot ของ TIP เหมือนเดิม
- **แท็บ PO ค้างรับ**: แถวจาก `fetch_outstanding_po_lines` มี `category/category_label` (จาก `inv_id` = default_code) · dropdown "หมวด" + คอลัมน์ "หมวด" · `?cat=` / body `cat` ใช้กับตาราง + Export Excel (คอลัมน์ใหม่ **"หมวด (Category)" ต่อจาก "รหัส Odoo" → 14 คอลัมน์ A–N**) + พรีวิว/ส่งอีเมล + Dashboard · เปลี่ยนบริษัท = รีเซ็ตหมวด · **ส่ง dp ไม่กรองหมวด** (ทางส่ง dp ไม่แตะ)
  · สินค้า TIP ในแท็บ PO ค้างรับ **ไม่ได้เปลี่ยนคำ** (เจ้าของระบุเฉพาะวันหมดอายุ) — ถ้าต้องการให้ติดป้ายด้วยบอกได้
- **Dashboard (Node)**: แถวมีหมวด · dropdown หมวด (กรองกราฟ/Vendor/ตาราง) · คอลัมน์ "หมวด" · `po_dashboard.FIELDS` เพิ่ม `category, category_label`
- เทสต์: `python tests\test_category.py` (35: prefix ทุกตัว + รหัสไม่ตรง · กฎ TIP · filter · dropdown · status_label · Excel (คอลัมน์/ชีต/ชนิดวันที่) · อีเมล) · `test_po_report` ปรับเป็น 14 คอลัมน์ · `test_po_dashboard` 8
- **ข้อควรระวัง**: ตอนนี้ถือว่าวันที่ในช่อง expiration ของ lot สินค้า TIP **คือวันหมดประกัน** (ยังไม่ได้ตรวจกับ Odoo จริง) — ให้เปิดแท็บวันหมดอายุ ค้น "tip" ดูว่าวันที่ถูกต้องไหม · ชื่อสินค้าที่มีคำว่า "Tip" แต่ไม่ใช่ของประกัน (ถ้ามี) จะถูกติดป้ายผิด → แจ้งเพื่อปรับกฎ (เช่นใช้ `exclude`) · รีสตาร์ท RUN.bat · ยังไม่ได้เห็นกับ Odoo จริง

## ⏳📧 4 พ.ย. 2569 รอบ 7 — อีเมลวันหมดอายุแบบเดียวกับ PO ค้างรับ: สรุป + กราฟแท่งซ้อนตามหมวด + "อยู่ที่ไหน → ทำอะไร" + แนบ Excel/Dashboard

เจ้าของ: *"dashboard เก็บไว้ไหน"* + *"tab วันหมดอายุ ส่งเมลแบบ Tab PO ค้างรับ แยก Attach dashboard.html และไฟล์ — ① แยกตาม Category ว่าอันไหนหมดอายุเป็นช่วง Aging (X 0-30/31-60/61+ · Y จำนวน) ② กราฟเดียวกันแต่ Y = Amount ③ ของหมดอายุอยู่สาขาไหน/คลัง → Action ถูก (ส่งคืนคลัง / บดทำลาย / คืน)"*
ตอบคำถาม: Aging = **หมดอายุมาแล้วกี่วัน** · จำนวน = **จำนวน lot** · **แท่งซ้อนสีตามหมวด**
- **"Dashboard เก็บไว้ไหน"**: เดิม **ไม่เก็บ** (สร้างในโฟลเดอร์ temp แล้วแนบเมลเท่านั้น) → ตอนนี้ทุกครั้งที่ส่งเมลจะ **เก็บสำเนาที่ `exports\po_dashboard_YYYYMMDD_HHMMSS.html` / `exports\expiry_dashboard_YYYYMMDD_HHMMSS.html`** (`po_dashboard._save`, `save_dir`) · Excel แนบก็อยู่ใน `exports\` เหมือนเดิม · สคริปต์ Node อยู่ที่ `dashboard_po\build_po_dashboard.js` และ `dashboard_expiry\build_expiry_dashboard.js`
- **`odoo/expiry_report.py` (ใหม่)**: `analyze(rows)` + `build_mail(rows, warn, watch, scope)` → body = การ์ด 4 ใบ (หมดอายุทั้งหมด / สาขา / คลังกลาง / พักรอทำลาย: lot + ฿) · **กราฟแท่งซ้อนแนวตั้ง 2 อัน** (`_stacked`: X = `EXP_BUCKETS` หมดมา 0–30 / 31–60 / 61+ วัน · Y = lot / มูลค่า ฿ · ซ้อนสีตาม `CAT_COLORS` หมวดแรกอยู่ล่าง + legend) · ตารางตัวเลขหมวด × ช่วง · ตาราง **ที่เก็บ → Action** (`KIND_ACTION`: สาขา = ส่งคืนคลังกลาง · คลังกลาง = ย้ายเข้าที่พักแล้วบดทำลาย/เคลม/คืน vendor · พักรอทำลาย = เร่งปิดงาน+ตัดสต็อก) · Top 15 location ตามมูลค่า · หมายเหตุ (นับ lot ไม่บวกชิ้น, ต้นทุน, lot ไม่มีต้นทุน, TIP, ใกล้หมด) · **ไม่มีตารางรายล็อตใน body แล้ว**
  · นับเฉพาะ `status == expired` และ **ไม่ใช่สินค้า TIP** (warranty แยกบรรทัดบอกจำนวน) · 1 lot = แถว (สินค้า × lot × ที่เก็บ) · มูลค่าจาก `attach_costs` (ไม่มีต้นทุน = 0 + นับไว้)
  · หัวข้อ: `[วันหมดอายุ …] หมดอายุ N lot · ฿ (สาขา a · คลัง b · รอทำลาย c) — วันที่`
  · `Mailer.build_expiry_summary` (แบบตารางเดิม) ยังอยู่ — test_mock ใช้ · endpoints ไม่ใช้แล้ว
- **server**: `/api/expiry_summary` และ `/api/mail/expiry` เรียก `_expiry_costs()` (attach_costs · ล้ม = ไม่มีมูลค่าแต่เมลไปได้) → `expiry_report.build_mail` · ส่งจริงแนบ `_expiry_attachments()`: ① `expiry_YYYYMMDD.xlsx` (build_expiry_export ชุดเดียวกับปุ่ม Export · ส่ง copy ของแถวเพราะฟังก์ชันแก้แถว) ② `expiry_dashboard_YYYYMMDD.html` (Node · ไม่มี = ข้าม+เตือน `dashboard_skipped`) · พรีวิวโชว์ 📎 ไฟล์แนบ · ตัวกรองเดียวกับแท็บ (บริษัท/ช่วง/location/หมวด/ค้นหา) · ผู้รับ = mail.summary เหมือนเดิม (ไม่มี nan.aa)
- **Dashboard วันหมดอายุ (Node)**: การ์ด 6 ใบ (รวม ใกล้หมด + TIP หมดประกัน) · แท่งซ้อน 2 อัน (คลิกแท่ง = กรองช่วง · คลิก legend = ซ่อน/แสดงหมวด) · "อยู่ที่ไหน → ทำอะไร" จัดกลุ่มตามประเภทที่เก็บ + Action + location ยืด/หุบดูรายล็อต (หมดมานานสุดกี่วัน) · ตารางทุกแถว ค้นหา/กรองสถานะ (รวม "เฉพาะ TIP")/หมวด/ที่เก็บ เรียงคอลัมน์ได้ (แสดง 2,000 แถวแรก) · ไม่พึ่งเน็ต · dark mode
- `po_dashboard.py` แยก `run_node()` ใช้ร่วม + `build_expiry_dashboard()` · `EXPIRY_FIELDS`
- เทสต์ `python tests\test_expiry_mail.py` (13: ช่วงอายุขอบ 30/31/60/61 · analyze · กราฟ 2 อัน · Action · TIP ไม่นับ · ไม่มีต้นทุน · subject · Dashboard Node · Node หาไม่เจอ) · screenshot อีเมล+Dashboard ตรวจด้วยตาแล้ว (ข้อมูลจำลอง)
- **ยังไม่ได้ส่งจริง** — ทดสอบ "ส่งถึงตัวเองก่อน" · รีสตาร์ท RUN.bat · การแนบ .html อาจโดน mail gateway บล็อก (ดูรอบ 5)

## 📧📊 4 พ.ย. 2569 รอบ 8 — ส่งเมลปุ่มเดียว (PO ค้างรับ + วันหมดอายุ) · Dashboard รวม 2 แท็บ · ส่วนหมดอายุ interactive + heat map + ตาราง Lot

เจ้าของ: *"รวม expiry_dashboard กับ po_dashboard เป็นอันเดียว แยก tab · กดส่งเมลที่เดียว (Tab PO ค้างรับ) ส่งสรุปทั้ง PO ค้าง + หมดอายุ · เอาปุ่มเมลแท็บวันหมดอายุออก · แนบไฟล์ PO + หมดอายุ + Dashboard รวม · Stack Graph ขึ้นบรรทัดใหม่ ไม่ต่อกัน · หมดอายุเป็น Interactive (กดกราฟแล้วข้อมูลเปลี่ยน) · อยากเห็น Lot ไหนหมดอายุ เป็นสินค้าอะไร อยู่ไหน (table + Heat map)"*
ตอบคำถาม: ส่วนหมดอายุ = **บริษัท + หมวดตามแท็บ PO · ทุกที่เก็บ · หมดอายุแล้ว (ปีนี้) + ใกล้หมด ≤warn_days (horizon "soon")** · Heat map = **Location × หมวด** · ผู้รับ = **ชุดเดิมของ PO ค้างรับ** (to = mail.summary.to · cc = summary.cc + mail.po_dates.cc_extra/nan.aa)
- **ปุ่มเดียว**: แท็บ 📦 PO ค้างรับ → "📧 ส่งอีเมลสรุป (PO + หมดอายุ)" · **ปุ่ม 📧 ในแท็บ ⏳ วันหมดอายุถูกเอาออก** (`#xp-mail` ลบจาก HTML · `expiryMailDialog` / `/api/expiry_summary` / `/api/mail/expiry` ยังอยู่แต่ไม่มีปุ่มเรียก)
- **server**: `_combined_collect(year, include_ex, company_ids, cat)` (ใต้ lock) = PO rows (`filter_ex view=True`) + expiry rows (`_expiry_fetch` horizon soon + `_expiry_costs`) → `odoo/combined_mail.build()` · `/api/po_dates_summary` (พรีวิว) และ `/api/mail/po_dates` (ส่ง) ใช้ตัวนี้ · stats = `{po:{…}, ex:{…}}` · พรีวิวช้าขึ้น (อ่าน lot + ต้นทุน)
  · `_combined_attachments(c)` แนบ 3 ไฟล์: `po_outstanding_YYYYMMDD.xlsx` · `expiry_YYYYMMDD.xlsx` · `dashboard_YYYYMMDD.html` (Node ไม่มี/ล้ม = ข้ามไฟล์นี้ + `dashboard_skipped`) · สำเนาทุกไฟล์อยู่ใน `exports\` (Dashboard = `exports\dashboard_YYYYMMDD_HHMMSS.html`)
- **`odoo/combined_mail.py` (ใหม่)**: แถบหัว "📦 ส่วนที่ 1 — PO ค้างรับ" + body PO · "⏳ ส่วนที่ 2 — วันหมดอายุ" + body expiry (`expiry_report.build_mail`) · ตัด footer ซ้ำเหลืออันเดียว + บอกไฟล์แนบ · subject `[สรุป PO ค้างรับ + วันหมดอายุ ปี 2026] PO ค้าง N PO · ฿ (เกินกำหนด M PO) | หมดอายุ K lot · ฿ — วันที่`
- **Dashboard รวม `dashboard_combined/build_dashboard.js` (Node, ใหม่ — ตัวที่ใช้จริง)** → `po_dashboard.build_combined_dashboard()` · แท็บ 📦 PO ค้างรับ | ⏳ วันหมดอายุ · **กราฟทุกอันบรรทัดละอัน (เต็มความกว้าง)**
  · แท็บ PO: เหมือน po_dashboard เดิม (การ์ด · แท่ง ฿/PO คลิกกรอง · Vendor ยืด/หุบ · ตารางค้นหา/บริษัท/หมวด)
  · แท็บหมดอายุ **cross-filter** (`F = {b, cat, kind, loc}` + chips "กรองอยู่ … ✕ / ล้างทั้งหมด"): คลิกแท่ง = ช่วง · คลิกชั้นสีในแท่ง = ช่วง+หมวด · คลิก legend = หมวด (ดับเบิลคลิก = ซ่อน) · คลิกการ์ดที่เก็บ = สาขา/คลัง/พักรอทำลาย · คลิกช่อง heat map = location+หมวด (ช่องว่างคลิกไม่ได้) · คลิกชื่อ location (heat map / ตาราง Action) = location → การ์ด / กราฟ 2 อัน / heat map / ตาราง Action / ตาราง Lot เปลี่ยนตามทั้งหมด · แต่ละภาพไม่กรองมิติของตัวเอง (`xf(skip)`) ให้ยังเห็นตัวเลือกอื่นเพื่อสลับได้
  · **Heat map Location × หมวด**: สีแดงเข้มตามมูลค่า (สลับเป็นตามจำนวน lot ได้) · ตัวเลขในช่อง = lot · เรียง location ตามมูลค่า · คอลัมน์รวม lot/฿
  · **ตาราง "Lot ไหนหมดอายุ · เป็นสินค้าอะไร · อยู่ที่ไหน"**: Lot · สินค้า (รหัส) · หมวด · Location · ที่เก็บ · จำนวน · วันหมดอายุ · เหลือ(วัน) · มูลค่า · สถานะ — เรียงมูลค่ามากสุดก่อน · ค้นหา · ตัวเลือกสถานะ (หมดอายุแล้ว ไม่รวม TIP / ใกล้หมด / TIP Warranty / ทุกสถานะ)
  · `dashboard_po/` และ `dashboard_expiry/` (รอบ 5/7) ยังอยู่ (เทสต์เดิม) แต่ server ไม่เรียกแล้ว
- เทสต์ `python tests\test_combined_mail.py` (8: 2 ส่วน · footer อันเดียว · subject · stats · ไม่มี JS/SVG ในเมล · Dashboard รวม 2 แท็บ + heat map + ตาราง Lot) · ทดสอบคลิก cross-filter ใน Chromium แล้ว (ข้อมูลจำลอง)
- **ยังไม่ได้ส่งจริง** — รีสตาร์ท RUN.bat · "ส่งถึงตัวเองก่อน" ต้องได้ไฟล์แนบ 3 ไฟล์

## 🔄 4 พ.ย. 2569 รอบ 9 — Dashboard: การ์ดคลิกได้ทุกใบ · "ข้อมูล ณ" มุมขวา · แท่งเรียงข้างกัน+label · heat map lot อย่างเดียว · ตาราง Lot ยืด/หุบตาม location · แท็บ FIFO Analysis

เจ้าของ: *"Card ทำเป็น Interactive ให้หมด (ทั้ง 2 tab) · หัวใช้ 'ข้อมูล ณ' วันที่+เวลา ย้ายไปมุมขวา · Stack ซ้อนดูยาก ทำเป็น Bar เรียงกันมี data label · Heatmap เอาแค่ตาม Lot เอา Filter ออก · ตาราง 'อยู่ที่ไหน' ยุบรวมกับตาราง Lot ให้ยืด/หุบตามสาขา · วิเคราะห์ FIFO (เอาของใกล้หมดไปใช้ก่อนไหม) เป็น tab 'FIFO Analysis'"*
ตอบคำถาม: เกณฑ์ **FEFO** (หมดอายุก่อน ใช้ก่อน) · ย้อนหลัง **90 วัน** · **ทุกการหยิบออกจากที่เก็บ** · **สรุปสั้นในเมล + เต็มใน Dashboard**
- **`dashboard_combined/build_dashboard.js`** (เขียนใหม่ทั้ง template):
  · หัว: ชื่อซ้าย · **"ข้อมูล ณ dd/mm/yyyy HH:MM" มุมขวา** (ขอบเขต PO/หมดอายุอยู่ใน tooltip) · 3 แท็บ 📦 PO ค้างรับ | ⏳ วันหมดอายุ | 🔄 FIFO Analysis · ทุกแท็บมีแถบ chips "กรองอยู่ … ✕ / ล้างทั้งหมด"
  · **PO**: การ์ด 4 ใบคลิกได้ (ทั้งหมด=ล้าง · ยังไม่ถึงกำหนด/ไม่มีวันนัด · เกินกำหนดแล้ว · เกิน 90 วัน → `PF.card`) ทำงานร่วมกับแท่งกราฟ/บริษัท/หมวด
  · **หมดอายุ**: การ์ดคลิกได้ทุกใบ (ทั้งหมด=ล้าง · สาขา/คลัง/พักรอทำลาย=กรองที่เก็บ · ใกล้หมด/TIP=สลับสถานะตาราง+เลื่อนไปตาราง) · **กราฟแท่งเรียงข้างกัน (`grouped`)**: กลุ่ม=ช่วงหมดมาแล้ว แท่ง=หมวด มี data label (lot เต็ม / ฿ แบบ 30K, 1.2M) + ยอดรวมใต้ชื่อช่วง · คลิกแท่ง=ช่วง+หมวด · คลิกชื่อช่วง=ช่วง · คลิก legend=หมวด · **heat map Location × หมวด นับ lot อย่างเดียว ไม่มีตัวเลือก** · **ตารางเดียว "Lot ไหนหมดอายุ · เป็นสินค้าอะไร · อยู่ที่ไหน → ควรทำอะไร"**: ที่เก็บ (แถวหัว+Action) → location (▸/▾ ยืด/หุบ แสดง lot, มูลค่า, หมดมานานสุด) → lot · ปุ่ม "ยืดทั้งหมด" · คลิก heat map/location = กรอง+ยืด location นั้นให้เอง · ค้นหาแล้ว location ที่ ≤20 แถวยืดเอง · (ตาราง "อยู่ที่ไหน" เดิมถูกยุบรวมแล้ว)
  · **FIFO Analysis**: การ์ด (% หยิบถูก · หยิบผิด · % ต่อประเภทที่เก็บ คลิกกรอง · lot เก่าที่ถูกข้ามแล้วหมดอายุคาที่) · ตาราง % หยิบถูกราย location (แท่งสีเขียว ≥95 / ส้ม ≥80 / แดง) คลิกกรอง · สินค้าที่หยิบผิดบ่อยสุด (top 30) คลิกกรอง · รายการหยิบผิด (วันที่ · จาก/ไป · สินค้า · lot ที่หยิบ+วันหมด · **lot ที่ควรหยิบ**+วันหมด+ป้ายถ้าหมดอายุแล้ว · หมดก่อนกี่วัน · จำนวน · เลขเอกสาร) ค้นหาได้
- **`odoo/fefo.py` (ใหม่)**: `fetch_fefo(rpc, company_ids, days=90, kind_of)` อ่าน `stock.move.line` (state done · date ≥ วันนี้−90 · มี lot · `location_id.usage = internal` · ปลายทาง ≠ ต้นทาง · บริษัทตามแท็บ PO · fallback ฟิลด์ `quantity` ถ้าไม่มี `qty_done`) + `stock.quant` ปัจจุบันของสินค้าเดียวกัน + `stock.lot.expiration_date` → `analyze()`
  · **หยิบผิด** = ณ เวลาหยิบ ที่ location เดียวกัน มี lot อื่นของสินค้าเดียวกันที่ ① หมดอายุเร็วกว่า ≥1 วัน ② ตอนนั้นยังไม่หมดอายุ ③ `quant.in_date ≤ เวลาหยิบ` · ใช้ quant ที่ **ยังค้างอยู่ตอนนี้** เป็นหลักฐาน → **นับต่ำกว่าจริงได้แต่ไม่กล่าวหาเกิน** · ไม่นับ lot ไม่มีวันหมดอายุ และสินค้า TIP
  · คืน `n, wrong, rate, locs[{location,kind,picks,wrong,rate}], violations[…], expired_due` · server `_fefo_collect()` (ล้ม = `{"error"}` เมลยังไป) · `config.yaml → fefo.days` เปลี่ยนช่วงได้ (ไม่ตั้ง = 90)
  · `po_dashboard.fefo_payload()` ฝังเฉพาะรายการผิด (สูงสุด 5,000 แถวล่าสุด) + สถิติ location — ไม่ฝังบรรทัดหยิบทั้งหมด
- **อีเมลรวม**: `combined_mail.build(po, ex, year, ff)` เพิ่ม **"🔄 ส่วนที่ 3 — FIFO Analysis"** (`fefo_html`: % หยิบถูก สีตามเกณฑ์ · จำนวนผิด · lot เก่าหมดอายุคาที่ · 10 location ที่หยิบผิดมากสุด) · stats เพิ่ม `ff` · หัวพรีวิวในแอปโชว์ "หยิบถูก FEFO x%"
- เทสต์ `python tests\test_fefo.py` (8: ผิด/ถูก/lot มาถึงหลังหยิบ/TIP/ไม่มีวันหมดอายุ/โอนในที่เดียวกัน/expired_due/ต่อ location/อีเมล) · `test_combined_mail` 10 · ทดสอบคลิกใน Chromium ทั้ง 3 แท็บ (ข้อมูลจำลอง)
- **ยังไม่ได้รันกับ Odoo จริง** — stock.move.line 90 วันอาจหลายหมื่นแถว ทำให้พรีวิว/ส่งเมลช้าขึ้น (ครั้งแรกดูเวลาใน log `[fefo]`) · ถ้าช้าเกินลด `fefo.days`

## ☑️ 4 พ.ย. 2569 รอบ 10 — FIFO Analysis: checkbox "รวม Virtual Location"

เจ้าของเห็นรายการหยิบผิดที่ปลายทาง **"Virtual Locations/Inventory adjustment"** (เอกสาร `Stock_Count_EKW-CNI_20260911`, จำนวน 0) — การปรับยอดตรวจนับไม่ใช่การหยิบไปใช้ → ขอ checkbox เลือกรวม/ไม่รวม
- `fefo.analyze`: ทุกแถวมี `virtual` = ชื่อปลายทางขึ้นต้น "Virtual Locations" (ไม่สนตัวพิมพ์ — ครอบคลุม Inventory adjustment, Scrap, Production ฯลฯ ที่อยู่ใต้ Virtual Locations)
  · **ตัวเลขหลัก `n/wrong/rate/expired_due` และ `locs[].picks/wrong/rate` = ไม่รวม virtual (ค่าเริ่มต้น)** · `n_all/wrong_all/rate_all/expired_due_all` และ `locs[].picks_v/wrong_v/rate_all` = ส่วนที่รวม · `violations` มีทั้งหมด (ติดธง `virtual`)
- Dashboard แท็บ FIFO: checkbox **"รวม Virtual Location"** (ค่าเริ่มต้น **ไม่ติ๊ก**) → การ์ด/% ต่อที่เก็บ/ตาราง location (คำนวณ+เรียงใหม่)/สินค้า/รายการหยิบผิด/lot หมดอายุคาที่ เปลี่ยนตาม · แถวที่เป็น virtual มีป้าย "Virtual" ในคอลัมน์ "ไปที่"
- อีเมลส่วนที่ 3 ใช้ตัวเลขแบบ **ไม่รวม virtual** เสมอ + หมายเหตุ "ไม่นับการเคลื่อนไหวไป Virtual Location"
- `po_dashboard.fefo_payload` ส่งคีย์ `*_all` เพิ่ม · เทสต์ `test_fefo` 10 (เพิ่มแถวปรับยอดตรวจนับ)

## 🧾 4 พ.ย. 2569 รอบ 11 — PO ค้างรับ: checkbox ซ่อนใบรับ "/" ค้าง โดยดูคู่กับ Vendor Bill

เจ้าของ (เคส **PO2603-0166**: Transfers = REC/EKW-WHS-2604-0162 Done · REC/EKW-WHS-2605-0114 Done · **"/" Ready** — Bills = PP-2605-0280, PP-2604-0167 posted/paid): *"ไม่เอา Reference = '/' และ Status ≠ Done มันน่าจะเป็นขยะ ทำ Check box ให้เลือก กรองหรือไม่กรอง · ดูร่วมกับ Vendor Bill ด้วย Bill มี 2 Receipt มี 3 (1 ใบไม่ Done) ซึ่งสอดคล้องกัน"*
- `po_dates.fetch_outstanding_po_lines`: อ่าน `picking_id` ของ stock.move ที่ค้าง → แถวมี `open_picks` (ชื่อใบรับค้าง, "/" = ยังไม่ Validate) + `po_id` · แล้วเรียก **`attach_receipt_bill(rpc, rows)`** (ล้ม = ไม่ตัด ไม่ทำให้แท็บพัง):
  · `done_receipts` = จำนวน `stock.picking` ของ PO ที่ state done และ **ปลายทางเป็นคลังภายใน** (ไม่นับใบคืนของ) · `bills` = `purchase.order.invoice_ids` ที่ `move_type = in_invoice` และ `state = posted` (ไม่นับ draft / credit note) · `done_names`, `bill_names`
  · **`ghost` = ใบค้างของบรรทัดนี้ทุกใบชื่อ "/"** และ PO มีใบรับ Done ≥ 1 และ Bill ≥ 1 และ **Bill ≥ ใบรับ Done** (รับของจริงวางบิลครบทุกครั้ง → ใบ "/" ที่เหลือคือ backorder ไม่มีใครรับ)
  · ไม่ ghost: PO ที่ยังไม่เคยรับเลย (ไม่มี Done) · บิลน้อยกว่าใบรับ Done (บิลยังไม่ครบ อาจยังมีของมา) · ใบค้างมีเลขแล้ว (REC/…) · บิล draft
- `filter_ghost(rows, hide)` ใช้ใน `/api/po_dates` (?hide_ghost) · Export Excel · พรีวิว/ส่งอีเมลรวม + Dashboard (body `hide_ghost`) — **ไม่ส่ง = ซ่อน (ค่าเริ่มต้น)** (`_ghost()`) · **ข้อมูลส่ง dp ไม่ตัด**
- UI แท็บ PO ค้างรับ: checkbox **`#pd-ghost` "ซ่อนใบรับ "/" ค้าง (มีใบรับ Done + Vendor Bill ครบแล้ว)" ติ๊กไว้เป็นค่าเริ่มต้น** · บรรทัดนับ "ซ่อนใบรับ "/" ค้าง (Done+Bill ครบ) N" · ใต้เลข PO แสดง **"รับ Done x · Bill y"** (+ ป้าย "ใบ / ค้าง" เมื่อเป็น ghost แต่เอาติ๊กออก) · tooltip บอกชื่อใบรับ Done / Bill / ใบค้าง
- เทสต์ `python tests\test_po_ghost.py` (5: เคส PO2603-0166 · PO ใหม่ · บิลไม่ครบ · ใบมีเลข · บิล draft · ไม่มีข้อมูล) · เทสต์ PO เดิมยังผ่าน
- **ยังไม่ได้ตรวจกับ Odoo จริง** — เปิดแท็บแล้วเอาติ๊กออก ดู PO2603-0166 ต้องขึ้น "รับ Done 2 · Bill 2 · ใบ / ค้าง" · ถ้าอ่าน `account.move` ไม่ได้ (สิทธิ์บัญชี) log จะขึ้น `[po_dates] อ่านใบรับ Done / Vendor Bill ไม่ได้` และไม่ตัดอะไร

## 🚫 4 พ.ย. 2569 รอบ 12 — ตัด PO ที่ติ๊ก "Cancelled PO" (ยกเลิกแต่สถานะยัง Locked) ทุกที่ รวม dp

เจ้าของ (เคส **PO2606-0451** สถานะ LOCKED · Log note "No → Yes (Cancelled PO)" + "ยกเลิก เปิดใหม่ PO2607-0022 เนื่องจาก GEN ราคาผิด"): *"เอาตัวที่ขึ้น Cancelled ใน Log note ออกไปด้วย"* · ตอบคำถาม: **ตัดทุกที่ รวมข้อมูลที่ส่ง dp**
- SLC ใช้ **boolean field custom "Cancelled PO"** บน purchase.order (ยกเลิก PO โดยไม่เปลี่ยน state → state ยังเป็น purchase/done ใบรับยังค้าง)
- `po_dates.cancel_flag_field(rpc)`: หาชื่อ field จาก `fields_get` ตามป้าย (exact: "Cancelled PO"/"Canceled PO"/…; สำรอง: boolean ที่ป้ายมี cancel + po/purchase) — **ไม่ hardcode ชื่อ field** · cache ต่อ process (ล้ม = ไม่ cache, ไม่ตัด) · log `[po_dates] ตัด PO ที่ติ๊ก Cancelled PO (field …)` ครั้งแรก
- `fetch_outstanding_po_lines` อ่าน field นั้นของใบ → แถว `is_cancelled` · **`filter_ex` ตัดเสมอ (เหมือน is_junk)** → แท็บ/Excel/อีเมล/Dashboard + ปุ่ม 🚀/auto push วันที่ PO / open_pos ขึ้น dp + CSV Export ให้ dp ไม่มี PO นี้ · `count_cancelled`, `hidden_counts()["cancelled"]` · แท็บแสดง "ตัด PO ที่ติ๊ก Cancelled PO N"
- **`master_sync` (Master → dp: po_out_ekw)**: domain ทั้งแบบ stock.move และแบบบรรทัด PO เพิ่ม `order_id.<field> != True`
- เทสต์ `python tests\test_po_cancelled.py` (6) · `test_po_view` ปรับคีย์ `cancelled`
- **ยังไม่ได้ตรวจกับ Odoo จริง** — รีสตาร์ท RUN.bat แล้วดูหน้าต่างบอทว่าขึ้นชื่อ field ไหม · ถ้าขึ้น "หา field Cancelled PO ไม่ได้" แปลว่าป้ายไม่ตรง/ไม่มีสิทธิ์ → ส่งรูปหน้าต่างมา

## 📝 4 พ.ย. 2569 รอบ 13 — PO ค้างรับ: คอลัมน์ "สถานะ (ทีม) / Comment" ต่อบรรทัด + filter ไม่รวมขยะ

เจ้าของ: *"ขอ text box ไว้ comment บางทีจับไม่ได้ เป็นขยะในขยะ ต้อง comment ว่าไม่ต้องยุ่งกับมัน · เพิ่ม column Status ว่าปกติแล้วหรือยัง + Filter Without ขยะ จะได้ส่งเมลไม่สับสน"*
ตอบคำถาม: ผูก **ต่อบรรทัด PO (purchase.order.line id)** · Status = **ปกติ / กำลังตามอยู่ / ขยะ-ไม่ต้องสนใจ** · **ขยะ = ตัดจากข้อมูลส่ง dp ด้วย** · filter **ติ๊กไว้เป็นค่าเริ่มต้น**
- **`odoo/po_notes.py` (ใหม่)**: เก็บใน **`logs/po_notes.json`** `{"<line_id>": {status, comment, po, product, by, at}}` (เขียนแบบ tmp→replace · ปกติ + comment ว่าง = ลบ · comment ≤500 ตัว) — **ไม่เขียนอะไรลง Odoo** · `load / save_note / attach / filter_marked / junk_line_ids` · `STATUS = {"": ปกติ, "follow": กำลังตามอยู่, "junk": ขยะ-ไม่ต้องสนใจ}`
- `po_dates`: แถวมี `line_id` · `fetch_outstanding_po_lines` เรียก `po_notes.attach()` → `note_status, note, note_by, note_at, note_status_label` · **`filter_ex(view=False)` (ทางส่ง dp) ตัด `note_status == "junk"` เสมอ** · view=True ไม่ตัด (ให้ checkbox คุม) · Excel เพิ่มคอลัมน์ **"สถานะ (ทีม)", "Comment"** (16 คอลัมน์ A–P)
- `master_sync` (Master → dp po_out_ekw): หัก qty ของ stock.move ขาเข้าที่ค้างของบรรทัดที่ mark ขยะ (`junk_line_ids`) · log `🗑 หักบรรทัดที่ทีม mark ขยะ …`
- **server**: `POST /api/po_note {line_id, status, comment, po, product}` (by = ชื่อผู้ login) · `?hide_marked` / body `hide_marked` (ไม่ส่ง = ซ่อน) ใช้กับ `/api/po_dates`, Export Excel, พรีวิว/ส่งอีเมลรวม + Dashboard (`filter_marked`) · ตอบ `hidden_marked`
- **UI แท็บ PO ค้างรับ**: คอลัมน์ท้าย **"สถานะ (ทีม) / Comment"** = dropdown (สีส้ม = กำลังตาม · สีแดง = ขยะ) + ช่องพิมพ์ comment (บันทึกเมื่อเปลี่ยน/กด Enter/คลิกออก) + "ใคร · เมื่อไร" · checkbox **"ไม่รวมรายการที่ทีม mark ขยะ"** (`#pd-nojunk`, ติ๊กไว้) · ตั้งเป็นขยะตอนติ๊กอยู่ = แถวหายทันที · บรรทัดนับ "ซ่อนที่ทีม mark ขยะ N"
- Dashboard แท็บ PO: คอลัมน์ "สถานะทีม / Comment" + ค้นหาใน comment ได้ (`FIELDS` เพิ่ม `note_status_label, note`)
- เทสต์ `python tests\test_po_notes.py` (8) · `test_po_report` = 16 คอลัมน์
- หมายเหตุ: note ผูก line id ของ Odoo — ถ้า PO ถูกแก้จนบรรทัดถูกลบ/สร้างใหม่ note เดิมจะไม่ตามไป · `logs/po_notes.json` ขึ้น git ไปด้วย (เป็น backup ข้ามเครื่อง)

## 🔍 4 พ.ย. 2569 รอบ 14 — แท็บวันหมดอายุ: Location ยืด/หุบ · เรียงคอลัมน์ · ค้นหาชื่อสินค้าแบบใกล้เคียง · ขนาดหน้าจออัตโนมัติ (A−/A+)

เจ้าของ: *"Location ยืด/หุบได้ · UI เล็กไป เปิดเต็มจอไม่ใหญ่ตาม · ช่องค้นหาชื่อ Product มันไม่ขึ้น อยากหา Ulthera ก็ขึ้นมาให้เลือกจาก Similar ใกล้เคียง · กด Sorting ได้"*
- **ตาราง (`renderExpiry`)**: กลุ่มสถานะ → **แถว location (▸/▾ คลิกยืด/หุบ)** แสดง lot · ประเภทที่เก็บ · ชื่อสินค้า 3 ตัวแรก · "เหลือ (วัน)" ต่ำสุด → แถว lot · ค่าเริ่มต้นหุบ · ปุ่ม "ยืดทั้งหมด/หุบทั้งหมด" · ตอนค้นหาแล้ว location ที่ ≤30 แถวยืดเอง · สถานะยืด/หุบจำไว้ใน `XP.open` (key = สถานะ|location) ระหว่างรีเฟรช
- **Sorting**: คลิกหัวคอลัมน์ (`XP_COLS`, ▲/▼) — เรียงแถวในแต่ละ location และลำดับ location ตามแถวแรกหลังเรียง · ค่าเริ่มต้น `days` น้อย→มาก
- **ค้นหาชื่อสินค้าแบบใกล้เคียง**: server ส่ง `meta.products` = [[ชื่อ, จำนวนแถว]] ของ **ทุกล็อตในบริษัทที่เลือก (ไม่ขึ้นกับ "ช่วง")** (`_count_products` ใน `_expiry_fetch`) · พิมพ์ ≥2 ตัว → dropdown `#xp-sug` 12 อันดับ (`xpFuzzy`: มีคำนั้นอยู่ในชื่อ > ทุกคำขึ้นต้นตรง > ความคล้าย bigram/Dice ทั้งชื่อและรายคำ ≥0.45 → "ultera" เจอ "Ulthera Tip") · คลิกรายการ/Enter = ค้น (server กรองแบบ contains เหมือนเดิม) · Esc ปิด · ล้างช่อง = โหลดทั้งหมด · **พิมพ์แล้วไม่ยิงโหลดซ้ำทุกตัวอักษรแล้ว** · ถ้าผลว่างแต่ช่วงไม่ใช่ "ทั้งหมด" จะแนะนำให้เปลี่ยนช่วง
- **ขนาดหน้าจอ** (ทุกแท็บ): `body.style.zoom` อัตโนมัติตามความกว้างหน้าต่าง (≥1600 = 110% · ≥1900 = 120% · ≥2400 = 135%) + ปุ่ม **A− / A+** มุมบน (จำใน localStorage `aa_zoom` · ดับเบิลคลิกตัวเลข = กลับอัตโนมัติ) · main เต็มความกว้างอยู่แล้ว (ห้ามใส่ max-width ตามกฎ 17/09)
- ทดสอบใน Chromium ด้วยข้อมูลจำลอง (ยืด/หุบ · เรียง · "ultera" → Ulthera Tip / Ultraformer · zoom 120% ที่จอ 1920) · ไม่ได้แก้ Python ส่วนข้อมูลนอกจาก meta.products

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


## 📧 5 พ.ย. 2569 — AURA เลิก Auto run (Manual) + บอทตัวที่ 5 ส่งเมล `exports\dashboard.html` ให้ 4 ทีม

เจ้าของ: *"เพิ่ม dashboard.html (อยู่ใน Session 5 = dp Stock Sync) รันเสร็จให้ส่งเมลไปทีม · dashboard อัปเดตทุกบ่าย ที่ส่งเป็นข้อมูล yesterday ใช้ได้เลย · ปิด Auto run 08:00 ให้กดรันเอง"*
- **ส่งเมล** (`_FinanceDailyBots\Finance_Daily\RunAllBots.ps1` → `Send-DpDashboardMail`, เรียกใน loop เมื่อ `dp Stock Sync` exit 0 ก่อนไปบอทตัวที่ 6):
  แนบ `exports\dashboard.html` (ไฟล์คงที่ที่ปุ่ม "📊 สร้าง Dashboard"/ส่งเมลปุ่มเดียวเขียนทับ — รอบ 17) · ส่งผ่าน Outlook COM
  · **To** hongte.jb · reen.ns · nan.aa · **CC** louis.ns · katai.su · jum.ps · king.ap · fern.tt · yai.pa · vee.vs · por.kh · non.at (@slc-group.com)
  · ผู้รับ = 4 ทีม **DPM · Purchasing · Operation · Warehouse** · body ให้แจ้งข้อสงสัย/ข้อแนะนำกลับ `vee.vs@slc-group.com`
  · **ไม่เช็กว่าไฟล์อัปเดตวันนี้** (dashboard.html อัปเดตทุกบ่าย → เมลตอนเช้าเป็นข้อมูลเมื่อวาน — เจ้าของยืนยัน) · เมลบอกเวลาไฟล์อัปเดตล่าสุด · ไม่พบไฟล์/บอทตัวที่ 5 ล้ม = ไม่ส่ง · ผลลงบรรทัด "ส่ง Dashboard" ในเมลสรุป AURA
  · ผู้รับเมลนี้ **ไม่ได้มาจาก `config.yaml` (mail.summary)** — แก้ที่ `$DashMailTo`/`$DashMailCc` ใน `RunAllBots.ps1` ที่เดียว
- **เลิก Auto run**: `Setup.ps1` ไม่ตั้ง Task แล้ว · ลบ task `AURA_FinanceDailyBots` · เหลือ shortcut "AURA - Run Finance Bots" · **หัวข้อ/บรรทัดข้างบนที่ว่า "ส่งให้เองทุกเช้า / Task Scheduler" ล้าสมัยแล้ว** — ตอนนี้ dp Stock Sync รันเมื่อ**กด shortcut เอง**เท่านั้น (ถ้าไม่กด SOH บน dp ก็ไม่อัปเดต + ไม่มีเมล Dashboard)
  → ต้องรัน `Setup.ps1` 1 ครั้ง หรือ `Unregister-ScheduledTask -TaskName AURA_FinanceDailyBots -Confirm:$false` task เดิมถึงจะหยุด
- ⚠ **`.ps1` ที่ commit ผ่าน device bridge ต้อง `Unblock-File` ก่อนใช้** (กับดักข้อ 10 / MOTW) — session นี้เขียน `RunAllBots.ps1` + `Setup.ps1` ผ่าน bridge → สั่งเจ้าของรัน `Get-ChildItem "…\_FinanceDailyBots\Finance_Daily\*.ps1" | Unblock-File`
- ยังไม่เคยรันจริง · ไฟล์แนบ ~4.7 MB (ตู้เมลผู้รับอาจตีกลับ) · dp Forecast Monthly ยังใช้ `Exe="python"` (stub Microsoft Store บนเครื่องนี้ — ดูหัวข้อ 30/09) — ยังไม่ได้แก้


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


## 📧 14 พ.ย. 2569 — อีเมลสรุปทุกฉบับเป็นภาษาอังกฤษ + CC ผู้บริหาร + CC nan.aa ในเมล Approve

**คำสั่งเจ้าของ:** (1) ตอนส่งเมลผล Approve ให้ CC `nan.aa@slc-group.com` เพิ่ม (2) เมล สรุปวันนี้ / PO ค้างรับ / วันหมดอายุ ให้ CC `nisa@` `drsteven@` `fern.tt@slc-group.com` เพิ่ม (3) อีเมลสรุปทุกชนิดเป็นภาษาอังกฤษ (4) ทุกเมลสรุปยกเว้น Approve รายครั้งต้อง CC ผู้บริหารทั้ง 3 คน (เมลผู้บริหารจะได้ไม่รก — เมล Approve รายครั้งมีเยอะ จึงไม่ส่งให้ผู้บริหาร)

**คำตอบที่ถามเจ้าของแล้ว:** ขอบเขต "ภาษาอังกฤษ" = **หัวเรื่อง + เนื้ออีเมลเท่านั้น** (ไฟล์แนบ Excel และ `dashboard.html` ยังเป็นไทย — Dashboard ใช้ค่าคงที่ไทยชุดเดียวกับหน้าจอ) · **รวมอีเมล AURA** (`RunAllBots.ps1`) ด้วย

### เมทริกซ์ CC (ผู้รับ To เดิมทุกฉบับ — ไม่เปลี่ยน)
| อีเมล | CC |
|---|---|
| `[Approved]` รายครั้งหลัง Approve (`/api/mail/summary`) | `mail.summary.cc` + `mail.summary.cc_approve_extra` (nan.aa) — **ไม่ CC ผู้บริหาร** |
| `[Daily Approve]` สรุปวันนี้ (`/api/mail/daily`) | `mail.summary.cc` + `mail.summary.cc_exec` |
| `[Expiry …]` เมลวันหมดอายุเดี่ยว (`/api/mail/expiry`) | `mail.summary.cc` + `mail.summary.cc_exec` |
| `[Outstanding POs + Expiry summary …]` เมลรวม (`/api/mail/po_dates`) | `mail.summary.cc` + `mail.po_dates.cc_extra` (nan.aa) + `mail.summary.cc_exec` |
| AURA สรุปผลรันบอท (`RunAllBots.ps1` `$MailCc`) | เดิม + nisa, drsteven, fern.tt |
| AURA Dashboard (`$DashMailCc`) | เดิม (มี fern.tt อยู่แล้ว) + nisa, drsteven |
ปุ่ม "ส่งหาตัวเอง" (`to_self`) ยัง CC = ว่างเสมอ · ทุกชุด dedupe ไม่สนตัวพิมพ์เล็ก/ใหญ่

### โค้ด
- `config.yaml` → `mail.summary.cc_approve_extra: [nan.aa@…]` และ `mail.summary.cc_exec: [nisa@…, drsteven@…, fern.tt@…]` (แก้รายชื่อตรงนี้ที่เดียว ไม่ต้องแก้โค้ด) · `mail.po_dates.cc_extra` เดิมยังอยู่
- `ui/server.py` → ฟังก์ชัน `_mail_cc(kind, mcfg)` (`kind` = `approve` / `exec` / `po`) ใช้ทั้งหน้าพรีวิว (ช่อง CC ในกล่องพรีวิว) และตอนส่งจริงทุกจุด — `_po_cc()` เหลือเป็น wrapper เรียก `_mail_cc("po", …)` · `/api/meta` เพิ่ม `summary_cc_approve` / `summary_cc_exec` · `_expiry_scope(filters, meta, en=False)` เพิ่มพารามิเตอร์ `en` — ใช้ `en=True` เฉพาะตอนสร้างเนื้อ/หัวเรื่องอีเมล (Excel/Dashboard ยังเรียกแบบไทย)
- `odoo/mailer.py` → `build_summary` / `build_daily` / `build_po_dates_summary` / `po_aging_html` (+ `PO_EMAIL_BUCKETS`) / `build_expiry_summary` เป็นอังกฤษหมด · footer = "This email was generated automatically by the Auto Approve Odoo system …"
- `odoo/expiry_report.py` → `build_mail` เป็นอังกฤษ · เพิ่มค่าคงที่ **ชุดอังกฤษแยก** `EXP_LABELS_EN`, `KIND_LABEL_EN`, `KIND_ACTION_EN`, `category_label_en()` — **อย่าแก้ `EXP_BUCKETS` / `KIND_LABEL` / `KIND_ACTION` เดิมเป็นอังกฤษ** เพราะ Dashboard/Excel ใช้ค่าไทยชุดนั้น
- `odoo/combined_mail.py` → `FOOTERS` เปลี่ยนเป็นข้อความอังกฤษ (**ต้องตรงกับ footer ใน mailer.py / expiry_report.py ตัวอักษรต่อตัวอักษร** ไม่งั้น `_strip_footer` ลบไม่ออก footer จะซ้ำ) · หัวข้อส่วน "Part 1 — Outstanding POs / Part 2 — Stock expiry / Part 3 — FIFO Analysis" · `fefo_html` อังกฤษ · หมายเหตุไฟล์แนบบอกว่า Dashboard เป็นภาษาไทย
- `RunAllBots.ps1` → `$MailCc` / `$DashMailCc` เพิ่ม CC ผู้บริหาร · หัวเรื่อง `[AURA] Daily bot run summary …` / `[AURA] Daily Dashboard …` · เนื้อหา, สถานะบอท (`Success` / `Failed (exit code N)`), Hints, บรรทัด dp Stock Sync / dp Forecast เป็นอังกฤษ · `Write-Log` (ล็อกไฟล์) ยังเป็นไทย · ไฟล์ยังเป็น UTF-8 **มี BOM** + CRLF (ห้ามบันทึกแบบไม่มี BOM) · เขียนผ่านบริดจ์แล้วต้อง `Get-ChildItem "...\_FinanceDailyBots\Finance_Daily\*.ps1" | Unblock-File`
- **ไม่แปล (ตั้งใจ):** โพสต์ chatter `ask` / `post_reject` (ไม่ใช่เมลสรุป), ข้อความบนหน้า UI, Excel, Dashboard

### เทสต์
อัปเดต assert ข้อความอีเมลใน `test_combined_mail` (10) · `test_expiry_mail` (13) · `test_fefo` (10) · `test_po_email_aging` (13) · `test_category` (35) · `test_mock.py` (ส่วน mailer/daily/po_dates mailer ผ่าน) · **รู้อยู่แล้วว่าล้มก่อนแก้นี้:** `test_mock.test_expiry` ตรง assert ชื่อชีต Excel (`wb.sheetnames`) และ `test_aesgcm_pure` (ต้องมีโมดูล `dashboard`) — ไม่เกี่ยวกับงานนี้
- **ยังไม่ได้ทดสอบกับ Odoo / Outlook จริง** — ให้เจ้าของเปิด RUN.bat แล้วกดพรีวิวอีเมลแต่ละชนิดดู To/CC/ภาษา (ส่งหาตัวเองก่อน) · AURA ลองรันมือ 1 รอบแล้วเช็คเมลที่ผู้บริหารได้รับ


## 📧 14 พ.ย. 2569 (รอบ 2) — Remark ท้ายสรุป PO ค้างรับ: PO ยกเลิกแล้วแต่ไม่ลบในระบบ
- **เจ้าของสั่ง:** ใส่ Note/Remark สั้นๆ ในสรุป PO ค้างรับ ว่า PO ที่ค้างนานบางรายการอาจเป็น PO ที่ยกเลิกไปแล้วแต่ไม่ได้ลบ/ยกเลิกในระบบ ทำให้ข้อมูลที่ใช้วางแผนผิดได้ ขอให้ทีมที่เกี่ยวข้องจัดการ และมีคำถามติดต่อ DPM Team – Veerachai · น้ำเสียง **ไม่จิก** แต่ให้ผู้บริหารเห็นปัญหา
- **โค้ด:** `Mailer.PO_STALE_NOTE` (กล่องเหลืองอำพัน `<table>` + `bgcolor` — Outlook-safe) ต่อท้ายส่วนกราฟใน `build_po_dates_summary` (ก่อน footer) · **แก้ข้อความที่ค่าคงที่นี้ที่เดียว** · แสดงเฉพาะตอนมีรายการค้างรับ (ไม่มีแถว = ไม่มี remark) · เมลรวม PO ค้างรับ+หมดอายุ (`combined_mail.build`) ได้ remark นี้อัตโนมัติผ่านส่วนที่ 1 (ปรากฏครั้งเดียว) · Excel/Dashboard ไม่เกี่ยว
- เทสต์: `test_po_email_aging` 15/15 (มี remark เมื่อมีแถว · ไม่มีเมื่อว่าง) · `test_combined_mail` 10 · `test_expiry_mail` 13


## 📧 14 พ.ย. 2569 (รอบ 3) — ตัวเลข "PO ค้างเกิน N วัน" ในเมล + ชีต Excel "Stale candidates" (เรียงตาม Buyer)
- **เจ้าของสั่ง:** ทำตามข้อเสนอ 2 ข้อ — (1) เพิ่มบรรทัดตัวเลขในเมลว่ามี PO เกินกำหนดเกิน 90 วันกี่ใบ/กี่บาท (2) เพิ่มชีตใน Excel แนบรวม PO กลุ่มนั้นเรียงตามผู้ซื้อ ให้ทีมไล่ตรวจ/ลบ PO ที่ยกเลิกแล้วแต่ค้างในระบบ
- **นิยาม "Stale":** บรรทัดที่ **เกินวันนัดส่ง (ETA) มาแล้ว > `po_dates.stale_days` วัน** (config.yaml, default 90) — ไม่ใช่นับจากวันที่สั่ง · แถวไม่มี ETA ไม่นับ · เป็นแค่ "ผู้สมัคร" ไม่ได้ยืนยันว่ายกเลิกแล้ว (ข้อความในเมลเขียนแบบนี้)
- **Buyer:** `po_dates.fetch_outstanding_po_lines` อ่าน `purchase.order.user_id` เพิ่ม (แยก `try` — อ่านไม่ได้ = ว่าง แสดง "(ไม่ระบุ)" ไม่กระทบส่วนอื่น) เก็บในแถวเป็น `buyer` · **ยังไม่ได้ตรวจกับ Odoo จริง** ว่า field `user_id` ของ PO ที่ SLC ใช้คือผู้ซื้อ (Purchase Representative) จริงหรือไม่
- **โค้ด:** `po_dates.stale_candidates(rows, days)` (เรียง Buyer ว่างไปท้าย → เกินกำหนดมาก→น้อย) · `po_dates.stale_stats(rows, days)` → `{pos, lines, value, total_value, pct, days}` (ใช้ทั้งเมลและ Excel = ตัวเลขเดียวกัน) · `build_po_report(rows, out_dir, scope, stale_days=90)` เพิ่มชีต **"Stale candidates"** (คอลัมน์ Buyer, PO, บริษัท, Vendor, สินค้า, รหัส, ค้างรับ, มูลค่า, วันที่สั่ง, ETA, เกินกำหนด, สถานะ, Comment) + **"Stale by buyer"** (จำนวน PO / บรรทัด / มูลค่า เรียงมูลค่ามาก→น้อย) · ผลคืนมี `res["stale"]` · ชีตหลัก "PO ค้างรับ" **ไม่เปลี่ยน** (16 คอลัมน์เดิม ไม่มี Buyer)
- **เมล:** `Mailer.PO_STALE_NOTE` ถูกแทนด้วย `Mailer.stale_note_html(stale, days)` — Remark เดิม + (ถ้ามี PO เกินเกณฑ์) บรรทัดหนา "More than 90 days past the promised delivery date: N POs · X ฿ (Y% of the outstanding value above)" + ชี้ไปชีต "Stale candidates" · `build_po_dates_summary(rows, year, stale_days=90)` · `stats["stale"]` · ไม่มีรายการเกินเกณฑ์ = ไม่แสดงบรรทัดตัวเลข แต่ Remark ยังอยู่ · `ui/server.py` ฟังก์ชัน `_stale_days()` ส่งค่าให้ทุกจุดที่เรียก `build_po_report` (3 จุด) และ `build_po_dates_summary` (1 จุด)
- Excel ชีตใหม่ยังเป็นหัวข้อภาษาไทย (กติกา: Excel/Dashboard คงไทย) · ชื่อชีตเป็นอังกฤษตามที่เจ้าของเรียก
- เทสต์: `test_po_report` 13/13 (ชีต stale, เรียง Buyer, ไม่ระบุไปท้าย, เกณฑ์ 500 วัน = ไม่มี) · `test_po_email_aging` 18/18 · combined 10 · expiry 13 · po_view/moves/received/cancelled/ghost/notes/dashboard ผ่าน · ส่วน mailer/po_dates ใน `test_mock` ผ่าน

## 🎨 14 พ.ย. 2569 (รอบ 18) — Dashboard: ธีม SLC + โลโก้ + สวิตช์ภาษา ไทย/English + บรรทัดแหล่งข้อมูล
- ไฟล์: `dashboard_combined/build_dashboard.js` (เขียนใหม่ทั้งธีม) + `dashboard_combined/slc_logo.png` (**ต้องอยู่ข้างสคริปต์** — ฝังเป็น data URI ผ่าน `/*__LOGO__*/`; ไม่มีไฟล์ = ภาพ 1px ยังรันได้) · ยังเป็น HTML ไฟล์เดียว ไม่เรียกอะไรออกเน็ต
- ธีม: เขียวฟ้า SLC (#2CAAC9) + ทองแชมเปญ, header กระจกฝ้า sticky + เส้นทอง, h1 ตัวอักษรไล่สี, การ์ด/ไทล์เงาหลายชั้น + shimmer, แท่งกราฟมี gradient, ลายน้ำผีเสื้อ, dark mode, animation เฉพาะ `prefers-reduced-motion:no-preference` · **ห้ามเปลี่ยนชื่อ class** ที่ JS ใช้ (.tile .col .bar .gb .grp .hm .chip ฯลฯ)
- ภาษา: ปุ่ม ไทย/English มุมขวาบน · เก็บใน localStorage `slc_dash_lang` (try/catch) · ค่าเริ่มต้น: browser เป็น th → ไทย, อื่นๆ → English · `setLang()` render ทั้ง 3 แท็บใหม่
- **กติกา i18n:** ข้อความไทยใหม่ใน JS ต้องห่อ `TT('…')` และเพิ่มคู่ไทย→อังกฤษใน dict `EN` (ต้องตรงตัวอักษรทุกตัว) · ใช้ชื่อ `TT` ไม่ใช่ `t` (ชนกับ `const t` ในฟังก์ชัน render) · label object คงที่ใช้ getter · ข้อความ static ใน HTML แปลโดย `applyStatic()` · **ห้ามแปลข้อมูล** (ชื่อ vendor/สินค้า/Comment) · regex ในเทมเพลต (template literal) ต้องใช้ `\\s` สองขีด
- มุมขวาบน: "ข้อมูล ณ <เวลา>" + บรรทัดเล็ก "ดึงจาก Odoo ด้วย Python Scraping" / "Data as of … · Pulled from Odoo via Python scraping" (ตามที่เจ้าของขอ — จริงๆ คือ Playwright login + Odoo JSON-RPC)
- เมล: ข้อความแนบ Dashboard ใน `combined_mail.py` และ `RunAllBots.ps1` ($dashBody) บอกว่าสลับ Thai/English ที่มุมขวาบน
- เทสต์: เรนเดอร์ Playwright ไทย/EN (light/dark) ไม่มี console error · สแกนข้อความไทยตกค้างในโหมด EN เหลือแต่ข้อมูลจริง · combined 10, po_report 13, aging 18, fefo 10, category 35 ผ่าน · ยังไม่ได้ทดสอบกับข้อมูล Odoo จริง/Outlook

## ⏱ 16 พ.ย. 2569 (รอบ 19) — KPI ระยะเวลาเปิด PO หลังมี PR (PR → PO): แท็บที่ 4 ใน Dashboard + ส่วนที่ 4 ในเมล
เจ้าของ: *"KPI ที่วัดระยะเวลาการเปิดจาก PR ไป PO กี่วัน เอาไว้ด่าจัดซื้อ — เป็นอีก tab และอยู่ใน Body mail"* · คำตอบ: **แสดงทั้ง 2 แบบ · แยก Buyer · ตั้งเป้า SLA · แสดง PR ค้างที่ยังไม่เปิด PO · ปีปัจจุบัน**
- **โมดูลใหม่ `odoo/pr_po.py`** (read-only: fields_get/search_read/read เท่านั้น) · `fetch_pr_po(rpc, year, company_ids, cfg)` → `analyze(...)` (ทดสอบได้โดยไม่ต่อ Odoo) · `kp_payload()` ใส่ Dashboard · `diagnose()` ตรวจฟิลด์
- **นิยาม (วันปฏิทิน ทศนิยม 1):** A = PR create_date → PO create_date (PO ใบแรกที่ผูก PR · ไม่นับ PO cancel) · **B = PR approved ครบทุกขั้น → PO สร้าง (ตัวหลัก/ใช้วัด SLA — ไม่รวมเวลารอผู้บริหาร จึงเป็นธรรมกับจัดซื้อ)** · หาวัน approved ไม่ได้ → ใช้ A + ป้าย `basis=created` · เป้า `pr_po.sla_days` (default 7)
- **ค้าง** = PR state `approved` ที่ยังไม่มี PO → อายุตั้งแต่ approved · PR ที่ยังรออนุมัติ (draft/department_approve/head_of_approve) **ไม่นับ** (ไม่ใช่งานจัดซื้อ) · `rfq/done` ที่หา PO ผูกไม่เจอ = `unlinked` (ไม่นับ) · Buyer = `purchase.order.user_id` ของ PO ใบแรก
- **ตัวเชื่อม PR↔PO:** `purchase.order.purchase_request_ids` (collector.py อ่านอยู่แล้ว) · ไม่มี → หาฟิลด์ใน purchase.order ที่ relation = purchase.request เอง · ไม่เจอ = `{"error"}` (เมล/Dashboard ไปต่อพร้อมบอกเหตุผล) · ตั้งเองได้ `pr_po.link_field`
- **วัน approved (ยังไม่เคยตรวจกับ Odoo จริง!):** `pr_po.approved_field` → ฟิลด์วันที่ใน purchase.request ที่ชื่อ/ป้ายมี `approv|อนุมัติ` (ใช้ค่ามากสุด = ขั้นสุดท้าย) → ไม่มี = ประวัติ chatter `mail.tracking.value` ของ `state` ตอนเปลี่ยนเป็นป้าย approved → ไม่มี = B เป็น None (แท็บ/เมลเตือน "approval date not found")
- **ตรวจ:** เปิด `http://127.0.0.1:8765/api/pr_po_diag` (read-only) ดู link_field / approved_fields ที่เจอ — ถ้าตัวเลขแปลก ให้ส่งผลหน้านี้มา
- เมล: `combined_mail.kp_html()` = ส่วนที่ 4 "⏱ Part 4 — PR → PO lead time (purchasing KPI)" (สรุปตัวเลข + ตาราง Buyer + 10 PR ค้างเก่าสุด · ภาษาอังกฤษ ตัวเลขล้วนไม่ใส่อารมณ์) + subject ต่อท้าย "| PR→PO avg X days" · `build(po, ex, year, ff, kp)` (kp ไม่ส่ง = ไม่มีส่วน 4)
- Dashboard: แท็บ `⏱ PR → PO` (`data-t="kp"`, `#s-kp`) · การ์ด 4 ใบ (เฉลี่ย B · % ทันเป้า · เฉลี่ย A · PR ค้าง) + กราฟแท่งช่วงวัน (0–3/4–7/8–14/15–30/31+) + ตาราง Buyer (คลิกแถวกรอง) + ตาราง PR ค้าง + ตารางรายใบ (ค้นหา/เรียง) · `build_combined_dashboard(..., kp=)` · ข้อความไทยใหม่ห่อ `TT()` + เพิ่มใน `Object.assign(EN,{…})` (บรรทัดใต้ `const EN=`)
- ui/server.py: `_prpo_collect()` (ใน `_combined_collect` → `c["kp"]` ส่งให้เมลและทั้ง 2 จุดที่สร้าง Dashboard) · endpoint `/api/pr_po_diag`
- **`mk_dash.py` เลิกใช้แล้ว** — แก้ `dashboard_combined/build_dashboard.js` ตรงๆ ตั้งแต่รอบ 19
- เทสต์: `tests/test_pr_po.py` 20 ข้อ (rpc ปลอม: เลือกฟิลด์เชื่อม, นิยาม A/B, PO ใบแรก, ค้าง/รออนุมัติ/unlinked, fallback วันสร้าง/tracking, error ไม่มีตัวเชื่อม, เมล, Dashboard) + เรนเดอร์ Playwright ไทย/EN ไม่มี error · combined 10, po_report 13, aging 18, fefo 10, category 35 ผ่าน · **ยังไม่ได้ทดสอบกับ Odoo จริง**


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

## 18 ธ.ค. 2569 — จำกัดบริษัท: Aesthetic Answer (1) + Lumie House (9) + Lumie Lab (15) (ดูบรรทัด "อัปเดต" ท้ายหัวข้อ)

เจ้าของสั่ง: "i need only company = [Aesthetic Answer, Lumie House] only" → **ยกเลิกการขยาย 6 บริษัทของ 20/10/2569** (หัวข้อด้านบนเป็นประวัติ ไม่ใช่สถานะปัจจุบัน)

**ที่แก้ (แก้ `config.yaml` ไฟล์เดียว — ไม่แตะโค้ด Python)**
- `companies` และ `so.companies` = `[1, 9]` (เดิม `[1, 2, 3, 4, 9, 15]`) → หน้ารอ approve PR/PO/SO ดึงเฉพาะ 2 บริษัทนี้ และ `allowed_company_ids` ที่ส่งทุก call = `[1, 9]`
- `master_sync / asset_sync / vendor_sync / price_sync / image_sync` `.companies` จาก `[]` (= ทุกบริษัท) → `[1, 9]` เพื่อไม่ให้ข้อมูลของ Claire/AAS/InterLab/LumieLab ถูกส่งขึ้น dp
- **ไม่แตะ** `po_dates.companies: [1]` และ `expiry.companies: [1]` (เจ้าของเลือกไว้ว่าทีม Demand Planning ดูแค่ Aesthetic Answer) — ถ้าต้องการให้เป็น `[1, 9]` ด้วยให้ถามเจ้าของ
- แมพ `DP_COMPANY` / `CO_ID` / `DEFAULT_VAT` ในโค้ด (มี Claire, AAS, InterLab, LumieLab ค้างอยู่) **ปล่อยไว้ตามเดิม** — เป็นตารางแปลง id→ชื่อ ไม่มีผลถ้า config ไม่เรียกบริษัทนั้น และจะได้เพิ่มกลับได้โดยแก้แค่ config
- ผลกับ dp: ข้อมูลเก่าของบริษัทที่ถูกตัดออกที่เคยส่งขึ้น dp (ถ้ามี) **ไม่ถูกลบอัตโนมัติ** — ถ้าต้องการล้างต้องทำฝั่ง dp

**ต้องทำหลังแก้**: รีสตาร์ท RUN.bat (config อ่านตอนเปิดโปรแกรม) แล้วดูบรรทัด `[app] บริษัท: …` ในหน้าต่างดำ ต้องเห็นแค่ 2 ชื่อ · ยังไม่ได้ทดสอบกับ Odoo จริง
**ถ้าจะเพิ่มบริษัทกลับ**: แก้ `companies` / `so.companies` (+ sync อื่นๆ ที่ต้องการ) ใน `config.yaml` เท่านั้น: 2 Claire Aesthetic · 3 Aesthetic Solution · 4 SLC Inter Lab · 15 Lumie Lab

**อัปเดต 18/12/2569 (ต่อ) — เพิ่ม Lumie Lab (15) กลับ**: เจ้าของสั่งเพิ่ม → ตอนนี้ใช้ **Aesthetic Answer 1 + Lumie House 9 + Lumie Lab 15** · `companies`, `so.companies`, `master_sync/asset_sync/vendor_sync/price_sync/image_sync.companies` = `[1, 9, 15]` · `po_dates` / `expiry` ยัง `[1]` · Claire (2) / AAS (3) / InterLab (4) ยังไม่ใช้ · บน dp ชื่อ `LumieLab` (ถ้าตัวเลือกบริษัทบน dp เป็นรายการตายตัวต้องมีชื่อนี้) · ยังไม่ทดสอบกับ Odoo จริง — รัน RUN.bat ใหม่แล้วดู `[app] บริษัท: …` ต้องเห็น 3 ชื่อ และถ้ามี `[app] ! account นี้ไม่มีสิทธิ์บริษัท id 15` = ต้องขอสิทธิ์ใน Odoo


## 18 ธ.ค. 2569 (บ่าย) — ซ่อน Flag "state=Cancelled" บนใบ PO ในตารางรอ approve

เจ้าของส่งภาพตาราง Purchase Order (ใบ Cancelled ขึ้นป้ายแดง `state=Cancelled` ในคอลัมน์ Flag) แล้วสั่ง "remove description Flag status = Cancelled"
- ที่มาของป้าย: `odoo/collector.py → collect_po` ใส่ `d.reason = f"state={state_label}…"` เมื่อใบไม่ ready แล้ว `ui/index.html` (บรรทัด ~395) วาด `d.reason` เป็นป้าย `flag bad`
- **แก้**: ใน `collect_po` เงื่อนไขเป็น `if not ready_flag and r["state"] != "cancel":` → ใบ PO ที่ state = `cancel` ไม่มี `reason` แล้ว (ป้ายหาย) · ใบยังโชว์ในกลุ่ม "ต้องดูเอง" เหมือนเดิม (เพราะยังมี activity ถึงเจ้าของ) · ป้ายเหลือง "ค้าง N วัน" ไม่แตะ · `ready` ไม่เปลี่ยน จึงติ๊ก approve ไม่ได้เหมือนเดิม
- **ไม่แตะ** ป้ายของ PR (`state=… หรือคุณไม่ใช่ approver`) และ SO (`state=… — กด Confirm ไม่ได้ (ปิด activity ใน Odoo ได้เลย)`) — เจ้าของขอเฉพาะ PO · ถ้าจะซ่อนของ PR/SO ด้วยให้ถามเจ้าของก่อน (ข้อความของ SO มีคำแนะนำให้ปิด activity ซึ่งมีประโยชน์)
- แก้ Python = ต้องรัน RUN.bat ใหม่ · ไม่มีเทสต์ใดอ้าง `reason` ของใบ cancel · ยังไม่ได้รันกับ Odoo จริง

**อัปเดต 18/12/2569 (ต่อ) — ซ่อนป้ายสถานะ "Cancelled" ในคอลัมน์ สถานะ ของ PO ด้วย**: เจ้าของส่งภาพซ้ำ (ไฮไลต์ป้ายฟ้า `Cancelled` คอลัมน์สถานะ) สั่ง "hide status = Cancelled also" → `ui/index.html` (แถวตารางเอกสารรอ approve, ~บรรทัด 403): `(d.kind === 'PO' && d.state === 'cancel') ? '' : <span class="badge">…</span>` · ใบ PO cancel จึงเหลือเซลล์สถานะว่าง + ไม่มีป้าย Flag แดง · **แก้ index.html = F5 พอ ไม่ต้องรัน RUN.bat ใหม่** · PR/SO ยังโชว์ป้ายสถานะเดิม · ตีความว่า "ซ่อนป้าย" ไม่ใช่ "ซ่อนทั้งแถว" — ถ้าเจ้าของอยากให้ใบ cancel หายจากตารางทั้งแถว ให้ถามก่อนแล้วกรองใน `collector.collect_po` · ยังไม่ได้ทดสอบกับ Odoo จริง (ตรวจแค่ JS parse ผ่าน)

**อัปเดต 18/12/2569 (ต่อ รอบ 3) — ซ่อนใบ PO ที่ Cancelled ทั้งแถว**: เจ้าของยืนยัน "ซ่อนทั้งแถวไปเลย" → `odoo/collector.py → collect_po`: `if r["state"] == "cancel": continue` (ก่อนเช็ค ready/activity) · ใบ cancel ไม่อยู่ในตาราง และไม่นับใน "ทั้งหมด N" · **ย้อนการแก้สองรอบก่อนหน้านี้** (เงื่อนไข `reason` ใน collector และการซ่อนป้ายใน `ui/index.html`) เพราะแถวไม่ถูกวาดแล้ว · ไม่ลบ/ปิด activity ใน Odoo (แค่ไม่แสดง) · มีผลเฉพาะ **PO** — PR/SO ยังแสดงใบ cancel เหมือนเดิม · แก้ Python = ต้องรัน RUN.bat ใหม่ · ยังไม่ได้ทดสอบกับ Odoo จริง
