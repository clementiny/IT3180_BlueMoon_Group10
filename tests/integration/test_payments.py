"""Khung kiểm thử tích hợp phân hệ Thanh toán, Đóng góp & Đối soát 2 bước (UC15–UC19).

Gợi ý kế thừa `BlueMoonTestCase` từ `tests.base` khi triển khai.

Các nội dung cần kiểm thử:
1. UC15 — Cổng Cư dân xem thông báo, công nợ & lịch sử:
   - Mở /payments/obligations, /payments/mandatory, /payments/voluntary, /payments/history sạch nhãn UCxx.
   - Chi tiết thông báo dẫn đúng liên kết thanh toán (period_id / fee_type_id).
   - Bảng kê công nợ hiển thị chính xác công thức v2.0 và tổng tiền.
2. UC16 & UC17 — Thanh toán phí bắt buộc & Đóng góp tự nguyện trực tuyến:
   - Nộp phí bắt buộc trực tuyến sinh giao dịch PENDING (chưa trừ công nợ cho đến khi BQT duyệt).
   - Đóng góp tự nguyện kèm tải ảnh PNG hợp lệ (sinh bytes động) và kiểm tra header X-Content-Type-Options: nosniff
     khi xem chứng từ qua /payments/proof/<id>.
   - Từ chối tệp giả mạo định dạng (kiểm tra magic bytes) và giữ nguyên dữ liệu biểu mẫu đã nhập.
3. UC18 & UC19 — Thu trực tiếp & Đối soát 2 bước (BQT):
   - Phê duyệt giao dịch phí bắt buộc & đóng góp tự nguyện chuyển trạng thái CONFIRMED.
   - Từ chối giao dịch bắt buộc nhập lý do từ chối.
   - Mở biên lai điện tử CONFIRMED hiển thị đúng trạng thái; mở biên lai chưa xác nhận không bị HTTP 403.
   - Thu trực tiếp nhập số tiền không hợp lệ (ví dụ "abc") báo lỗi tiếng Việt, không lộ traceback/invalid literal.
"""
