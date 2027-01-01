"""Công cụ phân tích sâu đa chiều (Deep SQL Analytics) cho Kora AI — chỉ ĐỌC.

Toàn bộ hàm tự ép phạm vi RBAC qua tools._scoped_employee_ids(user):
  - admin / hr : toàn công ty
  - manager    : phòng ban / nhóm mình quản lý
  - employee   : chỉ dữ liệu cá nhân hoặc từ chối lịch sự
"""
from __future__ import annotations

import re
import statistics
from datetime import date, timedelta

from sqlalchemy import func
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import (
    Attendance,
    Contract,
    Department,
    Employee,
    LeaveRequest,
    OvertimeRequest,
    PayrollItem,
    PayrollPeriod,
)


def _base():
    from app.blueprints.chat import tools as base
    return base


_STATUS_VI = {
    "working": "Đang làm",
    "active": "Đang làm",
    "probation": "Thử việc",
    "on_leave": "Nghỉ phép",
    "resigned": "Đã nghỉ",
}

_GENDER_VI = {
    "male": "Nam",
    "female": "Nữ",
    "other": "Khác",
}


def _fmt_short_money(vnd: float | int) -> str:
    val = float(vnd or 0)
    if val >= 1_000_000_000:
        return f"{val / 1_000_000_000:.2f} tỷ".replace(".", ",")
    if val >= 1_000_000:
        return f"{val / 1_000_000:.1f} tr".replace(".", ",")
    return f"{int(val):,}".replace(",", ".") + " đ"


# ---------------------------------------------------------------------------
# 1. Phân tích quỹ lương đa chiều + so sánh kỳ trước (MoM) + theo phòng ban
# ---------------------------------------------------------------------------

def tool_payroll_deep_analytics(
    user,
    month: int | None = None,
    year: int | None = None,
    question: str = "",
    **_args,
) -> tuple[str, dict | None]:
    base = _base()
    role = getattr(user, "role", "employee")
    if role not in ("admin", "hr"):
        return (
            "Phân tích quỹ lương theo phòng ban chỉ dành cho HR và Quản trị viên (khớp module Payroll). "
            "Bạn có thể hỏi \"Phiếu lương tháng này của tôi\" nhé.",
            None,
        )

    emp_ids, _, scope_label = base._scoped_employee_ids(user)
    if month and year:
        period = PayrollPeriod.query.filter_by(month=int(month), year=int(year)).first()
    else:
        period = (
            PayrollPeriod.query
            .order_by(PayrollPeriod.year.desc(), PayrollPeriod.month.desc())
            .first()
        )
    if period is None:
        return "Hệ thống chưa có kỳ lương nào khớp với yêu cầu.", None

    item_q = (
        PayrollItem.query
        .options(joinedload(PayrollItem.employee).joinedload(Employee.department))
        .filter(PayrollItem.period_id == period.id)
    )
    if emp_ids is not None:
        item_q = item_q.filter(PayrollItem.employee_id.in_(emp_ids)) if emp_ids else item_q.filter(False)
    items = item_q.order_by(PayrollItem.total_salary.desc()).all()
    if not items:
        return f"Kỳ lương T{period.month}/{period.year} chưa có dữ liệu phiếu lương ({scope_label}).", None

    salaries = [int(it.total_salary or 0) for it in items]
    total_payroll = sum(salaries)
    avg_salary = round(total_payroll / len(salaries))
    median_salary = round(statistics.median(salaries))
    min_salary = min(salaries)
    max_salary = max(salaries)
    total_ot = sum(int((it.breakdown or {}).get("overtime_pay") or 0) for it in items)
    total_ins = sum(int(it.insurance_deduction or 0) for it in items)

    # So sánh kỳ trước (MoM)
    prev_period = (
        PayrollPeriod.query
        .filter(
            (PayrollPeriod.year < period.year)
            | ((PayrollPeriod.year == period.year) & (PayrollPeriod.month < period.month))
        )
        .order_by(PayrollPeriod.year.desc(), PayrollPeriod.month.desc())
        .first()
    )
    delta_vnd = None
    delta_pct = None
    if prev_period is not None:
        pq = db.session.query(func.coalesce(func.sum(PayrollItem.total_salary), 0)).filter(
            PayrollItem.period_id == prev_period.id
        )
        if emp_ids is not None:
            pq = pq.filter(PayrollItem.employee_id.in_(emp_ids)) if emp_ids else pq.filter(False)
        prev_total = int(pq.scalar() or 0)
        if prev_total > 0:
            delta_vnd = total_payroll - prev_total
            delta_pct = round(delta_vnd * 100 / prev_total, 1)

    # Phân bổ theo phòng ban
    by_dept: dict[str, dict] = {}
    for it in items:
        dname = it.employee.department.name if (it.employee and it.employee.department) else "Chưa phân bổ"
        bucket = by_dept.setdefault(dname, {"count": 0, "total": 0})
        bucket["count"] += 1
        bucket["total"] += int(it.total_salary or 0)

    dept_ranked = sorted(by_dept.items(), key=lambda kv: -kv[1]["total"])
    bars = [
        {
            "label": dname,
            "value": f"{_fmt_short_money(st['total'])} ({round(st['total'] * 100 / total_payroll) if total_payroll else 0}%)",
            "count": st["total"],
            "pct": round(st["total"] * 100 / total_payroll) if total_payroll else 0,
        }
        for dname, st in dept_ranked
    ]
    table_rows = [
        [
            dname,
            str(st["count"]),
            _fmt_short_money(st["total"]),
            _fmt_short_money(round(st["total"] / st["count"])),
        ]
        for dname, st in dept_ranked
    ]

    insights: list[str] = []
    if dept_ranked:
        top_name, top_st = dept_ranked[0]
        share = round(top_st["total"] * 100 / total_payroll) if total_payroll else 0
        insights.append(f"Phòng {top_name} chiếm tỷ trọng quỹ lương cao nhất ({share}%, {_fmt_short_money(top_st['total'])}).")
    if delta_pct is not None and prev_period is not None:
        sign = "tăng" if delta_pct >= 0 else "giảm"
        insights.append(
            f"So với T{prev_period.month}/{prev_period.year}, quỹ lương {sign} {abs(delta_pct)}% ({_fmt_short_money(abs(delta_vnd))})."
        )
    ot_pct = round(total_ot * 100 / total_payroll, 1) if total_payroll else 0.0
    if total_ot > 0:
        insights.append(f"Chi phí tăng ca (OT) chiếm {ot_pct}% tổng quỹ lương ({_fmt_short_money(total_ot)}).")

    lines = [
        f"Mình tổng hợp nhanh quỹ lương **T{period.month}/{period.year}** ({scope_label}) cho bạn đây:",
        f"- **Tổng thực lĩnh:** {base._fmt_money(total_payroll)} ({len(items)} nhân sự)"
        + (f" — {'tăng' if (delta_pct or 0) >= 0 else 'giảm'} {abs(delta_pct)}% so với T{prev_period.month}/{prev_period.year}" if delta_pct is not None and prev_period else ""),
        f"- **Lương trung bình:** {base._fmt_money(avg_salary)} · **Trung vị:** {base._fmt_money(median_salary)}",
        f"- **Khoảng thu nhập:** {base._fmt_money(min_salary)} – {base._fmt_money(max_salary)}",
        f"- **Tổng bảo hiểm:** {base._fmt_money(total_ins)} · **Tổng OT:** {base._fmt_money(total_ot)}",
    ]
    if dept_ranked:
        lines.append("- **Theo phòng ban:**")
        for dname, st in dept_ranked[:6]:
            avg_d = round(st["total"] / st["count"])
            lines.append(f"  - {dname}: {_fmt_short_money(st['total'])} ({st['count']} NV · TB {_fmt_short_money(avg_d)})")
    _desc = _describe(salaries)
    if _desc:
        lines.append(
            f"- **Phân phối thực lĩnh:** tứ phân vị "
            f"{base._fmt_money(round(_desc['p25']))} – "
            f"{base._fmt_money(round(_desc['p75']))}, độ lệch chuẩn "
            f"{base._fmt_money(round(_desc['stdev']))} "
            f"(mẫu số {len(salaries)} phiếu; không liệt kê lương cá nhân).")

    mom_sub = (
        f"{'+' if (delta_pct or 0) >= 0 else ''}{delta_pct}% vs T{prev_period.month}/{prev_period.year}"
        if delta_pct is not None and prev_period
        else "Chưa có kỳ trước"
    )
    widget = {
        "kind": "analytics",
        "title": f"Phân tích quỹ lương T{period.month}/{period.year}",
        "subtitle": f"{scope_label} · {len(items)} phiếu lương",
        "metrics": [
            {"label": "Tổng quỹ lương", "value": _fmt_short_money(total_payroll), "sub": mom_sub},
            {"label": "Lương TB", "value": _fmt_short_money(avg_salary), "sub": f"Trung vị {_fmt_short_money(median_salary)}"},
            {"label": "Cao nhất", "value": _fmt_short_money(max_salary), "sub": f"Thấp nhất {_fmt_short_money(min_salary)}"},
            {"label": "Chi phí OT", "value": _fmt_short_money(total_ot), "sub": f"BH: {_fmt_short_money(total_ins)}"},
        ],
        "insights": insights,
        "barsTitle": "Tỷ trọng quỹ lương theo phòng ban",
        "bars": bars,
        "tableTitle": f"Bảng lương tổng hợp theo phòng ban ({len(table_rows)} phòng)",
        "table": {
            "columns": ["Phòng ban", "Sĩ số", "Tổng quỹ", "Lương TB"],
            "rows": table_rows,
        },
        "link": {"label": "Mở trang Bảng lương", "to": "/payroll"},
        "export": {"dataset": "payroll", "defaultFormat": "excel", "month": period.month, "year": period.year},
    }
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 2. Phân tích chấm công chuyên sâu: chưa check-in, top đi muộn, top OT, theo phòng
# ---------------------------------------------------------------------------

