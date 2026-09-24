"""
เปิด Chromium ด้วย persistent profile (จำ login ไว้) และดูแลให้ session ใช้งานได้
"""
from __future__ import annotations

import asyncio
import os
from pathlib import Path

from playwright.async_api import BrowserContext, Page, async_playwright

from .rpc import OdooRPC


class OdooSession:
    def __init__(self, odoo_url: str, profile_dir: Path, headless: bool = False,
                 browser: str = "auto"):
        self.odoo_url = odoo_url.rstrip("/")
        self.profile_dir = profile_dir
        self.headless = headless
        self.browser = browser   # auto | msedge | chrome | chromium
        self._pw = None
        self.context: BrowserContext | None = None
        self.page: Page | None = None
        self.rpc: OdooRPC | None = None
        self.uid: int | None = None
        self.user_name: str = ""
        self.user_email: str = ""
        self.partner_id: int | None = None

    async def start(self) -> None:
        self.profile_dir.mkdir(parents=True, exist_ok=True)
        self._pw = await async_playwright().start()
        # เครื่องบริษัทมักบล็อก exe ใน AppData (AppLocker/WDAC) → ใช้ Edge/Chrome ที่ติดตั้งใน Program Files ก่อน
        # channel None = Chromium ที่ Playwright โหลดมาเอง (ใช้ได้เฉพาะเครื่องที่ไม่ถูกบล็อก)
        order = {"auto": ["msedge", "chrome", None], "msedge": ["msedge"], "chrome": ["chrome"],
                 "chromium": [None]}[self.browser]
        last_err: Exception | None = None
        for channel in order:
            try:
                kw = dict(user_data_dir=str(self.profile_dir), headless=self.headless,
                          viewport={"width": 1400, "height": 900},
                          args=["--disable-blink-features=AutomationControlled"])
                if channel:
                    kw["channel"] = channel
                self.context = await self._pw.chromium.launch_persistent_context(**kw)
                print(f"[session] ใช้ browser: {channel or 'bundled chromium'}")
                break
            except Exception as e:  # noqa: BLE001
                last_err = e
                print(f"[session] เปิด {channel or 'bundled chromium'} ไม่ได้: {str(e).splitlines()[0][:160]}")
        if self.context is None:
            raise RuntimeError(f"เปิด browser ไม่ได้เลย (ลองแล้ว: {order}) — error ล่าสุด: {last_err}")
        self.page = self.context.pages[0] if self.context.pages else await self.context.new_page()
        try:
            await self.page.goto(f"{self.odoo_url}/web", wait_until="domcontentloaded", timeout=60_000)
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"เปิด {self.odoo_url} ไม่ได้ — ตรวจ VPN/เครือข่าย ({str(e).splitlines()[0][:120]})") from e
        self.rpc = OdooRPC(self.page)

    async def ensure_login(self, timeout_s: int = 300) -> dict:
        """
        ถ้า session ยังอยู่ → ผ่านทันที
        ถ้าไม่ → ลอง login ด้วย .env; ถ้าไม่มี .env ก็รอให้ user login เองในหน้าต่าง browser
        """
        assert self.page and self.rpc
        info = await self.rpc.session_info()
        if info:
            return self._set_user(info)

        user, pw = os.getenv("ODOO_USER"), os.getenv("ODOO_PASS")
        await self.page.goto(f"{self.odoo_url}/web/login", wait_until="domcontentloaded")
        if user and pw:
            try:
                await self.page.fill("input[name='login']", user)
                await self.page.fill("input[name='password']", pw)
                await self.page.click("button[type='submit']")
                await self.page.wait_for_load_state("networkidle", timeout=30_000)
            except Exception as e:  # ฟอร์มเปลี่ยน / โดน block → ให้ user login เอง
                print(f"[session] auto-login ไม่สำเร็จ ({e}); กรุณา login เองในหน้าต่าง browser")
        else:
            print("[session] ไม่พบ ODOO_USER/ODOO_PASS ใน .env → กรุณา login เองในหน้าต่าง browser")

        deadline = asyncio.get_event_loop().time() + timeout_s
        while asyncio.get_event_loop().time() < deadline:
            info = await self.rpc.session_info()
            if info:
                return self._set_user(info)
            await asyncio.sleep(2)
        raise RuntimeError("login ไม่สำเร็จภายในเวลาที่กำหนด")

    def _set_user(self, info: dict) -> dict:
        self.uid = int(info["uid"])
        self.user_name = info.get("name") or info.get("username") or ""
        self.partner_id = info.get("partner_id") or None
        print(f"[session] login as uid={self.uid} {self.user_name}")
        return info

    async def load_profile(self) -> None:
        """อ่าน email/partner ของ user (ใช้เป็น reply-to และผู้เขียนคำถาม)"""
        assert self.rpc and self.uid
        u = (await self.rpc.read("res.users", [self.uid], ["email", "partner_id", "name"]))[0]
        self.user_email = u.get("email") or ""
        self.partner_id = (u.get("partner_id") or [None])[0]
        self.user_name = u.get("name") or self.user_name

    def form_url(self, model: str, rec_id: int, company_id: int = 1) -> str:
        return f"{self.odoo_url}/web#id={rec_id}&model={model}&view_type=form&cids={company_id}"

    async def close(self) -> None:
        try:
            if self.context:
                await self.context.close()
        finally:
            if self._pw:
                await self._pw.stop()
