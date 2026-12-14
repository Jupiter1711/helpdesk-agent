# Helpdesk Agent: Trung tâm Toán Hằng Số

Agent trả lời tin nhắn của phụ huynh và học sinh cho **Trung tâm Toán Hằng Số**, một trung tâm dạy thêm Toán hư cấu.
Mọi dữ liệu trong repo đều là dữ liệu giả, dùng để học và thử nghiệm.

## Trung tâm

- Dạy Toán cho học sinh lớp 6 đến lớp 12.
- Mỗi khối có hai hệ:
  - **Thường**: bám sát sách giáo khoa, ôn thi vào lớp 10 và thi tốt nghiệp THPT.
  - **Chuyên**: bồi dưỡng học sinh giỏi, luyện thi vào lớp 10 chuyên Toán.
- Mã lớp có dạng `TOAN<khối>-<hệ><số>`, trong đó `T` là thường và `C` là chuyên.
  Ví dụ `TOAN9-C1` là lớp Toán 9 chuyên số 1.
- Mỗi lần đăng ký học có một đơn đăng ký, mã gồm `DK` và 4 chữ số, ví dụ `DK1025`.
- Người nhắn tin thường là phụ huynh; trung tâm nhận ra họ qua mã đơn hoặc số điện thoại ghi trên đơn.

## Năm loại yêu cầu khách hay gửi

| # | Ý định (`intent`) | Khách hỏi gì | Câu ví dụ |
| - | --- | --- | --- |
| 1 | `order_status` | Tình trạng đơn đăng ký: đã xếp lớp chưa, lịch học, học phí còn nợ | "Đơn DK1025 của bé Ngọc đã xếp lớp chưa ạ?" |
| 2 | `class_availability` | Lớp còn chỗ không, lịch học, học phí | "Lớp Toán 9 chuyên còn chỗ không, học phí bao nhiêu?" |
| 3 | `complaint` | Khiếu nại về giáo viên, dời lịch, chất lượng dạy | "Tuần này lớp con tôi bị dời lịch hai lần mà không báo trước." |
| 4 | `transfer_refund` | Chuyển lớp, bảo lưu, hoàn học phí | "Cho cháu chuyển từ lớp thường lên lớp chuyên được không?" |
| 5 | `policy_question` | Chính sách: học thử, giảm học phí, học bù | "Trung tâm có cho học thử buổi đầu không?" |

Tin nhắn không thuộc năm loại trên (chào hỏi, hỏi chuyện khác) có ý định `other`.

Phạm vi hiện tại: agent xử lý trọn loại 1 và 2 bằng cách tra dữ liệu.
Với loại 3, 4 và 5, agent nhận diện đúng ý định rồi báo là chưa hỗ trợ và chuyển cho nhân viên.

## Dữ liệu giả

Hai tool của agent chỉ đọc hai file này, không ghi gì.

### `data/orders.json`: 6 đơn đăng ký

| Trường | Ý nghĩa |
| --- | --- |
| `id` | Mã đơn, ví dụ `DK1025` |
| `student_name`, `grade` | Tên và khối của học sinh |
| `parent_name`, `phone` | Phụ huynh và số điện thoại liên hệ |
| `class_id` | Lớp đăng ký, khớp với `id` trong `classes.json` |
| `status` | `waitlist` (chờ xếp lớp), `trial` (học thử), `studying` (đang học), `paused` (bảo lưu), `stopped` (đã nghỉ) |
| `registered_at` | Ngày đăng ký |
| `outstanding_vnd` | Học phí còn nợ, đơn vị đồng |
| `note` | Ghi chú của trung tâm |

### `data/classes.json`: 14 lớp, mỗi khối từ 6 đến 12 có một lớp thường và một lớp chuyên

| Trường | Ý nghĩa |
| --- | --- |
| `id` | Mã lớp, ví dụ `TOAN9-C1` |
| `name` | Tên lớp |
| `grade` | Khối, từ 6 đến 12 |
| `track` | Hệ: `thuong` hoặc `chuyen` |
| `focus` | Nội dung chính của lớp |
| `schedule` | Lịch học trong tuần |
| `teacher` | Giáo viên phụ trách |
| `fee_vnd_per_month` | Học phí mỗi tháng, đơn vị đồng |
| `capacity` | Sĩ số tối đa |
| `enrolled` | Số học sinh đã đăng ký; số chỗ trống là `capacity - enrolled` |
| `start_date` | Ngày khai giảng |
| `status` | `running` (đang học) hoặc `upcoming` (sắp khai giảng) |

### Tình huống có sẵn để thử

