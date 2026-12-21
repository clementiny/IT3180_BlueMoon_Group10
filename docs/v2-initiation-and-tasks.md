# Tài liệu Khởi tạo & Phân công Phát triển BlueMoon v2.0

Tài liệu này là **cẩm nang bàn giao chính thức** để các thành viên Nhóm 10 tách nhánh và triển khai tiếp các chức năng mới của **BlueMoon v2.0** trên nền tảng Core Skeleton đã dựng sẵn (giữ nguyên tương thích ngược 100% với 22 Use Case v1.0).

---

## 1. Phạm vi & Đặc tả bổ sung (Mini-SRS v2.0)

### 1.1. Hai nhóm nghiệp vụ mới của v2.0
1. **Quản lý phương tiện & Phí gửi xe hàng tháng:**
   - Thu từng tháng theo danh sách phương tiện đang đăng ký (`status = 'ACTIVE'`) gắn với từng hộ gia đình (`households`).
   - Đơn giá chuẩn hóa lưu động trong `fee_types` (có thể điều chỉnh cho kỳ tương lai tại `/fees/categories`):
     - **Xe máy (`PHI_XE_MAY`):** `70.000 VNĐ/xe/tháng` (`FEE_SUBTYPE_PARKING_MOTORBIKE`, `CALC_METHOD_PER_VEHICLE`).
     - **Ô tô (`PHI_O_TO`):** `1.200.000 VNĐ/xe/tháng` (`FEE_SUBTYPE_PARKING_CAR`, `CALC_METHOD_PER_VEHICLE`). *(Lưu ý: chuẩn hóa theo đúng nghĩa 1.200.000 VNĐ/xe/tháng).*
   - **Quy tắc toàn vẹn & khóa biên:**
     - Biển số xe không phân biệt hoa/thường phải là duy nhất trong nhóm đang gửi (`ACTIVE`). Thao tác **Hủy** chỉ cập nhật trạng thái phương tiện sang `INACTIVE` (soft-delete), **không** xóa cứng bản ghi để không làm hỏng dữ liệu tham chiếu lịch sử và cho phép đăng ký lại biển số đó cho hộ khác.
     - Hộ đã chuyển đi (`MOVED_OUT`) không được phép thêm xe `ACTIVE`, và toàn bộ xe đang gửi của hộ tự động chuyển sang `INACTIVE` (bảo vệ bởi SQLite Trigger `trg_households_auto_deactivate_vehicles_on_move_out`).
     - Tính phí theo danh sách xe `ACTIVE` tại thời điểm chạy UC26 × đơn giá cố định theo loại xe (ô tô / xe máy); **không** tính phí theo ngày lẻ (pro-rata), **không** áp dụng bảng giá lũy tiến theo số lượng xe của hộ và **không** quản lý vị trí đỗ xe.
     - Cư dân chỉ xem danh sách xe & dự phí gửi xe của đúng hộ mình (`/parking/my-vehicles`); phần **dự phí** là phép tính động trên giao diện (số xe `ACTIVE` × đơn giá), **không** lưu bản ghi hóa đơn nháp vào cơ sở dữ liệu.
   - **Cơ chế sửa đơn giá gửi xe & Tương thích ngược v1.0:**
     - **SSOT tại UC12 (`/fees/categories`):** Toàn bộ thao tác sửa đơn giá `PHI_XE_MAY` và `PHI_O_TO` gộp tập trung vào UC12 (cùng nơi cấu hình đơn giá `PER_SQM` v1.0); **không** tạo thêm UC mới hay form sửa giá thứ hai; trang `/parking/vehicles` chỉ đặt nút shortcut dẫn sang `/fees/categories`.
     - **Validate & bảo vệ dữ liệu gốc:** Đơn giá gửi xe phải là số nguyên dương (`> 0 VNĐ/xe/tháng`). **Không** cho phép xóa vật lý các khoản phí bắt buộc hệ thống (`FEE_GROUP_MANDATORY`: Vận hành, Gửi xe, Thu hộ); chỉ cho phép cập nhật đơn giá/mô tả hoặc đóng tạm thời (`CLOSED`).
     - **Hiệu lực áp dụng & tương thích v1.0:** Các kỳ đã chốt (v1.0 và v2.0) bất biến nhờ snapshot `InvoiceItem.unit_price_snapshot` & `InvoiceItem.amount`. Đơn giá mới áp dụng ngay cho kỳ chưa chốt tiếp theo và cập nhật tức thì dự phí động ở UC23/UC24 (**không** làm bảng lịch sử giá hay hẹn ngày hiệu lực tương lai). Khi khoản phí gửi xe ở trạng thái `CLOSED` hoặc hết hạn hiệu lực (`end_date < hôm nay`), `get_parking_unit_prices()` trả về `0đ` để dự phí trên UC23/UC24 khớp tuyệt đối với UC26. KPI *"Tổng đơn giá phí bắt buộc (đ/m²)"* tại `/fees/categories` chỉ tính tổng nhóm `PER_SQM`, giữ nguyên hành vi v1.0.
