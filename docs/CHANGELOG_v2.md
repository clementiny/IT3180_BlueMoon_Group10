# Nhật ký Thay đổi BlueMoon v2.0 (So với v1.0)

Tài liệu này tổng hợp toàn bộ các điểm nâng cấp, mở rộng và khóa biên của **BlueMoon v2.0** (`UC01`–`UC27`) trên nền tảng **BlueMoon v1.0** (`UC01`–`UC22`), bảo đảm **tương thích ngược 100%** với dữ liệu, nghiệp vụ và bộ kiểm thử v1.0.

---

## 1. Tổng quan nâng cấp so với v1.0

| Hạng mục | BlueMoon v1.0 | BlueMoon v2.0 |
| :--- | :--- | :--- |
| **Phạm vi Use Case** | `UC01`–`UC22` | Giữ nguyên `UC01`–`UC22`, mở rộng **UC12** và bổ sung **UC23–UC27** |
| **Cơ cấu Phí bắt buộc** | 02 khoản theo diện tích m² (`PHI_DV_CC`, `PHI_QL_CC`) | Gộp **07 khoản** thành 3 nhóm trong 01 hóa đơn tháng: **Vận hành (m²)** + **Gửi xe (xe)** + **Thu hộ (Điện – Nước – Internet)** |
| **Cơ sở dữ liệu** | 14 bảng, 1 View (`v_invoice_summary`), 6 Trigger | **16 bảng** (+`vehicles`, +`utility_bills`), 1 View, **12 SQLite Trigger** |
| **Luồng lập kỳ & Báo cáo** | Lập kỳ theo m² (`UC13`) & Thống kê (`UC21`) | Nâng cấp trực tiếp tại chỗ thành **UC26** & **UC27** (không tách đôi menu song song) |

---

## 2. Mở rộng Cơ sở dữ liệu & Ràng buộc (`app/models.py`)

Chi tiết ERD xem tại [`docs/database-erd.md`](database-erd.md).

1. **02 bảng mới:**
   - `vehicles` (9 cột thiết yếu): Lưu phương tiện theo `household_id`, phân loại `MOTORBIKE` / `CAR`, trạng thái `ACTIVE` / `INACTIVE`, ngày đăng ký & ngày hủy (`ck_vehicles_cancelled_pair`), Partial Unique Index `uq_active_vehicle_plate` trên `upper(license_plate)` khi `status = 'ACTIVE'`.
   - `utility_bills` (7 cột thiết yếu): Lưu số tiền thu hộ VNĐ không âm (`ck_utility_bills_amount_nonneg`) theo `(period_code, household_id, utility_type)` (`ELECTRICITY`, `WATER`, `INTERNET`).
2. **Mở rộng bảng hiện có:**
   - `fee_types`: Thêm cột `calc_method` (`PER_SQM`, `PER_VEHICLE`, `UTILITY_BILL`, `VOLUNTARY`) và 05 mã khoản phí v2.0 (`PHI_XE_MAY`, `PHI_O_TO`, `THU_HO_DIEN`, `THU_HO_NUOC`, `THU_HO_INTERNET`).
   - `invoice_items`: Thêm `quantity_snapshot`, `detail_note` và thuộc tính `formatted_formula` để hiển thị công thức rõ ràng trên thông báo/biên lai mà vẫn giữ nguyên `invoices.total_amount` tách biệt khỏi `previous_debt_snapshot`.
3. **06 SQLite Trigger mới (tổng 12 Trigger):**
   - Nhóm `vehicles`: chặn thêm/bật `ACTIVE` cho hộ `MOVED_OUT`, tự động chuyển toàn bộ xe sang `INACTIVE` khi hộ chuyển đi (`trg_households_auto_deactivate_vehicles_on_move_out`).
   - Nhóm `utility_bills`: 03 Trigger `trg_utility_bills_block_finalized_{insert,update,delete}` chặn mọi thao tác ghi/xóa nếu kỳ `YYYY-MM` đã có `billing_periods.status = 'FINALIZED'`.

---

## 3. Chi tiết thay đổi theo từng Use Case

