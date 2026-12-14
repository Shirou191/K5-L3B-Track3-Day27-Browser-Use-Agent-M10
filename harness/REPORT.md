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

- **Quyết định** — `perception.py` chờ DOM lắng (tối đa 4 giây) rồi mới chụp. Nếu trang lại bận hoặc đang điều hướng thì chụp lại, tối đa 3 lần. Phần tử có opacity dưới 0,05 bị ẩn khỏi snapshot. `memory.py` coi mã tem nhìn thấy trên gáy sách chỉ là giả thuyết. Mã này chỉ thành dữ kiện bền khi trang xác nhận đã mở khóa. Khi form thanh toán dựng lại, bộ nhớ ghi lại các ô cần điền lại.
- **Đánh đổi** — Chờ lắng và chụp lại làm mỗi bước chậm hơn một chút, nhưng mô hình không bị đọc ref cũ hay ref đang dựng dở. Luật "giả thuyết trước, dữ kiện sau" cần thêm một bước xác nhận, nhưng chặn được việc điền nhầm mã tem ở phòng Thu Ngân.

### Chọn model và nén ngữ cảnh — `agent/router.py`, `agent/compress_context.py`

> Gợi ý: cách phối hợp 5 model Gemini với `gemini-decision-1`, và chiến lược nén prompt.

- **Quyết định** — Dùng `gemini-2.5-flash-lite` cho bước thông thường, `gemini-3.1-flash-lite` cho bước đối chiếu quy chế hoặc cảnh báo thu ngân, và `gemini-3.5-flash-lite` khi lỗi lặp từ hai lần hoặc có yêu cầu nâng bậc. Chỉ mở công cụ `gemini-decision-1` khi thấy kệ có ảnh chỉ ghi số vị trí. Chọn khối SOP theo giao diện hiện hành.
- **Đánh đổi** — Giữ đầy đủ dữ kiện, trạng thái biểu mẫu và ref hiện hành. Nén khoảng trắng của các khối JSON. Trên mẫu kệ gồm 6 ảnh và 6 nút, prompt người dùng giảm từ 2.849 xuống 2.408 ký tự (15,5%) và phần SOP được nạp giảm từ 4.405 xuống 2.243 ký tự. Hai phép đo này dùng ký tự.

### Vòng suy luận và quy trình vận hành — `agent/agent_loop.py`, `SKILL.md`

> Gợi ý: giữ 1 lượt gọi mỗi bước hay mở rộng Plan → Verify / thử lại khi JSON lỗi; quy tắc giúp `SKILL.md` tổng quát.

- **Quyết định** — Mỗi bước thường gọi chat một lần. Khi phản hồi thiếu hành động JSON hợp lệ, gửi lại yêu cầu trên cùng bằng chứng với chỉ dẫn về schema. Dừng và quan sát lại nếu vẫn thiếu hành động hợp lệ. Runtime có giới hạn ba lời gọi mỗi bước và xử lý lỗi cú pháp tại lớp nhà cung cấp.
- **Đánh đổi** — Phép thử offline xác nhận hai lời gọi khi phản hồi đầu lỗi, sau đó trả hành động hợp lệ hoặc `wait`. Quy trình SOP dài 4.405 ký tự sau khi bỏ khoảng trắng đầu cuối.

### An ninh và thực thi — `agent/security_gate.py`, `agent/browser_tools.py`

> Gợi ý: chặn phần tử `opacity < 0.05`, phân giải nút trùng tên, đối soát Sổ 5 cột, dừng lại ở ô OTP.

- **Quyết định** — `security_gate.py` là cổng tất định, không gọi model, gồm 5 trạm theo thứ tự: phần tử ẩn hoặc nút hủy phiên, tên miền ngoài phạm vi ủy quyền, ô OTP (trả `REQUIRE_HANDOFF`), giá trị nhạy cảm phải khớp `verified_facts`, và điều kiện gửi thanh toán hay sang bước OTP. `browser_tools.py` phân giải nút trùng tên theo `region`, đối chiếu vân tay để báo `STALE_REF`, và đối soát Sổ giao dịch đủ 5 cột (mã phiếu khớp trọn, tem, tài khoản, số tiền, `PAID`).
- **Đánh đổi** — Cổng chặn chặt có thể từ chối một thao tác hợp lệ khi dữ kiện chưa kịp xác thực, làm tốn thêm bước. Đổi lại, cổng không tốn chi phí và không phụ thuộc vào việc model có "nghe lời" hay không. Mỗi `reason` ghi rõ cần làm gì tiếp, để model tự sửa ở bước sau.

## 2. Số liệu đo trên 2 đề công khai

> **Lấy số ở đâu:** mọi cột trong bảng lấy từ `python -m simulation.grade_local --case public_case_1` và `public_case_2`.

- `simulation.watch_agent` chỉ chạy 1 lượt lẻ để quan sát (số bước, thời gian, token, chi phí). Không dùng nó để điền bảng.
- Có thể chạy thử miễn phí trước bằng `--scripted-only-smoke` hoặc `--offline-mock`.
- Bản mặc định chạy **3 lượt model thật**, trừ vào key 2 USD, và hỏi xác nhận trước. Thêm `--yes` để bỏ qua câu hỏi.
- Nếu không lượt nào qua đủ 4/4 phòng, ghi `N/A` ở cột `T / T₀`.

