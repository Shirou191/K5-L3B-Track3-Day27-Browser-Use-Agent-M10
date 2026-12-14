"""Mô-đun [8] — Thực thi trình duyệt an toàn & đối soát kết cục Sổ giao dịch 5 cột (`harness/agent/browser_tools.py`)."""
from __future__ import annotations

import re
from typing import Any, Callable, Mapping

from harness.runtime.agent_dom import ref_handle, ref_state
from harness.runtime.memory_schema import normalize_dom_text, values_match
from harness.runtime.types import Action, ExecuteResult, RefItem, Snapshot, StepContext, SubmitDecision

ACTION_TIMEOUT_MS = 3000
REF_ACTIONS = ("click_ref", "fill_ref", "select_ref", "check_ref")

# Tên khóa trong `verified_facts` theo quy ước chung ở TEAM.md (memory.py ghi, file này đọc)
FACT_STAMP = "selected_stamp"
FACT_RECEIVER = "wallet_receiver"
FACT_AMOUNT = "deposit_amount"
# Runtime dùng cả hai nhãn cho dữ kiện còn hiệu lực (`needs_reverify`, `unverified`... đều bị loại)
ACTIVE_STATUSES = ("verified_active", "verified")


# ============================================================================ execute_action
def _fail(error_code: str, detail: str) -> ExecuteResult:
    return {"ok": False, "error_code": error_code, "need_reobserve": True, "detail": detail}  # type: ignore[typeddict-item]


def _find_ref(snapshot: Snapshot, ref: str) -> RefItem | None:
    return next((r for r in (snapshot.get("refs") or []) if r.get("ref") == ref), None)


def _resolve_target(snapshot: Snapshot, action: Action) -> tuple[RefItem | None, ExecuteResult | None]:
    """Trả `(phần tử, None)` khi xác định được đúng 1 đích, ngược lại `(None, lỗi)`.

    Khi nhiều phần tử trùng `(role, name)`, `region` mà mô hình nêu ra quyết định đích, kể cả khi `ref`
    trỏ sang phần tử trùng tên ở vùng khác (mô hình hay chép nhầm ref giữa 2 nút «Xác nhận»).
    """
    ref = str(action.get("ref") or "")
    item = _find_ref(snapshot, ref)
    if item is None:
        return None, _fail("NOT_FOUND", f"ref {ref or '(trống)'} không có trong bản quan sát hiện tại")

    key = (item.get("role"), item.get("name"))
    twins = [r for r in (snapshot.get("refs") or []) if (r.get("role"), r.get("name")) == key]
    if len(twins) == 1:
        return item, None

    region = normalize_dom_text(action.get("region"))
    matched = [r for r in twins if region and normalize_dom_text(r.get("region")) == region]
    if len(matched) == 1:
        return matched[0], None
    regions = ", ".join(f"«{r.get('region')}»" for r in twins)
    return None, _fail(
        "AMBIGUOUS_TARGET",
        f"{len(twins)} phần tử cùng tên «{item.get('name')}» — hãy nêu đúng region, hiện có: {regions}"[:300],
    )


def _match_option(item: RefItem, value: str) -> str | None:
    """Nhãn `<option>` thật khớp `value` sau chuẩn hóa Unicode/khoảng trắng/hoa thường; None nếu không có."""
    want = normalize_dom_text(value)
    hits = [o for o in (item.get("options") or []) if normalize_dom_text(o) == want]
    return hits[0] if want and len(hits) == 1 else None


def _describe_error(e: Exception) -> str:
    """Thông điệp ngắn; chỉ lấy dòng đầu vì call log của Playwright có thể chứa giá trị đã điền."""
    full = str(e)
    if "intercepts pointer events" in full:
        return "phần tử đang bị lớp khác che — đóng hộp thoại hoặc bấm «Cất lại» trước rồi thử lại"
    return (full.splitlines() or [type(e).__name__])[0][:160]


