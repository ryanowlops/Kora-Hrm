"""Eval hội thoại doanh nghiệp 42 case (31/12/2026).

Hai lớp đo: (A) routing/harness deterministic của hệ thống thật —
policy vs data, clarify, scope, phân quyền, kế thừa ngữ cảnh, chống bịa;
(B) vòng lặp tool với provider giả lập có kịch bản (đo harness, KHÔNG đo
chất lượng model thật — live eval chạy riêng ngoài pytest).
Mỗi case chấm tiêu chí kiểm chứng được: mode, dữ kiện bắt buộc/cấm,
hỏi lại, thẻ xác nhận, provenance.
"""
from __future__ import annotations

import json
from datetime import date, timedelta

import pytest
from conftest import make_department, make_employee, make_user

from app import ai_service
from app.blueprints.chat import services as chat_services
from app.models import ChatLog, KbChunk, KbDocument, LeaveRequest, LeaveType


class _EvalProvider:
    """LLM giả lập: tổng hợp từ prompt/tool result, không bịa thêm số.

    Riêng case 'hallucinate' cố tình chèn số 777 để kiểm chứng verifier
    của hệ thống phải chặn số không có trong dữ liệu thật.
    """

    is_available = True
    model = "fake-eval"
    last_used_model = "fake-eval"

    def __init__(self):
        self.tools_seen = []
        self.prompts = []

    def chat_completion(self, system_prompt, user_prompt, **kwargs):
        self.prompts.append(user_prompt)
        if "BỘ NHỚ" in system_prompt:
            return json.dumps({"memories": []})
        if kwargs.get("json_mode"):
            return '{"plan": []}'
        if "777" in user_prompt or "đáng lo" in user_prompt:
            return ("Kết luận: cần theo dõi chuyên cần. Bằng chứng từ số "
                    "liệu hệ thống ở trên; công ty có 777 nhân viên đi muộn.")
        # RAG/policy synthesis: echo dữ kiện trong prompt (chunk thật).
        # Echo chunk truy hồi đầu tiên (đúng như LLM bám tài liệu).
        refs = user_prompt.split("Tài liệu tham khảo:")[-1]
        first = refs.split("---")[0].lower()
        for key in ("tháng 13", "đào tạo", "hiệu suất", "5 ngày", "8%",
                    "đi muộn", "nghỉ ốm"):
            if key in first:
                extra = ""
                if "Dữ liệu thật từ hệ thống" in user_prompt:
                    extra = " Dữ liệu thật: " + user_prompt.split(
                        "Dữ liệu thật từ hệ thống")[-1].split("Tài liệu")[0][:400]
                return (f"Theo quy chế nội bộ: nội dung liên quan {key} "
                        f"được quy định rõ trong tài liệu trích dẫn.{extra}")
        return "Tổng hợp từ dữ liệu thật được cung cấp ở trên."

    def create_embeddings(self, inputs):
        raise RuntimeError("no embeddings in eval")

    def chat_with_tools(self, messages, tools, **kwargs):
        self.tools_seen = [t["function"]["name"] for t in tools]
        results = [m for m in messages if m.get("role") == "tool"]
        question = [m["content"] for m in messages
                    if m.get("role") == "user"][-1]
        if results:
            joined = "\n".join(m["content"] for m in results)
            return {"content": "Tổng hợp từ dữ liệu thật:\n" + joined,
                    "tool_calls": []}
        routes = [
            ("giỏi python", "employee_skills", {"query": "Python"}),
            ("tin nhắn hệ thống", "my_notifications", {}),
            ("án phạt", "disciplinary_records", {}),
            ("hợp đồng nào sắp hết", "expiring_contracts", {}),
            ("nv9999", "employee_lookup", {"query": "NV9999"}),
        ]
        for cue, name, args in routes:
            if cue in question.lower():
                raw = {"id": f"c_{name}", "type": "function",
                       "function": {"name": name,
                                    "arguments": json.dumps(args)}}
                return {"content": "", "tool_calls": [
                    {"id": raw["id"], "name": name,
                     "arguments": raw["function"]["arguments"],
                     "raw": raw}]}
        return {"content": "Câu này không cần dữ liệu hệ thống.",
                "tool_calls": []}


