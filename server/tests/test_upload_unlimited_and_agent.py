"""30/12/2026: bỏ giới hạn upload tài liệu + agent phân tích đi LLM.

Benchmark 6 câu mẫu chạy với provider giả lập (không key, không production):
tra cứu đơn giản / chính sách KB / phân tích nguyên nhân / đề xuất /
nối tiếp ngữ cảnh / ngoài tài liệu.
"""
from __future__ import annotations

import io

from werkzeug.datastructures import FileStorage

from conftest import make_department, make_employee, make_user

from app import ai_service, storage
from app.ai_service import provider as provider_mod
from app.blueprints.chat import agent as chat_agent
from app.blueprints.chat import services as chat_services
from app.blueprints.documents import services as doc_services
from app.blueprints.kb import services as kb_services
from app.models import ChatLog, KbChunk, KbDocument

BIG = 11 * 1024 * 1024  # > trần 10MB cũ


def test_document_upload_unlimited_size_and_any_extension(app, tmp_path):
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    for name in ("archive.zip", "video.mp4", "installer.exe", "noext"):
        stored, original = doc_services.save_document_file(
            FileStorage(stream=io.BytesIO(b"x" * BIG), filename=name))
        assert original == name
        assert len(storage.read_bytes(stored)) == BIG


def test_document_upload_still_rejects_empty(app, tmp_path):
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    for fs in (FileStorage(stream=io.BytesIO(b""), filename="a.txt"),
               FileStorage(stream=io.BytesIO(b"x"), filename="")):
        try:
            doc_services.save_document_file(fs)
            raise AssertionError("phải chặn file rỗng/không tên")
        except doc_services.ApiError:
            pass


def test_kb_upload_unlimited_size_pdf_txt_only(app, session, tmp_path, monkeypatch):
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    monkeypatch.setattr(kb_services, "embed_texts", lambda texts: [None] * len(texts))
    # >10MB nhưng nội dung lặp ngắn dòng: chunk nhiều nhưng vẫn xử lý được.
    data = ("Quy chế nghỉ phép năm của công ty là 12 ngày.\n" * 260_000).encode()
    assert len(data) > BIG
    doc = kb_services.create_document(
        FileStorage(stream=io.BytesIO(data), filename="quy-che.txt"),
        "Quy chế lớn", uploaded_by=1)
    assert doc.status == KbDocument.STATUS_READY


def test_no_flask_content_length_cap(app):
    assert app.config["MAX_CONTENT_LENGTH"] is None


def test_reasoning_cues_route_to_llm():
    for q in ("Vì sao nhân sự nghỉ việc nhiều, nên làm gì?",
              "Phân tích tình hình chấm công tháng này",
              "So sánh hai phòng ban và đề xuất cải thiện",
              "Đánh giá rủi ro và khuyến nghị hành động"):
        assert chat_agent.has_reasoning_cue(q), q
        r = chat_agent.decide_model_routing(q, has_deterministic_tool=True)
        assert r["used_llm"] is True and r["reason"] == "llm_reasoning_synthesis"
    r = chat_agent.decide_model_routing(
        "Tôi còn bao nhiêu ngày phép?", has_deterministic_tool=True)
    assert r["used_llm"] is False


