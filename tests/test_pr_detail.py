"""
tests/test_pr_detail.py — "รายละเอียดใบ PR" จากคิว dp → หัวใบ/บรรทัดใน Odoo (23/09/2026)
เจ้าของ: "ขอเพิ่ม Detail ตอนเปิด PR: Date = Today · Urgency = High · Impact = High · Target date = Today + LT (ปรับได้) ·
          Delivery Location = EKW-WHS · Note 'สินค้าเร่งด่วนพิเศษ' + ระบุ target date"
dp ส่งมากับแถวคิว: urgency · impact · target_date · location · pr_note (คอลัมน์ใหม่ใน pr_queue) — บอทต้องเอาไปใส่ตามนั้น
ตรวจ: urgency/impact จากคิวชนะใบล่าสุด + แปลงผ่าน selection จริง (key/ป้าย) · ค่าที่ selection ไม่มี = ไม่ใส่ · target_date → date_required รายบรรทัด
· location ตามชื่อ (complete_name แล้ว name) ชนะ config/ใบล่าสุด · ชื่อไม่เจอ = ถอยทางเดิม + เตือน · Note + Target date ลง description
· แถวเก่าไม่มีค่า = พฤติกรรมเดิมทุกอย่าง · วันที่ผิดรูปแบบ = ไม่ใส่ · ผลลัพธ์มีบรรทัด detail
รัน: python tests\\test_pr_detail.py   (FakeRPC ล้วน ไม่แตะ Odoo)
"""
import asyncio, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import odoo.pr_create as P
from tests.test_pr_create import FakeRPC, LINE_FIELD, QUEUE
from tests.test_pr_location import LocRPC, LOCS, lines_of

SEL = [["low", "Low"], ["medium", "Medium"], ["high", "High"]]


class DetailRPC(LocRPC):
    """LocRPC + urgency/impact มี selection จริง (แบบที่ fields_get ส่งกลับเมื่อขอ attribute 'selection') + ค้น stock.location ด้วย name ได้"""
    def __init__(self, sel=SEL, **kw):
        super().__init__(**kw)
        self.extra_pr_fields = {"urgency": {"type": "selection", "string": "Urgency", "selection": sel},
                                "impact": {"type": "selection", "string": "Impact", "selection": sel}}

    async def call(self, model, method, args=None, kwargs=None):
        if method == "fields_get" and model == P.LINE_MODEL:      # บรรทัดจริงของ SLC มี date_required (Request Date) — เพิ่มให้เหมือนระบบจริง
            base = await super().call(model, method, args, kwargs)
            return {**base, "date_required": {"type": "date", "string": "Request Date", "required": False, "readonly": False}}
        if method == "search_read" and model == "stock.location":
            domain = args[0]; self.domains.append((model, domain))
            fld, _op, want = domain[0]
            if fld == "complete_name":
                return [{"id": i, "complete_name": n} for i, n in LOCS.items() if n == want]
            if fld == "name":          # ชื่อสั้น = ส่วนท้ายของ complete_name
                return [{"id": i, "complete_name": n} for i, n in LOCS.items() if n.split("/")[-1] == want]
            return []
        return await super().call(model, method, args, kwargs)


def with_detail(rows, **d):
    return [{**r, **d} for r in rows]


