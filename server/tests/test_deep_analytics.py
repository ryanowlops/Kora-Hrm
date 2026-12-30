"""Tests for Deep SQL Analytics tools and upgraded _executive_report_rich."""
from __future__ import annotations

from datetime import date, timedelta

from conftest import auth_headers, login, make_department, make_employee, make_user

from app.blueprints.chat import deep_analytics
from app.blueprints.chat import tools as chat_tools
from app.extensions import db
from app.models import (
    Attendance,
    Contract,
    OvertimeRequest,
    PayrollItem,
    PayrollPeriod,
)


def _seed_analytics(session):
    d_eng = make_department(session, name="Kỹ thuật")
    d_sales = make_department(session, name="Kinh doanh")

    e1 = make_employee(
        session, department_id=d_eng.id, code="NV101", email="nv101@test.local",
        full_name="Nguyễn An", start_date=__import__("datetime").datetime.now(__import__("zoneinfo").ZoneInfo("Asia/Ho_Chi_Minh")).date() - timedelta(days=900),
    )
    e2 = make_employee(
        session, department_id=d_eng.id, code="NV102", email="nv102@test.local",
        full_name="Trần Bình", start_date=__import__("datetime").datetime.now(__import__("zoneinfo").ZoneInfo("Asia/Ho_Chi_Minh")).date() - timedelta(days=200),
    )
    e3 = make_employee(
        session, department_id=d_sales.id, code="NV103", email="nv103@test.local",
        full_name="Lê Chi", start_date=__import__("datetime").datetime.now(__import__("zoneinfo").ZoneInfo("Asia/Ho_Chi_Minh")).date() - timedelta(days=100),
    )
    e_res = make_employee(
        session, department_id=d_sales.id, code="NV104", email="nv104@test.local",
        full_name="Phạm Dũng", status="resigned", start_date=__import__("datetime").datetime.now(__import__("zoneinfo").ZoneInfo("Asia/Ho_Chi_Minh")).date() - timedelta(days=500),
    )

    u_admin = make_user(session, "admin_da@test.local", "Pass@123", "admin", employee=e1)
    u_emp = make_user(session, "emp_da@test.local", "Pass@123", "employee", employee=e3)

    # Expire e2's auto-created contract so e2 is missing an active contract
    Contract.query.filter_by(employee_id=e2.id).update({"status": "expired"})
    session.add(Contract(
        employee_id=e1.id, contract_type="chinh_thuc",
        start_date=__import__("datetime").datetime.now(__import__("zoneinfo").ZoneInfo("Asia/Ho_Chi_Minh")).date() - timedelta(days=800), status="active",
        base_salary=25_000_000, allowance=2_000_000,
    ))
    session.add(Contract(
        employee_id=e3.id, contract_type="thu_viec",
        start_date=__import__("datetime").datetime.now(__import__("zoneinfo").ZoneInfo("Asia/Ho_Chi_Minh")).date() - timedelta(days=30), status="active",
        base_salary=12_000_000, allowance=1_000_000,
    ))

    # Payroll periods (prev + current for MoM delta)
    today = __import__("datetime").datetime.now(__import__("zoneinfo").ZoneInfo("Asia/Ho_Chi_Minh")).date()
    prev_d = today.replace(day=1) - timedelta(days=1)
    p_prev = PayrollPeriod(month=prev_d.month, year=prev_d.year, standard_workdays=22, status="locked")
    p_curr = PayrollPeriod(month=today.month, year=today.year, standard_workdays=22, status="draft")
    session.add_all([p_prev, p_curr])
    session.flush()

    session.add_all([
        PayrollItem(period_id=p_prev.id, employee_id=e1.id, workdays_paid=22, base_salary=25_000_000, total_salary=24_000_000),
        PayrollItem(period_id=p_prev.id, employee_id=e2.id, workdays_paid=22, base_salary=15_000_000, total_salary=14_000_000),
        PayrollItem(period_id=p_curr.id, employee_id=e1.id, workdays_paid=22, base_salary=25_000_000, total_salary=28_000_000,
                    breakdown={"overtime_pay": 2_000_000}),
        PayrollItem(period_id=p_curr.id, employee_id=e2.id, workdays_paid=22, base_salary=15_000_000, total_salary=16_000_000),
        PayrollItem(period_id=p_curr.id, employee_id=e3.id, workdays_paid=22, base_salary=12_000_000, total_salary=12_000_000),
    ])

    # Attendance & OT
    session.add_all([
        Attendance(employee_id=e1.id, work_date=today, status="present"),
        Attendance(employee_id=e2.id, work_date=today, status="late"),
        Attendance(employee_id=e2.id, work_date=today - timedelta(days=1), status="late"),
        Attendance(employee_id=e1.id, work_date=today - timedelta(days=1), status="present"),
        OvertimeRequest(employee_id=e1.id, work_date=today - timedelta(days=1), hours=3.5, status="approved", reason="Deploy"),
    ])
    session.commit()
    return u_admin, u_emp, e_res


