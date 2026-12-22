"""Khung kịch bản kiểm thử liên chức năng đầu-cuối (End-to-End) BlueMoon v2.0.

Gợi ý kế thừa `BlueMoonTestCase` từ `tests.base` khi triển khai.

Danh sách 5 kịch bản liên chức năng cần xây dựng:
1. Kịch bản 01 — Vòng đời cư dân mới:
   BQT tạo căn hộ trống -> Gán hộ gia đình (UC05) -> Cư dân tự đăng ký tài khoản (UC02)
   -> Đăng nhập (UC01) -> Cập nhật SĐT/Email kiểm tra đồng bộ SSOT (UC03)
   -> Đổi mật khẩu -> Đăng xuất và đăng nhập lại bằng mật khẩu mới.
2. Kịch bản 02 — Chu trình tài chính hợp nhất v2.0:
   BQT thêm phương tiện (UC23) -> Import thu hộ Điện/Nước/Internet (UC25)
   -> Chốt kỳ hợp nhất & tự phát hành thông báo (UC26 + UC14) -> Xác minh UC25 tự khóa HTTP 409
   -> Cư dân xem thông báo & nộp phí VietQR (UC15–UC16) -> BQT phê duyệt (UC18)
   -> Xem biên lai điện tử -> Thống kê 3 nhóm & xuất Excel (UC27).
3. Kịch bản 03 — Chu trình đóng góp tự nguyện:
   BQT tạo quỹ mới tự gửi thông báo (UC12) -> Cư dân ủng hộ 2 lần (UC17)
   -> Xác minh KPI chờ xác nhận -> BQT duyệt 1 & từ chối 1 (UC19)
   -> Kiểm tra KPI cập nhật lại & xuất Excel ma trận Hộ - Quỹ (UC22).
4. Kịch bản 04 — Đổi đơn giá gửi xe & bảo toàn lịch sử:
   BQT đổi đơn giá xe máy tại UC12 -> Cư dân thấy dự phí mới tức thì (UC24)
   -> Chốt kỳ 12/2026 -> Đổi giá lần 2 -> Chốt kỳ 01/2027
   -> Xác minh hóa đơn 2 kỳ giữ nguyên unit_price_snapshot độc lập.
5. Kịch bản 05 — Hộ chuyển đi & tái sử dụng biển số:
   Hộ đang có xe ACTIVE và tài khoản cư dân -> BQT ghi nhận MOVE_OUT (UC06)
   -> Xác minh căn hộ về VACANT, Trigger tự hủy xe INACTIVE, khóa đăng nhập tài khoản cũ (UC01)
   -> BQT đăng ký lại biển số đó cho hộ gia đình khác (UC23).
"""
