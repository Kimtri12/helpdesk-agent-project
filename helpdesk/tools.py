"""Tool Contract và lớp thực thi Tool của harness.

Model chỉ nhìn thấy contract (tên, mô tả, tham số có kiểu, ví dụ). Mọi lời gọi đều đi
qua Toolbox.execute(): kiểm tên -> kiểm tham số -> kiểm quyền -> thực thi -> ghi trace/audit.
Tool luôn trả {"ok": True, ...} hoặc {"ok": False, "error", "hint"}; không ném exception.

Mức tác dụng phụ: 0 đọc cục bộ · 1 đọc ra mạng · 2 ghi, hoàn tác được · 3 ghi, không hoàn tác được.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from .audit import Tracer
from .config import Settings
from .guard import sanitize
from .rag import PolicyIndex
from .schemas import IntentClassification
from .shop import Shop, error
from .skills import SkillLibrary, load_script
from .store import read_json

# ------------------------------------------------------------------ tham số


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def _blank_to_none(cls, data: object) -> object:
        """Model hay điền "" hoặc "null" cho tham số không bắt buộc."""
        if isinstance(data, dict):
            return {k: v for k, v in data.items() if v not in ("", "null", None)}
        return data

    @field_validator("order_id", "phone", mode="before", check_fields=False)
    @classmethod
    def _normalize(cls, value: object, info) -> object:
        # Dùng lại bộ chuẩn hoá của schema tính năng 1 để định dạng thống nhất.
        norm = IntentClassification(intent="other", reason="-", **{info.field_name: value})
        return getattr(norm, info.field_name)


class LookupOrderArgs(_Args):
    order_id: str | None = Field(default=None, description="Mã đơn dạng SM + 5 chữ số, vd SM10234")
    phone: str | None = Field(default=None, description="Số điện thoại đặt hàng, 10 số bắt đầu bằng 0, vd 0909123456")

    @model_validator(mode="after")
    def _need_one(self) -> "LookupOrderArgs":
        if not self.order_id and not self.phone:
            raise ValueError("cần ít nhất order_id hoặc phone")
        return self


class CheckInventoryArgs(_Args):
    product: str = Field(min_length=2, description="Tên sản phẩm, vd 'iPhone 15', 'Galaxy S24', 'sạc 25W'")
    color: str | None = Field(default=None, description="Màu khách hỏi, vd 'đen', 'xanh'")
    storage: str | None = Field(default=None, description="Dung lượng, vd '128GB', '256GB'")


class CreateTicketArgs(_Args):
    phone: str = Field(description="Số điện thoại đặt hàng do chính khách cung cấp, vd 0909123456")
    category: Literal["warranty", "cancel_order", "delivery", "complaint", "other"] = Field(
        description="warranty: bảo hành, máy lỗi · cancel_order: huỷ đơn · delivery: sự cố giao hàng · "
        "complaint: khiếu nại · other: việc khác"
    )
    summary: str = Field(min_length=10, max_length=500, description="Tóm tắt việc cần nhân viên xử lý, 1 đến 2 câu")
    order_id: str | None = Field(default=None, description="Mã đơn liên quan, vd SM10234; bỏ trống nếu không có")


class SearchPolicyArgs(_Args):
    query: str = Field(min_length=3, description="Câu hỏi về chính sách, đủ ý, vd 'phí trả hàng khi đổi ý'")


class LoadSkillArgs(_Args):
    name: str = Field(description="Tên skill trong danh mục, vd 'doi-tra'")


class RequestReturnArgs(_Args):
    order_id: str = Field(description="Mã đơn khách muốn đổi trả, vd SM10250")
    phone: str = Field(description="Số điện thoại đặt hàng do chính khách cung cấp, vd 0909123456")
    reason: Literal["defect", "wrong_item", "change_mind", "user_damage"] = Field(
        description="defect: lỗi nhà sản xuất · wrong_item: giao sai, thiếu · change_mind: đổi ý · "
        "user_damage: hư do người dùng"
    )
    resolution: Literal["refund", "exchange"] = Field(description="refund: hoàn tiền · exchange: đổi máy")


# ------------------------------------------------------------------ contract


@dataclass(frozen=True)
class ToolSpec:
    name: str
    level: int
    args: type[BaseModel]
    description: str

    def schema(self) -> dict:
        params = self.args.model_json_schema()
        params.pop("title", None)
        for prop in params.get("properties", {}).values():
            prop.pop("title", None)
        return {"type": "function", "function": {
            "name": self.name, "description": self.description, "parameters": params}}


SPECS: dict[str, ToolSpec] = {s.name: s for s in [
    ToolSpec(
        "lookup_order", 0, LookupOrderArgs,
        "Tra cứu đơn hàng theo mã đơn và/hoặc số điện thoại đặt hàng. "
        "Dùng khi khách hỏi đơn đang ở đâu, đã thanh toán chưa, khi nào nhận. "
        "KHÔNG dùng để hỏi giá hay còn hàng: dùng check_inventory. "
        "Trả về trạng thái, sản phẩm, vận chuyển, ngày giao; tối đa 5 đơn mới nhất. "
        'Tác dụng phụ mức 0: chỉ đọc. Ví dụ: {"order_id": "SM10234"} hoặc {"phone": "0909123456"}.',
    ),
    ToolSpec(
        "check_inventory", 0, CheckInventoryArgs,
        "Tra tồn kho và giá một sản phẩm theo tên, lọc thêm theo màu và dung lượng. "
        "Dùng khi khách hỏi còn hàng không, giá bao nhiêu, có màu nào. "
        "KHÔNG dùng để tra đơn đã đặt: dùng lookup_order. "
        "Trả về tối đa 6 mẫu, số lượng ở từng cửa hàng, ngày về hàng nếu hết. "
        'Tác dụng phụ mức 0: chỉ đọc. Ví dụ: {"product": "iPhone 15", "color": "đen", "storage": "128GB"}.',
    ),
    ToolSpec(
        "search_policy", 0, SearchPolicyArgs,
        "Tìm trong tài liệu chính sách: đổi trả, hoàn tiền, bảo hành, giao hàng, thanh toán, trả góp, cửa hàng, thành viên. "
        "Dùng trước khi nói bất kỳ điều khoản, thời hạn hay mức phí nào; mỗi lần hỏi MỘT chủ đề. "
        "KHÔNG dùng để tra đơn hàng hay tồn kho. "
        "Trả về tối đa 3 đoạn, mỗi đoạn có id dạng doi_tra#2 để trích dẫn. "
        'Tác dụng phụ mức 0: chỉ đọc. Ví dụ: {"query": "trả góp 0% qua thẻ tín dụng"}.',
    ),
    ToolSpec(
        "create_ticket", 2, CreateTicketArgs,
        "Tạo ticket để nhân viên xử lý: bảo hành, huỷ đơn, sự cố giao hàng, khiếu nại. "
        "Dùng khi khách cần việc mà bạn không tự làm được và đã cho số điện thoại đặt hàng. "
        "Trả về ticket_id; nếu ticket cùng loại còn mở thì trả lại ticket cũ, không tạo trùng. "
        "Tác dụng phụ mức 2: GHI dữ liệu, hoàn tác được. "
        'Ví dụ: {"phone": "0909123456", "category": "warranty", "order_id": "SM10231", '
        '"summary": "iPhone 15 sạc không vào sau 2 tháng, khách muốn gửi bảo hành"}.',
    ),
    ToolSpec(
        "request_return", 3, RequestReturnArgs,
        "Đề xuất hoàn tiền hoặc đổi máy cho một đơn đã giao. Harness kiểm điều kiện, tính tiền rồi chờ NHÂN VIÊN DUYỆT. "
        "Dùng sau khi đã đọc skill doi-tra và đã tra đơn. "
        "KHÔNG dùng cho câu hỏi chính sách chung, bảo hành hay huỷ đơn. "
        "Trả về status = pending_approval kèm số tiền, hoặc lý do không đủ điều kiện. "
        "Tác dụng phụ mức 3: không hoàn tác được, bắt buộc người duyệt. "
        'Ví dụ: {"order_id": "SM10250", "phone": "0909123456", "reason": "defect", "resolution": "refund"}.',
    ),
    ToolSpec(
        "load_skill", 0, LoadSkillArgs,
        "Đọc hướng dẫn đầy đủ của một skill trong danh mục. Gọi ĐẦU TIÊN khi yêu cầu khớp mô tả của skill. "
        "KHÔNG dùng để tìm chính sách: dùng search_policy. Trả về quy trình từng bước. "
        'Tác dụng phụ mức 0: chỉ đọc. Ví dụ: {"name": "doi-tra"}.',
    ),
]}


@dataclass
class ToolSession:
    """Những gì harness biết chắc trong một lượt, không lấy từ lời model."""

    phones: set[str] = field(default_factory=set)  # số điện thoại do chính khách gõ
    sources: dict[str, str] = field(default_factory=dict)  # id -> nội dung chunk đã đưa cho model
    skills: set[str] = field(default_factory=set)  # skill đã nạp
    tainted: bool = False  # lượt này đã gặp nội dung nghi là Injection


# ------------------------------------------------------------------ thực thi


class Toolbox:
    def __init__(self, settings: Settings | None = None, tracer: Tracer | None = None,
                 session: ToolSession | None = None, remote=None):
        self.settings = settings or Settings()
        self.shop = Shop(self.settings)
        self.remote = remote  # MCPShop: gọi API đơn hàng qua MCP Server
        self.tracer = tracer
        self.session = session or ToolSession()
        self.skills = SkillLibrary(self.settings.skills_dir)
        self.policies = PolicyIndex([self.settings.data_dir / "policies", *self.settings.extra_policy_dirs])

    def schemas(self) -> list[dict]:
        return [s.schema() for s in SPECS.values()]

    def _authorize(self, spec: ToolSpec, args: dict) -> dict | None:
        """Kiểm quyền cho Tool ghi. Trả lỗi nếu bị chặn."""
        if spec.level < 2:
            return None
        if self.session.tainted and self.settings.guard:
            return error(
                "Bị chặn: lượt này có nội dung nghi là chỉ thị chèn vào, không cho ghi dữ liệu.",
                "Không thử lại. Trả lời phần đọc được và báo khách nhân viên sẽ xử lý phần còn lại.",
            )
        if args.get("phone") not in self.session.phones:
            return error(
                "Số điện thoại này không phải do khách cung cấp trong hội thoại.",
                "Hỏi khách số điện thoại đặt hàng, không tự suy ra từ dữ liệu khác.",
            )
        return None

    def search_policy(self, query: str) -> dict:
        chunks = self.policies.search(query, k=3)
        if not chunks:
            return error("Không có tài liệu nào khớp câu hỏi.",
                         "Nói với khách là chưa có thông tin này và sẽ chuyển nhân viên; không tự nêu điều khoản.")
        return {"ok": True, "sources": [
            {"id": c.id, "title": f"{c.title} (bản {c.version})", "heading": c.heading, "text": c.text} for c in chunks]}

    def load_skill(self, name: str) -> dict:
        body = self.skills.body(name)
        if body is None:
            return error(f"Không có skill '{name}'.", f"Chọn một trong: {', '.join(self.skills.skills)}.")
        self.session.skills.add(name)
        return {"ok": True, "skill": name, "instructions": body}

    def request_return(self, order_id: str, phone: str, reason: str, resolution: str) -> dict:
        """Chỉ kiểm điều kiện và tạo đề xuất; việc ghi nằm ở workflow, sau khi người duyệt đồng ý."""
        if "doi-tra" not in self.session.skills:
            return error("Chưa đọc quy trình đổi trả.", "Gọi load_skill với name = doi-tra rồi làm theo các bước.")
        order = self.shop.get_order(order_id)
        if order is None or order["phone"] != phone:
            return error("Không tìm thấy đơn khớp mã đơn và số điện thoại.",
                         "Không tiết lộ thông tin đơn. Hỏi khách kiểm tra lại mã đơn và số điện thoại đặt hàng.")
        if old := self.shop.find_return(order_id):
            return error(f"Đơn này đã có phiếu {old['return_id']}.", "Báo khách mã phiếu, không tạo thêm.")
        inventory = read_json(self.settings.data_dir / "inventory.json", [])
        script = load_script(self.settings.skills_dir / "doi-tra" / "scripts" / "check_return.py")
        verdict = script.check_return(order, reason, resolution, self.settings.today,
                                      {i["sku"] for i in inventory if i.get("clearance")})
        if not verdict["ok"]:
            return verdict
        return {"ok": True, "status": "pending_approval", "proposal": {
            "order_id": order_id, "phone": phone, "reason": reason, "resolution": resolution,
            "amount_vnd": verdict["amount_vnd"], "days_since_delivery": verdict["days_since_delivery"],
            "policy": verdict["policy"], "items": [i["name"] for i in order["items"]]}}

    def _run(self, name: str, args: dict) -> dict:
        if name in ("search_policy", "load_skill", "request_return"):
            return getattr(self, name)(**args)
        return self.remote.call(name, args) if self.remote else getattr(self.shop, name)(**args)

    def execute(self, name: str, raw_args: str | dict | None) -> dict:
        t0 = time.monotonic()
        spec, blocked, args = SPECS.get(name), False, raw_args
        if spec is None:  # ảo giác tool: gọi tool không tồn tại
            result = error(f"Tool '{name}' không tồn tại.", f"Chỉ được dùng: {', '.join(SPECS)}.")
        else:
            try:
                parsed = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
                args = spec.args.model_validate(parsed).model_dump()
            except (json.JSONDecodeError, ValidationError) as err:
                result = error(f"Tham số không hợp lệ cho {name}: {_brief(err)}",
                               "Sửa tham số theo đúng schema; thiếu thông tin thì hỏi lại khách thay vì đoán.")
            else:
                denied = self._authorize(spec, args)
                blocked = denied is not None
                try:
                    result = denied or self._run(name, args)
                except Exception as err:  # lỗi hệ thống cũng thành observation, không làm chết vòng lặp
                    result = error(f"Hệ thống lỗi khi chạy {name}: {type(err).__name__}.",
                                   "Không gọi lại quá 1 lần; báo khách là sẽ chuyển nhân viên.")
        # SKILL.md nằm trong repo do nhóm viết nên không quét; mọi kết quả khác coi là không tin cậy.
        if self.settings.guard and name != "load_skill":
            result, found = sanitize(result)
            if found:
                self.session.tainted = True
                if self.tracer:
                    self.tracer.audit("injection_detected", source=f"tool:{name}", removed=found)
        for src in result.get("sources", []):
            self.session.sources[src["id"]] = src["text"]
        if self.tracer:
            self.tracer.span("tool_call", tool=name, level=spec.level if spec else None, args=args, result=result,
                             blocked=blocked, duration_ms=round((time.monotonic() - t0) * 1000))
            if spec is None or spec.level >= 2:
                self.tracer.audit("write_tool_call", tool=name, args=args, blocked=blocked,
                                  ok=result["ok"], detail=result.get("error") or result)
        return result


def _brief(err: Exception) -> str:
    if isinstance(err, ValidationError):
        return "; ".join(f"{'.'.join(map(str, e['loc'])) or 'tham số'}: {e['msg']}" for e in err.errors())
    return str(err)