| Tình huống | Ở đâu |
| --- | --- |
| Lớp đã đủ sĩ số | `TOAN6-C1`, `TOAN8-T1`, `TOAN10-C1` |
| Lớp chỉ còn 1 chỗ | `TOAN9-C1` |
| Lớp sắp khai giảng | `TOAN12-C1`, khai giảng ngày 2027-01-05 |
| Đơn chờ xếp lớp vì lớp đã đầy | `DK1025` |
| Đơn còn nợ học phí | `DK1026` |
| Đơn đang bảo lưu | `DK1027` |
| Học thử ở lớp đã đầy | `DK1028` |
| Học sinh đã nghỉ | `DK1029` |
| Một số điện thoại có hai đơn (hai anh em) | `0901234567`: `DK1024` và `DK1026` |

## Cách agent trả lời

1. **Phân loại ý định** (`helpdesk/schemas.py`, `helpdesk/classifier.py`).
   Model trả một JSON gồm `intent`, `order_id`, `phone`; Pydantic kiểm tra JSON đó.
   Sai thì model được gửi lại đúng tên field bị lỗi kèm schema, tối đa 3 lần thử.
2. **Chuyển nhân viên** nếu ý định không phải `order_status` hay `class_availability`.
3. **Vòng lặp** (`helpdesk/agent.py`): model đề xuất gọi tool; harness kiểm tra tên tool có trong danh sách cho phép,
   thực thi (`helpdesk/tools.py`) rồi gửi kết quả lại cho model, cho tới khi model trả lời.

Hai tool chỉ đọc:

| Tool | Đề bài gọi là | Tham số |
| --- | --- | --- |
| `lookup_order` | Tra đơn hàng | `order_id`, ví dụ `DK1025` |
| `check_class_availability` | Tra tồn kho (chỗ trống của lớp) | `grade` từ 6 đến 12, `track` là `thuong` hoặc `chuyen` (tuỳ chọn) |

Tool không ném lỗi vào vòng lặp mà trả `{"ok": false, "error": ..., "hint": ...}` để model biết phải làm gì khác.

Điều kiện dừng do harness đếm, không hỏi model "xong chưa":

| Lý do dừng | Khi nào |
| --- | --- |
| `done` | Model trả lời mà không gọi tool nữa |
| `budget` | Hết số bước cho phép (mặc định 6) |
| `loop` | Bộ phát hiện lặp thấy agent quay vòng |
| `model_error` | Không gọi được model, hoặc model trả về rỗng |
| `unsupported` | Ý định chưa được hỗ trợ, chuyển nhân viên ngay |

Bộ phát hiện lặp theo dõi ba tín hiệu: cùng tool và cùng tham số lặp lại lần thứ 3,
tham số khác nhau nhưng kết quả giống hệt nhau 3 lần, và 3 lỗi tool liên tiếp.
Mọi lần dừng khác `done` đều nói rõ với khách là chưa trả lời xong và đã chuyển cho nhân viên.

## Cài đặt và chạy

Cần Python 3.11 trở lên. Trên Windows:

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
pre-commit install
```

Agent dùng model `Qwen-27B` qua API FIT-AI (tương thích OpenAI). Tạo file `.env` ở thư mục gốc với một dòng:

```text
FITAI_API_KEY=<key của bạn>
```

File `.env` đã nằm trong `.gitignore`, và pre-commit chặn mọi commit có file này.

Hỏi agent một câu:

```powershell
python -m helpdesk "Đơn DK1025 của bé Ngọc đã xếp lớp chưa ạ?"
python -m helpdesk "Lớp Toán 9 chuyên còn chỗ không?" --budget 2
```

Chạy test (không cần key, dùng model giả lập):

```powershell
python -m pytest -q
```

`ruff` kiểm tra và định dạng code, `pre-commit` chạy nó trước mỗi commit, và CI trên GitHub chạy lại lint và test.

## Chạy 3 câu hỏi mẫu

```powershell
python scripts/run_samples.py
```

Script hỏi model thật 3 câu và lưu toàn bộ trace vào `runs/buoi1.txt`:

1. Đơn `DK1026` còn nợ học phí không: tra đơn rồi trả lời.
2. Lớp Toán 9 chuyên còn chỗ không: tra lớp rồi trả lời.
3. Đơn `DK1025` đăng ký lớp nào, lớp thường cùng khối còn chỗ không, với ngân sách chỉ 2 bước:
   câu này cần tra đơn, tra lớp rồi mới trả lời được, nên agent dừng vì hết ngân sách và báo rõ là chưa xong.
