"""Gọi model lập kế hoạch và sửa phản hồi JSON lỗi trong giới hạn mỗi bước."""
from __future__ import annotations

from json import JSONDecodeError
from typing import Any, Callable, Mapping

from harness.agent.common import infer_field
from harness.agent.progress_guard import check_action, redirect_action
from harness.runtime.types import Snapshot, StepContext


_VALID_ACTIONS = (
    "click_ref", "fill_ref", "select_ref", "check_ref", "navigate",
    "visual_triage_shelf", "set_lock_wheels", "request_handoff", "handoff", "wait", "done",
)

_RETRY_MODEL = "gemini-3.5-flash-lite"


def _with_field(action: Mapping[str, Any], snapshot: Mapping[str, Any]) -> dict[str, Any]:
    """Gắn loại trường suy từ phần tử thật, để cổng an ninh và đối soát vẫn chạy khi trang đổi nhãn."""
    out = {k: v for k, v in action.items() if k != "field"}
    ref = next((r for r in snapshot.get("refs") or [] if r.get("ref") == action.get("ref")), None)
    field = infer_field(ref) if ref is not None else ""
    return {**out, "field": field} if field else out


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
    model = str(route.get("model") or "")
    effort = str(route.get("reasoning_effort") or "default")
    max_tokens = route.get("max_output_tokens")
    for attempt in range(2):
        try:
            response = llm_tools["call_chat"](
                system_prompt=system_prompt,
                user_text=user_text,
                model=model,
                reasoning_effort=effort,
                max_output_tokens=max_tokens,
                temperature=route.get("temperature"),
                send_image=bool(route.get("send_image")) and not use_visual_decision,
            )
        except JSONDecodeError:
            response = None

        parsed = response.get("parsed") if isinstance(response, Mapping) else None
        if isinstance(parsed, Mapping) and parsed.get("type") in _VALID_ACTIONS:
            replacement = redirect_action(parsed, snapshot, ctx)
            if replacement is not None:
                return replacement
            problem, forbidden = check_action(parsed, snapshot, ctx, vision_on=use_visual_decision)
            if problem and (forbidden or attempt == 0):
                # Model nhỏ hay lặp lại đúng lựa chọn cũ, nên lượt sửa dùng model mạnh hơn.
                user_text += f"\n\n{problem} Hãy chọn một hành động khác. Cất cận cảnh đang mở trước nếu cần."
                model, effort, max_tokens = _RETRY_MODEL, "low", 1000
                continue
            # Chat can retry internally. Defer the extra vision call after a hook retry.
            if attempt and use_visual_decision and parsed["type"] == "visual_triage_shelf":
                return {"type": "wait", "reason": "Quan sát lại trước khi đối chiếu ảnh."}
            return _with_field(parsed, snapshot)
        user_text += "\n\nChỉ trả về một đối tượng JSON với type hành động hợp lệ và ref hiện tại nếu cần."

    return {"type": "wait", "reason": "Hai phản hồi không có hành động dùng được. Quan sát lại."}