def tool_attendance_deep_analytics(
    user,
    month: int | None = None,
    year: int | None = None,
    question: str = "",
    **_args,
) -> tuple[str, dict | None]:
    base = _base()
    role = getattr(user, "role", "employee")
    if role == "employee":
        return base.tool_my_attendance(user, month=month, year=year), None

    today = base._today()
    emp_ids, _, scope_label = base._scoped_employee_ids(user)
    folded = base._fold(question)

    emp_q = Employee.query.options(joinedload(Employee.department)).filter(
        Employee.status != Employee.STATUS_RESIGNED
    )
    if emp_ids is not None:
        emp_q = emp_q.filter(Employee.id.in_(emp_ids)) if emp_ids else emp_q.filter(False)
    active_emps = emp_q.order_by(Employee.id.asc()).all()
    emp_map = {e.id: e for e in active_emps}

    # 1) Chưa check-in hôm nay
    today_att = (
        Attendance.query.filter(
            Attendance.work_date == today,
            Attendance.employee_id.in_(list(emp_map.keys()) or [-1]),
        ).all()
    )
    checked_ids = {a.employee_id for a in today_att if a.check_in_at is not None or a.status in ("present", "late")}
    leave_ids = {a.employee_id for a in today_att if a.status == "on_leave"}
    not_checked = [e for e in active_emps if e.id not in checked_ids and e.id not in leave_ids]

    # 2) Dải ngày phân tích (tháng được yêu cầu, hoặc tháng hiện tại; nếu rỗng -> 30 ngày gần nhất)
    if month and year:
        first, next_first = base._month_range(int(year), int(month))
        period_label = f"T{int(month)}/{int(year)}"
    else:
        first, next_first = base._month_range(today.year, today.month)
        period_label = f"T{today.month}/{today.year}"

    att_q = Attendance.query.filter(
        Attendance.work_date >= first,
        Attendance.work_date < next_first,
        Attendance.employee_id.in_(list(emp_map.keys()) or [-1]),
    )
    records = att_q.all()
    if not records and not (month and year):
        first = today - timedelta(days=29)
        next_first = today + timedelta(days=1)
        period_label = "30 ngày gần nhất"
        records = Attendance.query.filter(
            Attendance.work_date >= first,
            Attendance.work_date < next_first,
            Attendance.employee_id.in_(list(emp_map.keys()) or [-1]),
        ).all()

    present = sum(1 for r in records if r.status == "present")
    late = sum(1 for r in records if r.status == "late")
    absent = sum(1 for r in records if r.status == "absent")
    on_leave = sum(1 for r in records if r.status == "on_leave")
    denom = present + late + absent
    on_time_rate = round(present * 100 / denom) if denom else 0
    late_rate = round(late * 100 / denom) if denom else 0

    # 3) Theo phòng ban
    dept_stats: dict[str, dict] = {}
    late_by_emp: dict[int, int] = {}
    for r in records:
        e = emp_map.get(r.employee_id)
        dname = e.department.name if (e and e.department) else "Chưa phân bổ"
        ds = dept_stats.setdefault(dname, {"present": 0, "late": 0, "absent": 0})
        if r.status in ("present", "late", "absent"):
            ds[r.status] += 1
        if r.status == "late":
            late_by_emp[r.employee_id] = late_by_emp.get(r.employee_id, 0) + 1

    dept_bars = []
    for dname, ds in dept_stats.items():
        d_tot = ds["present"] + ds["late"] + ds["absent"]
        if d_tot == 0:
            continue
        pct = round(ds["present"] * 100 / d_tot)
        dept_bars.append({
            "label": dname,
            "value": f"{pct}% ({ds['present']}/{d_tot})",
            "count": pct,
            "pct": pct,
        })
    dept_bars.sort(key=lambda b: b["pct"])

    top_late = sorted(late_by_emp.items(), key=lambda kv: -kv[1])[:5]

    # 4) Top tăng ca (OT) đã duyệt trong kỳ
    ot_rows = (
        OvertimeRequest.query.filter(
            OvertimeRequest.status == "approved",
            OvertimeRequest.work_date >= first,
            OvertimeRequest.work_date < next_first,
            OvertimeRequest.employee_id.in_(list(emp_map.keys()) or [-1]),
        ).all()
    )
    ot_by_emp: dict[int, float] = {}
    for ot in ot_rows:
        ot_by_emp[ot.employee_id] = ot_by_emp.get(ot.employee_id, 0.0) + float(ot.hours or 0)
    top_ot = sorted(ot_by_emp.items(), key=lambda kv: -kv[1])[:5]
    total_ot_hours = sum(ot_by_emp.values())

    ask_not_checked = any(k in folded for k in ("chua check", "chua cham cong", "vang hom nay"))

    lines = [
        f"Tình hình chuyên cần **{period_label}** ({scope_label}) hiện tại như sau:",
        f"- **Hôm nay ({base._fmt_date(today)}):** {len(checked_ids)}/{len(active_emps)} đã check-in · **{len(not_checked)} chưa check-in** · {len(leave_ids)} nghỉ phép",
        f"- **Tổng hợp {period_label}:** Đúng giờ {present} ({on_time_rate}%) · Đi muộn {late} ({late_rate}%) · Vắng {absent} · Nghỉ phép {on_leave}",
    ]
    if total_ot_hours > 0:
        lines.append(f"- **Tăng ca (OT) đã duyệt:** {base._fmt_days(total_ot_hours)} giờ ({len(ot_by_emp)} nhân sự)")

    if ask_not_checked and not_checked:
        lines.append(f"- **Chưa check-in hôm nay ({len(not_checked)} người):**")
        for e in not_checked[:8]:
            dname = e.department.name if e.department else "—"
            lines.append(f"  - {e.full_name} ({e.code}, {dname})")
        table_title = f"Chưa check-in hôm nay ({min(len(not_checked), 6)}/{len(not_checked)})"
        table = {
            "columns": ["Mã NV", "Họ tên", "Phòng ban", "Trạng thái"],
            "rows": [
                [e.code, e.full_name, e.department.name if e.department else "—", "Chưa check-in"]
                for e in not_checked[:6]
            ],
        }
    elif top_late:
        lines.append("- **Top nhân sự đi muộn nhiều nhất:**")
        for eid, cnt in top_late:
            e = emp_map.get(eid)
            if e:
                dname = e.department.name if e.department else "—"
                lines.append(f"  - {e.full_name} ({e.code}, {dname}): **{cnt} lần**")
        table_title = f"Top đi muộn nhiều nhất ({period_label})"
        table = {
            "columns": ["Mã NV", "Họ tên", "Phòng ban", "Số lần muộn"],
            "rows": [
                [
                    emp_map[eid].code if eid in emp_map else f"NV#{eid}",
                    emp_map[eid].full_name if eid in emp_map else "—",
                    emp_map[eid].department.name if (eid in emp_map and emp_map[eid].department) else "—",
                    f"{cnt} lần",
                ]
                for eid, cnt in top_late
            ],
        }
    else:
        table_title = None
        table = None

    if top_ot:
        lines.append("- **Top tăng ca (OT) đã duyệt:**")
        for eid, hrs in top_ot:
            e = emp_map.get(eid)
            if e:
                lines.append(f"  - {e.full_name} ({e.code}): {base._fmt_days(hrs)} giờ")

    insights = [
        f"Tỷ lệ đúng giờ {period_label} đạt {on_time_rate}% (tỷ lệ đi muộn: {late_rate}%).",
    ]
    if dept_bars:
        worst = dept_bars[0]
        insights.append(f"Phòng có tỷ lệ đúng giờ thấp nhất: {worst['label']} ({worst['pct']}%).")
    if not_checked:
        insights.append(f"Hôm nay còn {len(not_checked)}/{len(active_emps)} nhân sự chưa check-in.")

    widget = {
        "kind": "analytics",
        "title": f"Phân tích chấm công · {period_label}",
        "subtitle": f"{scope_label} · Hôm nay {base._fmt_date(today)}",
        "metrics": [
            {"label": "Đúng giờ", "value": f"{on_time_rate}%", "sub": f"{present} lượt · Muộn {late}"},
            {"label": "Chưa check-in", "value": str(len(not_checked)), "sub": f"Trên {len(active_emps)} NV hôm nay"},
            {"label": "Lượt vắng", "value": str(absent), "sub": f"Nghỉ phép: {on_leave}"},
            {"label": "Tổng giờ OT", "value": f"{base._fmt_days(total_ot_hours)}h", "sub": f"{len(ot_by_emp)} NV tăng ca"},
        ],
        "insights": insights,
        "barsTitle": "Tỷ lệ đúng giờ theo phòng ban",
        "bars": dept_bars,
        "tableTitle": table_title,
        "table": table,
        "link": {"label": "Mở bảng Chấm công", "to": "/attendance"},
        "export": {"dataset": "attendance", "defaultFormat": "excel", "month": month or today.month, "year": year or today.year},
    }
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 3. Phân tích nhân sự chuyên sâu: lọc động (lương/năm/HĐ), thâm niên, turnover, đối chiếu phòng ban
# ---------------------------------------------------------------------------