2. **Thu hộ chi phí Điện – Nước – Internet hàng tháng:**
   - Là các khoản phí Ban quản trị thu hộ từng tháng theo bảng kê từ nhà cung cấp dịch vụ: **nhập thẳng thành tiền thu hộ (VNĐ)** theo từng hộ và kỳ `YYYY-MM`; **không** xây dựng công thức điện/nước bậc thang hay quản lý chỉ số công-tơ cũ – mới.
   - Gồm 3 loại: `ELECTRICITY` (`THU_HO_DIEN`), `WATER` (`THU_HO_NUOC`), `INTERNET` (`THU_HO_INTERNET`) với `CALC_METHOD_UTILITY_BILL`.
   - Hỗ trợ nhập trực tiếp theo bảng ma trận căn hộ JS live và tải file Excel mẫu (`/utilities/bills/template-xlsx`) / Import `.xlsx` hàng loạt với **giới hạn cứng**: chỉ chấp nhận đúng tệp mẫu do hệ thống xuất ra và xử lý theo kiểu **all-or-nothing** (lỗi 1 dòng thì báo lỗi và hủy cả lượt import; không làm giao diện xem trước hay sửa lỗi từng dòng).
   - **Tự động khóa khi chốt kỳ (gộp vào UC26):** Không dựng thêm luồng Khóa / Mở khóa thủ công kèm lý do và phân quyền phức tạp. Số liệu Điện – Nước – Internet của kỳ nào vẫn sửa được khi kỳ đó chưa lập hóa đơn; ngay khi **UC26** chốt kỳ (`billing_periods.status = 'FINALIZED'`), số liệu kỳ đó tự động chuyển sang trạng thái chỉ đọc (read-only), không cho phép thêm/sửa/xóa `utility_bills` (bảo vệ bởi 03 SQLite Trigger `trg_utility_bills_block_finalized_*`).
3. **Hợp nhất trong 01 Hóa đơn kỳ (`invoices`) & Ranh giới với v1.0:**
   - **Nâng cấp/thay thế trực tiếp luồng v1.0:** **UC26** nâng cấp/thay thế trực tiếp luồng lập kỳ phí bắt buộc v1.0 (**UC13**) trên cùng menu `/fees/billing-periods`; **UC27** mở rộng trực tiếp trang thống kê thu phí bắt buộc v1.0 (**UC21**) tại `/reports/mandatory-stats` — giữ một luồng lập kỳ phí duy nhất và một trang báo cáo duy nhất, không tách đôi menu cũ và mới.
   - Khi BQT chốt kỳ tại `/fees/billing-periods`, hệ thống gộp các dòng `invoice_items` của: Phí vận hành (`PER_SQM`), Phí gửi xe (`PER_VEHICLE`), và Thu hộ tiện ích (`UTILITY_BILL`) vào cùng 01 phiếu thu tháng cho mỗi hộ đang cư trú. Nhờ đó toàn bộ luồng Thanh toán VietQR, Phân bổ `payment_allocations`, Đối soát 2 bước, Thông báo In-app, Biên lai và Báo cáo Excel ở v1.0 hoạt động thông suốt mà không phải nhân đôi hóa đơn.
   - **Khóa biên cho UC26:** Giới hạn **01 kỳ phí hợp nhất cho mỗi tháng** (`period_code` duy nhất); **không** làm chức năng hủy kỳ đã chốt để tính lại sau khi đã có thanh toán. Hộ nào chưa có số liệu Điện – Nước – Internet thì mặc định tính `0đ` kèm cảnh báo nhẹ ở bước xem trước thay vì chặn toàn bộ thao tác lập kỳ.

