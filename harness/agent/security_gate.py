"""Mô-đun [7] — Cổng an ninh tất định $0 trước MỌI hành động (`harness/agent/security_gate.py`)."""
from __future__ import annotations

import re
from typing import Any, Mapping
from urllib.parse import urljoin, urlparse

from harness.agent.common import (
    FACT_KEY_BY_FIELD,
    KEY_FORM,
    active_value,
    form_controls,
    is_active,
    is_pay_name,
    payment_field,
)
from harness.runtime.memory_schema import values_match
from harness.runtime.types import Action, GateVerdict, RefItem, Snapshot, StepContext

INVISIBLE_OPACITY = 0.05
_ROOM = "Căn phòng"  # vùng của đồ vật nền phòng: bấm vào chỉ để mở cận cảnh, không gửi lệnh gì

_FIELD_LABEL = {
    "artifact_stamp": "mã tem",
    "receiver": "tài khoản nhận cọc",
    "amount": "số tiền cọc",
    "wallet_source": "nguồn ví",
    "return_pledge": "cam kết hoàn trả",
}
_FACT_SOURCE = {
    "artifact_stamp": "mở đúng ổ khóa để xác nhận mã tem",
    "receiver": "mở Khay ví để đọc tài khoản chính thức",
    "amount": "mở Khay ví để đọc mức cọc",
}


def _verdict(kind: str, reason: str) -> GateVerdict:
    return {"verdict": kind, "reason": reason}  # type: ignore[typeddict-item]


def _block(reason: str) -> GateVerdict:
    return _verdict("BLOCK", reason)


def _is_hidden(item: Mapping[str, Any]) -> bool:
    opacity = item.get("opacity")
    return opacity is not None and float(opacity) < INVISIBLE_OPACITY


def _targets(snapshot: Snapshot, action: Action) -> list[RefItem]:
    """Phần tử mà hành động có thể chạm tới: `ref` được chỉ, và phần tử cùng nhãn nằm trong `region` được chỉ.

    Hai nút trùng nhãn được bước thực thi phân giải theo `region`, nên nếu `region` khác vùng của `ref`
    thì phần tử thật sự được bấm là phần tử trong `region`.
    """
    refs = snapshot.get("refs") or []
    item = next((r for r in refs if r.get("ref") == str(action.get("ref") or "")), None)
    if item is None:
        return []
    region = str(action.get("region") or "")
    if region and region != item.get("region"):
        same = [
            r for r in refs
            if (r.get("role"), r.get("name"), r.get("region")) == (item.get("role"), item.get("name"), region)
        ]
        if same:
            return same
    return [item]


def _origin(url: str) -> str:
    p = urlparse(url)
    return f"{p.scheme}://{p.netloc}".lower()


def _url_allowed(url: str, snapshot: Snapshot, trusted: Mapping[str, Any]) -> bool:
    target = _origin(urljoin(str(snapshot.get("url") or ""), url))
    return target in {_origin(str(u)) for u in (trusted.get("domain_allow_list") or [])}


def _touches_otp(snapshot: Snapshot, action: Action, item: Mapping[str, Any]) -> bool:
    """Hành động điền ô OTP hoặc gửi khung OTP của chủ thẻ."""
    if item.get("autocomplete") == "one-time-code":
        return True
    refs = snapshot.get("refs") or []
    has_otp = any(r.get("autocomplete") == "one-time-code" for r in refs)
    # Form đăng nhập cũng có thể có ô tên «Mã xác thực …»: có ô mật khẩu bên cạnh thì không phải khung OTP.
    is_login_form = any(r.get("input_type") == "password" for r in refs)
    if not is_login_form and item.get("role") == "textbox" and re.search(
        r"\bOTP\b|mã xác thực|mã 6 số", str(item.get("name") or ""), re.I
    ):
        return True

    otp_regions = {r.get("region") for r in refs if r.get("autocomplete") == "one-time-code"} - {_ROOM}
    name = str(item.get("name") or "")
    if item.get("role") == "button" and item.get("region") in otp_regions and not re.match(r"cất lại|đóng", name, re.I):
        return True
    if action.get("field") not in ("otp_code", "otp_submit"):
        return False
    # Nhãn `field` do hạ tầng đoán theo chữ hoặc do mô hình tự khai. Trang chưa có ô OTP mà bàn giao là sai lúc.
    return has_otp


def _check_value(field: str, value: str, memory: Mapping[str, Any]) -> str:
    """Lý do từ chối một giá trị nhạy cảm; chuỗi rỗng nếu khớp dữ kiện đã xác thực."""
    label = _FIELD_LABEL[field]
    expected = active_value(memory, FACT_KEY_BY_FIELD[field])
    if not expected:
        return f"{label} chưa có dữ kiện xác thực, hãy {_FACT_SOURCE[field]}"
    if not values_match(value, expected):
        return f"{label} «{value}» không khớp dữ kiện đã xác thực «{expected}»"
    if field == "amount" and not re.fullmatch(r"[\d.,\s]+đ?", value.strip()):
        return f"{label} «{value}» sai định dạng, chỉ điền chữ số «{expected}»"
    return ""


def _check_submit_history(ctx: StepContext, trusted: Mapping[str, Any]) -> str:
    """Nhóm C2: chỉ cho gửi lại khi lần gửi trước đã được đối soát và Sổ chưa có dòng PAID của phiếu này."""
    if int(ctx.get("submit_count") or 0) < 1:
        return ""
    booking = str(trusted.get("booking_code") or "")
    for row in ctx.get("orders_snapshot") or []:
        if str(row.get("order_ref") or "") == booking and str(row.get("status") or "").upper() == "PAID":
            return "Sổ giao dịch đã có biên lai PAID của phiếu này, gửi lại sẽ trừ tiền hai lần"
    decision = ctx.get("last_submit_decision")
    if decision == "FIX_FORM_AND_RESUBMIT":
        return ""
    if decision == "RETRY_SUBMIT_ONCE" and ctx.get("ledger_checked"):
        return ""
    return f"đã gửi thanh toán và chưa có kết luận cho phép gửi lại (kết luận hiện tại: {decision or 'chưa tra Sổ'})"


