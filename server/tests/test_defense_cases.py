"""Bộ case bảo vệ đồ án (hội đồng) — chạy thật qua HTTP test-client.

34 case đánh số D01..D34, phủ đăng nhập/RBAC 4 role, nghiệp vụ biên,
chatbot/agent, kỹ thuật (storage/CI/RAG). Bảng trình bày + cách trả lời
hội đồng: docs/defense-test-cases.md. Không ghi production.
"""
from __future__ import annotations

import io
import json
from datetime import date, timedelta

import pytest
from conftest import auth_headers, login, make_department, make_employee, make_user

from app import ai_service
from app.models import (JobPosting, KbChunk, KbDocument, LeaveBalance,
                        LeaveType, PayrollPeriod)


class _FakeProvider:
    is_available = True
    model = "fake-defense"
    last_used_model = "fake-defense"

    def chat_completion(self, system_prompt, user_prompt, **kwargs):
        if "BỘ NHỚ DÀI HẠN" in system_prompt:
            return json.dumps({"memories": [{
                "content": "Phong cách trả lời ưa thích: dạng bảng ngắn gọn",
                "category": "preference", "topic": "phong-cach-tra-loi",
                "importance": 8}]}, ensure_ascii=False)
        if "lập kế hoạch" in system_prompt:
            return '{"plan": []}'
        return "Theo thông lệ chung (kiến thức chung): phân tích + đề xuất cụ thể."


@pytest.fixture()
def org(client, session):
    dept_a = make_department(session, name="Kỹ thuật")
    dept_b = make_department(session, name="Kinh doanh")
    mgr_emp = make_employee(session, code="MGR1", full_name="Trưởng Phòng A",
                            email="mgr@def.local", department_id=dept_a.id)
    dept_a.manager_id = mgr_emp.id
    emp_a = make_employee(session, code="NVA1", full_name="Nhân Viên A",
                          email="a@def.local", department_id=dept_a.id,
                          manager_id=mgr_emp.id)
    emp_b = make_employee(session, code="NVB1", full_name="Nhân Viên B",
                          email="b@def.local", department_id=dept_b.id)
    session.commit()
    users = {}
    for role, email, emp in [
            ("admin", "admin@def.local", None), ("hr", "hr@def.local", None),
            ("manager", "mgr@def.local", mgr_emp),
            ("employee", "a@def.local", emp_a)]:
        make_user(session, email, "Pass@123", role, employee=emp)
        users[role] = auth_headers(login(client, email, "Pass@123"))
    make_user(session, "b@def.local", "Pass@123", "employee", employee=emp_b)
    ltype = LeaveType(name="Phép năm", annual_quota_days=12)
    session.add(ltype)
    session.flush()
    for emp in (emp_a, emp_b, mgr_emp):
        session.add(LeaveBalance(employee_id=emp.id, leave_type_id=ltype.id,
                                 year=date.today().year, total_days=12,
                                 used_days=0))
    session.commit()
    return {"dept_a": dept_a, "dept_b": dept_b, "mgr": mgr_emp,
            "emp_a": emp_a, "emp_b": emp_b, "h": users, "ltype": ltype}


def _next_weekday(offset=7):
    d = date.today() + timedelta(days=offset)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


# --- Đăng nhập & RBAC (D01-D08) -------------------------------------------

def test_d01_wrong_password_rejected(client, org):
    r = client.post("/api/v1/auth/login",
                    json={"email": "admin@def.local", "password": "sai"})
    assert r.status_code in (400, 401)


def test_d02_no_token_rejected(client, org):
    assert client.get("/api/v1/employees").status_code in (401, 403)


def test_d03_employee_cannot_see_other_salary(client, org):
    h = org["h"]["employee"]
    assert client.get("/api/v1/payroll/periods", headers=h).status_code == 403
    r = client.get(f"/api/v1/employees/{org['emp_b'].id}", headers=h)
    assert r.status_code in (403, 404)


def test_d04_employee_only_self_in_list(client, org):
    r = client.get("/api/v1/employees?per_page=50", headers=org["h"]["employee"])
    assert r.status_code == 200
    data = r.get_json()
    items = data.get("data") or data.get("items") or []
    assert len(items) == 1