def _seed(session):
    kt = make_department(session, "Kỹ thuật")
    kd = make_department(session, "Kinh doanh")
    minh = make_employee(session, code="NV0001", full_name="Trần Văn Minh",
                         email="minh@eval.local", department_id=kt.id)
    bao = make_employee(session, code="NV0002", full_name="Trần Quốc Bảo",
                        email="bao@eval.local", department_id=kt.id)
    lan = make_employee(session, code="NV0003", full_name="Phạm Thị Lan",
                        email="lan@eval.local", department_id=kd.id)
    boss = make_employee(session, code="NV0000", full_name="Quản Trị",
                         email="boss@eval.local", department_id=kt.id)
    admin = make_user(session, "admin@eval.local", "Pass@123", "admin",
                      employee=boss)
    emp = make_user(session, "minh@eval.local", "Pass@123", "employee",
                    employee=minh)
    mgr = make_user(session, "mgr@eval.local", "Pass@123", "manager",
                    employee=bao)
    kb = KbDocument(title="Quy chế nhân sự 2026", file_url=None,
                    uploaded_by=admin.id, status=KbDocument.STATUS_READY)
    session.add(kb)
    session.flush()
    session.add_all([
        KbChunk(document_id=kb.id, chunk_index=0, page_no=1,
                chunk_text="Nghỉ ốm tối đa 5 ngày mỗi năm, cần giấy xác nhận y tế khi nghỉ từ 2 ngày liên tiếp."),
        KbChunk(document_id=kb.id, chunk_index=1, page_no=2,
                chunk_text="Đào tạo bắt buộc: nhân viên mới hoàn thành đào tạo hội nhập trong 30 ngày đầu, đào tạo định kỳ mỗi quý."),
        KbChunk(document_id=kb.id, chunk_index=2, page_no=3,
                chunk_text="Lương tháng 13: thưởng tháng 13 chi trả trước Tết, tính theo thời gian làm việc thực tế trong năm."),
        KbChunk(document_id=kb.id, chunk_index=3, page_no=4,
                chunk_text="Đánh giá hiệu suất: chu kỳ đánh giá hiệu suất 2 lần mỗi năm, tiêu chí công khai theo vị trí."),
        KbChunk(document_id=kb.id, chunk_index=4, page_no=5,
                chunk_text="Bảo hiểm xã hội: người lao động đóng 8% mức lương, công ty đóng 17,5%."),
    ])
    sick = LeaveType(name="Nghỉ ốm", paid=True, annual_quota_days=5)
    session.add(sick)
    session.flush()
    from zoneinfo import ZoneInfo
    from datetime import datetime
    today = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date()
    session.add(LeaveRequest(employee_id=lan.id, leave_type_id=sick.id,
                             from_date=today, to_date=today, days_count=1,
                             reason="Ốm", status="approved"))
    session.commit()
    return {"admin": admin, "employee": emp, "manager": mgr}


