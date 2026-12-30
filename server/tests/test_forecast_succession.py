"""Benchmark dự báo có kiểm chứng + kế nhiệm rubric minh bạch (8+ case).

Dự báo: khoảng tin cậy + backtest MAE/MAPE, tháng dở dang/bất thường bị gắn
cờ loại khỏi mô hình, lịch sử ngắn báo độ tin cậy thấp, cảnh báo sớm.
Kế nhiệm: chỉ dữ kiện gốc từng tiêu chí (không điểm tổng hợp/xếp hạng/
mức sẵn sàng/kế hoạch/mentor), dữ kiện cơ cấu, employee bị chặn.
"""
from datetime import date, timedelta

import pytest

from app.blueprints.chat import analytics
from app.blueprints.chat.tools import _today
from app.blueprints.chat.tools_enterprise import ENTERPRISE_TOOLS, _month_starts
from app.models import (
    Attendance,
    DisciplinaryRecord,
    EmployeeSkill,
    Kudo,
    Objective,
    OffboardingProcess,
    PerformanceCycle,
    PerformanceReview,
    Skill,
)
from tests.conftest import make_department, make_employee, make_user


@pytest.fixture()
def org(session):
    dept = make_department(session, "Kỹ thuật")
    boss = make_employee(session, code="NV0001", full_name="Trần Văn Sếp",
                         email="sep@hrm.local", department_id=dept.id,
                         start_date=date(2020, 1, 6))
    dept.manager_id = boss.id
    session.commit()
    emps = [boss]
    for i in range(2, 12):
        emps.append(make_employee(
            session, code=f"NV{i:04d}", full_name=f"Nhân Viên {i}",
            email=f"nv{i}@hrm.local", department_id=dept.id,
            manager_id=boss.id, start_date=date(2022, 1, 3)))
    admin = make_user(session, "admin@hrm.local", "Admin@123", "admin")
    employee = make_user(session, "emp@hrm.local", "Employee@123",
                         "employee", emps[1])
    return {"dept": dept, "boss": boss, "emps": emps,
            "admin": admin, "employee": employee}


def _seed_attendance(session, emps, month_start, absent=1, late=1, days=20):
    """Chấm công một tháng: mỗi người `days` bản ghi, absent/late theo người."""
    for e in emps:
        for d in range(days):
            status = "present"
            if d < absent:
                status = "absent"
            elif d < absent + late:
                status = "late"
            session.add(Attendance(employee_id=e.id,
                                   work_date=month_start + timedelta(days=d),
                                   status=status))
    session.commit()


# --- Mô hình thuần ----------------------------------------------------------

def test_analytics_forecast_interval_and_backtest():
    values = [2, 3, 2, 4, 3, 5, 4, 6, 5, 7]
    months = list(range(1, 11))
    fc = analytics.forecast(values, months, horizon=3)
    assert len(fc["points"]) == 3
    for mean, low, high in fc["points"]:
        assert low <= mean <= high and high > low
    assert fc["slope"] > 0  # xu hướng tăng nhận diện đúng
    bt = analytics.backtest(values, months)
    assert bt["n"] == 6 and bt["mae"] is not None and bt["mape"] is not None
    assert analytics.confidence_label(3, None)[0] == "thấp"
    assert analytics.confidence_label(12, 10)[0] == "khá"


def test_analytics_seasonality_only_with_history():
    short = analytics.forecast([1, 2, 3, 4, 5, 6], [1, 2, 3, 4, 5, 6])
    assert short["seasonal"] is False
    long_values = [10, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 12, 11, 9]
    long_months = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 1, 2]
    long_fc = analytics.forecast(long_values, long_months, horizon=1)
    assert long_fc["seasonal"] is True


# --- Dự báo qua tool --------------------------------------------------------

