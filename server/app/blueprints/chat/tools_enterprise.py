"""Tool agent doanh nghiệp (enterprise HR agent) — chỉ ĐỌC, tự ép RBAC.

Bổ sung lớp phân tích/tra cứu cấp doanh nghiệp theo mẫu Workday Illuminate /
SAP Joule / BambooHR AI: sơ đồ tổ chức, khoảng trống kỹ năng, kế nhiệm
nội bộ, dự báo biến động, chi phí lương theo phòng, sức khoẻ tổ chức,
sự kiện sắp tới, khảo sát gắn kết, hồ sơ ứng viên, nhật ký kiểm toán.
Hành động ghi KHÔNG nằm ở đây — đi qua actions.py (xác nhận 2 bước + audit).
Dữ liệu trống nói rõ trống, số dự báo luôn gắn nhãn ước tính.
"""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import func
from sqlalchemy.orm import joinedload

from app.blueprints.chat.tools_modules import (
    _emp_label,
    _filter_emp,
    _scope_label,
    _visible_ids,
    _widget,
)
from app.extensions import db
from app.blueprints.chat import analytics
from app.models import (
    Attendance,
    AuditLog,
    Candidate,
    CvAnalysis,
    Department,
    DisciplinaryRecord,
    Employee,
    EmployeeSkill,
    Holiday,
    JobPosting,
    Kudo,
    LeaveRequest,
    Objective,
    OffboardingProcess,
    OnboardingPlan,
    OnboardingTask,
    OvertimeRequest,
    PayrollItem,
    PayrollPeriod,
    PerformanceReview,
    Skill,
    Survey,
    SurveyResponse,
)


def _base():
    from app.blueprints.chat import tools as base
    return base


def _role(user) -> str:
    return getattr(user, "role", "employee") or "employee"


def _today() -> date:
    return _base()._today()


def _active_employees(ids):
    q = Employee.query.options(
        joinedload(Employee.department), joinedload(Employee.position),
        joinedload(Employee.manager))
    q = _filter_emp(q, Employee.id, ids)
    return q.filter(Employee.status != Employee.STATUS_RESIGNED).all()


def _fmt_money(v) -> str:
    return f"{int(round(float(v or 0))):,}".replace(",", ".") + " đ"


# ---------------------------------------------------------------------------
# 1. Sơ đồ tổ chức
# ---------------------------------------------------------------------------

def tool_org_chart(user, query=None, department=None, question="", **_args):
    ids = _visible_ids(user)
    emps = _active_employees(ids)
    if not emps:
        return "Chưa có nhân sự nào trong phạm vi của bạn để dựng sơ đồ tổ chức.", None
    term = (department or "").strip()
    if term:
        folded = _base()._fold(term)
        emps = [e for e in emps
                if e.department and folded in _base()._fold(e.department.name)]
        if not emps:
            return f"Không tìm thấy phòng ban khớp “{term}” trong phạm vi của bạn.", None
    by_dept: dict[str, list] = {}
    for e in emps:
        by_dept.setdefault(e.department.name if e.department else "Chưa xếp phòng",
                           []).append(e)
    dept_rows = {d.name: d for d in Department.query.all()}
    lines = [f"**Sơ đồ tổ chức** (phạm vi {_scope_label(user)}, {len(emps)} nhân sự):"]
    rows = []
    for dept_name in sorted(by_dept):
        members = sorted(by_dept[dept_name], key=lambda e: e.full_name)
        dept = dept_rows.get(dept_name)
        manager = dept.manager if dept else None
        lines.append(
            f"- **{dept_name}** — {len(members)} người"
            + (f", trưởng phòng: {manager.full_name}" if manager else ", chưa có trưởng phòng"))
        for e in members[:12]:
            pos = e.position.title if e.position else "—"
            mgr = e.manager.full_name if e.manager else "—"
            rows.append([e.full_name, dept_name, pos, mgr])
        if len(members) > 12:
            lines.append(f"  … và {len(members) - 12} người khác trong phòng.")
    # Span of control: ai đang quản lý trực tiếp nhiều người nhất
    spans = {}
    for e in emps:
        if e.manager_id:
            spans[e.manager_id] = spans.get(e.manager_id, 0) + 1
    if spans:
        by_id = {e.id: e for e in emps}
        top = sorted(spans.items(), key=lambda kv: -kv[1])[:3]
        named = [f"{by_id[mid].full_name} ({n} cấp dưới trực tiếp)"
                 for mid, n in top if mid in by_id]
        if named:
            lines.append("Quản lý trực tiếp đông nhất: " + "; ".join(named) + ".")
    widget = _widget("Sơ đồ tổ chức", f"{len(emps)} nhân sự · {_scope_label(user)}",
                     [{"label": "Nhân sự", "value": len(emps)},
                      {"label": "Phòng ban", "value": len(by_dept)}],
                     ["Nhân viên", "Phòng ban", "Chức danh", "Quản lý trực tiếp"], rows)
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 2. Khoảng trống kỹ năng
# ---------------------------------------------------------------------------