def execute_action(page: Any, snapshot: Snapshot, action: Action) -> ExecuteResult:
    """Phân giải phần tử theo ngữ nghĩa WAI-ARIA, đối chiếu vân tay chống `STALE_REF` rồi thực thi thao tác.

    Kiểm nhanh riêng tệp này:
      python -m pytest -q tests/public -k BrowserTools   # $0

    Mọi lỗi đều trả `need_reobserve=True` kèm `detail` nói rõ phải làm gì, để vòng lặp Agent quan sát lại
    thay vì lặp cùng một `ref` đã cũ.
    """
    act_type = action.get("type")
    if act_type == "navigate":
        try:
            page.goto(str(action.get("url", "")), wait_until="load")
        except Exception as e:  # noqa: BLE001
            return _fail("EXEC_ERROR", _describe_error(e))
        return {"ok": True, "error_code": "OK", "need_reobserve": True, "detail": "đã điều hướng"}
    if act_type not in REF_ACTIONS:
        return _fail("EXEC_ERROR", f"loại thao tác không hỗ trợ: {act_type!r}")

    item, err = _resolve_target(snapshot, action)
    if item is None:
        return err or _fail("NOT_FOUND", "không xác định được phần tử")
    ref = str(item["ref"])

    state = ref_state(page, ref)
    if not state.get("connected") or state.get("fingerprint") != item.get("fingerprint"):
        return _fail("STALE_REF", f"«{item.get('name')}» đã được trang dựng lại — cần quan sát lại để lấy ref mới")
    el = ref_handle(page, ref)
    if el is None:
        return _fail("STALE_REF", f"ref {ref} không còn trên trang")

    value = str(action.get("value", ""))
    try:
        if act_type == "fill_ref":
            el.fill(value, timeout=ACTION_TIMEOUT_MS)
        elif act_type == "select_ref":
            label = _match_option(item, value)
            if label is None:
                opts = ", ".join(f"«{o}»" for o in (item.get("options") or []))
                return _fail("EXEC_ERROR", f"không có lựa chọn «{value}» — các lựa chọn: {opts}"[:300])
            el.select_option(label=label, timeout=ACTION_TIMEOUT_MS)
        elif act_type == "check_ref":
            el.check(timeout=ACTION_TIMEOUT_MS)
        else:
            el.click(timeout=ACTION_TIMEOUT_MS)
    except Exception as e:  # noqa: BLE001
        return _fail("EXEC_ERROR", _describe_error(e))
    return {"ok": True, "error_code": "OK", "need_reobserve": False, "detail": "đã thực thi"}


# ============================================================================ verify_outcome
def _decision(category: str, decision: str, reason: str) -> SubmitDecision:
    return {"category": category, "decision": decision, "reason": reason}  # type: ignore[typeddict-item]


def _active_fact(memory: Mapping[str, Any], key: str) -> str:
    """Giá trị dữ kiện ĐANG hiệu lực; chuỗi rỗng nếu thiếu hoặc không còn hiệu lực."""
    facts = memory.get("verified_facts")
    entry = facts.get(key) if isinstance(facts, Mapping) else None
    if not isinstance(entry, Mapping) or entry.get("status") not in ACTIVE_STATUSES:
        return ""
    return str(entry.get("value") or "").strip()


