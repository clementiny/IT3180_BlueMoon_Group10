"""Kiểm thử toàn diện lược đồ CSDL 16 bảng, SQL View v_invoice_summary, 12/12 SQLite Trigger,
toàn bộ Partial Unique Index và khóa ngoại ON DELETE RESTRICT (BlueMoon v2.0).
"""

from datetime import date
from decimal import Decimal
import unittest

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.models import (
    Apartment,
    BillingPeriod,
    CALC_METHOD_PER_VEHICLE,
    CALC_METHOD_UTILITY_BILL,
    CHANNEL_DIRECT,
    CHANNEL_ONLINE,
    FeeType,
    GENDER_MALE,
    HOUSEHOLD_ACTIVE,
    HOUSEHOLD_MOVED_OUT,
    Household,
    INVOICE_PAID,
    INVOICE_PARTIAL,
    INVOICE_PENDING,
    INVOICE_UNPAID,
    Invoice,
    InvoiceItem,
    METHOD_CASH,
    METHOD_VIETQR,
    PAYMENT_CONFIRMED,
    PAYMENT_MANDATORY,
    PAYMENT_PENDING,
    PAYMENT_VOLUNTARY,
    PERIOD_STATUS_FINALIZED,
    Payment,
    PaymentAllocation,
    RESIDENCE_PERMANENT,
    ROLE_RESIDENT,
    Resident,
    UTILITY_ELECTRICITY,
    UTILITY_WATER,
    User,
    UtilityBill,
    VEHICLE_ACTIVE,
    VEHICLE_INACTIVE,
    VEHICLE_TYPE_CAR,
    VEHICLE_TYPE_MOTORBIKE,
    Vehicle,
    db,
    utc_now,
)
from tests.base import BlueMoonTestCase

EXPECTED_TRIGGERS = {
    "trg_payment_allocations_validate_insert",
    "trg_payment_allocations_validate_update",
    "trg_payments_validate_confirm_overpay",
    "trg_users_validate_resident_household_insert",
    "trg_users_validate_resident_household_update",
    "trg_residents_block_split_active_user",
    "trg_vehicles_validate_insert",
    "trg_vehicles_validate_update",
    "trg_households_auto_deactivate_vehicles_on_move_out",
    "trg_utility_bills_block_finalized_insert",
    "trg_utility_bills_block_finalized_update",
    "trg_utility_bills_block_finalized_delete",
}