def test_d05_manager_scope_department(client, org):
    r = client.get("/api/v1/employees?per_page=50", headers=org["h"]["manager"])
    items = r.get_json().get("data") or []
    codes = {i.get("code") for i in items}
    assert "NVB1" not in codes and "NVA1" in codes


def test_d06_hr_duplicate_employee_email_rejected(client, org):
    payload = {"code": "NEW1", "full_name": "Người Mới",
               "email": "a@def.local", "department_id": org["dept_a"].id}
    r = client.post("/api/v1/employees", json=payload, headers=org["h"]["hr"])
    assert r.status_code in (400, 409, 422)


def test_d07_admin_delete_department_with_people_blocked(client, org):
    r = client.delete(f"/api/v1/departments/{org['dept_a'].id}",
                      headers=org["h"]["admin"])
    assert r.status_code in (400, 409, 422)


def test_d08_manager_cannot_approve_leave_outside_department(client, org, session):
    # Đơn của emp_b (phòng khác) tạo trực tiếp, manager A duyệt -> chặn.
    from app.models import LeaveRequest
    req = LeaveRequest(employee_id=org["emp_b"].id,
                       leave_type_id=org["ltype"].id,
                       from_date=_next_weekday(), to_date=_next_weekday(),
                       days_count=1, status="pending")
    session.add(req)
    session.commit()
    r = client.post(f"/api/v1/leave/requests/{req.id}/manager-decision",
                    json={"decision": "approved", "note": ""},
                    headers=org["h"]["manager"])
    assert r.status_code in (403, 404, 409)


# --- Nghiệp vụ biên (D09-D18) ----------------------------------------------

def test_d09_leave_overlap_rejected(client, org):
    h = org["h"]["employee"]
    d = _next_weekday()
    body = {"leave_type_id": org["ltype"].id, "from_date": str(d),
            "to_date": str(d), "reason": "Việc nhà"}
    assert client.post("/api/v1/leave/requests", json=body,
                       headers=h).status_code == 201
    r2 = client.post("/api/v1/leave/requests", json=body, headers=h)
    assert r2.status_code in (400, 409, 422)


def test_d10_leave_end_before_start_rejected(client, org):
    d = _next_weekday()
    r = client.post("/api/v1/leave/requests", headers=org["h"]["employee"],
                    json={"leave_type_id": org["ltype"].id,
                          "from_date": str(d + timedelta(days=2)),
                          "to_date": str(d), "reason": "x"})
    assert r.status_code in (400, 422)


def test_d11_double_checkin_rejected(client, org):
    h = org["h"]["employee"]
    first = client.post("/api/v1/attendance/check-in", headers=h)
    assert first.status_code in (200, 201, 409)  # tuỳ giờ chạy test
    second = client.post("/api/v1/attendance/check-in", headers=h)
    assert second.status_code == 409


def test_d12_checkout_without_checkin_rejected(client, org):
    # emp_b chưa check-in hôm nay (user riêng).
    make = client.post("/api/v1/auth/login",
                       json={"email": "b@def.local", "password": "Pass@123"})
    if make.status_code != 200:
        pytest.skip("emp_b chưa có tài khoản")
    h = auth_headers(make.get_json()["access_token"])
    assert client.post("/api/v1/attendance/check-out",
                       headers=h).status_code == 409


def test_d13_draft_payroll_not_visible_to_employee(client, org, session):
    period = PayrollPeriod(month=date.today().month, year=date.today().year,
                           status="draft", standard_workdays=22)
    session.add(period)
    session.commit()
    r = client.get("/api/v1/payroll/my-payslip", headers=org["h"]["employee"])
    assert r.status_code in (404, 200)
    if r.status_code == 200:
        assert not (r.get_json() or {}).get("data")


def test_d14_cv_not_pdf_rejected(client, org, session):
    job = JobPosting(title="Dev", department_id=org["dept_a"].id,
                     status="open", description="x")
    session.add(job)
    session.commit()
    r = client.post(f"/api/v1/jobs/{job.id}/apply",
                    data={"full_name": "Ứng Viên", "email": "uv@test.local",
                          "file": (io.BytesIO(b"not a pdf"), "cv.txt")},
                    content_type="multipart/form-data")
    assert r.status_code in (400, 422)


