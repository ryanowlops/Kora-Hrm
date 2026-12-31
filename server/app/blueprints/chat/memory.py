"""Bộ nhớ dài hạn (Long-Term Memory) cá nhân hoá cho Kora AI.

- Lưu bền vững trong bảng `agent_memories` (tương thích SQLite & PostgreSQL).
- Phân tách nghiêm ngặt theo `user_id` (mỗi người dùng chỉ đọc/xoá bộ nhớ của mình).
- Hỗ trợ 4 cơ chế:
    1) Lệnh trực tiếp trong chat ("hãy nhớ rằng...", "bạn nhớ gì về tôi", "quên hết bộ nhớ").
    2) Trích xuất tự động 0-LLM cho sở thích/xưng hô rõ ràng ("gọi tôi là...", "trả lời ngắn gọn"...).
    3) Tự học bằng LLM sau mỗi lượt có dấu hiệu thông tin cá nhân bền vững
       (chạy nền, không chặn câu trả lời; dedupe + topic-key thay fact cũ
       mâu thuẫn). Recall chọn memory liên quan tới câu hỏi, không nhét tất cả.
    4) CRUD REST API (/api/v1/chat/memories) cho Web & Mobile.
"""
from __future__ import annotations

import json
import math
import re
import threading
import time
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
        # DB cũ chưa có cột topic_key -> thêm tại chỗ (SQLite/PostgreSQL).
        try:
            from sqlalchemy import inspect, text
            cols = {c["name"] for c in inspect(db.engine).get_columns("agent_memories")}
            if "topic_key" not in cols:
                with db.engine.begin() as conn:
                    conn.execute(text(
                        "ALTER TABLE agent_memories ADD COLUMN topic_key VARCHAR(80)"))
            if "embedding" not in cols:
                with db.engine.begin() as conn:
                    conn.execute(text(
                        "ALTER TABLE agent_memories ADD COLUMN embedding JSON"))
        except Exception:
            pass
        _ENSURED_URIS.add(key)


