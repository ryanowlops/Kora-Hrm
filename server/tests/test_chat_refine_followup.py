"""Bug live 30/12/2026 19:36: user nói nối tiếp "lấy 3 nhân viên thôi",
agent mất ngữ cảnh, đổ RAG trích nguyên văn quy chế không dấu.

- Câu rút gọn kế thừa ý định + dữ liệu lượt trước.
- Câu chính sách khi LLM khả dụng phải diễn đạt lại (không nguyên văn);
  extractive fallback trình bày sạch kèm nguồn.
"""
from __future__ import annotations

import json
from datetime import date

from conftest import make_department, make_employee, make_user

from app import ai_service
from app.blueprints.chat import services as chat_services
from app.models import (KbChunk, KbDocument, KeyResult, Objective,
                        PerformanceCycle, PerformanceReview)


class _PolicyProvider:
    is_available = True
    model = "fake-policy"
    last_used_model = "fake-policy"

    def __init__(self):
        self.calls = []

    def chat_completion(self, system_prompt, user_prompt, **kwargs):
        self.calls.append({"system": system_prompt, "user": user_prompt})
        if "BỘ NHỚ DÀI HẠN" in system_prompt:
            return json.dumps({"memories": []})
        if "lập kế hoạch" in system_prompt:
            return '{"plan": []}'
        return ("Theo quy chế nội bộ, nhân viên được nghỉ phép năm 12 ngày "
                "[Quy chế nhân sự, trang 3].")


def _seed_ranked(session):
    dept = make_department(session, name="Kỹ thuật")
    admin_emp = make_employee(session, department_id=dept.id,
                              code="ADM", email="adm@test.local",
                              full_name="Quản Trị")
    user = make_user(session, "refine@test.local", "Pass@123", "admin",
                     employee=admin_emp)
    cycle = PerformanceCycle(name="Q4/2026", start_date=date(2026, 10, 1),
                             end_date=date(2026, 12, 31), status="active")
    session.add(cycle)
    session.flush()
    specs = [("Nguyễn Một", 95), ("Trần Hai", 90), ("Lê Ba", 85),
             ("Phạm Bốn", 70), ("Hoàng Năm", 60)]
    for i, (name, score) in enumerate(specs):
        emp = make_employee(session, department_id=dept.id, code=f"RF{i}",
                            full_name=name, email=f"rf{i}@test.local")
        session.add(PerformanceReview(
            cycle_id=cycle.id, employee_id=emp.id, review_type="manager",
            score=score, status="submitted"))
        obj = Objective(cycle_id=cycle.id, employee_id=emp.id,
                        title=f"OKR {name}", status="active")
        session.add(obj)
        session.flush()
        session.add(KeyResult(objective_id=obj.id, title="KR",
                              target_value=100, current_value=score))
    session.commit()
    return user


def test_refine_followup_keeps_context(app, session, monkeypatch):
    user = _seed_ranked(session)
    provider = _PolicyProvider()
    monkeypatch.setattr(ai_service, "get_provider",
                        lambda model_override=None: provider)

    res1 = chat_services.ask_question(
        user, "Báo cáo tổng hợp các nhân viên có hiệu suất tốt")
    assert "Nguyễn Một" in res1["answer"] and "Hoàng Năm" in res1["answer"]

    res2 = chat_services.ask_question(user, "lấy 3 nhân viên thôi")
    ans = res2["answer"]
    assert res2["mode"] == "live_data"
    assert "Hoàng Năm" in ans and "Lê Ba" in ans and "Nguyễn Một" in ans
    assert "Phạm Bốn" not in ans and "Trần Hai" not in ans
    assert ans.index("Hoàng Năm") < ans.index("Lê Ba") < ans.index("Nguyễn Một")
    # Tuyệt đối không rơi sang RAG quy chế.
    assert "quy chế" not in ans.lower()
    rows = ((res2.get("widget") or {}).get("table") or {}).get("rows") or []
    assert len(rows) == 3

    res3 = chat_services.ask_question(user, "chỉ top 2 thôi")
    assert "Hoàng Năm" in res3["answer"] and "Nguyễn Một" not in res3["answer"]


def test_policy_answer_rephrased_not_verbatim(app, session, monkeypatch):
    dept = make_department(session, name="Nhân sự")
    emp = make_employee(session, department_id=dept.id, code="HR1",
                        email="hr1@test.local", full_name="HR Một")
    user = make_user(session, "policy@test.local", "Pass@123", "hr",
                     employee=emp)
    kb = KbDocument(title="Quy chế nhân sự", file_url=None,
                    uploaded_by=user.id, status=KbDocument.STATUS_READY)
    session.add(kb)
    session.flush()
    raw = ("CHUONG III NGHI PHEP Dieu 12 Nhan vien duoc nghi phep nam "
           "12 ngay lam viec moi nam. Dieu 13 Nghi phep phai dang ky truoc.")
    session.add(KbChunk(document_id=kb.id, chunk_index=0, page_no=3,
                        chunk_text=raw))
    session.commit()

    provider = _PolicyProvider()
    monkeypatch.setattr(ai_service, "get_provider",
                        lambda model_override=None: provider)
    res = chat_services.ask_question(
        user, "Quy chế nghỉ phép năm của công ty thế nào?")
    assert "12 ngày" in res["answer"]
    assert "CHUONG III" not in res["answer"]
    assert "Dieu 12" not in res["answer"]


def test_extractive_fallback_clean_presentation():
    contexts = [{
        "document_id": 1, "document_title": "Quy chế nhân sự", "page_no": 3,
        "chunk_id": 1, "score": 0.9,
        "text": ("CHUONG III NGHI PHEP Dieu 12 Nhan vien duoc nghi phep nam "
                 "12 ngay. Dieu 13 Dang ky truoc 3 ngay."),
    }]
    ans = chat_services._extractive_answer(contexts)
    assert "Trích từ tài liệu Quy chế nhân sự" in ans
    assert "trang 3" in ans
    assert "> CHUONG III" in ans
    assert "\n> Dieu 12" in ans or "\n>\n> Dieu 12" in ans


def test_refine_expand_beyond_previous_list(app, session, monkeypatch):
    """Ảnh chụp 19:48: danh sách trước 3 người, 'lấy 4 thôi' phải ra 4
    người thật (chạy lại tool gốc), không trả lại 3 người cũ."""
    user = _seed_ranked(session)
    provider = _PolicyProvider()
    monkeypatch.setattr(ai_service, "get_provider",
                        lambda model_override=None: provider)

    chat_services.ask_question(
        user, "Báo cáo tổng hợp các nhân viên có hiệu suất tốt")
    res3 = chat_services.ask_question(user, "lấy 3 nhân viên thôi")
    assert "Phạm Bốn" not in res3["answer"]  # thứ tự trung tính theo họ tên

    res4 = chat_services.ask_question(user, "lấy 4 thôi")
    ans = res4["answer"]
    for name in ("Hoàng Năm", "Lê Ba", "Nguyễn Một", "Phạm Bốn"):
        assert name in ans, ans
    assert "Trần Hai" not in ans
    assert ans.index("Lê Ba") < ans.index("Phạm Bốn")
    rows = ((res4.get("widget") or {}).get("table") or {}).get("rows") or []
    assert len(rows) == 4

    # "lấy thêm 1 người" -> 5, "xem hết" -> đủ danh sách.
    res5 = chat_services.ask_question(user, "lấy thêm 1 người nữa")
    assert "Trần Hai" in res5["answer"]
    res_all = chat_services.ask_question(user, "xem hết đi")
    assert "Hoàng Năm" in res_all["answer"]
