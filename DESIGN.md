# Auto Approve Odoo — System Design v0.3

วันที่: 26–27 ส.ค. 2026 | เจ้าของ: Veerachai | สถานะ: ใช้งานจริงแล้ว (MVP + multi-company + อีเมล/ถาม + ประวัติ/export + ยอดประมาณ PR)
สถานะล่าสุดและข้อเท็จจริงที่ตรวจแล้ว → ดู `CLAUDE.md` (เอกสารนี้เก็บแบบและผล discovery ครั้งแรก)

---

## 0. ผลการเจาะระบบจริง (Discovery 26/08/2026)

ทำผ่าน session ที่ login อยู่ใน Chrome — **JSON-RPC `/web/dataset/call_kw` ใช้ได้เต็มรูปแบบ** ไม่ต้อง scrape HTML

| หัวข้อ | ผล |
|---|---|
| Odoo version | **16.0** (on-premise, `odoo.slc-group.com`, company id 1 = Aesthetic Answer Co., Ltd.) |
| User | uid **2768** Veerachai Suwatvanich |
| PR model | `purchase.request` (custom module, ไม่ใช่ OCA) — line model `product.request.line` (ลิงก์ผ่าน `product_request_id`) |
| PO model | `purchase.order` (custom approval flow ซ้อนบน standard) — line `purchase.order.line` |

### 0.1 PR — state flow และ method ที่ต้องเรียก

```
draft → department_approve → head_of_approve → approved → rfq → done
                 │                   │
   action_approve_dept_manager   action_approve_head_manager     ← 2 คลิกของคุณ
   (visible เมื่อ is_dept_manager) (visible เมื่อ is_head_dept_manager)
   reject: action_reject_dept_manager / action_reject_head_manager
```
- `is_dept_manager`, `is_head_dept_manager` เป็น computed per-user → ใช้กรองว่าใบไหน "ของคุณ" (ตอนนี้มี 2 ใบ: PR2608-0063, PR2503-0161)
- field สำหรับ Review UI: `name, employee_id, employee_department_id, request_date, urgency, purchase_type, description, product_request_ids(item_no, product_id, amount_required, product_uom, remark)`

### 0.2 PO — state flow และ method ที่ต้องเรียก

```
draft/sent ──(คุณกด CONFIRM = action_sign_prepare)──► to verify ──(action_sign_verify)──► to approve ──(button_confirm)──► purchase
   ▲ visible เมื่อ is_manager_approval && is_click_head_approval        ▲ is_first_approval               ▲ is_final_approval
```
- **ทดสอบจริงแล้ว** กับ PO2608-0605: กด CONFIRM 1 ครั้ง → state `draft → to verify`, `x_prepared_by = Veerachai`, `x_prepared_date` ถูก stamp, **ไม่มี popup/wizard** (wizard `purchase.do.sign.po` มีในระบบแต่ไม่ถูกใช้) → เรียก `action_sign_prepare([ids])` ผ่าน RPC ได้ตรงๆ
- ผลข้างเคียงที่ Odoo ทำให้เอง: activity "Head Approval" ของคุณและของ Nattawat ถูก mark done, สร้าง activity "First Approval PO" ให้ Prapassorn/Supavadee ต่อ
- ใบที่รอคุณตอนนี้: state in (draft, sent) + `is_click_head_approval = true` → **10 ใบ**
- field สำหรับ Review UI: `name, partner_id, amount_untaxed, amount_total, date_order, user_id (Buyer), create_uid, notes, purchase_request_ids, order_line(product_id, product_qty, price_unit, price_subtotal)`

### 0.3 วิธีหา "ใบที่รอคุณ" ที่แม่นที่สุด — ใช้ 2 ชั้นเช็คกัน

1. **mail.activity** ที่ `user_id = 2768` — คือสิ่งที่ filter "Today Activities" บนหน้าจอใช้ (ตอนนี้: purchase.order 12, purchase.request 2, sale.order 5)
2. **state + visibility flag** ของแต่ละ record (ตาราง 0.1/0.2) — เพื่อตัดใบที่ activity ค้างแต่ state ไปแล้ว (เช่น Cancelled)
→ แสดงเฉพาะที่ผ่านทั้ง 2 ชั้น; ใบที่ผ่านชั้นเดียวแสดงในกลุ่ม "ต้องดูเอง" พร้อมเหตุผล

