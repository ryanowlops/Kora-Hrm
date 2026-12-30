"""AI provider layer — điểm tích hợp AI DUY NHẤT của backend (architecture A6.3).

Toàn bộ lời gọi LLM đi qua module này. Cấu hình bằng biến môi trường
(khớp bảng biến môi trường ở architecture B7):

    AI_PROVIDER   Tên provider. Mặc định "openai". Mọi provider tương thích
                  giao thức OpenAI Chat Completions đều dùng được bằng cách
                  đặt thêm AI_BASE_URL (ví dụ DeepSeek, Qwen, vLLM local...).
    AI_API_KEY    Khóa API. CHỈ ở server, không commit, không log.
    AI_MODEL      Tên model chat. Mặc định "gpt-4o-mini".
    AI_EMBEDDING_MODEL  Tên model embedding cho RAG (KB/chatbot). Mặc định
                  "text-embedding-3-small". Provider phải hỗ trợ endpoint
                  Embeddings tương thích OpenAI (POST {base}/embeddings).
    AI_BASE_URL   Base URL tùy chọn cho endpoint OpenAI-compatible.
    AI_TIMEOUT    Timeout mỗi lần gọi (giây), mặc định 60.
    AI_FALLBACK_BASE_URL / AI_FALLBACK_API_KEY / AI_FALLBACK_MODEL
                  Provider dự phòng cho CHAT: khi provider chính lỗi (điển
                  hình: hết quota free-tier -> HTTP 429), chat_completion tự
                  chuyển sang provider dự phòng thay vì chết hẳn. Chỉ cấu
                  hình khi cả 3 biến đều có. Embedding KHÔNG dùng dự phòng
                  (vector phải đồng nhất trong cùng kho tri thức).

Nguyên tắc bắt buộc (architecture A6.1/A6.4):
- Nếu chưa cấu hình AI_API_KEY, provider ở chế độ "unavailable": mọi lời gọi
  đều raise AIUnavailableError với thông báo rõ ràng. Hệ thống KHÔNG bịa kết
  quả phân tích giả — thà báo lỗi còn hơn ghi dữ liệu rác vào hồ sơ ứng viên.
- Module này chỉ gọi HTTP JSON thuần bằng thư viện chuẩn (urllib), không phụ
  thuộc SDK của bất kỳ nhà cung cấp nào -> đổi provider chỉ sửa cấu hình.
"""

from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.request
from abc import ABC, abstractmethod

logger = logging.getLogger(__name__)

__all__ = [
    "AIError",
    "AIUnavailableError",
    "AIResponseError",
    "AIProvider",
    "OpenAICompatibleProvider",
    "UnavailableProvider",
    "FallbackProvider",
    "get_provider",
    "get_ai_config",
    "get_available_chat_models",
]


class AIError(Exception):
    """Lỗi AI nền — routes map sang mã lỗi chuẩn của API."""


class AIUnavailableError(AIError):
    """AI chưa được cấu hình hoặc không khả dụng -> HTTP 503."""


class AIResponseError(AIError):
    """Provider trả về lỗi / định dạng không đọc được -> HTTP 502/422."""


def _config_value(key: str, default=None):
    """Đọc cấu hình: ưu tiên biến môi trường, sau đó Flask app config (nếu có)."""
    value = os.environ.get(key)
    if value not in (None, ""):
        return value
    try:
        from flask import current_app

        if current_app:
            return current_app.config.get(key, default)
    except (ImportError, RuntimeError):
        pass
    return default


def get_ai_config() -> dict:
    """Trả về cấu hình AI hiện tại (KHÔNG bao giờ gồm giá trị API key đầy đủ)."""
    return {
        "provider": (_config_value("AI_PROVIDER", "openai") or "openai").lower(),
        "model": _config_value("AI_MODEL", "gpt-4o-mini") or "gpt-4o-mini",
        "embedding_model": (_config_value("AI_EMBEDDING_MODEL", "text-embedding-3-small")
                            or "text-embedding-3-small"),
        "base_url": _config_value("AI_BASE_URL") or None,
        "timeout": int(_config_value("AI_TIMEOUT", 60) or 60),
        "has_api_key": bool(os.environ.get("AI_API_KEY") or _config_value("AI_API_KEY")),
        "has_fallback": bool(os.environ.get("AI_FALLBACK_API_KEY")
                             or _config_value("AI_FALLBACK_API_KEY")),
    }