def test_gemini_model_error_falls_back_to_flash(app, monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("AI_MODEL", "gemini-3-pro")
    monkeypatch.setenv("AI_API_KEY", "test-key")
    monkeypatch.setenv("AI_BASE_URL", "https://example.invalid/v1")
    for k in ("AI_FALLBACK_API_KEY", "AI_FALLBACK_BASE_URL", "AI_FALLBACK_MODEL"):
        monkeypatch.delenv(k, raising=False)
    prov = provider_mod.get_provider()
    assert isinstance(prov, provider_mod.FallbackProvider)
    assert prov.fallback.model == "gemini-2.5-flash"

    def _fail(*a, **kw):
        raise provider_mod.AIResponseError("model not found")

    monkeypatch.setattr(prov.primary, "chat_completion", _fail)
    monkeypatch.setattr(prov.fallback, "chat_completion",
                        lambda *a, **kw: "ok từ flash")
    assert prov.chat_completion("s", "u") == "ok từ flash"
    assert prov.last_used_model == "gemini-2.5-flash"


class _FakeProvider:
    is_available = True
    model = "fake-llm"
    last_used_model = "fake-llm"

    def __init__(self, calls):
        self.calls = calls

    def chat_completion(self, system_prompt, user_prompt, **kwargs):
        self.calls.append({"system": system_prompt, "user": user_prompt, **kwargs})
        if "lập kế hoạch" in system_prompt:
            return '{"plan": []}'
        return "Kết luận phân tích từ LLM giả lập, kèm đề xuất cụ thể."


def _setup_user(session):
    dept = make_department(session, name="Kỹ thuật")
    emp = make_employee(session, department_id=dept.id)
    user = make_user(session, "admin@test.local", "Pass@123", "admin", employee=emp)
    return user


def test_benchmark_six_questions(app, session, monkeypatch):
    user = _setup_user(session)
    # KB chính sách + lịch sử hội thoại cho câu nối tiếp.
    kb = KbDocument(title="Quy chế nghỉ phép", file_url=None, uploaded_by=user.id,
                    status=KbDocument.STATUS_READY)
    session.add(kb)
    session.flush()
    session.add(KbChunk(document_id=kb.id, chunk_index=0, page_no=2,
                        chunk_text="Nhân viên được nghỉ phép năm 12 ngày, đăng ký trước 3 ngày làm việc."))
    session.add(ChatLog(user_id=user.id, question="Phòng Kinh doanh chấm công thế nào?",
                        answer="Kinh doanh có 2 người đi muộn tuần này."))
    session.commit()

    calls = []
    monkeypatch.setattr(ai_service, "get_provider",
                        lambda model_override=None: _FakeProvider(calls))

    cases = [
        # (câu hỏi, kỳ vọng LLM tổng hợp được gọi?)
        ("Tôi còn bao nhiêu ngày phép?", False),                     # tra cứu đơn giản
        ("Quy chế nghỉ phép năm của công ty là gì?", True),          # chính sách KB
        ("Phân tích vì sao nhân sự nghỉ việc và nguyên nhân chính?", True),
        ("Đề xuất cách giảm tỷ lệ nghỉ việc cho công ty?", True),
        ("Còn phòng Kỹ thuật thì sao, đề xuất cải thiện gì?", True),  # nối tiếp
        ("Cách phỏng vấn ứng viên cho hiệu quả theo thông lệ HR?", True),  # ngoài tài liệu
    ]
    results = []
    for question, expect_llm in cases:
        before = len([c for c in calls if "lập kế hoạch" not in c["system"]])
        res = chat_services.ask_question(user, question)
        synth_calls = [c for c in calls if "lập kế hoạch" not in c["system"]]
        used = len(synth_calls) > before
        results.append((question, res["model_used"], res["agent_meta"]["routing"]["reason"], used))
        assert res["answer"].strip(), question
        if expect_llm:
            assert used, f"câu phân tích/chính sách phải đi LLM: {question} -> {results[-1]}"
    print("\nBENCHMARK:", *results, sep="\n  ")

    # Prompt RAG: tài liệu ưu tiên + được dùng kiến thức chung tách rõ.
    assert "kiến thức chung" in chat_services.SYSTEM_PROMPT
    assert "không bịa số liệu nội bộ" in chat_services.SYSTEM_PROMPT
    # Ngữ cảnh nối tiếp + memory block đi vào prompt LLM.
    assert any("Kinh doanh có 2 người đi muộn" in c["user"] for c in calls)
    # Effort medium đủ token cho phân tích.
    assert chat_services._EFFORT_BUDGETS["medium"][0] >= 900
    assert chat_services._EFFORT_BUDGETS["high"][0] >= 1600
