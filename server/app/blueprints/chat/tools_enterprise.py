"""Tool agent doanh nghiệp (enterprise HR agent) — chỉ ĐỌC, tự ép RBAC.

Bổ sung lớp phân tích/tra cứu cấp doanh nghiệp theo mẫu Workday Illuminate /
SAP Joule / BambooHR AI: sơ đồ tổ chức, khoảng trống kỹ năng, kế nhiệm
nội bộ, dự báo biến động, chi phí lương theo phòng, sức khoẻ tổ chức,
sự kiện sắp tới, khảo sát gắn kết, ứng viên nổi bật, nhật ký kiểm toán.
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
from app.models import (
    Attendance,
    AuditLog,
    Candidate,
    CvAnalysis,
    Department,
    Employee,
    EmployeeSkill,
    Holiday,
    JobPosting,
    LeaveRequest,
    Objective,
    OffboardingProcess,
    OnboardingPlan,
    OnboardingTask,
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
# 3. Kế nhiệm nội bộ
# ---------------------------------------------------------------------------

def tool_succession_candidates(user, query=None, department=None, question="", **_args):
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
        return "Chưa có nhân sự trong phạm vi để đề xuất kế nhiệm.", None
    emp_ids = [e.id for e in emps]
    # Điểm review manager gần nhất + độ rộng kỹ năng + thâm niên
    reviews = (PerformanceReview.query
               .filter(PerformanceReview.employee_id.in_(emp_ids),
                       PerformanceReview.review_type == "manager",
                       PerformanceReview.score.isnot(None))
               .order_by(PerformanceReview.created_at.desc()).all())
    latest_score: dict[int, float] = {}
    for r in reviews:
        latest_score.setdefault(r.employee_id, float(r.score))
    skill_rows = (db.session.query(EmployeeSkill.employee_id,
                                   func.count(EmployeeSkill.id),
                                   func.avg(EmployeeSkill.level))
                  .filter(EmployeeSkill.employee_id.in_(emp_ids))
                  .group_by(EmployeeSkill.employee_id).all())
    skills = {eid: (cnt, float(avg or 0)) for eid, cnt, avg in skill_rows}
    today = _today()
    scored = []
    for e in emps:
        score = latest_score.get(e.id)
        cnt, avg_level = skills.get(e.id, (0, 0.0))
        tenure_y = ((today - e.start_date).days / 365.25) if e.start_date else 0
        readiness = ((score or 50) * 0.6 + min(cnt, 8) * 2.5
                     + avg_level * 4 + min(tenure_y, 5) * 2)
        scored.append((readiness, e, score, cnt, avg_level, tenure_y))
    scored.sort(key=lambda t: -t[0])
    top = scored[:8]
    scope = f"phòng {department}" if department else _scope_label(user)
    lines = [f"**Ứng viên kế nhiệm nội bộ** ({scope}) — xếp theo độ sẵn sàng "
             "(điểm đánh giá 60% + độ rộng/cấp kỹ năng + thâm niên):"]
    rows = []
    for i, (ready, e, score, cnt, avg_level, tenure_y) in enumerate(top, 1):
        band = "Sẵn sàng ngay" if ready >= 75 else (
            "1–2 năm nữa" if ready >= 60 else "Cần phát triển thêm")
        score_txt = f"{score:.0f}/100" if score is not None else "chưa có điểm review"
        lines.append(
            f"{i}. **{_emp_label(e)}** — sẵn sàng {ready:.0f} điểm ({band}); "
            f"đánh giá {score_txt}, {cnt} kỹ năng (TB cấp {avg_level:.1f}/5), "
            f"thâm niên {tenure_y:.1f} năm.")
        rows.append([e.full_name, e.department.name if e.department else "—",
                     round(ready), band])
    if not latest_score:
        lines.append("Lưu ý: chưa có điểm đánh giá hiệu suất trong phạm vi này — "
                     "xếp hạng đang dựa chủ yếu vào kỹ năng + thâm niên, chỉ để tham khảo.")
    lines.append("Đây là gợi ý phân tích, không phải quyết định bổ nhiệm — "
                 "cần HR/quản lý đánh giá thêm về năng lực lãnh đạo và nguyện vọng cá nhân.")
    widget = _widget("Kế nhiệm nội bộ", scope,
                     [{"label": "Ứng viên", "value": len(top)}],
                     ["Nhân viên", "Phòng ban", "Sẵn sàng", "Mức"], rows)
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 4. Dự báo biến động nhân sự
# ---------------------------------------------------------------------------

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
    # Xu hướng 6 tháng: vắng mặt (absent+on_leave) và đi muộn theo tháng
    months = []
    cursor = today.replace(day=1)
    for _ in range(6):
        months.append(cursor)
        cursor = (cursor - timedelta(days=1)).replace(day=1)
    months.reverse()
    series = []
    for m in months:
        nxt = (m.replace(day=28) + timedelta(days=4)).replace(day=1)
        rows = (db.session.query(Attendance.status, func.count(Attendance.id))
                .filter(Attendance.employee_id.in_(emp_ids),
                        Attendance.work_date >= m, Attendance.work_date < nxt)
                .group_by(Attendance.status).all())
        counts = dict(rows)
        total = sum(counts.values()) or 1
        absent_rate = (counts.get("absent", 0) + counts.get("on_leave", 0)) / total * 100
        late_rate = counts.get("late", 0) / total * 100
        series.append((m, absent_rate, late_rate, sum(counts.values())))
    with_data = [s for s in series if s[3] > 0]
    # Nghỉ việc 6 tháng qua (offboarding last_working_day) + tuyển mới
    since = today - timedelta(days=180)
    leavers = (OffboardingProcess.query
               .filter(OffboardingProcess.employee_id.in_(emp_ids),
                       OffboardingProcess.last_working_day >= since,
                       OffboardingProcess.last_working_day <= today).count())
    joiners = sum(1 for e in emps if e.start_date and e.start_date >= since)
    headcount = len(emps)
    turnover_6m = leavers / headcount * 100 if headcount else 0
    lines = [f"**Dự báo biến động nhân sự** ({_scope_label(user)}, {headcount} nhân sự) "
             "— ước tính từ xu hướng dữ liệu thật, không phải cam kết:"]
    if with_data:
        trend_txt = "; ".join(
            f"{m.month:02d}/{m.year}: vắng {a:.1f}%, muộn {l:.1f}%"
            for m, a, l, _ in with_data)
        lines.append(f"- Chuyên cần 6 tháng: {trend_txt}.")
        if len(with_data) >= 2:
            delta = with_data[-1][1] - with_data[0][1]
            direction = ("đang tăng — cần chú ý tải việc/sức khoẻ đội ngũ"
                         if delta > 1 else
                         "đang giảm — xu hướng tích cực" if delta < -1
                         else "ổn định")
            lines.append(f"- Tỷ lệ vắng mặt {direction} ({delta:+.1f} điểm % so với "
                         f"{len(with_data)} tháng trước).")
    else:
        lines.append("- Chưa có dữ liệu chấm công 6 tháng gần nhất để tính xu hướng chuyên cần.")
    lines.append(f"- 6 tháng qua: {joiners} người mới vào, {leavers} người nghỉ việc "
                 f"(turnover {turnover_6m:.1f}%/6 tháng).")
    projected_leavers = round(leavers / 2) if leavers else 0
    lines.append(f"- Ước tính quý tới (ngoại suy tuyến tính): khoảng "
                 f"{projected_leavers} người nghỉ việc nếu xu hướng giữ nguyên; "
                 f"sĩ số dự kiến ~{headcount - projected_leavers} người chưa tính tuyển mới.")
    if turnover_6m >= 10:
        lines.append("- ⚠️ Turnover cao: ưu tiên phỏng vấn giữ chân nhóm hiệu suất tốt "
                     "và rà soát nguyên nhân nghỉ (lương, quản lý, tải việc).")
    rows = [[f"{m.month:02d}/{m.year}", f"{a:.1f}%", f"{l:.1f}%"]
            for m, a, l, _ in with_data]
    widget = _widget("Dự báo biến động", _scope_label(user),
                     [{"label": "Sĩ số", "value": headcount},
                      {"label": "Turnover 6 tháng", "value": f"{turnover_6m:.1f}%"},
                      {"label": "Dự kiến nghỉ quý tới", "value": projected_leavers}],
                     ["Tháng", "Vắng mặt", "Đi muộn"], rows)
    return "\n".join(lines), widget


# ---------------------------------------------------------------------------
# 5. Chi phí lương theo phòng / so sánh kỳ
# ---------------------------------------------------------------------------

def tool_payroll_cost_compare(user, month=None, year=None, question="", **_args):
    role = _role(user)
    if role == "employee":
        return ("Chi phí lương theo phòng ban là dữ liệu quản trị — bạn chỉ xem được "
                "phiếu lương của chính mình.", None)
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
# 9. Ứng viên nổi bật theo điểm phân tích CV
# ---------------------------------------------------------------------------

def tool_top_candidates(user, query=None, question="", **_args):
    if _role(user) == "employee":
        return ("Danh sách ứng viên là dữ liệu tuyển dụng nội bộ — bạn không có quyền xem.",
                None)
    q = (db.session.query(Candidate, CvAnalysis)
         .outerjoin(CvAnalysis, CvAnalysis.candidate_id == Candidate.id)
         .options(joinedload(Candidate.job)))
    term = (query or "").strip()
    if term:
        like = f"%{term}%"
        q = q.filter((Candidate.full_name.ilike(like))
                     | (JobPosting.title.ilike(like)))
        q = q.outerjoin(JobPosting, Candidate.job_id == JobPosting.id)
    rows_data = q.all()
    if not rows_data:
        return ("Chưa có ứng viên nào" + (f" khớp “{term}”" if term else "")
                + " trong hệ thống.", None)
    def _score(pair):
        return float(pair[1].match_score) if pair[1] and pair[1].match_score is not None else -1
    rows_data.sort(key=_score, reverse=True)
    top = rows_data[:10]
    lines = ["**Ứng viên nổi bật** (xếp theo điểm khớp CV do AI phân tích):"]
    rows = []
    for i, (cand, analysis) in enumerate(top, 1):
        score = (f"{float(analysis.match_score):.0f}/100"
                 if analysis and analysis.match_score is not None else "chưa phân tích CV")
        job = cand.job.title if getattr(cand, "job", None) else "—"
        lines.append(f"{i}. **{cand.full_name}** — {job}, trạng thái {cand.status}, "
                     f"điểm khớp {score}.")
        rows.append([cand.full_name, job, cand.status, score])
    lines.append("Điểm khớp chỉ là gợi ý sàng lọc — quyết định phỏng vấn/tuyển dụng "
                 "do HR và quản lý chuyên môn đánh giá.")
    widget = _widget("Ứng viên nổi bật", None,
                     [{"label": "Ứng viên", "value": len(rows_data)}],
                     ["Ứng viên", "Vị trí", "Trạng thái", "Điểm khớp"], rows)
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
