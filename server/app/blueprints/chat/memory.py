"""Bộ nhớ dài hạn (Long-Term Memory) cá nhân hoá cho Kora AI.

- Lưu bền vững trong bảng `agent_memories` (tương thích SQLite & PostgreSQL).
- Phân tách nghiêm ngặt theo `user_id` (mỗi người dùng chỉ đọc/xoá bộ nhớ của mình).
- Hỗ trợ 3 cơ chế:
    1) Lệnh trực tiếp trong chat ("hãy nhớ rằng...", "bạn nhớ gì về tôi", "quên hết bộ nhớ").
    2) Trích xuất tự động 0-LLM cho sở thích/xưng hô rõ ràng ("gọi tôi là...", "trả lời ngắn gọn"...).
    3) CRUD REST API (/api/v1/chat/memories) cho Web & Mobile.
"""
from __future__ import annotations

import re
import threading
import unicodedata
from datetime import datetime, timezone

from flask import current_app

from app.errors import ApiError
from app.extensions import db
from app.models import AgentMemory

MAX_MEMORIES_PER_USER = 50
MAX_CONTENT_CHARS = 500
ALLOWED_CATEGORIES = {"preference", "profile", "fact", "instruction"}

_TABLE_LOCK = threading.Lock()
_ENSURED_URIS: set[str] = set()


def _fold(text: str) -> str:
    lowered = (text or "").lower().replace("đ", "d")
    decomposed = unicodedata.normalize("NFD", lowered)
    return re.sub(r"\s+", " ", "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")).strip()


def _iso_utc(dt) -> str | None:
    if not dt:
        return None
    s = dt.isoformat()
    return s if (s.endswith("Z") or "+" in s[10:]) else f"{s}Z"


def ensure_memory_table() -> None:
    """Đảm bảo bảng `agent_memories` tồn tại (tự tạo 1 lần mỗi DB URI)."""
    uri = current_app.config.get("SQLALCHEMY_DATABASE_URI", "")
    key = f"{uri}:{id(db.engine)}"
    if key in _ENSURED_URIS:
        return
    with _TABLE_LOCK:
        if key in _ENSURED_URIS:
            return
        AgentMemory.__table__.create(db.engine, checkfirst=True)
        _ENSURED_URIS.add(key)


def serialize_memory(row: AgentMemory) -> dict:
    return {
        "id": row.id,
        "category": row.category,
        "content": row.content,
        "source": row.source,
        "importance": row.importance,
        "createdAt": _iso_utc(row.created_at),
        "updatedAt": _iso_utc(row.updated_at),
    }


def list_memories(user_id: int, limit: int = 30) -> list[dict]:
    ensure_memory_table()
    cap = min(max(1, limit), MAX_MEMORIES_PER_USER)
    rows = (
        AgentMemory.query.filter_by(user_id=user_id)
        .order_by(AgentMemory.importance.desc(), AgentMemory.updated_at.desc(), AgentMemory.id.desc())
        .limit(cap)
        .all()
    )
    return [serialize_memory(r) for r in rows]


def add_memory(
    user_id: int,
    content: str,
    category: str = "preference",
    source: str = "manual",
    importance: int = 6,
) -> dict:
    ensure_memory_table()
    clean = re.sub(r"\s+", " ", (content or "")).strip()
    if not clean:
        raise ApiError(400, "VALIDATION_ERROR", "Nội dung ghi nhớ không được để trống.")
    if len(clean) > MAX_CONTENT_CHARS:
        raise ApiError(400, "VALIDATION_ERROR", f"Nội dung ghi nhớ tối đa {MAX_CONTENT_CHARS} ký tự.")
    cat = (category or "preference").strip().lower()
    if cat not in ALLOWED_CATEGORIES:
        cat = "preference"
    imp = max(1, min(10, int(importance or 5)))

    folded_new = _fold(clean)
    existing_rows = AgentMemory.query.filter_by(user_id=user_id).all()
    for row in existing_rows:
        if _fold(row.content) == folded_new:
            row.content = clean
            row.category = cat
            row.importance = max(row.importance, imp)
            row.source = source
            row.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
            db.session.commit()
            return serialize_memory(row)

    # Giới hạn tối đa 50 mục/người: dọn mục kém quan trọng nhất & cũ nhất
    if len(existing_rows) >= MAX_MEMORIES_PER_USER:
        victim = sorted(existing_rows, key=lambda r: (r.importance, r.updated_at or datetime.min, r.id))[0]
        db.session.delete(victim)

    row = AgentMemory(
        user_id=user_id,
        category=cat,
        content=clean,
        source=source,
        importance=imp,
    )
    db.session.add(row)
    db.session.commit()
    return serialize_memory(row)


def delete_memory(user_id: int, memory_id: int) -> bool:
    ensure_memory_table()
    row = AgentMemory.query.filter_by(id=memory_id, user_id=user_id).first()
    if row is None:
        return False
    db.session.delete(row)
    db.session.commit()
    return True


def clear_memories(user_id: int) -> int:
    ensure_memory_table()
    count = AgentMemory.query.filter_by(user_id=user_id).delete(synchronize_session=False)
    db.session.commit()
    return int(count or 0)


def format_memory_prompt(user_id: int, limit: int = 8) -> str:
    """Đóng gói top mục bộ nhớ dài hạn để chèn vào prompt LLM (không bịa thêm)."""
    ensure_memory_table()
    rows = (
        AgentMemory.query.filter_by(user_id=user_id)
        .order_by(AgentMemory.importance.desc(), AgentMemory.updated_at.desc(), AgentMemory.id.desc())
        .limit(max(1, limit))
        .all()
    )
    if not rows:
        return ""
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    for r in rows:
        r.last_used_at = now_naive
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
    bullets = "\n".join(f"- {r.content}" for r in rows)
    return f"Bộ nhớ dài hạn về người dùng này (áp dụng khi phù hợp):\n{bullets}\n\n"


