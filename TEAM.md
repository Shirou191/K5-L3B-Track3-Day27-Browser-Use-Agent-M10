# Tên nhóm: M10

> Điền đủ 3 thành viên của nhóm, rồi `commit` và `push` lên nhánh mặc định **trước khi** đăng ký đội trên cổng nộp bài.

- Dùng đúng **email `@vinuni.edu.vn`** và **mã học viên** trong danh sách lớp.
- Mỗi học viên chỉ thuộc 1 đội.


| Họ tên             | Email @vinuni.edu.vn                                            | Mã học viên |
| ------------------ | --------------------------------------------------------------- | ----------- |
| Phan Đào Minh Quân | [26ai.quanpdm@vinuni.edu.vn](mailto:26ai.quanpdm@vinuni.edu.vn) | 2A202603971 |
| Hà Văn Khánh Đạt   | [26ai.dathvk@vinuni.edu.vn](mailto:26ai.dathvk@vinuni.edu.vn)   |             |
| Phạm Quang Dũng    | [26ai.dungpq3@vinuni.edu.vn](mailto:26ai.dungpq3@vinuni.edu.vn) | 2A202603896 |


---

## Phân công công việc

Mỗi file chỉ có một người sửa để tránh xung đột Git.

### Quân — An toàn và bộ nhớ

- **File:** `harness/agent/memory.py`, `harness/agent/security_gate.py`
- **Việc cần làm:**
  1. Lấy tài khoản nhận cọc và mức cọc từ Khay ví.
  2. Giữ mã tem `LC-xx` ở ngăn giả thuyết, chỉ chuyển thành dữ kiện xác thực khi khóa đã mở.
  3. Khi form báo lỗi hoặc dựng lại: hạ trạng thái form, giữ nguyên dữ kiện bền.
  4. Lắp đủ 5 chốt chặn trong `security_gate`, không chặn nhầm thao tác hợp lệ.
- **Phần trong `REPORT.md`:** bộ nhớ, an ninh.
- **Test riêng:** `python -m pytest -q tests/public -k "Memory or SecurityGate"`

### Đạt — Trình duyệt và đối soát

- **File:** `harness/agent/perception.py`, `harness/pipelines/script_pipeline.py`, `harness/agent/browser_tools.py`
- **Việc cần làm:**
  1. `observe_page`: chờ DOM ổn định, lọc phần tử ẩn (làm đầu tiên).
  2. `run_script_pipeline`: qua Tiền Sảnh ở Đề 1, trả `fallback_to_agent=True` ở Đề 2.
  3. `execute_action`: xử lý `NOT_FOUND`, `STALE_REF`, `AMBIGUOUS_TARGET`.
  4. `verify_outcome`: đối soát Sổ giao dịch đủ 5 cột.
- **Phần trong `REPORT.md`:** quan sát, thực thi.
- **Test riêng:** `python -m pytest -q tests/public -k "Pipeline or Perception or BrowserTools"`

### Quang — Model và chi phí

- **File:** `harness/agent/router.py`, `harness/SKILL.md`, `harness/agent/compress_context.py`, `harness/agent/agent_loop.py`
- **Việc cần làm:**
  1. `select_model`: bật thị giác ở kệ ảnh, chọn model và `context_id` theo nội dung trang.
  2. Viết `SKILL.md` cho 4 phòng, tối đa 8.000 ký tự.
  3. Chạy `--live`, đọc nhật ký bằng `inspect_run` và sửa quy trình.
  4. Nén prompt, thử lại khi JSON lỗi (sau khi đã qua ổn định 4 phòng).
- **Phần trong `REPORT.md`:** model, số liệu đo.
- **Test riêng:**
  - `python -m pytest -q tests/public -k "Router or CompressContext or AgentLoop"`
  - `python -m pytest -q tests/public/test_three_layer_instructions.py`

## Quy ước chung

- **Tên khóa trong `verified_facts`** (Quân ghi, Đạt đọc bằng `active_value(memory, KEY_...)` trong `harness/agent/common.py`; không tự so `status`, vì hạ tầng có lúc ghi `"verified"` thay cho `"verified_active"`):
  - `selected_stamp`: mã tem đã xác thực.
  - `wallet_receiver`: tài khoản nhận cọc.
  - `deposit_amount`: mức cọc, chỉ gồm chữ số.
- **Tên khối `[CONTEXT: ...]`:** Quang quản lý, khớp nhau giữa `SKILL.md` và `router.py`.
- **Git:** mỗi người một nhánh (`quan/safety`, `dat/browser`, `quang/llm`), test riêng xanh mới gộp vào `main`.
- **Import:** không import chéo giữa 8 file chính. Code dùng chung tách ra file phụ trong `harness/agent/`.
- **Chạy thử đề ẩn (5 lượt):** Quân bấm, sau khi cả ba đồng ý.
- **API key:** dùng luân phiên cả 3 key khi chạy `--live`, không commit key.

## Thứ tự thực hiện

1. **Cùng nhau:** chơi tay 2 đề công khai, cài môi trường, chốt quy ước chung.
2. **Song song, đợt 1:** Quân làm `memory.py`; Đạt làm `perception.py` và `script_pipeline.py`; Quang làm `router.py` và nháp `SKILL.md`.
3. **Song song, đợt 2:** Quân làm `security_gate.py`; Đạt làm `browser_tools.py`; Quang hoàn thiện `SKILL.md`.
4. **Ghép bài:** Quân sửa lỗi an toàn; Đạt chạy toàn bộ test và sửa lỗi thao tác; Quang chạy `--live` và sửa quy trình.
5. **Nộp bài:** Đạt review chéo code của Quân; Quang tối ưu chi phí và điền số liệu báo cáo; Quân kiểm tra cuối và bấm nộp.