### 1.2. Danh sách Use Case bổ sung (nối tiếp `UC01`–`UC22`)

| Mã UC | Tên Use Case | Tác nhân | Phân hệ / Blueprint | Trạng thái Core Skeleton & Ranh giới |
| :---: | :--- | :--- | :--- | :--- |
| **UC23** | Quản lý phương tiện gửi xe (Xem, Lọc, Thêm, Sửa, Hủy sang `INACTIVE`) | Ban quản trị | `parking` (`/parking/vehicles`) | Đã dựng bảng `vehicles`, dữ liệu seed, giao diện lọc/hiển thị & modal mẫu; Hủy chỉ soft-delete sang `INACTIVE` |
| **UC24** | Tra cứu phương tiện & dự phí gửi xe của hộ gia đình | Cư dân | `parking` (`/parking/my-vehicles`) | Đã dựng xong hoàn chỉnh, cô lập `household_id`; dự phí tính động trên UI, không lưu hóa đơn nháp |
| **UC25** | Nhập & Import Excel số liệu thu hộ Điện – Nước – Internet theo kỳ (tự động khóa khi chốt kỳ) | Ban quản trị | `utilities` (`/utilities/bills`) | Đã dựng bảng `utility_bills`, xuất `.xlsx` mẫu, ma trận nhập liệu JS live; Import đúng file mẫu all-or-nothing |
| **UC26** | Lập kỳ phí bắt buộc hợp nhất (Vận hành + Gửi xe + Điện–Nước–Internet) *(Nâng cấp/thay thế trực tiếp UC13)* | Ban quản trị | `fees` (`/fees/billing-periods`) | Đã nâng cấp động cơ tính & chốt kỳ trong `fees/routes.py` (1 kỳ/tháng; thiếu tiện ích mặc định `0đ` + cảnh báo nhẹ) |
| **UC27** | Thống kê & báo cáo chi tiết cơ cấu phí v2.0 (Vận hành / Gửi xe / Thu hộ) *(Mở rộng trực tiếp UC21)* | Ban quản trị | `reports` (`/reports/mandatory-stats`) | Đã tương thích động qua `InvoiceItem`; bổ sung 01 bảng tổng hợp tách 3 nhóm + 01 biểu đồ cơ cấu lọc theo kỳ |

> **Lưu ý về cấu hình đơn giá gửi xe:** **UC12 (v1.0 — `/fees/categories`)** được mở rộng trực tiếp làm nơi cấu hình/sửa đơn giá gửi xe (`PHI_XE_MAY`, `PHI_O_TO`) theo nguyên tắc SSOT, không tách thành mã Use Case mới.

### 1.3. Quy tắc tinh giản & Phạm vi loại trừ (Out-of-Scope)

| Mã UC | Quy ước triển khai (In-Scope) | Cắt gọn / Không làm (Out-of-Scope) |
| :---: | :--- | :--- |
| **UC12 (Mở rộng v2.0)** | Sửa đơn giá `PHI_XE_MAY`, `PHI_O_TO` (`> 0 VNĐ/xe/tháng`) trực tiếp tại `/fees/categories` (SSOT); áp dụng ngay cho kỳ chưa chốt & dự phí; đóng tạm `CLOSED` -> dự phí `0đ`; chặn xóa vật lý phí `MANDATORY` hệ thống | Form sửa giá riêng trên `/parking/vehicles`; tạo thêm UC mới cho sửa giá xe; bảng lịch sử giá / hẹn ngày hiệu lực tương lai; xóa vật lý khoản phí bắt buộc hệ thống |
| **UC23** | Lọc/tìm kiếm, thêm/sửa xe; Hủy = chuyển `status` sang `INACTIVE`; tính phí theo xe `ACTIVE` × đơn giá cố định | Xóa cứng bản ghi; tính phí ngày lẻ (pro-rata); bảng giá lũy tiến theo số xe; quản lý vị trí đỗ |
| **UC24** | Hiển thị danh sách xe của hộ + phép tính dự phí động (số xe `ACTIVE` × đơn giá) trên giao diện | Lưu bản ghi hóa đơn nháp vào CSDL |
| **UC25** | Nhập thẳng thành tiền VNĐ trên ma trận JS live; Import `.xlsx` đúng file mẫu theo cơ chế all-or-nothing; tự động khóa read-only khi UC26 chốt kỳ | Công thức điện/nước bậc thang hoặc chỉ số công-tơ cũ–mới; luồng Khóa/Mở khóa thủ công kèm lý do & phân quyền; UI xem trước/sửa lỗi từng dòng khi import |
| **UC26** | Nâng cấp trực tiếp luồng UC13 tại `/fees/billing-periods`; tối đa 1 kỳ hợp nhất/tháng; hộ thiếu số liệu tiện ích tính `0đ` kèm cảnh báo nhẹ | Menu lập kỳ song song với v1.0; hủy kỳ đã chốt để tính lại sau khi đã phát sinh thanh toán; chặn chốt kỳ khi còn hộ chưa nhập tiện ích |
| **UC27** | Mở rộng trực tiếp trang `mandatory_stats` (UC21) với 01 bảng tổng hợp tách 3 nhóm (Vận hành / Gửi xe / Thu hộ) + 01 biểu đồ cơ cấu (tròn hoặc cột chồng) lọc theo kỳ | Tách trang báo cáo song song với v1.0; xuất PDF phức tạp; lọc so sánh nhiều năm |

