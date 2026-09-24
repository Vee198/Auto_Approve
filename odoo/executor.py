"""
กด approve / reject ทีละใบผ่าน RPC (เทียบเท่ากดปุ่มบนฟอร์ม) พร้อมตรวจ state หลังทำ + audit log

**Reject ไม่เหมือน Approve** (สำรวจ Odoo จริง 19/09/2026 แบบ read-only):
ปุ่ม Reject ทุกตัวของ SLC **เปิด wizard ให้กรอกเหตุผลก่อน** ไม่ใช่กดทีเดียวจบ → ต้องทำ 2 จังหวะ
  1. เรียก method ของปุ่ม → Odoo คืน `ir.actions.act_window` ชี้ไปที่ wizard (พร้อม context ที่มี active_id)
  2. `create()` เรคคอร์ด wizard พร้อม `reject_reason` → ตัว wizard เป็นคนสั่ง reject จริง
     (ฟอร์ม wizard ไม่มีปุ่มใน arch เลย = ใช้ปุ่ม Save & Close มาตรฐานของ Odoo → ตรรกะอยู่ใน create())

ปุ่มที่ถูกต้องของ **ขั้นที่เจ้าของกด** (ยืนยันจาก attrs ของปุ่มในฟอร์มจริง — เงื่อนไขตรงกับปุ่ม Approve เป๊ะ):
  purchase.order   → `reject_sign_prepare`         (state draft/sent + is_manager_approval + is_click_head_approval)
  purchase.request → `action_reject_dept_manager`  (state department_approve + is_dept_manager)
                   → `action_reject_head_manager`  (state head_of_approve + is_head_dept_manager)
**`action_reject_rfq` ไม่ใช่ปุ่มของเจ้าของ** — อันนั้นของขั้น `to approve` + `is_final_approval` (CLAUDE.md เคยเดาผิดไว้)

**state ปลายทางของการ reject ยังไม่ยืนยัน** — ในระบบจริงยังไม่มีใบไหนเคยถูก reject เลย (`is_rejected=true` 0 ใบ,
`x_refuse_notes` ไม่ว่าง 0 ใบ) และห้ามกดปุ่มจริงเพื่อทดลอง → โค้ดจึงตัดสินว่า "สำเร็จ" เมื่อ **state ขยับออกจาก
state ที่รออนุมัติ** แล้วรายงาน state ที่ได้จริงกลับไป ไม่ได้ไป hardcode ว่าต้องเป็น cancel
"""
from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path

from .rpc import OdooError, OdooRPC

# state ที่คาดหวังหลังเรียกแต่ละ method
EXPECTED_AFTER = {
    ("purchase.order", "action_sign_prepare"): "to verify",
    ("purchase.request", "action_approve_dept_manager"): "head_of_approve",
    ("purchase.request", "action_approve_head_manager"): "approved",
    ("sale.order", "action_confirm"): "sale",          # Quotation → Sales Order (ปุ่ม Confirm มาตรฐาน)
}
# เงื่อนไขก่อนกด: (state ที่ต้องเป็น, flag ที่ต้อง true)
PRECOND = {
    ("purchase.order", "action_sign_prepare"): (["draft", "sent"], ["is_manager_approval", "is_click_head_approval"]),
    ("purchase.request", "action_approve_dept_manager"): (["department_approve"], ["is_dept_manager"]),
    ("purchase.request", "action_approve_head_manager"): (["head_of_approve"], ["is_head_dept_manager"]),
    # SO ไม่มี flag สิทธิ์ให้เช็ค (ตรวจแล้ว 15/09/2026 — is_click_prepare_by เป็นของ "ผู้จัดทำ" ไม่ใช่ผู้อนุมัติ)
    # ด่านกรองจึงเหลือ state อย่างเดียว + คิวมาจาก mail.activity เท่านั้น ดู odoo/collector.py
    ("sale.order", "action_confirm"): (["draft", "sent"], []),
}
READ_FIELDS = {
    "purchase.order": ["name", "state", "company_id", "is_manager_approval", "is_click_head_approval", "x_prepared_by"],
    "purchase.request": ["name", "state", "company_id", "is_dept_manager", "is_head_dept_manager"],
    "sale.order": ["name", "state", "company_id", "partner_id", "amount_total"],
}

