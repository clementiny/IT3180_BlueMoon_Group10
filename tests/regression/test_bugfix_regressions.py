"""Khung kiểm thử hồi quy xác minh các lỗi đã khắc phục (ánh xạ Báo cáo lỗi Chương 8).

Gợi ý kế thừa `BlueMoonTestCase` từ `tests.base` khi triển khai.

Các nhóm lỗi cần kiểm tra hồi quy:
1. Nhóm múi giờ & lập kỳ thu (BUG-USR / BUG-ADM):
   - Quy đổi UTC sang giờ Việt Nam (UTC+7), tránh lệch 7 giờ.
   - Bấm Xem trước kỳ thu 12/2026 không bị lỗi TypeError (HTTP 500).
   - Admin mở biên lai của giao dịch chưa xác nhận không bị HTTP 403.
2. Nhóm rà soát QA hộ khẩu, nhân khẩu & nhắc nợ:
   - Chặn nhập Tầng không ghi rõ số tầng (ví dụ "Tầng trệt").
   - Chặn Họ tên chủ hộ chứa số hoặc ký tự đặc biệt.
   - Cho phép tái sử dụng email của tài khoản đã vô hiệu hóa khi cập nhật hộ.
   - Chặn ngày chuyển đi nhỏ hơn ngày chuyển đến.
   - Giữ nguyên trường dân tộc khi cập nhật nhân khẩu (ví dụ dân tộc Tày).
   - Chặn tách hộ khi Chủ hộ mới dưới 18 tuổi.
   - Nút nhắc nợ từ trang lập kỳ gửi thành công và cư dân đang nợ nhận được thông báo.
3. Nhóm đồng bộ KPI "Chờ BQT xác nhận" (6 tình huống):
   - 0 giao dịch chờ duyệt -> KPI = 0 đ trên cả /payments/obligations và /dashboard.
   - Cộng dồn đúng nhiều giao dịch đóng góp tự nguyện đang chờ duyệt.
   - Cộng dồn đúng đồng thời phí bắt buộc + đóng góp tự nguyện, không tính trùng.
   - Giảm đúng khi BQT phê duyệt hoặc từ chối từng giao dịch và về 0 đ khi xử lý hết.
"""