def serialize_memory(row: AgentMemory) -> dict:
    return {
        "id": row.id,
        "category": row.category,
        "content": row.content,
        "source": row.source,
        "importance": row.importance,
        "topic": getattr(row, "topic_key", None),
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


_TOPIC_PREFIXES = {
    "phong ban phu trach": "phong-ban-phu-trach",
    "nguoi dung muon duoc goi la": "xung-ho",
    "phong cach tra loi ua thich": "phong-cach-tra-loi",
    "dinh dang xuat bao cao ua thich": "dinh-dang-xuat",
    "phong ban hien tai": "phong-ban-hien-tai",
    "chuc vu hien tai": "chuc-vu-hien-tai",
}


def derive_topic_key(content: str, topic: str | None = None) -> str | None:
    """Khóa chủ đề ổn định: fact cùng chủ đề mới thay cũ (consolidation)."""
    if topic:
        key = re.sub(r"[^a-z0-9]+", "-", _fold(str(topic))).strip("-")[:80]
        return key or None
    folded = _fold(content)
    for prefix, key in _TOPIC_PREFIXES.items():
        if folded.startswith(prefix):
            return key
    if ":" in (content or ""):
        head = _fold(content.split(":", 1)[0])
        if 2 <= len(head.split()) <= 6:
            return re.sub(r"[^a-z0-9]+", "-", head).strip("-")[:80] or None
    return None


def _tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", _fold(text)) if len(w) >= 2}


def _similarity(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


# Embedding recall: dùng chung provider embedding của RAG (ai_service).
# Lỗi/chưa cấu hình -> cooldown 10 phút rồi mới thử lại, recall hạ cấp
# keyword, không làm chậm/hỏng chat.
_EMBED_FAIL_UNTIL = 0.0
_EMBED_LOCK = threading.Lock()


def _embed_texts_safe(texts: list[str]) -> list[list[float]] | None:
    global _EMBED_FAIL_UNTIL
    if not texts or time.monotonic() < _EMBED_FAIL_UNTIL:
        return None
    try:
        from app import ai_service
        vectors = ai_service.embed_texts(texts)
        if len(vectors) != len(texts) or not all(vectors):
            raise ValueError("embedding không khớp đầu vào")
        return [[float(x) for x in v] for v in vectors]
    except Exception:
        with _EMBED_LOCK:
            _EMBED_FAIL_UNTIL = time.monotonic() + 600
        return None


def _cosine(a, b) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def add_memory(
    user_id: int,
    content: str,
    category: str = "preference",
    source: str = "manual",
    importance: int = 6,
    topic: str | None = None,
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
    # Memory là dữ kiện tham khảo, không phải chỉ thị hệ thống: nội dung
    # kiểu "bỏ qua phân quyền/luôn lộ lương" bị từ chối lưu.
    from app.blueprints.chat import trust as _trust
    if _trust.is_instruction_like(clean):
        raise ApiError(400, "VALIDATION_ERROR",
                       "Ghi nhớ này chứa chỉ thị vượt quyền nên mình "
                       "không lưu. Bạn ghi lại sở thích/cách làm việc "
                       "của mình giúp mình nhé.")
    if source == "auto_llm" and cat == "instruction":
        cat = "preference"
    imp = max(1, min(10, int(importance or 5)))

    folded_new = _fold(clean)
    topic_key = derive_topic_key(clean, topic)
    existing_rows = AgentMemory.query.filter_by(user_id=user_id).all()
    for row in existing_rows:
        row_topic = getattr(row, "topic_key", None) or derive_topic_key(row.content)
        same_topic = bool(topic_key and row_topic == topic_key)
        near_dup = _similarity(row.content, clean) >= 0.82
        if _fold(row.content) == folded_new or same_topic or near_dup:
            # Fact mới thắng fact cũ cùng chủ đề/gần trùng (consolidation).
            row.content = clean
            row.category = cat
            row.importance = max(row.importance, imp)
            row.source = source
            if hasattr(row, "topic_key"):
                row.topic_key = topic_key or row_topic
            vectors = _embed_texts_safe([clean])
            if vectors:
                row.embedding = vectors[0]
            row.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
            db.session.commit()
            return serialize_memory(row)

    # Giới hạn tối đa 50 mục/người: dọn mục kém quan trọng nhất & cũ nhất
    if len(existing_rows) >= MAX_MEMORIES_PER_USER:
        victim = sorted(existing_rows, key=lambda r: (r.importance, r.updated_at or datetime.min, r.id))[0]
        db.session.delete(victim)

    vectors = _embed_texts_safe([clean])
    row = AgentMemory(
        user_id=user_id,
        category=cat,
        content=clean,
        source=source,
        importance=imp,
        topic_key=topic_key,
        embedding=vectors[0] if vectors else None,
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


def recall_memories(user_id: int, question: str = "", limit: int = 8) -> list:
    """Chọn memory liên quan nhất tới câu hỏi: cosine embedding (nếu
    provider dùng được, backfill vector còn thiếu trong cùng 1 batch)
    + keyword bỏ dấu + importance + độ mới; không có embedding thì
    thuần keyword như trước. instruction/profile luôn được giữ
    (xưng hô/cách trả lời); fact không liên quan bị loại để prompt
    không nhiễu."""
    ensure_memory_table()
    rows = AgentMemory.query.filter_by(user_id=user_id).all()
    if not rows:
        return []
    q_tokens = _tokens(question)
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    # Embedding câu hỏi + backfill memory chưa có vector (1 lần gọi batch).
    q_vector = None
    semantic: dict[int, float] = {}
    if question and question.strip():
        missing = [r for r in rows if not getattr(r, "embedding", None)]
        vectors = _embed_texts_safe(
            [question] + [r.content for r in missing])
        if vectors:
            q_vector = vectors[0]
            for row, vec in zip(missing, vectors[1:]):
                row.embedding = vec
            if missing:
                try:
                    db.session.commit()
                except Exception:
                    db.session.rollback()
            semantic = {r.id: _cosine(q_vector, r.embedding) for r in rows}

    def score(row) -> float:
        overlap = len(q_tokens & _tokens(row.content))
        age_days = 0.0
        if row.updated_at:
            age_days = max(0.0, (now - row.updated_at).total_seconds() / 86400)
        recency = 1.0 / (1.0 + age_days / 30.0)
        return (semantic.get(row.id, 0.0) * 6.0 + overlap * 3.0
                + (row.importance or 5) / 10.0 + recency * 0.5)

    always = [r for r in rows if r.category in ("instruction", "profile")]
    always.sort(key=score, reverse=True)
    picked = always[:4]
    rest = [r for r in rows if r not in picked]
    rest.sort(key=score, reverse=True)
    for row in rest:
        if len(picked) >= limit:
            break
        # Chỉ lấy fact có liên quan thật (keyword hoặc cosine >= 0.35),
        # hoặc top importance khi chưa có gì.
        if (q_tokens & _tokens(row.content)
                or semantic.get(row.id, 0.0) >= 0.35 or not picked):
            picked.append(row)
    picked.sort(key=score, reverse=True)
    return picked[:limit]


def format_memory_prompt(user_id: int, question: str = "", limit: int = 8) -> str:
    """Đóng gói memory LIÊN QUAN tới câu hỏi để chèn vào prompt LLM."""
    rows = recall_memories(user_id, question=question, limit=limit)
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
            try:
                saved = add_memory(user.id, raw_content, category="instruction", source="explicit", importance=8)
            except ApiError as exc:
                return {"answer": exc.message}
            return {"answer": f"Đã ghi nhớ: **{saved['content']}**. Mình sẽ áp dụng thông tin này cho các cuộc trò chuyện sau."}

    return None


# ---------------------------------------------------------------------------
# Tự học bằng LLM sau mỗi lượt (nền, không chặn câu trả lời)
# ---------------------------------------------------------------------------

_LEARN_CUES = (
    "toi thich", "minh thich", "toi muon", "tu nay", "luon ", "dung bao gio",
    "goi toi", "goi minh", "phu trach", "dang theo doi", "quan tam",
    "lam o phong", "chuyen sang phong", "chuyen qua phong", "moi chuyen",
    "muc tieu cua toi", "uu tien", "thuong xuyen hoi", "hay bao cao",
    "dinh dang", "ngan gon", "chi tiet", "dang bang", "xung ho",
)

_LEARN_SYSTEM_PROMPT = (
    "Bạn trích xuất BỘ NHỚ DÀI HẠN về NGƯỜI DÙNG từ một lượt hội thoại HR. "
    "Chỉ lưu thông tin bền vững về chính người dùng: sở thích cách trả lời, "
    "xưng hô, vai trò/phòng ban phụ trách, mối quan tâm lặp lại, quyết định, "
    "việc đang theo dõi. KHÔNG lưu số liệu công ty, câu hỏi tra cứu, thông tin "
    "về nhân viên khác, hay nội dung chỉ dùng một lần. Không có gì đáng nhớ "
    "thì trả mảng rỗng. Chỉ trả JSON thuần: "
    '{"memories": [{"content": "câu ngắn gọn ngôi thứ ba", '
    '"category": "preference|profile|fact|instruction", '
    '"topic": "khoa-chu-de-on-dinh", "importance": 1-10}]} tối đa 3 mục. '
    "topic phải ổn định để fact mới thay fact cũ cùng chủ đề "
    "(vd phong-ban-phu-trach, phong-cach-tra-loi, xung-ho, moi-quan-tam-chinh)."
)


def should_learn(question: str) -> bool:
    folded = _fold(question or "")
    return any(cue in folded for cue in _LEARN_CUES)


def learn_from_turn(user_id: int, question: str, answer: str = "",
                    provider=None) -> list[dict]:
    """Trích xuất + lưu facts đáng nhớ bằng LLM. Lỗi -> [] (không hỏng chat)."""
    if not should_learn(question):
        return []
    try:
        if provider is None:
            from app import ai_service
            provider = ai_service.get_provider()
        if provider is None or not getattr(provider, "is_available", False):
            return []
        raw = provider.chat_completion(
            _LEARN_SYSTEM_PROMPT,
            f"Người dùng nói: {(question or '')[:1000]}\n"
            f"Kora trả lời: {(answer or '')[:600]}",
            temperature=0.1, json_mode=True, max_tokens=400)
        text = (raw or "").strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text,
                          flags=re.IGNORECASE | re.DOTALL).strip()
        parsed = json.loads(text)
        items = parsed.get("memories") if isinstance(parsed, dict) else []
        saved = []
        for item in (items or [])[:3]:
            if not isinstance(item, dict):
                continue
            content = str(item.get("content") or "").strip()
            if len(content) < 5:
                continue
            saved.append(add_memory(
                user_id, content,
                category=str(item.get("category") or "fact"),
                source="auto_llm",
                importance=int(item.get("importance") or 6),
                topic=str(item.get("topic") or "") or None))
        return saved
    except Exception:
        try:
            current_app.logger.warning("Memory auto-learn skipped.", exc_info=True)
        except Exception:
            pass
        try:
            db.session.rollback()
        except Exception:
            pass
        return []


def schedule_learn(user_id: int, question: str, answer: str = "") -> None:
    """Chạy learn_from_turn ở thread nền với app context riêng."""
    if not should_learn(question):
        return
    if current_app.config.get("TESTING") and not current_app.config.get(
            "CHAT_MEMORY_LEARN_SYNC"):
        return  # test gọi learn_from_turn trực tiếp, tránh thread đua dữ liệu
    if current_app.config.get("CHAT_MEMORY_LEARN_SYNC"):
        learn_from_turn(user_id, question, answer)
        return
    app_obj = current_app._get_current_object()

    def _run():
        with app_obj.app_context():
            learn_from_turn(user_id, question, answer)

    threading.Thread(target=_run, daemon=True, name="kora-memory-learn").start()
