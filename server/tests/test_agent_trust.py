"""Lớp tin cậy agent: hỏi lại, provenance, log sạch, retry đọc, ngữ cảnh."""
from types import SimpleNamespace

import pytest

from app.blueprints.chat import services, trust
from tests.conftest import make_department, make_employee, make_user


def test_clarification_pronoun_without_history():
    assert trust.clarification_needed("lịch sử nghỉ của người đó thế nào?")
    assert trust.clarification_needed("lịch sử nghỉ của NV0002") is None
    assert trust.clarification_needed("phép của tôi còn mấy ngày") is None


def test_clarification_inherits_entity_from_history():
    hist = [("phòng Kỹ thuật có bao nhiêu người?", "Phòng Kỹ thuật có 16 người.")]
    assert trust.clarification_needed("phòng này ai đang nghỉ?", hist) is None


def test_normalize_vietnamese_abbreviations():
    out = trust.normalize_question("nv hỏi bhxh và hđlđ, ot tính sao")
    assert "nhân viên" in out and "bảo hiểm xã hội" in out
    assert "hợp đồng lao động" in out and "tăng ca" in out


def test_sanitize_log_redacts_secrets_and_ids():
    raw = "api_key=sk-1234567890abcdef token=abc CCCD 012345678901 lương: 25.000.000"
    clean = trust.sanitize_log(raw)
    assert "sk-123" not in clean and "012345678901" not in clean
    assert "25.000.000" not in clean and "REDACTED" in clean


def test_retry_read_only_recovers_and_bounds():
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] == 1:
            raise TimeoutError("slow")
        return "ok"

    assert trust.retry_read(flaky, attempts=2, sleep=lambda *_: None) == "ok"
    with pytest.raises(TimeoutError):
        trust.retry_read(lambda: (_ for _ in ()).throw(TimeoutError()),
                         attempts=2, sleep=lambda *_: None)


def test_provenance_attached_with_scope_and_footer():
    user = SimpleNamespace(role="manager")
    result = {"answer": "Phòng có 3 người.", "mode": "live_data",
              "sources": [], "agent_meta": {}}
    out = trust.attach_provenance(result, user=user, source="Sĩ số phòng ban")
    assert out["provenance"]["source"] == "Sĩ số phòng ban"
    assert "phòng ban quản lý" in out["provenance"]["scope"]
    assert "tính đến" in out["answer"] and "phạm vi" in out["answer"]
    assert out["agent_meta"]["provenance"] == out["provenance"]


def test_ask_clarifies_instead_of_guessing(app, session):
    dept = make_department(session, "Kỹ thuật")
    emp = make_employee(session, code="NV0001", full_name="Lê Văn A",
                        email="a@hrm.local", department_id=dept.id)
    admin = make_user(session, "admin@hrm.local", "Admin@123", "admin")
    res = services.ask_question(admin, "lịch sử nghỉ của người đó thế nào?")
    assert res.get("needs_clarification") is True
    assert "ai hoặc phòng" in res["answer"]
    assert res["provenance"]["scope"]


def test_ask_data_answer_has_provenance(app, session):
    dept = make_department(session, "Kỹ thuật")
    make_employee(session, code="NV0001", full_name="Lê Văn A",
                  email="a@hrm.local", department_id=dept.id)
    admin = make_user(session, "admin@hrm.local", "Admin@123", "admin")
    res = services.ask_question(admin, "công ty có bao nhiêu nhân viên?")
    assert res["provenance"]["asOf"]
    assert "tính đến" in res["answer"]


def test_ask_retry_same_client_message_id_not_duplicated(app, session):
    """Retry sau timeout cold start: cùng client_message_id không nhân đôi ChatLog."""
    from app.models import ChatLog

    user = make_user(session, "retry@x.local", "Retry@123", "admin")
    session.commit()
    q = "công ty có bao nhiêu nhân viên?"
    r1 = services.ask_question(user, q, client_message_id="t-123")
    r2 = services.ask_question(user, q, client_message_id="t-123")
    assert r1["answer"] == r2["answer"]
    assert ChatLog.query.filter_by(user_id=user.id, question=q).count() == 1
    # Id khác vẫn là lượt hỏi mới.
    services.ask_question(user, q, client_message_id="t-124")
    assert ChatLog.query.filter_by(user_id=user.id, question=q).count() == 2