def tool_skill_gap_analysis(user, department=None, question="", **_args):
    ids = _visible_ids(user)
    emps = _active_employees(ids)
    if department:
        folded = _base()._fold(department)
        emps = [e for e in emps
                if e.department and folded in _base()._fold(e.department.name)]
    if not emps:
        return "Chưa có nhân sự trong phạm vi để phân tích kỹ năng.", None
    emp_ids = [e.id for e in emps]
    links = (EmployeeSkill.query.options(joinedload(EmployeeSkill.skill))
             .filter(EmployeeSkill.employee_id.in_(emp_ids)).all())
    if not links:
        return (f"Chưa có dữ liệu kỹ năng cho {len(emps)} nhân sự trong phạm vi "
                f"{_scope_label(user)} — cần cập nhật hồ sơ kỹ năng trước khi "
                "phân tích khoảng trống.", None)
    by_skill: dict[str, list] = {}
    for link in links:
        by_skill.setdefault(link.skill.name, []).append(link)
    covered = {link.employee_id for link in links}
    single_points = [(name, ls[0]) for name, ls in by_skill.items() if len(ls) == 1]
    shallow = [(name, ls) for name, ls in by_skill.items()
               if max(l.level for l in ls) <= 2]
    strong = sorted(by_skill.items(),
                    key=lambda kv: -max(l.level for l in kv[1]))[:5]
    lines = [
        f"**Khoảng trống kỹ năng** ({_scope_label(user)}): {len(by_skill)} kỹ năng "
        f"đã ghi nhận, {len(covered)}/{len(emps)} nhân sự có hồ sơ kỹ năng.",
    ]
    if len(covered) < len(emps):
        lines.append(f"- ⚠️ {len(emps) - len(covered)} nhân sự chưa có dữ liệu kỹ năng "
                     "— khoảng trống thật có thể lớn hơn số liệu dưới đây.")
    if single_points:
        emp_by_id = {e.id: e for e in emps}
        named = "; ".join(
            f"{name} (chỉ {emp_by_id[l.employee_id].full_name}, cấp {l.level}/5)"
            for name, l in single_points[:6] if l.employee_id in emp_by_id)
        lines.append(f"- 🔴 Điểm phụ thuộc đơn (chỉ 1 người nắm): {named}. "
                     "Người này nghỉ là mất năng lực — cần đào tạo dự phòng/kế nhiệm.")
    if shallow:
        lines.append("- 🟠 Kỹ năng còn nông (cấp cao nhất ≤2/5): "
                     + ", ".join(name for name, _ in shallow[:8]) + ".")
    lines.append("- 🟢 Kỹ năng mạnh nhất: "
                 + "; ".join(f"{name} (cấp {max(l.level for l in ls)}/5, {len(ls)} người)"
                             for name, ls in strong) + ".")
    rows = [[name, len(ls), max(l.level for l in ls),
             "Phụ thuộc đơn" if len(ls) == 1 else
             ("Còn nông" if max(l.level for l in ls) <= 2 else "Ổn")]
            for name, ls in sorted(by_skill.items(), key=lambda kv: len(kv[1]))]
    widget = _widget("Khoảng trống kỹ năng", _scope_label(user),
                     [{"label": "Kỹ năng", "value": len(by_skill)},
                      {"label": "Phụ thuộc đơn", "value": len(single_points)},
                      {"label": "Chưa có hồ sơ", "value": len(emps) - len(covered)}],
                     ["Kỹ năng", "Số người", "Cấp cao nhất", "Đánh giá"], rows)
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 3. Dữ kiện kế nhiệm nội bộ — chỉ trình bày dữ kiện gốc theo từng tiêu chí,
#    KHÔNG chấm điểm tổng hợp/xếp hạng/mức sẵn sàng/kế hoạch/mentor gợi ý.
# ---------------------------------------------------------------------------

def _okr_progress(emp_ids):
    """Tiến độ OKR trung bình (%) theo nhân viên từ key results."""
    progress: dict[int, list[float]] = {}
    if not emp_ids:
        return {}
    for obj in Objective.query.filter(Objective.employee_id.in_(emp_ids)).all():
        if not obj.employee_id:
            continue
        for kr in obj.key_results or []:
            target = float(kr.target_value or 0)
            if target:
                progress.setdefault(obj.employee_id, []).append(
                    min(float(kr.current_value or 0) / target, 1.2) * 100)
    return {eid: sum(v) / len(v) for eid, v in progress.items() if v}


