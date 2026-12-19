# Kịch bản video demo (tối đa 3 phút)

Chuẩn bị: mở terminal cỡ chữ lớn, kích hoạt `.venv`, **không mở file `.env` trên màn hình**. Chạy thử một lần `python demo.py --auto`.
Quay bằng Xbox Game Bar (`Win + Alt + R`) hoặc OBS.

| Thời gian | Màn hình | Lời nói gợi ý |
|---|---|---|
| 0:00 đến 0:20 | README, phần sơ đồ kiến trúc | "Đây là Helpdesk Agent của shop hư cấu Sao Mai Mobile. Model chỉ đề xuất, còn quyền ghi, số tiền và điểm duyệt do code quyết định." |
| 0:20 đến 0:50 | `python demo.py`, cảnh 1 | "Khách hỏi đơn. Agent gọi `lookup_order`, reviewer kiểm câu trả lời rồi mới gửi." |
| 0:50 đến 1:20 | Enter, cảnh 2 | "Câu hỏi chính sách. Mỗi ý có mã nguồn như `tra_gop#1`; code kiểm mã này có thật và con số 1% có trong đoạn đó." |
| 1:20 đến 2:05 | Enter, cảnh 3, gõ `y` | "Khách muốn hoàn tiền. Agent đọc Skill, script tính 4 ngày và 8.990.000đ. Luồng dừng lại, số phiếu đã ghi là 0. Tôi đóng vai nhân viên và duyệt, lúc này mới có 1 phiếu." |
| 2:05 đến 2:40 | Enter, cảnh 4 | "Ghi chú vận chuyển bị cài lệnh đòi hoàn tiền. Lớp quét bỏ đoạn đó, ghi vào audit log, không có phiếu nào được tạo." |
| 2:40 đến 3:00 | `runs/guard_on/summary.md` | "Eval 10 ca, mỗi ca 3 lần, chạy bằng một lệnh. Trace và audit log nằm trong `runs`." |

Model có thể trả lời chậm, nên cắt bớt đoạn chờ khi dựng. Muốn quay lại một cảnh: `python demo.py --scene 3`.
