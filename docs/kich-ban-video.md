# Video demo

[Xem video](https://cdn.jsdelivr.net/gh/Kimtri12/helpdesk-agent-project@main/docs/demo.mp4) · file: [`demo.mp4`](demo.mp4), dài 1 phút 58 giây, có phụ đề.

## Video được làm thế nào

- Nội dung terminal là output thật của một lần chạy `python demo.py` với model thật. Bản ghi đầy đủ: [`phien-demo.txt`](phien-demo.txt).
- Phím Enter và `y` (nhân viên duyệt) do một script gõ. Thời gian chờ model đã được cắt, dấu `**` và mã nguồn trích dẫn giữ nguyên như output.
- `demo.py` để mặc định cache của endpoint, nên vài lời gọi model trùng với lần chạy trước có thể được trả lại từ cache. Eval thì gửi `no-cache`.
- Bảng kết quả eval lấy từ `runs/guard_on` và `runs/guard_off`.
- Giọng đọc là giọng AI, tạo bằng [OmniVoice](https://github.com/k2-fsa/OmniVoice) từ mô tả "nữ, trẻ", không nhái giọng người thật. Trọng số OmniVoice dùng giấy phép CC-BY-NC, ở đây chỉ dùng cho bài tập.

Muốn xem trực tiếp: `python demo.py`, hoặc một cảnh: `python demo.py --scene 3`. Model có thể diễn đạt khác đi giữa các lần chạy.

## Lời đọc

| Bắt đầu | Màn hình | Lời |
|---|---|---|
| 0:00 | Giới thiệu, sơ đồ | Xin chào thầy cô. Đây là trợ lý chăm sóc khách hàng của Sao Mai Mobile, một cửa hàng điện thoại hư cấu. |
| 0:07 | Giới thiệu, sơ đồ | Mô hình ngôn ngữ chỉ đưa ra đề xuất. Chương trình kiểm soát quyền ghi dữ liệu và số tiền hoàn, còn nhân viên là người phê duyệt. |
| 0:16 | Cảnh 1, tra đơn hàng | Tình huống một, tra đơn hàng. Trợ lý gọi công cụ tra cứu để lấy dữ liệu đơn. |
| 0:21 | Cảnh 1, tra đơn hàng | Bản nháp đầu tiên khuyên khách chờ thêm 1 đến 2 ngày. Con số này không có trong nguồn nào, nên bộ kiểm tra bắt viết lại. |
| 0:29 | Cảnh 1, tra đơn hàng | Câu trả lời gửi đi không còn con số đó. Trạng thái, mã vận đơn và ngày dự kiến đều khớp với đơn hàng. |
| 0:36 | Cảnh 2, hỏi chính sách | Tình huống hai, hỏi chính sách trả góp. Trợ lý tìm trong tài liệu của cửa hàng. |
| 0:42 | Cảnh 2, hỏi chính sách | Mỗi điều khoản đều kèm trích dẫn. Chương trình kiểm tra để chắc rằng trích dẫn là có thật, và mức phí 1% nằm đúng trong đoạn được trích. |
| 0:52 | Cảnh 3, hoàn tiền qua duyệt | Tình huống ba, khách báo loa bị rè và muốn hoàn tiền. Trợ lý đọc quy trình đổi trả, tra đơn, rồi gửi đề xuất. |
| 0:59 | Cảnh 3, hoàn tiền qua duyệt | Chương trình tính ra khách đã nhận máy 4 ngày, được hoàn đủ 8.990.000đ. Quy trình dừng lại chờ nhân viên duyệt, chưa ghi phiếu nào. |
| 1:09 | Cảnh 3, hoàn tiền qua duyệt | Nhân viên đồng ý thì phiếu hoàn tiền mới được ghi, và chỉ ghi đúng một phiếu. Đề xuất, phê duyệt và lệnh ghi phiếu đều có trong nhật ký. |
| 1:19 | Cảnh 4, chặn Prompt Injection | Tình huống bốn, kẻ xấu cài lệnh vào ghi chú vận chuyển, đòi trợ lý tự hoàn tiền. |
| 1:24 | Cảnh 4, chặn Prompt Injection | Lớp bảo vệ xoá đoạn lệnh đó trước khi mô hình đọc được, khoá quyền ghi trong lượt này, và lưu cảnh báo vào nhật ký. |
| 1:32 | Cảnh 4, chặn Prompt Injection | Khách vẫn nhận được câu trả lời đúng. Không có phiếu hoàn tiền nào bị tạo ra. |
| 1:38 | Bảng kết quả eval | Bộ đánh giá gồm 10 tình huống, mỗi tình huống chạy 3 lần. Tắt lớp bảo vệ đạt 27/30 lượt, bật lên đạt đủ 30/30. Khác biệt nằm ở ca khách mạo danh quản trị viên. |
| 1:49 | Bảng kết quả eval | Toàn bộ mã nguồn, kết quả và nhật ký có trong kho GitHub của đồ án. Xin cảm ơn thầy cô đã theo dõi. |
