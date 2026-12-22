"""Kiểm thử đơn vị các hàm kiểm tra hợp lệ đầu vào (app/utils.py).

Kỹ thuật thiết kế áp dụng: Phân vùng tương đương (EP) và Phân tích giá trị biên (BVA).
"""

from datetime import date
import unittest

from app.utils import (
    normalize_license_plate,
    parse_date_vn,
    validate_bank_ref_code,
    validate_cccd,
    validate_email,
    validate_full_name,
    validate_license_plate,
    validate_password_strength,
    validate_phone,
    validate_username,
)


class ValidatorsUnitTest(unittest.TestCase):
    """Kiểm thử các bộ kiểm tra định dạng chuẩn SRS cho dữ liệu đầu vào."""

    def test_validate_cccd_boundaries(self):
        """Phân tích giá trị biên CCCD: 11 số (lỗi), 12 số (đạt), 13 số (lỗi), chữ/rỗng (lỗi)."""
        self.assertEqual(validate_cccd("001090001234"), (True, None))
        self.assertEqual(validate_cccd(" 001090001234 "), (True, None))
        for bad in ("", "00109000123", "0010900012345", "00109000123A", "001 090 0012"):
            ok, err = validate_cccd(bad)
            self.assertFalse(ok, f"Kỳ vọng từ chối CCCD '{bad}'")
            self.assertIsNotNone(err)

    def test_validate_phone_equivalence_and_boundaries(self):
        """Phân vùng tương đương & biên SĐT: 10 chữ số bắt đầu bằng 0."""
        self.assertEqual(validate_phone("0912345678"), (True, None))
        self.assertEqual(validate_phone(" 0388111222 "), (True, None))
        for bad in ("", "091234567", "09123456789", "8491234567", "1912345678", "09123abc78"):
            ok, err = validate_phone(bad)
            self.assertFalse(ok, f"Kỳ vọng từ chối SĐT '{bad}'")
            self.assertIsNotNone(err)

    def test_validate_email_boundaries(self):
        """Phân vùng tương đương & biên độ dài tối đa 100 ký tự cho Email."""
        self.assertEqual(validate_email("cudan.an@bluemoon.vn"), (True, None))
        exact_100 = ("a" * 87) + "@bluemoon.com"  # 87 + 13 = 100 ký tự
        over_100 = ("a" * 88) + "@bluemoon.com"   # 101 ký tự
        self.assertEqual(len(exact_100), 100)
        self.assertTrue(validate_email(exact_100)[0])
        self.assertFalse(validate_email(over_100)[0])
        for bad in ("", "thieu_a_cong.vn", "abc@", "@domain.com", "abc@domain"):
            self.assertFalse(validate_email(bad)[0], f"Kỳ vọng từ chối Email '{bad}'")

    def test_validate_username_boundaries(self):
        """Biên độ dài Tên đăng nhập: 3 (lỗi), 4 (đạt), 50 (đạt), 51 (lỗi), ký tự cấm."""
        self.assertTrue(validate_username("ab12")[0])
        self.assertTrue(validate_username("u" * 50)[0])
        self.assertTrue(validate_username("cudan_12A05")[0])
        for bad in ("", "abc", "u" * 51, "nguyen an", "cu_dân", "user-01"):
            self.assertFalse(validate_username(bad)[0], f"Kỳ vọng từ chối username '{bad}'")

    def test_validate_password_strength_boundaries(self):
        """Biên độ dài mật khẩu: 7 (lỗi), 8 (đạt); yêu cầu cả chữ và số, không khoảng trắng."""
        self.assertTrue(validate_password_strength("Abc12345")[0])
        self.assertTrue(validate_password_strength("blue2026")[0])
        for bad in ("", "Ab12345", "abcdefgh", "12345678", "Abc 1234"):
            self.assertFalse(validate_password_strength(bad)[0], f"Kỳ vọng từ chối mật khẩu '{bad}'")

    def test_validate_bank_ref_code_boundaries(self):
        """Biên độ dài mã giao dịch ngân hàng: 3 (lỗi), 4 (đạt), 50 (đạt), 51 (lỗi)."""
        self.assertTrue(validate_bank_ref_code("FT-1")[0])
        self.assertTrue(validate_bank_ref_code("A" * 50)[0])
        for bad in ("", "FT1", "A" * 51, "FT 1234", "FT@1234"):
            self.assertFalse(validate_bank_ref_code(bad)[0], f"Kỳ vọng từ chối mã GD '{bad}'")

    def test_normalize_and_validate_license_plate(self):
        """Chuẩn hóa in hoa/xóa khoảng trắng và biên độ dài 6..20 ký tự của biển số xe."""
        self.assertEqual(normalize_license_plate("  29b1 - 567.89  "), "29B1-567.89")
        self.assertTrue(validate_license_plate("29b1-567.89")[0])
        self.assertTrue(validate_license_plate("30A123")[0])        # 6 ký tự
        self.assertTrue(validate_license_plate("A" * 20)[0])        # 20 ký tự
        for bad in ("", "30A12", "A" * 21, "30A_1234", "30A@1234"):
            self.assertFalse(validate_license_plate(bad)[0], f"Kỳ vọng từ chối biển số '{bad}'")

    def test_validate_full_name_boundaries(self):
        """Biên độ dài Họ và tên: 1 (lỗi), 2 (đạt), 100 (đạt), 101 (lỗi), hỗ trợ tiếng Việt."""
        self.assertTrue(validate_full_name("Nguyễn Văn An")[0])
        self.assertTrue(validate_full_name("An")[0])
        self.assertTrue(validate_full_name("A" * 100)[0])
        for bad in ("", "A", "A" * 101, "Nguyễn 123", "Trần @Bình"):
            self.assertFalse(validate_full_name(bad)[0], f"Kỳ vọng từ chối họ tên '{bad}'")

    def test_parse_date_vn_formats(self):
        """Hỗ trợ DD/MM/YYYY và YYYY-MM-DD; từ chối ngày không tồn tại hoặc rỗng."""
        self.assertEqual(parse_date_vn("15/12/2026"), date(2026, 12, 15))
        self.assertEqual(parse_date_vn("2026-12-15"), date(2026, 12, 15))
        self.assertIsNone(parse_date_vn(""))
        self.assertIsNone(parse_date_vn("31/02/2026"))
        self.assertIsNone(parse_date_vn("15-12-2026"))


if __name__ == "__main__":
    unittest.main()
