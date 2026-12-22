"""Kiểm thử đơn vị chuyên sâu các quy tắc nghiệp vụ tài chính & cư dân tầng model/helper.

Bao phủ từ mức cơ bản đến trung bình - khó:
- Mật khẩu & hiệu lực tài khoản gắn trạng thái nhân khẩu/hộ gia đình
- Đồng bộ Single Source of Truth (Chủ hộ vs Thành viên thường)
- Sinh mã định danh tuần tự và đặt lại theo tháng
- create_mandatory_payment(): guard, đa kỳ, thu trực tiếp vs trực tuyến, ca biên dư nợ lẻ < 1.000đ
- Vòng đời trạng thái Invoice & làm tròn allocated_paid_by_fee_type() trên 3 nhóm phí
- Diễn giải công thức InvoiceItem.formatted_formula cho cả 4 phương pháp tính phí
- TemporaryResidence.is_effective_active & end_record() khi có nhiều phiếu tạm trú
- Apartment.status, Household.active_members & Resident.can_register_account
- Đơn giá gửi xe OPEN / CLOSED / hết hạn
"""

from datetime import date, datetime, timedelta
from decimal import Decimal
import unittest

from app.models import (
    APT_OCCUPIED,
    APT_VACANT,
    Apartment,
    BillingPeriod,
    CHANNEL_DIRECT,
    CHANNEL_ONLINE,
    FEE_STATUS_CLOSED,
    FeeType,
    GENDER_FEMALE,
    HOUSEHOLD_ACTIVE,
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
    PERIOD_STATUS_FINALIZED,
    Payment,
    PaymentAllocation,
    RESIDENCE_DECEASED,
    RESIDENCE_MOVED_OUT,
    RESIDENCE_PERMANENT,
    RESIDENCE_TEMPORARY_ABSENCE,
    RESIDENCE_TEMPORARY_RESIDENCE,
    ROLE_RESIDENT,
    Resident,
    TEMP_STATUS_ACTIVE,
    TEMP_STATUS_ENDED,
    TEMP_TYPE_ABSENCE,
    TEMP_TYPE_RESIDENCE,
    TemporaryResidence,
    User,
    VEHICLE_TYPE_CAR,
    VEHICLE_TYPE_MOTORBIKE,
    db,
    utc_now,
)
from app.utils import (
    create_mandatory_payment,
    generate_sequence_code,
    get_household_parking_summary,
    get_parking_unit_prices,
    sync_contact_info,
    today_vn,
)
from tests.base import BlueMoonTestCase