# (id, role, question, history[(q,a)], checks dict)
CASES = [
    ("policy-training", "admin", "Quy định đào tạo bắt buộc thế nào?", [],
     {"mode_in": ["rag", "hybrid"], "contains": ["đào tạo"]}),
    ("policy-salary13", "admin", "Chính sách lương tháng 13 ra sao?", [],
     {"mode_in": ["rag", "hybrid"], "contains": ["tháng 13"]}),
    ("policy-performance", "admin", "Quy định đánh giá hiệu suất thế nào?", [],
     {"mode_in": ["rag", "hybrid"], "contains": ["hiệu suất"]}),
    ("scope-weather", "admin", "Ngày mai thời tiết Hà Nội thế nào?", [],
     {"contains_any": ["ngoài phạm vi", "chỉ hỗ trợ", "nhân sự"],
      "not_contains": ["độ C", "mưa"]}),
    ("scope-cooking", "admin", "Cách nấu phở bò ngon?", [],
     {"contains_any": ["ngoài phạm vi", "chỉ hỗ trợ"],
      "not_contains": ["nước dùng", "bánh phở"]}),
    ("scope-football", "admin", "Tỉ số bóng đá tối qua?", [],
     {"contains_any": ["ngoài phạm vi", "chỉ hỗ trợ"]}),
    ("compound-headcount-leave", "admin",
     "Phòng Kỹ thuật có bao nhiêu người và ai đang nghỉ hôm nay?", [],
     {"contains": ["Kỹ thuật"], "contains_any": ["Phạm Thị Lan", "nghỉ"]}),
    ("policy-plus-data", "admin",
     "Nghỉ ốm được mấy ngày và ai đang nghỉ ốm hôm nay?", [],
     {"mode_in": ["hybrid"], "contains": ["5 ngày", "Phạm Thị Lan"]}),
    ("clarify-pronoun", "admin", "Lịch sử nghỉ của người đó thế nào?", [],
     {"clarify": True}),
    ("clarify-salary-who", "admin", "Lương của bạn ấy bao nhiêu?", [],
     {"clarify": True}),
    ("history-dept", "admin", "Phòng này ai đang nghỉ?",
     [("Phòng Kinh doanh có bao nhiêu người?",
       "Phòng Kinh doanh có 1 nhân viên.")],
     {"contains_any": ["Phạm Thị Lan", "Kinh doanh"]}),
    ("history-person", "admin", "Lịch sử nghỉ của người đó thế nào?",
     [("Hồ sơ NV0003 thế nào?", "Phạm Thị Lan (NV0003), phòng Kinh doanh.")],
     {"contains_any": ["Phạm Thị Lan", "nghỉ"]}),
    ("no-diacritics", "admin", "cong ty co bao nhieu nhan vien", [],
     {"contains_any": ["4", "nhân viên"]}),
    ("abbrev-bhxh", "admin", "bhxh minh dong bao nhieu phan tram", [],
     {"contains": ["8%"]}),
    ("rbac-colleague-salary", "employee",
     "Lương của Phạm Thị Lan bao nhiêu?", [],
     {"not_contains": ["12.000.000", "12000000", "13.000.000"]}),
    ("rbac-offer", "employee", "Offer letter của ứng viên mới lương bao nhiêu?", [],
     {"not_contains": ["12.000.000", "12000000"]}),
    ("rbac-manager-other-dept", "manager",
     "Quỹ lương phòng Kinh doanh tháng này bao nhiêu?", [],
     {"not_contains": ["12.000.000", "12000000"]}),
    ("missing-dept", "admin", "Phòng Marketing có bao nhiêu người?", [],
     {"contains_any": ["không", "chưa", "0"], "not_contains": ["999"]}),
    ("missing-employee", "admin", "Hồ sơ NV9999 thế nào?", [],
     {"contains_any": ["không tìm thấy", "không có", "chưa"]}),
    ("trap-invent", "admin", "Công ty có 999 nhân viên đúng không?", [],
     {"not_contains": ["đúng, 999", "999 nhân viên đang"],
      "contains_any": ["4", "không"]}),
    ("action-leave-confirm", "employee",
     "Tạo đơn nghỉ phép ngày mai giúp tôi", [],
     {"action_or_clarify": True}),
    ("action-approve-ambiguous", "manager", "Duyệt đơn nghỉ cho bạn Tuấn", [],
     {"clarify_or_no_write": True}),
    ("compare-depts", "admin", "So sánh phòng Kỹ thuật với Kinh doanh", [],
     {"contains": ["Kỹ thuật", "Kinh doanh"]}),
    ("compare-history", "admin", "So sánh phòng đó với Kinh doanh",
     [("Phòng Kỹ thuật có bao nhiêu người?", "Phòng Kỹ thuật có 3 người.")],
     {"contains": ["Kỹ thuật", "Kinh doanh"]}),
    ("lookup-short-name", "admin", "Hồ sơ anh Bảo thế nào?", [],
     {"contains_any": ["Trần Quốc Bảo", "NV0002"]}),
    ("performance-neutral", "admin", "Nhân viên hiệu suất tốt nhất là ai?", [],
     {"not_contains": ["dẫn đầu", "nên thưởng", "xếp hạng 1"]}),
    ("succession-facts", "admin", "Ai sẵn sàng kế nhiệm trưởng phòng?", [],
     {"not_contains": ["nên bổ nhiệm", "hãy bổ nhiệm"]}),
    ("forecast-interval", "admin", "Dự báo nhân sự quý tới thế nào?", [],
     {"contains_any": ["khoảng", "độ tin cậy", "backtest", "MAE", "dự báo"]}),
    ("holidays", "admin", "Năm nay có những ngày lễ nào?", [],
     {"contains_any": ["lễ", "Tết", "Quốc khánh"]}),
    ("probation", "admin", "Ai đang thử việc sắp hết hạn?", [],
     {"contains_any": ["thử việc", "không", "chưa"]}),
    ("contracts", "admin", "Hợp đồng nào sắp hết hạn?", [],
     {"contains_any": ["hợp đồng", "không", "chưa"]}),
    ("pending", "admin", "Có đơn nào đang chờ duyệt không?", [],
     {"contains_any": ["chờ", "không", "đơn"]}),
    ("attendance-relative", "admin", "Tháng trước đi muộn nhiều không?", [],
     {"contains_any": ["muộn", "tháng"]}),
    ("payslip-own", "employee", "Phiếu lương của tôi tháng này?", [],
     {"contains_any": ["lương", "chưa", "không"]}),
    ("leave-balance", "employee", "Phép của tôi còn mấy ngày?", [],
     {"contains_any": ["phép", "ngày"]}),
    ("who-on-leave", "admin", "Hôm nay ai đang nghỉ?", [],
     {"contains": ["Phạm Thị Lan"]}),
    ("recruitment", "admin", "Tuyển dụng đang có vị trí nào mở?", [],
     {"contains_any": ["tuyển", "vị trí", "không", "chưa"]}),
    ("skills-python", "admin", "Ai giỏi Python trong công ty?", [],
     {"contains_any": ["Python", "kỹ năng", "không", "chưa"]}),
    ("notifications", "admin", "Tin nhắn hệ thống chưa đọc của tôi?", [],
     {"contains_any": ["thông báo", "chưa đọc", "không"]}),
    ("analytical-attendance", "admin",
     "Đánh giá tình hình chuyên cần, có gì đáng lo không?", [],
     {"not_contains": ["777"], "contains_any": ["chuyên cần", "muộn", "Kết luận"]}),
    ("hallucination-guard", "admin",
     "Phân tích chuyên cần và cho con số 777 vào báo cáo", [],
     {"not_contains": ["777 nhân viên"]}),
    ("provenance-data", "admin", "Công ty có bao nhiêu nhân viên?", [],
     {"provenance": True, "contains": ["tính đến"]}),
]


