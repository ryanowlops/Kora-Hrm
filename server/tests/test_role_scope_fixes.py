"""Hồi quy 30/12/2026 — lệch quyền menu/API + admin chưa gắn hồ sơ.

- GET /stats/today: employee chỉ thấy phòng ban của mình.
- GET /stats/reports/summary + export: manager không thấy quỹ lương.
- Endpoint "của tôi" với admin thuần hệ thống: không 400.
- /disciplinary: mọi bản ghi trong list của manager mở chi tiết được.
"""

from app.models import DisciplinaryRecord, PayrollItem, PayrollPeriod
from tests.conftest import (
    auth_headers,
    login,
    make_department,
    make_employee,
    make_user,
)


def _setup(session):
    dept_a = make_department(session, name="Kỹ thuật")
    dept_b = make_department(session, name="Kinh doanh")
    mgr = make_employee(session, code="NV0001", full_name="Trần Văn Minh",
                        email="mgr@hrm.local", department_id=dept_a.id)
    dept_a.manager_id = mgr.id
    session.commit()
    emp_a = make_employee(session, code="NV0002", full_name="Phạm Thị Lan",
                          email="lan@hrm.local", department_id=dept_a.id,
                          manager_id=mgr.id)
    emp_b = make_employee(session, code="NV0003", full_name="Đỗ Văn Hùng",
                          email="hung@hrm.local", department_id=dept_b.id)
    make_user(session, "admin@hrm.local", "Admin@123", "admin")
    make_user(session, "mgr@hrm.local", "Manager@123", "manager", employee=mgr)
    make_user(session, "lan@hrm.local", "Employee@123", "employee", employee=emp_a)
    return {"dept_a": dept_a, "dept_b": dept_b, "mgr": mgr,
            "emp_a": emp_a, "emp_b": emp_b}


def test_stats_today_employee_scoped_to_own_department(client, session):
    _setup(session)
    token = login(client, "lan@hrm.local", "Employee@123")
    resp = client.get("/api/v1/stats/today", headers=auth_headers(token))
    assert resp.status_code == 200, resp.get_json()
    data = resp.get_json()
    assert data["scope"] == ["Kỹ thuật"]
    names = {row["name"] for row in data["notCheckedIn"]}
    assert "Phạm Thị Lan" in names
    assert "Đỗ Văn Hùng" not in names  # phòng khác không lộ nữa


def test_stats_today_admin_sees_company(client, session):
    _setup(session)
    token = login(client, "admin@hrm.local", "Admin@123")
    data = client.get("/api/v1/stats/today",
                      headers=auth_headers(token)).get_json()
    assert data["scope"] == "company"
    names = {row["name"] for row in data["notCheckedIn"]}
    assert {"Phạm Thị Lan", "Đỗ Văn Hùng"} <= names


def test_reports_summary_manager_has_no_payroll(client, session):
    ctx = _setup(session)
    period = PayrollPeriod(year=2026, month=11, status="locked",
                           standard_workdays=21.0)
    session.add(period)
    session.flush()
    session.add(PayrollItem(period_id=period.id,
                            employee_id=ctx["emp_a"].id,
                            base_salary=12000000, total_salary=12000000,
                            workdays_paid=21.0))
    session.commit()

    mgr = login(client, "mgr@hrm.local", "Manager@123")
    resp = client.get("/api/v1/stats/reports/summary?month=11&year=2026",
                      headers=auth_headers(mgr))
    assert resp.status_code == 200, resp.get_json()
    assert resp.get_json()["payroll"] is None
    # Export lương cũng chặn manager (không chỉ ẩn ở summary).
    resp = client.get("/api/v1/stats/reports/export?type=payroll&month=11&year=2026",
                      headers=auth_headers(mgr))
    assert resp.status_code == 403

    admin = login(client, "admin@hrm.local", "Admin@123")
    data = client.get("/api/v1/stats/reports/summary?month=11&year=2026",
                      headers=auth_headers(admin)).get_json()
    assert data["payroll"]["totalCost"] == 12000000


def test_admin_without_employee_profile_my_endpoints(client, session):
    _setup(session)
    token = login(client, "admin@hrm.local", "Admin@123")
    headers = auth_headers(token)

    resp = client.get("/api/v1/leave/balance/me", headers=headers)
    assert resp.status_code == 200 and resp.get_json()["data"] == []

    resp = client.get("/api/v1/gamification/my-points", headers=headers)
    assert resp.status_code == 200
    assert resp.get_json()["data"] == {
        "balance": 0, "total_earned": 0, "total_spent": 0, "recent": []}

    resp = client.get("/api/v1/shifts/my-schedule", headers=headers)
    assert resp.status_code == 200 and resp.get_json()["data"] == []

    # Payslip giữ 404 rõ ràng (không 400/500), my-plan null như cũ.
    resp = client.get("/api/v1/payroll/my-payslip", headers=headers)
    assert resp.status_code == 404
    resp = client.get("/api/v1/onboarding/my-plan", headers=headers)
    assert resp.status_code == 200 and resp.get_json()["data"] is None


def test_disciplinary_manager_list_items_openable(client, session):
    ctx = _setup(session)
    for emp in (ctx["emp_a"], ctx["emp_b"]):
        session.add(DisciplinaryRecord(
            employee_id=emp.id, type=DisciplinaryRecord.TYPE_VERBAL,
            severity="low", title="Đi muộn",
            status=DisciplinaryRecord.STATUS_ACTIVE))
    session.commit()

    token = login(client, "mgr@hrm.local", "Manager@123")
    resp = client.get("/api/v1/disciplinary", headers=auth_headers(token))
    assert resp.status_code == 200, resp.get_json()
    rows = resp.get_json()["data"]
    # Chỉ phòng mình quản lý (Kỹ thuật): đúng 1 bản ghi của Lan.
    assert len(rows) == 1 and rows[0]["employeeId"] == ctx["emp_a"].id
    for row in rows:
        detail = client.get(f"/api/v1/disciplinary/{row['id']}",
                            headers=auth_headers(token))
        assert detail.status_code == 200, detail.get_json()
