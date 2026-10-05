"""
tests/test_asset_sync.py — เครื่องที่ Running ต่อสาขา (6 ต.ค. 2569)
  1. ขอเฉพาะ state = open (Running) · ของบริษัทนั้น · analytic_distribution → ชื่อ analytic ที่ % มากสุด → รหัสสาขา
  2. รุ่นเก่า (account_analytic_id) ก็อ่านได้ · ไม่มี [รหัส] → branch ว่าง
  3. rpc.company_ids คืนค่าเดิมเสมอ
รัน: python tests\\test_asset_sync.py
"""
import asyncio, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import odoo.asset_sync as a


class FakeRPC:
    def __init__(self, old=False):
        self.company_ids = [1, 9]; self.old = old; self.domains = []

    async def session_info(self):
        return {"user_companies": {"allowed_companies": {"1": {}, "9": {}}}}

    async def call(self, model, method, args, kw):
        assert (model, method) == ("account.asset", "fields_get")
        f = {"name": {}, "code": {}, "state": {}, "profile_id": {}, "company_id": {}, "date_start": {}}
        f["account_analytic_id" if self.old else "analytic_distribution"] = {}
        return f

    async def search_read(self, model, domain, fields, limit=1000, order=None):
        if model == "res.company":
            return [{"id": 1, "name": "Aesthetic Answer"}, {"id": 9, "name": "Lumie House"}]
        assert model == "account.asset" and self.company_ids in ([1], [9])
        self.domains.append(domain)
        if self.company_ids == [9]:
            return []
        an = "account_analytic_id" if self.old else "analytic_distribution"
        v1 = [5, "[1BK] One Bangkok"] if self.old else {"5": 100}
        v2 = [6, "Head Office"] if self.old else {"6": 30, "7": 70}
        return [{"id": 1, "name": "Ultraformer III MPT", "code": "MEC2409-0014", "state": "open", "profile_id": [1, "MEDICAL INSTRUMENT"], an: v1},
                {"id": 2, "name": "Ultraformer III MPT", "code": "", "state": "open", "profile_id": False, an: v2}]

    async def read(self, model, ids, fields):
        assert model == "account.analytic.account"
        names = {5: "[1BK] One Bangkok", 6: "Head Office", 7: "[CCW] Central Chaengwattana"}
        return [{"id": i, "display_name": names[i]} for i in ids]


def main():
    rpc = FakeRPC()
    d = asyncio.run(a.fetch_assets(rpc))
    s = d["companies"]["SLC"]
    assert ["state", "=", "open"] in rpc.domains[0] and ["company_id", "=", 1] in rpc.domains[0]
    assert s[0]["branch"] == "1BK" and s[0]["profile"] == "MEDICAL INSTRUMENT" and s[0]["code"] == "MEC2409-0014"
    assert s[1]["branch"] == "CCW" and s[1]["code"] == "ID2"          # % มากสุด (70) · ไม่มีรหัส asset → ID<id>
    assert d["companies"]["Lumie"] == [] and rpc.company_ids == [1, 9]
    o = asyncio.run(a.fetch_assets(FakeRPC(old=True)))["companies"]["SLC"]
    assert o[0]["branch"] == "1BK" and o[1]["branch"] == "" and o[1]["analytic"] == "Head Office"
    assert a.branch_of(" [s35] Sukhumvit 35") == "S35"
    print("OK test_asset_sync 6 ข้อ")


if __name__ == "__main__":
    main()
