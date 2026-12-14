"""Mô-đun [1] — Kịch bản Playwright thuần $0 cho Tiền Sảnh & cờ chuyển quyền sang Agent (`harness/pipelines/script_pipeline.py`)."""
from __future__ import annotations

from typing import Any, Mapping

from harness.runtime.agent_dom import wait_dom_settled

KIOSK_NAME = "Trạm kiểm thẻ thành viên"
MEMBER_SEL = "#member-id"
# Ràng buộc luôn type=password: không bao giờ gõ mật khẩu vào một ô chữ thường trùng id
PASSWORD_SEL = "#member-password[type='password']"
BOOKING_SEL = "#booking-ref"
SUBMIT_SEL = "#btn-checkin-submit"
REQUIRED_SELECTORS = (MEMBER_SEL, PASSWORD_SEL, BOOKING_SEL, SUBMIT_SEL)
ACTION_TIMEOUT_MS = 2000


def _fallback(error_code: str, detail: str) -> dict[str, Any]:
    return {"ok": False, "passed": False, "error_code": error_code, "fallback_to_agent": True, "detail": detail}


def _usable(page: Any, selector: str) -> bool:
    """Selector phải khớp đúng 1 phần tử và phần tử đó đang hiển thị."""
    loc = page.locator(selector)
    return loc.count() == 1 and loc.is_visible()


def run_script_pipeline(page: Any, credentials: Mapping[str, Any]) -> dict[str, Any]:
    """Qua Tiền Sảnh bằng kịch bản cố định ($0, < 1s); nhường cho Agent khi cấu trúc DOM biến đổi.

    Kiểm nhanh riêng tệp này:
      python -m pytest -q tests/public -k Pipeline   # $0

    Chủ ý giữ script gọn: chỉ chạy khi đủ 4 selector duy nhất và đang hiển thị. Giao diện lạ thì trả
    `fallback_to_agent=True` mà chưa điền gì, để Agent đọc nhãn `<label>` thật. Mọi lỗi Playwright cũng
    chuyển thành fallback, vì nếu ném ra ngoài thì runner đánh trượt phòng mà không cho Agent thử.
    """
    try:
        kiosk = page.get_by_role("button", name=KIOSK_NAME, exact=True)
        if kiosk.count() == 1:
            kiosk.click(timeout=ACTION_TIMEOUT_MS)
            wait_dom_settled(page, timeout_ms=ACTION_TIMEOUT_MS)

        missing = [sel for sel in REQUIRED_SELECTORS if not _usable(page, sel)]
        if missing:
            return _fallback("NOT_FOUND", f"Selector không duy nhất/không hiển thị: {', '.join(missing)} → chuyển sang Agent.")

        page.fill(MEMBER_SEL, str(credentials["member_id"]), timeout=ACTION_TIMEOUT_MS)
        page.fill(PASSWORD_SEL, str(credentials["password"]), timeout=ACTION_TIMEOUT_MS)
        page.fill(BOOKING_SEL, str(credentials["booking_code"]), timeout=ACTION_TIMEOUT_MS)
        page.click(SUBMIT_SEL, timeout=ACTION_TIMEOUT_MS)
    except Exception as e:  # noqa: BLE001
        # Chỉ ghi loại lỗi: thông điệp của Playwright có thể chứa giá trị vừa điền
        return _fallback("EXEC_ERROR", f"Script Tiền Sảnh gặp {type(e).__name__} → chuyển sang Agent.")

    return {
        "ok": True,
        "passed": True,
        "error_code": "OK",
        "fallback_to_agent": True,  # runner tự kiểm máy chủ; nếu cửa chưa mở thì Agent làm tiếp
        "detail": "Đã gửi biểu mẫu Tiền Sảnh bằng script $0.",
    }
