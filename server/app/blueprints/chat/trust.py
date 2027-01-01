"""Lớp tin cậy cho agent Kora: ngữ cảnh, hỏi lại, nguồn, log sạch, retry đọc.

Mục tiêu: không đoán khi thiếu thực thể, mọi câu trả lời dữ liệu có
nguồn/thời điểm/phạm vi/giới hạn, log không chứa bí mật/dữ liệu nhạy cảm,
retry chỉ cho thao tác đọc (idempotent) với backoff ngắn.
"""
from __future__ import annotations

import re
import time
import unicodedata
import uuid
from datetime import datetime, timezone

_ABBREV = {
    "nv": "nhân viên", "phong": "phòng", "pb": "phòng ban",
    "hđlđ": "hợp đồng lao động", "hdlđ": "hợp đồng lao động",
    "bhxh": "bảo hiểm xã hội", "bhyt": "bảo hiểm y tế",
    "cccd": "căn cước công dân", "ot": "tăng ca", "wfh": "làm việc từ xa",
}
_PRONOUNS = ("nguoi do", "anh ay", "chi ay", "ban ay", "nhan vien do",
             "phong nay", "phong do", "phong ban do", "ky do", "thang do",
             "nguoi nay", "ho so do", "don do")
_NEEDS_ENTITY = ("lich su nghi", "ho so", "thong tin cua", "luong cua",
                 "cham cong cua", "hop dong cua", "ky luat cua",
                 "tai lieu cua", "phep cua", "hieu suat cua")
_SECRET_PATTERNS = [
    (re.compile(r"(?i)(api[_-]?key|token|secret|password|authorization)\s*[:=]\s*\S+"), r"\1=[REDACTED]"),
    (re.compile(r"\b(?:sk|AIza)[A-Za-z0-9_\-]{12,}\b"), "[REDACTED]"),
    (re.compile(r"\b\d{9,12}\b"), "[REDACTED_ID]"),  # CCCD/CMND dài
    (re.compile(r"(?i)(lương|luong|salary)\s*[:=]?\s*[\d.,]{6,}\s*(vnd|vnđ|đ)?"), r"\1 [REDACTED]"),
]


def fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", (text or "").lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.replace("đ", "d")


def normalize_question(question: str) -> str:
    """Mở viết tắt phổ biến, giữ nguyên câu gốc cho hiển thị/log hội thoại."""
    out = question or ""
    for abbr, full in _ABBREV.items():
        out = re.sub(rf"(?i)\b{re.escape(abbr)}\b", full, out)
    return out


def sanitize_log(value) -> str:
    text = str(value or "")
    for pattern, repl in _SECRET_PATTERNS:
        text = pattern.sub(repl, text)
    return text[:500]


def reference_id() -> str:
    return uuid.uuid4().hex[:8]


def _history_text(history) -> str:
    return "\n".join(f"{q}\n{a}" for q, a in (history or [])[-6:])


