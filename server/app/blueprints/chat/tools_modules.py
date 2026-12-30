"""Tool đọc phủ các module còn thiếu cho Kora AI (chỉ ĐỌC, không ghi/xoá).

Phủ: kỷ luật, tài liệu hồ sơ, onboarding, offboarding, phỏng vấn AI,
ca làm/đổi ca, kỹ năng, thông báo cá nhân, offer letter, kudos/khen thưởng.
Mỗi tool tự ép RBAC giống API gốc của module:
- employee: chỉ dữ liệu của chính mình (kudos/thông báo: của mình + ghi nhận công khai).
- manager: nhân sự phòng ban/nhóm mình quản lý + chính mình.
- hr/admin: toàn công ty. Offer letter (có lương) chỉ hr/admin như API gốc.
Dữ liệu trống thì nói rõ trống, không bịa.
"""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func
from sqlalchemy.orm import joinedload, selectinload

from app.extensions import db
from app.models import (
    Candidate,
    Department,
    DisciplinaryRecord,
    Employee,
    EmployeeDocument,
    EmployeeSkill,
    InterviewSession,
    JobPosting,
    Kudo,
    Notification,
    OfferLetter,
    OffboardingProcess,
    OnboardingPlan,
    PointsLedger,
    Redemption,
    ShiftAssignment,
    ShiftSwapRequest,
    Skill,
)


def _base():
    from app.blueprints.chat import tools as base
    return base


def _visible_ids(user) -> list[int] | None:
    """None = toàn công ty; list = các employee_id được xem (gồm chính mình)."""
    base = _base()
    role = getattr(user, "role", "employee")
    if role in ("admin", "hr"):
        return None
    me = base._employee_of(user)
    if role == "manager":
        ids, _, _ = base._scoped_employee_ids(user)
        out = set(ids or [])
        if me is not None:
            out.add(me.id)
        return sorted(out)
    return [me.id] if me is not None else []


def _scope_label(user) -> str:
    role = getattr(user, "role", "employee")
    return {"admin": "toàn công ty", "hr": "toàn công ty",
            "manager": "phòng ban bạn quản lý"}.get(role, "của bạn")


def _filter_emp(query, column, ids):
    if ids is None:
        return query
    return query.filter(column.in_(ids)) if ids else query.filter(False)


def _emp_label(emp) -> str:
    if emp is None:
        return "—"
    dept = emp.department.name if getattr(emp, "department", None) else None
    return f"{emp.full_name} ({dept})" if dept else emp.full_name


def _widget(title, subtitle, metrics, columns, rows, link=None):
    return {
        "kind": "analytics",
        "title": title,
        "subtitle": subtitle,
        "metrics": metrics,
        "tableTitle": title if rows else None,
        "table": {"columns": columns, "rows": rows} if rows else None,
        "link": link,
    }


# ---------------------------------------------------------------------------
# 1. Kỷ luật
# ---------------------------------------------------------------------------

_DISC_TYPE_VI = {"verbal": "Khiển trách bằng lời", "written": "Khiển trách văn bản",
                 "final": "Cảnh cáo cuối", "suspension": "Đình chỉ"}
_DISC_SEV_VI = {"low": "Nhẹ", "medium": "Trung bình", "high": "Nghiêm trọng"}