class AIProvider(ABC):
    """Interface chuẩn cho mọi nhà cung cấp AI.

    Tầng nghiệp vụ (cv_analysis, chatbot...) chỉ biết interface này.
    """

    name: str = "base"
    model: str = ""

    @property
    @abstractmethod
    def is_available(self) -> bool:
        """True nếu provider sẵn sàng nhận request (đã có API key...)."""

    def ensure_available(self) -> None:
        """Raise AIUnavailableError nếu provider chưa sẵn sàng."""
        if not self.is_available:
            raise AIUnavailableError(
                "AI chưa được cấu hình: thiếu biến môi trường AI_API_KEY ở server. "
                "Tính năng AI tạm thời không khả dụng, các chức năng HRM lõi vẫn hoạt động bình thường."
            )

    @abstractmethod
    def chat_completion(self, system_prompt: str, user_prompt: str, *,
                        temperature: float | None = None,
                        json_mode: bool = True,
                        max_tokens: int | None = None) -> str:
        """Gửi 1 lượt chat, trả về nội dung text của câu trả lời.

        `temperature=None` giữ mặc định nghiêm (0.2) cho các tác vụ cấu
        trúc (phân tích CV, rerank, phân loại ý định). `json_mode=True`
        (mặc định) ép provider trả JSON — các luồng hội thoại tự nhiên
        (chatbot hỏi đáp) truyền `json_mode=False` + temperature cao hơn
        để câu trả lời mềm, giống người thật.
        """
        raise NotImplementedError

    def chat_with_tools(self, messages: list, tools: list, *,
                        temperature: float | None = None,
                        max_tokens: int | None = None) -> dict:
        """Một vòng function/tool calling chuẩn OpenAI.

        Trả {"content": str, "tool_calls": [{"id", "name", "arguments",
        "raw"}]} — arguments là chuỗi JSON như provider gửi, raw là dict
        tool_call nguyên bản để echo lại ở vòng sau (một số provider,
        vd Gemini, gắn thêm trường riêng cần giữ nguyên). Provider không
        hỗ trợ thì raise AIResponseError để tầng trên fallback planner.
        """
        raise AIResponseError("Provider hiện tại không hỗ trợ tool calling.")

    @abstractmethod
    def create_embeddings(self, inputs) -> list[list[float]]:
        """Tạo vector embedding cho 1 chuỗi hoặc 1 danh sách chuỗi (batch).

        Trả về danh sách vector theo ĐÚNG thứ tự đầu vào (kể cả khi đầu vào
        là 1 chuỗi duy nhất — luôn trả list có ít nhất 1 phần tử).
        """
        raise NotImplementedError


class UnavailableProvider(AIProvider):
    """Provider dự phòng khi chưa có API key: mọi lời gọi đều raise rõ ràng."""

    name = "unavailable"

    def __init__(self, model: str = "", embedding_model: str = ""):
        self.model = model
        self.embedding_model = embedding_model

    @property
    def is_available(self) -> bool:
        return False

    def chat_completion(self, system_prompt: str, user_prompt: str, *,
                        temperature: float | None = None,
                        json_mode: bool = True,
                        max_tokens: int | None = None) -> str:
        self.ensure_available()
        raise AIUnavailableError("AI chưa được cấu hình.")  # không bao giờ tới đây

    def create_embeddings(self, inputs) -> list[list[float]]:
        self.ensure_available()
        raise AIUnavailableError("AI chưa được cấu hình.")  # không bao giờ tới đây


