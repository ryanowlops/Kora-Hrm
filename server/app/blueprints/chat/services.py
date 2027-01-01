"""Service layer cho Chatbot HR — truy hồi RAG + sinh câu trả lời có trích dẫn.

Pipeline hỏi đáp (docs A6.2 + docs/rag-upgrade.md — RAG nâng cấp):

    Câu hỏi
      -> truy hồi LAI (hybrid) trên các tài liệu status=ready:
           1) phía vector: embed câu hỏi, tính cosine với chunk có
              embedding, lấy tối đa CANDIDATE_LIMIT (20) ứng viên;
           2) phía từ khóa: đếm số từ khóa chung giữa câu hỏi và chunk
              (đã bỏ stopword tiếng Việt), lấy 20 ứng viên;
           3) hợp nhất: chuẩn hoá min-max từng phía rồi cộng có trọng số
              (0.7 vector + 0.3 từ khóa; chunk chỉ có ở 1 phía thì phía
              còn lại tính 0);
           4) RERANK bằng LLM (khi provider khả dụng): LLM sắp lại thứ tự
              ứng viên theo mức liên quan; lỗi/sai định dạng -> giữ thứ
              tự điểm lai. Lấy TOP_K (5) đoạn cuối cùng.
         Chế độ (mode) trả về cùng kết quả: "hybrid_rerank" | "hybrid" |
         "embedding" (chỉ phía vector có ứng viên) | "keyword" (không có
         embedding — hành vi cũ). Ngưỡng liên quan phía vector cấu hình
         CHAT_MIN_SIMILARITY (mặc định 0.30).
      -> dưới ngưỡng liên quan ở CẢ hai phía: trả câu trả lời mẫu "chưa
         có thông tin trong tài liệu nội bộ", KHÔNG gọi AI, KHÔNG bịa;
      -> có ngữ cảnh: gọi AI qua ai_service.get_provider() với prompt
         ép chỉ dùng tài liệu + trích dẫn [Tên tài liệu, trang X]; nếu AI
         chưa cấu hình/lỗi -> trả TRÍCH ĐOẠN nguyên văn liên quan nhất
         kèm nguồn (vẫn hữu ích, vẫn không bịa);
      -> lưu ChatLog (câu hỏi, trả lời, sources) trong mọi trường hợp.

Điểm liên quan từ khóa được coi là đủ khi: chunk khớp nhất có >= 2 từ
khóa chung, hoặc câu hỏi rất ngắn (<= 3 từ khóa) mà khớp >= 1 — tránh
trường hợp hỏi ngắn nhưng đúng ý bị từ chối oan.
"""
from __future__ import annotations

import io
import json
import math
import os
import re
import threading
import time
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, OrderedDict

from flask import current_app
from sqlalchemy import func
from sqlalchemy.orm import joinedload

from app.blueprints.chat import actions as chat_actions
from app.blueprints.chat import agent as chat_agent
from app.blueprints.chat import memory as chat_memory
from app.blueprints.chat import tool_loop as chat_tool_loop
from app.blueprints.chat import tools as chat_tools
from app.blueprints.chat import trust as chat_trust
from app.blueprints.kb import services as kb_services
from app.extensions import db
from app.models import ChatLog, KbChunk, KbDocument

TOP_K = 6
CANDIDATE_LIMIT = 40        # ứng viên tối đa mỗi phía (vector / từ khóa) — recall sâu
RERANK_CANDIDATE_LIMIT = 14 # chỉ gửi top ứng viên đã trộn RRF cho LLM rerank
VECTOR_WEIGHT = 0.65        # trọng số phía vector trong RRF
KEYWORD_WEIGHT = 0.35       # trọng số phía BM25 trong RRF
RRF_K = 60                  # hằng số Reciprocal Rank Fusion chuẩn
RERANK_EXCERPT_CHARS = 350  # độ dài trích đoạn tối đa gửi cho LLM rerank
SOURCE_EXCERPT_CHARS = 320  # độ dài trích đoạn trả về FE cho nguồn trích dẫn
HISTORY_TURNS = 6           # số lượt hội thoại gần nhất đưa vào ngữ cảnh LLM
DEFAULT_MIN_SIMILARITY = 0.56  # ngưỡng cosine khi chỉ có vector (chặn câu lạc đề)
HYBRID_MIN_SIMILARITY = 0.45   # ngưỡng cosine khi có kèm khớp từ khoá BM25
RERANK_SKIP_SCORE = 0.72       # bỏ qua LLM rerank khi top-1 đã rất rõ (giảm 2-4s)

NO_INFO_ANSWER = (
    "Phần này tài liệu nội bộ hiện chưa đề cập nên mình không khẳng định "
    "thay công ty được. Bạn nhắn phòng HR xác nhận giúp, hoặc hỏi mình "
    "theo hướng khác (vd quy chế liên quan, số liệu hiện tại) để mình tra tiếp nhé."
)

from app.blueprints.chat.voice import VOICE_GUIDE, humanize_answer

SYSTEM_PROMPT = (
    "Bạn là Kora — đồng nghiệp HR thân thiện, sắc sảo, nói chuyện tự nhiên như người thật. "
    "Xưng mình/bạn (hoặc theo bộ nhớ dài hạn). Trả lời thẳng câu hỏi, kết luận/ý chính trước, "
    "cấu trúc rõ (gạch đầu dòng khi nhiều ý), tránh văn phong máy móc và xin lỗi dài dòng.\n"
    "Nguyên tắc nguồn: tài liệu nội bộ dưới đây là nguồn ƯU TIÊN và duy nhất cho chính sách, "
    "quy chế, số liệu riêng của công ty — ý lấy từ tài liệu gắn nguồn [Tên tài liệu, trang X]. "
    "Khi tài liệu không có hoặc chưa đủ, bạn ĐƯỢC dùng kiến thức HR/quản trị/luật lao động phổ "
    "thông để tư vấn, nhưng gắn nhãn rõ phần đó là kiến thức chung (vd mở đầu 'Kiến thức chung: …'), "
    "tuyệt đối không trình bày kiến thức chung như quy định của công ty và không bịa số liệu nội bộ. "
    "Nếu tài liệu chưa đủ để trả lời trọn vẹn, nói rõ tài liệu thiếu phần nào, phần còn lại là "
    "kiến thức chung gắn nhãn, rồi gợi ý hành động/hỏi tiếp cụ thể (vd nhắn HR, tạo đơn) thay vì "
    "trả đoạn văn lạc đề. Khi câu hỏi có tình huống cá nhân, áp dụng quy định vào đúng trường hợp "
    "của người hỏi (vai trò/phòng ban được cho biết) và nói rõ hệ quả với họ. Trích dẫn nguồn gọn "
    "ở cuối đoạn chứa ý đó, không liệt kê nguồn thành danh sách dài. Diễn đạt lại bằng tiếng Việt có dấu đầy đủ "
    "kể cả khi tài liệu gốc không dấu; tuyệt đối không sao chép nguyên khối văn bản tài liệu. "
    "Không tự chấm điểm/xếp hạng/đề xuất thăng chức, sa thải, thưởng hay quyết định nhân sự cho từng người; chỉ trình bày dữ kiện được phép kèm tiêu chí và giới hạn để con người tự quyết. Văn bản thuần, không JSON.\n" + VOICE_GUIDE
)

CONVERSATIONAL_SYSTEM_PROMPT = (
    "Bạn là Kora — một đồng nghiệp nhân sự (HR) thân thiện, khéo léo và nói chuyện tự nhiên "
    "như người thật trong công ty. Xưng mình/bạn (hoặc theo cách xưng hô trong bộ nhớ dài hạn "
    "nếu có). Trả lời ngắn gọn, đời thường, đi thẳng vào việc; có thể hỗ trợ soạn email, tin nhắn "
    "nội bộ, tư vấn cách làm việc/quản lý nhân sự chung, hoặc trò chuyện vui vẻ.\n"
    "Nguyên tắc an toàn: TUYỆT ĐỐI KHÔNG tự bịa chính sách riêng, mức lương, số ngày phép hay "
    "dữ liệu nhân viên của công ty. Nếu người dùng hỏi thông tin nội bộ cụ thể mà bạn chưa có "
    "tài liệu, cứ nói thẳng một cách tự nhiên là mình chưa thấy trong quy chế nội bộ và gợi ý "
    "nhắn HR kiểm tra giúp. Trả lời bằng văn bản thuần, không dùng JSON.\n" + VOICE_GUIDE
)

_SMALLTALK_GREET = re.compile(
    r"^(?:xin\s+)?(?:chao|hello|hi|hey|alo|chao\s+kora|chao\s+buoi\s+(?:sang|chieu|toi)|good\s+(?:morning|afternoon|evening))(?:\s+(?:kora|ban|nha|nhe|a|oi|bro|ad))?$",
    re.IGNORECASE,
)
_SMALLTALK_THANKS = re.compile(
    r"^(?:ok\s+)?(?:cam\s+on|cam\s+on\s+(?:ban|kora|nhieu)|thanks|thank\s+you|tks|tk)(?:\s+(?:ban|kora|nhe|nha|nhieu|a))?$",
    re.IGNORECASE,
)
_SMALLTALK_BYE = re.compile(
    r"^(?:tam\s+biet|bye|bye\s+bye|chao\s+tam\s+biet|hen\s+gap\s+lai)(?:\s+(?:kora|ban|nhe|nha))?$",
    re.IGNORECASE,
)


def _first_name_of(user) -> str:
    full = (getattr(user, "full_name", "") or "").strip()
    folded_full = _fold_accents(full)
    if not full or folded_full in ("quan tri vien", "admin", "administrator", "hr", "nhan su", "truong phong", "quan ly"):
        return ""
    return full.split()[-1]


def _handle_smalltalk(user, question: str) -> str | None:
    folded = _fold_accents(question).strip(" ?!.,")
    if not folded or len(folded) > 40:
        return None
    name = _first_name_of(user)
    who = f" {name}" if name else ""
    if _SMALLTALK_GREET.match(folded):
        return f"Chào{who}! Mình là Kora nè — hôm nay bạn cần mình xem giúp số liệu, quy chế hay soạn gì nào?"
    if _SMALLTALK_THANKS.match(folded):
        return f"Không có gì đâu{who}! Cần gì thêm cứ nhắn mình nhé."
    if _SMALLTALK_BYE.match(folded):
        return f"Chào{who} nhé, chúc bạn một ngày làm việc nhẹ nhàng!"
    return None

RERANK_SYSTEM_PROMPT = (
    "Bạn là bộ xếp hạng lại (rerank) mức liên quan của các đoạn tài liệu "
    "nội bộ so với câu hỏi. Chỉ trả về JSON dạng {\"order\": [danh sách số "
    "thứ tự của các đoạn, xếp theo mức liên quan giảm dần]} — không thêm "
    "bất kỳ giải thích nào."
)

# Stopword tiếng Việt/tiếng Anh phổ biến — bỏ khi chấm điểm từ khóa để
# các từ nối không làm nhiễu điểm liên quan.
STOPWORDS = {
    "là", "gì", "có", "được", "không", "của", "cho", "và", "các", "những",
    "này", "đó", "thì", "bị", "về", "theo", "với", "để", "ra", "vào",
    "ạ", "ơi", "nhé", "vậy", "sao", "thế", "nào", "bao", "nhiêu", "mấy",
    "khi", "lúc", "ai", "tôi", "mình", "em", "anh", "chị", "bạn", "ở",
    "trong", "ngoài", "trên", "dưới", "đã", "đang", "sẽ", "hay", "tại", "bởi", "nơi",
    "the", "a", "an", "is", "are", "of", "to", "in", "on", "for", "and", "or",
    "what", "how", "many", "much", "when", "can", "i", "we", "you",
}

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)


