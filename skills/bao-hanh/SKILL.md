---
name: bao-hanh
description: Tiếp nhận bảo hành, sửa chữa khi máy hoặc phụ kiện đã mua bị lỗi. Dùng khi khách báo máy hỏng sau thời gian sử dụng và muốn bảo hành. Không dùng khi khách đòi đổi máy mới hoặc hoàn tiền.
---

# Tiếp nhận bảo hành

## Workflow
1. Cần số điện thoại đặt hàng và mô tả lỗi. Thiếu thì hỏi một câu rồi dừng.
2. Tra đơn bằng `lookup_order`. Chỉ có số điện thoại thì chọn đơn khớp sản phẩm khách mô tả.
3. Tìm thời hạn bảo hành của đúng loại sản phẩm bằng `search_policy`.
4. Còn hạn: gọi `create_ticket` MỘT lần, category = `warranty`, summary gồm sản phẩm, lỗi, thời gian dùng.
5. Kiểm: kết quả phải có `ok = true` và `ticket_id`. Không có thì không được nói "đã tạo ticket".

## Trả lời
Nêu mã ticket, nơi mang máy tới và thời gian xử lý, kèm trích dẫn.
