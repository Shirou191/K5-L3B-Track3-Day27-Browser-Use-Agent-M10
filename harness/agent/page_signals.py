"""Nhận loại phòng theo cấu trúc trang. Đề có thể đổi tên phòng, đồ vật và nhãn, nên tên chỉ là dấu hiệu phụ."""
from __future__ import annotations

import re
from typing import Any, Mapping

_STAMP = re.compile(r"^LC-\d+$")
_NAME_HINTS = (
    ("thu_ngan", r"máy thu ngân|khay ví|sổ giao dịch|thanh toán"),
    ("khi_ap", r"trạm điều khiển tủ|hồ sơ ấn bản|quy chế bảo quản|bao gói"),
    ("muc_luc", r"hộp kho[áả] đồng|ngăn thẻ|tờ dặn|đèn bàn|mở chốt"),
    ("tien_sanh", r"trạm kiểm thẻ"),
)
_TITLE_HINTS = (("tiền sảnh", "tien_sanh"), ("mục lục", "muc_luc"), ("khí áp", "khi_ap"), ("thu ngân", "thu_ngan"))


def has_otp_field(snapshot: Mapping[str, Any]) -> bool:
    return any(r.get("autocomplete") == "one-time-code" for r in snapshot.get("refs") or [])


def shelf_visible(snapshot: Mapping[str, Any]) -> bool:
    """Kệ ảnh = nhiều ảnh cùng dạng "<nhãn chung> <số>", hoặc từ 4 ảnh trở lên."""
    stems: dict[str, int] = {}
    count = 0
    for ref in snapshot.get("refs") or []:
        if ref.get("role") != "img":
            continue
        count += 1
        name = (ref.get("name") or "").strip().casefold()
        if re.search(r"\d", name) and len(name.split()) <= 6:
            stem = re.sub(r"\d+", "#", name)
            stems[stem] = stems.get(stem, 0) + 1
    return max(stems.values(), default=0) >= 2 or count >= 4


def structural_context(snapshot: Mapping[str, Any]) -> str | None:
    """Khối SKILL.md suy ra từ loại ô nhập và dạng dữ liệu; None nếu trang chưa lộ dấu hiệu nào."""
    refs = snapshot.get("refs") or []
    if has_otp_field(snapshot):
        return "thu_ngan"
    if any(r.get("input_type") == "password" for r in refs):
        return "tien_sanh"
    boxes = [r for r in refs if r.get("role") == "combobox"]
    if any(_STAMP.match(str(o)) for r in boxes for o in r.get("options") or []):
        return "thu_ngan"
    text = str(snapshot.get("text") or "")
    if re.search(r"\b(?:PAID|FAILED)\b", text) or re.search(r"^TK-[A-Z0-9-]+", text, re.M):
        return "thu_ngan"
    if shelf_visible(snapshot) or any(re.match(r"bánh số \d", r.get("name") or "", re.I) for r in refs):
        return "muc_luc"
    return "khi_ap" if boxes else None


def room_title(snapshot: Mapping[str, Any]) -> str:
    return str(snapshot.get("text") or "").strip().split("\n", 1)[0].strip()


def detect_context(snapshot: Mapping[str, Any], memory: Mapping[str, Any]) -> str | None:
    """Cấu trúc trang trước, rồi điều đã biết về phòng này, cuối cùng mới tới tên đồ vật."""
    found = structural_context(snapshot)
    if found:
        return found
    known = memory.get("_room_signal")
    if isinstance(known, Mapping) and known.get("title") == room_title(snapshot):
        return str(known.get("context"))
    labels = "\n".join(str(r.get("name") or "") for r in snapshot.get("refs") or [])
    for context, pattern in _NAME_HINTS:
        if re.search(pattern, labels, re.I):
            return context
    title = room_title(snapshot).casefold()
    return next((context for hint, context in _TITLE_HINTS if hint in title), None)
