"""Ngân sách tool + cache chống gọi trùng cho agent Kora.

Mục tiêu: dùng tool hiệu quả — câu đơn giản chỉ 1 tool, câu ghép tối đa
theo số mệnh đề, phân tích sâu có trần rõ; cùng tool + tham số tương
đương trong thời gian ngắn dùng lại kết quả (kèm thời điểm tra) thay vì
tra DB lại. Cache chỉ trong bộ nhớ tiến trình, TTL ngắn, khoá theo
người dùng + vai trò nên không rò dữ liệu giữa các quyền; hành động ghi
thành công xoá toàn bộ cache.
"""
from __future__ import annotations

import hashlib
import re
import threading
import time
from datetime import datetime
from zoneinfo import ZoneInfo

CACHE_TTL_S = 90
_CACHE: dict[str, tuple[float, str, dict | None]] = {}
_LOCK = threading.Lock()

_DEEP_CUES = ("phan tich", "thong ke", "xu huong", "so sanh", "du bao",
              "bao cao", "tong hop", "danh gia", "ty trong", "phan phoi",
              "bat thuong", "tang giam")
_CONJUNCTIONS = (" va ", " roi ", " kem ", " dong thoi ", " cung voi ",
                 " ngoai ra ", " ben canh do ")


def _fold(text: str) -> str:
    from app.blueprints.chat import trust
    return trust.fold(text or "")


def clause_count(question: str) -> int:
    folded = _fold(question)
    parts = [p for p in re.split(
        r"\s+(?:và|rồi|kèm|đồng thời|cùng với|ngoài ra)\s+|[,;+]",
        question or "") if len(p.strip()) >= 8]
    conj = sum(folded.count(c) for c in _CONJUNCTIONS)
    # Cấu trúc ghép không dùng liên từ thường: "vừa X vừa Y", "cả X lẫn Y".
    paired = 2 if (folded.count(" vua ") >= 2
                   or (" ca " in folded and " lan " in folded)) else 1
    return max(1, len(parts), conj + 1 if conj else 1, paired)


def tool_budget(question: str) -> dict:
    """Ngân sách gọi tool theo độ phức tạp câu hỏi.

    - đơn giản: 1 tool (đủ trả lời, không đào thêm)
    - ghép ý: tối đa số mệnh đề + 1 (tra cứu phụ), trần 4
    - phân tích sâu: trần 6 tool / 4 vòng
    """
    folded = _fold(question)
    clauses = clause_count(question)
    deep = any(c in folded for c in _DEEP_CUES)
    if deep:
        return {"kind": "deep", "max_calls": 6, "max_rounds": 4,
                "clauses": clauses}
    if clauses >= 2:
        return {"kind": "compound", "max_calls": min(clauses + 1, 4),
                "max_rounds": 3, "clauses": clauses}
    return {"kind": "simple", "max_calls": 1, "max_rounds": 2,
            "clauses": 1}


def _freeze(value):
    if isinstance(value, dict):
        return tuple(sorted((k, _freeze(v)) for k, v in value.items()
                            if v not in (None, "")))
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(v) for v in value)
    return str(value)


def cache_key(user, name: str, kwargs: dict, question: str) -> str:
    """Khoá cache: người dùng + vai trò + tool + tham số + chữ ký câu hỏi.

    Chữ ký câu hỏi cần thiết vì nhiều tool tự parse thực thể (phòng ban,
    tên người, tháng) từ câu hỏi khi tham số rỗng — hai câu khác nhau
    cùng tool/tham số rỗng không được dùng chung kết quả.
    """
    raw = "|".join([
        str(getattr(user, "id", "?")),
        str(getattr(user, "role", "?")),
        name,
        repr(_freeze(kwargs or {})),
        _fold(question),
    ])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def cache_get(key: str):
    """Trả (text, widget, tuổi_giây) nếu còn hạn, ngược lại None."""
    now = time.monotonic()
    with _LOCK:
        hit = _CACHE.get(key)
        if hit is None:
            return None
        stored_at, text, widget = hit
        age = now - stored_at
        if age > CACHE_TTL_S:
            _CACHE.pop(key, None)
            return None
        return text, widget, age


def cache_put(key: str, text, widget) -> None:
    if not text:
        return
    with _LOCK:
        # Trần kích thước đơn giản, tránh phình bộ nhớ.
        if len(_CACHE) > 512:
            _CACHE.clear()
        _CACHE[key] = (time.monotonic(), text, widget)


def clear_tool_cache() -> None:
    with _LOCK:
        _CACHE.clear()


def cached_note(age_s: float) -> str:
    when = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).strftime("%H:%M")
    return (f"\n(Dữ liệu tra cứu lúc {when}, dùng lại kết quả "
            f"{int(age_s)} giây trước để tránh tra trùng.)")
