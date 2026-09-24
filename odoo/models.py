from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Line:
    product: str
    qty: float
    uom: str = ""
    price_unit: float | None = None
    subtotal: float | None = None
    remark: str = ""


@dataclass
class PendingDoc:
    kind: str                 # "PO" | "PR" | "SO"
    model: str                # purchase.order | purchase.request | sale.order
    id: int
    name: str
    state: str
    state_label: str
    company: str = ""         # ชื่อบริษัท
    company_id: int = 0
    partner: str = ""         # PO: vendor / PR: ผู้ขอ / SO: ลูกค้า
    department: str = ""
    amount: float | None = None   # PO/SO เท่านั้น (PR ไม่มีราคาในระบบ)
    created_at: str = ""      # เวลาสร้างเอกสารใน Odoo (เวลาไทย ISO) — ใช้คำนวณ lead time
    requested_at: str = ""    # เวลาที่ activity ถูกส่งถึงคุณ (= เริ่มรอคุณ) ถ้ามี
    date: str = ""
    owner: str = ""           # PO: buyer / PR: requester employee / SO: พนักงานขาย
    notes: str = ""
    url: str = ""
    steps: list[str] = field(default_factory=list)   # RPC method(s) ที่จะถูกเรียกตามลำดับ
    ready: bool = True        # ผ่านเงื่อนไข state + flag → กด approve ได้
    can_reject: bool = False  # กดตีกลับได้ไหม (เงื่อนไขเดียวกับปุ่ม Reject ในฟอร์ม Odoo — ดู odoo/executor.py)
    has_activity: bool = False  # มี activity ถึงคุณบน record นี้
    reason: str = ""          # ทำไมถึง ready=False
    flags: list[str] = field(default_factory=list)
    lines: list[Line] = field(default_factory=list)
    thread: dict | None = None   # {asked: {date,text}, answered: {date,by,text}, replies} จาก chatter

    def to_dict(self) -> dict:
        return asdict(self)