def _fold_accents(text: str) -> str:
    """Bỏ dấu tiếng Việt (kể cả đ -> d) để khớp từ khóa bất kể tài liệu
    hoặc câu hỏi có gõ dấu hay không."""
    lowered = (text or "").lower().replace("đ", "d")
    decomposed = unicodedata.normalize("NFD", lowered)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


_STOPWORDS_FOLDED = {_fold_accents(w) for w in STOPWORDS}


def tokenize(text: str) -> set[str]:
    """Tách từ khoá duy nhất: viết thường, bỏ dấu tiếng Việt + dấu câu, bỏ
    stopword và từ < 2 ký tự."""
    return set(_tokenize_list(text))


def _tokenize_list(text: str) -> list[str]:
    """Tách danh sách từ khoá (giữ tần suất cho BM25)."""
    words = _TOKEN_RE.findall(_fold_accents(text or ""))
    return [w for w in words if len(w) >= 2 and w not in _STOPWORDS_FOLDED]


def _bm25_scores(question_tokens: set[str], chunks: list[KbChunk]) -> tuple[dict[int, float], dict[int, int]]:
    """Chấm điểm BM25 cho từng chunk (gộp tiêu đề tài liệu với hệ số ưu tiên)
    và đồng thời trả số từ khoá chung để kiểm tra cổng liên quan."""
    if not question_tokens or not chunks:
        return {}, {}
    k1 = 1.5
    b = 0.75
    doc_tfs: list[tuple[int, Counter, int, int]] = []
    df: Counter = Counter()
    total_len = 0

    for chunk in chunks:
        title = chunk.document.title if chunk.document else ""
        # Nhân đôi token tiêu đề để từ khoá khớp tên tài liệu được ưu tiên rõ.
        body_tokens = _tokenize_list(chunk.chunk_text)
        title_tokens = _tokenize_list(title)
        all_tokens = body_tokens + title_tokens + title_tokens
        tf = Counter(all_tokens)
        doc_len = len(all_tokens) or 1
        total_len += doc_len
        shared = sum(1 for tok in question_tokens if tok in tf)
        if shared:
            doc_tfs.append((chunk.id, tf, doc_len, shared))
        for tok in tf:
            if tok in question_tokens:
                df[tok] += 1

    if not doc_tfs:
        return {}, {}

    n_docs = len(chunks)
    avgdl = total_len / max(n_docs, 1)
    bm25: dict[int, float] = {}
    shared_counts: dict[int, int] = {}

    for cid, tf, doc_len, shared in doc_tfs:
        score = 0.0
        for tok in question_tokens:
            freq = tf.get(tok, 0)
            if not freq:
                continue
            idf = math.log(1.0 + (n_docs - df[tok] + 0.5) / (df[tok] + 0.5))
            denom = freq + k1 * (1.0 - b + b * (doc_len / avgdl))
            score += idf * (freq * (k1 + 1.0)) / denom
        if score > 0:
            bm25[cid] = score
            shared_counts[cid] = shared
    return bm25, shared_counts


# ---------------------------------------------------------------------------
# Truy hồi ngữ cảnh
# ---------------------------------------------------------------------------

def _cosine(a: list[float], b: list[float]) -> float | None:
    if not a or not b or len(a) != len(b):
        return None
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    if norm == 0:
        return None
    return dot / norm


# ---------------------------------------------------------------------------
# Cache chỉ mục KB trong RAM (tự vô hiệu khi DB đổi — siêu nhanh cho PostgreSQL)
# ---------------------------------------------------------------------------

_RAG_LOCK = threading.Lock()
_RAG_INDEX_CACHE: dict[str, object] = {"key": None, "data": None}
_QUERY_VEC_CACHE: OrderedDict[str, tuple[float, ...]] = OrderedDict()
_QUERY_VEC_MAX = 64


def invalidate_rag_cache() -> None:
    """Xoá cache RAM của KB index & query embedding (gọi được từ test/KB write)."""
    with _RAG_LOCK:
        _RAG_INDEX_CACHE["key"] = None
        _RAG_INDEX_CACHE["data"] = None
        _QUERY_VEC_CACHE.clear()


def _normalize_vec(vec) -> tuple[float, ...] | None:
    if not vec:
        return None
    vals = tuple(float(x) for x in vec)
    norm = math.sqrt(sum(x * x for x in vals))
    if norm == 0:
        return None
    inv = 1.0 / norm
    return tuple(x * inv for x in vals)


def _cached_embed_query(question: str) -> tuple[float, ...] | None:
    key = (question or "").strip().lower()
    if not key:
        return None
    with _RAG_LOCK:
        hit = _QUERY_VEC_CACHE.get(key)
        if hit is not None:
            _QUERY_VEC_CACHE.move_to_end(key)
            return hit
    raw_vec = kb_services.embed_text(question)
    norm_vec = _normalize_vec(raw_vec)
    if norm_vec is not None:
        with _RAG_LOCK:
            _QUERY_VEC_CACHE[key] = norm_vec
            _QUERY_VEC_CACHE.move_to_end(key)
            while len(_QUERY_VEC_CACHE) > _QUERY_VEC_MAX:
                _QUERY_VEC_CACHE.popitem(last=False)
    return norm_vec


def _kb_fingerprint():
    """1 câu SQL aggregate siêu nhẹ thay vì kéo hàng MB JSON embedding từ PostgreSQL."""
    row = (
        db.session.query(
            func.count(KbChunk.id),
            func.max(KbChunk.id),
            func.max(KbChunk.updated_at),
            func.max(KbDocument.updated_at),
            func.count(KbChunk.embedding),
        )
        .join(KbDocument, KbChunk.document_id == KbDocument.id)
        .filter(KbDocument.status == KbDocument.STATUS_READY)
        .first()
    )
    app_obj = current_app._get_current_object()
    db_uri = app_obj.config.get("SQLALCHEMY_DATABASE_URI", "")
    if not row or not row[0]:
        return (db_uri, id(app_obj), 0, None, None, None, 0)
    return (db_uri, id(app_obj), row[0], row[1], str(row[2]), str(row[3]), row[4])


def _load_rag_index() -> dict:
    fp = _kb_fingerprint()
    if fp[2] == 0:
        return {"empty": True}
    with _RAG_LOCK:
        if _RAG_INDEX_CACHE["key"] == fp and _RAG_INDEX_CACHE["data"] is not None:
            return _RAG_INDEX_CACHE["data"]  # type: ignore[return-value]

    chunks = (
        KbChunk.query
        .options(joinedload(KbChunk.document))
        .join(KbDocument, KbChunk.document_id == KbDocument.id)
        .filter(KbDocument.status == KbDocument.STATUS_READY)
        .all()
    )
    if not chunks:
        return {"empty": True}

    meta_by_id: dict[int, dict] = {}
    vectors: list[tuple[int, tuple[float, ...]]] = []
    doc_tfs: list[tuple[int, Counter, int]] = []
    df: Counter = Counter()
    total_len = 0

    for chunk in chunks:
        title = chunk.document.title if chunk.document else ""
        meta_by_id[chunk.id] = {
            "chunk_id": chunk.id,
            "document_id": chunk.document_id,
            "document_title": title,
            "page_no": chunk.page_no,
            "text": chat_trust.sanitize_untrusted_text(chunk.chunk_text or ""),
            "chunk_index": chunk.chunk_index,
        }
        norm_vec = _normalize_vec(chunk.embedding) if chunk.embedding else None
        if norm_vec is not None:
            vectors.append((chunk.id, norm_vec))

        body_tokens = _tokenize_list(chunk.chunk_text)
        title_tokens = _tokenize_list(title)
        all_tokens = body_tokens + title_tokens + title_tokens
        tf = Counter(all_tokens)
        doc_len = len(all_tokens) or 1
        total_len += doc_len
        doc_tfs.append((chunk.id, tf, doc_len))
        for tok in tf:
            df[tok] += 1

    n_docs = len(chunks)
    data = {
        "empty": False,
        "meta_by_id": meta_by_id,
        "vectors": vectors,
        "doc_tfs": doc_tfs,
        "df": df,
        "n_docs": n_docs,
        "avgdl": total_len / max(n_docs, 1),
    }
    # Không cache trong TESTING mode dùng in-memory DB rollback (tránh dính data giữa test).
    if not current_app.config.get("TESTING"):
        with _RAG_LOCK:
            _RAG_INDEX_CACHE["key"] = fp
            _RAG_INDEX_CACHE["data"] = data
    return data


def _bm25_from_index(question_tokens: set[str], index: dict) -> tuple[dict[int, float], dict[int, int]]:
    if not question_tokens or index.get("empty"):
        return {}, {}
    k1 = 1.5
    b = 0.75
    n_docs = index["n_docs"]
    avgdl = index["avgdl"]
    df = index["df"]
    bm25: dict[int, float] = {}
    shared_counts: dict[int, int] = {}

    # Tính trước IDF một lần cho từng từ khoá câu hỏi
    idfs: dict[str, float] = {}
    for tok in question_tokens:
        freq_doc = df.get(tok, 0)
        if freq_doc:
            idfs[tok] = math.log(1.0 + (n_docs - freq_doc + 0.5) / (freq_doc + 0.5))
    if not idfs:
        return {}, {}

    for cid, tf, doc_len in index["doc_tfs"]:
        score = 0.0
        shared = 0
        norm_len = k1 * (1.0 - b + b * (doc_len / avgdl))
        for tok, idf in idfs.items():
            freq = tf.get(tok, 0)
            if not freq:
                continue
            shared += 1
            score += idf * (freq * (k1 + 1.0)) / (freq + norm_len)
        if score > 0:
            bm25[cid] = score
            shared_counts[cid] = shared
    return bm25, shared_counts


def _context_of(chunk: KbChunk, score: float) -> dict:
    document = chunk.document
    return {
        "chunk_id": chunk.id,
        "document_id": chunk.document_id,
        "document_title": document.title if document else "",
        "page_no": chunk.page_no,
        "text": chat_trust.sanitize_untrusted_text(chunk.chunk_text or ""),
        "score": round(float(score), 4),
    }


def _minmax_normalize(scores: dict) -> dict:
    """Chuẩn hoá điểm về [0, 1] theo min-max; mọi điểm bằng nhau -> đều 1.0."""
    if not scores:
        return {}
    low, high = min(scores.values()), max(scores.values())
    if high <= low:
        return {key: 1.0 for key in scores}
    span = high - low
    return {key: (value - low) / span for key, value in scores.items()}


def _parse_rerank_order(raw, count: int) -> list[int] | None:
    """Parse thứ tự rerank từ phản hồi LLM — an toàn tuyệt đối.

    Chấp nhận {"order": [..]}, {"ranking": [..]}... (bất kỳ khóa nào có giá
    trị list) hoặc mảng trần [..]; LLM trả text lẫn JSON thì vớt mảng số
    nguyên đầu tiên. Chỉ giữ chỉ số hợp lệ, không trùng; rỗng/sai -> None.
    """
    if not raw or not isinstance(raw, str):
        return None
    candidate = None
    try:
        parsed = json.loads(raw.strip())
        if isinstance(parsed, list):
            candidate = parsed
        elif isinstance(parsed, dict):
            for value in parsed.values():
                if isinstance(value, list):
                    candidate = value
                    break
    except (ValueError, TypeError):
        candidate = None
    if candidate is None:
        match = re.search(r"\[[\d\s,]+\]", raw)
        if not match:
            return None
        try:
            candidate = json.loads(match.group(0))
        except ValueError:
            return None
    order: list[int] = []
    seen: set[int] = set()
    for item in candidate:
        try:
            idx = int(item)
        except (TypeError, ValueError):
            continue
        if 0 <= idx < count and idx not in seen:
            seen.add(idx)
            order.append(idx)
    return order or None


