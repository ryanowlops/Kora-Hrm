"""Tests for expanded Kora AI agent tools (read/analytics + widgets) and 5 safe 2-step actions."""
from datetime import date, timedelta

from app.models import (
    Asset,
    AssetAssignment,
    Attendance,
    AttendanceCorrection,
    Briefing,
    CertificateRequest,
    Contract,
    Course,
    CourseEnrollment,
)
from tests.conftest import (
    auth_headers,
    login,
    make_department,
    make_employee,
    make_user,
)


def _setup_world(session):
    dept_tech = make_department(session, name="Kỹ thuật")
    dept_sales = make_department(session, name="Kinh doanh")

    mgr = make_employee(
        session, code="NV1001", full_name="Trần Minh Quản",
        email="mgr@hrm.local", department_id=dept_tech.id,
    )
    mgr.date_of_birth = date(1990, date.today().month, 15)
    dept_tech.manager_id = mgr.id
    session.commit()

    emp1 = make_employee(
        session, code="NV1002", full_name="Phạm Thị Lan",
        email="lan@hrm.local", department_id=dept_tech.id, manager_id=mgr.id,
    )
    emp1.date_of_birth = date(1996, date.today().month, 20)
    emp2 = make_employee(
        session, code="NV1003", full_name="Lê Quốc Huy",
        email="huy@hrm.local", department_id=dept_sales.id,
    )
    hr_emp = make_employee(
        session, code="NV1004", full_name="Nguyễn Thu Hà",
        email="hr@hrm.local", department_id=dept_tech.id,
    )
    session.commit()

    make_user(session, email="hr@hrm.local", password="Test@123", role="hr", employee=hr_emp)
    make_user(session, email="mgr@hrm.local", password="Test@123", role="manager", employee=mgr)
    make_user(session, email="lan@hrm.local", password="Test@123", role="employee", employee=emp1)

    today = date.today()
    # Expiring contracts
    session.add(Contract(
        employee_id=emp1.id, contract_type="Xác định thời hạn",
        start_date=today - timedelta(days=340), end_date=today + timedelta(days=15),
        base_salary=15000000, allowance=1000000, status=Contract.STATUS_ACTIVE,
    ))
    session.add(Contract(
        employee_id=emp2.id, contract_type="Xác định thời hạn",
        start_date=today - timedelta(days=340), end_date=today + timedelta(days=20),
        base_salary=14000000, allowance=1000000, status=Contract.STATUS_ACTIVE,
    ))

    # Asset assigned to emp1
    asset = Asset(code="TS-001", name="MacBook Pro 14", category="Laptop", status="assigned")
    session.add(asset)
    session.flush()
    session.add(AssetAssignment(asset_id=asset.id, employee_id=emp1.id, assigned_at=today, status="assigned"))

    # Training course
    course = Course(title="An toàn thông tin 2026", category="Compliance", duration_hours=4, is_mandatory=True, is_active=True)
    session.add(course)
    session.flush()
    session.add(CourseEnrollment(course_id=course.id, employee_id=emp1.id, status="in_progress", progress=60))

    session.commit()
    return {"mgr": mgr, "emp1": emp1, "emp2": emp2, "hr": hr_emp}


def _ask(client, email, question):
    tok = login(client, email, "Test@123")
    r = client.post("/api/v1/chat/ask", json={"question": question}, headers=auth_headers(tok))
    assert r.status_code == 200, r.get_json()
    return r.get_json()


def _exec(client, email, action):
    tok = login(client, email, "Test@123")
    return client.post(
        "/api/v1/chat/actions/execute",
        json={"type": action["type"], "payload": action["payload"]},
        headers=auth_headers(tok),
    )


def test_attrition_risk_rbac_and_widget(client, session):
    _setup_world(session)

    # Employee blocked
    emp_res = _ask(client, "lan@hrm.local", "Phân tích rủi ro nghỉ việc")
    assert emp_res["mode"] == "live_data"
    assert "chỉ dành cho" in emp_res["answer"]
    assert emp_res.get("widget") is None

    # HR gets aggregate-only analytics widget: no individual names/scores
    hr_res = _ask(client, "hr@hrm.local", "Phân tích rủi ro nghỉ việc toàn công ty")
    assert hr_res["mode"] == "live_data"
    assert hr_res.get("widget") is not None
    assert hr_res["widget"]["kind"] == "analytics"
    assert hr_res["widget"]["link"]["to"] == "/attrition-risk"
    assert "tổng hợp" in hr_res["answer"]
    assert "không hiển thị tên hay điểm rủi ro của từng người" in hr_res["answer"]
    assert "Nhân sự cần lưu ý" not in hr_res["answer"]
    assert not (hr_res["widget"].get("table") or {}).get("rows")


