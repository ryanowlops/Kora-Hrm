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

import json
import math
import re
import unicodedata
from collections import Counter

from flask import current_app
from sqlalchemy.orm import joinedload

from app.blueprints.chat import actions as chat_actions
from app.blueprints.chat import tools as chat_tools
from app.blueprints.kb import services as kb_services
from app.extensions import db
from app.models import ChatLog, KbChunk, KbDocument

TOP_K = 5
CANDIDATE_LIMIT = 20        # ứng viên tối đa mỗi phía (vector / từ khóa)
RERANK_CANDIDATE_LIMIT = 10 # chỉ gửi top ứng viên đã trộn RRF cho LLM rerank
VECTOR_WEIGHT = 0.65        # trọng số phía vector trong RRF
KEYWORD_WEIGHT = 0.35       # trọng số phía BM25 trong RRF
RRF_K = 60                  # hằng số Reciprocal Rank Fusion chuẩn
RERANK_EXCERPT_CHARS = 350  # độ dài trích đoạn tối đa gửi cho LLM rerank
SOURCE_EXCERPT_CHARS = 320  # độ dài trích đoạn trả về FE cho nguồn trích dẫn
HISTORY_TURNS = 3           # số lượt hội thoại gần nhất đưa vào ngữ cảnh RAG
DEFAULT_MIN_SIMILARITY = 0.56  # ngưỡng cosine khi chỉ có vector (chặn câu lạc đề)
HYBRID_MIN_SIMILARITY = 0.45   # ngưỡng cosine khi có kèm khớp từ khoá BM25
RERANK_SKIP_SCORE = 0.72       # bỏ qua LLM rerank khi top-1 đã rất rõ (giảm 2-4s)

NO_INFO_ANSWER = (
    "Mình chưa tìm thấy thông tin này trong tài liệu nội bộ. "
    "Bạn vui lòng liên hệ phòng Nhân sự (HR) để được hỗ trợ thêm nhé."
)

SYSTEM_PROMPT = (
    "Bạn là một đồng nghiệp phụ trách nhân sự (HR) thân thiện của công "
    "ty, đang trò chuyện trực tiếp với nhân viên qua khung chat nội bộ. "
    "Hãy trả lời như một con người thật: tự nhiên, gần gũi, dùng tiếng "
    "Việt đời thường, câu văn đa dạng; đi thẳng vào điều người hỏi cần "
    "biết trước rồi mới bổ sung chi tiết nếu cần. Có thể dùng đoạn ngắn "
    "hoặc gạch đầu dòng khi liệt kê, xưng hô lịch sự kiểu mình/bạn, "
    "tránh văn phong hành chính khô khan, tránh lặp một khuôn mẫu mở "
    "đầu/kết thúc máy móc và không xin lỗi dài dòng.\n"
    "Nguyên tắc bắt buộc về nội dung: chỉ dựa vào các đoạn tài liệu "
    "được cung cấp dưới đây, tuyệt đối không suy diễn hay bịa chính "
    "sách, con số không có trong tài liệu. Gắn trích dẫn nguồn dạng "
    "[Tên tài liệu, trang X] cho các ý chính (chỉ ghi số trang khi tài "
    "liệu có ghi trang). Nếu tài liệu không đủ để trả lời, cứ nói "
    "thẳng một cách thân thiện rằng mình chưa có thông tin này và gợi "
    "ý liên hệ phòng Nhân sự. Trả lời bằng văn bản thuần, không dùng "
    "định dạng JSON."
)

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


def _context_of(chunk: KbChunk, score: float) -> dict:
    document = chunk.document
    return {
        "chunk_id": chunk.id,
        "document_id": chunk.document_id,
        "document_title": document.title if document else "",
        "page_no": chunk.page_no,
        "text": chunk.chunk_text,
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
            "Chatbot: rerank bằng AI thất bại, giữ thứ tự điểm lai.", exc_info=True)
        return None
    order = _parse_rerank_order(raw, len(contexts))
    if not order:
        return None
    picked = [contexts[i] for i in order]
    picked_ids = {id(contexts[i]) for i in order}
    picked.extend(ctx for ctx in contexts if id(ctx) not in picked_ids)
    return picked


