"""Quy ước dùng chung giữa `memory.py`, `security_gate.py` và `browser_tools.py` (thuần Python, 0 phụ thuộc file cốt lõi)."""
from __future__ import annotations

import re
from typing import Any, Mapping

# Tên khóa trong `verified_facts` (đã chốt trong TEAM.md).
KEY_STAMP = "selected_stamp"
KEY_RECEIVER = "wallet_receiver"
KEY_AMOUNT = "deposit_amount"
KEY_FORM = "form_state"

# Trường biểu mẫu cọc -> khóa dữ kiện phải khớp.
FACT_KEY_BY_FIELD = {"artifact_stamp": KEY_STAMP, "receiver": KEY_RECEIVER, "amount": KEY_AMOUNT}

_INACTIVE = frozenset({"needs_reverify", "unverified", "stale", "invalidated"})
_FORM_ROLES = frozenset({"textbox", "combobox", "checkbox", "radio"})


def is_active(fact: Any) -> bool:
    """Dữ kiện còn hiệu lực (chấp nhận cả `verified` do hạ tầng nạp lại lẫn `verified_active`)."""
    if not isinstance(fact, Mapping):
        return False
    return str(fact.get("status") or "verified_active").strip().casefold() not in _INACTIVE


def active_value(memory: Mapping[str, Any], key: str) -> str:
    """Giá trị của dữ kiện `key` nếu đã xác thực và còn hiệu lực, ngược lại trả chuỗi rỗng."""
    facts = memory.get("verified_facts")
    fact = facts.get(key) if isinstance(facts, Mapping) else None
    return str(fact.get("value") or "") if is_active(fact) else ""


def is_pay_name(name: str) -> bool:
    """Nhãn nút gửi lệnh thanh toán (cả gửi lần đầu lẫn gửi lại lệnh đang treo)."""
    if re.match(r"\s*(cất lại|đóng)", name, re.I):
        return False
    # Nhãn có thể đổi ("Nộp tiền cọc", "Gửi lại lệnh cọc"). Phải mở đầu bằng động từ để khỏi nhầm đồ vật «Máy … đặt cọc».
    renamed = r"^\W*(?:nộp|trả|chuyển|gửi|đặt|thử)\b.*(?:\bcọc\b|\blại\b|ký quỹ)"
    return bool(re.search(rf"thanh toán|{renamed}|(?:thử|gửi) lại", name, re.I))


def form_controls(snapshot: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """Các ô nhập/chọn/tích đang hiện trên trang, trừ ô OTP của chủ thẻ."""
    return [
        r for r in (snapshot.get("refs") or [])
        if r.get("role") in _FORM_ROLES and r.get("autocomplete") != "one-time-code"
    ]


def payment_field(control: Mapping[str, Any]) -> str:
    """Trường biểu mẫu cọc mà một ô đại diện, suy từ vai trò + nhãn; rỗng nếu không thuộc biểu mẫu cọc."""
    role, name = control.get("role"), str(control.get("name") or "")
    # Ô chọn có các mục LC-xx chắc chắn là mã tem, bất kể nhãn là gì.
    if role == "combobox" and any(re.fullmatch(r"LC-\d+", str(o)) for o in control.get("options") or []):
        return "artifact_stamp"
    rules = {
        "combobox": ((r"mã tem", "artifact_stamp"), (r"nguồn|\bví\b|trả từ", "wallet_source")),
        "textbox": ((r"tài khoản (?:nhận|thu|thụ hưởng)|(?:nơi|bên|người|đơn vị) (?:nhận|thu)", "receiver"),
                    (r"số tiền|(?:mức|khoản|tiền) (?:đặt )?(?:cọc|ký quỹ)", "amount")),
        "checkbox": ((r"", "return_pledge"),),
    }.get(str(role), ())
    return next((field for pattern, field in rules if re.search(pattern, name, re.I)), "")


def infer_field(control: Mapping[str, Any]) -> str:
    """Loại trường của một phần tử, gồm cả nút gửi thanh toán; rỗng nếu không thuộc quầy cọc."""
    if control.get("autocomplete") == "one-time-code" or control.get("input_type") == "password":
        return ""
    if control.get("role") == "button":
        in_room = control.get("region") == "Căn phòng"
        return "pay" if not in_room and is_pay_name(str(control.get("name") or "")) else ""
    return payment_field(control)