def tool_workforce_deep_analytics(user, question: str = "", **_args) -> tuple[str, dict | None]:
    base = _base()
    role = getattr(user, "role", "employee")
    if role not in ("admin", "hr", "manager"):
        return (
            "Phân tích cơ cấu nhân sự chuyên sâu chỉ dành cho Trưởng phòng, HR và Quản trị viên.",
            None,
        )

    today = base._today()
    emp_ids, dept_ids, scope_label = base._scoped_employee_ids(user)
    folded = base._fold(question)

    # ---- Sub-mode 1a: Lọc theo ngưỡng lương ("lương trên X triệu" / "lương dưới X triệu") ----
    sal_match = re.search(r"luong\s*(tren|>=|>|tu|duoi|<=|<)\s*(\d+(?:[.,]\d+)?)\s*(?:trieu|tr|m)?", folded)
    if sal_match:
        if role not in ("admin", "hr"):
            return "Lọc danh sách nhân viên theo ngưỡng lương toàn công ty chỉ dành cho HR và Quản trị viên.", None
        op_word = sal_match.group(1)
        num_val = float(sal_match.group(2).replace(",", "."))
        threshold = int(num_val * 1_000_000) if num_val < 1000 else int(num_val)
        is_above = op_word in ("tren", ">=", ">", "tu")
        latest_period = (
            PayrollPeriod.query
            .order_by(PayrollPeriod.year.desc(), PayrollPeriod.month.desc())
            .first()
        )
        if latest_period is None:
            return "Chưa có kỳ lương nào để lọc theo mức lương.", None
        q = (
            PayrollItem.query
            .options(joinedload(PayrollItem.employee).joinedload(Employee.department))
            .filter(PayrollItem.period_id == latest_period.id)
        )
        q = q.filter(PayrollItem.total_salary >= threshold) if is_above else q.filter(PayrollItem.total_salary <= threshold)
        rows = q.order_by(PayrollItem.total_salary.desc()).all()
        cmp_vi = "từ" if is_above else "dưới"
        lines = [
            f"**Nhân sự có thực lĩnh {cmp_vi} {base._fmt_money(threshold)} (T{latest_period.month}/{latest_period.year}): {len(rows)} người**",
        ]
        for it in rows[:10]:
            e = it.employee
            if e:
                dname = e.department.name if e.department else "—"
                lines.append(f"- {e.full_name} ({e.code}, {dname}): **{base._fmt_money(it.total_salary)}**")
        widget = {
            "kind": "analytics",
            "title": f"Lọc nhân sự lương {cmp_vi} {_fmt_short_money(threshold)}",
            "subtitle": f"Kỳ lương T{latest_period.month}/{latest_period.year} · {len(rows)} nhân sự",
            "metrics": [
                {"label": "Số nhân sự khớp", "value": str(len(rows)), "sub": f"Ngưỡng {cmp_vi} {_fmt_short_money(threshold)}"},
            ],
            "tableTitle": f"Danh sách ({min(len(rows), 8)}/{len(rows)})",
            "table": {
                "columns": ["Mã NV", "Họ tên", "Phòng ban", "Thực lĩnh"],
                "rows": [
                    [
                        it.employee.code if it.employee else "—",
                        it.employee.full_name if it.employee else "—",
                        it.employee.department.name if (it.employee and it.employee.department) else "—",
                        _fmt_short_money(it.total_salary),
                    ]
                    for it in rows[:8]
                ],
            } if rows else None,
            "link": {"label": "Mở trang Bảng lương", "to": "/payroll"},
            "export": {"dataset": "payroll", "defaultFormat": "excel", "month": latest_period.month, "year": latest_period.year},
        }
        return "\n".join(lines), widget

    # Load toàn bộ nhân sự trong phạm vi (bao gồm cả resigned để tính Turnover %)
    all_q = Employee.query.options(joinedload(Employee.department))
    if dept_ids is not None:
        all_q = all_q.filter(Employee.department_id.in_(dept_ids)) if dept_ids else all_q.filter(False)
    all_emps = all_q.all()
    active_emps = [e for e in all_emps if e.status != Employee.STATUS_RESIGNED]
    resigned_emps = [e for e in all_emps if e.status == Employee.STATUS_RESIGNED]
    active_ids = [e.id for e in active_emps]

    # Active contracts check
    contract_emp_ids = {
        eid
        for (eid,) in db.session.query(Contract.employee_id)
        .filter(
            Contract.status == Contract.STATUS_ACTIVE,
            Contract.employee_id.in_(active_ids or [-1]),
        )
        .distinct()
        .all()
    }
    missing_contract = [e for e in active_emps if e.id not in contract_emp_ids]

    # ---- Sub-mode 1b: Lọc theo năm vào làm ("vào làm năm 2024") ----
    hire_match = re.search(r"vao lam nam\s*(\d{4})", folded)
    if hire_match:
        hy = int(hire_match.group(1))
        matched = [e for e in all_emps if e.start_date and e.start_date.year == hy]
        lines = [f"**Nhân sự vào làm năm {hy} ({scope_label}): {len(matched)} người**"]
        for e in matched[:10]:
            dname = e.department.name if e.department else "—"
            lines.append(f"- {e.full_name} ({e.code}, {dname}) — {base._fmt_date(e.start_date)} · {_STATUS_VI.get(e.status, e.status)}")
        widget = {
            "kind": "analytics",
            "title": f"Nhân sự gia nhập năm {hy}",
            "subtitle": f"{scope_label} · {len(matched)} nhân sự",
            "table": {
                "columns": ["Mã NV", "Họ tên", "Phòng ban", "Trạng thái"],
                "rows": [
                    [e.code, e.full_name, e.department.name if e.department else "—", _STATUS_VI.get(e.status, e.status)]
                    for e in matched[:8]
                ],
            } if matched else None,
            "link": {"label": "Mở danh sách nhân viên", "to": "/employees"},
        }
        return "\n".join(lines), widget

    # ---- Sub-mode 1c: Chưa có hợp đồng hiệu lực ----
    if "chua co hop dong" in folded or "thieu hop dong" in folded:
        lines = [f"**Nhân sự đang làm việc chưa có hợp đồng hiệu lực ({scope_label}): {len(missing_contract)} người**"]
        for e in missing_contract[:10]:
            dname = e.department.name if e.department else "—"
            lines.append(f"- {e.full_name} ({e.code}, {dname})")
        widget = {
            "kind": "analytics",
            "title": f"Nhân sự thiếu hợp đồng hiệu lực",
            "subtitle": f"{scope_label} · {len(missing_contract)}/{len(active_emps)} nhân sự",
            "table": {
                "columns": ["Mã NV", "Họ tên", "Phòng ban", "Trạng thái"],
                "rows": [
                    [e.code, e.full_name, e.department.name if e.department else "—", _STATUS_VI.get(e.status, e.status)]
                    for e in missing_contract[:8]
                ],
            } if missing_contract else None,
            "link": {"label": "Mở Hồ sơ & Hợp đồng", "to": "/documents"},
        }
        return "\n".join(lines), widget

    # ---- Sub-mode 2: Phân tích cơ cấu nhân sự & ma trận đối chiếu phòng ban ----
    total_all = len(all_emps)
    total_active = len(active_emps)
    turnover_pct = round(len(resigned_emps) * 100 / total_all, 1) if total_all else 0.0

    status_counts: dict[str, int] = {}
    gender_counts: dict[str, int] = {}
    cohorts = {"< 6 tháng": 0, "6–12 tháng": 0, "1–3 năm": 0, "> 3 năm": 0}
    tenure_months: list[float] = []

    for e in active_emps:
        st_label = _STATUS_VI.get(e.status, e.status or "Khác")
        status_counts[st_label] = status_counts.get(st_label, 0) + 1
        g_label = _GENDER_VI.get((e.gender or "").lower(), "Chưa rõ")
        gender_counts[g_label] = gender_counts.get(g_label, 0) + 1
        if e.start_date:
            months = max(0.0, (today - e.start_date).days / 30.44)
            tenure_months.append(months)
            if months < 6:
                cohorts["< 6 tháng"] += 1
            elif months < 12:
                cohorts["6–12 tháng"] += 1
            elif months < 36:
                cohorts["1–3 năm"] += 1
            else:
                cohorts["> 3 năm"] += 1

    avg_tenure_mo = round(sum(tenure_months) / len(tenure_months), 1) if tenure_months else 0.0

    # Cross-department matrix: sĩ số, đúng giờ 30 ngày, phép chờ
    since_30 = today - timedelta(days=29)
    att_30 = (
        Attendance.query.filter(
            Attendance.work_date >= since_30,
            Attendance.employee_id.in_(active_ids or [-1]),
        ).all()
    )
    emp_dept = {e.id: (e.department.name if e.department else "Chưa phân bổ") for e in active_emps}
    dept_att: dict[str, dict] = {}
    for r in att_30:
        dname = emp_dept.get(r.employee_id, "Chưa phân bổ")
        da = dept_att.setdefault(dname, {"present": 0, "total": 0})
        if r.status in ("present", "late", "absent"):
            da["total"] += 1
            if r.status == "present":
                da["present"] += 1

    pending_leaves = (
        LeaveRequest.query.filter(
            LeaveRequest.status.in_((LeaveRequest.STATUS_PENDING, LeaveRequest.STATUS_MANAGER_APPROVED)),
            LeaveRequest.employee_id.in_(active_ids or [-1]),
        ).all()
    )
    dept_leave: dict[str, int] = {}
    for lv in pending_leaves:
        dname = emp_dept.get(lv.employee_id, "Chưa phân bổ")
        dept_leave[dname] = dept_leave.get(dname, 0) + 1

    dept_hc: dict[str, int] = {}
    for e in active_emps:
        dname = e.department.name if e.department else "Chưa phân bổ"
        dept_hc[dname] = dept_hc.get(dname, 0) + 1

    matrix_rows = []
    for dname, hc in sorted(dept_hc.items(), key=lambda kv: -kv[1]):
        da = dept_att.get(dname)
        rate_txt = f"{round(da['present'] * 100 / da['total'])}%" if (da and da["total"]) else "—"
        matrix_rows.append([dname, str(hc), rate_txt, str(dept_leave.get(dname, 0))])

    bars = [
        {
            "label": label,
            "value": f"{cnt} NV",
            "count": cnt,
            "pct": round(cnt * 100 / total_active) if total_active else 0,
        }
        for label, cnt in cohorts.items()
    ]

    gender_summary = " · ".join(f"{k}: {v}" for k, v in sorted(gender_counts.items(), key=lambda kv: -kv[1]))
    lines = [
        f"Cơ cấu nhân sự & thâm niên **{scope_label}** tính đến hôm nay đây nhé:",
        f"- **Nhân sự hoạt động:** {total_active} · **Đã nghỉ:** {len(resigned_emps)} (**Turnover:** {turnover_pct}%)",
        f"- **Thâm niên trung bình:** {avg_tenure_mo} tháng (dưới 6 tháng: {cohorts['< 6 tháng']} · 6–12T: {cohorts['6–12 tháng']} · 1–3 năm: {cohorts['1–3 năm']} · >3 năm: {cohorts['> 3 năm']})",
        f"- **Cơ cấu giới tính:** {gender_summary}",
        f"- **Tuân thủ hợp đồng:** {len(active_emps) - len(missing_contract)}/{total_active} có HĐ hiệu lực ({len(missing_contract)} chưa có HĐ)",
    ]
    if matrix_rows:
        lines.append("- **So sánh các phòng ban (sĩ số · đúng giờ 30 ngày · phép chờ):**")
        for dname, hc, rate_txt, lv_cnt in matrix_rows[:6]:
            lines.append(f"  - {dname}: {hc} NV · {rate_txt} · {lv_cnt} đơn phép chờ")

    insights = [
        f"Thâm niên trung bình đạt {avg_tenure_mo} tháng; tỷ lệ nghỉ việc (turnover) là {turnover_pct}%.",
    ]
    if missing_contract:
        insights.append(f"Có {len(missing_contract)} nhân sự đang làm việc chưa có hợp đồng active cần bổ sung.")

    widget = {
        "kind": "analytics",
        "title": f"Phân tích cơ cấu nhân sự ({scope_label})",
        "subtitle": f"Cập nhật {base._fmt_date(today)} · Thâm niên & đối chiếu phòng ban",
        "metrics": [
            {"label": "Đang làm việc", "value": str(total_active), "sub": f"{len(resigned_emps)} đã nghỉ"},
            {"label": "Turnover", "value": f"{turnover_pct}%", "sub": "Tỷ lệ nghỉ việc"},
            {"label": "Thâm niên TB", "value": f"{avg_tenure_mo}T", "sub": f"{cohorts['> 3 năm']} NV >3 năm"},
            {"label": "Thiếu hợp đồng", "value": str(len(missing_contract)), "sub": "Cần rà soát HR"},
        ],
        "insights": insights,
        "barsTitle": "Phân bổ thâm niên nhân sự",
        "bars": bars,
        "tableTitle": "So sánh chéo phòng ban",
        "table": {
            "columns": ["Phòng ban", "Sĩ số", "Đúng giờ 30N", "Phép chờ"],
            "rows": matrix_rows,
        } if matrix_rows else None,
        "link": {"label": "Mở danh sách nhân viên", "to": "/employees"},
        "export": {"dataset": "employees", "defaultFormat": "excel"},
    }
    return "\n".join(lines), widget



