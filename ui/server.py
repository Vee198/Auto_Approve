"""
Review UI server (FastAPI) — หน้าเดียว: ดูรายการ → ติ๊ก → Approve Selected
"""
from __future__ import annotations

import asyncio
import os
import socket
import sys
from datetime import datetime
from html import escape
import json
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse

HERE = Path(__file__).parent


def _now_hm() -> str:
    """เวลาบนเครื่องเจ้าของ (ไทยอยู่แล้ว) แบบ HH:MM — ใช้โชว์ว่า sync ล่าสุดเมื่อไร"""
    return datetime.now().strftime("%H:%M")


_DP_LOG = HERE.parent / "logs" / "dp_push.log"


def _dplog(*args) -> None:
    """print + เขียนลง logs/dp_push.log ด้วย (30/09/2026) — เดิมผลการส่งขึ้น dp อยู่แค่ในหน้าต่างดำของ RUN.bat
    ปิดหน้าต่างแล้วไม่เหลือหลักฐานว่าทำไมไม่ส่ง · ไฟล์มี UTF-8 BOM ให้ PowerShell 5 อ่านไทยได้ · เกิน 1 MB ตัดเหลือท้าย 500 KB"""
    msg = " ".join(str(a) for a in args)
    print(msg)
    try:
        _DP_LOG.parent.mkdir(parents=True, exist_ok=True)
        if _DP_LOG.exists() and _DP_LOG.stat().st_size > 1_000_000:
            _DP_LOG.write_bytes(b"\xef\xbb\xbf" + _DP_LOG.read_bytes()[-500_000:])
        if not _DP_LOG.exists():
            _DP_LOG.write_bytes(b"\xef\xbb\xbf")
        with _DP_LOG.open("a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")
    except Exception:  # noqa: BLE001 — เขียน log ไม่ได้ห้ามทำให้การส่งล้ม
        pass