_SAVE_PATTERNS = (
    re.compile(r"(?:hãy\s+)?nhớ\s+(?:rằng|giúp\s+tôi|giùm\s+tôi|là)\s+(.+)", re.IGNORECASE),
    re.compile(r"(?:hãy\s+)?ghi\s+nhớ\s+(?:rằng|là)?\s*(.+)", re.IGNORECASE),
    re.compile(r"lưu\s+vào\s+bộ\s+nhớ\s*:?\s*(.+)", re.IGNORECASE),
)

_FORGET_MATCH_PATTERNS = (
    re.compile(r"(?:quên|xoá|xóa)\s+(?:việc|ghi\s+nhớ|thông\s+tin)\s+(.+)", re.IGNORECASE),
)

_AUTO_PATTERNS = (
    (re.compile(r"gọi\s+(?:tôi|mình)\s+là\s+([^\.,;!?\n]{2,40})", re.IGNORECASE), "profile", "Người dùng muốn được gọi là: {v}"),
    (re.compile(r"(?:tôi|mình)\s+thích\s+(?:trả\s+lời|báo\s+cáo)\s+(ngắn\s+gọn|chi\s+tiết|dạng\s+bảng|có\s+gạch\s+đầu\s+dòng)", re.IGNORECASE), "preference", "Phong cách trả lời ưa thích: {v}"),
    (re.compile(r"luôn\s+xuất\s+(?:file|báo\s+cáo)\s+(excel|word|pdf|csv)", re.IGNORECASE), "preference", "Định dạng xuất báo cáo ưa thích: {v}"),
    (re.compile(r"(?:tôi|mình)\s+phụ\s+trách\s+phòng\s+([^\.,;!?\n]{2,50})", re.IGNORECASE), "profile", "Phòng ban phụ trách: {v}"),
)


def extract_auto_memories(user_id: int, question: str) -> list[dict]:
    """Trích xuất tự động 0-LLM các sở thích/thông tin rõ ràng từ câu hỏi."""
    q = (question or "").strip()
    if not q or len(q) > 600:
        return []
    saved: list[dict] = []
    for pattern, category, tmpl in _AUTO_PATTERNS:
        m = pattern.search(q)
        if not m:
            continue
        val = m.group(1).strip(" .,:;\"'")
        if not val:
            continue
        try:
            saved.append(add_memory(user_id, tmpl.format(v=val), category=category, source="auto", importance=6))
        except ApiError:
            continue
    return saved


def handle_memory_command(user, question: str) -> dict | None:
    """Xử lý trực tiếp các lệnh bộ nhớ dài hạn trong khung chat (0 LLM, tức thì)."""
    q = (question or "").strip()
    if not q:
        return None
    folded = _fold(q)

    # 1) Xem toàn bộ bộ nhớ dài hạn
    if any(p in folded for p in ("ban nho gi ve toi", "xem bo nho", "bo nho dai han", "nhung gi ban nho")):
        items = list_memories(user.id, limit=20)
        if not items:
            return {"answer": "Hiện mình chưa lưu ghi nhớ dài hạn nào về bạn. Bạn có thể nhắn kiểu *\"Hãy nhớ rằng tôi thích báo cáo ngắn gọn\"* để mình ghi lại nhé."}
        lines = ["Đây là những gì mình đang nhớ về bạn:"]
        for i, item in enumerate(items, start=1):
            lines.append(f"{i}. {item['content']}")
        lines.append("\nBạn có thể nhắn *\"Quên hết bộ nhớ\"* hoặc bấm dấu **+** → **Bộ nhớ dài hạn** để chỉnh sửa bất kỳ lúc nào.")
        return {"answer": "\n".join(lines)}

    # 2) Xoá toàn bộ bộ nhớ
    if any(p in folded for p in ("quen het bo nho", "xoa toan bo bo nho", "xoa het bo nho", "reset bo nho")):
        deleted = clear_memories(user.id)
        return {"answer": f"Đã xoá toàn bộ **{deleted}** ghi nhớ dài hạn của bạn."}

    # 3) Quên theo từ khoá
    for pat in _FORGET_MATCH_PATTERNS:
        m = pat.search(q)
        if m:
            kw = _fold(m.group(1).strip(" .,:;\"'"))
            if len(kw) < 2:
                continue
            ensure_memory_table()
            rows = AgentMemory.query.filter_by(user_id=user.id).all()
            removed = 0
            for r in rows:
                if kw in _fold(r.content):
                    db.session.delete(r)
                    removed += 1
            if removed:
                db.session.commit()
                return {"answer": f"Đã xoá **{removed}** ghi nhớ liên quan đến \"{m.group(1).strip()}\"."}
            return {"answer": f"Mình không tìm thấy ghi nhớ nào khớp với \"{m.group(1).strip()}\"."}

    # 4) Lưu ghi nhớ rõ ràng
    for pat in _SAVE_PATTERNS:
        m = pat.search(q)
        if m:
            raw_content = m.group(1).strip(" .,:;\"'")
            if len(raw_content) < 3:
                continue
            saved = add_memory(user.id, raw_content, category="instruction", source="explicit", importance=8)
            return {"answer": f"Đã ghi nhớ: **{saved['content']}**. Mình sẽ áp dụng thông tin này cho các cuộc trò chuyện sau."}

    return None