def tool_succession_candidates(user, query=None, department=None, question="", **_args):
    """Dữ kiện gốc phục vụ xét kế nhiệm, sắp xếp theo họ tên (trung tính).

    Kora không tự chấm điểm tổng hợp, không xếp hạng, không phân loại mức
    sẵn sàng, không gợi ý kế hoạch phát triển hay người kèm cặp cho từng
    người — HR/quản lý tự đánh giá (gồm nguyện vọng cá nhân) và quyết định.
    (Tên tool giữ nguyên để tương thích định tuyến/widget.)
    """
    if _role(user) == "employee":
        return ("Kế hoạch kế nhiệm là thông tin quản trị — bạn không có quyền xem. "
                "Hãy liên hệ HR/quản lý trực tiếp nếu cần trao đổi lộ trình.", None)
    ids = _visible_ids(user)
    emps = _active_employees(ids)
    if department:
        folded = _base()._fold(department)
        emps = [e for e in emps
                if e.department and folded in _base()._fold(e.department.name)]
    if not emps:
        return "Chưa có nhân sự trong phạm vi để trình bày dữ kiện kế nhiệm.", None
    emp_ids = [e.id for e in emps]
    today = _today()
    since = today - timedelta(days=180)

    reviews = (PerformanceReview.query
               .filter(PerformanceReview.employee_id.in_(emp_ids),
                       PerformanceReview.review_type == "manager",
                       PerformanceReview.score.isnot(None))
               .order_by(PerformanceReview.created_at.desc()).all())
    latest_score: dict[int, float] = {}
    for r in reviews:
        latest_score.setdefault(r.employee_id, float(r.score))
    okr = _okr_progress(emp_ids)

    skill_links = (EmployeeSkill.query.options(joinedload(EmployeeSkill.skill))
                   .filter(EmployeeSkill.employee_id.in_(emp_ids)).all())
    skills_of: dict[int, dict[str, int]] = {}
    for link in skill_links:
        skills_of.setdefault(link.employee_id, {})[link.skill.name] = link.level
    # Kỹ năng đích dùng làm MỐC ĐỐI CHIẾU dữ kiện: kỹ năng của trưởng
    # phòng/quản lý trong phạm vi; không có quản lý thì kỹ năng phổ biến
    # cấp cao trong phạm vi. Chỉ liệt kê khớp/thiếu, không quy thành điểm.
    manager_ids = {e.id for e in emps if e.managed_departments or e.subordinates}
    target_skills: dict[str, int] = {}
    for mid in manager_ids:
        for name, level in skills_of.get(mid, {}).items():
            target_skills[name] = max(target_skills.get(name, 0), level)
    if not target_skills:
        freq: dict[str, list[int]] = {}
        for owned in skills_of.values():
            for name, level in owned.items():
                freq.setdefault(name, []).append(level)
        target_skills = {name: max(levels) for name, levels in
                         sorted(freq.items(), key=lambda kv: -len(kv[1]))[:6]}

    att_rows = (db.session.query(Attendance.employee_id, Attendance.status,
                                 func.count(Attendance.id))
                .filter(Attendance.employee_id.in_(emp_ids),
                        Attendance.work_date >= since)
                .group_by(Attendance.employee_id, Attendance.status).all())
    att: dict[int, dict[str, int]] = {}
    for eid, status, cnt in att_rows:
        att.setdefault(eid, {})[status] = cnt
    discipline: dict[int, int] = {}
    for rec in (DisciplinaryRecord.query
                .filter(DisciplinaryRecord.employee_id.in_(emp_ids),
                        DisciplinaryRecord.status == DisciplinaryRecord.STATUS_ACTIVE)
                .all()):
        discipline[rec.employee_id] = discipline.get(rec.employee_id, 0) + 1
    kudos: dict[int, int] = {}
    leadership_kudos: dict[int, int] = {}
    for kudo in (Kudo.query.filter(Kudo.to_employee_id.in_(emp_ids),
                                   Kudo.created_at >= since).all()):
        kudos[kudo.to_employee_id] = kudos.get(kudo.to_employee_id, 0) + 1
        if kudo.badge == Kudo.BADGE_LEADERSHIP:
            leadership_kudos[kudo.to_employee_id] = \
                leadership_kudos.get(kudo.to_employee_id, 0) + 1

    scope = f"phòng {department}" if department else _scope_label(user)
    emps_sorted = sorted(emps, key=lambda e: (e.full_name or "").casefold())
    shown = emps_sorted[:10]
    no_review = sum(1 for e in emps if latest_score.get(e.id) is None)
    no_skills = sum(1 for e in emps if not skills_of.get(e.id))
    lines = [
        f"**Dữ kiện kế nhiệm nội bộ** ({scope}) — sắp xếp theo họ tên (thứ tự "
        f"trung tính), hiển thị {len(shown)}/{len(emps)} người:",
        "- **Tiêu chí dữ kiện gốc:** điểm review quản lý gần nhất, tiến độ OKR, "
        "kỹ năng ghi nhận so với mốc kỹ năng đích, chấm công/kỷ luật 6 tháng, "
        "thâm niên, kudos, số cấp dưới trực tiếp. Kora không chấm điểm tổng "
        "hợp, không xếp hạng, không phân loại mức sẵn sàng, không gợi ý kế "
        "hoạch phát triển hay người kèm cặp; HR/quản lý tự đánh giá năng lực "
        "thực tế, nguyện vọng cá nhân và tự quyết định bổ nhiệm.",
        f"- **Thiếu dữ liệu trong phạm vi:** {no_review}/{len(emps)} người chưa "
        f"có điểm review quản lý; {no_skills}/{len(emps)} người chưa có hồ sơ kỹ năng.",
    ]
    if target_skills:
        lines.append("- **Mốc kỹ năng đích để đối chiếu** (từ quản lý hiện tại "
                     "trong phạm vi): "
                     + ", ".join(f"{n} cấp {lv}" for n, lv in
                                 list(target_skills.items())[:8]) + ".")
    else:
        lines.append("- Chưa có mốc kỹ năng đích (chưa có dữ liệu kỹ năng của "
                     "quản lý trong phạm vi) nên chỉ liệt kê kỹ năng đã ghi nhận.")

    rows = []
    for e in shown:
        review = latest_score.get(e.id)
        okr_pct = okr.get(e.id)
        owned = skills_of.get(e.id, {})
        missing_data = []
        if review is None:
            missing_data.append("review")
        if okr_pct is None:
            missing_data.append("OKR")
        if not owned:
            missing_data.append("hồ sơ kỹ năng")
        counts = att.get(e.id, {})
        total_att = sum(counts.values())
        if not total_att:
            missing_data.append("chấm công 6 tháng")
        if target_skills:
            matched = [n for n in target_skills if n in owned]
            missing_skills = [n for n in target_skills if n not in owned]
            skill_txt = (f"khớp {len(matched)}/{len(target_skills)} kỹ năng đích"
                         + (f" ({', '.join(matched)})" if matched else "")
                         + (f"; thiếu: {', '.join(missing_skills[:4])}"
                            if missing_skills else ""))
            skill_cell = f"{len(matched)}/{len(target_skills)}"
        elif owned:
            skill_txt = ("kỹ năng ghi nhận: "
                         + ", ".join(f"{n} cấp {lv}" for n, lv in
                                     sorted(owned.items())[:6]))
            skill_cell = f"{len(owned)} kỹ năng"
        else:
            skill_txt = "chưa có hồ sơ kỹ năng"
            skill_cell = "chưa có"
        tenure_y = ((today - e.start_date).days / 365.25) if e.start_date else None
        facts = [
            f"review {review:.0f}/100" if review is not None
            else "review: chưa có điểm",
            f"OKR {okr_pct:.0f}%" if okr_pct is not None else "OKR: chưa có dữ liệu",
            skill_txt,
            (f"vắng {counts.get('absent', 0)}, muộn {counts.get('late', 0)}"
             f"/{total_att} ngày chấm công 6 tháng" if total_att
             else "chưa có dữ liệu chấm công 6 tháng"),
            f"kỷ luật đang hiệu lực: {discipline.get(e.id, 0)}",
            f"thâm niên {tenure_y:.1f} năm" if tenure_y is not None
            else "thâm niên: chưa có ngày vào làm",
            f"{kudos.get(e.id, 0)} kudos/6 tháng "
            f"({leadership_kudos.get(e.id, 0)} kudos lãnh đạo)",
            f"{len(e.subordinates or [])} cấp dưới trực tiếp",
        ]
        if missing_data:
            facts.append("thiếu dữ liệu: " + ", ".join(missing_data))
        lines.append(f"- **{_emp_label(e)}** — " + "; ".join(facts) + ".")
        rows.append([e.full_name,
                     e.department.name if e.department else "—",
                     f"{review:.0f}" if review is not None else "chưa có",
                     f"{okr_pct:.0f}%" if okr_pct is not None else "chưa có",
                     skill_cell,
                     ", ".join(missing_data) if missing_data else "—"])

    # Dữ kiện cơ cấu (không đánh giá ai thay thế được ai): trưởng phòng ghi
    # nhận, kỹ năng/chức danh chỉ 1 người nắm trong phạm vi.
    lines.append("**Dữ kiện cơ cấu cần lưu ý** (không phải đánh giá người thay thế):")
    dept_manager = {}
    for dept in Department.query.all():
        if dept.manager:
            dept_manager[dept.name] = dept.manager
    headcount_by_dept: dict[str, int] = {}
    for e in emps:
        name = e.department.name if e.department else "Chưa xếp phòng"
        headcount_by_dept[name] = headcount_by_dept.get(name, 0) + 1
    for name in sorted(headcount_by_dept):
        manager = dept_manager.get(name)
        lines.append(
            f"- {name}: {headcount_by_dept[name]} nhân sự trong phạm vi; "
            + (f"trưởng phòng ghi nhận: {manager.full_name}."
               if manager else "chưa có trưởng phòng chính thức ghi nhận."))
    skill_holders: dict[str, list] = {}
    for eid, owned in skills_of.items():
        for name in owned:
            skill_holders.setdefault(name, []).append(eid)
    emp_by_id = {e.id: e for e in emps}
    singles = [(name, holders[0]) for name, holders in skill_holders.items()
               if len(holders) == 1]
    if singles:
        lines.append("- Kỹ năng chỉ 1 người nắm trong phạm vi: " + "; ".join(
            f"{name} ({emp_by_id[eid].full_name})"
            for name, eid in singles[:6] if eid in emp_by_id) + ".")
    title_holders: dict[str, list] = {}
    for e in emps:
        if e.position:
            title_holders.setdefault(e.position.title, []).append(e)
    solo_titles = [(t, hs[0]) for t, hs in title_holders.items() if len(hs) == 1]
    if solo_titles:
        lines.append("- Chức danh chỉ 1 người giữ trong phạm vi: " + "; ".join(
            f"{t} ({e.full_name})" for t, e in solo_titles[:6]) + ".")
    widget = _widget("Dữ kiện kế nhiệm nội bộ", scope,
                     [{"label": "Nhân sự trong phạm vi", "value": len(emps)},
                      {"label": "Hiển thị", "value": len(shown)},
                      {"label": "Chưa có review", "value": no_review},
                      {"label": "Chưa có hồ sơ kỹ năng", "value": no_skills}],
                     ["Nhân viên", "Phòng ban", "Review gần nhất", "OKR",
                      "Kỹ năng khớp mốc đích", "Thiếu dữ liệu"],
                     rows)
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 4. Dự báo biến động nhân sự — xu hướng trọng số + mùa vụ + khoảng tin cậy
#    + backtest rolling-origin + gắn cờ tháng chưa hoàn chỉnh
# ---------------------------------------------------------------------------