# ---------------------------------------------------------------------------
# 4. Thống kê số liệu: phân phối / xu hướng / tỷ trọng / bất thường
# ---------------------------------------------------------------------------

def _percentile(sorted_vals, pct):
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    rank = (len(sorted_vals) - 1) * pct / 100
    lo = int(rank)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = rank - lo
    return sorted_vals[lo] * (1 - frac) + sorted_vals[hi] * frac


def _describe(values):
    """Thống kê mô tả minh bạch: n, TB, trung vị, tứ phân vị, độ lệch."""
    vals = sorted(float(v) for v in values)
    n = len(vals)
    if not n:
        return None
    mean = sum(vals) / n
    var = sum((v - mean) ** 2 for v in vals) / n
    return {
        "n": n, "mean": mean, "median": _percentile(vals, 50),
        "p25": _percentile(vals, 25), "p75": _percentile(vals, 75),
        "min": vals[0], "max": vals[-1], "stdev": var ** 0.5,
        "total": sum(vals),
    }


def _anomalies(series):
    """Bất thường theo IQR (ngoài [Q1-1,5·IQR, Q3+1,5·IQR]) — ngưỡng
    minh bạch, chỉ gắn cờ để con người xem lại, không kết luận nguyên nhân."""
    vals = sorted(v for _, v in series)
    if len(vals) < 4:
        return []
    q1, q3 = _percentile(vals, 25), _percentile(vals, 75)
    iqr = q3 - q1
    if iqr == 0:
        return []
    lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    return [(label, v) for label, v in series if v < lo or v > hi]


