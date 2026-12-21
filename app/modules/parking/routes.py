"""Blueprint Quản lý phương tiện gửi xe — BlueMoon v2.0 (UC23, UC24)."""

from flask import Blueprint, flash, g, redirect, render_template, request, url_for
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.decorators import bqt_required, get_current_household_id, resident_required
from app.models import (
    Apartment,
    FEE_GROUP_MANDATORY,
    FEE_SUBTYPE_PARKING_CAR,
    FEE_SUBTYPE_PARKING_MOTORBIKE,
    FeeType,
    HOUSEHOLD_ACTIVE,
    Household,
    VEHICLE_ACTIVE,
    VEHICLE_INACTIVE,
    VEHICLE_TYPE_CAR,
    VEHICLE_TYPE_MOTORBIKE,
    Vehicle,
    db,
)
from app.utils import (
    get_household_parking_summary,
    get_parking_unit_prices,
    normalize_license_plate,
    parse_date_vn,
    today_vn,
    validate_license_plate,
)

parking_bp = Blueprint("parking", __name__, url_prefix="/parking")


@parking_bp.route("/vehicles", methods=["GET"])
@bqt_required
def vehicles():
    """Giao diện BQT: Quản lý danh sách phương tiện gửi xe toàn tòa nhà (UC23)."""
    q = (request.args.get("q") or "").strip()
    vtype = (request.args.get("vehicle_type") or "").strip()
    status_q = (request.args.get("status") or "").strip()
    household_id_q = request.args.get("household_id", type=int)
    rates = get_parking_unit_prices()

    all_vehicles = (
        Vehicle.query.options(
            selectinload(Vehicle.household).selectinload(Household.apartment),
            selectinload(Vehicle.household).selectinload(Household.residents),
        )
        .join(Household, Vehicle.household_id == Household.id)
        .join(Apartment, Household.apartment_id == Apartment.id)
        .order_by(
            Vehicle.status.asc(),
            Apartment.floor_number.asc(),
            Apartment.apartment_number.asc(),
            Vehicle.vehicle_type.asc(),
            Vehicle.id.asc(),
        )
        .all()
    )

    active_all = [v for v in all_vehicles if v.status == VEHICLE_ACTIVE]
    active_motorbikes = sum(1 for v in active_all if v.vehicle_type == VEHICLE_TYPE_MOTORBIKE)
    active_cars = sum(1 for v in active_all if v.vehicle_type == VEHICLE_TYPE_CAR)
    estimated_monthly = (
        active_motorbikes * rates[VEHICLE_TYPE_MOTORBIKE]
        + active_cars * rates[VEHICLE_TYPE_CAR]
    )

    filtered = []
    q_lower = q.lower()
    for v in all_vehicles:
        if household_id_q and v.household_id != household_id_q:
            continue
        if vtype in (VEHICLE_TYPE_MOTORBIKE, VEHICLE_TYPE_CAR) and v.vehicle_type != vtype:
            continue
        if status_q in (VEHICLE_ACTIVE, VEHICLE_INACTIVE) and v.status != status_q:
            continue
        if q_lower:
            hh = v.household
            head = hh.head_resident if hh else None
            apt_num = hh.apartment.apartment_number if hh and hh.apartment else ""
            haystack = " ".join(
                [
                    apt_num,
                    hh.household_code if hh else "",
                    head.full_name if head else "",
                    v.license_plate or "",
                    v.notes or "",
                ]
            ).lower()
            if q_lower not in haystack:
                continue
        filtered.append(v)

    active_households = (
        Household.query.options(
            selectinload(Household.apartment),
            selectinload(Household.residents),
        )
        .join(Apartment, Household.apartment_id == Apartment.id)
        .filter(Household.status == HOUSEHOLD_ACTIVE)
        .order_by(Apartment.floor_number.asc(), Apartment.apartment_number.asc())
        .all()
    )

    return render_template(
        "parking/vehicles.html",
        vehicles=filtered,
        total_active=len(active_all),
        active_motorbikes=active_motorbikes,
        active_cars=active_cars,
        estimated_monthly=estimated_monthly,
        rates=rates,
        active_households=active_households,
        q=q,
        vtype=vtype,
        status_q=status_q,
        household_id_q=household_id_q,
        has_filters=bool(q or vtype or status_q or household_id_q),
        today_iso=today_vn().isoformat(),
    )


