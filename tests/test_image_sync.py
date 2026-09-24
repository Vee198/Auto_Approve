"""
tests/test_image_sync.py — รูปสินค้าจาก Odoo → dp + ชื่อเต็มจาก display_name (23/09/2026)
เจ้าของ: "ชื่อมันยังไม่ขึ้นเลย ต้องขึ้นเป็น Needle Microfine (Size: 33G, Length: 4 mm)" · "ใน odoo มันมีรูปด้วย เอามาใส่ได้ไหม"
ตรวจ: full_product_name ตัด [รหัส] นำหน้าออกจาก display_name · สินค้ามีรูปเอง → /web/image ของ product · ไม่มี → รูปแนบใบรับของล่าสุด
· จับคู่ไม่ได้/ไม่มีรูปเลย → ไม่ส่ง + จำใน skip · จำกัด max_per_run · รูปใหญ่เกิน/ไม่ใช่รูป = ไม่ส่ง · POST แบ่งก้อน · ห้ามอ่านฟิลด์ image_* ตรงๆ
รัน: python tests\\test_image_sync.py   (FakeRPC ล้วน ไม่แตะ Odoo/dp)
"""
import asyncio, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import odoo.image_sync as I
from odoo.master_sync import full_product_name

PNG = "data:image/png;base64," + "A" * 200


class FakeRPC:
    def __init__(self, products, with_img=(), moves=None, atts=None, img_fail=False):
        self.products = products            # [{id, ref_old_id, default_code}]
        self.with_img = set(with_img)
        self.moves = moves or {}            # product_id → [(picking_id, name)]
        self.atts = atts or {}              # picking_id → [att_id]
        self.img_fail = img_fail
        self.fetched: list[str] = []
        self.fields_asked: list[list] = []

    async def search_read(self, model, domain, fields, limit=1000, order=None):
        self.fields_asked.append(list(fields))
        if model == "product.product":
            fld, _op, val = domain[0]
            if fld == "id":                 # คำถาม "ตัวไหนมีรูปเอง"
                assert domain[1] == ["image_1920", "!=", False], domain
                return [{"id": i} for i in val if i in self.with_img]
            return [p for p in self.products if (p.get(fld) or "") in val]
        if model == "stock.move":
            pid = domain[0][2]
            return [{"picking_id": [pk, nm]} for pk, nm in self.moves.get(pid, [])]
        if model == "ir.attachment":
            pk = domain[1][2]
            return [{"id": a, "mimetype": "image/jpeg"} for a in self.atts.get(pk, [])][:limit]
        return []

    async def fetch_image(self, url):
        self.fetched.append(url)
        if self.img_fail:
            return {"__error": "HTTP 404"}
        if "huge" in url:
            return {"data": "data:image/png;base64," + "A" * (I.MAX_DATAURL + 10)}
        return {"data": PNG, "ct": "image/png", "size": 150}


PRODUCTS = [{"id": 11, "ref_old_id": "C1", "default_code": "I1"}, {"id": 12, "ref_old_id": "C2", "default_code": "I2"},
            {"id": 13, "ref_old_id": "", "default_code": "I3"}]
ROWS = [{"code": "C1", "inv_id": "I1"}, {"code": "C2", "inv_id": "I2"}, {"code": "C3", "inv_id": "I3"}, {"code": "GHOST", "inv_id": "G"}]


