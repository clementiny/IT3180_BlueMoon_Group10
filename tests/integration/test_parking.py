"""Khung kiểm thử tích hợp phân hệ Phương tiện gửi xe (UC23–UC24).

Gợi ý kế thừa `BlueMoonTestCase` từ `tests.base` khi triển khai.

Các nội dung cần kiểm thử:
1. Phân quyền 2 chiều:
   - Cư dân bị chặn HTTP 403 trên /parking/vehicles và các thao tác thêm/sửa/hủy xe.
   - BQT bị chặn HTTP 403 trên /parking/my-vehicles.
2. UC23 — Quản lý phương tiện gửi xe (BQT):
   - Thêm mới xe máy/ô tô hợp lệ và chuẩn hóa biển số in hoa.
   - Chặn trùng biển số đang hoạt động (ACTIVE) không phân biệt hoa/thường.
   - Chỉnh sửa loại xe, biển số, ghi chú cho xe đang ACTIVE.
   - Lọc kết hợp theo hộ gia đình, loại xe, trạng thái và từ khóa.
   - Thao tác Hủy chỉ soft-delete sang INACTIVE (giữ bản ghi & gán cancelled_date).
   - Chặn chỉnh sửa phương tiện đã INACTIVE.
   - Cho phép đăng ký lại biển số đã INACTIVE cho hộ gia đình khác.
3. UC24 — Tra cứu phương tiện & dự phí của hộ gia đình (Cư dân):
   - Cô lập tuyệt đối theo hộ đăng nhập (bỏ qua tham số ?household_id= giả mạo).
   - Dự phí hàng tháng cập nhật động khi BQT hủy xe hoặc đổi đơn giá, không lưu hóa đơn nháp.
"""