def main():
    rows = [r for r in QUEUE if r["id"] in (1, 2)]
    ok = 0

    # 1) ครบชุดจาก dp: urgency/impact high (ชนะ medium จากใบล่าสุด) · target → date_required ทุกบรรทัด · location EKW-WHS จากคิว · note+target ใน description
    rpc = DetailRPC()
    res = asyncio.run(P.create_pr(rpc, 1, with_detail(rows, urgency="high", impact="high", target_date="2026-10-14",
                                                        location="EKW-WHS", pr_note="สินค้าเร่งด่วนพิเศษ — ต้องการของภายใน 14 ต.ค. 69 (2026-10-14)"),
                                  {"pr_queue": {"location": {"SLC": "EKW-CNI"}}}, dry_run=False, submit=True))
    assert res["ok"] and res["submitted"], res
    hdr = rpc.created[-1]
    assert hdr["urgency"] == "high" and hdr["impact"] == "high", hdr
    assert all(l["date_required"] == "2026-10-14" for l in lines_of(rpc)), lines_of(rpc)
    assert all(l["location_id"] == [(6, 0, [2348])] for l in lines_of(rpc)), lines_of(rpc)          # คิวชนะ config (EKW-CNI)
    assert "จากคิว dp" in res["location"] and "EKW-WHS" in res["location"], res["location"]
    assert hdr["description"].startswith("สินค้าเร่งด่วนพิเศษ") and "2026-10-14" in hdr["description"] and "Demand Planning" in hdr["description"], hdr["description"]
    assert hdr["description"].count("2026-10-14") == 1, hdr["description"]                           # dp ใส่วันที่ใน Note แล้ว → ไม่ซ้ำ
    assert "Urgency high" in res["detail"] and "Target date 2026-10-14" in res["detail"] and "Note:" in res["detail"], res["detail"]
    ok += 1; print("  ✓ ครบชุดจาก dp → หัวใบ/บรรทัด/description ตรงที่กรอก · คิวชนะ config")

    # 2) selection เป็นป้ายคนละแบบ (key ตัวใหญ่) → แปลงผ่านป้ายได้ · ค่าที่ไม่มีใน selection → ไม่ใส่ (ใช้ค่าจากใบล่าสุด)
    rpc = DetailRPC(sel=[["0", "Low"], ["1", "Medium"], ["2", "High"]])
    asyncio.run(P.create_pr(rpc, 1, with_detail(rows, urgency="high", impact="urgent"), {}, dry_run=False, submit=False))
    hdr = rpc.created[-1]
    assert hdr["urgency"] == "2" and hdr["impact"] == "medium", hdr        # impact "urgent" ไม่มี → ค่าจากใบล่าสุด (medium)
    ok += 1; print("  ✓ แปลงค่าผ่าน selection จริง · ค่าที่ไม่มีให้เลือกไม่ถูกยัด")

    # 3) fields_get ไม่ส่ง selection (รุ่นเก่า/FakeRPC เดิม) → ใช้ key ที่ dp ส่งตรงๆ
    rpc = LocRPC()
    asyncio.run(P.create_pr(rpc, 1, with_detail(rows, urgency="low"), {}, dry_run=False, submit=False))
    assert rpc.created[-1]["urgency"] == "low", rpc.created[-1]
    ok += 1; print("  ✓ ไม่มี selection ใน fields_get → ใช้ key ตรงๆ")

    # 4) location ชื่อสั้น (name) — ค้น complete_name ไม่เจอ แล้วเจอด้วย name
    rpc = DetailRPC()
    res = asyncio.run(P.create_pr(rpc, 9, with_detail(rows, location="Stock"), {}, dry_run=False, submit=False))
    assert all(l["location_id"] == [(6, 0, [4639])] for l in lines_of(rpc)), lines_of(rpc)
    assert "Lumie/Stock" in res["location"] and "จากคิว dp" in res["location"], res["location"]
    ok += 1; print("  ✓ ค้นคลังด้วย name เมื่อ complete_name ไม่เจอ")

    # 5) ชื่อคลังที่กรอกไม่มีจริง → ถอยไปใบล่าสุด (EKW-WHS) + เตือนชื่อที่ไม่พบ
    rpc = DetailRPC()
    res = asyncio.run(P.create_pr(rpc, 1, with_detail(rows, location="NO-SUCH-WHS"), {}, dry_run=False, submit=False))
    assert all(l["location_id"] == [(6, 0, [2348])] for l in lines_of(rpc)), lines_of(rpc)
    assert "ไม่พบคลังชื่อ" in res["location"] and "NO-SUCH-WHS" in res["location"] and "ใบล่าสุด" in res["location"], res["location"]
    ok += 1; print("  ✓ ชื่อคลังไม่เจอ → ถอยทางเดิม + เตือน")

    # 6) target_date ต่างกันรายแถว → บรรทัดใช้ของตัวเอง · แถวที่ไม่มี = วันนี้ · description บอกช่วง
    rpc = DetailRPC()
    r2 = [{**rows[0], "target_date": "2026-10-01"}, {**rows[1], "target_date": None}]
    res = asyncio.run(P.create_pr(rpc, 1, r2, {}, dry_run=False, submit=False))
    ls = lines_of(rpc)
    today = P.datetime.now(P.TH_TZ).strftime("%Y-%m-%d")
    assert ls[0]["date_required"] == "2026-10-01" and ls[1]["date_required"] == today, ls
    assert "Target date: 2026-10-01" in rpc.created[-1]["description"], rpc.created[-1]["description"]
    ok += 1; print("  ✓ target date รายบรรทัด · ไม่มี = วันนี้")

    # 7) วันที่ผิดรูปแบบ → ไม่ใส่ (ใช้วันนี้) ไม่ล้ม
    rpc = DetailRPC()
    asyncio.run(P.create_pr(rpc, 1, with_detail(rows, target_date="14/10/2026"), {}, dry_run=False, submit=False))
    assert all(l["date_required"] == today for l in lines_of(rpc)), lines_of(rpc)
    ok += 1; print("  ✓ วันที่ผิดรูปแบบ → ไม่เดา ใช้วันนี้")

    # 8) แถวเก่า (ไม่มีคอลัมน์ใหม่เลย) → พฤติกรรมเดิม: urgency/impact จากใบล่าสุด · description เดิม · detail ว่าง
    rpc = DetailRPC()
    res = asyncio.run(P.create_pr(rpc, 1, rows, {}, dry_run=False, submit=False))
    hdr = rpc.created[-1]
    assert hdr["urgency"] == "medium" and hdr["description"].startswith("จาก Demand Planning Dashboard") and res["detail"] == "", (hdr, res["detail"])
    ok += 1; print("  ✓ แถวเก่าไม่มีรายละเอียด → เหมือนเดิมทุกอย่าง")

    # 9) dry-run ก็เห็น detail/location เหมือนกัน และไม่เขียนอะไร
    rpc = DetailRPC()
    res = asyncio.run(P.create_pr(rpc, 1, with_detail(rows, urgency="high", impact="high", target_date="2026-10-14", location="EKW-WHS"), {}, dry_run=True))
    assert res["ok"] and res["dry_run"] and not rpc.created and "Urgency high" in res["detail"] and "จากคิว dp" in res["location"], res
    ok += 1; print("  ✓ dry-run แสดง detail โดยไม่เขียน")

    # 10) FakeRPC เดิม (ไม่มี urgency/impact/location_id ในโครงสร้าง) + คิวส่งครบ → ไม่ยัดฟิลด์ที่ไม่มี · ไม่ล้ม
    rpc = FakeRPC()
    res = asyncio.run(P.create_pr(rpc, 1, with_detail(rows, urgency="high", impact="high", target_date="2026-10-14", location="EKW-WHS", pr_note="x"), {}, dry_run=False, submit=True))
    hdr = rpc.created[-1]
    assert res["ok"] and "urgency" not in hdr and "impact" not in hdr and all("location_id" not in l[2] for l in hdr[LINE_FIELD]), hdr
    assert hdr["description"].startswith("x") and "ไม่มี/ไม่มีค่านี้" in res["detail"], (hdr["description"], res["detail"])
    ok += 1; print("  ✓ โครงสร้างไม่มีฟิลด์ → ไม่เดา ไม่ยัด")

    print(f"test_pr_detail: {ok}/10 ผ่าน")


if __name__ == "__main__":
    main()
