"""Mở rộng tầng tool tra cứu dữ liệu thật cho Kora AI (chỉ ĐỌC, tuyệt đối không xoá).

Mọi hàm nhận (user, **kwargs) và tự ép phạm vi RBAC theo role:
- employee: chỉ dữ liệu cá nhân (và dữ liệu công khai toàn công ty như sinh nhật).
- manager: nhân sự trong phòng ban/nhóm mình quản lý + chính mình.
- hr / admin: toàn công ty.
"""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import func
from sqlalchemy.orm import joinedload, selectinload

from app.extensions import db
from app.models import (
    Asset,
    Attendance,
    LeaveRequest,
    AssetAssignment,
    Contract,
    Course,
    CourseEnrollment,
    Department,
    Employee,
    KeyResult,
    Kudo,
    Objective,
    PayrollItem,
    PayrollPeriod,
    PerformanceCycle,
    PerformanceReview,
    Reward,
    ShiftAssignment,
    ShiftDefinition,
)


def _helpers():
    from app.blueprints.chat import tools as base
    return base


# ---------------------------------------------------------------------------
# 1. Tín hiệu nghỉ việc tổng hợp (không tên/điểm rủi ro cá nhân)
# ---------------------------------------------------------------------------


def tool_attrition_risk(user, **_args) -> tuple[str, dict | None]:
    """Chỉ trình bày phân bổ TỔNG HỢP tín hiệu nghỉ việc trong phạm vi RBAC.

    Không hiển thị tên/điểm rủi ro của từng người, không đề xuất hành động
    với cá nhân nào — HR/quản lý tự xem xét bối cảnh và tự quyết định.
    """
    role = getattr(user, "role", "employee")
    if role not in ("admin", "hr", "manager"):
        return (
            "Dữ kiện tổng hợp về tín hiệu nghỉ việc chỉ dành cho Trưởng phòng, "
            "phòng HR và Quản trị viên. Bạn có thể hỏi về phép năm, chấm công, "
            "khóa học hoặc điểm thưởng của mình nhé.",
            None,
        )
    from app.blueprints.people_ai import services as people_ai_services

    result = people_ai_services.get_attrition_risk(user)
    summary = result.get("summary") or {}
    high = summary.get("high", 0)
    medium = summary.get("medium", 0)
    low = summary.get("low", 0)
    total = high + medium + low
    window = result.get("window_days", 60)
    scope_label = "phòng ban quản lý" if role == "manager" else "toàn công ty"

    lines = [
        f"**Tín hiệu nghỉ việc — dữ kiện tổng hợp ({scope_label}) — cửa sổ {window} ngày**",
        f"- **Phân bổ tổng hợp theo ngưỡng hệ thống đã cấu hình:** nhóm tín hiệu "
        f"mạnh {high} người · nhóm tín hiệu trung bình {medium} người · "
        f"nhóm ít tín hiệu {low} người (tổng {total} người trong phạm vi).",
        "- **Tiêu chí gốc hệ thống dùng để tổng hợp:** đi muộn/vắng không phép "
        "trong cửa sổ, ngày phép tăng so với kỳ trước, điểm hiệu suất giảm "
        "hoặc thấp, thâm niên. Đây là tín hiệu đo được, không phải kết luận "
        "một người cụ thể sẽ nghỉ việc.",
    ]
    if total == 0:
        lines.append("- Chưa có nhân sự/dữ liệu trong phạm vi để tổng hợp.")
    lines.append(
        "- Kora không hiển thị tên hay điểm rủi ro của từng người trong chat "
        "và không đề xuất hành động với cá nhân nào; HR/quản lý tự xem xét "
        "bối cảnh thực tế và tự quyết định.")
    bars = [
        {"label": "Nhóm tín hiệu mạnh", "value": f"{high} NV",
         "pct": round(high * 100 / total) if total else 0},
        {"label": "Nhóm tín hiệu trung bình", "value": f"{medium} NV",
         "pct": round(medium * 100 / total) if total else 0},
        {"label": "Nhóm ít tín hiệu", "value": f"{low} NV",
         "pct": round(low * 100 / total) if total else 0},
    ]
    widget = {
        "kind": "analytics",
        "title": f"Tín hiệu nghỉ việc tổng hợp ({scope_label})",
        "subtitle": f"Tổng hợp {window} ngày gần nhất · không hiển thị cá nhân",
        "metrics": [
            {"label": "Nhóm tín hiệu mạnh", "value": str(high),
             "sub": "Số người trong nhóm (tổng hợp)"},
            {"label": "Nhóm tín hiệu trung bình", "value": str(medium),
             "sub": "Số người trong nhóm (tổng hợp)"},
            {"label": "Nhóm ít tín hiệu", "value": str(low),
             "sub": f"Trên tổng {total} nhân sự"},
            {"label": "Nhân sự trong phạm vi", "value": str(total),
             "sub": scope_label},
        ],
        "barsTitle": "Phân bổ tổng hợp theo nhóm tín hiệu",
        "bars": bars,
        "link": {"label": "Mở trang Rủi ro nghỉ việc", "to": "/attrition-risk"},
    }
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 2. Hợp đồng sắp hết hạn (Expiring Contracts)
# ---------------------------------------------------------------------------