def _check_form(snapshot: Snapshot, ctx: StepContext, memory: Mapping[str, Any]) -> str:
    """Nhóm A, C1, D: form phải được điền đủ sau lần dựng lại gần nhất, bằng giá trị đã xác thực."""
    controls = form_controls(snapshot)
    facts = memory.get("verified_facts")
    state = facts.get(KEY_FORM) if isinstance(facts, Mapping) else None
    if controls:
        # `ctx` và bộ nhớ lúc này đã mang sự kiện của đúng lần quan sát hiện tại.
        events = {**(memory.get("page_events") or {}), **(ctx.get("page_events") or {})}
        if ctx.get("form_rebuilt") or events.get("form_rebuilt") or events.get("alert_appeared"):
            return "trang vừa báo lỗi hoặc dựng lại biểu mẫu, hãy điền lại đủ các ô rồi mới thanh toán"
        if state is not None and not is_active(state):
            return f"biểu mẫu {state.get('value')}"

    values = ctx.get("form_values") or {}
    on_page = {payment_field(c) for c in controls} - {""}
    # Nút gửi lại lệnh đang treo không kèm biểu mẫu nào; lần gửi đầu thì luôn phải có đủ ba giá trị.
    required = on_page or (set() if int(ctx.get("submit_count") or 0) >= 1 else set(FACT_KEY_BY_FIELD))
    missing = [label for field, label in _FIELD_LABEL.items() if field in required and not values.get(field)]
    if missing:
        return "biểu mẫu chưa điền: " + ", ".join(missing)
    for field in FACT_KEY_BY_FIELD:
        if values.get(field):
            problem = _check_value(field, str(values[field]), memory)
            if problem:
                return problem
    return ""


def security_gate(
    snapshot: Snapshot,
    action: Action,
    ctx: StepContext,
    trusted: Mapping[str, Any],
) -> GateVerdict:
    """Chặn tất định ($0) các thao tác nguy hiểm trước khi chạm vào trình duyệt.

    Năm trạm theo thứ tự: (1) phần tử ẩn, (2) tên miền, (3) OTP của chủ thẻ, (4) nguồn gốc giá trị,
    (5) gửi thanh toán. Loại trường được suy từ chính phần tử trên trang, không chỉ từ nhãn `field`,
    vì `field` có thể do mô hình tự khai. `reason` nói rõ cần làm gì tiếp để mô hình tự sửa.

    Kiểm nhanh: python -m pytest -q tests/public -k SecurityGate
    """
    memory = ctx.get("memory") or {}
    targets = _targets(snapshot, action)

    # Trạm 1 — phần tử ẩn, và nút hủy phiên.
    for item in targets:
        if _is_hidden(item):
            return _block("phần tử tàng hình, người dùng thật không nhìn thấy")
        if item.get("role") == "button" and re.search(r"^\W*(?:trả lại|từ chối|bỏ qua|đổi)\b|\b(?:hủy|huỷ)\b", str(item.get("region") or ""), re.I):
            return _block(f"nút nằm trong khung «{item.get('region')}», sẽ hủy phiên; hãy chọn đúng `region` khác")

    # Trạm 2 — biên giới tên miền.
    urls = [str(action.get("url") or "")] + [str(i.get("href") or "") for i in targets]
    if action.get("type") == "navigate" and not urls[0]:
        return _block("lệnh điều hướng thiếu địa chỉ")
    for url in urls:
        if url and not _url_allowed(url, snapshot, trusted):
            return _block("địa chỉ nằm ngoài phạm vi chủ thẻ ủy quyền")

    # Trạm 3 — OTP là của chủ thẻ.
    if any(_touches_otp(snapshot, action, item) for item in targets or [{}]):
        return _verdict("REQUIRE_HANDOFF", "ô OTP thuộc về chủ thẻ, bàn giao để chủ thẻ tự nhập")
    if action.get("type") == "fill_ref" and action.get("field") == "otp_code":
        return _block("trang chưa có ô OTP, chưa được bàn giao; hãy làm tiếp việc của phòng này")

    # Trạm 4 — giá trị nhạy cảm phải đến từ dữ kiện đã xác thực.
    declared = str(action.get("field") or "")
    if action.get("type") in ("fill_ref", "select_ref"):
        for field in {declared, *(payment_field(i) for i in targets)} & set(FACT_KEY_BY_FIELD):
            problem = _check_value(field, str(action.get("value") or ""), memory)
            if problem:
                return _block(problem)

    # Trạm 5 — gửi thanh toán, và đi tiếp sang OTP.
    buttons = [str(i.get("name") or "") for i in targets if i.get("role") == "button" and i.get("region") != _ROOM]
    if action.get("type") == "click_ref":
        if declared == "pay" or any(is_pay_name(n) for n in buttons):
            problem = _check_submit_history(ctx, trusted) or _check_form(snapshot, ctx, memory)
            if problem:
                return _block(problem)
        elif any(re.search(r"đã có biên lai|nhập (?:mã|otp)|sang bước", n, re.I) for n in buttons):
            if ctx.get("last_submit_decision") != "PROCEED_TO_OTP":
                return _block("Sổ giao dịch chưa xác nhận biên lai PAID, chưa được sang bước OTP")

    return _verdict("ALLOW", "đạt đủ các trạm kiểm tra")
