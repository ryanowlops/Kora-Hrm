"""Xuất file báo cáo đa định dạng (Excel .xlsx, CSV UTF-8 BOM, Word .docx, PDF thật, HTML xem trước, JSON)
cho Kora AI — ép phạm vi RBAC tuyệt đối theo vai trò người dùng, không cần thư viện ngoài.
"""
from __future__ import annotations

import csv
import io
import json
from datetime import date, datetime
from html import escape

from sqlalchemy import func
from sqlalchemy.orm import joinedload, selectinload

from app.errors import ApiError
from app.extensions import db
from app.models import (
    Asset,
    AssetAssignment,
    Attendance,
    Candidate,
    Contract,
    Course,
    CourseEnrollment,
    Department,
    Employee,
    JobPosting,
    LeaveRequest,
    PayrollItem,
    PayrollPeriod,
)

SUPPORTED_FORMATS = {"excel", "csv", "word", "html", "pdf", "json"}

DATASET_LABELS = {
    "employees": "Danh sách nhân sự",
    "executive": "Báo cáo tổng hợp nhân sự",
    "attendance": "Báo cáo chấm công",
    "payroll": "Bảng lương",
    "leave": "Danh sách đơn nghỉ phép",
    "contracts": "Danh sách hợp đồng lao động",
    "recruitment": "Báo cáo tuyển dụng",
    "attrition": "Phân tích rủi ro nghỉ việc",
    "assets": "Danh sách tài sản & thiết bị",
    "training": "Báo cáo đào tạo",
}


def _fmt_date(d) -> str:
    if not d:
        return "—"
    if isinstance(d, (date, datetime)):
        return d.strftime("%d/%m/%Y")
    return str(d)[:10]


def _fmt_money(v) -> str:
    try:
        return f"{int(round(float(v or 0))):,} đ".replace(",", ".")
    except Exception:
        return str(v or "0")


def _scope_employees(user):
    """Trả (emp_ids_or_None, dept_ids_or_None, scope_label)."""
    from app.blueprints.chat import tools as base
    return base._scoped_employee_ids(user)


def _emp_of(user):
    eid = getattr(user, "employee_id", None)
    return db.session.get(Employee, eid) if eid else None


