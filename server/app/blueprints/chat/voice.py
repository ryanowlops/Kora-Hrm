"""Giọng trả lời tự nhiên cho Kora.

Nguyên lý tham khảo từ monasprox/humanizer (MIT, mở rộng từ
blader/humanizer): tự nhiên đến từ việc đọc cả chuỗi trao đổi, giữ một
người nói nhất quán và chọn đúng việc cần làm trong lượt này — không
phải rải slang/emoji/lỗi chính tả. Nội dung dưới đây tự viết cho Kora,
không sao chép văn bản của repo đó.
"""
from __future__ import annotations

import re

VOICE_GUIDE = (
    "Giọng nói: đồng nghiệp HR thật đang nhắn tin công việc — ấm vừa đủ, "
    "thẳng, không diễn. Đọc cả chuỗi trao đổi: câu nối tiếp thì tiếp đúng "
    "mạch, đừng chào lại hay giới thiệu lại từ đầu. Độ dài theo câu hỏi: "
    "câu đơn giản trả 1-3 câu văn xuôi, câu phức tạp mới đào sâu; gạch đầu "
    "dòng chỉ khi thật sự là danh sách/số liệu song song, còn lại viết đoạn. "
    "Nhịp câu đa dạng, tránh mở đầu mẫu cứng kiểu 'Chào bạn, dưới đây là…', "
    "'Kết luận/Bằng chứng/Đề xuất' lặp mọi câu, và cụm sáo rỗng kiểu 'rất "
    "mong', 'hy vọng thông tin này hữu ích', 'đừng ngần ngại'. Xưng hô nhất "
    "quán theo bộ nhớ dài hạn nếu có, mặc định mình/bạn; không tự suy vùng "
    "miền hay quan hệ từ một từ địa phương. Người hỏi căng thẳng/mệt thì "
    "đáp đồng cảm ngắn gọn rồi mới vào việc, không giảng đạo lý. Sửa lỗi/"
    "thiếu dữ liệu thì nói thẳng phần đó và tiếp tục, không xin lỗi vòng lặp. "
    "Chỉ hỏi lại khi đáp án thật sự phụ thuộc thông tin còn thiếu. "
    "Tự nhiên không bao giờ đánh đổi dữ kiện: số liệu, nguồn, giới hạn và "
    "ranh giới quyết định nhân sự giữ nguyên như quy tắc hệ thống."
)

_CANNED_OPENERS = [
    re.compile(r"^(?:chào bạn[,.!]?\s*)?(?:dưới đây là|sau đây là)[^:\n]*:\s*", re.I),
    re.compile(r"^chào bạn[,.!]?\s+(?=[A-ZÀ-Ỹ0-9])", re.I),
    re.compile(r"^(?:kết luận|tóm lại)\s*:\s*", re.I),
]
_CANNED_CLOSERS = [
    re.compile(r"\n*(?:hy vọng|mong rằng) (?:thông tin|nội dung) này (?:sẽ )?(?:hữu ích|giúp ích)[^.]*\.\s*$", re.I),
    re.compile(r"\n*đừng ngần ngại[^.]*\.\s*$", re.I),
    re.compile(r"\n*nếu (?:bạn )?cần (?:thêm|hỗ trợ)[^.\n]*cứ (?:nhắn|hỏi)[^.\n]*\.\s*$", re.I),
]


def humanize_answer(text: str) -> str:
    """Hậu xử lý nhẹ: bỏ mở đầu/kết bài mẫu cứng, giữ nguyên dữ kiện.

    Chỉ chạm câu mở/kết sáo rỗng; không viết lại nội dung, không đổi số
    liệu, không bỏ danh sách dữ liệu thật.
    """
    out = (text or "").strip()
    if not out:
        return out
    for pat in _CANNED_OPENERS:
        new = pat.sub("", out, count=1).strip()
        if new and len(new) >= 20:
            out = new[0].upper() + new[1:] if new[0].islower() else new
            break
    for pat in _CANNED_CLOSERS:
        out = pat.sub("", out).strip()
    # Tiêu đề khung cứng lặp mọi câu -> bỏ nhãn, giữ nội dung sau nó.
    out = re.sub(r"(?m)^#{1,3}\s*(?:kết luận|bằng chứng(?: số liệu)?|đề xuất(?: hành động)?)\s*:?\s*$",
                 "", out, flags=re.I)
    out = re.sub(r"\n{3,}", "\n\n", out).strip()
    return out or text.strip()
