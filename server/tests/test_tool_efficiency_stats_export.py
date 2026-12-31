"""Eval hiệu quả tool + thống kê + xuất file (31/12/2026).

Đo: ngân sách tool theo độ phức tạp, chống gọi trùng/cache, thống kê
so sánh kỳ/tỷ trọng/bất thường, xuất Excel/CSV/Word/PDF mở lại kiểm
số khớp DB, xuất vượt quyền bị thu hẹp/chặn. Chỉ local, provider giả.
"""
from __future__ import annotations

import csv
import io
import json
from datetime import date, timedelta

import pytest
from conftest import make_department, make_employee, make_user

from app.blueprints.chat import agent as chat_agent
from app.blueprints.chat import exports as chat_exports
from app.blueprints.chat import tool_budget
from app.blueprints.chat.deep_analytics import tool_statistics_report
from app.blueprints.chat.tools import detect_intent
from app.errors import ApiError
from app.models import Attendance, PayrollItem, PayrollPeriod


@pytest.fixture(autouse=True)
def _clear_cache():
    tool_budget.clear_tool_cache()
    yield
    tool_budget.clear_tool_cache()


def _seed(session):
    kt = make_department(session, "Kỹ thuật")
    kd = make_department(session, "Kinh doanh")
    emps = []
    for i, (name, dept) in enumerate([
            ("Trần Văn Minh", kt), ("Trần Quốc Bảo", kt),
            ("Phạm Thị Lan", kd), ("Nguyễn Thu Hà", kd)], start=1):
        emps.append(make_employee(
            session, code=f"NV{i:04d}", full_name=name,
            email=f"nv{i}@stats.local", department_id=dept.id,
            start_date=date(2024, 1, 15)))
    boss = make_employee(session, code="NV0000", full_name="Quản Trị",
                         email="boss@stats.local", department_id=kt.id)
    admin = make_user(session, "admin@stats.local", "Pass@123", "admin",
                      employee=boss)
    emp_user = make_user(session, "nv1@stats.local", "Pass@123", "employee",
                         employee=emps[0])
    # Chấm công 3 tháng: tháng cũ ít muộn, tháng giữa bất thường nhiều muộn.
    today = date.today()
    for back, late_count in ((2, 1), (1, 12), (0, 2)):
        y, m = today.year, today.month - back
        while m <= 0:
            m += 12
            y -= 1
        for day in range(1, 16):
            d = date(y, m, day)
            if d > today:
                continue
            for idx, e in enumerate(emps):
                session.add(Attendance(
                    employee_id=e.id, work_date=d,
                    status="late" if ((day - 1) * 4 + idx) < late_count
                    else "present"))
    # Lương 2 kỳ: kỳ trước 40tr, kỳ này 44tr (+10%).
    for back, total_each in ((1, 10_000_000), (0, 11_000_000)):
        y, m = today.year, today.month - back
        while m <= 0:
            m += 12
            y -= 1
        period = PayrollPeriod(month=m, year=y, standard_workdays=22,
                               status=PayrollPeriod.STATUS_LOCKED)
        session.add(period)
        session.flush()
        for e in emps:
            session.add(PayrollItem(
                period_id=period.id, employee_id=e.id, workdays_paid=22,
                base_salary=total_each, insurance_deduction=1_000_000,
                total_salary=total_each))
    session.commit()
    return {"admin": admin, "employee": emp_user, "emps": emps}


# --- 1. Ngân sách tool theo độ phức tạp ---

def test_budget_simple_one_tool():
    b = tool_budget.tool_budget("Công ty có bao nhiêu nhân viên?")
    assert b["kind"] == "simple" and b["max_calls"] == 1


def test_budget_compound_by_clauses():
    b = tool_budget.tool_budget(
        "Phòng Kỹ thuật có bao nhiêu người và ai đang nghỉ hôm nay?")
    assert b["kind"] == "compound" and 2 <= b["max_calls"] <= 4


def test_budget_deep_capped():
    b = tool_budget.tool_budget(
        "Phân tích thống kê xu hướng chuyên cần và so sánh các phòng")
    assert b["kind"] == "deep" and b["max_calls"] == 6
    assert b["max_rounds"] <= 4


def test_probation_simple_question_not_multi_tool():
    plan = chat_agent._detect_multi_intents(
        "Ai đang thử việc sắp hết hạn?")
    assert plan == []  # 1 tool probation_overview là đủ


# --- 2. Chống gọi trùng / cache ---

def test_duplicate_tool_call_uses_cache(app, session, monkeypatch):
    users = _seed(session)
    calls = []
    orig = chat_agent._run_single_tool_uncached

    def counting(user, name, kwargs, question):
        calls.append(name)
        return orig(user, name, kwargs, question)

    monkeypatch.setattr(chat_agent, "_run_single_tool_uncached", counting)
    q = "Phòng Kỹ thuật có bao nhiêu người?"
    text1, _ = chat_agent._run_single_tool(users["admin"],
                                          "department_headcount", {}, q)
    text2, _ = chat_agent._run_single_tool(users["admin"],
                                          "department_headcount", {}, q)
    assert calls == ["department_headcount"]  # lần 2 dùng cache
    assert "dùng lại kết quả" in text2
    assert text1.split("\n")[0] == text2.split("\n")[0]


def test_cache_isolated_by_user(app, session, monkeypatch):
    users = _seed(session)
    calls = []
    orig = chat_agent._run_single_tool_uncached

    def counting(user, name, kwargs, question):
        calls.append(getattr(user, "id", None))
        return orig(user, name, kwargs, question)

    monkeypatch.setattr(chat_agent, "_run_single_tool_uncached", counting)
    q = "Công ty có bao nhiêu nhân viên?"
    chat_agent._run_single_tool(users["admin"], "team_overview", {}, q)
    chat_agent._run_single_tool(users["employee"], "team_overview", {}, q)
    assert len(calls) == 2  # khác quyền không dùng chung cache


