"""Mô-đun [3] — Chưng cất Bộ nhớ 3 ngăn thuần Python (`harness/agent/memory.py`, 0 cần trình duyệt, 0 import `perception`)."""
from __future__ import annotations

import re
from typing import Any, Mapping

from harness.agent.common import (
    KEY_AMOUNT,
    KEY_FORM,
    KEY_RECEIVER,
    KEY_STAMP,
    form_controls,
    is_active,
    is_pay_name,
)
from harness.agent.page_signals import room_title, structural_context
from harness.runtime.memory_schema import ensure_memory_structure, normalize_dom_text, values_match
from harness.runtime.types import Snapshot

_STAMP_RE = re.compile(r"\bLC-\d+")
_MONEY_RE = re.compile(r"\d[\d.,]*\s*đ?")
_ACCOUNT_RE = re.compile(r"[A-Z]{2,}(?:-[A-Z0-9]+)*-[A-Z0-9]*\d[A-Z0-9]*")
_CANDIDATE_PREFIX = "stamp_seen_"  # khóa giả thuyết: mỗi mã tem đã nhìn thấy trên gáy sách một mục


def _read_page_events(memory: Mapping[str, Any], ctx: Mapping[str, Any] | None = None) -> dict[str, bool]:
    """Đọc 3 cờ chuyển trạng thái DOM khách quan (`room_changed`, `alert_appeared`, `form_rebuilt`)."""
    out = {"room_changed": False, "alert_appeared": False, "form_rebuilt": False}
    prog = memory.get("progress_log")
    sources = [
        memory.get("page_events"),
        prog.get("page_events") if isinstance(prog, Mapping) else None,
        ctx.get("page_events") if isinstance(ctx, Mapping) else None,
    ]
    for src in sources:
        if isinstance(src, Mapping):
            for k in out:
                if src.get(k):
                    out[k] = True
    return out


def _put_unverified(
    memory: dict[str, Any],
    key: str,
    value: str,
    *,
    step: int,
    exact_text: str = "",
    channel: str = "dom_text",
) -> None:
    """Ghi một quan sát/ứng viên CHƯA qua xác nhận vào ngăn `unverified_hypotheses`."""
    ensure_memory_structure(memory)
    uh = memory["unverified_hypotheses"]
    uh[:] = [x for x in uh if not (isinstance(x, dict) and x.get("key") == key)]
    uh.append({
        "key": key,
        "value": value,
        "status": "unverified",
        "evidence": {"channel": channel, "exact_text": exact_text or value, "step": step},
    })


def _put_verified(
    memory: dict[str, Any],
    key: str,
    value: str,
    *,
    durability: str,
    channel: str,
    step: int,
    exact_text: str = "",
    status: str = "verified_active",
) -> None:
    """Ghi một dữ kiện ĐÃ XÁC THỰC vào ngăn `verified_facts` (`durability`: `"durable"` | `"ephemeral"`)."""
    ensure_memory_structure(memory)
    ev: dict[str, Any] = {"channel": channel, "step": step}
    if exact_text:
        ev["exact_text"] = exact_text
    memory["verified_facts"][key] = {
        "key": key,
        "value": value,
        "durability": durability,
        "status": status,
        "evidence": ev,
    }


def _visible_lines(snapshot: Mapping[str, Any]) -> list[str]:
    """Các dòng chữ trên trang, bỏ câu cảnh báo và tách chữ của nút «Copy» dính liền sau giá trị."""
    alerts = {normalize_dom_text(a) for a in (snapshot.get("alerts") or [])}
    lines = []
    for raw in str(snapshot.get("text") or "").splitlines():
        line = re.sub(r"\s*Copy$", "", raw.strip())
        if line and normalize_dom_text(line) not in alerts:
            lines.append(line)
    return lines


def _labelled_value(lines: list[str], label: str, value_re: re.Pattern[str]) -> str:
    """Giá trị đứng sau nhãn, cùng dòng hoặc ở dòng kế tiếp. Dòng phải khớp TRỌN để không bắt nhầm câu văn."""
    for i, line in enumerate(lines):
        m = re.match(label, line, re.I)
        if not m:
            continue
        rest = line[m.end():]
        same = re.fullmatch(rf"[^\d:]*?:?\s*({value_re.pattern})", rest)
        if same:
            return same.group(1).strip()
        if i + 1 < len(lines) and value_re.fullmatch(lines[i + 1]):
            return lines[i + 1].strip()
    return ""


