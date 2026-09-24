"""
สร้าง Dashboard (ไฟล์ HTML เดียว) จาก logs/history.jsonl
  - ข้อมูลถูกเข้ารหัส AES-256-GCM ฝังในหน้า · key ถูกห่อด้วย PBKDF2(user:pin) ของแต่ละ user
    → โฮสต์เป็น static site (Cloudflare Pages) ได้ โดยคนไม่มี PIN อ่านข้อมูลไม่ได้
  - หน้า HTML คำนวณ KPI/กราฟเองใน browser (ไม่มี server)
รัน:  python -m dashboard.build   → dashboard/dist/index.html
"""
from __future__ import annotations

import base64
import json
import os
import secrets
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent
DIST = HERE / "dist"

PBKDF2_ITERS = 300_000


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def slim_records(records: list[dict]) -> list[dict]:
    """เก็บเฉพาะ field ที่ dashboard ใช้ (ลดขนาด + ไม่ฝังรายละเอียดเกินจำเป็น)
    - PR ไม่มียอดเงิน (ตัดทิ้งเสมอ แม้ log เก่าจะเคยเก็บ 'ยอดประมาณ' ไว้)
    - นับใบละครั้ง: ถ้าเอกสารเดิมถูกกด approve ซ้ำ (เช่นรอบเช้า+รอบบ่าย) เก็บครั้งแรกที่สำเร็จ"""
    best: dict[tuple, dict] = {}
    order: list[tuple] = []
    for r in records:
        kind = r.get("kind", "")
        row = {
            "ts": r.get("ts", ""),
            "kind": kind,
            "co": r.get("company", ""),
            "name": r.get("name", ""),
            "who": r.get("partner") or "",          # PO: vendor · PR: ผู้ขอ
            "owner": r.get("owner") or "",          # PO: buyer · PR: แผนก
            "amount": r.get("amount") if kind == "PO" else None,
            "result": r.get("result", ""),
            "created": r.get("created_at") or "",
            "requested": r.get("requested_at") or "",
            "n_items": len(r.get("lines") or []),
        }
        key = (row["co"], kind, row["name"])
        if not row["name"]:                          # ไม่มีเลขที่ → ไม่รวมกลุ่ม
            key = (id(r),)
        prev = best.get(key)
        if prev is None:
            best[key] = row
            order.append(key)
            continue
        # เลือกตัวที่ผลดีกว่า ถ้าผลเท่ากันเลือกเวลาที่เร็วกว่า (เวลาที่ approve สำเร็จจริงครั้งแรก)
        rank = lambda x: (0 if x["result"] == "ok" else 1, x["ts"] or "9999")  # noqa: E731
        if rank(row) < rank(prev):
            best[key] = {**row, "amount": row["amount"] if row["amount"] is not None else prev["amount"]}
        elif prev["amount"] is None and row["amount"] is not None:
            prev["amount"] = row["amount"]
    return [best[k] for k in order]


def _aesgcm_encrypt():
    """คืนฟังก์ชัน enc(key, iv, plaintext) -> ct||tag
    ใช้ `cryptography` ถ้าโหลดได้ · ถ้าถูก AppLocker บล็อก (_rust.pyd → ImportError/OSError) ใช้ตัว Python ล้วน
    ผลลัพธ์เหมือนกันทุกไบต์ (ทดสอบเทียบกันใน tests/test_mock.py)"""
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        return lambda k, iv, pt: AESGCM(k).encrypt(iv, pt, None), "cryptography"
    except Exception:            # ImportError / OSError (DLL blocked)
        from .aesgcm_pure import aes_gcm_encrypt
        return aes_gcm_encrypt, "pure-python"


def encrypt_payload(payload: dict, users: list[dict]) -> dict:
    """AES-GCM ข้อมูล + ห่อ key ต่อ user ด้วย PBKDF2-SHA256(user.lower():pin)"""
    from .aesgcm_pure import pbkdf2_sha256     # hashlib — ไม่มี DLL
    enc, backend = _aesgcm_encrypt()
    if backend != "cryptography":
        print(f"[dashboard] encrypt backend: {backend}")

    data_key = secrets.token_bytes(32)
    salt = secrets.token_bytes(16)
    iv = secrets.token_bytes(12)
    ct = enc(data_key, iv, json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    wrapped = []
    for u in users:
        name, pin = str(u["user"]).strip(), str(u["pin"]).strip()
        kek = pbkdf2_sha256(f"{name.lower()}:{pin}".encode("utf-8"), salt, PBKDF2_ITERS, 32)
        wiv = secrets.token_bytes(12)
        wrapped.append({"user": name, "iv": _b64(wiv), "key": _b64(enc(kek, wiv, data_key))})
    return {"v": 1, "kdf": {"salt": _b64(salt), "iters": PBKDF2_ITERS}, "users": wrapped,
            "data": {"iv": _b64(iv), "ct": _b64(ct)}}


def build(records: list[dict], cfg: dict, out: Path | None = None) -> Path:
    dcfg = cfg.get("dashboard", {}) or {}
    users = dcfg.get("users") or [{"user": "Demand Planning", "pin": "123456"}]
    title = dcfg.get("title") or "SLC Approve Dashboard"
    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "title": title,
        "companies": sorted({r.get("company") for r in records if r.get("company")}),
        "records": slim_records(records),
    }
    blob = encrypt_payload(payload, users)
    tpl = (HERE / "template.html").read_text(encoding="utf-8")
    html = tpl.replace("__TITLE__", title).replace("__BLOB__", json.dumps(blob)) \
              .replace("__GENERATED__", payload["generated_at"].replace("T", " "))
    out = out or (DIST / "index.html")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return out


if __name__ == "__main__":
    import sys
    import yaml
    sys.path.insert(0, str(ROOT))
    from odoo.history import History
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8")) or {}
    hist = History(ROOT / "logs")
    p = build(hist.load(), cfg)
    print(f"[dashboard] สร้างแล้ว {p} ({p.stat().st_size // 1024} KB, {len(hist.load())} records)")
