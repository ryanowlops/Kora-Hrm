"""Benchmark agent doanh nghiệp: tool phân tích + action 2 bước + audit.

12 case: sơ đồ tổ chức, khoảng trống kỹ năng, kế nhiệm, dự báo, chi phí
lương, sức khoẻ tổ chức, sự kiện, audit (đọc + chặn quyền), duyệt tăng ca
qua xác nhận + idempotency, vượt quyền duyệt, tạo onboarding plan,
đánh dấu đã đọc thông báo.
"""
from datetime import date, timedelta

import pytest

from app.blueprints.chat import actions
from app.blueprints.chat.tools import detect_intent
from app.blueprints.chat.tools_enterprise import ENTERPRISE_TOOLS
from app.errors import ApiError
from app.models import (
    AuditLog,
    Candidate,
    CvAnalysis,
    JobPosting,
    EmployeeSkill,
    Holiday,
    Notification,
    OnboardingPlan,
    OnboardingTemplate,
    OnboardingTemplateTask,
    OvertimeRequest,
    PayrollItem,
    PayrollPeriod,
    PerformanceCycle,
    PerformanceReview,
    Skill,
)
from tests.conftest import make_department, make_employee, make_user


@pytest.fixture()
def org(session):
    dept = make_department(session, "Kỹ thuật")
    boss = make_employee(session, code="NV0001", full_name="Trần Văn Sếp",
                         email="sep@hrm.local", department_id=dept.id)
    dept.manager_id = boss.id
    session.commit()
    star = make_employee(session, code="NV0002", full_name="Phạm Thị Sao",
                         email="sao@hrm.local", department_id=dept.id,
                         manager_id=boss.id)
    dev = make_employee(session, code="NV0003", full_name="Lê Văn Dev",
                        email="dev@hrm.local", department_id=dept.id,
                        manager_id=boss.id)
    admin = make_user(session, "admin@hrm.local", "Admin@123", "admin")
    manager = make_user(session, "mgr@hrm.local", "Manager@123", "manager", boss)
    employee = make_user(session, "emp@hrm.local", "Employee@123", "employee", dev)
    return {"dept": dept, "boss": boss, "star": star, "dev": dev,
            "admin": admin, "manager": manager, "employee": employee}


def test_org_chart_and_intent(app, org):
    text, widget = ENTERPRISE_TOOLS["org_chart"](org["admin"])
    assert "Kỹ thuật" in text and "Trần Văn Sếp" in text
    assert "2 cấp dưới trực tiếp" in text
    assert detect_intent("sơ đồ tổ chức công ty thế nào")[0] == "org_chart"


def test_skill_gap_single_point(app, session, org):
    python = Skill(name="Python", category="tech")
    session.add(python)
    session.commit()
    session.add(EmployeeSkill(employee_id=org["star"].id, skill_id=python.id, level=5))
    session.commit()
    text, _ = ENTERPRISE_TOOLS["skill_gap_analysis"](org["admin"])
    assert "phụ thuộc đơn" in text.lower() and "Python" in text
    assert detect_intent("khoảng trống kỹ năng của công ty")[0] == "skill_gap_analysis"


def test_succession_and_employee_blocked(app, session, org):
    cycle = PerformanceCycle(name="Q4/2026", start_date=date(2026, 10, 1),
                             end_date=date(2026, 12, 31), status="closed")
    session.add(cycle)
    session.commit()
    session.add(PerformanceReview(cycle_id=cycle.id, employee_id=org["star"].id,
                                  review_type="manager", score=95, status="submitted"))
    session.commit()
    text, widget = ENTERPRISE_TOOLS["succession_candidates"](org["admin"])
    assert "Phạm Thị Sao" in text and "kế nhiệm" in text.lower()
    assert "review 95/100" in text  # dữ kiện gốc
    assert "không xếp hạng" in text
    for banned in ("Sẵn sàng", "Kế hoạch phát triển", "người kèm cặp gợi ý"):
        assert banned not in text, banned
    assert widget["kind"] == "analytics"
    blocked, _ = ENTERPRISE_TOOLS["succession_candidates"](org["employee"])
    assert "không có quyền" in blocked


def test_forecast_and_org_health(app, org):
    text, _ = ENTERPRISE_TOOLS["workforce_forecast"](org["admin"])
    assert "Dự báo biến động" in text and "ước tính" in text.lower()
    health, widget = ENTERPRISE_TOOLS["org_health_report"](org["admin"])
    assert "/100" in health and widget is not None
    blocked, _ = ENTERPRISE_TOOLS["org_health_report"](org["employee"])
    assert "không có quyền" in blocked


def test_payroll_cost_compare_and_block(app, session, org):
    for month, total in ((10, 30_000_000), (11, 33_000_000)):
        period = PayrollPeriod(month=month, year=2026, standard_workdays=22,
                               status="locked")
        session.add(period)
        session.commit()
        session.add(PayrollItem(period_id=period.id, employee_id=org["star"].id,
                                total_salary=total))
        session.commit()
    text, _ = ENTERPRISE_TOOLS["payroll_cost_compare"](org["admin"])
    assert "Kỹ thuật" in text and "+10.0%" in text
    blocked, _ = ENTERPRISE_TOOLS["payroll_cost_compare"](org["employee"])
    assert "chỉ xem được" in blocked and "30.000.000" not in blocked


def test_upcoming_events(app, session, org):
    from app.blueprints.chat.tools import _today
    session.add(Holiday(date=_today() + timedelta(days=3), name="Lễ thử nghiệm"))
    session.commit()
    text, _ = ENTERPRISE_TOOLS["upcoming_events"](org["employee"], days=14)
    assert "Lễ thử nghiệm" in text