def _month_starts(today, count):
    starts = []
    cursor = today.replace(day=1)
    for _ in range(count):
        starts.append(cursor)
        cursor = (cursor - timedelta(days=1)).replace(day=1)
    return list(reversed(starts))


def _next_month(m):
    return (m.replace(day=28) + timedelta(days=4)).replace(day=1)


def tool_workforce_forecast(user, question="", **_args):
    if _role(user) == "employee":
        return ("Dự báo biến động nhân sự là phân tích quản trị — bạn không có quyền xem.",
                None)
    ids = _visible_ids(user)
    emps = _active_employees(ids)
    if not emps:
        return "Chưa có nhân sự trong phạm vi để dự báo.", None
    emp_ids = [e.id for e in emps]
    today = _today()
    headcount = len(emps)

    # 12 tháng gần nhất + tháng hiện tại (dở dang, gắn cờ, loại khỏi mô hình).
    starts = _month_starts(today, 13)
    series = []
    for m in starts:
        nxt = _next_month(m)
        counts = dict(db.session.query(Attendance.status, func.count(Attendance.id))
                      .filter(Attendance.employee_id.in_(emp_ids),
                              Attendance.work_date >= m,
                              Attendance.work_date < nxt)
                      .group_by(Attendance.status).all())
        total = sum(counts.values())
        joiners = sum(1 for e in emps if e.start_date and m <= e.start_date < nxt)
        leavers = (OffboardingProcess.query
                   .filter(OffboardingProcess.employee_id.in_(emp_ids),
                           OffboardingProcess.last_working_day >= m,
                           OffboardingProcess.last_working_day < nxt).count())
        leave_days = float(db.session.query(func.coalesce(
            func.sum(LeaveRequest.days_count), 0))
            .filter(LeaveRequest.employee_id.in_(emp_ids),
                    LeaveRequest.status.in_(("approved", "manager_approved")),
                    LeaveRequest.from_date >= m,
                    LeaveRequest.from_date < nxt).scalar() or 0)
        ot_hours = float(db.session.query(func.coalesce(
            func.sum(OvertimeRequest.hours), 0))
            .filter(OvertimeRequest.employee_id.in_(emp_ids),
                    OvertimeRequest.work_date >= m,
                    OvertimeRequest.work_date < nxt).scalar() or 0)
        absent_rate = ((counts.get("absent", 0) + counts.get("on_leave", 0))
                       / total * 100) if total else None
        late_rate = (counts.get("late", 0) / total * 100) if total else None
        series.append({
            "month": m, "records": total, "counts": counts,
            "absent_rate": absent_rate, "late_rate": late_rate,
            "joiners": joiners, "leavers": leavers,
            "leave_days": leave_days, "ot_hours": ot_hours,
            "partial": m == today.replace(day=1),
        })
    # Gắn cờ tháng không dùng được cho mô hình: dở dang, thiếu bản ghi,
    # hoặc bất thường dữ liệu (vắng ~100%, không ai có mặt — lỗi seed/chấm công).
    for s in series:
        flags = []
        if s["partial"]:
            flags.append("tháng hiện tại chưa kết thúc")
        if s["records"] == 0:
            flags.append("không có bản ghi chấm công")
        elif s["records"] < max(20, headcount * 3):
            flags.append(f"ít bản ghi ({s['records']})")
        present = s["counts"].get("present", 0) + s["counts"].get("late", 0)
        if s["records"] and present == 0 and (s["absent_rate"] or 0) >= 90:
            flags.append("bất thường: vắng ~100%, không ai có mặt — nghi lỗi dữ liệu")
        s["flags"] = flags
        s["usable"] = not flags
    usable = [s for s in series if s["usable"]]
    flagged = [s for s in series if s["flags"] and (s["records"] or s["partial"])]

    lines = [f"**Dự báo biến động nhân sự** ({_scope_label(user)}, {headcount} nhân sự) "
             "— ước tính bằng mô hình xu hướng trọng số gần đây"
             + (" + mùa vụ" if len(usable) >= 13 else "")
             + ", khoảng dự báo 80%, kiểm chứng bằng backtest:"]
    if flagged:
        lines.append("- ⚠️ Tháng bị loại khỏi mô hình: " + "; ".join(
            f"{s['month'].month:02d}/{s['month'].year} ({', '.join(s['flags'])})"
            for s in flagged[-3:]) + ".")

    def series_of(key):
        return [float(s[key]) for s in usable], [s["month"].month for s in usable]

    # --- Nghỉ việc quý tới + sĩ số (khoảng, không số giả chính xác) ---
    leaver_vals, leaver_months = series_of("leavers")
    joiner_vals, _ = series_of("joiners")
    if usable:
        fc = analytics.forecast(leaver_vals, leaver_months, horizon=3)
        q_mean = sum(p[0] for p in fc["points"])
        q_low = sum(p[1] for p in fc["points"])
        q_high = sum(p[2] for p in fc["points"])
        # Bất định đếm người (Poisson) cộng thêm vào khoảng mô hình.
        import math as _math
        poisson = 1.2816 * _math.sqrt(max(q_mean, 0.25))
        q_low = max(0.0, q_low - poisson * 0.5)
        q_high = q_high + poisson * 0.5
        # Chưa từng có người nghỉ không có nghĩa quý tới chắc chắn 0:
        # cận trên tối thiểu theo quy tắc sự kiện hiếm (Poisson).
        total_leavers = sum(leaver_vals)
        if total_leavers < 3:
            rare_upper = -_math.log(0.2) / max(len(leaver_vals), 1) * 3
            q_high = max(q_high, _math.ceil(rare_upper))
        bt = analytics.backtest(leaver_vals, leaver_months)
        conf, conf_note = analytics.confidence_label(len(usable), bt["mape"])
        if sum(leaver_vals) < 3 and conf == "khá":
            conf = "trung bình"
            conf_note += ", nhưng rất ít sự kiện nghỉ việc trong lịch sử"
        lines.append(
            f"- Nghỉ việc quý tới: dự báo **{q_low:.0f}–{q_high:.0f} người** "
            f"(kỳ vọng ~{q_mean:.1f}) nếu xu hướng giữ nguyên và chưa tính tuyển mới; "
            f"sĩ số dự kiến **{headcount - q_high:.0f}–{headcount - q_low:.0f} người**.")
        joiner_fc = analytics.forecast(joiner_vals, leaver_months, horizon=3)
        j_mean = sum(p[0] for p in joiner_fc["points"])
        if j_mean >= 0.5:
            lines.append(f"- Nếu nhịp tuyển như xu hướng gần đây (~{j_mean:.0f} người/quý), "
                         f"sĩ số ròng khoảng {headcount - q_high + j_mean:.0f}–"
                         f"{headcount - q_low + j_mean:.0f} người.")
        if bt["n"]:
            mape_txt = f", MAPE {bt['mape']:.0f}%" if bt["mape"] is not None else \
                " (MAPE không tính được vì nhiều tháng 0 người nghỉ)"
            lines.append(f"- Backtest nghỉ việc (rolling-origin {bt['n']} điểm cắt): "
                         f"MAE {bt['mae']:.2f} người/tháng{mape_txt}. "
                         f"Độ tin cậy: **{conf}** ({conf_note}).")
        else:
            lines.append(f"- Chưa backtest được (lịch sử ngắn). Độ tin cậy: **{conf}** "
                         f"({conf_note}) — chỉ dùng định hướng, không chốt kế hoạch cứng.")
    else:
        lines.append("- Chưa có tháng dữ liệu hoàn chỉnh nào để chạy mô hình — "
                     "độ tin cậy thấp, cần tích luỹ thêm chấm công/biến động.")

    # --- Chuyên cần tháng tới + backtest ---
    for key, label in (("absent_rate", "Vắng mặt"), ("late_rate", "Đi muộn")):
        vals, months = series_of(key)
        vals = [v for v in vals if v is not None]
        if len(vals) >= 3:
            fc = analytics.forecast(vals, months[:len(vals)], horizon=1,
                                    floor=0, ceil=100)
            mean, low, high = fc["points"][0]
            bt = analytics.backtest(vals, months[:len(vals)])
            bt_txt = (f" Backtest MAE {bt['mae']:.1f} điểm %"
                      + (f", MAPE {bt['mape']:.0f}%" if bt["mape"] is not None else "")
                      + f" ({bt['n']} điểm cắt)." if bt["n"] else "")
            lines.append(f"- {label} tháng tới: dự báo **{low:.1f}–{high:.1f}%** "
                         f"(kỳ vọng {mean:.1f}%, xu hướng {fc['slope']:+.2f} điểm %/tháng)."
                         + bt_txt)

    # --- Cảnh báo sớm ---
    alerts = []
    if len(usable) >= 4:
        latest, prior = usable[-1], usable[-4:-1]
        for key, label, threshold in (("absent_rate", "vắng mặt", 3.0),
                                      ("late_rate", "đi muộn", 3.0)):
            prior_avg = sum(s[key] or 0 for s in prior) / len(prior)
            delta = (latest[key] or 0) - prior_avg
            if delta >= threshold:
                alerts.append(f"🟠 {label} tháng {latest['month'].month:02d}/"
                              f"{latest['month'].year} tăng {delta:+.1f} điểm % so với "
                              f"TB 3 tháng trước ({prior_avg:.1f}% → {latest[key]:.1f}%)")
        if latest["leavers"] >= 3:
            alerts.append(f"🔴 {latest['leavers']} người nghỉ việc trong tháng "
                          f"{latest['month'].month:02d}/{latest['month'].year}")
        ot_prior = sum(s["ot_hours"] for s in prior) / len(prior)
        if ot_prior and latest["ot_hours"] > ot_prior * 1.5 and latest["ot_hours"] >= 20:
            alerts.append(f"🟠 Tăng ca {latest['ot_hours']:.0f} giờ, gấp "
                          f"{latest['ot_hours'] / ot_prior:.1f} lần TB 3 tháng trước "
                          "— rủi ro quá tải/kiệt sức")
    # Turnover theo phòng 6 tháng
    since = today - timedelta(days=180)
    dept_sizes: dict[str, int] = {}
    for e in emps:
        name = e.department.name if e.department else "Chưa xếp phòng"
        dept_sizes[name] = dept_sizes.get(name, 0) + 1
    dept_leavers: dict[str, int] = {}
    emp_dept = {e.id: (e.department.name if e.department else "Chưa xếp phòng")
                for e in emps}
    for proc in (OffboardingProcess.query
                 .filter(OffboardingProcess.employee_id.in_(emp_ids),
                         OffboardingProcess.last_working_day >= since,
                         OffboardingProcess.last_working_day <= today).all()):
        name = emp_dept.get(proc.employee_id, "—")
        dept_leavers[name] = dept_leavers.get(name, 0) + 1
    for name, cnt in dept_leavers.items():
        size = dept_sizes.get(name, 0)
        if size >= 5 and cnt / size >= 0.15:
            alerts.append(f"🔴 Turnover phòng {name}: {cnt}/{size} người nghỉ/6 tháng "
                          f"({cnt / size * 100:.0f}%)")
    lines.append("- Cảnh báo sớm: " + ("; ".join(alerts) if alerts
                                       else "chưa chỉ số nào vượt ngưỡng bất thường") + ".")
    lines.append("Giả định: xu hướng gần đây giữ nguyên, không biến động tổ chức lớn; "
                 "khoảng dự báo là khoảng 80% — quyết định tuyển dụng/giữ chân vẫn do "
                 "con người chốt với bối cảnh ngoài dữ liệu.")
    rows = [[f"{s['month'].month:02d}/{s['month'].year}",
             f"{s['absent_rate']:.1f}%" if s["absent_rate"] is not None else "—",
             f"{s['late_rate']:.1f}%" if s["late_rate"] is not None else "—",
             s["joiners"], s["leavers"],
             "Loại: " + ", ".join(s["flags"]) if s["flags"] else "Dùng cho mô hình"]
            for s in series if s["records"] or s["joiners"] or s["leavers"]]
    widget = _widget("Dự báo biến động", _scope_label(user),
                     [{"label": "Sĩ số", "value": headcount},
                      {"label": "Tháng hoàn chỉnh", "value": len(usable)}],
                     ["Tháng", "Vắng", "Muộn", "Vào", "Ra", "Trạng thái dữ liệu"], rows)
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 5. Chi phí lương theo phòng / so sánh kỳ
# ---------------------------------------------------------------------------