หมายเหตุ: มี activity ของ **sale.order** 5 ใบรอคุณด้วย — อยู่นอก scope ตอนนี้ แต่โครงสร้างเดียวกันเพิ่มได้ภายหลัง

### 0.4 สิ่งที่ยังไม่ได้ทดสอบ
- PR `action_approve_dept_manager` / `action_approve_head_manager` ยังไม่ได้กดจริง (คาดว่า pattern เดียวกับ PO ไม่มี wizard — จะ verify ตอนรัน MVP ครั้งแรกทีละใบ)
- ระบบมี wizard `purchase.do.sign` (สำหรับ PR) อยู่ — executor จะเช็ค return value ของ RPC: ถ้าได้ dict `ir.actions.act_window` กลับมา = มี wizard → สลับไป UI mode อัตโนมัติ

---

## 1. โจทย์

ต้อง approve PR / PO ใน Odoo วันละ ~20 รายการ ทีละใบ เสียเวลาเปิดทีละหน้า
ข้อจำกัด: ใช้ External API (XML-RPC) ไม่ได้ → ต้องทำผ่านหน้าเว็บ, login user/password ธรรมดา
ต้องการ: **Semi-auto** — บอทรวบรวมรายการรอ approve มาให้ดูในหน้าเดียว ติ๊กเลือก กดยืนยันทีเดียว บอทไปกดให้ทุกใบ
รันเองบนเครื่อง (RUN.bat) ตอนไหนก็ได้

---

## 2. หลักการออกแบบ (สำคัญกว่าตัว tool)

1. **Human-in-the-loop เสมอ** — บอทไม่ approve เองโดยไม่มีคนกด confirm เพราะผู้ approve คือ Head of Finance ความรับผิดชอบยังอยู่ที่คน
2. **Read ผ่าน RPC, Act ผ่าน RPC หรือ UI** — Odoo web client เองยิง JSON-RPC ไปที่ `/web/dataset/call_kw` ทุกครั้งที่โหลดหน้า ถ้าเรา login ผ่าน browser แล้ว เราเรียก endpoint เดียวกันจากใน browser ได้ (session cookie เดียวกัน) **ไม่ใช่ XML-RPC ที่ถูกปิด** → อ่านข้อมูล PR/PO ได้เป็น JSON ตรงๆ ไม่ต้อง scrape HTML, ไม่พังเวลา layout เปลี่ยน
3. **Idempotent + Audit log** — ทุก action บันทึก log (ใคร/เมื่อไหร่/ใบไหน/ผลอะไร) + screenshot ก่อน-หลังกด เก็บเป็นหลักฐาน
4. **Fail-safe** — ใบไหน approve ไม่สำเร็จ → ข้ามและรายงาน ไม่ retry มั่ว ไม่หยุดทั้ง batch

---

## 3. สถาปัตยกรรม

```
┌──────────────────────────────────────────────────────────────┐
│  RUN.bat  →  python app.py                                    │
│                                                              │
│  ┌────────────┐   ┌──────────────┐   ┌────────────────────┐  │
│  │ 1. Session │ → │ 2. Collector │ → │ 3. Review UI       │  │
│  │ Playwright │   │ RPC via page │   │ (local web page)   │  │
│  │ persistent │   │ .evaluate()  │   │ ตาราง+ติ๊ก+ยืนยัน   │  │
│  │ profile    │   │              │   │                    │  │
│  └────────────┘   └──────────────┘   └─────────┬──────────┘  │
│                                                 │ confirm     │
│                                       ┌─────────▼──────────┐  │
│                                       │ 4. Executor        │  │
│                                       │ approve ทีละใบ      │  │
│                                       │ RPC / UI click     │  │
│                                       └─────────┬──────────┘  │
│                                                 │             │
│                                       ┌─────────▼──────────┐  │
│                                       │ 5. Audit           │  │
│                                       │ log.csv+screenshot │  │
│                                       └────────────────────┘  │
└──────────────────────────────────────────────────────────────┘
```

### 3.1 Session (Playwright, ไม่ใช่ Selenium)