def build_dataset(user, dataset: str, month: int | None = None, year: int | None = None) -> dict:
    """Truy vấn DB theo đúng RBAC và trả về cấu trúc báo cáo chuẩn để xuất ra mọi định dạng."""
    ds = (dataset or "employees").strip().lower()
    if ds not in DATASET_LABELS:
        raise ApiError(
            400,
            "VALIDATION_ERROR",
            f"Không hỗ trợ tập dữ liệu '{ds}'. Các tập hợp lệ: {', '.join(sorted(DATASET_LABELS))}.",
        )

    role = getattr(user, "role", "employee")
    today = date.today()
    y = int(year) if year else today.year
    m = int(month) if month else today.month
    emp_ids, dept_ids, scope_label = _scope_employees(user)

    # ---- 1. EMPLOYEES / EXECUTIVE ----
    if ds in ("employees", "executive"):
        q = Employee.query.options(joinedload(Employee.department), joinedload(Employee.position))
        if role == "employee":
            emp = _emp_of(user)
            if emp is None:
                raise ApiError(403, "FORBIDDEN", "Tài khoản chưa gắn hồ sơ nhân viên để xuất dữ liệu.")
            q = q.filter(Employee.id == emp.id)
            scope_label = "cá nhân"
        elif emp_ids is not None:
            q = q.filter(Employee.id.in_(emp_ids)) if emp_ids else q.filter(False)

        emps = q.order_by(Employee.code.asc()).all()
        status_vi = {
            "working": "Đang làm việc",
            "active": "Đang làm việc",
            "probation": "Thử việc",
            "on_leave": "Tạm nghỉ",
            "resigned": "Đã nghỉ việc",
        }
        dept_counts: dict[str, int] = {}
        active_cnt = 0
        prob_cnt = 0
        for e in emps:
            dn = e.department.name if e.department else "Chưa phân phòng"
            dept_counts[dn] = dept_counts.get(dn, 0) + 1
            if e.status in ("working", "active"):
                active_cnt += 1
            elif e.status == "probation":
                prob_cnt += 1

        columns = ["Mã NV", "Họ và tên", "Phòng ban", "Chức vụ", "Email", "Ngày vào làm", "Trạng thái"]
        rows = [
            [
                e.code or "—",
                e.full_name or "—",
                e.department.name if e.department else "—",
                (
                    getattr(e.position, "title", None)
                    or getattr(e.position, "name", None)
                    or "Chuyên viên"
                ) if getattr(e, "position", None) else "Chuyên viên",
                e.email or "—",
                _fmt_date(getattr(e, "start_date", None) or getattr(e, "hire_date", None)),
                status_vi.get(e.status, e.status or "—"),
            ]
            for e in emps
        ]
        top_dept = max(dept_counts.items(), key=lambda x: x[1]) if dept_counts else ("—", 0)
        return {
            "dataset": ds,
            "title": f"{DATASET_LABELS[ds]} ({scope_label})",
            "subtitle": f"Xuất trực tiếp từ Kora DB · Ngày {_fmt_date(today)}",
            "filename_base": f"kora_{ds}_{today.strftime('%Y%m%d')}",
            "kpis": [
                {"label": "Tổng nhân sự", "value": str(len(emps))},
                {"label": "Đang làm việc", "value": str(active_cnt)},
                {"label": "Thử việc", "value": str(prob_cnt)},
                {"label": "Phòng ban", "value": str(len(dept_counts))},
            ],
            "columns": columns,
            "rows": rows,
            "insights": [
                f"Phòng ban đông nhất: {top_dept[0]} ({top_dept[1]} nhân sự, chiếm {round(top_dept[1] * 100 / len(emps)) if emps else 0}%).",
                f"Nhân sự đang làm việc: {active_cnt}/{len(emps)} ({round(active_cnt * 100 / len(emps)) if emps else 0}%) · Thử việc: {prob_cnt}.",
            ],
        }

    # ---- 2. ATTENDANCE ----
    if ds == "attendance":
        start = date(y, m, 1)
        end = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
        q = (
            Attendance.query.options(joinedload(Attendance.employee).joinedload(Employee.department))
            .filter(Attendance.work_date >= start, Attendance.work_date < end)
        )
        if role == "employee":
            emp = _emp_of(user)
            if emp is None:
                raise ApiError(403, "FORBIDDEN", "Tài khoản chưa gắn hồ sơ nhân viên.")
            q = q.filter(Attendance.employee_id == emp.id)
            scope_label = "cá nhân"
        elif emp_ids is not None:
            q = q.filter(Attendance.employee_id.in_(emp_ids)) if emp_ids else q.filter(False)

        records = q.order_by(Attendance.work_date.desc(), Attendance.id.desc()).limit(500).all()
        st_vi = {"present": "Đúng giờ", "late": "Đi muộn", "absent": "Vắng", "on_leave": "Nghỉ phép"}
        present = sum(1 for r in records if r.status == "present")
        late = sum(1 for r in records if r.status == "late")
        columns = ["Ngày", "Mã NV", "Nhân viên", "Phòng ban", "Giờ vào", "Giờ ra", "Trạng thái"]
        rows = [
            [
                _fmt_date(r.work_date),
                r.employee.code if r.employee else "—",
                r.employee.full_name if r.employee else "—",
                r.employee.department.name if (r.employee and r.employee.department) else "—",
                r.check_in_at.strftime("%H:%M") if getattr(r, "check_in_at", None) else "—",
                r.check_out_at.strftime("%H:%M") if getattr(r, "check_out_at", None) else "—",
                st_vi.get(r.status, r.status or "—"),
            ]
            for r in records
        ]
        rate = round(present * 100 / (present + late), 1) if (present + late) else 0.0
        return {
            "dataset": ds,
            "title": f"Báo cáo chấm công Tháng {m:02d}/{y} ({scope_label})",
            "subtitle": f"Xuất trực tiếp từ Kora DB · Ngày {_fmt_date(today)}",
            "filename_base": f"kora_cham_cong_{y}_{m:02d}",
            "kpis": [
                {"label": "Tổng lượt chấm công", "value": str(len(records))},
                {"label": "Đúng giờ", "value": str(present)},
                {"label": "Đi muộn", "value": str(late)},
                {"label": "Tỷ lệ đúng giờ", "value": f"{rate}%"},
            ],
            "columns": columns,
            "rows": rows,
            "insights": [
                f"Tỷ lệ đi làm đúng giờ đạt {rate}% trong tháng {m:02d}/{y}.",
                f"Ghi nhận {late} lượt đi muộn trên tổng số {len(records)} lượt chấm công.",
            ],
        }

    # ---- 3. PAYROLL ----
    if ds == "payroll":
        period = PayrollPeriod.query.filter_by(month=m, year=y).first()
        if period is None:
            period = PayrollPeriod.query.order_by(PayrollPeriod.year.desc(), PayrollPeriod.month.desc()).first()
        if period is None:
            raise ApiError(404, "NOT_FOUND", "Hệ thống chưa có kỳ lương nào để xuất.")
        q = (
            PayrollItem.query.options(selectinload(PayrollItem.employee).joinedload(Employee.department))
            .filter_by(period_id=period.id)
        )
        if role in ("employee", "manager"):
            # Khớp module Payroll: manager không xem lương nhóm, chỉ phiếu mình.
            emp = _emp_of(user)
            if emp is None:
                raise ApiError(403, "FORBIDDEN", "Tài khoản chưa gắn hồ sơ nhân viên.")
            q = q.filter(PayrollItem.employee_id == emp.id)
            scope_label = "cá nhân"
        elif emp_ids is not None:
            q = q.filter(PayrollItem.employee_id.in_(emp_ids)) if emp_ids else q.filter(False)

        items = q.order_by(PayrollItem.total_salary.desc()).all()
        total_net = sum(int(it.total_salary or 0) for it in items)
        avg_net = round(total_net / len(items)) if items else 0
        columns = ["Mã NV", "Họ và tên", "Phòng ban", "Ngày công", "Lương cơ bản", "Khấu trừ BH", "Thực lĩnh"]
        rows = [
            [
                it.employee.code if it.employee else "—",
                it.employee.full_name if it.employee else "—",
                it.employee.department.name if (it.employee and it.employee.department) else "—",
                str(it.workdays_paid or 0),
                _fmt_money(it.base_salary),
                _fmt_money(it.insurance_deduction),
                _fmt_money(it.total_salary),
            ]
            for it in items
        ]
        return {
            "dataset": ds,
            "title": f"Bảng lương Tháng {period.month:02d}/{period.year} ({scope_label})",
            "subtitle": f"Trạng thái kỳ: {'Đã chốt' if period.status == PayrollPeriod.STATUS_LOCKED else 'Tạm tính'} · Ngày {_fmt_date(today)}",
            "filename_base": f"kora_bang_luong_{period.year}_{period.month:02d}",
            "kpis": [
                {"label": "Số phiếu lương", "value": str(len(items))},
                {"label": "Tổng quỹ thực lĩnh", "value": _fmt_money(total_net)},
                {"label": "Trung bình / người", "value": _fmt_money(avg_net)},
            ],
            "columns": columns,
            "rows": rows,
            "insights": [
                f"Tổng thực lĩnh kỳ {period.month:02d}/{period.year}: {_fmt_money(total_net)} cho {len(items)} nhân sự.",
            ],
        }

    # ---- 4. LEAVE ----
    if ds == "leave":
        q = LeaveRequest.query.options(
            joinedload(LeaveRequest.employee).joinedload(Employee.department),
            joinedload(LeaveRequest.leave_type),
        )
        if role == "employee":
            emp = _emp_of(user)
            if emp is None:
                raise ApiError(403, "FORBIDDEN", "Tài khoản chưa gắn hồ sơ nhân viên.")
            q = q.filter(LeaveRequest.employee_id == emp.id)
            scope_label = "cá nhân"
        elif emp_ids is not None:
            q = q.filter(LeaveRequest.employee_id.in_(emp_ids)) if emp_ids else q.filter(False)

        reqs = q.order_by(LeaveRequest.created_at.desc()).limit(300).all()
        st_vi = {
            "pending": "Chờ quản lý",
            "manager_approved": "Chờ HR",
            "approved": "Đã duyệt",
            "rejected": "Từ chối",
            "cancelled": "Đã huỷ",
        }
        columns = ["Mã NV", "Nhân viên", "Loại nghỉ", "Từ ngày", "Đến ngày", "Số ngày", "Trạng thái", "Lý do"]
        rows = [
            [
                r.employee.code if r.employee else "—",
                r.employee.full_name if r.employee else "—",
                r.leave_type.name if r.leave_type else "—",
                _fmt_date(r.from_date),
                _fmt_date(r.to_date),
                str(r.days_count or 0),
                st_vi.get(r.status, r.status or "—"),
                (r.reason or "—")[:120],
            ]
            for r in reqs
        ]
        pending_cnt = sum(1 for r in reqs if r.status in ("pending", "manager_approved"))
        approved_cnt = sum(1 for r in reqs if r.status == "approved")
        return {
            "dataset": ds,
            "title": f"Danh sách đơn nghỉ phép ({scope_label})",
            "subtitle": f"Xuất trực tiếp từ Kora DB · Ngày {_fmt_date(today)}",
            "filename_base": f"kora_nghi_phep_{today.strftime('%Y%m%d')}",
            "kpis": [
                {"label": "Tổng số đơn", "value": str(len(reqs))},
                {"label": "Đã duyệt", "value": str(approved_cnt)},
                {"label": "Đang chờ duyệt", "value": str(pending_cnt)},
            ],
            "columns": columns,
            "rows": rows,
            "insights": [
                f"Hiện có {pending_cnt} đơn đang chờ xử lý và {approved_cnt} đơn đã được duyệt.",
            ],
        }

    # ---- 5. CONTRACTS ----
    if ds == "contracts":
        q = Contract.query.options(joinedload(Contract.employee).joinedload(Employee.department))
        if role == "employee":
            emp = _emp_of(user)
            if emp is None:
                raise ApiError(403, "FORBIDDEN", "Tài khoản chưa gắn hồ sơ nhân viên.")
            q = q.filter(Contract.employee_id == emp.id)
            scope_label = "cá nhân"
        elif emp_ids is not None:
            q = q.filter(Contract.employee_id.in_(emp_ids)) if emp_ids else q.filter(False)

        contracts = q.order_by(Contract.end_date.asc().nullslast()).limit(300).all()
        columns = ["Mã NV", "Nhân viên", "Phòng ban", "Loại hợp đồng", "Ngày bắt đầu", "Ngày hết hạn", "Trạng thái"]
        rows = [
            [
                c.employee.code if c.employee else "—",
                c.employee.full_name if c.employee else "—",
                c.employee.department.name if (c.employee and c.employee.department) else "—",
                c.contract_type or "—",
                _fmt_date(c.start_date),
                _fmt_date(c.end_date) if c.end_date else "Không xác định thời hạn",
                c.status or "—",
            ]
            for c in contracts
        ]
        expiring_60 = sum(
            1 for c in contracts
            if c.end_date and 0 <= (c.end_date - today).days <= 60
        )
        return {
            "dataset": ds,
            "title": f"Danh sách hợp đồng lao động ({scope_label})",
            "subtitle": f"Xuất trực tiếp từ Kora DB · Ngày {_fmt_date(today)}",
            "filename_base": f"kora_hop_dong_{today.strftime('%Y%m%d')}",
            "kpis": [
                {"label": "Tổng hợp đồng", "value": str(len(contracts))},
                {"label": "Sắp hết hạn (≤60 ngày)", "value": str(expiring_60)},
            ],
            "columns": columns,
            "rows": rows,
            "insights": [
                f"Có {expiring_60} hợp đồng cần rà soát gia hạn trong 60 ngày tới.",
            ],
        }

    # ---- 6. RECRUITMENT (Manager+) ----
    if ds == "recruitment":
        if role not in ("admin", "hr", "manager"):
            raise ApiError(403, "FORBIDDEN", "Chỉ Quản trị viên, HR và Trưởng phòng mới được xuất báo cáo tuyển dụng.")
        jq = JobPosting.query.options(joinedload(JobPosting.department))
        if dept_ids is not None:
            jq = jq.filter(JobPosting.department_id.in_(dept_ids)) if dept_ids else jq.filter(False)
        jobs = jq.order_by(JobPosting.created_at.desc()).all()
        job_ids = [j.id for j in jobs]
        cand_counts = dict(
            db.session.query(Candidate.job_id, func.count(Candidate.id))
            .filter(Candidate.job_id.in_(job_ids or [-1]))
            .group_by(Candidate.job_id)
            .all()
        )
        columns = ["Vị trí tuyển dụng", "Phòng ban", "Chỉ tiêu", "Số ứng viên", "Trạng thái", "Ngày tạo"]
        rows = [
            [
                j.title or "—",
                j.department.name if j.department else "—",
                str(j.quantity or 0),
                str(cand_counts.get(j.id, 0)),
                "Đang mở" if j.status == JobPosting.STATUS_OPEN else "Đã đóng",
                _fmt_date(j.created_at),
            ]
            for j in jobs
        ]
        open_cnt = sum(1 for j in jobs if j.status == JobPosting.STATUS_OPEN)
        return {
            "dataset": ds,
            "title": f"Báo cáo tuyển dụng ({scope_label})",
            "subtitle": f"Xuất trực tiếp từ Kora DB · Ngày {_fmt_date(today)}",
            "filename_base": f"kora_tuyen_dung_{today.strftime('%Y%m%d')}",
            "kpis": [
                {"label": "Tổng tin tuyển dụng", "value": str(len(jobs))},
                {"label": "Đang mở", "value": str(open_cnt)},
                {"label": "Tổng ứng viên", "value": str(sum(cand_counts.values()))},
            ],
            "columns": columns,
            "rows": rows,
            "insights": [
                f"Đang mở {open_cnt} vị trí tuyển dụng với tổng {sum(cand_counts.values())} hồ sơ ứng viên.",
            ],
        }

    # ---- 7. ATTRITION (Manager+) ----
    if ds == "attrition":
        if role not in ("admin", "hr", "manager"):
            raise ApiError(403, "FORBIDDEN", "Chỉ Quản trị viên, HR và Trưởng phòng mới được xuất phân tích rủi ro nghỉ việc.")
        from app.blueprints.people_ai import services as people_ai_services

        result = people_ai_services.get_attrition_risk(user)
        summary = result.get("summary") or {}
        # Chỉ xuất tổng hợp theo mức/phòng — không tên, không điểm cá nhân
        # (không chấm/xếp hạng nhân sự qua cửa xuất file).
        from collections import Counter
        by_dept_level = Counter()
        for it in result.get("items") or []:
            dept = (it.get("employee") or {}).get("department_name") or "Chưa phân phòng"
            by_dept_level[(dept, it.get("level") or "low")] += 1
        lvl_vi = {"high": "Cao", "medium": "Trung bình", "low": "Thấp"}
        columns = ["Phòng ban", "Mức độ tổng hợp", "Số nhân sự"]
        rows = [[dept, lvl_vi.get(level, level), str(count)]
                for (dept, level), count in sorted(by_dept_level.items())
                if count >= 5 or level == "low"]
        hidden = sum(c for (_, _), c in by_dept_level.items()) - \
            sum(int(r[2]) for r in rows)
        if hidden:
            rows.append(["Nhóm nhỏ đã gộp (ẩn để tránh lộ cá nhân)",
                         "Tổng hợp", str(hidden)])
        return {
            "dataset": ds,
            "title": f"Phân tích rủi ro nghỉ việc tổng hợp ({scope_label})",
            "subtitle": f"Cửa sổ {result.get('window_days', 60)} ngày · Ngày {_fmt_date(today)} · Không gồm tên/điểm cá nhân",
            "filename_base": f"kora_rui_ro_nghi_viec_{today.strftime('%Y%m%d')}",
            "kpis": [
                {"label": "Nguy cơ cao", "value": str(summary.get("high", 0))},
                {"label": "Trung bình", "value": str(summary.get("medium", 0))},
                {"label": "Thấp / Ổn định", "value": str(summary.get("low", 0))},
            ],
            "columns": columns,
            "rows": rows,
            "insights": [
                "Bản xuất chỉ gồm số lượng tổng hợp theo phòng/mức; "
                "quyết định nhân sự thuộc về con người với dữ kiện gốc.",
            ],
        }

    # ---- 8. ASSETS ----
    if ds == "assets":
        q = AssetAssignment.query.options(
            joinedload(AssetAssignment.asset),
            joinedload(AssetAssignment.employee).joinedload(Employee.department),
        ).filter(AssetAssignment.returned_at.is_(None))
        if role == "employee":
            emp = _emp_of(user)
            if emp is None:
                raise ApiError(403, "FORBIDDEN", "Tài khoản chưa gắn hồ sơ nhân viên.")
            q = q.filter(AssetAssignment.employee_id == emp.id)
            scope_label = "cá nhân"
        elif emp_ids is not None:
            q = q.filter(AssetAssignment.employee_id.in_(emp_ids)) if emp_ids else q.filter(False)

        assigns = q.order_by(AssetAssignment.assigned_at.desc()).all()
        columns = ["Mã tài sản", "Tên thiết bị", "Loại", "Người sử dụng", "Phòng ban", "Ngày cấp"]
        rows = [
            [
                a.asset.asset_code if a.asset else "—",
                a.asset.name if a.asset else "—",
                a.asset.category if a.asset else "—",
                a.employee.full_name if a.employee else "—",
                a.employee.department.name if (a.employee and a.employee.department) else "—",
                _fmt_date(a.assigned_at),
            ]
            for a in assigns
        ]
        return {
            "dataset": ds,
            "title": f"Danh sách tài sản đang cấp phát ({scope_label})",
            "subtitle": f"Xuất trực tiếp từ Kora DB · Ngày {_fmt_date(today)}",
            "filename_base": f"kora_tai_san_{today.strftime('%Y%m%d')}",
            "kpis": [
                {"label": "Thiết bị đang cấp phát", "value": str(len(assigns))},
            ],
            "columns": columns,
            "rows": rows,
            "insights": [f"Tổng {len(assigns)} tài sản đang được cấp phát trong phạm vi {scope_label}."],
        }

    # ---- 9. TRAINING ----
    q = CourseEnrollment.query.options(
        joinedload(CourseEnrollment.course),
        joinedload(CourseEnrollment.employee).joinedload(Employee.department),
    )
    if role == "employee":
        emp = Employee.query.filter_by(user_id=user.id).first()
        if emp is None:
            raise ApiError(403, "FORBIDDEN", "Tài khoản chưa gắn hồ sơ nhân viên.")
        q = q.filter(CourseEnrollment.employee_id == emp.id)
        scope_label = "cá nhân"
    elif emp_ids is not None:
        q = q.filter(CourseEnrollment.employee_id.in_(emp_ids)) if emp_ids else q.filter(False)

    enrolls = q.order_by(CourseEnrollment.id.desc()).limit(300).all()
    done = sum(1 for e in enrolls if e.status == "completed")
    columns = ["Mã NV", "Nhân viên", "Khóa học", "Trạng thái", "Điểm / Tiến độ"]
    rows = [
        [
            e.employee.code if e.employee else "—",
            e.employee.full_name if e.employee else "—",
            e.course.title if e.course else "—",
            "Hoàn thành" if e.status == "completed" else "Đang học",
            f"{getattr(e, 'progress_pct', 0) or (100 if e.status == 'completed' else 0)}%",
        ]
        for e in enrolls
    ]
    return {
        "dataset": "training",
        "title": f"Báo cáo đào tạo ({scope_label})",
        "subtitle": f"Xuất trực tiếp từ Kora DB · Ngày {_fmt_date(today)}",
        "filename_base": f"kora_dao_tao_{today.strftime('%Y%m%d')}",
        "kpis": [
            {"label": "Tổng lượt ghi danh", "value": str(len(enrolls))},
            {"label": "Đã hoàn thành", "value": str(done)},
        ],
        "columns": columns,
        "rows": rows,
        "insights": [f"Tỷ lệ hoàn thành khóa học: {round(done * 100 / len(enrolls)) if enrolls else 0}%."],
    }