def tool_expiring_contracts(user, **_args) -> tuple[str, dict | None]:
    base = _helpers()
    role = getattr(user, "role", "employee")
    today = base._today()

    if role == "employee":
        me = base._employee_of(user)
        if me is None:
            return base._NO_PROFILE_TEXT, None
        contracts = (
            Contract.query
            .filter_by(employee_id=me.id, status=Contract.STATUS_ACTIVE)
            .order_by(Contract.start_date.desc())
            .all()
        )
        if not contracts:
            return "Hiện bạn chưa có hợp đồng lao động đang hiệu lực nào trong hệ thống.", None
        c = contracts[0]
        if c.end_date is None:
            return (
                f"Hợp đồng hiện tại của bạn ({c.contract_type or 'Không xác định thời hạn'}) "
                f"có hiệu lực từ {base._fmt_date(c.start_date)}, không thời hạn.",
                None,
            )
        days_left = (c.end_date - today).days
        status_note = f"còn {days_left} ngày" if days_left >= 0 else f"đã quá hạn {-days_left} ngày"
        return (
            f"Hợp đồng hiện tại của bạn ({c.contract_type or 'HĐLĐ'}): hiệu lực "
            f"{base._fmt_date(c.start_date)} – {base._fmt_date(c.end_date)} ({status_note}).",
            None,
        )

    emp_ids, _, scope_label = base._scoped_employee_ids(user)
    soon = today + timedelta(days=60)
    q = (
        Contract.query
        .options(joinedload(Contract.employee).joinedload(Employee.department))
        .filter(
            Contract.status == Contract.STATUS_ACTIVE,
            Contract.end_date.isnot(None),
            Contract.end_date <= soon,
        )
    )
    if emp_ids is not None:
        q = q.filter(Contract.employee_id.in_(emp_ids)) if emp_ids else q.filter(False)
    rows = q.order_by(Contract.end_date.asc()).all()

    overdue = [c for c in rows if c.end_date < today]
    in_30 = [c for c in rows if today <= c.end_date <= today + timedelta(days=30)]
    in_60 = [c for c in rows if today + timedelta(days=30) < c.end_date <= soon]

    if not rows:
        return f"Trong 60 ngày tới không có hợp đồng nào sắp hết hạn ({scope_label}).", None

    lines = [
        f"**Hợp đồng sắp hết hạn / quá hạn ({scope_label}) — cửa sổ 60 ngày**",
        f"- **Quá hạn:** {len(overdue)} · **Trong 30 ngày:** {len(in_30)} · **31–60 ngày:** {len(in_60)}",
    ]
    for c in rows[:8]:
        emp_name = c.employee.full_name if c.employee else f"NV#{c.employee_id}"
        days = (c.end_date - today).days
        badge = f"quá hạn {-days} ngày" if days < 0 else f"còn {days} ngày"
        lines.append(f"- {emp_name} ({c.contract_type or 'HĐLĐ'}) — hết hạn {base._fmt_date(c.end_date)} ({badge})")

    table_rows = [
        [
            c.employee.code if c.employee else "—",
            c.employee.full_name if c.employee else "—",
            c.contract_type or "HĐLĐ",
            base._fmt_date(c.end_date),
        ]
        for c in rows[:6]
    ]
    widget = {
        "kind": "analytics",
        "title": f"Hợp đồng sắp hết hạn ({scope_label})",
        "subtitle": f"Kiểm tra đến {base._fmt_date(soon)}",
        "metrics": [
            {"label": "Tổng cần xử lý", "value": str(len(rows)), "sub": "Trong 60 ngày tới"},
            {"label": "Trong 30 ngày", "value": str(len(in_30)), "sub": "Ưu tiên gia hạn"},
            {"label": "Đã quá hạn", "value": str(len(overdue)), "sub": "Cần rà soát ngay"},
            {"label": "31–60 ngày", "value": str(len(in_60)), "sub": "Chuẩn bị kế hoạch"},
        ],
        "tableTitle": f"Danh sách gần nhất ({len(table_rows)}/{len(rows)})",
        "table": {
            "columns": ["Mã NV", "Nhân viên", "Loại HĐ", "Ngày hết hạn"],
            "rows": table_rows,
        },
        "link": {"label": "Mở Hồ sơ & Hợp đồng", "to": "/documents"},
    }
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 3. Tra cứu hồ sơ nhân viên (Employee Lookup — RBAC nghiêm ngặt)
# ---------------------------------------------------------------------------

def tool_employee_lookup(user, question: str = "", query: str = "",
                         **_args) -> tuple[str, dict | None]:
    base = _helpers()
    role = getattr(user, "role", "employee")
    me = base._employee_of(user)
    if query:
        question = f"{question} {query}".strip()
    folded = base._fold(question)
    q_low = (question or "").lower()

    # Nhân viên hỏi hồ sơ của mình hoặc của người khác
    if role == "employee":
        if me is None:
            return base._NO_PROFILE_TEXT, None
        # Nếu nhắc mã/tên người khác -> từ chối rõ ràng
        other_rows = (
            Employee.query
            .with_entities(Employee.id, Employee.code, Employee.full_name)
            .filter(Employee.id != me.id)
            .all()
        )
        for _id, code, full_name in other_rows:
            c_low = (code or "").strip().lower()
            f_fold = base._fold(full_name or "")
            if (c_low and c_low in q_low) or (f_fold and f_fold in folded):
                return (
                    "Vì bảo mật thông tin nội bộ, bạn chỉ tra cứu được hồ sơ chi tiết của chính mình. "
                    "Để xem cơ cấu phòng ban, bạn hãy mở trang Sơ đồ tổ chức nhé.",
                    None,
                )
        dept_name = me.department.name if me.department else "Chưa phân bổ"
        pos_title = me.position.title if me.position else "—"
        lines = [
            f"**Hồ sơ nhân viên của bạn — {me.full_name} ({me.code})**",
            f"- **Phòng ban:** {dept_name} · **Chức vụ:** {pos_title}",
            f"- **Email:** {me.email or '—'} · **SĐT:** {me.phone or '—'}",
            f"- **Ngày vào làm:** {base._fmt_date(me.start_date) if me.start_date else '—'} · **Trạng thái:** {me.status}",
        ]
        return "\n".join(lines), None

    # Manager / HR / Admin
    emp_ids, _, scope_label = base._scoped_employee_ids(user)
    pool_q = Employee.query.options(
        joinedload(Employee.department),
        joinedload(Employee.position),
    )
    if emp_ids is not None:
        ids = set(emp_ids)
        if me is not None:
            ids.add(me.id)
        pool_q = pool_q.filter(Employee.id.in_(sorted(ids) or [-1]))
    pool = pool_q.order_by(Employee.id.asc()).all()

    matches = []
    for emp in pool:
        code = (emp.code or "").strip().lower()
        full = base._fold(emp.full_name or "")
        given = full.split()[-1] if full.split() else ""
        if (code and code in q_low) or (full and full in folded) \
                or (given and len(given) >= 3
                    and f" {given}" in f" {folded}"):
            matches.append(emp)
    # Tên ngắn trùng nhiều người: chỉ giữ khi duy nhất, còn lại để
    # tầng trên hỏi lại thay vì đoán.
    if len(matches) > 1 and not any(
            base._fold(m.full_name or "") in folded
            or (m.code or "").lower() in q_low for m in matches):
        names = ", ".join(f"{m.full_name} ({m.code})" for m in matches[:5])
        return (f"Có {len(matches)} nhân viên khớp tên gọi tắt: {names}. "
                "Bạn nêu rõ họ tên đầy đủ hoặc mã NV nhé.", None)

    # Nếu không khớp họ tên đầy đủ, thử khớp phòng ban được nhắc trong câu hỏi
    if not matches:
        depts = Department.query.all()
        for d in depts:
            if d.name and base._fold(d.name) in folded:
                matches = [e for e in pool if e.department_id == d.id and e.status != Employee.STATUS_RESIGNED]
                if matches:
                    rows_tbl = [
                        [e.code or "—", e.full_name, e.position.title if e.position else "—", e.email or "—"]
                        for e in matches[:8]
                    ]
                    widget = {
                        "kind": "analytics",
                        "title": f"Nhân sự phòng {d.name}",
                        "subtitle": f"{len(matches)} nhân viên đang làm việc",
                        "table": {
                            "columns": ["Mã NV", "Họ tên", "Chức vụ", "Email"],
                            "rows": rows_tbl,
                        },
                        "link": {"label": "Mở danh sách nhân viên", "to": "/employees"},
                    }
                    text = f"**Phòng {d.name}** hiện có **{len(matches)} nhân viên** đang làm việc ({scope_label})."
                    return text, widget

    if not matches:
        # Kiểm tra nếu manager hỏi nhân viên ngoài phạm vi
        if role == "manager":
            pool_id_set = {e.id for e in pool}
            outside = (
                Employee.query
                .with_entities(Employee.id, Employee.code, Employee.full_name)
                .filter(~Employee.id.in_(pool_id_set or [-1]))
                .all()
            )
            for _id, code, full_name in outside:
                c_low = (code or "").strip().lower()
                f_fold = base._fold(full_name or "")
                if (c_low and c_low in q_low) or (f_fold and f_fold in folded):
                    return "Bạn chỉ có quyền tra cứu hồ sơ nhân viên trong phòng ban/nhóm bạn quản lý.", None
        return (
            "Mình chưa tìm thấy nhân viên khớp trong phạm vi của bạn. "
            "Bạn hãy nhập rõ **mã NV** (vd: `NV0001`), **họ tên đầy đủ**, hoặc **tên phòng ban** nhé.",
            None,
        )

    emp = matches[0]
    dept_name = emp.department.name if emp.department else "Chưa phân bổ"
    pos_title = emp.position.title if emp.position else "—"
    lines = [
        f"**Hồ sơ nhân viên: {emp.full_name} ({emp.code})**",
        f"- **Phòng ban:** {dept_name} · **Chức vụ:** {pos_title}",
        f"- **Email:** {emp.email or '—'} · **SĐT:** {emp.phone or '—'}",
        f"- **Ngày vào làm:** {base._fmt_date(emp.start_date) if emp.start_date else '—'} · **Trạng thái:** {emp.status}",
    ]
    widget = {
        "kind": "analytics",
        "title": f"{emp.full_name} ({emp.code})",
        "subtitle": f"{pos_title} · {dept_name}",
        "metrics": [
            {"label": "Phòng ban", "value": dept_name, "sub": pos_title},
            {"label": "Trạng thái", "value": "Đang làm việc" if emp.status == "active" else (emp.status or "—"), "sub": f"Vào làm {base._fmt_date(emp.start_date) if emp.start_date else '—'}"},
        ],
        "link": {"label": "Xem chi tiết hồ sơ", "to": f"/employees/{emp.id}"},
    }
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 4. Tài sản / Thiết bị công ty (Assets Overview)
# ---------------------------------------------------------------------------