# --- 3. Thống kê ---

def test_stats_attendance_by_month_trend_and_denominator(app, session):
    users = _seed(session)
    text, widget = tool_statistics_report(
        users["admin"], question="Thống kê đi muộn theo tháng",
        metric="attendance", group_by="month", months=3)
    assert "mẫu số là tổng lượt chấm công" in text
    assert "Xu hướng" in text
    assert "chưa đủ căn cứ kết luận nguyên nhân" in text
    assert widget["bars"] and widget["table"]["rows"]


def test_stats_headcount_share_by_department(app, session):
    users = _seed(session)
    text, _ = tool_statistics_report(
        users["admin"], question="Tỷ trọng nhân sự theo phòng",
        metric="headcount", group_by="department")
    assert "tỷ trọng" in text
    # Kỹ thuật: Minh, Bảo, Quản Trị = 3/5 = 60%
    assert "3/5 người" in text and "60.0%" in text


def test_stats_payroll_compare_periods(app, session):
    users = _seed(session)
    text, _ = tool_statistics_report(
        users["admin"], question="Thống kê quỹ lương theo tháng",
        metric="payroll", group_by="month", months=2)
    assert "Phân phối" in text and "trung vị" in text
    assert "tăng 10.0%" in text  # 40tr -> 44tr


def test_stats_anomaly_iqr_flagged(app, session):
    from app.blueprints.chat.deep_analytics import _anomalies
    series = [("T1", 1), ("T2", 2), ("T3", 1), ("T4", 2),
              ("T5", 1), ("T6", 30)]
    flagged = _anomalies(series)
    assert flagged == [("T6", 30)]


def test_stats_routing_vietnamese():
    det = detect_intent("Thống kê đi muộn theo tháng tăng giảm bao nhiêu %?")
    assert det[0] == "statistics_report"
    assert det[1] == {"metric": "attendance", "group_by": "month"}
    det = detect_intent("Tỷ trọng quỹ lương theo phòng ban thế nào?")
    assert det[0] == "statistics_report"
    assert det[1]["metric"] == "payroll"


def test_stats_payroll_blocked_for_employee(app, session):
    users = _seed(session)
    text, widget = tool_statistics_report(
        users["employee"], question="Thống kê quỹ lương theo phòng",
        metric="payroll", group_by="department")
    assert widget is None
    assert "chỉ dành cho" in text


# --- 4. Xuất file mở lại kiểm số ---

def test_export_excel_reopen_numbers_match(app, session):
    users = _seed(session)
    payload, ctype, filename = chat_exports.export_report(
        users["admin"], "payroll", "excel")
    assert filename.endswith(".xlsx") and "spreadsheetml" in ctype
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(payload))
    ws = wb["Báo cáo"]
    values = [c.value for row in ws.iter_rows() for c in row]
    assert any(isinstance(v, str) and "Bảng lương" in v for v in values)
    # Thực lĩnh dạng SỐ 11.000.000, không phải chuỗi.
    assert 11_000_000 in values
    assert ws.auto_filter.ref  # có filter
    assert ws.freeze_panes  # đóng băng header


def test_export_csv_vietnamese_and_rows(app, session):
    users = _seed(session)
    payload, _ctype, filename = chat_exports.export_report(
        users["admin"], "employees", "csv")
    assert filename.endswith(".csv")
    text = payload.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text)))
    assert rows[0][1] == "Họ và tên"
    assert any("Trần Văn Minh" in r[1] for r in rows[1:])
    assert len(rows) == 1 + 5  # 4 NV + Quản Trị


def test_export_word_docx_reopen(app, session):
    users = _seed(session)
    payload, ctype, filename = chat_exports.export_report(
        users["admin"], "employees", "word")
    assert filename.endswith(".docx")
    from docx import Document
    doc = Document(io.BytesIO(payload))
    full = "\n".join(p.text for p in doc.paragraphs)
    assert "Danh sách nhân sự" in full
    assert "Phạm vi quyền" in full
    table_text = " ".join(c.text for t in doc.tables for r in t.rows
                          for c in r.cells)
    assert "Phạm Thị Lan" in table_text


def test_export_pdf_text_extractable_vietnamese(app, session):
    users = _seed(session)
    payload, ctype, filename = chat_exports.export_report(
        users["admin"], "employees", "pdf")
    assert filename.endswith(".pdf") and payload[:4] == b"%PDF"
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(payload))
    text = "\n".join(p.extract_text() or "" for p in reader.pages)
    assert "Danh sách nhân sự" in text
    assert "Trần Văn Minh" in text


def test_export_json_meta(app, session):
    users = _seed(session)
    payload, _ctype, _fn = chat_exports.export_report(
        users["admin"], "employees", "json")
    data = json.loads(payload.decode("utf-8"))
    assert data["row_count"] == 5
    assert data["exported_at"] and data["scope"]
    assert data["truncated"] is False


def test_export_rbac_employee_only_self(app, session):
    users = _seed(session)
    payload, _ctype, _fn = chat_exports.export_report(
        users["employee"], "payroll", "csv")
    text = payload.decode("utf-8-sig")
    assert "Trần Văn Minh" in text
    assert "Phạm Thị Lan" not in text
    assert "Trần Quốc Bảo" not in text


def test_export_rbac_recruitment_blocked_for_employee(app, session):
    users = _seed(session)
    with pytest.raises(ApiError) as exc:
        chat_exports.export_report(users["employee"], "recruitment", "excel")
    assert exc.value.status_code == 403