class OpenAICompatibleProvider(AIProvider):
    """Gọi Chat Completions API (chuẩn OpenAI) bằng HTTP JSON thuần."""

    DEFAULT_BASE_URL = "https://api.openai.com/v1"

    def __init__(self, api_key: str, model: str, base_url: str | None = None,
                 timeout: int = 60, provider_name: str = "openai",
                 embedding_model: str = "text-embedding-3-small"):
        self.name = provider_name
        self.model = model
        self.embedding_model = embedding_model
        self._api_key = api_key
        self.base_url = (base_url or self.DEFAULT_BASE_URL).rstrip("/")
        self.timeout = timeout

    @property
    def is_available(self) -> bool:
        return bool(self._api_key)

    def _post_json(self, path: str, payload: dict) -> dict:
        """POST JSON tới provider, trả body đã parse — dùng chung cơ chế
        HTTP + xử lý lỗi cho cả chat completions và embeddings."""
        request = urllib.request.Request(
            url=f"{self.base_url}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                # API key chỉ nằm trong header của request ra provider —
                # không log, không đưa xuống frontend (architecture B8).
                "Authorization": f"Bearer {self._api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            # Gắn thêm chi tiết lỗi của provider (tối đa 300 ký tự) để log
            # server tự chẩn đoán được — vd "model ... is not found".
            # Body lỗi của provider chỉ chứa thông điệp/trạng thái lỗi,
            # không chứa API key (key chỉ đi ở header request).
            detail = ""
            try:
                detail = exc.read().decode("utf-8", "replace").strip()[:300]
            except Exception:
                detail = ""
            raise AIResponseError(
                f"AI provider trả lỗi HTTP {exc.code}. Vui lòng thử lại sau."
                + (f" Chi tiết: {detail}" if detail else "")
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise AIUnavailableError(
                "Không kết nối được tới AI provider. Vui lòng kiểm tra mạng/cấu hình server."
            ) from exc
        except (ValueError, UnicodeDecodeError) as exc:
            raise AIResponseError("AI provider trả về dữ liệu không đọc được.") from exc

    def chat_completion(self, system_prompt: str, user_prompt: str, *,
                        temperature: float | None = None,
                        json_mode: bool = True,
                        max_tokens: int | None = None) -> str:
        self.ensure_available()
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            # Mặc định 0.2 cho tác vụ cấu trúc; luồng hội thoại truyền
            # temperature cao hơn để câu trả lời tự nhiên.
            "temperature": 0.2 if temperature is None else temperature,
        }
        if max_tokens is not None and max_tokens > 0:
            payload["max_tokens"] = int(max_tokens)
        if json_mode:
            # Ép định dạng JSON ở mức API khi provider hỗ trợ; cv_analysis
            # vẫn validate lại toàn bộ ở phía server, không tin tưởng
            # tuyệt đối. Luồng chat văn bản thuần tắt chế độ này.
            payload["response_format"] = {"type": "json_object"}
        body = self._post_json("/chat/completions", payload)

        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise AIResponseError("AI provider trả về định dạng phản hồi không hợp lệ.") from exc
        if not isinstance(content, str) or not content.strip():
            raise AIResponseError("AI provider trả về nội dung rỗng.")
        return content

    def chat_with_tools(self, messages: list, tools: list, *,
                        temperature: float | None = None,
                        max_tokens: int | None = None) -> dict:
        """POST /chat/completions kèm tools (function calling chuẩn OpenAI).

        Gemini qua endpoint OpenAI-compatible, OpenAI, DeepSeek... đều hỗ
        trợ định dạng này. Model tự quyết gọi tool nào; tầng gọi thực thi
        tool (đã ép RBAC) rồi gửi kết quả role="tool" ở vòng tiếp theo.
        """
        self.ensure_available()
        payload = {
            "model": self.model,
            "messages": messages,
            "tools": tools,
            "tool_choice": "auto",
            "temperature": 0.2 if temperature is None else temperature,
        }
        if max_tokens is not None and max_tokens > 0:
            payload["max_tokens"] = int(max_tokens)
        body = self._post_json("/chat/completions", payload)
        try:
            message = body["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise AIResponseError("AI provider trả về định dạng phản hồi không hợp lệ.") from exc
        if not isinstance(message, dict):
            raise AIResponseError("AI provider trả về định dạng phản hồi không hợp lệ.")
        tool_calls = []
        for raw in message.get("tool_calls") or []:
            if not isinstance(raw, dict):
                continue
            fn = raw.get("function") or {}
            name = fn.get("name")
            if not name:
                continue
            tool_calls.append({
                "id": raw.get("id") or f"call_{len(tool_calls)}",
                "name": str(name),
                "arguments": fn.get("arguments") or "{}",
                "raw": raw,
            })
        content = message.get("content")
        return {
            "content": content if isinstance(content, str) else "",
            "tool_calls": tool_calls,
        }

    def create_embeddings(self, inputs) -> list[list[float]]:
        """Tạo embedding qua POST {base}/embeddings (chuẩn OpenAI).

        `inputs`: 1 chuỗi hoặc list chuỗi (batch) — provider tương thích
        OpenAI xử lý cả hai dạng trong cùng 1 request. Trả list vector
        theo đúng thứ tự đầu vào.
        """
        self.ensure_available()
        if isinstance(inputs, str):
            items = [inputs]
        else:
            items = [str(x) for x in inputs]
        if not items:
            return []
        body = self._post_json("/embeddings", {
            "model": self.embedding_model,
            "input": items if len(items) > 1 else items[0],
        })
        try:
            rows = body["data"]
            # Một số provider trả kèm "index" — sắp lại theo index nếu có
            # để bảo đảm thứ tự khớp đầu vào.
            if rows and isinstance(rows[0], dict) and "index" in rows[0]:
                rows = sorted(rows, key=lambda r: r.get("index", 0))
            vectors = [[float(x) for x in row["embedding"]] for row in rows]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise AIResponseError("AI provider trả về định dạng embedding không hợp lệ.") from exc
        if len(vectors) != len(items) or any(not v for v in vectors):
            raise AIResponseError("AI provider trả về số lượng embedding không khớp đầu vào.")
        return vectors


class FallbackProvider(AIProvider):
    """Bọc provider chính + provider dự phòng cho CHAT.

    chat_completion: gọi provider chính; nếu nó raise AIError (429 hết
    quota, 5xx, mất kết nối, chưa cấu hình...) và provider dự phòng khả
    dụng thì thử lại đúng 1 lần ở provider dự phòng, ghi log cảnh báo.
    create_embeddings: LUÔN đi provider chính — vector embedding phải
    đồng nhất trong cùng kho tri thức, trộn 2 provider sẽ phá vỡ RAG.
    """

    def __init__(self, primary: AIProvider, fallback: AIProvider):
        self.primary = primary
        self.fallback = fallback
        self.name = primary.name
        self.model = primary.model
        self.last_used_model = primary.model
        self.embedding_model = getattr(primary, "embedding_model", "")

    @property
    def is_available(self) -> bool:
        return self.primary.is_available or self.fallback.is_available

    def chat_completion(self, system_prompt: str, user_prompt: str, *,
                        temperature: float | None = None,
                        json_mode: bool = True,
                        max_tokens: int | None = None) -> str:
        try:
            result = self.primary.chat_completion(
                system_prompt, user_prompt,
                temperature=temperature, json_mode=json_mode,
                max_tokens=max_tokens)
            self.last_used_model = self.primary.model
            return result
        except AIError as exc:
            if not self.fallback.is_available:
                raise
            logger.warning(
                "AI provider chính (%s) lỗi: %s — chuyển sang provider dự phòng (%s/%s).",
                self.primary.name, exc, self.fallback.name, self.fallback.model)
            result = self.fallback.chat_completion(
                system_prompt, user_prompt,
                temperature=temperature, json_mode=json_mode,
                max_tokens=max_tokens)
            self.last_used_model = self.fallback.model
            return result

    def chat_with_tools(self, messages: list, tools: list, *,
                        temperature: float | None = None,
                        max_tokens: int | None = None) -> dict:
        try:
            result = self.primary.chat_with_tools(
                messages, tools, temperature=temperature,
                max_tokens=max_tokens)
            self.last_used_model = self.primary.model
            return result
        except AIError as exc:
            if not self.fallback.is_available:
                raise
            logger.warning(
                "AI provider chính (%s) lỗi tool calling: %s — chuyển sang dự phòng (%s/%s).",
                self.primary.name, exc, self.fallback.name, self.fallback.model)
            result = self.fallback.chat_with_tools(
                messages, tools, temperature=temperature,
                max_tokens=max_tokens)
            self.last_used_model = self.fallback.model
            return result

    def create_embeddings(self, inputs) -> list[list[float]]:
        return self.primary.create_embeddings(inputs)


def _get_fallback_provider(timeout: int) -> AIProvider | None:
    """Dựng provider dự phòng từ AI_FALLBACK_* — None nếu chưa cấu hình đủ."""
    api_key = os.environ.get("AI_FALLBACK_API_KEY") or _config_value("AI_FALLBACK_API_KEY")
    base_url = os.environ.get("AI_FALLBACK_BASE_URL") or _config_value("AI_FALLBACK_BASE_URL")
    model = os.environ.get("AI_FALLBACK_MODEL") or _config_value("AI_FALLBACK_MODEL")
    if not (api_key and base_url and model):
        return None
    name = (os.environ.get("AI_FALLBACK_PROVIDER")
            or _config_value("AI_FALLBACK_PROVIDER") or "fallback")
    return OpenAICompatibleProvider(
        api_key=api_key, model=model, base_url=base_url,
        timeout=timeout, provider_name=str(name).lower())


def get_available_chat_models() -> dict:
    """Trả về danh sách mô hình/chế độ chat khả dụng cho Kora AI (đọc từ env thật)."""
    cfg = get_ai_config()
    provider = cfg["provider"]
    configured = cfg["model"]
    ai_available = bool(cfg["has_api_key"] or cfg["has_fallback"])
    provider_label = {
        "gemini": "Gemini",
        "openai": "OpenAI",
        "deepseek": "DeepSeek",
        "anthropic": "Anthropic",
    }.get(provider, provider.capitalize())

    models: list[dict] = [
        {
            "id": "auto",
            "label": configured,
            "subtitle": "Tự động",
            "tier": "auto",
            "provider": provider,
        },
    ]
    seen = {"auto", "fast_path", configured}

    def _add(model_id: str, label: str, subtitle: str, tier: str, prov: str):
        mid = (model_id or "").strip()
        if not mid or mid in seen:
            return
        seen.add(mid)
        models.append({
            "id": mid,
            "label": label,
            "subtitle": subtitle,
            "tier": tier,
            "provider": prov,
        })

    raw_extra = os.environ.get("AI_AVAILABLE_MODELS") or _config_value("AI_AVAILABLE_MODELS") or ""
    extra_ids = [m.strip() for m in str(raw_extra).split(",") if m.strip()]
    for mid in extra_ids:
        _add(mid, mid, provider_label, "standard", provider)

    fallback_model = (os.environ.get("AI_FALLBACK_MODEL")
                      or _config_value("AI_FALLBACK_MODEL") or "").strip()
    if fallback_model:
        fb_prov = str(os.environ.get("AI_FALLBACK_PROVIDER")
                      or _config_value("AI_FALLBACK_PROVIDER") or "fallback").lower()
        _add(fallback_model, fallback_model, f"Dự phòng", "fallback", fb_prov)

    models.append({
        "id": "fast_path",
        "label": "Fast-Path",
        "subtitle": "0 LLM · Tra DB tức thì",
        "tier": "fast",
        "provider": "kora",
    })

    return {
        "defaultModel": "auto",
        "configuredModel": configured,
        "provider": provider,
        "aiAvailable": ai_available,
        "defaultEffort": "medium",
        "efforts": [
            {"id": "low", "label": "Thấp"},
            {"id": "medium", "label": "Vừa"},
            {"id": "high", "label": "Cao"},
        ],
        "models": models,
    }


def get_provider(model_override: str | None = None) -> AIProvider:
    """Factory: tạo provider theo cấu hình hiện tại.

    Chưa có AI_API_KEY -> UnavailableProvider (raise lỗi rõ ràng khi dùng),
    KHÔNG trả kết quả giả trong bất kỳ trường hợp nào. Nếu có cấu hình
    AI_FALLBACK_* thì bọc thêm FallbackProvider cho chat.
    `model_override`: ghi đè tên model chat nếu được chọn từ UI (bỏ qua "auto"/"fast_path").
    """
    cfg = get_ai_config()
    override = (model_override or "").strip()
    effective_model = override if override and override not in ("auto", "fast_path") else cfg["model"]
    api_key = os.environ.get("AI_API_KEY") or _config_value("AI_API_KEY")
    if not api_key:
        primary: AIProvider = UnavailableProvider(
            model=effective_model, embedding_model=cfg["embedding_model"])
    else:
        primary = OpenAICompatibleProvider(
            api_key=api_key,
            model=effective_model,
            base_url=cfg["base_url"],
            timeout=cfg["timeout"],
            provider_name=cfg["provider"],
            embedding_model=cfg["embedding_model"],
        )
    fallback = _get_fallback_provider(cfg["timeout"])
    if fallback is not None:
        return FallbackProvider(primary, fallback)
    # Model Gemini cấu hình lỗi (vd bản pro không có quyền/không tồn tại trên
    # key) thì thử gemini-2.5-flash cùng key/endpoint trước khi tầng trên rơi
    # về Extractive. Đặt AI_MODEL=gemini-2.5-flash vẫn là cách chạy thẳng.
    if (api_key and effective_model.lower().startswith("gemini")
            and effective_model != "gemini-2.5-flash"):
        flash = OpenAICompatibleProvider(
            api_key=api_key, model="gemini-2.5-flash",
            base_url=cfg["base_url"], timeout=cfg["timeout"],
            provider_name=cfg["provider"],
            embedding_model=cfg["embedding_model"])
        return FallbackProvider(primary, flash)
    return primary