# ---------------------------------------------------------------- Reject (19/09/2026)
# ปุ่ม reject ของ "ขั้นที่เจ้าของเป็นคนกด" — เลือกตาม state ปัจจุบันของใบ
REJECT_STEP = {
    ("purchase.order", "draft"): "reject_sign_prepare",
    ("purchase.order", "sent"): "reject_sign_prepare",
    ("purchase.request", "department_approve"): "action_reject_dept_manager",
    ("purchase.request", "head_of_approve"): "action_reject_head_manager",
}
# wizard ที่แต่ละปุ่มเปิด (ยืนยันจาก ir.model จริง) — ทุกตัวมีฟิลด์เดียวคือ reject_reason (text)
REJECT_WIZARD = {
    ("purchase.order", "reject_sign_prepare"): "purchase.order.prepared.reject",
    ("purchase.request", "action_reject_dept_manager"): "purchase.request.reject.reason",
    ("purchase.request", "action_reject_head_manager"): "head.manager.purchase.request.reject",
}
# เงื่อนไขก่อนกด reject — copy มาจาก attrs ของปุ่มจริงในฟอร์ม (ตรงกับปุ่ม approve ของขั้นเดียวกัน)
PRECOND_REJECT = {
    ("purchase.order", "reject_sign_prepare"): (["draft", "sent"], ["is_manager_approval", "is_click_head_approval"]),
    ("purchase.request", "action_reject_dept_manager"): (["department_approve"], ["is_dept_manager"]),
    ("purchase.request", "action_reject_head_manager"): (["head_of_approve"], ["is_head_dept_manager"]),
}
REJECT_WIZARD_FIELD = "reject_reason"


def reject_step_for(model: str, state: str) -> str:
    """ปุ่ม reject ที่ใช้ได้กับใบนี้ตาม state ปัจจุบัน — "" = ขั้นนี้เจ้าของ reject ไม่ได้ (เช่น SO)"""
    return REJECT_STEP.get((model, state), "")


