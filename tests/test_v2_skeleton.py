"""Bộ kiểm thử xác minh Core Skeleton BlueMoon v2.0 (CSDL 16 bảng, Trigger, UI mẫu & Chốt kỳ hợp nhất)."""

from datetime import date
import os
import re
import sys
import tempfile
import unittest

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app import create_app
from app.config import Config
from app.models import (
    BillingPeriod,
    CALC_METHOD_PER_SQM,
    CALC_METHOD_PER_VEHICLE,
    CALC_METHOD_UTILITY_BILL,
    FEE_GROUP_MANDATORY,
    FEE_STATUS_CLOSED,
    FEE_STATUS_OPEN,
    FeeType,
    HOUSEHOLD_MOVED_OUT,
    Household,
    Invoice,
    UTILITY_ELECTRICITY,
    UtilityBill,
    VEHICLE_ACTIVE,
    VEHICLE_INACTIVE,
    VEHICLE_TYPE_CAR,
    VEHICLE_TYPE_MOTORBIKE,
    Vehicle,
    db,
)
from app.utils import get_household_parking_summary, get_parking_unit_prices
from database.seed import seed_all


class TestV2Config(Config):
    TESTING = True
    RATELIMIT_ENABLED = False
    BCRYPT_LOG_ROUNDS = 10


