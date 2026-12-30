"""30/12/2026: agent truy xuất sâu + bộ nhớ dài hạn tự học.

Benchmark 8 case (provider giả lập): nhớ sở thích qua phiên, recall đúng
fact giữa nhiễu, dedupe, multi-hop 2 bước, RAG query mơ hồ, nối tiếp ngữ
cảnh, fact mâu thuẫn cập nhật, tra cứu đơn giản vẫn fast-path.
"""
from __future__ import annotations

import json
from datetime import date, timedelta

from conftest import make_department, make_employee, make_user

from app import ai_service
from app.blueprints.chat import agent as chat_agent
from app.blueprints.chat import memory as chat_memory
from app.blueprints.chat import services as chat_services
from app.models import ChatLog, KbChunk, KbDocument, LeaveRequest, LeaveType


class _LearnProvider:
    is_available = True
    model = "fake-learn"
    last_used_model = "fake-learn"

    def __init__(self):
        self.calls = []

    def chat_completion(self, system_prompt, user_prompt, **kwargs):
        self.calls.append({"system": system_prompt, "user": user_prompt, **kwargs})
        if "BỘ NHỚ DÀI HẠN" in system_prompt:
            return json.dumps({"memories": [
                {"content": "Phong cách trả lời ưa thích: dạng bảng ngắn gọn",
                 "category": "preference", "topic": "phong-cach-tra-loi",
                 "importance": 8},
                {"content": "Mối quan tâm chính: phòng Kinh doanh",
                 "category": "fact", "topic": "moi-quan-tam-chinh",
                 "importance": 7},
            ]}, ensure_ascii=False)
        if "lập kế hoạch" in system_prompt:
            return '{"plan": []}'
        return "Phân tích tổng hợp từ LLM giả lập."


def _admin(session, email="deep@test.local"):
    dept = make_department(session, name="Kỹ thuật")
    emp = make_employee(session, department_id=dept.id)
    return make_user(session, email, "Pass@123", "admin", employee=emp), dept