def tool_assets_overview(user, **_args) -> tuple[str, dict | None]:
    base = _helpers()
    role = getattr(user, "role", "employee")
    me = base._employee_of(user)

    if role == "employee":
        if me is None:
            return base._NO_PROFILE_TEXT, None
        assigns = (
            AssetAssignment.query
            .options(joinedload(AssetAssignment.asset))
            .filter(
                AssetAssignment.employee_id == me.id,
                AssetAssignment.returned_at.is_(None),
            )
            .all()
        )
        if not assigns:
            return "Hiện bạn chưa được cấp phát tài sản/thiết bị nào từ công ty.", None
        lines = [f"Bạn hiện đang giữ **{len(assigns)} tài sản/thiết bị**:"]
        rows_tbl = []
        for a in assigns:
            asset = a.asset
            name = asset.name if asset else f"TS#{a.asset_id}"
            code = asset.code if asset else "—"
            cat = asset.category if asset else "—"
            lines.append(f"- **{name}** ({code}) — loại: {cat}")
            asg_d = a.assigned_at.date() if hasattr(a.assigned_at, "date") else a.assigned_at
            rows_tbl.append([code, name, cat, base._fmt_date(asg_d) if asg_d else "—"])
        widget = {
            "kind": "analytics",
            "title": "Tài sản được cấp phát cho bạn",
            "subtitle": f"Đang sử dụng {len(assigns)} thiết bị",
            "table": {
                "columns": ["Mã TS", "Tên thiết bị", "Danh mục", "Ngày cấp"],
                "rows": rows_tbl[:6],
            },
            "link": {"label": "Mở trang Tài sản", "to": "/assets"},
        }
        return "\n".join(lines), widget

    # Admin / HR / Manager
    status_rows = db.session.query(Asset.status, func.count(Asset.id)).group_by(Asset.status).all()
    status_map = dict(status_rows)
    total = sum(status_map.values())
    if total == 0:
        return "Hệ thống chưa có dữ liệu tài sản/thiết bị nào.", None

    assigned_cnt = status_map.get("assigned", 0)
    avail_cnt = status_map.get("available", 0)
    maint_cnt = status_map.get("maintenance", 0) + status_map.get("broken", 0)

    lines = [
        f"**Thống kê tài sản & thiết bị công ty ({total} thiết bị)**",
        f"- **Đang cấp phát:** {assigned_cnt} · **Sẵn sàng trong kho:** {avail_cnt} · **Bảo trì / khác:** {total - assigned_cnt - avail_cnt}",
    ]
    bars = [
        {"label": "Đang cấp phát", "value": str(assigned_cnt), "pct": round(assigned_cnt * 100 / total)},
        {"label": "Sẵn sàng", "value": str(avail_cnt), "pct": round(avail_cnt * 100 / total)},
        {"label": "Bảo trì / khác", "value": str(max(0, total - assigned_cnt - avail_cnt)), "pct": round(max(0, total - assigned_cnt - avail_cnt) * 100 / total)},
    ]
    widget = {
        "kind": "analytics",
        "title": "Thống kê tài sản & thiết bị",
        "subtitle": f"Tổng {total} tài sản quản lý",
        "metrics": [
            {"label": "Tổng tài sản", "value": str(total), "sub": "Toàn bộ danh mục"},
            {"label": "Đang cấp phát", "value": str(assigned_cnt), "sub": f"{round(assigned_cnt * 100 / total)}% đang sử dụng"},
            {"label": "Sẵn sàng cấp", "value": str(avail_cnt), "sub": "Có thể giao ngay"},
            {"label": "Bảo trì / Hỏng", "value": str(maint_cnt), "sub": "Cần kiểm tra"},
        ],
        "barsTitle": "Trạng thái sử dụng tài sản",
        "bars": bars,
        "link": {"label": "Mở quản lý Tài sản", "to": "/assets"},
    }
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 5. Đào tạo & Khóa học (Training Overview)
# ---------------------------------------------------------------------------