class BlueMoonV2SkeletonTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        db_path = os.path.join(self.tmpdir.name, "test_bm_v2.db")

        class _Cfg(TestV2Config):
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

    def _assert_no_uc_labels(self, html: str, route_label: str):
        found = re.findall(r"\bUC\d{2}\b", html)
        self.assertEqual(found, [], f"Phát hiện nhãn kỹ thuật {found} trên giao diện {route_label}")

    def test_01_schema_tables_triggers_and_seed_v2(self):
        """Kiểm tra 16 bảng, v_invoice_summary, 12 SQLite Trigger và dữ liệu mẫu v2.0."""
        with self.app.app_context():
            tables = {
                row[0]
                for row in db.session.execute(
                    text("SELECT name FROM sqlite_master WHERE type='table'")
                ).fetchall()
            }
            expected_tables = {
                "users",
                "apartments",
                "households",
                "residents",
                "household_histories",
                "resident_histories",
                "temporary_residences",
                "fee_types",
                "billing_periods",
                "invoices",
                "invoice_items",
                "payments",
                "payment_allocations",
                "notifications",
                "vehicles",
                "utility_bills",
            }
            self.assertTrue(expected_tables.issubset(tables))

            views = {
                row[0]
                for row in db.session.execute(
                    text("SELECT name FROM sqlite_master WHERE type='view'")
                ).fetchall()
            }
            self.assertIn("v_invoice_summary", views)

            triggers = {
                row[0]
                for row in db.session.execute(
                    text("SELECT name FROM sqlite_master WHERE type='trigger'")
                ).fetchall()
            }
            self.assertEqual(len(triggers), 12)
            self.assertIn("trg_vehicles_validate_insert", triggers)
            self.assertIn("trg_households_auto_deactivate_vehicles_on_move_out", triggers)
            self.assertIn("trg_utility_bills_block_finalized_insert", triggers)

            # Kiểm tra số cột tinh gọn của 2 bảng mới v2.0
            vehicle_cols = [
                row[1]
                for row in db.session.execute(text("PRAGMA table_info(vehicles)")).fetchall()
            ]
            utility_cols = [
                row[1]
                for row in db.session.execute(text("PRAGMA table_info(utility_bills)")).fetchall()
            ]
            self.assertEqual(len(vehicle_cols), 9)
            self.assertEqual(len(utility_cols), 7)

            # Kiểm tra đơn giá v2.0
            xm = FeeType.query.filter_by(code="PHI_XE_MAY").first()
            ot = FeeType.query.filter_by(code="PHI_O_TO").first()
            elec = FeeType.query.filter_by(code="THU_HO_DIEN").first()
            self.assertIsNotNone(xm)
            self.assertEqual(xm.unit_price, 70000)
            self.assertEqual(xm.calc_method, CALC_METHOD_PER_VEHICLE)
            self.assertIsNotNone(ot)
            self.assertEqual(ot.unit_price, 1200000)
            self.assertEqual(ot.calc_method, CALC_METHOD_PER_VEHICLE)
            self.assertIsNotNone(elec)
            self.assertIsNone(elec.unit_price)
            self.assertEqual(elec.calc_method, CALC_METHOD_UTILITY_BILL)

            # Kiểm tra phương tiện và thu hộ kỳ 2026-12
            self.assertEqual(Vehicle.query.count(), 18)
            self.assertEqual(Vehicle.query.filter_by(status=VEHICLE_ACTIVE).count(), 14)
            self.assertGreaterEqual(UtilityBill.query.filter_by(period_code="2026-12").count(), 26)

    def test_02_vehicle_constraints_and_move_out_trigger(self):
        """Kiểm tra Partial Unique biển số và Trigger tự hủy xe khi hộ chuyển đi."""
        with self.app.app_context():
            hh_0601 = Household.query.filter_by(household_code="HK00601").first()
            hh_0802 = Household.query.filter_by(household_code="HK00802").first()

            # 1. Trùng biển số ACTIVE (không phân biệt hoa/thường) phải bị chặn
            dup_plate = Vehicle(
                household_id=hh_0601.id,
                vehicle_type=VEHICLE_TYPE_MOTORBIKE,
                license_plate="29b1-567.89",
                registered_date=date(2026, 12, 1),
                status=VEHICLE_ACTIVE,
            )
            db.session.add(dup_plate)
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

            # 2. Biển số đã INACTIVE của hộ 0802 được phép đăng ký lại cho hộ đang ACTIVE
            reuse_plate = Vehicle(
                household_id=hh_0601.id,
                vehicle_type=VEHICLE_TYPE_MOTORBIKE,
                license_plate="29B1-802.00",
                registered_date=date(2026, 12, 1),
                status=VEHICLE_ACTIVE,
            )
            db.session.add(reuse_plate)
            db.session.commit()

            # 3. Hộ MOVED_OUT không được thêm xe ACTIVE
            moved_veh = Vehicle(
                household_id=hh_0802.id,
                vehicle_type=VEHICLE_TYPE_CAR,
                license_plate="30A-999.99",
                registered_date=date(2026, 12, 1),
                status=VEHICLE_ACTIVE,
            )
            db.session.add(moved_veh)
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

            # 4. Khi hộ 0601 chuyển sang MOVED_OUT -> toàn bộ xe ACTIVE tự động chuyển INACTIVE
            hh_0601.status = HOUSEHOLD_MOVED_OUT
            hh_0601.move_out_date = date(2026, 12, 15)
            db.session.commit()

            rem_active = Vehicle.query.filter_by(
                household_id=hh_0601.id, status=VEHICLE_ACTIVE
            ).count()
            self.assertEqual(rem_active, 0)
            deactivated = Vehicle.query.filter_by(
                household_id=hh_0601.id, status=VEHICLE_INACTIVE
            ).all()
            self.assertGreaterEqual(len(deactivated), 3)
            for v in deactivated:
                self.assertIsNotNone(v.cancelled_date)

    def test_03_utility_bill_constraints_and_finalized_lock(self):
        """Kiểm tra Trigger khóa sửa/xóa/thêm thu hộ tiện ích cho kỳ đã chốt."""
        with self.app.app_context():
            hh_12a05 = Household.query.filter_by(household_code="HK012A05").first()

            # Chặn thêm vào kỳ 2026-11 đã FINALIZED
            locked_bill = UtilityBill(
                period_code="2026-11",
                household_id=hh_12a05.id,
                utility_type=UTILITY_ELECTRICITY,
                amount=500000,
            )
            db.session.add(locked_bill)
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

            # Chặn số tiền âm
            neg_bill = UtilityBill(
                period_code="2027-01",
                household_id=hh_12a05.id,
                utility_type=UTILITY_ELECTRICITY,
                amount=-1000,
            )
            db.session.add(neg_bill)
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

    def test_04_sample_pages_rbac_and_combined_billing_period(self):
        """Kiểm thử giao diện mẫu v2.0, phân quyền và chốt kỳ hợp nhất 12/2026."""
        # 1. BQT truy cập các trang mẫu v2.0
        self._login("bqt_admin")
        for url in (
            "/parking/vehicles",
            "/utilities/bills",
            "/fees/categories",
            "/fees/billing-periods",
        ):
            res = self.client.get(url)
            self.assertEqual(res.status_code, 200, f"Lỗi mở {url}")
            html = res.get_data(as_text=True)
            self._assert_no_uc_labels(html, url)

        # Kiểm tra tải file Excel mẫu thu hộ
        tpl_res = self.client.get("/utilities/bills/template-xlsx?period=2026-12")
        self.assertEqual(tpl_res.status_code, 200)
        self.assertTrue(tpl_res.data.startswith(b"PK"))

        # BQT không được truy cập trang riêng của Cư dân
        self.assertEqual(self.client.get("/parking/my-vehicles").status_code, 403)

        # 2. BQT chốt kỳ 12/2026 hợp nhất: Vận hành (m²) + Gửi xe (xe) + Điện/Nước/Internet
        with self.app.app_context():
            mand_ids = [
                f.id
                for f in FeeType.query.filter_by(
                    fee_group=FEE_GROUP_MANDATORY, status=FEE_STATUS_OPEN
                ).all()
            ]
        token = self._get_csrf("/fees/billing-periods")
        commit_res = self.client.post(
            "/fees/billing-periods/commit",
            data={
                "csrf_token": token,
                "month": "12",
                "year": "2026",
                "due_date": "2026-12-25",
                "fee_ids": [str(x) for x in mand_ids],
                "auto_notify": "1",
            },
            follow_redirects=True,
        )
        self.assertEqual(commit_res.status_code, 200)
        self.assertIn("12/2026", commit_res.get_data(as_text=True))

        # Xác minh từng dòng hóa đơn kỳ 12/2026 của căn hộ 12A05
        with self.app.app_context():
            p12 = BillingPeriod.query.filter_by(period_code="2026-12").first()
            hh_12a05 = Household.query.filter_by(household_code="HK012A05").first()
            inv = Invoice.query.filter_by(
                billing_period_id=p12.id, household_id=hh_12a05.id
            ).first()
            self.assertIsNotNone(inv)
            by_code = {it.fee_type.code: it for it in inv.items}
            self.assertEqual(by_code["PHI_DV_CC"].amount, 855000)
            self.assertEqual(by_code["PHI_DV_CC"].fee_type.calc_method, CALC_METHOD_PER_SQM)
            self.assertEqual(by_code["PHI_QL_CC"].amount, 598500)
            self.assertEqual(by_code["PHI_XE_MAY"].amount, 140000)
            self.assertEqual(by_code["PHI_XE_MAY"].fee_type.calc_method, CALC_METHOD_PER_VEHICLE)
            self.assertEqual(int(by_code["PHI_XE_MAY"].quantity_snapshot), 2)
            self.assertEqual(by_code["PHI_O_TO"].amount, 1200000)
            self.assertEqual(by_code["THU_HO_DIEN"].amount, 1150000)
            self.assertEqual(by_code["THU_HO_DIEN"].fee_type.calc_method, CALC_METHOD_UTILITY_BILL)
            self.assertEqual(by_code["THU_HO_NUOC"].amount, 240000)
            self.assertEqual(by_code["THU_HO_INTERNET"].amount, 250000)
            # 855.000 + 598.500 + 140.000 + 1.200.000 + 1.150.000 + 240.000 + 250.000 = 4.433.500
            self.assertEqual(inv.total_amount, 4433500)

        # 3. Cư dân 12A05 đăng nhập kiểm tra trang Phương tiện & Công nợ
        token = self._get_csrf("/dashboard")
        self.client.post("/auth/logout", data={"csrf_token": token})
        self._login("cudan_12a05")

        # Cư dân bị chặn khỏi các route BQT
        self.assertEqual(self.client.get("/parking/vehicles").status_code, 403)
        self.assertEqual(self.client.get("/utilities/bills").status_code, 403)

        my_veh_res = self.client.get("/parking/my-vehicles")
        self.assertEqual(my_veh_res.status_code, 200)
        my_veh_html = my_veh_res.get_data(as_text=True)
        self._assert_no_uc_labels(my_veh_html, "/parking/my-vehicles")
        self.assertIn("29B1-567.89", my_veh_html)
        self.assertIn("30G-123.45", my_veh_html)
        self.assertIn("1.340.000", my_veh_html)
        # Không lộ xe của căn hộ khác
        self.assertNotIn("30K-999.01", my_veh_html)

        ob_res = self.client.get("/payments/obligations")
        self.assertEqual(ob_res.status_code, 200)
        ob_html = ob_res.get_data(as_text=True)
        self.assertIn("4.433.500", ob_html)
        self.assertIn("2 xe máy × 70.000 đ", ob_html)

    def test_05_parking_unit_price_update_protection_and_closed_rate(self):
        """Kiểm tra khóa xóa phí bắt buộc, đổi đơn giá gửi xe giữ nguyên kỳ đã chốt và CLOSED -> dự phí 0đ."""
        self._login("bqt_admin")

        with self.app.app_context():
            mb = FeeType.query.filter_by(code="PHI_XE_MAY").first()
            self.assertIsNotNone(mb)
            mb_id = mb.id
            mb_name = mb.name
            mand_ids = [
                f.id
                for f in FeeType.query.filter_by(
                    fee_group=FEE_GROUP_MANDATORY, status=FEE_STATUS_OPEN
                ).all()
            ]

        # 1. Không cho phép xóa vật lý khoản phí bắt buộc hệ thống dù chưa phát sinh hóa đơn
        token = self._get_csrf("/fees/categories")
        del_res = self.client.post(
            f"/fees/categories/{mb_id}/delete",
            data={"csrf_token": token},
            follow_redirects=True,
        )
        self.assertEqual(del_res.status_code, 200)
        with self.app.app_context():
            self.assertIsNotNone(db.session.get(FeeType, mb_id))

        # 2. Chốt kỳ 12/2026 với đơn giá gốc 70.000 đ/xe máy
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

        # 3. Đổi đơn giá xe máy lên 90.000 đ/xe qua UC12 (/fees/categories)
        token = self._get_csrf("/fees/categories")
        upd_res = self.client.post(
            f"/fees/categories/{mb_id}/update",
            data={
                "csrf_token": token,
                "name": mb_name,
                "unit_price": "90000",
                "end_date": "2027-12-31",
                "status": FEE_STATUS_OPEN,
                "description": "Điều chỉnh đơn giá xe máy",
            },
            follow_redirects=True,
        )
        self.assertEqual(upd_res.status_code, 200)

        with self.app.app_context():
            self.assertEqual(get_parking_unit_prices()[VEHICLE_TYPE_MOTORBIKE], 90000)
            p12 = BillingPeriod.query.filter_by(period_code="2026-12").first()
            hh_12a05 = Household.query.filter_by(household_code="HK012A05").first()
            inv = Invoice.query.filter_by(
                billing_period_id=p12.id, household_id=hh_12a05.id
            ).first()
            by_code = {it.fee_type.code: it for it in inv.items}
            # Hóa đơn đã chốt giữ nguyên snapshot giá cũ 70.000 đ
            self.assertEqual(by_code["PHI_XE_MAY"].unit_price_snapshot, 70000)
            self.assertEqual(by_code["PHI_XE_MAY"].amount, 140000)

        veh_res = self.client.get("/parking/vehicles")
        self.assertEqual(veh_res.status_code, 200)
        veh_html = veh_res.get_data(as_text=True)
        self._assert_no_uc_labels(veh_html, "/parking/vehicles")
        self.assertIn("90.000", veh_html)

        # 4. Đóng tạm thời phí xe máy (CLOSED) -> dự phí trả về 0đ để khớp UC26
        token = self._get_csrf("/fees/categories")
        close_res = self.client.post(
            f"/fees/categories/{mb_id}/update",
            data={
                "csrf_token": token,
                "name": mb_name,
                "unit_price": "90000",
                "end_date": "2027-12-31",
                "status": FEE_STATUS_CLOSED,
                "description": "Tạm ngưng thu phí xe máy",
            },
            follow_redirects=True,
        )
        self.assertEqual(close_res.status_code, 200)

        with self.app.app_context():
            rates = get_parking_unit_prices()
            self.assertEqual(rates[VEHICLE_TYPE_MOTORBIKE], 0)
            self.assertEqual(rates[VEHICLE_TYPE_CAR], 1200000)
            hh_12a05 = Household.query.filter_by(household_code="HK012A05").first()
            summary = get_household_parking_summary(hh_12a05.id)
            self.assertEqual(summary["motorbike_rate"], 0)
            self.assertEqual(summary["estimated_monthly_fee"], 1200000)


if __name__ == "__main__":
    unittest.main()