def retrieve_contexts(question: str, top_k: int = TOP_K) -> tuple[list[dict], str]:
    """Tìm tối đa `top_k` chunk liên quan nhất. Trả (contexts, search_mode).

    Pipeline: Vector cosine + BM25 (có title boost) -> hợp nhất bằng
    Reciprocal Rank Fusion (RRF) -> LLM rerank trên top ứng viên.
    """
    chunks = (KbChunk.query
              .options(joinedload(KbChunk.document))
              .join(KbDocument, KbChunk.document_id == KbDocument.id)
              .filter(KbDocument.status == KbDocument.STATUS_READY)
              .all())
    if not chunks:
        return [], "none"
    by_id = {chunk.id: chunk for chunk in chunks}
    question_tokens = tokenize(question)

    # 1) Phía vector: cosine giữa embedding câu hỏi và chunk có vector
    vector_scores: dict[int, float] = {}
    question_vector = kb_services.embed_text(question)
    if question_vector:
        for chunk in chunks:
            if chunk.embedding:
                similarity = _cosine(question_vector, list(chunk.embedding))
                if similarity is not None:
                    vector_scores[chunk.id] = similarity

    # 2) Phía từ khóa: BM25 (IDF + ưu tiên tiêu đề tài liệu)
    keyword_scores, shared_counts = _bm25_scores(question_tokens, chunks)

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
        key=lambda cid: (keyword_scores[cid], -by_id[cid].chunk_index),
        reverse=True)[:CANDIDATE_LIMIT]
    vector_rank = {cid: rank for rank, cid in enumerate(vector_top, start=1)}
    keyword_rank = {cid: rank for rank, cid in enumerate(keyword_top, start=1)}
    candidate_ids = set(vector_top) | set(keyword_top)

    fused: dict[int, float] = {}
    for cid in candidate_ids:
        v_part = VECTOR_WEIGHT / (RRF_K + vector_rank[cid]) if cid in vector_rank else 0.0
        k_part = KEYWORD_WEIGHT / (RRF_K + keyword_rank[cid]) if cid in keyword_rank else 0.0
        fused[cid] = v_part + k_part

    # Chuẩn hoá điểm hiển thị về [0, 1] theo điểm cao nhất (ưu tiên cosine gốc nếu có)
    max_fused = max(fused.values()) if fused else 1.0
    ordered_ids = sorted(candidate_ids, key=lambda cid: fused[cid], reverse=True)
    contexts = [
        _context_of(
            by_id[cid],
            vector_scores[cid] if cid in vector_scores else (fused[cid] / max_fused),
        )
        for cid in ordered_ids[:RERANK_CANDIDATE_LIMIT]
    ]

    if vector_scores and keyword_scores:
        mode = "hybrid"
    elif vector_scores:
        mode = "embedding"
    else:
        mode = "keyword"

    # 5) Rerank bằng LLM — chỉ chạy khi có nhiều ứng viên và top-1 chưa đủ nổi trội
    #    (bỏ qua khi <= 3 ứng viên hoặc top-1 >= 0.72 để giảm 2-4 giây độ trễ).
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
    return [(r.question or "", (r.answer or "")[:300]) for r in reversed(rows)]


def _contextualize_query(question: str, history: list[tuple[str, str]]) -> str:
    """Bổ sung từ khoá lượt trước cho câu hỏi nối tiếp quá ngắn (vd 'Còn nghỉ ốm thì sao?')."""
    if not history or len(tokenize(question)) >= 5:
        return question
    last_q = history[-1][0].strip()
    if not last_q:
        return question
    return f"{last_q} — {question}"


def _ask_ai(question: str, contexts: list[dict],
            history: list[tuple[str, str]] | None = None) -> str | None:
    """Gọi AI qua ai_service (provider) với ngữ cảnh; None nếu không gọi được.

    Không phụ thuộc cứng: ai_service chưa cấu hình key / provider lỗi /
    trả nội dung rỗng đều -> None để tầng trên dùng trích đoạn thay thế.
    """
    try:
        from app import ai_service
        provider = ai_service.get_provider()
    except Exception:
        return None
    if provider is None or not getattr(provider, "is_available", False):
        return None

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

    user_prompt = (
        f"{history_block}"
        f"Câu hỏi hiện tại: {question}\n\n"
        "Tài liệu tham khảo:\n" + "\n\n---\n\n".join(references)
    )
    try:
        chat_temperature = float(current_app.config.get("AI_CHAT_TEMPERATURE", 0.7))
    except (TypeError, ValueError):
        chat_temperature = 0.7
    try:
        # Hội thoại tự nhiên: tắt ép JSON + temperature ấm hơn mặc định
        # nghiêm 0.2 của các tác vụ cấu trúc (CV/rerank/phân loại).
        raw = provider.chat_completion(
            SYSTEM_PROMPT, user_prompt,
            temperature=chat_temperature, json_mode=False, max_tokens=512)
    except Exception:  # AIError và mọi lỗi mạng/provider khác
        current_app.logger.warning("Chatbot: gọi AI thất bại, dùng trích đoạn thay thế.",
                                   exc_info=True)
        return None
    if not raw or not str(raw).strip():
        return None
    text = str(raw).strip()
    # Một số provider bị ép trả JSON (response_format) -> bóc trường answer nếu có.
    if text.startswith("{"):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict) and parsed.get("answer"):
                return str(parsed["answer"]).strip()
        except (ValueError, TypeError):
            pass
    return text


