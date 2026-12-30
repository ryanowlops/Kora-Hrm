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
    has_pronoun = any(p in folded for p in _PRONOUNS)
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
    return (f"\n\n---\n_Nguồn: {prov['source']} · Phạm vi: {prov['scope']} · "
            f"Thời điểm: {prov['asOfLabel']}. {prov['limitations']}_")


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
