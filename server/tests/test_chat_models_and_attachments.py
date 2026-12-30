"""Tests for live AI model switcher and inline chat file attachments."""
from __future__ import annotations

import io
import zipfile

from conftest import auth_headers, login, make_department, make_employee, make_user

from app import ai_service
from app.blueprints.chat import services as chat_services


def _make_admin_headers(client, session):
    dept = make_department(session, name="Kỹ thuật")
    emp = make_employee(session, department_id=dept.id)
    make_user(session, "admin@test.local", "Pass@123", "admin", employee=emp)
    return auth_headers(login(client, "admin@test.local", "Pass@123"))


def test_list_chat_models_returns_auto_and_fast_path(client, session):
    headers = _make_admin_headers(client, session)
    res = client.get("/api/v1/chat/models", headers=headers)
    assert res.status_code == 200
    data = res.get_json()
    assert data["defaultModel"] == "auto"
    assert isinstance(data["models"], list) and len(data["models"]) >= 2
    ids = [m["id"] for m in data["models"]]
    assert "auto" in ids
    assert "fast_path" in ids
    assert data["models"][0]["label"] == data["configuredModel"]


def test_ask_fast_path_forces_zero_llm(client, session, monkeypatch):
    def _boom(*args, **kwargs):
        raise AssertionError("fast_path must not invoke get_provider")

    monkeypatch.setattr(ai_service, "get_provider", _boom)
    headers = _make_admin_headers(client, session)
    res = client.post(
        "/api/v1/chat/ask",
        headers=headers,
        json={"question": "Thống kê nhân sự hiện tại", "model": "fast_path"},
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["model_used"] == "Fast-Path (0 LLM)"
    assert data["agent_meta"]["modelUsed"] == "Fast-Path (0 LLM)"
    assert data["agent_meta"]["routing"]["used_llm"] is False


def test_ask_with_explicit_model_passes_override(client, session, monkeypatch):
    captured = {}

    class _FakeProvider:
        is_available = True

        def __init__(self, model):
            self.model = model

        def chat_completion(self, system_prompt, user_prompt, **kwargs):
            return "Nhận định thử nghiệm từ model giả lập."

    def _fake_get_provider(model_override=None):
        captured["model_override"] = model_override
        return _FakeProvider(model_override or "default-model")

    monkeypatch.setattr(ai_service, "get_provider", _fake_get_provider)
    headers = _make_admin_headers(client, session)
    res = client.post(
        "/api/v1/chat/ask",
        headers=headers,
        json={"question": "Thống kê nhân sự hiện tại", "model": "gemini-2.5-pro"},
    )
    assert res.status_code == 200
    data = res.get_json()
    assert captured["model_override"] == "gemini-2.5-pro"
    assert data["model_used"] == "gemini-2.5-pro"
    assert "Số liệu chi tiết:" in data["answer"]


def test_ask_with_txt_and_csv_attachment(client, session, monkeypatch):
    class _FakeProvider:
        is_available = True
        model = "gemini-test-model"

        def chat_completion(self, system_prompt, user_prompt, **kwargs):
            assert "Quy định nghỉ phép thử nghiệm 18 ngày" in user_prompt
            return "Theo tệp đính kèm, nhân viên được nghỉ phép 18 ngày mỗi năm."

    monkeypatch.setattr(ai_service, "get_provider", lambda model_override=None: _FakeProvider())
    headers = _make_admin_headers(client, session)

    txt_bytes = "Quy định nghỉ phép thử nghiệm 18 ngày/năm cho nhân viên chính thức.".encode("utf-8")
    res = client.post(
        "/api/v1/chat/ask",
        headers=headers,
        data={
            "question": "Bao nhiêu ngày phép?",
            "model": "auto",
            "file": (io.BytesIO(txt_bytes), "chinh_sach_test.txt"),
        },
        content_type="multipart/form-data",
    )
    assert res.status_code == 200, res.get_json()
    data = res.get_json()
    assert data["retrieval_mode"] == "attachment"
    assert data["model_used"] == "gemini-test-model"
    assert data["sources"][0]["title"] == "chinh_sach_test.txt"

    csv_bytes = "HoTen,PhongBan\nNguyen Van A,Ky thuat\n".encode("utf-8")
    res_csv = client.post(
        "/api/v1/chat/ask",
        headers=headers,
        data={
            "question": "",
            "model": "fast_path",
            "file": (io.BytesIO(csv_bytes), "danh_sach.csv"),
        },
        content_type="multipart/form-data",
    )
    assert res_csv.status_code == 200, res_csv.get_json()
    data_csv = res_csv.get_json()
    assert data_csv["retrieval_mode"] == "attachment"
    assert data_csv["model_used"] == "Fast-Path (0 LLM)"
    assert data_csv["sources"][0]["title"] == "danh_sach.csv"


def test_extract_docx_attachment_text():
    buf = io.BytesIO()
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body><w:p><w:r><w:t>Xin chào từ DOCX Kora</w:t></w:r></w:p></w:body></w:document>'
    )
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", doc_xml)
    buf.seek(0)

    class _DummyFile:
        filename = "mau.docx"

        def read(self):
            return buf.read()

    out = chat_services.extract_attachment_text(_DummyFile())
    assert out["filename"] == "mau.docx"
    assert "Xin chào từ DOCX Kora" in out["text"]


def test_ask_rejects_unsupported_attachment_ext(client, session):
    headers = _make_admin_headers(client, session)
    res = client.post(
        "/api/v1/chat/ask",
        headers=headers,
        data={
            "question": "Kiểm tra file",
            "file": (io.BytesIO(b"MZ123"), "virus.exe"),
        },
        content_type="multipart/form-data",
    )
    assert res.status_code == 400