def _extractive_answer(contexts: list[dict]) -> str:
    """Câu trả lời dự phòng KHÔNG qua AI: trích nguyên văn đoạn liên quan nhất.

    Chỉ trình bày lại nội dung có sẵn trong tài liệu kèm nguồn — không
    diễn giải thêm nên không có nguy cơ bịa chính sách.
    """
    lines = [
        "Dựa trên tài liệu quy chế nội bộ, thông tin liên quan nhất tới câu hỏi của bạn:",
    ]
    for ctx in contexts[:2]:
        excerpt = re.sub(r"\s+", " ", ctx["text"]).strip()
        if len(excerpt) > 600:
            excerpt = excerpt[:600].rstrip() + "…"
        page = f", trang {ctx['page_no']}" if ctx.get("page_no") else ""
        lines.append(f"\n— {excerpt} [{ctx['document_title']}{page}]")
    lines.append(
        "\n(Đây là trích đoạn nguyên văn từ tài liệu — hệ thống AI đang "
        "không khả dụng nên chưa diễn giải được. Cần rõ thêm vui lòng liên hệ HR.)"
    )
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


def ask_question(user, question: str) -> dict:
    """Trả lời 1 câu hỏi + lưu ChatLog.

    Luồng 3 tầng:
      0) Action layer (chat/actions.py — feature-expansion-v5 mục A):
         câu mang ý định HÀNH ĐỘNG ("xin nghỉ thứ Sáu này...", "duyệt
         đơn của Lan") -> chatbot chỉ ĐỀ XUẤT: trả thêm trường "action"
         + mode = "action" (hoặc câu hỏi làm rõ/danh sách, mode =
         "live_data"), TUYỆT ĐỐI không thay đổi dữ liệu ở bước này.
         Thực thi chỉ qua POST /chat/actions/execute sau khi người
         dùng bấm xác nhận trên thẻ hành động ở FE.
      1) Tool layer (chat/tools.py — v3 mục 5.1): câu hỏi về dữ liệu
         cá nhân/quản lý -> DỮ LIỆU THẬT theo quyền, mode = "live_data".
      2) Ngoài phạm vi trên -> luồng RAG tài liệu như cũ, mode = "rag",
         retrieval_mode là chế độ truy hồi chi tiết.

    ChatLog không có cột mode/action riêng: gắn phần tử đánh dấu
    {"_meta": {"mode": ...}} và (khi có) {"_action": {...}} vào cột
    sources (JSON) — get_history bóc ra trả mode/action riêng, không
    để lọt vào danh sách trích dẫn hiển thị.
    """
    action_result = chat_actions.detect_action(user, question)
    if action_result is not None:
        action = action_result.get("action")
        mode = "action" if action else "live_data"
        markers = [{"_meta": {"mode": mode}}]
        if action:
            markers.append({"_action": action})
        log = ChatLog(user_id=user.id, question=question,
                      answer=action_result["answer"], sources=markers)
        db.session.add(log)
        db.session.commit()
        return {"answer": action_result["answer"], "sources": [],
                "mode": mode, "retrieval_mode": None, "action": action}

    live_res = chat_tools.try_answer_rich(user, question)
    if live_res is not None:
        live_answer = live_res["answer"]
        widget = live_res.get("widget")
        markers = [{"_meta": {"mode": "live_data"}}]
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
                "action": None, "widget": widget}

    history = _recent_history(user.id)
    retrieval_query = _contextualize_query(question, history)
    contexts, retrieval_mode = retrieve_contexts(retrieval_query)
    if not contexts and retrieval_query != question:
        contexts, retrieval_mode = retrieve_contexts(question)
    if contexts:
        answer = _ask_ai(question, contexts, history=history) or _extractive_answer(contexts)
        sources = [] if _answer_declines_info(answer) else _sources_of(contexts)
    else:
        sources = []
        answer = NO_INFO_ANSWER

    log = ChatLog(user_id=user.id, question=question,
                  answer=answer, sources=sources)
    db.session.add(log)
    db.session.commit()
    return {"answer": answer, "sources": sources,
            "mode": "rag", "retrieval_mode": retrieval_mode, "action": None}


def get_history(user_id: int, page: int = 1, limit: int = 20) -> dict:
    """Lịch sử hỏi đáp của chính người dùng (mới nhất trước), phân trang B6."""
    page = max(1, page)
    limit = min(max(1, limit), 100)
    query = (ChatLog.query.filter_by(user_id=user_id)
             .order_by(ChatLog.created_at.desc(), ChatLog.id.desc()))
    total = query.count()
    rows = query.offset((page - 1) * limit).limit(limit).all()

    def _split_sources(row):
        """Tách {"_meta"}/{"_action"}/{"_widget"} khỏi trích dẫn hiển thị."""
        mode = "rag"
        action = None
        widget = None
        visible = []
        for item in row.sources or []:
            if isinstance(item, dict) and "_meta" in item:
                mode = (item.get("_meta") or {}).get("mode", mode)
            elif isinstance(item, dict) and "_action" in item:
                action = item.get("_action")
            elif isinstance(item, dict) and "_widget" in item:
                widget = item.get("_widget")
            else:
                visible.append(item)
        return visible, mode, action, widget

    data_rows = []
    for row in rows:
        visible, mode, action, widget = _split_sources(row)
        data_rows.append({
            "id": row.id,
            "question": row.question,
            "answer": row.answer,
            "sources": visible,
            "mode": mode,
            "action": action,
            "widget": widget,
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