def test_payroll_deep_analytics_and_rbac(app, session):
    u_admin, u_emp, _ = _seed_analytics(session)
    text, widget = deep_analytics.tool_payroll_deep_analytics(u_admin)
    assert "Mình tổng hợp nhanh quỹ lương" in text
    assert "Trung vị" in text
    assert "Kỹ thuật" in text
    assert widget is not None
    assert widget["export"]["dataset"] == "payroll"
    assert len(widget["bars"]) == 2
    assert "vs T" in widget["metrics"][0]["sub"]

    emp_text, emp_widget = deep_analytics.tool_payroll_deep_analytics(u_emp)
    assert "chỉ dành cho" in emp_text
    assert emp_widget is None


def test_attendance_deep_analytics_not_checked_late_ot(app, session):
    u_admin, _, _ = _seed_analytics(session)
    text, widget = deep_analytics.tool_attendance_deep_analytics(u_admin, question="Ai đi muộn nhiều nhất tháng này?")
    assert "Trần Bình" in text
    assert "2 lần" in text
    assert "3,5 giờ" in text
    assert widget is not None
    assert widget["metrics"][1]["label"] == "Chưa check-in"
    assert widget["metrics"][1]["value"] == "1"  # e3 chưa check-in hôm nay


def test_workforce_deep_analytics_and_salary_filter(app, session):
    u_admin, _, _ = _seed_analytics(session)
    text, widget = deep_analytics.tool_workforce_deep_analytics(u_admin, question="Phân tích cơ cấu nhân sự và thâm niên")
    assert "Turnover" in text
    assert "25.0%" in text  # 1 resigned / 4 total
    assert "Thâm niên trung bình" in text
    assert widget is not None
    assert widget["tableTitle"] == "So sánh chéo phòng ban"

    sal_text, sal_widget = deep_analytics.tool_workforce_deep_analytics(u_admin, question="Danh sách nhân viên lương trên 20 triệu")
    assert "Nguyễn An" in sal_text
    assert "Lê Chi" not in sal_text
    assert sal_widget["metrics"][0]["value"] == "1"

    miss_text, _ = deep_analytics.tool_workforce_deep_analytics(u_admin, question="Ai chưa có hợp đồng?")
    assert "Trần Bình" in miss_text


def test_executive_report_rich_upgraded(app, session):
    u_admin, _, _ = _seed_analytics(session)
    text, widget = chat_tools._executive_report_rich(u_admin)
    assert "Chuyên cần 30 ngày gần nhất" in text
    assert "turnover 25.0%" in text
    assert "thiếu HĐ hiệu lực" in text
    assert widget is not None
    # No raw English status code 'working' in sample table
    for row in widget["table"]["rows"]:
        assert row[3] != "working"


def test_intent_routing_hits_deep_analytics():
    assert chat_tools.detect_intent("Phân tích quỹ lương theo phòng ban")[0] == "payroll_deep_analytics"
    assert chat_tools.detect_intent("Ai đi muộn nhiều nhất tháng này?")[0] == "attendance_deep_analytics"
    assert chat_tools.detect_intent("Hôm nay ai chưa check-in?")[0] == "attendance_deep_analytics"
    assert chat_tools.detect_intent("Danh sách nhân viên lương trên 20 triệu")[0] == "workforce_deep_analytics"
    assert chat_tools.detect_intent("Phân tích cơ cấu nhân sự và thâm niên")[0] == "workforce_deep_analytics"