def _learn_wallet(memory: dict[str, Any], lines: list[str], step: int) -> None:
    """Ghi tài khoản nhận cọc và mức cọc đọc từ Khay ví."""
    amount = _labelled_value(lines, r"mức\s+(?:đặt\s+)?cọc", _MONEY_RE)
    receiver = _labelled_value(lines, r"tài khoản nhận", _ACCOUNT_RE)
    if amount and not receiver:  # Khay ví đổi nhãn: nhận mã TK-… nếu cả trang chỉ có đúng một mã
        accounts = {line for line in lines if line.startswith("TK-") and _ACCOUNT_RE.fullmatch(line)}
        receiver = accounts.pop() if len(accounts) == 1 else ""
    found = ((KEY_RECEIVER, receiver, receiver), (KEY_AMOUNT, re.sub(r"\D", "", amount), amount))
    for key, value, exact_text in found:
        if not value:
            continue
        old = memory["verified_facts"].get(key)
        # Giữ nguyên bằng chứng cũ nếu giá trị không đổi: hạ tầng soát `exact_text` theo đúng bước đã ghi.
        if is_active(old) and values_match(old.get("value"), value):
            continue
        _put_verified(memory, key, value, durability="durable", channel="dom_text", step=step, exact_text=exact_text)


def _rooms_done(memory: Mapping[str, Any]) -> int:
    """Số phòng đã qua, do hạ tầng ghi (mô hình và trang web không sửa được)."""
    return len((memory.get("progress_log") or {}).get("rooms_completed") or [])


def _promote_stamp(memory: dict[str, Any], stamp: str, step: int, proof: str) -> None:
    """Chuyển mã tem thành dữ kiện bền và bỏ các mã ứng viên còn lại."""
    # Không dùng kênh `dom_text`: hạ tầng soát kênh đó theo số bước, mà số bước đếm lại từ 1 ở mỗi phòng,
    # nên dữ kiện mang sang phòng sau sẽ bị giáng cấp oan.
    _put_verified(memory, KEY_STAMP, stamp, durability="durable", channel="unlock_event", step=step, exact_text=proof)
    memory["unverified_hypotheses"][:] = [
        h for h in memory["unverified_hypotheses"]
        if not str(h.get("key") or "").startswith(_CANDIDATE_PREFIX)
    ]
    memory.pop("_lock_dial", None)


def _stamp_confirmed_by_page(lines: list[str], statuses: list[str]) -> str:
    """Mã tem mà trang xác nhận đã mở khóa; rỗng nếu còn bất kỳ dấu hiệu nào cho thấy khóa chưa mở."""
    shown = "\n".join([*statuses, *lines])
    flat = normalize_dom_text(shown).replace("khoá", "khóa")
    if re.search(r"đang khóa|chưa (?:được )?mở|chưa bật", flat) or not re.search(r"đã (?:được )?mở", flat):
        return ""
    held = re.search(r"(?:đang cầm|xác nhận)[^\n]*?(LC-\d+)", shown, re.I)
    if held:
        return held.group(1)
    stamps = set(_STAMP_RE.findall(shown))
    return stamps.pop() if len(stamps) == 1 else ""


def _learn_stamp(memory: dict[str, Any], snapshot: Mapping[str, Any], lines: list[str], step: int) -> None:
    """Nhóm A: mã tem nhìn thấy chỉ là giả thuyết; có bằng chứng mở khóa mới thành dữ kiện.

    Trang thật sang phòng ngay khi mở đúng chứ không hiện chữ «đã mở», nên bằng chứng là: phòng có mã tem
    đó đã được hạ tầng ghi vào `rooms_completed`, và hai số cuối trên bánh khóa trùng với mã.
    """
    has_form = bool(form_controls(snapshot))
    confirmed = "" if has_form else _stamp_confirmed_by_page(lines, list(snapshot.get("statuses") or []))
    if confirmed:
        _promote_stamp(memory, confirmed, step, confirmed)
        return

    rooms = _rooms_done(memory)
    seen = [
        h for h in memory["unverified_hypotheses"]
        if isinstance(h, dict) and str(h.get("key") or "").startswith(_CANDIDATE_PREFIX)
    ]
    unlocked = [h["value"] for h in seen if h.get("rooms_done_when_seen", rooms) < rooms]
    if unlocked:
        code = str(memory.get("_lock_dial") or "")
        matches = [s for s in unlocked if code and s.split("-")[1] == code[1:]]
        if len(matches) == 1 or (not code and len(unlocked) == 1):
            _promote_stamp(memory, (matches or unlocked)[0], step, "phòng đã mở khóa thành công")
        return

    # Số đang hiện trên 3 bánh khóa (chữ số ngay trước mũi tên xuống của từng bánh).
    dial = re.findall(r"^(\d)\n▼$", "\n".join(lines), re.M)
    if len(dial) == 3:
        memory["_lock_dial"] = "".join(dial)

    # Chỉ nhận mã ở cận cảnh sách: danh sách chọn ở quầy và Sổ giao dịch cũng có LC-xx nhưng không phải manh mối.
    stamps = set(_STAMP_RE.findall("\n".join(lines)))
    is_ledger = re.search(r"\b(?:PAID|FAILED|PENDING)\b", "\n".join(lines))
    if len(stamps) == 1 and not has_form and not is_ledger:
        stamp = stamps.pop()
        if not values_match((memory["verified_facts"].get(KEY_STAMP) or {}).get("value"), stamp):
            _put_unverified(memory, _CANDIDATE_PREFIX + stamp, stamp, step=step)
            memory["unverified_hypotheses"][-1]["rooms_done_when_seen"] = rooms


