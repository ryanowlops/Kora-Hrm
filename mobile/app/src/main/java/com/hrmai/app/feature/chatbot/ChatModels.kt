package com.hrmai.app.feature.chatbot

/** Một nguồn trích dẫn hiển thị dưới câu trả lời của Kora AI. */
data class ChatSource(
    val title: String,
    val page: Int? = null,
    val excerpt: String = "",
)

/** 1 chỉ số KPI trên thẻ thống kê Kora AI (widget.metrics). */
data class WidgetMetric(
    val label: String,
    val value: String,
    val sub: String = "",
)

/** 1 thanh tiến độ ngang trên thẻ thống kê Kora AI (widget.bars). */
data class WidgetBar(
    val label: String,
    val value: String,
    val pct: Int = 0,
)

/** Bảng dữ liệu rút gọn trên thẻ thống kê Kora AI (widget.table). */
data class WidgetTable(
    val columns: List<String> = emptyList(),
    val rows: List<List<String>> = emptyList(),
)

/** Thông tin xuất/xem trước file Office gắn trên widget thống kê Kora AI. */
data class WidgetExport(
    val dataset: String,
    val defaultFormat: String = "excel",
    val month: Int? = null,
    val year: Int? = null,
)

/** Thẻ báo cáo phân tích trực tiếp (widget từ tool layer của Kora AI). */
data class ChatWidget(
    val kind: String = "analytics",
    val title: String = "",
    val subtitle: String = "",
    val metrics: List<WidgetMetric> = emptyList(),
    val barsTitle: String = "",
    val bars: List<WidgetBar> = emptyList(),
    val tableTitle: String = "",
    val table: WidgetTable? = null,
    val export: WidgetExport? = null,
)

/** 1 dòng chi tiết trên thẻ hành động (nhãn + giá trị, do server soạn sẵn). */
data class ActionDetail(
    val label: String,
    val value: String,
)

/**
 * Thẻ hành động Kora AI ĐỀ XUẤT (mode = "action"). ask chỉ đề xuất,
 * không thay đổi dữ liệu — thực thi qua POST chat/actions/execute sau
 * khi người dùng bấm xác nhận (2 bước an toàn, tuyệt đối không xoá dữ liệu).
 */
data class ChatAction(
    val type: String,
    val title: String,
    val summary: String = "",
    val details: List<ActionDetail> = emptyList(),
    val payloadJson: String = "{}",
) {
    /** Tiêu đề dự phòng theo type cho toàn bộ 11 hành động 2 bước. */
    val displayTitle: String
        get() = title.ifBlank {
            when (type) {
                "check_in" -> "Chấm công vào ca"
                "check_out" -> "Chấm công ra ca"
                "create_leave" -> "Soạn đơn nghỉ phép"
                "decide_leave" -> "Duyệt đơn nghỉ phép"
                "create_overtime" -> "Đăng ký làm thêm giờ (OT)"
                "create_kudos" -> "Gửi lời khen (Kudos)"
                "create_shift_swap" -> "Đề xuất đổi ca làm việc"
                "create_certificate" -> "Yêu cầu giấy xác nhận"
                "create_correction" -> "Khiếu nại / điều chỉnh chấm công"
                "create_announcement" -> "Đăng thông báo công ty"
                "generate_briefing" -> "Tạo báo cáo điều hành"
                else -> "Hành động chờ xác nhận"
            }
        }
}

/** Trạng thái vòng đời của 1 thẻ hành động trong luồng chat. */
enum class ActionStatus {
    PENDING,
    EXECUTING,
    DONE,
    FAILED,
    CANCELLED,
    HISTORY,
}

/** 1 lựa chọn mô hình AI trong khung chat Kora AI (từ GET chat/models). */
data class ChatModelOption(
    val id: String,
    val label: String,
    val subtitle: String = "",
    val tier: String = "default",
    val provider: String = "",
)

/** Tệp đính kèm tạm thời để gửi kèm câu hỏi cho Kora AI hoặc nạp KB. */
data class AttachedFile(
    val name: String,
    val mimeType: String,
    val bytes: ByteArray,
    val sizeLabel: String,
) {
    override fun equals(other: Any?): Boolean {
        if (this === other) return true
        if (other !is AttachedFile) return false
        return name == other.name && mimeType == other.mimeType && sizeLabel == other.sizeLabel && bytes.contentEquals(other.bytes)
    }

    override fun hashCode(): Int {
        var result = name.hashCode()
        result = 31 * result + mimeType.hashCode()
        result = 31 * result + sizeLabel.hashCode()
        result = 31 * result + bytes.contentHashCode()
        return result
    }
}

/** 1 mục bộ nhớ dài hạn cá nhân của Kora AI (từ GET chat/memories). */
data class AgentMemoryItem(
    val id: Int,
    val category: String = "preference",
    val content: String,
    val source: String = "auto",
)

/** 1 tin nhắn trong luồng hội thoại Kora AI. */
data class ChatMessage(
    val id: String,
    val fromUser: Boolean,
    val text: String = "",
    val sources: List<ChatSource> = emptyList(),
    val mode: String? = null,
    val retrievalMode: String? = null,
    val modelUsed: String? = null,
    val widget: ChatWidget? = null,
    val action: ChatAction? = null,
    val actionStatus: ActionStatus? = null,
    val actionError: String? = null,
    val isError: Boolean = false,
    val isTyping: Boolean = false,
    /** True chỉ với câu trả lời vừa nhận (chạy hiệu ứng gõ chữ mượt), false với lịch sử. */
    val isFresh: Boolean = false,
    val createdAt: String? = null,
)

data class ChatUiState(
    val messages: List<ChatMessage> = emptyList(),
    val historyLoading: Boolean = true,
    val historyError: String? = null,
    val sending: Boolean = false,
    val lastFailedQuestion: String? = null,
    val models: List<ChatModelOption> = emptyList(),
    val selectedModelId: String = "auto",
    val selectedEffort: String = "medium",
    val configuredModel: String = "",
    val attachedFile: AttachedFile? = null,
    val kbUploading: Boolean = false,
    val noticeMessage: String? = null,
    val memories: List<AgentMemoryItem> = emptyList(),
)
