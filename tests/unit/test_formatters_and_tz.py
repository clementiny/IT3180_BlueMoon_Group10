"""Kiểm thử đơn vị các hàm định dạng tiếng Việt, quy đổi múi giờ và sinh URL VietQR."""

from datetime import date, datetime
import unittest

from app.utils import (
    build_vietqr_url,
    format_area,
    format_date_vn,
    format_datetime_vn,
    format_percent,
    format_period_vn,
    format_vnd,
    get_status_badge_class,
    get_status_label,
    get_vehicle_status_badge_class,
    get_vehicle_status_label,
)


class FormattersAndTimezoneUnitTest(unittest.TestCase):
    """Kiểm thử chuẩn hiển thị SRS Mục 4.2 và quy đổi UTC -> giờ Việt Nam (UTC+7)."""

    def test_format_vnd_cases(self):
        """Định dạng VNĐ phân tách hàng nghìn bằng dấu chấm; an toàn với None/0/chuỗi lỗi."""
        self.assertEqual(format_vnd(1453500), "1.453.500")
        self.assertEqual(format_vnd(0), "0")
        self.assertEqual(format_vnd(None), "0")
        self.assertEqual(format_vnd("không phải số"), "0")
        self.assertEqual(format_vnd(-50000), "-50.000")

    def test_format_area_and_percent(self):
        """Diện tích và phần trăm làm tròn 1 chữ số thập phân dùng dấu phẩy."""
        self.assertEqual(format_area(85.5), "85,5")
        self.assertEqual(format_area(70), "70,0")
        self.assertEqual(format_area(None), "0,0")
        self.assertEqual(format_percent(80), "80,0%")
        self.assertEqual(format_percent(33.34), "33,3%")
        self.assertEqual(format_percent(None), "0,0%")

    def test_format_date_period_and_utc_to_vn_timezone(self):
        """Định dạng DD/MM/YYYY, MM/YYYY và quy đổi múi giờ UTC -> UTC+7 (kể cả qua ngày)."""
        self.assertEqual(format_date_vn(date(2026, 12, 5)), "05/12/2026")
        self.assertEqual(format_date_vn(None), "")
        self.assertEqual(format_period_vn("2026-12"), "12/2026")
        self.assertEqual(format_period_vn(""), "")

        # Trong cùng ngày: 01:00 UTC -> 08:00 UTC+7
        self.assertEqual(
            format_datetime_vn(datetime(2026, 12, 10, 1, 0)),
            "10/12/2026 08:00",
        )
        # Bước qua nửa đêm sang ngày hôm sau: 18:30 UTC -> 01:30 ngày 11/12 giờ VN
        self.assertEqual(
            format_datetime_vn(datetime(2026, 12, 10, 18, 30)),
            "11/12/2026 01:30",
        )

    def test_status_labels_and_badges(self):
        """Dịch mã trạng thái tiếng Anh sang nhãn tiếng Việt và class Soft Badge."""
        self.assertEqual(get_status_label("PAID"), "Đã hoàn thành")
        self.assertEqual(get_status_label("UNKNOWN_CODE"), "UNKNOWN_CODE")
        self.assertIn("bg-", get_status_badge_class("PAID"))
        self.assertEqual(get_vehicle_status_label("ACTIVE"), "Đang gửi")
        self.assertEqual(get_vehicle_status_label("INACTIVE"), "Đã hủy gửi")
        self.assertIn("bg-success", get_vehicle_status_badge_class("ACTIVE"))
        self.assertIn("bg-secondary", get_vehicle_status_badge_class("INACTIVE"))

    def test_build_vietqr_url_encoding_and_negative_clamp(self):
        """Sinh URL VietQR mã hóa đúng tiếng Việt và kẹp số tiền âm về 0."""
        url = build_vietqr_url(
            amount=1453500,
            add_info="12A05 TTP 12/2026",
            bank_id="TCB",
            account_no="190388889999",
            account_name="BAN QUAN TRI",
        )
        self.assertIn("img.vietqr.io/image/TCB-190388889999-compact2.png", url)
        self.assertIn("amount=1453500", url)
        self.assertIn("addInfo=12A05%20TTP%2012/2026", url)
        self.assertIn("accountName=BAN%20QUAN%20TRI", url)

        neg_url = build_vietqr_url(
            amount=-1000,
            add_info="TEST",
            bank_id="TCB",
            account_no="190388889999",
            account_name="BQT",
        )
        self.assertIn("amount=0", neg_url)


if __name__ == "__main__":
    unittest.main()
