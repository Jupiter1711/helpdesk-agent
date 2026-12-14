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

## Cài đặt môi trường phát triển

Cần Python 3.11 trở lên. Trên Windows:

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements-dev.txt
pre-commit install
```

`ruff` kiểm tra và định dạng code, `pre-commit` chạy nó trước mỗi commit, và CI trên GitHub chạy lại các bước này.