---

## 2. Tài nguyên Core Skeleton v2.0 đã dựng sẵn

1. **Cơ sở dữ liệu (16 bảng tinh gọn, `app/models.py`):**
   - Bổ sung bảng `vehicles` (9 cột thiết yếu) và `utility_bills` (7 cột thiết yếu).
   - Mở rộng `fee_types.calc_method` và `invoice_items` (`quantity_snapshot`, `detail_note`, `formatted_formula`).
   - Bổ sung 06 SQLite Trigger mới (tổng 12 Trigger). Chi tiết xem [`docs/database-erd.md`](database-erd.md).
2. **Helper dùng chung (`app/utils.py`):**
   - `normalize_license_plate()`, `validate_license_plate()`
   - `get_parking_unit_prices()`, `get_household_parking_summary()`
   - `get_period_utility_map()`
   - `get_vehicle_status_label()`, `get_vehicle_status_badge_class()` (kèm Jinja2 filter `|vehicle_status_label`, `|vehicle_status_badge`).
3. **Dữ liệu mẫu (`database/seed.py`):**
   - 05 `FeeType` mới (`PHI_XE_MAY`, `PHI_O_TO`, `THU_HO_DIEN`, `THU_HO_NUOC`, `THU_HO_INTERNET`).
   - 15 phương tiện mẫu (14 `ACTIVE` + 1 `INACTIVE` của hộ `0802` đã chuyển đi).
   - Bảng `utility_bills` kỳ `2026-12` cho 9 hộ đang cư trú (sẵn sàng để test chốt kỳ `12/2026` ngay lập tức).
4. **Giao diện mẫu tương tác chạy thật:**
   - BQT Quản lý phương tiện: `/parking/vehicles`
   - Cư dân Xem phương tiện của hộ: `/parking/my-vehicles`
   - BQT Nhập thu hộ Điện–Nước–Internet: `/utilities/bills` (kèm `/utilities/bills/template-xlsx`)
   - BQT Danh mục & Chốt kỳ hợp nhất: `/fees/categories` & `/fees/billing-periods`

---

## 3. Ma trận phân công 5 thành viên cho v2.0 (Chống xung đột file)

