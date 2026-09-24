"""
ประวัติการ approve ต่อใบ (logs/history.jsonl) + export Excel / CSV
แยกจาก audit CSV รายขั้น (logs/approve_YYYYMMDD.csv) ซึ่งยังเก็บเหมือนเดิม
"""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

COLUMNS = [  # ลำดับคอลัมน์ตอน export
    ("ts", "เวลา"), ("company", "บริษัท"), ("kind", "ประเภท"), ("name", "เลขที่"),
    ("partner", "Vendor / ผู้ขอ"), ("owner", "Buyer / แผนก"), ("doc_date", "วันที่เอกสาร"),
    ("amount", "ยอดรวม (฿)"), ("items", "รายการ"), ("action_label", "การกระทำ"), ("result", "ผล"),
    ("reason", "เหตุผลที่ตีกลับ"), ("steps_text", "ขั้นตอน"), ("user", "ผู้กด"), ("run_id", "รอบ"),
]


class History:
    def __init__(self, log_dir: Path):
        self.log_dir = log_dir
        self.file = log_dir / "history.jsonl"
        self.export_dir = log_dir.parent / "exports"
        log_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------ write
    @staticmethod
    def make_record(result: dict, doc: dict, user: str, run_id: str) -> dict:
        """result = 1 รายการจาก Executor.approve_many / reject_many, doc = dict จาก collector (อาจว่าง)
        `action` = "approve" (ค่าเริ่มต้น) หรือ "reject" — แยกไว้เพื่อให้สรุป/ประวัติไม่เอาการตีกลับไปนับเป็นการอนุมัติ"""
        steps = result.get("steps") or []
        last = steps[-1] if steps else {}
        lines = doc.get("lines") or []
        return {
            "ts": datetime.now().isoformat(timespec="seconds"),
            "run_id": run_id,
            "user": user,
            "company": doc.get("company") or last.get("company") or "",
            "company_id": doc.get("company_id") or 0,
            "kind": doc.get("kind") or {"purchase.order": "PO", "sale.order": "SO"}.get(result["model"], "PR"),
            "model": result["model"],
            "id": int(result["id"]),
            "name": result.get("name") or doc.get("name") or "",
            "partner": doc.get("partner") or "",
            "owner": doc.get("owner") if doc.get("kind") in ("PO", "SO") else (doc.get("department") or "").split(" / ")[-1],
            "doc_date": doc.get("date") or "",
            "created_at": doc.get("created_at") or "",     # เวลาสร้างเอกสาร (เวลาไทย)
            "requested_at": doc.get("requested_at") or "", # เวลาที่ส่งถึงผู้ approve
            "amount": float(doc["amount"]) if doc.get("kind") in ("PO", "SO") and doc.get("amount") is not None else None,
            "lines": [{"product": l.get("product"), "qty": l.get("qty"), "uom": l.get("uom"),
                       "price_unit": l.get("price_unit")} for l in lines],
            "steps": [{"method": s.get("method"), "result": s.get("result"), "state_before": s.get("state_before"),
                       "state_after": s.get("state_after"), "detail": s.get("detail")} for s in steps],
            "result": "ok" if result.get("ok") else (last.get("result") or "error"),
            "action": result.get("action") or "approve",
            "reason": result.get("reason") or "",     # เหตุผลที่ตีกลับ (ว่างเสมอสำหรับ approve)
        }

    def append(self, records: list[dict]) -> None:
        if not records:
            return
        with self.file.open("a", encoding="utf-8") as fh:
            for r in records:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    # ------------------------------------------------------------ read
    def load(self, company: str | None = None, kind: str | None = None, date_from: str | None = None,
             date_to: str | None = None, result: str | None = None) -> list[dict]:
        if not self.file.exists():
            return []
        out = []
        with self.file.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                d = r.get("ts", "")[:10]
                if company and r.get("company") != company:
                    continue
                if kind and r.get("kind") != kind:
                    continue
                if result and r.get("result") != result:
                    continue
                if date_from and d < date_from:
                    continue
                if date_to and d > date_to:
                    continue
                out.append(r)
        # ใบเดียวกันที่ทำหลายรอบ (เช่น PR ขั้น 1 รอบหนึ่ง ขั้น 2 อีกรอบ) → ถ้ามีรอบที่ ok แล้ว ซ่อนรอบ partial ก่อนหน้า
        ok_keys = {(r["model"], r["id"]) for r in out if r.get("result") == "ok"}
        out = [r for r in out if not (r.get("result") == "partial" and (r["model"], r["id"]) in ok_keys)]
        out.sort(key=lambda r: r.get("ts", ""), reverse=True)
        return out

    def known_keys(self) -> set[tuple[str, int]]:
        return {(r["model"], r["id"]) for r in self.load()}

    @staticmethod
    def summarize(records: list[dict]) -> list[dict]:
        """สรุปต่อบริษัท: จำนวน PO/PR/SO ที่ ok, ยอด PO, ยอด SO, จำนวนตีกลับ, จำนวนไม่สำเร็จ"""
        agg: dict[str, dict] = defaultdict(lambda: {"po": 0, "pr": 0, "so": 0, "po_amount": 0.0, "so_amount": 0.0,
                                                    "rejected": 0, "failed": 0})
        for r in records:
            a = agg[r.get("company") or "-"]
            if r.get("result") != "ok":
                a["failed"] += 1
                continue
            if r.get("action") == "reject":
                a["rejected"] += 1        # ตีกลับสำเร็จ — ห้ามเอาไปรวมกับยอดที่อนุมัติ
                continue
            if r.get("kind") == "PO":
                a["po"] += 1
                a["po_amount"] += float(r.get("amount") or 0)
            elif r.get("kind") == "SO":
                a["so"] += 1
                a["so_amount"] += float(r.get("amount") or 0)
            else:
                a["pr"] += 1
        rows = [{"company": k, **v, "po_amount": round(v["po_amount"], 2), "so_amount": round(v["so_amount"], 2)}
                for k, v in sorted(agg.items())]
        total = {"company": "รวมทุกบริษัท", "po": sum(r["po"] for r in rows), "pr": sum(r["pr"] for r in rows),
                 "so": sum(r["so"] for r in rows), "so_amount": round(sum(r["so_amount"] for r in rows), 2),
                 "po_amount": round(sum(r["po_amount"] for r in rows), 2),
                 "rejected": sum(r["rejected"] for r in rows), "failed": sum(r["failed"] for r in rows)}
        return rows + ([total] if len(rows) > 1 else [])

    # ------------------------------------------------------------ export
    @staticmethod
    def _flat(r: dict) -> dict:
        items = "; ".join(f"{l.get('product')} ×{l.get('qty'):g} {l.get('uom') or ''}".strip()
                          for l in (r.get("lines") or []) if l.get("qty") is not None)
        steps = " → ".join(f"{s.get('method')}={s.get('result')}" for s in (r.get("steps") or []))
        return {**r, "items": items, "steps_text": steps, "ts": r.get("ts", "").replace("T", " "),
                "action_label": "ตีกลับ" if r.get("action") == "reject" else "อนุมัติ"}

    def _export_path(self, ext: str) -> Path:
        self.export_dir.mkdir(parents=True, exist_ok=True)
        return self.export_dir / f"approve_history_{datetime.now():%Y%m%d_%H%M%S}.{ext}"

    def export_csv(self, records: list[dict]) -> Path:
        p = self._export_path("csv")
        with p.open("w", newline="", encoding="utf-8-sig") as fh:   # BOM → Excel เปิดภาษาไทยถูก
            w = csv.writer(fh)
            w.writerow([h for _, h in COLUMNS])
            for r in records:
                f = self._flat(r)
                w.writerow([f.get(k, "") if f.get(k) is not None else "" for k, _ in COLUMNS])
        return p

    def export_xlsx(self, records: list[dict]) -> Path:
        try:
            from openpyxl import Workbook
            from openpyxl.styles import Alignment, Font, PatternFill
            from openpyxl.utils import get_column_letter
        except ImportError as e:
            raise RuntimeError("ยังไม่ได้ติดตั้ง openpyxl — รัน RUN.bat ใหม่ (จะติดตั้งให้) หรือใช้ export CSV แทน") from e
        p = self._export_path("xlsx")
        wb = Workbook()
        head_font, head_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F4E78")

        # Sheet 1: สรุปต่อบริษัท
        ws = wb.active
        ws.title = "สรุป"
        ws.append(["Auto Approve Odoo — ประวัติการ approve", f"สร้างเมื่อ {datetime.now():%d/%m/%Y %H:%M}"])
        ws["A1"].font = Font(bold=True, size=13)
        ws.append([])
        ws.append(["บริษัท", "PO (ใบ)", "ยอด PO (฿)", "PR (ใบ)", "SO (ใบ)", "ยอด SO (฿)", "ตีกลับ (ใบ)", "ไม่สำเร็จ/ข้าม"])
        for c in ws[3]:
            c.font, c.fill = head_font, head_fill
        for s in self.summarize(records):
            ws.append([s["company"], s["po"], s["po_amount"], s["pr"], s.get("so", 0), s.get("so_amount", 0),
                       s.get("rejected", 0), s["failed"]])
        for col in (3, 6):
            for row in ws.iter_rows(min_row=4, min_col=col, max_col=col):
                for c in row:
                    c.number_format = "#,##0.00"
        if ws.max_row >= 4 and ws.cell(ws.max_row, 1).value == "รวมทุกบริษัท":
            for c in ws[ws.max_row]:
                c.font = Font(bold=True)
        for i, w in enumerate([34, 10, 18, 10, 14], 1):
            ws.column_dimensions[get_column_letter(i)].width = w

        # Sheet 2: รายละเอียดทุกใบ
        ws2 = wb.create_sheet("รายละเอียด")
        ws2.append([h for _, h in COLUMNS])
        for c in ws2[1]:
            c.font, c.fill = head_font, head_fill
            c.alignment = Alignment(vertical="center")
        for r in records:
            f = self._flat(r)
            ws2.append([f.get(k) if f.get(k) is not None else "" for k, _ in COLUMNS])
        amt_col = [k for k, _ in COLUMNS].index("amount") + 1
        for row in ws2.iter_rows(min_row=2, min_col=amt_col, max_col=amt_col):
            for c in row:
                c.number_format = "#,##0.00"
        for i, w in enumerate([19, 26, 7, 14, 32, 22, 12, 14, 60, 9, 40, 22, 16], 1):
            ws2.column_dimensions[get_column_letter(i)].width = w
        ws2.freeze_panes = "A2"
        ws2.auto_filter.ref = ws2.dimensions
        wb.save(p)
        return p

    async def enrich_created(self, rpc) -> int:
        """เติม created_at (เวลาสร้างเอกสารใน Odoo) ให้ record เก่าที่ยังไม่มี — ใช้คำนวณ lead time ใน dashboard"""
        from .collector import _local
        recs = self.load()
        need = [r for r in recs if not r.get("created_at")]
        if not need:
            return 0
        by_model: dict[str, list[int]] = defaultdict(list)
        for r in need:
            by_model[r["model"]].append(r["id"])
        created: dict[tuple[str, int], str] = {}
        for model, ids in by_model.items():
            try:
                for x in await rpc.read(model, sorted(set(ids)), ["create_date"]):
                    created[(model, x["id"])] = _local(x.get("create_date"))
            except Exception as e:  # noqa: BLE001
                print(f"[history] enrich {model} ไม่ได้: {e}")
        if not created:
            return 0
        # เขียนไฟล์ใหม่ทั้งก้อน (เรียงตามเวลาเดิม) — เก็บสำรองไว้ก่อน
        rows = []
        with self.file.open(encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not r.get("created_at") and (r["model"], r["id"]) in created:
                    r["created_at"] = created[(r["model"], r["id"])]
                rows.append(r)
        self.file.with_suffix(".jsonl.bak").write_text(self.file.read_text(encoding="utf-8"), encoding="utf-8")
        with self.file.open("w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        return len(created)

    # ------------------------------------------------------------ backfill
    async def backfill_from_csv(self, rpc, user: str) -> int:
        """
        นำเข้ารายการที่ approve ไปแล้วก่อนมีระบบประวัติ (จาก logs/approve_*.csv) แล้วเติมรายละเอียดจาก Odoo
        ทำเฉพาะใบที่ยังไม่มีใน history — คืนจำนวนที่เพิ่ม
        """
        known = self.known_keys()
        groups: dict[tuple[str, int], dict] = {}
        OLD = ["ts", "user", "model", "id", "name", "method", "state_before", "state_after", "result", "detail", "dry_run"]
        NEW = ["ts", "user", "company"] + OLD[2:]
        for f in sorted(self.log_dir.glob("approve_*.csv")):
            with f.open(encoding="utf-8-sig", newline="") as fh:
                for vals in csv.reader(fh):
                    if not vals or vals[0] == "ts":
                        continue
                    # ไฟล์เก่าอาจมีทั้ง 2 schema ปนกัน (ก่อน/หลังเพิ่มคอลัมน์ company) → เลือกตามจำนวนคอลัมน์
                    cols = NEW if len(vals) == len(NEW) else OLD
                    row = dict(zip(cols, vals))
                    if not row.get("id", "").isdigit() or str(row.get("dry_run", "")).lower() == "true":
                        continue
                    key = (row["model"], int(row["id"]))
                    if key in known:
                        continue
                    g = groups.setdefault(key, {"ts": row["ts"], "steps": [], "name": row["name"]})
                    g["steps"].append({"method": row["method"], "result": row["result"], "state_before": row["state_before"],
                                       "state_after": row["state_after"], "detail": row["detail"]})
                    g["ts"] = max(g["ts"], row["ts"])
        if not groups:
            return 0
        # ใบไหนที่ทำหลายรอบ (เช่น PR ขั้น 1 แล้วขั้น 2) → นับ ok ถ้าขั้นสุดท้ายไปถึง state ปลายทาง
        recs = []
        by_model: dict[str, list[int]] = defaultdict(list)
        for (model, rid) in groups:
            by_model[model].append(rid)
        details: dict[tuple[str, int], dict] = {}
        for model, ids in by_model.items():
            fields = (["name", "company_id", "partner_id", "amount_total", "date_order", "user_id", "state"] if model == "purchase.order"
                      else ["name", "company_id", "employee_id", "employee_department_id", "request_date", "state"])
            try:
                for r in await rpc.read(model, ids, fields):
                    details[(model, r["id"])] = r
            except Exception as e:  # noqa: BLE001
                print(f"[history] backfill อ่าน {model} ไม่ได้: {e}")
        m2o = lambda v: v[1] if isinstance(v, (list, tuple)) and len(v) > 1 else ""  # noqa: E731
        for (model, rid), g in groups.items():
            d = details.get((model, rid), {})
            is_po = model == "purchase.order"
            final_ok = any(s["result"] in ("ok", "wizard_required") and s["state_after"] in ("to verify", "approved") for s in g["steps"]) \
                or (d.get("state") in ("to verify", "to approve", "purchase", "done", "approved", "rfq"))
            recs.append({
                "ts": g["ts"], "run_id": "backfill", "user": user,
                "company": m2o(d.get("company_id")), "company_id": (d.get("company_id") or [0])[0],
                "kind": "PO" if is_po else "PR", "model": model, "id": rid, "name": d.get("name") or g["name"],
                "partner": m2o(d.get("partner_id")) if is_po else m2o(d.get("employee_id")),
                "owner": m2o(d.get("user_id")) if is_po else m2o(d.get("employee_department_id")).split(" / ")[-1],
                "doc_date": (d.get("date_order") or d.get("request_date") or "")[:10],
                "created_at": "", "requested_at": "",
                "amount": float(d.get("amount_total") or 0) if is_po else None,
                "lines": [], "steps": g["steps"],
                "result": "ok" if final_ok else ("partial" if any(s["state_before"] != s["state_after"] for s in g["steps"])
                                                 else (g["steps"][-1]["result"] or "error")),
            })
        recs.sort(key=lambda r: r["ts"])
        self.append(recs)
        return len(recs)