def _month_buckets(months_back):
    today = date.today()
    buckets = []
    y, m = today.year, today.month
    for _ in range(months_back):
        buckets.append((y, m))
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    return list(reversed(buckets))


def tool_statistics_report(user, question="", metric=None, group_by=None,
                           months=None, **_args):
    """Thống kê attendance/payroll/headcount/leave theo phòng/tháng/quý.

    Mọi tỷ lệ kèm mẫu số, xu hướng kèm % thay đổi kỳ đầu-cuối, bất
    thường theo ngưỡng IQR công khai; không suy diễn nhân quả, không
    quyết định nhân sự cá nhân.
    """
    base = _base()
    role = getattr(user, "role", "employee")
    folded = base._fold(question or "")
    if metric not in ("attendance", "payroll", "headcount", "leave"):
        metric = (
            "payroll" if any(k in folded for k in ("luong", "quy luong")) else
            "leave" if any(k in folded for k in ("nghi phep", "don nghi", "ngay nghi")) else
            "headcount" if any(k in folded for k in ("si so", "nhan su", "co cau")) else
            "attendance")
    # Cách nhóm/khoảng thời gian người hỏi nêu RÕ trong câu thắng tham
    # số do LLM truyền (bug live 01/01/2027: hỏi theo từng tháng 3
    # tháng gần nhất, nhận theo phòng ban 6 tháng).
    if any(k in folded for k in ("tung thang", "moi thang", "theo thang",
                                 "hang thang")):
        group_by = "month"
    elif any(k in folded for k in ("tung quy", "moi quy", "theo quy")):
        group_by = "quarter"
    elif group_by not in ("department", "month", "quarter"):
        group_by = "month" if "xu huong" in folded else "department"
    _months_match = re.search(
        r"(\d{1,2})\s*thang\s*(?:gan nhat|gan day|vua qua)", folded)
    if _months_match:
        months = int(_months_match.group(1))
    months_back = min(max(int(months or 6), 1), 24)
    emp_ids, _dept_ids, scope_label = base._scoped_employee_ids(user)
    buckets = _month_buckets(months_back)
    start = date(buckets[0][0], buckets[0][1], 1)
    end_y, end_m = buckets[-1]
    end = date(end_y + 1, 1, 1) if end_m == 12 else date(end_y, end_m + 1, 1)
    metric_vi = {"attendance": "chấm công", "payroll": "quỹ lương",
                 "headcount": "sĩ số nhân sự", "leave": "đơn nghỉ phép"}[metric]
    group_vi = {"department": "phòng ban", "month": "tháng",
                "quarter": "quý"}[group_by]

    def scope_filter(query, column):
        if emp_ids is None:
            return query
        return query.filter(column.in_(emp_ids)) if emp_ids else query.filter(False)

    # --- Thu thập chuỗi (nhãn, giá trị, mẫu số) theo nhóm ---
    series: list[tuple[str, float, float]] = []
    raw_values: list[float] = []
    missing_note = ""
    if metric == "payroll":
        if role not in ("admin", "hr"):
            return ("Thống kê quỹ lương chỉ dành cho HR và Quản trị viên "
                    "(khớp module Payroll). Bạn có thể hỏi phiếu lương "
                    "của mình.", None)
        periods = (PayrollPeriod.query
                   .filter(PayrollPeriod.year * 12 + PayrollPeriod.month
                           >= buckets[0][0] * 12 + buckets[0][1])
                   .order_by(PayrollPeriod.year, PayrollPeriod.month).all())
        if not periods:
            return "Chưa có kỳ lương nào trong khoảng thời gian này để thống kê.", None
        for period in periods:
            q = scope_filter(
                PayrollItem.query.filter_by(period_id=period.id),
                PayrollItem.employee_id)
            items = q.all()
            if group_by == "department" and period is periods[-1]:
                by_dept: dict[str, list[float]] = {}
                for it in items:
                    dn = (it.employee.department.name
                          if it.employee and it.employee.department
                          else "Chưa phân phòng")
                    by_dept.setdefault(dn, []).append(float(it.total_salary or 0))
                # k-anonymity: phòng <5 người gộp lại, tránh suy ra
                # lương cá nhân từ tổng/trung bình nhóm nhỏ.
                big = [(dn, sum(vs), len(vs))
                       for dn, vs in sorted(by_dept.items()) if len(vs) >= 5]
                small = [vs for vs in by_dept.values() if len(vs) < 5]
                if small:
                    flat = [v for vs in small for v in vs]
                    big.append(("Nhóm nhỏ đã gộp (mỗi phòng <5 người, "
                                "ẩn để tránh lộ cá nhân)",
                                sum(flat), len(flat)))
                series = big
                raw_values = [float(it.total_salary or 0) for it in items]
            elif group_by != "department":
                label = (f"Q{(period.month - 1) // 3 + 1}/{period.year}"
                         if group_by == "quarter"
                         else f"T{period.month:02d}/{period.year}")
                total = sum(float(it.total_salary or 0) for it in items)
                if series and series[-1][0] == label:
                    lab, val, den = series[-1]
                    series[-1] = (lab, val + total, den + len(items))
                else:
                    series.append((label, total, len(items)))
                raw_values.extend(float(it.total_salary or 0) for it in items)
        missing_note = f"{len(periods)} kỳ lương có dữ liệu trong {months_back} tháng gần nhất."
    elif metric == "headcount":
        q = scope_filter(
            Employee.query.filter(Employee.status != Employee.STATUS_RESIGNED),
            Employee.id)
        emps = q.options(joinedload(Employee.department)).all()
        if group_by == "department":
            by_dept: dict[str, int] = {}
            for e in emps:
                dn = e.department.name if e.department else "Chưa phân phòng"
                by_dept[dn] = by_dept.get(dn, 0) + 1
            series = [(dn, float(c), float(len(emps)))
                      for dn, c in sorted(by_dept.items())]
            raw_values = [float(c) for c in by_dept.values()]
        else:
            for (y, m) in buckets:
                upto = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
                cnt = sum(1 for e in emps
                          if (getattr(e, "start_date", None)
                              or getattr(e, "hire_date", None) or date.min) < upto)
                label = f"Q{(m - 1) // 3 + 1}/{y}" if group_by == "quarter" else f"T{m:02d}/{y}"
                if series and series[-1][0] == label:
                    series[-1] = (label, float(cnt), float(len(emps)))
                else:
                    series.append((label, float(cnt), float(len(emps))))
            raw_values = [v for _, v, _ in series]
            missing_note = "Sĩ số theo ngày vào làm; chưa trừ người đã nghỉ vì hệ thống chưa lưu ngày nghỉ việc."
    elif metric == "leave":
        q = scope_filter(
            LeaveRequest.query.filter(LeaveRequest.from_date >= start,
                                      LeaveRequest.from_date < end),
            LeaveRequest.employee_id)
        reqs = q.options(joinedload(LeaveRequest.employee)
                         .joinedload(Employee.department)).all()
        grouped: dict[str, list[float]] = {}
        for r in reqs:
            if group_by == "department":
                label = (r.employee.department.name
                         if r.employee and r.employee.department
                         else "Chưa phân phòng")
            elif group_by == "quarter":
                label = f"Q{(r.from_date.month - 1) // 3 + 1}/{r.from_date.year}"
            else:
                label = f"T{r.from_date.month:02d}/{r.from_date.year}"
            grouped.setdefault(label, []).append(float(r.days_count or 0))
        order = ([f"T{m:02d}/{y}" for y, m in buckets] if group_by == "month"
                 else sorted(grouped))
        series = [(lab, sum(grouped.get(lab, [])), len(grouped.get(lab, [])))
                  for lab in order if lab in grouped or group_by == "month"]
        raw_values = [float(r.days_count or 0) for r in reqs]
        missing_note = f"{len(reqs)} đơn trong {months_back} tháng gần nhất."
    else:  # attendance: tỷ lệ đi muộn / tổng lượt chấm công
        q = scope_filter(
            Attendance.query.filter(Attendance.work_date >= start,
                                    Attendance.work_date < end),
            Attendance.employee_id)
        records = q.options(joinedload(Attendance.employee)
                            .joinedload(Employee.department)).all()
        grouped = {}
        for r in records:
            if group_by == "department":
                label = (r.employee.department.name
                         if r.employee and r.employee.department
                         else "Chưa phân phòng")
            elif group_by == "quarter":
                label = f"Q{(r.work_date.month - 1) // 3 + 1}/{r.work_date.year}"
            else:
                label = f"T{r.work_date.month:02d}/{r.work_date.year}"
            bucket = grouped.setdefault(label, [0, 0])
            bucket[1] += 1
            if r.status == "late":
                bucket[0] += 1
        order = ([f"T{m:02d}/{y}" for y, m in buckets] if group_by == "month"
                 else sorted(grouped))
        series = [(lab, float(grouped.get(lab, [0, 0])[0]),
                   float(grouped.get(lab, [0, 0])[1]))
                  for lab in order if lab in grouped or group_by == "month"]
        raw_values = [1.0 if r.status == "late" else 0.0 for r in records]
        missing_note = (f"{len(records)} lượt chấm công trong {months_back} "
                        "tháng gần nhất; tháng hiện tại có thể chưa đủ dữ liệu.")

    if not series or all(den == 0 for _, _, den in series):
        return (f"Chưa có dữ liệu {metric_vi} trong phạm vi {scope_label} "
                f"để thống kê theo {group_vi}.", None)

    total_value = sum(v for _, v, _ in series)
    desc = _describe(raw_values)
    is_money = metric == "payroll"

    def fmt(v):
        return base._fmt_money(round(v)) if is_money else (
            f"{v:.1f}".replace(".", ",") if abs(v) % 1 else f"{int(v)}")

    lines = [f"Thống kê {metric_vi} theo {group_vi} ({scope_label}, "
             f"{months_back} tháng gần nhất):"]
    for label, value, denom in series:
        share = value * 100 / total_value if total_value else 0
        if metric == "attendance":
            rate = value * 100 / denom if denom else 0
            lines.append(f"- {label}: {int(value)}/{int(denom)} lượt đi muộn "
                         f"({rate:.1f}% mẫu số là tổng lượt chấm công; "
                         f"chiếm {share:.1f}% tổng lượt muộn)")
        elif metric == "headcount" and group_by == "department":
            lines.append(f"- {label}: {int(value)}/{int(denom)} người "
                         f"(tỷ trọng {share:.1f}%)")
        else:
            lines.append(f"- {label}: {fmt(value)} (mẫu số {int(denom)} bản ghi; "
                         f"tỷ trọng {share:.1f}%)")
    if desc:
        unit = "đồng/người" if is_money else "mỗi bản ghi"
        lines.append(
            f"Phân phối ({desc['n']} bản ghi): trung bình {fmt(desc['mean'])} {unit}, "
            f"trung vị {fmt(desc['median'])}, tứ phân vị {fmt(desc['p25'])}–{fmt(desc['p75'])}"
            + ("" if is_money else
               f", thấp nhất {fmt(desc['min'])}, cao nhất {fmt(desc['max'])}")
            + f", độ lệch chuẩn {fmt(desc['stdev'])}."
            + (" Min/max lương cá nhân được ẩn." if is_money else ""))
    if group_by in ("month", "quarter") and len(series) >= 2:
        first, last = series[0][1], series[-1][1]
        if first:
            change = (last - first) * 100 / first
            direction = "tăng" if change >= 0 else "giảm"
            lines.append(
                f"Xu hướng: {direction} {abs(change):.1f}% từ {series[0][0]} "
                f"({fmt(first)}) tới {series[-1][0]} ({fmt(last)}). "
                "Đây là biến động quan sát được, chưa đủ căn cứ kết luận nguyên nhân.")
        else:
            lines.append(f"Xu hướng: kỳ đầu {series[0][0]} bằng 0 nên không "
                         "tính được % thay đổi; chỉ so sánh giá trị tuyệt đối, "
                         "chưa đủ căn cứ kết luận nguyên nhân.")
    flagged = _anomalies([(lab, val) for lab, val, _ in series])
    if flagged:
        lines.append(
            "Bất thường theo ngưỡng IQR (ngoài Q1−1,5·IQR đến Q3+1,5·IQR): "
            + ", ".join(f"{lab} = {fmt(val)}" for lab, val in flagged)
            + " — gắn cờ để xem lại dữ liệu/bối cảnh, không tự kết luận nguyên nhân.")
    if missing_note:
        lines.append(f"Giới hạn dữ liệu: {missing_note}")

    bars = [{"label": lab, "value": fmt(val), "count": val,
             "pct": round(val * 100 / total_value) if total_value else 0}
            for lab, val, _ in series]
    widget = {
        "kind": "analytics",
        "title": f"Thống kê {metric_vi} theo {group_vi}",
        "subtitle": f"{scope_label} · {months_back} tháng gần nhất",
        "metrics": [
            {"label": "Tổng", "value": fmt(total_value), "sub": f"{len(series)} nhóm"},
            {"label": "Trung bình", "value": fmt(desc["mean"]) if desc else "—",
             "sub": f"Trung vị {fmt(desc['median'])}" if desc else ""},
            {"label": "Mẫu số", "value": str(desc["n"]) if desc else "0",
             "sub": "bản ghi"},
        ],
        "insights": lines[1:4],
        "barsTitle": f"{metric_vi} theo {group_vi} (tỷ trọng %)",
        "bars": bars,
        "tableTitle": f"Bảng thống kê theo {group_vi}",
        "table": {
            "columns": [group_vi.capitalize(), "Giá trị", "Mẫu số", "Tỷ trọng"],
            "rows": [[lab, fmt(val), str(int(den)),
                      f"{val * 100 / total_value:.1f}%" if total_value else "0%"]
                     for lab, val, den in series],
        },
        "export": {"dataset": {"payroll": "payroll", "attendance": "attendance",
                               "leave": "leave"}.get(metric, "employees"),
                   "defaultFormat": "excel"},
    }
    return "\n".join(lines), widget


DEEP_ANALYTICS_TOOLS = {
    "payroll_deep_analytics": tool_payroll_deep_analytics,
    "attendance_deep_analytics": tool_attendance_deep_analytics,
    "workforce_deep_analytics": tool_workforce_deep_analytics,
    "statistics_report": tool_statistics_report,
}