def test_expiring_contracts_and_employee_lookup_rbac(client, session):
    _setup_world(session)

    # Manager only sees own department's expiring contract (emp1, NOT emp2 in Sales)
    mgr_res = _ask(client, "mgr@hrm.local", "Danh sách hợp đồng sắp hết hạn")
    assert "Phạm Thị Lan" in mgr_res["answer"]
    assert "Lê Quốc Huy" not in mgr_res["answer"]
    assert mgr_res.get("widget") is not None

    # Employee cannot look up another colleague's private profile
    denied = _ask(client, "lan@hrm.local", "Tra cứu nhân viên NV1003")
    assert "chính mình" in denied["answer"]

    # HR can look up NV1003
    hr_lookup = _ask(client, "hr@hrm.local", "Tra cứu nhân viên NV1003")
    assert "Lê Quốc Huy" in hr_lookup["answer"]
    assert hr_lookup.get("widget") is not None


def test_assets_training_rewards_birthdays_capabilities(client, session):
    _setup_world(session)

    a_res = _ask(client, "lan@hrm.local", "Tài sản tôi đang giữ")
    assert "MacBook Pro 14" in a_res["answer"]
    assert a_res.get("widget") is not None

    t_res = _ask(client, "lan@hrm.local", "Tiến độ khóa học của tôi")
    assert "An toàn thông tin 2026" in t_res["answer"]
    assert "60%" in t_res["answer"]

    b_res = _ask(client, "lan@hrm.local", "Sinh nhật tháng này gồm những ai?")
    assert "Phạm Thị Lan" in b_res["answer"]

    # Điểm thưởng: chỉ dữ kiện của chính mình, không BXH người khác
    r_res = _ask(client, "lan@hrm.local", "Điểm thưởng và bảng xếp hạng của tôi")
    assert "Điểm thưởng của bạn" in r_res["answer"]
    assert "không hiển thị bảng xếp hạng hay điểm của người khác" in r_res["answer"]
    assert "Top 5" not in r_res["answer"]
    assert not ((r_res.get("widget") or {}).get("table") or {}).get("rows")

    c_res = _ask(client, "hr@hrm.local", "Bạn làm được gì?")
    assert "Kora AI" in c_res["answer"]
    assert "HR / Admin" in c_res["answer"]


def test_checkin_and_checkout_2step_actions(client, session):
    data = _setup_world(session)

    # Check-in detect -> execute
    ci = _ask(client, "lan@hrm.local", "Chấm công vào giúp tôi")
    assert ci["mode"] == "action"
    assert ci["action"]["type"] == "check_in"
    r_ci = _exec(client, "lan@hrm.local", ci["action"])
    assert r_ci.status_code == 200, r_ci.get_json()
    assert "Đã chấm công vào thành công" in r_ci.get_json()["result_text"]

    rec = Attendance.query.filter_by(employee_id=data["emp1"].id).first()
    assert rec is not None and rec.check_in_at is not None

    # Second check-in does NOT propose action
    ci2 = _ask(client, "lan@hrm.local", "Chấm công vào giúp tôi")
    assert ci2.get("action") is None
    assert "đã check-in" in ci2["answer"]

    # Check-out detect -> execute
    co = _ask(client, "lan@hrm.local", "Chấm công ra giúp tôi")
    assert co["mode"] == "action"
    assert co["action"]["type"] == "check_out"
    r_co = _exec(client, "lan@hrm.local", co["action"])
    assert r_co.status_code == 200, r_co.get_json()
    assert "Đã chấm công ra thành công" in r_co.get_json()["result_text"]


def test_certificate_correction_and_briefing_actions(client, session):
    data = _setup_world(session)

    # Certificate request
    cert = _ask(client, "lan@hrm.local", "Xin giấy xác nhận lương để vay ngân hàng")
    assert cert["mode"] == "action"
    assert cert["action"]["type"] == "create_certificate"
    assert cert["action"]["payload"]["cert_type"] == "salary"
    r_cert = _exec(client, "lan@hrm.local", cert["action"])
    assert r_cert.status_code == 200, r_cert.get_json()
    assert CertificateRequest.query.filter_by(employee_id=data["emp1"].id, cert_type="salary").count() == 1

    # Attendance correction
    corr = _ask(client, "lan@hrm.local", "Giải trình chấm công ngày hôm qua vào 08:25 ra 17:35 vì quên bấm máy")
    assert corr["mode"] == "action"
    assert corr["action"]["type"] == "create_correction"
    assert corr["action"]["payload"]["requested_check_in"] == "08:25"
    assert corr["action"]["payload"]["requested_check_out"] == "17:35"
    r_corr = _exec(client, "lan@hrm.local", corr["action"])
    assert r_corr.status_code == 200, r_corr.get_json()
    assert AttendanceCorrection.query.filter_by(employee_id=data["emp1"].id).count() == 1

    # Briefing blocked for employee, allowed for HR
    emp_br = _ask(client, "lan@hrm.local", "Tạo báo cáo điều hành tháng này")
    assert emp_br.get("action") is None
    assert "Chỉ phòng HR" in emp_br["answer"]

    hr_br = _ask(client, "hr@hrm.local", "Tạo báo cáo điều hành tháng này")
    assert hr_br["mode"] == "action"
    assert hr_br["action"]["type"] == "generate_briefing"
    r_br = _exec(client, "hr@hrm.local", hr_br["action"])
    assert r_br.status_code == 200, r_br.get_json()
    assert Briefing.query.count() >= 1
