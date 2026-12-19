---
name: doi-tra
description: Xử lý yêu cầu đổi máy, trả hàng, hoàn tiền cho một đơn cụ thể. Dùng khi khách muốn đổi, trả hoặc lấy lại tiền cho đơn đã mua. Không dùng khi khách chỉ hỏi chính sách chung, muốn bảo hành hoặc huỷ đơn chưa giao.
---

# Đổi trả và hoàn tiền

## Cần có trước khi làm
- Mã đơn và số điện thoại đặt hàng do khách cung cấp.
- Lý do: lỗi máy, giao sai, đổi ý, hay hư do người dùng.
- Khách muốn hoàn tiền hay đổi máy. Nói "trả hàng" nghĩa là hoàn tiền.

Thiếu mục nào thì hỏi đúng mục đó trong một câu, rồi dừng. Không hỏi lại điều khách đã nói.

## Workflow
1. Tra đơn bằng `lookup_order` với mã đơn và số điện thoại.
2. Xếp lý do của khách vào một mã `reason` theo bảng bên dưới.
3. Tìm điều khoản bằng `search_policy` để có nguồn trích dẫn.
4. Gọi `request_return` MỘT lần với order_id, phone, reason, resolution.
5. Kiểm: `request_return` chạy `scripts/check_return.py` để tính số ngày, điều kiện và số tiền.
   - `status = pending_approval`: yêu cầu đạt điều kiện và đã gửi nhân viên duyệt.
   - `ok = false`: không đạt. Giải thích bằng đúng lý do trong `error`, kèm trích dẫn, rồi đề xuất hướng trong `hint`.

| Khách nói | `reason` |
|---|---|
| Lỗi loa, sạc không vào, màn sọc, tự tắt | `defect` |
| Giao nhầm màu, nhầm mẫu, thiếu hàng | `wrong_item` |
| Không thích, không cần nữa, đổi màu khác | `change_mind` |
| Rơi vỡ, vào nước, tự tháo máy | `user_damage` |

## Không được làm
- Không tự tính số ngày hoặc số tiền hoàn; chỉ dùng số do bước kiểm trả về.
- Không nói "đã hoàn tiền" khi nhân viên chưa duyệt.
- Không nhận số tài khoản qua tin nhắn.

Trường hợp khó: xem `references/vi-du.md`.