def tool_payroll_cost_compare(user, month=None, year=None, question="", **_args):
    role = _role(user)
    if role not in ("admin", "hr"):
        return ("Chi phí lương theo phòng ban chỉ dành cho HR và Quản trị "
                "viên (khớp module Payroll) — bạn chỉ xem được phiếu "
                "lương của chính mình.", None)
    periods = (PayrollPeriod.query.order_by(PayrollPeriod.year.desc(),
                                            PayrollPeriod.month.desc()).limit(6).all())
    if month and year:
        periods = [p for p in periods if p.month == month and p.year == year] or periods[:2]
    else:
        periods = periods[:2]
    if not periods:
        return "Chưa có kỳ lương nào trong hệ thống để so sánh chi phí.", None
    ids = _visible_ids(user)
    lines = ["**Chi phí lương theo phòng ban** (tổng thực lĩnh, phạm vi "
             f"{_scope_label(user)}):"]
    rows = []
    totals = []
    for p in periods:
        q = (db.session.query(Department.name,
                              func.sum(PayrollItem.total_salary),
                              func.count(PayrollItem.id))
             .join(Employee, PayrollItem.employee_id == Employee.id)
             .outerjoin(Department, Employee.department_id == Department.id)
             .filter(PayrollItem.period_id == p.id))
        if ids is not None:
            q = q.filter(PayrollItem.employee_id.in_(ids)) if ids else q.filter(False)
        dept_rows = q.group_by(Department.name).all()
        total = sum(float(r[1] or 0) for r in dept_rows)
        totals.append(total)
        lines.append(f"- Kỳ {p.month:02d}/{p.year} ({p.status}): tổng {_fmt_money(total)}")
        for name, amount, cnt in sorted(dept_rows, key=lambda r: -(r[1] or 0)):
            lines.append(f"  · {name or 'Chưa xếp phòng'}: {_fmt_money(amount)} ({cnt} người)")
            rows.append([f"{p.month:02d}/{p.year}", name or "Chưa xếp phòng",
                         _fmt_money(amount), cnt])
    if len(totals) == 2 and totals[1]:
        delta = (totals[0] - totals[1]) / totals[1] * 100
        lines.append(f"- Biến động kỳ mới nhất so với kỳ trước: {delta:+.1f}% "
                     f"({_fmt_money(totals[0] - totals[1])}).")
    lines.append("Lưu ý: phân bổ theo phòng ban hiện tại của nhân viên "
                 "(hệ thống chưa lưu ảnh chụp phòng ban tại thời điểm chốt lương).")
    widget = _widget("Chi phí lương theo phòng", _scope_label(user),
                     [{"label": "Kỳ mới nhất", "value": _fmt_money(totals[0])}],
                     ["Kỳ", "Phòng ban", "Tổng thực lĩnh", "Số người"], rows)
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 6. Sức khoẻ tổ chức
# ---------------------------------------------------------------------------

