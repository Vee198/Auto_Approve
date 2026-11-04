"""
PO ค้างรับ — นับเฉพาะ move ขาเข้าคลัง · ตัดใบคืนของ · ตัดขยะ · ซ่อนค่าบริการ OSX (4/11/2026)
เคสจริงจาก Odoo (สำรวจ read-only 4/11): PO2602-0114 Ulthera Tip สั่ง 16,800 รับ 14,445 — move ที่เปิดค้างคือ "ใบคืนของ"
(EKW-WHS → Partners/Vendors) 2,355 ไม่ใช่ของกำลังมา · PO2601-0478 TheraFill สั่ง 250 รับ 250 แต่ใบรับค้าง 9 = ขยะ
รัน: python tests\\test_po_dates_moves.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from odoo.po_dates import count_junk, fetch_outstanding_po_lines, filter_ex  # noqa: E402

LINES = {
    1: dict(id=1, order_id=[100, "PO2602-0114"], product_id=[10, "Ulthera"], product_qty=16800, qty_received=14445, date_planned="2026-02-05 00:00:00"),
    2: dict(id=2, order_id=[101, "PO2601-0478"], product_id=[11, "TheraFill"], product_qty=250, qty_received=250, date_planned="2026-02-16 00:00:00"),
    3: dict(id=3, order_id=[102, "PO2602-0090"], product_id=[12, "Professional servises"], product_qty=1, qty_received=0, date_planned="2026-02-04 00:00:00"),
    4: dict(id=4, order_id=[103, "PO2602-0478"], product_id=[13, "XERF plate"], product_qty=270, qty_received=210, date_planned="2026-02-24 00:00:00"),
}
# move ขาเข้าที่ "Odoo คืนมา" เมื่อกรอง location_dest_id.usage = internal — ใบคืนของของ Ulthera ไม่อยู่ในนี้แล้ว
MOVES = [dict(purchase_line_id=[2, "x"], product_uom_qty=9),
         dict(purchase_line_id=[3, "x"], product_uom_qty=1),
         dict(purchase_line_id=[4, "x"], product_uom_qty=40), dict(purchase_line_id=[4, "x"], product_uom_qty=20)]


class RPC:
    domains = []

    async def search_read(self, model, domain, fields, limit=None, order=None):
        assert model == "stock.move", model
        RPC.domains.append(domain)
        return MOVES

    async def read(self, model, ids, fields):
        if model == "purchase.order.line":
            return [LINES[i] for i in ids]
        if model == "purchase.order":
            return [dict(id=i, name=f"PO{i}", date_order="2026-02-01 00:00:00", partner_id=[1, "V"], company_id=[1, "AA"]) for i in ids]
        if model == "product.product":
            dc = {10: "FM2-79-U01001-04", 11: "", 12: "OSX-09-G00000-00", 13: "FM-X"}
            return [dict(id=i, ref_old_id="", default_code=dc[i], name=f"P{i}") for i in ids]
        raise AssertionError(model)


def run():
    ok = 0
    rows = asyncio.run(fetch_outstanding_po_lines(RPC(), 2026))
    d = RPC.domains[0]
    assert ["location_dest_id.usage", "=", "internal"] in d; ok += 1
    assert ["purchase_line_id.order_id.date_order", ">=", "2026-01-01 00:00:00"] in d; ok += 1
    by = {r["po"]: r for r in rows}
    assert "PO100" not in by, "Ulthera: มีแต่ใบคืนของ → ไม่ใช่ค้างรับ"; ok += 1
    assert by["PO101"]["is_junk"] and by["PO101"]["qty"] == 0; ok += 1            # รับครบแล้ว ใบรับค้าง = ขยะ
    assert by["PO102"]["is_service"] and by["PO102"]["is_ex"]; ok += 1            # OSX = ค่าบริการ
    assert by["PO103"]["qty"] == 60 and not by["PO103"]["is_junk"]; ok += 1     # min(40+20, 270-210)
    kept, hidden = filter_ex(rows)
    assert [r["po"] for r in kept] == ["PO103"] and hidden == 1 and count_junk(rows) == 1; ok += 1
    kept, hidden = filter_ex(rows, include_ex=True)
    assert sorted(r["po"] for r in kept) == ["PO102", "PO103"] and hidden == 0, "ติ๊กรวม = เห็นบริการ แต่ขยะยังตัด"; ok += 1
    print(f"test_po_dates_moves: ผ่าน {ok}/8")


if __name__ == "__main__":
    run()
