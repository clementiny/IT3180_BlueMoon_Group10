"""Khung kiểm thử phi chức năng: NFR-006 (Toàn vẹn), NFR-007 (ACID/Rollback),
NFR-011 (Tiếng Việt Unicode/Khả dụng) và NFR-012 (Khả năng mở rộng v2.0).

Gợi ý kế thừa `BlueMoonTestCase` từ `tests.base` khi triển khai.

Các nội dung cần kiểm thử:
1. NFR-006 — Toàn vẹn dữ liệu & tính duy nhất:
   - Chặn số tiền âm (CHECK constraint) và biển số xe trùng không phân biệt hoa/thường ở tầng CSDL.
2. NFR-007 — Giao dịch nguyên tử (ACID) & rollback:
   - Endpoint /health xác nhận foreign_keys=1 và journal_mode=wal đang bật.
   - Import Excel thu hộ có 1 dòng lỗi rollback toàn bộ, không để lại dữ liệu dở dang.
3. NFR-011 — Giao diện tiếng Việt Unicode & thông báo lỗi thân thiện:
   - Các màn hình chính khai báo charset utf-8, hiển thị đúng dấu tiếng Việt.
   - Không lộ traceback Python hoặc lỗi kỹ thuật thô (như invalid literal) ra HTML.
4. NFR-012 — Khả năng bảo trì/mở rộng & tương thích ngược:
   - Bổ sung đủ 3 phương pháp tính phí bắt buộc v2.0 (PER_SQM, PER_VEHICLE, UTILITY_BILL).
   - Các kỳ v1.0 cũ (2026-10, 2026-11) vẫn hiển thị ổn định trên báo cáo v2.0.

Lưu ý: NFR-008, NFR-009, NFR-010 nằm ngoài phạm vi bộ kiểm thử tự động hiện tại.
"""