def test_benchmark_eight_cases(app, session, monkeypatch):
    user, dept_kt = _admin(session)
    dept_kd = make_department(session, name="Kinh doanh")
    for i in range(3):
        make_employee(session, department_id=dept_kd.id, code=f"KD{i}", email=f"kd{i}@test.local", full_name=f"Kinh Doanh {i}")
    provider = _LearnProvider()
    monkeypatch.setattr(ai_service, "get_provider",
                        lambda model_override=None: provider)
    results = {}

    # 1) Nhớ sở thích qua phiên: học từ lượt 1, recall ở lượt sau.
    saved = chat_memory.learn_from_turn(
        user.id, "Tôi thích báo cáo dạng bảng ngắn gọn, đang theo dõi phòng Kinh doanh",
        "Đã rõ.", provider=provider)
    assert len(saved) == 2
    block = chat_memory.format_memory_prompt(
        user.id, question="Báo cáo tình hình phòng Kinh doanh giúp tôi")
    assert "dạng bảng" in block and "Kinh doanh" in block
    results["1_nho_so_thich"] = "ok"

    # 2) Recall đúng fact giữa nhiều memory nhiễu.
    for i in range(10):
        chat_memory.add_memory(user.id, f"Ghi chú linh tinh số {i} về chủ đề {i}",
                               category="fact", source="manual", importance=9)
    chat_memory.add_memory(user.id, "Dự án đang theo dõi: tuyển dụng quý 1",
                           category="fact", source="manual", importance=5,
                           topic="du-an-theo-doi")
    recalled = chat_memory.recall_memories(
        user.id, question="Tiến độ tuyển dụng quý 1 thế nào?", limit=5)
    assert any("tuyển dụng quý 1" in r.content for r in recalled)
    assert len(recalled) <= 5
    results["2_recall_nhieu"] = [r.content for r in recalled]

    # 3) Dedupe gần trùng.
    before = len(chat_memory.list_memories(user.id, limit=50))
    chat_memory.add_memory(user.id, "Phong cách trả lời ưa thích: dạng bảng ngắn gọn nhé",
                           category="preference", topic="phong-cach-tra-loi")
    assert len(chat_memory.list_memories(user.id, limit=50)) == before
    results["3_dedupe"] = "ok"

    # 7) Fact mâu thuẫn cập nhật theo topic (đổi phòng phụ trách).
    chat_memory.add_memory(user.id, "Phòng ban phụ trách: Kỹ thuật",
                           category="profile", topic="phong-ban-phu-trach")
    chat_memory.add_memory(user.id, "Phòng ban phụ trách: Kinh doanh",
                           category="profile", topic="phong-ban-phu-trach")
    contents = [m["content"] for m in chat_memory.list_memories(user.id, limit=50)]
    assert "Phòng ban phụ trách: Kinh doanh" in contents
    assert "Phòng ban phụ trách: Kỹ thuật" not in contents
    results["7_mau_thuan"] = "ok"

    # 4) Multi-hop: phòng đông nhất -> rủi ro/chuyên cần (plan phụ thuộc).
    plan = chat_agent._detect_multi_intents(
        "Phòng nào đông nhất và rủi ro nghỉ việc ở đó ra sao, đề xuất giúp tôi")
    assert [p[0] for p in plan] == [
        "department_headcount", "attrition_risk", "attendance_deep_analytics"]
    res = chat_services.ask_question(
        user, "Phòng nào đông nhất và rủi ro nghỉ việc ở đó ra sao, đề xuất giúp tôi")
    assert res["answer"].strip()
    assert res["agent_meta"]["mode"] == "multi_step"
    results["4_multi_hop"] = res["agent_meta"]["routing"]["reason"]

    # 5) RAG query mơ hồ: đồng nghĩa mở rộng vẫn tìm thấy chunk nghỉ ốm.
    kb = KbDocument(title="Quy chế", file_url=None, uploaded_by=user.id,
                    status=KbDocument.STATUS_READY)
    session.add(kb)
    session.flush()
    session.add(KbChunk(document_id=kb.id, chunk_index=0, page_no=1,
                        chunk_text="Nghỉ ốm cần giấy xác nhận của cơ sở y tế, "
                                   "hưởng chế độ bảo hiểm xã hội."))
    session.commit()
    contexts, mode = chat_services.retrieve_contexts("Bị bệnh thì sao?")
    assert contexts and "Nghỉ ốm" in contexts[0]["text"]
    results["5_rag_mo_ho"] = mode

    # 6) Nối tiếp ngữ cảnh: lịch sử vào prompt LLM.
    session.add(ChatLog(user_id=user.id, question="Phòng Kinh doanh chấm công thế nào?",
                        answer="Kinh doanh có 2 người đi muộn."))
    session.commit()
    chat_services.ask_question(user, "Còn phòng Kỹ thuật thì sao, đề xuất cải thiện gì?")
    assert any("Kinh doanh có 2 người đi muộn" in c["user"]
               for c in provider.calls)
    results["6_noi_tiep"] = "ok"

    # 8) Tra cứu đơn giản vẫn fast-path (không gọi LLM tổng hợp).
    before_calls = len([c for c in provider.calls
                        if "BỘ NHỚ" not in c["system"]
                        and "lập kế hoạch" not in c["system"]])
    res = chat_services.ask_question(user, "Tôi còn bao nhiêu ngày phép?")
    after_calls = len([c for c in provider.calls
                       if "BỘ NHỚ" not in c["system"]
                       and "lập kế hoạch" not in c["system"]])
    assert res["model_used"] == "Fast-Path (0 LLM)"
    assert after_calls == before_calls
    results["8_fast_path"] = res["model_used"]
    print("\nBENCHMARK 8:", json.dumps(results, ensure_ascii=False, default=str))


def test_new_tools_department_compare_and_leave_history(app, session):
    user, dept_kt = _admin(session, "tools@test.local")
    dept_kd = make_department(session, name="Kinh doanh")
    emp = make_employee(session, department_id=dept_kd.id, code="NV7777",
                        full_name="Nguyễn Văn Test", email="nv7777@test.local")
    ltype = LeaveType(name="Phép năm", annual_quota_days=12)
    session.add(ltype)
    session.flush()
    session.add(LeaveRequest(
        employee_id=emp.id, leave_type_id=ltype.id,
        from_date=date.today() - timedelta(days=5),
        to_date=date.today() - timedelta(days=4), days_count=2,
        status=LeaveRequest.STATUS_APPROVED))
    session.commit()

    res = chat_services.ask_question(user, "So sánh phòng Kỹ thuật và Kinh doanh")
    assert "Kỹ thuật" in res["answer"] and "Kinh doanh" in res["answer"]
    res2 = chat_services.ask_question(
        user, "Lịch sử nghỉ của Nguyễn Văn Test thế nào?")
    assert "Nguyễn Văn Test" in res2["answer"] and "2" in res2["answer"]


