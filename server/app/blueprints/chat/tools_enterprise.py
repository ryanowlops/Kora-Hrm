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
# 3. Kế nhiệm nội bộ — rubric minh bạch 6 tiêu chí + rủi ro vị trí then chốt
# ---------------------------------------------------------------------------

# Trọng số công khai trong kết quả (tổng 100).
SUCCESSION_RUBRIC = {
    "performance": ("Hiệu suất (review 70% + OKR 30%)", 30),
    "skills": ("Kỹ năng khớp vị trí đích", 25),
    "conduct": ("Chuyên cần & kỷ luật", 15),
    "tenure": ("Thâm niên/kinh nghiệm", 10),
    "recognition": ("Kudos/ghi nhận", 10),
    "leadership": ("Tín hiệu lãnh đạo", 10),
}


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
    if _role(user) == "employee":
        return ("Kế hoạch kế nhiệm là thông tin quản trị — bạn không có quyền xem. "
                "Hãy liên hệ HR/quản lý trực tiếp nếu cần trao đổi lộ trình.", None)
    ids = _visible_ids(user)
    all_emps = _active_employees(ids)
    emps = all_emps
    if department:
        folded = _base()._fold(department)
        emps = [e for e in emps
                if e.department and folded in _base()._fold(e.department.name)]
    if not emps:
        return "Chưa có nhân sự trong phạm vi để đề xuất kế nhiệm.", None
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
    # Kỹ năng đích: kỹ năng của trưởng phòng/quản lý trong phạm vi (chuẩn vị trí
    # kế nhiệm); không có quản lý thì lấy kỹ năng phổ biến cấp cao trong phòng.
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
    sev_weight = {"low": 8, "medium": 18, "high": 35}
    for rec in (DisciplinaryRecord.query
                .filter(DisciplinaryRecord.employee_id.in_(emp_ids),
                        DisciplinaryRecord.status == DisciplinaryRecord.STATUS_ACTIVE)
                .all()):
        discipline[rec.employee_id] = (discipline.get(rec.employee_id, 0)
                                       + sev_weight.get(rec.severity, 10))
    kudos: dict[int, int] = {}
    leadership_kudos: dict[int, int] = {}
    for kudo in (Kudo.query.filter(Kudo.to_employee_id.in_(emp_ids),
                                   Kudo.created_at >= since).all()):
        kudos[kudo.to_employee_id] = kudos.get(kudo.to_employee_id, 0) + 1
        if kudo.badge == Kudo.BADGE_LEADERSHIP:
            leadership_kudos[kudo.to_employee_id] = \
                leadership_kudos.get(kudo.to_employee_id, 0) + 1

    def assess(e):
        criteria: dict[str, tuple[float | None, str]] = {}
        review = latest_score.get(e.id)
        okr_pct = okr.get(e.id)
        if review is not None and okr_pct is not None:
            perf = review * 0.7 + min(okr_pct, 100) * 0.3
            perf_note = f"review {review:.0f}/100, OKR {okr_pct:.0f}%"
        elif review is not None:
            perf, perf_note = review, f"review {review:.0f}/100, chưa có OKR"
        elif okr_pct is not None:
            perf, perf_note = min(okr_pct, 100), f"chưa có review, OKR {okr_pct:.0f}%"
        else:
            perf, perf_note = None, "chưa có review/OKR"
        criteria["performance"] = (perf, perf_note)

        owned = skills_of.get(e.id, {})
        if target_skills:
            matched = {n: owned[n] for n in target_skills if n in owned}
            coverage = len(matched) / len(target_skills)
            depth = (sum(min(owned[n] / max(target_skills[n], 1), 1)
                         for n in matched) / len(matched)) if matched else 0
            skill_score = coverage * 60 + depth * 40
            missing = [n for n in target_skills if n not in owned]
            skill_note = (f"khớp {len(matched)}/{len(target_skills)} kỹ năng đích"
                          + (f", thiếu: {', '.join(missing[:3])}" if missing else ""))
        elif owned:
            skill_score = min(len(owned), 8) / 8 * 50 + \
                (sum(owned.values()) / len(owned)) / 5 * 50
            skill_note = f"{len(owned)} kỹ năng, TB cấp {sum(owned.values())/len(owned):.1f}/5"
            missing = []
        else:
            skill_score, skill_note, missing = None, "chưa có hồ sơ kỹ năng", []
        criteria["skills"] = (skill_score, skill_note)

        counts = att.get(e.id, {})
        total_att = sum(counts.values())
        if total_att >= 10:
            bad_rate = (counts.get("absent", 0) + counts.get("late", 0) * 0.5) \
                / total_att * 100
            conduct = max(0.0, 100 - bad_rate * 4 - discipline.get(e.id, 0))
            conduct_note = (f"vắng {counts.get('absent', 0)}, muộn {counts.get('late', 0)}"
                            f"/{total_att} ngày"
                            + (", có kỷ luật đang hiệu lực"
                               if discipline.get(e.id) else ""))
        elif discipline.get(e.id):
            conduct = max(0.0, 70 - discipline[e.id])
            conduct_note = "có kỷ luật đang hiệu lực, ít dữ liệu chấm công"
        else:
            conduct, conduct_note = None, "chưa đủ dữ liệu chấm công"
        criteria["conduct"] = (conduct, conduct_note)

        tenure_y = ((today - e.start_date).days / 365.25) if e.start_date else 0
        criteria["tenure"] = (min(tenure_y / 4, 1) * 100,
                              f"thâm niên {tenure_y:.1f} năm")
        kudo_cnt = kudos.get(e.id, 0)
        criteria["recognition"] = (min(kudo_cnt, 5) / 5 * 100,
                                   f"{kudo_cnt} kudos/6 tháng")
        lead = (40 if e.subordinates else 0) + (30 if e.managed_departments else 0) \
            + min(leadership_kudos.get(e.id, 0), 3) * 10
        criteria["leadership"] = (min(lead, 100),
                                  f"{len(e.subordinates or [])} cấp dưới trực tiếp, "
                                  f"{leadership_kudos.get(e.id, 0)} kudos lãnh đạo")
        # Chuẩn hoá theo tiêu chí có dữ liệu; báo độ phủ dữ liệu riêng.
        weighted = covered_weight = 0.0
        for key, (_label, weight) in SUCCESSION_RUBRIC.items():
            value = criteria[key][0]
            if value is not None:
                weighted += value * weight
                covered_weight += weight
        total = weighted / covered_weight if covered_weight else 0
        coverage_pct = covered_weight  # tổng trọng số = 100
        return total, criteria, coverage_pct, missing, tenure_y

    scored = []
    for e in emps:
        total, criteria, coverage_pct, missing, tenure_y = assess(e)
        scored.append({"emp": e, "total": total, "criteria": criteria,
                       "coverage": coverage_pct, "missing": missing,
                       "tenure": tenure_y})
    scored.sort(key=lambda s: -s["total"])

    def band_of(s):
        if s["total"] >= 78 and s["coverage"] >= 80:
            return "Sẵn sàng ngay"
        if s["total"] >= 65:
            return "Sẵn sàng trong 6–12 tháng"
        if s["total"] >= 50:
            return "Sẵn sàng trong 1–2 năm"
        return "Cần phát triển dài hạn"

    scope = f"phòng {department}" if department else _scope_label(user)
    rubric_txt = " · ".join(f"{label} {weight}%"
                            for label, weight in SUCCESSION_RUBRIC.values())
    lines = [f"**Đánh giá kế nhiệm nội bộ** ({scope}) — rubric công khai: {rubric_txt}.",
             "Điểm chuẩn hoá theo tiêu chí có dữ liệu; độ phủ dữ liệu ghi kèm từng người."]
    if target_skills:
        lines.append("Kỹ năng đích (chuẩn từ quản lý hiện tại): "
                     + ", ".join(f"{n} cấp {lv}" for n, lv in
                                 list(target_skills.items())[:8]) + ".")
    rows = []
    dept_manager = {}
    for dept in Department.query.all():
        if dept.manager:
            dept_manager[dept.name] = dept.manager
    for i, s in enumerate(scored[:6], 1):
        e = s["emp"]
        band = band_of(s)
        detail = "; ".join(
            f"{SUCCESSION_RUBRIC[k][0].split(' (')[0]} "
            + (f"{v[0]:.0f} ({v[1]})" if v[0] is not None else f"thiếu dữ liệu ({v[1]})")
            for k, v in s["criteria"].items())
        lines.append(f"{i}. **{_emp_label(e)}** — **{s['total']:.0f}/100, {band}** "
                     f"(độ phủ dữ liệu {s['coverage']:.0f}%). {detail}.")
        # Điều kiện còn thiếu + kế hoạch phát triển từ tiêu chí yếu nhất.
        weak = sorted(((v[0], k) for k, v in s["criteria"].items()
                       if v[0] is not None))[:2]
        actions = []
        for value, key in weak:
            if value >= 75:
                continue
            if key == "skills" and s["missing"]:
                actions.append("bổ sung kỹ năng " + ", ".join(s["missing"][:3])
                               + " (đào tạo/dự án thực tế)")
            elif key == "performance":
                actions.append("đặt mục tiêu OKR thử thách + review giữa kỳ")
            elif key == "leadership":
                actions.append("giao dẫn dắt nhóm nhỏ/dự án liên phòng")
            elif key == "conduct":
                actions.append("cải thiện chuyên cần, theo dõi 1 quý")
            elif key == "tenure":
                actions.append("tích luỹ thêm kinh nghiệm qua nhiệm vụ trọng điểm")
            elif key == "recognition":
                actions.append("tăng hiện diện qua chia sẻ chuyên môn/mentor đồng nghiệp")
        mentor = dept_manager.get(e.department.name) if e.department else None
        if mentor and mentor.id != e.id:
            actions.append(f"người kèm cặp gợi ý: {mentor.full_name}")
        if actions:
            lines.append("   Kế hoạch phát triển: " + "; ".join(actions) + ".")
        rows.append([e.full_name, e.department.name if e.department else "—",
                     round(s["total"]), band, f"{s['coverage']:.0f}%"])

    # Rủi ro vị trí then chốt: trưởng phòng không có người sẵn sàng thay,
    # kỹ năng chỉ 1 người nắm, chức danh chỉ 1 người giữ.
    lines.append("**Rủi ro vị trí then chốt:**")
    ready_by_dept: dict[str, int] = {}
    for s in scored:
        if band_of(s) in ("Sẵn sàng ngay", "Sẵn sàng trong 6–12 tháng"):
            name = s["emp"].department.name if s["emp"].department else "—"
            ready_by_dept[name] = ready_by_dept.get(name, 0) + 1
    risk_lines = []
    dept_names = {e.department.name for e in emps if e.department}
    for name in sorted(dept_names):
        manager = dept_manager.get(name)
        cover = ready_by_dept.get(name, 0)
        if manager and cover == 0:
            risk_lines.append(f"🔴 {name}: trưởng phòng {manager.full_name} chưa có "
                              "ứng viên sẵn sàng trong 12 tháng (điểm đơn lẻ).")
        elif manager:
            risk_lines.append(f"🟢 {name}: {cover} ứng viên sẵn sàng ≤12 tháng "
                              f"dự phòng cho {manager.full_name}.")
        else:
            risk_lines.append(f"🟠 {name}: chưa có trưởng phòng chính thức.")
    skill_holders: dict[str, list] = {}
    for eid, owned in skills_of.items():
        for name in owned:
            skill_holders.setdefault(name, []).append(eid)
    emp_by_id = {e.id: e for e in emps}
    singles = [(name, holders[0]) for name, holders in skill_holders.items()
               if len(holders) == 1]
    if singles:
        risk_lines.append("🔴 Kỹ năng chỉ 1 người nắm: " + "; ".join(
            f"{name} ({emp_by_id[eid].full_name})"
            for name, eid in singles[:6] if eid in emp_by_id) + ".")
    title_holders: dict[str, list] = {}
    for e in emps:
        if e.position:
            title_holders.setdefault(e.position.title, []).append(e)
    solo_titles = [(t, hs[0]) for t, hs in title_holders.items() if len(hs) == 1]
    if solo_titles:
        risk_lines.append("🟠 Chức danh chỉ 1 người giữ: " + "; ".join(
            f"{t} ({e.full_name})" for t, e in solo_titles[:6]) + ".")
    lines.extend(f"- {r}" for r in risk_lines)
    lines.append("Hỗ trợ quyết định bằng bằng chứng từng tiêu chí — quyết định bổ nhiệm "
                 "cuối cùng thuộc về con người (HR/quản lý xét thêm năng lực lãnh đạo "
                 "thực tế và nguyện vọng cá nhân).")
    widget = _widget("Kế nhiệm nội bộ", scope,
                     [{"label": "Ứng viên", "value": min(len(scored), 6)},
                      {"label": "Sẵn sàng ngay",
                       "value": sum(1 for s in scored if band_of(s) == "Sẵn sàng ngay")}],
                     ["Nhân viên", "Phòng ban", "Điểm", "Mức sẵn sàng", "Độ phủ DL"],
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
