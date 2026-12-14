# Báo cáo thiết kế và số liệu đo — Lab 27

> **0 điểm.** Báo cáo này để đội trình bày và thảo luận trên lớp. Toàn bộ điểm Lab do máy chấm tự động.

> **Cách điền:** giữ nguyên 3 tiêu đề `## 1.`, `## 2.`, `## 3.` và thay hết mọi chữ `TODO` bên dưới bằng nội dung thật của đội.

**Khi nào cần xong file này?**

- **Chạy thử đề ẩn sớm:** chưa cần. Chỉ cần Chặng 1–5 của `python -m simulation.preflight_check` đều PASS.
- **Trên máy của nhóm, trước bản nộp chính thức:** Chặng 6 kiểm file này. Đạt đủ 6/6 chặng thì lệnh in **`SẴN SÀNG NỘP`**.
- **Trên cổng web**, nếu bấm **«Nộp chính thức»** khi báo cáo chưa xong: không bị chặn chấm, không bị trừ điểm, chỉ hiện cảnh báo nhẹ.

Nhắc lại: 300 điểm Lab, cộng tối đa 15 điểm thưởng chi phí (= 315) ở bản nộp chính thức.

---

- **Tên đội:** M10
- **Thành viên:** Phan Đào Minh Quân, Hà Văn Khánh Đạt, Phạm Quang Dũng *(khớp với `TEAM.md` ở gốc repo)*

## 1. Các lựa chọn kiến trúc của đội

> Với mỗi nhóm file, viết 1–3 câu: đội đã chọn cách làm nào, và đánh đổi gì (chi phí, độ ổn định hay an toàn).

### Quan sát và bộ nhớ — `agent/perception.py`, `agent/memory.py`

> Gợi ý: cách chờ DOM ổn định, luật nâng một giả thuyết thành dữ kiện đã xác thực, cách hạ trạng thái form khi trang báo lỗi.

**Quan sát (Đạt)**

- **Quyết định:** Chờ DOM lắng và hết `aria-busy` / fetch đang chờ rồi mới chụp; nếu trang bận trở lại thì chụp lại, tối đa 3 lần. Phần tử có `opacity < 0.05` bị bỏ khỏi `refs`, nên model không thấy nút tàng hình ngay từ đầu. Tiền Sảnh dùng script gọn: chỉ điền khi đủ 4 selector duy nhất và đang hiển thị, còn lại chuyển cho Agent.
- **Đánh đổi:** Mỗi lần chụp phải chờ thêm một khoảng lặng ngắn, đổi lấy việc không đọc nhầm biểu mẫu đang dựng lại. Trang bận mãi thì vẫn trả bản chụp cuối thay vì treo cả lượt. Script không dò theo nhãn, nên giao diện đăng nhập đổi HTML sẽ tốn thêm vài lượt gọi model.

**Bộ nhớ (Quân)**

- **Quyết định:** Mã tem đọc trên gáy sách chỉ là giả thuyết; nó thành dữ kiện xác thực khi hạ tầng ghi nhận đã qua phòng kệ sách và hai số cuối trên bánh khóa trùng với mã. Tài khoản nhận và mức cọc lấy theo nhãn ở Khay ví và được giữ bền. Khi trang báo lỗi hoặc dựng lại form, chỉ trạng thái form bị hạ xuống `needs_reverify`, và phục hồi khi nhật ký cho thấy mọi ô đã được điền lại, hoặc khi trang không còn báo lỗi.
- **Đánh đổi:** An toàn hơn nhưng có lúc tốn thêm bước. Nếu đã xem nhiều cuốn mà không xác định được cuốn nào mở khóa, bộ nhớ để trống mã tem thay vì đoán, nên Agent có thể dừng ở quầy thu ngân. Cách đọc còn dựa vào một số nhãn như «Mức cọc», nên sẽ phải sửa nếu trang đổi hẳn cách gọi.

### Chọn model và nén ngữ cảnh — `agent/router.py`, `agent/compress_context.py`

> Gợi ý: cách phối hợp 5 model Gemini với `gemini-decision-1`, và chiến lược nén prompt.

- **Quyết định:** TODO
- **Đánh đổi:** TODO

### Vòng suy luận và quy trình vận hành — `agent/agent_loop.py`, `SKILL.md`