def test_extractive_only_relevant_sentences():
    ctx = [{"document_title": "Quy chế nhân sự 2026", "page_no": 1,
            "text": ("Chương 1. Giờ làm việc từ 08:00 đến 17:00. "
                     "Đi muộn từ 3 lần trở lên trong tháng bị trừ 5% lương. "
                     "Chương 9. Đồng phục màu xanh, đeo thẻ khi ra vào cổng chính. "
                     "Bãi xe ở tầng hầm B1, gửi xe miễn phí cho nhân viên.")}]
    out = services._extractive_answer(ctx, "đi muộn mấy lần thì bị trừ lương")
    assert "trừ 5% lương" in out
    assert "Bãi xe" not in out and "Đồng phục" not in out


def test_ask_ai_retries_once_on_transient_error(app, monkeypatch):
    from app import ai_service

    calls = {"n": 0}

    class Flaky:
        is_available = True
        model = "fake"

        def chat_completion(self, *a, **k):
            calls["n"] += 1
            if calls["n"] == 1:
                raise TimeoutError("cold start")
            return "Đi muộn từ 3 lần bị trừ 5% lương [Quy chế nhân sự 2026]."

    monkeypatch.setattr(ai_service, "get_provider", lambda model_override=None: Flaky())
    monkeypatch.setattr(services.time, "sleep", lambda *_: None)
    with app.app_context():
        text, _ = services._ask_ai(
            "đi muộn mấy lần thì bị trừ lương",
            [{"document_title": "Quy chế nhân sự 2026", "page_no": 1,
              "text": "Đi muộn từ 3 lần trở lên bị trừ 5% lương."}])
    assert calls["n"] == 2 and "trừ 5%" in text


def test_verifier_keeps_main_answer_about_month_13_salary():
    """Bug live: 'lương tháng 13' — số 13 từ câu hỏi, tài liệu không có,
    verifier cũ loại mọi câu chính chỉ còn câu gợi ý cuối."""
    answer = (
        "Tài liệu nội bộ chưa có quy định về lương tháng 13. "
        "Kiến thức chung (không phải quy định công ty): lương tháng 13 "
        "thường là khoản thưởng cuối năm tùy chính sách từng doanh nghiệp. "
        "Vì bạn quan tâm đến việc giữ chân nhân sự giỏi phòng Kỹ thuật, "
        "nếu cần, bạn có thể trao đổi thêm với bộ phận Nhân sự.")
    evidence = "Lương được trả vào ngày 05 hằng tháng. Thưởng theo kết quả kinh doanh."
    out = trust.strip_unsupported_number_sentences(
        answer, evidence, "lương tháng 13 quy định thế nào")
    assert "chưa có quy định về lương tháng 13" in out
    assert "Kiến thức chung" in out


def test_verifier_still_drops_invented_numbers():
    answer = ("Công ty có 999 nhân viên. Phòng Kỹ thuật có 16 người. "
              "Quỹ thưởng là 777 triệu đồng.")
    out = trust.strip_unsupported_number_sentences(
        answer, "Phòng Kỹ thuật có 16 người.", "phòng kỹ thuật bao nhiêu người")
    assert "999" not in out and "777" not in out and "16 người" in out


def test_ask_ai_month_13_not_swallowed(app, monkeypatch):
    from app import ai_service

    class Fake:
        is_available = True
        model = "fake"

        def chat_completion(self, *a, **k):
            return ("Tài liệu nội bộ chưa có quy định về lương tháng 13. "
                    "Kiến thức chung: đây thường là thưởng cuối năm tùy "
                    "chính sách doanh nghiệp, không phải nghĩa vụ mặc định. "
                    "Bạn có thể trao đổi thêm với bộ phận Nhân sự.")

    monkeypatch.setattr(ai_service, "get_provider",
                        lambda model_override=None: Fake())
    with app.app_context():
        text, _ = services._ask_ai(
            "lương tháng 13 quy định thế nào",
            [{"document_title": "Quy chế nhân sự 2026", "page_no": 1,
              "text": "Lương trả ngày 05 hằng tháng, thưởng theo kết quả."}])
    assert "chưa có quy định về lương tháng 13" in text
    assert "Kiến thức chung" in text
