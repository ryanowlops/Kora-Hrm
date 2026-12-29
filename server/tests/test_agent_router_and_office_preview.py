"""Tests cho Smart Adaptive LLM Router và Zero-Dep Office HTML Preview."""
from __future__ import annotations

import io
import zipfile

from app.blueprints.chat import agent as chat_agent
from app.blueprints.documents import office_preview


def _make_sample_docx() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "word/document.xml",
            (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                '<w:body>'
                '<w:p><w:r><w:t>Báo cáo nhân sự Q4</w:t></w:r></w:p>'
                '<w:tbl><w:tr>'
                '<w:tc><w:p><w:r><w:t>Phòng ban</w:t></w:r></w:p></w:tc>'
                '<w:tc><w:p><w:r><w:t>Số lượng</w:t></w:r></w:p></w:tc>'
                '</w:tr><w:tr>'
                '<w:tc><w:p><w:r><w:t>Kỹ thuật</w:t></w:r></w:p></w:tc>'
                '<w:tc><w:p><w:r><w:t>17</w:t></w:r></w:p></w:tc>'
                '</w:tr></w:tbl>'
                '</w:body></w:document>'
            ),
        )
    return buf.getvalue()


def _make_sample_xlsx() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "xl/workbook.xml",
            (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                '<sheets><sheet name="NhanSu" sheetId="1"/></sheets></workbook>'
            ),
        )
        zf.writestr(
            "xl/sharedStrings.xml",
            (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                '<si><t>Họ tên</t></si>'
                '<si><t>Phòng</t></si>'
                '<si><t>Nguyễn An</t></si>'
                '</sst>'
            ),
        )
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                '<sheetData>'
                '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
                '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2" t="inlineStr"><is><t>Kỹ thuật</t></is></c></row>'
                '</sheetData></worksheet>'
            ),
        )
    return buf.getvalue()


def test_decide_model_routing_fast_path_vs_llm():
    r_action = chat_agent.decide_model_routing("Chấm công vào ca giúp tôi", has_action=True)
    assert r_action["used_llm"] is False
    assert r_action["reason"] == "action_fast_path"

    r_tool = chat_agent.decide_model_routing("Tôi còn bao nhiêu ngày phép?", has_deterministic_tool=True)
    assert r_tool["used_llm"] is False
    assert r_tool["reason"] == "deterministic_fast_path"

    r_synth = chat_agent.decide_model_routing(
        "Phân tích sâu nguyên nhân nghỉ việc và đề xuất giải pháp",
        has_deterministic_tool=True,
    )
    assert r_synth["used_llm"] is True
    assert r_synth["reason"] == "llm_reasoning_synthesis"

    r_rag = chat_agent.decide_model_routing("Chế độ thai sản theo quy chế công ty là gì?")
    assert r_rag["used_llm"] is True
    assert r_rag["reason"] == "llm_rag_synthesis"


def test_render_docx_and_xlsx_preview():
    docx_html = office_preview.render_docx_to_html(_make_sample_docx(), title="bao_cao.docx")
    assert "Báo cáo nhân sự Q4" in docx_html
    assert "<table>" in docx_html
    assert "Kỹ thuật" in docx_html

    xlsx_html = office_preview.render_xlsx_to_html(_make_sample_xlsx(), title="nhan_su.xlsx")
    assert "NhanSu" in xlsx_html
    assert "<table>" in xlsx_html
    assert "Nguyễn An" in xlsx_html
    assert "Kỹ thuật" in xlsx_html


def test_chat_export_inline_html_endpoints(client, session):
    from conftest import auth_headers, login, make_department, make_employee, make_user

    dept = make_department(session, name="Kỹ thuật")
    emp = make_employee(session, department_id=dept.id)
    make_user(session, "admin@test.local", "Pass@123", "admin", employee=emp)
    headers = auth_headers(login(client, "admin@test.local", "Pass@123"))

    for fmt in ("excel", "word", "csv", "html"):
        res = client.get(f"/api/v1/chat/export?dataset=employees&format={fmt}&inline=1", headers=headers)
        assert res.status_code == 200, f"{fmt} failed: {res.status_code} {res.data[:200]}"
        assert "text/html" in res.content_type
        assert b"<table" in res.data or b"<!doctype" in res.data.lower()