def tool_disciplinary_records(user, query=None, question="", **_args):
    base = _base()
    ids = _visible_ids(user)
    q = (DisciplinaryRecord.query
         .options(joinedload(DisciplinaryRecord.employee).joinedload(Employee.department))
         .join(Employee, DisciplinaryRecord.employee_id == Employee.id))
    q = _filter_emp(q, DisciplinaryRecord.employee_id, ids)
    term = (query or "").strip()
    if term:
        like = f"%{term}%"
        q = q.filter((Employee.full_name.ilike(like)) | (Employee.code.ilike(like))
                     | (DisciplinaryRecord.title.ilike(like)))
    rows = q.order_by(DisciplinaryRecord.issued_date.desc(),
                      DisciplinaryRecord.id.desc()).limit(50).all()
    scope = _scope_label(user)
    if not rows:
        return (f"Chưa có biên bản kỷ luật nào trong phạm vi {scope}"
                + (f" khớp với “{term}”" if term else "") + ".", None)
    active = [r for r in rows if r.status == DisciplinaryRecord.STATUS_ACTIVE]
    lines = [f"**Biên bản kỷ luật ({scope}): {len(rows)} bản ghi, "
             f"{len(active)} đang hiệu lực**"]
    tbl = []
    for r in rows[:10]:
        status = "Đang hiệu lực" if r.status == "active" else "Đã giải quyết"
        lines.append(
            f"- {_emp_label(r.employee)} — {_DISC_TYPE_VI.get(r.type, r.type)} "
            f"({_DISC_SEV_VI.get(r.severity, r.severity)}): {r.title} "
            f"· {base._fmt_date(r.issued_date)} · {status}")
        tbl.append([r.employee.full_name if r.employee else "—",
                    _DISC_TYPE_VI.get(r.type, r.type),
                    _DISC_SEV_VI.get(r.severity, r.severity),
                    base._fmt_date(r.issued_date), status])
    widget = _widget("Biên bản kỷ luật", scope,
                     [{"label": "Tổng bản ghi", "value": str(len(rows)), "sub": scope},
                      {"label": "Đang hiệu lực", "value": str(len(active)), "sub": "Chưa giải quyết"}],
                     ["Nhân viên", "Hình thức", "Mức độ", "Ngày lập", "Trạng thái"], tbl,
                     {"label": "Mở trang Kỷ luật", "to": "/disciplinary"})
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 2. Tài liệu hồ sơ (chỉ metadata, không lộ đường dẫn file/CCCD)
# ---------------------------------------------------------------------------

_DOC_TYPE_VI = {"contract": "Hợp đồng", "cccd": "CCCD", "degree": "Bằng cấp",
                "certificate": "Chứng chỉ", "other": "Khác"}


def tool_document_search(user, query=None, doc_type=None, question="", **_args):
    base = _base()
    ids = _visible_ids(user)
    q = (EmployeeDocument.query
         .options(joinedload(EmployeeDocument.employee).joinedload(Employee.department))
         .join(Employee, EmployeeDocument.employee_id == Employee.id))
    q = _filter_emp(q, EmployeeDocument.employee_id, ids)
    if doc_type in EmployeeDocument.DOC_TYPES:
        q = q.filter(EmployeeDocument.doc_type == doc_type)
    term = (query or "").strip()
    if term:
        like = f"%{term}%"
        q = q.filter((EmployeeDocument.title.ilike(like))
                     | (Employee.full_name.ilike(like))
                     | (Employee.code.ilike(like)))
    rows = q.order_by(EmployeeDocument.created_at.desc()).limit(50).all()
    scope = _scope_label(user)
    if not rows:
        return (f"Không tìm thấy tài liệu hồ sơ nào trong phạm vi {scope}"
                + (f" khớp với “{term}”" if term else "") + ".", None)
    today = base._today()
    expiring = [r for r in rows if r.expiry_date and today <= r.expiry_date <= today + timedelta(days=90)]
    lines = [f"**Tài liệu hồ sơ ({scope}): {len(rows)} tài liệu**"
             + (f", {len(expiring)} sắp hết hạn trong 90 ngày" if expiring else "")]
    tbl = []
    for r in rows[:10]:
        exp = f" · hết hạn {base._fmt_date(r.expiry_date)}" if r.expiry_date else ""
        lines.append(f"- {r.title} — {_DOC_TYPE_VI.get(r.doc_type, r.doc_type)} · "
                     f"{_emp_label(r.employee)}{exp}")
        tbl.append([r.title, _DOC_TYPE_VI.get(r.doc_type, r.doc_type),
                    r.employee.full_name if r.employee else "—",
                    base._fmt_date(r.expiry_date) if r.expiry_date else "—"])
    widget = _widget("Tài liệu hồ sơ", scope,
                     [{"label": "Tài liệu", "value": str(len(rows)), "sub": scope},
                      {"label": "Sắp hết hạn 90 ngày", "value": str(len(expiring)), "sub": "Cần gia hạn"}],
                     ["Tiêu đề", "Loại", "Nhân viên", "Hết hạn"], tbl,
                     {"label": "Mở kho Tài liệu", "to": "/documents"})
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 3-4. Onboarding / Offboarding
# ---------------------------------------------------------------------------

