"""30/12/2026: RAG bớt cứng nhắc — hiểu không dấu/viết tắt, kết hợp
chính sách + số liệu thật, áp dụng vào tình huống cá nhân người hỏi."""
from __future__ import annotations

import json
from datetime import date

from conftest import make_department, make_employee, make_user

from app import ai_service
from app.blueprints.chat import services as chat_services
from app.models import KbChunk, KbDocument, LeaveRequest, LeaveType


class _RagProvider:
    is_available = True
    model = "fake-rag"
    last_used_model = "fake-rag"

    def __init__(self):
        self.prompts = []

    def chat_completion(self, system_prompt, user_prompt, **kwargs):
        self.prompts.append(user_prompt)
        if "BỘ NHỚ" in system_prompt:
            return json.dumps({"memories": []})
        if "lập kế hoạch" in system_prompt:
            return '{"plan": []}'
        if "Dữ liệu thật từ hệ thống" in user_prompt:
            # Tổng hợp cả quy chế lẫn số liệu thật trong cùng câu trả lời.
            assert "5 ngày" in user_prompt and "Phạm Thị Lan" in user_prompt
            return ("Nghỉ ốm tối đa 5 ngày/năm theo quy chế [Quy chế nhân sự, "
                    "trang 1]. Hiện tại Phạm Thị Lan đang nghỉ ốm hôm nay.")
        if "đi muộn 3 lần" in user_prompt:
            return ("Với bạn ở phòng Kỹ thuật: đi muộn từ 3 lần/tháng bị trừ "
                    "5% lương tháng đó [Quy chế nhân sự, trang 2].")
        if "bảo hiểm xã hội" in user_prompt.lower():
            return ("BHXH: người lao động đóng 8% lương [Quy chế nhân sự, "
                    "trang 4].")
        return ("Nghỉ ốm tối đa 5 ngày/năm, cần giấy xác nhận y tế "
                "[Quy chế nhân sự, trang 1].")

    def create_embeddings(self, inputs):
        raise RuntimeError("no embeddings in test")


def _seed(session):
    dept = make_department(session, name="Kỹ thuật")
    minh = make_employee(session, code="NV0001", full_name="Trần Văn Minh",
                         email="minh@test.local", department_id=dept.id)
    lan = make_employee(session, code="NV0002", full_name="Phạm Thị Lan",
                        email="lan@test.local", department_id=dept.id)
    boss = make_employee(session, code="NV0000", full_name="Quản Trị",
                         email="boss@test.local", department_id=dept.id)
    admin = make_user(session, "admin@test.local", "Pass@123", "admin",
                      employee=boss)
    emp = make_user(session, "minh@test.local", "Pass@123", "employee",
                    employee=minh)
    kb = KbDocument(title="Quy chế nhân sự", file_url=None,
                    uploaded_by=admin.id, status=KbDocument.STATUS_READY)
    session.add(kb)
    session.flush()
    session.add_all([
        KbChunk(document_id=kb.id, chunk_index=0, page_no=1,
                chunk_text="Nghỉ ốm tối đa 5 ngày mỗi năm, cần giấy xác "
                           "nhận của cơ sở y tế khi nghỉ từ 2 ngày liên tiếp."),
        KbChunk(document_id=kb.id, chunk_index=1, page_no=2,
                chunk_text="Đi muộn từ 3 lần trong tháng bị trừ 5% lương "
                           "tháng đó. Giờ làm việc 08:00 đến 17:00."),
        KbChunk(document_id=kb.id, chunk_index=2, page_no=4,
                chunk_text="Bảo hiểm xã hội: người lao động đóng 8% mức "
                           "lương, công ty đóng 17,5%."),
    ])
    sick = LeaveType(name="Nghỉ ốm", paid=True, annual_quota_days=5)
    session.add(sick)
    session.flush()
    from zoneinfo import ZoneInfo
    from datetime import datetime
    today = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date()
    session.add(LeaveRequest(
        employee_id=lan.id, leave_type_id=sick.id, from_date=today,
        to_date=today, days_count=1, reason="Ốm", status="approved"))
    session.commit()
    return admin, emp


def test_rag_benchmark_four_cases(app, session, monkeypatch):
    admin, emp = _seed(session)
    provider = _RagProvider()
    monkeypatch.setattr(ai_service, "get_provider",
                        lambda model_override=None: provider)

    # 1) Không dấu vẫn hiểu + truy hồi đúng.
    contexts, _ = chat_services.retrieve_contexts("nghi om duoc may ngay")
    assert contexts and "5 ngày" in contexts[0]["text"]
    res = chat_services.ask_question(admin, "nghi om duoc may ngay vay")
    assert "5 ngày" in res["answer"]

    # 2) Viết tắt BHXH được mở rộng khi truy hồi.
    assert "bao hiem xa hoi" in chat_services._rewrite_query("bhxh dong sao")
    contexts, _ = chat_services.retrieve_contexts("bhxh dong the nao")
    assert contexts and "Bảo hiểm xã hội" in contexts[0]["text"]
    res = chat_services.ask_question(admin, "bhxh minh dong bao nhieu phan tram")
    assert "8%" in res["answer"]

    # 3) Chính sách + số liệu thật trong cùng câu trả lời.
    res = chat_services.ask_question(
        admin, "Nghỉ ốm được mấy ngày và ai đang nghỉ ốm hôm nay?")
    assert res["mode"] == "hybrid", res
    assert "5 ngày" in res["answer"] and "Phạm Thị Lan" in res["answer"]
    assert res["sources"], "phải kèm trích dẫn quy chế"

    # 4) Áp dụng vào tình huống cá nhân (vai trò/phòng ban vào prompt).
    res = chat_services.ask_question(
        emp, "Em đi muộn 3 lần trong tháng thì bị trừ lương thế nào ạ?")
    assert "Kỹ thuật" in res["answer"] and "5%" in res["answer"]
    assert any("Người hỏi hiện tại" in p and "phòng Kỹ thuật" in p
               for p in provider.prompts)