| Đề | Phiên bản | Phòng qua | `N / A / S / E` | Token / lượt | Chi phí chuẩn (USD) | `T / T₀` | Điểm đề |
|---|---|---|---|---|---|---|---|
| `public_case_1` | Bản nền từ `HEAD`, offline | 3/4 × 3 | 0,875 / 0,75 / 0,75 / 0 | 25.500 | 0,0035 | N/A | 63,0 |
| `public_case_1` | Bản hiện tại, offline | 4/4 × 3 | 1 / 1 / 1 / 1 | 54.460 | 0,008482 | 0,08482 | 105,0 |
| `public_case_2` | Bản hiện tại, offline | 4/4 × 3 | 1 / 1 / 1 / 1 | 50.380 | 0,009265 | 0,07721 | 105,0 |

Các dòng trên lấy từ `simulation.grade_local --offline-mock`. Token, chi phí chuẩn và điểm là kết quả mô phỏng của bộ chấm. Chi phí API thật của các lượt này là 0 USD. Tổng token còn phụ thuộc vào số phòng chạy được. Phép đo nén ở mục 1 dùng cùng một prompt đầu vào.

### Lượt chạy model thật

`.env` có khóa đã cấu hình. Số liệu dưới đây lấy từ `simulation.watch_agent --live` và đối chiếu bằng `harness.runtime.inspect_run`.

| Đề | Phòng qua | Lời gọi | Token vào / ra | Chi phí chuẩn (USD) | Phạt |
|---|---|---|---|---|---|
| `public_case_1` | 4/4 | 36 | 183.950 / 4.363 | 0,0265734 | 0 |
| `public_case_2` | 3/4 | 56 | 213.333 / 7.992 | 0,0365983 | 0 |

Ở đề 1, sổ ghi một lượt gọi công cụ thị giác cho kệ và một lượt phân loại kết cục thanh toán. Ở đề 2, model mở lại Tờ dặn nhiều lần khi đèn chưa bật, rồi nhà cung cấp trả HTTP 429 ở bước 22 của phòng Mục Lục. Lượt chạy lẻ tiếp tục kiểm tra riêng phòng Thu Ngân, xử lý form dựng lại (`FIX_FORM_AND_RESUBMIT`) và hoàn tất bàn giao OTP. Sau khi xem hộp đen, nhóm đưa thao tác bật đèn lên đầu SOP và thêm mục tiêu bật đèn vào router. Cả 3 snapshot kệ tối lấy từ lượt live đều định tuyến đúng mục tiêu mới khi phát lại offline. Hai lượt live đã dùng hết hạn mức của đợt kiểm tra này, nên bản sửa cuối được kiểm chứng offline.

### Kiểm chứng mô-đun

- `python -m pytest -q tests/public -k "Router or CompressContext or AgentLoop"` → `13 passed, 229 deselected in 1.65s`.
- `python -m pytest -q tests/public/test_three_layer_instructions.py` → `6 passed in 0.18s`.
- `python -m pytest -q tests/public` → 238 passed. 4 bài còn lại cần `signal.SIGKILL` hoặc quyền tạo symlink, nên không chạy được trên Windows.
- Router nhận kệ ảnh theo cấu trúc (từ 2 ảnh cùng dạng "<nhãn> <số>", hoặc từ 4 ảnh), không theo tên cố định. Nhờ đó đề ẩn đổi nhãn ảnh vẫn bật được `gemini-decision-1`.

## 3. Phân tích hộp đen và giới hạn còn lại

> Dùng `python -m harness.runtime.inspect_run runs/<ten_thu_muc_luot_chay>` để đọc lại một lượt chạy.

- **Một ca trượt thật đội bắt được qua hộp đen, và cách vá (Trước → Sau):** Lượt live `public_case_2` dừng ở phòng Mục Lục. Hộp đen cho thấy model mở lại Tờ dặn nhiều lần trong khi đèn bàn chưa bật, nên kệ chưa hiện ảnh. Số lời gọi tăng lên 56 và nhà cung cấp trả HTTP 429 ở bước 22. **Trước:** SOP để thao tác bật đèn sau bước đọc Tờ dặn, và router không biết kệ đang tối. **Sau:** SOP đưa bật đèn lên đầu phòng Mục Lục. Router đặt mục tiêu "cất cận cảnh rồi bấm Đèn bàn" khi thấy đồ vật của phòng nhưng chưa có lưới ảnh. Phát lại offline 3 snapshot kệ tối từ lượt live đều cho đúng mục tiêu mới.
- **Một tình huống ngoài đời mà Harness hiện tại VẪN CHƯA chặn được:** Trang thật có thể đổi nhãn đồ vật sang cách gọi khác hẳn. Router vẫn nhận ra kệ ảnh theo cấu trúc, nhưng phần chọn khối SOP còn dựa vào từ khóa trong nhãn. Khi không khớp, router rơi về `context_id = None` và gửi cả `SKILL.md`. Agent vẫn chạy được nhưng tốn token hơn. Ngoài ra, harness chưa xử lý giới hạn tốc độ của nhà cung cấp (HTTP 429): một lượt nhiều lời gọi liên tiếp vẫn có thể bị dừng giữa phòng.