เลือก **Playwright** แทน Selenium เพราะ
- auto-wait ในตัว → Odoo เป็น SPA โหลดแบบ async, Selenium ต้องเขียน WebDriverWait เอง เยอะและ flaky
- `launch_persistent_context()` เก็บ cookie/session ไว้ใน folder → login ครั้งแรกครั้งเดียว ครั้งต่อไปเปิดมาก็ login อยู่แล้ว
- `page.evaluate()` เรียก JS ในหน้าได้ → ใช้ยิง RPC ของ Odoo เอง
- ติดตั้งง่าย `pip install playwright && playwright install chromium`

รหัสผ่านเก็บใน `.env` (ไม่ commit) หรือ Windows Credential Manager (`keyring`) — ใช้เฉพาะตอน session หมดอายุ

### 3.2 Collector — ดึงรายการรอ approve

ใช้ RPC ในหน้า (ตัวอย่างสำหรับ PO):

```js
// รันผ่าน page.evaluate() หลัง login
await fetch('/web/dataset/call_kw', {
  method: 'POST', headers: {'Content-Type': 'application/json'},
  body: JSON.stringify({
    jsonrpc: '2.0', method: 'call',
    params: {
      model: 'purchase.order', method: 'search_read',
      args: [[['state','in',['draft','sent','to approve']]]],
      kwargs: { fields: ['name','partner_id','amount_total','date_order',
                         'state','user_id','order_line','origin'],
                limit: 200, order: 'date_order desc' }
    }
  })
}).then(r => r.json())
```

- ดึง order_line ต่อได้ (product, qty, price) เพื่อโชว์รายละเอียดใน Review UI
- **PR** — ต้องดูว่าเป็น model ไหน (OCA `purchase.request` / `approval.request` / custom) → หาได้จาก URL หรือ network tab ตอนเปิดหน้า PR
- ถ้า RPC ถูกบล็อกด้วยเหตุผลบางอย่าง → fallback: เปิด list view + `Group By state` แล้วอ่านตาราง (แผนสำรอง)

### 3.3 Review UI — หน้าตัดสินใจ

หน้าเว็บ local (FastAPI/Flask หรือ Streamlit) เปิดอัตโนมัติที่ `http://localhost:8765`
- ตาราง: เลขที่ | ประเภท (PR/PO) | Vendor | ยอด | วันที่ | ผู้ขอ | รายการสินค้า (ย่อ) | flag
- **Flag อัตโนมัติ** (ยังไม่ auto-approve แค่เตือน): ยอดเกิน threshold, vendor ใหม่ไม่เคยเห็น, ยอด PO ≠ PR ต้นทาง, ยอดสูงกว่าค่าเฉลี่ย vendor นั้น X เท่า
- ติ๊กเลือก (default = ติ๊กทั้งหมดที่ไม่มี flag) → ปุ่ม **Approve Selected**
- ปุ่ม "เปิดใน Odoo" ต่อแถว สำหรับใบที่อยากดูละเอียด
- ตัวเลือกใส่ note/reason ถ้าต้อง reject

### 3.4 Executor — กด approve

ทางเลือก A (แนะนำ): RPC เรียก button ตรง
```
model: purchase.order, method: button_approve  (หรือ button_confirm ตาม state)
args: [[id1, id2, ...]]
```
Odoo รัน workflow เดียวกับตอนกดปุ่มบนหน้าจอ (ตรวจสิทธิ์ตามปกติ) — เร็ว, ไม่ต้องรอหน้าโหลด, กดทีเดียวหลายใบได้

ทางเลือก B (fallback): UI click ผ่าน Playwright
```
goto /web#model=purchase.order&id={id}&view_type=form
click button[name="button_approve"]  → รอ state badge เปลี่ยน
```
ใช้เมื่อบริษัทมี custom module ที่ hook เฉพาะฝั่ง UI (wizard popup, confirm dialog)

Executor ทำทีละใบ, ตรวจ state หลังทำทุกครั้ง (`read` state กลับมา) ถึงจะนับว่าสำเร็จ

### 3.5 Audit

- `logs/approve_YYYYMMDD.csv` — timestamp, doc, vendor, amount, action, result, error
- `screens/{doc}_before.png`, `{doc}_after.png`
- สรุปท้าย run แสดงบนหน้า Review UI + เขียนเป็น `summary.txt`

---

## 4. โครงสร้างโปรเจกต์

