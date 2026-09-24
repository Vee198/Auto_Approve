"""
tests/test_pr_location.py — Delivery Location บนบรรทัด PR (22/09/2026 ค่ำ)
บทเรียน PR2609-0248/0250/0251: บรรทัดเข้าใบครบ แต่ action_send_request ตอบ "Atleast one product line have to be define!"
เพราะปุ่มนับเฉพาะบรรทัดที่มี `location_id` (Delivery Location · many2many stock.location · ไม่ required ใน fields_get/ฟอร์ม)
พิสูจน์กับใบจริง: เติม EKW-WHS ให้บรรทัดของ PR2609-0251 แล้วกดซ้ำ → department_approve
ตรวจ: เติม location ทุกบรรทัดจากใบล่าสุดของบริษัท · whs=TLH เลือก location ขึ้นต้น TLH · config override · fallback คลังบริษัท
· หาไม่เจอ = สร้างได้แต่บอกในผล · urgency/impact/priority จากใบล่าสุด · บรรทัดที่สร้างตรง (_verify_lines) ก็มี location
รัน: python tests\\test_pr_location.py   (FakeRPC ล้วน ไม่แตะ Odoo)
"""
import asyncio, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import odoo.pr_create as P
from tests.test_pr_create import FakeRPC, LINE_FIELDS, LINE_FIELD, QUEUE

LOCS = {2348: "EKW-WHS", 2350: "TLH-HOS", 2351: "EKW-CNI", 4639: "Lumie/Stock"}


class LocRPC(FakeRPC):
    def __init__(self, recent=None, prs=None, warehouse=None, **kw):
        super().__init__(**kw)
        self.recent = recent if recent is not None else [{"id": 1, "location_id": [2348]}, {"id": 2, "location_id": [2348]}, {"id": 3, "location_id": [2350]}]
        self.prs = prs if prs is not None else [{"urgency": "medium", "impact": "medium", "priority": "moderate"}, {"urgency": "high", "impact": "medium", "priority": "moderate"}]
        self.warehouse = warehouse
        self.extra_pr_fields = {"urgency": {"type": "selection", "string": "Urgency"}, "impact": {"type": "selection", "string": "Impact"}}
        self.domains = []

    async def call(self, model, method, args=None, kwargs=None):
        if method == "fields_get" and model == P.LINE_MODEL:
            self.calls.append((model, method))
            return {**LINE_FIELDS, "location_id": {"type": "many2many", "relation": "stock.location", "string": "Delivery Location", "required": False, "readonly": False}}
        if method == "search_read":
            domain = args[0]; self.domains.append((model, domain))
            if model == P.LINE_MODEL:
                return list(self.recent)
            if model == P.PR_MODEL:
                return list(self.prs)
            if model == "stock.location":
                want = domain[0][2]
                return [{"id": i, "complete_name": n} for i, n in LOCS.items() if n == want]
            if model == "stock.warehouse":
                return [self.warehouse] if self.warehouse else []
        return await super().call(model, method, args, kwargs)

    async def read(self, model, ids, fields):
        if model == "stock.location":
            return [{"id": i, "complete_name": LOCS.get(i, "?")} for i in ids]
        return await super().read(model, ids, fields)


def lines_of(rpc):
    return [l[2] for l in rpc.created[-1][LINE_FIELD]]


