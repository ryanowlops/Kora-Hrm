"""Tool layer cho Chatbot HR — tra DỮ LIỆU THẬT theo quyền của người hỏi.

Quy tắc do anh đặt (2026-11-14): AI chỉ ĐỌC dữ liệu để tra cứu — TUYỆT ĐỐI
không xoá dữ liệu DB. Không tool nào trong module này gọi bất kỳ thao tác
xoá bản ghi nào; guard test tests/test_chat_no_delete.py quét
toàn bộ blueprint chat/people_ai/ai và fail nếu xuất hiện lệnh xoá.

Hợp đồng feature-expansion-v3 mục 5.1 (gói 3 — People AI):

- Mỗi tool là một hàm Python nhận (user, **args) và TỰ ép phạm vi dữ liệu
  theo role của user: employee = chỉ chính mình; manager = nhóm/phòng
  mình; hr/admin = toàn công ty. Lớp chọn ý định (từ khoá tất định hoặc
  AI phân loại) chỉ quyết định GỌI tool nào — không bao giờ quyết định
  được phạm vi dữ liệu, và model không được tự viết số liệu.
- Câu trả lời được dựng hoàn toàn từ dữ liệu DB thật do tool trả về;
  try_answer() gắn thêm dòng nguồn bắt buộc ở cuối.
- try_answer() trả None khi câu hỏi không thuộc tool nào (kể cả khi tool
  lỗi bất ngờ) để services.ask_question giữ nguyên luồng RAG tài liệu cũ.

Chọn ý định:
  1) Từ khoá tiếng Việt (so khớp trên bản đã bỏ dấu) — nhanh, tất định,
     chạy được cả khi chưa cấu hình AI key.
  2) Nếu từ khoá không khớp và provider AI khả dụng: nhờ AI phân loại ý
     định (provider hiện tại chỉ hỗ trợ chat completion ép JSON — chưa
     có API function/tool-calling riêng — nên dùng phân loại JSON qua
     chat_completion; scope vẫn do tool tự ép). Mọi lỗi đều rơi về None.
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from flask import current_app
from sqlalchemy import func
from sqlalchemy.orm import joinedload, selectinload

from app.extensions import db
from app.models import (
    Announcement,
    Attendance,
    Candidate,
    Contract,
    Department,
    Employee,
    Holiday,
    JobPosting,
    LeaveRequest,
    OvertimeRequest,
    PayrollItem,
    PayrollPeriod,
)

SOURCE_LINE = "Nguồn: dữ liệu trực tiếp từ hệ thống (theo quyền truy cập của bạn)."
_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

_NO_PROFILE_TEXT = (
    "Tài khoản của bạn hiện chưa liên kết với hồ sơ nhân viên nên mình chưa "
    "xem được số liệu cá nhân. Bạn nhắn HR gắn hồ sơ giúp là tra được ngay nhé."
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _today() -> date:
    """Ngày hiện tại theo múi giờ nghiệp vụ Asia/Ho_Chi_Minh (như stats)."""
    from datetime import datetime

    return datetime.now(_TZ).date()


def _fold(text: str) -> str:
    """Viết thường + bỏ dấu tiếng Việt để so từ khoá có/không dấu như nhau."""
    lowered = (text or "").lower().replace("đ", "d")
    decomposed = unicodedata.normalize("NFD", lowered)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _fmt_days(value) -> str:
    """Số ngày phép: 10.0 -> '10', 10.5 -> '10,5' (thập phân kiểu Việt)."""
    number = float(value or 0)
    if number == int(number):
        return str(int(number))
    return f"{number:.1f}".rstrip("0").rstrip(".").replace(".", ",")


def _fmt_money(value) -> str:
    """Tiền VND nguyên: 12345678 -> '12.345.678 đ'."""
    return f"{int(value or 0):,}".replace(",", ".") + " đ"


def _fmt_date(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def _employee_of(user) -> Employee | None:
    """Hồ sơ nhân viên gắn với tài khoản; None nếu tài khoản chưa gắn."""
    employee_id = getattr(user, "employee_id", None)
    if employee_id:
        employee = db.session.get(Employee, employee_id)
        if employee is not None:
            return employee
    return getattr(user, "employee", None)


def _month_range(year: int, month: int) -> tuple[date, date]:
    first = date(year, month, 1)
    if month == 12:
        return first, date(year + 1, 1, 1)
    return first, date(year, month + 1, 1)


# ---------------------------------------------------------------------------
# Tools — mỗi hàm tự ép scope theo role
# ---------------------------------------------------------------------------

def tool_my_leave_balance(user, **_args) -> str:
    """Số phép còn lại của chính người hỏi (mọi role, luôn là của mình)."""
    employee = _employee_of(user)
    if employee is None:
        return _NO_PROFILE_TEXT
    from app.blueprints.leave import services as leave_services

    balances = leave_services.get_my_balances(employee)
    if not balances:
        return "Hệ thống chưa cấu hình loại phép có hạn mức nào cho bạn."
    lines = [f"Số ngày phép của bạn trong năm {_today().year}:"]
    for leave_type, balance in balances:
        total = balance.total_days or 0
        used = balance.used_days or 0
        lines.append(
            f"- {leave_type.name}: còn {_fmt_days(total - used)} ngày "
            f"(tổng {_fmt_days(total)} ngày, đã dùng {_fmt_days(used)} ngày)."
        )
    return "\n".join(lines)


def tool_department_leave_average(user, question: str = "", **_args) -> str:
    """Trung bình ngày phép còn lại theo phòng (số tổng hợp, không cá nhân).

    hr/admin: phòng được nhắc tên hoặc mọi phòng. manager: chỉ phòng
    mình quản lý. employee: chỉ phòng của mình. Nhóm <5 người bị ẩn
    (k-anonymity) để không suy ra số phép cá nhân.
    """
    from app.models import LeaveBalance

    role = getattr(user, "role", "employee")
    folded = _fold(question or "")
    year = _today().year
    departments = Department.query.order_by(Department.id).all()
    named = [d for d in departments if _fold(d.name) in folded]
    if role in ("admin", "hr"):
        targets = named or departments
    elif role == "manager":
        me = _employee_of(user)
        own_ids = set(_manager_department_ids(me)) if me else set()
        if named and not any(d.id in own_ids for d in named):
            return ("Bạn chỉ xem được số liệu tổng hợp của phòng mình "
                    "quản lý; phòng vừa hỏi nằm ngoài phạm vi đó.")
        targets = [d for d in departments if d.id in own_ids]
    else:
        me = _employee_of(user)
        if me is None or not me.department_id:
            return _NO_PROFILE_TEXT
        if named and named[0].id != me.department_id:
            return ("Bạn chỉ xem được số liệu tổng hợp của phòng mình; "
                    "phòng vừa hỏi nằm ngoài phạm vi đó.")
        targets = [d for d in departments if d.id == me.department_id]
    if not targets:
        return "Chưa xác định được phòng ban để tính trung bình ngày phép."

    lines = [f"Trung bình ngày phép còn lại năm {year} theo phòng:"]
    for dept in targets:
        emp_ids = [e.id for e in Employee.query.filter(
            Employee.department_id == dept.id,
            Employee.status != Employee.STATUS_RESIGNED).all()]
        if len(emp_ids) < 5:
            lines.append(f"- {dept.name}: nhóm dưới 5 người nên mình ẩn "
                         "số tổng hợp để tránh lộ dữ liệu cá nhân.")
            continue
        balances = LeaveBalance.query.filter(
            LeaveBalance.employee_id.in_(emp_ids),
            LeaveBalance.year == year).all()
        per_emp: dict[int, float] = {}
        for bal in balances:
            per_emp[bal.employee_id] = per_emp.get(bal.employee_id, 0.0) + \
                max(0.0, float(bal.total_days or 0) - float(bal.used_days or 0))
        if not per_emp:
            lines.append(f"- {dept.name}: chưa có dữ liệu số dư phép "
                         f"năm {year} cho {len(emp_ids)} nhân viên.")
            continue
        avg = sum(per_emp.values()) / len(per_emp)
        lines.append(
            f"- {dept.name}: trung bình còn {_fmt_days(round(avg, 1))} "
            f"ngày/người (mẫu số {len(per_emp)}/{len(emp_ids)} nhân viên "
            "có số dư phép).")
    return "\n".join(lines)


def _payslip_text(item: PayrollItem, period=None, provisional: bool = False) -> str:
    """Phiếu lương 1 người — gồm tiền OT + hệ số thử việc nếu có.

    provisional=True: kỳ chưa chốt — số liệu tạm tính, ghi rõ trong câu trả lời.
    period: kỳ lương đã nạp sẵn (caller đã có) — tránh lazy load item.period.
    """
    period = period if period is not None else item.period
    employee = item.employee
    who = (f"{employee.full_name} ({employee.code})"
           if employee is not None else "bạn")
    lines = [f"Phiếu lương kỳ {period.month}/{period.year} của {who}:"]
    if provisional:
        lines.append("Số liệu tạm tính — kỳ lương chưa chốt.")
    lines.append(f"- Ngày công hưởng lương: {_fmt_days(item.workdays_paid)} ngày.")
    lines.append(f"- Lương cơ bản: {_fmt_money(item.base_salary)}.")
    lines.append(f"- Phụ cấp: {_fmt_money(item.allowance)}.")
    bd = item.breakdown or {}
    ot_pay = bd.get("overtime_pay") or 0
    if ot_pay:
        lines.append(
            f"- Tiền tăng ca: {_fmt_money(ot_pay)} "
            f"({_fmt_days(bd.get('overtime_hours') or 0)} giờ).")
    prob_factor = bd.get("probation_factor")
    if prob_factor:
        lines.append(
            f"- Hệ số thử việc: {prob_factor} "
            f"(lương thử việc {prob_factor * 100:.0f}% lương chính thức, "
            f"{_fmt_days(bd.get('probation_days') or 0)} ngày).")
    lines.append(f"- Khấu trừ bảo hiểm: {_fmt_money(item.insurance_deduction)}.")
    lines.append(f"- Khấu trừ khác: {_fmt_money(item.other_deduction)}.")
    lines.append(f"- THỰC LĨNH: {_fmt_money(item.total_salary)}.")
    return "\n".join(lines)


def _payroll_mention_pool(user, employee) -> list:
    """Nhân viên mà người hỏi được phép xem lương: admin/hr = toàn công ty,
    manager/employee = chỉ chính mình (khớp module Payroll chặn manager)."""
    role = getattr(user, "role", "employee")
    if role in ("admin", "hr"):
        return Employee.query.order_by(Employee.id).all()
    return [employee] if employee is not None else []


def _find_payroll_employee(user, employee, question: str):
    """Nhân viên được nhắc tới trong câu hỏi, trong phạm vi xem lương.

    Chỉ khớp theo mã NV hoặc họ tên đầy đủ — KHÔNG khớp tên riêng
    ("Minh", "Lan", "Viên"...): tên riêng trùng từ thường ("viên" trong
    "nhân viên", "mình" gõ không dấu thành "minh") nên đoán sai sẽ LỘ
    lương người khác. Không khớp -> rơi về phiếu của mình / bảng lương,
    tuyệt đối không đoán người.
    Trả (employee|None, mentioned_out_of_scope: bool).
    """
    folded = _fold(question or "")
    pool = _payroll_mention_pool(user, employee)
    if not pool:
        return None, False
    matches = []
    for cand in pool:
        code = (getattr(cand, "code", "") or "").strip().lower()
        if code and code in (question or "").lower():
            matches.append(cand)
            continue
        full = _fold(getattr(cand, "full_name", "") or "")
        if full and full in folded:
            matches.append(cand)
            continue
    if len(matches) == 1:
        return matches[0], False
    if len(matches) > 1:
        return None, False  # mơ hồ -> không đoán người
    # Có nhắc tới một nhân viên NGOÀI phạm vi (mã hoặc họ tên đầy đủ)?
    # Tối ưu truy vấn: admin/hr xem được toàn công ty nên ngoài phạm vi là
    # không thể xảy ra — bỏ qua lần quét này. Các role còn lại chỉ quét
    # 3 cột cần thiết của nhân viên NGOÀI pool (không nạp full ORM object).
    if getattr(user, "role", "employee") in ("admin", "hr"):
        return None, False
    pool_ids = {c.id for c in pool}
    q = (question or "").lower()
    rows = (Employee.query
            .with_entities(Employee.id, Employee.code, Employee.full_name)
            .filter(~Employee.id.in_(pool_ids or [-1]))
            .order_by(Employee.id).all())
    for _id, code, full_name in rows:
        code = (code or "").strip().lower()
        full = _fold(full_name or "")
        if (code and code in q) or (full and full in folded):
            return None, True
    return None, False


def _payroll_table_text(period, items, provisional: bool = False) -> str:
    """Bảng lương gọn 1 kỳ: tổng thực lĩnh + top 5 cao nhất."""
    if not items:
        return (f"Kỳ lương tháng {period.month}/{period.year} "
                "chưa có phiếu lương nào.")
    total = sum(int(it.total_salary or 0) for it in items)
    lines = [f"Bảng lương tháng {period.month}/{period.year} "
             f"({len(items)} người, tổng thực lĩnh {_fmt_money(total)}):"]
    if provisional:
        lines.append("Số liệu tạm tính — kỳ lương chưa chốt.")
    for it in items[:5]:
        emp = it.employee
        who = (f"{emp.full_name} ({emp.code})" if emp is not None
               else f"NV#{it.employee_id}")
        lines.append(f"- {who}: {_fmt_money(it.total_salary)} "
                     f"({_fmt_days(it.workdays_paid)} ngày công).")
    if len(items) > 5:
        lines.append(f"... và {len(items) - 5} người khác "
                     "(xem chi tiết ở trang Bảng lương).")
    return "\n".join(lines)


def tool_my_payslip(user, month=None, year=None, question=None, **_args) -> str:
    """Tra cứu lương theo quyền — CHỈ ĐỌC, không thay đổi dữ liệu.

    - Nhắc tên/mã nhân viên -> phiếu của người đó (admin/hr: ai cũng được;
      manager: trong nhóm mình; employee: chỉ chính mình; ngoài phạm vi ->
      từ chối rõ ràng, KHÔNG lấy lương người khác, KHÔNG rơi về RAG).
    - Không nhắc ai: admin/hr -> bảng lương toàn công ty kỳ đó;
      manager -> bảng lương nhóm mình; employee -> phiếu của mình.
    - Kỳ chưa chốt vẫn trả số thật, ghi rõ "tạm tính — chưa chốt".
    """
    employee = _employee_of(user)
    role = getattr(user, "role", "employee")
    today = _today()
    month = int(month) if month else today.month
    year = int(year) if year else today.year
    # Kiểm tra phạm vi TRƯỚC kỳ lương: ngoài quyền phải bị chặn rõ ràng,
    # không bị che bởi "chưa có kỳ lương".
    mentioned, out_of_scope = _find_payroll_employee(user, employee, question or "")
    if out_of_scope:
        if role == "manager":
            return ("Bạn chỉ xem được phiếu lương của chính mình (module Payroll chỉ dành cho HR/Admin).")
        return "Bạn chỉ xem được phiếu lương của chính mình."
    period = PayrollPeriod.query.filter_by(month=month, year=year).first()
    if period is None:
        return f"Hệ thống chưa có kỳ lương tháng {month}/{year}."

    provisional = period.status != PayrollPeriod.STATUS_LOCKED
    if mentioned is not None:
        # joinedload: 1 câu SQL lấy cả phiếu + nhân viên (tránh lazy load).
        item = (PayrollItem.query
                .options(joinedload(PayrollItem.employee))
                .filter_by(period_id=period.id, employee_id=mentioned.id)
                .first())
        if item is None:
            return (f"{mentioned.full_name} ({mentioned.code}) không có phiếu "
                    f"lương trong kỳ {month}/{year}.")
        return _payslip_text(item, period=period, provisional=provisional)

    if role in ("admin", "hr"):
        # selectinload: 2 câu SQL cho cả bảng (items + nhân viên) thay vì
        # 1 câu/nhân viên khi _payroll_table_text đọc it.employee.
        items = (PayrollItem.query
                 .options(selectinload(PayrollItem.employee))
                 .filter_by(period_id=period.id)
                 .order_by(PayrollItem.total_salary.desc()).all())
        return _payroll_table_text(period, items, provisional=provisional)
    if employee is None:
        return _NO_PROFILE_TEXT
    item = (PayrollItem.query
            .options(joinedload(PayrollItem.employee))
            .filter_by(period_id=period.id, employee_id=employee.id)
            .first())
    if item is None:
        return (f"Bạn không có phiếu lương trong kỳ {month}/{year} "
                "(có thể bạn chưa thuộc diện tính lương kỳ này).")
    return _payslip_text(item, period=period, provisional=provisional)


def tool_my_attendance(user, month=None, year=None, **_args) -> str:
    """Tổng hợp chấm công của chính người hỏi trong 1 tháng."""
    employee = _employee_of(user)
    if employee is None:
        return _NO_PROFILE_TEXT
    today = _today()
    month = int(month) if month else today.month
    year = int(year) if year else today.year
    first, next_first = _month_range(year, month)
    records = (Attendance.query
               .filter(Attendance.employee_id == employee.id,
                       Attendance.work_date >= first,
                       Attendance.work_date < next_first)
               .all())
    from app.blueprints.attendance import services as attendance_services

    summary = attendance_services.summarize(records)
    attended = summary["present"] + summary["late"]
    return (
        f"Tổng hợp chấm công tháng {month}/{year} của bạn: "
        f"đã đi làm {attended} ngày (đúng giờ {summary['present']}, "
        f"đi muộn {summary['late']}), vắng {summary['absent']} ngày, "
        f"nghỉ phép {summary['on_leave']} ngày."
    )


def _leave_scope_ids(user, employee) -> list[int] | None:
    """Danh sách employee_id được phép xem lịch nghỉ; None = toàn công ty."""
    role = getattr(user, "role", "employee")
    if role in ("admin", "hr"):
        return None
    if role == "manager" and employee is not None:
        from app.blueprints.leave import services as leave_services

        return sorted(leave_services._team_employee_ids(employee))
    return [employee.id] if employee is not None else []


def tool_who_on_leave(user, on_date=None, **_args) -> str:
    """Ai đang nghỉ phép vào 1 ngày — employee chỉ thấy của mình."""
    target = on_date or _today()
    employee = _employee_of(user)
    role = getattr(user, "role", "employee")
    if role == "employee" and employee is None:
        return _NO_PROFILE_TEXT
    scope_ids = _leave_scope_ids(user, employee)
    query = LeaveRequest.query.filter(
        LeaveRequest.status == LeaveRequest.STATUS_APPROVED,
        LeaveRequest.from_date <= target,
        LeaveRequest.to_date >= target,
    )
    if scope_ids is not None:
        query = query.filter(LeaveRequest.employee_id.in_(scope_ids or [-1]))
    # Eager load 1 lượt: đơn + nhân viên + phòng + loại phép (4 câu SQL
    # cho mọi số lượng đơn) thay vì 3 câu lazy load cho MỖI đơn.
    requests = (query.options(
                    selectinload(LeaveRequest.employee)
                    .selectinload(Employee.department),
                    selectinload(LeaveRequest.leave_type))
                .order_by(LeaveRequest.from_date).all())

    if role == "employee":
        if requests:
            req = requests[0]
            return (
                f"Ngày {_fmt_date(target)} bạn đang trong thời gian nghỉ phép "
                f"đã duyệt ({req.leave_type.name if req.leave_type else 'Nghỉ phép'}, "
                f"từ {_fmt_date(req.from_date)} đến {_fmt_date(req.to_date)})."
            )
        return (
            f"Ngày {_fmt_date(target)} bạn không có đơn nghỉ phép nào đã duyệt. "
            "Mình chỉ tra được lịch nghỉ của chính bạn — lịch nghỉ của đồng "
            "nghiệp bạn xem thêm ở trang Lịch team nhé."
        )

    if not requests:
        scope_text = "trong nhóm của bạn" if role == "manager" else "trong công ty"
        return f"Ngày {_fmt_date(target)} không có ai {scope_text} đang nghỉ phép."
    lines = [f"Ngày {_fmt_date(target)}, những người đang nghỉ phép:"]
    for req in requests[:20]:
        emp = req.employee
        name = emp.full_name if emp else "—"
        dept = (emp.department.name if emp is not None and emp.department else None)
        dept_text = f" ({dept})" if dept else ""
        type_text = req.leave_type.name if req.leave_type else "Nghỉ phép"
        lines.append(
            f"- {name}{dept_text} — {type_text}, "
            f"{_fmt_date(req.from_date)} đến {_fmt_date(req.to_date)}."
        )
    if len(requests) > 20:
        lines.append(f"… và {len(requests) - 20} người nữa.")
    return "\n".join(lines)


def tool_my_pending_approvals(user, **_args) -> str:
    """Đơn nghỉ đang chờ quyết định — theo đúng cấp duyệt của người hỏi."""
    role = getattr(user, "role", "employee")
    employee = _employee_of(user)
    waiting = (LeaveRequest.STATUS_PENDING, LeaveRequest.STATUS_MANAGER_APPROVED)

    if role == "manager":
        if employee is None:
            return _NO_PROFILE_TEXT
        from app.blueprints.leave import services as leave_services

        team_ids = sorted(leave_services._team_employee_ids(employee))
        requests = (LeaveRequest.query
                    .options(selectinload(LeaveRequest.employee),
                             selectinload(LeaveRequest.leave_type))
                    .filter(LeaveRequest.employee_id.in_(team_ids or [-1]),
                            LeaveRequest.status == LeaveRequest.STATUS_PENDING)
                    .order_by(LeaveRequest.created_at)
                    .all())
        if not requests:
            return "Hiện không có đơn nghỉ phép nào đang chờ bạn duyệt."
        lines = [f"Có {len(requests)} đơn nghỉ phép đang chờ bạn duyệt (cấp quản lý):"]
        for req in requests[:5]:
            emp = req.employee
            name = emp.full_name if emp else "—"
            type_text = req.leave_type.name if req.leave_type else "Nghỉ phép"
            lines.append(
                f"- {name} — {type_text}, {_fmt_date(req.from_date)} đến "
                f"{_fmt_date(req.to_date)} ({_fmt_days(req.days_count)} ngày)."
            )
        if len(requests) > 5:
            lines.append(f"… và {len(requests) - 5} đơn nữa — xem đầy đủ ở trang Nghỉ phép.")
        return "\n".join(lines)

    if role in ("admin", "hr"):
        hr_waiting = LeaveRequest.query.filter_by(
            status=LeaveRequest.STATUS_MANAGER_APPROVED).count()
        manager_waiting = LeaveRequest.query.filter_by(
            status=LeaveRequest.STATUS_PENDING).count()
        if hr_waiting == 0 and manager_waiting == 0:
            return "Hiện không có đơn nghỉ phép nào đang chờ duyệt trong công ty."
        return (
            f"Hiện có {hr_waiting} đơn đang chờ HR duyệt (đã qua cấp quản lý) "
            f"và {manager_waiting} đơn đang chờ quản lý duyệt."
        )

    # employee: đơn của chính mình đang chờ
    if employee is None:
        return _NO_PROFILE_TEXT
    requests = (LeaveRequest.query
                .options(selectinload(LeaveRequest.leave_type))
                .filter(LeaveRequest.employee_id == employee.id,
                        LeaveRequest.status.in_(waiting))
                .order_by(LeaveRequest.created_at)
                .all())
    if not requests:
        return "Bạn không có đơn nghỉ phép nào đang chờ duyệt."
    status_labels = {
        LeaveRequest.STATUS_PENDING: "chờ quản lý duyệt",
        LeaveRequest.STATUS_MANAGER_APPROVED: "chờ HR duyệt",
    }
    lines = [f"Bạn có {len(requests)} đơn nghỉ phép đang chờ duyệt:"]
    for req in requests[:5]:
        type_text = req.leave_type.name if req.leave_type else "Nghỉ phép"
        lines.append(
            f"- {type_text}, {_fmt_date(req.from_date)} đến {_fmt_date(req.to_date)} "
            f"— {status_labels.get(req.status, req.status)}."
        )
    return "\n".join(lines)


def tool_team_overview(user, **_args) -> str:
    """Tổng quan sĩ số theo scope: manager = phòng mình, hr/admin = công ty."""
    role = getattr(user, "role", "employee")
    if role == "employee":
        return (
            "Thông tin tổng quan sĩ số chỉ dành cho quản lý và HR. "
            "Bạn cứ hỏi về ngày phép, phiếu lương hoặc chấm công của chính mình nhé."
        )
    employee = _employee_of(user)
    today = _today()
    department_id = None
    department_name = None
    if role == "manager":
        if employee is None:
            return _NO_PROFILE_TEXT
        managed = (Department.query.filter_by(manager_id=employee.id)
                   .order_by(Department.id).first())
        if managed is not None:
            department_id, department_name = managed.id, managed.name
        elif employee.department_id:
            department_id = employee.department_id
            department_name = employee.department.name if employee.department else None
        if department_id is None:
            return "Tài khoản quản lý của bạn chưa gắn với phòng ban nào để xem tổng quan."

    emp_query = Employee.query.filter(Employee.status != Employee.STATUS_RESIGNED)
    if department_id is not None:
        emp_query = emp_query.filter(Employee.department_id == department_id)
    total = emp_query.count()

    leave_query = LeaveRequest.query.with_entities(
        LeaveRequest.employee_id).filter(
        LeaveRequest.status == LeaveRequest.STATUS_APPROVED,
        LeaveRequest.from_date <= today,
        LeaveRequest.to_date >= today,
    )
    if department_id is not None:
        leave_query = leave_query.join(
            Employee, LeaveRequest.employee_id == Employee.id
        ).filter(Employee.department_id == department_id)
    # Chỉ lấy id (distinct) — không nạp full bản ghi đơn nghỉ.
    on_leave_today = len({row[0] for row in leave_query.distinct().all()})

    if department_id is not None:
        return (
            f"Tổng quan phòng {department_name or ''} hôm nay ({_fmt_date(today)}): "
            f"{total} nhân viên đang làm việc, {on_leave_today} người đang nghỉ phép."
        )
    total_departments = Department.query.count()
    breakdown = "; ".join(
        f"{name} {n} người" for _id, name, n in (
            db.session.query(Department.id, Department.name,
                             func.count(Employee.id))
            .join(Employee, Employee.department_id == Department.id)
            .filter(Employee.status != Employee.STATUS_RESIGNED)
            .group_by(Department.id, Department.name).all()))
    return (
        f"Tổng quan công ty hôm nay ({_fmt_date(today)}): {total} nhân viên "
        f"đang làm việc thuộc {total_departments} phòng ban "
        f"({breakdown}), {on_leave_today} người đang nghỉ phép."
    )


def _manager_department_ids(employee) -> list[int]:
    """Phòng mà manager quản lý (Department.manager_id); rơi về phòng của
    chính mình khi chưa được gắn làm quản lý phòng nào."""
    if employee is None:
        return []
    ids = [d.id for d in Department.query.filter_by(manager_id=employee.id).all()]
    if not ids and employee.department_id:
        ids = [employee.department_id]
    return ids


def tool_department_headcount(user, **_args) -> str:
    """Sĩ số từng phòng — số liệu tổng hợp, không chứa dữ liệu cá nhân.

    admin/hr: toàn công ty, chi tiết từng phòng. manager: các phòng mình
    quản lý + tổng công ty. employee: tổng công ty + phòng của mình.
    """
    role = getattr(user, "role", "employee")
    employee = _employee_of(user)
    rows = (db.session.query(Department.id, Department.name,
                             func.count(Employee.id))
            .join(Employee, Employee.department_id == Department.id)
            .filter(Employee.status != Employee.STATUS_RESIGNED)
            .group_by(Department.id, Department.name)
            .order_by(func.count(Employee.id).desc(), Department.name)
            .all())
    total = sum(n for _, _, n in rows)
    by_id = {dept_id: (name, n) for dept_id, name, n in rows}

    if role in ("admin", "hr"):
        lines = [f"Sĩ số công ty: {total} nhân viên đang làm việc "
                 f"thuộc {len(rows)} phòng ban:"]
        for _dept_id, name, n in rows:
            lines.append(f"- {name}: {n} người.")
        return "\n".join(lines)

    if role == "manager":
        if employee is None:
            return _NO_PROFILE_TEXT
        dept_ids = _manager_department_ids(employee)
        lines = [f"Sĩ số các phòng bạn quản lý (tổng công ty {total} người):"]
        for dept_id in dept_ids:
            name, n = by_id.get(dept_id, ("—", 0))
            lines.append(f"- {name}: {n} người.")
        return "\n".join(lines)

    if employee is None:
        return _NO_PROFILE_TEXT
    own = by_id.get(employee.department_id)
    own_text = (f"phòng {own[0]} của bạn có {own[1]} người"
                if own else "bạn chưa được gắn vào phòng ban nào")
    return (f"Công ty hiện có {total} nhân viên đang làm việc; "
            f"{own_text}.")


def tool_holidays(user, year=None, **_args) -> str:
    """Ngày lễ của 1 năm — lịch chung của công ty, mọi role đều xem được."""
    today = _today()
    year = int(year) if year else today.year
    first = date(year, 1, 1)
    next_first = date(year + 1, 1, 1)
    rows = (Holiday.query
            .filter(Holiday.date >= first, Holiday.date < next_first)
            .order_by(Holiday.date).all())
    if not rows:
        return f"Năm {year} chưa có ngày lễ nào được cấu hình trong hệ thống."
    lines = [f"Ngày lễ năm {year} ({len(rows)} ngày):"]
    for h in rows:
        lines.append(f"- {_fmt_date(h.date)}: {h.name}.")
    return "\n".join(lines)


def tool_announcements(user, **_args) -> str:
    """5 thông báo mới nhất của công ty — mọi role đều xem được."""
    rows = (Announcement.query
            .order_by(Announcement.is_pinned.desc(),
                      Announcement.created_at.desc(),
                      Announcement.id.desc())
            .limit(5).all())
    if not rows:
        return "Hiện chưa có thông báo nào của công ty."
    lines = ["Thông báo mới nhất của công ty:"]
    for a in rows:
        when = (a.created_at.strftime("%d/%m/%Y")
                if getattr(a, "created_at", None) else "—")
        pin = " [Ghim]" if a.is_pinned else ""
        content = (a.content or "").strip()
        if len(content) > 120:
            content = content[:117] + "..."
        lines.append(f"- {a.title}{pin} ({when}): {content}")
    return "\n".join(lines)


def tool_overtime_summary(user, month=None, year=None, **_args) -> str:
    """Tổng hợp tăng ca 1 tháng theo quyền: employee = của mình;
    manager = nhóm mình; admin/hr = toàn công ty."""
    role = getattr(user, "role", "employee")
    employee = _employee_of(user)
    today = _today()
    month = int(month) if month else today.month
    year = int(year) if year else today.year
    first, next_first = _month_range(year, month)
    query = (OvertimeRequest.query
             .filter(OvertimeRequest.work_date >= first,
                     OvertimeRequest.work_date < next_first))
    if role in ("admin", "hr"):
        scope_text = "toàn công ty"
    elif role == "manager":
        if employee is None:
            return _NO_PROFILE_TEXT
        from app.blueprints.leave import services as leave_services

        ids = sorted(leave_services._team_employee_ids(employee))
        query = query.filter(
            OvertimeRequest.employee_id.in_(ids or [-1]))
        scope_text = "nhóm của bạn"
    else:
        if employee is None:
            return _NO_PROFILE_TEXT
        query = query.filter(OvertimeRequest.employee_id == employee.id)
        scope_text = "của bạn"
    rows = (query.options(selectinload(OvertimeRequest.employee))
            .order_by(OvertimeRequest.work_date.desc()).all())
    approved = [r for r in rows
                if r.status == OvertimeRequest.STATUS_APPROVED]
    pending = [r for r in rows if r.status in (
        OvertimeRequest.STATUS_PENDING,
        OvertimeRequest.STATUS_MANAGER_APPROVED)]
    hours = sum(float(r.hours or 0) for r in approved)
    lines = [f"Tăng ca tháng {month}/{year} {scope_text}: "
             f"{len(approved)} đơn đã duyệt "
             f"({_fmt_days(hours)} giờ), {len(pending)} đơn đang chờ duyệt."]
    if role in ("admin", "hr", "manager") and approved:
        per_person = {}
        for r in approved:
            name = r.employee.full_name if r.employee else "—"
            per_person[name] = per_person.get(name, 0) + float(r.hours or 0)
        for name, h in sorted(per_person.items(),
                              key=lambda kv: -kv[1])[:3]:
            lines.append(f"- {name}: {_fmt_days(h)} giờ đã duyệt.")
    elif role == "employee":
        for r in rows[:5]:
            status = {"pending": "chờ duyệt",
                      "manager_approved": "chờ HR duyệt",
                      "approved": "đã duyệt",
                      "rejected": "bị từ chối"}.get(r.status, r.status)
            lines.append(f"- {_fmt_date(r.work_date)}: "
                         f"{_fmt_days(r.hours)} giờ — {status}.")
    return "\n".join(lines)


def tool_probation_overview(user, **_args) -> str:
    """Danh sách thử việc theo quyền: admin/hr = toàn công ty;
    manager = phòng mình; employee = chỉ hợp đồng của mình."""
    role = getattr(user, "role", "employee")
    employee = _employee_of(user)
    today = _today()
    from app.blueprints.probation import services as probation_services

    if role == "employee":
        if employee is None:
            return _NO_PROFILE_TEXT
        contracts = [c for c in Contract.query.filter_by(
                         employee_id=employee.id,
                         status=Contract.STATUS_ACTIVE).all()
                     if probation_services.is_probation_contract(c)]
        if not contracts:
            return "Bạn hiện không trong thời gian thử việc."
        c = contracts[0]
        if c.end_date is None:
            return (f"Bạn đang trong thời gian thử việc từ "
                    f"{_fmt_date(c.start_date)} (chưa xác định ngày kết thúc).")
        days = (c.end_date - today).days
        if days < 0:
            return (f"Thời gian thử việc của bạn đã hết hạn "
                    f"{_fmt_date(c.end_date)} ({-days} ngày trước) — "
                    "HR sẽ đánh giá và chuyển chính thức.")
        return (f"Bạn đang trong thời gian thử việc, còn {days} ngày "
                f"(kết thúc {_fmt_date(c.end_date)}).")

    try:
        contracts = probation_services._probation_contracts(user)
    except Exception as exc:
        from app.errors import ApiError

        if isinstance(exc, ApiError):
            return exc.message
        raise
    if not contracts:
        return "Hiện không có nhân viên nào đang trong thời gian thử việc."
    # Nạp tên nhân viên 1 lượt thay vì lazy load từng hợp đồng.
    emp_map = {e.id: e for e in Employee.query.filter(
        Employee.id.in_([c.employee_id for c in contracts])).all()}
    expiring = sum(
        1 for c in contracts
        if c.end_date is not None
        and 0 <= (c.end_date - today).days
        <= probation_services.EXPIRING_SOON_DAYS)
    overdue = sum(
        1 for c in contracts
        if c.end_date is not None and (c.end_date - today).days < 0)
    scope_text = ("phòng bạn quản lý" if role == "manager"
                  else "toàn công ty")
    lines = [f"Hiện có {len(contracts)} nhân viên đang thử việc ở "
             f"{scope_text} ({expiring} sắp hết hạn trong "
             f"{probation_services.EXPIRING_SOON_DAYS} ngày, {overdue} quá hạn):"]
    for c in contracts[:10]:
        emp = emp_map.get(c.employee_id)
        name = emp.full_name if emp else f"NV#{c.employee_id}"
        end = _fmt_date(c.end_date) if c.end_date else "không xác định"
        lines.append(f"- {name} — kết thúc thử việc {end}.")
    if len(contracts) > 10:
        lines.append(f"... và {len(contracts) - 10} người nữa "
                     "(xem chi tiết ở trang Thử việc).")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Tool 12: Báo cáo thống kê điều hành tổng hợp (DB thật theo quyền)
# ---------------------------------------------------------------------------

def _scoped_employee_ids(user) -> tuple[list[int] | None, list[int] | None, str]:
    """Trả (employee_ids | None=toàn công ty, dept_ids | None=toàn công ty, nhãn phạm vi)."""
    role = getattr(user, "role", None)
    if role in ("admin", "hr"):
        return None, None, "toàn công ty"
    if role == "manager":
        me = _employee_of(user)
        if me is None:
            return [], [], "phòng ban của bạn"
        dept_ids = [d.id for d in Department.query.filter_by(manager_id=me.id).all()]
        if not dept_ids and me.department_id:
            dept_ids = [me.department_id]
        q = Employee.query.filter(Employee.status != "resigned")
        if dept_ids:
            q = q.filter((Employee.department_id.in_(dept_ids)) | (Employee.manager_id == me.id))
        else:
            q = q.filter(Employee.manager_id == me.id)
        return [e.id for e in q.all()], dept_ids, "phòng ban bạn quản lý"
    return [], [], ""


def tool_executive_report(user, question: str = "", **_) -> str:
    """Báo cáo thống kê tổng hợp trực tiếp từ DB (nhân sự, chấm công, phép, hợp đồng, lương, tuyển dụng)."""
    role = getattr(user, "role", None)
    if role not in ("admin", "hr", "manager"):
        return (
            "Báo cáo thống kê tổng hợp chỉ dành cho Quản trị viên, phòng HR và Trưởng phòng. "
            "Bạn có thể hỏi số ngày phép, chấm công hoặc phiếu lương của riêng mình nhé."
        )
    emp_ids, dept_ids, scope_label = _scoped_employee_ids(user)
    today = _today()

    # 1. Nhân sự & phòng ban (ép scope cho manager)
    emp_q = Employee.query.filter(Employee.status != "resigned")
    if emp_ids is not None:
        emp_q = emp_q.filter(Employee.id.in_(emp_ids)) if emp_ids else emp_q.filter(False)
    total_employees = emp_q.count()
    total_departments = len(dept_ids) if dept_ids is not None else Department.query.count()

    # 2. Chấm công hôm nay
    att_q = (
        db.session.query(Attendance.status, func.count(Attendance.id))
        .filter(Attendance.work_date == today)
    )
    if emp_ids is not None:
        att_q = att_q.filter(Attendance.employee_id.in_(emp_ids)) if emp_ids else att_q.filter(False)
    att_counts = dict(att_q.group_by(Attendance.status).all())
    present = att_counts.get("present", 0)
    late = att_counts.get("late", 0)
    on_leave = att_counts.get("on_leave", 0)
    checked_in = present + late

    # 3. Đơn phép chờ duyệt
    leave_q = LeaveRequest.query.filter(
        LeaveRequest.status.in_((LeaveRequest.STATUS_PENDING, LeaveRequest.STATUS_MANAGER_APPROVED))
    )
    if emp_ids is not None:
        leave_q = leave_q.filter(LeaveRequest.employee_id.in_(emp_ids)) if emp_ids else leave_q.filter(False)
    pending_leaves = leave_q.count()

    # 4. Hợp đồng sắp hết hạn trong 30 ngày
    soon = today + timedelta(days=30)
    contract_q = Contract.query.filter(
        Contract.end_date.isnot(None),
        Contract.end_date >= today,
        Contract.end_date <= soon,
    )
    if emp_ids is not None:
        contract_q = contract_q.filter(Contract.employee_id.in_(emp_ids)) if emp_ids else contract_q.filter(False)
    expiring_contracts = contract_q.count()

    lines = [
        f"Tình hình nhân sự {scope_label} tính đến hôm nay ({_fmt_date(today)}) như sau:",
        f"- **Nhân sự đang làm việc:** {total_employees} người ({total_departments} phòng ban)",
        f"- **Chấm công hôm nay:** {checked_in}/{total_employees} đã check-in (đúng giờ: {present}, đi muộn: {late}, nghỉ phép: {on_leave})",
        f"- **Đơn nghỉ phép chờ duyệt:** {pending_leaves} đơn",
        f"- **Hợp đồng sắp hết hạn (30 ngày tới):** {expiring_contracts} hợp đồng",
    ]

    # 5. Quỹ lương kỳ gần nhất (chỉ HR/Admin)
    if role in ("admin", "hr"):
        latest_period = (
            PayrollPeriod.query
            .order_by(PayrollPeriod.year.desc(), PayrollPeriod.month.desc())
            .first()
        )
        if latest_period:
            total_payroll = (
                db.session.query(func.coalesce(func.sum(PayrollItem.total_salary), 0))
                .filter(PayrollItem.period_id == latest_period.id)
                .scalar()
            )
            lines.append(
                f"- **Quỹ lương kỳ gần nhất (T{latest_period.month}/{latest_period.year}):** "
                f"{_fmt_money(total_payroll)}"
            )

    # 6. Tuyển dụng (ép theo phòng ban của manager nếu role=manager)
    job_q = JobPosting.query.filter_by(status=JobPosting.STATUS_OPEN)
    cand_q = Candidate.query
    if dept_ids is not None:
        if dept_ids:
            job_q = job_q.filter(JobPosting.department_id.in_(dept_ids))
            cand_q = cand_q.join(JobPosting, Candidate.job_id == JobPosting.id).filter(
                JobPosting.department_id.in_(dept_ids)
            )
        else:
            job_q = job_q.filter(False)
            cand_q = cand_q.filter(False)
    open_jobs = job_q.count()
    total_candidates = cand_q.count()
    lines.append(f"- **Tuyển dụng:** {open_jobs} vị trí đang mở · {total_candidates} hồ sơ ứng viên")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Tool 13: Thống kê tuyển dụng từ DB
# ---------------------------------------------------------------------------

_CANDIDATE_STATUS_VI = {
    "new": "Mới nộp",
    "reviewing": "Đang sàng lọc",
    "interview": "Phỏng vấn",
    "passed": "Đạt / Đề nghị",
    "rejected": "Từ chối",
}


def tool_recruitment_stats(user, question: str = "", **_) -> str:
    """Thống kê vị trí đang tuyển & phễu ứng viên trực tiếp từ DB (ép scope theo role)."""
    role = getattr(user, "role", None)
    if role not in ("admin", "hr", "manager"):
        return "Thống kê tuyển dụng chỉ hiển thị cho Quản trị viên, phòng HR và Trưởng phòng."

    _, dept_ids, scope_label = _scoped_employee_ids(user)
    open_q = JobPosting.query.filter_by(status=JobPosting.STATUS_OPEN)
    closed_q = JobPosting.query.filter_by(status=JobPosting.STATUS_CLOSED)
    status_q = db.session.query(Candidate.status, func.count(Candidate.id))
    if dept_ids is not None:
        if dept_ids:
            open_q = open_q.filter(JobPosting.department_id.in_(dept_ids))
            closed_q = closed_q.filter(JobPosting.department_id.in_(dept_ids))
            status_q = status_q.join(JobPosting, Candidate.job_id == JobPosting.id).filter(
                JobPosting.department_id.in_(dept_ids)
            )
        else:
            open_q = open_q.filter(False)
            closed_q = closed_q.filter(False)
            status_q = status_q.filter(False)

    open_jobs = open_q.order_by(JobPosting.created_at.desc()).all()
    closed_count = closed_q.count()
    status_rows = status_q.group_by(Candidate.status).all()
    status_map = dict(status_rows)
    total_candidates = sum(status_map.values())

    lines = [
        f"**Thống kê tuyển dụng ({scope_label})**",
        f"- **Tin tuyển dụng:** {len(open_jobs)} đang mở · {closed_count} đã đóng",
        f"- **Tổng ứng viên:** {total_candidates} hồ sơ",
    ]
    if total_candidates > 0:
        funnel = " · ".join(
            f"{_CANDIDATE_STATUS_VI.get(st, st)}: {cnt}"
            for st, cnt in status_rows
        )
        lines.append(f"- **Phễu trạng thái:** {funnel}")
    if open_jobs:
        lines.append("- **Các vị trí đang mở:**")
        for job in open_jobs[:6]:
            lines.append(f"  - {job.title} (chỉ tiêu: {job.quantity})")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Tool 14: Báo cáo thống kê chấm công công ty / phòng ban
# ---------------------------------------------------------------------------

def tool_attendance_report(user, month: int | None = None, year: int | None = None,
                           question: str = "", **_) -> str:
    """Báo cáo thống kê chuyên cần (hôm nay hoặc theo tháng) trực tiếp từ DB."""
    role = getattr(user, "role", None)
    if role not in ("admin", "hr", "manager"):
        return tool_my_attendance(user, month=month, year=year, question=question)

    emp_ids, _, scope_label = _scoped_employee_ids(user)
    today = _today()
    q = db.session.query(Attendance.status, func.count(Attendance.id))
    if emp_ids is not None:
        q = q.filter(Attendance.employee_id.in_(emp_ids)) if emp_ids else q.filter(False)

    if month is not None:
        y = year or today.year
        start = date(y, month, 1)
        end = date(y + 1, 1, 1) if month == 12 else date(y, month + 1, 1)
        q = q.filter(Attendance.work_date >= start, Attendance.work_date < end)
        period_label = f"tháng {month:02d}/{y}"
    else:
        q = q.filter(Attendance.work_date == today)
        period_label = f"hôm nay ({_fmt_date(today)})"

    counts = dict(q.group_by(Attendance.status).all())
    present = counts.get("present", 0)
    late = counts.get("late", 0)
    absent = counts.get("absent", 0)
    on_leave = counts.get("on_leave", 0)
    total_logs = present + late + absent + on_leave
    on_time_rate = round((present / (present + late)) * 100, 1) if (present + late) > 0 else 0.0

    return "\n".join([
        f"**Báo cáo chấm công ({scope_label}) — {period_label}**",
        f"- **Tổng lượt ghi nhận:** {total_logs} lượt",
        f"- **Đúng giờ:** {present} · **Đi muộn:** {late} · **Nghỉ phép:** {on_leave} · **Vắng:** {absent}",
        f"- **Tỷ lệ đúng giờ:** {on_time_rate}%",
    ])


def _build_executive_widget(user) -> dict | None:
    """Dựng payload thẻ thống kê trực quan (KPI + bar phòng ban + bảng NV + link) từ DB thật."""
    role = getattr(user, "role", None)
    if role not in ("admin", "hr", "manager"):
        return None
    emp_ids, dept_ids, scope_label = _scoped_employee_ids(user)
    today = _today()

    emp_q = Employee.query.filter(Employee.status != "resigned")
    if emp_ids is not None:
        emp_q = emp_q.filter(Employee.id.in_(emp_ids)) if emp_ids else emp_q.filter(False)
    total_employees = emp_q.count()
    total_departments = len(dept_ids) if dept_ids is not None else Department.query.count()

    dept_q = (
        db.session.query(Department.name, func.count(Employee.id))
        .outerjoin(
            Employee,
            (Employee.department_id == Department.id) & (Employee.status != "resigned"),
        )
    )
    if emp_ids is not None:
        dept_q = dept_q.filter(Employee.id.in_(emp_ids)) if emp_ids else dept_q.filter(False)
    dept_rows = (
        dept_q.group_by(Department.id, Department.name)
        .order_by(func.count(Employee.id).desc())
        .all()
    )

    att_q = (
        db.session.query(Attendance.status, func.count(Attendance.id))
        .filter(Attendance.work_date == today)
    )
    if emp_ids is not None:
        att_q = att_q.filter(Attendance.employee_id.in_(emp_ids)) if emp_ids else att_q.filter(False)
    att_counts = dict(att_q.group_by(Attendance.status).all())
    checked_in = att_counts.get("present", 0) + att_counts.get("late", 0)

    leave_q = LeaveRequest.query.filter(
        LeaveRequest.status.in_((LeaveRequest.STATUS_PENDING, LeaveRequest.STATUS_MANAGER_APPROVED))
    )
    if emp_ids is not None:
        leave_q = leave_q.filter(LeaveRequest.employee_id.in_(emp_ids)) if emp_ids else leave_q.filter(False)
    pending_leaves = leave_q.count()

    job_q = JobPosting.query.filter_by(status=JobPosting.STATUS_OPEN)
    cand_q = Candidate.query
    if dept_ids is not None:
        if dept_ids:
            job_q = job_q.filter(JobPosting.department_id.in_(dept_ids))
            cand_q = cand_q.join(JobPosting, Candidate.job_id == JobPosting.id).filter(
                JobPosting.department_id.in_(dept_ids)
            )
        else:
            job_q = job_q.filter(False)
            cand_q = cand_q.filter(False)
    open_jobs = job_q.count()
    total_candidates = cand_q.count()

    sample_emps = (
        emp_q.options(joinedload(Employee.department))
        .order_by(Employee.id.desc())
        .limit(6)
        .all()
    )

    bars = []
    for name, cnt in dept_rows:
        if cnt <= 0:
            continue
        pct = round((cnt / total_employees) * 100) if total_employees > 0 else 0
        bars.append({"label": name, "value": f"{cnt} NV", "pct": pct})

    metrics = [
        {"label": "Tổng nhân sự", "value": str(total_employees), "sub": f"{total_departments} phòng ban"},
        {"label": "Check-in hôm nay", "value": f"{checked_in}/{total_employees}", "sub": f"Muộn {att_counts.get('late', 0)} · Phép {att_counts.get('on_leave', 0)}"},
        {"label": "Đơn phép chờ", "value": str(pending_leaves), "sub": "Cần xem xét duyệt"},
        {"label": "Tuyển dụng", "value": f"{open_jobs} vị trí", "sub": f"{total_candidates} hồ sơ ứng viên"},
    ]

    table_rows = [
        [
            e.code or f"NV#{e.id}",
            e.full_name,
            e.department.name if e.department else "—",
            "Đang làm việc" if e.status == "active" else (e.status or "—"),
        ]
        for e in sample_emps
    ]

    return {
        "kind": "analytics",
        "title": f"Thống kê nhân sự ({scope_label})",
        "subtitle": f"Truy vấn trực tiếp DB · {_fmt_date(today)}",
        "metrics": metrics,
        "barsTitle": "Phân bổ nhân sự theo phòng ban",
        "bars": bars,
        "tableTitle": f"Danh sách mẫu ({len(table_rows)}/{total_employees} nhân sự)",
        "table": {
            "columns": ["Mã NV", "Họ và tên", "Phòng ban", "Trạng thái"],
            "rows": table_rows,
        } if table_rows else None,
        "link": {"label": "Xem toàn bộ nhân viên", "to": "/employees"},
    }


def _build_recruitment_widget(user) -> dict | None:
    if getattr(user, "role", None) not in ("admin", "hr", "manager"):
        return None
    _, dept_ids, scope_label = _scoped_employee_ids(user)
    open_q = JobPosting.query.filter_by(status=JobPosting.STATUS_OPEN)
    closed_q = JobPosting.query.filter_by(status=JobPosting.STATUS_CLOSED)
    status_q = db.session.query(Candidate.status, func.count(Candidate.id))
    if dept_ids is not None:
        if dept_ids:
            open_q = open_q.filter(JobPosting.department_id.in_(dept_ids))
            closed_q = closed_q.filter(JobPosting.department_id.in_(dept_ids))
            status_q = status_q.join(JobPosting, Candidate.job_id == JobPosting.id).filter(
                JobPosting.department_id.in_(dept_ids)
            )
        else:
            open_q = open_q.filter(False)
            closed_q = closed_q.filter(False)
            status_q = status_q.filter(False)
    open_jobs = open_q.order_by(JobPosting.created_at.desc()).all()
    closed_count = closed_q.count()
    status_rows = status_q.group_by(Candidate.status).all()
    total = sum(cnt for _, cnt in status_rows)
    bars = [
        {
            "label": _CANDIDATE_STATUS_VI.get(st, st),
            "value": f"{cnt} UV",
            "pct": round((cnt / total) * 100) if total > 0 else 0,
        }
        for st, cnt in status_rows
    ]
    return {
        "kind": "analytics",
        "title": f"Thống kê tuyển dụng ({scope_label})",
        "subtitle": f"Truy vấn trực tiếp DB · {_fmt_date(_today())}",
        "metrics": [
            {"label": "Vị trí đang mở", "value": str(len(open_jobs)), "sub": f"{closed_count} tin đã đóng"},
            {"label": "Tổng ứng viên", "value": str(total), "sub": "Toàn bộ hồ sơ đã nhận"},
        ],
        "barsTitle": "Phễu trạng thái ứng viên",
        "bars": bars,
        "tableTitle": "Vị trí đang tuyển" if open_jobs else None,
        "table": {
            "columns": ["Vị trí tuyển dụng", "Chỉ tiêu", "Trạng thái"],
            "rows": [[j.title, str(j.quantity), "Đang mở"] for j in open_jobs[:5]],
        } if open_jobs else None,
        "link": {"label": "Mở trang Tuyển dụng", "to": "/recruitment"},
    }


def _build_attendance_widget(user, month: int | None = None, year: int | None = None) -> dict | None:
    if getattr(user, "role", None) not in ("admin", "hr", "manager"):
        return None
    emp_ids, _, scope_label = _scoped_employee_ids(user)
    today = _today()
    q = db.session.query(Attendance.status, func.count(Attendance.id))
    if emp_ids is not None:
        q = q.filter(Attendance.employee_id.in_(emp_ids)) if emp_ids else q.filter(False)
    if month is not None:
        y = year or today.year
        start = date(y, month, 1)
        end = date(y + 1, 1, 1) if month == 12 else date(y, month + 1, 1)
        q = q.filter(Attendance.work_date >= start, Attendance.work_date < end)
        period_label = f"Tháng {month:02d}/{y}"
    else:
        q = q.filter(Attendance.work_date == today)
        period_label = f"Hôm nay ({_fmt_date(today)})"
    counts = dict(q.group_by(Attendance.status).all())
    present = counts.get("present", 0)
    late = counts.get("late", 0)
    on_leave = counts.get("on_leave", 0)
    absent = counts.get("absent", 0)
    total = present + late + on_leave + absent
    on_time_rate = round((present / (present + late)) * 100, 1) if (present + late) > 0 else 0.0
    bars = [
        {"label": "Đúng giờ", "value": str(present), "pct": round((present / total) * 100) if total else 0},
        {"label": "Đi muộn", "value": str(late), "pct": round((late / total) * 100) if total else 0},
        {"label": "Nghỉ phép", "value": str(on_leave), "pct": round((on_leave / total) * 100) if total else 0},
        {"label": "Vắng", "value": str(absent), "pct": round((absent / total) * 100) if total else 0},
    ]
    return {
        "kind": "analytics",
        "title": f"Báo cáo chấm công ({scope_label})",
        "subtitle": period_label,
        "metrics": [
            {"label": "Tổng lượt ghi nhận", "value": str(total), "sub": period_label},
            {"label": "Tỷ lệ đúng giờ", "value": f"{on_time_rate}%", "sub": f"{present} đúng giờ · {late} đi muộn"},
        ],
        "barsTitle": "Phân bổ trạng thái chuyên cần",
        "bars": bars,
        "table": None,
        "link": {"label": "Mở bảng Chấm công", "to": "/attendance"},
    }


from app.blueprints.chat.deep_analytics import DEEP_ANALYTICS_TOOLS
from app.blueprints.chat.tools_extra import (
    EXTRA_RICH_TOOLS,
    build_leave_balance_widget,
    build_payslip_widget,
)
from app.blueprints.chat.tools_enterprise import ENTERPRISE_TOOLS
from app.blueprints.chat.tools_modules import MODULE_TOOLS

TOOLS = {
    "leave_balance": tool_my_leave_balance,
    "department_leave_average": tool_department_leave_average,
    "payslip": tool_my_payslip,
    "attendance": tool_my_attendance,
    "who_on_leave": tool_who_on_leave,
    "pending_approvals": tool_my_pending_approvals,
    "team_overview": tool_team_overview,
    "department_headcount": tool_department_headcount,
    "holidays": tool_holidays,
    "announcements": tool_announcements,
    "overtime_summary": tool_overtime_summary,
    "probation_overview": tool_probation_overview,
    "executive_report": tool_executive_report,
    "recruitment_stats": tool_recruitment_stats,
    "attendance_report": tool_attendance_report,
}

ALL_INTENTS = (set(TOOLS) | set(EXTRA_RICH_TOOLS) | set(DEEP_ANALYTICS_TOOLS)
               | set(MODULE_TOOLS) | set(ENTERPRISE_TOOLS))


# ---------------------------------------------------------------------------
# Nhận diện ý định — từ khoá tất định (bản bỏ dấu)
# ---------------------------------------------------------------------------

_MONTH_RE = re.compile(r"thang\s*(\d{1,2})(?:\s*/\s*(\d{4}))?")
_DATE_RE = re.compile(r"(\d{1,2})/(\d{1,2})(?:/(\d{4}))?")


def _parse_month_year(folded: str) -> tuple[int | None, int | None]:
    """Trích (tháng, năm) từ câu hỏi đã bỏ dấu; (None, None) nếu không rõ."""
    today = _today()
    month = year = None
    if "thang nay" in folded:
        month, year = today.month, today.year
    elif "thang truoc" in folded:
        prev = today.replace(day=1) - timedelta(days=1)
        month, year = prev.month, prev.year
    match = _MONTH_RE.search(folded)
    if match:
        candidate = int(match.group(1))
        if 1 <= candidate <= 12:
            month = candidate
            if match.group(2):
                year = int(match.group(2))
            elif year is None:
                year = today.year
    if year is None:
        year_match = re.search(r"nam\s*(\d{4})", folded)
        if year_match:
            year = int(year_match.group(1))
    return month, year


def _parse_leave_date(folded: str) -> date:
    """Ngày cần tra lịch nghỉ: hôm nay/ngày mai/hôm qua/dd/mm — mặc định hôm nay."""
    today = _today()
    if "ngay mai" in folded:
        return today + timedelta(days=1)
    if "hom qua" in folded:
        return today - timedelta(days=1)
    match = _DATE_RE.search(folded)
    if match:
        try:
            return date(int(match.group(3)) if match.group(3) else today.year,
                        int(match.group(2)), int(match.group(1)))
        except ValueError:
            return today
    return today


def detect_intent(question: str) -> tuple[str, dict] | None:
    """Nhận diện ý định bằng từ khoá tiếng Việt (có/không dấu đều khớp).

    Trả (tên tool, kwargs) hoặc None. Thứ tự kiểm tra từ cụ thể tới chung
    để câu như "phòng tôi có ai đang nghỉ hôm nay" rơi vào who_on_leave
    thay vì team_overview. Câu hỏi chính sách thuần ("quy trình xin nghỉ
    phép", "quy định chấm công", "chính sách lương") không khớp tool nào.
    """
    folded = _fold(question)
    month, year = _parse_month_year(folded)
    tokens = set(folded.split())

    if ("ban lam duoc gi" in folded or "lam duoc nhung gi" in folded
            or "tinh nang cua ban" in folded or "kora lam duoc gi" in folded
            or "ban co the lam gi" in folded or "ho tro duoc gi" in folded):
        return "agent_capabilities", {}

    # Module mới (kỷ luật/tài liệu/onboarding/...): câu hỏi quy chế thuần
    # ("quy định kỷ luật thế nào") vẫn nhường RAG, chỉ bắt câu tra dữ liệu.
    _policy_only = any(k in folded for k in (
        "quy dinh", "quy che", "chinh sach", "quy trinh", "thu tuc"))
    if not _policy_only:
        # Thống kê số liệu: phân phối/xu hướng/tỷ trọng/bất thường.
        _stats_cue = any(k in folded for k in (
            "thong ke", "phan phoi", "ty trong", "xu huong", "bat thuong",
            "trung vi", "tang giam bao nhieu", "so sanh ky", "theo quy",
            "theo thang", "chiem bao nhieu phan tram",
            "bao nhieu phan tram", "phan tram tong"))
        if _stats_cue and any(k in folded for k in (
                "cham cong", "di muon", "chuyen can", "luong", "quy luong",
                "si so", "nhan su", "nhan vien", "nghi phep", "don nghi",
                "phong dong nhat")):
            _metric = (
                "payroll" if "luong" in folded else
                "attendance" if any(k in folded for k in (
                    "cham cong", "di muon", "chuyen can")) else
                "leave" if any(k in folded for k in ("nghi phep", "don nghi")) else
                "headcount" if any(k in folded for k in (
                    "si so", "co cau nhan su", "nhan vien",
                    "phong dong nhat", "tong so nguoi")) else
                "attendance")
            _months_match = re.search(
                r"(\d{1,2})\s*thang\s*(?:gan nhat|gan day|vua qua)", folded)
            _group = (
                "quarter" if any(k in folded for k in (
                    "theo quy", "tung quy", "moi quy")) else
                "month" if (_months_match or any(k in folded for k in (
                    "theo thang", "tung thang", "moi thang", "hang thang",
                    "xu huong", "so sanh ky"))) else
                "department")
            _stats_kw = {"metric": _metric, "group_by": _group}
            if _months_match:
                _stats_kw["months"] = int(_months_match.group(1))
            return "statistics_report", _stats_kw
        # Agent doanh nghiệp: phân tích/tra cứu cấp tổ chức (cụ thể -> chung)
        if any(k in folded for k in ("so do to chuc", "co cau to chuc",
                                     "quan ly truc tiep cua", "ai quan ly",
                                     "truong phong nao", "cay to chuc")):
            return "org_chart", {}
        if any(k in folded for k in ("khoang trong ky nang", "thieu ky nang",
                                     "ky nang nao thieu", "phu thuoc don",
                                     "skill gap")):
            return "skill_gap_analysis", {}
        if any(k in folded for k in ("ke nhiem", "succession", "nguoi thay the",
                                     "san sang thay the", "du phong lanh dao")):
            return "succession_candidates", {}
        if any(k in folded for k in ("du bao bien dong", "du bao nhan su",
                                     "xu huong nghi viec", "du bao turnover",
                                     "bien dong nhan su sap toi")):
            return "workforce_forecast", {}
        if any(k in folded for k in ("chi phi luong theo phong",
                                     "so sanh chi phi luong", "quy luong tung phong")):
            return "payroll_cost_compare", {"month": month, "year": year}
        if any(k in folded for k in ("suc khoe to chuc", "suc khoe cong ty",
                                     "bao cao dieu hanh tong hop", "org health")):
            return "org_health_report", {}
        if any(k in folded for k in ("su kien sap toi", "lich su kien",
                                     "sap toi co gi", "su kien tuan toi",
                                     "su kien thang toi")):
            return "upcoming_events", {}
        if any(k in folded for k in ("khao sat gan ket", "khao sat nhan vien",
                                     "enps", "survey gan ket")):
            return "engagement_surveys", {}
        if any(k in folded for k in ("ung vien noi bat", "ung vien tot nhat",
                                     "diem khop cv", "top ung vien")):
            return "top_candidates", {}
        if any(k in folded for k in ("nhat ky kiem toan", "audit log",
                                     "lich su thao tac nhay cam", "ai da thao tac")):
            return "audit_activity", {}

        if any(k in folded for k in ("ky luat", "bien ban", "khien trach",
                                     "canh cao cuoi", "dinh chi cong tac")):
            return "disciplinary_records", {}
        if any(k in folded for k in ("offer letter", "thu moi nhan viec",
                                     "offer cua", "cac offer", "trang thai offer")):
            return "offer_letters", {}
        if any(k in folded for k in ("onboarding", "hoi nhap nhan vien moi",
                                     "tien do nhan vien moi", "nhan vien moi dang")):
            return "onboarding_progress", {}
        if any(k in folded for k in ("offboarding", "ban giao nghi viec",
                                     "ban giao khi nghi", "sap nghi viec ban giao")):
            return "offboarding_progress", {}
        if "phong van" in folded and any(k in folded for k in (
                "phien", "diem", "dang dien ra", "ket qua", "ai phong van",
                "tinh hinh", "bao nhieu")):
            return "interview_sessions", {}
        if any(k in folded for k in ("doi ca", "yeu cau doi ca",
                                     "phan ca tuan", "phan ca sap toi",
                                     "ai lam ca", "lich phan ca")):
            return "shift_overview", {}
        if any(k in folded for k in ("ky nang", "skill", "chuyen mon cua",
                                     "ai biet dung", "ai co ky nang")):
            return "employee_skills", {}
        if any(k in folded for k in ("thong bao chua doc", "thong bao cua toi",
                                     "thong bao moi cua toi", "chua doc thong bao")):
            return "my_notifications", {}
        if any(k in folded for k in ("kudos", "ghi nhan gan day",
                                     "khen thuong gan day", "ai duoc khen",
                                     "vinh danh gan day")):
            return "recognition_feed", {}
        if any(k in folded for k in ("tai lieu ho so", "ho so giay to",
                                     "tai lieu sap het han", "bang cap cua",
                                     "chung chi cua", "cccd cua", "tim tai lieu")):
            return "document_search", {}

    # Xuất file báo cáo bất kỳ (Excel / CSV / Word / PDF / JSON)
    if any(k in folded for k in (
        "xuat file", "xuat excel", "xuat csv", "xuat word", "xuat pdf", "xuat json",
        "xuat bao cao", "xuat danh sach", "tai file", "tai bao cao", "export",
    )):
        if any(k in folded for k in ("word", "docx", "doc")):
            fmt = "word"
        elif "csv" in folded:
            fmt = "csv"
        elif any(k in folded for k in ("pdf", "in a4")):
            fmt = "pdf"
        elif "json" in folded:
            fmt = "json"
        else:
            fmt = "excel"

        if any(k in folded for k in ("cham cong", "chuyen can", "di muon")):
            ds = "attendance"
        elif any(k in folded for k in ("luong", "payslip", "thu nhap")):
            ds = "payroll"
        elif any(k in folded for k in ("nghi phep", "don phep")):
            ds = "leave"
        elif "hop dong" in folded:
            ds = "contracts"
        elif any(k in folded for k in ("tuyen dung", "ung vien")):
            ds = "recruitment"
        elif any(k in folded for k in ("rui ro", "nghi viec", "attrition")):
            ds = "attrition"
        elif any(k in folded for k in ("tai san", "thiet bi")):
            ds = "assets"
        elif any(k in folded for k in ("dao tao", "khoa hoc")):
            ds = "training"
        else:
            ds = "employees"
        return "export_file", {"dataset": ds, "fmt": fmt, "month": month, "year": year}

    if "so sanh" in folded and "phong" in folded:
        return "department_compare", {}
    if any(k in folded for k in ("lich su nghi", "lich su don nghi", "cac don nghi cua",
                                 "da nghi nhung ngay nao", "nghi phep cua")):
        return "employee_leave_history", {}

    if ("rui ro nghi viec" in folded or "nguy co nghi viec" in folded
            or "attrition" in folded or "ai co nguy co nghi" in folded
            or "phan tich nghi viec" in folded):
        return "attrition_risk", {}

    if ("hop dong sap het han" in folded or "hop dong het han" in folded
            or "sap het han hop dong" in folded or "hop dong cua toi" in folded
            or "xem hop dong" in folded or "tinh trang hop dong" in folded
            or "het han hdld" in folded or "hdld sap het" in folded
            or ("hdld" in folded and "het han" in folded)
            or ("sap het han" in folded and "hop dong" in folded)):
        return "expiring_contracts", {}

    if ("tra cuu nhan vien" in folded or "ho so nhan vien" in folded
            or "thong tin nhan vien" in folded or "tim nhan vien" in folded
            or "ho so cua toi" in folded or "thong tin ca nhan cua toi" in folded):
        return "employee_lookup", {}

    if ("tai san" in folded or "thiet bi duoc cap" in folded
            or "thiet bi dang giu" in folded or "laptop cua toi" in folded
            or "thong ke thiet bi" in folded):
        return "assets_overview", {}

    if ("khoa hoc" in folded or "dao tao" in folded or "tien do hoc" in folded):
        return "training_overview", {}

    if any(k in folded for k in ("hieu suat tot", "top nhan vien", "nhan vien xuat sac",
                                 "xep hang nhan vien", "hieu suat cao nhat",
                                 "lam viec tot nhat", "top hieu suat")):
        return "top_performers", {}
    if ("okr" in folded or "kpi" in folded or "diem danh gia" in folded
            or "hieu suat" in folded or "muc tieu cua toi" in folded):
        return "performance_overview", {}

    if ("diem thuong" in folded or "bang xep hang" in folded
            or "doi qua" in folded or "leaderboard" in folded or "bxh" in tokens):
        return "rewards_leaderboard", {}

    if ("sinh nhat" in folded or "nhan vien moi thang" in folded
            or "cot moc thang" in folded):
        return "birthdays_milestones", {}

    if ("lich ca" in folded or "ca lam viec cua toi" in folded
            or "tuan nay lam ca" in folded or "ca tuan nay" in folded):
        return "my_schedule", {}

    # Deep SQL Analytics (ưu tiên trước tool cơ bản để bắt đúng câu hỏi phân tích sâu)
    if (("phan tich luong" in folded or "quy luong theo phong" in folded
            or "luong theo phong ban" in folded or "so sanh luong" in folded
            or "luong trung binh" in folded or "trung vi luong" in folded
            or "tong quy luong" in folded or "chi phi luong" in folded)
            and "cua toi" not in folded):
        return "payroll_deep_analytics", {"month": month, "year": year}

    if (("chua check" in folded or "chua cham cong" in folded or "di muon nhieu nhat" in folded
            or "top di muon" in folded or "top tang ca" in folded or "ot nhieu nhat" in folded
            or "cham cong theo phong" in folded or "chuyen can theo phong" in folded
            or "phan tich cham cong" in folded or "phan tich chuyen can" in folded)
            and "cua toi" not in folded):
        return "attendance_deep_analytics", {"month": month, "year": year}

    if (re.search(r"luong\s*(tren|>=|>|tu|duoi|<=|<)\s*\d+", folded)
            or re.search(r"vao lam nam\s*\d{4}", folded)
            or "chua co hop dong" in folded or "thieu hop dong" in folded
            or "tham nien" in folded or "turnover" in folded or "ty le nghi viec" in folded
            or "co cau nhan su" in folded or "co cau gioi tinh" in folded
            or "so sanh phong ban" in folded or "so sanh cac phong" in folded
            or "phan tich nhan su" in folded):
        return "workforce_deep_analytics", {}

    if ("bao cao thong ke" in folded or "thong ke tong hop" in folded
            or "bao cao tong hop" in folded or "bao cao dieu hanh" in folded
            or "thong ke nhan su" in folded or "thong ke toan cong ty" in folded
            or "bao cao nhan su" in folded
            or (("thong ke" in folded or "bao cao" in folded or "tong hop" in folded or "danh sach" in folded)
                and ("nhan vien" in folded or "nhan su" in folded or "tat ca" in folded or "toan bo" in folded))):
        return "executive_report", {}

    if ("thong ke tuyen dung" in folded or "bao cao tuyen dung" in folded
            or "tinh hinh tuyen dung" in folded or "bao nhieu ung vien" in folded
            or "vi tri dang tuyen" in folded or "tin tuyen dung dang mo" in folded
            or ("tuyen dung" in folded and ("vi tri" in folded or "dang mo" in folded))):
        return "recruitment_stats", {}

    if (("bao cao cham cong" in folded or "thong ke cham cong" in folded
            or "ty le di muon" in folded or "chuyen can hom nay" in folded
            or "chuyen can thang" in folded) and "cua toi" not in folded):
        return "attendance_report", {"month": month, "year": year}

    if ("phieu luong" in folded or "thuc linh" in folded
            or "bang luong" in folded or "ai luong cao" in folded
            or ("luong" in folded and ("cua toi" in folded or month is not None))):
        return "payslip", {"month": month, "year": year}

    # Trung bình phép theo phòng là số tổng hợp cấp phòng, không phải
    # số dư phép của chính người hỏi (bug live 01/01/2027).
    if ("phep" in folded and "trung binh" in folded
            and any(k in folded for k in ("phong", "nhan vien", " nv "))):
        return "department_leave_average", {}

    if (("phep" in folded and ("con lai" in folded or "con bao nhieu" in folded
                               or "bao nhieu ngay phep" in folded
                               or "con may ngay phep" in folded))
            or "so du phep" in folded):
        return "leave_balance", {}

    if ("ai dang nghi" in folded or "ai vang" in folded
            or ("ai" in tokens and "nghi" in tokens)):
        return "who_on_leave", {"on_date": _parse_leave_date(folded)}

    if "cham cong" in folded and ("cua toi" in folded or month is not None):
        return "attendance", {"month": month, "year": year}

    if "cho duyet" in folded:
        return "pending_approvals", {}

    if ("ngay le" in folded or "nghi le" in folded
            or "lich nghi le" in folded or "le tet" in folded):
        return "holidays", {"year": year}

    if ("thong bao moi" in folded or "thong bao gan day" in folded
            or "xem thong bao" in folded or "thong bao cong ty" in folded):
        return "announcements", {}

    if ("thu viec" in folded and "he so" not in folded
            and "luong" not in folded):
        return "probation_overview", {}

    if ("tang ca" in folded and "tien" not in folded
            and "luong" not in folded
            and ("don tang ca" in folded or "ai tang ca" in folded
                 or "thong ke" in folded or "tong hop" in folded)):
        return "overtime_summary", {"month": month, "year": year}

    if ("si so tung phong" in folded or "moi phong bao nhieu" in folded
            or "phong nao dong" in folded or "si so cac phong" in folded
            or "chia theo phong" in folded or "theo phong ban the nao" in folded
            or "theo tung phong" in folded or "tung phong ban" in folded):
        return "department_headcount", {}

    if any(k in folded for k in ("phep cua toi con", "phep con lai cua toi",
                                  "con may ngay phep", "so ngay phep con")):
        return "leave_balance", {}

    if "ho so" in folded and any(
            f" {k}" in f" {folded}" for k in ("anh ", "chi ", "ban ")):
        return "employee_lookup", {}

    if ("si so" in folded or "bao nhieu nhan vien" in folded
            or "tong nhan vien" in folded or "nhan su phong" in folded
            or ("phong" in folded and "bao nhieu nguoi" in folded)
            or ("cong ty" in folded and "bao nhieu nguoi" in folded)
            or re.search(r"cong ty co [\d.,]+ nhan vien", folded)):
        return "team_overview", {}

    return None


# ---------------------------------------------------------------------------
# Nhận diện ý định bằng AI (khi provider khả dụng) — chỉ PHÂN LOẠI
# ---------------------------------------------------------------------------

_CLASSIFY_SYSTEM_PROMPT = (
    "Bạn là bộ phân loại ý định cho chatbot HR nội bộ. Đọc câu hỏi của nhân "
    "viên và trả về DUY NHẤT một JSON {\"intent\": ..., \"month\": ..., "
    "\"year\": ...} — không giải thích. intent là một trong: "
    "\"leave_balance\" (hỏi số phép còn lại của bản thân), \"payslip\" (hỏi "
    "phiếu lương/bảng lương — của bản thân, của nhân viên khác, hoặc toàn công ty), \"attendance\" (hỏi tổng hợp chấm công "
    "của bản thân), \"who_on_leave\" (hỏi ai đang nghỉ phép), "
    "\"pending_approvals\" (hỏi đơn đang chờ duyệt), \"team_overview\" (hỏi "
    "sĩ số/tổng quan nhân sự), \"department_headcount\" (hỏi sĩ số từng "
    "phòng ban), \"holidays\" (hỏi ngày lễ trong năm), \"announcements\" "
    "(hỏi thông báo mới của công ty), \"overtime_summary\" (hỏi tổng hợp "
    "tăng ca), \"probation_overview\" (hỏi ai đang thử việc), "
    "\"executive_report\" (thống kê nhân viên/nhân sự/báo cáo tổng hợp công ty), "
    "\"recruitment_stats\" (thống kê tuyển dụng/ứng viên), "
    "\"attendance_report\" (báo cáo chấm công/chuyên cần), "
    "\"attrition_risk\" (phân tích rủi ro/nguy cơ nghỉ việc), "
    "\"expiring_contracts\" (hợp đồng sắp hết hạn hoặc hợp đồng của tôi), "
    "\"employee_lookup\" (tra cứu hồ sơ/thông tin nhân viên theo tên/mã NV/phòng ban), "
    "\"assets_overview\" (tài sản/thiết bị được cấp phát hoặc kho tài sản), "
    "\"training_overview\" (khóa học/đào tạo), "
    "\"performance_overview\" (OKR/KPI/đánh giá hiệu suất), "
    "\"rewards_leaderboard\" (điểm thưởng của người hỏi/đổi quà), "
    "\"birthdays_milestones\" (sinh nhật/nhân viên mới trong tháng), "
    "\"my_schedule\" (lịch ca làm việc tuần này), "
    "\"disciplinary_records\" (biên bản kỷ luật), "
    "\"document_search\" (tài liệu hồ sơ nhân viên), "
    "\"onboarding_progress\" (tiến độ onboarding nhân viên mới), "
    "\"offboarding_progress\" (tiến độ bàn giao nghỉ việc), "
    "\"interview_sessions\" (phiên phỏng vấn AI/điểm phỏng vấn), "
    "\"shift_overview\" (phân ca sắp tới/đổi ca chờ duyệt), "
    "\"employee_skills\" (kỹ năng nhân viên), "
    "\"my_notifications\" (thông báo chưa đọc của mình), "
    "\"offer_letters\" (thư mời nhận việc/offer), "
    "\"recognition_feed\" (kudos/ghi nhận/khen thưởng gần đây), "
    "\"org_chart\" (sơ đồ tổ chức/quản lý trực tiếp), "
    "\"skill_gap_analysis\" (khoảng trống kỹ năng), "
    "\"succession_candidates\" (kế nhiệm nội bộ), "
    "\"workforce_forecast\" (dự báo biến động nhân sự), "
    "\"payroll_cost_compare\" (chi phí lương theo phòng/so sánh kỳ), "
    "\"org_health_report\" (sức khoẻ tổ chức), "
    "\"upcoming_events\" (sự kiện sắp tới), "
    "\"engagement_surveys\" (khảo sát gắn kết), "
    "\"top_candidates\" (danh sách ứng viên/trạng thái tuyển dụng), "
    "\"audit_activity\" (nhật ký kiểm toán), "
    "\"agent_capabilities\" (hỏi trợ lý/agent làm được gì), \"none\" "
    "(mọi câu hỏi khác, đặc biệt là hỏi chính sách/quy chế). month/year là "
    "tháng/năm được nhắc tới trong câu hỏi (số nguyên) hoặc null nếu không nhắc."
)


_WEEKDAY_VI = [
    "Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật",
]

_LIVE_HINT_TOKENS = (
    "luong", "phep", "cham cong", "nghi", "don", "duyet", "si so",
    "nhan vien", "phong", "ngay le", "thong bao", "tang ca", "thu viec",
    "team", "cong ty", "cua toi", "cua minh", "bao cao", "thong ke",
    "tuyen dung", "ung vien", "chuyen can", "hop dong", "rui ro",
    "nguy co", "tai san", "thiet bi", "khoa hoc", "dao tao", "okr",
    "kpi", "hieu suat", "diem thuong", "xep hang", "sinh nhat",
    "lich ca", "ho so", "lam duoc gi", "ky luat", "tai lieu", "onboarding",
    "offboarding", "phong van", "doi ca", "ky nang", "offer", "kudos",
    "khen thuong", "ban giao", "so do to chuc", "ke nhiem", "du bao",
    "suc khoe to chuc", "su kien", "khao sat", "ung vien noi bat",
    "kiem toan", "audit", "khoang trong",
)

_POLICY_HINT_TOKENS = (
    "quy che", "chinh sach", "quy dinh", "huong dan", "phuc loi",
    "phu cap", "bao hiem", "bhxh", "thu tuc", "quy trinh", "dieu khoan",
)


def _quick_datetime_answer(question: str) -> str | None:
    """Trả lời tức thì (<5ms) câu hỏi ngày/thứ/giờ hiện tại theo giờ Việt Nam."""
    folded = _fold(question).strip(" ?!.")
    if any(p in folded for p in (
        "hom nay thu may", "nay thu may", "hom nay ngay may", "nay ngay may",
        "hom nay la ngay bao nhieu", "ngay bao nhieu", "bay gio may gio", "may gio roi",
    )):
        from datetime import datetime
        now = datetime.now(_TZ)
        weekday = _WEEKDAY_VI[now.weekday()]
        return f"Hôm nay là {weekday}, {now.strftime('%d/%m/%Y')} (bây giờ là {now.strftime('%H:%M')}) nhé."
    return None


def _should_use_llm_classifier(question: str) -> bool:
    """Chỉ gọi LLM phân loại ý định tool khi câu hỏi có dấu hiệu tra dữ liệu thật,
    tránh tốn thêm 1 vòng gọi AI (2-4s) cho mọi câu hỏi quy chế hoặc xã giao."""
    folded = _fold(question)
    if any(p in folded for p in _POLICY_HINT_TOKENS):
        return False
    return any(h in folded for h in _LIVE_HINT_TOKENS)


def _classify_with_llm(question: str) -> tuple[str, dict] | None:
    """Nhờ AI phân loại ý định khi từ khoá không khớp; None nếu không được.

    Provider hiện tại (ai_service) chưa có API function/tool-calling —
    chat_completion ép trả JSON nên dùng nó để phân loại. Model CHỈ chọn
    ý định; tool vẫn tự ép scope và tự lấy số liệu thật.
    """
    if not _should_use_llm_classifier(question):
        return None
    try:
        from app import ai_service

        provider = ai_service.get_provider()
    except Exception:
        return None
    if provider is None or not getattr(provider, "is_available", False):
        return None
    try:
        raw = provider.chat_completion(
            _CLASSIFY_SYSTEM_PROMPT, f"Câu hỏi: {question}", max_tokens=128)
        parsed = json.loads(raw)
    except Exception:
        current_app.logger.warning(
            "Chatbot: phân loại ý định bằng AI thất bại, dùng luồng RAG.",
            exc_info=True)
        return None
    if not isinstance(parsed, dict):
        return None
    intent = parsed.get("intent")
    if intent not in ALL_INTENTS:
        return None
    kwargs: dict = {}
    if intent in ("payslip", "attendance"):
        for key in ("month", "year"):
            value = parsed.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                kwargs[key] = value
        if "month" in kwargs and not (1 <= kwargs["month"] <= 12):
            kwargs.pop("month")
    if intent == "who_on_leave":
        kwargs["on_date"] = _parse_leave_date(_fold(question))
    return intent, kwargs


# ---------------------------------------------------------------------------
# Điểm vào duy nhất cho services.ask_question
# ---------------------------------------------------------------------------

def try_answer(user, question: str) -> str | None:
    """Trả câu trả lời từ DỮ LIỆU THẬT (kèm dòng nguồn) hoặc None."""
    rich = try_answer_rich(user, question)
    return rich["answer"] if rich else None


def _executive_report_rich(user) -> tuple[str, dict | None]:
    """Chạy 1 lượt truy vấn DB duy nhất cho cả text lẫn widget (giảm 2x round-trip PostgreSQL)."""
    role = getattr(user, "role", None)
    if role not in ("admin", "hr", "manager"):
        return (
            "Báo cáo thống kê tổng hợp chỉ dành cho Quản trị viên, phòng HR và Trưởng phòng. "
            "Bạn có thể hỏi số ngày phép, chấm công hoặc phiếu lương của riêng mình nhé.",
            None,
        )
    emp_ids, dept_ids, scope_label = _scoped_employee_ids(user)
    today = _today()

    # 1. Nhân sự & phòng ban (1 query GROUP BY cho cả tổng lẫn biểu đồ)
    emp_q = Employee.query.filter(Employee.status != "resigned")
    if emp_ids is not None:
        emp_q = emp_q.filter(Employee.id.in_(emp_ids)) if emp_ids else emp_q.filter(False)

    dept_q = (
        db.session.query(Department.name, func.count(Employee.id))
        .outerjoin(
            Employee,
            (Employee.department_id == Department.id) & (Employee.status != "resigned"),
        )
    )
    if emp_ids is not None:
        dept_q = dept_q.filter(Employee.id.in_(emp_ids)) if emp_ids else dept_q.filter(False)
    dept_rows = (
        dept_q.group_by(Department.id, Department.name)
        .order_by(func.count(Employee.id).desc())
        .all()
    )
    total_employees = sum(cnt for _, cnt in dept_rows)
    total_departments = len(dept_ids) if dept_ids is not None else len(dept_rows)
    if emp_ids is None:
        # Đếm chính xác kể cả NV chưa gắn phòng ban nếu có
        unassigned_cnt = (
            db.session.query(func.count(Employee.id))
            .filter(Employee.status != "resigned", Employee.department_id.is_(None))
            .scalar()
        ) or 0
        total_employees += unassigned_cnt

    # 2. Chấm công hôm nay
    att_q = (
        db.session.query(Attendance.status, func.count(Attendance.id))
        .filter(Attendance.work_date == today)
    )
    if emp_ids is not None:
        att_q = att_q.filter(Attendance.employee_id.in_(emp_ids)) if emp_ids else att_q.filter(False)
    att_counts = dict(att_q.group_by(Attendance.status).all())
    present = att_counts.get("present", 0)
    late = att_counts.get("late", 0)
    on_leave = att_counts.get("on_leave", 0)
    checked_in = present + late

    # 3. Đơn phép chờ duyệt
    leave_q = LeaveRequest.query.filter(
        LeaveRequest.status.in_((LeaveRequest.STATUS_PENDING, LeaveRequest.STATUS_MANAGER_APPROVED))
    )
    if emp_ids is not None:
        leave_q = leave_q.filter(LeaveRequest.employee_id.in_(emp_ids)) if emp_ids else leave_q.filter(False)
    pending_leaves = leave_q.count()

    # 4. Hợp đồng sắp hết hạn trong 30 ngày
    soon = today + timedelta(days=30)
    contract_q = Contract.query.filter(
        Contract.end_date.isnot(None),
        Contract.end_date >= today,
        Contract.end_date <= soon,
    )
    if emp_ids is not None:
        contract_q = contract_q.filter(Contract.employee_id.in_(emp_ids)) if emp_ids else contract_q.filter(False)
    expiring_contracts = contract_q.count()

    lines = [
        f"Tình hình nhân sự {scope_label} tính đến hôm nay ({_fmt_date(today)}) như sau:",
        f"- **Nhân sự đang làm việc:** {total_employees} người ({total_departments} phòng ban)",
        f"- **Chấm công hôm nay:** {checked_in}/{total_employees} đã check-in (đúng giờ: {present}, đi muộn: {late}, nghỉ phép: {on_leave})",
        f"- **Đơn nghỉ phép chờ duyệt:** {pending_leaves} đơn",
        f"- **Hợp đồng sắp hết hạn (30 ngày tới):** {expiring_contracts} hợp đồng",
    ]

    # 5. Quỹ lương kỳ gần nhất + so sánh MoM (chỉ HR/Admin)
    latest_payroll_text = None
    if role in ("admin", "hr"):
        periods = (
            PayrollPeriod.query
            .order_by(PayrollPeriod.year.desc(), PayrollPeriod.month.desc())
            .limit(2)
            .all()
        )
        if periods:
            latest_period = periods[0]
            total_payroll = int(
                db.session.query(func.coalesce(func.sum(PayrollItem.total_salary), 0))
                .filter(PayrollItem.period_id == latest_period.id)
                .scalar() or 0
            )
            mom_txt = ""
            if len(periods) > 1:
                prev_total = int(
                    db.session.query(func.coalesce(func.sum(PayrollItem.total_salary), 0))
                    .filter(PayrollItem.period_id == periods[1].id)
                    .scalar() or 0
                )
                if prev_total > 0:
                    dpct = round((total_payroll - prev_total) * 100 / prev_total, 1)
                    mom_txt = f" ({'+' if dpct >= 0 else ''}{dpct}% vs T{periods[1].month}/{periods[1].year})"
            latest_payroll_text = f"{_fmt_money(total_payroll)}{mom_txt}"
            lines.append(
                f"- **Quỹ lương kỳ gần nhất (T{latest_period.month}/{latest_period.year}):** "
                f"{latest_payroll_text}"
            )

    # 5b. Chuyên cần 30 ngày + trạng thái nhân sự + tuân thủ hợp đồng
    since_30 = today - timedelta(days=29)
    att30_q = db.session.query(Attendance.status, func.count(Attendance.id)).filter(
        Attendance.work_date >= since_30
    )
    if emp_ids is not None:
        att30_q = att30_q.filter(Attendance.employee_id.in_(emp_ids)) if emp_ids else att30_q.filter(False)
    att30_map = dict(att30_q.group_by(Attendance.status).all())
    p30 = att30_map.get("present", 0)
    l30 = att30_map.get("late", 0)
    a30 = att30_map.get("absent", 0)
    d30 = p30 + l30 + a30
    rate_30 = round(p30 * 100 / d30) if d30 else 0

    all_emp_q = Employee.query
    if dept_ids is not None:
        all_emp_q = all_emp_q.filter(Employee.department_id.in_(dept_ids)) if dept_ids else all_emp_q.filter(False)
    resigned_cnt = all_emp_q.filter(Employee.status == Employee.STATUS_RESIGNED).count()
    turnover_pct = round(resigned_cnt * 100 / (total_employees + resigned_cnt), 1) if (total_employees + resigned_cnt) else 0.0

    active_with_contract = db.session.query(func.count(func.distinct(Contract.employee_id))).filter(
        Contract.status == Contract.STATUS_ACTIVE
    )
    if emp_ids is not None:
        active_with_contract = active_with_contract.filter(Contract.employee_id.in_(emp_ids)) if emp_ids else active_with_contract.filter(False)
    has_contract_cnt = int(active_with_contract.scalar() or 0)
    missing_contract_cnt = max(0, total_employees - has_contract_cnt)

    lines.append(
        f"- **Chuyên cần 30 ngày gần nhất:** {rate_30}% đúng giờ ({p30} đúng giờ, {l30} muộn, {a30} vắng)"
    )
    lines.append(
        f"- **Biến động & tuân thủ:** {resigned_cnt} đã nghỉ (turnover {turnover_pct}%) · {missing_contract_cnt} NV thiếu HĐ hiệu lực"
    )

    # 6. Tuyển dụng
    job_q = JobPosting.query.filter_by(status=JobPosting.STATUS_OPEN)
    cand_q = Candidate.query
    if dept_ids is not None:
        if dept_ids:
            job_q = job_q.filter(JobPosting.department_id.in_(dept_ids))
            cand_q = cand_q.join(JobPosting, Candidate.job_id == JobPosting.id).filter(
                JobPosting.department_id.in_(dept_ids)
            )
        else:
            job_q = job_q.filter(False)
            cand_q = cand_q.filter(False)
    open_jobs = job_q.count()
    total_candidates = cand_q.count()
    lines.append(f"- **Tuyển dụng:** {open_jobs} vị trí đang mở · {total_candidates} hồ sơ ứng viên")

    # 7. Danh sách mẫu 6 NV cho widget (dùng chung kết quả trên)
    sample_emps = (
        emp_q.options(joinedload(Employee.department))
        .order_by(Employee.id.desc())
        .limit(6)
        .all()
    )
    bars = [
        {
            "label": name,
            "value": f"{cnt} NV",
            "count": int(cnt),
            "pct": round((cnt / total_employees) * 100) if total_employees > 0 else 0,
        }
        for name, cnt in dept_rows if cnt > 0
    ]
    top_dept = max(bars, key=lambda b: b["count"]) if bars else None
    checkin_rate = round((checked_in / total_employees) * 100) if total_employees > 0 else 0
    insights = []
    if top_dept:
        insights.append(f"Phòng {top_dept['label']} có quy mô lớn nhất ({top_dept['count']} NV, chiếm {top_dept['pct']}% tổng nhân sự).")
    insights.append(f"Chuyên cần 30 ngày đạt {rate_30}% đúng giờ ({p30}/{d30} lượt); hôm nay check-in {checked_in}/{total_employees}.")
    if pending_leaves > 0 or expiring_contracts > 0 or missing_contract_cnt > 0:
        insights.append(
            f"Cần lưu ý: {pending_leaves} đơn phép chờ, {expiring_contracts} HĐ sắp hết hạn (30N), {missing_contract_cnt} NV thiếu HĐ."
        )
    else:
        insights.append("Không có đơn phép tồn đọng, hợp đồng sắp hết hạn hay nhân sự thiếu HĐ.")

    _st_map = {
        "working": "Đang làm",
        "active": "Đang làm",
        "probation": "Thử việc",
        "on_leave": "Nghỉ phép",
        "resigned": "Đã nghỉ",
    }
    table_rows = [
        [
            e.code or f"NV#{e.id}",
            e.full_name,
            e.department.name if e.department else "—",
            _st_map.get(e.status, e.status or "—"),
        ]
        for e in sample_emps
    ]
    widget = {
        "kind": "analytics",
        "title": f"Thống kê nhân sự ({scope_label})",
        "subtitle": f"Truy vấn trực tiếp DB · {_fmt_date(today)}",
        "metrics": [
            {"label": "Tổng nhân sự", "value": str(total_employees), "sub": f"{total_departments} phòng · TO {turnover_pct}%"},
            {"label": "Đúng giờ 30N", "value": f"{rate_30}%", "sub": f"Hôm nay {checked_in}/{total_employees}"},
            {"label": "Đơn phép chờ", "value": str(pending_leaves), "sub": f"HĐ sắp hạn: {expiring_contracts}"},
            {"label": "Tuyển dụng", "value": f"{open_jobs} vị trí", "sub": f"{total_candidates} hồ sơ ứng viên"},
        ],
        "insights": insights,
        "barsTitle": "Phân bổ nhân sự theo phòng ban",
        "bars": bars,
        "tableTitle": f"Danh sách mẫu ({len(table_rows)}/{total_employees} nhân sự)",
        "table": {
            "columns": ["Mã NV", "Họ và tên", "Phòng ban", "Trạng thái"],
            "rows": table_rows,
        } if table_rows else None,
        "link": {"label": "Xem toàn bộ nhân viên", "to": "/employees"},
        "export": {"dataset": "employees", "defaultFormat": "excel"},
    }
    return "\n".join(lines), widget


def _recruitment_stats_rich(user) -> tuple[str, dict | None]:
    role = getattr(user, "role", None)
    if role not in ("admin", "hr", "manager"):
        return "Thống kê tuyển dụng chỉ hiển thị cho Quản trị viên, phòng HR và Trưởng phòng.", None

    _, dept_ids, scope_label = _scoped_employee_ids(user)
    open_q = JobPosting.query.filter_by(status=JobPosting.STATUS_OPEN)
    closed_q = JobPosting.query.filter_by(status=JobPosting.STATUS_CLOSED)
    status_q = db.session.query(Candidate.status, func.count(Candidate.id))
    if dept_ids is not None:
        if dept_ids:
            open_q = open_q.filter(JobPosting.department_id.in_(dept_ids))
            closed_q = closed_q.filter(JobPosting.department_id.in_(dept_ids))
            status_q = status_q.join(JobPosting, Candidate.job_id == JobPosting.id).filter(
                JobPosting.department_id.in_(dept_ids)
            )
        else:
            open_q = open_q.filter(False)
            closed_q = closed_q.filter(False)
            status_q = status_q.filter(False)

    open_jobs = open_q.order_by(JobPosting.created_at.desc()).all()
    closed_count = closed_q.count()
    status_rows = status_q.group_by(Candidate.status).all()
    total = sum(cnt for _, cnt in status_rows)

    lines = [
        f"**Thống kê tuyển dụng ({scope_label})**",
        f"- **Tin tuyển dụng:** {len(open_jobs)} đang mở · {closed_count} đã đóng",
        f"- **Tổng ứng viên:** {total} hồ sơ",
    ]
    if total > 0:
        funnel = " · ".join(f"{_CANDIDATE_STATUS_VI.get(st, st)}: {cnt}" for st, cnt in status_rows)
        lines.append(f"- **Phễu trạng thái:** {funnel}")
    if open_jobs:
        lines.append("- **Các vị trí đang mở:**")
        for job in open_jobs[:6]:
            lines.append(f"  - {job.title} (chỉ tiêu: {job.quantity})")

    bars = [
        {
            "label": _CANDIDATE_STATUS_VI.get(st, st),
            "value": f"{cnt} UV",
            "count": int(cnt),
            "pct": round((cnt / total) * 100) if total > 0 else 0,
        }
        for st, cnt in status_rows
    ]
    widget = {
        "kind": "analytics",
        "title": f"Thống kê tuyển dụng ({scope_label})",
        "subtitle": f"Truy vấn trực tiếp DB · {_fmt_date(_today())}",
        "metrics": [
            {"label": "Vị trí đang mở", "value": str(len(open_jobs)), "sub": f"{closed_count} tin đã đóng"},
            {"label": "Tổng ứng viên", "value": str(total), "sub": "Toàn bộ hồ sơ đã nhận"},
        ],
        "insights": [
            f"Trung bình {round(total / len(open_jobs), 1) if open_jobs else 0} hồ sơ ứng viên trên mỗi vị trí đang mở.",
        ],
        "barsTitle": "Phễu trạng thái ứng viên",
        "bars": bars,
        "tableTitle": "Vị trí đang tuyển" if open_jobs else None,
        "table": {
            "columns": ["Vị trí tuyển dụng", "Chỉ tiêu", "Trạng thái"],
            "rows": [[j.title, str(j.quantity), "Đang mở"] for j in open_jobs[:5]],
        } if open_jobs else None,
        "link": {"label": "Mở trang Tuyển dụng", "to": "/recruitment"},
        "export": {"dataset": "recruitment", "defaultFormat": "excel"},
    }
    return "\n".join(lines), widget


def _attendance_report_rich(user, month: int | None = None, year: int | None = None) -> tuple[str, dict | None]:
    role = getattr(user, "role", None)
    if role not in ("admin", "hr", "manager"):
        return tool_my_attendance(user, month=month, year=year), None

    emp_ids, _, scope_label = _scoped_employee_ids(user)
    today = _today()
    q = db.session.query(Attendance.status, func.count(Attendance.id))
    if emp_ids is not None:
        q = q.filter(Attendance.employee_id.in_(emp_ids)) if emp_ids else q.filter(False)

    if month is not None:
        y = year or today.year
        start = date(y, month, 1)
        end = date(y + 1, 1, 1) if month == 12 else date(y, month + 1, 1)
        q = q.filter(Attendance.work_date >= start, Attendance.work_date < end)
        period_label = f"Tháng {month:02d}/{y}"
    else:
        q = q.filter(Attendance.work_date == today)
        period_label = f"Hôm nay ({_fmt_date(today)})"

    counts = dict(q.group_by(Attendance.status).all())
    present = counts.get("present", 0)
    late = counts.get("late", 0)
    absent = counts.get("absent", 0)
    on_leave = counts.get("on_leave", 0)
    total_logs = present + late + absent + on_leave
    on_time_rate = round((present / (present + late)) * 100, 1) if (present + late) > 0 else 0.0

    text = "\n".join([
        f"**Báo cáo chấm công ({scope_label}) — {period_label}**",
        f"- **Tổng lượt ghi nhận:** {total_logs} lượt",
        f"- **Đúng giờ:** {present} · **Đi muộn:** {late} · **Nghỉ phép:** {on_leave} · **Vắng:** {absent}",
        f"- **Tỷ lệ đúng giờ:** {on_time_rate}%",
    ])
    widget = {
        "kind": "analytics",
        "title": f"Báo cáo chấm công ({scope_label})",
        "subtitle": period_label,
        "metrics": [
            {"label": "Tổng lượt ghi nhận", "value": str(total_logs), "sub": period_label},
            {"label": "Tỷ lệ đúng giờ", "value": f"{on_time_rate}%", "sub": f"{present} đúng giờ · {late} đi muộn"},
        ],
        "barsTitle": "Phân bổ trạng thái chuyên cần",
        "bars": [
            {"label": "Đúng giờ", "value": str(present), "count": int(present), "pct": round((present / total_logs) * 100) if total_logs else 0},
            {"label": "Đi muộn", "value": str(late), "count": int(late), "pct": round((late / total_logs) * 100) if total_logs else 0},
            {"label": "Nghỉ phép", "value": str(on_leave), "count": int(on_leave), "pct": round((on_leave / total_logs) * 100) if total_logs else 0},
            {"label": "Vắng", "value": str(absent), "count": int(absent), "pct": round((absent / total_logs) * 100) if total_logs else 0},
        ],
        "insights": [
            f"Tỷ lệ đi làm đúng giờ đạt {on_time_rate}% ({present} đúng giờ / {late} đi muộn).",
        ],
        "table": None,
        "link": {"label": "Mở bảng Chấm công", "to": "/attendance"},
        "export": {"dataset": "attendance", "defaultFormat": "excel", "month": month, "year": year},
    }
    return text, widget


def try_answer_rich(user, question: str) -> dict | None:
    """Trả {"answer": str, "widget": dict | None} — 1 lượt truy vấn DB duy nhất cho cả text & widget."""
    quick_dt = _quick_datetime_answer(question)
    if quick_dt is not None:
        return {"answer": quick_dt, "widget": None}
    found = detect_intent(question) or _classify_with_llm(question)
    if not found:
        return None
    name, kwargs = found

    def _finish(text: str | None, widget: dict | None, add_source: bool = False):
        if not text or not str(text).strip():
            return None
        answer = str(text).strip()
        return {"answer": answer, "widget": widget}

    if name in DEEP_ANALYTICS_TOOLS:
        try:
            text, widget = DEEP_ANALYTICS_TOOLS[name](user, question=question, **kwargs)
        except Exception:
            current_app.logger.warning(
                "Chatbot: deep analytics tool %s lỗi, chuyển sang luồng RAG.", name, exc_info=True)
            return None
        return _finish(text, widget)

    if name in ENTERPRISE_TOOLS:
        try:
            text, widget = ENTERPRISE_TOOLS[name](user, question=question, **kwargs)
        except Exception:
            current_app.logger.warning(
                "Chatbot: enterprise tool %s lỗi, chuyển sang luồng RAG.", name, exc_info=True)
            return None
        return _finish(text, widget)

    if name in MODULE_TOOLS:
        try:
            text, widget = MODULE_TOOLS[name](user, question=question, **kwargs)
        except Exception:
            current_app.logger.warning(
                "Chatbot: module tool %s lỗi, chuyển sang luồng RAG.", name, exc_info=True)
            return None
        return _finish(text, widget)

    if name in EXTRA_RICH_TOOLS:
        try:
            text, widget = EXTRA_RICH_TOOLS[name](user, question=question, **kwargs)
        except Exception:
            current_app.logger.warning(
                "Chatbot: extra tool %s lỗi, chuyển sang luồng RAG.", name, exc_info=True)
            return None
        return _finish(text, widget, add_source=(name != "agent_capabilities"))

    # Single-pass fast paths (chống query trùng 2 lần trên PostgreSQL/Neon)
    if name == "executive_report":
        try:
            return _finish(*_executive_report_rich(user))
        except Exception:
            current_app.logger.warning("Chatbot: executive_report lỗi.", exc_info=True)
            return None
    if name == "recruitment_stats":
        try:
            return _finish(*_recruitment_stats_rich(user))
        except Exception:
            current_app.logger.warning("Chatbot: recruitment_stats lỗi.", exc_info=True)
            return None
    if name == "attendance_report":
        try:
            return _finish(*_attendance_report_rich(user, month=kwargs.get("month"), year=kwargs.get("year")))
        except Exception:
            current_app.logger.warning("Chatbot: attendance_report lỗi.", exc_info=True)
            return None

    handler = TOOLS.get(name)
    if handler is None:
        return None
    try:
        text = handler(user, question=question, **kwargs)
    except Exception:
        current_app.logger.warning(
            "Chatbot: tool %s lỗi, chuyển sang luồng RAG.", name, exc_info=True)
        return None
    result = _finish(text, None)
    if result is None:
        return None

    widget = None
    try:
        if name in ("team_overview", "department_headcount"):
            widget = _build_executive_widget(user)
        elif name == "payslip" and "chỉ xem được" not in result["answer"]:
            widget = build_payslip_widget(user, month=kwargs.get("month"), year=kwargs.get("year"))
        elif name == "leave_balance":
            widget = build_leave_balance_widget(user)
    except Exception:
        current_app.logger.warning("Chatbot: dựng widget %s thất bại.", name, exc_info=True)
        widget = None

    result["widget"] = widget
    return result