def test_audit_tool_rbac(app, session, org):
    session.add(AuditLog(user_id=org["admin"].id, action="kora.decide_leave",
                         entity_type="decide_leave", entity_id=1, detail={}))
    session.commit()
    text, _ = ENTERPRISE_TOOLS["audit_activity"](org["admin"])
    assert "kora.decide_leave" in text
    blocked, _ = ENTERPRISE_TOOLS["audit_activity"](org["employee"])
    assert "không có quyền" in blocked


def test_decide_overtime_confirm_audit_idempotent(app, session, org):
    req = OvertimeRequest(employee_id=org["dev"].id,
                          work_date=date.today() + timedelta(days=1),
                          hours=2, reason="Release", status="pending")
    session.add(req)
    session.commit()
    detected = actions.detect_action(org["manager"], "duyệt đơn tăng ca của Dev")
    assert detected and detected["action"]["type"] == "decide_overtime"
    payload = detected["action"]["payload"]
    assert payload["_idem"] and payload["_issued_at"]
    result = actions.execute_action(org["manager"], "decide_overtime", payload)
    assert "Đã duyệt" in result["result_text"]
    session.refresh(req)
    assert req.status == "manager_approved"
    # Audit ghi đủ + replay cùng idem không chạy lại
    logs = AuditLog.query.filter_by(action="kora.decide_overtime").all()
    assert len(logs) == 1 and logs[0].detail["idem"] == payload["_idem"]
    replay = actions.execute_action(org["manager"], "decide_overtime", payload)
    assert replay.get("idempotent_replay") is True
    assert AuditLog.query.filter_by(action="kora.decide_overtime").count() == 1


def test_decide_overtime_employee_blocked_and_audited(app, session, org):
    req = OvertimeRequest(employee_id=org["star"].id,
                          work_date=date.today() + timedelta(days=1),
                          hours=3, reason="Hotfix", status="pending")
    session.add(req)
    session.commit()
    with pytest.raises(Exception) as exc_info:
        actions.execute_action(org["employee"], "decide_overtime",
                               {"request_id": req.id, "decision": "approve"})
    assert getattr(exc_info.value, "status", None) == 403
    session.refresh(req)
    assert req.status == "pending"
    assert AuditLog.query.filter_by(
        action="kora.decide_overtime.denied").count() == 1


def test_expired_confirm_card_rejected(app, org):
    import time
    with pytest.raises(ApiError) as exc:
        actions.execute_action(org["admin"], "mark_notifications_read",
                               {"_issued_at": int(time.time()) - 3600})
    assert exc.value.code == "ACTION_EXPIRED"


def test_create_onboarding_plan_action(app, session, org):
    template = OnboardingTemplate(name="Mẫu chuẩn")
    session.add(template)
    session.commit()
    session.add_all([
        OnboardingTemplateTask(template_id=template.id, title="Nhận thiết bị",
                               due_offset_days=1, sort_order=1),
        OnboardingTemplateTask(template_id=template.id, title="Học quy chế",
                               due_offset_days=3, sort_order=2),
    ])
    session.commit()
    detected = actions.detect_action(
        org["admin"], "tạo kế hoạch onboarding cho Phạm Thị Sao")
    assert detected and detected["action"]["type"] == "create_onboarding_plan"
    result = actions.execute_action(
        org["admin"], "create_onboarding_plan", detected["action"]["payload"])
    assert "Đã tạo kế hoạch onboarding" in result["result_text"]
    assert OnboardingPlan.query.filter_by(employee_id=org["star"].id).count() == 1


def test_mark_notifications_read_action(app, session, org):
    session.add(Notification(user_id=org["employee"].id, type="info",
                             title="Tin mới", is_read=False))
    session.commit()
    detected = actions.detect_action(org["employee"], "đánh dấu đã đọc thông báo")
    assert detected and detected["action"]["type"] == "mark_notifications_read"
    result = actions.execute_action(
        org["employee"], "mark_notifications_read", detected["action"]["payload"])
    assert result["updated"] == 1
    assert Notification.query.filter_by(
        user_id=org["employee"].id, is_read=False).count() == 0


def test_top_candidates_facts_no_match_score_or_ranking(app, session, org):
    job = JobPosting(title="Backend Developer", department_id=org["dept"].id,
                     status="open")
    session.add(job)
    session.commit()
    older = Candidate(job_id=job.id, full_name="Ứng Viên Cũ",
                      email="cu@hrm.local", status="reviewing")
    newer = Candidate(job_id=job.id, full_name="Ứng Viên Mới",
                      email="moi@hrm.local", status="new")
    session.add_all([older, newer])
    session.commit()
    # Điểm khớp cố ý ngược thứ tự thời gian: kết quả vẫn theo thời gian tạo
    # hồ sơ và không hiển thị điểm khớp.
    session.add(CvAnalysis(candidate_id=older.id, match_score=97,
                           matched_skills=["Python"], missing_skills=[],
                           experience_years_estimate=5, status="done"))
    session.add(CvAnalysis(candidate_id=newer.id, match_score=31,
                           matched_skills=["SQL"], missing_skills=["Docker"],
                           experience_years_estimate=2, status="done"))
    session.commit()
    text, widget = ENTERPRISE_TOOLS["top_candidates"](org["admin"])
    assert text.index("Ứng Viên Mới") < text.index("Ứng Viên Cũ")
    assert "Python" in text and "Docker" in text  # dữ kiện kỹ năng gốc
    assert "97" not in text and "31/100" not in text
    assert "không xếp hạng" in text and "tự đánh giá CV" in text
    assert widget["kind"] == "analytics"
    assert "Điểm khớp" not in widget["table"]["columns"]
    blocked, _ = ENTERPRISE_TOOLS["top_candidates"](org["employee"])
    assert "không có quyền" in blocked