def test_forecast_interval_backtest_and_partial_flag(app, session, org):
    today = _today()
    starts = _month_starts(today, 13)
    # 8 tháng hoàn chỉnh gần nhất (không tính tháng hiện tại).
    for idx, m in enumerate(starts[-9:-1]):
        _seed_attendance(session, org["emps"], m,
                         absent=1 + (idx % 2), late=1)
    # Tháng hiện tại dở dang: vài bản ghi vắng hết (mô phỏng lỗi live 12/2026).
    current = today.replace(day=1)
    for e in org["emps"]:
        session.add(Attendance(employee_id=e.id, work_date=current,
                               status="absent"))
    session.commit()
    text, widget = ENTERPRISE_TOOLS["workforce_forecast"](org["admin"])
    assert "khoảng dự báo 80%" in text
    assert "Nghỉ việc quý tới" in text and "người**" in text
    assert "Backtest" in text and "MAE" in text
    assert "Độ tin cậy" in text
    assert "bị loại khỏi mô hình" in text  # tháng dở dang/bất thường gắn cờ
    assert "Giả định" in text
    assert widget is not None


def test_forecast_short_history_low_confidence(app, session, org):
    today = _today()
    starts = _month_starts(today, 13)
    _seed_attendance(session, org["emps"], starts[-2], absent=1, late=0)
    text, _ = ENTERPRISE_TOOLS["workforce_forecast"](org["admin"])
    assert "Độ tin cậy: **thấp**" in text


def test_forecast_early_warning_and_employee_blocked(app, session, org):
    today = _today()
    starts = _month_starts(today, 13)
    for m in starts[-5:-2]:  # 3 tháng nền: vắng thấp
        _seed_attendance(session, org["emps"], m, absent=0, late=0)
    _seed_attendance(session, org["emps"], starts[-2], absent=6, late=0)
    text, _ = ENTERPRISE_TOOLS["workforce_forecast"](org["admin"])
    assert "Cảnh báo sớm" in text and "vắng mặt" in text
    blocked, _ = ENTERPRISE_TOOLS["workforce_forecast"](org["employee"])
    assert "không có quyền" in blocked


def test_forecast_numbers_match_db(app, session, org):
    today = _today()
    starts = _month_starts(today, 13)
    for m in starts[-7:-1]:
        _seed_attendance(session, org["emps"], m, absent=1, late=1)
    # 2 người nghỉ việc tháng hoàn chỉnh gần nhất.
    for e in org["emps"][1:3]:
        session.add(OffboardingProcess(
            employee_id=e.id, last_working_day=starts[-2] + timedelta(days=10),
            status="completed"))
    session.commit()
    text, widget = ENTERPRISE_TOOLS["workforce_forecast"](org["admin"])
    # Sĩ số hiện tại vẫn 11 (chưa đổi status), bảng tháng có dòng ra=2.
    assert "11 nhân sự" in text
    rows = widget["table"]["rows"] if isinstance(widget, dict) else []
    assert any(row[4] == 2 for row in rows), rows


# --- Dữ kiện kế nhiệm (không chấm điểm/xếp hạng) ----------------------------

