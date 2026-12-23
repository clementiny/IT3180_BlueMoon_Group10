"""Kiểm thử tích hợp phân hệ Xác thực & Tài khoản cá nhân (UC01–UC04) — mở rộng chuyên sâu Nhóm 1 (UC02 & SSOT)."""

import unittest

from app.models import (
    Household,
    RESIDENCE_TEMPORARY_ABSENCE,
    Resident,
    User,
    db,
)
from app.utils import today_vn
from tests.base import BlueMoonTestCase


class AuthIntegrationTest(BlueMoonTestCase):
    """Kiểm thử đăng nhập, tự đăng ký cư dân nâng cao (UC02), đồng bộ SSOT, đổi mật khẩu và đăng xuất."""

    def test_uc02_register_login_ssot_profile_and_change_password(self):
        """Tự đăng ký căn hộ 0602 (Chủ hộ), đăng nhập không phân biệt hoa/thường, đồng bộ SSOT & đổi mật khẩu."""
        token = self._get_csrf("/auth/register")
        reg_page = self.client.get("/auth/register").get_data(as_text=True)
        self._assert_no_uc_labels(reg_page, "/auth/register")

        res = self.client.post(
            "/auth/register",
            data={
                "csrf_token": token,
                "apartment_number": "0602",
                "cccd": "001088004411",
                "phone": "0911888999",
                "email": "tuan.reg0602@gmail.com",
                "username": "cudan_0602",
                "password": "Tuan@2026",
                "confirm_password": "Tuan@2026",
            },
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn("Đăng ký và kích hoạt tài khoản thành công", res.get_data(as_text=True))

        login_res = self._login("CUDAN_0602", "Tuan@2026")
        self.assertIn("Phạm Minh Tuấn", login_res.get_data(as_text=True))

        prof_page = self.client.get("/auth/profile").get_data(as_text=True)
        self._assert_no_uc_labels(prof_page, "/auth/profile")
        token = self._get_csrf("/auth/profile")
        upd = self.client.post(
            "/auth/profile",
            data={"csrf_token": token, "phone": "0912000111", "email": "tuan.ssot@gmail.com"},
            follow_redirects=True,
        )
        self.assertIn("Cập nhật thông tin cá nhân thành công", upd.get_data(as_text=True))

        with self.app.app_context():
            hh = Household.query.filter_by(household_code="HK00602").first()
            self.assertEqual(hh.contact_phone, "0912000111")
            self.assertEqual(hh.contact_email, "tuan.ssot@gmail.com")

        token = self._get_csrf("/auth/change-password")
        pw_res = self.client.post(
            "/auth/change-password",
            data={
                "csrf_token": token,
                "current_password": "Tuan@2026",
                "new_password": "TuanNew@2026",
                "confirm_new_password": "TuanNew@2026",
            },
            follow_redirects=True,
        )
        self.assertIn("Đổi mật khẩu thành công", pw_res.get_data(as_text=True))

    def test_uc01_and_uc02_reject_moved_out_and_temp_resident(self):
        """Chặn đăng nhập hộ đã chuyển đi (0802) và chặn khách tạm trú tự đăng ký tài khoản."""
        moved_res = self._login("cudan_0802_old", "BlueMoon@2026")
        self.assertIn("hết hiệu lực sử dụng", moved_res.get_data(as_text=True))

        token = self._get_csrf("/auth/register")
        temp_reg = self.client.post(
            "/auth/register",
            data={
                "csrf_token": token,
                "apartment_number": "12A05",
                "cccd": "001095008812",  # Lê Hoàng Nam — TEMPORARY_RESIDENCE
                "phone": "0911222333",
                "email": "khach.tamtru@gmail.com",
                "username": "khach_12a05",
                "password": "Guest@2026",
                "confirm_password": "Guest@2026",
            },
            follow_redirects=True,
        )
        self.assertNotIn("Đăng ký và kích hoạt tài khoản thành công", temp_reg.get_data(as_text=True))

    def test_uc02_non_head_member_register_and_ssot_does_not_overwrite_household(self):
        """Thành viên thường (is_head=False) đăng ký & sửa SĐT/Email không ghi đè liên hệ Chủ hộ trên Household."""
        token = self._get_csrf("/auth/register")
        reg_res = self.client.post(
            "/auth/register",
            data={
                "csrf_token": token,
                "apartment_number": "12a01",  # Test chuẩn hóa chữ hoa
                "cccd": "001184006612",       # Hoàng Thị Hà (Vợ, is_head=False)
                "phone": "0919888777",
                "email": "ha.member12a01@gmail.com",
                "username": "cudan_12a01_ha",
                "password": "HaPass@2026",
                "confirm_password": "HaPass@2026",
            },
            follow_redirects=True,
        )
        self.assertIn("Đăng ký và kích hoạt tài khoản thành công", reg_res.get_data(as_text=True))

        with self.app.app_context():
            u_ha = User.query.filter_by(username="cudan_12a01_ha").first()
            self.assertIsNotNone(u_ha)
            # Kế thừa Họ tên chuẩn của đúng thành viên (không lấy tên Chủ hộ Nguyễn Văn Hùng)
            self.assertEqual(u_ha.full_name, "Hoàng Thị Hà")
            hh = Household.query.filter_by(household_code="HK012A01").first()
            self.assertEqual(hh.contact_phone, "0904111666")
            self.assertEqual(hh.contact_email, "hung.nv12a01@gmail.com")

        # Thành viên thường sửa SĐT/Email -> cập nhật User & Resident của mình, KHÔNG ghi đè Household
        self._login("cudan_12a01_ha", "HaPass@2026")
        token = self._get_csrf("/auth/profile")
        self.client.post(
            "/auth/profile",
            data={
                "csrf_token": token,
                "phone": "0919000999",
                "email": "ha.updated12a01@gmail.com",
            },
            follow_redirects=True,
        )
        with self.app.app_context():
            u_ha = User.query.filter_by(username="cudan_12a01_ha").first()
            r_ha = Resident.query.filter_by(cccd="001184006612").first()
            hh = Household.query.filter_by(household_code="HK012A01").first()
            self.assertEqual(u_ha.phone, "0919000999")
            self.assertEqual(r_ha.phone, "0919000999")
            self.assertEqual(u_ha.email, "ha.updated12a01@gmail.com")
            self.assertEqual(r_ha.email, "ha.updated12a01@gmail.com")
            self.assertEqual(hh.contact_phone, "0904111666")
            self.assertEqual(hh.contact_email, "hung.nv12a01@gmail.com")

    def test_uc02_temporary_absence_allowed_and_invalid_cases_blocked(self):
        """Nhân khẩu TEMPORARY_ABSENCE đăng ký được; chặn căn trống, căn đã có TK, rời hộ, chéo hộ & trùng username/email."""
        with self.app.app_context():
            r_linh = Resident.query.filter_by(cccd="001180001123").first()
            r_linh.residence_status = RESIDENCE_TEMPORARY_ABSENCE
            db.session.commit()

        # 1. Nhân khẩu TEMPORARY_ABSENCE của căn 3001 (chưa có TK) đăng ký thành công & đăng nhập được
        token = self._get_csrf("/auth/register")
        ok_res = self.client.post(
            "/auth/register",
            data={
                "csrf_token": token,
                "apartment_number": "3001",
                "cccd": "001180001123",
                "phone": "0905222199",
                "email": "linh.tamvang3001@gmail.com",
                "username": "cudan_3001_linh",
                "password": "LinhPass@2026",
                "confirm_password": "LinhPass@2026",
            },
            follow_redirects=True,
        )
        self.assertIn("Đăng ký và kích hoạt tài khoản thành công", ok_res.get_data(as_text=True))
        login_res = self._login("cudan_3001_linh", "LinhPass@2026")
        self.assertIn("Ngô Thị Linh", login_res.get_data(as_text=True))
        self._logout()

        # 2. Ma trận các trường hợp phải bị chặn
        blocked_cases = [
            ("12A06", "001088004411", "u_vacant", "vacant@gmail.com", "không có hộ gia đình đang cư trú"),
            ("12A05", "001192045678", "u_has_acc", "hasacc@gmail.com", "đã có tài khoản đại diện đang hoạt động"),
            ("12A01", "001203006613", "u_moved_mem", "movedmem@gmail.com", "không khớp với nhân khẩu thường trú/tạm vắng"),
            ("0801", "001085003344", "u_cross_hh", "crosshh@gmail.com", "không khớp với nhân khẩu thường trú/tạm vắng"),
            ("0602", "001088004411", "BQT_ADMIN", "dupuser@gmail.com", "Tên đăng nhập này đã tồn tại"),
            ("0602", "001088004411", "u_dup_email", "an.nv12a05@gmail.com", "Email này đã được sử dụng"),
        ]
        for apt, cccd, uname, email, expected_msg in blocked_cases:
            token = self._get_csrf("/auth/register")
            resp = self.client.post(
                "/auth/register",
                data={
                    "csrf_token": token,
                    "apartment_number": apt,
                    "cccd": cccd,
                    "phone": "0912345601",
                    "email": email,
                    "username": uname,
                    "password": "ValidPass@2026",
                    "confirm_password": "ValidPass@2026",
                },
                follow_redirects=True,
            )
            self.assertIn(
                expected_msg,
                resp.get_data(as_text=True),
                f"Ca biên ({apt}, {cccd}, {uname}, {email}) không báo lỗi '{expected_msg}'",
            )

    def test_uc02_reuse_deactivated_email_and_new_household_in_previous_apartment(self):
        """Tái dùng email tài khoản đã vô hiệu hóa; hộ mới vào lại căn 1501 sau MOVE_OUT đăng ký được tài khoản mới."""
        today = today_vn()

        # 1. Căn 0602 tái sử dụng email của cudan_0802_old (is_active=False)
        token = self._get_csrf("/auth/register")
        reuse_res = self.client.post(
            "/auth/register",
            data={
                "csrf_token": token,
                "apartment_number": "0602",
                "cccd": "001088004411",
                "phone": "0904111333",
                "email": "long.dt0802@gmail.com",
                "username": "cudan_0602_reuse",
                "password": "ReusePass@2026",
                "confirm_password": "ReusePass@2026",
            },
            follow_redirects=True,
        )
        self.assertIn("Đăng ký và kích hoạt tài khoản thành công", reuse_res.get_data(as_text=True))

        # 2. Hộ cũ 1501 chuyển đi -> gán hộ mới vào chính căn 1501 -> Chủ hộ mới đăng ký thành công
        self._login("bqt_admin")
        with self.app.app_context():
            hh_1501_id = Household.query.filter_by(household_code="HK01501").first().id

        token = self._get_csrf("/residents/households")
        self.client.post(
            f"/residents/households/{hh_1501_id}/change",
            data={
                "csrf_token": token,
                "change_type": "MOVE_OUT",
                "change_date": today.isoformat(),
                "destination_address": "Cầu Giấy, Hà Nội",
                "reason": "Bán căn hộ 1501",
                "force_confirm": "1",
            },
            follow_redirects=True,
        )
        token = self._get_csrf("/residents/households")
        self.client.post(
            "/residents/households/create",
            data={
                "csrf_token": token,
                "apartment_number": "1501",
                "floor": "Tầng 15",
                "area_sqm": "70,0",
                "apartment_type": "STANDARD",
                "household_code": "HK01501N",
                "move_in_date": today.isoformat(),
                "contact_phone": "0988150199",
                "contact_email": "chumoi1501@gmail.com",
                "head_full_name": "Đặng Quang Huy",
                "head_cccd": "001093001501",
                "head_dob": "1993-04-18",
                "head_gender": "MALE",
                "head_hometown": "Hà Nội",
            },
            follow_redirects=True,
        )
        self._logout()

        # Tài khoản chủ cũ bị chặn; chủ mới đăng ký & đăng nhập bình thường
        old_login = self._login("cudan_1501", "BlueMoon@2026")
        self.assertIn("hết hiệu lực sử dụng", old_login.get_data(as_text=True))

        token = self._get_csrf("/auth/register")
        new_reg = self.client.post(
            "/auth/register",
            data={
                "csrf_token": token,
                "apartment_number": "1501",
                "cccd": "001093001501",
                "phone": "0988150199",
                "email": "chumoi1501@gmail.com",
                "username": "cudan_1501_new",
                "password": "HuyPass@2026",
                "confirm_password": "HuyPass@2026",
            },
            follow_redirects=True,
        )
        self.assertIn("Đăng ký và kích hoạt tài khoản thành công", new_reg.get_data(as_text=True))
        new_login = self._login("cudan_1501_new", "HuyPass@2026")
        self.assertIn("Đặng Quang Huy", new_login.get_data(as_text=True))

    def test_uc03_bqt_profile_validation_and_uc04_logout(self):
        """Kiểm tra validate hồ sơ BQT (họ tên, SĐT, email) và đăng xuất an toàn."""
        self._login("bqt_admin")
        token = self._get_csrf("/auth/profile")
        bad_prof = self.client.post(
            "/auth/profile",
            data={"csrf_token": token, "full_name": "A  !@#", "phone": "", "email": ""},
        )
        prof_html = bad_prof.get_data(as_text=True)
        self.assertIn("chỉ được chứa chữ cái", prof_html)
        self.assertIn("Vui lòng nhập Số điện thoại", prof_html)
        self.assertIn("Vui lòng nhập địa chỉ Email", prof_html)

        logout_res = self._logout()
        self.assertIn("đã đăng xuất", logout_res.get_data(as_text=True))
        self.assertEqual(self.client.get("/dashboard").status_code, 302)


if __name__ == "__main__":
    unittest.main()