```
Auto_Approve_Odoo/
├─ RUN.bat                 # double-click แล้วจบ (สร้าง venv ครั้งแรก, รัน app)
├─ .env                    # ODOO_URL, ODOO_USER, ODOO_PASS  (อยู่ใน .gitignore)
├─ config.yaml             # threshold, whitelist vendor, model ของ PR, port
├─ requirements.txt
├─ app.py                  # entry: เปิด browser → collect → เปิด review UI
├─ odoo/
│   ├─ session.py          # Playwright persistent context + auto re-login
│   ├─ rpc.py              # wrapper call_kw ผ่าน page.evaluate
│   ├─ collector.py        # search_read PR/PO + order lines
│   ├─ executor.py         # approve via RPC / UI fallback
│   └─ models.py           # dataclass PendingDoc
├─ ui/
│   ├─ server.py           # FastAPI: GET /pending, POST /approve
│   └─ index.html          # ตาราง + ติ๊ก + ปุ่ม
├─ rules/
│   └─ flags.py            # กฎเตือน (threshold, new vendor, PO≠PR)
├─ logs/  screens/  profile/   # runtime, ใน .gitignore
└─ DESIGN.md
```

---

## 5. Roadmap

| Phase | ทำอะไร | ได้อะไร |
|---|---|---|
| **0 — Discovery** (วันนี้) | เปิด Odoo ใน Chrome ให้ผมดู DOM + network → ยืนยัน model ของ PR, ชื่อ button method, state ที่ต้องการ | selector/RPC ที่แน่นอน |
| **1 — MVP** (1–2 วัน) | session + collector + review UI + executor (PO ก่อน) + audit log, dry-run mode | ใช้งานจริงได้กับ PO |
| **2 — PR + flags** | เพิ่ม PR, กฎเตือน, เทียบ PO กับ PR ต้นทาง | ครบ 2 ประเภท มี guardrail |
| **3 — Nice-to-have** | สรุปส่ง LINE/Teams หลัง run, AI สรุปความผิดปกติ, ปุ่ม reject พร้อมเหตุผล | ลดเวลาอ่านรายละเอียด |

---

## 6. ความเสี่ยงและวิธีจัดการ

| ความเสี่ยง | จัดการ |
|---|---|
| RPC ในหน้าเว็บถูก proxy/WAF บล็อก | fallback UI-click mode ใน executor, list-view scraping ใน collector |
| Odoo upgrade เปลี่ยน UI | RPC ไม่กระทบ; UI selector อยู่ใน config แก้ที่เดียว |
| approve ผิดใบ | dry-run mode + ตรวจ state หลังทำ + screenshot + ต้องกด confirm ทุกครั้ง |
| รหัสผ่านรั่ว | .env / keyring, ไม่ hardcode, ไม่ commit |
| นโยบายบริษัทเรื่อง automation | ระบบยังเป็น "คนกด approve" อยู่ บอทแค่ช่วยเปิดหน้าและกดแทน — ควรแจ้ง IT/Internal Audit ให้ทราบ |

---

## 7. Executor spec (สรุปจาก discovery)

| ประเภท | เงื่อนไขที่ต้องเป็นก่อนกด | RPC call | ตรวจหลังกด |
|---|---|---|---|
| PO | state ∈ {draft, sent} และ is_click_head_approval | `purchase.order.action_sign_prepare([id])` | state == `to verify` และ x_prepared_by == ชื่อคุณ |
| PR ขั้น 1 | state == department_approve และ is_dept_manager | `purchase.request.action_approve_dept_manager([id])` | state == `head_of_approve` |
| PR ขั้น 2 | state == head_of_approve และ is_head_dept_manager | `purchase.request.action_approve_head_manager([id])` | state == `approved` |

- เรียก **ทีละ id** (ไม่ batch) เพื่อให้ error ของใบหนึ่งไม่ล้ม batch และ log ได้ต่อใบ
- PR ที่คุณเป็นทั้ง 2 ขั้น: executor ทำขั้น 1 → re-read → ถ้า state เป็น head_of_approve และ is_head_dept_manager → ทำขั้น 2 ต่อ (นับเป็น 1 รายการใน Review UI แต่ log 2 บรรทัด)
- ทุก call อยู่ใน `page.evaluate()` ของ Playwright → ใช้ cookie session เดียวกับ browser ไม่ต้องแตะ XML-RPC
