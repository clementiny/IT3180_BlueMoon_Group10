"""Trình chạy tổng hợp 6 nhóm kiểm thử tự động BlueMoon v2.0.

Cách chạy từ thư mục gốc dự án:
    python tests/run_all.py                 # Chạy đủ 6 nhóm và in bảng tổng hợp
    python tests/run_all.py -v              # In chi tiết từng bài kiểm thử
    python tests/run_all.py --group unit    # Chỉ chạy một nhóm cụ thể
"""

import argparse
from contextlib import redirect_stdout
from datetime import datetime
import io
import os
import subprocess
import sys
import time
import unittest

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(TESTS_DIR, ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

GROUPS = [
    ("unit", "Đơn vị", os.path.join(TESTS_DIR, "unit")),
    ("integration", "Chức năng & Tích hợp", os.path.join(TESTS_DIR, "integration")),
    ("scenarios", "Kịch bản liên chức năng", os.path.join(TESTS_DIR, "scenarios")),
    ("ui", "Giao diện", os.path.join(TESTS_DIR, "ui")),
    ("nfr", "Phi chức năng", os.path.join(TESTS_DIR, "nfr")),
    ("regression", "Hồi quy", os.path.join(TESTS_DIR, "regression")),
]


def _get_git_commit() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=PROJECT_ROOT,
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return out or "chưa xác định"
    except Exception:
        return "chưa xác định"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Chạy bộ kiểm thử tự động BlueMoon v2.0 và in bảng tổng hợp kết quả."
    )
    parser.add_argument(
        "--group",
        choices=[g[0] for g in GROUPS],
        default=None,
        help="Chỉ chạy một nhóm kiểm thử cụ thể.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Hiển thị chi tiết từng hàm kiểm thử.",
    )
    args = parser.parse_args()

    selected = [g for g in GROUPS if args.group is None or g[0] == args.group]
    verbosity = 2 if args.verbose else 1

    print("=" * 88)
    print("BÁO CÁO KẾT QUẢ KIỂM THỬ TỰ ĐỘNG — BLUEMOON v2.0")
    print(f"Phiên bản (commit): {_get_git_commit()} | Ngày chạy: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}")
    print("=" * 88)

    summary_rows = []
    total_tests = 0
    total_passed = 0
    total_failures = 0
    total_errors = 0
    total_seconds = 0.0

    for key, label, folder in selected:
        print(f"\n>>> Nhóm [{key}] — {label}")
        loader = unittest.TestLoader()
        suite = loader.discover(start_dir=folder, pattern="test_*.py", top_level_dir=PROJECT_ROOT)

        stream = io.StringIO()
        runner = unittest.TextTestRunner(stream=stream, verbosity=verbosity)
        t0 = time.perf_counter()

        # Lọc bớt các dòng log lặp lại của database.seed khi chạy chế độ gọn
        if args.verbose:
            result = runner.run(suite)
        else:
            seed_noise = io.StringIO()
            with redirect_stdout(seed_noise):
                result = runner.run(suite)
            # Giữ lại bảng số đo hiệu năng nếu nhóm phi chức năng được chạy
            captured = seed_noise.getvalue()
            if "[Số đo hiệu năng" in captured:
                idx = captured.index("[Số đo hiệu năng")
                tail = captured[idx:]
                cut = tail.find("[*] Đang đặt lại")
                if cut != -1:
                    tail = tail[:cut]
                print(tail.rstrip())

        elapsed = time.perf_counter() - t0
        run_cnt = result.testsRun
        fail_cnt = len(result.failures)
        err_cnt = len(result.errors)
        pass_cnt = run_cnt - fail_cnt - err_cnt

        total_tests += run_cnt
        total_passed += pass_cnt
        total_failures += fail_cnt
        total_errors += err_cnt
        total_seconds += elapsed

        summary_rows.append((label, run_cnt, pass_cnt, fail_cnt, err_cnt, elapsed))

        if args.verbose or fail_cnt > 0 or err_cnt > 0:
            print(stream.getvalue().rstrip())
        else:
            print(f"    Hoàn tất: {pass_cnt}/{run_cnt} Đạt ({elapsed:.2f}s)")

    print("\n" + "=" * 88)
    print("TỔNG HỢP KẾT QUẢ KIỂM THỬ (THEO MẪU BẢNG 49 — CHƯƠNG 8)")
    print("-" * 88)
    print(f"{'Loại kiểm thử':<26} | {'Cách chạy':<8} | {'Tổng':>5} | {'Đạt':>5} | {'Sai':>5} | {'Lỗi':>5} | {'Thời gian':>9}")
    print("-" * 88)
    for label, run_cnt, pass_cnt, fail_cnt, err_cnt, elapsed in summary_rows:
        print(
            f"{label:<26} | {'Tự động':<8} | {run_cnt:>5} | {pass_cnt:>5} | "
            f"{fail_cnt:>5} | {err_cnt:>5} | {elapsed:>8.2f}s"
        )
    print("-" * 88)
    print(
        f"{'Tổng cộng':<26} | {'Tự động':<8} | {total_tests:>5} | {total_passed:>5} | "
        f"{total_failures:>5} | {total_errors:>5} | {total_seconds:>8.2f}s"
    )
    print("=" * 88)

    return 0 if (total_failures == 0 and total_errors == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
