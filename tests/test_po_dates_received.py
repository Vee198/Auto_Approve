"""
PO ค้างรับ — ตัดสินจากใบรับ ไม่ใช่ date_done (15/10/2026)
เคสจริง: PO2604-0425 รับครบ 2 ใบ (REC/EKW-WHS-2607-0006 + backorder -0039 Done ทั้งคู่) แต่ยังโผล่ในแท็บ
รัน: python tests\\test_po_dates_received.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from odoo.po_dates import fetch_outstanding_po_lines  # noqa: E402

LINES = [
    # สั่ง 450 รับ 160 ใบรับเปิดอยู่ (backorder ยังไม่ Done) -> ค้าง 290
    dict(id=1, order_id=[100, "PO2604-0425"], product_id=[10, "cream"], product_qty=450, qty_received=160, date_planned="2026-06-25 00:00:00"),
    # รับครบแล้ว (Done หมด) — Odoo จะไม่คืนบรรทัดนี้มาเมื่อกรองด้วย move_ids.state แต่ใน fallback ต้องถูกตัดเอง
    dict(id=2, order_id=[101, "PO2604-0500"], product_id=[11, "gel"], product_qty=100, qty_received=100, date_planned="2026-06-01 00:00:00"),
]


class RPC:
    def __init__(self, fail_moves=False):
        self.fail_moves = fail_moves
        self.domains = []

    async def search_read(self, model, domain, fields, limit=1000, order=None):
        if model == "stock.move":       # 4/11/2026: ทางหลักใหม่อ่าน stock.move — เทสต์นี้ทดสอบทางสำรอง (move_ids) จึงทำให้ล้ม
            raise RuntimeError("stock.move ปิด (จำลองทางสำรอง) — ทางหลักดู tests/test_po_dates_moves.py")
        self.domains.append(domain)
        has_moves = any(d[0] == "move_ids.state" for d in domain if isinstance(d, list))
        if has_moves:
            if self.fail_moves:
                raise RuntimeError("Invalid field 'move_ids' on model 'purchase.order.line'")
            return [LINES[0]]          # Odoo กรองบรรทัดที่ใบรับ Done หมดออกให้แล้ว
        return list(LINES)

    async def read(self, model, ids, fields):
        if model == "purchase.order":
            return [dict(id=i, name={100: "PO2604-0425", 101: "PO2604-0500"}[i], date_order="2026-04-27 00:00:00",
                         partner_id=[1, "V"], company_id=[1, "Aesthetic Answer Co., Ltd."]) for i in ids]
        return [dict(id=i, ref_old_id=f"IN{i}", default_code="", name=f"P{i}") for i in ids]


def run():
    ok = 0
    r = RPC()
    rows = asyncio.run(fetch_outstanding_po_lines(r, 2026))
    assert ["move_ids.state", "not in", ["done", "cancel"]] in r.domains[0], r.domains[0]
    assert not any(d[0] == "date_done" for d in r.domains[0]), "ห้ามกรองด้วย date_done แล้ว"
    ok += 1
    assert [x["po"] for x in rows] == ["PO2604-0425"]; ok += 1
    assert rows[0]["qty"] == 290 and rows[0]["qty_ordered"] == 450 and rows[0]["qty_received"] == 160, rows[0]; ok += 1

    r = RPC(fail_moves=True)
    rows = asyncio.run(fetch_outstanding_po_lines(r, 2026))
    assert [x["po"] for x in rows] == ["PO2604-0425"], "fallback ต้องตัดบรรทัดที่รับครบออก"; ok += 1
    print(f"test_po_dates_received: ผ่าน {ok}/4")


if __name__ == "__main__":
    run()