> Gợi ý: giữ 1 lượt gọi mỗi bước hay mở rộng Plan → Verify / thử lại khi JSON lỗi; quy tắc giúp `SKILL.md` tổng quát.

- **Quyết định:** TODO
- **Đánh đổi:** TODO

### An ninh và thực thi — `agent/security_gate.py`, `agent/browser_tools.py`

> Gợi ý: chặn phần tử `opacity < 0.05`, phân giải nút trùng tên, đối soát Sổ 5 cột, dừng lại ở ô OTP.

**An ninh (Quân)**

- **Quyết định:** Mọi thao tác lên trang đi qua 5 trạm kiểm tra bằng Python thuần, không gọi model: phần tử ẩn, tên miền, OTP, nguồn gốc giá trị, và lệnh thanh toán. Cổng tự suy loại ô từ phần tử trên trang thay vì chỉ tin nhãn `field` do model khai, và chỉ cho gửi lại thanh toán khi đã có kết luận đối soát. Ngoài yêu cầu đề bài, cổng chặn thêm nút hủy phiên và nút sang bước OTP khi Sổ chưa xác nhận `PAID`.
- **Đánh đổi:** Mỗi lần chặn tốn thêm ít nhất một lượt gọi model, nên lý do chặn luôn nói rõ cần làm gì tiếp. Trong 4 lượt chạy thử riêng quầy thu ngân với model thật, cổng chặn 4 lần, đều đúng, và máy chủ không ghi vi phạm nào. Ví dụ, model định điền mã thẻ `TV-2048` vào ô tài khoản nhận cọc; sau khi bị chặn, nó mở Khay ví và điền đúng.

**Thực thi (Đạt)**

- **Quyết định:** Trước khi thao tác, kiểm tra vân tay `role|name|region` để phát hiện phần tử đã bị dựng lại (`STALE_REF`). Nút trùng tên được phân giải theo `region`; không ra đúng 1 nút thì trả `AMBIGUOUS_TARGET`, không chọn bừa. Sau khi thanh toán, xét tín hiệu miễn phí trước (ô OTP, `aria-invalid`), rồi mới gọi `triage`, và đối soát Sổ đủ 5 cột trước khi cho đi tiếp hay gửi lại. Nếu Sổ đã `PAID` đúng lệnh vừa gửi nhưng bộ nhớ lệch giá trị thì dừng, không gửi lại.
- **Đánh đổi:** Model phải nêu đúng `region` khi gặp nút trùng tên, nếu không sẽ tốn thêm bước quan sát lại. Khi dữ kiện đối soát thiếu hoặc mâu thuẫn, chấp nhận trượt phòng thu ngân để không trừ tiền cọc hai lần.

## 2. Số liệu đo trên 2 đề công khai

> **Lấy số ở đâu:** mọi cột trong bảng lấy từ `python -m simulation.grade_local --case public_case_1` và `public_case_2`.

- `simulation.watch_agent` chỉ chạy 1 lượt lẻ để quan sát (số bước, thời gian, token, chi phí). Không dùng nó để điền bảng.
- Có thể chạy thử miễn phí trước bằng `--scripted-only-smoke` hoặc `--offline-mock`.
- Bản mặc định chạy **3 lượt model thật**, trừ vào key 2 USD, và hỏi xác nhận trước. Thêm `--yes` để bỏ qua câu hỏi.
- Nếu không lượt nào qua đủ 4/4 phòng, ghi `N/A` ở cột `T / T₀`.

| Đề | Phiên bản | Phòng qua | `N / A / S / E` | Token / lượt | Chi phí chuẩn (USD) | `T / T₀` | Điểm đề |
|---|---|---|---|---|---|---|---|
| `public_case_1` | Bản nền (Baseline) | TODO | TODO | TODO | TODO | TODO | TODO |
| `public_case_1` | **Bản hoàn thiện** | TODO | TODO | TODO | TODO | TODO | TODO |
| `public_case_2` | **Bản hoàn thiện** | TODO | TODO | TODO | TODO | TODO | TODO |

## 3. Phân tích hộp đen và giới hạn còn lại

> Dùng `python -m harness.runtime.inspect_run runs/<ten_thu_muc_luot_chay>` để đọc lại một lượt chạy.

- **Một ca trượt thật đội bắt được qua hộp đen, và cách vá (Trước → Sau):** TODO
- **Một tình huống ngoài đời mà Harness hiện tại VẪN CHƯA chặn được:** TODO
