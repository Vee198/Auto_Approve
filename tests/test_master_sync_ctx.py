"""
tests/test_master_sync_ctx.py — กันบั๊ก 21/09/2026: master_sync ทิ้ง rpc.company_ids ค้างที่บริษัทสุดท้าย
(ทำให้หน้ารอ Approve เห็นแค่ Lumie และ approve PR บริษัทอื่นแล้วโดน multi-company error)
รัน: python tests\\test_master_sync_ctx.py
"""
import asyncio, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import odoo.master_sync as m


class FakeRPC:
    def __init__(self):
        self.company_ids = [1, 2, 3, 4]

    async def search_read(self, model, *a, **k):
        if model == "res.company":
            return [{"id": 1, "name": "A"}, {"id": 4, "name": "L"}]
        raise RuntimeError("boom")


def main():
    r = FakeRPC()
    try:
        asyncio.run(m.fetch_company_master(r, 4, []))
    except RuntimeError:
        pass
    assert r.company_ids == [1, 2, 3, 4], f"พังกลางทางแล้วไม่คืนค่า: {r.company_ids}"

    seen = []
    async def ok(rpc, cid, months, progress, *a, **k):   # 20/10: รับ exclude_locations ที่เพิ่ม 6 ต.ค.
        seen.append(list(rpc.company_ids))
        return []
    orig = m._fetch_company_master
    m._fetch_company_master = ok
    try:
        asyncio.run(m.fetch_master(r))
    finally:
        m._fetch_company_master = orig
    assert seen == [[1], [4]], seen
    assert r.company_ids == [1, 2, 3, 4], f"ดึงครบแล้วไม่คืนค่า: {r.company_ids}"
    print("test_master_sync_ctx: 3/3 ผ่าน")


if __name__ == "__main__":
    main()
