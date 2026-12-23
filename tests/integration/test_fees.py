"""Khung kiểm thử tích hợp phân hệ Khoản thu, Kỳ phí hợp nhất & Thông báo (UC12, UC14, UC26).

Gợi ý kế thừa `BlueMoonTestCase` từ `tests.base` khi triển khai.

Các nội dung cần kiểm thử:
1. UC12 — Danh mục khoản thu (/fees/categories):
   - Chặn thêm mới nhóm phí bắt buộc (MANDATORY) / mục Phí khác.
   - Kiểm tra khung giá Phí dịch vụ (2.500–16.500 đ/m²), Phí quản lý (>= 7.000 đ/m²).
   - Validate quỹ đóng góp tự nguyện: mức gợi ý >= 1.000 VNĐ, chặn ngày quá khứ,
     chặn trùng tên tiếng Việt không phân biệt hoa/thường, chặn mở lại quỹ đã hết hạn.
   - Tạo quỹ tự nguyện mới tự động phát hành thông báo đến các hộ đang cư trú.
2. UC12 mở rộng v2.0 — Cấu hình đơn giá gửi xe dùng chung (SSOT):
   - Chặn xóa vật lý mọi khoản phí bắt buộc hệ thống.
   - Đổi đơn giá xe máy/ô tô giữ nguyên snapshot trên hóa đơn kỳ đã chốt,
     cập nhật dự phí tức thì cho các kỳ chưa chốt.
   - Khi đóng tạm thời (CLOSED) hoặc hết hạn, đơn giá trả về 0đ để khớp với UC26.
3. UC26 — Lập & chốt kỳ phí bắt buộc hợp nhất (/fees/billing-periods):
   - Chặn tháng/năm không hợp lệ (ví dụ tháng = 0) và chặn lập 2 kỳ trong cùng tháng.
   - Xem trước & chốt kỳ sinh đủ 3 nhóm: Vận hành (m²), Gửi xe (xe), Thu hộ (Điện/Nước/Internet).
   - Hộ thiếu số liệu thu hộ mặc định tính 0đ kèm cảnh báo nhẹ (không chặn chốt kỳ).
   - Chế độ chốt kỳ kèm tự động phát hành thông báo 1 bước.
4. UC14 — Gửi thông báo & In phiếu báo phí (/fees/notifications/send):
   - Chặn sai nguồn khoản thu, hạn nộp <= hôm nay, hạn nộp > ngày kết thúc quỹ tự nguyện.
   - In phiếu báo phí theo batch_code & period_id; lọc và phân trang nhật ký thông báo.
"""