def tool_org_health_report(user, question="", **_args):
    if _role(user) == "employee":
        return ("Báo cáo sức khoẻ tổ chức là phân tích quản trị — bạn không có quyền xem.",
                None)
    ids = _visible_ids(user)
    emps = _active_employees(ids)
    if not emps:
        return "Chưa có nhân sự trong phạm vi để lập báo cáo.", None
    emp_ids = [e.id for e in emps]
    today = _today()
    since = today - timedelta(days=180)
    leavers = (OffboardingProcess.query
               .filter(OffboardingProcess.employee_id.in_(emp_ids),
                       OffboardingProcess.last_working_day >= since,
                       OffboardingProcess.last_working_day <= today).count())
    turnover = leavers / len(emps) * 100 if emps else 0
    month_start = today.replace(day=1)
    att = dict(db.session.query(Attendance.status, func.count(Attendance.id))
               .filter(Attendance.employee_id.in_(emp_ids),
                       Attendance.work_date >= month_start,
                       Attendance.work_date <= today)
               .group_by(Attendance.status).all())
    total_att = sum(att.values()) or 1
    absence = (att.get("absent", 0) + att.get("on_leave", 0)) / total_att * 100
    late = att.get("late", 0) / total_att * 100
    objectives = (Objective.query.filter(Objective.employee_id.in_(emp_ids)).all()
                  if emp_ids else [])
    okr_progress = []
    for o in objectives:
        krs = o.key_results or []
        for kr in krs:
            target = float(kr.target_value or 0)
            if target:
                okr_progress.append(min(float(kr.current_value or 0) / target, 1.5) * 100)
    okr_avg = sum(okr_progress) / len(okr_progress) if okr_progress else None
    pending_leave = (LeaveRequest.query
                     .filter(LeaveRequest.employee_id.in_(emp_ids),
                             LeaveRequest.status.in_(("pending", "manager_approved")))
                     .count())
    # Điểm tổng hợp 0-100: turnover/absent/late trừ điểm, OKR cộng điểm.
    score = 100 - min(turnover * 2, 30) - min(absence, 25) - min(late, 15)
    if okr_avg is not None:
        score = score * 0.7 + min(okr_avg, 100) * 0.3
    score = max(0, min(100, round(score)))
    band = "Tốt" if score >= 80 else "Ổn định" if score >= 65 else "Cần chú ý"
    lines = [
        f"**Báo cáo sức khoẻ tổ chức** ({_scope_label(user)}): **{score}/100 — {band}**.",
        f"- Sĩ số: {len(emps)} nhân sự; turnover 6 tháng {turnover:.1f}% ({leavers} người nghỉ).",
        f"- Chuyên cần tháng này: vắng {absence:.1f}%, đi muộn {late:.1f}% "
        f"({sum(att.values())} bản ghi).",
        (f"- Tiến độ OKR trung bình: {okr_avg:.0f}% ({len(okr_progress)} key result)."
         if okr_avg is not None else "- Chưa có dữ liệu OKR để chấm thành phần mục tiêu."),
        f"- Đơn nghỉ đang chờ duyệt: {pending_leave}.",
    ]
    risks = []
    if turnover >= 10:
        risks.append("turnover cao")
    if absence >= 10:
        risks.append("vắng mặt nhiều")
    if late >= 10:
        risks.append("đi muộn phổ biến")
    if pending_leave >= 5:
        risks.append("đơn chờ duyệt tồn đọng")
    lines.append("- Điểm cần chú ý: " + (", ".join(risks) if risks else "chưa thấy tín hiệu rủi ro lớn") + ".")
    widget = _widget("Sức khoẻ tổ chức", _scope_label(user),
                     [{"label": "Điểm", "value": f"{score}/100"},
                      {"label": "Sĩ số", "value": len(emps)},
                      {"label": "Turnover 6T", "value": f"{turnover:.1f}%"}],
                     ["Chỉ số", "Giá trị"],
                     [["Sĩ số", len(emps)], ["Turnover 6 tháng", f"{turnover:.1f}%"],
                      ["Vắng mặt tháng này", f"{absence:.1f}%"],
                      ["Đi muộn tháng này", f"{late:.1f}%"],
                      ["OKR trung bình", f"{okr_avg:.0f}%" if okr_avg is not None else "—"],
                      ["Đơn chờ duyệt", pending_leave]])
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 7. Sự kiện sắp tới (hợp nhất các nguồn lịch rời rạc)
# ---------------------------------------------------------------------------