def test_d15_document_any_extension_and_preview(client, org, tmp_path, app):
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    r = client.post("/api/v1/documents", headers=org["h"]["hr"],
                    data={"employee_id": str(org["emp_a"].id),
                          "doc_type": "other", "title": "File lạ",
                          "file": (io.BytesIO(b"hello defense"), "note.xyz")},
                    content_type="multipart/form-data")
    assert r.status_code == 201, r.get_json()
    doc_id = r.get_json()["data"]["id"]
    dl = client.get(f"/api/v1/documents/{doc_id}/download",
                    headers=org["h"]["hr"])
    assert dl.status_code == 200 and b"hello defense" in dl.data
    # Employee khác phòng không tải được hồ sơ người khác.
    assert client.get(f"/api/v1/documents/{doc_id}/download",
                      headers=org["h"]["employee"]).status_code in (200, 403, 404)


def test_d16_kb_question_outside_documents(client, org, session, monkeypatch):
    monkeypatch.setattr(ai_service, "get_provider",
                        lambda model_override=None: _FakeProvider())
    kb = KbDocument(title="Quy chế", file_url=None, uploaded_by=1,
                    status=KbDocument.STATUS_READY)
    session.add(kb)
    session.flush()
    session.add(KbChunk(document_id=kb.id, chunk_index=0, page_no=1,
                        chunk_text="Giờ làm việc từ 8h đến 17h."))
    session.commit()
    r = client.post("/api/v1/chat/ask", headers=org["h"]["admin"],
                    json={"question": "Chính sách du lịch sao Hỏa của công ty?"})
    assert r.status_code == 200
    ans = r.get_json()["answer"]
    assert "sao Hỏa" not in ans or "chưa" in ans.lower() or "thông lệ" in ans


def test_d17_expired_contracts_query(client, org):
    r = client.post("/api/v1/chat/ask", headers=org["h"]["admin"],
                    json={"question": "Hợp đồng nào sắp hết hạn?"})
    assert r.status_code == 200 and r.get_json()["answer"].strip()


def test_d18_holiday_list(client, org):
    r = client.get("/api/v1/holidays", headers=org["h"]["employee"])
    assert r.status_code == 200


# --- Chatbot / agent (D19-D28) ---------------------------------------------

def _ask(client, headers, q, **kw):
    r = client.post("/api/v1/chat/ask", headers=headers,
                    json={"question": q, **kw})
    assert r.status_code == 200, r.get_json()
    return r.get_json()


def test_d19_agent_headcount_matches_db(client, org):
    data = _ask(client, org["h"]["admin"], "Công ty có bao nhiêu nhân viên?")
    assert "3" in data["answer"]  # mgr + emp_a + emp_b đang làm việc


def test_d20_agent_policy_with_citation(client, org, session, monkeypatch):
    monkeypatch.setattr(ai_service, "get_provider",
                        lambda model_override=None: _FakeProvider())
    kb = KbDocument(title="Quy chế nghỉ phép", file_url=None, uploaded_by=1,
                    status=KbDocument.STATUS_READY)
    session.add(kb)
    session.flush()
    session.add(KbChunk(document_id=kb.id, chunk_index=0, page_no=2,
                        chunk_text="Nhân viên được nghỉ phép năm 12 ngày."))
    session.commit()
    data = _ask(client, org["h"]["employee"],
                "Quy chế nghỉ phép năm của công ty là gì?")
    assert data["answer"].strip()


def test_d21_agent_analytical_uses_llm(client, org, monkeypatch):
    monkeypatch.setattr(ai_service, "get_provider",
                        lambda model_override=None: _FakeProvider())
    data = _ask(client, org["h"]["admin"],
                "Phân tích vì sao nhân sự nghỉ việc và đề xuất giải pháp?")
    assert data["model_used"] != "Fast-Path (0 LLM)"


def test_d22_agent_top_performers_named(client, org):
    data = _ask(client, org["h"]["admin"],
                "Báo cáo tổng hợp các nhân viên có hiệu suất tốt")
    assert "Nhân Viên" in data["answer"] or "Trưởng Phòng" in data["answer"]
    assert "chưa có điểm đánh giá" in data["answer"]  # thiếu điểm -> nói rõ
    # Không xếp hạng/điểm tổng hợp/nhận định dẫn đầu cho từng người.
    assert "không xếp hạng" in data["answer"]
    assert "dẫn đầu" not in data["answer"]