@parking_bp.route("/rates/update", methods=["POST"])
@bqt_required
def update_parking_rates():
    """Cập nhật nhanh đơn giá gửi xe máy & ô tô (đồng bộ trực tiếp với Danh mục khoản thu)."""
    raw_mb = (request.form.get("motorbike_rate") or "").strip().replace(".", "").replace(",", "")
    raw_car = (request.form.get("car_rate") or "").strip().replace(".", "").replace(",", "")

    try:
        mb_rate = int(raw_mb)
        car_rate = int(raw_car)
        if mb_rate <= 0 or car_rate <= 0:
            raise ValueError("Đơn giá phải lớn hơn 0")
    except ValueError:
        flash("Đơn giá gửi xe máy và ô tô phải là số nguyên dương lớn hơn 0.", "danger")
        return redirect(url_for("parking.vehicles"))

    ft_mb = FeeType.query.filter_by(
        fee_group=FEE_GROUP_MANDATORY, mandatory_subtype=FEE_SUBTYPE_PARKING_MOTORBIKE
    ).first()
    ft_car = FeeType.query.filter_by(
        fee_group=FEE_GROUP_MANDATORY, mandatory_subtype=FEE_SUBTYPE_PARKING_CAR
    ).first()
    if not ft_mb or not ft_car:
        flash("Không tìm thấy cấu hình khoản phí gửi xe trong Danh mục khoản thu.", "danger")
        return redirect(url_for("parking.vehicles"))

    ft_mb.unit_price = mb_rate
    ft_mb.updated_by = g.current_user.id
    ft_car.unit_price = car_rate
    ft_car.updated_by = g.current_user.id
    db.session.commit()

    flash(
        f"Đã cập nhật đơn giá gửi xe thành công (Xe máy: {mb_rate:,} đ/xe/tháng · Ô tô: {car_rate:,} đ/xe/tháng).".replace(",", "."),
        "success",
    )
    return redirect(url_for("parking.vehicles"))


@parking_bp.route("/vehicles/create", methods=["POST"])
@bqt_required
def create_vehicle():
    """Đăng ký phương tiện gửi xe mới cho hộ gia đình đang cư trú."""
    household_id = request.form.get("household_id", type=int)
    vtype = (request.form.get("vehicle_type") or "").strip()
    raw_plate = request.form.get("license_plate") or ""
    raw_reg_date = (request.form.get("registered_date") or "").strip()
    notes = (request.form.get("notes") or "").strip()

    hh = db.session.get(Household, household_id) if household_id else None
    if not hh or hh.status != HOUSEHOLD_ACTIVE:
        flash("Vui lòng chọn hộ gia đình đang cư trú hợp lệ.", "danger")
        return redirect(url_for("parking.vehicles"))

    if vtype not in (VEHICLE_TYPE_MOTORBIKE, VEHICLE_TYPE_CAR):
        flash("Loại phương tiện không hợp lệ.", "danger")
        return redirect(url_for("parking.vehicles"))

    plate_norm = normalize_license_plate(raw_plate)
    ok_plate, plate_err = validate_license_plate(plate_norm)
    if not ok_plate:
        flash(plate_err or "Biển số xe không hợp lệ.", "danger")
        return redirect(url_for("parking.vehicles"))

    dup = Vehicle.query.filter(
        func.upper(Vehicle.license_plate) == plate_norm,
        Vehicle.status == VEHICLE_ACTIVE,
    ).first()
    if dup:
        flash(
            f"Biển kiểm soát '{plate_norm}' đã được đăng ký đang hoạt động trong tòa nhà.",
            "danger",
        )
        return redirect(url_for("parking.vehicles"))

    if raw_reg_date:
        reg_date = parse_date_vn(raw_reg_date)
        if not reg_date:
            flash("Ngày đăng ký không hợp lệ.", "danger")
            return redirect(url_for("parking.vehicles"))
    else:
        reg_date = today_vn()

    if len(notes) > 255:
        flash("Ghi chú tối đa 255 ký tự.", "danger")
        return redirect(url_for("parking.vehicles"))

    veh = Vehicle(
        household_id=hh.id,
        vehicle_type=vtype,
        license_plate=plate_norm,
        registered_date=reg_date,
        status=VEHICLE_ACTIVE,
        notes=notes or None,
    )
    db.session.add(veh)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash(
            f"Không thể đăng ký xe '{plate_norm}' do trùng biển số đang hoạt động hoặc dữ liệu hộ gia đình không hợp lệ.",
            "danger",
        )
        return redirect(url_for("parking.vehicles"))

    apt_num = hh.apartment.apartment_number if hh.apartment else hh.household_code
    flash(f"Đã đăng ký phương tiện '{plate_norm}' cho căn hộ {apt_num}.", "success")
    return redirect(url_for("parking.vehicles"))


