"""Tests for natural human-like persona, smalltalk, zero robotic footers, and conversational fallback."""
from __future__ import annotations

from conftest import auth_headers, login, make_department, make_employee, make_user

from app import ai_service
from app.blueprints.chat import services as chat_services


def _make_headers(client, session, email="nat@test.local", role="admin"):
    dept = make_department(session, name=f"Dept-{email}")
    emp = make_employee(session, department_id=dept.id, code=f"NV-{email.split('@')[0]}", email=email)
    make_user(session, email, "Pass@123", role, employee=emp)
    return auth_headers(login(client, email, "Pass@123"))


def test_smalltalk_returns_warm_reply_without_source_line(client, session):
    headers = _make_headers(client, session, "st@test.local")

    r_hi = client.post("/api/v1/chat/ask", headers=headers, json={"question": "Chào Kora"})
    assert r_hi.status_code == 200
    ans_hi = r_hi.get_json()["answer"]
    assert "Kora" in ans_hi
    assert "chưa thấy có trong tài liệu" not in ans_hi
    assert "Nguồn:" not in ans_hi

    r_ty = client.post("/api/v1/chat/ask", headers=headers, json={"question": "Cảm ơn bạn nhé!"})
    assert r_ty.status_code == 200
    assert "Không có gì" in r_ty.get_json()["answer"]


def test_live_db_no_robotic_source_footer(client, session):
    headers = _make_headers(client, session, "nofooter@test.local")
    res = client.post(
        "/api/v1/chat/ask",
        headers=headers,
        json={"question": "Hôm nay thứ mấy?", "model": "fast_path"},
    )
    assert res.status_code == 200
    ans = res.get_json()["answer"]
    assert "nhé." in ans
    assert "GMT+7" not in ans
    assert "Nguồn: dữ liệu trực tiếp" not in ans


def test_open_ended_conversational_fallback_and_fast_path(client, session, monkeypatch):
    captured = {}

    class _FakeProvider:
        is_available = True
        model = "gemini-conv"

        def chat_completion(self, system_prompt, user_prompt, **kwargs):
            captured["prompt"] = user_prompt
            return "Mình viết nhanh giúp bạn nhé: Sáng mai cả team nhớ chấm công đúng giờ 8h30 nha!"

    monkeypatch.setattr(ai_service, "get_provider", lambda model_override=None: _FakeProvider())
    headers = _make_headers(client, session, "conv@test.local")
    client.post("/api/v1/chat/memories", headers=headers, json={"content": "Gọi tôi là anh Sơn"})

    r_conv = client.post(
        "/api/v1/chat/ask",
        headers=headers,
        json={"question": "Viết giúp mình 1 tin nhắn ngắn nhắc team đi làm đúng giờ"},
    )
    assert r_conv.status_code == 200
    data = r_conv.get_json()
    assert data["agent_meta"]["routing"]["reason"] == "conversational_llm"
    assert "chấm công đúng giờ" in data["answer"]
    assert "Gọi tôi là anh Sơn" in captured["prompt"]

    r_fast = client.post(
        "/api/v1/chat/ask",
        headers=headers,
        json={"question": "Viết giúp mình 1 tin nhắn ngắn nhắc team đi làm đúng giờ", "model": "fast_path"},
    )
    assert r_fast.status_code == 200
    assert r_fast.get_json()["answer"] == chat_services.NO_INFO_ANSWER