def tool_onboarding_progress(user, query=None, question="", **_args):
    base = _base()
    ids = _visible_ids(user)
    q = (OnboardingPlan.query
         .options(joinedload(OnboardingPlan.employee).joinedload(Employee.department),
                  selectinload(OnboardingPlan.tasks))
         .join(Employee, OnboardingPlan.employee_id == Employee.id))
    q = _filter_emp(q, OnboardingPlan.employee_id, ids)
    term = (query or "").strip()
    if term:
        q = q.filter((Employee.full_name.ilike(f"%{term}%"))
                     | (Employee.code.ilike(f"%{term}%")))
    plans = q.order_by(OnboardingPlan.start_date.desc()).limit(50).all()
    scope = _scope_label(user)
    if not plans:
        return f"Chưa có kế hoạch onboarding nào trong phạm vi {scope}.", None
    today = base._today()
    lines = [f"**Tiến độ onboarding ({scope}): {len(plans)} kế hoạch**"]
    tbl = []
    overdue_total = 0
    for p in plans[:10]:
        tasks = p.tasks or []
        done = sum(1 for t in tasks if t.status in ("done", "verified"))
        overdue = sum(1 for t in tasks
                      if t.status not in ("done", "verified", "skipped")
                      and t.due_date and t.due_date < today)
        overdue_total += overdue
        pct = round(done * 100 / len(tasks)) if tasks else 0
        status = {"in_progress": "Đang thực hiện", "completed": "Hoàn thành",
                  "cancelled": "Đã huỷ"}.get(p.status, p.status)
        lines.append(f"- {_emp_label(p.employee)} — {status}, {done}/{len(tasks)} "
                     f"việc ({pct}%)" + (f", {overdue} việc quá hạn" if overdue else "")
                     + f" · bắt đầu {base._fmt_date(p.start_date)}")
        tbl.append([p.employee.full_name if p.employee else "—", status,
                    f"{done}/{len(tasks)} ({pct}%)", str(overdue)])
    widget = _widget("Tiến độ onboarding", scope,
                     [{"label": "Kế hoạch", "value": str(len(plans)), "sub": scope},
                      {"label": "Việc quá hạn", "value": str(overdue_total), "sub": "Trong danh sách hiển thị"}],
                     ["Nhân viên mới", "Trạng thái", "Tiến độ", "Quá hạn"], tbl,
                     {"label": "Mở trang Onboarding", "to": "/onboarding"})
    return "\n".join(lines), widget


def tool_offboarding_progress(user, query=None, question="", **_args):
    base = _base()
    ids = _visible_ids(user)
    q = (OffboardingProcess.query
         .options(joinedload(OffboardingProcess.employee).joinedload(Employee.department),
                  selectinload(OffboardingProcess.tasks))
         .join(Employee, OffboardingProcess.employee_id == Employee.id))
    q = _filter_emp(q, OffboardingProcess.employee_id, ids)
    term = (query or "").strip()
    if term:
        q = q.filter((Employee.full_name.ilike(f"%{term}%"))
                     | (Employee.code.ilike(f"%{term}%")))
    procs = q.order_by(OffboardingProcess.last_working_day.asc()).limit(50).all()
    scope = _scope_label(user)
    if not procs:
        return f"Chưa có quy trình offboarding/bàn giao nghỉ việc nào trong phạm vi {scope}.", None
    lines = [f"**Offboarding ({scope}): {len(procs)} quy trình**"]
    tbl = []
    for p in procs[:10]:
        tasks = p.tasks or []
        done = sum(1 for t in tasks if t.is_done)
        pct = round(done * 100 / len(tasks)) if tasks else 0
        status = {"in_progress": "Đang bàn giao", "completed": "Hoàn thành",
                  "cancelled": "Đã huỷ"}.get(p.status, p.status)
        lines.append(f"- {_emp_label(p.employee)} — {status}, {done}/{len(tasks)} "
                     f"việc ({pct}%) · ngày làm cuối {base._fmt_date(p.last_working_day)}")
        tbl.append([p.employee.full_name if p.employee else "—", status,
                    f"{done}/{len(tasks)} ({pct}%)",
                    base._fmt_date(p.last_working_day)])
    widget = _widget("Tiến độ offboarding", scope,
                     [{"label": "Quy trình", "value": str(len(procs)), "sub": scope},
                      {"label": "Đang bàn giao",
                       "value": str(sum(1 for p in procs if p.status == "in_progress")),
                       "sub": "Chưa hoàn thành"}],
                     ["Nhân viên", "Trạng thái", "Bàn giao", "Ngày làm cuối"], tbl,
                     {"label": "Mở trang Offboarding", "to": "/offboarding"})
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 5. Phỏng vấn AI (phiên đang chạy / đã chấm điểm)
# ---------------------------------------------------------------------------

