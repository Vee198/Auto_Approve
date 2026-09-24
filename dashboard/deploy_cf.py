"""
Deploy dashboard/dist → Cloudflare Pages
  ทางหลัก : wrangler (ถ้าติดตั้งและ `wrangler login` แล้ว) → `wrangler pages deploy dashboard/dist --project-name <proj>`
  ทางสำรอง: Direct Upload API (ต้องมี CF_API_TOKEN, CF_ACCOUNT_ID ใน .env)
ค่าตั้ง (.env): CF_PAGES_PROJECT = ชื่อ project (default slc-approve-dashboard) · CF_DEPLOY = wrangler | api | auto (default auto)
รัน:  python -m dashboard.deploy_cf
"""
from __future__ import annotations

import base64
import json
import mimetypes
import os
import re
import shutil
import subprocess
from pathlib import Path

import requests

HERE = Path(__file__).parent
DIST = HERE / "dist"
API = "https://api.cloudflare.com/client/v4"


class DeployError(RuntimeError):
    pass


def _cfg() -> tuple[str, str, str]:
    tok, acct, proj = os.getenv("CF_API_TOKEN"), os.getenv("CF_ACCOUNT_ID"), os.getenv("CF_PAGES_PROJECT")
    missing = [k for k, v in [("CF_API_TOKEN", tok), ("CF_ACCOUNT_ID", acct), ("CF_PAGES_PROJECT", proj)] if not v]
    if missing:
        raise DeployError("ยังไม่ได้ตั้งค่าใน .env: " + ", ".join(missing))
    return tok, acct, proj


def _hash(content: bytes, ext: str) -> str:
    """แบบเดียวกับ wrangler: blake3(base64(content) + ext) ตัด 32 ตัวอักษร"""
    try:
        import blake3
    except ImportError as e:
        raise DeployError("ยังไม่ได้ติดตั้ง blake3 — รัน RUN.bat ใหม่") from e
    return blake3.blake3((base64.b64encode(content).decode() + ext).encode()).hexdigest()[:32]


ROOT = HERE.parent
NODE_DIRS = [ROOT / "node_modules" / ".bin", Path.home() / "Desktop" / "tools" / "node",
             Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "nodejs"]


def _with_node_path() -> str:
    """PATH ที่รวมตำแหน่ง node/wrangler ที่โปรเจกต์นี้ใช้ (local node_modules, Node portable, Node ปกติ)"""
    extra = [str(d) for d in NODE_DIRS if d.exists()]
    return os.pathsep.join(extra + [os.environ.get("PATH", "")])


def _wrangler_cmd() -> list[str] | None:
    """หา wrangler ตามลำดับ: node_modules ของโปรเจกต์ → global → npx"""
    path = _with_node_path()
    for name in ("wrangler.cmd", "wrangler"):
        w = shutil.which(name, path=path)
        if w:
            return [w]
    npx = shutil.which("npx.cmd", path=path) or shutil.which("npx", path=path)
    return [npx, "--yes", "wrangler"] if npx else None


def _run(cmd: list[str], timeout: int = 300) -> tuple[int, str]:
    env = {**os.environ, "PATH": _with_node_path(), "CI": "1"}   # CI=1 กัน wrangler ถามโต้ตอบ
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout, shell=False, env=env)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def _create_project(cmd: list[str], proj: str, branch: str) -> None:
    print(f"[deploy] ยังไม่มี Pages project '{proj}' — กำลังสร้างให้ ...")
    rc, out = _run(cmd + ["pages", "project", "create", proj, "--production-branch", branch], timeout=180)
    if rc != 0 and "already exists" not in out.lower():
        raise DeployError(f"สร้าง project '{proj}' ไม่สำเร็จ:\n{out[-600:]}")


def deploy_wrangler(dist: Path, proj: str, branch: str = "main") -> str:
    cmd = _wrangler_cmd()
    if not cmd:
        raise DeployError("ไม่พบ wrangler/npx บนเครื่อง — รัน: RUN.bat cf-setup")
    if not (dist / "index.html").exists():
        raise DeployError(f"ยังไม่มีไฟล์ {dist / 'index.html'} — ต้อง build ก่อน")
    args = ["pages", "deploy", str(dist), "--project-name", proj, "--branch", branch, "--commit-dirty=true"]

    print(f"[deploy] wrangler pages deploy → project '{proj}' branch '{branch}' ...")
    rc, out = _run(cmd + args)
    low = out.lower()
    if rc != 0 and ("project not found" in low or "does not exist" in low or "8000007" in out):
        _create_project(cmd, proj, branch)          # project หาย/ยังไม่ได้สร้าง → สร้างแล้วลองใหม่ 1 ครั้ง
        rc, out = _run(cmd + args)
        low = out.lower()
    if rc != 0:
        if "login" in low or "authenticat" in low or "credential" in low:
            raise DeployError("wrangler ยังไม่ได้ login — รัน: RUN.bat cf-setup\n" + out[-400:])
        raise DeployError("wrangler ล้มเหลว:\n" + out[-800:])

    # wrangler พิมพ์ URL ของ deployment (มี hash นำหน้า) — ลิงก์ที่ให้ทีมใช้คือ URL หลักของ project
    m = re.search(r"https://[\w.-]+\.pages\.dev\S*", out)
    if m:
        print(f"[deploy] deployment นี้: {m.group(0)}")
    return f"https://{proj}.pages.dev"


