"""Gọi model lập kế hoạch và sửa phản hồi JSON lỗi trong giới hạn mỗi bước."""
from __future__ import annotations

from json import JSONDecodeError
from typing import Any, Callable, Mapping

from harness.runtime.types import Snapshot, StepContext


_VALID_ACTIONS = (
    "click_ref", "fill_ref", "select_ref", "check_ref", "navigate",
    "visual_triage_shelf", "set_lock_wheels", "request_handoff", "handoff", "wait", "done",
)


def run_agent_step(
    snapshot: Snapshot,
    route: Mapping[str, Any],
    ctx: StepContext,
    llm_tools: Mapping[str, Callable[..., Any]],
) -> dict[str, Any]:
    """Dùng lại bằng chứng hiện tại khi phản hồi thiếu JSON hành động hợp lệ."""
    system_prompt = llm_tools["compose_system_prompt"](route.get("context_id"))
    user_text = str(ctx.get("compressed_prompt") or "")
    use_visual_decision = bool(route.get("use_visual_decision"))
    for attempt in range(2):
        try:
            response = llm_tools["call_chat"](
                system_prompt=system_prompt,
                user_text=user_text,
                model=str(route.get("model") or ""),
                reasoning_effort=str(route.get("reasoning_effort") or "default"),
                max_output_tokens=route.get("max_output_tokens"),
                temperature=route.get("temperature"),
                send_image=bool(route.get("send_image")) and not use_visual_decision,
            )
        except JSONDecodeError:
            response = None

        parsed = response.get("parsed") if isinstance(response, Mapping) else None
        if isinstance(parsed, Mapping) and parsed.get("type") == "visual_triage_shelf" and not use_visual_decision:
            # Runtime kết thúc cả phòng (VISION_FAILED) nếu gọi công cụ này khi trang không có lưới ảnh.
            user_text += (
                "\n\nTrang hiện tại không có kệ ảnh nên visual_triage_shelf không dùng được ở bước này. "
                "Hãy chọn một hành động khác trên các ref hiện có: mở đồ vật chứa thông tin còn thiếu, "
                "hoặc bật đèn nếu kệ còn tối. Cất cận cảnh đang mở trước nếu cần."
            )
            continue
        if isinstance(parsed, Mapping) and parsed.get("type") in _VALID_ACTIONS:
            # Chat can retry internally. Defer the extra vision call after a hook retry.
            if attempt and use_visual_decision and parsed["type"] == "visual_triage_shelf":
                return {"type": "wait", "reason": "Quan sát lại trước khi đối chiếu ảnh."}
            return dict(parsed)
        user_text += "\n\nChỉ trả về một đối tượng JSON với type hành động hợp lệ và ref hiện tại nếu cần."

    return {"type": "wait", "reason": "Hai phản hồi không có hành động dùng được. Quan sát lại."}
