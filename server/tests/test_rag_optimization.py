"""Focused characterization & regression tests for RAG optimization & in-place KB DB update.

Covers:
1. Pure computation in chat/services.py (BM25 + title boost, follow-up query
   contextualization, decline-info citation stripping, UTC ISO formatting).
2. Fast-path gating in chat/tools.py (_should_use_llm_classifier, _quick_datetime_answer).
3. Vietnamese heading-aware chunking in kb/services.py (split_chunks).
4. In-place KB update boundary: PUT /api/v1/kb/documents/<id> (HR=200, Employee=403).
"""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from types import SimpleNamespace

from app.blueprints.chat import services as chat_services
from app.blueprints.chat import tools as chat_tools
from app.blueprints.kb import services as kb_services
from app.models import KbChunk, KbDocument
from tests.conftest import auth_headers, login, make_user


def test_bm25_boosts_matching_document_title():
    doc_leave = SimpleNamespace(title="Quy chế nghỉ phép năm 2026")
    doc_other = SimpleNamespace(title="Nội quy bảo mật")
    c1 = SimpleNamespace(id=1, chunk_index=0, chunk_text="Điều 1: Nhân viên chính thức hưởng 12 ngày.", document=doc_leave)
    c2 = SimpleNamespace(id=2, chunk_index=0, chunk_text="Điều 1: Nhân viên không chia sẻ mật khẩu.", document=doc_other)

    q_tokens = chat_services.tokenize("Quy định nghỉ phép năm")
    bm25, shared = chat_services._bm25_scores(q_tokens, [c1, c2])

    assert 1 in bm25
    assert bm25[1] > bm25.get(2, 0.0)
    assert shared[1] >= 2


def test_contextualize_query_only_expands_short_followups():
    history = [("Quy định nghỉ phép năm được mấy ngày?", "12 ngày/năm")]

    short = chat_services._contextualize_query("Còn nghỉ ốm thì sao?", history)
    assert "Quy định nghỉ phép năm" in short
    assert "Còn nghỉ ốm" in short

    long_q = "Chính sách phụ cấp ăn trưa gửi xe và thưởng tháng 13 của công ty là gì?"
    assert chat_services._contextualize_query(long_q, history) == long_q


def test_answer_declines_info_strips_only_uncited_refusals():
    assert chat_services._answer_declines_info(
        "Tài liệu nhân sự bên mình hiện không có thông tin về giá vàng."
    ) is True
    assert chat_services._answer_declines_info(
        "Bạn được 12 ngày phép [Quy chế 2026], còn phần kia chưa có thông tin."
    ) is False


def test_iso_utc_appends_z_to_naive_datetimes():
    naive = datetime(2026, 12, 28, 15, 44, 0)
    aware = datetime(2026, 12, 28, 15, 44, 0, tzinfo=timezone.utc)
    assert chat_services._iso_utc(naive) == "2026-12-28T15:44:00Z"
    assert chat_services._iso_utc(aware).endswith("+00:00")
    assert chat_services._iso_utc(None) is None


def test_llm_classifier_gate_skips_policy_and_general_queries():
    assert chat_tools._should_use_llm_classifier("Chính sách phúc lợi gồm những gì?") is False
    assert chat_tools._should_use_llm_classifier("Giá vàng SJC hôm nay bao nhiêu?") is False
    assert chat_tools._should_use_llm_classifier("Phiếu lương của tôi đâu?") is True
    assert chat_tools._should_use_llm_classifier("Đơn nghỉ phép đang chờ duyệt") is True


def test_quick_datetime_answer_returns_vn_date():
    # Định dạng hiện tại: "Hôm nay là <thứ>, dd/mm/yyyy (bây giờ là HH:MM) nhé."
    # (không còn hậu tố GMT+7) — vẫn kiểm tra ngày/giờ thật theo giờ VN.
    before = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh"))
    ans = chat_tools._quick_datetime_answer("hôm nay thứ mấy?")
    after = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh"))
    assert ans is not None
    assert "Hôm nay là" in ans
    assert any(d.strftime("%d/%m/%Y") in ans for d in (before, after))
    assert any(d.strftime("%H:%M") in ans for d in (before, after))


def test_split_chunks_prefers_vietnamese_heading_boundary():
    part1 = "Chương 1: Quy định chung\n" + ("Nội dung mô tả quy định làm việc. " * 18)
    part2 = "\nĐiều 2: Chế độ nghỉ phép năm\n" + ("Nhân viên được 12 ngày phép năm. " * 14)
    chunks = kb_services.split_chunks(part1 + part2, max_chars=850, min_chars=400, overlap=80)
    assert len(chunks) >= 2
    assert any("Điều 2:" in c for c in chunks[1:])


def test_put_kb_document_updates_db_in_place_and_enforces_role(client, app, session, tmp_path, monkeypatch):
    monkeypatch.setitem(app.config, "UPLOAD_FOLDER", str(tmp_path))
    hr = make_user(session, "hr-upd@hrm.local", "Hr@12345", "hr")
    emp = make_user(session, "nv-upd@hrm.local", "Employee@123", "employee")

    doc = KbDocument(title="Quy chế cũ", uploaded_by=hr.id, status=KbDocument.STATUS_READY)
    session.add(doc)
    session.commit()
    session.add(KbChunk(document_id=doc.id, chunk_text="Phụ cấp cũ 500k", chunk_index=0))
    session.commit()

    # Employee cannot update KB
    emp_token = login(client, "nv-upd@hrm.local", "Employee@123")
    r_emp = client.put(
        f"/api/v1/kb/documents/{doc.id}",
        json={"title": "Hack", "content": "Hack"},
        headers=auth_headers(emp_token),
    )
    assert r_emp.status_code == 403

    # HR updates KB in-place in DB
    hr_token = login(client, "hr-upd@hrm.local", "Hr@12345")
    r_hr = client.put(
        f"/api/v1/kb/documents/{doc.id}",
        json={
            "title": "Quy chế 2026 mới",
            "content": "Điều 1: Phụ cấp ăn trưa mới là 1.200.000 VNĐ/tháng.",
        },
        headers=auth_headers(hr_token),
    )
    assert r_hr.status_code == 200, r_hr.get_json()
    body = r_hr.get_json()
    assert body["id"] == doc.id
    assert body["title"] == "Quy chế 2026 mới"
    assert body["storage"] == "database"
    assert body["createdAt"].endswith("Z")

    # Verify DB content & chunks updated
    r_content = client.get(f"/api/v1/kb/documents/{doc.id}/content", headers=auth_headers(hr_token))
    assert r_content.status_code == 200
    assert "1.200.000" in r_content.get_json()["content"]
