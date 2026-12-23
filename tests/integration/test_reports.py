"""Khung kiểm thử tích hợp phân hệ Theo dõi & Thống kê báo cáo thu chi (UC20–UC22, UC27).

Gợi ý kế thừa `BlueMoonTestCase` từ `tests.base` khi triển khai.

Các nội dung cần kiểm thử:
1. UC20, UC21, UC22 — Truy cập trang báo cáo & xuất Excel:
   - Mở /reports/household-status, /reports/mandatory-stats, /reports/voluntary-stats
     đạt HTTP 200 và sạch nhãn kỹ thuật UCxx.
   - Xuất Excel thống kê phí bắt buộc (/reports/mandatory-stats/export) trả tệp .xlsx hợp lệ.
   - Xuất Excel đóng góp tự nguyện (/reports/voluntary-stats/export) trả tệp .xlsx có đủ >= 2 sheet
     (tổng hợp theo quỹ & ma trận hộ - quỹ).
2. UC27 — Thống kê cơ cấu phí 3 nhóm (Vận hành / Gửi xe / Thu hộ):
   - Hiển thị bảng tổng hợp 3 nhóm và biểu đồ Doughnut đồng bộ theo kỳ.
   - Tương thích ngược hoàn toàn với các kỳ v1.0 cũ (2026-10, 2026-11: Gửi xe = 0, Thu hộ = 0).
   - Khi lọc loại phí không có dữ liệu (ví dụ lọc phí gửi xe trên kỳ v1.0): hiển thị empty state,
     không lỗi HTTP 500 hay chia cho 0.
   - Chặn định dạng tham số kỳ không hợp lệ (ví dụ from_period=abc) với thông báo rõ ràng.
"""
