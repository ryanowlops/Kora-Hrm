"""30/12/2026: agent nhiều công cụ hơn + vòng lặp chọn tool thật.

Benchmark: câu hỏi tự nhiên KHÔNG khớp mẫu deterministic -> LLM (giả lập)
tự chọn tool qua function calling, kết quả tool thật quay lại model tổng
hợp. Phủ module mới (kỷ luật/tài liệu/onboarding/offboarding/phỏng vấn/
ca/kỹ năng/thông báo/offer/kudos) + lương phòng + hợp đồng + nhân viên
cụ thể + đa vòng + 2 case vượt quyền + fallback khi provider lỗi.
"""
from __future__ import annotations

import json
from datetime import date, time, timedelta

from conftest import make_department, make_employee, make_user

from app import ai_service
from app.blueprints.chat import services as chat_services
from app.blueprints.chat import tool_loop, tools as chat_tools
from app.models import (
    Candidate,
    Contract,
    DisciplinaryRecord,
    EmployeeDocument,
    EmployeeSkill,
    InterviewSession,
    JobPosting,
    Kudo,
    Notification,
    OfferLetter,
    OffboardingProcess,
    OffboardingTask,
    OnboardingPlan,
    OnboardingTask,
    PayrollItem,
    PayrollPeriod,
    PointsLedger,
    ShiftAssignment,
    ShiftDefinition,
    ShiftSwapRequest,
    Skill,
)

# Câu tự nhiên -> tool model giả lập sẽ chọn (như LLM thật đọc schema).
_ROUTE = [
    ("án phạt", "disciplinary_records", {}),
    ("giấy tờ của", "document_search", {"query": "Trần Văn Minh"}),
    ("hoà nhập", "onboarding_progress", {}),
    ("rời công ty", "offboarding_progress", {}),
    ("đánh giá ứng viên bằng AI", "interview_sessions", {}),
    ("lịch trực", "shift_overview", {"days": 7}),
    ("giỏi Python", "employee_skills",
     {"query": "Python", "department": "Kỹ thuật"}),
    ("tin nhắn hệ thống", "my_notifications", {}),
    ("mời vào làm", "offer_letters", {}),
    ("tuyên dương", "recognition_feed", {}),
    ("chi phí nhân sự từng phòng", "payroll_deep_analytics", {}),
    ("cam kết lao động", "expiring_contracts", {}),
    ("hồ sơ của NV0002", "employee_lookup", {"query": "NV0002"}),
]


class _ToolProvider:
    """LLM giả lập biết function calling: chọn tool theo ý câu hỏi."""

    is_available = True
    model = "fake-tools"
    last_used_model = "fake-tools"

    def __init__(self):
        self.loop_calls = 0
        self.tools_seen = []

    def chat_completion(self, system_prompt, user_prompt, **kwargs):
        if "BỘ NHỚ" in system_prompt:
            return json.dumps({"memories": []})
        return '{"plan": []}'

    def create_embeddings(self, inputs):
        raise RuntimeError("no embeddings in test")

    def chat_with_tools(self, messages, tools, **kwargs):
        self.loop_calls += 1
        self.tools_seen = [t["function"]["name"] for t in tools]
        tool_results = [m for m in messages if m.get("role") == "tool"]
        question = [m["content"] for m in messages
                    if m.get("role") == "user"][-1]
        # Đa vòng: hỏi cả phạt lẫn tuyên dương -> gọi 2 tool nối tiếp.
        if "vừa bị phạt vừa được tuyên dương" in question:
            if len(tool_results) == 0:
                return self._call("disciplinary_records", {})
            if len(tool_results) == 1:
                return self._call("recognition_feed", {})
        if tool_results:
            joined = "\n".join(m["content"] for m in tool_results)
            return {"content": "Tổng hợp từ dữ liệu thật:\n" + joined,
                    "tool_calls": []}
        for cue, name, args in _ROUTE:
            if cue.lower() in question.lower():
                return self._call(name, args)
        return {"content": "Câu này không cần dữ liệu hệ thống.",
                "tool_calls": []}

    @staticmethod
    def _call(name, args):
        raw = {"id": f"call_{name}", "type": "function",
               "function": {"name": name,
                            "arguments": json.dumps(args, ensure_ascii=False)}}
        return {"content": "", "tool_calls": [
            {"id": raw["id"], "name": name,
             "arguments": raw["function"]["arguments"], "raw": raw}]}