@parking_bp.route("/vehicles/<int:vehicle_id>/update", methods=["POST"])
@bqt_required
def update_vehicle(vehicle_id: int):
    """Cập nhật loại xe, biển số và ghi chú cho phương tiện đang gửi (ACTIVE)."""
    veh = db.get_or_404(Vehicle, vehicle_id)
    if veh.status != VEHICLE_ACTIVE:
        flash(
            "Phương tiện đã hủy gửi chỉ được phép xem lịch sử, không thể chỉnh sửa.",
            "warning",
        )
        return redirect(url_for("parking.vehicles"))

    vtype = (request.form.get("vehicle_type") or "").strip()
    raw_plate = request.form.get("license_plate") or ""
    notes = (request.form.get("notes") or "").strip()

    if vtype not in (VEHICLE_TYPE_MOTORBIKE, VEHICLE_TYPE_CAR):
        flash("Loại phương tiện không hợp lệ.", "danger")
        return redirect(url_for("parking.vehicles"))

    plate_norm = normalize_license_plate(raw_plate)
    ok_plate, plate_err = validate_license_plate(plate_norm)
    if not ok_plate:
        flash(plate_err or "Biển số xe không hợp lệ.", "danger")
        return redirect(url_for("parking.vehicles"))

    dup = Vehicle.query.filter(
        func.upper(Vehicle.license_plate) == plate_norm,
        Vehicle.status == VEHICLE_ACTIVE,
        Vehicle.id != veh.id,
    ).first()
    if dup:
        flash(
            f"Biển kiểm soát '{plate_norm}' đã trùng với phương tiện đang gửi khác.",
            "danger",
        )
        return redirect(url_for("parking.vehicles"))

    if len(notes) > 255:
        flash("Ghi chú tối đa 255 ký tự.", "danger")
        return redirect(url_for("parking.vehicles"))

    veh.vehicle_type = vtype
    veh.license_plate = plate_norm
    veh.notes = notes or None
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("Không thể cập nhật phương tiện do xung đột dữ liệu biển số.", "danger")
        return redirect(url_for("parking.vehicles"))

    flash(f"Đã cập nhật thông tin phương tiện '{plate_norm}'.", "success")
    return redirect(url_for("parking.vehicles"))


@parking_bp.route("/vehicles/<int:vehicle_id>/cancel", methods=["POST"])
@bqt_required
def cancel_vehicle(vehicle_id: int):
    """Hủy gửi phương tiện (soft-delete chuyển status sang INACTIVE, giữ lịch sử tham chiếu)."""
    veh = db.get_or_404(Vehicle, vehicle_id)
    if veh.status == VEHICLE_INACTIVE:
        flash(f"Phương tiện '{veh.license_plate}' đã ở trạng thái hủy gửi trước đó.", "info")
        return redirect(url_for("parking.vehicles"))

    today = today_vn()
    veh.status = VEHICLE_INACTIVE
    veh.cancelled_date = today if today >= veh.registered_date else veh.registered_date
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("Không thể hủy gửi phương tiện do lỗi ràng buộc ngày hủy.", "danger")
        return redirect(url_for("parking.vehicles"))

    flash(
        f"Đã hủy gửi phương tiện '{veh.license_plate}' (lưu vết lịch sử, ngừng tính phí từ kỳ chưa chốt).",
        "success",
    )
    return redirect(url_for("parking.vehicles"))


@parking_bp.route("/my-vehicles", methods=["GET"])
@resident_required
def my_vehicles():
    """Giao diện mẫu Cư dân: Xem danh sách phương tiện gửi xe của hộ gia đình mình (UC24)."""
    hh_id = get_current_household_id()
    household = db.session.get(Household, hh_id)
    summary = get_household_parking_summary(hh_id)
    all_hh_vehicles = (
        Vehicle.query.filter_by(household_id=hh_id)
        .order_by(Vehicle.status.asc(), Vehicle.vehicle_type.asc(), Vehicle.id.asc())
        .all()
    )
    return render_template(
        "parking/my_vehicles.html",
        household=household,
        summary=summary,
        vehicles=all_hh_vehicles,
    )
