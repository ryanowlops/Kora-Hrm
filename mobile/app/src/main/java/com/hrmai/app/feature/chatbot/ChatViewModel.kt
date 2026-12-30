package com.hrmai.app.feature.chatbot

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.hrmai.app.core.datastore.SessionStore
import com.hrmai.app.core.network.toApiException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.MultipartBody
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.time.Instant

/**
 * ViewModel Chatbot HR.
 * - Mở màn: tải lịch sử (GET chat/history) và khôi phục các cặp hỏi/đáp;
 *   thẻ hành động trong lịch sử ở trạng thái HISTORY (chỉ đọc).
 * - Gửi hỏi: POST chat/ask { question } — response TOP LEVEL
 *   { answer, sources, mode, retrieval_mode, action }.
 * - Thẻ hành động: xác nhận -> POST chat/actions/execute { type, payload };
 *   thẻ chỉ thao tác được MỘT lần (xác nhận hoặc huỷ đều khoá nút).
 */
class ChatViewModel(
    private val api: ChatApi,
    @Suppress("unused") private val sessionStore: SessionStore,
) : ViewModel() {

    private val _state = MutableStateFlow(ChatUiState())
    val state: StateFlow<ChatUiState> = _state

    private var seq = 0
    private fun nextId(prefix: String): String = "$prefix-${System.currentTimeMillis()}-${seq++}"

    init {
        loadModels()
        loadMemories()
        loadHistory()
    }

    /* ---------------------------- Bộ nhớ dài hạn ---------------------------- */

    fun loadMemories() {
        viewModelScope.launch {
            runCatching {
                val raw = api.memories().string()
                val arr = JSONObject(raw).optJSONArray("data") ?: JSONArray()
                buildList {
                    for (i in 0 until arr.length()) {
                        val o = arr.optJSONObject(i) ?: continue
                        val content = o.optString("content").takeIf { it.isNotBlank() } ?: continue
                        add(
                            AgentMemoryItem(
                                id = o.optInt("id"),
                                category = o.optString("category").ifBlank { "preference" },
                                content = content,
                                source = o.optString("source").ifBlank { "auto" },
                            ),
                        )
                    }
                }
            }.onSuccess { list ->
                _state.update { it.copy(memories = list) }
            }
        }
    }

    fun addMemory(rawContent: String) {
        val content = rawContent.trim()
        if (content.isEmpty()) return
        viewModelScope.launch {
            runCatching {
                val body = JSONObject()
                    .put("content", content)
                    .put("category", "preference")
                    .toString()
                    .toRequestBody(JSON_MEDIA_TYPE)
                api.addMemory(body).string()
            }.onSuccess {
                loadMemories()
            }.onFailure { e ->
                _state.update { it.copy(noticeMessage = e.toApiException().message) }
            }
        }
    }

    fun deleteMemory(id: Int) {
        viewModelScope.launch {
            runCatching {
                api.deleteMemory(id).string()
            }.onSuccess {
                _state.update { s -> s.copy(memories = s.memories.filterNot { it.id == id }) }
            }
        }
    }

    fun clearMemories() {
        viewModelScope.launch {
            runCatching {
                api.clearMemories().string()
            }.onSuccess {
                _state.update { it.copy(memories = emptyList()) }
            }
        }
    }

    /* ------------------------------- Mô hình AI ---------------------------- */

    fun loadModels() {
        viewModelScope.launch {
            runCatching {
                val raw = api.models().string()
                val root = JSONObject(raw)
                val configured = root.optString("configuredModel")
                val arr = root.optJSONArray("models") ?: JSONArray()
                val list = mutableListOf<ChatModelOption>()
                for (i in 0 until arr.length()) {
                    val o = arr.optJSONObject(i) ?: continue
                    val id = o.optString("id").takeIf { it.isNotBlank() } ?: continue
                    list.add(
                        ChatModelOption(
                            id = id,
                            label = o.optString("label").ifBlank { id },
                            subtitle = o.optString("subtitle"),
                            tier = o.optString("tier").ifBlank { "default" },
                            provider = o.optString("provider"),
                        ),
                    )
                }
                Triple(configured, root.optString("defaultModel").ifBlank { "auto" }, list)
            }.onSuccess { (configured, defId, list) ->
                if (list.isNotEmpty()) {
                    _state.update { s ->
                        val keep = list.any { it.id == s.selectedModelId }
                        s.copy(
                            models = list,
                            configuredModel = configured,
                            selectedModelId = if (keep) s.selectedModelId else defId,
                        )
                    }
                }
            }.onFailure {
                _state.update { s ->
                    if (s.models.isEmpty()) {
                        s.copy(
                            models = listOf(
                                ChatModelOption("auto", "Auto (Thông minh)", "Tự chọn Fast-Path hoặc LLM mặc định", "auto", "kora"),
                                ChatModelOption("fast_path", "Fast-Path (0 LLM)", "Tức thì · Chỉ truy vấn DB & trích xuất nội bộ", "fast", "kora"),
                            ),
                        )
                    } else {
                        s
                    }
                }
            }
        }
    }

    fun selectModel(modelId: String) {
        _state.update { it.copy(selectedModelId = modelId) }
    }

    fun selectEffort(effort: String) {
        val clean = if (effort in listOf("low", "medium", "high")) effort else "medium"
        _state.update { it.copy(selectedEffort = clean) }
    }

    fun attachFile(file: AttachedFile) {
        _state.update { it.copy(attachedFile = file, noticeMessage = null) }
    }

    fun clearAttachment() {
        _state.update { it.copy(attachedFile = null) }
    }

    fun clearNotice() {
        _state.update { it.copy(noticeMessage = null) }
    }

    fun uploadToKb(file: AttachedFile) {
        if (_state.value.kbUploading) return
        _state.update { it.copy(kbUploading = true, noticeMessage = null) }
        viewModelScope.launch {
            runCatching {
                val part = MultipartBody.Part.createFormData(
                    "file",
                    file.name,
                    file.bytes.toRequestBody(file.mimeType.toMediaTypeOrNull()),
                )
                val title = file.name.substringBeforeLast('.')
                    .toRequestBody("text/plain; charset=utf-8".toMediaType())
                api.uploadKbDocument(part, title).string()
            }.onSuccess {
                _state.update {
                    it.copy(
                        kbUploading = false,
                        noticeMessage = "Đã nạp \"${file.name}\" vào Kho tri thức (KB).",
                    )
                }
            }.onFailure { e ->
                _state.update {
                    it.copy(
                        kbUploading = false,
                        noticeMessage = "Nạp KB thất bại: ${e.toApiException().message}",
                    )
                }
            }
        }
    }

    /* ------------------------------- Lịch sử ------------------------------- */

    fun loadHistory() {
        _state.update { it.copy(historyLoading = true, historyError = null) }
        viewModelScope.launch {
            runCatching {
                val raw = api.history(page = 1, limit = 30).string()
                parseHistory(raw)
            }.onSuccess { restored ->
                _state.update {
                    it.copy(messages = restored, historyLoading = false, historyError = null)
                }
            }.onFailure { e ->
                // Không tải được lịch sử không chặn việc chat mới, nhưng phải
                // báo rõ thay vì lặng lẽ hiện hội thoại trống như mới.
                _state.update {
                    it.copy(
                        historyLoading = false,
                        historyError = e.toApiException().message,
                    )
                }
            }
        }
    }

    /** Bóc { data: [...] } -> danh sách tin nhắn theo thời gian tăng dần. */
    private fun parseHistory(raw: String): List<ChatMessage> {
        val root = JSONObject(raw)
        val items: JSONArray = root.optJSONArray("data") ?: JSONArray()
        val logs = mutableListOf<JSONObject>()
        for (i in 0 until items.length()) logs.add(items.getJSONObject(i))
        // Server trả mới nhất trước — sắp xếp lại tăng dần như bản web.
        logs.sortBy { it.optString("createdAt").ifBlank { it.optString("created_at") } }
        val out = mutableListOf<ChatMessage>()
        logs.forEachIndexed { i, log ->
            val id = if (log.has("id")) log.opt("id").toString() else i.toString()
            val createdAt = log.optString("createdAt")
                .ifBlank { log.optString("created_at") }.takeIf { it.isNotBlank() }
            out.add(
                ChatMessage(
                    id = "h-$id-q",
                    fromUser = true,
                    text = log.optString("question"),
                    createdAt = createdAt,
                ),
            )
            val action = parseAction(log.optJSONObject("action"))
            val widget = parseWidget(log.optJSONObject("widget"))
            val agentMeta = log.optJSONObject("agent_meta") ?: log.optJSONObject("agentMeta")
            val modelUsed = agentMeta?.optString("modelUsed")?.takeIf { it.isNotBlank() }
            out.add(
                ChatMessage(
                    id = "h-$id-a",
                    fromUser = false,
                    text = log.optString("answer"),
                    sources = parseSources(log.optJSONArray("sources")),
                    mode = log.optString("mode").takeIf { it.isNotBlank() },
                    modelUsed = modelUsed,
                    widget = widget,
                    action = action,
                    actionStatus = if (action != null) ActionStatus.HISTORY else null,
                    isFresh = false,
                    createdAt = createdAt,
                ),
            )
        }
        return out
    }

    /* -------------------------------- Gửi hỏi ------------------------------ */

    fun send(rawQuestion: String) {
        val file = _state.value.attachedFile
        val trimmed = rawQuestion.trim()
        val question = trimmed.ifEmpty {
            if (file != null) "Tóm tắt và phân tích nội dung chính của tài liệu đính kèm." else ""
        }
        if (question.isEmpty() || _state.value.sending) return
        val selectedModel = _state.value.selectedModelId
        val selectedEffort = _state.value.selectedEffort
        val now = Instant.now().toString()
        val displayQuestion = if (file != null) "[Đính kèm: ${file.name}]\n$question" else question
        val userMsg = ChatMessage(id = nextId("u"), fromUser = true, text = displayQuestion, createdAt = now)
        val typingId = nextId("t")
        _state.update {
            it.copy(
                messages = it.messages + userMsg +
                    ChatMessage(id = typingId, fromUser = false, isTyping = true, createdAt = now),
                sending = true,
                attachedFile = null,
                lastFailedQuestion = null,
            )
        }
        viewModelScope.launch {
            runCatching {
                val raw = if (file != null) {
                    val textPlain = "text/plain; charset=utf-8".toMediaType()
                    val filePart = MultipartBody.Part.createFormData(
                        "file",
                        file.name,
                        file.bytes.toRequestBody(file.mimeType.toMediaTypeOrNull()),
                    )
                    api.askMultipart(
                        question = question.toRequestBody(textPlain),
                        model = selectedModel.toRequestBody(textPlain),
                        effort = selectedEffort.toRequestBody(textPlain),
                        file = filePart,
                    ).string()
                } else {
                    api.ask(AskRequest(question = question, model = selectedModel, effort = selectedEffort)).string()
                }
                parseAsk(raw)
            }.onSuccess { parsed ->
                _state.update { s ->
                    s.copy(
                        messages = s.messages.map { m ->
                            if (m.id == typingId) {
                                m.copy(
                                    isTyping = false,
                                    isFresh = true,
                                    text = parsed.answer.ifBlank {
                                        "Kora AI chưa trả về nội dung, vui lòng thử lại."
                                    },
                                    sources = parsed.sources,
                                    mode = parsed.mode,
                                    retrievalMode = parsed.retrievalMode,
                                    modelUsed = parsed.modelUsed,
                                    widget = parsed.widget,
                                    action = parsed.action,
                                    actionStatus = if (parsed.action != null) {
                                        ActionStatus.PENDING
                                    } else {
                                        null
                                    },
                                )
                            } else {
                                m
                            }
                        },
                        sending = false,
                    )
                }
                loadMemories()
            }.onFailure { e ->
                val message = e.toApiException().message
                _state.update { s ->
                    s.copy(
                        messages = s.messages.map { m ->
                            if (m.id == typingId) {
                                m.copy(isTyping = false, isError = true, text = message)
                            } else {
                                m
                            }
                        },
                        sending = false,
                        lastFailedQuestion = question,
                    )
                }
            }
        }
    }

    /** Thử lại câu hỏi gần nhất bị lỗi gửi (xoá bong bóng lỗi cũ rồi gửi lại). */
    fun retryLast() {
        val question = _state.value.lastFailedQuestion ?: return
        _state.update { s ->
            s.copy(messages = s.messages.filterNot { it.isError })
        }
        send(question)
    }

    private data class AskResult(
        val answer: String,
        val sources: List<ChatSource>,
        val mode: String?,
        val retrievalMode: String?,
        val modelUsed: String?,
        val widget: ChatWidget?,
        val action: ChatAction?,
    )

    /** Bóc response ask: chấp nhận cả dạng top-level lẫn bọc trong "data". */
    private fun parseAsk(raw: String): AskResult {
        val root = JSONObject(raw)
        val payload = root.optJSONObject("data") ?: root
        var mode = payload.optString("mode").takeIf { it.isNotBlank() } ?: "rag"
        var retrievalMode = payload.optString("retrieval_mode").takeIf { it.isNotBlank() }
        // Tương thích ngược (như web): response cũ trả mode là chế độ truy hồi.
        if (mode in RETRIEVAL_MODES) {
            retrievalMode = retrievalMode ?: mode
            mode = "rag"
        }
        val agentMeta = payload.optJSONObject("agent_meta") ?: payload.optJSONObject("agentMeta")
        val modelUsed = payload.optString("model_used").takeIf { it.isNotBlank() }
            ?: agentMeta?.optString("modelUsed")?.takeIf { it.isNotBlank() }
        return AskResult(
            answer = payload.optString("answer"),
            sources = parseSources(payload.optJSONArray("sources")),
            mode = mode,
            retrievalMode = retrievalMode,
            modelUsed = modelUsed,
            widget = parseWidget(payload.optJSONObject("widget")),
            action = parseAction(payload.optJSONObject("action")),
        )
    }

    /* ----------------------------- Thẻ hành động ---------------------------- */

    /** Xác nhận: thực thi hành động. Thẻ khoá ngay sau lần thao tác này. */
    fun confirmAction(messageId: String) {
        val msg = _state.value.messages.firstOrNull { it.id == messageId } ?: return
        val action = msg.action ?: return
        if (msg.actionStatus != ActionStatus.PENDING) return
        _state.update { s ->
            s.copy(
                messages = s.messages.map { m ->
                    if (m.id == messageId) {
                        m.copy(actionStatus = ActionStatus.EXECUTING, actionError = null)
                    } else {
                        m
                    }
                },
            )
        }
        viewModelScope.launch {
            runCatching {
                val body = JSONObject()
                    .put("type", action.type)
                    .put("payload", JSONObject(action.payloadJson))
                    .toString()
                    .toRequestBody(JSON_MEDIA_TYPE)
                val raw = api.executeAction(body).string()
                val root = JSONObject(raw)
                val payload = root.optJSONObject("data") ?: root
                payload.optString("result_text")
            }.onSuccess { resultText ->
                _state.update { s ->
                    s.copy(
                        messages = s.messages.map { m ->
                            if (m.id == messageId) {
                                m.copy(actionStatus = ActionStatus.DONE, actionError = null)
                            } else {
                                m
                            }
                        } + ChatMessage(
                            id = nextId("r"),
                            fromUser = false,
                            text = resultText.ifBlank { "Đã thực hiện xong hành động." },
                            createdAt = Instant.now().toString(),
                        ),
                    )
                }
            }.onFailure { e ->
                // Hiện nguyên văn message lỗi của server (vd trùng đơn 409,
                // không đủ phép) ngay trên thẻ; thẻ đã khoá — muốn làm lại
                // thì nhắn lại yêu cầu để chatbot soạn thẻ mới.
                val message = e.toApiException().message
                _state.update { s ->
                    s.copy(
                        messages = s.messages.map { m ->
                            if (m.id == messageId) {
                                m.copy(actionStatus = ActionStatus.FAILED, actionError = message)
                            } else {
                                m
                            }
                        },
                    )
                }
            }
        }
    }

    /** Huỷ thẻ: chỉ đổi trạng thái ở client, không gọi API. */
    fun cancelAction(messageId: String) {
        _state.update { s ->
            s.copy(
                messages = s.messages.map { m ->
                    if (m.id == messageId && m.actionStatus == ActionStatus.PENDING) {
                        m.copy(actionStatus = ActionStatus.CANCELLED, actionError = null)
                    } else {
                        m
                    }
                },
            )
        }
    }

    /* ------------------------------ Bóc JSON ------------------------------- */

    private fun parseSources(array: JSONArray?): List<ChatSource> {
        if (array == null) return emptyList()
        val out = mutableListOf<ChatSource>()
        for (i in 0 until array.length()) {
            val s = array.optJSONObject(i) ?: continue
            val title = s.optString("document_title").ifBlank { s.optString("title") }
                .ifBlank { s.optString("document") }.ifBlank { "Tài liệu nội bộ" }
            val page = when {
                s.has("page_no") && !s.isNull("page_no") -> s.optInt("page_no")
                s.has("page") && !s.isNull("page") -> s.optInt("page")
                else -> null
            }
            val excerpt = s.optString("chunk_text").ifBlank { s.optString("excerpt") }
                .ifBlank { s.optString("text") }
            out.add(ChatSource(title = title, page = page, excerpt = excerpt))
        }
        return out
    }

    private fun parseWidget(obj: JSONObject?): ChatWidget? {
        if (obj == null) return null
        val metrics = mutableListOf<WidgetMetric>()
        val metricsArr = obj.optJSONArray("metrics")
        if (metricsArr != null) {
            for (i in 0 until metricsArr.length()) {
                val m = metricsArr.optJSONObject(i) ?: continue
                metrics.add(
                    WidgetMetric(
                        label = m.optString("label"),
                        value = m.optString("value"),
                        sub = m.optString("sub"),
                    ),
                )
            }
        }
        val bars = mutableListOf<WidgetBar>()
        val barsArr = obj.optJSONArray("bars")
        if (barsArr != null) {
            for (i in 0 until barsArr.length()) {
                val b = barsArr.optJSONObject(i) ?: continue
                bars.add(
                    WidgetBar(
                        label = b.optString("label"),
                        value = b.optString("value"),
                        pct = b.optInt("pct", 0),
                    ),
                )
            }
        }
        val tableObj = obj.optJSONObject("table")
        val table = if (tableObj != null) {
            val cols = mutableListOf<String>()
            val colsArr = tableObj.optJSONArray("columns")
            if (colsArr != null) {
                for (i in 0 until colsArr.length()) cols.add(colsArr.optString(i))
            }
            val rows = mutableListOf<List<String>>()
            val rowsArr = tableObj.optJSONArray("rows")
            if (rowsArr != null) {
                for (i in 0 until rowsArr.length()) {
                    val rArr = rowsArr.optJSONArray(i) ?: continue
                    val row = mutableListOf<String>()
                    for (j in 0 until rArr.length()) row.add(rArr.optString(j))
                    rows.add(row)
                }
            }
            if (cols.isNotEmpty() || rows.isNotEmpty()) WidgetTable(cols, rows) else null
        } else {
            null
        }
        val exportObj = obj.optJSONObject("export")
        val exportMeta = exportObj?.optString("dataset")?.takeIf { it.isNotBlank() }?.let { ds ->
            WidgetExport(
                dataset = ds,
                defaultFormat = exportObj.optString("defaultFormat").ifBlank { "excel" },
                month = if (exportObj.has("month") && !exportObj.isNull("month")) exportObj.optInt("month") else null,
                year = if (exportObj.has("year") && !exportObj.isNull("year")) exportObj.optInt("year") else null,
            )
        }
        if (metrics.isEmpty() && bars.isEmpty() && table == null && exportMeta == null) return null
        return ChatWidget(
            kind = obj.optString("kind").ifBlank { "analytics" },
            title = obj.optString("title"),
            subtitle = obj.optString("subtitle"),
            metrics = metrics,
            barsTitle = obj.optString("barsTitle"),
            bars = bars,
            tableTitle = obj.optString("tableTitle"),
            table = table,
            export = exportMeta,
        )
    }

    suspend fun loadExportPreviewHtml(
        dataset: String,
        format: String,
        month: Int?,
        year: Int?,
    ): Result<String> = runCatching {
        api.exportPreview(
            dataset = dataset,
            format = format,
            inline = 1,
            month = month,
            year = year,
        ).string()
    }.recoverCatching { e ->
        throw e.toApiException()
    }

    private fun parseAction(obj: JSONObject?): ChatAction? {
        if (obj == null) return null
        val type = obj.optString("type").takeIf { it.isNotBlank() } ?: return null
        val details = mutableListOf<ActionDetail>()
        val arr = obj.optJSONArray("details")
        if (arr != null) {
            for (i in 0 until arr.length()) {
                val d = arr.optJSONObject(i) ?: continue
                details.add(ActionDetail(d.optString("label"), d.optString("value")))
            }
        }
        val payload = obj.optJSONObject("payload")
        return ChatAction(
            type = type,
            title = obj.optString("title"),
            summary = obj.optString("summary"),
            details = details,
            payloadJson = payload?.toString() ?: "{}",
        )
    }

    class Factory(
        private val api: ChatApi,
        private val sessionStore: SessionStore,
    ) : ViewModelProvider.Factory {
        @Suppress("UNCHECKED_CAST")
        override fun <T : ViewModel> create(modelClass: Class<T>): T =
            ChatViewModel(api, sessionStore) as T
    }

    companion object {
        private val JSON_MEDIA_TYPE = "application/json; charset=utf-8".toMediaType()
        private val RETRIEVAL_MODES = setOf("hybrid_rerank", "hybrid", "embedding", "keyword", "none")
    }
}
