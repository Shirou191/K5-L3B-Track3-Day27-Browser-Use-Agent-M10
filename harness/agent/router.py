"""Định tuyến theo cấu trúc trang và độ khó của bước, không theo tên phòng hay số màn."""
from __future__ import annotations

import re

from harness.agent.page_signals import detect_context, has_otp_field, shelf_visible
from harness.agent.progress_guard import is_stuck
from harness.runtime.types import ModelRoute, Snapshot, StepContext

_BASE_MODEL = "gemini-3.1-flash-lite"
_RECOVERY_MODEL = "gemini-3.8-flash"

_SUBGOAL = {
    "tien_sanh": "Đăng nhập bằng dữ kiện được ủy thác",
    "muc_luc": "Đọc lời dặn và chữ số, đối chiếu kệ ảnh, rồi mở khóa bằng mã đã đọc",
    "khi_ap": "Đối chiếu hồ sơ với quy chế hiện hành rồi xác nhận",
    "thu_ngan": "Đặt cọc đúng dữ kiện đã đọc, đối soát biên lai",
}


def select_model(snapshot: Snapshot, ctx: StepContext) -> ModelRoute:
    refs = snapshot.get("refs") or []
    memory = ctx.get("memory") or {}
    context_id = detect_context(snapshot, memory)
    shelf = shelf_visible(snapshot)
    otp_visible = has_otp_field(snapshot)

    subgoal = _SUBGOAL.get(context_id or "", "Mở lần lượt từng đồ vật trong phòng để biết cần làm gì")
    if otp_visible:
        subgoal = "Bàn giao cho chủ thẻ"
    elif context_id == "muc_luc" and not shelf and any(re.search(r"\bđèn\b", r.get("name") or "", re.I) for r in refs):
        subgoal = "Nếu kệ chưa có ảnh, bấm đèn để hiện kệ"

    stuck = (
        (ctx.get("consecutive_failures") or 0) >= 2 or bool(ctx.get("weak_requested_upgrade")) or is_stuck(ctx)
    )
    needs_reasoning = any(r.get("role") == "combobox" for r in refs) or bool(snapshot.get("alerts"))
    model, effort, max_tokens, reason = _BASE_MODEL, "none", 400, "Bước đọc và thao tác thông thường"
    if not otp_visible and stuck:
        model, effort, max_tokens = _RECOVERY_MODEL, "low", 1500
        reason = "Đang lặp thao tác hoặc lỗi liên tiếp, cần model mạnh hơn"
    elif not otp_visible and needs_reasoning:
        effort, max_tokens, reason = "low", 1000, "Đối chiếu điều kiện trên giao diện"

    return {
        "model": model,
        "reasoning_effort": effort,
        "max_output_tokens": max_tokens,
        "temperature": 0.0,
        "send_image": shelf,
        "use_visual_decision": shelf,
        "context_id": context_id,
        "subgoal": subgoal,
        "reason": reason + ("; kệ chỉ ghi số vị trí, cần đối chiếu ảnh" if shelf else ""),
    }