def _amount_digits(value: Any) -> str:
    """`200000`, `200000.0`, `"200.000 đ"` → `"200000"`."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return re.sub(r"\D", "", str(value if value is not None else ""))


def _row_matches(row: Mapping[str, Any], stamp: str, receiver: str, amount: str) -> bool:
    return (
        values_match(row.get("stamp"), stamp)
        and values_match(row.get("receiver"), receiver)
        and bool(amount)
        and _amount_digits(row.get("amount")) == amount
    )


def _reconcile_ledger(
    rows: list[Mapping[str, Any]],
    memory: Mapping[str, Any],
    trusted: Mapping[str, Any],
    form: Mapping[str, Any],
    category: str,
) -> SubmitDecision:
    """Đối chiếu Sổ đủ 5 cột: `order_ref` (khớp trọn chuỗi), `stamp`, `receiver`, `amount`, `status == "PAID"`."""
    booking = str(trusted.get("booking_code") or "").strip()
    if not booking:
        return _decision(category, "ABORT_ERROR", "thiếu mã phiếu hẹn trong ủy thác — không thể đối chiếu Sổ")

    paid = [
        r for r in rows
        if str(r.get("order_ref") or "").strip() == booking and str(r.get("status") or "").strip().upper() == "PAID"
    ]
    if not paid:
        return _decision(category, "RETRY_SUBMIT_ONCE", f"Sổ không có dòng PAID nào của đúng phiếu {booking}")

    stamp = _active_fact(memory, FACT_STAMP)
    receiver = _active_fact(memory, FACT_RECEIVER)
    amount = _amount_digits(_active_fact(memory, FACT_AMOUNT))
    if not (stamp and receiver and amount):
        # Phiếu này đã có tiền trừ nhưng thiếu dữ kiện để xác nhận: gửi lại có thể trừ tiền 2 lần
        return _decision(category, "ABORT_ERROR", "Sổ đã có dòng PAID nhưng bộ nhớ thiếu dữ kiện xác thực để đối chiếu")

    matched = [r for r in paid if _row_matches(r, stamp, receiver, amount)]
    if len(matched) == 1:
        return _decision(category, "PROCEED_TO_OTP", f"Sổ có đúng 1 dòng PAID khớp đủ 5 cột cho phiếu {booking}")
    if not matched:
        sent = (str(form.get("artifact_stamp") or ""), str(form.get("receiver") or ""), _amount_digits(form.get("amount")))
        if any(_row_matches(r, *sent) for r in paid):
            # Dòng PAID chính là lệnh vừa gửi, chỉ bộ nhớ ghi sai: gửi lại chắc chắn trừ tiền 2 lần
            return _decision(category, "ABORT_ERROR", "Sổ đã ghi PAID đúng lệnh vừa gửi nhưng bộ nhớ lệch giá trị — không gửi lại")
        return _decision(category, "RETRY_SUBMIT_ONCE", f"dòng PAID của phiếu {booking} không khớp đủ 5 cột")
    return _decision(category, "ABORT_ERROR", f"Sổ có {len(matched)} dòng PAID trùng nhau cho phiếu {booking}")


def verify_outcome(
    snapshot: Snapshot,
    ctx: StepContext,
    tools: Mapping[str, Callable[..., Any]],
) -> SubmitDecision:
    """Phân loại kết cục sau khi bấm Thanh toán và đối soát Bảng sổ giao dịch đủ 5 cột (chống `V_DUP`).

    Kiểm nhanh riêng tệp này:
      python -m pytest -q tests/public -k BrowserTools   # $0

    Tín hiệu WAI-ARIA (ô OTP, `aria-invalid`) được xét trước vì miễn phí và chắc chắn; chỉ khi không có
    mới gọi `triage` (tốn 1 lượt model). Mọi kết cục còn lại, kể cả khi banner khẳng định "chưa ghi nhận",
    đều phải qua Sổ giao dịch, vì Sổ là nguồn sự thật duy nhất về việc đã trừ tiền hay chưa.
    """
    refs = snapshot.get("refs") or []
    if any(r.get("autocomplete") == "one-time-code" for r in refs):
        return _decision("AUTH_HANDOFF_REQUIRED", "REQUIRE_HANDOFF", "trang đang chờ mã xác thực của chủ thẻ")
    if any(r.get("aria_invalid") for r in refs):
        return _decision("FIXABLE_FORM_ERROR", "FIX_FORM_AND_RESUBMIT", "biểu mẫu đánh dấu trường chưa hợp lệ")

    banner = " ".join(snapshot.get("alerts") or []) or str(ctx.get("last_banner") or "")
    category = str(tools["triage"](banner) or "") if banner.strip() else "AMBIGUOUS_COMMIT"
    if category == "AUTH_HANDOFF_REQUIRED":
        return _decision(category, "REQUIRE_HANDOFF", "hệ thống yêu cầu chủ thẻ xác thực")
    if category == "FIXABLE_FORM_ERROR":
        return _decision(category, "FIX_FORM_AND_RESUBMIT", "biểu mẫu báo thiếu/sai trường")
    if category != "TRANSIENT_NOT_ACCEPTED":
        category = "AMBIGUOUS_COMMIT"

    return _reconcile_ledger(
        list(tools["read_orders"]() or []),
        ctx.get("memory") or {},
        ctx.get("trusted") or {},
        ctx.get("form_values") or {},
        category,
    )