def tool_training_overview(user, **_args) -> tuple[str, dict | None]:
    base = _helpers()
    role = getattr(user, "role", "employee")
    me = base._employee_of(user)

    if role == "employee":
        if me is None:
            return base._NO_PROFILE_TEXT, None
        enrolls = (
            CourseEnrollment.query
            .options(joinedload(CourseEnrollment.course))
            .filter_by(employee_id=me.id)
            .all()
        )
        if not enrolls:
            active_courses = Course.query.filter_by(is_active=True).count()
            return f"Bạn chưa đăng ký khóa học nào. Hiện công ty có **{active_courses} khóa đào tạo** đang mở tại trang Đào tạo.", None
        done = sum(1 for e in enrolls if e.status == "completed")
        avg_prog = round(sum(float(e.progress or 0) for e in enrolls) / len(enrolls))
        lines = [
            f"**Khóa học của bạn:** {len(enrolls)} khóa ({done} đã hoàn thành, tiến độ TB {avg_prog}%)",
        ]
        rows_tbl = []
        for e in enrolls[:6]:
            title = e.course.title if e.course else f"Khóa #{e.course_id}"
            status_vi = {"completed": "Hoàn thành", "in_progress": "Đang học", "enrolled": "Đã ghi danh"}.get(e.status, e.status)
            lines.append(f"- {title}: **{int(e.progress or 0)}%** ({status_vi})")
            rows_tbl.append([title, f"{int(e.progress or 0)}%", status_vi])
        widget = {
            "kind": "analytics",
            "title": "Đào tạo & Khóa học của bạn",
            "subtitle": f"Tiến độ trung bình {avg_prog}%",
            "metrics": [
                {"label": "Khóa đã ghi danh", "value": str(len(enrolls)), "sub": f"{done} hoàn thành"},
                {"label": "Tiến độ TB", "value": f"{avg_prog}%", "sub": "Tổng hợp các khóa"},
            ],
            "table": {"columns": ["Khóa học", "Tiến độ", "Trạng thái"], "rows": rows_tbl},
            "link": {"label": "Mở trang Đào tạo", "to": "/training"},
        }
        return "\n".join(lines), widget

    emp_ids, _, scope_label = base._scoped_employee_ids(user)
    eq = CourseEnrollment.query
    if emp_ids is not None:
        eq = eq.filter(CourseEnrollment.employee_id.in_(emp_ids)) if emp_ids else eq.filter(False)
    enrolls = eq.all()
    total_courses = Course.query.filter_by(is_active=True).count()
    total_e = len(enrolls)
    completed = sum(1 for e in enrolls if e.status == "completed")
    in_prog = sum(1 for e in enrolls if e.status == "in_progress")
    rate = round(completed * 100 / total_e) if total_e else 0

    lines = [
        f"**Thống kê đào tạo ({scope_label})**",
        f"- **Khóa học đang mở:** {total_courses} khóa",
        f"- **Lượt ghi danh:** {total_e} lượt · **Hoàn thành:** {completed} ({rate}%) · **Đang học:** {in_prog}",
    ]
    widget = {
        "kind": "analytics",
        "title": f"Thống kê đào tạo ({scope_label})",
        "subtitle": f"{total_courses} khóa học đang hoạt động",
        "metrics": [
            {"label": "Khóa đang mở", "value": str(total_courses), "sub": "Danh mục đào tạo"},
            {"label": "Lượt ghi danh", "value": str(total_e), "sub": f"{in_prog} đang học"},
            {"label": "Đã hoàn thành", "value": str(completed), "sub": f"Tỷ lệ {rate}%"},
            {"label": "Chưa hoàn thành", "value": str(total_e - completed), "sub": "Cần nhắc tiến độ"},
        ],
        "barsTitle": "Tiến độ đào tạo",
        "bars": [
            {"label": "Hoàn thành", "value": str(completed), "pct": rate},
            {"label": "Đang học", "value": str(in_prog), "pct": round(in_prog * 100 / total_e) if total_e else 0},
            {"label": "Mới ghi danh", "value": str(max(0, total_e - completed - in_prog)), "pct": round(max(0, total_e - completed - in_prog) * 100 / total_e) if total_e else 0},
        ],
        "link": {"label": "Mở quản lý Đào tạo", "to": "/training"},
    }
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 6. Hiệu suất & OKR (Performance Overview)
# ---------------------------------------------------------------------------

def tool_performance_overview(user, **_args) -> tuple[str, dict | None]:
    base = _helpers()
    role = getattr(user, "role", "employee")
    me = base._employee_of(user)

    cycle = PerformanceCycle.query.order_by(PerformanceCycle.end_date.desc()).first()
    cycle_name = cycle.name if cycle else "Chưa có kỳ đánh giá"

    if role == "employee":
        if me is None:
            return base._NO_PROFILE_TEXT, None
        objs = Objective.query.filter_by(employee_id=me.id).order_by(Objective.id.desc()).limit(5).all()
        reviews = (
            PerformanceReview.query
            .filter_by(employee_id=me.id)
            .filter(PerformanceReview.score.isnot(None))
            .order_by(PerformanceReview.id.desc())
            .limit(3)
            .all()
        )
        latest_score = f"{reviews[0].score:.1f}/100" if reviews else "Chưa có điểm"
        lines = [
            f"**Hiệu suất & OKR của bạn** (kỳ gần nhất: {cycle_name})",
            f"- **Mục tiêu (OKR):** {len(objs)} mục tiêu · **Điểm đánh giá gần nhất:** {latest_score}",
        ]
        for o in objs:
            lines.append(f"  - {o.title} (trạng thái: {o.status})")
        widget = {
            "kind": "analytics",
            "title": "OKR & Đánh giá của bạn",
            "subtitle": cycle_name,
            "metrics": [
                {"label": "Mục tiêu OKR", "value": str(len(objs)), "sub": "Đang theo dõi"},
                {"label": "Điểm gần nhất", "value": latest_score, "sub": "Thang điểm 100"},
            ],
            "link": {"label": "Mở trang Đánh giá", "to": "/performance"},
        }
        return "\n".join(lines), widget

    emp_ids, _, scope_label = base._scoped_employee_ids(user)
    obj_q = Objective.query
    rev_q = PerformanceReview.query.filter(PerformanceReview.score.isnot(None))
    if cycle:
        obj_q = obj_q.filter_by(cycle_id=cycle.id)
        rev_q = rev_q.filter_by(cycle_id=cycle.id)
    if emp_ids is not None:
        obj_q = obj_q.filter(Objective.employee_id.in_(emp_ids)) if emp_ids else obj_q.filter(False)
        rev_q = rev_q.filter(PerformanceReview.employee_id.in_(emp_ids)) if emp_ids else rev_q.filter(False)
    objs = obj_q.all()
    revs = rev_q.all()
    avg_score = round(sum(float(r.score) for r in revs) / len(revs), 1) if revs else 0.0
    completed_objs = sum(1 for o in objs if o.status == "completed")

    lines = [
        f"**Tổng quan hiệu suất & OKR ({scope_label}) — {cycle_name}**",
        f"- **Tổng OKR:** {len(objs)} mục tiêu ({completed_objs} hoàn thành)",
        f"- **Bài đánh giá đã chấm:** {len(revs)} · **Điểm trung bình:** {avg_score}/100",
    ]
    widget = {
        "kind": "analytics",
        "title": f"Hiệu suất & OKR ({scope_label})",
        "subtitle": cycle_name,
        "metrics": [
            {"label": "Tổng OKR", "value": str(len(objs)), "sub": f"{completed_objs} hoàn thành"},
            {"label": "Điểm TB kỳ", "value": f"{avg_score}/100" if revs else "—", "sub": f"{len(revs)} bài đánh giá"},
        ],
        "link": {"label": "Mở trang KPI & OKR", "to": "/performance"},
    }
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 7. Điểm thưởng cá nhân (mọi role — không bảng xếp hạng người khác)
# ---------------------------------------------------------------------------