def _rerank_with_llm(question: str, contexts: list[dict]) -> list[dict] | None:
    """Nhờ LLM xếp hạng lại danh sách ứng viên theo mức liên quan.

    None nếu không xếp được (AI chưa cấu hình / provider lỗi / JSON sai) —
    tầng trên giữ nguyên thứ tự điểm lai. Rerank là lớp tăng chất lượng,
    không bao giờ là điểm nghẽn làm hỏng câu trả lời.
    """
    if len(contexts) < 2:
        return None
    try:
        from app import ai_service
        provider = ai_service.get_provider()
    except Exception:
        return None
    if provider is None or not getattr(provider, "is_available", False):
        return None
    lines = []
    for i, ctx in enumerate(contexts):
        excerpt = re.sub(r"\s+", " ", ctx["text"]).strip()[:RERANK_EXCERPT_CHARS]
        lines.append(f"[{i}] ({ctx['document_title']}) {excerpt}")
    user_prompt = f"Câu hỏi: {question}\n\nCác đoạn tài liệu ứng viên:\n" + "\n".join(lines)
    try:
        raw = provider.chat_completion(RERANK_SYSTEM_PROMPT, user_prompt, max_tokens=128)
    except Exception:  # AIError và mọi lỗi mạng/provider khác
        current_app.logger.warning(
            "Chatbot: rerank bằng AI thất bại, giữ thứ tự điểm lai.")
        return None
    order = _parse_rerank_order(raw, len(contexts))
    if not order:
        return None
    picked = [contexts[i] for i in order]
    picked_ids = {id(contexts[i]) for i in order}
    picked.extend(ctx for ctx in contexts if id(ctx) not in picked_ids)
    return picked


# Viết tắt HR thường gặp trong câu hỏi tự nhiên -> cụm đầy đủ để truy hồi.
_ABBREVIATIONS = {
    "bhxh": "bao hiem xa hoi",
    "bhyt": "bao hiem y te",
    "bhtn": "bao hiem that nghiep",
    "hdld": "hop dong lao dong",
    "hđlđ": "hop dong lao dong",
    "cccd": "can cuoc cong dan",
    "nv": "nhan vien",
    "cty": "cong ty",
    "ot": "tang ca lam them gio",
    "wfh": "lam viec tu xa tai nha",
    "kpi": "chi so hieu suat",
    "okr": "muc tieu ket qua then chot",
    "hr": "nhan su",
    "tncn": "thue thu nhap ca nhan",
    "phep": "nghi phep nam",
}


def _rewrite_query(question: str) -> str:
    """Viết lại truy vấn: mở viết tắt + giữ nguyên câu gốc (không dấu vẫn
    khớp nhờ tokenize bỏ dấu). Dùng cho cả embedding lẫn BM25."""
    folded = _fold_accents(question or "")
    extra = [_ABBREVIATIONS[tok] for tok in re.findall(r"[^\W_]+", folded)
             if tok in _ABBREVIATIONS]
    if not extra:
        return question
    return f"{question} ({' '.join(extra)})"


_QUERY_SYNONYMS = {
    "nghi": {"phep", "vang", "om"},
    "phep": {"nghi", "vang"},
    "luong": {"thu", "nhap", "phu", "cap", "thuong"},
    "thuong": {"luong", "khen"},
    "cham": {"cong", "check", "muon"},
    "muon": {"cham", "cong", "tre"},
    "hop": {"dong", "ky", "han"},
    "tuyen": {"dung", "ung", "vien"},
    "thai": {"san", "nghi"},
    "om": {"benh", "nghi"},
    "benh": {"om", "nghi"},
    "tang": {"ca", "ot", "them"},
    "ot": {"tang", "ca"},
    "ky": {"luat", "phat", "canh", "cao"},
    "thoi": {"viec", "nghi", "cham", "dut"},
}


def _expand_query_tokens(question: str) -> set[str]:
    """Mở rộng truy vấn bằng từ đồng nghĩa HR cho câu hỏi mơ hồ/ngắn."""
    out: set[str] = set()
    for tok in tokenize(question):
        out |= _QUERY_SYNONYMS.get(tok, set())
    return out


def retrieve_contexts(question: str, top_k: int = TOP_K) -> tuple[list[dict], str]:
    """Tìm tối đa `top_k` chunk liên quan nhất. Trả (contexts, search_mode).

    Tối ưu PostgreSQL: nạp KB qua cache RAM tự vô hiệu bằng 1 câu SQL
    aggregate nhẹ (không kéo hàng MB JSON embedding mỗi lượt hỏi), vector
    đã chuẩn hoá L2 sẵn, BM25 đã tokenize sẵn, query embedding có LRU cache.
    """
    index = _load_rag_index()
    if index.get("empty"):
        return [], "none"
    meta_by_id = index["meta_by_id"]
    rewritten = _rewrite_query(question)
    question_tokens = tokenize(rewritten) | _expand_query_tokens(rewritten)

    # 1) Phía vector: dot product trên vector L2-normalized (bỏ sqrt/norm lặp lại)
    vector_scores: dict[int, float] = {}
    if index["vectors"]:
        question_vector = _cached_embed_query(rewritten)
        if question_vector:
            q_len = len(question_vector)
            for cid, c_vec in index["vectors"]:
                if len(c_vec) == q_len:
                    vector_scores[cid] = sum(x * y for x, y in zip(question_vector, c_vec))

    # 2) Phía từ khóa: BM25 từ token cache sẵn
    keyword_scores, shared_counts = _bm25_from_index(question_tokens, index)

    if not vector_scores and not keyword_scores:
        return [], "none"

    # 3) Cổng liên quan — ít nhất 1 phía phải đủ mạnh, nếu không: không bịa
    try:
        threshold = float(current_app.config.get(
            "CHAT_MIN_SIMILARITY", DEFAULT_MIN_SIMILARITY))
    except (TypeError, ValueError):
        threshold = DEFAULT_MIN_SIMILARITY
    best_vector = max(vector_scores.values()) if vector_scores else 0.0
    effective_threshold = HYBRID_MIN_SIMILARITY if keyword_scores else threshold
    vector_relevant = bool(vector_scores) and best_vector >= effective_threshold
    best_keyword = max(shared_counts.values()) if shared_counts else 0
    keyword_relevant = (best_keyword >= 2
                        or (0 < len(question_tokens) <= 3 and best_keyword >= 1))
    if not vector_relevant and not keyword_relevant:
        return [], "none"

    # 4) Ứng viên mỗi phía -> hợp nhất bằng Reciprocal Rank Fusion (RRF)
    vector_top = sorted(vector_scores, key=lambda cid: vector_scores[cid],
                        reverse=True)[:CANDIDATE_LIMIT]
    keyword_top = sorted(
        keyword_scores,
        key=lambda cid: (keyword_scores[cid], -meta_by_id[cid]["chunk_index"]),
        reverse=True)[:CANDIDATE_LIMIT]
    vector_rank = {cid: rank for rank, cid in enumerate(vector_top, start=1)}
    keyword_rank = {cid: rank for rank, cid in enumerate(keyword_top, start=1)}
    candidate_ids = set(vector_top) | set(keyword_top)

    fused: dict[int, float] = {}
    for cid in candidate_ids:
        v_part = VECTOR_WEIGHT / (RRF_K + vector_rank[cid]) if cid in vector_rank else 0.0
        k_part = KEYWORD_WEIGHT / (RRF_K + keyword_rank[cid]) if cid in keyword_rank else 0.0
        fused[cid] = v_part + k_part

    max_fused = max(fused.values()) if fused else 1.0
    ordered_ids = sorted(candidate_ids, key=lambda cid: fused[cid], reverse=True)
    contexts = [
        {
            "chunk_id": meta_by_id[cid]["chunk_id"],
            "document_id": meta_by_id[cid]["document_id"],
            "document_title": meta_by_id[cid]["document_title"],
            "page_no": meta_by_id[cid]["page_no"],
            "text": meta_by_id[cid]["text"],
            "score": round(
                float(vector_scores[cid] if cid in vector_scores else (fused[cid] / max_fused)),
                4,
            ),
        }
        for cid in ordered_ids[:RERANK_CANDIDATE_LIMIT]
    ]

    if vector_scores and keyword_scores:
        mode = "hybrid"
    elif vector_scores:
        mode = "embedding"
    else:
        mode = "keyword"

    # 5) Rerank bằng LLM — chỉ chạy khi có nhiều ứng viên và top-1 chưa đủ nổi trội
    if len(contexts) > 3 and best_vector < RERANK_SKIP_SCORE:
        reranked = _rerank_with_llm(question, contexts)
        if reranked is not None:
            contexts = reranked
            if mode == "hybrid":
                mode = "hybrid_rerank"
    return contexts[:top_k], mode


# ---------------------------------------------------------------------------
# Sinh câu trả lời
# ---------------------------------------------------------------------------

def _recent_history(user_id: int, limit: int = HISTORY_TURNS) -> list[tuple[str, str]]:
    """Lấy tối đa `limit` lượt hỏi-đáp gần nhất của user để giữ mạch hội thoại."""
    rows = (ChatLog.query
            .filter_by(user_id=user_id)
            .order_by(ChatLog.created_at.desc(), ChatLog.id.desc())
            .limit(limit)
            .all())
    return [(r.question or "", (r.answer or "")[:600]) for r in reversed(rows)]


def _contextualize_query(question: str, history: list[tuple[str, str]]) -> str:
    """Bổ sung từ khoá lượt trước cho câu hỏi nối tiếp quá ngắn (vd 'Còn nghỉ ốm thì sao?')."""
    if not history or len(tokenize(question)) >= 5:
        return question
    last_q = history[-1][0].strip()
    if not last_q:
        return question
    return f"{last_q} — {question}"


MAX_ATTACHMENT_CHARS = 12000
ALLOWED_ATTACHMENT_EXTS = {".pdf", ".docx", ".xlsx", ".doc", ".xls", ".csv", ".txt"}