class Executor:
    def __init__(self, rpc: OdooRPC, log_dir: Path, user_name: str, dry_run: bool = False):
        self.rpc = rpc
        self.log_dir = log_dir
        self.user_name = user_name
        self.dry_run = dry_run
        self.log_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------ audit
    FIELDS = ["ts", "user", "company", "model", "id", "name", "method",
              "state_before", "state_after", "result", "detail", "dry_run"]

    def _log(self, row: dict) -> None:
        f = self.log_dir / f"approve_{datetime.now():%Y%m%d}.csv"
        if f.exists():
            with f.open(encoding="utf-8-sig") as fh:
                head = fh.readline().strip().split(",")
            if head != self.FIELDS:   # schema เปลี่ยน → เก็บไฟล์เดิมไว้ แล้วเริ่มไฟล์ใหม่ ไม่ให้คอลัมน์เพี้ยน
                f.rename(f.with_name(f.stem + "_old.csv"))
        new = not f.exists()
        with f.open("a", newline="", encoding="utf-8-sig") as fh:
            w = csv.DictWriter(fh, fieldnames=self.FIELDS)
            if new:
                w.writeheader()
            w.writerow(row)

    # ------------------------------------------------------------ core
    async def approve_one(self, model: str, rec_id: int, steps: list[str]) -> dict:
        """ทำทุก step ของใบเดียว คืน dict สรุปผล"""
        out = {"model": model, "id": rec_id, "name": "", "steps": [], "ok": True}
        assume_state: str | None = None   # dry-run: state สมมติหลัง step ก่อนหน้า
        for method in steps:
            res = await self._run_step(model, rec_id, method, assume_state)
            out["name"] = res.get("name", out["name"])
            out["steps"].append(res)
            if res["result"] not in ("ok", "dry_run"):
                out["ok"] = False
                break  # ใบนี้หยุด ไม่ทำ step ถัดไป
            if res["result"] == "dry_run":
                assume_state = EXPECTED_AFTER[(model, method)]
        return out

    async def _run_step(self, model: str, rec_id: int, method: str,
                        assume_state: str | None = None) -> dict:
        ts = datetime.now().isoformat(timespec="seconds")
        base = {"ts": ts, "user": self.user_name, "model": model, "id": rec_id,
                "method": method, "dry_run": self.dry_run}
        # 1) อ่าน state ล่าสุดก่อนกด (กันกรณีมีคนอื่นกดไปแล้ว)
        try:
            rec = (await self.rpc.read(model, [rec_id], READ_FIELDS[model]))[0]
        except (OdooError, IndexError) as e:
            row = {**base, "name": "", "company": "", "state_before": "", "state_after": "", "result": "error",
                   "detail": f"read failed: {e}"}
            self._log(row)
            return row
        if self.dry_run and assume_state:
            rec["state"] = assume_state
        row = {**base, "name": rec["name"], "state_before": rec["state"], "company": (rec.get("company_id") or ["", ""])[1]}

        # 2) เช็คเงื่อนไข
        states, flags = PRECOND[(model, method)]
        if rec["state"] not in states:
            row.update(state_after=rec["state"], result="skipped",
                       detail=f"state ปัจจุบัน '{rec['state']}' ไม่อยู่ใน {states} (อาจถูก approve/cancel ไปแล้ว)")
            self._log(row)
            return row
        missing = [f for f in flags if not rec.get(f)]
        if missing:
            row.update(state_after=rec["state"], result="skipped",
                       detail=f"ไม่มีสิทธิ์: {missing} เป็น false")
            self._log(row)
            return row

        # 3) dry-run → ไม่กดจริง
        if self.dry_run:
            row.update(state_after=rec["state"], result="dry_run",
                       detail=f"จะเรียก {model}.{method}([{rec_id}]) → คาดว่า state เป็น '{EXPECTED_AFTER[(model, method)]}'")
            self._log(row)
            return row

        # 4) กดจริง
        try:
            company_id = (rec.get("company_id") or [None])[0]
            ret = await self.rpc.button(model, method, rec_id, company_id=company_id)
        except OdooError as e:
            row.update(state_after=rec["state"], result="error", detail=str(e))
            self._log(row)
            return row

        # 5) ตัดสินจาก state ที่เปลี่ยนจริงเป็นหลัก (ค่าที่ method ตอบกลับเชื่อไม่ได้ —
        #    ปุ่ม PR คืน {"type":"ir.actions.client","tag":"reload"} = แค่สั่งรีเฟรชหน้าจอ ไม่ใช่ wizard)
        after = (await self.rpc.read(model, [rec_id], ["state"]))[0]["state"]
        expected = EXPECTED_AFTER[(model, method)]
        ret_s = json.dumps(ret, ensure_ascii=False)[:200] if ret not in (None, True, False) else str(ret)
        if after == expected:
            row.update(state_after=after, result="ok", detail=f"{rec['state']} → {after}")
        elif isinstance(ret, dict) and ret.get("type") == "ir.actions.act_window":
            # state ไม่เปลี่ยน และ method ขอเปิดหน้าต่าง → มี wizard จริง ต้องไปกดบนหน้าจอ
            row.update(state_after=after, result="wizard_required",
                       detail=f"method เปิด wizard {ret.get('res_model', '')} — ต้องกดบนหน้าจอ: {ret_s}")
        else:
            row.update(state_after=after, result="unexpected_state",
                       detail=f"คาดว่า '{expected}' แต่ได้ '{after}' (return={ret_s})")
        self._log(row)
        return row

    # ------------------------------------------------------------ reject
    async def reject_one(self, model: str, rec_id: int, reason: str) -> dict:
        """
        ตีกลับใบเดียวพร้อมเหตุผล (บังคับกรอก — เจ้าของสั่ง 19/09/2026)
        คืนรูปเดียวกับ approve_one เพื่อให้หน้าจอ/ประวัติ/อีเมล ใช้โค้ดเดิมได้ทั้งหมด
        """
        out = {"model": model, "id": rec_id, "name": "", "steps": [], "ok": True, "action": "reject", "reason": reason}
        res = await self._reject_step(model, rec_id, reason)
        out["name"] = res.get("name", "")
        out["steps"].append(res)
        out["ok"] = res["result"] in ("ok", "dry_run")
        return out

    async def _reject_step(self, model: str, rec_id: int, reason: str) -> dict:
        ts = datetime.now().isoformat(timespec="seconds")
        reason = (reason or "").strip()
        base = {"ts": ts, "user": self.user_name, "model": model, "id": rec_id, "method": "", "dry_run": self.dry_run}
        if not reason:
            row = {**base, "name": "", "company": "", "state_before": "", "state_after": "", "result": "error",
                   "detail": "ต้องกรอกเหตุผลก่อนตีกลับ"}
            self._log(row)
            return row
        # 1) อ่าน state ล่าสุด — ใบอาจถูกคนอื่นกดไปแล้วระหว่างที่เปิดหน้าจอค้างไว้
        try:
            rec = (await self.rpc.read(model, [rec_id], READ_FIELDS[model]))[0]
        except (OdooError, IndexError) as e:
            row = {**base, "name": "", "company": "", "state_before": "", "state_after": "", "result": "error",
                   "detail": f"read failed: {e}"}
            self._log(row)
            return row
        method = reject_step_for(model, rec["state"])
        row = {**base, "method": method or "-", "name": rec["name"], "state_before": rec["state"],
               "company": (rec.get("company_id") or ["", ""])[1]}
        if not method:
            row.update(state_after=rec["state"], result="skipped",
                       detail=f"state ปัจจุบัน '{rec['state']}' ไม่มีปุ่มตีกลับสำหรับคุณ (อาจถูกกดไปแล้ว)")
            self._log(row)
            return row

        # 2) เงื่อนไขเดียวกับที่ฟอร์มใช้ซ่อน/โชว์ปุ่ม
        states, flags = PRECOND_REJECT[(model, method)]
        if rec["state"] not in states:
            row.update(state_after=rec["state"], result="skipped",
                       detail=f"state ปัจจุบัน '{rec['state']}' ไม่อยู่ใน {states}")
            self._log(row)
            return row
        missing = [f for f in flags if not rec.get(f)]
        if missing:
            row.update(state_after=rec["state"], result="skipped", detail=f"ไม่มีสิทธิ์: {missing} เป็น false")
            self._log(row)
            return row

        wiz_model = REJECT_WIZARD[(model, method)]
        if self.dry_run:
            row.update(state_after=rec["state"], result="dry_run",
                       detail=f"จะเรียก {model}.{method}([{rec_id}]) แล้วสร้าง {wiz_model} พร้อมเหตุผล «{reason[:60]}»")
            self._log(row)
            return row

        # 3) จังหวะที่ 1 — กดปุ่ม (ได้ act_window ของ wizard กลับมา)
        company_id = (rec.get("company_id") or [None])[0]
        try:
            ret = await self.rpc.button(model, method, rec_id, company_id=company_id)
        except OdooError as e:
            row.update(state_after=rec["state"], result="error", detail=str(e))
            self._log(row)
            return row
        act_ctx = ret.get("context") if isinstance(ret, dict) else None
        if isinstance(act_ctx, str):      # Odoo อาจส่ง context มาเป็นสตริง python — ไม่ eval เด็ดขาด
            act_ctx = None
        res_model = ret.get("res_model") if isinstance(ret, dict) else None
        if res_model and res_model != wiz_model:
            wiz_model = res_model         # เชื่อของจริงที่ Odoo ส่งมามากกว่าตารางที่เราจดไว้

        # 4) จังหวะที่ 2 — สร้างเรคคอร์ด wizard พร้อมเหตุผล (= กด Save & Close บนหน้าจอ)
        ctx = {"active_id": rec_id, "active_ids": [rec_id], "active_model": model, **(act_ctx or {})}
        try:
            await self.rpc.call(wiz_model, "create", [{REJECT_WIZARD_FIELD: reason}], {"context": ctx})
        except OdooError as e:
            after_err = (await self.rpc.read(model, [rec_id], ["state"]))[0]["state"]
            row.update(state_after=after_err, result="error",
                       detail=f"กดปุ่มแล้วแต่บันทึกเหตุผลไม่สำเร็จ ({wiz_model}): {e}")
            self._log(row)
            return row

        # 5) ตัดสินจาก state จริง — ไม่ hardcode ว่าต้องเป็น cancel เพราะยังไม่เคยมีใบไหนถูก reject มาก่อน
        after = (await self.rpc.read(model, [rec_id], ["state"]))[0]["state"]
        if after != rec["state"]:
            row.update(state_after=after, result="ok", detail=f"ตีกลับแล้ว: {rec['state']} → {after} · เหตุผล: {reason[:80]}")
        else:
            row.update(state_after=after, result="unexpected_state",
                       detail=f"กดปุ่มและบันทึกเหตุผลแล้ว แต่ state ยังเป็น '{after}' เท่าเดิม — เปิดใบใน Odoo เช็กด้วยตาก่อนกดซ้ำ")
        self._log(row)
        return row

    async def reject_many(self, items: list[dict]) -> list[dict]:
        """items = [{model, id, reason}] — ทีละใบ เหตุผลของใครของมัน"""
        results = []
        for it in items:
            results.append(await self.reject_one(it["model"], int(it["id"]), str(it.get("reason") or "")))
        return results

    async def approve_many(self, items: list[dict]) -> list[dict]:
        """items = [{model, id, steps}]  ทำทีละใบตามลำดับ"""
        results = []
        for it in items:
            results.append(await self.approve_one(it["model"], int(it["id"]), list(it["steps"])))
        return results
