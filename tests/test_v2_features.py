"""Bộ kiểm thử tích hợp đầy đủ BlueMoon v2.0 (Cấu hình đơn giá dùng chung & UC23–UC27)."""

from io import BytesIO
import os
import re
import sys
import tempfile
import unittest

from openpyxl import Workbook, load_workbook

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app import create_app
from app.config import Config
from app.models import (
    BillingPeriod,
    FEE_GROUP_MANDATORY,
    FEE_STATUS_OPEN,
    FeeType,
    HOUSEHOLD_ACTIVE,
    Household,
    Invoice,
    UTILITY_ELECTRICITY,
    UTILITY_INTERNET,
    UTILITY_WATER,
    UtilityBill,
    VEHICLE_ACTIVE,
    VEHICLE_INACTIVE,
    VEHICLE_TYPE_CAR,
    VEHICLE_TYPE_MOTORBIKE,
    Vehicle,
    db,
)
from app.utils import get_parking_unit_prices
from database.seed import seed_all


class TestV2FeaturesConfig(Config):
    TESTING = True
    RATELIMIT_ENABLED = False
    BCRYPT_LOG_ROUNDS = 10


class BlueMoonV2FeaturesTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        db_path = os.path.join(self.tmpdir.name, "test_bm_v2_features.db")

        class _Cfg(TestV2FeaturesConfig):
            SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_path}"
            INSTANCE_DIR = self.tmpdir.name
            UPLOAD_FOLDER = os.path.join(self.tmpdir.name, "uploads")

        self.app = create_app(_Cfg)
        with self.app.app_context():
            seed_all(reset=True)
        self.client = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        self.tmpdir.cleanup()

    def _get_csrf(self, url="/auth/login") -> str:
        resp = self.client.get(url)
        html = resp.get_data(as_text=True)
        m = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
        if not m:
            m = re.search(r'name="csrf-token"\s+content="([^"]+)"', html)
        self.assertIsNotNone(m, f"Không tìm thấy CSRF token trên {url}")
        return m.group(1)

    def _login(self, username: str, password: str = "BlueMoon@2026"):
        token = self._get_csrf("/auth/login")
        return self.client.post(
            "/auth/login",
            data={"csrf_token": token, "username": username, "password": password},
            follow_redirects=True,
        )

    def _logout(self):
        token = self._get_csrf("/dashboard")
        self.client.post("/auth/logout", data={"csrf_token": token}, follow_redirects=True)

    def _assert_no_uc_labels(self, html: str, label: str):
        found = re.findall(r"\bUC\d{2}\b", html)
        self.assertEqual(found, [], f"Phát hiện mã kỹ thuật {found} trên {label}")

    def test_01_shared_unit_price_snapshot_and_uc24_sync(self):
        """Sửa đơn giá gửi xe dùng chung tại /fees/categories: UC24 cập nhật ngay, kỳ đã chốt giữ nguyên snapshot."""
        self._login("bqt_admin")
        with self.app.app_context():
            mb = FeeType.query.filter_by(code="PHI_XE_MAY").first()
            dv_before = FeeType.query.filter_by(code="PHI_DV_CC").first().unit_price
            ql_before = FeeType.query.filter_by(code="PHI_QL_CC").first().unit_price
            mb_id, mb_name = mb.id, mb.name
            mand_ids = [
                f.id
                for f in FeeType.query.filter_by(
                    fee_group=FEE_GROUP_MANDATORY, status=FEE_STATUS_OPEN
                ).all()
            ]

        # Sửa đơn giá xe máy 70.000 -> 85.000
        token = self._get_csrf("/fees/categories")
        r = self.client.post(
            f"/fees/categories/{mb_id}/update",
            data={
                "csrf_token": token,
                "name": mb_name,
                "unit_price": "85000",
                "end_date": "2027-12-31",
                "status": FEE_STATUS_OPEN,
                "description": "",
            },
            follow_redirects=True,
        )
        self.assertEqual(r.status_code, 200)

        with self.app.app_context():
            self.assertEqual(get_parking_unit_prices()[VEHICLE_TYPE_MOTORBIKE], 85000)
            self.assertEqual(FeeType.query.filter_by(code="PHI_DV_CC").first().unit_price, dv_before)
            self.assertEqual(FeeType.query.filter_by(code="PHI_QL_CC").first().unit_price, ql_before)

        # Cư dân 12A05 (2 xe máy + 1 ô tô) thấy dự phí tăng lên 2*85.000 + 1.200.000 = 1.370.000
        self._logout()
        self._login("cudan_12a05")
        my_html = self.client.get("/parking/my-vehicles").get_data(as_text=True)
        self.assertIn("85.000", my_html)
        self.assertIn("1.370.000", my_html)

        # BQT chốt kỳ 12/2026 với giá 85.000 -> đổi giá lên 100.000 -> chốt kỳ 01/2027
        self._logout()
        self._login("bqt_admin")
        token = self._get_csrf("/fees/billing-periods")
        c1 = self.client.post(
            "/fees/billing-periods/commit",
            data={
                "csrf_token": token,
                "month": "12",
                "year": "2026",
                "due_date": "2026-12-25",
                "fee_ids": [str(x) for x in mand_ids],
                "auto_notify": "0",
            },
            follow_redirects=True,
        )
        self.assertEqual(c1.status_code, 200)

        token = self._get_csrf("/fees/categories")
        self.client.post(
            f"/fees/categories/{mb_id}/update",
            data={
                "csrf_token": token,
                "name": mb_name,
                "unit_price": "100000",
                "end_date": "2027-12-31",
                "status": FEE_STATUS_OPEN,
                "description": "",
            },
            follow_redirects=True,
        )

        token = self._get_csrf("/fees/billing-periods")
        c2 = self.client.post(
            "/fees/billing-periods/commit",
            data={
                "csrf_token": token,
                "month": "1",
                "year": "2027",
                "due_date": "2027-01-25",
                "fee_ids": [str(x) for x in mand_ids],
                "auto_notify": "0",
            },
            follow_redirects=True,
        )
        self.assertEqual(c2.status_code, 200)

        with self.app.app_context():
            hh = Household.query.filter_by(household_code="HK012A05").first()
            p12 = BillingPeriod.query.filter_by(period_code="2026-12").first()
            p01 = BillingPeriod.query.filter_by(period_code="2027-01").first()
            inv12 = Invoice.query.filter_by(billing_period_id=p12.id, household_id=hh.id).first()
            inv01 = Invoice.query.filter_by(billing_period_id=p01.id, household_id=hh.id).first()
            it12 = next(it for it in inv12.items if it.fee_type.code == "PHI_XE_MAY")
            it01 = next(it for it in inv01.items if it.fee_type.code == "PHI_XE_MAY")
            self.assertEqual(it12.unit_price_snapshot, 85000)
            self.assertEqual(it12.amount, 170000)
            self.assertEqual(it01.unit_price_snapshot, 100000)
            self.assertEqual(it01.amount, 200000)

    def test_02_uc23_vehicle_crud_filter_and_soft_delete(self):
        """Kiểm thử toàn diện UC23: quyền truy cập, thêm/sửa/lọc, chống trùng ACTIVE, soft-delete INACTIVE & tái sử dụng biển số."""
        self._login("cudan_12a05")
        self.assertEqual(self.client.get("/parking/vehicles").status_code, 403)
        res_token = self._get_csrf("/dashboard")
        self.assertEqual(
            self.client.post("/parking/vehicles/create", data={"csrf_token": res_token}).status_code,
            403,
        )
        self._logout()

        self._login("bqt_admin")
        with self.app.app_context():
            hh1 = Household.query.filter_by(household_code="HK012A05").first()
            hh2 = Household.query.filter_by(household_code="HK00601").first()
            hh1_id, hh2_id = hh1.id, hh2.id
            init_count = Vehicle.query.count()

        # 1. Thêm mới ô tô hợp lệ
        token = self._get_csrf("/parking/vehicles")
        res_add = self.client.post(
            "/parking/vehicles/create",
            data={
                "csrf_token": token,
                "household_id": str(hh1_id),
                "vehicle_type": VEHICLE_TYPE_CAR,
                "license_plate": "30a-111.22",
                "registered_date": "2026-12-05",
                "notes": "Mazda 3 Đỏ",
            },
            follow_redirects=True,
        )
        self.assertEqual(res_add.status_code, 200)
        with self.app.app_context():
            self.assertEqual(Vehicle.query.count(), init_count + 1)
            veh = Vehicle.query.filter_by(license_plate="30A-111.22").first()
            self.assertIsNotNone(veh)
            self.assertEqual(veh.status, VEHICLE_ACTIVE)
            veh_id = veh.id

        # 2. Chặn trùng biển số đang ACTIVE (không phân biệt hoa/thường)
        token = self._get_csrf("/parking/vehicles")
        res_dup = self.client.post(
            "/parking/vehicles/create",
            data={
                "csrf_token": token,
                "household_id": str(hh2_id),
                "vehicle_type": VEHICLE_TYPE_CAR,
                "license_plate": "30a-111.22",
                "registered_date": "2026-12-06",
                "notes": "",
            },
            follow_redirects=True,
        )
        self.assertIn("đã được đăng ký đang hoạt động", res_dup.get_data(as_text=True))
        with self.app.app_context():
            self.assertEqual(Vehicle.query.count(), init_count + 1)

        # 3. Sửa thông tin xe đang ACTIVE (đổi loại xe, biển số, ghi chú)
        token = self._get_csrf("/parking/vehicles")
        res_upd = self.client.post(
            f"/parking/vehicles/{veh_id}/update",
            data={
                "csrf_token": token,
                "vehicle_type": VEHICLE_TYPE_MOTORBIKE,
                "license_plate": "29A1-111.22",
                "notes": "Đổi sang xe máy",
            },
            follow_redirects=True,
        )
        self.assertEqual(res_upd.status_code, 200)
        with self.app.app_context():
            v_chk = db.session.get(Vehicle, veh_id)
            self.assertEqual(v_chk.vehicle_type, VEHICLE_TYPE_MOTORBIKE)
            self.assertEqual(v_chk.license_plate, "29A1-111.22")

        # 4. Lọc theo hộ gia đình, loại xe, trạng thái & từ khóa
        flt = self.client.get(
            f"/parking/vehicles?household_id={hh1_id}&vehicle_type=MOTORBIKE&status=ACTIVE&q=29A1-111.22"
        )
        self.assertEqual(flt.status_code, 200)
        flt_html = flt.get_data(as_text=True)
        self.assertIn("29A1-111.22", flt_html)
        self.assertNotIn("30G-123.45", flt_html)

        # 5. Hủy xe -> soft-delete sang INACTIVE, giữ nguyên bản ghi DB
        token = self._get_csrf("/parking/vehicles")
        res_cancel = self.client.post(
            f"/parking/vehicles/{veh_id}/cancel",
            data={"csrf_token": token},
            follow_redirects=True,
        )
        self.assertEqual(res_cancel.status_code, 200)
        with self.app.app_context():
            v_cancelled = db.session.get(Vehicle, veh_id)
            self.assertIsNotNone(v_cancelled)
            self.assertEqual(v_cancelled.status, VEHICLE_INACTIVE)
            self.assertIsNotNone(v_cancelled.cancelled_date)

        # 6. Chặn sửa xe đã INACTIVE
        token = self._get_csrf("/parking/vehicles")
        res_edit_inact = self.client.post(
            f"/parking/vehicles/{veh_id}/update",
            data={
                "csrf_token": token,
                "vehicle_type": VEHICLE_TYPE_CAR,
                "license_plate": "29A1-111.99",
                "notes": "Thử sửa xe đã hủy",
            },
            follow_redirects=True,
        )
        self.assertIn("không thể chỉnh sửa", res_edit_inact.get_data(as_text=True))
        with self.app.app_context():
            self.assertEqual(db.session.get(Vehicle, veh_id).license_plate, "29A1-111.22")

        # 7. Biển số đã INACTIVE được phép đăng ký lại cho hộ khác
        token = self._get_csrf("/parking/vehicles")
        res_reuse = self.client.post(
            "/parking/vehicles/create",
            data={
                "csrf_token": token,
                "household_id": str(hh2_id),
                "vehicle_type": VEHICLE_TYPE_MOTORBIKE,
                "license_plate": "29A1-111.22",
                "registered_date": "2026-12-10",
                "notes": "Đăng ký lại sau chuyển nhượng",
            },
            follow_redirects=True,
        )
        self.assertEqual(res_reuse.status_code, 200)
        with self.app.app_context():
            self.assertEqual(
                Vehicle.query.filter_by(license_plate="29A1-111.22", status=VEHICLE_ACTIVE).count(),
                1,
            )

    def test_03_uc24_resident_isolation_and_dynamic_estimate(self):
        """UC24: Cư dân chỉ xem xe hộ mình, không lộ hộ khác qua URL/param; dự phí cập nhật động không lưu hóa đơn nháp."""
        with self.app.app_context():
            hh_other = Household.query.filter_by(household_code="HK00601").first()
            hh_12a05 = Household.query.filter_by(household_code="HK012A05").first()
            other_id = hh_other.id
            hh_12a05_id = hh_12a05.id
            inv_count_before = Invoice.query.count()

        self._login("cudan_12a05")
        resp = self.client.get(f"/parking/my-vehicles?household_id={other_id}")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn("29B1-567.89", html)
        self.assertIn("1.340.000", html)
        self.assertNotIn("30K-999.01", html)

        # BQT hủy 1 xe máy của hộ 12A05 -> dự phí giảm ngay 70.000 (còn 1.270.000), không sinh invoice nháp
        self._logout()
        self._login("bqt_admin")
        with self.app.app_context():
            mb_veh = Vehicle.query.filter_by(
                household_id=hh_12a05_id,
                vehicle_type=VEHICLE_TYPE_MOTORBIKE,
                status=VEHICLE_ACTIVE,
            ).first()
            mb_veh_id = mb_veh.id
        token = self._get_csrf("/parking/vehicles")
        self.client.post(f"/parking/vehicles/{mb_veh_id}/cancel", data={"csrf_token": token})

        self._logout()
        self._login("cudan_12a05")
        html2 = self.client.get("/parking/my-vehicles").get_data(as_text=True)
        self.assertIn("1.270.000", html2)
        with self.app.app_context():
            self.assertEqual(Invoice.query.count(), inv_count_before)

    def test_04_uc25_matrix_save_excel_import_all_or_nothing_and_lock(self):
        """UC25: Lưu ma trận trực tiếp, sửa/xóa trắng, Import Excel All-or-Nothing và khóa cứng khi chốt kỳ UC26."""
        self._login("bqt_admin")
        with self.app.app_context():
            active_hhs = Household.query.filter_by(status=HOUSEHOLD_ACTIVE).all()
            hh_12a05 = next(h for h in active_hhs if h.household_code == "HK012A05")
            hh_0601 = next(h for h in active_hhs if h.household_code == "HK00601")
            hh_12a05_id, hh_0601_id = hh_12a05.id, hh_0601.id

        # 1. Lưu ma trận trực tiếp cho kỳ 2027-01
        token = self._get_csrf("/utilities/bills?period=2027-01")
        form_data = {"csrf_token": token, "period_code": "2027-01"}
        for hh in active_hhs:
            form_data[f"electricity_{hh.id}"] = "0"
            form_data[f"water_{hh.id}"] = "0"
            form_data[f"internet_{hh.id}"] = "0"
            form_data[f"notes_{hh.id}"] = ""
        form_data[f"electricity_{hh_12a05_id}"] = "950000"
        form_data[f"water_{hh_12a05_id}"] = "210000"
        form_data[f"internet_{hh_12a05_id}"] = "250000"
        form_data[f"notes_{hh_12a05_id}"] = "Kỳ 01/2027"

        res_save = self.client.post("/utilities/bills/save", data=form_data, follow_redirects=True)
        self.assertEqual(res_save.status_code, 200)
        with self.app.app_context():
            bills_12a05 = {
                b.utility_type: b.amount
                for b in UtilityBill.query.filter_by(period_code="2027-01", household_id=hh_12a05_id).all()
            }
            self.assertEqual(bills_12a05[UTILITY_ELECTRICITY], 950000)
            self.assertEqual(bills_12a05[UTILITY_WATER], 210000)
            self.assertEqual(bills_12a05[UTILITY_INTERNET], 250000)
            # Hộ để 0/0/0 không ghi chú -> không sinh bản ghi rỗng (giữ trạng thái Chưa nhập)
            self.assertEqual(
                UtilityBill.query.filter_by(period_code="2027-01", household_id=hh_0601_id).count(),
                0,
            )

        # 2. Xóa trắng hộ đã nhập về 0/0/0 -> xóa bản ghi để quay về Chưa nhập
        form_data[f"electricity_{hh_12a05_id}"] = "0"
        form_data[f"water_{hh_12a05_id}"] = "0"
        form_data[f"internet_{hh_12a05_id}"] = "0"
        form_data[f"notes_{hh_12a05_id}"] = ""
        self.client.post("/utilities/bills/save", data=form_data, follow_redirects=True)
        with self.app.app_context():
            self.assertEqual(
                UtilityBill.query.filter_by(period_code="2027-01", household_id=hh_12a05_id).count(),
                0,
            )

        # 3. Tải file Excel mẫu -> sửa dữ liệu hợp lệ -> Import thành công
        tpl_bytes = self.client.get("/utilities/bills/template-xlsx?period=2027-01").data
        wb_ok = load_workbook(BytesIO(tpl_bytes))
        ws_ok = wb_ok.active
        for r_idx in range(4, ws_ok.max_row + 1):
            if str(ws_ok.cell(row=r_idx, column=2).value) == "HK012A05":
                ws_ok.cell(row=r_idx, column=4, value=1100000)
                ws_ok.cell(row=r_idx, column=5, value=230000)
                ws_ok.cell(row=r_idx, column=6, value=250000)
                ws_ok.cell(row=r_idx, column=7, value="Import OK")
        buf_ok = BytesIO()
        wb_ok.save(buf_ok)
        ok_xlsx_bytes = buf_ok.getvalue()

        token = self._get_csrf("/utilities/bills?period=2027-01")
        res_imp_ok = self.client.post(
            "/utilities/bills/import",
            data={
                "csrf_token": token,
                "period_code": "2027-01",
                "excel_file": (BytesIO(ok_xlsx_bytes), "valid_2027_01.xlsx"),
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(res_imp_ok.status_code, 200)
        self.assertIn("Import thành công", res_imp_ok.get_data(as_text=True))

        # 4. Import sai 1 dòng (số âm cho HK00601 dù dòng đầu HK012A05 đổi hợp lệ) -> All-or-Nothing rollback
        wb_bad = load_workbook(BytesIO(tpl_bytes))
        ws_bad = wb_bad.active
        for r_idx in range(4, ws_bad.max_row + 1):
            code = str(ws_bad.cell(row=r_idx, column=2).value)
            if code == "HK012A05":
                ws_bad.cell(row=r_idx, column=4, value=9999000)  # Dòng hợp lệ
            if code == "HK00601":
                ws_bad.cell(row=r_idx, column=4, value=-5000)  # Dòng lỗi số âm
        buf_bad = BytesIO()
        wb_bad.save(buf_bad)
        buf_bad.seek(0)

        token = self._get_csrf("/utilities/bills?period=2027-01")
        res_imp_bad = self.client.post(
            "/utilities/bills/import",
            data={
                "csrf_token": token,
                "period_code": "2027-01",
                "excel_file": (buf_bad, "bad_row.xlsx"),
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        bad_html = res_imp_bad.get_data(as_text=True)
        self.assertIn("Import thất bại", bad_html)
        self.assertIn("Dòng", bad_html)
        with self.app.app_context():
            # Giá trị của HK012A05 vẫn phải là 1.100.000 (không bị ghi đè 9.999.000)
            b_chk = UtilityBill.query.filter_by(
                period_code="2027-01", household_id=hh_12a05_id, utility_type=UTILITY_ELECTRICITY
            ).first()
            self.assertEqual(b_chk.amount, 1100000)

        # 5. Import sai header -> từ chối ngay
        wb_hdr = Workbook()
        ws_hdr = wb_hdr.active
        ws_hdr.cell(row=3, column=1, value="Cột sai")
        buf_hdr = BytesIO()
        wb_hdr.save(buf_hdr)
        buf_hdr.seek(0)
        token = self._get_csrf("/utilities/bills?period=2027-01")
        res_hdr = self.client.post(
            "/utilities/bills/import",
            data={
                "csrf_token": token,
                "period_code": "2027-01",
                "excel_file": (buf_hdr, "wrong_header.xlsx"),
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertIn("Cấu trúc cột không khớp", res_hdr.get_data(as_text=True))

        # 6. Chốt kỳ 01/2027 bằng UC26 -> khóa hoàn toàn giao diện & API POST/Import (HTTP 409)
        with self.app.app_context():
            mand_ids = [
                f.id
                for f in FeeType.query.filter_by(
                    fee_group=FEE_GROUP_MANDATORY, status=FEE_STATUS_OPEN
                ).all()
            ]
        token = self._get_csrf("/fees/billing-periods")
        self.client.post(
            "/fees/billing-periods/commit",
            data={
                "csrf_token": token,
                "month": "1",
                "year": "2027",
                "due_date": "2027-01-25",
                "fee_ids": [str(x) for x in mand_ids],
                "auto_notify": "0",
            },
            follow_redirects=True,
        )

        locked_get = self.client.get("/utilities/bills?period=2027-01").get_data(as_text=True)
        self.assertIn("Kỳ đã chốt phí — chỉ xem", locked_get)

        token = self._get_csrf("/utilities/bills?period=2027-01")
        locked_save = self.client.post("/utilities/bills/save", data={"csrf_token": token, "period_code": "2027-01"})
        self.assertEqual(locked_save.status_code, 409)

        locked_imp = self.client.post(
            "/utilities/bills/import",
            data={
                "csrf_token": token,
                "period_code": "2027-01",
                "excel_file": (BytesIO(ok_xlsx_bytes), "locked.xlsx"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(locked_imp.status_code, 409)

    def test_05_uc26_combined_period_single_per_month_and_missing_utility_warning(self):
        """UC26: Chốt kỳ sinh đủ 3 nhóm, cảnh báo nhẹ hộ thiếu tiện ích (0đ), chặn lập 2 kỳ trong cùng tháng."""
        self._login("bqt_admin")
        with self.app.app_context():
            hh_0601 = Household.query.filter_by(household_code="HK00601").first()
            hh_0601_id = hh_0601.id
            UtilityBill.query.filter_by(period_code="2026-12", household_id=hh_0601_id).delete()
            db.session.commit()
            mand_ids = [
                f.id
                for f in FeeType.query.filter_by(
                    fee_group=FEE_GROUP_MANDATORY, status=FEE_STATUS_OPEN
                ).all()
            ]

        # 1. Xem trước kỳ 12/2026 -> cảnh báo nhẹ căn 0601 chưa có số liệu thu hộ (0đ)
        token = self._get_csrf("/fees/billing-periods")
        prev_res = self.client.post(
            "/fees/billing-periods",
            data={
                "csrf_token": token,
                "month": "12",
                "year": "2026",
                "due_date": "2026-12-25",
                "fee_ids": [str(x) for x in mand_ids],
            },
        )
        self.assertEqual(prev_res.status_code, 200)
        prev_html = prev_res.get_data(as_text=True)
        self.assertIn("Cảnh báo nhẹ thiếu số liệu thu hộ", prev_html)
        self.assertIn("0601", prev_html)

        # 2. Chốt kỳ 12/2026 -> thành công dù thiếu 0601, tách biệt total_amount và previous_debt_snapshot
        token = self._get_csrf("/fees/billing-periods")
        commit_res = self.client.post(
            "/fees/billing-periods/commit",
            data={
                "csrf_token": token,
                "month": "12",
                "year": "2026",
                "due_date": "2026-12-25",
                "fee_ids": [str(x) for x in mand_ids],
                "auto_notify": "0",
            },
            follow_redirects=True,
        )
        self.assertEqual(commit_res.status_code, 200)
        self.assertIn("0601", commit_res.get_data(as_text=True))

        with self.app.app_context():
            p12 = BillingPeriod.query.filter_by(period_code="2026-12").first()
            inv_0601 = Invoice.query.filter_by(billing_period_id=p12.id, household_id=hh_0601_id).first()
            self.assertIsNotNone(inv_0601)
            self.assertEqual(
                sum(1 for it in inv_0601.items if it.fee_type.code.startswith("THU_HO_")),
                0,
            )
            self.assertEqual(inv_0601.total_amount, sum(it.amount for it in inv_0601.items))

        # 3. Từ chối tạo kỳ thứ 2 trong cùng tháng 12/2026
        token = self._get_csrf("/fees/billing-periods")
        dup_res = self.client.post(
            "/fees/billing-periods/commit",
            data={
                "csrf_token": token,
                "month": "12",
                "year": "2026",
                "due_date": "2026-12-28",
                "fee_ids": [str(x) for x in mand_ids],
                "auto_notify": "0",
            },
            follow_redirects=True,
        )
        self.assertIn("đã được chốt trước đó", dup_res.get_data(as_text=True))
        with self.app.app_context():
            self.assertEqual(BillingPeriod.query.filter_by(period_code="2026-12").count(), 1)

    def test_06_uc27_three_group_breakdown_v1_compat_and_empty_zero_safe(self):
        """UC27: Bảng tách 3 nhóm Vận hành/Gửi xe/Thu hộ + biểu đồ; tương thích kỳ v1.0 cũ & không chia cho 0."""
        self._login("bqt_admin")

        # 1. Kỳ v1.0 cũ (2026-10 .. 2026-11): Gửi xe = 0, Thu hộ = 0
        v1_res = self.client.get("/reports/mandatory-stats?from_period=2026-10&to_period=2026-11")
        self.assertEqual(v1_res.status_code, 200)
        v1_html = v1_res.get_data(as_text=True)
        self.assertIn("Tổng hợp cơ cấu phí theo 3 nhóm", v1_html)
        self.assertIn("Vận hành", v1_html)
        self.assertIn("Gửi xe", v1_html)
        self.assertIn("Thu hộ (Điện – Nước – Internet)", v1_html)

        # 2. Lọc loại phí gửi xe trên khoảng kỳ v1.0 (0 hóa đơn khớp -> empty state, không lỗi 500/chia 0)
        with self.app.app_context():
            xe_may_id = FeeType.query.filter_by(code="PHI_XE_MAY").first().id
            mand_ids = [
                f.id
                for f in FeeType.query.filter_by(
                    fee_group=FEE_GROUP_MANDATORY, status=FEE_STATUS_OPEN
                ).all()
            ]
        empty_res = self.client.get(
            f"/reports/mandatory-stats?from_period=2026-10&to_period=2026-11&fee_type_id={xe_may_id}"
        )
        self.assertEqual(empty_res.status_code, 200)
        self.assertIn("Không có dữ liệu thống kê phù hợp", empty_res.get_data(as_text=True))

        # 3. Chốt kỳ 12/2026 và xác minh số liệu tách 3 nhóm của kỳ 12/2026
        token = self._get_csrf("/fees/billing-periods")
        self.client.post(
            "/fees/billing-periods/commit",
            data={
                "csrf_token": token,
                "month": "12",
                "year": "2026",
                "due_date": "2026-12-25",
                "fee_ids": [str(x) for x in mand_ids],
                "auto_notify": "0",
            },
            follow_redirects=True,
        )
        v2_res = self.client.get("/reports/mandatory-stats?from_period=2026-12&to_period=2026-12")
        self.assertEqual(v2_res.status_code, 200)
        v2_html = v2_res.get_data(as_text=True)
        self.assertIn("100,0%", v2_html)
        self.assertIn("mandatoryDoughnutChart", v2_html)

    def test_07_no_uc_codes_on_v2_pages(self):
        """Đảm bảo không rò rỉ mã kỹ thuật UCxx ra giao diện HTML."""
        self._login("bqt_admin")
        for url in (
            "/parking/vehicles",
            "/utilities/bills",
            "/fees/categories",
            "/fees/billing-periods",
            "/reports/mandatory-stats",
        ):
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200)
            self._assert_no_uc_labels(resp.get_data(as_text=True), url)

        self._logout()
        self._login("cudan_12a05")
        resp = self.client.get("/parking/my-vehicles")
        self.assertEqual(resp.status_code, 200)
        self._assert_no_uc_labels(resp.get_data(as_text=True), "/parking/my-vehicles")


if __name__ == "__main__":
    unittest.main()