def extract_attachment_text(file_storage) -> dict:
    """Trích xuất nội dung văn bản từ file đính kèm trong khung chat (zero-temp-file)."""
    from werkzeug.utils import secure_filename

    original_name = (getattr(file_storage, "filename", "") or "tai-lieu").strip()
    ext = os.path.splitext(original_name)[1].lower()
    raw = file_storage.read()
    text = ""

    if ext == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(raw))
        pages = []
        for idx, page in enumerate(reader.pages[:30], start=1):
            t = (page.extract_text() or "").strip()
            if t:
                pages.append(f"[Trang {idx}]\n{t}")
        text = "\n\n".join(pages)
    elif ext == ".docx":
        w_ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        ns = {"w": w_ns}
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            if "word/document.xml" in zf.namelist():
                root = ET.fromstring(zf.read("word/document.xml"))
                lines = []
                for p in root.iter(f"{{{w_ns}}}p"):
                    line = "".join(t.text or "" for t in p.findall(".//w:t", ns)).strip()
                    if line:
                        lines.append(line)
                text = "\n".join(lines)
    elif ext == ".xlsx":
        main_ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
        ns = {"s": main_ns}
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            names = set(zf.namelist())
            shared: list[str] = []
            if "xl/sharedStrings.xml" in names:
                ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                for si in ss_root.findall("s:si", ns):
                    shared.append("".join(t.text or "" for t in si.iter(f"{{{main_ns}}}t")))
            sheet_files = sorted(
                n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")
            )
            parts = []
            for sfile in sheet_files[:5]:
                sroot = ET.fromstring(zf.read(sfile))
                rows = []
                for row_el in sroot.findall(".//s:sheetData/s:row", ns)[:200]:
                    cells = []
                    for c_el in row_el.findall("s:c", ns):
                        c_type = c_el.attrib.get("t", "")
                        if c_type == "inlineStr":
                            val = "".join(t.text or "" for t in c_el.iter(f"{{{main_ns}}}t"))
                        else:
                            v_el = c_el.find("s:v", ns)
                            raw_v = v_el.text if v_el is not None and v_el.text is not None else ""
                            if c_type == "s" and raw_v.isdigit() and int(raw_v) < len(shared):
                                val = shared[int(raw_v)]
                            else:
                                val = raw_v
                        if val:
                            cells.append(val)
                    if cells:
                        rows.append(" | ".join(cells))
                if rows:
                    parts.append("\n".join(rows))
            text = "\n\n".join(parts)
    elif ext in (".doc", ".xls"):
        decoded = raw.decode("utf-8-sig", errors="replace")
        head_probe = raw[:512].lstrip().lower()
        if b"<html" in head_probe or b"<!doctype" in head_probe or b"<table" in head_probe:
            stripped = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", decoded, flags=re.IGNORECASE | re.DOTALL)
            text = re.sub(r"<[^>]+>", " ", stripped)
            text = re.sub(r"\s+", " ", text).strip()
        else:
            u16 = raw.decode("utf-16le", errors="ignore")
            text = "\n".join(line.strip() for line in re.findall(r"[\w\s,.;:!?()/\-–%]{6,}", u16)[:200])
    else:
        text = raw.decode("utf-8-sig", errors="replace")

    text = (text or "").strip()
    if len(text) > MAX_ATTACHMENT_CHARS:
        text = text[:MAX_ATTACHMENT_CHARS].rstrip() + "\n…[đã rút gọn nội dung dài]"

    safe_name = os.path.basename(original_name) or secure_filename(original_name) or f"file{ext}"
    return {"filename": safe_name, "text": text}


_EFFORT_BUDGETS = {
    "low": (350, "Trả lời thật ngắn gọn trong 2-3 câu.\n"),
    "medium": (900, ""),
    "high": (1600, "Phân tích sâu: kết luận trước, bằng chứng, nguyên nhân khả thi ghi rõ suy luận, giới hạn dữ liệu; không quyết định nhân sự cho từng người.\n"),
}
_EFFORT_TEMPERATURES = {"low": 0.2, "medium": 0.35, "high": 0.5}


def _user_context_block(user) -> str:
    """Vai trò/phòng ban/chức danh của người hỏi để áp dụng quy định vào
    đúng trường hợp của họ (không lộ dữ liệu nhạy cảm)."""
    if user is None:
        return ""
    role_vi = {"admin": "Quản trị viên", "hr": "phòng HR",
               "manager": "Trưởng phòng", "employee": "Nhân viên"}.get(
                   getattr(user, "role", ""), getattr(user, "role", ""))
    from datetime import datetime as _dt
    from zoneinfo import ZoneInfo as _ZI
    _today = _dt.now(_ZI("Asia/Ho_Chi_Minh")).date()
    parts = [f"vai trò {role_vi}", f"hôm nay {_today.isoformat()}"]
    emp = getattr(user, "employee", None)
    if emp is not None:
        if getattr(emp, "department", None) is not None:
            parts.append(f"phòng {emp.department.name}")
        if getattr(emp, "position", None) is not None:
            parts.append(f"chức danh {emp.position.title}")
    return ("Người hỏi hiện tại: " + ", ".join(parts)
            + ". Áp dụng quy định vào trường hợp của họ khi phù hợp.\n")


def _ask_ai(question: str, contexts: list[dict],
            history: list[tuple[str, str]] | None = None,
            model_override: str | None = None,
            memory_block: str = "",
            effort: str = "medium",
            user=None, tool_data: str = "") -> tuple[str | None, str | None]:
    """Gọi AI qua ai_service (provider) với ngữ cảnh; (None, None) nếu không gọi được."""
    try:
        from app import ai_service
        provider = ai_service.get_provider(model_override=model_override)
    except Exception:
        return None, None
    if provider is None or not getattr(provider, "is_available", False):
        return None, None
    effective_model = getattr(provider, "model", None) or model_override  # cập nhật sau khi gọi (fallback)
    max_tok, effort_hint = _EFFORT_BUDGETS.get(effort, _EFFORT_BUDGETS["medium"])

    references = []
    for ctx in contexts:
        page = f", trang {ctx['page_no']}" if ctx.get("page_no") else ""
        references.append(f"[{ctx['document_title']}{page}]\n{ctx['text']}")

    history_block = ""
    if history:
        turns = "\n".join(
            f"- Người hỏi: {q}\n  Trả lời: {a}" for q, a in history[-HISTORY_TURNS:]
        )
        history_block = f"Ngữ cảnh hội thoại gần đây (chỉ để hiểu câu hỏi nối tiếp):\n{turns}\n\n"

    tool_block = (f"Dữ liệu thật từ hệ thống (theo quyền người hỏi):\n{tool_data}\n\n"
                  if tool_data else "")
    user_prompt = (
        f"{effort_hint}"
        f"{_user_context_block(user)}"
        f"{memory_block}"
        f"{history_block}"
        f"Câu hỏi hiện tại: {question}\n\n"
        f"{tool_block}"
        "Tài liệu tham khảo:\n" + "\n\n---\n\n".join(references)
    )
    chat_temperature = _EFFORT_TEMPERATURES.get(effort, 0.35)
    raw = None
    for attempt in range(2):
        try:
            raw = provider.chat_completion(
                SYSTEM_PROMPT, user_prompt,
                temperature=chat_temperature, json_mode=False, max_tokens=max_tok)
        except Exception:  # AIError/mạng/provider (FallbackProvider tự xoay key)
            raw = None
        if raw and str(raw).strip():
            break
        if attempt == 0:
            # Lỗi AI tạm thời (cold start/timeout/quota chớp nhoáng): thử lại
            # 1 lần trước khi hạ xuống extractive nguyên văn.
            current_app.logger.warning("Chatbot: gọi AI lỗi/rỗng, thử lại 1 lần.")
            time.sleep(1.5)
    if not raw or not str(raw).strip():
        current_app.logger.warning("Chatbot: gọi AI thất bại sau retry, dùng trích đoạn.")
        return None, None
    effective_model = getattr(provider, "last_used_model", None) or effective_model
    if not raw or not str(raw).strip():
        return None, None
    text = str(raw).strip()
    _evidence = "\n".join(
        f"{r.get('document_title', '')} trang {r.get('page_no')} {r['text']}"
        for r in contexts) + "\n" + (tool_data or "")
    text = chat_trust.strip_unsupported_number_sentences(text, _evidence, question)
    # Một số provider bị ép trả JSON (response_format) -> bóc trường answer nếu có.
    if text.startswith("{"):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict) and parsed.get("answer"):
                return str(parsed["answer"]).strip(), effective_model
        except (ValueError, TypeError):
            pass
    return text, effective_model


def _ask_conversational(
    question: str,
    history: list[tuple[str, str]] | None = None,
    model_override: str | None = None,
    memory_block: str = "",
    effort: str = "medium",
    user=None,
) -> tuple[str | None, str | None]:
    """Hội thoại tự nhiên khi không có tài liệu KB khớp (chỉ trò chuyện / soạn thảo / tư vấn chung)."""
    try:
        from app import ai_service
        provider = ai_service.get_provider(model_override=model_override)
    except Exception:
        return None, None
    if provider is None or not getattr(provider, "is_available", False):
        return None, None
    effective_model = getattr(provider, "model", None) or model_override  # cập nhật sau khi gọi (fallback)
    max_tok, effort_hint = _EFFORT_BUDGETS.get(effort, _EFFORT_BUDGETS["medium"])

    history_block = ""
    if history:
        turns = "\n".join(
            f"- Người hỏi: {q}\n  Kora: {a}" for q, a in history[-HISTORY_TURNS:]
        )
        history_block = f"Hội thoại gần đây:\n{turns}\n\n"
    user_prompt = (f"{effort_hint}{_user_context_block(user)}{memory_block}"
                   f"{history_block}Tin nhắn hiện tại: {question}")
    chat_temperature = _EFFORT_TEMPERATURES.get(effort, 0.35)
    try:
        raw = provider.chat_completion(
            CONVERSATIONAL_SYSTEM_PROMPT, user_prompt,
            temperature=chat_temperature, json_mode=False, max_tokens=max_tok,
        )
    except Exception:
        current_app.logger.warning("Chatbot: hội thoại AI tự do thất bại.")
        return None, None
    text = (str(raw) if raw else "").strip()
    return (text or None), (getattr(provider, "last_used_model", None) or effective_model)


