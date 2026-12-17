"""Blueprint Quản lý thu hộ Điện – Nước – Internet theo tháng — BlueMoon v2.0 (UC25)."""

import re
from flask import (
    Blueprint,
    flash,
    make_response,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from openpyxl import load_workbook
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.decorators import bqt_required
from app.models import (
    Apartment,
    BillingPeriod,
    HOUSEHOLD_ACTIVE,
    Household,
    UTILITY_ELECTRICITY,
    UTILITY_INTERNET,
    UTILITY_WATER,
    UtilityBill,
    db,
)
from app.utils import (
    create_styled_workbook,
    format_period_vn,
    get_period_utility_map,
    today_vn,
)

utilities_bp = Blueprint("utilities", __name__, url_prefix="/utilities")
_RE_PERIOD_CODE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_EXCEL_EXPECTED_HEADERS = [
    "Số căn hộ",
    "Mã hộ khẩu",
    "Chủ hộ",
    "Tiền điện (VNĐ)",
    "Tiền nước (VNĐ)",
    "Tiền Internet (VNĐ)",
    "Ghi chú",
]


def _resolve_target_period(raw_period: str | None) -> tuple[str, int, int]:
    """Xác định kỳ YYYY-MM hợp lệ; mặc định gợi ý kỳ kế tiếp chưa chốt."""
    val = (raw_period or "").strip()
    if _RE_PERIOD_CODE.match(val):
        y_str, m_str = val.split("-", 1)
        return val, int(m_str), int(y_str)

    today = today_vn()
    existing_codes = {p.period_code for p in BillingPeriod.query.all()}
    y, m = today.year, today.month
    for _ in range(24):
        cand = f"{y:04d}-{m:02d}"
        if cand not in existing_codes:
            return cand, m, y
        m += 1
        if m > 12:
            m = 1
            y += 1
    return f"{today.year:04d}-{today.month:02d}", today.month, today.year


def _build_period_choices(selected_code: str) -> list[dict]:
    """Tạo danh sách kỳ tháng gần nhất (đã chốt + 3 kỳ tương lai gần) cho dropdown chọn kỳ."""
    finalized = {
        p.period_code: p
        for p in BillingPeriod.query.order_by(
            BillingPeriod.year.desc(), BillingPeriod.month.desc()
        ).all()
    }
    codes = set(finalized.keys())
    today = today_vn()
    y, m = today.year, today.month
    for _ in range(4):
        codes.add(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            m = 1
            y += 1
    codes.add(selected_code)

    choices = []
    for code in sorted(codes, reverse=True):
        choices.append(
            {
                "code": code,
                "label": format_period_vn(code),
                "is_finalized": code in finalized,
            }
        )
    return choices


def _active_households_ordered() -> list[Household]:
    return (
        Household.query.options(
            selectinload(Household.apartment),
            selectinload(Household.residents),
        )
        .join(Apartment, Household.apartment_id == Apartment.id)
        .filter(Household.status == HOUSEHOLD_ACTIVE)
        .order_by(Apartment.floor_number.asc(), Apartment.apartment_number.asc())
        .all()
    )


def _parse_nonneg_int(raw, label: str) -> tuple[int | None, str | None]:
    """Chuyển giá trị nhập liệu/Excel sang số nguyên không âm VNĐ."""
    if raw is None:
        return 0, None
    if isinstance(raw, bool):
        return None, f"{label} không phải số hợp lệ."
    if isinstance(raw, int):
        if raw < 0:
            return None, f"{label} không được là số âm."
        return raw, None
    if isinstance(raw, float):
        if not raw.is_integer():
            return None, f"{label} phải là số nguyên (VNĐ)."
        val = int(raw)
        if val < 0:
            return None, f"{label} không được là số âm."
        return val, None

    text = str(raw).strip()
    if not text:
        return 0, None
    cleaned = text.replace(".", "").replace(",", "").replace(" ", "")
    if cleaned.startswith("-") and cleaned[1:].isdigit():
        return None, f"{label} không được là số âm."
    if not cleaned.isdigit():
        return None, f"{label} phải là số nguyên không âm hợp lệ."
    return int(cleaned), None


def _upsert_household_utilities(
    period_code: str,
    household_id: int,
    amounts: dict[str, int],
    note: str,
) -> bool:
    """Lưu hoặc xóa trắng (nếu cả 3 khoản = 0 và không ghi chú) số liệu thu hộ của 1 hộ (chưa commit)."""
    existing = {
        b.utility_type: b
        for b in UtilityBill.query.filter_by(
            period_code=period_code, household_id=household_id
        ).all()
    }
    clean_note = note.strip()
    has_data = any(amt > 0 for amt in amounts.values()) or bool(clean_note)

    if not has_data:
        for b in existing.values():
            db.session.delete(b)
        return False

    for utype, amt in amounts.items():
        if utype in existing:
            existing[utype].amount = amt
            existing[utype].notes = clean_note or None
        else:
            db.session.add(
                UtilityBill(
                    period_code=period_code,
                    household_id=household_id,
                    utility_type=utype,
                    amount=amt,
                    notes=clean_note or None,
                )
            )
    return True


def _build_bills_context(period_code: str) -> dict:
    """Tạo context hiển thị bảng ma trận thu hộ cho một kỳ YYYY-MM."""
    y_str, m_str = period_code.split("-", 1)
    month, year = int(m_str), int(y_str)
    finalized_period = BillingPeriod.query.filter_by(period_code=period_code).first()
    is_finalized = finalized_period is not None

    active_households = _active_households_ordered()
    utility_map = get_period_utility_map(period_code)

    rows = []
    total_elec = 0
    total_water = 0
    total_net = 0
    entered_hh_count = 0
    missing_apartments = []

    for hh in active_households:
        u_dict = utility_map.get(hh.id, {})
        b_elec = u_dict.get(UTILITY_ELECTRICITY)
        b_water = u_dict.get(UTILITY_WATER)
        b_net = u_dict.get(UTILITY_INTERNET)

        amt_elec = int(b_elec.amount) if b_elec else 0
        amt_water = int(b_water.amount) if b_water else 0
        amt_net = int(b_net.amount) if b_net else 0
        hh_total = amt_elec + amt_water + amt_net

        note = ""
        for b in (b_elec, b_water, b_net):
            if b and b.notes:
                note = b.notes
                break

        has_any = any(b is not None for b in (b_elec, b_water, b_net))
        if has_any:
            entered_hh_count += 1
        else:
            missing_apartments.append(hh.apartment.apartment_number)

        total_elec += amt_elec
        total_water += amt_water
        total_net += amt_net

        rows.append(
            {
                "household": hh,
                "head": hh.head_resident,
                "electricity": amt_elec,
                "water": amt_water,
                "internet": amt_net,
                "total": hh_total,
                "notes": note,
                "has_any": has_any,
            }
        )

    return {
        "period_code": period_code,
        "period_display": f"{month:02d}/{year}",
        "month": month,
        "year": year,
        "is_finalized": is_finalized,
        "period_choices": _build_period_choices(period_code),
        "rows": rows,
        "total_elec": total_elec,
        "total_water": total_water,
        "total_net": total_net,
        "grand_total": total_elec + total_water + total_net,
        "entered_hh_count": entered_hh_count,
        "missing_apartments": missing_apartments,
    }


def _render_finalized_locked_response(period_code: str):
    """Chặn ghi/Import vào kỳ đã chốt UC26 với HTTP 409 và thông báo rõ ràng."""
    flash(
        f"Kỳ {format_period_vn(period_code)} đã chốt phí bắt buộc — số liệu thu hộ ở trạng thái chỉ xem, không thể chỉnh sửa hoặc Import.",
        "danger",
    )
    ctx = _build_bills_context(period_code)
    return make_response(render_template("utilities/bills.html", **ctx), 409)


@utilities_bp.route("/bills", methods=["GET"])
@bqt_required
def bills():
    """Giao diện BQT: Nhập / theo dõi bảng thu hộ Điện – Nước – Internet theo tháng (UC25)."""
    period_code, _, _ = _resolve_target_period(request.args.get("period"))
    ctx = _build_bills_context(period_code)
    return render_template("utilities/bills.html", **ctx)


@utilities_bp.route("/bills/template-xlsx", methods=["GET"])
@bqt_required
def export_template_xlsx():
    """Xuất tệp Excel (.xlsx) mẫu để BQT nhập số tiền thu hộ Điện – Nước – Internet hàng loạt."""
    period_code, month, year = _resolve_target_period(request.args.get("period"))
    active_households = _active_households_ordered()
    utility_map = get_period_utility_map(period_code)

    headers = list(_EXCEL_EXPECTED_HEADERS)
    aligns = ["center", "center", "left", "right", "right", "right", "left"]
    excel_rows = []
    for hh in active_households:
        u_dict = utility_map.get(hh.id, {})
        b_elec = u_dict.get(UTILITY_ELECTRICITY)
        b_water = u_dict.get(UTILITY_WATER)
        b_net = u_dict.get(UTILITY_INTERNET)
        head = hh.head_resident
        note = ""
        for b in (b_elec, b_water, b_net):
            if b and b.notes:
                note = b.notes
                break
        excel_rows.append(
            [
                hh.apartment.apartment_number,
                hh.household_code,
                head.full_name if head else "",
                int(b_elec.amount) if b_elec else 0,
                int(b_water.amount) if b_water else 0,
                int(b_net.amount) if b_net else 0,
                note,
            ]
        )

    output = create_styled_workbook(
        f"BẢNG MẪU NHẬP THU HỘ ĐIỆN - NƯỚC - INTERNET KỲ {month:02d}/{year}",
        headers,
        excel_rows,
        col_alignments=aligns,
    )
    return send_file(
        output,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=f"Mau_ThuHo_DienNuocInternet_{period_code}.xlsx",
    )


@utilities_bp.route("/bills/save", methods=["POST"])
@bqt_required
def save_bills():
    """Lưu bảng ma trận thu hộ Điện – Nước – Internet theo kỳ (chặn nếu kỳ đã chốt)."""
    period_code = (request.form.get("period_code") or "").strip()
    if not _RE_PERIOD_CODE.match(period_code):
        flash("Mã kỳ thu hộ không hợp lệ (định dạng YYYY-MM).", "danger")
        return redirect(url_for("utilities.bills"))

    if BillingPeriod.query.filter_by(period_code=period_code).first() is not None:
        return _render_finalized_locked_response(period_code)

    active_households = _active_households_ordered()
    parsed_entries: list[tuple[Household, dict[str, int], str]] = []
    errors: list[str] = []

    for hh in active_households:
        apt_num = hh.apartment.apartment_number if hh.apartment else hh.household_code
        e_val, e_err = _parse_nonneg_int(
            request.form.get(f"electricity_{hh.id}"), f"Căn {apt_num} (Tiền điện)"
        )
        w_val, w_err = _parse_nonneg_int(
            request.form.get(f"water_{hh.id}"), f"Căn {apt_num} (Tiền nước)"
        )
        n_val, n_err = _parse_nonneg_int(
            request.form.get(f"internet_{hh.id}"), f"Căn {apt_num} (Tiền Internet)"
        )
        note = (request.form.get(f"notes_{hh.id}") or "").strip()

        for msg in (e_err, w_err, n_err):
            if msg:
                errors.append(msg)
        if len(note) > 255:
            errors.append(f"Căn {apt_num}: Ghi chú tối đa 255 ký tự.")

        if e_val is not None and w_val is not None and n_val is not None:
            parsed_entries.append(
                (
                    hh,
                    {
                        UTILITY_ELECTRICITY: e_val,
                        UTILITY_WATER: w_val,
                        UTILITY_INTERNET: n_val,
                    },
                    note,
                )
            )

    if errors:
        preview_err = " | ".join(errors[:5])
        if len(errors) > 5:
            preview_err += f" (và {len(errors) - 5} lỗi khác)"
        flash(f"Không thể lưu bảng thu hộ: {preview_err}", "danger")
        return redirect(url_for("utilities.bills", period=period_code))

    entered_count = 0
    for hh, amounts, note in parsed_entries:
        if _upsert_household_utilities(period_code, hh.id, amounts, note):
            entered_count += 1

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash(
            f"Không thể lưu số liệu kỳ {format_period_vn(period_code)} do kỳ đã được chốt hoặc ràng buộc dữ liệu.",
            "danger",
        )
        return redirect(url_for("utilities.bills", period=period_code))

    flash(
        f"Đã lưu bảng thu hộ kỳ {format_period_vn(period_code)} ({entered_count}/{len(active_households)} hộ có số liệu). Bạn vẫn có thể sửa lại trước khi chốt kỳ.",
        "success",
    )
    return redirect(url_for("utilities.bills", period=period_code))


@utilities_bp.route("/bills/import", methods=["POST"])
@bqt_required
def import_bills():
    """Import Excel (.xlsx) theo file mẫu với cơ chế All-or-Nothing (lỗi 1 dòng hủy toàn bộ)."""
    period_code = (request.form.get("period_code") or "").strip()
    if not _RE_PERIOD_CODE.match(period_code):
        flash("Mã kỳ thu hộ không hợp lệ (định dạng YYYY-MM).", "danger")
        return redirect(url_for("utilities.bills"))

    if BillingPeriod.query.filter_by(period_code=period_code).first() is not None:
        return _render_finalized_locked_response(period_code)

    upload = request.files.get("excel_file")
    if not upload or not upload.filename:
        flash("Vui lòng chọn tệp Excel (.xlsx) mẫu để tải lên.", "danger")
        return redirect(url_for("utilities.bills", period=period_code))
    if not upload.filename.lower().endswith(".xlsx"):
        flash("Chỉ hỗ trợ tệp định dạng .xlsx được xuất từ hệ thống.", "danger")
        return redirect(url_for("utilities.bills", period=period_code))

    try:
        wb = load_workbook(upload.stream, data_only=True)
    except Exception:
        flash("Không thể đọc tệp Excel (.xlsx). Vui lòng kiểm tra tệp mẫu hợp lệ.", "danger")
        return redirect(url_for("utilities.bills", period=period_code))

    ws = wb.active
    expected_period_vn = format_period_vn(period_code)
    title_raw = str(ws.cell(row=1, column=1).value or "").strip().upper()
    m_period = re.search(r"KỲ\s+(\d{2}/\d{4})", title_raw)
    if m_period and m_period.group(1) != expected_period_vn:
        flash(
            f"Tệp Excel thuộc kỳ {m_period.group(1)}, không khớp với kỳ đang chọn ({expected_period_vn}). Đã hủy lượt Import.",
            "danger",
        )
        return redirect(url_for("utilities.bills", period=period_code))

    actual_headers = [
        str(ws.cell(row=3, column=col_idx).value or "").strip()
        for col_idx in range(1, len(_EXCEL_EXPECTED_HEADERS) + 1)
    ]
    if actual_headers != _EXCEL_EXPECTED_HEADERS:
        flash(
            "Cấu trúc cột không khớp tệp Excel mẫu do hệ thống xuất ra (dòng tiêu đề số 3 phải gồm đúng 7 cột mẫu). Đã hủy lượt Import.",
            "danger",
        )
        return redirect(url_for("utilities.bills", period=period_code))

    active_households = _active_households_ordered()
    by_apt = {
        hh.apartment.apartment_number.strip().upper(): hh
        for hh in active_households
        if hh.apartment
    }
    by_code = {hh.household_code.strip().upper(): hh for hh in active_households}

    parsed_rows: list[tuple[Household, dict[str, int], str]] = []
    seen_hh_ids: set[int] = set()
    errors: list[str] = []

    for row_idx in range(4, ws.max_row + 1):
        vals = [ws.cell(row=row_idx, column=c).value for c in range(1, 8)]
        if all(v is None or str(v).strip() == "" for v in vals):
            continue

        apt_raw = str(vals[0] or "").strip().upper()
        code_raw = str(vals[1] or "").strip().upper()
        note_raw = str(vals[6] or "").strip()

        if not apt_raw or not code_raw:
            errors.append(f"Dòng {row_idx}: Thiếu Số căn hộ hoặc Mã hộ khẩu.")
            continue

        hh_by_apt = by_apt.get(apt_raw)
        hh_by_code = by_code.get(code_raw)
        if not hh_by_apt:
            errors.append(
                f"Dòng {row_idx}: Số căn hộ '{apt_raw}' không tồn tại hoặc không còn hộ đang cư trú."
            )
            continue
        if not hh_by_code or hh_by_code.id != hh_by_apt.id:
            errors.append(
                f"Dòng {row_idx}: Mã hộ khẩu '{code_raw}' không khớp với căn hộ '{apt_raw}'."
            )
            continue

        if hh_by_apt.id in seen_hh_ids:
            errors.append(
                f"Dòng {row_idx}: Căn hộ '{apt_raw}' ({code_raw}) bị trùng lặp trong tệp Excel."
            )
            continue
        seen_hh_ids.add(hh_by_apt.id)

        e_val, e_err = _parse_nonneg_int(vals[3], f"Dòng {row_idx} (Tiền điện)")
        w_val, w_err = _parse_nonneg_int(vals[4], f"Dòng {row_idx} (Tiền nước)")
        n_val, n_err = _parse_nonneg_int(vals[5], f"Dòng {row_idx} (Tiền Internet)")
        for msg in (e_err, w_err, n_err):
            if msg:
                errors.append(msg)
        if len(note_raw) > 255:
            errors.append(f"Dòng {row_idx}: Ghi chú vượt quá 255 ký tự.")

        if e_val is not None and w_val is not None and n_val is not None:
            parsed_rows.append(
                (
                    hh_by_apt,
                    {
                        UTILITY_ELECTRICITY: e_val,
                        UTILITY_WATER: w_val,
                        UTILITY_INTERNET: n_val,
                    },
                    note_raw,
                )
            )

    if not parsed_rows and not errors:
        errors.append("Tệp Excel không có dòng dữ liệu hợp lệ nào.")

    if errors:
        summary_err = " | ".join(errors[:5])
        if len(errors) > 5:
            summary_err += f" (tổng {len(errors)} lỗi)"
        flash(
            f"Import thất bại — đã hủy toàn bộ lượt cập nhật (không ghi dòng nào): {summary_err}",
            "danger",
        )
        return redirect(url_for("utilities.bills", period=period_code))

    updated_count = 0
    for hh, amounts, note_raw in parsed_rows:
        if _upsert_household_utilities(period_code, hh.id, amounts, note_raw):
            updated_count += 1

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash(
            f"Không thể hoàn tất Import cho kỳ {expected_period_vn} do kỳ đã chốt hoặc ràng buộc dữ liệu. Đã hoàn tác toàn bộ.",
            "danger",
        )
        return redirect(url_for("utilities.bills", period=period_code))

    flash(
        f"Import thành công {len(parsed_rows)} dòng cho kỳ {expected_period_vn} ({updated_count} hộ có số liệu thu hộ).",
        "success",
    )
    return redirect(url_for("utilities.bills", period=period_code))