def main():
    ok = 0
    # 1) ชื่อเต็ม
    assert full_product_name({"name": "Needle Microfine", "display_name": "[IN000001955] [FM2-80-F02001-04] Needle Microfine (Size: 33G, Length: 4 mm)"}) == "Needle Microfine (Size: 33G, Length: 4 mm)"
    assert full_product_name({"name": "Needle Microfine", "display_name": "[IN000001955] Needle Microfine"}) == "Needle Microfine"
    assert full_product_name({"name": "Plain", "display_name": ""}) == "Plain"
    assert full_product_name({"name": "Plain Long Name", "display_name": "[X] Pl"}) == "Plain Long Name"   # display_name แปลกสั้นกว่า → ไม่เชื่อ
    assert full_product_name({"name": "Serum (Volume: 3 ml)", "display_name": False}) == "Serum (Volume: 3 ml)"
    ok += 1; print("  ✓ full_product_name: ตัด [รหัส] นำหน้า เหลือชื่อ + variant")

    # 2) มีรูปเอง (C1) · ไม่มีรูปเอง แต่มีใบรับของแนบรูป (C2 ผ่าน inv_id? ไม่ — C2 เจอด้วย ref_old_id) · C3 เจอด้วย default_code ไม่มีรูปเลย · GHOST จับคู่ไม่ได้
    rpc = FakeRPC(PRODUCTS, with_img={11}, moves={12: [(501, "REC/EKW-WHS-2509-0103"), (500, "REC-old")]}, atts={501: [9001, 9002]})
    got = asyncio.run(I.fetch_images(rpc, 1, ROWS, receipts=True, limit=150, skip={}, co="SLC"))
    codes = {r["code"]: r for r in got["rows"]}
    assert set(codes) == {"C1", "C2"} and codes["C1"]["src"] == "product" and codes["C2"]["src"] == "receipt REC/EKW-WHS-2509-0103", got
    assert codes["C1"]["image"] == PNG and codes["C2"]["inv_id"] == "I2"
    assert got["no_image"] == ["C3"] and got["unmatched"] == ["GHOST"], got
    assert any("model=product.product&id=11&field=image_1024" in u for u in rpc.fetched), rpc.fetched
    assert any("model=ir.attachment&id=9001" in u for u in rpc.fetched), rpc.fetched            # รูปแรก (id น้อยสุด) ของใบล่าสุด
    assert not any("image_1920" in f or "image_1024" in f or "image_128" in f for f in rpc.fields_asked), rpc.fields_asked   # ห้ามอ่าน base64 ผ่าน read
    ok += 1; print("  ✓ สินค้ามีรูปเอง → product · ไม่มี → รูปแนบใบรับของล่าสุด · ไม่มีเลย/จับคู่ไม่ได้ → รายงานแยก")

    # 3) receipts=False → C2 ไม่ได้รูป
    rpc = FakeRPC(PRODUCTS, with_img={11}, moves={12: [(501, "REC")]}, atts={501: [9001]})
    got = asyncio.run(I.fetch_images(rpc, 1, ROWS, receipts=False, skip={}, co="SLC"))
    assert [r["code"] for r in got["rows"]] == ["C1"] and "C2" in got["no_image"]
    ok += 1; print("  ✓ ปิด receipts → ไม่ไปหารูปในใบรับของ")

    # 4) limit + skip: ข้ามรหัสที่เคยหาไม่เจอใน 30 วัน · จำกัดจำนวนต่อรอบ
    rpc = FakeRPC(PRODUCTS, with_img={11, 12})
    skip = {"SLC": {"C1": time.time() - 3600, "C3": time.time() - 40 * 86400}}   # C1 เพิ่งข้าม · C3 เกิน 30 วันแล้ว → ลองใหม่
    got = asyncio.run(I.fetch_images(rpc, 1, ROWS, limit=2, skip=skip, co="SLC"))
    assert [r["code"] for r in got["rows"]] == ["C2"] and got["no_image"] == ["C3"], got     # todo = [C2, C3] (ข้าม C1 · limit 2 ตัด GHOST)
    ok += 1; print("  ✓ ข้ามรหัสที่เคยหาไม่เจอ · จำกัดต่อรอบ")

    # 5) รูปใหญ่เกิน / โหลดล้ม → ไม่ส่ง ไม่ล้ม
    rpc = FakeRPC(PRODUCTS, with_img={11}, img_fail=True)
    got = asyncio.run(I.fetch_images(rpc, 1, ROWS[:1], skip={}, co="SLC"))
    assert not got["rows"] and got["no_image"] == ["C1"]
    ok += 1; print("  ✓ ดึงรูปล้ม → นับเป็นไม่มีรูป ไม่โยน error")

    # 6) push_images แบ่งก้อนตาม CHUNK และรวมผล · sync_images ครบรอบ (dp ปลอม)
    calls = []
    class FakeCl:
        url = "http://dp"; mode = "key"
        def get(self, path, timeout=60):
            calls.append(("GET", path))
            co = path.split("company=")[1]
            return {"rows": ROWS if co == "SLC" else []}
        def post(self, path, body, timeout=90):
            calls.append(("POST", path, body["company"], len(body["rows"]), body["final"]))
            return {"rows": len(body["rows"]), "written": len(body["rows"]) * 2, "skipped": 0, "unknown": 0}
    I._client = lambda cfg: FakeCl()
    I.SKIP_FILE = Path(tempfile.mkdtemp()) / "skip.json"
    I.CHUNK = 1
    rpc = FakeRPC(PRODUCTS, with_img={11, 12})
    res = asyncio.run(I.sync_images(rpc, {"dp": {"url": "http://dp"}}, "test", icfg={"companies": [1, 9], "max_per_run": 10, "receipts": False}))
    posts = [c for c in calls if c[0] == "POST"]
    assert len(posts) == 2 and posts[-1][4] is True and posts[0][4] is False, posts          # 2 รูป → 2 ก้อน · final เฉพาะก้อนสุดท้าย
    assert res["companies"]["SLC"]["fetched"] == 2 and res["companies"]["SLC"]["written"] == 4 and res["companies"]["Lumie"]["missing"] == 0, res
    assert ("GET", "/api/import/sku-images/missing?company=SLC") in calls and not any("Claire" in str(c) for c in calls)
    saved = I._load_skip()
    assert set(saved["SLC"]) == {"C3", "GHOST"}, saved                                       # จำเฉพาะที่ไม่ได้รูป
    ok += 1; print("  ✓ sync_images: ถาม dp → ดึง → POST แบ่งก้อน → จำ skip เฉพาะที่ไม่ได้รูป")
    print(f"test_image_sync: {ok}/6 ผ่าน")


if __name__ == "__main__":
    main()