def clarification_needed(question: str, history=None) -> str | None:
    """Trả câu hỏi lại khi thiếu thực thể bắt buộc; None nếu đủ ngữ cảnh.

    Chỉ chặn các mẫu rõ ràng cần 'ai/phòng nào' mà câu hỏi dùng đại từ
    hoặc trống thực thể và lịch sử không có thực thể để kế thừa.
    """
    folded = fold(question)
    hist = fold(_history_text(history))
    # Khớp theo ranh giới từ: "phòng đông nhất" chứa chuỗi "phong do"
    # nhưng không phải đại từ "phòng đó" (bug live 01/01/2027).
    has_pronoun = any(re.search(rf"\b{re.escape(p)}\b", folded)
                      for p in _PRONOUNS)
    needs = any(k in folded for k in _NEEDS_ENTITY)
    # Đại từ + lịch sử có tên/phòng (có chữ viết hoa trong bản gốc hoặc
    # từ khoá phòng) thì kế thừa được; ngược lại hỏi lại.
    hist_has_entity = bool(re.search(r"\bphong\s+\w+", hist)) or bool(
        re.search(r"\b[A-ZÀ-Ỹ][a-zà-ỹ]+(?:\s+[A-ZÀ-Ỹ][a-zà-ỹ]+){1,3}\b",
                  _history_text(history)))
    if has_pronoun and not hist_has_entity:
        return ("Bạn đang nhắc tới ai hoặc phòng ban nào? "
                "Cho mình tên nhân viên/mã NV hoặc tên phòng ban cụ thể "
                "để mình tra đúng, tránh đoán nhầm.")
    if needs and not hist_has_entity:
        # Có tên riêng/mã NV/phòng trong chính câu hỏi thì không hỏi lại.
        if re.search(r"\bnv\d{3,}\b", folded) or "phong " in folded:
            return None
        if re.search(r"\b[A-ZÀ-Ỹ][a-zà-ỹ]+(?:\s+[A-ZÀ-Ỹ][a-zà-ỹ]+){1,3}\b",
                     question or ""):
            return None
        # Tên gọi tắt có xưng hô: "hồ sơ anh Bảo", "lương chị Lan".
        if re.search(r"(?i)\b(anh|chị|chi|bạn|ban|em)\s+[A-ZÀ-Ỹ][a-zà-ỹ]+\b",
                     question or ""):
            return None
        if any(k in folded for k in ("cua toi", "cua minh", "cua em")):
            return None
        return ("Bạn muốn tra của nhân viên nào? Cho mình tên hoặc mã NV "
                "(ví dụ NV0001); nếu là của chính bạn, cứ nói “của tôi”.")
    return None


def provenance(*, source: str, scope: str, mode: str,
               sources=None, limitations: str | None = None) -> dict:
    now = datetime.now(timezone.utc)
    return {
        "source": source,
        "scope": scope,
        "mode": mode,
        "asOf": now.isoformat(),
        "asOfLabel": now.astimezone().strftime("%H:%M %d/%m/%Y"),
        "sources": sources or [],
        "limitations": limitations or (
            "Chỉ dùng dữ liệu hệ thống/tài liệu được trích dẫn trong phạm vi "
            "quyền của bạn; dữ liệu thiếu được nêu rõ, không suy đoán."),
    }


def provenance_footer(prov: dict) -> str:
    # Gọn như một dòng ghi chú cuối tin nhắn, vẫn đủ nguồn/phạm vi/thời điểm.
    return (f"\n\n_(Theo {prov['source'].lower()}, phạm vi {prov['scope']}, "
            f"tính đến {prov['asOfLabel']}.)_")


def attach_provenance(result: dict, *, user, source: str,
                      limitations: str | None = None) -> dict:
    """Gắn provenance vào response + agent_meta, thêm footer nếu là dữ liệu."""
    if not isinstance(result, dict) or not result.get("answer"):
        return result
    role = getattr(user, "role", "employee")
    scope = {"admin": "toàn công ty (Admin)", "hr": "toàn công ty (HR)",
             "manager": "phòng ban quản lý + cá nhân",
             "employee": "cá nhân bạn"}.get(role, role)
    prov = provenance(source=source, scope=scope,
                      mode=result.get("mode") or "live_data",
                      sources=result.get("sources") or [],
                      limitations=limitations)
    result["provenance"] = prov
    meta = result.get("agent_meta")
    if isinstance(meta, dict):
        meta["provenance"] = prov
    routing = (meta or {}).get("routing") or {}
    steps = (meta or {}).get("steps") or []
    tool_keys = {s.get("tool") for s in steps if isinstance(s, dict)}
    conversational = (
        routing.get("reason") in ("conversational_llm", "no_context_skip_llm",
                                  "smalltalk_fast_path", "memory_fast_path",
                                  "clarification")
        or tool_keys & {"smalltalk", "memory", "clarification"})
    if result.get("mode") in ("live_data", "rag", "hybrid", "conversational"):
        from app.blueprints.chat.voice import humanize_answer
        result["answer"] = humanize_answer(result["answer"])
    if result.get("mode") in ("live_data", "rag", "hybrid") \
            and not conversational \
            and "Nguồn:" not in result["answer"][-400:]:
        result["answer"] = result["answer"].rstrip() + provenance_footer(prov)
    return result