def tool_upcoming_events(user, days=14, question="", **_args):
    try:
        days = min(max(int(days or 14), 1), 60)
    except (TypeError, ValueError):
        days = 14
    ids = _visible_ids(user)
    today = _today()
    until = today + timedelta(days=days)
    events: list[tuple[date, str]] = []
    for h in Holiday.query.filter(Holiday.date >= today, Holiday.date <= until).all():
        events.append((h.date, f"🎌 Ngày lễ: {h.name}"))
    leave_q = (LeaveRequest.query.options(joinedload(LeaveRequest.employee))
               .filter(LeaveRequest.status.in_(("approved", "manager_approved")),
                       LeaveRequest.from_date <= until,
                       LeaveRequest.to_date >= today))
    leave_q = _filter_emp(leave_q, LeaveRequest.employee_id, ids)
    for r in leave_q.all():
        events.append((max(r.from_date, today),
                       f"🏖️ {r.employee.full_name} nghỉ phép "
                       f"{r.from_date:%d/%m}–{r.to_date:%d/%m}"))
    task_q = (OnboardingTask.query
              .join(OnboardingPlan, OnboardingTask.plan_id == OnboardingPlan.id)
              .options(joinedload(OnboardingTask.plan).joinedload(OnboardingPlan.employee))
              .filter(OnboardingTask.status.notin_(OnboardingTask.DONE_STATUSES),
                      OnboardingTask.due_date.isnot(None),
                      OnboardingTask.due_date >= today,
                      OnboardingTask.due_date <= until))
    task_q = _filter_emp(task_q, OnboardingPlan.employee_id, ids)
    for t in task_q.all():
        emp = t.plan.employee if t.plan else None
        events.append((t.due_date,
                       f"🧭 Onboarding: {t.title}"
                       + (f" ({emp.full_name})" if emp else "")))
    for job in JobPosting.query.filter(
            JobPosting.deadline.isnot(None), JobPosting.deadline >= today,
            JobPosting.deadline <= until).all():
        events.append((job.deadline, f"💼 Hạn nộp hồ sơ: {job.title}"))
    for s in Survey.query.filter(Survey.ends_at.isnot(None)).all():
        end_day = s.ends_at.date() if hasattr(s.ends_at, "date") else s.ends_at
        if today <= end_day <= until:
            events.append((end_day, f"📋 Hạn khảo sát: {s.title}"))
    emps = _active_employees(ids)
    for e in emps:
        if not e.date_of_birth:
            continue
        for year in (today.year, today.year + 1):
            try:
                bday = e.date_of_birth.replace(year=year)
            except ValueError:
                continue
            if today <= bday <= until:
                events.append((bday, f"🎂 Sinh nhật {e.full_name}"))
                break
    if not events:
        return (f"Không có sự kiện nào trong {days} ngày tới trong phạm vi "
                f"{_scope_label(user)} (ngày lễ, nghỉ phép, onboarding, hạn tuyển dụng, "
                "khảo sát, sinh nhật).", None)
    events.sort(key=lambda t: t[0])
    lines = [f"**Sự kiện {days} ngày tới** ({_scope_label(user)}):"]
    rows = []
    for day, label in events[:30]:
        lines.append(f"- {day:%d/%m/%Y}: {label}")
        rows.append([f"{day:%d/%m/%Y}", label])
    widget = _widget("Sự kiện sắp tới", f"{days} ngày tới",
                     [{"label": "Sự kiện", "value": len(events)}],
                     ["Ngày", "Sự kiện"], rows)
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 8. Khảo sát gắn kết
# ---------------------------------------------------------------------------

def tool_engagement_surveys(user, question="", **_args):
    surveys = Survey.query.order_by(Survey.created_at.desc()).limit(5).all()
    if not surveys:
        return "Chưa có khảo sát gắn kết nào trong hệ thống.", None
    lines = ["**Khảo sát gắn kết gần đây:**"]
    rows = []
    for s in surveys:
        responses = SurveyResponse.query.filter_by(survey_id=s.id).all()
        status = getattr(s, "status", None) or "—"
        lines.append(f"- **{s.title}** ({status}): {len(responses)} phản hồi.")
        rows.append([s.title, status, len(responses)])
    if _role(user) == "employee":
        lines.append("Chi tiết kết quả khảo sát do HR tổng hợp và công bố.")
    widget = _widget("Khảo sát gắn kết", None,
                     [{"label": "Khảo sát", "value": len(surveys)}],
                     ["Khảo sát", "Trạng thái", "Phản hồi"], rows)
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 9. Hồ sơ ứng viên — dữ kiện gốc, sắp xếp theo thời gian tạo hồ sơ.
#    KHÔNG hiển thị điểm khớp CV/xếp hạng/đề xuất phỏng vấn-tuyển dụng.
# ---------------------------------------------------------------------------

