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
    assert "Nguồn:" in out["answer"] and "Thời điểm:" in out["answer"]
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
    assert "Nguồn:" in res["answer"]