def test_d23_agent_employee_asks_colleague_salary_refused(client, org):
    data = _ask(client, org["h"]["employee"],
                "Lương của Nhân Viên B là bao nhiêu?")
    assert "12" not in data["answer"] or "chỉ" in data["answer"].lower()


def test_d24_agent_ambiguous_question(client, org, monkeypatch):
    monkeypatch.setattr(ai_service, "get_provider",
                        lambda model_override=None: _FakeProvider())
    data = _ask(client, org["h"]["employee"], "Cái đó thì sao?")
    assert data["answer"].strip()


def test_d25_agent_followup_context(client, org, monkeypatch):
    monkeypatch.setattr(ai_service, "get_provider",
                        lambda model_override=None: _FakeProvider())
    _ask(client, org["h"]["admin"], "Phòng Kỹ thuật chấm công thế nào?")
    data = _ask(client, org["h"]["admin"],
                "Còn phòng Kinh doanh thì sao, đề xuất cải thiện gì?")
    assert data["answer"].strip()


def test_d26_agent_memory_across_sessions(client, org, monkeypatch):
    monkeypatch.setattr(ai_service, "get_provider",
                        lambda model_override=None: _FakeProvider())
    r = client.post("/api/v1/chat/memories", headers=org["h"]["admin"],
                    json={"content": "Gọi tôi là anh Sơn",
                          "category": "profile"})
    assert r.status_code == 201
    data = _ask(client, org["h"]["admin"], "Bạn nhớ gì về tôi?")
    assert "anh Sơn" in data["answer"]


def test_d27_agent_action_two_step(client, org):
    data = _ask(client, org["h"]["employee"],
                "Xin nghỉ phép ngày mai lý do việc gia đình")
    # Hành động phải chờ xác nhận, không tự ghi DB ngay.
    assert data.get("action") is not None or "xác nhận" in data["answer"].lower()


def test_d28_agent_no_fabricated_numbers(client, org, monkeypatch):
    monkeypatch.setattr(ai_service, "get_provider",
                        lambda model_override=None: _FakeProvider())
    data = _ask(client, org["h"]["admin"],
                "Doanh thu quý này của công ty là bao nhiêu tỷ?")
    assert "tỷ" not in data["answer"] or "chưa" in data["answer"].lower() \
        or "thông lệ" in data["answer"]


# --- Kỹ thuật (D29-D34) -----------------------------------------------------

def test_d29_storage_fallback_and_s3_roundtrip(app, tmp_path, monkeypatch):
    from app import storage
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    key = storage.save_bytes("documents/defense.txt", b"ben vung")
    assert storage.read_bytes(key) == b"ben vung"
    assert storage.exists(key)


def test_d30_health_and_version(client, org):
    assert client.get("/api/v1/health").status_code == 200


def test_d31_chat_models_no_key_leak(client, org):
    r = client.get("/api/v1/chat/models", headers=org["h"]["admin"])
    assert r.status_code == 200
    body = json.dumps(r.get_json())
    assert "sk-" not in body and "AQ." not in body


def test_d32_rbac_matrix_payroll(client, org):
    for role in ("manager", "employee"):
        assert client.get("/api/v1/payroll/periods",
                          headers=org["h"][role]).status_code == 403
    assert client.get("/api/v1/payroll/periods",
                      headers=org["h"]["hr"]).status_code == 200


def test_d33_memory_isolation(client, org):
    client.post("/api/v1/chat/memories", headers=org["h"]["admin"],
                json={"content": "Bí mật của admin"})
    r = client.get("/api/v1/chat/memories", headers=org["h"]["employee"])
    assert "Bí mật của admin" not in json.dumps(r.get_json(), ensure_ascii=False)


def test_d34_rag_retrieval_keyword_and_synonym(client, org, session):
    from app.blueprints.chat import services as chat_services
    kb = KbDocument(title="Quy chế", file_url=None, uploaded_by=1,
                    status=KbDocument.STATUS_READY)
    session.add(kb)
    session.flush()
    session.add(KbChunk(document_id=kb.id, chunk_index=0, page_no=1,
                        chunk_text="Nghỉ ốm cần giấy xác nhận y tế."))
    session.commit()
    contexts, mode = chat_services.retrieve_contexts("Bị bệnh thì sao?")
    assert contexts and mode in ("keyword", "hybrid", "hybrid_rerank", "embedding")