def tool_top_candidates(user, query=None, question="", **_args):
    """Danh sách hồ sơ ứng viên theo thời gian tạo (mới nhất trước).

    Chỉ trình bày dữ kiện gốc (vị trí, trạng thái, kỹ năng ghi nhận/còn
    thiếu và kinh nghiệm ước tính từ bản phân tích CV gần nhất nếu có).
    Không điểm khớp CV, không xếp hạng, không đề xuất — HR/quản lý chuyên
    môn tự đánh giá CV và quyết định. (Tên tool giữ nguyên.)
    """
    if _role(user) == "employee":
        return ("Danh sách ứng viên là dữ liệu tuyển dụng nội bộ — bạn không có quyền xem.",
                None)
    q = (db.session.query(Candidate, CvAnalysis)
         .outerjoin(CvAnalysis, CvAnalysis.candidate_id == Candidate.id)
         .options(joinedload(Candidate.job)))
    term = (query or "").strip()
    if term:
        like = f"%{term}%"
        q = q.outerjoin(JobPosting, Candidate.job_id == JobPosting.id)
        q = q.filter((Candidate.full_name.ilike(like))
                     | (JobPosting.title.ilike(like)))
    # Mỗi ứng viên 1 dòng: giữ bản phân tích CV gần nhất (nếu có).
    by_candidate: dict[int, tuple] = {}
    for cand, analysis in q.all():
        current = by_candidate.get(cand.id)
        if current is None:
            by_candidate[cand.id] = (cand, analysis)
            continue
        cur_analysis = current[1]
        new_key = (analysis.created_at, analysis.id) if analysis else None
        cur_key = ((cur_analysis.created_at, cur_analysis.id)
                   if cur_analysis else None)
        if new_key and (cur_key is None or new_key > cur_key):
            by_candidate[cand.id] = (cand, analysis)
    pairs = sorted(
        by_candidate.values(),
        key=lambda pair: (-(pair[0].created_at.timestamp()
                            if pair[0].created_at else 0),
                          (pair[0].full_name or "").casefold()))
    if not pairs:
        return ("Chưa có ứng viên nào" + (f" khớp “{term}”" if term else "")
                + " trong hệ thống.", None)
    shown = pairs[:10]
    no_analysis = sum(1 for _c, a in pairs if a is None)

    def _list_text(value):
        if isinstance(value, (list, tuple)):
            items = [str(v).strip() for v in value if str(v).strip()]
            return ", ".join(items) if items else None
        text = str(value).strip() if value else ""
        return text or None

    lines = [f"**Hồ sơ ứng viên** — sắp xếp theo thời gian tạo hồ sơ, mới nhất "
             f"trước (thứ tự trung tính), hiển thị {len(shown)}/{len(pairs)} hồ sơ:"]
    lines.append(
        "- **Dữ kiện gốc:** vị trí ứng tuyển, trạng thái hồ sơ, kỹ năng ghi "
        "nhận/còn thiếu và kinh nghiệm ước tính từ bản phân tích CV gần nhất "
        "(nếu có; chưa được kiểm chứng độc lập). Kora không hiển thị điểm "
        "khớp CV, không xếp hạng và không đề xuất phỏng vấn/tuyển dụng; HR và "
        "quản lý chuyên môn tự đánh giá CV và quyết định.")
    if no_analysis:
        lines.append(f"- **Thiếu dữ liệu:** {no_analysis}/{len(pairs)} hồ sơ "
                     "chưa có phân tích CV.")
    rows = []
    for cand, analysis in shown:
        job = cand.job.title if getattr(cand, "job", None) else "—"
        created = (cand.created_at.strftime("%d/%m/%Y")
                   if cand.created_at else "—")
        if analysis is None:
            detail = "chưa có phân tích CV"
            matched_cell = "chưa có phân tích CV"
            missing_cell = "—"
        else:
            matched = _list_text(analysis.matched_skills)
            missing = _list_text(analysis.missing_skills)
            parts = [
                f"kỹ năng ghi nhận: {matched}" if matched
                else "kỹ năng ghi nhận: chưa ghi nhận",
                f"kỹ năng còn thiếu theo phân tích CV: {missing}" if missing
                else "kỹ năng còn thiếu theo phân tích CV: không ghi nhận",
            ]
            if analysis.experience_years_estimate is not None:
                parts.append("kinh nghiệm ước tính: "
                             f"{float(analysis.experience_years_estimate):g} năm")
            if analysis.education_summary:
                parts.append(f"học vấn ghi nhận: {analysis.education_summary}")
            detail = "; ".join(parts)
            matched_cell = matched or "chưa ghi nhận"
            missing_cell = missing or "không ghi nhận"
        lines.append(f"- **{cand.full_name}** — {job}, trạng thái {cand.status}, "
                     f"tạo hồ sơ {created}; {detail}.")
        rows.append([cand.full_name, job, cand.status, created,
                     matched_cell, missing_cell])
    widget = _widget("Hồ sơ ứng viên", "Mới nhất trước · không xếp hạng",
                     [{"label": "Hồ sơ ứng viên", "value": len(pairs)},
                      {"label": "Hiển thị", "value": len(shown)},
                      {"label": "Chưa có phân tích CV", "value": no_analysis}],
                     ["Ứng viên", "Vị trí", "Trạng thái", "Ngày tạo hồ sơ",
                      "Kỹ năng ghi nhận", "Kỹ năng còn thiếu"],
                     rows)
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 10. Nhật ký kiểm toán (admin/HR)
# ---------------------------------------------------------------------------

def tool_audit_activity(user, query=None, question="", **_args):
    if _role(user) not in ("admin", "hr"):
        return ("Nhật ký kiểm toán chỉ dành cho Admin/HR — bạn không có quyền xem.", None)
    q = AuditLog.query.options(joinedload(AuditLog.user))
    term = (query or "").strip()
    if term:
        q = q.filter(AuditLog.action.ilike(f"%{term}%"))
    rows_data = q.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(20).all()
    if not rows_data:
        return ("Chưa có bản ghi kiểm toán nào"
                + (f" khớp “{term}”" if term else "") + ".", None)
    lines = ["**Nhật ký kiểm toán gần đây** (hành động nhạy cảm + hành động qua agent):"]
    rows = []
    for log in rows_data:
        actor = log.user.email if log.user else "hệ thống"
        when = log.created_at.strftime("%d/%m/%Y %H:%M") if log.created_at else "—"
        entity = (f"{log.entity_type}#{log.entity_id}"
                  if log.entity_type and log.entity_id else (log.entity_type or "—"))
        lines.append(f"- {when} · {actor} · `{log.action}` · {entity}")
        rows.append([when, actor, log.action, entity])
    widget = _widget("Nhật ký kiểm toán", None,
                     [{"label": "Bản ghi", "value": len(rows_data)}],
                     ["Thời gian", "Người thực hiện", "Hành động", "Đối tượng"], rows)
    return "\n".join(lines), widget


ENTERPRISE_TOOLS = {
    "org_chart": tool_org_chart,
    "skill_gap_analysis": tool_skill_gap_analysis,
    "succession_candidates": tool_succession_candidates,
    "workforce_forecast": tool_workforce_forecast,
    "payroll_cost_compare": tool_payroll_cost_compare,
    "org_health_report": tool_org_health_report,
    "upcoming_events": tool_upcoming_events,
    "engagement_surveys": tool_engagement_surveys,
    "top_candidates": tool_top_candidates,
    "audit_activity": tool_audit_activity,
}