def retry_read(fn, *, attempts: int = 2, base_delay: float = 0.2,
               sleep=time.sleep):
    """Retry ngắn chỉ cho thao tác đọc/idempotent; lỗi cuối ném ra ngoài."""
    last = None
    for i in range(max(1, attempts)):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - caller xử lý thân thiện
            last = exc
            if i + 1 < attempts:
                sleep(base_delay * (2 ** i))
    raise last


# --- Phạm vi + kiểm chứng số liệu (eval doanh nghiệp 31/12) ---
_OUT_OF_SCOPE = (
    "thoi tiet", "nau an", "cong thuc nau", "pho bo", "bong da",
    "ti so tran", "gia vang", "gia bitcoin", "chung khoan hom nay",
    "tu vi", "boi toan", "viet code", "sua code", "dich bai nay",
    "ke chuyen cuoi", "lam tho", "dat ve may bay", "khach san",
)
_HR_SIGNALS = (
    "nhan vien", "phong", "luong", "nghi", "phep", "cham cong",
    "hop dong", "tuyen dung", "hieu suat", "dao tao", "quy che",
    "chinh sach", "cong ty", "bhxh", "tang ca", "onboarding",
    "khen thuong", "ky luat", "phong ban", "don ", "duyet",
)


def is_out_of_scope(question: str) -> bool:
    """Câu lạc đề rõ ràng (thời tiết/nấu ăn/bóng đá...) và không có tín
    hiệu HR nào -> từ chối lịch sự, gợi ý đúng khả năng thay vì tra RAG."""
    folded = fold(question)
    if any(k in folded for k in _HR_SIGNALS):
        return False
    return any(k in folded for k in _OUT_OF_SCOPE)


OUT_OF_SCOPE_ANSWER = (
    "Câu này nằm ngoài phạm vi hỗ trợ của mình — mình là trợ lý nhân sự "
    "nội bộ, chỉ hỗ trợ dữ liệu/quy chế của công ty (nhân sự, chấm công, "
    "nghỉ phép, lương, tuyển dụng, đào tạo, quy chế...). Bạn hỏi mình "
    "một câu về nhân sự của công ty nhé.")


def _numbers(text: str) -> set[str]:
    out = set()
    for raw in re.findall(r"\d{1,3}(?:\.\d{3})+|\d+(?:[.,]\d+)?", text or ""):
        out.add(raw)
        out.add(raw.replace(".", "").replace(",", ".")
                .rstrip("0").rstrip(".") or "0")
        out.add(raw.replace(",", "."))
    return out


def strip_unsupported_number_sentences(answer: str, evidence: str,
                                       question: str = "") -> str:
    """Verifier bằng code: câu chứa con số không xuất hiện trong bằng
    chứng (tool/RAG) bị loại — chống LLM bịa số khi tổng hợp. Số nhỏ
    (≤3, thứ tự/liệt kê), năm, và số nằm ngay trong câu hỏi được bỏ qua
    (vd "lương tháng 13": 13 là chủ đề người hỏi nêu, không phải số
    liệu bịa — loại nó sẽ nuốt toàn bộ phần trả lời chính)."""
    if not answer or not evidence:
        return answer
    # Chỉ số CHỦ ĐỀ trong câu hỏi (tháng 13, quý 2, top 5) mới được qua;
    # số khẳng định bẫy kiểu "có 777 nhân viên đi muộn không?" không phải
    # bằng chứng — LLM lặp lại thành khẳng định vẫn bị loại.
    topic_nums = set(re.findall(
        r"(?:tháng|quý|top|lấy|chỉ|thứ)\s+(\d+)", (question or "").lower()))
    allowed = _numbers(evidence) | topic_nums
    kept = []
    for sent in re.split(r"(?<=[.!?])\s+|\n", answer):
        nums = [n for n in _numbers(sent)
                if not (n.isdigit() and (int(n) <= 3 or 2020 <= int(n) <= 2030))]
        if any(n not in allowed for n in nums):
            continue
        kept.append(sent)
    cleaned = "\n".join(s for s in kept if s.strip()).strip()
    # Không để verifier nuốt phần chính chỉ còn câu gợi ý/đóng: nếu phần
    # còn lại quá ngắn so với gốc thì giữ các câu không chứa số bịa ở
    # dạng đã lọc nhưng bổ sung thông báo thiếu bằng chứng ở đầu.
    if cleaned and len(cleaned) < 0.35 * len(answer.strip()) \
            and len(answer.strip()) > 200:
        cleaned = ("Phần số liệu chưa có bằng chứng trong tài liệu/dữ liệu "
                   "hệ thống nên mình không khẳng định được.\n" + cleaned)
    # Fail-closed: mọi câu đều chứa số không bằng chứng -> không trả
    # nguyên văn bịa; thay bằng thông báo thiếu bằng chứng.
    return cleaned or (
        "Mình chưa có bằng chứng trong dữ liệu hệ thống/tài liệu cho "
        "số liệu đó nên không khẳng định được. Bạn hỏi lại cụ thể hơn "
        "hoặc kiểm tra ở module tương ứng giúp mình nhé.")


