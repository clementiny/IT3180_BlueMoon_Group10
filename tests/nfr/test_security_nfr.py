"""Khung kiểm thử phi chức năng Bảo mật: NFR-001, NFR-002, NFR-003 và yêu cầu SRS Mục 4.1.

Gợi ý kế thừa `BlueMoonTestCase` từ `tests.base` khi triển khai.

Các nội dung cần kiểm thử:
1. NFR-001 — Bắt buộc xác thực & thu hồi sau đăng xuất:
   - Khách chưa đăng nhập truy cập các route quản lý/cư dân bị chuyển hướng 302 về /auth/login.
   - Sau POST /auth/logout, truy cập lại /dashboard bị từ chối và chuyển hướng về /auth/login.
2. NFR-002 & SRS 4.1 — Băm mật khẩu & chống dò mật khẩu:
   - Toàn bộ tài khoản băm bcrypt với cost factor >= 10, không lưu văn bản thuần.
   - Không lộ trạng thái tài khoản hết hiệu lực khi nhập sai mật khẩu (Account Enumeration).
   - Khóa tạm 15 phút sau 5 lần đăng nhập sai liên tiếp trên cùng cặp (username, IP).
   - Lớp rate-limit IP (bật config_overrides = {"RATELIMIT_ENABLED": True}): trả HTTP 429 khi vượt ngưỡng.
3. NFR-003 — Phân quyền 2 chiều & chống truy xuất chéo hộ (IDOR):
   - Cư dân bị chặn HTTP 403 trên mọi route BQT; BQT bị chặn HTTP 403 trên mọi route riêng Cư dân.
   - Cư dân hộ khác bị chặn HTTP 403 khi xem chứng từ (/payments/proof/<id>),
     biên lai (/payments/receipt/<id>), thông báo (/payments/notifications/<id>) và bỏ qua ?household_id=.
4. Bảo mật bổ sung SRS 4.1:
   - Chặn POST thiếu hoặc sai mã CSRF (HTTP 400).
   - Phiên tự hết hạn sau > 30 phút không thao tác (giả lập session["last_activity"]).
   - Chặn Open Redirect ở tham số next của /auth/login.
   - Chặn tệp tải lên giả mạo magic bytes và tệp vượt giới hạn 5 MB (413/302).
"""
