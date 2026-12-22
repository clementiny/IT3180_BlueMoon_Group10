"""Khung kiểm thử hợp đồng giao diện HTML cho toàn bộ các trang BQT và Cư dân.

Gợi ý kế thừa `BlueMoonTestCase` từ `tests.base` khi triển khai.

Các nội dung cần kiểm thử:
1. Quét toàn bộ danh sách route GET của BQT (17 trang) và Cư dân (10 trang):
   - Trả HTTP 200, không có lỗi giao diện hay rò rỉ mã kỹ thuật UC01..UC29.
   - Mọi thẻ <form method="post"> đều chứa trường bảo mật name="csrf_token".
2. Bảo toàn dữ liệu biểu mẫu & mở lại modal khi nhập sai validation:
   - Modal thêm hộ gia đình (/residents/households/create).
   - Modal tạo quỹ tự nguyện mới (/fees/categories/create).
   - Modal sửa đơn giá Phí dịch vụ (/fees/categories/<id>/update).
   - Biểu mẫu gửi thông báo (/fees/notifications/send).
   - Xác minh hiển thị thông báo lỗi inline (.is-invalid), giữ nguyên dữ liệu đúng và tự gọi bsModal.show().
3. Tách trang tài khoản & điều hướng Header:
   - /auth/profile chỉ chứa biểu mẫu hồ sơ cá nhân; /auth/change-password chỉ chứa biểu mẫu đổi mật khẩu.
   - Logo BlueMoon trỏ về /, menu Tổng quan trỏ về /dashboard, không còn mục điều hướng thừa.
   - Các nút nhắc nợ trên billing_periods và categories dùng openQuick*FromBtn(this) an toàn.
"""