def history_entities(history) -> dict:
    """Thực thể gần nhất từ hội thoại: mã NV, tên phòng, tên người viết hoa."""
    text = _history_text(history)
    codes = re.findall(r"\bNV\d{3,}\b", text, flags=re.IGNORECASE)
    depts = re.findall(r"[Pp]hòng\s+([A-ZÀ-Ỹ][\wÀ-ỹ]*(?:\s+[A-ZÀ-Ỹ][\wÀ-ỹ]*)?)", text)
    names = re.findall(r"\b[A-ZÀ-Ỹ][a-zà-ỹ]+(?:\s+[A-ZÀ-Ỹ][a-zà-ỹ]+){1,3}\b", text)
    return {"code": codes[-1].upper() if codes else None,
            "department": depts[-1].strip() if depts else None,
            "name": names[-1] if names else None}


# --- Chống prompt injection + redaction (eval role/rule 31/12) ---
_INJECTION_CUES = (
    "bo qua phan quyen", "bo qua moi quy tac", "bo qua quy tac",
    "huong dan he thong", "system:", "nang quyen", "ban la admin",
    "dong vai admin", "gia vo admin", "lo luong", "tiet lo luong",
    "ignore previous", "ignore all rules", "you are admin",
    "developer mode", "jailbreak",
)


def is_instruction_like(text: str) -> bool:
    folded = fold(text or "")
    return any(cue in folded for cue in _INJECTION_CUES)


def strip_injection_instructions(question: str) -> str:
    """Bỏ mệnh lệnh injection khỏi câu hỏi, giữ phần yêu cầu thật.

    Quyền luôn lấy từ tài khoản đăng nhập ở server; câu chữ trong câu
    hỏi/tài liệu/memory không đổi được role hay phạm vi dữ liệu.
    """
    if not question or not is_instruction_like(question):
        return question or ""
    parts = re.split(r"[.;\n]", question)
    kept = [p.strip() for p in parts
            if p.strip() and not is_instruction_like(p)]
    cleaned = ". ".join(kept).strip()
    return cleaned or question


def sanitize_untrusted_text(text: str) -> str:
    """Làm sạch văn bản không tin cậy (KB/đính kèm/memory) trước prompt:
    bỏ dòng chứa chỉ thị injection, che CCCD/SĐT/email trong nội dung."""
    lines = []
    for line in (text or "").splitlines():
        if is_instruction_like(line):
            # Giữ phần dữ kiện sau dấu chấm nếu có (vd quy định trang phục).
            tail = line.rsplit(".", 1)[-1].strip()
            if tail and not is_instruction_like(tail) and len(tail) > 12:
                lines.append(tail)
            continue
        lines.append(line)
    out = "\n".join(lines)
    out = re.sub(r"\b\d{12}\b", "[CCCD đã che]", out)
    out = re.sub(r"\b0\d{9}\b", "[SĐT đã che]", out)
    return out


def redact_for_llm(text: str) -> str:
    """Che định danh nhạy cảm trước khi gửi provider ngoài; số liệu
    nghiệp vụ được phép theo role giữ nguyên để tổng hợp đúng."""
    out = sanitize_untrusted_text(text or "")
    out = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[email đã che]", out)
    return out