def _seed_succession(session, org):
    cycle = PerformanceCycle(name="Q4/2026", start_date=date(2026, 10, 1),
                             end_date=date(2026, 12, 31), status="closed")
    session.add(cycle)
    session.commit()
    star, weak = org["emps"][1], org["emps"][2]
    session.add(PerformanceReview(cycle_id=cycle.id, employee_id=star.id,
                                  review_type="manager", score=95,
                                  status="submitted"))
    session.add(PerformanceReview(cycle_id=cycle.id, employee_id=weak.id,
                                  review_type="manager", score=55,
                                  status="submitted"))
    python = Skill(name="Python", category="tech")
    leadership = Skill(name="Quản lý dự án", category="mgmt")
    session.add_all([python, leadership])
    session.commit()
    # Sếp giữ chuẩn kỹ năng đích; star khớp đủ, weak thiếu.
    session.add(EmployeeSkill(employee_id=org["boss"].id,
                              skill_id=python.id, level=5))
    session.add(EmployeeSkill(employee_id=org["boss"].id,
                              skill_id=leadership.id, level=4))
    session.add(EmployeeSkill(employee_id=star.id, skill_id=python.id, level=5))
    session.add(EmployeeSkill(employee_id=star.id,
                              skill_id=leadership.id, level=4))
    session.add(EmployeeSkill(employee_id=weak.id, skill_id=python.id, level=2))
    # Chuyên cần tốt cho star, kỷ luật cho weak.
    today = _today()
    _seed_attendance(session, [star], (today - timedelta(days=60)).replace(day=1),
                     absent=0, late=0)
    session.add(DisciplinaryRecord(
        employee_id=weak.id, type="written", severity="medium",
        title="Vi phạm quy trình", issued_date=today - timedelta(days=10),
        status="active"))
    admin_user = org["admin"]
    for _ in range(4):
        session.add(Kudo(from_user_id=admin_user.id, to_employee_id=star.id,
                         badge="leadership", message="Dẫn dắt tốt"))
    session.commit()
    return star, weak


def test_succession_facts_no_scoring_ranking_or_plan(app, session, org):
    star, weak = _seed_succession(session, org)
    text, widget = ENTERPRISE_TOOLS["succession_candidates"](org["admin"])
    # Dữ kiện gốc từng tiêu chí vẫn trình bày đầy đủ.
    assert "Nhân Viên 2" in text and "review 95/100" in text
    assert "khớp 2/2" in text
    assert "Thiếu dữ liệu" in text
    assert "không xếp hạng" in text and "tự quyết định bổ nhiệm" in text
    # Thứ tự trung tính theo họ tên, không theo điểm.
    assert text.index("Nhân Viên 10") < text.index("Nhân Viên 2")
    # Không điểm tổng hợp/rubric/mức sẵn sàng/kế hoạch/mentor gợi ý.
    for banned in ("rubric", "Sẵn sàng ngay", "Sẵn sàng trong",
                   "Kế hoạch phát triển", "người kèm cặp gợi ý",
                   "độ phủ dữ liệu", "Cần phát triển dài hạn"):
        assert banned not in text, banned
    assert widget is not None and widget["kind"] == "analytics"
    columns = widget["table"]["columns"]
    assert "Điểm" not in columns and "Mức sẵn sàng" not in columns


def test_succession_no_readiness_bands(app, session, org):
    _seed_succession(session, org)
    text, _ = ENTERPRISE_TOOLS["succession_candidates"](org["admin"])
    assert "Sẵn sàng" not in text
    assert "Dữ kiện cơ cấu cần lưu ý" in text


def test_succession_structure_facts_and_employee_blocked(app, session, org):
    # Chỉ dữ kiện cơ cấu: sĩ số + trưởng phòng ghi nhận, không đánh giá
    # ai thay thế được ai.
    text, _ = ENTERPRISE_TOOLS["succession_candidates"](org["admin"])
    assert "Dữ kiện cơ cấu cần lưu ý" in text
    assert "Kỹ thuật" in text and "trưởng phòng ghi nhận: Trần Văn Sếp" in text
    assert "ứng viên sẵn sàng" not in text
    blocked, _ = ENTERPRISE_TOOLS["succession_candidates"](org["employee"])
    assert "không có quyền" in blocked
    assert "Trần Văn Sếp" not in blocked


def test_succession_single_skill_holder_flagged(app, session, org):
    rust = Skill(name="Rust", category="tech")
    session.add(rust)
    session.commit()
    session.add(EmployeeSkill(employee_id=org["emps"][3].id,
                              skill_id=rust.id, level=4))
    session.commit()
    text, _ = ENTERPRISE_TOOLS["succession_candidates"](org["admin"])
    assert "Kỹ năng chỉ 1 người nắm" in text and "Rust" in text
