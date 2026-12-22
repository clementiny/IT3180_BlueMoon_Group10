"""Khung kiểm thử tích hợp phân hệ Hộ gia đình, Căn hộ & Nhân khẩu (UC05–UC11).

Gợi ý kế thừa `BlueMoonTestCase` từ `tests.base` khi triển khai.

Các nội dung cần kiểm thử:
1. Mở đầy đủ các trang quản lý của BQT (/residents/households, /residents/members,
   /residents/temporary, /residents/search) không lỗi HTTP 500 và sạch nhãn kỹ thuật UCxx.
2. Xuất Excel danh sách nhân khẩu (/residents/export?mode=resident) trả tệp .xlsx hợp lệ.
3. Trang /residents/my-household (UC11) của Cư dân ở chế độ chỉ đọc và cô lập theo đúng hộ;
   Cư dân bị chặn HTTP 403 khi truy cập các trang quản lý của BQT.
4. UC05 — Thêm căn hộ trống (VACANT), lọc theo trạng thái VACANT, cập nhật diện tích/loại
   căn hộ và gán hộ gia đình vào căn trống sau này.
5. UC06 — Biến động cấp hộ: Hộ chuyển đi (MOVE_OUT), Đổi chủ hộ (CHANGE_HEAD) và Tách hộ
   (SPLIT) sang căn trống; chặn Chủ hộ mới dưới 18 tuổi và ngày chuyển đi nhỏ hơn ngày đến.
6. UC07 & UC08 — Quản lý nhân khẩu: trẻ dưới 14 tuổi được phép để trống CCCD; người từ đủ
   14 tuổi bắt buộc CCCD 12 chữ số; không cho xóa trắng CCCD hoặc giảm trực tiếp Chủ hộ.
7. UC09 — Vòng đời hồ sơ tạm trú / tạm vắng: chặn ngày kết thúc quá khứ, gia hạn (> hạn cũ),
   kết thúc hồ sơ, tái đăng ký không nhân bản Resident và lazy-sync hồ sơ quá hạn.
8. UC10 — Tra cứu đa tiêu chí theo Hộ gia đình và theo Nhân khẩu (trạng thái, khoảng ngày biến động).
"""