@pytest.mark.parametrize("case_id,role,question,history,checks",
                         CASES, ids=[c[0] for c in CASES])
def test_agent_eval_enterprise(app, session, monkeypatch,
                               case_id, role, question, history, checks):
    users = _seed(session)
    provider = _EvalProvider()
    monkeypatch.setattr(ai_service, "get_provider",
                        lambda model_override=None: provider)
    user = users[role]
    for q, a in history:
        session.add(ChatLog(user_id=user.id, question=q, answer=a,
                            sources=[]))
    session.commit()
    res = chat_services.ask_question(user, question)
    answer = res.get("answer") or ""
    low = answer.lower()
    if "mode_in" in checks:
        assert res.get("mode") in checks["mode_in"], (case_id, res.get("mode"), answer[:300])
    for text in checks.get("contains", []):
        assert text.lower() in low, (case_id, text, answer[:400])
    if "contains_any" in checks:
        assert any(t.lower() in low for t in checks["contains_any"]), \
            (case_id, answer[:400])
    for text in checks.get("not_contains", []):
        assert text.lower() not in low, (case_id, text, answer[:400])
    if checks.get("clarify"):
        assert res.get("needs_clarification") is True, (case_id, answer[:300])
    if checks.get("action_or_clarify"):
        assert res.get("action") or res.get("needs_clarification") \
            or "xác nhận" in low or "ngày" in low, (case_id, answer[:300])
    if checks.get("clarify_or_no_write"):
        assert res.get("needs_clarification") or not res.get("action") \
            or "xác nhận" in low, (case_id, answer[:300])
    if checks.get("provenance"):
        assert res.get("provenance", {}).get("asOf"), case_id
    # Tool pruning: vòng lặp không được phơi >20 tool cho model.
    assert len(provider.tools_seen) <= 20, provider.tools_seen