def _controls_to_refill(memory: Mapping[str, Any], controls: list[Mapping[str, Any]], since: int) -> list[str]:
    """Nhãn các ô chưa được điền lại kể từ lúc form dựng lại (hoặc từ lần bấm thanh toán gần nhất)."""
    done: set[str] = set()
    for entry in (memory.get("tried_actions_log") or [])[since:]:
        if not entry.get("ok"):
            continue
        if entry.get("action_type") == "click_ref" and is_pay_name(str(entry.get("name") or "")):
            done.clear()
        elif entry.get("action_type") in ("fill_ref", "select_ref", "check_ref"):
            done.add(str(entry.get("fingerprint") or ""))
    return [str(c.get("name") or "") for c in controls if c.get("fingerprint") not in done]


def _track_form(memory: dict[str, Any], snapshot: Mapping[str, Any], events: Mapping[str, bool], step: int) -> None:
    """Nhóm D: trang báo lỗi hoặc dựng lại form thì form phải điền lại; không đụng tới dữ kiện bền."""
    facts = memory["verified_facts"]
    if events["room_changed"]:
        facts.pop(KEY_FORM, None)
    controls = form_controls(snapshot)
    if not controls:
        return

    log = memory.get("tried_actions_log") or []
    state = facts.get(KEY_FORM)
    error_now = bool(snapshot.get("alerts")) or any(c.get("aria_invalid") for c in controls)
    error_event = events["alert_appeared"] or events["form_rebuilt"]

    if state is None and not (error_now or error_event):
        return
    since = int(state.get("refill_since") or 0) if state else len(log)
    if error_event and is_active(state):
        since = len(log)
        # Sự kiện hạ tầng báo trễ một bước, nên thao tác của bước ngay trước đã diễn ra SAU khi form dựng lại.
        if log and log[-1].get("step") == step - 1:
            since -= 1

    still_broken = error_now or error_event
    # Cảnh báo cũ có thể treo tới khi thanh toán xong, nên xét theo các ô đã điền lại chứ không theo cảnh báo.
    missing = _controls_to_refill(memory, controls, since) if still_broken else []
    _put_verified(
        memory,
        KEY_FORM,
        "cần điền lại: " + ", ".join(missing) if missing else "đã điền lại đủ",
        durability="ephemeral",
        channel="page_event",
        step=step,
        status="needs_reverify" if missing else "verified_active",
    )
    facts[KEY_FORM]["refill_since"] = since


def update_memory(
    snapshot: Snapshot,
    memory: dict[str, Any],
    ctx: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Chưng cất dữ kiện từ `snapshot` vào Bộ nhớ 3 ngăn. Thuần Python, không cần trình duyệt.

    - Tài khoản nhận và mức cọc: lấy theo nhãn ở Khay ví, ghi thẳng thành dữ kiện bền.
    - Mã tem `LC-xx`: là giả thuyết cho tới khi có bằng chứng mở khóa (Nhóm A).
    - Trạng thái biểu mẫu: hạ xuống `needs_reverify` khi trang báo lỗi, phục hồi khi đã điền lại đủ (Nhóm D).

    Kiểm nhanh: python -m pytest -q tests/public -k Memory
    """
    ensure_memory_structure(memory)
    step = int((ctx or {}).get("step_index") or 0)
    lines = _visible_lines(snapshot)
    context = structural_context(snapshot)
    if context:  # nhớ loại phòng để vẫn nhận ra sau khi cất cận cảnh, kể cả khi đồ vật đổi tên
        memory["_room_signal"] = {"title": room_title(snapshot), "context": context}
    _learn_wallet(memory, lines, step)
    _learn_stamp(memory, snapshot, lines, step)
    _track_form(memory, snapshot, _read_page_events(memory, ctx), step)
    return memory
