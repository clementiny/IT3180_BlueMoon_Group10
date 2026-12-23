"""Lớp nền dùng chung cho toàn bộ bộ kiểm thử tự động BlueMoon v2.0."""

import os
import re
import sys
import tempfile
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app import create_app
from app.config import Config
from app.models import db
from app.modules.auth.routes import _failed_login_tracker
from database.seed import seed_all


class TestConfig(Config):
    """Cấu hình kiểm thử mặc định: dùng SQLite tạm, tắt rate-limit để chạy nhanh."""

    TESTING = True
    RATELIMIT_ENABLED = False
    BCRYPT_LOG_ROUNDS = 10


class BlueMoonTestCase(unittest.TestCase):
    """Lớp cơ sở khởi tạo ứng dụng Flask và cơ sở dữ liệu SQLite tạm độc lập cho mỗi test."""

    seed_on_setup: bool = True
    config_overrides: dict = {}

    def setUp(self) -> None:
        super().setUp()
        _failed_login_tracker.clear()
        self.tmpdir = tempfile.TemporaryDirectory()
        db_path = os.path.join(self.tmpdir.name, "test_bluemoon.db")
        uploads_path = os.path.join(self.tmpdir.name, "uploads")

        attrs = {
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_path}",
            "INSTANCE_DIR": self.tmpdir.name,
            "UPLOAD_FOLDER": uploads_path,
        }
        attrs.update(self.config_overrides)
        cfg_cls = type("_DynamicTestConfig", (TestConfig,), attrs)

        self.app = create_app(cfg_cls)
        with self.app.app_context():
            if self.seed_on_setup:
                seed_all(reset=True)
            else:
                db.create_all()
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        _failed_login_tracker.clear()
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        self.tmpdir.cleanup()
        super().tearDown()

    def _get_csrf(self, url: str = "/auth/login") -> str:
        """Lấy mã bảo mật CSRF từ trang biểu mẫu hoặc thẻ meta."""
        resp = self.client.get(url)
        html = resp.get_data(as_text=True)
        match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
        if not match:
            match = re.search(r'name="csrf-token"\s+content="([^"]+)"', html)
        self.assertIsNotNone(match, f"Không tìm thấy CSRF token trên {url}")
        return match.group(1)

    def _login(self, username: str, password: str = "BlueMoon@2026"):
        """Đăng nhập bằng tài khoản chỉ định và trả về response sau redirect."""
        token = self._get_csrf("/auth/login")
        return self.client.post(
            "/auth/login",
            data={"csrf_token": token, "username": username, "password": password},
            follow_redirects=True,
        )

    def _logout(self):
        """Đăng xuất khỏi phiên làm việc hiện tại."""
        token = self._get_csrf("/dashboard")
        return self.client.post(
            "/auth/logout",
            data={"csrf_token": token},
            follow_redirects=True,
        )

    def _assert_no_uc_labels(self, html: str, route_label: str) -> None:
        """Đảm bảo giao diện HTML không lộ mã kỹ thuật dạng UC01..UC29."""
        found = re.findall(r"\bUC\d{2}\b", html)
        self.assertEqual(
            found,
            [],
            f"Phát hiện nhãn kỹ thuật {found} trên giao diện {route_label}",
        )