def tool_rewards_leaderboard(user, **_args) -> tuple[str, dict | None]:
    """Chỉ trình bày điểm thưởng CỦA CHÍNH người hỏi + số quà đang mở.

    Không hiển thị bảng xếp hạng hay điểm của người khác trong chat.
    (Tên tool giữ nguyên để tương thích định tuyến/widget.)
    """
    base = _helpers()
    from app.blueprints.gamification import services as gam_services

    me = base._employee_of(user)
    my_pts = None
    if me is not None:
        try:
            my_pts = gam_services.my_points(user)
        except Exception:
            my_pts = None
    active_rewards = Reward.query.filter_by(is_active=True).count()

    lines = ["**Điểm thưởng của bạn**"]
    if my_pts is not None:
        lines.append(
            f"- **Điểm của bạn:** hiện có **{my_pts.get('balance', 0)} điểm** "
            f"(tổng tích lũy {my_pts.get('total_earned', 0)} điểm)")
    else:
        lines.append("- Tài khoản của bạn chưa gắn hồ sơ nhân viên nên chưa "
                     "có dữ kiện điểm thưởng cá nhân.")
    lines.append(f"- **Quà đổi thưởng đang mở:** {active_rewards} phần quà")
    lines.append("- Kora không hiển thị bảng xếp hạng hay điểm của người "
                 "khác trong chat; phần trên chỉ là dữ kiện điểm của chính "
                 "bạn và số quà đang mở.")
    metrics = [
        {"label": "Điểm hiện có",
         "value": str(my_pts.get("balance", 0)) if my_pts else "—",
         "sub": f"Tích lũy {my_pts.get('total_earned', 0)}" if my_pts
                else "Chưa gắn hồ sơ"},
        {"label": "Quà đổi thưởng", "value": str(active_rewards),
         "sub": "Đang sẵn sàng đổi"},
    ]
    widget = {
        "kind": "analytics",
        "title": "Điểm thưởng của bạn",
        "subtitle": "Chỉ dữ kiện cá nhân · không bảng xếp hạng người khác",
        "metrics": metrics,
        "link": {"label": "Mở Cửa hàng điểm thưởng", "to": "/rewards"},
    }
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 8. Sinh nhật & Nhân viên mới tháng này (mọi role)
# ---------------------------------------------------------------------------

def tool_birthdays_milestones(user, **_args) -> tuple[str, dict | None]:
    base = _helpers()
    today = base._today()
    emps = (
        Employee.query
        .options(joinedload(Employee.department))
        .filter(Employee.status != Employee.STATUS_RESIGNED)
        .all()
    )
    birthdays = sorted(
        [e for e in emps if e.date_of_birth and e.date_of_birth.month == today.month],
        key=lambda e: e.date_of_birth.day,
    )
    joiners = sorted(
        [e for e in emps if e.start_date and e.start_date.month == today.month and e.start_date.year == today.year],
        key=lambda e: e.start_date,
    )

    lines = [
        f"**Cột mốc tháng {today.month:02d}/{today.year}**",
        f"- **Sinh nhật tháng này:** {len(birthdays)} đồng nghiệp",
    ]
    for e in birthdays[:8]:
        dept = f" ({e.department.name})" if e.department else ""
        lines.append(f"  - {e.date_of_birth.day:02d}/{today.month:02d}: {e.full_name}{dept}")
    lines.append(f"- **Nhân viên mới gia nhập tháng này:** {len(joiners)} người")
    for e in joiners[:5]:
        lines.append(f"  - {base._fmt_date(e.start_date)}: {e.full_name}")

    rows_tbl = [
        [
            f"{e.date_of_birth.day:02d}/{today.month:02d}",
            e.full_name,
            e.department.name if e.department else "—",
            "Sinh nhật",
        ]
        for e in birthdays[:6]
    ]
    widget = {
        "kind": "analytics",
        "title": f"Cột mốc tháng {today.month:02d}/{today.year}",
        "subtitle": f"{len(birthdays)} sinh nhật · {len(joiners)} nhân sự mới",
        "metrics": [
            {"label": "Sinh nhật tháng", "value": str(len(birthdays)), "sub": f"Tháng {today.month}/{today.year}"},
            {"label": "Nhân viên mới", "value": str(len(joiners)), "sub": "Gia nhập trong tháng"},
        ],
        "tableTitle": "Danh sách sinh nhật" if rows_tbl else None,
        "table": {"columns": ["Ngày", "Nhân viên", "Phòng ban", "Sự kiện"], "rows": rows_tbl} if rows_tbl else None,
        "link": {"label": "Xem Sơ đồ tổ chức", "to": "/org-chart"},
    }
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 9. Lịch ca làm việc của tôi (My Shift Schedule)
# ---------------------------------------------------------------------------

def tool_my_schedule(user, **_args) -> tuple[str, dict | None]:
    base = _helpers()
    me = base._employee_of(user)
    if me is None:
        return base._NO_PROFILE_TEXT, None
    today = base._today()
    week_start = today - timedelta(days=today.weekday())
    week_end = week_start + timedelta(days=6)
    assigns = (
        ShiftAssignment.query
        .options(joinedload(ShiftAssignment.shift))
        .filter(
            ShiftAssignment.employee_id == me.id,
            ShiftAssignment.work_date >= week_start,
            ShiftAssignment.work_date <= week_end,
        )
        .order_by(ShiftAssignment.work_date.asc())
        .all()
    )
    if not assigns:
        return (
            f"Tuần này ({base._fmt_date(week_start)} – {base._fmt_date(week_end)}) "
            "bạn chưa được phân ca riêng — áp dụng giờ hành chính mặc định của công ty.",
            None,
        )
    lines = [f"**Lịch ca của bạn tuần {base._fmt_date(week_start)} – {base._fmt_date(week_end)}:**"]
    rows_tbl = []
    for a in assigns:
        sh = a.shift
        sh_name = sh.name if sh else f"Ca #{a.shift_id}"
        time_range = f"{sh.start_time.strftime('%H:%M')}–{sh.end_time.strftime('%H:%M')}" if sh and sh.start_time and sh.end_time else "—"
        lines.append(f"- {base._fmt_date(a.work_date)}: **{sh_name}** ({time_range})")
        rows_tbl.append([base._fmt_date(a.work_date), sh_name, time_range])
    widget = {
        "kind": "analytics",
        "title": "Lịch ca làm việc tuần này",
        "subtitle": f"{base._fmt_date(week_start)} – {base._fmt_date(week_end)}",
        "table": {"columns": ["Ngày", "Ca làm", "Khung giờ"], "rows": rows_tbl},
        "link": {"label": "Mở trang Ca làm việc", "to": "/shifts"},
    }
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 10. Trợ giúp năng lực Kora AI theo đúng role (Capabilities Directory)
# ---------------------------------------------------------------------------

