"""Định tuyến theo dấu hiệu WAI-ARIA và độ khó của bước."""
from __future__ import annotations

import re

from harness.runtime.models_catalog import cheapest_chat_model
from harness.runtime.types import ModelRoute, Snapshot, StepContext


def select_model(snapshot: Snapshot, ctx: StepContext) -> ModelRoute:
    refs = snapshot.get("refs") or []
    labels = "\n".join(ref.get("name", "") for ref in refs).casefold()
    otp_visible = any(ref.get("autocomplete") == "one-time-code" for ref in refs)
    # Kệ ảnh = nhiều ảnh mà tên chỉ là "<nhãn chung> <số>", không mô tả bìa.
    # Gom theo phần tên đã bỏ số, để đề ẩn đổi nhãn ảnh vẫn nhận ra lưới.
    numbered_imgs: dict[str, int] = {}
    img_count = 0
    for ref in refs:
        if ref.get("role") != "img":
            continue
        img_count += 1
        name = (ref.get("name") or "").strip().casefold()
        if re.search(r"\d", name) and len(name.split()) <= 6:
            stem = re.sub(r"\d+", "#", name)
            numbered_imgs[stem] = numbered_imgs.get(stem, 0) + 1
    shelf_visible = max(numbered_imgs.values(), default=0) >= 2 or img_count >= 4

    context_id = None
    subgoal = "Đọc nhãn và quan sát giao diện"
    if otp_visible or re.search(r"máy thu ngân|khay ví|sổ giao dịch|thanh toán cọc", labels):
        context_id = "thu_ngan"
        subgoal = "Bàn giao cho chủ thẻ" if otp_visible else "Xác nhận dữ kiện cọc hoặc đối soát biên lai"
    elif re.search(r"trạm điều khiển tủ|hồ sơ ấn bản|quy chế bảo quản|bao gói bảo quản", labels):
        context_id = "khi_ap"
        subgoal = "Đối chiếu hồ sơ và quy chế hiện hành"
    elif shelf_visible or re.search(r"hộp kho[áả] đồng|ngăn thẻ|tờ dặn|đèn bàn|mở chốt|bánh số", labels):
        context_id = "muc_luc"
        subgoal = "Đọc Tờ dặn, đối chiếu kệ ảnh và xác nhận mã khóa"
        if not shelf_visible and "đèn bàn" in labels:
            subgoal = "Cất cận cảnh nếu đang mở, rồi bấm Đèn bàn để hiện kệ ảnh"
    elif "trạm kiểm thẻ" in labels or any(ref.get("input_type") == "password" for ref in refs):
        context_id = "tien_sanh"
        subgoal = "Đăng nhập bằng dữ kiện được ủy thác"
    else:
        heading = (snapshot.get("text") or "").strip().split("\n", 1)[0].casefold()
        for title, block in (
            ("tiền sảnh", "tien_sanh"),
            ("mục lục", "muc_luc"),
            ("khí áp", "khi_ap"),
            ("thu ngân", "thu_ngan"),
        ):
            if title in heading:
                context_id = block
                break

    failures = ctx.get("consecutive_failures") or 0
    needs_recovery = failures >= 2 or bool(ctx.get("weak_requested_upgrade"))
    needs_reasoning = (
        context_id == "khi_ap" and any(ref.get("role") == "combobox" for ref in refs)
    ) or (
        context_id == "thu_ngan" and bool(snapshot.get("alerts"))
    )
    model = cheapest_chat_model()
    effort = "none"
    max_tokens = 400
    reason = "Bước đọc và thao tác thông thường"
    if not otp_visible and (needs_recovery or needs_reasoning):
        model = "gemini-3.5-flash-lite" if needs_recovery else "gemini-3.1-flash-lite"
        effort = "low"
        max_tokens = 1000
        reason = "Lỗi liên tiếp hoặc có yêu cầu nâng bậc" if needs_recovery else "Đối chiếu điều kiện trên giao diện"

    use_vision = shelf_visible and context_id == "muc_luc"
    return {
        "model": model,
        "reasoning_effort": effort,
        "max_output_tokens": max_tokens,
        "temperature": 0.0,
        "send_image": use_vision,
        "use_visual_decision": use_vision,
        "context_id": context_id,
        "subgoal": subgoal,
        "reason": reason + ("; kệ chỉ ghi số vị trí, cần đối chiếu ảnh" if use_vision else ""),
    }