def test_learn_gate_and_failure_safe(app, session):
    user, _ = _admin(session, "gate@test.local")
    # Câu tra cứu thường không kích hoạt học (không tốn LLM).
    assert not chat_memory.should_learn("Công ty có bao nhiêu nhân viên?")
    assert chat_memory.should_learn("Từ nay luôn trả lời ngắn gọn cho tôi")

    class _Boom:
        is_available = True
        model = "boom"

        def chat_completion(self, *a, **kw):
            raise RuntimeError("provider down")

    assert chat_memory.learn_from_turn(
        user.id, "Tôi thích báo cáo dạng bảng", provider=_Boom()) == []


def test_benchmark_9_top_performers_ranked_names(app, session, monkeypatch):
    """Case thật 30/12: 'báo cáo nhân viên hiệu suất tốt' phải ra dữ kiện
    hiệu suất có tên, không card trống — cả khi có điểm lẫn khi thiếu điểm.
    Ranh giới nhân sự nhạy cảm: sắp xếp trung tính theo họ tên, không điểm
    tổng hợp/xếp hạng/đề xuất cho từng người."""
    from app.models import (KeyResult, Kudo, Objective, PerformanceCycle,
                            PerformanceReview)

    user, dept = _admin(session, "top@test.local")
    cycle = PerformanceCycle(name="Q4/2026", start_date=date(2026, 10, 1),
                             end_date=date(2026, 12, 31), status="active")
    session.add(cycle)
    session.flush()
    specs = [("Nguyễn Top Một", 95, 90), ("Trần Giữa Hai", 80, 70),
             ("Lê Cuối Ba", 55, 40)]
    for i, (name, score, okr_pct) in enumerate(specs):
        emp = make_employee(session, department_id=dept.id, code=f"TOP{i}",
                            full_name=name, email=f"top{i}@test.local")
        session.add(PerformanceReview(
            cycle_id=cycle.id, employee_id=emp.id, review_type="manager",
            score=score, status="submitted"))
        obj = Objective(cycle_id=cycle.id, employee_id=emp.id,
                        title=f"OKR {name}", status="active")
        session.add(obj)
        session.flush()
        session.add(KeyResult(objective_id=obj.id, title="KR",
                              target_value=100, current_value=okr_pct))
    session.commit()

    provider = _LearnProvider()
    monkeypatch.setattr(ai_service, "get_provider",
                        lambda model_override=None: provider)
    res = chat_services.ask_question(
        user, "Tìm kiếm làm báo cáo tổng hợp các nhân viên có hiệu suất tốt")
    ans = res["answer"]
    assert "Nguyễn Top Một" in ans and "Trần Giữa Hai" in ans
    # Thứ tự trung tính theo họ tên, không theo điểm review/OKR.
    assert ans.index("Lê Cuối Ba") < ans.index("Nguyễn Top Một") < ans.index("Trần Giữa Hai")
    assert "95" in ans  # điểm review gốc thật, không "—"
    assert "không xếp hạng" in ans
    for banned in ("điểm tổng hợp ·", "dẫn đầu", "Nhận định"):
        assert banned not in ans, banned
    widget = res.get("widget") or {}
    rows = (widget.get("table") or {}).get("rows") or []
    assert rows and rows[0][0] == "Lê Cuối Ba"
    assert "Điểm TH" not in (widget.get("table") or {}).get("columns", [])

    # Thiếu điểm review (production hiện tại): nói rõ thiếu dữ liệu, vẫn có
    # tên + dữ kiện gốc còn lại, không dùng tín hiệu thay thế để xếp hạng.
    PerformanceReview.query.delete()
    session.commit()
    res2 = chat_services.ask_question(
        user, "Top nhân viên hiệu suất tốt nhất là ai?")
    assert "Nguyễn Top Một" in res2["answer"]
    assert "chưa có điểm đánh giá" in res2["answer"]
    print("\nBENCHMARK 9 top:", ans.splitlines()[1][:120])
