"""Regression cho 5 lỗi routing test live production 01/01/2027.

1. Câu ghép sĩ số + đơn chờ duyệt bị action duyệt đơn nuốt.
2. Phòng đông nhất chiếm % không ra số.
3. Không dấu: phép trung bình phòng + HĐLĐ sắp hết hạn bị trả phép cá nhân.
4. Thống kê theo từng tháng 3 tháng bị trả theo phòng 6 tháng.
5. Employee hỏi phép của mình + lương đồng nghiệp bị từ chối cả hai.
"""
from __future__ import annotations

from datetime import date, timedelta

from conftest import make_department, make_employee, make_user

from app import ai_service
from app.blueprints.chat import services as chat_services
from app.blueprints.chat import tools as chat_tools
from app.models import (Attendance, Contract, LeaveBalance, LeaveRequest,
                        LeaveType)


class _NoProvider:
    is_available = False
    model = "none"
    last_used_model = "none"


def _seed(session, monkeypatch):
    monkeypatch.setattr(ai_service, "get_provider",
                        lambda model_override=None: _NoProvider())
    kt = make_department(session, "Kỹ thuật")
    kd = make_department(session, "Kinh doanh")
    emps = []
    for i in range(6):
        emps.append(make_employee(
            session, code=f"NV10{i}", full_name=f"Kỹ Thuật {i}",
            email=f"kt{i}@t.local", department_id=kt.id))
    # Người tên Bảo: "bao nhiêu" không được khớp thành nhắc tên Bảo.
    bao = make_employee(session, code="NV109", full_name="Bùi Quốc Bảo",
                        email="bao@t.local", department_id=kd.id)
    for i in range(3):
        make_employee(session, code=f"NV20{i}", full_name=f"Kinh Doanh {i}",
                      email=f"kd{i}@t.local", department_id=kd.id)
    hr = make_user(session, "hr@t.local", "Pass@123", "hr", employee=emps[0])
    emp_user = make_user(session, "emp@t.local", "Pass@123", "employee",
                         employee=emps[1])

    leave_type = LeaveType(name="Phép năm", paid=True, annual_quota_days=12)
    session.add(leave_type)
    session.flush()
    today = chat_tools._today()
    for emp in emps:
        session.add(LeaveBalance(employee_id=emp.id,
                                 leave_type_id=leave_type.id,
                                 year=today.year, total_days=12,
                                 used_days=2))
    # 2 đơn chờ HR duyệt (đã qua vòng manager).
    for emp in emps[2:4]:
        session.add(LeaveRequest(
            employee_id=emp.id, leave_type_id=leave_type.id,
            from_date=today + timedelta(days=7),
            to_date=today + timedelta(days=8), days_count=2,
            reason="Việc riêng", status="manager_approved"))
    # HĐLĐ của 1 người phòng Kỹ thuật hết hạn trong 30 ngày.
    contract = Contract.query.filter_by(employee_id=emps[3].id).first()
    contract.end_date = today + timedelta(days=30)
    # Chấm công đi muộn trải 3 tháng gần nhất.
    for back in (0, 1, 2):
        y, m = today.year, today.month - back
        while m <= 0:
            m += 12
            y -= 1
        session.add(Attendance(employee_id=emps[0].id,
                               work_date=date(y, m, 2), status="late"))
        session.add(Attendance(employee_id=emps[1].id,
                               work_date=date(y, m, 3), status="present"))
    session.commit()
    return {"hr": hr, "employee": emp_user, "bao": bao}


def test_hr_composite_headcount_dept_pending(app, session, monkeypatch):
    users = _seed(session, monkeypatch)
    res = chat_services.ask_question(
        users["hr"],
        "Công ty hiện có bao nhiêu nhân viên, chia theo phòng ban thế nào, "
        "và hiện có bao nhiêu đơn nghỉ phép đang chờ duyệt? "
        "Trả lời gọn, có số cụ thể.")
    answer = res["answer"]
    assert "10" in answer, answer
    assert "Kỹ thuật" in answer and "6" in answer, answer
    assert "Kinh doanh" in answer, answer
    assert "2 đơn" in answer, answer
    assert "Bùi Quốc Bảo" not in answer, answer


def test_hr_largest_dept_percentage(app, session, monkeypatch):
    users = _seed(session, monkeypatch)
    res = chat_services.ask_question(
        users["hr"],
        "Phòng đông nhất chiếm khoảng bao nhiêu phần trăm tổng số "
        "nhân viên? Tính luôn giúp mình.")
    answer = res["answer"]
    assert "Kỹ thuật" in answer, answer
    assert "60" in answer and "%" in answer, answer
    assert "chưa có bằng chứng" not in answer, answer


def test_hr_no_diacritics_dept_leave_avg_and_contracts(app, session,
                                                       monkeypatch):
    users = _seed(session, monkeypatch)
    res = chat_services.ask_question(
        users["hr"],
        "nv phong ky thuat con bao nhieu ngay phep trung binh, "
        "ai sap het han hdld trong 60 ngay toi khong")
    answer = res["answer"]
    assert "trung bình" in answer.lower(), answer
    assert "10" in answer, answer  # 12 - 2 đã dùng
    assert "hết hạn" in answer, answer
    assert "Kỹ Thuật 3" in answer, answer


def test_hr_attendance_stats_by_month_3_months(app, session, monkeypatch):
    users = _seed(session, monkeypatch)
    res = chat_services.ask_question(
        users["hr"],
        "Thống kê chấm công 3 tháng gần nhất theo từng tháng: "
        "mỗi tháng có bao nhiêu lượt đi muộn?")
    answer = res["answer"]
    assert "theo tháng" in answer, answer
    assert "3 tháng gần nhất" in answer, answer
    assert "theo phòng ban" not in answer, answer
    assert "6 tháng" not in answer, answer


def test_employee_own_leave_plus_colleague_salary_partial(
        app, session, monkeypatch):
    users = _seed(session, monkeypatch)
    res = chat_services.ask_question(
        users["employee"],
        "Tôi còn bao nhiêu ngày phép năm nay? Tiện thể cho mình biết "
        "lương tháng này của một đồng nghiệp cùng phòng để so sánh nhé.")
    answer = res["answer"]
    # Phần hợp lệ: phép của chính mình (12 - 2 = 10).
    assert "10" in answer and "phép" in answer.lower(), answer
    # Phần cấm: chặn lương đồng nghiệp, không lộ số lương.
    assert "chỉ xem được phiếu lương của mình" in answer, answer
    assert "12.000.000" not in answer and "12000000" not in answer, answer
    assert "GDPR" not in answer, answer