def _seed(session):
    today = date.today()
    dept = make_department(session, name="Kỹ thuật")
    minh = make_employee(session, code="NV0001", full_name="Trần Văn Minh",
                         email="minh@test.local", department_id=dept.id)
    lan = make_employee(session, code="NV0002", full_name="Phạm Thị Lan",
                        email="lan@test.local", department_id=dept.id,
                        manager_id=minh.id)
    admin = make_user(session, "admin@test.local", "Pass@123", "admin",
                      employee=minh)
    emp_user = make_user(session, "lan@test.local", "Pass@123", "employee",
                         employee=lan)

    session.add(DisciplinaryRecord(
        employee_id=lan.id, type="written", severity="medium",
        title="Đi muộn nhiều lần", issued_date=today - timedelta(days=5),
        status="active"))
    session.add(EmployeeDocument(
        employee_id=minh.id, doc_type="certificate", title="Chứng chỉ AWS",
        original_filename="aws.pdf", stored_path="documents/aws.pdf",
        expiry_date=today + timedelta(days=30), uploaded_by=admin.id))
    plan = OnboardingPlan(employee_id=lan.id, start_date=today - timedelta(days=7),
                          status="in_progress")
    session.add(plan)
    session.flush()
    session.add_all([
        OnboardingTask(plan_id=plan.id, title="Nhận laptop", status="done",
                       due_date=today - timedelta(days=6)),
        OnboardingTask(plan_id=plan.id, title="Học quy chế", status="pending",
                       due_date=today - timedelta(days=1)),
    ])
    proc = OffboardingProcess(employee_id=lan.id,
                              last_working_day=today + timedelta(days=14),
                              status="in_progress")
    session.add(proc)
    session.flush()
    session.add_all([
        OffboardingTask(process_id=proc.id, title="Bàn giao code", is_done=True),
        OffboardingTask(process_id=proc.id, title="Trả laptop", is_done=False),
    ])
    job = JobPosting(title="Backend Developer", department_id=dept.id,
                     quantity=1, status=JobPosting.STATUS_OPEN)
    session.add(job)
    session.flush()
    cand = Candidate(job_id=job.id, full_name="Ứng Viên A",
                     email="a@test.local", status="interview")
    session.add(cand)
    session.flush()
    session.add(InterviewSession(
        job_id=job.id, guest_name="Ứng Viên A", status="finished",
        overall_score=82.0, finished_at=None))
    session.add(OfferLetter(
        candidate_id=cand.id, job_id=job.id, salary=25000000,
        start_date=today + timedelta(days=30),
        deadline=today + timedelta(days=7), status="sent",
        letter_body="Thư mời nhận việc"))
    shift = ShiftDefinition(name="Ca sáng", start_time=time(8, 0),
                            end_time=time(17, 0))
    session.add(shift)
    session.flush()
    session.add(ShiftAssignment(employee_id=lan.id, shift_id=shift.id,
                                work_date=today + timedelta(days=1)))
    session.add(ShiftSwapRequest(requester_id=lan.id, target_id=minh.id,
                                 work_date=today + timedelta(days=2),
                                 status="pending"))
    skill = Skill(name="Python", category="Lập trình")
    session.add(skill)
    session.flush()
    session.add(EmployeeSkill(employee_id=minh.id, skill_id=skill.id, level=5))
    session.add(Notification(user_id=admin.id, type="system",
                             title="Đơn phép chờ duyệt", content="Có 1 đơn mới",
                             is_read=False))
    session.add(Kudo(from_user_id=admin.id, to_employee_id=lan.id,
                     badge="Ngôi sao tuần", message="Hoàn thành xuất sắc"))
    session.add(PointsLedger(employee_id=lan.id, delta=50,
                             source_type="kudo", source_ref="test-1", note="Khen thưởng"))
    # Hợp đồng sắp hết hạn của Lan (make_employee đã tạo HĐ vô thời hạn).
    session.add(Contract(employee_id=lan.id, contract_type="xac dinh thoi han",
                         start_date=today - timedelta(days=300),
                         end_date=today + timedelta(days=20),
                         base_salary=15000000, allowance=0, status="active"))
    period = PayrollPeriod(month=today.month, year=today.year,
                           standard_workdays=22, status="locked")
    session.add(period)
    session.flush()
    for emp, total in ((minh, 13000000), (lan, 15000000)):
        session.add(PayrollItem(period_id=period.id, employee_id=emp.id,
                                workdays_paid=22, base_salary=total,
                                allowance=0, insurance_deduction=0,
                                other_deduction=0, total_salary=total))
    session.commit()
    return admin, emp_user, minh, lan


_CASES = [
    ("Trong công ty hiện có ai đang mang án phạt nội bộ không, mức độ ra sao?",
     "disciplinary_records", "Phạm Thị Lan"),
    ("Giấy tờ của Trần Văn Minh còn sắp hết hạn gì không?",
     "document_search", "Chứng chỉ AWS"),
    ("Bạn mới vào hoà nhập tới đâu rồi, có việc nào trễ hạn không?",
     "onboarding_progress", "1/2"),
    ("Người sắp rời công ty bàn giao tới đâu rồi?",
     "offboarding_progress", "1/2"),
    ("Kết quả các buổi đánh giá ứng viên bằng AI gần đây thế nào?",
     "interview_sessions", "82"),
    ("Tuần tới lịch trực của mọi người xếp thế nào, có ai xin hoán đổi không?",
     "shift_overview", "Ca sáng"),
    ("Phòng Kỹ thuật ai giỏi Python nhất?",
     "employee_skills", "Trần Văn Minh"),
    ("Tôi có tin nhắn hệ thống nào chưa xem không?",
     "my_notifications", "Đơn phép chờ duyệt"),
    ("Ứng viên được mời vào làm đã phản hồi chưa?",
     "offer_letters", "Ứng Viên A"),
    ("Dạo này ai được đồng nghiệp tuyên dương nhiều?",
     "recognition_feed", "Ngôi sao tuần"),
    ("Chi phí nhân sự từng phòng chênh nhau thế nào?",
     "payroll_deep_analytics", "Kỹ thuật"),
    ("Có ai sắp hết hạn cam kết lao động cần gia hạn không?",
     "expiring_contracts", "Phạm Thị Lan"),
    ("Cho tôi xem nhanh hồ sơ của NV0002",
     "employee_lookup", "Phạm Thị Lan"),
]