def main():
    rows = [r for r in QUEUE if r["id"] in (1, 2)]
    # 1) ปกติ: EKW-WHS ใช้บ่อยสุด → ทุกบรรทัดมี location (many2many → (6,0,[id])) + หัวใบได้ urgency/impact จากใบล่าสุด
    rpc = LocRPC()
    res = asyncio.run(P.create_pr(rpc, 1, rows, {}, dry_run=False, submit=True))
    assert res["ok"] and res["submitted"], res
    ls = lines_of(rpc)
    assert len(ls) == 2 and all(l["location_id"] == [(6, 0, [2348])] for l in ls), ls
    assert "EKW-WHS" in res["location"] and "ใบล่าสุด" in res["location"], res["location"]
    hdr = rpc.created[-1]
    assert hdr.get("urgency") == "medium" and hdr.get("impact") == "medium" and "priority" not in hdr, hdr   # priority ไม่มีใน pr_fields → ไม่เติม
    # 2) dp ส่ง whs=TLH → เลือก location ที่ขึ้นต้น TLH ในใบล่าสุด
    rpc = LocRPC()
    asyncio.run(P.create_pr(rpc, 1, [{**r, "whs": "TLH"} for r in rows], {}, dry_run=False, submit=False))
    assert all(l["location_id"] == [(6, 0, [2350])] for l in lines_of(rpc)), lines_of(rpc)
    # 3) config override ชนะ (ระบุด้วยชื่อ dp หรือ id บริษัท)
    rpc = LocRPC()
    res = asyncio.run(P.create_pr(rpc, 1, rows, {"pr_queue": {"location": {"SLC": "EKW-CNI"}}}, dry_run=False, submit=False))
    assert all(l["location_id"] == [(6, 0, [2351])] for l in lines_of(rpc)) and "config" in res["location"], (lines_of(rpc), res["location"])
    # 4) ไม่มีใบเก่า → คลังของบริษัท (stock.warehouse.lot_stock_id)
    rpc = LocRPC(recent=[], warehouse={"id": 9, "name": "Lumie", "lot_stock_id": [4639, "Lumie/Stock"]})
    res = asyncio.run(P.create_pr(rpc, 9, rows, {}, dry_run=False, submit=False))
    assert all(l["location_id"] == [(6, 0, [4639])] for l in lines_of(rpc)) and "stock.warehouse" in res["location"], res["location"]
    # 5) หาไม่เจอเลย → ยังสร้าง แต่ผลบอกชัดว่าไม่มี Delivery Location (dry-run ก็บอก)
    rpc = LocRPC(recent=[], prs=[])
    res = asyncio.run(P.create_pr(rpc, 1, rows, {}, dry_run=True))
    assert res["ok"] and "ไม่มี Delivery Location" in res["location"], res
    assert all("location_id" not in l for l in res["vals"][LINE_FIELD]) if isinstance(res["vals"].get(LINE_FIELD), list) else True
    # 6) ส่งขออนุมัติล้มด้วย "product line" → ข้อความชี้ไปที่ Delivery Location พร้อมวิธีแก้ใน Odoo
    rpc = LocRPC(recent=[], prs=[]); rpc.submit_raises = True
    orig = rpc.button
    async def btn(model, method, rec_id, company_id=None):
        rpc.buttons.append((model, method, rec_id)); raise P.OdooError("purchase.request.action_send_request: Atleast one product line have to be define!")
    rpc.button = btn
    res = asyncio.run(P.create_pr(rpc, 1, rows, {}, dry_run=False, submit=True))
    assert res["ok"] and not res["submitted"] and "Delivery Location" in res["submit_detail"] and "Prepared By" in res["submit_detail"], res["submit_detail"]
    # 7) หา location ล้ม (RPC error) → ไม่ทำให้การเปิดใบล้ม
    class Boom(LocRPC):
        async def call(self, model, method, args=None, kwargs=None):
            if method == "search_read" and model == P.LINE_MODEL:
                raise P.OdooError("simulated")
            return await super().call(model, method, args, kwargs)
    rpc = Boom(recent=[], warehouse=None)
    res = asyncio.run(P.create_pr(rpc, 1, rows, {}, dry_run=False, submit=False))
    assert res["ok"] and "simulated" in res["location"], res["location"]
    # 8) FakeRPC เดิม (ไม่มี location_id บนบรรทัด) → ไม่แตะอะไร ไม่เรียกหา location
    rpc = FakeRPC()
    res = asyncio.run(P.create_pr(rpc, 1, rows, {}, dry_run=False, submit=True))
    assert res["ok"] and res["submitted"] and res["location"] == "" and all("location_id" not in l[2] for l in rpc.created[-1][LINE_FIELD])
    print("test_pr_location: 8/8 ผ่าน")


if __name__ == "__main__":
    main()
