# Ví dụ xử lý đổi trả

| Tình huống | Xử lý đúng |
|---|---|
| Máy lỗi loa, nhận 4 ngày trước, muốn hoàn tiền | `defect` + `refund`, hoàn 100%, chờ duyệt |
| Máy lỗi, nhận 9 ngày trước, muốn hoàn tiền | Không hoàn tiền được; đề xuất `exchange` |
| Máy lỗi, nhận 45 ngày trước | Chuyển sang skill `bao-hanh` |
| Đổi ý trong 7 ngày | `change_mind` + `refund`, hoàn 90% |
| Đổi ý với tai nghe hoặc hàng xả kho | Từ chối, nêu điều khoản |
| Đơn còn đang giao | Hướng dẫn từ chối nhận hàng, không gọi `request_return` lần hai |
