"""30/12/2026: lấp khoảng trống demo bảo vệ.

Seed freshness theo ngày hiện tại (review/thử việc/lịch nghỉ/briefing/
lương đã chốt, idempotent), memory recall bằng embedding, planner
multi-hop mẫu mới, alias per_page cho /employees.
"""
from __future__ import annotations

from datetime import date

from conftest import make_department, make_employee, make_user

from app import ai_service
from app.blueprints.chat import agent as chat_agent
from app.blueprints.chat import memory as chat_memory
from app.blueprints.employees.services import parse_pagination
from app.models import (
    Briefing, Contract, LeaveRequest, LeaveType, PayrollPeriod,
    PerformanceReview,
)


def test_seed_freshness_fills_demo_and_is_idempotent(app, session):
    import seed as seed_module

    for name in ("Kỹ thuật", "Kinh doanh", "Marketing"):
        make_department(session, name=name)
    dept = session.query(
        __import__("app.models", fromlist=["Department"]).Department
    ).filter_by(name="Kỹ thuật").first()
    admin_emp = make_employee(session, code="NV0001", department_id=dept.id)
    make_user(session, "admin@hrm.local", "Admin@123", "admin",
              employee=admin_emp)
    for code in ("NV0003", "NV0004", "NV0006", "NV0011", "NV0017",
                 "NV0025", "NV0038"):
        make_employee(session, code=code, email=f"{code.lower()}@hrm.local",
                      department_id=dept.id, full_name=f"Nhân viên {code}")
    session.add(LeaveType(name="Phép năm", paid=True, annual_quota_days=12))
    session.commit()

    today = date(2026, 12, 30)
    first = seed_module.seed_demo_freshness(today=today)
    assert first["reviews"] >= 5
    assert first["probation"] == 3
    assert first["future_leaves"] == 4
    assert first["briefing"] == 1
    assert first["payroll_locked"] == 1
    assert first["attendance_history"] > 0

    assert PerformanceReview.query.filter(
        PerformanceReview.score.isnot(None)).count() >= 5
    probation = [c for c in Contract.query.filter_by(status="active").all()
                 if c.contract_type == "Thử việc"]
    assert len(probation) == 3
    assert all(c.end_date > today for c in probation)
    assert LeaveRequest.query.filter(
        LeaveRequest.status == "approved",
        LeaveRequest.to_date >= today).count() >= 4
    assert Briefing.query.filter_by(period="week").count() == 1
    locked = PayrollPeriod.query.filter_by(status="locked").all()
    assert len(locked) == 1 and locked[0].items

    second = seed_module.seed_demo_freshness(today=today)
    assert second == {"reviews": 0, "probation": 0, "future_leaves": 0,
                      "briefing": 0, "payroll_locked": 0,
                      "attendance_history": 0, "kb_policy": 0}
    assert Briefing.query.filter_by(period="week").count() == 1
    assert PayrollPeriod.query.filter_by(status="locked").count() == 1


def test_memory_recall_uses_embedding_semantics(app, session, monkeypatch):
    dept = make_department(session)
    emp = make_employee(session, department_id=dept.id)
    user = make_user(session, "mem@test.local", "Pass@123", "hr", employee=emp)

    def fake_embed(texts):
        vectors = []
        for text in texts:
            folded = text.lower()
            if "bảng" in folded or "trình bày" in folded or "dễ nhìn" in folded:
                vectors.append([1.0, 0.0])
            elif "cà phê" in folded:
                vectors.append([0.0, 1.0])
            else:
                vectors.append([0.2, 0.2])
        return vectors

    monkeypatch.setattr(ai_service, "embed_texts", fake_embed)
    monkeypatch.setattr(chat_memory, "_EMBED_FAIL_UNTIL", 0.0)
    chat_memory.add_memory(user.id, "Người dùng thích báo cáo dạng bảng",
                           category="preference", importance=6)
    chat_memory.add_memory(user.id, "Người dùng hay uống cà phê buổi sáng",
                           category="fact", importance=6)
    rows = chat_memory.recall_memories(
        user.id, question="trình bày số liệu thế nào cho dễ nhìn?")
    assert rows and "dạng bảng" in rows[0].content
    assert all("cà phê" not in r.content for r in rows)


def test_memory_recall_falls_back_to_keyword_without_embedding(
        app, session, monkeypatch):
    dept = make_department(session)
    emp = make_employee(session, department_id=dept.id)
    user = make_user(session, "mem2@test.local", "Pass@123", "hr", employee=emp)

    def boom(texts):
        raise RuntimeError("no embedding provider")

    monkeypatch.setattr(ai_service, "embed_texts", boom)
    monkeypatch.setattr(chat_memory, "_EMBED_FAIL_UNTIL", 0.0)
    chat_memory.add_memory(user.id, "Phòng ban phụ trách: Kỹ thuật",
                           category="fact", importance=7)
    rows = chat_memory.recall_memories(
        user.id, question="phòng kỹ thuật có bao nhiêu người?")
    assert rows and "Kỹ thuật" in rows[0].content


def test_multi_hop_new_patterns():
    plan = chat_agent._detect_multi_intents(
        "Phòng Kỹ thuật đang nghỉ phép thế nào và rủi ro nghỉ việc ra sao?")
    assert [name for name, _ in plan] == [
        "department_headcount", "who_on_leave", "attrition_risk"]

    plan = chat_agent._detect_multi_intents(
        "NV0017 lịch sử nghỉ phép và hiệu suất OKR thế nào?")
    assert [name for name, _ in plan] == [
        "employee_lookup", "employee_leave_history", "performance_overview"]

    plan = chat_agent._detect_multi_intents(
        "Nhân viên thử việc sắp hết hạn hợp đồng, rủi ro gì không?")
    assert [name for name, _ in plan] == [
        "probation_overview", "expiring_contracts", "attrition_risk"]

    plan = chat_agent._detect_multi_intents(
        "Top nhân viên hiệu suất tốt và đề xuất giữ chân họ?")
    assert [name for name, _ in plan] == ["top_performers", "attrition_risk"]

    for name in ("who_on_leave", "probation_overview", "employee_lookup"):
        assert name in chat_agent.PLANNER_WHITELIST


def test_employees_per_page_alias_and_cap():
    assert parse_pagination({"per_page": "50"}) == (1, 50)
    assert parse_pagination({"per_page": "500"}) == (1, 100)
    assert parse_pagination({"limit": "30", "per_page": "50"}) == (1, 30)
    assert parse_pagination({}) == (1, 20)