def tool_interview_sessions(user, query=None, question="", **_args):
    base = _base()
    role = getattr(user, "role", "employee")
    q = (InterviewSession.query
         .options(joinedload(InterviewSession.job), joinedload(InterviewSession.user))
         .join(JobPosting, InterviewSession.job_id == JobPosting.id))
    if role == "employee":
        q = q.filter(InterviewSession.user_id == user.id)
    elif role == "manager":
        _, dept_ids, _ = base._scoped_employee_ids(user)
        q = q.filter(JobPosting.department_id.in_(dept_ids)) if dept_ids else q.filter(False)
    term = (query or "").strip()
    if term:
        q = q.filter((JobPosting.title.ilike(f"%{term}%"))
                     | (InterviewSession.guest_name.ilike(f"%{term}%")))
    rows = q.order_by(InterviewSession.created_at.desc()).limit(50).all()
    scope = _scope_label(user)
    if not rows:
        return f"Chưa có phiên phỏng vấn AI nào trong phạm vi {scope}.", None
    running = [r for r in rows if r.status == InterviewSession.STATUS_IN_PROGRESS]
    finished = [r for r in rows if r.status == InterviewSession.STATUS_FINISHED]
    scored = [r.overall_score for r in finished if r.overall_score is not None]
    avg = round(sum(scored) / len(scored), 1) if scored else None
    lines = [f"**Phỏng vấn AI ({scope}): {len(rows)} phiên — {len(running)} đang "
             f"diễn ra, {len(finished)} đã hoàn thành**"
             + (f", điểm trung bình {avg}/100" if avg is not None else "")]
    tbl = []
    for r in rows[:10]:
        who = r.guest_name or (r.user.full_name if r.user else "—")
        status = "Đang diễn ra" if r.status == "in_progress" else "Đã hoàn thành"
        score = f"{round(r.overall_score, 1)}/100" if r.overall_score is not None else "—"
        lines.append(f"- {who} · {r.job.title if r.job else '—'} — {status} · điểm {score}")
        tbl.append([who, r.job.title if r.job else "—", status, score])
    widget = _widget("Phỏng vấn AI", scope,
                     [{"label": "Đang diễn ra", "value": str(len(running)), "sub": scope},
                      {"label": "Điểm TB", "value": f"{avg}/100" if avg is not None else "—",
                       "sub": f"{len(finished)} phiên đã chấm"}],
                     ["Ứng viên", "Vị trí", "Trạng thái", "Điểm"], tbl,
                     {"label": "Mở trang Tuyển dụng", "to": "/recruitment"})
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 6. Ca làm + đổi ca (phạm vi rộng hơn my_schedule)
# ---------------------------------------------------------------------------