def test_tool_loop_benchmark(app, session, monkeypatch):
    admin, _emp, _minh, _lan = _seed(session)
    provider = _ToolProvider()
    monkeypatch.setattr(ai_service, "get_provider",
                        lambda model_override=None: provider)

    # Registry phủ toàn bộ tool đọc, không có tool ghi/xuất file.
    assert len(tool_loop.TOOL_SPECS) == 49
    assert "export_file" not in tool_loop.TOOL_NAMES
    assert len(chat_tools.ALL_INTENTS) == 51

    for question, tool_name, expect in _CASES:
        # Câu tự nhiên không khớp mẫu cứng -> buộc đi vòng lặp agent.
        assert chat_tools.detect_intent(question) is None, question
        res = chat_services.ask_question(admin, question)
        assert res["agent_meta"]["mode"] == "tool_loop", (question, res)
        assert res["agent_meta"]["toolsUsed"] == [tool_name], question
        assert expect in res["answer"], (question, res["answer"])
    assert 0 < len(provider.tools_seen) <= 20  # thu hẹp theo nhóm nghiệp vụ
    assert set(provider.tools_seen) <= tool_loop.TOOL_NAMES

    # Đa vòng: 2 tool nối tiếp trong 1 câu hỏi.
    res = chat_services.ask_question(
        admin, "Ai vừa bị phạt vừa được tuyên dương vậy?")
    assert res["agent_meta"]["toolsUsed"] == [
        "disciplinary_records", "recognition_feed"]
    assert "Phạm Thị Lan" in res["answer"]

    # Tra cứu rõ mẫu vẫn fast-path, không gọi vòng lặp LLM.
    before = provider.loop_calls
    res = chat_services.ask_question(admin, "Tôi còn bao nhiêu ngày phép?")
    assert provider.loop_calls == before
    assert res["mode"] == "live_data"


def test_tool_loop_rbac(app, session, monkeypatch):
    _admin, emp_user, _minh, _lan = _seed(session)
    provider = _ToolProvider()
    monkeypatch.setattr(ai_service, "get_provider",
                        lambda model_override=None: provider)

    # Vượt quyền 1: employee hỏi offer (có lương) -> chặn, không lộ lương.
    res = chat_services.ask_question(
        emp_user, "Ứng viên được mời vào làm đã phản hồi chưa?")
    assert "chỉ phòng HR" in res["answer"]
    assert "25.000.000" not in res["answer"]

    # Vượt quyền 2: employee hỏi kỷ luật -> chỉ thấy của mình, không lộ
    # dữ liệu người khác (bản ghi duy nhất là của chính Lan nên thấy được;
    # tài liệu của Minh thì không).
    res = chat_services.ask_question(
        emp_user, "Giấy tờ của Trần Văn Minh còn sắp hết hạn gì không?")
    assert "Chứng chỉ AWS" not in res["answer"]


def test_tool_loop_fallback(app, session, monkeypatch):
    admin, _emp, _minh, _lan = _seed(session)

    class _BrokenProvider(_ToolProvider):
        def chat_with_tools(self, messages, tools, **kwargs):
            raise RuntimeError("provider does not support tools")

    monkeypatch.setattr(ai_service, "get_provider",
                        lambda model_override=None: _BrokenProvider())
    # Provider lỗi tool calling -> fallback luồng cũ, không crash.
    res = chat_services.ask_question(
        admin, "Trong công ty hiện có ai đang mang án phạt nội bộ không?")
    assert res["answer"].strip()

    # Model không gọi tool (quy chế) -> nhường RAG, không bịa số liệu.
    provider = _ToolProvider()
    monkeypatch.setattr(ai_service, "get_provider",
                        lambda model_override=None: provider)
    res = chat_services.ask_question(
        admin, "Quy chế nghỉ phép của công ty quy định thế nào?")
    assert res["agent_meta"]["mode"] != "tool_loop"


def test_sanitize_args():
    assert tool_loop._sanitize_args(
        "top_performers", {"limit": 999, "hack": "x"}) == {"limit": 50}
    assert tool_loop._sanitize_args(
        "payslip", {"month": 13, "year": "2026"}) == {"year": 2026}
    assert tool_loop._sanitize_args(
        "document_search", {"doc_type": "evil", "query": " Minh "}) == {
            "query": "Minh"}
    assert tool_loop._sanitize_args("delete_everything", {}) == {}
    text, _ = tool_loop.run_tool(None, "delete_everything", {}, "?")
    assert "không nằm trong danh sách" in text