def build_app(state: dict) -> FastAPI:
    """
    state = {
      "session": OdooSession, "collector": Collector, "executor_factory": callable(dry_run)->Executor,
      "config": dict, "quit_event": asyncio.Event
    }
    """
    app = FastAPI(title="Auto Approve Odoo")
    lock = asyncio.Lock()   # กันกด approve ซ้อนกัน
    cache = {"docs": {}, "summary": None}   # docs: {(model,id): doc}  summary: อีเมลสรุปล่าสุดที่ยังไม่ส่ง

    @app.get("/", response_class=HTMLResponse)
    async def index():
        return (HERE / "index.html").read_text(encoding="utf-8")

    @app.get("/api/meta")
    async def meta():
        s = state["session"]
        m = state["config"].get("mail", {})
        return {"user": s.user_name, "uid": s.uid, "odoo_url": s.odoo_url, "companies": state["config"].get("companies", []),
                "dry_run_default": bool(state["config"].get("dry_run", False)),
                "mail": {"summary_to": m.get("summary", {}).get("to", []), "summary_cc": m.get("summary", {}).get("cc", []), "summary_cc_approve": _mail_cc("approve", m.get("summary", {})),
                         "summary_cc_exec": _mail_cc("exec", m.get("summary", {})),
                         "summary_enabled": bool(m.get("summary", {}).get("enabled", True)),
                         "ask_to": m.get("ask", {}).get("to", []), "ask_templates": m.get("ask", {}).get("templates", []),
                         "my_email": s.user_email}}

    @app.get("/api/pending")
    async def pending():
        async with lock:
            try:
                data = await state["collector"].collect()
            except Exception as e:  # noqa: BLE001
                return JSONResponse({"error": str(e)}, status_code=500)
        cache["docs"] = {(d["model"], d["id"]): d for k in ("po", "pr") for d in data[k]}
        return data

    @app.post("/api/approve")
    async def approve(req: Request):
        body = await req.json()
        items = body.get("items") or []
        dry_run = bool(body.get("dry_run", False))
        if not items:
            return JSONResponse({"error": "ไม่มีรายการที่เลือก"}, status_code=400)
        async with lock:
            ex = state["executor_factory"](dry_run)
            results = await ex.approve_many(items)
        out = {"results": results, "dry_run": dry_run, "summary": None}
        hist = state.get("history")
        if hist and not dry_run:
            run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
            hist.append([hist.make_record(r, cache["docs"].get((r["model"], int(r["id"])), {}),
                                          state["session"].user_name, run_id) for r in results])
        mailer = state.get("mailer")
        mcfg = state["config"].get("mail", {}).get("summary", {})
        if mailer and not dry_run and mcfg.get("enabled", True) and any(r.get("ok") for r in results):
            summ = mailer.build_summary(results, cache["docs"])
            cache["summary"] = summ
            out["summary"] = {"subject": summ["subject"], "html": summ["html"], "stats": summ["stats"],
                              "to": mcfg.get("to", []), "cc": _mail_cc("approve", mcfg)}
        return out

    @app.post("/api/reject")
    async def reject(req: Request):
        """ตีกลับใบเดียวพร้อมเหตุผล (คนกดยืนยันในหน้า UI ก่อนเสมอ)  body: {model, id, reason, dry_run}

        เหตุผล**บังคับกรอก** (เจ้าของสั่ง 19/09/2026) — Odoo ไม่บังคับ แต่ถ้าไม่กรอก คนที่ถูกตีกลับจะไม่รู้ว่าต้องแก้อะไร
        ทำทีละใบโดยตั้งใจ ไม่มีโหมดตีกลับหลายใบรวดเดียว — เหตุผลต้องตรงกับเนื้องานของแต่ละใบ และกดผิดใบเสียหายกว่า approve
        """
        body = await req.json()
        model = str(body.get("model") or "")
        reason = str(body.get("reason") or "").strip()
        dry_run = bool(body.get("dry_run", False))
        try:
            rec_id = int(body.get("id"))
        except (TypeError, ValueError):
            return JSONResponse({"error": "ไม่มีเลขที่เอกสาร"}, status_code=400)
        if model not in ("purchase.order", "purchase.request"):
            return JSONResponse({"error": f"ยังไม่รองรับการตีกลับของ {model}"}, status_code=400)
        if not reason:
            return JSONResponse({"error": "กรุณากรอกเหตุผลที่ตีกลับ"}, status_code=400)
        async with lock:
            ex = state["executor_factory"](dry_run)
            results = await ex.reject_many([{"model": model, "id": rec_id, "reason": reason}])
        res = results[0]
        out = {"result": res, "dry_run": dry_run, "posted": None, "post_error": ""}
        if dry_run or not res.get("ok"):
            return out
        # ตีกลับสำเร็จแล้ว → โพสต์เหตุผลลง chatter ให้คนขอเห็น (Odoo ส่งอีเมลแจ้งเอง)
        # ล้มตรงนี้ไม่ทำให้การตีกลับเป็นโมฆะ — ใบถูกตีกลับใน Odoo ไปแล้ว จึงรายงานแยกเป็น post_error
        mailer = state.get("mailer")
        if mailer:
            to = state["config"].get("mail", {}).get("ask", {}).get("to", [])
            try:
                out["posted"] = await mailer.post_reject(model, rec_id, reason, to)
            except Exception as e:  # noqa: BLE001
                out["post_error"] = str(e)
        hist = state.get("history")
        if hist:
            run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
            hist.append([hist.make_record(res, cache["docs"].get((model, rec_id), {}),
                                          state["session"].user_name, run_id)])
        return out

    @app.post("/api/mail/summary")
    async def mail_summary(req: Request):
        """ส่งอีเมลสรุปล่าสุด — คนกดยืนยันในหน้า UI ก่อนเสมอ  body: {to_self: bool}"""
        body = await req.json()
        mailer = state.get("mailer")
        summ = cache.get("summary")
        if not mailer or not summ:
            return JSONResponse({"error": "ไม่มีอีเมลสรุปที่รอส่ง"}, status_code=400)
        mcfg = state["config"].get("mail", {}).get("summary", {})
        if body.get("to_self"):
            to, cc = [state["session"].user_email], []
        else:
            to, cc = list(mcfg.get("to", [])), _mail_cc("approve", mcfg)
        if not to:
            return JSONResponse({"error": "ไม่มีผู้รับ (ตั้งใน config.yaml → mail.summary.to)"}, status_code=400)
        async with lock:
            try:
                res = await mailer.send_mail(summ["subject"], summ["html"], to, cc)
            except Exception as e:  # noqa: BLE001
                return JSONResponse({"error": str(e)}, status_code=500)
        if not body.get("to_self"):
            cache["summary"] = None
        return {"ok": True, "to": to, "cc": cc, **res}

    @app.get("/api/daily")
    async def daily(req: Request):
        """พรีวิวสรุปรายวัน (จากประวัติ) — ?date=YYYY-MM-DD (default วันนี้)"""
        hist, mailer = state.get("history"), state.get("mailer")
        if not hist or not mailer:
            return JSONResponse({"error": "ประวัติ/mailer ไม่พร้อม"}, status_code=400)
        day = req.query_params.get("date") or datetime.now().strftime("%Y-%m-%d")
        recs = hist.load(date_from=day, date_to=day)
        summ = mailer.build_daily(recs, day, state["session"].user_name)
        mcfg = state["config"].get("mail", {}).get("summary", {})
        return {**summ, "date": day, "to": mcfg.get("to", []), "cc": _mail_cc("exec", mcfg)}

    @app.post("/api/mail/daily")
    async def mail_daily(req: Request):
        """ส่งสรุปรายวัน — คนกดยืนยันในหน้า UI ก่อนเสมอ  body: {date, to_self}"""
        body = await req.json()
        hist, mailer = state.get("history"), state.get("mailer")
        if not hist or not mailer:
            return JSONResponse({"error": "ประวัติ/mailer ไม่พร้อม"}, status_code=400)
        day = body.get("date") or datetime.now().strftime("%Y-%m-%d")
        summ = mailer.build_daily(hist.load(date_from=day, date_to=day), day, state["session"].user_name)
        mcfg = state["config"].get("mail", {}).get("summary", {})
        if body.get("to_self"):
            to, cc = [state["session"].user_email], []
        else:
            to, cc = list(mcfg.get("to", [])), _mail_cc("exec", mcfg)
        if not to:
            return JSONResponse({"error": "ไม่มีผู้รับ (ตั้งใน config.yaml → mail.summary.to)"}, status_code=400)
        async with lock:
            try:
                res = await mailer.send_mail(summ["subject"], summ["html"], to, cc)
            except Exception as e:  # noqa: BLE001
                return JSONResponse({"error": str(e)}, status_code=500)
        return {"ok": True, "to": to, "cc": cc, **res}

    @app.post("/api/ask")
    async def ask(req: Request):
        """โพสต์คำถามลง chatter ของใบนั้น + tag ทีม Demand Planning  body: {model, id, text}"""
        body = await req.json()
        mailer = state.get("mailer")
        text = (body.get("text") or "").strip()
        if not mailer:
            return JSONResponse({"error": "mailer ไม่พร้อม"}, status_code=400)
        if not text:
            return JSONResponse({"error": "กรุณาพิมพ์คำถาม"}, status_code=400)
        to = state["config"].get("mail", {}).get("ask", {}).get("to", [])
        if not to:
            return JSONResponse({"error": "ไม่มีผู้รับ (ตั้งใน config.yaml → mail.ask.to)"}, status_code=400)
        async with lock:
            try:
                res = await mailer.ask(body["model"], int(body["id"]), text, to)
            except Exception as e:  # noqa: BLE001
                return JSONResponse({"error": str(e)}, status_code=500)
        return {"ok": True, "to": to, **res}

    # ------------------------------------------------------------ history
    def _filters(q) -> dict:
        return {"company": q.get("company") or None, "kind": q.get("kind") or None, "result": q.get("result") or None,
                "date_from": q.get("from") or None, "date_to": q.get("to") or None}

    @app.get("/api/history")
    async def history(req: Request):
        hist = state.get("history")
        if not hist:
            return {"records": [], "summary": [], "companies": []}
        recs = hist.load(**_filters(req.query_params))
        companies = sorted({r.get("company") for r in hist.load() if r.get("company")})
        return {"records": recs, "summary": hist.summarize(recs), "companies": companies,
                "export_dir": str(hist.export_dir)}

    @app.post("/api/history/export")
    async def history_export(req: Request):
        body = await req.json()
        hist = state.get("history")
        recs = hist.load(**_filters(body.get("filters") or {}))
        if not recs:
            return JSONResponse({"error": "ไม่มีรายการตามเงื่อนไขที่เลือก"}, status_code=400)
        try:
            path = hist.export_xlsx(recs) if body.get("format") == "xlsx" else hist.export_csv(recs)
        except Exception as e:  # noqa: BLE001
            return JSONResponse({"error": str(e)}, status_code=500)
        return {"ok": True, "path": str(path), "count": len(recs)}

    @app.post("/api/history/open_folder")
    async def open_folder():
        hist = state.get("history")
        hist.export_dir.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(str(hist.export_dir))  # noqa: S606
        return {"ok": True, "path": str(hist.export_dir)}

    @app.get("/history/print", response_class=HTMLResponse)
    async def history_print(req: Request):
        """หน้าสำหรับพิมพ์ / Save as PDF จาก browser"""
        hist = state.get("history")
        recs = hist.load(**_filters(req.query_params))
        summ = hist.summarize(recs)
        fmt = lambda x: f"{float(x or 0):,.2f}"  # noqa: E731

        def _items(r):
            return "; ".join("%s ×%g" % (l.get("product"), l.get("qty") or 0) for l in (r.get("lines") or []))
        rows = "".join(
            f"<tr><td>{escape(r['ts'].replace('T', ' '))}</td><td>{escape(r.get('company', ''))}</td><td>{r.get('kind', '')}</td>"
            f"<td>{escape(r.get('name', ''))}</td><td>{escape(r.get('partner') or '')}</td><td>{escape(r.get('owner') or '')}</td>"
            f"<td class='n'>{fmt(r['amount']) if r.get('amount') is not None else ''}</td>"
            f"<td>{escape(_items(r))}</td>"
            f"<td>{r.get('result', '')}</td></tr>" for r in recs)
        srows = "".join(f"<tr><td>{escape(s['company'])}</td><td class='n'>{s['po']}</td><td class='n'>{fmt(s['po_amount'])}</td>"
                        f"<td class='n'>{s['pr']}</td><td class='n'>{s['failed']}</td></tr>" for s in summ)
        f = _filters(req.query_params)
        cond = ", ".join(f"{k}={v}" for k, v in f.items() if v) or "ทั้งหมด"
        return f"""<!doctype html><html lang="th"><head><meta charset="utf-8"><title>ประวัติการ approve</title>
<style>body{{font-family:'Segoe UI',Tahoma,sans-serif;font-size:11px;margin:20px}} h1{{font-size:16px;margin:0 0 4px}}
table{{border-collapse:collapse;width:100%;margin:8px 0 16px}} th,td{{border:1px solid #999;padding:3px 5px;text-align:left;vertical-align:top}}
th{{background:#eee}} td.n{{text-align:right;white-space:nowrap}} .sub{{color:#666}} @media print{{button{{display:none}}}}</style></head><body>
<button onclick="window.print()">🖨 พิมพ์ / Save as PDF</button>
<h1>Auto Approve Odoo — ประวัติการ approve PO/PR</h1>
<div class="sub">เงื่อนไข: {escape(cond)} | สร้างเมื่อ {datetime.now():%d/%m/%Y %H:%M} | ผู้กด: {escape(state['session'].user_name)}</div>
<h3>สรุปต่อบริษัท</h3><table><tr><th>บริษัท</th><th>PO (ใบ)</th><th>ยอด PO (฿)</th><th>PR (ใบ)</th><th>ไม่สำเร็จ/ข้าม</th></tr>{srows}</table>
<h3>รายละเอียด ({len(recs)} ใบ)</h3><table><tr><th>เวลา</th><th>บริษัท</th><th>ประเภท</th><th>เลขที่</th><th>Vendor / ผู้ขอ</th><th>Buyer / แผนก</th><th>ยอด (฿)</th><th>รายการ</th><th>ผล</th></tr>{rows}</table>
<script>if(location.search.includes('autoprint=1'))setTimeout(()=>window.print(),400)</script></body></html>"""

    # ------------------------------------------------------------ dashboard (Cloudflare Pages) — ถอดออก 30/09/2026
    # บริษัทห้ามเอาข้อมูลออกนอก → ปุ่ม 🌐 Publish Dashboard ถูกลบจากหน้า UI แล้ว endpoint นี้ตอบ 410 เสมอ (กันสคริปต์เก่าเรียก)
    @app.post("/api/dashboard/publish")
    async def dashboard_publish(req: Request):
        return JSONResponse({"error": "ปิดใช้งานแล้ว (30/09/2026) — บริษัทไม่ให้ส่งข้อมูลขึ้น Cloudflare"}, status_code=410)

    @app.post("/api/quit")
    async def quit_():
        state["quit_event"].set()
        return {"ok": True}

    # ------------------------------------------------------------ PO ค้างรับ / export วันที่ PO ให้ Demand Planning Dashboard (dp)
    def _year(v) -> int | None:
        """แปลงค่า year ที่รับจากหน้า UI → int หรือ None (= ทุกปี)  ค่าว่าง/'all'/แปลงไม่ได้ = ปีปัจจุบัน/ทุกปี
        default = ปีปัจจุบัน (เจ้าของขอ 3 ก.ย. 2569: ไม่อยากให้ PO เก่าค้างจากปีก่อนๆ โผล่มาทำทีมตกใจ)"""
        from odoo.po_dates import current_year
        if v is None or v == "":
            return current_year()
        if str(v).lower() in ("all", "ทั้งหมด", "0"):
            return None
        try:
            return int(v)
        except (TypeError, ValueError):
            return current_year()

    def _flag(v) -> bool:
        """ค่า true/false ที่ส่งมาจากหน้า UI (query string หรือ JSON)"""
        return str(v).strip().lower() in ("1", "true", "yes", "on")

    def _companies(v) -> list[int] | None:
        """
        บริษัทที่จะแสดงในแท็บ "PO ค้างรับ" → list ของ company id หรือ None (= ทุกบริษัท)
        ไม่ส่งค่ามา = ใช้ค่าเริ่มต้นจาก config.yaml → po_dates.companies (ปัจจุบัน [1] = เฉพาะ Aesthetic Answer
        เพราะเจ้าของบอกว่า Lumie House ไม่เกี่ยวกับทีม Demand Planning) · ส่ง "all" = ทุกบริษัท
        """
        if v is None or v == "":
            cfg = (state["config"].get("po_dates") or {}).get("companies")
            return [int(c) for c in cfg] if cfg else None
        if str(v).strip().lower() in ("all", "ทั้งหมด", "0"):
            return None
        try:
            return [int(c) for c in (v if isinstance(v, list) else str(v).split(","))]
        except (TypeError, ValueError):
            return None

    @app.get("/api/po_dates")
    async def po_dates_list(req: Request):
        """รายละเอียด PO ที่ยังค้างรับของจริงจาก Odoo ทีละบรรทัด (read-only ล้วน) — ใช้แสดงในแท็บ "📦 PO ค้างรับ"
        ?year=2026 (ค่าเริ่มต้น = ปีปัจจุบัน) · ?year=all = ทุกปี · ?include_ex=1 = รวมรหัส EX (ค่าใช้จ่าย) ด้วย"""
        from odoo.po_dates import companies_in, count_junk, fetch_outstanding_po_lines, filter_companies, filter_ex
        year = _year(req.query_params.get("year"))
        include_ex = _flag(req.query_params.get("include_ex"))
        company_ids = _companies(req.query_params.get("company"))
        cat = req.query_params.get("cat") or None
        async with lock:
            try:
                all_rows = await fetch_outstanding_po_lines(state["session"].rpc, year)
            except Exception as e:  # noqa: BLE001
                return JSONResponse({"error": str(e)}, status_code=500)
        from odoo.category import categories_in, filter_category
        in_co, hidden_company = filter_companies(all_rows, company_ids)
        cats = categories_in(filter_ex(in_co, include_ex, view=True)[0])     # dropdown หมวด (ก่อนกรองหมวด)
        in_co = filter_category(in_co, cat)                                   # 4/11/2026 หมวดตาม Prefix รหัส Odoo
        rows, hidden_ex = filter_ex(in_co, include_ex, view=True)
        from odoo.po_dates import filter_ghost, hidden_counts
        hide_ghost = _ghost(req.query_params.get("hide_ghost"))
        rows, hidden_ghost = filter_ghost(rows, hide_ghost)          # 4/11/2026 รอบ 11: ใบรับ "/" ค้างทั้งที่ Done+Bill ครบ
        from odoo.po_notes import filter_marked
        hide_marked = _ghost(req.query_params.get("hide_marked"))
        rows, hidden_marked = filter_marked(rows, hide_marked)        # 4/11/2026 รอบ 13: ทีม mark "ขยะ-ไม่ต้องสนใจ"
        hc = hidden_counts(in_co, include_ex)
        return {"rows": rows, "year": year, "include_ex": include_ex, "hidden_ex": hidden_ex,
                "hidden_junk": count_junk(in_co),   # 4/11/2026: ใบรับค้างทั้งที่รับครบแล้ว (ตัดเสมอ)
                "hidden_no_code": hc["no_code"], "hidden_partial": hc["partial"],   # 4/11/2026 รอบ 2 (เฉพาะหน้าจอ)
                "company": company_ids, "hidden_company": hidden_company,
                "hide_ghost": hide_ghost, "hidden_ghost": hidden_ghost, "hidden_cancelled": hc["cancelled"],
                "hide_marked": hide_marked, "hidden_marked": hidden_marked,
                "companies": companies_in(all_rows), "categories": cats, "cat": cat or ""}   # ให้หน้า UI สร้าง dropdown บริษัทเองจากข้อมูลจริง

    @app.post("/api/export_po_dates")
    async def export_po_dates(req: Request):
        """ดึงวันที่ PO ที่ยังค้างส่งจริงจาก Odoo (read-only ล้วน) → เขียนไฟล์ exports\\po_dates_*.csv
        ให้ลากเข้าเว็บ dp (เมนู "อัปเดตข้อมูล" ช่อง "③ อัปเดตวันที่ PO จาก Odoo") — ใช้ session ที่ login อยู่แล้ว
        body: {year} (ค่าเริ่มต้น = ปีปัจจุบัน, "all" = ทุกปี)"""
        from odoo.po_dates import build_po_dates_export
        try:
            body = await req.json()
        except Exception:  # noqa: BLE001
            body = {}
        year = _year(body.get("year"))
        include_ex = _flag(body.get("include_ex"))
        company_ids = _companies(body.get("company"))
        async with lock:
            try:
                res = await build_po_dates_export(state["session"].rpc, HERE.parent / "exports", year, include_ex, company_ids)
            except Exception as e:  # noqa: BLE001
                return JSONResponse({"error": str(e)}, status_code=500)
        return {**res, "year": year}

    def _mail_cc(kind: str, mcfg: dict) -> list[str]:
        """CC ของอีเมลสรุปแต่ละชนิด (ไม่ซ้ำ ไม่สนตัวพิมพ์) — 14/11/2026
        approve = summary.cc + summary.cc_approve_extra (nan.aa)            ← สรุปรายครั้งหลัง Approve (ไม่ CC ผู้บริหาร เพื่อไม่ให้เมลรก)
        exec    = summary.cc + summary.cc_exec (nisa/drsteven/fern.tt)     ← สรุปวันนี้ · วันหมดอายุ
        po      = summary.cc + po_dates.cc_extra (nan.aa) + summary.cc_exec ← PO ค้างรับ + วันหมดอายุ (+FIFO)"""
        mail = state["config"].get("mail", {})
        base = list(mcfg.get("cc", []) or [])
        if kind == "approve":
            extra = list(mcfg.get("cc_approve_extra", []) or [])
        elif kind == "po":
            extra = list(mail.get("po_dates", {}).get("cc_extra", []) or []) + list(mcfg.get("cc_exec", []) or [])
        else:
            extra = list(mcfg.get("cc_exec", []) or [])
        out: list[str] = []
        for a in base + extra:
            if a and a.lower() not in [x.lower() for x in out]:
                out.append(a)
        return out

    def _stale_days() -> int:
        """PO ค้างรับเกินกำหนด (จากวันนัดส่ง) กี่วันถึงนับเป็น "ผู้สมัคร PO ที่ยกเลิกแล้วแต่ไม่ลบ" — config po_dates.stale_days (default 90)"""
        try:
            return max(1, int((state["config"].get("po_dates") or {}).get("stale_days", 90)))
        except (TypeError, ValueError):
            return 90

    def _po_cc(mcfg: dict) -> list[str]:
        return _mail_cc("po", mcfg)

    def _po_attachments(rows: list[dict], year) -> tuple[list[tuple[str, bytes, str]], str]:
        """ไฟล์แนบอีเมล PO ค้างรับ: ① Excel รายบรรทัด (ชุดเดียวกับปุ่ม Export) ② Dashboard HTML ที่สร้างด้วย Node.js
        คืน (ไฟล์แนบ, ข้อความเตือน) · ไม่มีแถว = ไม่แนบ · Node ไม่มี/ล้ม = ข้าม ② แล้วบอกเหตุผล (อีเมลยังส่งได้)"""
        from odoo.po_dates import build_po_report
        from odoo.po_dashboard import build_po_dashboard
        if not rows:
            return [], ""
        scope = "PO ปี " + str(year) if year else "PO ทุกปี"
        atts: list[tuple[str, bytes, str]] = []
        res = build_po_report(rows, HERE.parent / "exports", "ปี " + str(year) if year else "ทุกปี", _stale_days())
        if res.get("path"):
            p = Path(res["path"])
            ext = p.suffix.lower()
            mime = ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if ext == ".xlsx"
                    else "text/csv")
            atts.append((f"po_outstanding_{datetime.now():%Y%m%d}{ext}", p.read_bytes(), mime))
        html_bytes, why = build_po_dashboard(rows, scope, save_dir=HERE.parent / "exports")   # เก็บสำเนาใน exports\ ด้วย
        if html_bytes:
            atts.append((f"po_dashboard_{datetime.now():%Y%m%d}.html", html_bytes, "text/html"))
        return atts, why

    @app.post("/api/po_note")
    async def po_note(req: Request):
        """บันทึก Status/Comment ของทีมต่อบรรทัด PO (logs/po_notes.json — ไม่แตะ Odoo) · body: {line_id, status, comment, po, product}
        status: "" ปกติ · "follow" กำลังตามอยู่ · "junk" ขยะ-ไม่ต้องสนใจ (ตัดจากเมล/Dashboard/dp)"""
        from odoo.po_notes import STATUS, save_note
        body = await req.json()
        try:
            rec = save_note(body.get("line_id"), body.get("status") or "", body.get("comment") or "", body.get("po") or "",
                            body.get("product") or "", getattr(state.get("session"), "user_name", "") or "")
        except Exception as e:  # noqa: BLE001
            return JSONResponse({"error": str(e)}, status_code=400)
        return {"ok": True, "note": rec, "label": STATUS.get(rec.get("status", ""), "ปกติ")}

    @app.post("/api/export_po_report")
    async def export_po_report(req: Request):
        """📗 Export Excel แท็บ "📦 PO ค้างรับ" — รายบรรทัด คอลัมน์เหมือนตารางในแอป (3 พ.ย. 2569)
        ใช้ตัวกรองเดียวกับตาราง (บริษัท/ปี/รวม EX) · ดึงสดจาก Odoo อีกครั้ง (read-only)  body: {year, include_ex, company, scope}"""
        from odoo.po_dates import build_po_report, fetch_outstanding_po_lines, filter_companies, filter_ex
        try:
            body = await req.json()
        except Exception:  # noqa: BLE001
            body = {}
        year = _year(body.get("year"))
        async with lock:
            try:
                all_rows = await fetch_outstanding_po_lines(state["session"].rpc, year)
                from odoo.category import filter_category
                in_co, _hc = filter_companies(all_rows, _companies(body.get("company")))
                in_co = filter_category(in_co, body.get("cat"))
                rows, _hx = filter_ex(in_co, _flag(body.get("include_ex")), view=True)
                from odoo.po_dates import filter_ghost
                rows, _hg = filter_ghost(rows, _ghost(body.get("hide_ghost")))
                from odoo.po_notes import filter_marked
                rows, _hm = filter_marked(rows, _ghost(body.get("hide_marked")))
                res = build_po_report(rows, HERE.parent / "exports", str(body.get("scope") or ""), _stale_days())
            except Exception as e:  # noqa: BLE001
                return JSONResponse({"error": str(e)}, status_code=500)
        return {**res, "year": year}

    def _ghost(v) -> bool:
        """checkbox "ซ่อนใบรับ '/' ค้าง" — ไม่ส่งมา = ซ่อน (ค่าเริ่มต้น)"""
        return True if v is None or v == "" else _flag(v)

    async def _combined_collect(year, include_ex: bool, company_ids, cat, hide_ghost: bool = True, hide_marked: bool = True) -> dict:
        """ข้อมูลอีเมลรวม (4/11/2026 รอบ 8): PO ค้างรับ (ตัวกรองแท็บ PO) + วันหมดอายุ (บริษัท/หมวดเดียวกัน · ทุกที่เก็บ ·
        หมดอายุแล้วปีนี้ + ใกล้หมด ≤warn_days) — ต้องเรียกใต้ lock"""
        from odoo.category import filter_category
        from odoo.combined_mail import build as build_combined
        from odoo.expiry_report import build_mail as build_expiry_mail
        from odoo.po_dates import fetch_outstanding_po_lines, filter_companies, filter_ex
        all_rows = await fetch_outstanding_po_lines(state["session"].rpc, year)
        in_co, _hc = filter_companies(all_rows, company_ids)
        in_co = filter_category(in_co, cat)
        po_rows, _hidden = filter_ex(in_co, include_ex, view=True)
        from odoo.po_dates import filter_ghost
        po_rows, _hg = filter_ghost(po_rows, hide_ghost)
        from odoo.po_notes import filter_marked
        po_rows, _hm = filter_marked(po_rows, hide_marked)
        po_summ = state["mailer"].build_po_dates_summary(po_rows, year, _stale_days())
        xfilters = {"horizon": "soon", "location": None, "q": None, "company": company_ids, "category": cat or None}
        # 4/11/2026 รอบ 15: ดึงทุกล็อตของบริษัท/หมวดนี้ — อีเมล+Excel ใช้เฉพาะ ≤warn_days (ex_rows) · Dashboard ได้ทุกล็อต (ex_all)
        from odoo.expiry import filter_rows as _fr
        ex_all, meta = await _expiry_fetch({**xfilters, "horizon": "all"}, apply_horizon=False)
        ex_all = filter_category(ex_all, cat)
        await _expiry_costs(ex_all)
        ex_rows = _fr(ex_all, "soon", None, None, category=cat or None)
        _keep = {id(r) for r in ex_rows}
        ex_all = [r for r in ex_all if id(r) in _keep or r.get("status") in ("watch", "ok")]   # ไม่เอาของหมดอายุปีก่อนๆ (เหมือนเดิม)
        ex_scope = _expiry_scope(xfilters, meta)
        ex_summ = build_expiry_mail(ex_rows, meta["warn_days"], meta["watch_days"], _expiry_scope(xfilters, meta, en=True))
        ff = await _fefo_collect(company_ids)
        kp = await _prpo_collect(company_ids, year)
        summ = build_combined(po_summ, ex_summ, year, ff, kp)
        po_scope = ("PO ปี " + str(year) if year else "PO ทุกปี") + (f" · หมวด {cat}" if cat else "")
        return {"summ": summ, "po_rows": po_rows, "ex_rows": ex_rows, "meta": meta, "po_scope": po_scope, "ex_scope": ex_scope, "ff": ff, "kp": kp, "ex_all": ex_all}

    async def _prpo_collect(company_ids, year) -> dict:
        """KPI PR → PO (16/11/2026 รอบ 19) — อ่านไม่ได้ = {"error"} อีเมล/Dashboard ยังไปต่อ · ต้องเรียกใต้ lock · ตั้งค่าใน config.yaml → pr_po"""
        from odoo.pr_po import fetch_pr_po
        cfg = state["config"].get("pr_po") or {}
        try:
            return await fetch_pr_po(state["session"].rpc, year, company_ids, cfg)
        except Exception as e:  # noqa: BLE001
            print(f"[pr_po] ! คำนวณ KPI PR→PO ไม่ได้: {e}")
            return {"error": (str(e).splitlines() or [repr(e)])[0], "sla": int(cfg.get("sla_days") or 7), "year": year}

    @app.get("/api/doc_trace")
    async def doc_trace(q: str = "", pick: str = ""):
        """🔎 ไล่ Timeline PR → PO → รับของ → บิล ของเลขเอกสาร q (read-only · 18/11/2026) — dp เรียกผ่าน /api/doc-trace"""
        from odoo.doc_trace import trace
        if len((q or "").strip()) < 3:
            return JSONResponse({"error": "พิมพ์เลข PR/PO อย่างน้อย 3 ตัวอักษร"}, status_code=400)
        return await _ro_job(("doc", q.strip().lower(), pick or ""), lambda rpc: trace(rpc, q, state["config"], pick or None))

    # 14/12/2026: เจ้าของ "ค้นหา PR/PO ชอบใช้ไม่ได้ บอกเกิน 1-2 นาที" — เดิมต้องรอ lock เดียวกับงานยาว (ส่งขึ้น dp ทุกเช้า ~5 นาที / ดึง approve)
    #   ใหม่: งานอ่านอย่างเดียว 2 ตัวนี้ใช้ **แท็บที่ 2** ของ browser เดิม (session.ro_rpc — cookie เดียวกัน) ไม่แตะ lock หลักเลย
    #   ro_lock = ทีละคำค้น (รอได้ 15 วิ) · เพดานเวลาทั้งงาน 70 วิ (dp ตัดที่ 90) · แคชผลเดิม 3 นาที (กดซ้ำ/สลับหน้าแล้วกลับมาไม่ต้องรอ)
    #   แท็บหลักถูกปิด → session.ensure_page() เปิดใหม่ให้เอง (log 27/11 · 8/12 · 11/12: "Target page, context or browser has been closed")
    ro_lock = asyncio.Lock()
    ro_cache: dict = {}
    RO_TTL, RO_WAIT, RO_MAX = 180, 15.0, 70.0

    async def _ro_job(key, fn):
        import time as _t
        hit = ro_cache.get(key)
        if hit and _t.time() - hit[0] < RO_TTL:
            return {**hit[1], "cached": True}
        try:
            await asyncio.wait_for(ro_lock.acquire(), RO_WAIT)
        except asyncio.TimeoutError:
            return JSONResponse({"busy": True, "error": "มีคนค้นหาอยู่ก่อน (คิวยาว) — ระบบจะลองใหม่ให้อัตโนมัติ"}, status_code=503)
        try:
            hit = ro_cache.get(key)
            if hit and _t.time() - hit[0] < RO_TTL:
                return {**hit[1], "cached": True}
            try:
                rpc = await state["session"].ro_rpc()
            except Exception as e:  # noqa: BLE001 — เปิดแท็บที่ 2 ไม่ได้ → ถอยไปใช้แท็บหลักแบบรอ lock สั้นๆ เหมือนเดิม
                print(f"[ro] เปิดแท็บอ่านอย่างเดียวไม่ได้ ({str(e).splitlines()[0][:120]}) — ใช้แท็บหลัก")
                if not await _lock_or_busy():
                    return _BUSY()
                try:
                    res = await asyncio.wait_for(fn(state["session"].rpc), RO_MAX)
                finally:
                    lock.release()
            else:
                res = await asyncio.wait_for(fn(rpc), RO_MAX)
            if isinstance(res, dict) and not res.get("error") and not res.get("need_pick") and not res.get("partial"):
                ro_cache[key] = (_t.time(), res)
                if len(ro_cache) > 200:
                    for k in sorted(ro_cache, key=lambda k: ro_cache[k][0])[:50]:
                        ro_cache.pop(k, None)
            return res
        except asyncio.TimeoutError:
            return JSONResponse({"busy": True, "error": f"Odoo ตอบช้าเกิน {int(RO_MAX)} วินาที — ระบบจะลองใหม่ให้อัตโนมัติ (ถ้ายังไม่ได้ เช็คว่าเปิด Odoo ในเบราว์เซอร์เองได้เร็วไหม / VPN)"}, status_code=503)
        except Exception as e:  # noqa: BLE001
            return JSONResponse({"error": (str(e).splitlines() or [repr(e)])[0][:300]}, status_code=500)
        finally:
            if ro_lock.locked():
                ro_lock.release()

    # 19/11/2026: ค้นหา PR/PO + สินค้า (dp) ต้องใช้ session Odoo เดียวกับงานอื่น (lock) — ตอนบอทกำลังส่งข้อมูลขึ้น dp / ดึงรายการ approve
    #   lock ถูกถือไว้นานหลายนาที → เดิมคำขอค้นหารอจน dp ตัดที่ 90 วินาที แล้วขึ้น "ติดต่อบอทไม่ได้" ทั้งที่บอทเปิดอยู่
    #   ตอนนี้รอ lock ไม่เกิน 10 วินาที ไม่ได้ = ตอบ 503 busy ทันที พร้อมข้อความว่าบอทกำลังทำงานอะไร
    async def _lock_or_busy(timeout: float = 10.0) -> bool:
        try:
            await asyncio.wait_for(lock.acquire(), timeout)
            return True
        except asyncio.TimeoutError:
            return False

    def _BUSY():
        return JSONResponse({"busy": True, "error": "บอทกำลังทำงานอื่นอยู่ (เช่น ส่งข้อมูลขึ้น dp / ดึงรายการรอ approve / เปิด PR) — รอ 1–2 นาทีแล้วกดค้นหาอีกครั้ง"},
                            status_code=503)

    @app.get("/api/product_trace")
    async def product_trace_api(q: str = "", pick: str = "", days: int = 365):
        """📦 ค้นชื่อ/รหัสสินค้า → PR / PO / ของเข้าล่าสุด (read-only · 18/11/2026) — dp เรียกผ่าน /api/prod-trace"""
        from odoo.doc_trace import product_trace
        if len((q or "").strip()) < 2 and not pick:
            return JSONResponse({"error": "พิมพ์ชื่อหรือรหัสสินค้าอย่างน้อย 2 ตัวอักษร"}, status_code=400)
        dd = max(30, min(730, int(days or 365)))
        return await _ro_job(("prod", q.strip().lower(), pick or "", dd), lambda rpc: product_trace(rpc, q, state["config"], pick or None, dd))

    # 🔁 24/11/2026: ซื้อขายระหว่างบริษัทในเครือ — dp (POST /api/ic) ส่งมาที่นี่ · เปิด SO ร่างฝั่งผู้ขาย + PR ส่งขออนุมัติฝั่งผู้ซื้อ
    #   body: {seller, buyer, lines:[{code, inv_id, s_code, s_inv_id, qty, price?}], markup, vat:{co: bool}, vat_rate, cost_incl_vat,
    #          note, target_date, user, dry_run (ค่าเริ่มต้น true)} · รอ lock ไม่เกิน 30 วิ ไม่งั้นตอบ 503 busy
    @app.post("/api/ic_order")
    async def ic_order_api(req: Request):
        from odoo.ic_order import IcError, ic_order
        from odoo.pr_create import PrCreateError
        try:
            body = await req.json()
        except Exception:  # noqa: BLE001
            body = {}
        dry = _flag(body.get("dry_run", True))
        if not await _lock_or_busy(30.0):
            return _BUSY()
        try:
            return await ic_order(state["session"].rpc, state["config"], body, dry_run=dry, uid=state["session"].uid)
        except (IcError, PrCreateError) as e:
            return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
        except Exception as e:  # noqa: BLE001
            return JSONResponse({"ok": False, "error": (str(e).splitlines() or [repr(e)])[0][:400]}, status_code=500)
        finally:
            lock.release()

    @app.get("/api/pr_po_diag")
    async def pr_po_diag():
        """ตรวจฟิลด์เชื่อม PR↔PO / วัน approved ที่โมดูล KPI เจอ (read-only) — เปิดใน browser ได้เลย"""
        from odoo.pr_po import diagnose
        async with lock:
            try:
                return await diagnose(state["session"].rpc, state["config"].get("pr_po") or {})
            except Exception as e:  # noqa: BLE001
                return JSONResponse({"error": str(e)}, status_code=500)

    async def _fefo_collect(company_ids) -> dict:
        """FIFO Analysis (FEFO) 90 วัน — อ่านไม่ได้ = {"error"} อีเมล/Dashboard ยังไปต่อ (4/11/2026 รอบ 9) · ต้องเรียกใต้ lock"""
        from odoo.expiry import classify_location
        from odoo.fefo import fetch_fefo
        days = int((state["config"].get("fefo") or {}).get("days") or 90)
        try:
            return await fetch_fefo(state["session"].rpc, company_ids, days, classify_location)
        except Exception as e:  # noqa: BLE001
            print(f"[fefo] ! อ่านข้อมูลการหยิบไม่ได้: {e}")
            return {"error": (str(e).splitlines() or [repr(e)])[0], "days": days}

    def _combined_attachments(c: dict) -> tuple[list[tuple[str, bytes, str]], str]:
        """ไฟล์แนบอีเมลรวม: ① Excel PO ค้างรับ ② Excel วันหมดอายุ ③ Dashboard รวม (.html แท็บ PO | วันหมดอายุ · Node.js)
        Node ไม่มี/ล้ม = ข้าม ③ แล้วบอกเหตุผล · ทุกไฟล์เก็บสำเนาใน exports\\"""
        from odoo.expiry import build_expiry_export
        from odoo.po_dashboard import build_combined_dashboard
        from odoo.po_dates import build_po_report
        xlsx = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        atts: list[tuple[str, bytes, str]] = []
        day = f"{datetime.now():%Y%m%d}"
        if c["po_rows"]:
            res = build_po_report(c["po_rows"], HERE.parent / "exports", c["po_scope"], _stale_days())
            if res.get("path"):
                p = Path(res["path"])
                atts.append((f"po_outstanding_{day}{p.suffix.lower()}", p.read_bytes(), xlsx if p.suffix.lower() == ".xlsx" else "text/csv"))
        if c["ex_rows"]:
            res = build_expiry_export([dict(r) for r in c["ex_rows"]], HERE.parent / "exports", c["ex_scope"],
                                      c["meta"]["warn_days"], c["meta"]["watch_days"])
            if res.get("path"):
                p = Path(res["path"])
                atts.append((f"expiry_{day}{p.suffix.lower()}", p.read_bytes(), xlsx if p.suffix.lower() == ".xlsx" else "text/csv"))
        html_bytes, why = build_combined_dashboard(c["po_rows"], c.get("ex_all") or c["ex_rows"], c["po_scope"], c["ex_scope"],
                                                   c["meta"]["warn_days"], save_dir=HERE.parent / "exports", ff=c.get("ff"), kp=c.get("kp"))
        if html_bytes:
            atts.append((f"dashboard_{day}.html", html_bytes, "text/html"))
        return atts, why

    @app.get("/api/po_dates_summary")
    async def po_dates_summary(req: Request):
        """พรีวิวอีเมลรวม "PO ค้างรับ + วันหมดอายุ" (ดึงสดจาก Odoo) — ปุ่ม 📧 ในแท็บ "📦 PO ค้างรับ" (ปุ่มเดียวตั้งแต่ 4/11/2026 รอบ 8)"""
        if not state.get("mailer"):
            return JSONResponse({"error": "mailer ไม่พร้อม"}, status_code=400)
        year = _year(req.query_params.get("year"))
        async with lock:
            try:
                c = await _combined_collect(year, _flag(req.query_params.get("include_ex")),
                                            _companies(req.query_params.get("company")), req.query_params.get("cat") or None,
                                            _ghost(req.query_params.get("hide_ghost")), _ghost(req.query_params.get("hide_marked")))
            except Exception as e:  # noqa: BLE001
                return JSONResponse({"error": str(e)}, status_code=500)
        mcfg = state["config"].get("mail", {}).get("summary", {})
        from odoo.po_dashboard import find_node
        day = f"{datetime.now():%Y%m%d}"
        files = ([f"po_outstanding_{day}.xlsx ({len(c['po_rows'])} บรรทัด)"] if c["po_rows"] else []) + \
                ([f"expiry_{day}.xlsx ({len(c['ex_rows'])} แถว)"] if c["ex_rows"] else []) + \
                ([f"dashboard_{day}.html (Dashboard 4 แท็บ)" + ("" if find_node() else " — ⚠ ไม่พบ Node.js จะไม่แนบ")]
                 if (c["po_rows"] or c["ex_rows"]) else [])
        return {**c["summ"], "year": year, "to": mcfg.get("to", []), "cc": _po_cc(mcfg), "attachment": " · ".join(files)}

    @app.post("/api/dashboard/generate")
    async def dashboard_generate(req: Request):
        """สร้าง Dashboard รวม (PO | หมดอายุ | FIFO) อย่างเดียว ไม่ส่งเมล — เขียนทับ exports\\dashboard.html (ชื่อเดียว) แล้วเปิดในเบราว์เซอร์
        body: {year, include_ex, company, cat, hide_ghost, hide_marked, open} · ตัวกรองเดียวกับแท็บ PO ค้างรับ (4/11/2026 รอบ 17)"""
        body = await req.json()
        async with lock:
            try:
                c = await _combined_collect(_year(body.get("year")), _flag(body.get("include_ex")), _companies(body.get("company")),
                                            body.get("cat") or None, _ghost(body.get("hide_ghost")), _ghost(body.get("hide_marked")))
                from odoo.po_dashboard import build_combined_dashboard
                html_bytes, why = build_combined_dashboard(c["po_rows"], c.get("ex_all") or c["ex_rows"], c["po_scope"], c["ex_scope"],
                                                           c["meta"]["warn_days"], save_dir=HERE.parent / "exports", ff=c.get("ff"), kp=c.get("kp"))
            except Exception as e:  # noqa: BLE001
                return JSONResponse({"error": str(e)}, status_code=500)
        path = HERE.parent / "exports" / "dashboard.html"
        if not html_bytes or not path.exists():
            return JSONResponse({"error": "สร้าง Dashboard ไม่ได้: " + (why or "ไม่มีข้อมูล")}, status_code=500)
        opened = False
        if body.get("open", True) and sys.platform == "win32":
            try:
                os.startfile(str(path))  # noqa: S606
                opened = True
            except OSError:
                pass
        return {"ok": True, "path": str(path), "bytes": len(html_bytes), "opened": opened,
                "po": len(c["po_rows"]), "lots": len(c.get("ex_all") or c["ex_rows"])}

    @app.post("/api/mail/po_dates")
    async def mail_po_dates(req: Request):
        """ส่งอีเมลรวม "PO ค้างรับ + วันหมดอายุ" — คนกดยืนยันในหน้า UI ก่อนเสมอ (ดึงสดจาก Odoo ตอนกดส่งอีกที)
        body: {to_self, year, include_ex, company, cat}"""
        body = await req.json()
        mailer = state.get("mailer")
        if not mailer:
            return JSONResponse({"error": "mailer ไม่พร้อม"}, status_code=400)
        year = _year(body.get("year"))
        mcfg = state["config"].get("mail", {}).get("summary", {})
        if body.get("to_self"):
            to, cc = [state["session"].user_email], []
        else:
            to, cc = list(mcfg.get("to", [])), _po_cc(mcfg)
        if not to:
            return JSONResponse({"error": "ไม่มีผู้รับ (ตั้งใน config.yaml → mail.summary.to)"}, status_code=400)
        async with lock:
            try:
                c = await _combined_collect(year, _flag(body.get("include_ex")), _companies(body.get("company")), body.get("cat") or None,
                                            _ghost(body.get("hide_ghost")), _ghost(body.get("hide_marked")))
                atts, dash_why = await asyncio.to_thread(_combined_attachments, c)
                res = await mailer.send_mail(c["summ"]["subject"], c["summ"]["html"], to, cc, attachments=atts)
            except Exception as e:  # noqa: BLE001
                return JSONResponse({"error": str(e)}, status_code=500)
        return {"ok": True, "to": to, "cc": cc, "year": year, "attached": [a[0] for a in atts], "dashboard_skipped": dash_why, **res}

    # ------------------------------------------------------------ ⏳ วันหมดอายุ (stock.quant + stock.lot.expiration_date) — read-only ล้วน
    def _expiry_cfg() -> dict:
        """ค่าตั้งจาก config.yaml → expiry: {companies, warn_days, watch_days} (ไม่มี = ค่าเริ่มต้นใน odoo/expiry.py)"""
        from odoo.expiry import DEFAULT_WARN_DAYS, DEFAULT_WATCH_DAYS
        cfg = state["config"].get("expiry") or {}
        try:
            warn = int(cfg.get("warn_days", DEFAULT_WARN_DAYS))
        except (TypeError, ValueError):
            warn = DEFAULT_WARN_DAYS
        try:
            watch = int(cfg.get("watch_days", DEFAULT_WATCH_DAYS))
        except (TypeError, ValueError):
            watch = DEFAULT_WATCH_DAYS
        cos = cfg.get("companies")
        return {"companies": [int(c) for c in cos] if cos else None, "warn_days": warn, "watch_days": max(watch, warn)}

    def _expiry_companies(v) -> list[int] | None:
        """บริษัทที่จะแสดงในแท็บวันหมดอายุ — ไม่ส่งมา = config.yaml → expiry.companies · "all" = ทุกบริษัท"""
        if v is None or v == "":
            return _expiry_cfg()["companies"]
        if str(v).strip().lower() in ("all", "ทั้งหมด", "0"):
            return None
        try:
            return [int(c) for c in (v if isinstance(v, list) else str(v).split(","))]
        except (TypeError, ValueError):
            return None

    def _expiry_filters(src) -> dict:
        """ตัวกรองที่หน้า UI ส่งมา (query string หรือ JSON body) → {horizon, location, q, company}"""
        return {"horizon": (src.get("horizon") or "watch"), "location": src.get("location") or None,
                "q": src.get("q") or None, "company": _expiry_companies(src.get("company")),
                "category": src.get("cat") or None}   # 4/11/2026 หมวดตาม Prefix รหัส Odoo

    async def _expiry_fetch(filters: dict, apply_horizon: bool = True) -> tuple[list[dict], dict]:
        """ดึงสดจาก Odoo แล้วกรองบริษัท (+ ตัวกรองอื่นถ้า apply_horizon) — คืน (แถว, meta) · ต้องเรียกใต้ lock"""
        from odoo.expiry import categories_in, companies_in, fetch_expiry_rows, filter_companies, filter_rows, locations_in
        cfg = _expiry_cfg()
        all_rows = await fetch_expiry_rows(state["session"].rpc, cfg["warn_days"], cfg["watch_days"])
        in_co, hidden_co = filter_companies(all_rows, filters["company"])
        rows = filter_rows(in_co, filters["horizon"], filters["location"], filters["q"], category=filters.get("category")) if apply_horizon else in_co
        meta = {"warn_days": cfg["warn_days"], "watch_days": cfg["watch_days"], "company": filters["company"],
                "hidden_company": hidden_co, "companies": companies_in(all_rows), "locations": locations_in(in_co),
                "total_in_company": len(in_co), "categories": categories_in(in_co),
                # 4/11/2026 รอบ 14: รายชื่อสินค้า (ทุกล็อตของบริษัทที่เลือก) ให้ช่องค้นหาโชว์ชื่อใกล้เคียง
                "products": sorted(_pc.items(), key=lambda kv: -kv[1]) if (_pc := _count_products(in_co)) else []}
        return rows, meta

    def _count_products(rows: list[dict]) -> dict:
        out: dict[str, int] = {}
        for r in rows:
            n = r.get("product") or ""
            if n:
                out[n] = out.get(n, 0) + 1
        return out

    def _expiry_scope(filters: dict, meta: dict, en: bool = False) -> str:
        """ข้อความบอกขอบเขตที่เลือก ใช้ในหัวอีเมล/ไฟล์ export — en=True = ภาษาอังกฤษ (ใช้กับเนื้อ/หัวเรื่องอีเมลเท่านั้น · Excel/Dashboard ยังเป็นไทย)"""
        if en:
            hz = {"expired": "Expired", "soon": f"Expired + ≤{meta['warn_days']} days",
                  "watch": f"Expired + ≤{meta['watch_days']} days", "all": "All lots"}.get(filters["horizon"], filters["horizon"])
        else:
            hz = {"expired": "หมดอายุแล้ว", "soon": f"หมดอายุแล้ว + ≤{meta['warn_days']} วัน",
                  "watch": f"หมดอายุแล้ว + ≤{meta['watch_days']} วัน", "all": "ทุกล็อต"}.get(filters["horizon"], filters["horizon"])
        bits = [hz]
        if filters["location"]:
            bits.append(filters["location"])
        if filters.get("category"):
            bits.append(("Category " if en else "หมวด ") + str(filters["category"]))
        if filters["q"]:
            bits.append(f'{"search" if en else "ค้นหา"} "{filters["q"]}"')
        return " · ".join(bits)

    @app.get("/api/expiry")
    async def expiry_list(req: Request):
        """สต็อกคงเหลือรายล็อต + วันหมดอายุ สดจาก Odoo (read-only) — แท็บ "⏳ วันหมดอายุ"
        ?horizon=expired|soon|watch|all (ค่าเริ่มต้น watch) · ?location=EKW-CNI · ?q=คำค้น · ?company=1,9|all"""
        from odoo.expiry import summarize
        filters = _expiry_filters(req.query_params)
        async with lock:
            try:
                rows, meta = await _expiry_fetch(filters)
            except Exception as e:  # noqa: BLE001
                return JSONResponse({"error": str(e)}, status_code=500)
        return {"rows": rows, "summary": summarize(rows), "filters": {k: v for k, v in filters.items() if k != "company"}, **meta}

    @app.post("/api/export_expiry")
    async def export_expiry(req: Request):
        """เขียน exports\\expiry_*.xlsx ตามตัวกรองที่เลือกบนหน้าจอ (ดึงสดจาก Odoo อีกครั้ง)  body: {horizon, location, q, company}"""
        from odoo.expiry import build_expiry_export
        try:
            body = await req.json()
        except Exception:  # noqa: BLE001
            body = {}
        filters = _expiry_filters(body)
        async with lock:
            try:
                rows, meta = await _expiry_fetch(filters)
                try:      # 3 พ.ย. 2569: ต้นทุน/หน่วย + มูลค่าคงเหลือ (เฉพาะไฟล์ Excel) — อ่านต้นทุนไม่ได้ก็ยัง export ได้
                    from odoo.expiry import attach_costs
                    await attach_costs(state["session"].rpc, rows, progress=lambda m: print(f"[expiry/cost] {m}"))
                except Exception as ce:  # noqa: BLE001
                    print(f"[expiry/cost] ! อ่านต้นทุนไม่ได้ (export ต่อโดยไม่มีคอลัมน์มูลค่า): {ce}")
                res = build_expiry_export(rows, HERE.parent / "exports", _expiry_scope(filters, meta),
                                          meta["warn_days"], meta["watch_days"])
            except Exception as e:  # noqa: BLE001
                return JSONResponse({"error": str(e)}, status_code=500)
        return {**res, "scope": _expiry_scope(filters, meta)}

    @app.post("/api/export_expiry_dp")
    async def export_expiry_dp(req: Request):
        """เขียน exports\\expiry_dp_*.csv (ทุกล็อตที่มีของ ของบริษัทที่เลือก — ไม่กรองช่วง/location) ให้ลากเข้าเว็บ dp
        body: {company}"""
        from odoo.expiry import build_expiry_dp_export
        try:
            body = await req.json()
        except Exception:  # noqa: BLE001
            body = {}
        filters = _expiry_filters({"company": body.get("company"), "horizon": "all"})
        async with lock:
            try:
                rows, meta = await _expiry_fetch(filters)
                res = build_expiry_dp_export(rows, HERE.parent / "exports")
            except Exception as e:  # noqa: BLE001
                return JSONResponse({"error": str(e)}, status_code=500)
        return {**res, "company": meta["company"]}

    # ------------------------------------------------------------ 🚀 ส่งขึ้น dp โดยตรง (ไม่ต้องลากไฟล์) — ดู odoo/dp_sync.py
    @app.get("/api/dp/status")
    async def dp_status():
        """หน้า UI ใช้เช็คว่าตั้งค่า dp ครบไหม (ไม่เปิดเผย key)"""
        from odoo.dp_sync import DpSyncError, dp_settings
        try:
            url, key, pin = dp_settings(state["config"])
            return {"ok": True, "url": url, "auth": "key" if key else "pin", "has_pin": bool(pin)}
        except DpSyncError as e:
            return {"ok": False, "error": str(e), "url": str((state["config"].get("dp") or {}).get("url") or "")}

    @app.post("/api/dp/push_lots")
    async def dp_push_lots(req: Request):
        """ดึงทุกล็อตของบริษัทที่เลือกจาก Odoo แล้ว POST เข้า dp ทันที (คนกดยืนยันในหน้า UI ก่อน)  body: {company}"""
        from odoo.dp_sync import DpSyncError, push_lots
        try:
            body = await req.json()
        except Exception:  # noqa: BLE001
            body = {}
        filters = _expiry_filters({"company": body.get("company"), "horizon": "all"})
        async with lock:
            try:
                rows, meta = await _expiry_fetch(filters)
                res = await asyncio.to_thread(push_lots, rows, state["config"], "Auto_Approve_Odoo · ปุ่มส่งขึ้น dp")
            except DpSyncError as e:
                return JSONResponse({"error": str(e)}, status_code=400)
            except Exception as e:  # noqa: BLE001
                return JSONResponse({"error": str(e)}, status_code=500)
        return {**res, "company": meta["company"]}

    def _stale_months() -> int:
        try:
            return int(((state["config"].get("dp") or {}).get("open_po_drop_slash_months", 3)) or 0)
        except Exception:  # noqa: BLE001
            return 3

    def _drop_stale(rows):
        """ตัดบรรทัดที่สั่งเกิน N เดือน + ใบรับค้างทุกใบ "/" (config.yaml → dp.open_po_drop_slash_months · ค่าเริ่มต้น 3 · 0 = ปิด)"""
        from odoo.po_dates import drop_stale_slash
        return drop_stale_slash(rows, _stale_months())

    @app.post("/api/dp/push_po_dates")
    async def dp_push_po_dates(req: Request):
        """ดึง PO ค้างรับ (ตัวกรองเดียวกับแท็บ) แล้ว POST วันที่ต่อรหัสเข้า dp  body: {year, include_ex, company}"""
        from odoo.dp_sync import DpSyncError, push_po_dates
        from odoo.po_dates import fetch_outstanding_po_lines, filter_companies, filter_ex
        try:
            body = await req.json()
        except Exception:  # noqa: BLE001
            body = {}
        year = _year(body.get("year"))
        include_ex = _flag(body.get("include_ex"))
        company_ids = _companies(body.get("company"))
        async with lock:
            try:
                all_rows = await fetch_outstanding_po_lines(state["session"].rpc, year)
                in_co, _hc = filter_companies(all_rows, company_ids)
                rows, _hidden = filter_ex(in_co, include_ex)
                rows, _stale = _drop_stale(rows)                     # 6/11/2026: ตัด "/" ค้าง >3 เดือน ก่อนส่ง dp
                res = await asyncio.to_thread(push_po_dates, rows, state["config"], "Auto_Approve_Odoo · ปุ่มส่งขึ้น dp")
            except DpSyncError as e:
                return JSONResponse({"error": str(e)}, status_code=400)
            except Exception as e:  # noqa: BLE001
                return JSONResponse({"error": str(e)}, status_code=500)
        return {**res, "year": year, "lines": len(rows)}

    # ------------------------------------------------------------ 🛒 PR รอเปิด (คิวจากเว็บ dp) — ดู odoo/pr_create.py
    # เจ้าของสั่ง 18/09/2026: "AI ประเมินแล้วว่าของขายแน่นอน ให้มีปุ่มกดเปิด PR อัตโนมัติใน Odoo"
    # หลักการเดียวกับ approve: **คนกดเสมอ** · สร้างเป็นร่าง (draft) เท่านั้น ไม่มีการ approve ต่อให้จากตรงนี้
    @app.get("/api/pr_queue")
    async def pr_queue():
        """ดึงคิวที่เว็บ dp ส่งมา (ยังไม่แตะ Odoo เลย)"""
        from odoo.dp_sync import DpSyncError
        from odoo.pr_create import fetch_queue
        try:
            rows = await asyncio.to_thread(fetch_queue, state["config"])
        except DpSyncError as e:
            return JSONResponse({"error": str(e)}, status_code=400)
        except Exception as e:  # noqa: BLE001
            return JSONResponse({"error": str(e)}, status_code=500)
        by_co: dict[str, dict] = {}
        for r in rows:
            co = str(r.get("company") or "SLC")
            g = by_co.setdefault(co, {"company": co, "n": 0, "value": 0.0, "batches": []})
            g["n"] += 1
            g["value"] += float(r.get("qty") or 0) * float(r.get("cost") or 0)
            if r.get("batch") not in g["batches"]:
                g["batches"].append(r.get("batch"))
        return {"rows": rows, "groups": list(by_co.values()), "ts": _now_hm()}

    @app.post("/api/pr_create")
    async def pr_create(req: Request):
        """
        เปิดใบขอซื้อใน Odoo จากคิว  body: {ids:[...], dry_run: true|false, submit: true|false}
        dry_run=true (ค่าเริ่มต้น) = คำนวณให้ดูอย่างเดียว ไม่เขียนอะไรลง Odoo
        submit=true (ค่าเริ่มต้น) = เปิดใบแล้ว "ส่งขออนุมัติ" (`action_send_request`) ต่อเลย
          เจ้าของสั่ง 19/09/2026: ใบร่างไม่โผล่ในหน้า "รอ approve" (หน้านั้นดูเฉพาะ state ที่รออนุมัติ)
          จึงต้องส่งต่อให้เอง ไม่งั้นต้องไปกดในหน้า Odoo อีกทีซึ่งเป็นสิ่งที่เขาอยากเลิกทำ
          **ไม่ใช่การอนุมัติ** — เป็นการที่ผู้ขอส่งใบของตัวเองเข้าสายอนุมัติตามปกติ
        """
        from odoo.dp_sync import DpSyncError
        from odoo.pr_create import PrCreateError, run_queue
        try:
            body = await req.json()
        except Exception:  # noqa: BLE001
            body = {}
        ids = body.get("ids") or None
        dry = _flag(body.get("dry_run", True))
        submit = _flag(body.get("submit", True))
        async with lock:
            try:
                res = await run_queue(state["session"].rpc, state["config"], ids=ids, dry_run=dry,
                                      uid=state["session"].uid, submit=submit)
            except (DpSyncError, PrCreateError) as e:
                return JSONResponse({"error": str(e)}, status_code=400)
            except Exception as e:  # noqa: BLE001
                return JSONResponse({"error": str(e)}, status_code=500)
        return res

    @app.get("/api/pr_fields")
    async def pr_fields():
        """ตรวจโครงสร้างใบขอซื้อในระบบจริง — ใช้ตอนปุ่มไม่ทำงานเพื่อดูว่าฟิลด์บังคับมีอะไรบ้าง"""
        from odoo.pr_create import describe
        async with lock:
            try:
                d = await describe(state["session"].rpc)
                from odoo.pr_create import find_note_field
                nf = await find_note_field(state["session"].rpc, d["pr_fields"], (state["config"].get("pr_create") or {}).get("note_field"))
            except Exception as e:  # noqa: BLE001
                return JSONResponse({"error": str(e)}, status_code=500)
        return {"note_field": nf, "line_field": d["line_field"], "pr_required": d["pr_required"], "line_required": d["line_required"],
                "pr_labels": {k: (d["pr_fields"].get(k) or {}).get("string") for k in d["pr_required"]},
                "line_labels": {k: (d["line_fields"].get(k) or {}).get("string") for k in d["line_required"]}}

    @app.get("/api/pr_buttons")
    async def pr_buttons():
        """
        (19/09/2026) READ-ONLY — อ่านปุ่มบนฟอร์มใบขอซื้อที่โชว์ตอนสถานะ draft ไม่เรียกอะไรทั้งนั้น
        ใช้หาชื่อเมธอด "ส่งขออนุมัติ" จริง ก่อนจะทำฟีเจอร์กดครั้งเดียวแล้วส่งเข้าสาย approve เลย
        """
        from odoo.pr_create import PrCreateError, draft_buttons
        async with lock:
            try:
                d = await draft_buttons(state["session"].rpc)
            except PrCreateError as e:
                return JSONResponse({"error": str(e)}, status_code=400)
            except Exception as e:  # noqa: BLE001
                return JSONResponse({"error": str(e)}, status_code=500)
        return d

    @app.get("/api/expiry_summary")
    async def expiry_summary(req: Request):
        """พรีวิวอีเมลสรุปวันหมดอายุ (ยังไม่ส่ง) — ตัวกรองเดียวกับหน้าจอ"""
        mailer = state.get("mailer")
        if not mailer:
            return JSONResponse({"error": "mailer ไม่พร้อม"}, status_code=400)
        filters = _expiry_filters(req.query_params)
        async with lock:
            try:
                rows, meta = await _expiry_fetch(filters)
            except Exception as e:  # noqa: BLE001
                return JSONResponse({"error": str(e)}, status_code=500)
        async with lock:
            await _expiry_costs(rows)
        from odoo.expiry_report import build_mail
        from odoo.po_dashboard import find_node
        summ = build_mail(rows, meta["warn_days"], meta["watch_days"], _expiry_scope(filters, meta, en=True))
        mcfg = state["config"].get("mail", {}).get("summary", {})
        att = (f"expiry_{datetime.now():%Y%m%d}.xlsx ({len(rows)} แถว) · expiry_dashboard_{datetime.now():%Y%m%d}.html (Dashboard)"
               + ("" if find_node() else " — ⚠ ไม่พบ Node.js จะแนบเฉพาะ Excel") if rows else "")
        return {**summ, "to": mcfg.get("to", []), "cc": _mail_cc("exec", mcfg), "attachment": att}

    async def _expiry_costs(rows: list[dict]) -> None:
        """เติมต้นทุน/มูลค่าให้แถว (ใช้ในกราฟมูลค่า) — อ่านไม่ได้ = ไม่มีมูลค่า แต่อีเมลยังไปได้ · ต้องเรียกใต้ lock"""
        if not rows:
            return
        try:
            from odoo.expiry import attach_costs
            await attach_costs(state["session"].rpc, rows, progress=lambda m: print(f"[expiry/cost] {m}"))
        except Exception as e:  # noqa: BLE001
            print(f"[expiry/cost] ! อ่านต้นทุนไม่ได้ (อีเมลไปต่อโดยไม่มีมูลค่า): {e}")

    def _expiry_attachments(rows: list[dict], scope: str, meta: dict) -> tuple[list[tuple[str, bytes, str]], str]:
        """ไฟล์แนบอีเมลวันหมดอายุ (4/11/2026 รอบ 7): ① Excel รายล็อต (ชุดเดียวกับปุ่ม Export) ② Dashboard HTML (Node.js)
        Node ไม่มี/ล้ม = ข้าม ② แล้วบอกเหตุผล · สำเนาเก็บใน exports\\"""
        from odoo.expiry import build_expiry_export
        from odoo.po_dashboard import build_expiry_dashboard
        if not rows:
            return [], ""
        atts: list[tuple[str, bytes, str]] = []
        res = build_expiry_export([dict(r) for r in rows], HERE.parent / "exports", scope, meta["warn_days"], meta["watch_days"])
        if res.get("path"):
            p = Path(res["path"])
            mime = ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if p.suffix.lower() == ".xlsx" else "text/csv")
            atts.append((f"expiry_{datetime.now():%Y%m%d}{p.suffix.lower()}", p.read_bytes(), mime))
        html_bytes, why = build_expiry_dashboard(rows, scope, meta["warn_days"], save_dir=HERE.parent / "exports")
        if html_bytes:
            atts.append((f"expiry_dashboard_{datetime.now():%Y%m%d}.html", html_bytes, "text/html"))
        return atts, why

    @app.post("/api/mail/expiry")
    async def mail_expiry(req: Request):
        """ส่งอีเมลสรุปวันหมดอายุ — คนกดยืนยันในหน้า UI ก่อนเสมอ (ดึงสดอีกครั้งตอนส่ง)  body: {to_self, horizon, location, q, company}"""
        body = await req.json()
        mailer = state.get("mailer")
        if not mailer:
            return JSONResponse({"error": "mailer ไม่พร้อม"}, status_code=400)
        filters = _expiry_filters(body)
        mcfg = state["config"].get("mail", {}).get("summary", {})
        if body.get("to_self"):
            to, cc = [state["session"].user_email], []
        else:
            to, cc = list(mcfg.get("to", [])), _mail_cc("exec", mcfg)
        if not to:
            return JSONResponse({"error": "ไม่มีผู้รับ (ตั้งใน config.yaml → mail.summary.to)"}, status_code=400)
        from odoo.expiry_report import build_mail
        async with lock:
            try:
                rows, meta = await _expiry_fetch(filters)
                await _expiry_costs(rows)
                scope = _expiry_scope(filters, meta)
                summ = build_mail(rows, meta["warn_days"], meta["watch_days"], _expiry_scope(filters, meta, en=True))   # body = สรุป + กราฟ · รายการเต็มอยู่ในไฟล์แนบ
                atts, dash_why = await asyncio.to_thread(_expiry_attachments, rows, scope, meta)
                res = await mailer.send_mail(summ["subject"], summ["html"], to, cc, attachments=atts)
            except Exception as e:  # noqa: BLE001
                return JSONResponse({"error": str(e)}, status_code=500)
        return {"ok": True, "to": to, "cc": cc, "attached": [a[0] for a in atts], "dashboard_skipped": dash_why, **res}

    # ---------------- ส่งขึ้น dp อัตโนมัติตอนเปิดโปรแกรม ----------------
    # เจ้าของเลือกเมื่อ 10 ก.ย. 2569: ไม่อยากกดปุ่มเอง — เปิด RUN.bat แล้วให้ lot + วันที่ PO ขึ้น dp เลย
    # ปิดได้ที่ config.yaml → dp.auto_push: false · ยังกดปุ่ม 🚀 ซ้ำระหว่างวันได้เหมือนเดิม
    dp_lock = asyncio.Lock()      # กันส่งซ้อนกัน (auto กับปุ่ม 🚀)
    state["dp_auto"] = {"status": "idle", "step": "", "master": None, "lots": None, "po": None, "error": "", "ts": "", "auth": ""}

    @app.get("/api/dp/auto")
    async def dp_auto_status():
        """สถานะการส่งขึ้น dp อัตโนมัติ — หน้า UI ดึงมาโชว์ข้างปุ่ม 🚀"""
        return state["dp_auto"]

    async def _dp_run_all(note: str) -> None:
        """ดึงจาก Odoo แล้วส่งขึ้น dp ทั้ง 4 ชุด: Master (SOH/การใช้/PO ค้าง) → lot/วันหมดอายุ → วันที่ PO
        → ประวัติ PR/PO รายใบ (แท็บผู้ขาย)
        ใช้ทั้งตอนเปิดโปรแกรมอัตโนมัติ และตอนกดปุ่มส่งซ้ำ — อัปเดต state["dp_auto"] ให้หน้า UI เห็นสถานะ
        ชุดหลังๆ ล้มไม่ควรทำให้ชุดก่อนหน้าที่สำเร็จแล้วเสียไป จึงแยก try/except เป็นช่วงๆ"""
        from odoo.dp_sync import DpSyncError, push_lots, push_po_dates
        from odoo.master_sync import fetch_master, push_master
        from odoo.po_dates import fetch_outstanding_po_lines, filter_companies, filter_ex
        from odoo.master_sync import configure_usage_exclusion
        configure_usage_exclusion(state["config"].get("master_sync"))      # 6/11/2026: ตัดซื้อขายระหว่างกัน (SO แนบ / คู่ค้าในเครือ) ออกจากยอดใช้

        st = state["dp_auto"]
        st.update(status="running", step="master", error="", ts=_now_hm())
        st.pop("master_error", None)
        master_err = ""
        _dplog(f"[dp] ===== เริ่มส่งขึ้น dp ({note}) =====")
        # 30/09/2026: dp รันในเครื่องแล้ว — เช็คก่อนว่าเปิดอยู่ (ไม่เปิด = บอทเปิด Start-Dashboard.bat ให้เอง)
        # เดิมดึง Odoo ครบทุกบริษัทก่อนแล้วค่อยพบว่าต่อ dp ไม่ได้ตอนส่ง = เสียเวลาทั้งรอบ ข้อมูลไม่เข้าเลย
        try:
            from odoo.dp_sync import ensure_dp_up
            await asyncio.to_thread(ensure_dp_up, state["config"], _dplog)
        except Exception as e:  # noqa: BLE001
            st.update(status="error", step="", error=(str(e).splitlines() or [repr(e)])[0][:300], ts=_now_hm())
            _dplog(f"[dp] ! {e}")
            return
        # 14/12/2026: แท็บ Odoo ของบอทถูกปิด (log 27/11 · 8/12 · 11/12 "Target page … has been closed") → เปิดใหม่ก่อนเริ่ม ไม่งั้นล้มทั้งรอบ
        try:
            await state["session"].ensure_page()
        except Exception as e:  # noqa: BLE001
            _dplog(f"[dp] ! เปิดแท็บ Odoo ใหม่ไม่ได้: {str(e).splitlines()[0][:200]}")
        try:
            # --- Master: SOH ทุกที่เก็บ + การใช้ 12 เดือน + PO ค้าง (ทุกบริษัทใน Odoo) ---
            mcfg = state["config"].get("master_sync") or {}
            if mcfg.get("enabled", True):
                async with lock:
                    data = await fetch_master(state["session"].rpc, mcfg.get("companies") or None,
                                              int(mcfg.get("months", 12)),
                                              progress=lambda m: _dplog(f"[dp/master] {m}"),
                                              # 6/10/2026: location ที่ไม่นับเป็นของพร้อมใช้ (EKW-CNI/RHO รอคืน Supplier) · ไม่ใส่ = ค่าตั้งต้นในโค้ด
                                              exclude_locations=mcfg.get("exclude_locations"))
                async with dp_lock:
                    st["master"] = await asyncio.to_thread(push_master, data, state["config"], note)
                per = " · ".join(f"{k} {v['rows']:,}" for k, v in (st["master"] or {}).get("companies", {}).items())
                _dplog(f"[dp] ส่ง Master ขึ้น dp แล้ว {st['master']['rows']:,} สินค้า ({per})")
                for k, v in (st["master"] or {}).get("companies", {}).items():
                    if v.get("untouched"):
                        _dplog(f"[dp] ! {k}: มี {v['untouched']:,} แถวใน dp ที่ Odoo ไม่ได้ส่งข้อมูลมาเลยรอบนี้ (ตรวจการจับคู่รหัส)")
            st.update(step="lot", ts=_now_hm())
        except Exception as e:  # noqa: BLE001
            # 30/09/2026: เดิม return ตรงนี้ → Master ล้มทีเดียว lot/วันที่ PO/ราคา/ผู้ขาย ไม่ได้ส่งทั้งหมด
            # ตอนนี้ส่งชุดที่เหลือต่อ แล้วจบด้วยสถานะ "partial" (บอกว่า Master ล้มเพราะอะไร)
            master_err = f"Master: {(str(e).splitlines() or [repr(e)])[0][:300]}"
            st["master_error"] = master_err
            _dplog(f"[dp] ! ส่ง Master ไม่สำเร็จ: {e} — ส่งชุดที่เหลือต่อ")
            st.update(step="lot", ts=_now_hm())
        # --- 🔧 เครื่องมือแพทย์ที่ Running ต่อสาขา (Accounting › Assets) → หน้า "หัว · เครื่อง" ของ dp (6 ต.ค. 2569) ---
        # ชุดเล็ก (หลักร้อยแถว) · ล้มแล้วไม่กระทบชุดอื่น — dp แค่ยังไม่รู้จำนวนเครื่อง (ไม่คุมจำนวนหัว)
        acfg = state["config"].get("asset_sync") or {}
        if acfg.get("enabled", True):
            try:
                from odoo.asset_sync import fetch_assets, push_assets
                async with lock:
                    adata = await fetch_assets(state["session"].rpc, acfg.get("companies") or None,
                                               progress=lambda m: _dplog(f"[dp/assets] {m}"))
                async with dp_lock:
                    st["assets"] = await asyncio.to_thread(push_assets, adata, state["config"], note)
                per = " · ".join(f"{k} {v:,}" for k, v in (st["assets"] or {}).get("companies", {}).items())
                _dplog(f"[dp] ส่งรายการเครื่อง (asset Running) ขึ้น dp แล้ว ({per})")
            except Exception as e:                        # noqa: BLE001
                st["assets_error"] = str(e)
                _dplog(f"[dp] ! ส่งรายการเครื่องไม่สำเร็จ: {e} — ส่วนอื่นส่งต่อตามปกติ")
        else:
            _dplog("[dp] asset_sync ปิดอยู่ (config.yaml → asset_sync.enabled)")
        try:
            # --- lot / วันหมดอายุ (ทุกล็อตของบริษัทตาม config → expiry.companies) ---
            async with lock:
                rows, _meta = await _expiry_fetch(_expiry_filters({"horizon": "all"}), apply_horizon=False)
            async with dp_lock:
                st["lots"] = await asyncio.to_thread(push_lots, rows, state["config"], note)
            st.update(step="po", auth=(st["lots"] or {}).get("auth", ""), ts=_now_hm())
            _l = st["lots"] or {}
            if _l.get("skipped"):
                _dplog(f"[dp] lot: {_l.get('reason')}")
            else:
                # modes: delta = ส่งเฉพาะที่เปลี่ยน · replace = ทั้งชุด (ครั้งแรก/ซ่อม) · nochange = ไม่ยิง (21 ก.ย. 2569 กันโควตา D1)
                _dplog(f"[dp] ส่ง lot ขึ้น dp แล้ว {_l.get('rows', 0):,} ล็อต ({_l.get('companies')}) · โหมด {_l.get('modes')} "
                      f"· เขียน {_l.get('written', 0):,} แถว (ใหม่/แก้ {_l.get('changed', 0):,} · ลบ {_l.get('pruned', 0):,})")

            # --- วันที่ PO ค้างรับ (ตัวกรองเริ่มต้นเดียวกับแท็บ 📅 วันที่ PO) ---
            async with lock:
                all_rows = await fetch_outstanding_po_lines(state["session"].rpc, _year(None))
                in_co, _hc = filter_companies(all_rows, _companies(None))
                po_rows, _hidden = filter_ex(in_co, False)
            async with dp_lock:
                po_rows, _st1 = _drop_stale(po_rows)
                if _st1:
                    _dplog(f"[dp] ตัด PO ค้างเก่า (สั่งเกิน {_stale_months()} เดือน + ใบรับ \"/\") ออก {_st1:,} บรรทัด — ไม่ส่งวันที่ PO ให้ dp")
                st["po"] = await asyncio.to_thread(push_po_dates, po_rows, state["config"], note)
            _dplog(f"[dp] วันที่ PO: {st['po'].get('reason')}" if st["po"].get("skipped")
                  else f"[dp] ส่งวันที่ PO ขึ้น dp แล้ว {st['po']['codes']:,} รหัส (แก้ {st['po']['rowsUpdated']:,} แถว)")
            # --- PO ค้างรับรายบรรทัด (ใบรับยังไม่ Done) ทุกบริษัท → dp ใช้นับ "PO ค้าง" + แท็บตาม PO (20/10/2026) ---
            try:
                from odoo.dp_sync import push_open_pos
                _open_rows, _ = filter_ex(all_rows, False)
                _open_rows, _st2 = _drop_stale(_open_rows)
                if _st2:
                    _dplog(f"[dp] ตัด PO ค้างเก่า (สั่งเกิน {_stale_months()} เดือน + ใบรับ \"/\") ออก {_st2:,} บรรทัด — ไม่นับเป็น PO ค้างใน dp")
                _cos = list((st["master"] or {}).get("companies", {}).keys()) if st.get("master") else []
                async with dp_lock:
                    st["open_pos"] = await asyncio.to_thread(push_open_pos, _open_rows, _cos, state["config"], note,
                                                             lambda m: _dplog(f"[dp/open-pos] {m}"))
                _dplog(f"[dp] ส่ง PO ค้างรับรายบรรทัดขึ้น dp แล้ว ({' · '.join(f'{k} {v:,}' for k, v in st['open_pos']['companies'].items())})")
            except Exception as e:                    # noqa: BLE001 — dp รุ่นเก่าไม่มี endpoint นี้ ก็ยังใช้งานต่อได้
                st["open_pos_error"] = str(e)
                _dplog(f"[dp] ! ส่ง PO ค้างรับรายบรรทัดไม่สำเร็จ: {e} — dp จะใช้วิธีประมาณเดิมแทน")
            # --- แค็ตตาล็อกสินค้าทั้งหมด (รหัส+ชื่อ) ให้ช่องค้นหา dp ค้นเจอสินค้าที่ไม่มีสต็อก/ยอดใช้ (20/10/2026) ---
            try:
                from odoo.master_sync import fetch_catalog, push_catalog
                async with lock:
                    _cat = await fetch_catalog(state["session"].rpc, (state["config"].get("master_sync") or {}).get("companies") or None,
                                               progress=lambda m: _dplog(f"[dp/catalog] {m}"))
                async with dp_lock:
                    st["catalog"] = await asyncio.to_thread(push_catalog, _cat, state["config"], note)
                _dplog(f"[dp] ส่งแค็ตตาล็อกสินค้าขึ้น dp แล้ว ({' · '.join(f'{k} {v:,}' for k, v in st['catalog']['companies'].items())})")
            except Exception as e:                    # noqa: BLE001 — dp รุ่นเก่า/ดึงไม่ได้ ไม่กระทบขั้นอื่น
                st["catalog_error"] = str(e)
                _dplog(f"[dp] ! ส่งแค็ตตาล็อกสินค้าไม่สำเร็จ: {e} — ช่องค้นหาจะค้นได้เฉพาะสินค้าที่มีใน dp")
            # --- ยอดเบิกเดือนปัจจุบันถึงวันนี้ (MTD) ให้กราฟรายเดือนของ dp มีเดือนล่าสุด (21/10/2026) ---
            try:
                from odoo.master_sync import fetch_mtd, push_mtd
                async with lock:
                    _mtd = await fetch_mtd(state["session"].rpc, (state["config"].get("master_sync") or {}).get("companies") or None,
                                           progress=lambda m: _dplog(f"[dp/mtd] {m}"))
                async with dp_lock:
                    st["mtd"] = await asyncio.to_thread(push_mtd, _mtd, state["config"], note)
                _dplog(f"[dp] ส่งยอดเบิก {st['mtd']['month']} ถึง {st['mtd']['asof']} ขึ้น dp แล้ว ({' · '.join(f'{k} {v:,}' for k, v in st['mtd']['companies'].items())})")
            except Exception as e:                    # noqa: BLE001 — ไม่กระทบขั้นอื่น (กราฟแค่ไม่มีแท่ง Actual ของเดือนนี้)
                st["mtd_error"] = str(e)
                _dplog(f"[dp] ! ส่งยอดเบิกเดือนปัจจุบันไม่สำเร็จ: {e}")
            # --- ยอดเบิกรายวัน (6/11/2026) ให้กราฟรายสัปดาห์/รายวันใน dp · ย้อน 24 เดือน (รอบเต็ม) หรือ 60 วันล่าสุด (รอบปกติ) ---
            _dcfg = (state["config"].get("master_sync") or {}).get("daily") or {}
            if _dcfg.get("enabled", True):
                try:
                    import os as _os
                    from odoo.master_sync import fetch_daily, push_daily, daily_plan, daily_mark_full
                    _dstate = HERE.parent / "logs" / "daily_sync.json"
                    _plan = daily_plan(_dstate, months=int(_dcfg.get("months", 24)), recent_days=int(_dcfg.get("recent_days", 60)),
                                       force_full=_os.environ.get("DP_DAILY_FULL") == "1")
                    _dmode = ("รอบเต็ม ย้อน %d เดือน (ครั้งแรกนานกว่าปกติ)" % _plan["months"]) if _plan["full"] else ("เฉพาะตั้งแต่ " + _plan["since"])
                    _dplog("[dp] ยอดเบิกรายวัน: " + _dmode)
                    async with lock:
                        _daily = await fetch_daily(state["session"].rpc, (state["config"].get("master_sync") or {}).get("companies") or None,
                                                   months=_plan["months"], since=_plan["since"], progress=lambda m: _dplog(f"[dp/daily] {m}"))
                    async with dp_lock:
                        st["daily"] = await asyncio.to_thread(push_daily, _daily, state["config"], note)
                    if _plan["full"]:
                        daily_mark_full(_dstate)
                    _dsum = " · ".join("%s %s สินค้า/%s วัน" % (k, format(x["codes"], ","), format(x["days"], ",")) for k, x in st["daily"]["companies"].items())
                    _dplog("[dp] ส่งยอดเบิกรายวัน %s ถึง %s ขึ้น dp แล้ว (%s)" % (st["daily"]["from"], st["daily"]["asof"], _dsum))
                except Exception as e:                # noqa: BLE001 — ไม่กระทบขั้นอื่น (กราฟรายสัปดาห์/วันแค่ไม่ขึ้น)
                    st["daily_error"] = str(e)
                    _dplog(f"[dp] ! ส่งยอดเบิกรายวันไม่สำเร็จ: {e}")
            # --- 🔀 Product Move: ของเข้า/ออกคลังหลัก EKW รายวัน → dp กราฟในหน้า SKU (17/11/2026) ---
            _mcfg = (state["config"].get("master_sync") or {}).get("moves") or {}
            if _mcfg.get("enabled", True):
                try:
                    from odoo.master_sync import fetch_moves, push_moves
                    async with lock:
                        _mv = await fetch_moves(state["session"].rpc, (state["config"].get("master_sync") or {}).get("companies") or None,
                                                days=int(_mcfg.get("days", 120)), progress=lambda m: _dplog(f"[dp/moves] {m}"),
                                                prefix=str(_mcfg.get("prefix", "EKW")))
                    async with dp_lock:
                        st["moves"] = await asyncio.to_thread(push_moves, _mv, state["config"], note)
                    _msum = " · ".join("%s %s สินค้า/%s รายการ" % (k, format(x["codes"], ","), format(x["n"], ",")) for k, x in st["moves"]["companies"].items())
                    _dplog("[dp] ส่ง Product Move (เข้า/ออกคลัง EKW) %s ถึง %s ขึ้น dp แล้ว (%s)" % (st["moves"]["from"], st["moves"]["asof"], _msum))
                except Exception as e:                # noqa: BLE001 — dp รุ่นเก่าไม่มี endpoint / Odoo ไม่ให้สิทธิ์ → แค่กราฟไม่ขึ้น
                    st["moves_error"] = str(e)
                    _dplog(f"[dp] ! ส่ง Product Move ไม่สำเร็จ: {e}")
            # --- สำรวจข้อมูลที่รู้ล่วงหน้า (อ่านอย่างเดียว ไม่ส่งขึ้น dp) → logs/forward_probe.json (22/10/2026) ---
            if (state["config"].get("forward_probe") or {}).get("enabled", True):
                try:
                    import json as _json
                    from odoo.forward_probe import probe as _fprobe
                    async with lock:
                        _fp = await _fprobe(state["session"].rpc, (state["config"].get("master_sync") or {}).get("companies") or None,
                                            progress=lambda m: _dplog(f"[dp/probe] {m}"))
                    (HERE.parent / "logs" / "forward_probe.json").write_text(_json.dumps(_fp, ensure_ascii=False, indent=2), encoding="utf-8")
                    _dplog("[dp] สำรวจข้อมูลล่วงหน้าเสร็จ → logs/forward_probe.json")
                except Exception as e:                # noqa: BLE001 — แค่สำรวจ ไม่กระทบขั้นอื่น
                    _dplog(f"[dp] ! สำรวจข้อมูลล่วงหน้าไม่สำเร็จ: {e}")
            st.update(status="partial" if master_err else "ok", error=master_err, step="", ts=_now_hm())
        except DpSyncError as e:                      # ตั้งค่าไม่ครบ / dp ปฏิเสธ — บอกวิธีแก้ ไม่ใช่ traceback
            st.update(status="error", error=str(e), ts=_now_hm())
            _dplog(f"[dp] ส่งขึ้น dp ไม่สำเร็จ: {e}")
            return
        except Exception as e:                        # noqa: BLE001 — ห้ามให้ล้มทั้งโปรแกรมเพราะ sync ไม่ผ่าน
            st.update(status="error", error=str(e), ts=_now_hm())
            _dplog(f"[dp] ส่งขึ้น dp ไม่สำเร็จ: {e}")
            return

        # --- ราคาซื้อรายบรรทัด PO สำหรับแท็บ "🤝 ผู้ขาย" ของ dp (เพิ่ม 22 ก.ย. 2569) ---
        # ส่งเฉพาะบรรทัดที่ใหม่/แก้ตั้งแต่รอบก่อน (write_date) — ไม่ลบ+ใส่ทั้งชุด · ล้มแล้วไม่กระทบชุดอื่น
        pcfg = state["config"].get("price_sync") or {}
        if pcfg.get("enabled", True):
            st.update(step="prices", ts=_now_hm())
            try:
                from odoo.price_sync import _since_mark, fetch_po_prices, price_since, push_po_prices
                mark = _since_mark()
                async with lock:
                    pdata = await fetch_po_prices(state["session"].rpc, pcfg.get("companies") or None,
                                                  int(pcfg.get("months", 12)), since=price_since(),
                                                  progress=lambda m: _dplog(f"[dp/prices] {m}"))
                async with dp_lock:
                    st["prices"] = await asyncio.to_thread(push_po_prices, pdata, state["config"], note, None, None, mark)
                if (st["prices"] or {}).get("skipped"):
                    _dplog(f"[dp] ราคาซื้อ: {st['prices'].get('reason')}")
                else:
                    per = " · ".join(f"{k} {v:,}" for k, v in (st["prices"] or {}).get("companies", {}).items())
                    _dplog(f"[dp] ส่งราคาซื้อรายบรรทัด PO ขึ้น dp แล้ว ({per}) · เขียนจริง {st['prices'].get('changed', 0):,} บรรทัด")
            except Exception as e:                        # noqa: BLE001
                st["prices_error"] = str(e)
                _dplog(f"[dp] ! ส่งราคาซื้อไม่สำเร็จ: {e} — ส่วนอื่นส่งขึ้นไปเรียบร้อยแล้ว แท็บผู้ขายจะยังไม่มีคอลัมน์ราคา")
        else:
            _dplog("[dp] price_sync ปิดอยู่ (config.yaml → price_sync.enabled)")

        # --- 🖼 รูปสินค้าจาก Odoo → กล่องรูปในหน้า SKU ของ dp (เพิ่ม 23 ก.ย. 2569) ---
        # เฉพาะ SKU ที่ dp ยังไม่มีรูป (ถาม dp ก่อน) · จำกัด max_per_run ต่อรอบ · ล้มแล้วไม่กระทบชุดอื่น
        icfg = state["config"].get("image_sync") or {}
        if icfg.get("enabled", True):
            st.update(step="images", ts=_now_hm())
            try:
                from odoo.image_sync import sync_images
                async with lock:
                    st["images"] = await sync_images(state["session"].rpc, state["config"], note,
                                                     progress=lambda m: _dplog(f"[dp/images] {m}"), icfg=icfg)
                _dplog(f"[dp] รูปสินค้า: เขียนลง dp {st['images'].get('written', 0):,} แถว · "
                      + " · ".join(f"{k} ขาด {v.get('missing', 0):,} ได้ {v.get('fetched', 0):,}" if 'error' not in v else f"{k} ล้ม: {v['error'][:80]}"
                                   for k, v in (st["images"] or {}).get("companies", {}).items()))
            except Exception as e:                        # noqa: BLE001
                st["images_error"] = str(e)
                _dplog(f"[dp] ! ส่งรูปสินค้าไม่สำเร็จ: {e} — ส่วนอื่นส่งขึ้นไปเรียบร้อยแล้ว")
        else:
            _dplog("[dp] image_sync ปิดอยู่ (config.yaml → image_sync.enabled)")

        # --- ประวัติ PR/PO รายใบ สำหรับแท็บ "🤝 ผู้ขาย" ของ dp (เพิ่ม 18 ก.ย. 2569) ---
        # ชุดนี้ "มีก็ดี ไม่มีก็ยังใช้งาน dp ได้" จึงไม่ให้ error ที่นี่ทำให้ 3 ชุดแรกดูเหมือนล้มไปด้วย
        vcfg = state["config"].get("vendor_sync") or {}
        if not vcfg.get("enabled", True):
            _dplog("[dp] vendor_sync ปิดอยู่ (config.yaml → vendor_sync.enabled)")
            return
        st.update(step="vendor", ts=_now_hm())
        try:
            from odoo.vendor_sync import fetch_vendor_docs, push_vendor_docs
            async with lock:
                vdata = await fetch_vendor_docs(state["session"].rpc, vcfg.get("companies") or None,
                                                int(vcfg.get("months", 24)),
                                                progress=lambda m: _dplog(f"[dp/vendor] {m}"))
            async with dp_lock:
                st["vendor"] = await asyncio.to_thread(push_vendor_docs, vdata, state["config"], note)
            per = " · ".join(f"{k} {v:,}" for k, v in (st["vendor"] or {}).get("companies", {}).items())
            if (st["vendor"] or {}).get("skipped"):
                _dplog(f"[dp] ประวัติ PR/PO: {st['vendor'].get('reason')}")
            else:
                _dplog(f"[dp] ส่งประวัติ PR/PO ขึ้น dp แล้ว ({per}) · โหมด {st['vendor'].get('mode')} · เขียนจริง {st['vendor'].get('changed', 0):,} ใบ")
        except Exception as e:                        # noqa: BLE001
            st["vendor_error"] = str(e)
            _dplog(f"[dp] ! ส่งประวัติ PR/PO ไม่สำเร็จ: {e} — ส่วนอื่นส่งขึ้นไปเรียบร้อยแล้ว แท็บผู้ขายจะยังไม่มีคอลัมน์ 'ส่งตรงเวลา'")
        finally:
            st.update(status="partial" if master_err else "ok", error=master_err, step="", ts=_now_hm())

    # ไฟล์จำว่าส่งขึ้น dp อัตโนมัติไปแล้ววันไหน (ใช้กันการส่งซ้ำทุกครั้งที่เปิดโปรแกรม)
    _LAST_PUSH = HERE.parent / "logs" / "dp_last_auto_push.txt"

    def _pushed_today() -> bool:
        try:
            return _LAST_PUSH.read_text(encoding="utf-8").strip() == datetime.now().strftime("%Y-%m-%d")
        except Exception:  # noqa: BLE001
            return False

    def _mark_pushed_today() -> None:
        try:
            _LAST_PUSH.parent.mkdir(parents=True, exist_ok=True)
            _LAST_PUSH.write_text(datetime.now().strftime("%Y-%m-%d"), encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass

    async def _dp_auto_push() -> None:
        """ส่งขึ้น dp อัตโนมัติตอนเปิดโปรแกรม — **วันละครั้งพอ**

        ทำไมต้องจำกัด (18 ก.ย. 2569): ชุดนี้ส่ง Master ~2,500 แถว + lot หลักหมื่นแถว (แทนที่ทั้งชุด)
        ทุกครั้งที่เปิด RUN.bat · เปิดโปรแกรมวันละหลายรอบก็คูณไปเท่านั้น จนชนโควตาของ Cloudflare D1
        (เคยเกิดจริง: อ่าน 6.99 ล้านแถว/วัน เขียน 89,060 แถว/วัน จนทั้งเว็บ dp ใช้ไม่ได้ทั้งวัน)
        ข้อมูลใน Odoo ไม่ได้เปลี่ยนทุกชั่วโมงอยู่แล้ว วันละครั้งจึงพอ · ต้องการส่งซ้ำระหว่างวันให้กดปุ่มเอง
        ปิดพฤติกรรมนี้ได้ที่ config.yaml → dp.auto_push_once_a_day: false
        """
        dpcfg = state["config"].get("dp") or {}
        if not dpcfg.get("auto_push", True):
            state["dp_auto"].update(status="off", ts=_now_hm())
            _dplog("[dp] auto_push ปิดอยู่ (config.yaml → dp.auto_push) — กดปุ่มส่งเองได้")
            return
        # 30/09/2026: กัน dp บวม/เขียนซ้ำเมื่อมีบอทหลายเครื่อง (โน้ตบุ๊กที่ทำงาน + เครื่องบ้าน) — แต่ละเครื่องจำ "ส่งแล้ววันนี้"
        # ไว้ใน logs ของตัวเอง ถ้าเปิดทั้ง 2 เครื่อง dp จะโดนส่งวันละ 2 รอบ · ใส่ชื่อเครื่องที่ให้ส่งได้ใน dp.auto_push_hosts
        hosts = [str(h).strip().lower() for h in (dpcfg.get("auto_push_hosts") or []) if str(h).strip()]
        me = socket.gethostname().lower()
        if hosts and me not in hosts:
            state["dp_auto"].update(status="off", ts=_now_hm())
            _dplog(f"[dp] เครื่องนี้ ({me}) ไม่อยู่ใน config.yaml → dp.auto_push_hosts {hosts} — ไม่ส่งอัตโนมัติ (กดปุ่ม 🔄 เองได้)")
            return
        if dpcfg.get("auto_push_once_a_day", True) and _pushed_today():
            state["dp_auto"].update(status="skipped", ts=_now_hm())
            _dplog("[dp] วันนี้ส่งขึ้น dp ไปแล้ว — ข้ามรอบนี้ (กดปุ่ม 🔄 ถ้าต้องการส่งซ้ำ) "
                  "· ปิดพฤติกรรมนี้ได้ที่ config.yaml → dp.auto_push_once_a_day")
            return
        await asyncio.sleep(float(dpcfg.get("auto_push_delay", 5) or 0))
        await _dp_run_all("Auto_Approve_Odoo · อัตโนมัติตอนเปิดโปรแกรม")
        st = state["dp_auto"]
        # partial (Master ล้มแต่ชุดอื่นส่งแล้ว) ก็นับว่าส่งแล้ววันนี้ — ไม่งั้นเปิดโปรแกรมรอบไหนก็ส่ง lot/ราคา/ผู้ขายซ้ำทุกรอบ
        if st.get("status") in ("ok", "partial"):
            _mark_pushed_today()
        _dplog(f"[dp] ===== จบ: {st.get('status')} {st.get('error') or ''}".rstrip() + " =====")

    @app.post("/api/dp/push_all")
    async def dp_push_all():
        """กดส่งซ้ำระหว่างวัน — ทำงานชุดเดียวกับตอนเปิดโปรแกรม (Master + lot + วันที่ PO)"""
        if state["dp_auto"].get("status") == "running":
            return JSONResponse({"error": "กำลังส่งอยู่แล้ว รอให้รอบนี้จบก่อน"}, status_code=409)
        await _dp_run_all("Auto_Approve_Odoo · กดส่งเอง")
        st = state["dp_auto"]
        if st.get("status") == "error":
            return JSONResponse({"error": st.get("error")}, status_code=400)
        return st

    # ------------------------------------------------------------ 🛒 เปิดใบขอซื้อจากคิว dp ให้เอง (22/09/2026)
    # เจ้าของสั่ง: "ให้มันวิ่งลง Odoo เลย ไม่ต้องกังวลไรเลย" — ยกเลิกจังหวะกดครั้งที่ 2 (ปุ่ม 🛒 เปิดใบ) ที่ตัดสินไว้ 19/09
    # ขอบเขต: **เปิดใบ + ส่งขออนุมัติ** (action_send_request) เท่านั้น · **ยังไม่ approve ให้** — เจ้าของกด Approve เองในตารางรอ approve เหมือนเดิม
    # กันซ้ำ: จำ id ของแถวที่เคยลองแล้วใน logs/prq_auto_done.json → แถวหนึ่งถูกเปิดอัตโนมัติได้ครั้งเดียวตลอดกาล
    #   (ถ้าเปิดใบสำเร็จแต่รายงานกลับ dp ไม่ได้ แถวจะยัง queued อยู่บน dp — ถ้าไม่จำไว้ รอบหน้าจะเปิดซ้ำเป็นใบที่ 2)
    #   แถวที่ล้มจะไม่ถูกลองซ้ำเอง → คนดูเหตุผลในกล่องแล้วกดปุ่ม 🛒 เปิดใบ เองได้ (ปุ่มไม่สนรายการที่จำไว้)
    # ปิดได้ที่ config.yaml → pr_queue.auto_create: false · โหมด --sync-dp ไม่ทำ
    _PRQ_DONE = HERE.parent / "logs" / "prq_auto_done.json"
    state["prq_auto"] = {"status": "idle", "ts": "", "last": None, "names": [], "n_ok": 0, "n_fail": 0, "error": None}

    def _prq_done_load() -> dict:
        try:
            return json.loads(_PRQ_DONE.read_text(encoding="utf-8")) or {}
        except Exception:  # noqa: BLE001
            return {}

    def _prq_done_save(d: dict) -> None:
        try:
            _PRQ_DONE.parent.mkdir(parents=True, exist_ok=True)
            keep = dict(sorted(d.items(), key=lambda kv: kv[1].get("ts", ""))[-2000:])   # เก็บ 2,000 รายการล่าสุดพอ
            _PRQ_DONE.write_text(json.dumps(keep, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception as e:  # noqa: BLE001
            print(f"[prq] เขียน prq_auto_done.json ไม่ได้: {e}")

    async def _prq_auto_once() -> dict | None:
        """ดึงคิวจาก dp → เปิดใบเฉพาะแถวที่ยังไม่เคยลอง → จำ id ทุกแถวที่ลอง (สำเร็จหรือล้ม) · คืน res ของ run_queue หรือ None ถ้าไม่มีอะไรทำ"""
        from odoo.pr_create import fetch_queue, run_queue
        rows = await asyncio.to_thread(fetch_queue, state["config"])
        done = _prq_done_load()
        todo = [r for r in rows if str(r.get("id")) not in done]
        if not todo:
            return None
        ids = [int(r["id"]) for r in todo]
        print(f"[prq] คิว dp มี {len(rows)} แถว · ยังไม่เคยเปิด {len(ids)} แถว → เปิดใบขอซื้อให้เอง (ยังไม่ approve)")
        st = state["prq_auto"]; st.update(status="running", ts=_now_hm())
        try:
            async with lock:
                res = await run_queue(state["session"].rpc, state["config"], ids=ids, dry_run=False,
                                      uid=state["session"].uid, submit=True)
        finally:
            ts = _now_hm()
            for r in todo:
                done[str(r["id"])] = {"ts": ts, "code": r.get("code"), "batch": r.get("batch")}
            _prq_done_save(done)
        names = [b.get("pr_name") for b in res.get("batches", []) if b.get("ok") and b.get("pr_name")]
        st["names"] = (st["names"] + names)[-50:]
        st["n_ok"] += int(res.get("created") or 0); st["n_fail"] += int(res.get("failed") or 0)
        st.update(status="ok", ts=_now_hm(), last=res, error=None)
        for b in res.get("batches", []):
            if b.get("ok"):
                print(f"[prq] {b.get('company')}: เปิด {b.get('pr_name')} แล้ว (ส่ง {b.get('lines')} บรรทัด · Odoo นับได้ {b.get('lines_odoo')}) "
                      f"{'· ส่งขออนุมัติแล้ว' if b.get('submitted') else '· ยังเป็นร่าง — ส่งขออนุมัติไม่ผ่าน: ' + str(b.get('submit_detail') or '')} → รอเจ้าของกด Approve"
                      f"{' · ' + str(b.get('location')) if b.get('location') else ''}"
                      f"{' · 📋 ' + str(b.get('detail')) if b.get('detail') else ''}"
                      f"{' · ฟิลด์บรรทัด: ' + str(b.get('line_diag')) if b.get('line_diag') else ''}")
            else:
                print(f"[prq] ! {b.get('company')}: เปิดไม่สำเร็จ — {b.get('error')}")
        return res

    async def _prq_auto_loop() -> None:
        pcfg = state["config"].get("pr_queue") or {}
        if state.get("sync_only") or not pcfg.get("auto_create", True):
            state["prq_auto"].update(status="off", ts=_now_hm())
            print("[prq] ไม่เปิดใบขอซื้อจากคิว dp ให้เอง (โหมด sync-dp หรือ config.yaml → pr_queue.auto_create: false) — ใช้ปุ่ม 🛒 เปิดใบ เอง")
            return
        poll = max(30, int(pcfg.get("poll_seconds", 60) or 60))
        await asyncio.sleep(float(pcfg.get("first_delay", 20) or 0))     # ให้ login/หน้าแรกโหลดเสร็จก่อน
        while not state["quit_event"].is_set():
            try:
                if state["session"].rpc is not None:
                    await _prq_auto_once()
                    if state["prq_auto"].get("status") != "ok":
                        state["prq_auto"].update(status="idle", ts=_now_hm())
                wait = poll
            except Exception as e:  # noqa: BLE001 — คิว/Odoo/เน็ตล้ม ห้ามทำให้บอทตาย · ถอย 5 นาทีแล้วลองใหม่
                state["prq_auto"].update(status="error", error=str(e)[:300], ts=_now_hm())
                print(f"[prq] ! รอบอัตโนมัติล้ม: {e} — จะลองใหม่ใน 5 นาที")
                wait = 300
            try:
                await asyncio.wait_for(state["quit_event"].wait(), timeout=wait)
            except asyncio.TimeoutError:
                pass

    @app.post("/api/prq_cancel")
    async def prq_cancel(req: Request):
        """ยกเลิกแถวในคิว dp (สถานะ queued/failed) — เจ้าของขอปุ่มยกเลิก 22/09/2026 · เรียก POST /api/pr-queue/cancel ของ dp ผ่าน DpClient (PIN planner)
        ไม่แตะ Odoo · แถวที่ยกเลิกแล้วจะไม่ถูกเปิดอัตโนมัติ (fetch_queue เอาเฉพาะ queued) · จดไว้ใน prq_auto_done ด้วยกันเผื่อ race กับรอบอัตโนมัติ"""
        from odoo.dp_sync import DpSyncError, _client
        try:
            body = await req.json()
        except Exception:  # noqa: BLE001
            body = {}
        ids = [int(i) for i in (body.get("ids") or []) if str(i).strip()]
        if not ids:
            return JSONResponse({"error": "ไม่ได้เลือกรายการ"}, status_code=400)
        try:
            async with lock:            # ล็อกเดียวกับรอบอัตโนมัติ — ไม่ให้ยกเลิกกับเปิดใบชนกันในแถวเดียว
                done = _prq_done_load()
                ts = _now_hm()
                for i in ids:
                    done[str(i)] = {**done.get(str(i), {"ts": ts}), "cancelled": True, "cancel_ts": ts}
                _prq_done_save(done)
                res = await asyncio.to_thread(lambda: _client(state["config"]).post("/api/pr-queue/cancel", {"ids": ids}))
        except DpSyncError as e:
            return JSONResponse({"error": str(e)}, status_code=400)
        except Exception as e:  # noqa: BLE001
            return JSONResponse({"error": str(e)}, status_code=500)
        print(f"[prq] ยกเลิกในคิว dp {len(ids)} รายการ (id {ids}) → {res}")
        return {"ok": True, "ids": ids, "dp": res}

    @app.get("/api/prq_auto")
    async def prq_auto_status():
        """สถานะการเปิดใบอัตโนมัติ — หน้า UI โพลทุกนาทีเพื่อติ๊กใบที่เพิ่งเปิดให้ + บอกว่าเปิดไปกี่ใบ"""
        pcfg = state["config"].get("pr_queue") or {}
        return {**state["prq_auto"], "enabled": bool(pcfg.get("auto_create", True)) and not state.get("sync_only"),
                "poll_seconds": int(pcfg.get("poll_seconds", 60) or 60)}

    @app.on_event("startup")
    async def _start_dp_auto():
        state["dp_auto_task"] = asyncio.create_task(_dp_auto_push())
        state["prq_auto_task"] = asyncio.create_task(_prq_auto_loop())

    return app
