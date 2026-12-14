"""Mô-đun [2] — Quan sát DOM & Cây WAI-ARIA thuần túy (`harness/agent/perception.py`, 0 phụ thuộc `memory`)."""
from __future__ import annotations

from typing import Any

from harness.runtime.agent_dom import aria_tree, collect_raw, wait_dom_settled
from harness.runtime.types import MAX_SNAPSHOT_CHARS, RefItem, Snapshot

# Ngưỡng opacity dưới mức này được xem là phần tử tàng hình (bẫy giao diện ẩn khỏi mắt người dùng)
INVISIBLE_OPACITY = 0.05

# Số lần chụp lại tối đa khi trang vẫn bận ngay sau khi đã chờ lắng (mỗi lần chờ có timeout riêng)
MAX_CAPTURE_ATTEMPTS = 3
SETTLE_TIMEOUT_MS = 4000


def _collect_settled(page: Any, snap_id: str) -> dict[str, Any]:
    """Chờ DOM lắng rồi chụp; chụp lại nếu trang bận trở lại đúng lúc chụp hoặc đang điều hướng.

    Luôn có điểm dừng: hết số lần thử thì trả bản chụp cuối cùng thay vì treo cả lượt chạy.
    """
    raw: dict[str, Any] | None = None
    for attempt in range(MAX_CAPTURE_ATTEMPTS):
        wait_dom_settled(page, timeout_ms=SETTLE_TIMEOUT_MS)
        try:
            raw = collect_raw(page, snap_id)
        except Exception:  # noqa: BLE001 — trang chuyển hướng giữa lúc chụp
            if attempt == MAX_CAPTURE_ATTEMPTS - 1:
                raise
            page.wait_for_load_state("load")
            continue
        if not raw.get("busy") and not raw.get("pending_fetch"):
            break
    assert raw is not None  # vòng lặp chỉ thoát khi đã chụp được, nếu không đã ném lỗi ở trên
    return raw


def observe_page(page: Any, seq: int) -> Snapshot:
    """Thu thập `Snapshot` DOM/WAI-ARIA sạch từ trình duyệt (tách biệt hoàn toàn khỏi Working Memory).

    Kiểm nhanh riêng tệp này:
      python -m pytest -q tests/public -k Perception   # $0

    - Chờ DOM lắng và hết `aria-busy` / fetch đang chờ trước khi chụp.
    - Bỏ mọi phần tử có `opacity < 0.05` khỏi `refs` để mô hình không thấy nút bẫy.
    - `fingerprint` (`role|name|region`) giữ nguyên để `execute_action` phát hiện `STALE_REF`.
    """
    snap_id = f"s{seq}"
    raw = _collect_settled(page, snap_id)

    refs: list[RefItem] = []
    for it in raw["items"]:
        if float(it.get("opacity", 1.0)) < INVISIBLE_OPACITY:
            continue
        refs.append({
            "ref": it["ref"],
            "role": it["role"],
            "name": it["accessible_name"],
            "region": it["region"],
            "in_dialog": it["in_dialog"],
            "tag": it["tag"],
            "input_type": it["input_type"],
            "native_id": it["native_id"],
            "autocomplete": it["autocomplete"],
            "aria_invalid": it["aria_invalid"],
            "described_by": it["described_by"],
            "options": it["options"],
            "checked": it["checked"],
            "href": it["href"],
            "src": it["src"],
            "opacity": it["opacity"],
            "bbox": it["bbox"],
            "fingerprint": it["fingerprint"],
        })

    return {
        "snapshot_id": snap_id,
        "refs": refs,
        "text": str(raw.get("text") or "")[:MAX_SNAPSHOT_CHARS],
        "ax_tree": aria_tree(page),
        "alerts": list(raw.get("alerts") or []),
        "statuses": list(raw.get("statuses") or []),
        "url": str(raw.get("url") or ""),
    }
