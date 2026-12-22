"""Khung kiểm thử tích hợp phân hệ Thu hộ Điện – Nước – Internet (UC25).

Gợi ý kế thừa `BlueMoonTestCase` từ `tests.base` khi triển khai.

Các nội dung cần kiểm thử:
1. Tải tệp Excel mẫu (/utilities/bills/template-xlsx?period=YYYY-MM) trả tệp .xlsx hợp lệ.
2. Lưu trực tiếp bảng ma trận (/utilities/bills/save):
   - Ghi đúng số tiền Điện, Nước, Internet và ghi chú theo từng hộ.
   - Hộ để 0/0/0 không ghi chú giữ trạng thái "Chưa nhập" (không sinh dòng rỗng).
   - Xóa trắng hộ đã nhập về 0/0/0 không ghi chú quay về trạng thái "Chưa nhập".
3. Import tệp Excel (.xlsx) theo cơ chế All-or-Nothing (/utilities/bills/import):
   - Tạo dữ liệu .xlsx động trong bộ nhớ (openpyxl + BytesIO) từ tệp mẫu của hệ thống.
   - Import tệp hợp lệ cập nhật đúng dữ liệu vào bảng utility_bills.
   - Import tệp có 1 dòng lỗi (ví dụ số tiền âm) xen kẽ dòng hợp lệ: hủy toàn bộ lượt import,
     rollback không ghi đè dòng nào và báo rõ số dòng bị lỗi.
   - Import sai cấu trúc cột tiêu đề dòng 3 hoặc sai kỳ bị từ chối ngay.
4. Tự động khóa khi chốt kỳ (UC26):
   - Ngay sau khi chốt kỳ ở /fees/billing-periods/commit, giao diện /utilities/bills chuyển
     sang chế độ "Kỳ đã chốt phí — chỉ xem".
   - Các request POST /utilities/bills/save và /utilities/bills/import trả HTTP 409.
"""