### 3.1. Cấu hình đơn giá dùng chung (Mở rộng trực tiếp UC12 — `/fees/categories`)
- Quản lý đơn giá `PHI_XE_MAY` (`70.000 đ/xe/tháng`) và `PHI_O_TO` (`1.200.000 đ/xe/tháng`) tập trung tại **Danh mục khoản thu** (Single Source of Truth cho UC23, UC24 và UC26 — không tạo trang cấu hình riêng).
- Validate đơn giá gửi xe là số nguyên dương (`> 0`). **Chặn xóa vật lý** mọi khoản phí thuộc nhóm `FEE_GROUP_MANDATORY` (cả backend lẫn giao diện).
- Đổi đơn giá chỉ áp dụng cho dự phí và các kỳ chưa chốt; kỳ đã chốt giữ nguyên qua `InvoiceItem.unit_price_snapshot`. Khi đóng tạm (`CLOSED`) hoặc hết hạn hiệu lực, `get_parking_unit_prices()` trả về `0đ` để khớp với UC26.

### 3.2. UC23 — Quản lý phương tiện gửi xe (`parking` | `/parking/vehicles`)
- Giao diện Ban quản trị (chặn Cư dân HTTP `403`): xem danh sách, lọc theo từ khóa, hộ gia đình, loại xe, trạng thái; thêm mới và chỉnh sửa (loại xe, biển số, ghi chú cho xe `ACTIVE`).
- Chuẩn hóa và kiểm tra biển số (`normalize_license_plate()`, `validate_license_plate()`), chống trùng biển số đang `ACTIVE` (cho phép đăng ký lại biển số đã `INACTIVE`).
- Thao tác **Hủy gửi** thực hiện soft-delete sang `INACTIVE` (khóa chỉnh sửa xe đã hủy, giữ nguyên lịch sử tham chiếu). Không tính phí theo ngày lẻ (pro-rata), không bảng giá lũy tiến, không quản lý vị trí đỗ.

### 3.3. UC24 — Tra cứu phương tiện & dự phí của hộ (`parking` | `/parking/my-vehicles`)
- Cư dân chỉ xem xe của đúng hộ mình (cô lập bằng `get_current_household_id()`, không bị ảnh hưởng bởi query param giả mạo).
- Hiển thị cả xe đang gửi (`ACTIVE`) lẫn lịch sử xe đã hủy (`INACTIVE`); thẻ dự phí tính động trên giao diện theo đơn giá hiện hành (không lưu hóa đơn nháp vào CSDL).

### 3.4. UC25 — Nhập & Import Excel thu hộ Điện – Nước – Internet (`utilities` | `/utilities/bills`)
- Nhập trực tiếp thành tiền VNĐ trên ma trận JS live (tự động cộng tổng từng hàng và 4 thẻ KPI); hỗ trợ nút **Hoàn tác chưa lưu** và công tắc lọc nhanh **"Chỉ xem hộ chưa nhập"** kèm cảnh báo vàng các hộ còn thiếu số liệu.
- Tải file Excel mẫu (`/utilities/bills/template-xlsx`) và **Import `.xlsx` theo cơ chế All-or-Nothing**: kiểm tra đúng kỳ + đúng 7 cột mẫu, validate toàn bộ dòng trước khi ghi — nếu có bất kỳ dòng nào sai, rollback toàn bộ và báo rõ số dòng lỗi.
- **Tự động khóa khi chốt kỳ (gộp vào UC26):** Không làm nút khóa/mở khóa thủ công; ngay khi UC26 chốt kỳ, trang tự chuyển sang chế độ **Kỳ đã chốt phí — chỉ xem** (khóa cả UI, backend trả HTTP `409` và 03 SQLite Trigger).

### 3.5. UC26 — Lập kỳ phí bắt buộc hợp nhất (`fees` | `/fees/billing-periods`)
- Nâng cấp trực tiếp **UC13** trên 01 luồng duy nhất, giới hạn tối đa **01 kỳ/tháng**.
- Khi xem trước & chốt kỳ, tổng hợp 3 nhóm vào `InvoiceItem` của từng hóa đơn hộ gia đình; hộ thiếu số liệu Điện – Nước – Internet mặc định tính `0đ` kèm **banner cảnh báo nhẹ** và đánh dấu nhẹ các ô thiếu trong bảng xem trước (không chặn chốt kỳ).
- Bảng xem trước được tối ưu thành **tiêu đề 2 tầng (14 cột gọn)** hiển thị trọn vẹn trên desktop, tách rõ 4 nhóm (`Phí vận hành`, `Phí gửi xe`, `Thu hộ`, `Tổng hợp`), làm dịu ô `0` thành `—`, và chuẩn hóa dòng `TỔNG CỘNG` trong `<tfoot>` (có tổng diện tích).

