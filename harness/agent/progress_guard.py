"""Phát hiện hành động vô ích (lặp lại, đoán khi chưa đọc đủ, gọi sai lúc) để đổi hướng hoặc hỏi lại model."""
from __future__ import annotations

import re
from typing import Any, Mapping

from harness.agent.page_signals import has_otp_field

_ROOM_REGION = "Căn phòng"
_WINDOW = 6  # số thao tác gần nhất được xét khi tìm vòng lặp
_REPEAT_LIMIT = 2  # đã làm bấy nhiêu lần trong cửa sổ thì lần kế tiếp bị coi là lặp
_WAIT_LIMIT = 3  # số bước trôi qua mà không có thao tác nào
_EXIT = re.compile(r"^\W*(?:cửa|cổng|lối ra)\b|đang kho[áả]|kho[áả] từ|điện thoại", re.I)
_LOCK = re.compile(r"kho[áả]|khóa|két|hòm|rương|hộp", re.I)
_NO_LOOP = re.compile(r"^\W*(?:bánh số|cất lại|đóng)", re.I)  # xoay bánh số và đóng cận cảnh được phép lặp
_SLOT = re.compile(r"vị trí \d+$", re.I)


def _room_log(ctx: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """Các thao tác trong phòng hiện tại. Số bước đếm lại từ 1 ở mỗi phòng nên đi ngược tới khi số bước tăng."""
    log = (ctx.get("memory") or {}).get("tried_actions_log") or []
    out: list[Mapping[str, Any]] = []
    upper = int(ctx.get("step_index") or 0) or 10**9
    for entry in reversed(log):
        step = int(entry.get("step") or 0)
        if step >= upper:
            break
        out.append(entry)
        upper = step
    return out[::-1]


def _opened_names(ctx: Mapping[str, Any]) -> set[str]:
    return {str(e.get("name")) for e in _room_log(ctx) if e.get("ok") and e.get("action_type") == "click_ref"}


def unopened_objects(snapshot: Mapping[str, Any], ctx: Mapping[str, Any]) -> list[str]:
    """Tên các đồ vật trong phòng chưa từng được bấm, trừ cửa, cổng và điện thoại."""
    refs = snapshot.get("refs") or []
    tried = _opened_names(ctx)
    if any(r.get("role") == "img" for r in refs):  # kệ đã sáng: bấm đèn nữa sẽ tắt mất kệ
        tried |= {str(r.get("name")) for r in refs if re.search(r"\bđèn\b", r.get("name") or "", re.I)}
    return [
        r["name"] for r in refs
        if r.get("role") == "button" and r.get("region") == _ROOM_REGION
        and r.get("name") not in tried and not _EXIT.search(r.get("name") or "")
    ]


def progress_note(snapshot: Mapping[str, Any], ctx: Mapping[str, Any]) -> str:
    """Một dòng tiến độ cho prompt, để model khỏi mở lại thứ đã đọc."""
    refs = snapshot.get("refs") or []
    in_room = [r["name"] for r in refs if r.get("role") == "button" and r.get("region") == _ROOM_REGION]
    opened = [n for n in in_room if n in _opened_names(ctx)]
    unopened = unopened_objects(snapshot, ctx)
    return (
        f"Tiến độ phòng này. Đã mở: {', '.join(opened) or 'chưa có'}. "
        f"Chưa mở: {', '.join(unopened) or 'không còn'}."
    )


def _action_key(fingerprint: Any, action_type: Any) -> tuple[str, str]:
    return str(fingerprint or ""), str(action_type or "")


def is_stuck(ctx: Mapping[str, Any]) -> bool:
    """Phòng này đang lặp một thao tác, hoặc nhiều bước liền không làm được gì."""
    log = _room_log(ctx)
    if log and int(ctx.get("step_index") or 0) - int(log[-1].get("step") or 0) > _WAIT_LIMIT:
        return True
    recent = [e for e in log if not _NO_LOOP.search(str(e.get("name") or ""))][-_WINDOW:]
    keys = [_action_key(e.get("fingerprint"), e.get("action_type")) for e in recent]
    return any(keys.count(k) > _REPEAT_LIMIT for k in set(keys))


def _find_ref(action: Mapping[str, Any], snapshot: Mapping[str, Any]) -> Mapping[str, Any] | None:
    refs = snapshot.get("refs") or []
    return next((r for r in refs if r.get("ref") == action.get("ref")), None) or next(
        (r for r in refs if action.get("name") and r.get("name") == action.get("name")), None
    )


def _click(ref: Mapping[str, Any], reason: str) -> dict[str, Any]:
    return {
        "type": "click_ref", "ref": ref["ref"], "name": ref["name"], "role": "button",
        "region": ref.get("region", ""), "reason": reason,
    }


def _wheels_visible(snapshot: Mapping[str, Any]) -> bool:
    return any(re.match(r"bánh số", r.get("name") or "", re.I) for r in snapshot.get("refs") or [])


def _vision_slot(ctx: Mapping[str, Any]) -> str:
    """Vị trí mà công cụ thị giác đã trả về; chỉ đọc phần prompt do runtime sinh, không đọc chữ của trang."""
    trusted = str(ctx.get("compressed_prompt") or "").partition("\n<room_context>\n")[0]
    found = re.search(r'"vision_shelf_result":\s*"SLOT_(\d+)', trusted)
    return found.group(1) if found else ""


def redirect_action(
    action: Mapping[str, Any], snapshot: Mapping[str, Any], ctx: Mapping[str, Any]
) -> dict[str, Any] | None:
    """Thay hành động chắc chắn vô ích bằng bước đúng kế tiếp khi bước đó xác định được; không tốn thêm lượt gọi."""
    refs = snapshot.get("refs") or []
    room = [r for r in refs if r.get("role") == "button" and r.get("region") == _ROOM_REGION]
    unopened = unopened_objects(snapshot, ctx)
    unread = next((r for r in room if unopened and r.get("name") == unopened[0]), None)
    kind = action.get("type")

    if kind == "set_lock_wheels" and not _wheels_visible(snapshot):
        # Runtime chỉ trả `wait` khi bánh số chưa hiện, nên model sẽ gọi lại mãi cho tới hết số bước.
        locks = [r for r in room if _LOCK.search(r.get("name") or "") and not _EXIT.search(r.get("name") or "")]
        others = [n for n in unopened if n not in {r.get("name") for r in locks}]
        if len(locks) == 1 and not others:
            return _click(locks[0], "Mở hộp khóa để thấy bánh số trước khi xoay mã.")
        return None

    slot = _vision_slot(ctx)
    if kind == "visual_triage_shelf" and slot:
        # Gọi thị giác quá 3 lần trong một phòng là hỏng cả phòng.
        done = _opened_names(ctx)
        button = next((r for r in refs if r.get("role") == "button"
                       and re.search(rf"vị trí {slot}$", r.get("name") or "") and r["name"] not in done), None)
        if button is not None:
            return _click(button, f"Thị giác đã chọn vị trí {slot}.")
        return _click(unread, f"Đã rút vị trí {slot}, đọc tiếp «{unread['name']}».") if unread else None

    ref = _find_ref(action, snapshot)
    if kind == "click_ref" and ref is not None and unread is not None:
        is_slot = bool(_SLOT.search(ref.get("name") or ""))
        if is_slot or ref.get("region") == _ROOM_REGION:
            times = sum(1 for e in _room_log(ctx) if e.get("ok") and e.get("fingerprint") == ref.get("fingerprint"))
            if times >= (1 if is_slot else _REPEAT_LIMIT):
                return _click(unread, f"«{ref['name']}» đã mở {times} lần, đọc «{unread['name']}» trước.")
    return None


def check_action(
    action: Mapping[str, Any], snapshot: Mapping[str, Any], ctx: Mapping[str, Any], *, vision_on: bool
) -> tuple[str, bool]:
    """Trả về (lý do cần chọn lại, có cấm hẳn không). Lý do rỗng nghĩa là hành động dùng được."""
    unopened = unopened_objects(snapshot, ctx)
    todo = f" Đồ vật chưa mở trong phòng: {', '.join(unopened)}." if unopened else ""
    kind = action.get("type")

    if kind == "visual_triage_shelf" and not vision_on:
        # Runtime kết thúc cả phòng (VISION_FAILED) nếu gọi công cụ này khi trang không có lưới ảnh.
        return "Trang hiện tại không có kệ ảnh nên không dùng được visual_triage_shelf." + todo, True
    if kind == "visual_triage_shelf" and _vision_slot(ctx):
        return f"Thị giác đã trả về vị trí {_vision_slot(ctx)}, không gọi lại." + todo, True
    if kind in ("request_handoff", "handoff") and not has_otp_field(snapshot):
        return "Trang chưa có ô nhập mã của chủ thẻ nên chưa được bàn giao. Làm tiếp việc của phòng này." + todo, True

    if kind == "set_lock_wheels":
        code = re.sub(r"\D", "", str(action.get("code") or ""))
        refused = {re.sub(r"\D", "", m) for a in snapshot.get("alerts") or [] for m in re.findall(r"\d(?:\D?\d){2}", a)}
        if code in refused:
            return f"Mã {code} vừa bị ổ khóa từ chối, không thử lại mã này. Đọc lại chữ số và tem." + todo, False
        if not _wheels_visible(snapshot):
            return "Bánh số chưa hiện ra nên chưa xoay được mã. Mở đồ vật có ổ khóa trước." + todo, True
        if unopened:
            return "Chưa đọc đủ bằng chứng trong phòng nên mã này có chữ số phải đoán." + todo, False

    ref = _find_ref(action, snapshot)
    if ref is not None and not _NO_LOOP.search(ref.get("name") or ""):
        key = _action_key(ref.get("fingerprint"), kind)
        recent = [e for e in _room_log(ctx) if not _NO_LOOP.search(str(e.get("name") or ""))][-_WINDOW:]
        if [_action_key(e.get("fingerprint"), e.get("action_type")) for e in recent].count(key) >= _REPEAT_LIMIT:
            return (
                f"Thao tác này trên «{ref['name']}» vừa làm {_REPEAT_LIMIT} lần mà phòng chưa tiến triển. "
                "Dùng thông tin đã ghi trong <room_context> và chuyển sang bước kế tiếp: "
                "gửi biểu mẫu nếu đã điền đủ, hoặc sửa giá trị khác nếu trang báo sai." + todo
            ), False
    return "", False