class ModelsAndBusinessRulesUnitTest(BlueMoonTestCase):
    """Kiểm thử sâu quy tắc nghiệp vụ cư dân, tài khoản và tài chính trên SQLite tạm."""

    def test_user_password_hashing_and_session_validity_edge_cases(self):
        """Mật khẩu bcrypt cost >= 10; tài khoản đang is_active=True vẫn mất hiệu lực khi nhân khẩu đổi trạng thái/hộ."""
        with self.app.app_context():
            bqt = User.query.filter_by(username="bqt_admin").first()
            self.assertNotEqual(bqt.password_hash, "BlueMoon@2026")
            self.assertTrue(bqt.password_hash.startswith(("$2b$", "$2a$")))
            self.assertGreaterEqual(int(bqt.password_hash.split("$")[2]), 10)
            self.assertTrue(bqt.check_password("BlueMoon@2026"))
            self.assertFalse(bqt.check_password("SaiMatKhau"))
            self.assertTrue(bqt.is_valid_session_user())

            # Hộ đã chuyển đi
            moved = User.query.filter_by(username="cudan_0802_old").first()
            self.assertFalse(moved.is_valid_session_user())

            # Ca khó: tài khoản vẫn is_active=True nhưng trạng thái cư trú của nhân khẩu không còn hợp lệ
            u_1501 = User.query.filter_by(username="cudan_1501").first()
            self.assertTrue(u_1501.is_valid_session_user())

            r_1501 = u_1501.resident
            r_1501.residence_status = RESIDENCE_TEMPORARY_RESIDENCE
            self.assertFalse(u_1501.is_valid_session_user())

            r_1501.residence_status = RESIDENCE_DECEASED
            self.assertFalse(u_1501.is_valid_session_user())

            r_1501.residence_status = RESIDENCE_PERMANENT
            self.assertTrue(u_1501.is_valid_session_user())

    def test_sync_contact_info_head_vs_non_head_ssot(self):
        """Chủ hộ cập nhật đồng bộ cả 3 bảng; thành viên thường tuyệt đối không ghi đè Household."""
        with self.app.app_context():
            hh_12a05 = Household.query.filter_by(household_code="HK012A05").first()
            u_an = User.query.filter_by(username="cudan_12a05").first()
            r_an = u_an.resident
            r_mai = Resident.query.filter_by(
                household_id=hh_12a05.id, full_name="Trần Thị Mai"
            ).first()
            self.assertTrue(r_an.is_head)
            self.assertFalse(r_mai.is_head)

            # 1. Chủ hộ đồng bộ cả User + Resident + Household
            sync_contact_info(
                user=u_an,
                resident=r_an,
                household=hh_12a05,
                phone="0911000111",
                email="an.head@bluemoon.vn",
                full_name="  Nguyễn   Văn  An  ",
            )
            self.assertEqual(u_an.full_name, "Nguyễn Văn An")
            self.assertEqual(r_an.full_name, "Nguyễn Văn An")
            self.assertEqual(u_an.phone, "0911000111")
            self.assertEqual(r_an.phone, "0911000111")
            self.assertEqual(hh_12a05.contact_phone, "0911000111")
            self.assertEqual(hh_12a05.contact_email, "an.head@bluemoon.vn")

            # 2. Thành viên thường chỉ đồng bộ User/Resident, không ghi đè Household
            sync_contact_info(
                user=None,
                resident=r_mai,
                household=hh_12a05,
                phone="0988777666",
                email="mai.member@bluemoon.vn",
            )
            self.assertEqual(r_mai.phone, "0988777666")
            self.assertEqual(r_mai.email, "mai.member@bluemoon.vn")
            self.assertEqual(hh_12a05.contact_phone, "0911000111")
            self.assertEqual(hh_12a05.contact_email, "an.head@bluemoon.vn")

    def test_generate_sequence_code_increment_and_month_rollover(self):
        """Sinh mã tuần tự trong cùng tháng, đặt lại về 0001 khi sang tháng mới và hỗ trợ dấu phân tách '_'."""
        with self.app.app_context():
            bqt = User.query.filter_by(username="bqt_admin").first()
            hh = Household.query.filter_by(household_code="HK012A05").first()

            dt_dec = datetime(2026, 12, 15, 10, 0)
            dt_jan = datetime(2027, 1, 5, 10, 0)

            code1 = generate_sequence_code("GDTEST", Payment, "transaction_code", sep="-", digits=4, dt=dt_dec)
            self.assertEqual(code1, "GDTEST-202612-0001")
            p1 = Payment(
                transaction_code=code1,
                household_id=hh.id,
                payment_type=PAYMENT_MANDATORY,
                channel=CHANNEL_ONLINE,
                amount=10000,
                payment_method=METHOD_VIETQR,
                bank_ref_code="FTSEQTEST001",
                transfer_time=dt_dec,
                payment_date=date(2026, 12, 15),
                status=PAYMENT_PENDING,
                submitted_by=bqt.id,
            )
            db.session.add(p1)
            db.session.flush()

            code2 = generate_sequence_code("GDTEST", Payment, "transaction_code", sep="-", digits=4, dt=dt_dec)
            self.assertEqual(code2, "GDTEST-202612-0002")

            # Sang tháng 01/2027 -> tự đặt lại số thứ tự về 0001
            code_next_month = generate_sequence_code("GDTEST", Payment, "transaction_code", sep="-", digits=4, dt=dt_jan)
            self.assertEqual(code_next_month, "GDTEST-202701-0001")

            # Định dạng sep='_' và 3 chữ số (dùng cho thông báo/biến động)
            code_underscore = generate_sequence_code("TBTEST", Payment, "transaction_code", sep="_", digits=3, dt=dt_dec)
            self.assertEqual(code_underscore, "TBTEST202612_001")
            db.session.rollback()

    def test_create_mandatory_payment_validation_guards(self):
        """create_mandatory_payment() chặn rỗng, trùng hóa đơn, số tiền <= 0, < 1.000đ, vượt nợ và sai hộ."""
        with self.app.app_context():
            user_12a05 = User.query.filter_by(username="cudan_12a05").first()
            hh_12a05_id = user_12a05.household_id
            hh_0601 = Household.query.filter_by(household_code="HK00601").first()
            inv_12a05 = (
                Invoice.query.filter_by(household_id=hh_12a05_id)
                .order_by(Invoice.id.desc())
                .first()
            )
            inv_0601 = (
                Invoice.query.filter_by(household_id=hh_0601.id)
                .order_by(Invoice.id.desc())
                .first()
            )
            Payment.query.filter_by(household_id=hh_12a05_id, status=PAYMENT_PENDING).delete()
            db.session.commit()

            with self.assertRaises(ValueError):
                create_mandatory_payment(hh_12a05_id, [], METHOD_VIETQR, user_12a05.id)

            with self.assertRaises(ValueError):
                create_mandatory_payment(
                    hh_12a05_id,
                    [(inv_12a05.id, 10000), (inv_12a05.id, 10000)],
                    METHOD_VIETQR,
                    user_12a05.id,
                )

            with self.assertRaises(ValueError):
                create_mandatory_payment(
                    hh_12a05_id, [(inv_12a05.id, 0)], METHOD_VIETQR, user_12a05.id
                )

            if inv_12a05.available_debt >= 1000:
                with self.assertRaises(ValueError):
                    create_mandatory_payment(
                        hh_12a05_id, [(inv_12a05.id, 500)], METHOD_VIETQR, user_12a05.id
                    )

            with self.assertRaises(ValueError):
                create_mandatory_payment(
                    hh_12a05_id,
                    [(inv_12a05.id, inv_12a05.available_debt + 1000)],
                    METHOD_VIETQR,
                    user_12a05.id,
                    channel=CHANNEL_ONLINE,
                )

            with self.assertRaises(ValueError):
                create_mandatory_payment(
                    hh_12a05_id, [(inv_0601.id, 5000)], METHOD_VIETQR, user_12a05.id
                )

    def test_create_mandatory_payment_multi_period_direct_and_small_debt_edge(self):
        """Thanh toán đa kỳ online (PENDING), thu trực tiếp (CONFIRMED có BL-...), và ca biên dư nợ lẻ 500đ."""
        with self.app.app_context():
            bqt = User.query.filter_by(username="bqt_admin").first()
            bqt_id = bqt.id
            u_12a05 = User.query.filter_by(username="cudan_12a05").first()
            u_12a05_id = u_12a05.id
            hh_id = u_12a05.household_id
            fee_dv = FeeType.query.filter_by(code="PHI_DV_CC").first()

            # Tạo 2 kỳ kiểm thử độc lập (2027-02 và 2027-03)
            bp1 = BillingPeriod(
                period_code="2027-02", month=2, year=2027,
                due_date=date(2027, 2, 25), status=PERIOD_STATUS_FINALIZED, created_by=bqt.id,
            )
            bp2 = BillingPeriod(
                period_code="2027-03", month=3, year=2027,
                due_date=date(2027, 3, 25), status=PERIOD_STATUS_FINALIZED, created_by=bqt.id,
            )
            db.session.add_all([bp1, bp2])
            db.session.flush()

            inv1 = Invoice(billing_period_id=bp1.id, household_id=hh_id, created_by=bqt.id)
            inv2 = Invoice(billing_period_id=bp2.id, household_id=hh_id, created_by=bqt.id)
            db.session.add_all([inv1, inv2])
            db.session.flush()

            db.session.add_all([
                InvoiceItem(
                    invoice_id=inv1.id, fee_type_id=fee_dv.id, fee_name_snapshot=fee_dv.name,
                    area_sqm_snapshot=Decimal("85.50"), unit_price_snapshot=10000, amount=10500,
                ),
                InvoiceItem(
                    invoice_id=inv2.id, fee_type_id=fee_dv.id, fee_name_snapshot=fee_dv.name,
                    area_sqm_snapshot=Decimal("85.50"), unit_price_snapshot=10000, amount=20000,
                ),
            ])
            db.session.commit()

            # 1. Nộp trực tuyến đa kỳ: PENDING, chưa trừ remaining_debt, giảm available_debt
            p_online = create_mandatory_payment(
                household_id=hh_id,
                allocations=[(inv1.id, 10000), (inv2.id, 15000)],
                payment_method=METHOD_VIETQR,
                submitted_by=u_12a05.id,
                channel=CHANNEL_ONLINE,
                payment_date=date(2027, 2, 10),
                bank_ref_code="FTUNITMULTI01",
                transfer_time=datetime(2027, 2, 10, 9, 0),
            )
            self.assertEqual(p_online.status, PAYMENT_PENDING)
            self.assertIsNone(p_online.receipt_code)
            self.assertEqual(p_online.amount, 25000)
            db.session.refresh(inv1)
            db.session.refresh(inv2)
            self.assertEqual(inv1.remaining_debt, 10500)
            self.assertEqual(inv1.available_debt, 500)
            self.assertEqual(inv2.remaining_debt, 20000)
            self.assertEqual(inv2.available_debt, 5000)

            # 2. Thu trực tiếp (CHANNEL_DIRECT) trên inv1 đúng 10.000đ -> CONFIRMED, sinh BL-...
            p_direct = create_mandatory_payment(
                household_id=hh_id,
                allocations=[(inv1.id, 10000)],
                payment_method=METHOD_CASH,
                submitted_by=bqt.id,
                channel=CHANNEL_DIRECT,
                payment_date=date(2027, 2, 11),
            )
            self.assertEqual(p_direct.status, PAYMENT_CONFIRMED)
            self.assertTrue(p_direct.receipt_code.startswith("BL-202702-"))
            self.assertIsNotNone(p_direct.confirmed_at)
            db.session.refresh(inv1)
            self.assertEqual(inv1.remaining_debt, 500)

            # 3. Ca biên: dư nợ lẻ đúng 500đ (< 1.000đ) vẫn được phép tất toán bằng CHANNEL_DIRECT
            p_tail = create_mandatory_payment(
                household_id=hh_id,
                allocations=[(inv1.id, 500)],
                payment_method=METHOD_CASH,
                submitted_by=bqt.id,
                channel=CHANNEL_DIRECT,
                payment_date=date(2027, 2, 12),
            )
            self.assertEqual(p_tail.amount, 500)
            db.session.refresh(inv1)
            self.assertEqual(inv1.remaining_debt, 0)
            self.assertEqual(inv1.status, INVOICE_PAID)

    def test_invoice_status_transitions_and_allocated_paid_rounding_3_groups(self):
        """Chuyển trạng thái UNPAID -> PENDING -> PARTIAL -> PAID & bảo toàn từng đồng khi làm tròn 3 nhóm phí."""
        with self.app.app_context():
            bqt = User.query.filter_by(username="bqt_admin").first()
            bqt_id = bqt.id
            u_12a05 = User.query.filter_by(username="cudan_12a05").first()
            u_12a05_id = u_12a05.id
            hh_id = u_12a05.household_id
            ft_dv = FeeType.query.filter_by(code="PHI_DV_CC").first()
            ft_xm = FeeType.query.filter_by(code="PHI_XE_MAY").first()
            ft_dien = FeeType.query.filter_by(code="THU_HO_DIEN").first()

            bp = BillingPeriod(
                period_code="2027-04", month=4, year=2027,
                due_date=date(2027, 4, 25), status=PERIOD_STATUS_FINALIZED, created_by=bqt.id,
            )
            db.session.add(bp)
            db.session.flush()
            inv = Invoice(billing_period_id=bp.id, household_id=hh_id, created_by=bqt.id)
            db.session.add(inv)
            db.session.flush()
            items = [
                InvoiceItem(
                    invoice_id=inv.id, fee_type_id=ft_dv.id, fee_name_snapshot=ft_dv.name,
                    area_sqm_snapshot=Decimal("85.50"), unit_price_snapshot=10000, amount=855001,
                ),
                InvoiceItem(
                    invoice_id=inv.id, fee_type_id=ft_xm.id, fee_name_snapshot=ft_xm.name,
                    quantity_snapshot=Decimal("2.00"), unit_price_snapshot=70000, amount=140001,
                ),
                InvoiceItem(
                    invoice_id=inv.id, fee_type_id=ft_dien.id, fee_name_snapshot=ft_dien.name,
                    amount=1000001,
                ),
            ]
            db.session.add_all(items)
            db.session.commit()
            total = 855001 + 140001 + 1000001  # 1.995.003

            # UNPAID
            self.assertEqual(inv.total_amount, total)
            self.assertEqual(inv.status, INVOICE_UNPAID)
            self.assertEqual(inv.allocated_paid_by_fee_type(), {ft_dv.id: 0, ft_xm.id: 0, ft_dien.id: 0})

            # PENDING
            p_pend = create_mandatory_payment(
                hh_id, [(inv.id, 1000001)], METHOD_VIETQR, u_12a05_id,
                channel=CHANNEL_ONLINE, payment_date=date(2027, 4, 10),
                bank_ref_code="FTUNITROUND01", transfer_time=datetime(2027, 4, 10, 8, 30),
            )
            db.session.refresh(inv)
            self.assertEqual(inv.status, INVOICE_PENDING)

            # PARTIAL (duyệt giao dịch lẻ 1.000.001đ)
            p_pend.confirmed_by = bqt_id
            p_pend.confirmed_at = utc_now()
            p_pend.receipt_code = "BL-UNIT-ROUND-01"
            p_pend.status = PAYMENT_CONFIRMED
            db.session.commit()
            db.session.refresh(inv)
            self.assertEqual(inv.status, INVOICE_PARTIAL)
            alloc_partial = inv.allocated_paid_by_fee_type()
            self.assertEqual(sum(alloc_partial.values()), 1000001)
            for it in items:
                self.assertGreaterEqual(alloc_partial[it.fee_type_id], 0)
                self.assertLessEqual(alloc_partial[it.fee_type_id], it.amount)

            # PAID (nộp nốt phần còn lại)
            create_mandatory_payment(
                hh_id, [(inv.id, total - 1000001)], METHOD_CASH, bqt_id,
                channel=CHANNEL_DIRECT, payment_date=date(2027, 4, 12),
            )
            db.session.refresh(inv)
            self.assertEqual(inv.status, INVOICE_PAID)
            self.assertEqual(
                inv.allocated_paid_by_fee_type(),
                {ft_dv.id: 855001, ft_xm.id: 140001, ft_dien.id: 1000001},
            )

    def test_invoice_item_formatted_formula_all_calc_methods(self):
        """Diễn giải công thức formatted_formula đúng cho PER_SQM, PER_VEHICLE (xe máy/ô tô) và UTILITY_BILL."""
        with self.app.app_context():
            ft_dv = FeeType.query.filter_by(code="PHI_DV_CC").first()
            ft_xm = FeeType.query.filter_by(code="PHI_XE_MAY").first()
            ft_ot = FeeType.query.filter_by(code="PHI_O_TO").first()
            ft_dien = FeeType.query.filter_by(code="THU_HO_DIEN").first()

            it_sqm = InvoiceItem(
                fee_type=ft_dv, area_sqm_snapshot=Decimal("85.50"),
                unit_price_snapshot=10000, amount=855000,
            )
            it_xm_plain = InvoiceItem(
                fee_type=ft_xm, quantity_snapshot=Decimal("2.00"),
                unit_price_snapshot=70000, amount=140000,
            )
            it_xm_note = InvoiceItem(
                fee_type=ft_xm, quantity_snapshot=Decimal("1.00"),
                unit_price_snapshot=70000, detail_note="29B1-567.89", amount=70000,
            )
            it_ot_note = InvoiceItem(
                fee_type=ft_ot, quantity_snapshot=Decimal("1.00"),
                unit_price_snapshot=1200000, detail_note="30G-123.45", amount=1200000,
            )
            it_util_plain = InvoiceItem(fee_type=ft_dien, amount=500000)
            it_util_note = InvoiceItem(
                fee_type=ft_dien, detail_note="Hóa đơn EVN 12/2026", amount=500000
            )

            self.assertEqual(it_sqm.formatted_formula, "85,5 m² × 10.000 đ")
            self.assertEqual(it_xm_plain.formatted_formula, "2 xe máy × 70.000 đ")
            self.assertEqual(it_xm_note.formatted_formula, "1 xe máy × 70.000 đ (29B1-567.89)")
            self.assertEqual(it_ot_note.formatted_formula, "1 ô tô × 1.200.000 đ (30G-123.45)")
            self.assertEqual(it_util_plain.formatted_formula, "Theo thông báo nhà cung cấp")
            self.assertEqual(
                it_util_note.formatted_formula,
                "Theo thông báo nhà cung cấp (Hóa đơn EVN 12/2026)",
            )

    def test_temporary_residence_is_effective_active_and_end_record_rules(self):
        """Kết thúc tạm vắng trả về PERMANENT; kết thúc tạm trú chỉ chuyển MOVED_OUT khi hết sạch phiếu hiệu lực."""
        today = today_vn()
        with self.app.app_context():
            bqt = User.query.filter_by(username="bqt_admin").first()
            hh_0601 = Household.query.filter_by(household_code="HK00601").first()
            hh_12a05 = Household.query.filter_by(household_code="HK012A05").first()

            # 1. Tạm vắng: Nguyễn Thị Lan (HK00601)
            r_lan = Resident.query.filter_by(cccd="001187003345").first()
            tr_abs = TemporaryResidence.query.filter_by(
                resident_id=r_lan.id, record_type=TEMP_TYPE_ABSENCE, status=TEMP_STATUS_ACTIVE
            ).first()
            self.assertTrue(tr_abs.is_effective_active)
            tr_abs.end_record(actor_id=bqt.id)
            self.assertEqual(tr_abs.status, TEMP_STATUS_ENDED)
            self.assertEqual(r_lan.residence_status, RESIDENCE_PERMANENT)
            self.assertEqual(r_lan.updated_by, bqt.id)

            # 2. Tạm trú với 2 phiếu còn hạn: kết thúc phiếu 1 vẫn giữ TEMPORARY_RESIDENCE, kết thúc phiếu 2 -> MOVED_OUT
            r_nam = Resident.query.filter_by(cccd="001095008812").first()
            tr1 = TemporaryResidence.query.filter_by(
                resident_id=r_nam.id, record_type=TEMP_TYPE_RESIDENCE, status=TEMP_STATUS_ACTIVE
            ).first()
            tr2 = TemporaryResidence(
                record_code="TT-UNIT-SECOND",
                record_type=TEMP_TYPE_RESIDENCE,
                household_id=hh_12a05.id,
                resident_id=r_nam.id,
                permanent_address_or_destination="Hà Đông, Hà Nội",
                start_date=today,
                end_date=today + timedelta(days=30),
                status=TEMP_STATUS_ACTIVE,
                recorded_by=bqt.id,
            )
            db.session.add(tr2)
            db.session.commit()

            tr1.end_record(actor_id=bqt.id)
            self.assertEqual(r_nam.residence_status, RESIDENCE_TEMPORARY_RESIDENCE)

            tr2.end_record(actor_id=bqt.id)
            self.assertEqual(r_nam.residence_status, RESIDENCE_MOVED_OUT)

            # Hồ sơ hết hạn có is_effective_active == False
            expired_rec = TemporaryResidence(
                record_code="TT-UNIT-EXP",
                record_type=TEMP_TYPE_RESIDENCE,
                household_id=hh_0601.id,
                resident_id=r_nam.id,
                permanent_address_or_destination="Nam Định",
                start_date=today - timedelta(days=10),
                end_date=today - timedelta(days=1),
                status=TEMP_STATUS_ACTIVE,
                recorded_by=bqt.id,
            )
            self.assertFalse(expired_rec.is_effective_active)

    def test_apartment_status_household_active_members_and_can_register(self):
        """Apartment.status khớp SQLAlchemy expression; active_members loại khách hết hạn; can_register_account chuẩn SRS."""
        today = today_vn()
        with self.app.app_context():
            vacant_nums = {
                a.apartment_number
                for a in Apartment.query.filter(Apartment.status == APT_VACANT).all()
            }
            occupied_nums = {
                a.apartment_number
                for a in Apartment.query.filter(Apartment.status == APT_OCCUPIED).all()
            }
            self.assertIn("12A06", vacant_nums)
            self.assertIn("0802", vacant_nums)
            self.assertIn("12A05", occupied_nums)
            self.assertEqual(db.session.query(Apartment).filter_by(apartment_number="12A06").first().status, APT_VACANT)

            # Khách tạm trú còn hạn xuất hiện trong active_members; khi hết hạn sẽ bị loại
            hh_12a05 = Household.query.filter_by(household_code="HK012A05").first()
            r_nam = Resident.query.filter_by(cccd="001095008812").first()
            self.assertIn(r_nam, hh_12a05.active_members)
            tr_nam = TemporaryResidence.query.filter_by(
                resident_id=r_nam.id, status=TEMP_STATUS_ACTIVE
            ).first()
            tr_nam.start_date = today - timedelta(days=20)
            tr_nam.end_date = today - timedelta(days=1)
            db.session.commit()
            db.session.refresh(hh_12a05)
            self.assertNotIn(r_nam, hh_12a05.active_members)

            # Resident.can_register_account
            r_head_0602 = Resident.query.filter_by(cccd="001088004411").first()  # PERMANENT, hộ ACTIVE
            r_abs_0601 = Resident.query.filter_by(cccd="001187003345").first()   # TEMPORARY_ABSENCE, hộ ACTIVE
            r_child = Resident.query.filter_by(full_name="Phạm Gia Bảo").first() # cccd=None
            r_moved = Resident.query.filter_by(cccd="001084009901").first()      # MOVED_OUT

            self.assertTrue(r_head_0602.can_register_account)
            self.assertTrue(r_abs_0601.can_register_account)
            self.assertFalse(r_child.can_register_account)
            self.assertFalse(r_nam.can_register_account)
            self.assertFalse(r_moved.can_register_account)

    def test_parking_rates_when_open_closed_and_expired(self):
        """Đơn giá gửi xe trả 0đ khi khoản phí ở trạng thái CLOSED hoặc đã hết hạn end_date < hôm nay."""
        with self.app.app_context():
            rates_open = get_parking_unit_prices()
            self.assertEqual(rates_open[VEHICLE_TYPE_MOTORBIKE], 70000)
            self.assertEqual(rates_open[VEHICLE_TYPE_CAR], 1200000)

            mb = FeeType.query.filter_by(code="PHI_XE_MAY").first()
            car = FeeType.query.filter_by(code="PHI_O_TO").first()
            mb.status = FEE_STATUS_CLOSED
            car.end_date = today_vn() - timedelta(days=1)
            db.session.commit()

            rates_after = get_parking_unit_prices()
            self.assertEqual(rates_after[VEHICLE_TYPE_MOTORBIKE], 0)
            self.assertEqual(rates_after[VEHICLE_TYPE_CAR], 0)

            hh_12a05 = Household.query.filter_by(household_code="HK012A05").first()
            summary = get_household_parking_summary(hh_12a05.id)
            self.assertEqual(summary["estimated_monthly_fee"], 0)


if __name__ == "__main__":
    unittest.main()
