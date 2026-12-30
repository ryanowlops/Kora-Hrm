"""Tests for trimmed 3-model default picker and Long-Term Agent Memory."""
from __future__ import annotations

from conftest import auth_headers, login, make_department, make_employee, make_user

from app import ai_service
from app.blueprints.chat import services as chat_services


def _make_user_headers(client, session, email, role="employee", code=None):
    dept = make_department(session, name=f"Dept-{email}")
    emp = make_employee(session, department_id=dept.id, code=code or f"NV-{email.split('@')[0]}", email=email)
    make_user(session, email, "Pass@123", role, employee=emp)
    return auth_headers(login(client, email, "Pass@123"))


def test_default_models_trimmed_to_two_with_efforts(client, session, monkeypatch):
    monkeypatch.delenv("AI_AVAILABLE_MODELS", raising=False)
    monkeypatch.delenv("AI_FALLBACK_MODEL", raising=False)
    headers = _make_user_headers(client, session, "admin_m@test.local", role="admin")
    res = client.get("/api/v1/chat/models", headers=headers)
    assert res.status_code == 200
    data = res.get_json()
    assert len(data["models"]) == 2
    assert [m["id"] for m in data["models"]] == ["auto", "fast_path"]
    assert data["models"][0]["label"] == data["configuredModel"]
    assert data["defaultEffort"] == "medium"
    assert [e["id"] for e in data["efforts"]] == ["low", "medium", "high"]


def test_effort_controls_max_tokens_and_synthesis(client, session, monkeypatch):
    calls = []

    class _FakeProvider:
        is_available = True
        model = "fake-effort"

        def chat_completion(self, system_prompt, user_prompt, **kwargs):
            calls.append({"prompt": user_prompt, "max_tokens": kwargs.get("max_tokens")})
            return "Nhận định theo mức effort."

    monkeypatch.setattr(ai_service, "get_provider", lambda model_override=None: _FakeProvider())
    headers = _make_user_headers(client, session, "effort@test.local", role="admin")

    # high effort forces Tier 2 LLM synthesis even in auto mode with max_tokens=1600
    r_high = client.post(
        "/api/v1/chat/ask",
        headers=headers,
        json={"question": "Thống kê nhân sự hiện tại", "model": "auto", "effort": "high"},
    )
    assert r_high.status_code == 200
    assert calls and calls[-1]["max_tokens"] == 1600
    assert "Phân tích sâu" in calls[-1]["prompt"]

    # low effort skips Tier 2 LLM synthesis in auto mode for simple DB lookup
    before = len(calls)
    r_low = client.post(
        "/api/v1/chat/ask",
        headers=headers,
        json={"question": "Thống kê nhân sự hiện tại", "model": "auto", "effort": "low"},
    )
    assert r_low.status_code == 200
    assert len(calls) == before

    # explicit model + low effort passes max_tokens=350 and short hint
    r_low_exp = client.post(
        "/api/v1/chat/ask",
        headers=headers,
        json={"question": "Thống kê nhân sự hiện tại", "model": "fake-effort", "effort": "low"},
    )
    assert r_low_exp.status_code == 200
    assert calls[-1]["max_tokens"] == 350
    assert "2-3 câu" in calls[-1]["prompt"]


def test_memory_crud_and_user_isolation(client, session):
    h1 = _make_user_headers(client, session, "u1@test.local")
    h2 = _make_user_headers(client, session, "u2@test.local")

    create_res = client.post(
        "/api/v1/chat/memories",
        headers=h1,
        json={"content": "Luôn trả lời ngắn gọn dạng gạch đầu dòng", "category": "preference"},
    )
    assert create_res.status_code == 201
    mem_id = create_res.get_json()["id"]

    # Deduplication updates instead of creating duplicate
    dup_res = client.post(
        "/api/v1/chat/memories",
        headers=h1,
        json={"content": "luôn trả lời ngắn gọn dạng gạch đầu dòng", "category": "preference"},
    )
    assert dup_res.status_code == 201
    assert dup_res.get_json()["id"] == mem_id

    # User 1 sees 1 memory; User 2 sees 0 and cannot delete User 1's memory
    l1 = client.get("/api/v1/chat/memories", headers=h1).get_json()
    assert l1["total"] == 1
    l2 = client.get("/api/v1/chat/memories", headers=h2).get_json()
    assert l2["total"] == 0
    assert client.delete(f"/api/v1/chat/memories/{mem_id}", headers=h2).status_code == 404

    assert client.delete(f"/api/v1/chat/memories/{mem_id}", headers=h1).status_code == 200
    assert client.get("/api/v1/chat/memories", headers=h1).get_json()["total"] == 0


def test_chat_memory_commands_and_auto_extract(client, session):
    headers = _make_user_headers(client, session, "memchat@test.local", role="admin")

    # Explicit save
    r1 = client.post(
        "/api/v1/chat/ask",
        headers=headers,
        json={"question": "Hãy nhớ rằng tôi là trưởng nhóm kỹ thuật và thích báo cáo ngắn gọn"},
    )
    assert r1.status_code == 200
    assert "Đã ghi nhớ" in r1.get_json()["answer"]

    # Recall
    r2 = client.post(
        "/api/v1/chat/ask",
        headers=headers,
        json={"question": "Bạn nhớ gì về tôi?"},
    )
    assert r2.status_code == 200
    assert "trưởng nhóm kỹ thuật" in r2.get_json()["answer"]

    # Clear all
    r3 = client.post(
        "/api/v1/chat/ask",
        headers=headers,
        json={"question": "Quên hết bộ nhớ"},
    )
    assert r3.status_code == 200
    assert client.get("/api/v1/chat/memories", headers=headers).get_json()["total"] == 0


def test_memory_injected_into_llm_prompt(client, session, monkeypatch):
    seen_prompts = []

    class _FakeProvider:
        is_available = True
        model = "fake-llm"

        def chat_completion(self, system_prompt, user_prompt, **kwargs):
            seen_prompts.append(user_prompt)
            return "Chào anh Sơn, báo cáo ngắn gọn đây."

    monkeypatch.setattr(ai_service, "get_provider", lambda model_override=None: _FakeProvider())
    headers = _make_user_headers(client, session, "inject@test.local", role="admin")
    client.post("/api/v1/chat/memories", headers=headers, json={"content": "Gọi tôi là anh Sơn"})

    res = client.post(
        "/api/v1/chat/ask",
        headers=headers,
        json={"question": "Thống kê nhân sự hiện tại", "model": "fake-llm"},
    )
    assert res.status_code == 200
    assert any("Gọi tôi là anh Sơn" in p for p in seen_prompts)
