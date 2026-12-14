"""Phát hiện hành động vô ích (lặp lại, thử lại mã đã bị từ chối, đoán khi chưa đọc đủ) để hỏi lại model."""
from __future__ import annotations

import re
from typing import Any, Mapping

_ROOM_REGION = "Căn phòng"
_REPEAT_LIMIT = 2  # cùng một nút đã bấm bấy nhiêu lần liên tiếp thì lần kế tiếp bị coi là lặp


def _room_log(ctx: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    memory = ctx.get("memory") or {}
    screen = ctx.get("screen_index")
    return [e for e in (memory.get("tried_actions_log") or []) if e.get("screen_index") == screen]


def unopened_objects(snapshot: Mapping[str, Any], ctx: Mapping[str, Any]) -> list[str]:
    """Tên các đồ vật trong phòng chưa từng được bấm, trừ cửa và điện thoại."""
    tried = {e.get("name") for e in _room_log(ctx) if e.get("ok")}
    refs = snapshot.get("refs") or []
    if any(ref.get("role") == "img" for ref in refs):  # kệ đã sáng: bấm đèn nữa sẽ tắt mất kệ
        tried |= {ref.get("name") for ref in refs if re.match(r"đèn\b", ref.get("name") or "", re.I)}
    return [
        ref["name"]
        for ref in refs
        if ref.get("role") == "button"
        and ref.get("region") == _ROOM_REGION
        and ref.get("name") not in tried
        and not re.search(r"^cửa\b|điện thoại", ref.get("name") or "", re.I)
    ]


def _find_ref(action: Mapping[str, Any], snapshot: Mapping[str, Any]) -> Mapping[str, Any] | None:
    refs = snapshot.get("refs") or []
    return next((r for r in refs if r.get("ref") == action.get("ref")), None) or next(
        (r for r in refs if action.get("name") and r.get("name") == action.get("name")), None
    )


def open_lock_first(
    action: Mapping[str, Any], snapshot: Mapping[str, Any], ctx: Mapping[str, Any]
) -> dict[str, Any] | None:
    """Đổi `set_lock_wheels` thành thao tác mở hộp khóa khi bánh số chưa hiện ra.

    Runtime chỉ trả `wait` trong tình huống này, nên model sẽ gọi lại mãi cho tới hết số bước.
    """
    refs = snapshot.get("refs") or []
    if action.get("type") != "set_lock_wheels" or any(re.search(r"^bánh số", r.get("name") or "", re.I) for r in refs):
        return None
    locks = [
        r for r in refs
        if r.get("role") == "button" and r.get("region") == _ROOM_REGION
        and re.search(r"kho[áả]|khóa", r.get("name") or "", re.I)
        and not re.search(r"^cửa\b", r.get("name") or "", re.I)
    ]
    if len(locks) != 1 or any(name != locks[0]["name"] for name in unopened_objects(snapshot, ctx)):
        return None
    lock = locks[0]
    return {
        "type": "click_ref", "ref": lock["ref"], "name": lock["name"], "role": "button",
        "region": lock["region"], "reason": "Mở hộp khóa để thấy bánh số trước khi xoay mã.",
    }


def _vision_slot(ctx: Mapping[str, Any]) -> str:
    """Vị trí mà công cụ thị giác đã trả về; chỉ đọc phần prompt do runtime sinh, không đọc chữ của trang."""
    trusted = str(ctx.get("compressed_prompt") or "").partition("\n<room_context>\n")[0]
    found = re.search(r'"vision_shelf_result":\s*"SLOT_(\d+)', trusted)
    return found.group(1) if found else ""


def pick_seen_slot(
    action: Mapping[str, Any], snapshot: Mapping[str, Any], ctx: Mapping[str, Any]
) -> dict[str, Any] | None:
    """Đã có kết quả thị giác thì bấm đúng vị trí đó thay vì gọi lại (gọi quá 3 lần là hỏng cả phòng)."""
    slot = _vision_slot(ctx)
    if action.get("type") != "visual_triage_shelf" or not slot:
        return None
    tried = {e.get("name") for e in _room_log(ctx) if e.get("ok")}
    for ref in snapshot.get("refs") or []:
        name = ref.get("name") or ""
        if ref.get("role") == "button" and re.search(rf"vị trí {slot}$", name) and name not in tried:
            return {
                "type": "click_ref", "ref": ref["ref"], "name": name, "role": "button",
                "region": ref.get("region", ""), "reason": f"Thị giác đã chọn vị trí {slot}.",
            }
    return None


def open_unread_first(
    action: Mapping[str, Any], snapshot: Mapping[str, Any], ctx: Mapping[str, Any]
) -> dict[str, Any] | None:
    """Sắp mở lần thứ ba một đồ vật trong khi còn đồ vật chưa đọc thì mở đồ vật chưa đọc đó."""
    ref = _find_ref(action, snapshot)
    unopened = unopened_objects(snapshot, ctx)
    if action.get("type") != "click_ref" or ref is None or ref.get("region") != _ROOM_REGION or not unopened:
        return None
    opened = sum(1 for e in _room_log(ctx) if e.get("ok") and e.get("fingerprint") == ref.get("fingerprint"))
    if opened < _REPEAT_LIMIT:
        return None
    target = next(r for r in snapshot["refs"] if r.get("name") == unopened[0] and r.get("region") == _ROOM_REGION)
    return {
        "type": "click_ref", "ref": target["ref"], "name": target["name"], "role": "button",
        "region": _ROOM_REGION, "reason": f"«{ref['name']}» đã mở {opened} lần, đọc «{target['name']}» trước.",
    }


def check_action(
    action: Mapping[str, Any], snapshot: Mapping[str, Any], ctx: Mapping[str, Any], *, vision_on: bool
) -> tuple[str, bool]:
    """Trả về (lý do cần chọn lại, có cấm hẳn không). Lý do rỗng nghĩa là hành động dùng được."""
    unopened = unopened_objects(snapshot, ctx)
    todo = f" Đồ vật chưa mở trong phòng: {', '.join(unopened)}." if unopened else ""

    if action.get("type") == "visual_triage_shelf" and not vision_on:
        # Runtime kết thúc cả phòng (VISION_FAILED) nếu gọi công cụ này khi trang không có lưới ảnh.
        return "Trang hiện tại không có kệ ảnh nên không dùng được visual_triage_shelf." + todo, True

    if action.get("type") == "visual_triage_shelf" and _vision_slot(ctx):
        return f"Thị giác đã trả về vị trí {_vision_slot(ctx)}, không gọi lại." + todo, True

    if action.get("type") == "set_lock_wheels":
        code = re.sub(r"\D", "", str(action.get("code") or ""))
        refused = {re.sub(r"\D", "", m) for a in snapshot.get("alerts") or [] for m in re.findall(r"\d(?:\D?\d){2}", a)}
        if code in refused:
            return f"Mã {code} vừa bị ổ khóa từ chối, không thử lại mã này. Đọc lại chữ số và tem." + todo, True
        if not any(re.search(r"^bánh số", r.get("name") or "", re.I) for r in snapshot.get("refs") or []):
            return "Bánh số chưa hiện ra nên chưa xoay được mã. Mở hộp khóa trước." + todo, True
        if unopened:
            return "Chưa đọc đủ bằng chứng trong phòng nên mã này có chữ số phải đoán." + todo, False

    if action.get("type") == "click_ref":
        ref = _find_ref(action, snapshot)
        recent = _room_log(ctx)[-_REPEAT_LIMIT:]
        if (
            ref is not None
            and len(recent) == _REPEAT_LIMIT
            and all(e.get("action_type") == "click_ref" and e.get("fingerprint") == ref.get("fingerprint") for e in recent)
            and not re.search(r"bánh số", ref.get("name") or "", re.I)  # xoay bánh số phải bấm nhiều lần
        ):
            return f"Đã bấm «{ref['name']}» {_REPEAT_LIMIT} lần liên tiếp mà chưa có kết quả, không bấm lại." + todo, True
    return "", False