| Thành viên | Nhiệm vụ chính v2.0 | Phạm vi File được phép sửa | Lưu ý tránh xung đột |
| :---: | :--- | :--- | :--- |
| **TV1** | Rà soát tích hợp phân quyền & Dashboard KPI v2.0 (hiển thị nhanh tổng xe đang gửi / trạng thái nhập tiện ích kỳ hiện tại nếu cần), hỗ trợ kiểm thử hồi quy `auth` | `app/modules/auth/*`, `app/templates/dashboard.html` | Không sửa `app/models.py` hoặc `base.html` nếu chưa thống nhất |
| **TV2** | Hoàn thiện **UC23** (Validate biển số, CRUD `create_vehicle`, `update_vehicle`, `cancel_vehicle` chỉ cập nhật `INACTIVE` không xóa cứng, xuất Excel DS xe, lọc nâng cao; giữ quy tắc đơn giá cố định, không pro-rata/lũy tiến/vị trí đỗ) & giữ nguyên **UC24** (dự phí tính động trên UI, không lưu hóa đơn nháp) | `app/modules/parking/*`, `app/templates/parking/*`, kiểm tra `residents/routes.py` khi chuyển đi | Dùng `validate_license_plate()`, bắt `IntegrityError` cho trùng biển số `ACTIVE` |
| **TV3** | Hoàn thiện **UC25** (`save_bills` nhập thẳng thành tiền VNĐ; `import_bills` bằng `openpyxl` chỉ nhận đúng file mẫu và xử lý all-or-nothing, không UI xem trước/sửa từng dòng; tự động khóa read-only theo chốt kỳ của UC26) & tinh chỉnh **UC26** trên luồng duy nhất `/fees/billing-periods` (nâng cấp UC13, 1 kỳ/tháng, không hủy kỳ đã chốt, hộ thiếu tiện ích mặc định `0đ` kèm cảnh báo nhẹ); giữ quy tắc chặn xóa vật lý khoản phí `MANDATORY` hệ thống ở UC12 và đồng bộ `CLOSED` → dự phí `0đ` | `app/modules/utilities/*`, `app/templates/utilities/*`, `app/modules/fees/*`, `app/templates/fees/*` | Luôn kiểm tra `BillingPeriod` trước khi ghi `UtilityBill`; giữ nguyên rule không cho tạo thêm nhóm `MANDATORY` mới ở `/fees/categories/create` |
| **TV4** | Kiểm tra & tối ưu hiển thị bảng kê, thông báo, biên lai điện tử (`receipt.html`, `obligations.html`, `pay_mandatory.html`) khi hóa đơn có nhiều dòng phí v2.0 | `app/modules/payments/*`, `app/templates/payments/*` | Dùng `it.formatted_formula` khi render dòng `InvoiceItem` |
| **TV5** | Mở rộng **UC27** trực tiếp trên trang `mandatory_stats` (nâng cấp UC21): thêm 01 bảng tổng hợp tách 3 nhóm (Vận hành / Gửi xe / Thu hộ) + 01 biểu đồ cơ cấu (tròn hoặc cột chồng) lọc theo kỳ, xuất sheet Excel cơ bản & kiểm thử tích hợp v2.0 (không xuất PDF phức tạp hay lọc nhiều năm) | `app/modules/reports/*`, `app/templates/reports/*`, `tests/test_v2_*.py` | Dùng `invoice.allocated_paid_by_fee_type()` để khớp từng đồng thu thực tế |

---

## 4. Quy trình Git, Khởi tạo & Checklist trước khi tạo Pull Request

### 4.1. Quy trình Git nhóm đề xuất
```powershell
# 1. Đóng băng mốc v1.0 (Trưởng nhóm thực hiện 1 lần)
git checkout main
git pull origin main
git tag -a v1.0 -m "Hoan thanh BlueMoon v1.0 (22 Use Case)"

# 2. Tạo nhánh tích hợp v2.0 chứa Core Skeleton v2.0
git checkout -b dev-v2
git push -u origin dev-v2

# 3. Mỗi thành viên tách nhánh tính năng từ dev-v2
git checkout dev-v2
git pull origin dev-v2
git checkout -b feat/v2-tv2-parking     # TV2
git checkout -b feat/v2-tv3-utilities   # TV3
```

### 4.2. Lệnh kiểm thử bắt buộc trước khi đẩy code / tạo PR
```powershell
# Nạp lại CSDL mẫu v2.0
.\.venv\Scripts\python.exe database/seed.py --reset

# Chạy bộ test tương thích ngược v1.0 (bắt buộc 10/10 OK)
.\.venv\Scripts\python.exe -m unittest tests/test_integration.py -v

# Chạy bộ test v2.0
.\.venv\Scripts\python.exe -m unittest tests/test_v2_skeleton.py -v
```

### 4.3. Checklist bắt buộc
1. **Không** hiển thị mã kỹ thuật `UC01`..`UC29` lên giao diện HTML (bộ test kiểm tra tự động bằng regex `\bUC\d{2}\b`).
2. Mọi form `POST` phải có `csrf_token()`, gắn đúng `@bqt_required` hoặc `@resident_required` + `ensure_household_access()`.
3. Không sửa trực tiếp `app/models.py` hoặc `app/templates/base.html` trên nhánh tính năng cá nhân nếu chưa đồng bộ qua `dev-v2`.
4. Mọi bảng HTML bọc trong `.table-responsive` và dùng đúng 3 class `.center-col`, `.num-col`, `.text-col`.