class DatabaseSchemaAndTriggersTest(BlueMoonTestCase):
    """Phủ trọn vẹn 12/12 Trigger, SQL View, Partial Unique Index và ON DELETE RESTRICT."""

    def test_schema_16_tables_view_all_12_triggers_and_seed_v2(self):
        """Kiểm tra đúng 16 bảng, View v_invoice_summary, tên cả 12 Trigger và dữ liệu gốc v2.0."""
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
            self.assertEqual(triggers, EXPECTED_TRIGGERS)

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

            xm = FeeType.query.filter_by(code="PHI_XE_MAY").first()
            ot = FeeType.query.filter_by(code="PHI_O_TO").first()
            elec = FeeType.query.filter_by(code="THU_HO_DIEN").first()
            self.assertEqual(xm.unit_price, 70000)
            self.assertEqual(xm.calc_method, CALC_METHOD_PER_VEHICLE)
            self.assertEqual(ot.unit_price, 1200000)
            self.assertEqual(ot.calc_method, CALC_METHOD_PER_VEHICLE)
            self.assertIsNone(elec.unit_price)
            self.assertEqual(elec.calc_method, CALC_METHOD_UTILITY_BILL)
            self.assertEqual(Vehicle.query.count(), 18)
            self.assertEqual(Vehicle.query.filter_by(status=VEHICLE_ACTIVE).count(), 14)

    def test_triggers_01_02_03_payment_allocations_and_overpay_protection(self):
        """Trigger #1, #2, #3: chặn phân bổ sai loại, chéo hộ và thu lố khi INSERT/UPDATE/CONFIRM."""
        with self.app.app_context():
            bqt = User.query.filter_by(username="bqt_admin").first()
            bqt_id = bqt.id
            hh_12a05 = Household.query.filter_by(household_code="HK012A05").first()
            hh_0601 = Household.query.filter_by(household_code="HK00601").first()
            ft_dv = FeeType.query.filter_by(code="PHI_DV_CC").first()
            ft_vol = FeeType.query.filter_by(code="DG2026_VNN").first()

            # Tạo kỳ & 2 hóa đơn độc lập: 100.000đ cho mỗi hộ
            bp = BillingPeriod(
                period_code="2027-05", month=5, year=2027,
                due_date=date(2027, 5, 25), status=PERIOD_STATUS_FINALIZED, created_by=bqt.id,
            )
            db.session.add(bp)
            db.session.flush()
            inv_a = Invoice(billing_period_id=bp.id, household_id=hh_12a05.id, created_by=bqt.id)
            inv_b = Invoice(billing_period_id=bp.id, household_id=hh_0601.id, created_by=bqt.id)
            db.session.add_all([inv_a, inv_b])
            db.session.flush()
            db.session.add_all([
                InvoiceItem(
                    invoice_id=inv_a.id, fee_type_id=ft_dv.id, fee_name_snapshot=ft_dv.name,
                    area_sqm_snapshot=Decimal("10.00"), unit_price_snapshot=10000, amount=100000,
                ),
                InvoiceItem(
                    invoice_id=inv_b.id, fee_type_id=ft_dv.id, fee_name_snapshot=ft_dv.name,
                    area_sqm_snapshot=Decimal("10.00"), unit_price_snapshot=10000, amount=100000,
                ),
            ])

            # Giao dịch VOLUNTARY để test Trigger #1 chặn sai loại
            p_vol = Payment(
                transaction_code="TRG-VOL-001", household_id=hh_12a05.id,
                payment_type=PAYMENT_VOLUNTARY, channel=CHANNEL_ONLINE, fee_type_id=ft_vol.id,
                amount=50000, payment_method=METHOD_VIETQR,
                bank_ref_code="FTTRGVOL001", transfer_time=utc_now(),
                payment_date=date(2027, 5, 1),
                status=PAYMENT_PENDING, submitted_by=bqt.id,
            )
            # Giao dịch MANDATORY CONFIRMED của hộ 12A05
            p_conf = Payment(
                transaction_code="TRG-CONF-001", receipt_code="BL-TRG-001",
                household_id=hh_12a05.id, payment_type=PAYMENT_MANDATORY, channel=CHANNEL_DIRECT,
                amount=60000, payment_method=METHOD_CASH, payment_date=date(2027, 5, 2),
                status=PAYMENT_CONFIRMED, submitted_by=bqt.id, confirmed_by=bqt.id,
                confirmed_at=utc_now(),
            )
            db.session.add_all([p_vol, p_conf])
            db.session.commit()

            # Trigger #1a: chặn phân bổ cho PAYMENT_VOLUNTARY
            db.session.add(PaymentAllocation(payment_id=p_vol.id, invoice_id=inv_a.id, allocated_amount=50000))
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

            # Trigger #1b: chặn phân bổ chéo hộ gia đình (12A05 -> hóa đơn 0601)
            db.session.add(PaymentAllocation(payment_id=p_conf.id, invoice_id=inv_b.id, allocated_amount=60000))
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

            # Trigger #1c: chặn INSERT phân bổ CONFIRMED vượt total_amount (120.000 > 100.000)
            db.session.add(PaymentAllocation(payment_id=p_conf.id, invoice_id=inv_a.id, allocated_amount=120000))
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

            # Tạo phân bổ hợp lệ 60.000đ cho inv_a để kiểm tra Trigger #2
            alloc = PaymentAllocation(payment_id=p_conf.id, invoice_id=inv_a.id, allocated_amount=60000)
            db.session.add(alloc)
            db.session.commit()

            # Trigger #2a: chặn UPDATE tăng allocated_amount vượt tổng 100.000đ
            alloc.allocated_amount = 110000
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

            # Trigger #2b: chặn UPDATE đổi invoice_id sang hóa đơn của hộ khác
            alloc = db.session.get(PaymentAllocation, alloc.id)
            alloc.invoice_id = inv_b.id
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

            # Trigger #3: 2 giao dịch PENDING trên inv_b (mỗi cái 70.000 <= 100.000, nhưng tổng 140.000 > 100.000)
            p_b1 = Payment(
                transaction_code="TRG-B1", household_id=hh_0601.id,
                payment_type=PAYMENT_MANDATORY, channel=CHANNEL_ONLINE,
                amount=70000, payment_method=METHOD_VIETQR,
                bank_ref_code="FTTRGB001", transfer_time=utc_now(),
                payment_date=date(2027, 5, 3),
                status=PAYMENT_PENDING, submitted_by=bqt.id,
            )
            p_b2 = Payment(
                transaction_code="TRG-B2", household_id=hh_0601.id,
                payment_type=PAYMENT_MANDATORY, channel=CHANNEL_ONLINE,
                amount=70000, payment_method=METHOD_VIETQR,
                bank_ref_code="FTTRGB002", transfer_time=utc_now(),
                payment_date=date(2027, 5, 4),
                status=PAYMENT_PENDING, submitted_by=bqt.id,
            )
            db.session.add_all([p_b1, p_b2])
            db.session.flush()
            db.session.add_all([
                PaymentAllocation(payment_id=p_b1.id, invoice_id=inv_b.id, allocated_amount=70000),
                PaymentAllocation(payment_id=p_b2.id, invoice_id=inv_b.id, allocated_amount=70000),
            ])
            db.session.commit()

            # Duyệt giao dịch 1 thành công
            p_b1.confirmed_by = bqt_id
            p_b1.confirmed_at = utc_now()
            p_b1.receipt_code = "BL-TRG-B1"
            p_b1.status = PAYMENT_CONFIRMED
            db.session.commit()

            # Duyệt tiếp giao dịch 2 -> Trigger #3 phải chặn thu lố
            p_b2.confirmed_by = bqt_id
            p_b2.confirmed_at = utc_now()
            p_b2.receipt_code = "BL-TRG-B2"
            p_b2.status = PAYMENT_CONFIRMED
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

    def test_triggers_04_05_06_users_residents_consistency_and_split_guard(self):
        """Trigger #4, #5, #6: khớp household_id giữa users & residents; cấm tách hộ khi chưa khóa tài khoản cũ."""
        with self.app.app_context():
            hh_0602 = Household.query.filter_by(household_code="HK00602").first()
            hh_0801 = Household.query.filter_by(household_code="HK00801").first()
            r_tuan_0602 = Resident.query.filter_by(cccd="001088004411").first()
            r_huong_0801 = Resident.query.filter_by(cccd="001191005522").first()

            # Trigger #4: chặn INSERT user RESIDENT gắn household của 0602 nhưng resident của 0801
            bad_user = User(
                username="bad_link_user",
                role=ROLE_RESIDENT,
                full_name="Test Link",
                phone="0912345600",
                email="bad_link@bluemoon.vn",
                household_id=hh_0602.id,
                resident_id=r_huong_0801.id,
                is_active=True,
            )
            bad_user.set_password("TestPass123", rounds=10)
            db.session.add(bad_user)
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

            # Trigger #5: chặn UPDATE user đang is_active=1 trỏ sang resident thuộc hộ khác
            u_12a05 = User.query.filter_by(username="cudan_12a05").first()
            u_12a05.resident_id = r_tuan_0602.id
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

            # Trigger #6: chặn đổi residents.household_id khi tài khoản gắn với nhân khẩu đó vẫn is_active=1
            u_1501 = User.query.filter_by(username="cudan_1501").first()
            r_1501_id = u_1501.resident_id
            r_1501 = db.session.get(Resident, r_1501_id)
            r_1501.household_id = hh_0602.id
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

            # Sau khi khóa tài khoản cũ (is_active=0) -> tách sang hộ khác được và giữ nguyên tài khoản cũ
            u_1501 = User.query.filter_by(username="cudan_1501").first()
            u_1501.is_active = False
            u_1501.deactivated_at = utc_now()
            u_1501.deactivation_reason = "Tách hộ sang căn hộ khác"
            db.session.commit()

            r_1501 = db.session.get(Resident, r_1501_id)
            r_1501.is_head = False
            r_1501.household_id = hh_0801.id
            db.session.commit()
            self.assertEqual(db.session.get(Resident, r_1501_id).household_id, hh_0801.id)
            self.assertIsNotNone(User.query.filter_by(username="cudan_1501", is_active=False).first())

    def test_triggers_07_08_09_vehicles_constraints_and_move_out_edge(self):
        """Trigger #7, #8, #9: biển số duy nhất ACTIVE, chặn thêm/bật xe hộ MOVED_OUT, tự hủy kể cả biên ngày."""
        with self.app.app_context():
            hh_0601 = Household.query.filter_by(household_code="HK00601").first()
            hh_0802 = Household.query.filter_by(household_code="HK00802").first()

            # Partial Unique biển số không phân biệt hoa/thường
            db.session.add(
                Vehicle(
                    household_id=hh_0601.id,
                    vehicle_type=VEHICLE_TYPE_MOTORBIKE,
                    license_plate="29b1-567.89",
                    registered_date=date(2026, 12, 1),
                    status=VEHICLE_ACTIVE,
                )
            )
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

            # Cho phép tái sử dụng biển số INACTIVE của hộ 0802
            db.session.add(
                Vehicle(
                    household_id=hh_0601.id,
                    vehicle_type=VEHICLE_TYPE_MOTORBIKE,
                    license_plate="29B1-802.00",
                    registered_date=date(2026, 12, 1),
                    status=VEHICLE_ACTIVE,
                )
            )
            db.session.commit()

            # Trigger #7: chặn INSERT xe ACTIVE cho hộ MOVED_OUT (0802)
            db.session.add(
                Vehicle(
                    household_id=hh_0802.id,
                    vehicle_type=VEHICLE_TYPE_CAR,
                    license_plate="30A-999.99",
                    registered_date=date(2026, 12, 1),
                    status=VEHICLE_ACTIVE,
                )
            )
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

            # Trigger #8: chặn UPDATE kích hoạt lại xe INACTIVE -> ACTIVE cho hộ MOVED_OUT (0802)
            old_veh_0802 = Vehicle.query.filter_by(
                household_id=hh_0802.id, status=VEHICLE_INACTIVE
            ).first()
            old_veh_0802.status = VEHICLE_ACTIVE
            old_veh_0802.cancelled_date = None
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

            # Trigger #9 (kèm ca biên move_out_date < registered_date của 1 xe):
            # Trigger phải tự kẹp cancelled_date = registered_date để không lỗi ck_vehicles_cancelled_pair
            db.session.add(
                Vehicle(
                    household_id=hh_0601.id,
                    vehicle_type=VEHICLE_TYPE_MOTORBIKE,
                    license_plate="29Z9-601.01",
                    registered_date=date(2026, 12, 20),
                    status=VEHICLE_ACTIVE,
                )
            )
            db.session.commit()

            hh_0601.status = HOUSEHOLD_MOVED_OUT
            hh_0601.move_out_date = date(2026, 12, 15)  # < 2026-12-20
            db.session.commit()

            self.assertEqual(
                Vehicle.query.filter_by(household_id=hh_0601.id, status=VEHICLE_ACTIVE).count(),
                0,
            )
            edge_veh = Vehicle.query.filter_by(license_plate="29Z9-601.01").first()
            self.assertEqual(edge_veh.status, VEHICLE_INACTIVE)
            self.assertEqual(edge_veh.cancelled_date, edge_veh.registered_date)

    def test_triggers_10_11_12_utility_bills_finalized_lock_and_checks(self):
        """Trigger #10, #11, #12: chặn thêm/sửa/xóa utility_bills kỳ FINALIZED, chặn hộ MOVED_OUT & số tiền âm."""
        with self.app.app_context():
            bqt = User.query.filter_by(username="bqt_admin").first()
            bqt_id = bqt.id
            hh_12a05 = Household.query.filter_by(household_code="HK012A05").first()
            hh_0802 = Household.query.filter_by(household_code="HK00802").first()

            # Trigger #10a: chặn INSERT vào kỳ 2026-11 đã FINALIZED
            db.session.add(
                UtilityBill(
                    period_code="2026-11", household_id=hh_12a05.id,
                    utility_type=UTILITY_ELECTRICITY, amount=500000,
                )
            )
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

            # Trigger #10b: chặn INSERT cho hộ MOVED_OUT (0802) dù kỳ chưa chốt
            db.session.add(
                UtilityBill(
                    period_code="2027-02", household_id=hh_0802.id,
                    utility_type=UTILITY_WATER, amount=100000,
                )
            )
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

            # CHECK amount >= 0
            db.session.add(
                UtilityBill(
                    period_code="2027-01", household_id=hh_12a05.id,
                    utility_type=UTILITY_ELECTRICITY, amount=-1000,
                )
            )
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

            # Chốt kỳ 2026-12 (đã có dữ liệu UtilityBill từ seed) để test Trigger #11 và #12
            db.session.add(
                BillingPeriod(
                    period_code="2026-12", month=12, year=2026,
                    due_date=date(2026, 12, 25), status=PERIOD_STATUS_FINALIZED, created_by=bqt.id,
                )
            )
            db.session.commit()

            bill_dec = UtilityBill.query.filter_by(
                period_code="2026-12", household_id=hh_12a05.id, utility_type=UTILITY_ELECTRICITY
            ).first()
            self.assertIsNotNone(bill_dec)

            # Trigger #11a: chặn UPDATE số tiền của kỳ đã FINALIZED
            bill_dec.amount = 1
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

            # Trigger #11b: chặn UPDATE chuyển period_code từ kỳ mở (2027-01) sang kỳ đã chốt (2026-11)
            bill_jan = UtilityBill.query.filter_by(period_code="2027-01").first()
            if bill_jan is not None:
                bill_jan.period_code = "2026-11"
                with self.assertRaises(IntegrityError):
                    db.session.commit()
                db.session.rollback()

            # Trigger #12: chặn DELETE bản ghi của kỳ đã FINALIZED
            bill_dec = UtilityBill.query.filter_by(
                period_code="2026-12", household_id=hh_12a05.id, utility_type=UTILITY_ELECTRICITY
            ).first()
            db.session.delete(bill_dec)
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

    def test_sql_view_v_invoice_summary_matches_all_four_statuses(self):
        """SQL View v_invoice_summary khớp chính xác 100% với ORM Invoice trên cả 4 trạng thái."""
        with self.app.app_context():
            bqt = User.query.filter_by(username="bqt_admin").first()
            ft_dv = FeeType.query.filter_by(code="PHI_DV_CC").first()
            hhs = Household.query.filter_by(status=HOUSEHOLD_ACTIVE).order_by(Household.id.asc()).limit(4).all()

            bp = BillingPeriod(
                period_code="2027-06", month=6, year=2027,
                due_date=date(2027, 6, 25), status=PERIOD_STATUS_FINALIZED, created_by=bqt.id,
            )
            db.session.add(bp)
            db.session.flush()

            invs = []
            for hh in hhs:
                inv = Invoice(billing_period_id=bp.id, household_id=hh.id, created_by=bqt.id)
                db.session.add(inv)
                db.session.flush()
                db.session.add(
                    InvoiceItem(
                        invoice_id=inv.id, fee_type_id=ft_dv.id, fee_name_snapshot=ft_dv.name,
                        area_sqm_snapshot=Decimal("10.00"), unit_price_snapshot=10000, amount=100000,
                    )
                )
                invs.append(inv)
            db.session.flush()

            # invs[0] -> UNPAID; invs[1] -> PENDING (40k); invs[2] -> PARTIAL (60k); invs[3] -> PAID (100k)
            p_pend = Payment(
                transaction_code="VW-PEND", household_id=hhs[1].id,
                payment_type=PAYMENT_MANDATORY, channel=CHANNEL_ONLINE, amount=40000,
                payment_method=METHOD_VIETQR,
                bank_ref_code="FTVWPEND01", transfer_time=utc_now(),
                payment_date=date(2027, 6, 5),
                status=PAYMENT_PENDING, submitted_by=bqt.id,
            )
            p_part = Payment(
                transaction_code="VW-PART", receipt_code="BL-VW-PART", household_id=hhs[2].id,
                payment_type=PAYMENT_MANDATORY, channel=CHANNEL_DIRECT, amount=60000,
                payment_method=METHOD_CASH, payment_date=date(2027, 6, 6),
                status=PAYMENT_CONFIRMED, submitted_by=bqt.id, confirmed_by=bqt.id, confirmed_at=utc_now(),
            )
            p_paid = Payment(
                transaction_code="VW-PAID", receipt_code="BL-VW-PAID", household_id=hhs[3].id,
                payment_type=PAYMENT_MANDATORY, channel=CHANNEL_DIRECT, amount=100000,
                payment_method=METHOD_CASH, payment_date=date(2027, 6, 7),
                status=PAYMENT_CONFIRMED, submitted_by=bqt.id, confirmed_by=bqt.id, confirmed_at=utc_now(),
            )
            db.session.add_all([p_pend, p_part, p_paid])
            db.session.flush()
            db.session.add_all([
                PaymentAllocation(payment_id=p_pend.id, invoice_id=invs[1].id, allocated_amount=40000),
                PaymentAllocation(payment_id=p_part.id, invoice_id=invs[2].id, allocated_amount=60000),
                PaymentAllocation(payment_id=p_paid.id, invoice_id=invs[3].id, allocated_amount=100000),
            ])
            db.session.commit()

            expected_statuses = [INVOICE_UNPAID, INVOICE_PENDING, INVOICE_PARTIAL, INVOICE_PAID]
            for inv, exp_status in zip(invs, expected_statuses):
                row = db.session.execute(
                    text(
                        "SELECT total_amount, paid_amount, pending_amount, remaining_debt, "
                        "available_debt, status FROM v_invoice_summary WHERE invoice_id = :iid"
                    ),
                    {"iid": inv.id},
                ).mappings().one()
                self.assertEqual(row["total_amount"], inv.total_amount)
                self.assertEqual(row["paid_amount"], inv.paid_amount)
                self.assertEqual(row["pending_amount"], inv.pending_amount)
                self.assertEqual(row["remaining_debt"], inv.remaining_debt)
                self.assertEqual(row["available_debt"], inv.available_debt)
                self.assertEqual(row["status"], exp_status)
                self.assertEqual(inv.status, exp_status)

    def test_partial_unique_indexes_and_on_delete_restrict(self):
        """Kiểm tra 5 Partial Unique Index cốt lõi và ràng buộc cấm xóa vật lý ON DELETE RESTRICT."""
        with self.app.app_context():
            hh_12a05 = Household.query.filter_by(household_code="HK012A05").first()
            apt_12a05 = hh_12a05.apartment
            r_mai = Resident.query.filter_by(
                household_id=hh_12a05.id, full_name="Trần Thị Mai"
            ).first()

            # 1. uq_active_household_per_apartment
            db.session.add(
                Household(
                    household_code="HKDUP12A05", apartment_id=apt_12a05.id,
                    move_in_date=date(2026, 12, 1), contact_phone="0912345699",
                    contact_email="dup@bluemoon.vn", status=HOUSEHOLD_ACTIVE,
                )
            )
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

            # 2. uq_one_head_per_household
            r_mai.is_head = True
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

            # 3. uq_active_resident_cccd
            db.session.add(
                Resident(
                    household_id=hh_12a05.id, full_name="Trùng CCCD",
                    date_of_birth=date(1995, 1, 1), gender=GENDER_MALE,
                    cccd="001090012345", relationship_to_head="Em",
                    residence_status=RESIDENCE_PERMANENT,
                )
            )
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

            # 4. uq_active_resident_account_per_household
            u_dup_hh = User(
                username="dup_hh_12a05", role=ROLE_RESIDENT, full_name="Trần Thị Mai",
                phone="0912345679", email="mai.dup@bluemoon.vn",
                household_id=hh_12a05.id, resident_id=r_mai.id, is_active=True,
            )
            u_dup_hh.set_password("TestPass123", rounds=10)
            db.session.add(u_dup_hh)
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

            # 5. uq_active_user_email (chặn trùng active, cho phép tái dùng email của tài khoản is_active=0)
            hh_0602 = Household.query.filter_by(household_code="HK00602").first()
            r_tuan = Resident.query.filter_by(cccd="001088004411").first()
            u_dup_email = User(
                username="dup_email_active", role=ROLE_RESIDENT, full_name="Phạm Minh Tuấn",
                phone="0904111333", email="AN.NV12A05@GMAIL.COM",
                household_id=hh_0602.id, resident_id=r_tuan.id, is_active=True,
            )
            u_dup_email.set_password("TestPass123", rounds=10)
            db.session.add(u_dup_email)
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

            # Email của cudan_0802_old (is_active=0) được phép tái sử dụng
            u_reuse_email = User(
                username="reuse_old_email", role=ROLE_RESIDENT, full_name="Phạm Minh Tuấn",
                phone="0904111333", email="long.dt0802@gmail.com",
                household_id=hh_0602.id, resident_id=r_tuan.id, is_active=True,
            )
            u_reuse_email.set_password("TestPass123", rounds=10)
            db.session.add(u_reuse_email)
            db.session.commit()

            # 6. ON DELETE RESTRICT trên apartments, households, fee_types
            with self.assertRaises(IntegrityError):
                db.session.execute(
                    text("DELETE FROM apartments WHERE id = :aid"), {"aid": apt_12a05.id}
                )
            db.session.rollback()

            with self.assertRaises(IntegrityError):
                db.session.execute(
                    text("DELETE FROM households WHERE id = :hid"), {"hid": hh_12a05.id}
                )
            db.session.rollback()

            ft_dv = FeeType.query.filter_by(code="PHI_DV_CC").first()
            with self.assertRaises(IntegrityError):
                db.session.execute(
                    text("DELETE FROM fee_types WHERE id = :fid"), {"fid": ft_dv.id}
                )
            db.session.rollback()


if __name__ == "__main__":
    unittest.main()
