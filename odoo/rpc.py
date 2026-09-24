"""
JSON-RPC wrapper ที่วิ่งผ่าน browser session (Playwright page.evaluate)
ใช้ endpoint เดียวกับที่ Odoo web client ใช้เอง → ไม่แตะ XML-RPC
"""
from __future__ import annotations

from typing import Any

from playwright.async_api import Page


class OdooError(Exception):
    """Odoo ตอบกลับ error (สิทธิ์ไม่พอ, validation, ฯลฯ)"""


def _fmt_odoo_error(model: str, method: str, out: dict) -> str:
    """
    ประกอบข้อความ error ให้ใช้ได้จริง — ข้อความสั้นๆ อย่าง 'assigned_to' เฉยๆ (ที่ Odoo บางเวอร์ชัน/โมดูล
    ส่งมาเป็น message โดยไม่มีบริบท) บอกไม่พอว่าเกิดอะไรขึ้น ต้องดู traceback จริง (`__debug`) ถ้า Odoo ส่งมาให้
    (มีเฉพาะตอนเปิด developer mode ฝั่ง Odoo — ถ้าไม่มีก็จะเห็นแค่บรรทัดแรกเหมือนเดิม)
    """
    msg = f"{model}.{method}: {out.get('__error')}"
    debug = (out.get("__debug") or "").strip()
    if debug:
        tail = "\n".join(debug.splitlines()[-6:])
        msg += f"\n--- Odoo traceback (ท้ายสุด) ---\n{tail}"
    return msg


_JS_CALL_KW = """
async ({model, method, args, kwargs}) => {
  const r = await fetch('/web/dataset/call_kw', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({jsonrpc: '2.0', method: 'call', id: Date.now(),
                          params: {model, method, args, kwargs}})
  });
  let j;
  try { j = await r.json(); }
  catch (e) { return {__error: `HTTP ${r.status} ${r.statusText} — response ไม่ใช่ JSON (session หมดอายุ?)`, __name: 'http', __debug: ''}; }
  if (j.error) {
    const d = j.error.data || {};
    return {__error: d.message || j.error.message || 'Unknown Odoo error',
            __name: d.name || '', __debug: (d.debug || '').slice(-800)};
  }
  return {__result: j.result};
}
"""

_JS_SESSION = """
async () => {
  const r = await fetch('/web/session/get_session_info', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({jsonrpc: '2.0', method: 'call', params: {}})
  });
  try { const j = await r.json(); return j.result || null; } catch (e) { return null; }
}
"""


class OdooRPC:
    def __init__(self, page: Page, company_ids: list[int] | None = None):
        self.page = page
        # multi-company: Odoo กรอง record ตาม context.allowed_company_ids (ตัวแรก = บริษัทปัจจุบัน)
        self.company_ids: list[int] = list(company_ids or [])

    def _ctx(self, kwargs: dict | None, current_company: int | None = None) -> dict:
        kw = dict(kwargs or {})
        if self.company_ids:
            ids = list(self.company_ids)
            if current_company in ids:
                ids.remove(current_company); ids.insert(0, current_company)
            kw["context"] = {**kw.get("context", {}), "allowed_company_ids": ids}
        return kw

    async def session_info(self) -> dict | None:
        """คืน dict ที่มี uid/name ถ้า login อยู่, uid=false/None ถ้ายังไม่ login"""
        try:
            info = await self.page.evaluate(_JS_SESSION)
        except Exception:
            return None
        if not info or not info.get("uid"):
            return None
        return info

    async def call(self, model: str, method: str, args: list | None = None,
                   kwargs: dict | None = None) -> Any:
        payload = {"model": model, "method": method,
                   "args": args or [], "kwargs": self._ctx(kwargs)}
        out = await self.page.evaluate(_JS_CALL_KW, payload)
        if "__error" in out:
            raise OdooError(_fmt_odoo_error(model, method, out))
        return out["__result"]

    # --- helpers ---------------------------------------------------------
    async def search_read(self, model: str, domain: list, fields: list[str],
                          limit: int = 1000, order: str | None = None) -> list[dict]:
        kw: dict[str, Any] = {"fields": fields, "limit": limit}
        if order:
            kw["order"] = order
        return await self.call(model, "search_read", [domain], kw)

    async def read(self, model: str, ids: list[int], fields: list[str]) -> list[dict]:
        if not ids:
            return []
        return await self.call(model, "read", [ids], {"fields": fields})

    async def read_group(self, model: str, domain: list, fields: list[str],
                         groupby: list[str]) -> list[dict]:
        return await self.call(model, "read_group", [domain, fields, groupby],
                               {"lazy": False})

    async def button(self, model: str, method: str, rec_id: int, company_id: int | None = None) -> Any:
        """เรียก object button (เทียบเท่ากดปุ่มบนฟอร์ม) ทีละ record — ตั้งบริษัทของ record เป็นบริษัทปัจจุบัน"""
        payload = {"model": model, "method": method, "args": [[rec_id]],
                   "kwargs": self._ctx({}, current_company=company_id)}
        out = await self.page.evaluate(_JS_CALL_KW, payload)
        if "__error" in out:
            raise OdooError(_fmt_odoo_error(model, method, out))
        return out["__result"]