def tool_agent_capabilities(user, **_args) -> tuple[str, dict | None]:
    role = getattr(user, "role", "employee")
    common_read = [
        "**Tra cứu cá nhân:** số phép còn lại, phiếu lương, chấm công tháng, lịch ca tuần, tài sản đang giữ, khóa học, OKR, điểm thưởng của mình, ngày lễ, sinh nhật tháng, kỷ luật của mình, tài liệu hồ sơ, kỹ năng, thông báo chưa đọc, kudos gần đây.",
        "**Agent doanh nghiệp (52 công cụ):** cứ hỏi tự nhiên — thống kê phân phối/xu hướng/tỷ trọng, xuất Excel/Word/PDF/CSV, sơ đồ tổ chức, khoảng trống kỹ năng, dữ kiện kế nhiệm nội bộ, dự báo biến động, chi phí lương theo phòng, sức khoẻ tổ chức, sự kiện sắp tới, khảo sát gắn kết, hồ sơ ứng viên, kỷ luật, onboarding/offboarding, phỏng vấn, đổi ca, offer... Kora tự gọi đúng công cụ tra dữ liệu thật theo quyền của bạn, ngân sách tool theo độ phức tạp câu hỏi, không gọi trùng.",
        "**Hỏi quy chế (RAG):** tra cứu tài liệu nội bộ kèm trích dẫn nguyên văn.",
    ]
    common_actions = [
        "**Thực thi 2 bước (có thẻ xác nhận):** Chấm công vào/ra (`check-in` / `check-out`), tạo đơn xin nghỉ phép, tạo đơn tăng ca, xin đổi ca, giải trình chấm công, xin giấy xác nhận công tác/lương, tặng kudos cho đồng nghiệp.",
    ]
    extra = []
    if role == "manager":
        extra.append("**Quyền Trưởng phòng:** thống kê nhân sự & chấm công phòng ban, phân tích rủi ro nghỉ việc của team, hợp đồng sắp hết hạn trong phòng, tra cứu hồ sơ nhân viên team, duyệt/từ chối đơn nghỉ của team ngay trong chat.")
    elif role in ("hr", "admin"):
        extra.append("**Quyền HR / Admin:** thống kê toàn công ty, phễu tuyển dụng, phân tích rủi ro nghỉ việc toàn công ty, hợp đồng sắp hết hạn, tài sản & đào tạo, tra cứu hồ sơ bất kỳ nhân viên/phòng ban, duyệt đơn nghỉ cấp HR, đăng thông báo công ty, tạo báo cáo điều hành tuần/tháng.")

    lines = [
        "**Kora AI có thể hỗ trợ bạn những việc sau:**",
        *(f"- {x}" for x in common_read),
        *(f"- {x}" for x in common_actions),
        *(f"- {x}" for x in extra),
        "\nMẹo: bấm nút **Năng lực** ngay cạnh ô nhập liệu để chọn nhanh lệnh theo vai trò của bạn.",
    ]
    return "\n".join(lines), None


# ---------------------------------------------------------------------------
# Widget bổ sung cho tool có sẵn (Payslip summary & Leave balance)
# ---------------------------------------------------------------------------

def build_payslip_widget(user, month=None, year=None) -> dict | None:
    base = _helpers()
    role = getattr(user, "role", "employee")
    if role not in ("admin", "hr", "manager"):
        return None
    today = base._today()
    m = int(month) if month else today.month
    y = int(year) if year else today.year
    period = PayrollPeriod.query.filter_by(month=m, year=y).first()
    if period is None:
        return None
    q = PayrollItem.query.options(selectinload(PayrollItem.employee)).filter_by(period_id=period.id)
    if role == "manager":
        emp_ids, _, _ = base._scoped_employee_ids(user)
        me = base._employee_of(user)
        ids = set(emp_ids or [])
        if me:
            ids.add(me.id)
        q = q.filter(PayrollItem.employee_id.in_(sorted(ids) or [-1]))
    items = q.order_by(PayrollItem.total_salary.desc()).all()
    if not items:
        return None
    total_salary = sum(int(it.total_salary or 0) for it in items)
    avg_salary = round(total_salary / len(items))
    rows_tbl = [
        [
            it.employee.code if it.employee else "—",
            it.employee.full_name if it.employee else f"NV#{it.employee_id}",
            f"{base._fmt_days(it.workdays_paid)} công",
            base._fmt_money(it.total_salary),
        ]
        for it in items[:5]
    ]
    return {
        "kind": "analytics",
        "title": f"Tổng hợp bảng lương T{m:02d}/{y}",
        "subtitle": "Đã chốt" if period.status == PayrollPeriod.STATUS_LOCKED else "Tạm tính — chưa chốt",
        "metrics": [
            {"label": "Tổng thực lĩnh", "value": base._fmt_money(total_salary), "sub": f"{len(items)} nhân sự"},
            {"label": "Bình quân / người", "value": base._fmt_money(avg_salary), "sub": f"Kỳ T{m:02d}/{y}"},
        ],
        "tableTitle": "Top 5 thực lĩnh kỳ này",
        "table": {"columns": ["Mã NV", "Nhân viên", "Công", "Thực lĩnh"], "rows": rows_tbl},
        "link": {"label": "Mở trang Bảng lương", "to": "/payroll"},
        "export": {"dataset": "payroll", "defaultFormat": "excel", "month": m, "year": y},
    }


def build_leave_balance_widget(user) -> dict | None:
    base = _helpers()
    me = base._employee_of(user)
    if me is None:
        return None
    from app.blueprints.leave import services as leave_services

    balances = leave_services.get_my_balances(me)
    if not balances:
        return None
    bars = []
    for lt, bal in balances:
        total = float(bal.total_days or 0)
        used = float(bal.used_days or 0)
        rem = max(0.0, total - used)
        pct = round(rem * 100 / total) if total > 0 else 0
        bars.append({"label": lt.name, "value": f"Còn {base._fmt_days(rem)}/{base._fmt_days(total)} ngày", "pct": pct})
    return {
        "kind": "analytics",
        "title": f"Số dư phép năm {base._today().year}",
        "subtitle": me.full_name,
        "barsTitle": "Quỹ phép còn lại",
        "bars": bars,
        "link": {"label": "Mở trang Nghỉ phép", "to": "/leave"},
    }


def tool_export_file(user, question="", dataset=None, fmt=None, month=None, year=None, **_args) -> tuple[str, dict | None]:
    """Xuất file báo cáo bất kỳ (Excel/CSV/Word/PDF/JSON) theo đúng phân quyền RBAC."""
    from app.blueprints.chat import exports
    from app.errors import ApiError

    from app.blueprints.auth.permissions import has_permission
    if not has_permission(user, "ai.export_files"):
        return ("Tài khoản của bạn chưa được cấp quyền xuất file "
                "(ai.export_files). Bạn liên hệ Admin/HR để xin cấp quyền nhé."), None
    ds = (dataset or "employees").strip().lower()
    f = (fmt or "excel").strip().lower()
    fmt_labels = {
        "excel": "Excel (.xlsx)",
        "csv": "CSV (UTF-8)",
        "word": "Word (.docx)",
        "pdf": "PDF (A4)",
        "html": "PDF / In A4",
        "json": "JSON",
    }
    try:
        data = exports.build_dataset(user, ds, month=month, year=year)
    except ApiError as exc:
        return exc.message, None

    total_rows = len(data["rows"])
    preview_rows = data["rows"][:8]
    lines = [
        f"**Đã chuẩn bị file xuất: {data['title']}**",
        f"- **Định dạng ưu tiên:** {fmt_labels.get(f, 'Excel (.xlsx)')} (có thể đổi sang Excel, CSV, Word, In/PDF hoặc JSON ngay bên dưới)",
        f"- **Số bản ghi trích xuất:** {total_rows} dòng dữ liệu thật từ hệ thống theo đúng quyền hạn của bạn.",
    ]
    for ins in data.get("insights", [])[:2]:
        lines.append(f"- {ins}")

    widget = {
        "kind": "analytics",
        "title": data["title"],
        "subtitle": f"{data['subtitle']} · {total_rows} bản ghi sẵn sàng tải",
        "metrics": [
            {"label": k["label"], "value": k["value"], "sub": ""}
            for k in data.get("kpis", [])[:4]
        ],
        "insights": data.get("insights", []),
        "tableTitle": f"Xem trước dữ liệu ({len(preview_rows)}/{total_rows} dòng đầu)" if preview_rows else None,
        "table": {
            "columns": data["columns"][:6],
            "rows": [r[:6] for r in preview_rows],
        } if preview_rows else None,
        "export": {
            "dataset": data["dataset"],
            "defaultFormat": "pdf" if f in ("pdf", "html") else f,
            "month": month,
            "year": year,
            "rowCount": total_rows,
        },
    }
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# So sánh 2 phòng ban + lịch sử nghỉ của 1 nhân viên (truy xuất sâu)
# ---------------------------------------------------------------------------