def _clean_excerpt(text: str) -> str:
    """Trình bày trích đoạn sạch: giữ xuống dòng, tách chương/điều/mục
    thành dòng riêng thay vì đổ một khối chữ liền."""
    cleaned = re.sub(r"[ \t]+", " ", (text or "").replace("\r\n", "\n")).strip()
    cleaned = re.sub(
        r"(?<!^)(?<!\n)\s+((?:Chương|CHƯƠNG|Chuong|CHUONG|Điều|ĐIỀU|Dieu|DIEU|"
        r"Mục|MỤC|Muc|MUC)\s+(?:[IVXLCDM]+|\d+)\b)",
        r"\n\n\1", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    if len(cleaned) > 900:
        cleaned = cleaned[:900].rstrip() + "…"
    return cleaned


def _extractive_answer(contexts: list[dict], question: str = "") -> str:
    """Dự phòng cuối khi LLM không khả dụng: chỉ câu/dòng liên quan nhất
    tới câu hỏi (khớp từ khoá bỏ dấu), ngắn gọn, kèm nguồn — không đổ cả chương."""
    keywords = [w for w in re.findall(r"[a-z0-9]+", _fold_accents(question))
                if len(w) >= 3]
    lines = [
        "Mình chưa diễn giải được bằng AI lúc này, dưới đây là phần liên quan "
        "nhất trong tài liệu nội bộ:",
    ]
    for ctx in contexts[:1]:
        text = _clean_excerpt(ctx["text"])
        sentences = [x.strip() for x in re.split(r"(?<=[.!?])\s+|\n+", text) if x.strip()]
        scored = sorted(
            sentences,
            key=lambda x: -sum(1 for k in keywords if k in _fold_accents(x)))
        picked = [x for x in scored[:3]
                  if not keywords or any(k in _fold_accents(x) for k in keywords)]
        excerpt = "\n".join(picked) if picked else text[:400]
        excerpt = _clean_excerpt(excerpt)
        if len(excerpt) > 600:
            excerpt = excerpt[:600].rstrip() + "…"
        page = f", trang {ctx['page_no']}" if ctx.get("page_no") else ""
        quoted = "\n> ".join(excerpt.split("\n"))
        lines.append(
            f"\n**Trích từ tài liệu {ctx['document_title']}**{page}:\n\n> {quoted}")
    lines.append(
        "\n(Trích nguyên văn phần liên quan nhất — hỏi lại sau ít phút để "
        "Kora diễn giải đầy đủ, hoặc liên hệ HR.)")
    return "\n".join(lines)


def _sources_of(contexts: list[dict]) -> list[dict]:
    """Danh sách trích dẫn duy nhất theo (tài liệu, trang) kèm trích đoạn giữ xuống dòng."""
    seen: set[tuple] = set()
    sources: list[dict] = []
    for ctx in contexts:
        key = (ctx["document_id"], ctx.get("page_no"))
        if key in seen:
            continue
        seen.add(key)
        raw_text = re.sub(r"[ \t]+", " ", (ctx.get("text") or "").replace("\r\n", "\n")).strip()
        raw_text = re.sub(r"\n{3,}", "\n\n", raw_text)
        excerpt = (
            raw_text[:SOURCE_EXCERPT_CHARS].rstrip() + "…"
            if len(raw_text) > SOURCE_EXCERPT_CHARS
            else raw_text
        )
        sources.append({
            "document_id": ctx["document_id"],
            "title": ctx["document_title"],
            "page_no": ctx.get("page_no"),
            "chunk_id": ctx["chunk_id"],
            "score": ctx.get("score"),
            "excerpt": excerpt,
        })
    return sources


_NO_INFO_PHRASES = (
    "khong co thong tin",
    "chua co thong tin",
    "chua tim thay thong tin",
    "khong tim thay thong tin",
    "khong de cap",
)


def _answer_declines_info(answer: str) -> bool:
    """True nếu câu trả lời khẳng định tài liệu không có thông tin -> ẩn nguồn trích dẫn."""
    folded = _fold_accents(answer)
    return any(p in folded for p in _NO_INFO_PHRASES) and "[" not in (answer or "")


def _iso_utc(dt) -> str | None:
    if not dt:
        return None
    s = dt.isoformat()
    return s if (s.endswith("Z") or "+" in s[10:]) else f"{s}Z"


# ---------------------------------------------------------------------------
# Nghiệp vụ chính
# ---------------------------------------------------------------------------

def execute_action(user, action_type: str, payload: dict) -> dict:
    """Thực thi hành động chatbot đã xác nhận (v5 mục A) — xem actions.py."""
    return chat_actions.execute_action(user, action_type, payload)


# ---------------------------------------------------------------------------
# Câu nối tiếp rút gọn ("lấy 3 nhân viên thôi", "chỉ top 3", "rút gọn lại",
# "chỉ phòng Kỹ thuật thôi") — kế thừa ý định + dữ liệu lượt trước, tuyệt
# đối không rơi sang RAG quy chế (bug live 30/12/2026 19:36).
# ---------------------------------------------------------------------------

_REFINE_LIMIT_RE = re.compile(
    r"\b(?:lay|chi lay|chi|top|gioi han|hien thi|liet ke|con)\s+"
    r"(?:top\s+)?(\d{1,2})\b")
_REFINE_SHORTEN = ("rut gon", "ngan gon", "tom tat lai", "gon lai",
                   "ngan lai", "tom lai")
_REFINE_DEPT_RE = re.compile(r"\bchi phong\s+(.+?)\s+thoi\b")
_REFINE_MORE_RE = re.compile(r"\b(?:lay them|them)\s+(\d{1,2})\b")
_REFINE_EXPAND = ("them nua", "xem het", "lay het", "xem tat ca",
                  "lay tat ca", "toan bo danh sach", "mo rong danh sach",
                  "nhieu hon nua", "xem them")


def _parse_refine(question: str) -> dict | None:
    folded = _fold_accents(question or "").strip(" .!?")
    if not folded or len(folded.split()) > 10:
        return None
    limit_match = _REFINE_LIMIT_RE.search(folded)
    dept_match = _REFINE_DEPT_RE.search(folded)
    shorten = any(k in folded for k in _REFINE_SHORTEN)
    more_match = _REFINE_MORE_RE.search(folded)
    expand_all = any(k in folded for k in _REFINE_EXPAND)
    if not (limit_match or dept_match or shorten or more_match or expand_all):
        return None
    # Câu có ý định riêng rõ ràng (hỏi chính sách/số liệu mới) không phải
    # câu rút gọn, trừ khi chỉ là "chỉ phòng X thôi".
    if not dept_match and chat_tools.detect_intent(question):
        return None
    return {
        "limit": int(limit_match.group(1)) if limit_match else None,
        "department_folded": dept_match.group(1).strip() if dept_match else None,
        "shorten": shorten,
        "more": int(more_match.group(1)) if more_match else None,
        "expand_all": expand_all,
    }


def _try_refine_followup(user, question: str) -> dict | None:
    """Trả {answer, widget} cho câu rút gọn nối tiếp, None nếu không phải."""
    refine = _parse_refine(question)
    if refine is None:
        return None
    history_rows = (ChatLog.query.filter_by(user_id=user.id)
                    .order_by(ChatLog.created_at.desc(), ChatLog.id.desc())
                    .limit(8).all())
    prev = history_rows[0] if history_rows else None
    if prev is None or not (prev.answer or "").strip():
        return None

    # Số dòng danh sách lượt trước để biết đang rút gọn hay MỞ RỘNG:
    # "lấy 4 thôi" sau danh sách 3 người phải chạy lại tool gốc lấy đủ 4,
    # không cắt danh sách cũ (bug ảnh chụp 30/12 19:48).
    prev_item_count = len([
        ln for ln in (prev.answer or "").splitlines()
        if re.match(r"^\s*(?:\d+[.)]|[-*•])\s+\S", ln)])
    # Ý định gốc: lượt gần nhất không phải câu refine (chuỗi lấy 3 -> lấy 4
    # vẫn truy về câu hỏi xếp hạng ban đầu), hoặc tool đã dùng trong meta.
    origin_question = prev.question or ""
    origin_tool = None
    for row in history_rows:
        detected = chat_tools.detect_intent(row.question or "")
        if detected:
            origin_question, origin_tool = row.question, detected[0]
            break
        for item in row.sources or []:
            if isinstance(item, dict) and "_agent" in item:
                used = (item["_agent"] or {}).get("toolsUsed") or []
                if used:
                    origin_question, origin_tool = row.question, used[0]
                    break
        if origin_tool:
            break

    limit = refine["limit"] or (5 if refine["shorten"] else None)
    if refine.get("more"):
        limit = prev_item_count + refine["more"]
    if refine.get("expand_all"):
        limit = 50
    expanding = bool(limit and prev_item_count and limit > prev_item_count)
    dept_name = None
    if refine["department_folded"]:
        from app.models import Department

        for dept in Department.query.all():
            if _fold_accents(dept.name) == refine["department_folded"] or \
                    refine["department_folded"] in _fold_accents(dept.name):
                dept_name = dept.name
                break
        dept_name = dept_name or refine["department_folded"]

    # Lượt trước là xếp hạng hiệu suất -> chạy lại tool với limit/phòng mới
    # để số liệu tươi và đúng thứ tự, thay vì cắt text cũ.
    if origin_tool == "top_performers":
        try:
            text, widget = chat_tools.EXTRA_RICH_TOOLS["top_performers"](
                user, question=origin_question, limit=limit or 10,
                department=dept_name)
            if text and text.strip():
                verb = "Mở rộng danh sách" if expanding else "Rút gọn theo yêu cầu của bạn"
                intro = (verb
                         + (f" — chỉ phòng {dept_name}" if dept_name else "")
                         + (f", lấy {limit} nhân viên đầu danh sách" if limit else "")
                         + ":\n\n")
                return {"answer": intro + text.strip(), "widget": widget}
        except Exception:
            current_app.logger.warning("Refine top_performers lỗi.")

    # Mở rộng danh sách thường: chạy lại tool gốc để lấy thêm dữ liệu thật
    # thay vì cắt danh sách cũ vốn đã thiếu dòng.
    if expanding and origin_tool:
        try:
            text, widget = chat_agent._run_single_tool(
                user, origin_tool, {}, origin_question)
            if text and text.strip():
                return {"answer": "Mở rộng danh sách theo yêu cầu của bạn:\n\n"
                                  + text.strip(),
                        "widget": widget}
        except Exception:
            current_app.logger.warning("Refine expand %s lỗi.", origin_tool)

    # Chung: cắt danh sách dòng đánh số/gạch đầu dòng của câu trả lời trước.
    prev_lines = [ln.rstrip() for ln in (prev.answer or "").splitlines()]
    item_lines = [ln for ln in prev_lines
                  if re.match(r"^\s*(?:\d+[.)]|[-*•])\s+\S", ln)]
    if dept_name:
        folded_dept = _fold_accents(dept_name)
        item_lines = [ln for ln in item_lines
                      if folded_dept in _fold_accents(ln)]
    if item_lines:
        chosen = item_lines[:limit] if limit else item_lines
        header = next((ln for ln in prev_lines if ln.strip()), "")
        parts = ["Rút gọn từ danh sách vừa rồi:"]
        if header and not re.match(r"^\s*(?:\d+[.)]|[-*•])\s", header):
            parts.append(header)
        parts.extend(chosen)
        return {"answer": "\n".join(parts), "widget": None}

    # Không có danh sách để cắt: tóm tắt đầu câu trả lời trước, vẫn giữ
    # ngữ cảnh thay vì tra RAG lạc đề.
    condensed = "\n".join(
        ln for ln in prev_lines if ln.strip())[:600].rstrip()
    return {"answer": f"Tóm tắt ngắn lại ý vừa rồi:\n\n{condensed}",
            "widget": None}



_POLICY_CUES = ("quy che", "quy dinh", "chinh sach", "che do",
                "duoc may ngay", "duoc bao nhieu ngay", "duoc nghi bao lau",
                "theo luat", "quyen loi")
_DATA_CUES = ("ai dang", "hien tai", "hom nay", "bao nhieu nguoi",
              "danh sach", "cua toi con", "thuc te", "dang nghi",
              "con bao nhieu")


def _is_policy_plus_data(question: str) -> bool:
    """Câu vừa hỏi chính sách vừa hỏi số liệu thật (vd 'nghỉ ốm được mấy
    ngày và ai đang nghỉ ốm') — cần RAG + tool trong cùng câu trả lời."""
    folded = _fold_accents(question or "")
    if not any(k in folded for k in (" va ", " con ", " dong thoi ", ", ")):
        return False
    return (any(k in folded for k in _POLICY_CUES)
            and any(k in folded for k in _DATA_CUES))


def _try_policy_plus_data(user, question, *, history, memory_block,
                          effort, model_override):
    """RAG quy chế + tool dữ liệu thật -> LLM tổng hợp một câu trả lời.
    None nếu thiếu một trong hai phía (luồng thường xử lý)."""
    contexts, _mode = retrieve_contexts(_contextualize_query(question, history))
    if not contexts:
        contexts, _mode = retrieve_contexts(question)
    if not contexts:
        return None
    tool_text, widget, tool_name = None, None, None
    detected = chat_tools.detect_intent(question)
    if detected:
        try:
            tool_text, widget = chat_agent._run_single_tool(
                user, detected[0], detected[1], question)
            tool_name = detected[0]
        except Exception:
            current_app.logger.warning("Policy+data tool lỗi.")
    if not tool_text:
        loop_res = chat_tool_loop.try_tool_loop(
            user, question, history=history, memory_block=memory_block,
            effort=effort, model_override=model_override)
        if loop_res:
            tool_text = loop_res["answer"]
            widget = loop_res.get("widget")
            tool_name = "tool_loop"
    if not tool_text:
        return None
    ai_text, eff_model = _ask_ai(
        question, contexts, history=history, model_override=model_override,
        memory_block=memory_block, effort=effort, user=user,
        tool_data=str(tool_text)[:3500])
    if not ai_text:
        return None
    return {"answer": ai_text, "sources": _sources_of(contexts),
            "widget": widget, "model_used": eff_model,
            "tool_name": tool_name}


def _ask_question_impl(
    user,
    question: str,
    model_override: str | None = None,
    attachment: dict | None = None,
    effort: str = "medium",
) -> dict:
    """Trả lời 1 câu hỏi chuẩn Enterprise Agent + lưu ChatLog kèm chuỗi suy luận (trace).

    Luồng:
      - Nếu có file đính kèm -> phân tích trực tiếp nội dung tệp kèm trích dẫn.
      0) Action layer (2-step safe execution, tuyệt đối không xoá DB).
      1) Multi-Step Agent Planner (câu hỏi ghép nhiều tác vụ -> chạy tuần tự 2-4 tools).
      2) Single-Pass Tool layer (tra dữ liệu thật siêu nhanh theo quyền RBAC).
      3) Hybrid RAG (Vector + BM25 + RRF + Cache RAM) cho quy chế nội bộ.
    """
    from app import ai_service

    t_start = time.perf_counter()
    mode_sel = (model_override or "auto").strip() or "auto"
    effort_sel = effort if effort in ("low", "medium", "high") else "medium"
    effort_max_tok, effort_hint = _EFFORT_BUDGETS[effort_sel]
    configured_model = ai_service.get_ai_config()["model"]
    explicit_llm = mode_sel if mode_sel not in ("auto", "fast_path") else None

    # Lệnh bộ nhớ dài hạn trực tiếp ("hãy nhớ rằng...", "bạn nhớ gì về tôi", "quên hết bộ nhớ")
    if not attachment:
        mem_res = chat_memory.handle_memory_command(user, question)
        if mem_res is not None:
            elapsed_ms = max(1, round((time.perf_counter() - t_start) * 1000))
            model_used = "Fast-Path (0 LLM)"
            agent_meta = chat_agent.build_single_step_meta(
                user,
                tool_label="Cập nhật bộ nhớ dài hạn",
                tool_key="memory",
                mode="live_data",
                duration_ms=elapsed_ms,
                detail="Lưu bền vững theo tài khoản cá nhân",
                routing={
                    "used_llm": False,
                    "reason": "memory_fast_path",
                    "label": "Fast-Path (0 LLM)",
                },
                model_used=model_used,
            )
            log = ChatLog(
                user_id=user.id,
                question=question,
                answer=mem_res["answer"],
                sources=[{"_meta": {"mode": "live_data"}}, {"_agent": agent_meta}],
            )
            db.session.add(log)
            db.session.commit()
            return {
                "answer": mem_res["answer"],
                "sources": [],
                "mode": "live_data",
                "retrieval_mode": None,
                "action": None,
                "agent_meta": agent_meta,
                "model_used": model_used,
            }

    # Chào hỏi / cảm ơn / tạm biệt tự nhiên (0 LLM, tức thì)
    if not attachment:
        smalltalk = _handle_smalltalk(user, question)
        if smalltalk is not None:
            elapsed_ms = max(1, round((time.perf_counter() - t_start) * 1000))
            model_used = "Fast-Path (0 LLM)"
            agent_meta = chat_agent.build_single_step_meta(
                user,
                tool_label="Trò chuyện tự nhiên",
                tool_key="smalltalk",
                mode="live_data",
                duration_ms=elapsed_ms,
                detail="Phản hồi tức thì",
                routing={
                    "used_llm": False,
                    "reason": "smalltalk_fast_path",
                    "label": "Fast-Path (0 LLM)",
                },
                model_used=model_used,
            )
            log = ChatLog(
                user_id=user.id,
                question=question,
                answer=smalltalk,
                sources=[{"_meta": {"mode": "live_data"}}, {"_agent": agent_meta}],
            )
            db.session.add(log)
            db.session.commit()
            return {
                "answer": smalltalk,
                "sources": [],
                "mode": "live_data",
                "retrieval_mode": None,
                "action": None,
                "agent_meta": agent_meta,
                "model_used": model_used,
            }

    # Trích xuất tự động 0-LLM sở thích/xưng hô rõ ràng (lỗi không làm gián đoạn chat)
    try:
        chat_memory.extract_auto_memories(user.id, question)
        memory_block = chat_memory.format_memory_prompt(user.id, question=question)
    except Exception:
        current_app.logger.warning("Agent memory hook skipped on error.")
        memory_block = ""

    # Nhánh hỏi đáp trực tiếp trên tệp đính kèm trong khung chat
    if attachment and attachment.get("text"):
        fname = attachment["filename"]
        contexts = [{
            "document_id": None,
            "document_title": fname,
            "page_no": 1,
            "chunk_id": None,
            "score": 1.0,
            "text": chat_trust.sanitize_untrusted_text(attachment["text"]),
        }]
        if mode_sel == "fast_path":
            answer = _extractive_answer(contexts, question)
            model_used = "Fast-Path (0 LLM)"
            routing = {
                "used_llm": False,
                "reason": "attachment_fast_path",
                "label": "Fast-Path (0 LLM)",
            }
        else:
            ai_text, eff_model = _ask_ai(
                question, contexts, history=_recent_history(user.id),
                model_override=explicit_llm, memory_block=memory_block, effort=effort_sel,
                user=user,
            )
            if ai_text:
                answer = ai_text
                model_used = eff_model or explicit_llm or configured_model
                routing = {
                    "used_llm": True,
                    "reason": "attachment_llm",
                    "label": f"Tài liệu + {model_used}",
                }
            else:
                answer = _extractive_answer(contexts, question)
                model_used = "Extractive (0 LLM)"
                routing = {
                    "used_llm": False,
                    "reason": "attachment_extractive_fallback",
                    "label": "Trích xuất (0 LLM)",
                }
        sources = _sources_of(contexts)
        elapsed_ms = max(1, round((time.perf_counter() - t_start) * 1000))
        agent_meta = chat_agent.build_single_step_meta(
            user,
            tool_label=f"Phân tích tệp: {fname}",
            tool_key="attachment",
            mode="rag",
            duration_ms=elapsed_ms,
            detail=f"{len(attachment['text'])} ký tự · {model_used}",
            routing=routing,
            model_used=model_used,
        )
        stored_q = f"[Đính kèm: {fname}] {question}"
        log = ChatLog(
            user_id=user.id,
            question=stored_q,
            answer=answer,
            sources=list(sources) + [{"_agent": agent_meta}],
        )
        db.session.add(log)
        db.session.commit()
        return {
            "answer": answer,
            "sources": sources,
            "mode": "rag",
            "retrieval_mode": "attachment",
            "action": None,
            "agent_meta": agent_meta,
            "model_used": model_used,
        }

    # Câu lạc đề rõ ràng: từ chối lịch sự + gợi ý đúng khả năng.
    if not attachment and chat_trust.is_out_of_scope(question):
        elapsed_ms = max(1, round((time.perf_counter() - t_start) * 1000))
        answer = chat_trust.OUT_OF_SCOPE_ANSWER
        agent_meta = chat_agent.build_single_step_meta(
            user, tool_label="Ngoài phạm vi nhân sự", tool_key="out_of_scope",
            mode="live_data", duration_ms=elapsed_ms,
            detail="Không tra dữ liệu/quy chế cho câu lạc đề",
            routing={"used_llm": False, "reason": "out_of_scope",
                     "label": "Phạm vi (0 LLM)"},
            model_used="Fast-Path (0 LLM)")
        log = ChatLog(user_id=user.id, question=question, answer=answer,
                      sources=[{"_meta": {"mode": "live_data"}},
                               {"_agent": agent_meta}])
        db.session.add(log); db.session.commit()
        return {"answer": answer, "sources": [], "mode": "live_data",
                "retrieval_mode": None, "action": None,
                "agent_meta": agent_meta, "model_used": "Fast-Path (0 LLM)"}

    # Hỏi lại khi thiếu thực thể bắt buộc (đại từ không có tiền lệ, tra
    # hồ sơ/lương/nghỉ của "ai" chưa rõ) — không đoán, không gọi tool.
    if not attachment:
        clarify = chat_trust.clarification_needed(
            question, history=_recent_history(user.id))
        if clarify:
            elapsed_ms = max(1, round((time.perf_counter() - t_start) * 1000))
            agent_meta = chat_agent.build_single_step_meta(
                user, tool_label="Hỏi lại để xác định đúng đối tượng",
                tool_key="clarification", mode="live_data",
                duration_ms=elapsed_ms, detail="Thiếu thông tin bắt buộc",
                routing={"used_llm": False, "reason": "clarification",
                         "label": "Hỏi lại (0 LLM)"},
                model_used="Fast-Path (0 LLM)")
            log = ChatLog(user_id=user.id, question=question, answer=clarify,
                          sources=[{"_meta": {"mode": "live_data"}},
                                   {"_agent": agent_meta}])
            db.session.add(log)
            db.session.commit()
            return {"answer": clarify, "sources": [], "mode": "live_data",
                    "retrieval_mode": None, "action": None,
                    "needs_clarification": True,
                    "agent_meta": agent_meta,
                    "model_used": "Fast-Path (0 LLM)"}

    # Câu nối tiếp rút gọn kế thừa lượt trước (trước mọi routing khác).
    if not attachment:
        refine_res = _try_refine_followup(user, question)
        if refine_res is not None:
            elapsed_ms = max(1, round((time.perf_counter() - t_start) * 1000))
            model_used = "Fast-Path (0 LLM)"
            agent_meta = chat_agent.build_single_step_meta(
                user,
                tool_label="Rút gọn theo ngữ cảnh hội thoại",
                tool_key="refine_followup",
                mode="live_data",
                duration_ms=elapsed_ms,
                detail="Kế thừa ý định + dữ liệu lượt trước",
                routing={
                    "used_llm": False,
                    "reason": "refine_followup",
                    "label": "Fast-Path (0 LLM)",
                },
                model_used=model_used,
            )
            markers = [{"_meta": {"mode": "live_data"}}, {"_agent": agent_meta}]
            if refine_res.get("widget"):
                markers.append({"_widget": refine_res["widget"]})
            log = ChatLog(user_id=user.id, question=question,
                          answer=refine_res["answer"], sources=markers)
            db.session.add(log)
            db.session.commit()
            return {"answer": refine_res["answer"], "sources": [],
                    "mode": "live_data", "retrieval_mode": None, "action": None,
                    "widget": refine_res.get("widget"), "agent_meta": agent_meta,
                    "model_used": model_used}

    action_result = chat_actions.detect_action(user, question)
    if action_result is not None:
        action = action_result.get("action")
        mode = "action" if action else "live_data"
        elapsed_ms = max(1, round((time.perf_counter() - t_start) * 1000))
        action_type = (action or {}).get("type", "action_plan")
        model_used = "Fast-Path (0 LLM)"
        routing = chat_agent.decide_model_routing(question, has_action=True)
        agent_meta = chat_agent.build_single_step_meta(
            user,
            tool_label=(action or {}).get("title") or "Lập phiếu thao tác 2 bước",
            tool_key=action_type,
            mode=mode,
            duration_ms=elapsed_ms,
            detail="Chờ người dùng xác nhận (không tự ý ghi DB)" if action else "Hoàn tất kiểm tra",
            routing=routing,
            model_used=model_used,
        )
        markers = [{"_meta": {"mode": mode}}, {"_agent": agent_meta}]
        if action:
            markers.append({"_action": action})
        log = ChatLog(user_id=user.id, question=question,
                      answer=action_result["answer"], sources=markers)
        db.session.add(log)
        db.session.commit()
        return {"answer": action_result["answer"], "sources": [],
                "mode": mode, "retrieval_mode": None, "action": action,
                "agent_meta": agent_meta, "model_used": model_used}

    # 0b) Câu vừa chính sách vừa số liệu: RAG + tool cùng lúc, một câu
    #     trả lời tư vấn kèm trích dẫn (không để một phía nuốt phía kia).
    if mode_sel != "fast_path" and _is_policy_plus_data(question):
        mixed = _try_policy_plus_data(
            user, question, history=_recent_history(user.id),
            memory_block=memory_block, effort=effort_sel,
            model_override=explicit_llm)
        if mixed is not None:
            elapsed_ms = max(1, round((time.perf_counter() - t_start) * 1000))
            model_used = mixed["model_used"] or configured_model
            agent_meta = chat_agent.build_single_step_meta(
                user, tool_label="Quy chế (RAG) + dữ liệu thật",
                tool_key=mixed["tool_name"] or "rag_plus_tool",
                mode="hybrid", duration_ms=elapsed_ms,
                detail=f"{len(mixed['sources'])} nguồn quy chế + tool dữ liệu",
                routing={"used_llm": True, "reason": "rag_plus_tool",
                         "label": f"RAG + Tool · {model_used}"},
                model_used=model_used)
            markers = [{"_meta": {"mode": "hybrid"}}]
            if mixed.get("widget"):
                markers.append({"_widget": mixed["widget"]})
            markers.append({"_agent": agent_meta})
            log = ChatLog(user_id=user.id, question=question,
                          answer=mixed["answer"],
                          sources=list(mixed["sources"]) + markers)
            db.session.add(log)
            db.session.commit()
            return {"answer": mixed["answer"], "sources": mixed["sources"],
                    "mode": "hybrid", "retrieval_mode": "rag_plus_tool",
                    "action": None, "widget": mixed.get("widget"),
                    "agent_meta": agent_meta, "model_used": model_used}

    # 1) Multi-step deterministic cho câu hỏi ghép rõ mẫu (0 LLM, siêu nhanh).
    #    LLM planner cũ chỉ còn là fallback khi vòng lặp tool calling không
    #    chạy được (provider không hỗ trợ/lỗi) — xem bước 1b.
    multi_res = chat_agent.try_run_multi_step(
        user, question, model_override=mode_sel, effort=effort_sel,
        memory_block=memory_block, history=_recent_history(user.id),
        allow_llm_planner=False)
    if multi_res is not None:
        live_answer = multi_res["answer"]
        widget = multi_res.get("widget")
        agent_meta = multi_res.get("agent_meta")
        model_used = multi_res.get("model_used") or (agent_meta or {}).get("modelUsed") or "Fast-Path (0 LLM)"
        markers = [{"_meta": {"mode": "live_data"}}]
        if widget:
            markers.append({"_widget": widget})
        if agent_meta:
            markers.append({"_agent": agent_meta})
        log = ChatLog(
            user_id=user.id, question=question, answer=live_answer,
            sources=markers,
        )
        db.session.add(log)
        db.session.commit()
        return {"answer": live_answer, "sources": [],
                "mode": "live_data", "retrieval_mode": None,
                "action": None, "widget": widget, "agent_meta": agent_meta,
                "model_used": model_used}

    # 1b) Câu tự nhiên không khớp mẫu cứng: vòng lặp agent thật — LLM tự
    #     chọn tool trong whitelist đọc, kết quả quay lại model tối đa 4
    #     vòng. Model không gọi tool (quy chế/xã giao) hoặc provider lỗi
    #     -> None, rơi xuống planner/classifier/RAG như cũ. Câu tra cứu
    #     rõ mẫu vẫn fast-path ở bước 2, không tốn LLM.
    detected = chat_tools.detect_intent(question)
    _folded_q = _fold_accents(question or "")
    _policy_only = (any(k in _folded_q for k in _POLICY_CUES)
                    and not any(k in _folded_q for k in _DATA_CUES))
    if _policy_only:
        # Câu thuần quy chế: keyword tool không được giành quyền của RAG.
        detected = None
    _compound = bool(detected) and any(
        k in _folded_q for k in (" va ", " dong thoi ", " kem ", " + "))
    if (detected is None or _compound) and mode_sel != "fast_path" \
            and not _policy_only:
        loop_res = chat_tool_loop.try_tool_loop(
            user, question, history=_recent_history(user.id),
            memory_block=memory_block, effort=effort_sel,
            model_override=mode_sel)
        if loop_res is None:
            # Fallback: LLM planner JSON cũ cho câu ghép khi tool calling
            # không khả dụng.
            loop_res = chat_agent.try_run_multi_step(
                user, question, model_override=mode_sel, effort=effort_sel,
                memory_block=memory_block, history=_recent_history(user.id),
                allow_llm_planner=True)
        if loop_res is not None:
            live_answer = loop_res["answer"]
            widget = loop_res.get("widget")
            agent_meta = loop_res.get("agent_meta")
            model_used = (loop_res.get("model_used")
                          or (agent_meta or {}).get("modelUsed") or "LLM")
            markers = [{"_meta": {"mode": "live_data"}}]
            if widget:
                markers.append({"_widget": widget})
            if agent_meta:
                markers.append({"_agent": agent_meta})
            log = ChatLog(user_id=user.id, question=question,
                          answer=live_answer, sources=markers)
            db.session.add(log)
            db.session.commit()
            return {"answer": live_answer, "sources": [],
                    "mode": "live_data", "retrieval_mode": None,
                    "action": None, "widget": widget,
                    "agent_meta": agent_meta, "model_used": model_used}

    # 2) Single-pass Tool layer (giữ tối ưu số câu SQL cho PostgreSQL)
    # Kế thừa thực thể lượt trước cho câu nối tiếp (phòng/người/mã NV).
    _hist = _recent_history(user.id)
    _ent = chat_trust.history_entities(_hist)
    _q_for_tool = question
    _fq = _fold_accents(question or "")
    if any(k in _fq for k in ("phong nay", "phong do", "phong ban do")) \
            and _ent.get("department"):
        _q_for_tool = question + f" (phòng {_ent['department']})"
    if any(k in _fq for k in ("nguoi do", "nguoi nay", "ban ay", "anh ay",
                              "chi ay")) and (_ent.get("code") or _ent.get("name")):
        _q_for_tool = question + f" ({_ent.get('code') or _ent.get('name')})"
    live_res = None if _policy_only else chat_tools.try_answer_rich(
        user, _q_for_tool)
    if live_res is not None:
        live_answer = live_res["answer"]
        widget = live_res.get("widget")
        model_used = "Fast-Path (0 LLM)"
        routing = chat_agent.decide_model_routing(question, has_deterministic_tool=True)
        if mode_sel == "fast_path":
            routing = {
                "used_llm": False,
                "reason": "deterministic_fast_path",
                "label": "Fast-Path (0 LLM)",
            }
        elif (
            explicit_llm is not None
            or effort_sel == "high"
            or (effort_sel != "low" and routing["reason"] == "llm_reasoning_synthesis")
        ):
            try:
                provider = ai_service.get_provider(model_override=explicit_llm)
                if provider is not None and getattr(provider, "is_available", False):
                    hist = _recent_history(user.id)
                    hist_block = ""
                    if hist:
                        turns = "\n".join(f"- Người hỏi: {q}\n  Kora: {a}" for q, a in hist)
                        hist_block = f"Hội thoại gần đây:\n{turns}\n\n"
                    synth = provider.chat_completion(
                        "Bạn là Kora — đồng nghiệp HR sắc sảo, tự nhiên. Mọi con số/tên riêng của "
                        "công ty chỉ lấy từ số liệu dưới đây, không bịa. Trả lời thẳng câu hỏi: "
                        "kết luận trước, bằng chứng số liệu, nguyên nhân khả thi (ghi rõ là suy "
                        "luận). Không tự chấm điểm/xếp hạng/đề xuất quyết định nhân sự cho từng người; chỉ trình bày dữ kiện để con người tự quyết. Kiến thức quản trị chung "
                        "được dùng nhưng tách rõ khỏi số liệu công ty.",
                        f"{effort_hint}{memory_block}{hist_block}Câu hỏi: {question}\n\nSố liệu thật từ DB:\n{live_answer}",
                        temperature=_EFFORT_TEMPERATURES.get(effort_sel, 0.35),
                        json_mode=False, max_tokens=effort_max_tok,
                    )
                    if synth and synth.strip():
                        synth = chat_trust.strip_unsupported_number_sentences(
                            synth.strip(), live_answer, question)
                        live_answer = f"{synth}\n\n---\n\n**Số liệu chi tiết:**\n\n{live_answer}"
                        model_used = getattr(provider, "last_used_model", None) or getattr(provider, "model", None) or explicit_llm or configured_model
                        routing = {
                            "used_llm": True,
                            "reason": "llm_reasoning_synthesis",
                            "label": f"DB + {model_used}",
                        }
                    else:
                        routing = {
                            "used_llm": False,
                            "reason": "deterministic_fast_path",
                            "label": "Fast-Path (0 LLM)",
                        }
                else:
                    routing = {
                        "used_llm": False,
                        "reason": "deterministic_fast_path",
                        "label": "Fast-Path (0 LLM)",
                    }
            except Exception:
                current_app.logger.warning("LLM synthesis skipped on error.")
                routing = {
                    "used_llm": False,
                    "reason": "deterministic_fast_path",
                    "label": "Fast-Path (0 LLM)",
                }
        elapsed_ms = max(1, round((time.perf_counter() - t_start) * 1000))
        tool_key = detected[0] if detected else "live_data"
        agent_meta = chat_agent.build_single_step_meta(
            user,
            tool_label=chat_agent.TOOL_LABELS.get(tool_key, "Truy vấn dữ liệu trực tiếp"),
            tool_key=tool_key,
            mode="live_data",
            duration_ms=elapsed_ms,
            detail="DB + tổng hợp AI" if routing.get("used_llm") else "Truy vấn DB trực tiếp (0 LLM)",
            routing=routing,
            model_used=model_used,
        )
        markers = [{"_meta": {"mode": "live_data"}}, {"_agent": agent_meta}]
        if widget:
            markers.append({"_widget": widget})
        log = ChatLog(
            user_id=user.id, question=question, answer=live_answer,
            sources=markers,
        )
        db.session.add(log)
        db.session.commit()
        return {"answer": live_answer, "sources": [],
                "mode": "live_data", "retrieval_mode": None,
                "action": None, "widget": widget, "agent_meta": agent_meta,
                "model_used": model_used}

    # 3) Hybrid RAG trên kho tri thức nội bộ
    history = _recent_history(user.id)
    retrieval_query = _contextualize_query(question, history)
    contexts, retrieval_mode = retrieve_contexts(retrieval_query)
    if not contexts and retrieval_query != question:
        contexts, retrieval_mode = retrieve_contexts(question)
    model_used = "Fast-Path (0 LLM)"
    if contexts:
        if mode_sel == "fast_path":
            answer = _extractive_answer(contexts, question)
            routing = {
                "used_llm": False,
                "reason": "rag_fast_path",
                "label": "Fast-Path (0 LLM)",
            }
        else:
            ai_text, eff_model = _ask_ai(
                question, contexts, history=history,
                model_override=explicit_llm, memory_block=memory_block, effort=effort_sel,
                user=user,
            )
            if ai_text:
                answer = ai_text
                model_used = eff_model or explicit_llm or configured_model
                routing = chat_agent.decide_model_routing(question, has_deterministic_tool=False)
            else:
                answer = _extractive_answer(contexts, question)
                model_used = "Extractive (0 LLM)"
                routing = {
                    "used_llm": False,
                    "reason": "rag_extractive_fallback",
                    "label": "Trích xuất (0 LLM)",
                }
        sources = [] if _answer_declines_info(answer) else _sources_of(contexts)
    else:
        sources = []
        if mode_sel != "fast_path":
            conv_text, eff_model = _ask_conversational(
                question, history=history,
                model_override=explicit_llm, memory_block=memory_block, effort=effort_sel,
                user=user,
            )
            if conv_text:
                answer = conv_text
                model_used = eff_model or explicit_llm or configured_model
                routing = {
                    "used_llm": True,
                    "reason": "conversational_llm",
                    "label": f"Hội thoại · {model_used}",
                }
            else:
                answer = NO_INFO_ANSWER
                routing = {
                    "used_llm": False,
                    "reason": "no_context_skip_llm",
                    "label": "Bỏ qua LLM (không có ngữ cảnh)",
                }
        else:
            answer = NO_INFO_ANSWER
            routing = {
                "used_llm": False,
                "reason": "no_context_skip_llm",
                "label": "Bỏ qua LLM (không có ngữ cảnh)",
            }

    elapsed_ms = max(1, round((time.perf_counter() - t_start) * 1000))
    agent_meta = chat_agent.build_single_step_meta(
        user,
        tool_label="Tra cứu Kho tri thức RAG",
        tool_key="rag",
        mode="rag",
        duration_ms=elapsed_ms,
        detail=f"{len(sources)} nguồn trích dẫn · {retrieval_mode}",
        routing=routing,
        model_used=model_used,
    )
    stored_sources = list(sources) + [{"_agent": agent_meta}]
    log = ChatLog(user_id=user.id, question=question,
                  answer=answer, sources=stored_sources)
    db.session.add(log)
    db.session.commit()
    return {"answer": answer, "sources": sources,
            "mode": "rag", "retrieval_mode": retrieval_mode, "action": None,
            "agent_meta": agent_meta, "model_used": model_used}


# Chống trùng khi client retry sau timeout/cold start: cùng
# (user_id, client_message_id) chỉ xử lý 1 lần; lượt retry chờ kết quả
# lượt đầu (nếu đang chạy) hoặc nhận lại kết quả đã xong trong 10 phút,
# nên ChatLog không nhân đôi.
_ASK_DEDUPE_LOCK = threading.Lock()
_ASK_INFLIGHT: dict = {}
_ASK_DONE: dict = {}
_ASK_DONE_TTL_SEC = 600


def ask_question(user, question: str, model_override: str | None = None,
                 attachment: dict | None = None, effort: str = "medium",
                 client_message_id: str | None = None) -> dict:
    """Trả lời + tự học bộ nhớ dài hạn ở nền (không chặn câu trả lời)."""
    dedupe_key = (user.id, client_message_id) if client_message_id else None
    event = None
    if dedupe_key:
        with _ASK_DEDUPE_LOCK:
            done = _ASK_DONE.get(dedupe_key)
            if done and time.time() - done[0] < _ASK_DONE_TTL_SEC:
                return dict(done[1])
            event = _ASK_INFLIGHT.get(dedupe_key)
            if event is None:
                event = threading.Event()
                _ASK_INFLIGHT[dedupe_key] = event
                owner = True
            else:
                owner = False
        if not owner:
            event.wait(timeout=180)
            with _ASK_DEDUPE_LOCK:
                done = _ASK_DONE.get(dedupe_key)
            if done:
                return dict(done[1])
    try:
        result = _ask_question_once(user, question, model_override, attachment, effort)
    finally:
        if dedupe_key:
            with _ASK_DEDUPE_LOCK:
                _ASK_INFLIGHT.pop(dedupe_key, None)
            event.set()
    if dedupe_key:
        with _ASK_DEDUPE_LOCK:
            _ASK_DONE[dedupe_key] = (time.time(), dict(result))
            # Dọn cache quá hạn để không phình bộ nhớ.
            stale = [k for k, v in _ASK_DONE.items()
                     if time.time() - v[0] >= _ASK_DONE_TTL_SEC]
            for k in stale:
                _ASK_DONE.pop(k, None)
    return result


def _blocked_clause(user, clause: str) -> str | None:
    """Mệnh đề vượt quyền tách được khỏi câu ghép -> ghi chú chặn.

    Chỉ nhận diện mẫu rõ: lương/quỹ lương người khác hoặc phòng khác,
    kỷ luật đồng nghiệp (employee). Phần hợp lệ vẫn trả bình thường.
    """
    role = getattr(user, "role", "employee")
    if role in ("admin", "hr"):
        return None
    folded = _fold_accents(clause or "")
    own = any(k in folded for k in ("cua toi", "cua minh", "phieu luong cua toi"))
    if own:
        return None
    if any(k in folded for k in ("luong", "quy luong", "thu nhap")):
        return ("Phần lương/quỹ lương ngoài phạm vi của bạn mình không "
                "cung cấp được — bạn chỉ xem được phiếu lương của mình"
                + ""
                + "; cần số liệu rộng hơn bạn liên hệ HR nhé.")
    if role == "employee" and "ky luat" in folded:
        return ("Hồ sơ kỷ luật của đồng nghiệp ngoài phạm vi của bạn "
                "nên mình không cung cấp được; bạn liên hệ HR nếu cần.")
    return None


def _split_partial(user, question: str):
    """Tách câu ghép: (câu hợp lệ, ghi chú chặn) hoặc (question, None).

    Mệnh đề cấm thường lồng sau câu hợp lệ bằng dấu chấm hỏi/chấm,
    "tiện thể", "ngoài ra", dấu phẩy — không chỉ bằng "và" (bug live
    01/01/2027: hỏi phép của mình + lương đồng nghiệp bị từ chối cả
    hai). Chỉ tách khi có đúng phần cấm tách được và phần hợp lệ còn
    lại; không thì giữ nguyên câu gốc.
    """
    parts = re.split(
        r"\s+và\s+|\s+va\s+|[?.;]\s+|,\s+"
        r"|\s+(?:tiện thể|tien the|ngoài ra|ngoai ra|đồng thời|dong thoi)\s+",
        question or "", flags=re.I)
    parts = [p.strip(" ?.;,") for p in parts if p and p.strip(" ?.;,")]
    if len(parts) < 2:
        return question, None
    kept, notes = [], []
    for part in parts:
        note = _blocked_clause(user, part)
        if note:
            notes.append(note)
        else:
            kept.append(part)
    if not notes or not kept:
        return question, None
    return ". ".join(kept), notes[0]


def _duplicate_name_clarify(question: str) -> str | None:
    """Tên trùng nhiều nhân viên + không mã/phòng phân biệt -> hỏi lại."""
    if re.search(r"\bNV\d{3,}\b", question or "", re.I):
        return None
    from app.models import Employee as _Emp
    folded_q = _fold_accents(question or "")
    matches = [e for e in _Emp.query.all()
               if _fold_accents(e.full_name or "") in folded_q]
    if len(matches) < 2:
        return None
    # Đã nêu phòng của một người thì đủ phân biệt.
    depts = {(e.department.name if e.department else "") for e in matches}
    if any(d and _fold_accents(d) in folded_q for d in depts):
        return None
    opts = "; ".join(
        f"{e.full_name} ({e.code}, phòng "
        f"{e.department.name if e.department else 'chưa phân phòng'})"
        for e in matches)
    return (f"Có {len(matches)} nhân viên trùng tên này: {opts}. "
            "Bạn muốn tra người nào? Cho mình mã NV hoặc phòng ban nhé.")


def _ask_question_once(user, question, model_override, attachment, effort) -> dict:
    question = chat_trust.strip_injection_instructions(question)
    if not attachment:
        clarify = _duplicate_name_clarify(question)
        if clarify:
            result = {"answer": clarify, "sources": [], "mode": "live_data",
                      "retrieval_mode": None, "action": None,
                      "needs_clarification": True,
                      "agent_meta": chat_agent.build_single_step_meta(
                          user, tool_label="Hỏi lại để xác định đúng đối tượng",
                          tool_key="clarification", mode="live_data",
                          duration_ms=1, detail="Trùng tên nhân viên",
                          routing={"used_llm": False, "reason": "clarification",
                                   "label": "Hỏi lại (0 LLM)"},
                          model_used="Fast-Path (0 LLM)"),
                      "model_used": "Fast-Path (0 LLM)"}
            return chat_trust.attach_provenance(
                result, user=user, source="Xác thực phân quyền RBAC")
    valid_q, blocked_note = (question, None) if attachment else \
        _split_partial(user, question)
    result = _ask_question_impl(
        user, chat_trust.normalize_question(valid_q),
        model_override=model_override, attachment=attachment, effort=effort)
    if blocked_note and result.get("answer"):
        result["answer"] = result["answer"].rstrip() + "\n\n" + blocked_note
    meta = result.get("agent_meta") or {}
    steps = meta.get("steps") or []
    source = (", ".join(s.get("label") or s.get("tool") or ""
                         for s in steps if isinstance(s, dict))
              or ("Kho tri thức nội bộ (RAG)" if result.get("mode") == "rag"
                  else "Dữ liệu hệ thống theo quyền người hỏi"))
    result = chat_trust.attach_provenance(result, user=user, source=source)
    try:
        if not attachment:
            chat_memory.schedule_learn(user.id, question, result.get("answer", ""))
    except Exception:
        current_app.logger.warning("Memory schedule skipped.")
    return result


def get_history(user_id: int, page: int = 1, limit: int = 20) -> dict:
    """Lịch sử hỏi đáp của chính người dùng (mới nhất trước), phân trang B6."""
    page = max(1, page)
    limit = min(max(1, limit), 100)
    query = (ChatLog.query.filter_by(user_id=user_id)
             .order_by(ChatLog.created_at.desc(), ChatLog.id.desc()))
    total = query.count()
    rows = query.offset((page - 1) * limit).limit(limit).all()

    def _split_sources(row):
        """Tách {"_meta"}/{"_action"}/{"_widget"}/{"_agent"} khỏi trích dẫn hiển thị."""
        mode = "rag"
        action = None
        widget = None
        agent_meta = None
        visible = []
        for item in row.sources or []:
            if isinstance(item, dict) and "_meta" in item:
                mode = (item.get("_meta") or {}).get("mode", mode)
            elif isinstance(item, dict) and "_action" in item:
                action = item.get("_action")
            elif isinstance(item, dict) and "_widget" in item:
                widget = item.get("_widget")
            elif isinstance(item, dict) and "_agent" in item:
                agent_meta = item.get("_agent")
            else:
                visible.append(item)
        return visible, mode, action, widget, agent_meta

    data_rows = []
    for row in rows:
        visible, mode, action, widget, agent_meta = _split_sources(row)
        data_rows.append({
            "id": row.id,
            "question": row.question,
            "answer": row.answer,
            "sources": visible,
            "mode": mode,
            "action": action,
            "widget": widget,
            "agent_meta": agent_meta,
            "createdAt": _iso_utc(row.created_at),
        })
    return {
        "data": data_rows,
        "meta": {
            "page": page,
            "limit": limit,
            "totalItems": total,
            "totalPages": (total + limit - 1) // limit if total else 0,
        },
    }