def tool_shift_overview(user, days=7, question="", **_args):
    base = _base()
    ids = _visible_ids(user)
    today = base._today()
    try:
        span = min(max(int(days or 7), 1), 31)
    except (TypeError, ValueError):
        span = 7
    end = today + timedelta(days=span - 1)
    q = (ShiftAssignment.query
         .options(joinedload(ShiftAssignment.employee),
                  joinedload(ShiftAssignment.shift))
         .filter(ShiftAssignment.work_date >= today,
                 ShiftAssignment.work_date <= end))
    q = _filter_emp(q, ShiftAssignment.employee_id, ids)
    assigns = q.order_by(ShiftAssignment.work_date.asc()).limit(200).all()

    swap_q = (ShiftSwapRequest.query
              .options(joinedload(ShiftSwapRequest.requester),
                       joinedload(ShiftSwapRequest.target))
              .filter(ShiftSwapRequest.status == ShiftSwapRequest.STATUS_PENDING))
    if ids is not None:
        swap_q = swap_q.filter(
            (ShiftSwapRequest.requester_id.in_(ids or [-1]))
            | (ShiftSwapRequest.target_id.in_(ids or [-1])))
    swaps = swap_q.order_by(ShiftSwapRequest.work_date.asc()).limit(20).all()

    scope = _scope_label(user)
    if not assigns and not swaps:
        return (f"{span} ngày tới chưa có phân ca riêng nào trong phạm vi {scope} "
                "và không có yêu cầu đổi ca đang chờ.", None)
    by_shift: dict[str, int] = {}
    for a in assigns:
        name = a.shift.name if a.shift else f"Ca #{a.shift_id}"
        by_shift[name] = by_shift.get(name, 0) + 1
    lines = [f"**Ca làm {span} ngày tới ({scope}): {len(assigns)} lượt phân ca**"]
    if by_shift:
        lines.append("- Theo ca: " + " · ".join(f"{k}: {v}" for k, v in sorted(by_shift.items())))
    tbl = []
    for a in assigns[:10]:
        sh = a.shift
        tr = (f"{sh.start_time.strftime('%H:%M')}–{sh.end_time.strftime('%H:%M')}"
              if sh and sh.start_time and sh.end_time else "—")
        lines.append(f"- {base._fmt_date(a.work_date)} · "
                     f"{a.employee.full_name if a.employee else '—'}: "
                     f"{sh.name if sh else '—'} ({tr})")
        tbl.append([base._fmt_date(a.work_date),
                    a.employee.full_name if a.employee else "—",
                    sh.name if sh else "—", tr])
    if swaps:
        lines.append(f"- **Yêu cầu đổi ca đang chờ duyệt: {len(swaps)}**")
        for s in swaps[:5]:
            lines.append(f"  - {s.requester.full_name if s.requester else '—'} ↔ "
                         f"{s.target.full_name if s.target else '—'} · "
                         f"{base._fmt_date(s.work_date)}")
    widget = _widget("Ca làm & đổi ca", f"{base._fmt_date(today)} – {base._fmt_date(end)}",
                     [{"label": "Lượt phân ca", "value": str(len(assigns)), "sub": scope},
                      {"label": "Đổi ca chờ duyệt", "value": str(len(swaps)), "sub": "Cần xử lý"}],
                     ["Ngày", "Nhân viên", "Ca", "Khung giờ"], tbl,
                     {"label": "Mở trang Ca làm việc", "to": "/shifts"})
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 7. Kỹ năng nhân viên
# ---------------------------------------------------------------------------

def tool_employee_skills(user, query=None, department=None, question="", **_args):
    ids = _visible_ids(user)
    q = (EmployeeSkill.query
         .options(joinedload(EmployeeSkill.employee).joinedload(Employee.department),
                  joinedload(EmployeeSkill.skill))
         .join(Employee, EmployeeSkill.employee_id == Employee.id)
         .join(Skill, EmployeeSkill.skill_id == Skill.id))
    q = _filter_emp(q, EmployeeSkill.employee_id, ids)
    term = (query or "").strip()
    if term:
        like = f"%{term}%"
        q = q.filter((Skill.name.ilike(like)) | (Employee.full_name.ilike(like))
                     | (Employee.code.ilike(like)))
    if department:
        q = q.join(Department, Employee.department_id == Department.id).filter(
            Department.name.ilike(f"%{department}%"))
    rows = q.order_by(EmployeeSkill.level.desc()).limit(100).all()
    scope = _scope_label(user)
    if not rows:
        return (f"Chưa có dữ liệu kỹ năng nào trong phạm vi {scope}"
                + (f" khớp với “{term}”" if term else "") + ".", None)
    by_skill: dict[str, list] = {}
    for r in rows:
        by_skill.setdefault(r.skill.name if r.skill else "—", []).append(r)
    lines = [f"**Kỹ năng nhân viên ({scope}): {len(rows)} lượt ghi nhận, "
             f"{len(by_skill)} kỹ năng**"]
    tbl = []
    for name, items in sorted(by_skill.items(), key=lambda kv: -len(kv[1]))[:8]:
        top = items[0]
        avg = round(sum(i.level or 0 for i in items) / len(items), 1)
        lines.append(f"- **{name}**: {len(items)} người, cấp TB {avg}/5, cao nhất "
                     f"{top.employee.full_name if top.employee else '—'} (cấp {top.level}/5)")
        tbl.append([name, str(len(items)), f"{avg}/5",
                    f"{top.employee.full_name if top.employee else '—'} ({top.level}/5)"])
    widget = _widget("Kỹ năng nhân viên", scope,
                     [{"label": "Lượt ghi nhận", "value": str(len(rows)), "sub": scope},
                      {"label": "Kỹ năng", "value": str(len(by_skill)), "sub": "Đang có người sở hữu"}],
                     ["Kỹ năng", "Số người", "Cấp TB", "Cao nhất"], tbl,
                     {"label": "Mở trang Kỹ năng", "to": "/skills"})
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 8. Thông báo của chính người hỏi
# ---------------------------------------------------------------------------

