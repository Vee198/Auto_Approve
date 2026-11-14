"""
FIFO Analysis (FEFO) — 4/11/2026 รอบ 9
รัน: python tests\\test_fefo.py  [dashboard.html]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from odoo.fefo import analyze  # noqa: E402
from odoo.combined_mail import fefo_html  # noqa: E402

P, P2, TIP = [1, "Botox"], [2, "Gel"], [3, "Ulthera Tip"]
L, L2 = [10, "SKV/Stock"], [11, "EKW-CNI"]
LOTS = {100: {"name": "OLD", "expiration_date": "2026-12-01 00:00:00"}, 101: {"name": "NEW", "expiration_date": "2027-06-01 00:00:00"},
        102: {"name": "EXPIRED", "expiration_date": "2026-05-01 00:00:00"}, 103: {"name": "G1", "expiration_date": "2027-01-01 00:00:00"},
        104: {"name": "T1", "expiration_date": "2027-01-01 00:00:00"}, 105: {"name": "T0", "expiration_date": "2026-11-20 00:00:00"},
        106: {"name": "NOEXP", "expiration_date": False}}
PRODS = {1: {"default_code": "FGP-1", "name": "Botox"}, 2: {"default_code": "FGC-1", "name": "Gel"}, 3: {"default_code": "FM2-1", "name": "Ulthera Tip"}}
QUANTS = [  # ของที่ยังค้างอยู่ตอนนี้
    {"product_id": P, "lot_id": [100, "OLD"], "location_id": L, "quantity": 5, "in_date": "2026-08-01 00:00:00"},
    {"product_id": P, "lot_id": [102, "EXPIRED"], "location_id": L, "quantity": 2, "in_date": "2026-01-01 00:00:00"},
    {"product_id": P, "lot_id": [100, "OLD"], "location_id": L2, "quantity": 1, "in_date": "2026-10-20 00:00:00"},   # มาถึงหลังหยิบ
    {"product_id": TIP, "lot_id": [105, "T0"], "location_id": L, "quantity": 1, "in_date": "2026-01-01 00:00:00"}]


def ml(pid, lot, loc, date, dest=[99, "Customers"], qty=1):
    return {"product_id": pid, "lot_id": lot, "location_id": loc, "location_dest_id": dest, "date": date, "qty_done": qty, "reference": "OUT/1"}


LINES = [ml(P, [101, "NEW"], L, "2026-10-01 03:00:00"),        # ผิด: OLD (12/2026) อยู่ที่ SKV แล้ว
         ml(P, [100, "OLD"], L, "2026-10-02 03:00:00"),        # ถูก
         ml(P, [101, "NEW"], L, "2026-04-01 03:00:00"),        # ผิด: EXPIRED (5/2026) ตอนนั้นยังไม่หมด อยู่ตั้งแต่ ม.ค. → lot เก่าหมดอายุคาที่
         ml(P, [101, "NEW"], L2, "2026-10-01 03:00:00"),       # ถูก: OLD มาถึง L2 หลังหยิบ
         ml(P2, [103, "G1"], L, "2026-10-01 03:00:00"),        # ถูก: ไม่มี lot อื่น
         ml(TIP, [104, "T1"], L, "2026-10-01 03:00:00"),       # ไม่นับ: TIP
         ml(P, [106, "NOEXP"], L, "2026-10-01 03:00:00"),      # ไม่นับ: ไม่มีวันหมดอายุ
         ml(P, [101, "NEW"], L, "2026-10-01 03:00:00", dest=L),
         ml(P, [101, "NEW"], L, "2026-09-11 03:00:00", dest=[98, "Virtual Locations/Inventory adjustment"], qty=0)]   # ปรับยอดตรวจนับ


def run():
    ok = 0
    lines = [l for l in LINES if l["location_id"][0] != l["location_dest_id"][0]]
    f = analyze(lines, QUANTS, LOTS, PRODS, 90, lambda n: "warehouse" if n == "EKW-CNI" else "branch")
    assert f["n"] == 5 and f["wrong"] == 2 and f["rate"] == 60.0, (f["n"], f["wrong"], f["rate"]); ok += 1
    v = sorted(f["violations"], key=lambda r: r["date"])
    assert v[0]["older_lot"] == "EXPIRED" and v[0]["older_expired_now"] and v[1]["older_lot"] == "OLD" and v[1]["gap"] == 182, v; ok += 1
    assert f["expired_due"] == 1; ok += 1
    loc = {l["location"]: l for l in f["locs"]}
    assert loc["SKV/Stock"]["picks"] == 4 and loc["SKV/Stock"]["wrong"] == 2 and loc["EKW-CNI"]["rate"] == 100.0 and loc["EKW-CNI"]["kind"] == "warehouse"; ok += 1
    assert f["locs"][0]["location"] == "SKV/Stock"; ok += 1
    h = fefo_html(f)
    assert "picked correctly per FEFO: 60.0%" in h and "SKV/Stock" in h and "EKW-CNI" not in h; ok += 1
    assert "Could not read pick data from Odoo" in fefo_html({"error": "x", "days": 90}); ok += 1
    assert analyze([], [], {}, {}, 90)["rate"] is None; ok += 1
    # Virtual Location: ค่าเริ่มต้นไม่นับ · *_all รวม (Dashboard checkbox)
    assert f["n_all"] == 6 and f["wrong_all"] == 3 and f["rate_all"] == 50.0 and loc["SKV/Stock"]["picks_v"] == 1 and loc["SKV/Stock"]["wrong_v"] == 1; ok += 1
    assert sum(1 for x in f["violations"] if x["virtual"]) == 1 and "Moves to Virtual Locations" in h; ok += 1
    if len(sys.argv) > 1:
        import json
        Path(sys.argv[1]).write_text(json.dumps(f, default=str, ensure_ascii=False), encoding="utf-8")
    print(f"test_fefo: ผ่าน {ok}")


if __name__ == "__main__":
    run()