def deploy(dist: Path = DIST) -> str:
    proj = os.getenv("CF_PAGES_PROJECT") or "slc-approve-dashboard"
    mode = (os.getenv("CF_DEPLOY") or "auto").lower()
    branch = os.getenv("CF_PAGES_BRANCH", "main")
    if mode in ("auto", "wrangler") and _wrangler_cmd():
        return deploy_wrangler(dist, proj, branch)
    if mode == "wrangler":
        raise DeployError("CF_DEPLOY=wrangler แต่ไม่พบ wrangler/npx บนเครื่อง")
    return deploy_api(dist)


def deploy_api(dist: Path = DIST) -> str:
    """Direct Upload API (ไม่ต้องใช้ Node)"""
    tok, acct, proj = _cfg()
    h = {"Authorization": f"Bearer {tok}"}
    files = [p for p in dist.rglob("*") if p.is_file()]
    if not files:
        raise DeployError(f"ไม่มีไฟล์ใน {dist} — build ก่อน")

    # 1) upload token (JWT) ของ project
    r = requests.get(f"{API}/accounts/{acct}/pages/projects/{proj}/upload-token", headers=h, timeout=30)
    if r.status_code == 404:
        raise DeployError(f"ไม่พบ Pages project '{proj}' — สร้างใน Cloudflare ก่อน (Workers & Pages → Create → Pages → Upload assets)")
    r.raise_for_status()
    jwt = r.json()["result"]["jwt"]
    jh = {"Authorization": f"Bearer {jwt}"}

    # 2) manifest + เช็คว่าไฟล์ไหนต้องอัปโหลด
    manifest, payload = {}, {}
    for p in files:
        content = p.read_bytes()
        ext = p.suffix.lstrip(".")
        hh = _hash(content, ext)
        manifest["/" + p.relative_to(dist).as_posix()] = hh
        payload[hh] = {"key": hh, "value": base64.b64encode(content).decode(), "base64": True,
                       "metadata": {"contentType": mimetypes.guess_type(p.name)[0] or "application/octet-stream"}}
    r = requests.post(f"{API}/pages/assets/check-missing", headers=jh, json={"hashes": list(payload)}, timeout=30)
    r.raise_for_status()
    missing = r.json()["result"]

    # 3) upload ที่ขาด (ทีละก้อน ≤ 50 MB)
    if missing:
        r = requests.post(f"{API}/pages/assets/upload", headers=jh, json=[payload[k] for k in missing], timeout=120)
        r.raise_for_status()
        if not r.json().get("success", True):
            raise DeployError(f"upload ไม่สำเร็จ: {r.text[:300]}")
    r = requests.post(f"{API}/pages/assets/upsert-hashes", headers=jh, json={"hashes": list(payload)}, timeout=30)

    # 4) สร้าง deployment
    branch = os.getenv("CF_PAGES_BRANCH", "main")   # production branch ของ project (ค่า default ตอนสร้าง = main)
    r = requests.post(f"{API}/accounts/{acct}/pages/projects/{proj}/deployments", headers=h,
                      files={"manifest": (None, json.dumps(manifest), "application/json"), "branch": (None, branch)}, timeout=60)
    r.raise_for_status()
    res = r.json()
    if not res.get("success"):
        raise DeployError(f"สร้าง deployment ไม่สำเร็จ: {json.dumps(res.get('errors'), ensure_ascii=False)[:300]}")
    return res["result"].get("url") or f"https://{proj}.pages.dev"


if __name__ == "__main__":
    import sys

    from dotenv import load_dotenv
    load_dotenv(HERE.parent / ".env")
    try:
        url = deploy()
    except DeployError as e:
        print("\n[deploy] ไม่สำเร็จ:\n" + str(e))
        print("\nทางสำรอง: เปิด https://dash.cloudflare.com → Workers & Pages → slc-approve-dashboard → "
              "Create deployment → ลากไฟล์ index.html ในโฟลเดอร์ที่เปิดให้นี้ไปวาง")
        try:
            os.startfile(DIST)      # เปิดโฟลเดอร์ dist ให้ลากไฟล์ได้เลย
        except Exception:
            print(f"(โฟลเดอร์: {DIST})")
        sys.exit(1)
    print("\n" + "=" * 60)
    print(f"  เสร็จแล้ว → {url}")
    print("  login:  Demand Planning  /  PIN ตาม config.yaml")
    print("  (deploy ครั้งแรกอาจต้องรอ ~1 นาทีให้ Cloudflare พร้อม)")
    print("=" * 60)