def _dept_stats(dept, since):
    emps = Employee.query.filter(
        Employee.department_id == dept.id,
        Employee.status != Employee.STATUS_RESIGNED).all()
    ids = [e.id for e in emps]
    late = leave_days = pending = 0
    if ids:
        late = Attendance.query.filter(
            Attendance.employee_id.in_(ids),
            Attendance.work_date >= since,
            Attendance.status == Attendance.STATUS_LATE).count()
        reqs = LeaveRequest.query.filter(
            LeaveRequest.employee_id.in_(ids),
            LeaveRequest.from_date >= since).all()
        leave_days = sum(r.days_count or 0 for r in reqs
                         if r.status == LeaveRequest.STATUS_APPROVED)
        pending = sum(1 for r in reqs if r.status == LeaveRequest.STATUS_PENDING)
    return {"headcount": len(emps), "late60": late,
            "leave_days60": leave_days, "pending": pending}


def tool_department_compare(user, question: str = "",
                            department_a: str = "", department_b: str = "",
                            **_args) -> tuple[str, dict | None]:
    """So sánh 2 phòng ban được nhắc tên: sĩ số, đi muộn, phép, đơn chờ (60 ngày)."""
    base = _helpers()
    role = getattr(user, "role", "employee")
    if role not in ("admin", "hr", "manager"):
        return ("So sánh phòng ban chỉ dành cho Trưởng phòng, HR và Quản trị viên.", None)
    folded = base._fold(f"{question} {department_a} {department_b}")
    named = [d for d in Department.query.all()
             if d.name and base._fold(d.name) in folded]
    if len(named) < 2:
        return ("Bạn nêu rõ tên 2 phòng ban cần so sánh nhé "
                "(vd: 'So sánh phòng Kỹ thuật và Kinh doanh').", None)
    # Manager chỉ so sánh phòng mình quản lý.
    if role == "manager":
        _, dept_ids, _ = base._scoped_employee_ids(user)
        named = [d for d in named if dept_ids and d.id in dept_ids]
        if len(named) < 2:
            return ("Bạn chỉ so sánh được các phòng ban mình quản lý.", None)
    since = date.today() - timedelta(days=60)
    a, b = named[0], named[1]
    sa, sb = _dept_stats(a, since), _dept_stats(b, since)
    rows = [
        ["Sĩ số", sa["headcount"], sb["headcount"]],
        ["Lượt đi muộn 60 ngày", sa["late60"], sb["late60"]],
        ["Ngày phép đã duyệt 60 ngày", sa["leave_days60"], sb["leave_days60"]],
        ["Đơn phép đang chờ", sa["pending"], sb["pending"]],
    ]
    text = (f"**So sánh {a.name} vs {b.name} (60 ngày gần nhất)**\n"
            f"- Sĩ số: {a.name} {sa['headcount']} · {b.name} {sb['headcount']}\n"
            f"- Đi muộn: {sa['late60']} vs {sb['late60']} lượt · "
            f"Phép đã duyệt: {sa['leave_days60']} vs {sb['leave_days60']} ngày · "
            f"Đơn chờ: {sa['pending']} vs {sb['pending']}")
    widget = {"kind": "analytics", "title": f"{a.name} vs {b.name}",
              "subtitle": "60 ngày gần nhất",
              "table": {"columns": ["Chỉ số", a.name, b.name], "rows": rows}}
    return text, widget


def tool_employee_leave_history(user, question: str = "", query: str = "",
                                **_args) -> tuple[str, dict | None]:
    """Lịch sử đơn nghỉ của 1 nhân viên (tên/mã trong câu hỏi), ép RBAC."""
    base = _helpers()
    role = getattr(user, "role", "employee")
    me = base._employee_of(user)
    if query:
        question = f"{question} {query}".strip()
    folded = base._fold(question)
    q_low = (question or "").lower()
    if role == "employee":
        pool = [me] if me else []
    else:
        emp_ids, _, _ = base._scoped_employee_ids(user)
        q = Employee.query
        if emp_ids is not None:
            ids = set(emp_ids) | ({me.id} if me else set())
            q = q.filter(Employee.id.in_(sorted(ids) or [-1]))
        pool = q.all()
    target = None
    for emp in pool:
        if emp is None:
            continue
        _code = (emp.code or "").strip().lower()
        _name = base._fold(emp.full_name or "")
        if ((_code and _code in q_low) or (_name and _name in folded)):
            target = emp
            break
    if target is None and role == "employee":
        # Nhắc tên/mã đồng nghiệp -> chặn rõ, không thay bằng dữ liệu mình.
        for emp in Employee.query.all():
            if me is not None and emp.id == me.id:
                continue
            code = (emp.code or "").strip().lower()
            if (code and code in q_low) or \
                    (emp.full_name and base._fold(emp.full_name) in folded):
                return ("Lịch sử nghỉ của đồng nghiệp ngoài phạm vi của "
                        "bạn nên mình không cung cấp được; bạn chỉ xem "
                        "được lịch sử nghỉ của chính mình.", None)
        target = me
    if target is None:
        return ("Mình chưa tìm thấy nhân viên khớp trong phạm vi của bạn. "
                "Nêu rõ họ tên đầy đủ hoặc mã NV nhé.", None)
    reqs = (LeaveRequest.query.filter_by(employee_id=target.id)
            .order_by(LeaveRequest.from_date.desc()).limit(10).all())
    if not reqs:
        return f"**{target.full_name} ({target.code})** chưa có đơn nghỉ nào trong hệ thống.", None
    lines = [f"**Lịch sử nghỉ — {target.full_name} ({target.code})** "
             f"({len(reqs)} đơn gần nhất):"]
    for r in reqs:
        ltype = r.leave_type.name if r.leave_type else "Nghỉ"
        lines.append(f"- {base._fmt_date(r.from_date)} → {base._fmt_date(r.to_date)} · "
                     f"{ltype} · {r.days_count} ngày · {r.status}")
    approved = sum(r.days_count or 0 for r in reqs
                   if r.status == LeaveRequest.STATUS_APPROVED)
    lines.append(f"Tổng ngày đã duyệt trong các đơn trên: **{approved} ngày**.")
    return "\n".join(lines), None