from app.blueprints.chat.export_renderers import (
    render_csv,
    render_document_html,
    render_excel,
    render_json,
    render_pdf,
    render_word,
)

# Giới hạn dòng xuất theo dataset (khớp .limit trong build_dataset) để
# báo rõ khi file bị cắt thay vì âm thầm thiếu dữ liệu.
_ROW_LIMITS = {"attendance": 500, "leave": 300, "contracts": 300,
               "training": 300}
MAX_EXPORT_ROWS = 5000

def export_report(user, dataset: str, fmt: str = "excel", month: int | None = None, year: int | None = None) -> tuple[bytes, str, str]:
    f = (fmt or "excel").strip().lower()
    if f not in SUPPORTED_FORMATS:
        raise ApiError(400, "VALIDATION_ERROR", f"Định dạng '{f}' không hỗ trợ. Dùng: excel, csv, word, pdf, json.")
    data = build_dataset(user, dataset, month=month, year=year)
    from zoneinfo import ZoneInfo
    data["exported_at"] = datetime.now(
        ZoneInfo("Asia/Ho_Chi_Minh")).strftime("%H:%M %d/%m/%Y")
    _role_vi = {"admin": "toàn công ty (Admin)", "hr": "toàn công ty (HR)",
                "manager": "phòng ban quản lý", "employee": "cá nhân"}
    data["scope"] = _role_vi.get(getattr(user, "role", "employee"), "theo phân quyền")
    limit = _ROW_LIMITS.get(data["dataset"], MAX_EXPORT_ROWS)
    data["truncated"] = len(data["rows"]) >= limit
    if len(data["rows"]) > MAX_EXPORT_ROWS:
        data["rows"] = data["rows"][:MAX_EXPORT_ROWS]
        data["truncated"] = True
    if f == "csv":
        return render_csv(data)
    if f == "json":
        return render_json(data)
    if f == "word":
        return render_word(data)
    if f == "pdf":
        return render_pdf(data)
    if f == "html":
        return render_document_html(data, for_word=False)
    return render_excel(data)