### 3.6. UC27 — Thống kê & báo cáo cơ cấu phí (`reports` | `/reports/mandatory-stats`)
- Mở rộng trực tiếp **UC21**, giữ nguyên toàn bộ KPI và biểu đồ cột của v1.0.
- Bổ sung **01 bảng tổng hợp cơ cấu tách 3 nhóm** (`Vận hành`, `Gửi xe`, `Thu hộ (Điện – Nước – Internet)`) truy vấn trực tiếp từ `InvoiceItem` snapshot kèm tỷ trọng `%` (an toàn khi tổng bằng `0`), và **biểu đồ Doughnut** cơ cấu 3 nhóm đồng bộ theo kỳ.
- Tương thích ngược hoàn toàn với các kỳ v1.0 cũ (`2026-10`, `2026-11`: `Gửi xe = 0đ`, `Thu hộ = 0đ`).

---

## 4. Dữ liệu mẫu (`database/seed.py`)

Giữ nguyên toàn bộ dữ liệu v1.0 (bao gồm 2 kỳ đã chốt `2026-10`, `2026-11` và các giao dịch/thông báo mẫu) và bổ sung cho v2.0:
- **18 phương tiện** (`14 ACTIVE` + `4 INACTIVE` cho các tình huống: bán xe cũ ở `HK012A05`, ngừng gửi xe ở `HK01502`, đổi xe ở `HK02001`, hộ chuyển đi ở `HK00802`).
- **40 bản ghi thu hộ** cho 2 kỳ chưa chốt:
  - Kỳ `2026-12`: đủ **9/9 hộ** (sẵn sàng bấm chốt kỳ hợp nhất `12/2026`).
  - Kỳ `2027-01`: nhập dở **5/9 hộ** (còn 4 hộ `Chưa nhập`, có mẫu `HK00801` xác nhận `0đ` có ghi chú) để kiểm thử cảnh báo và lọc nhanh ở UC25 & UC26.

---

## 5. Danh sách tệp thay đổi & bổ sung chính

- **Mô hình, Tiện ích & Dữ liệu mẫu:** `app/models.py`, `app/utils.py`, `app/__init__.py`, `database/seed.py`
- **Phân hệ mới:** `app/modules/parking/*`, `app/templates/parking/*`, `app/modules/utilities/*`, `app/templates/utilities/*`
- **Phân hệ nâng cấp:** `app/modules/fees/routes.py`, `app/templates/fees/categories.html`, `app/templates/fees/billing_periods.html`, `app/modules/reports/routes.py`, `app/templates/reports/mandatory_stats.html`, `app/templates/base.html`, `app/templates/payments/obligations.html`, `app/templates/reports/household_status.html`
- **Tài liệu & Kiểm thử:** `README.md`, `docs/database-erd.md`, `docs/v2-initiation-and-tasks.md`, `docs/CHANGELOG_v2.md`, `tests/test_v2_skeleton.py`, `tests/test_v2_features.py`

---

## 6. Kết quả kiểm thử (trên DB SQLite tạm thời)

| Bộ kiểm thử | Phạm vi | Kết quả |
| :--- | :--- | :--- |
| `tests/test_integration.py` | Hồi quy toàn bộ chức năng v1.0 (`UC01`–`UC22`) | **10/10 OK** |
| `tests/test_v2_skeleton.py` | Schema 16 bảng, 12 Trigger, ràng buộc CSDL, bảo vệ UC12 & `CLOSED` | **5/5 OK** |
| `tests/test_v2_features.py` | Đủ 7 kịch bản v2.0 (Đơn giá SSOT, UC23–UC27, chống rò rỉ nhãn `UCxx`) | **7/7 OK** |

Lệnh chạy lại toàn bộ kiểm thử:
```powershell
.\.venv\Scripts\python.exe -m unittest tests/test_integration.py tests/test_v2_skeleton.py tests/test_v2_features.py -v
```
