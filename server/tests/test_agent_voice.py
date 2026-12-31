"""Eval phong cách humanizer: tự nhiên như đồng nghiệp HR, giữ dữ kiện."""
from app.blueprints.chat.voice import VOICE_GUIDE, humanize_answer


def test_khong_mo_dau_mau_cung():
    out = humanize_answer("Chào bạn, dưới đây là thông tin bạn cần: Công ty có 52 nhân viên.")
    assert out.startswith("Công ty có 52")
    assert "dưới đây là" not in out.lower()


def test_bo_khung_ket_luan_bang_chung():
    out = humanize_answer("### Kết luận\nPhòng Kỹ thuật đông nhất.\n\n### Bằng chứng\n17 người.")
    assert "###" not in out and "17 người" in out


def test_bo_ket_bai_sao_rong():
    out = humanize_answer("Bạn còn 8 ngày phép. Hy vọng thông tin này hữu ích với bạn.")
    assert out == "Bạn còn 8 ngày phép."


def test_giu_nguyen_so_lieu_va_danh_sach():
    text = "- Trần Văn Minh — 88 điểm\n- Phạm Thị Lan — 91 điểm"
    assert humanize_answer(text) == text


def test_cau_don_gian_khong_bi_phinh():
    out = humanize_answer("Chào bạn, dưới đây là câu trả lời: Hôm nay không ai nghỉ phép cả.")
    assert len(out) < 60


def test_voice_guide_du_nguyen_tac():
    for cue in ["đọc cả chuỗi", "độ dài theo câu hỏi", "xưng hô nhất quán",
                "đồng cảm", "chỉ hỏi lại khi", "không bao giờ đánh đổi dữ kiện"]:
        assert cue in VOICE_GUIDE.lower(), cue


def test_prompt_he_thong_co_voice_guide():
    from app.blueprints.chat.services import CONVERSATIONAL_SYSTEM_PROMPT, SYSTEM_PROMPT
    from app.blueprints.chat.tool_loop import _LOOP_SYSTEM
    for prompt in (SYSTEM_PROMPT, CONVERSATIONAL_SYSTEM_PROMPT, _LOOP_SYSTEM):
        assert "đồng nghiệp hr thật" in prompt.lower()


def test_provenance_footer_gon_tu_nhien():
    from app.blueprints.chat.trust import provenance, provenance_footer
    footer = provenance_footer(provenance(source="Tra cứu nhân sự", scope="toàn công ty (Admin)", mode="live_data"))
    assert "Theo tra cứu nhân sự" in footer and "tính đến" in footer
    assert "---" not in footer
