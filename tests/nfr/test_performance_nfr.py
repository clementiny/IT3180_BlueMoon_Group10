"""Khung kiểm thử phi chức năng Hiệu năng: NFR-004 (<= 2.000 ms) và NFR-005 (<= 5.000 ms).

Quy mô dữ liệu giả lập đề xuất (nạp 1 lần trong setUpClass trên SQLite tạm):
- ~100 căn hộ (95 hộ đang cư trú + 5 căn hộ trống)
- ~350–360 nhân khẩu
- ~120–130 phương tiện gửi xe đang hoạt động
- 6 kỳ phí đã chốt (2026-06 .. 2026-11) kèm hóa đơn & thanh toán
- Dữ liệu thu hộ Điện – Nước – Internet đầy đủ cho kỳ chưa chốt 2026-12

Các thao tác cần đo bằng time.perf_counter():
1. NFR-004 (ngưỡng <= 2.000 ms):
   - Đăng nhập BQT (UC01)
   - Tải Dashboard BQT
   - Danh sách hộ gia đình (UC05)
   - Tra cứu nhân khẩu (UC10)
   - Trạng thái đóng phí (UC20)
   - Công nợ cư dân (UC15)
2. NFR-005 (ngưỡng <= 5.000 ms):
   - Xem trước kỳ hợp nhất 12/2026 (UC26)
   - Chốt kỳ hợp nhất 12/2026 cho 95 hộ (UC26)
   - Thống kê phí bắt buộc 3 nhóm (UC27)
   - Xuất Excel thống kê phí bắt buộc
   - Xuất Excel ma trận đóng góp tự nguyện
   - Xuất Excel danh sách nhân khẩu

Gợi ý: In bảng kết quả theo định dạng "[Số đo hiệu năng — ...]" để tests/run_all.py
tự động giữ lại và hiển thị kèm Bảng tổng hợp kết quả.
"""