def tool_my_notifications(user, only_unread=True, question="", **_args):
    q = Notification.query.filter(Notification.user_id == user.id)
    unread = q.filter(Notification.is_read.is_(False)).count()
    if only_unread not in (False, "false", 0):
        q = q.filter(Notification.is_read.is_(False))
    rows = q.order_by(Notification.created_at.desc()).limit(15).all()
    if not rows:
        return ("Bạn không có thông báo chưa đọc nào." if unread == 0
                else f"Bạn có {unread} thông báo chưa đọc.", None)
    lines = [f"**Thông báo của bạn: {unread} chưa đọc**"]
    tbl = []
    for n in rows:
        mark = "chưa đọc" if not n.is_read else "đã đọc"
        lines.append(f"- [{mark}] **{n.title}**"
                     + (f" — {n.content[:160]}" if n.content else ""))
        tbl.append([n.title, mark])
    widget = _widget("Thông báo của bạn", f"{unread} chưa đọc",
                     [{"label": "Chưa đọc", "value": str(unread), "sub": "Cần xem"}],
                     ["Tiêu đề", "Trạng thái"], tbl, None)
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 9. Offer letter (chỉ hr/admin — có lương, khớp API gốc)
# ---------------------------------------------------------------------------

_OFFER_VI = {"draft": "Nháp", "sent": "Đã gửi", "accepted": "Đã chấp nhận",
             "declined": "Đã từ chối", "withdrawn": "Đã thu hồi", "expired": "Hết hạn"}


def tool_offer_letters(user, query=None, question="", **_args):
    base = _base()
    if getattr(user, "role", "employee") not in ("admin", "hr"):
        return ("Thư mời nhận việc (offer letter) chứa thông tin lương nên chỉ "
                "phòng HR và Quản trị viên xem được.", None)
    q = (OfferLetter.query
         .options(joinedload(OfferLetter.candidate), joinedload(OfferLetter.job))
         .join(Candidate, OfferLetter.candidate_id == Candidate.id))
    term = (query or "").strip()
    if term:
        q = q.filter(Candidate.full_name.ilike(f"%{term}%"))
    rows = q.order_by(OfferLetter.created_at.desc()).limit(50).all()
    if not rows:
        return "Chưa có thư mời nhận việc nào trong hệ thống.", None
    today = base._today()
    counts: dict[str, int] = {}
    lines = [f"**Thư mời nhận việc: {len(rows)} offer**"]
    tbl = []
    for o in rows:
        status = o.status
        if status == "sent" and o.deadline and o.deadline < today:
            status = "expired"
        counts[status] = counts.get(status, 0) + 1
        if len(tbl) < 10:
            cand = o.candidate.full_name if o.candidate else "—"
            job = o.job.title if o.job else "—"
            lines.append(f"- {cand} · {job} — {_OFFER_VI.get(status, status)} · "
                         f"lương đề xuất {base._fmt_money(o.salary)}"
                         + (f" · hạn phản hồi {base._fmt_date(o.deadline)}" if o.deadline else ""))
            tbl.append([cand, job, _OFFER_VI.get(status, status),
                        base._fmt_money(o.salary)])
    summary = " · ".join(f"{_OFFER_VI.get(k, k)}: {v}" for k, v in counts.items())
    lines.insert(1, f"- Theo trạng thái: {summary}")
    widget = _widget("Thư mời nhận việc", summary,
                     [{"label": "Tổng offer", "value": str(len(rows)), "sub": "Toàn công ty"},
                      {"label": "Chờ phản hồi", "value": str(counts.get("sent", 0)),
                       "sub": "Đã gửi, chưa hết hạn"}],
                     ["Ứng viên", "Vị trí", "Trạng thái", "Lương đề xuất"], tbl,
                     {"label": "Mở trang Tuyển dụng", "to": "/recruitment"})
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 10. Kudos / khen thưởng gần đây
# ---------------------------------------------------------------------------