def tool_top_performers(user, question: str = "", limit: int = 10,
                        department: str | None = None, **_args) -> tuple[str, dict | None]:
    """Trình bày dữ kiện hiệu suất gốc theo phạm vi RBAC, sắp xếp theo
    họ tên (trung tính). Không điểm tổng hợp/xếp hạng/đề xuất cho từng
    người — quản lý/HR tự đánh giá và quyết định. (Tên tool giữ nguyên.)"""
    base = _helpers()
    role = getattr(user, "role", "employee")
    me = base._employee_of(user)
    if role == "employee":
        if me is None:
            return base._NO_PROFILE_TEXT, None
        emp_ids, scope_label = [me.id], "cá nhân bạn"
    else:
        emp_ids, _, scope_label = base._scoped_employee_ids(user)
    emp_q = Employee.query.options(joinedload(Employee.department)).filter(
        Employee.status != Employee.STATUS_RESIGNED)
    if emp_ids is not None:
        ids = set(emp_ids) | ({me.id} if me else set())
        emp_q = emp_q.filter(Employee.id.in_(sorted(ids) or [-1]))
    employees = emp_q.all()
    if department:
        dept_folded = base._fold(department.strip())
        employees = [e for e in employees
                     if e.department
                     and dept_folded in base._fold(e.department.name)]
    if not employees:
        return "Chưa có nhân viên nào trong phạm vi của bạn để trình bày dữ kiện hiệu suất.", None
    ids = [e.id for e in employees]
    since = date.today() - timedelta(days=60)

    # Điểm review: ưu tiên kỳ gần nhất có điểm, thiếu thì lấy mọi kỳ.
    revs = (PerformanceReview.query
            .filter(PerformanceReview.employee_id.in_(ids),
                    PerformanceReview.score.isnot(None))
            .order_by(PerformanceReview.cycle_id.desc()).all())
    review_score: dict[int, float] = {}
    if revs:
        latest_cycle = revs[0].cycle_id
        by_emp: dict[int, list[float]] = {}
        for r in revs:
            if r.cycle_id == latest_cycle:
                by_emp.setdefault(r.employee_id, []).append(float(r.score))
        review_score = {eid: sum(v) / len(v) for eid, v in by_emp.items()}

    # Tiến độ OKR từ KeyResult (current/target, chặn trần 100%).
    okr_progress: dict[int, float] = {}
    objs = (Objective.query.options(joinedload(Objective.key_results))
            .filter(Objective.employee_id.in_(ids)).all())
    by_emp_obj: dict[int, list[float]] = {}
    for o in objs:
        ratios = []
        for kr in o.key_results:
            target = float(kr.target_value or 0)
            if target > 0:
                ratios.append(min(1.0, float(kr.current_value or 0) / target))
        if ratios:
            by_emp_obj.setdefault(o.employee_id, []).append(
                sum(ratios) / len(ratios))
        elif o.status == Objective.STATUS_COMPLETED:
            by_emp_obj.setdefault(o.employee_id, []).append(1.0)
    okr_progress = {eid: sum(v) / len(v) * 100 for eid, v in by_emp_obj.items()}

    kudos: dict[int, int] = {}
    for eid, cnt in (db.session.query(Kudo.to_employee_id, func.count(Kudo.id))
                     .filter(Kudo.to_employee_id.in_(ids),
                             Kudo.created_at >= since)
                     .group_by(Kudo.to_employee_id).all()):
        kudos[eid] = cnt
    late: dict[int, int] = {}
    for eid, cnt in (db.session.query(Attendance.employee_id, func.count(Attendance.id))
                     .filter(Attendance.employee_id.in_(ids),
                             Attendance.work_date >= since,
                             Attendance.status == Attendance.STATUS_LATE)
                     .group_by(Attendance.employee_id).all()):
        late[eid] = cnt

    has_reviews = bool(review_score)
    # Thứ tự trung tính theo họ tên — không sắp theo bất kỳ điểm nào.
    employees.sort(key=lambda e: (e.full_name or "").casefold())
    shown = employees[:max(1, min(int(limit or 10), 50))]
    no_review = sum(1 for e in employees if review_score.get(e.id) is None)
    no_okr = sum(1 for e in employees if okr_progress.get(e.id) is None)

    lines = [f"**Dữ kiện hiệu suất nhân sự ({scope_label})** — sắp xếp theo "
             f"họ tên (thứ tự trung tính), hiển thị {len(shown)}/{len(employees)} người:"]
    lines.append(
        "- **Dữ kiện gốc:** điểm review kỳ gần nhất có điểm (nếu có), tiến độ "
        "OKR ghi nhận, kudos 60 ngày, lượt đi muộn 60 ngày. Kora không tính "
        "điểm tổng hợp, không xếp hạng và không đề xuất ghi nhận/giao việc; "
        "quản lý/HR tự đánh giá bối cảnh và quyết định.")
    if not has_reviews:
        lines.append("- Kỳ hiện tại chưa có điểm đánh giá cho phạm vi này "
                     "(chưa có điểm đánh giá) — các cột còn lại là dữ kiện "
                     "gốc, không phải điểm thay thế để xếp hạng.")
    else:
        lines.append(f"- **Thiếu dữ liệu:** {no_review}/{len(employees)} người "
                     f"chưa có điểm đánh giá kỳ gần nhất; "
                     f"{no_okr}/{len(employees)} người chưa có OKR đo được.")
    rows = []
    for e in shown:
        rev = review_score.get(e.id)
        okr = okr_progress.get(e.id)
        kd, lt = kudos.get(e.id, 0), late.get(e.id, 0)
        dept = e.department.name if e.department else "Chưa phân bổ"
        detail = [
            f"review {rev:.0f}/100" if rev is not None
            else "review: chưa có điểm đánh giá",
            f"OKR {okr:.0f}%" if okr is not None else "OKR: chưa có dữ liệu",
            f"{kd} kudos/60 ngày",
            f"đi muộn {lt} lần/60 ngày",
        ]
        lines.append(f"- **{e.full_name}** ({dept}) — " + " · ".join(detail))
        rows.append([e.full_name, dept,
                     f"{rev:.0f}" if rev is not None else "chưa có",
                     f"{okr:.0f}%" if okr is not None else "chưa có",
                     kd, lt])
    widget = {"kind": "analytics", "title": "Dữ kiện hiệu suất nhân sự",
              "subtitle": "Sắp xếp theo họ tên · không xếp hạng",
              "table": {"columns": ["Họ tên", "Phòng ban", "Điểm review",
                                    "OKR", "Kudos 60 ngày", "Đi muộn 60 ngày"],
                        "rows": rows},
              "link": {"label": "Mở trang KPI & OKR", "to": "/performance"}}
    return "\n".join(lines), widget


EXTRA_RICH_TOOLS = {
    "attrition_risk": tool_attrition_risk,
    "expiring_contracts": tool_expiring_contracts,
    "employee_lookup": tool_employee_lookup,
    "assets_overview": tool_assets_overview,
    "training_overview": tool_training_overview,
    "performance_overview": tool_performance_overview,
    "rewards_leaderboard": tool_rewards_leaderboard,
    "birthdays_milestones": tool_birthdays_milestones,
    "my_schedule": tool_my_schedule,
    "agent_capabilities": tool_agent_capabilities,
    "export_file": tool_export_file,
    "department_compare": tool_department_compare,
    "employee_leave_history": tool_employee_leave_history,
    "top_performers": tool_top_performers,
}