def tool_recognition_feed(user, query=None, question="", **_args):
    base = _base()
    ids = _visible_ids(user)
    # Kudos là ghi nhận công khai; employee xem của mình + toàn cảnh gần đây
    # ở mức tổng hợp, chi tiết người nhận giới hạn theo scope.
    q = (Kudo.query
         .options(joinedload(Kudo.to_employee).joinedload(Employee.department),
                  joinedload(Kudo.from_user))
         .join(Employee, Kudo.to_employee_id == Employee.id))
    q = _filter_emp(q, Kudo.to_employee_id, ids)
    term = (query or "").strip()
    if term:
        q = q.filter((Employee.full_name.ilike(f"%{term}%"))
                     | (Kudo.badge.ilike(f"%{term}%")))
    rows = q.order_by(Kudo.created_at.desc()).limit(30).all()

    points_q = db.session.query(func.coalesce(func.sum(PointsLedger.delta), 0))
    points_q = _filter_emp(points_q, PointsLedger.employee_id, ids)
    total_points = int(points_q.scalar() or 0)
    red_q = Redemption.query.filter(Redemption.status == Redemption.STATUS_PENDING)
    red_q = _filter_emp(red_q, Redemption.employee_id, ids)
    pending_red = red_q.count()

    scope = _scope_label(user)
    if not rows and not total_points and not pending_red:
        return f"Chưa có kudos/khen thưởng nào được ghi nhận trong phạm vi {scope}.", None
    lines = [f"**Kudos & khen thưởng ({scope}): {len(rows)} ghi nhận gần đây, "
             f"tổng {total_points} điểm thưởng, {pending_red} yêu cầu đổi quà chờ duyệt**"]
    tbl = []
    for k in rows[:10]:
        giver = k.from_user.full_name if k.from_user else "—"
        lines.append(f"- {_emp_label(k.to_employee)} nhận **{k.badge}** từ {giver}"
                     + (f": “{k.message[:120]}”" if k.message else ""))
        tbl.append([k.to_employee.full_name if k.to_employee else "—", k.badge, giver])
    widget = _widget("Kudos & khen thưởng", scope,
                     [{"label": "Kudos gần đây", "value": str(len(rows)), "sub": scope},
                      {"label": "Điểm thưởng", "value": str(total_points), "sub": "Tổng tích luỹ"},
                      {"label": "Đổi quà chờ", "value": str(pending_red), "sub": "Cần duyệt"}],
                     ["Người nhận", "Huy hiệu", "Từ"], tbl,
                     {"label": "Mở trang Vinh danh", "to": "/engagement"})
    return "\n".join(lines), widget


MODULE_TOOLS = {
    "disciplinary_records": tool_disciplinary_records,
    "document_search": tool_document_search,
    "onboarding_progress": tool_onboarding_progress,
    "offboarding_progress": tool_offboarding_progress,
    "interview_sessions": tool_interview_sessions,
    "shift_overview": tool_shift_overview,
    "employee_skills": tool_employee_skills,
    "my_notifications": tool_my_notifications,
    "offer_letters": tool_offer_letters,
    "recognition_feed": tool_recognition_feed,
}
