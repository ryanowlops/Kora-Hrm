package com.hrmai.app.feature.chatbot

import android.net.Uri
import android.provider.OpenableColumns
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.withStyle
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.BarChart
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Description
import androidx.compose.material.icons.filled.ExpandLess
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material.icons.outlined.AttachFile
import androidx.compose.material.icons.outlined.AutoAwesome
import androidx.compose.material.icons.outlined.BookmarkBorder
import androidx.compose.material.icons.outlined.CloudUpload
import androidx.compose.material.icons.outlined.DeleteOutline
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.KeyboardArrowDown
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.ui.platform.LocalContext
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.onKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import com.hrmai.app.core.di.AppContainer
import com.hrmai.app.core.ui.AnimatedProgressBar
import com.hrmai.app.core.ui.ErrorState
import com.hrmai.app.core.ui.HrmCard
import com.hrmai.app.core.ui.KoraMascotAvatar
import com.hrmai.app.core.ui.LoadingState
import com.hrmai.app.core.ui.OfficePreviewDialog
import com.hrmai.app.core.ui.StatusChip
import com.hrmai.app.core.ui.listItemEnter
import com.hrmai.app.core.ui.pressable
import com.hrmai.app.core.ui.shimmerBrush
import com.hrmai.app.core.ui.theme.BorderGray
import com.hrmai.app.core.ui.theme.BrandBlue
import com.hrmai.app.core.ui.theme.BrandBlueSoft
import com.hrmai.app.core.ui.theme.CanvasGray
import com.hrmai.app.core.ui.theme.CharcoalPrimary
import com.hrmai.app.core.ui.theme.DangerRed
import com.hrmai.app.core.ui.theme.InkDark
import com.hrmai.app.core.ui.theme.InkMuted
import com.hrmai.app.core.ui.theme.SuccessGreen
import com.hrmai.app.core.ui.theme.SurfaceSubtle
import com.hrmai.app.core.util.Format
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.time.LocalDate
import java.util.Locale

private val THINKING_STEPS = listOf(
    "Đang phân tích câu hỏi…",
    "Truy vấn dữ liệu trực tiếp & quy chế…",
    "Tổng hợp câu trả lời cho bạn…",
)

private val RETRIEVAL_LABELS = mapOf(
    "hybrid_rerank" to "Lai + xếp hạng lại",
    "hybrid" to "Lai (vector + từ khoá)",
    "embedding" to "Vector",
    "keyword" to "Từ khoá",
)

private fun starterPromptsForRole(role: String?): List<String> = when (role) {
    "admin", "hr" -> listOf(
        "Báo cáo tổng hợp nhân sự công ty",
        "Phân tích rủi ro nghỉ việc hiện tại",
        "Hợp đồng nào sắp hết hạn?",
        "Thống kê chấm công hôm nay",
    )
    "manager" -> listOf(
        "Duyệt đơn nghỉ phép đang chờ của team tôi",
        "Rủi ro nghỉ việc trong phòng ban",
        "Hôm nay ai đang nghỉ hoặc đi muộn?",
        "Tôi còn bao nhiêu ngày phép?",
    )
    else -> listOf(
        "Chấm công vào ca giúp tôi",
        "Tôi còn bao nhiêu ngày phép năm?",
        "Phiếu lương tháng này của tôi",
        "Lịch làm việc & ca tuần này của tôi",
    )
}

@Composable
fun ChatbotRoute(container: AppContainer) {
    val vm: ChatViewModel = viewModel(
        factory = ChatViewModel.Factory(
            container.api(ChatApi::class.java),
            container.sessionStore,
        ),
    )
    val state by vm.state.collectAsState()
    val session by container.sessionStore.sessionFlow.collectAsState()
    ChatbotScreen(
        state = state,
        userName = session?.user?.fullName,
        userRole = session?.user?.role?.lowercase(),
        onSend = vm::send,
        onSelectModel = vm::selectModel,
        onSelectEffort = vm::selectEffort,
        onAttachFile = vm::attachFile,
        onClearAttachment = vm::clearAttachment,
        onUploadToKb = vm::uploadToKb,
        onAddMemory = vm::addMemory,
        onDeleteMemory = vm::deleteMemory,
        onClearMemories = vm::clearMemories,
        onRefreshMemories = vm::loadMemories,
        onClearNotice = vm::clearNotice,
        onRetryLast = vm::retryLast,
        onRetryHistory = vm::loadHistory,
        onConfirmAction = vm::confirmAction,
        onCancelAction = vm::cancelAction,
        onLoadExportPreview = vm::loadExportPreviewHtml,
    )
}

private fun readAttachedFile(context: android.content.Context, uri: Uri): AttachedFile? {
    val resolver = context.contentResolver
    var displayName = "tai-lieu"
    var sizeBytes = 0L
    resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE), null, null, null)?.use { c ->
        if (c.moveToFirst()) {
            val nIdx = c.getColumnIndex(OpenableColumns.DISPLAY_NAME)
            val sIdx = c.getColumnIndex(OpenableColumns.SIZE)
            if (nIdx >= 0 && !c.isNull(nIdx)) displayName = c.getString(nIdx)
            if (sIdx >= 0 && !c.isNull(sIdx)) sizeBytes = c.getLong(sIdx)
        }
    }
    val bytes = resolver.openInputStream(uri)?.use { it.readBytes() } ?: return null
    val actualSize = if (sizeBytes > 0) sizeBytes else bytes.size.toLong()
    val sizeLabel = when {
        actualSize < 1024 -> "$actualSize B"
        actualSize < 1024 * 1024 -> String.format(Locale.US, "%.1f KB", actualSize / 1024f)
        else -> String.format(Locale.US, "%.1f MB", actualSize / (1024f * 1024f))
    }
    val mime = resolver.getType(uri) ?: "application/octet-stream"
    return AttachedFile(name = displayName, mimeType = mime, bytes = bytes, sizeLabel = sizeLabel)
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun ChatbotScreen(
    state: ChatUiState,
    userName: String?,
    userRole: String?,
    onSend: (String) -> Unit,
    onSelectModel: (String) -> Unit,
    onSelectEffort: (String) -> Unit,
    onAttachFile: (AttachedFile) -> Unit,
    onClearAttachment: () -> Unit,
    onUploadToKb: (AttachedFile) -> Unit,
    onAddMemory: (String) -> Unit,
    onDeleteMemory: (Int) -> Unit,
    onClearMemories: () -> Unit,
    onRefreshMemories: () -> Unit,
    onClearNotice: () -> Unit,
    onRetryLast: () -> Unit,
    onRetryHistory: () -> Unit,
    onConfirmAction: (String) -> Unit,
    onCancelAction: (String) -> Unit,
    onLoadExportPreview: suspend (String, String, Int?, Int?) -> Result<String>,
) {
    val context = LocalContext.current
    var input by rememberSaveable { mutableStateOf("") }
    var showModelSheet by remember { mutableStateOf(false) }
    var showAttachSheet by remember { mutableStateOf(false) }
    var showMemorySheet by remember { mutableStateOf(false) }
    var memoryInput by remember { mutableStateOf("") }
    val listState = rememberLazyListState()
    val scope = rememberCoroutineScope()
    val canManageKb = userRole == "admin" || userRole == "hr"

    val attachLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.OpenDocument(),
    ) { uri ->
        if (uri != null) {
            readAttachedFile(context, uri)?.let(onAttachFile)
        }
    }
    val kbLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.OpenDocument(),
    ) { uri ->
        if (uri != null) {
            readAttachedFile(context, uri)?.let(onUploadToKb)
        }
    }

    val activeModel = state.models.firstOrNull { it.id == state.selectedModelId }
    val effortSuffix = when (state.selectedEffort) {
        "high" -> " · Cao"
        "low" -> " · Thấp"
        else -> ""
    }
    val baseModelLabel = when {
        activeModel != null -> activeModel.label
        state.configuredModel.isNotBlank() -> state.configuredModel
        else -> "Auto"
    }
    val activeModelLabel = "$baseModelLabel$effortSuffix"
    var previewExport by remember { mutableStateOf<WidgetExport?>(null) }
    var previewTitle by remember { mutableStateOf("") }
    var previewFormat by remember { mutableStateOf("excel") }
    var previewHtml by remember { mutableStateOf<String?>(null) }
    var previewLoading by remember { mutableStateOf(false) }
    var previewError by remember { mutableStateOf<String?>(null) }

    fun fetchPreview(exp: WidgetExport, fmt: String) {
        previewFormat = fmt
        previewLoading = true
        previewError = null
        scope.launch {
            onLoadExportPreview(exp.dataset, fmt, exp.month, exp.year)
                .onSuccess {
                    previewHtml = it
                    previewLoading = false
                }
                .onFailure { e ->
                    previewError = e.message ?: "Không tải được bản xem trước tài liệu."
                    previewLoading = false
                }
        }
    }

    val lastMsg = state.messages.lastOrNull()
    LaunchedEffect(state.messages.size, state.sending, lastMsg?.id, lastMsg?.isTyping, lastMsg?.text?.length) {
        if (state.messages.isEmpty()) return@LaunchedEffect
        val anchorIndex = state.messages.size
        val info = listState.layoutInfo
        val neverLaidOut = info.totalItemsCount == 0
        val lastVisibleIndex = info.visibleItemsInfo.lastOrNull()?.index ?: 0
        val nearBottom = lastVisibleIndex >= info.totalItemsCount - 3
        val shouldForceBottom = state.sending || lastMsg?.isTyping == true || lastMsg?.fromUser == true
        if (neverLaidOut) {
            listState.scrollToItem(anchorIndex)
        } else if (shouldForceBottom || nearBottom) {
            listState.animateScrollToItem(anchorIndex)
        }
    }

    fun submit(text: String) {
        val q = text.trim()
        if ((q.isEmpty() && state.attachedFile == null) || state.sending) return
        input = ""
        onSend(q)
    }

    Column(modifier = Modifier.fillMaxSize().background(CanvasGray).imePadding()) {
        ChatHeader(
            historyLoading = state.historyLoading,
            sending = state.sending,
            onRefresh = onRetryHistory,
        )
        Box(modifier = Modifier.weight(1f)) {
            when {
                state.historyLoading && state.messages.isEmpty() -> LoadingState()
                state.historyError != null && state.messages.isEmpty() -> ErrorState(
                    message = state.historyError,
                    onRetry = onRetryHistory,
                )
                state.messages.isEmpty() -> EmptyConversation(
                    userName = userName,
                    userRole = userRole,
                    onPick = { submit(it) },
                )
                else -> LazyColumn(
                    state = listState,
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(horizontal = 16.dp, vertical = 14.dp),
                    verticalArrangement = Arrangement.spacedBy(16.dp),
                ) {
                    itemsIndexed(state.messages, key = { _, it -> it.id }) { index, msg ->
                        MessageRow(
                            msg = msg,
                            isLast = index == state.messages.lastIndex,
                            showRetry = msg.isError && state.lastFailedQuestion != null && !state.sending,
                            onRetry = onRetryLast,
                            onConfirmAction = onConfirmAction,
                            onCancelAction = onCancelAction,
                            onPreviewExport = { title, exp ->
                                previewTitle = title.ifBlank { "Báo cáo Office" }
                                previewExport = exp
                                val initFmt = when (exp.defaultFormat.lowercase()) {
                                    "word", "doc" -> "word"
                                    "pdf", "html" -> "html"
                                    else -> "excel"
                                }
                                fetchPreview(exp, initFmt)
                            },
                        )
                    }
                    item(key = "bottom-anchor") {
                        Spacer(Modifier.height(4.dp))
                    }
                }
            }
        }
        HorizontalDivider(color = BorderGray)
        InputBar(
            input = input,
            onInputChange = { input = it },
            sending = state.sending,
            attachedFile = state.attachedFile,
            onClearAttachment = onClearAttachment,
            activeModelLabel = activeModelLabel,
            kbUploading = state.kbUploading,
            noticeMessage = state.noticeMessage,
            onClearNotice = onClearNotice,
            onOpenAttachSheet = { showAttachSheet = true },
            onOpenModelSheet = { showModelSheet = true },
            onSubmit = { submit(input) },
        )
    }

    if (showModelSheet) {
        val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
        ModalBottomSheet(
            onDismissRequest = { showModelSheet = false },
            sheetState = sheetState,
            containerColor = Color.White,
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 20.dp)
                    .padding(bottom = 28.dp),
            ) {
                Text(
                    text = "Mô hình",
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = FontWeight.SemiBold,
                    color = InkMuted,
                )
                Spacer(Modifier.height(8.dp))
                val items = state.models.ifEmpty {
                    listOf(
                        ChatModelOption("auto", state.configuredModel.ifBlank { "Auto" }, "Tự động", "auto", "kora"),
                        ChatModelOption("fast_path", "Fast-Path", "0 LLM · Tra DB tức thì", "fast", "kora"),
                    )
                }
                items.forEach { opt ->
                    val selected = opt.id == state.selectedModelId
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(12.dp))
                            .background(if (selected) BrandBlueSoft else Color.Transparent)
                            .clickable { onSelectModel(opt.id) }
                            .padding(horizontal = 12.dp, vertical = 12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Row(
                            modifier = Modifier.weight(1f),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            Text(
                                text = opt.label,
                                style = MaterialTheme.typography.titleSmall,
                                fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium,
                                color = if (selected) BrandBlue else InkDark,
                            )
                            if (opt.subtitle.isNotBlank()) {
                                Text(
                                    text = opt.subtitle,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = InkMuted,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                            }
                        }
                        if (selected) {
                            Icon(
                                imageVector = Icons.Filled.Check,
                                contentDescription = "Đang chọn",
                                tint = BrandBlue,
                                modifier = Modifier.size(18.dp),
                            )
                        }
                    }
                }

                Spacer(Modifier.height(10.dp))
                HorizontalDivider(color = BorderGray)
                Spacer(Modifier.height(14.dp))

                Text(
                    text = "Mức suy luận",
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = FontWeight.SemiBold,
                    color = InkMuted,
                )
                Spacer(Modifier.height(8.dp))
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(14.dp))
                        .background(SurfaceSubtle)
                        .padding(4.dp),
                    horizontalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    listOf(
                        "low" to "Thấp",
                        "medium" to "Vừa",
                        "high" to "Cao",
                    ).forEach { (id, label) ->
                        val active = state.selectedEffort == id
                        Box(
                            modifier = Modifier
                                .weight(1f)
                                .height(38.dp)
                                .clip(RoundedCornerShape(10.dp))
                                .background(if (active) CharcoalPrimary else Color.Transparent)
                                .clickable { onSelectEffort(id) },
                            contentAlignment = Alignment.Center,
                        ) {
                            Text(
                                text = label,
                                style = MaterialTheme.typography.labelLarge,
                                fontWeight = FontWeight.SemiBold,
                                color = if (active) Color.White else InkMuted,
                            )
                        }
                    }
                }
            }
        }
    }

    if (showAttachSheet) {
        val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
        ModalBottomSheet(
            onDismissRequest = { showAttachSheet = false },
            sheetState = sheetState,
            containerColor = Color.White,
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 20.dp)
                    .padding(bottom = 28.dp),
            ) {
                Text(
                    text = "Thêm tệp hoặc tài liệu",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.Bold,
                    color = InkDark,
                )
                Spacer(Modifier.height(14.dp))
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(14.dp))
                        .background(CanvasGray)
                        .border(1.dp, BorderGray, RoundedCornerShape(14.dp))
                        .clickable {
                            showAttachSheet = false
                            attachLauncher.launch(
                                arrayOf(
                                    "application/pdf",
                                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                    "application/msword",
                                    "application/vnd.ms-excel",
                                    "text/csv",
                                    "text/plain",
                                ),
                            )
                        }
                        .padding(14.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Box(
                        modifier = Modifier
                            .size(42.dp)
                            .clip(RoundedCornerShape(12.dp))
                            .background(BrandBlueSoft),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(
                            imageVector = Icons.Outlined.AttachFile,
                            contentDescription = null,
                            tint = BrandBlue,
                            modifier = Modifier.size(20.dp),
                        )
                    }
                    Spacer(Modifier.width(12.dp))
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = "Đính kèm tệp hỏi ngay",
                            style = MaterialTheme.typography.titleSmall,
                            fontWeight = FontWeight.SemiBold,
                            color = InkDark,
                        )
                        Text(
                            text = "PDF, Word, Excel, CSV, TXT (≤10MB)",
                            style = MaterialTheme.typography.bodySmall,
                            color = InkMuted,
                        )
                    }
                }
                if (canManageKb) {
                    Spacer(Modifier.height(10.dp))
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(14.dp))
                            .background(CanvasGray)
                            .border(1.dp, BorderGray, RoundedCornerShape(14.dp))
                            .clickable {
                                showAttachSheet = false
                                kbLauncher.launch(arrayOf("application/pdf", "text/plain"))
                            }
                            .padding(14.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Box(
                            modifier = Modifier
                                .size(42.dp)
                                .clip(RoundedCornerShape(12.dp))
                                .background(SurfaceSubtle),
                            contentAlignment = Alignment.Center,
                        ) {
                            Icon(
                                imageVector = Icons.Outlined.CloudUpload,
                                contentDescription = null,
                                tint = InkDark,
                                modifier = Modifier.size(20.dp),
                            )
                        }
                        Spacer(Modifier.width(12.dp))
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = "Nạp vào Kho tri thức (KB)",
                                style = MaterialTheme.typography.titleSmall,
                                fontWeight = FontWeight.SemiBold,
                                color = InkDark,
                            )
                            Text(
                                text = "Lưu quy chế PDF/TXT để toàn công ty tra cứu",
                                style = MaterialTheme.typography.bodySmall,
                                color = InkMuted,
                            )
                        }
                    }
                }
                Spacer(Modifier.height(10.dp))
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(14.dp))
                        .background(CanvasGray)
                        .border(1.dp, BorderGray, RoundedCornerShape(14.dp))
                        .clickable {
                            showAttachSheet = false
                            onRefreshMemories()
                            showMemorySheet = true
                        }
                        .padding(14.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Box(
                        modifier = Modifier
                            .size(42.dp)
                            .clip(RoundedCornerShape(12.dp))
                            .background(SurfaceSubtle),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(
                            imageVector = Icons.Outlined.BookmarkBorder,
                            contentDescription = null,
                            tint = InkDark,
                            modifier = Modifier.size(20.dp),
                        )
                    }
                    Spacer(Modifier.width(12.dp))
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = if (state.memories.isNotEmpty()) {
                                "Bộ nhớ dài hạn (${state.memories.size})"
                            } else {
                                "Bộ nhớ dài hạn"
                            },
                            style = MaterialTheme.typography.titleSmall,
                            fontWeight = FontWeight.SemiBold,
                            color = InkDark,
                        )
                        Text(
                            text = "Kora ghi nhớ sở thích & thói quen của bạn",
                            style = MaterialTheme.typography.bodySmall,
                            color = InkMuted,
                        )
                    }
                }
            }
        }
    }

    if (showMemorySheet) {
        val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
        ModalBottomSheet(
            onDismissRequest = { showMemorySheet = false },
            sheetState = sheetState,
            containerColor = Color.White,
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 20.dp)
                    .padding(bottom = 28.dp),
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Text(
                        text = "Bộ nhớ dài hạn",
                        style = MaterialTheme.typography.titleMedium,
                        fontWeight = FontWeight.Bold,
                        color = InkDark,
                    )
                    if (state.memories.isNotEmpty()) {
                        TextButton(onClick = onClearMemories) {
                            Text("Xoá tất cả", color = DangerRed)
                        }
                    }
                }
                Text(
                    text = "Áp dụng tự động ở các lượt chat sau. Nhắn \"Hãy nhớ rằng…\" để thêm nhanh.",
                    style = MaterialTheme.typography.bodySmall,
                    color = InkMuted,
                )
                Spacer(Modifier.height(12.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Box(
                        modifier = Modifier
                            .weight(1f)
                            .clip(RoundedCornerShape(14.dp))
                            .background(CanvasGray)
                            .border(1.dp, BorderGray, RoundedCornerShape(14.dp))
                            .padding(horizontal = 12.dp, vertical = 11.dp),
                    ) {
                        BasicTextField(
                            value = memoryInput,
                            onValueChange = { memoryInput = it },
                            textStyle = MaterialTheme.typography.bodyMedium.copy(color = InkDark),
                            cursorBrush = SolidColor(BrandBlue),
                            singleLine = true,
                            decorationBox = { inner ->
                                if (memoryInput.isEmpty()) {
                                    Text(
                                        text = "VD: Luôn trả lời ngắn gọn…",
                                        style = MaterialTheme.typography.bodyMedium,
                                        color = InkMuted,
                                    )
                                }
                                inner()
                            },
                        )
                    }
                    Button(
                        onClick = {
                            val txt = memoryInput.trim()
                            if (txt.isNotEmpty()) {
                                onAddMemory(txt)
                                memoryInput = ""
                            }
                        },
                        enabled = memoryInput.isNotBlank(),
                        colors = ButtonDefaults.buttonColors(containerColor = CharcoalPrimary),
                        shape = RoundedCornerShape(12.dp),
                    ) {
                        Text("Lưu")
                    }
                }
                Spacer(Modifier.height(14.dp))
                if (state.memories.isEmpty()) {
                    Text(
                        text = "Chưa có ghi nhớ dài hạn nào.",
                        style = MaterialTheme.typography.bodySmall,
                        color = InkMuted,
                        modifier = Modifier.padding(vertical = 16.dp),
                    )
                } else {
                    state.memories.forEach { mem ->
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(bottom = 8.dp)
                                .clip(RoundedCornerShape(12.dp))
                                .background(CanvasGray)
                                .border(1.dp, BorderGray, RoundedCornerShape(12.dp))
                                .padding(start = 12.dp, top = 8.dp, bottom = 8.dp, end = 4.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(
                                    text = mem.content,
                                    style = MaterialTheme.typography.bodySmall,
                                    color = InkDark,
                                )
                                Text(
                                    text = when (mem.source) {
                                        "auto" -> "Tự động học"
                                        "explicit" -> "Từ tin nhắn"
                                        else -> "Thêm tay"
                                    },
                                    style = MaterialTheme.typography.labelSmall,
                                    color = InkMuted,
                                )
                            }
                            IconButton(
                                onClick = { onDeleteMemory(mem.id) },
                                modifier = Modifier.size(34.dp),
                            ) {
                                Icon(
                                    imageVector = Icons.Outlined.DeleteOutline,
                                    contentDescription = "Xoá ghi nhớ",
                                    tint = InkMuted,
                                    modifier = Modifier.size(18.dp),
                                )
                            }
                        }
                    }
                }
            }
        }
    }

    previewExport?.let { exp ->
        OfficePreviewDialog(
            title = previewTitle,
            htmlContent = previewHtml,
            loading = previewLoading,
            error = previewError,
            formatTabs = listOf(
                "excel" to "Excel",
                "word" to "Word",
                "html" to "Bản in A4",
            ),
            selectedFormat = previewFormat,
            onSelectFormat = { fmt -> fetchPreview(exp, fmt) },
            onRetry = { fetchPreview(exp, previewFormat) },
            onDismiss = {
                previewExport = null
                previewHtml = null
                previewError = null
            },
        )
    }
}

/* --------------------------------- Header --------------------------------- */

@Composable
private fun ChatHeader(
    historyLoading: Boolean,
    sending: Boolean,
    onRefresh: () -> Unit,
) {
    Column(modifier = Modifier.fillMaxWidth().background(CanvasGray)) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            KoraMascotAvatar(
                sizeDp = 32,
                thinking = sending,
                showOnlineDot = false,
            )
            Spacer(Modifier.width(10.dp))
            Row(
                modifier = Modifier.weight(1f),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Text(
                    text = "Kora AI",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.Bold,
                    color = InkDark,
                )
                AnimatedVisibility(visible = sending) {
                    Text(
                        text = "Đang trả lời…",
                        style = MaterialTheme.typography.labelSmall,
                        color = BrandBlue,
                    )
                }
            }
            IconButton(
                onClick = onRefresh,
                enabled = !historyLoading && !sending,
                modifier = Modifier.size(36.dp),
            ) {
                Icon(
                    imageVector = Icons.Filled.Refresh,
                    contentDescription = "Đồng bộ lịch sử",
                    tint = InkMuted,
                    modifier = Modifier.size(20.dp),
                )
            }
        }
        HorizontalDivider(color = BorderGray.copy(alpha = 0.7f))
    }
}

/* ------------------------------ Hội thoại trống ---------------------------- */

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun EmptyConversation(
    userName: String?,
    userRole: String?,
    onPick: (String) -> Unit,
) {
    val firstName = userName?.trim()?.split(" ")?.lastOrNull()?.takeIf { it.isNotBlank() }
    val prompts = remember(userRole) { starterPromptsForRole(userRole) }

    Column(
        modifier = Modifier.fillMaxSize().padding(horizontal = 24.dp, vertical = 20.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        KoraMascotAvatar(
            sizeDp = 76,
            showOnlineDot = true,
            modifier = Modifier.listItemEnter(0),
        )
        Spacer(Modifier.height(14.dp))
        Text(
            text = if (firstName != null) "Chào $firstName, Kora giúp gì được?"
            else "Chào bạn, Kora giúp gì được?",
            style = MaterialTheme.typography.titleMedium,
            fontWeight = FontWeight.Bold,
            color = InkDark,
            textAlign = TextAlign.Center,
            modifier = Modifier.listItemEnter(1),
        )
        Spacer(Modifier.height(6.dp))
        Text(
            text = "Hỏi quy chế, tra số liệu trực tiếp hoặc yêu cầu chấm công, xin phép 2 bước.",
            style = MaterialTheme.typography.bodySmall,
            color = InkMuted,
            textAlign = TextAlign.Center,
            modifier = Modifier.listItemEnter(2),
        )
        Spacer(Modifier.height(18.dp))
        FlowRow(
            horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterHorizontally),
            verticalArrangement = Arrangement.spacedBy(8.dp),
            modifier = Modifier.listItemEnter(3),
        ) {
            prompts.forEach { s ->
                SuggestionChip(text = s, onClick = { onPick(s) })
            }
        }
    }
}

/* ------------------------------- Hàng gợi ý -------------------------------- */

@Composable
private fun SuggestionChip(
    text: String,
    enabled: Boolean = true,
    accent: Boolean = false,
    onClick: () -> Unit,
) {
    Box(
        modifier = Modifier
            .clip(RoundedCornerShape(50))
            .background(if (accent) BrandBlueSoft else CanvasGray)
            .border(
                width = 1.dp,
                color = if (accent) BrandBlue.copy(alpha = 0.45f) else BorderGray,
                shape = RoundedCornerShape(50),
            )
            .then(if (enabled) Modifier.pressable(onClick) else Modifier)
            .padding(horizontal = 12.dp, vertical = 7.dp),
    ) {
        Text(
            text = text,
            style = MaterialTheme.typography.labelMedium,
            color = if (accent) BrandBlue else InkDark,
            fontWeight = if (accent) FontWeight.SemiBold else FontWeight.Medium,
            maxLines = 1,
        )
    }
}

/* -------------------------------- Ô nhập ---------------------------------- */

@Composable
private fun InputBar(
    input: String,
    onInputChange: (String) -> Unit,
    sending: Boolean,
    attachedFile: AttachedFile?,
    onClearAttachment: () -> Unit,
    activeModelLabel: String,
    kbUploading: Boolean,
    noticeMessage: String?,
    onClearNotice: () -> Unit,
    onOpenAttachSheet: () -> Unit,
    onOpenModelSheet: () -> Unit,
    onSubmit: () -> Unit,
) {
    val canSend = (input.isNotBlank() || attachedFile != null) && !sending
    val sendScale by animateFloatAsState(
        targetValue = if (canSend) 1f else 0.92f,
        animationSpec = spring(
            dampingRatio = Spring.DampingRatioMediumBouncy,
            stiffness = Spring.StiffnessMedium,
        ),
        label = "sendBtnScale",
    )
    Surface(color = CanvasGray, shadowElevation = 0.dp) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 12.dp, vertical = 8.dp),
        ) {
            AnimatedVisibility(visible = noticeMessage != null) {
                noticeMessage?.let { msg ->
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(bottom = 6.dp)
                            .clip(RoundedCornerShape(10.dp))
                            .background(BrandBlueSoft)
                            .padding(horizontal = 10.dp, vertical = 6.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            text = msg,
                            style = MaterialTheme.typography.labelSmall,
                            color = BrandBlue,
                            modifier = Modifier.weight(1f),
                            maxLines = 2,
                        )
                        IconButton(
                            onClick = onClearNotice,
                            modifier = Modifier.size(24.dp),
                        ) {
                            Icon(
                                imageVector = Icons.Filled.Close,
                                contentDescription = "Đóng",
                                tint = BrandBlue,
                                modifier = Modifier.size(14.dp),
                            )
                        }
                    }
                }
            }

            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(22.dp))
                    .background(Color.White)
                    .border(1.dp, BorderGray, RoundedCornerShape(22.dp))
                    .padding(horizontal = 14.dp, vertical = 10.dp),
            ) {
                AnimatedVisibility(visible = attachedFile != null) {
                    attachedFile?.let { file ->
                        Row(
                            modifier = Modifier
                                .padding(bottom = 8.dp)
                                .clip(RoundedCornerShape(10.dp))
                                .background(CanvasGray)
                                .border(1.dp, BorderGray, RoundedCornerShape(10.dp))
                                .padding(horizontal = 10.dp, vertical = 6.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Icon(
                                imageVector = Icons.Filled.Description,
                                contentDescription = null,
                                tint = BrandBlue,
                                modifier = Modifier.size(14.dp),
                            )
                            Spacer(Modifier.width(6.dp))
                            Text(
                                text = "${file.name} · ${file.sizeLabel}",
                                style = MaterialTheme.typography.labelSmall,
                                fontWeight = FontWeight.Medium,
                                color = InkDark,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                                modifier = Modifier.weight(1f, fill = false),
                            )
                            Spacer(Modifier.width(6.dp))
                            Icon(
                                imageVector = Icons.Filled.Close,
                                contentDescription = "Gỡ tệp",
                                tint = InkMuted,
                                modifier = Modifier
                                    .size(15.dp)
                                    .clickable(onClick = onClearAttachment),
                            )
                        }
                    }
                }

                BasicTextField(
                    value = input,
                    onValueChange = onInputChange,
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(vertical = 2.dp)
                        .onKeyEvent { event ->
                            if (event.key == Key.Enter && event.type == KeyEventType.KeyUp) {
                                onSubmit()
                                true
                            } else {
                                false
                            }
                        },
                    textStyle = MaterialTheme.typography.bodyMedium.copy(color = InkDark),
                    cursorBrush = SolidColor(BrandBlue),
                    maxLines = 4,
                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
                    keyboardActions = KeyboardActions(onSend = { onSubmit() }),
                    decorationBox = { innerTextField ->
                        Box(modifier = Modifier.fillMaxWidth()) {
                            if (input.isEmpty()) {
                                Text(
                                    text = if (attachedFile != null) "Hỏi về tệp đính kèm…" else "Nhắn cho Kora…",
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = InkMuted,
                                )
                            }
                            innerTextField()
                        }
                    },
                )

                Spacer(Modifier.height(10.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Box(
                            modifier = Modifier
                                .size(34.dp)
                                .clip(CircleShape)
                                .background(SurfaceSubtle)
                                .pressable(onOpenAttachSheet),
                            contentAlignment = Alignment.Center,
                        ) {
                            Icon(
                                imageVector = Icons.Rounded.Add,
                                contentDescription = "Thêm tệp hoặc tài liệu",
                                tint = InkDark,
                                modifier = Modifier.size(19.dp),
                            )
                        }
                        if (kbUploading) {
                            CircularProgressIndicator(
                                modifier = Modifier.size(16.dp),
                                strokeWidth = 2.dp,
                                color = BrandBlue,
                            )
                        }
                    }

                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Row(
                            modifier = Modifier
                                .height(34.dp)
                                .clip(RoundedCornerShape(50))
                                .background(SurfaceSubtle)
                                .clickable(onClick = onOpenModelSheet)
                                .padding(horizontal = 10.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Icon(
                                imageVector = Icons.Outlined.AutoAwesome,
                                contentDescription = null,
                                tint = BrandBlue,
                                modifier = Modifier.size(13.dp),
                            )
                            Spacer(Modifier.width(4.dp))
                            Text(
                                text = activeModelLabel,
                                style = MaterialTheme.typography.labelSmall,
                                fontWeight = FontWeight.Medium,
                                color = InkDark,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                                modifier = Modifier.widthIn(max = 190.dp),
                            )
                            Icon(
                                imageVector = Icons.Rounded.KeyboardArrowDown,
                                contentDescription = "Chọn mô hình",
                                tint = InkMuted,
                                modifier = Modifier.size(14.dp),
                            )
                        }

                        IconButton(
                            onClick = onSubmit,
                            enabled = canSend,
                            modifier = Modifier
                                .size(34.dp)
                                .graphicsLayer { scaleX = sendScale; scaleY = sendScale }
                                .clip(CircleShape)
                                .background(if (canSend) CharcoalPrimary else Color(0xFFDAD9D0)),
                        ) {
                            Icon(
                                imageVector = Icons.AutoMirrored.Filled.Send,
                                contentDescription = "Gửi câu hỏi",
                                tint = if (canSend) Color.White else InkMuted,
                                modifier = Modifier.size(16.dp),
                            )
                        }
                    }
                }
            }
        }
    }
}

/* -------------------------------- Tin nhắn --------------------------------- */

@Composable
private fun MessageRow(
    msg: ChatMessage,
    isLast: Boolean,
    showRetry: Boolean,
    onRetry: () -> Unit,
    onConfirmAction: (String) -> Unit,
    onCancelAction: (String) -> Unit,
    onPreviewExport: (String, WidgetExport) -> Unit,
) {
    if (msg.fromUser) {
        Row(
            modifier = Modifier.fillMaxWidth().listItemEnter(0),
            horizontalArrangement = Arrangement.End,
            verticalAlignment = Alignment.Top,
        ) {
            Column(
                horizontalAlignment = Alignment.End,
                modifier = Modifier.widthIn(max = 310.dp),
            ) {
                Box(
                    modifier = Modifier
                        .clip(
                            RoundedCornerShape(
                                topStart = 18.dp,
                                topEnd = 18.dp,
                                bottomStart = 18.dp,
                                bottomEnd = 4.dp,
                            ),
                        )
                        .background(CharcoalPrimary)
                        .padding(horizontal = 14.dp, vertical = 10.dp),
                ) {
                    Text(
                        text = msg.text,
                        style = MaterialTheme.typography.bodyMedium,
                        color = Color.White,
                    )
                }
                if (isLast) TimeLabel(msg.createdAt, alignEnd = true)
            }
        }
    } else {
        Column(
            modifier = Modifier.fillMaxWidth().listItemEnter(0),
            horizontalAlignment = Alignment.Start,
        ) {
            when {
                msg.isTyping -> AgentThinkingCard()
                msg.isError -> {
                    Box(
                        modifier = Modifier
                            .clip(RoundedCornerShape(14.dp))
                            .background(Color(0xFFFFF1F2))
                            .border(1.dp, Color(0xFFFECDD3), RoundedCornerShape(14.dp))
                            .padding(horizontal = 14.dp, vertical = 10.dp),
                    ) {
                        Text(
                            text = msg.text,
                            style = MaterialTheme.typography.bodyMedium,
                            color = DangerRed,
                        )
                    }
                    if (showRetry) {
                        TextButton(
                            onClick = onRetry,
                            contentPadding = PaddingValues(horizontal = 4.dp, vertical = 2.dp),
                        ) {
                            Text("Thử gửi lại", color = BrandBlue)
                        }
                    }
                }
                else -> {
                    RevealBotText(
                        fullText = msg.text,
                        animate = msg.isFresh,
                    )
                    if (msg.widget != null) {
                        Spacer(Modifier.height(10.dp))
                        ChatAnalyticsCard(
                            widget = msg.widget,
                            onPreviewExport = onPreviewExport,
                        )
                    }
                    if (msg.sources.isNotEmpty()) {
                        SourcesSection(sources = msg.sources)
                    }
                    if (msg.action != null) {
                        Spacer(Modifier.height(10.dp))
                        ActionCard(
                            msg = msg,
                            onConfirm = { onConfirmAction(msg.id) },
                            onCancel = { onCancelAction(msg.id) },
                        )
                    }
                    ModeRow(msg, showTime = isLast)
                }
            }
        }
    }
}

private fun formatBotMarkdown(raw: String): AnnotatedString {
    val lines = raw.replace("\r\n", "\n").split("\n")
    return buildAnnotatedString {
        lines.forEachIndexed { lineIdx, origLine ->
            if (lineIdx > 0) append('\n')
            val line = if (origLine.trimStart().startsWith("- ")) {
                origLine.replaceFirst("- ", "• ")
            } else {
                origLine
            }
            var idx = 0
            while (idx < line.length) {
                val start = line.indexOf("**", idx)
                if (start == -1) {
                    append(line.substring(idx))
                    break
                }
                val end = line.indexOf("**", start + 2)
                if (end == -1) {
                    append(line.substring(idx))
                    break
                }
                append(line.substring(idx, start))
                withStyle(SpanStyle(fontWeight = FontWeight.SemiBold, color = InkDark)) {
                    append(line.substring(start + 2, end))
                }
                idx = end + 2
            }
        }
    }
}

/** Gõ chữ mượt cho câu trả lời vừa nhận (lịch sử hiện ngay không trễ). */
@Composable
private fun RevealBotText(fullText: String, animate: Boolean) {
    val formatted = remember(fullText) { formatBotMarkdown(fullText) }
    if (!animate || formatted.length <= 12) {
        Text(
            text = formatted,
            style = MaterialTheme.typography.bodyMedium,
            color = InkDark,
        )
        return
    }
    var shownCount by remember(fullText) { mutableIntStateOf(0) }
    LaunchedEffect(fullText) {
        val step = (formatted.length / 40).coerceIn(4, 18)
        while (shownCount < formatted.length) {
            shownCount = (shownCount + step).coerceAtMost(formatted.length)
            delay(16L)
        }
    }
    val finished = shownCount >= formatted.length
    Text(
        text = if (finished) formatted else buildAnnotatedString {
            append(formatted.subSequence(0, shownCount))
            append("▌")
        },
        style = MaterialTheme.typography.bodyMedium,
        color = InkDark,
    )
}

@Composable
private fun TimeLabel(raw: String?, alignEnd: Boolean) {
    val parsed = Format.parseDateTime(raw) ?: return
    val label = if (parsed.toLocalDate() == LocalDate.now(Format.ICT)) {
        Format.time(raw)
    } else {
        Format.dateTime(raw)
    }
    Text(
        text = label,
        style = MaterialTheme.typography.labelSmall,
        color = InkMuted,
        modifier = Modifier.fillMaxWidth().padding(top = 3.dp),
        textAlign = if (alignEnd) TextAlign.End else TextAlign.Start,
    )
}

/* ------------------------- Thẻ "Kora đang xử lý" -------------------------- */

@Composable
private fun AgentThinkingCard() {
    var stepIndex by remember { mutableIntStateOf(0) }
    var elapsedTenths by remember { mutableIntStateOf(0) }

    LaunchedEffect(Unit) {
        while (true) {
            delay(100L)
            elapsedTenths++
            if (elapsedTenths % 16 == 0) {
                stepIndex = (stepIndex + 1) % THINKING_STEPS.size
            }
        }
    }

    val shape = RoundedCornerShape(
        topStart = 4.dp,
        topEnd = 18.dp,
        bottomStart = 18.dp,
        bottomEnd = 18.dp,
    )
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(shape)
            .background(Color.White)
            .border(1.dp, BorderGray, shape)
            .padding(horizontal = 14.dp, vertical = 12.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            AnimatedContent(
                targetState = THINKING_STEPS[stepIndex],
                transitionSpec = {
                    (fadeIn() + slideInVertically { it / 2 }) togetherWith fadeOut()
                },
                label = "thinkingStep",
                modifier = Modifier.weight(1f),
            ) { label ->
                Text(
                    text = label,
                    style = MaterialTheme.typography.bodySmall,
                    fontWeight = FontWeight.Medium,
                    color = InkDark,
                )
            }
            Spacer(Modifier.width(8.dp))
            Text(
                text = String.format(Locale.US, "%.1fs", elapsedTenths / 10f),
                style = MaterialTheme.typography.labelSmall,
                color = BrandBlue,
                fontWeight = FontWeight.SemiBold,
            )
        }
        Spacer(Modifier.height(8.dp))
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(6.dp)
                .clip(RoundedCornerShape(50))
                .background(shimmerBrush()),
        )
    }
}

/* ----------------------- Thẻ Báo cáo Phân tích (Widget) -------------------- */

@Composable
private fun ChatAnalyticsCard(
    widget: ChatWidget,
    onPreviewExport: (String, WidgetExport) -> Unit,
) {
    HrmCard(
        modifier = Modifier.fillMaxWidth().listItemEnter(0),
        contentPadding = PaddingValues(14.dp),
    ) {
        Column(modifier = Modifier.fillMaxWidth()) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Box(
                    modifier = Modifier
                        .size(30.dp)
                        .clip(RoundedCornerShape(8.dp))
                        .background(BrandBlueSoft),
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(
                        imageVector = Icons.Filled.BarChart,
                        contentDescription = null,
                        tint = BrandBlue,
                        modifier = Modifier.size(18.dp),
                    )
                }
                Spacer(Modifier.width(8.dp))
                Column(modifier = Modifier.weight(1f)) {
                    if (widget.title.isNotBlank()) {
                        Text(
                            text = widget.title,
                            style = MaterialTheme.typography.titleSmall,
                            fontWeight = FontWeight.SemiBold,
                            color = InkDark,
                        )
                    }
                    if (widget.subtitle.isNotBlank()) {
                        Text(
                            text = widget.subtitle,
                            style = MaterialTheme.typography.bodySmall,
                            color = InkMuted,
                        )
                    }
                }
            }

            // 1. Lưới KPI (2 cột gọn gàng)
            if (widget.metrics.isNotEmpty()) {
                Spacer(Modifier.height(12.dp))
                widget.metrics.chunked(2).forEachIndexed { rowIdx, pair ->
                    if (rowIdx > 0) Spacer(Modifier.height(8.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        pair.forEach { m ->
                            Column(
                                modifier = Modifier
                                    .weight(1f)
                                    .clip(RoundedCornerShape(12.dp))
                                    .background(CanvasGray)
                                    .border(1.dp, BorderGray, RoundedCornerShape(12.dp))
                                    .padding(horizontal = 10.dp, vertical = 8.dp),
                            ) {
                                Text(
                                    text = m.label,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = InkMuted,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                                Spacer(Modifier.height(2.dp))
                                Text(
                                    text = m.value,
                                    style = MaterialTheme.typography.titleMedium,
                                    fontWeight = FontWeight.Bold,
                                    color = InkDark,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                                if (m.sub.isNotBlank()) {
                                    Text(
                                        text = m.sub,
                                        style = MaterialTheme.typography.labelSmall,
                                        color = InkMuted,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis,
                                    )
                                }
                            }
                        }
                        if (pair.size == 1) Spacer(Modifier.weight(1f))
                    }
                }
            }

            // 2. Thanh tiến độ chạy mượt bằng spring
            if (widget.bars.isNotEmpty()) {
                Spacer(Modifier.height(12.dp))
                if (widget.barsTitle.isNotBlank()) {
                    Text(
                        text = widget.barsTitle,
                        style = MaterialTheme.typography.labelMedium,
                        fontWeight = FontWeight.SemiBold,
                        color = InkMuted,
                    )
                    Spacer(Modifier.height(6.dp))
                }
                widget.bars.forEachIndexed { i, bar ->
                    if (i > 0) Spacer(Modifier.height(8.dp))
                    Column(modifier = Modifier.fillMaxWidth()) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                        ) {
                            Text(
                                text = bar.label,
                                style = MaterialTheme.typography.bodySmall,
                                color = InkDark,
                                modifier = Modifier.weight(1f),
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                            Spacer(Modifier.width(8.dp))
                            Text(
                                text = bar.value,
                                style = MaterialTheme.typography.labelMedium,
                                fontWeight = FontWeight.SemiBold,
                                color = BrandBlue,
                            )
                        }
                        Spacer(Modifier.height(4.dp))
                        AnimatedProgressBar(
                            progress = (bar.pct.coerceIn(0, 100)) / 100f,
                            color = if (i == 0) BrandBlue else Color(0xFF334155),
                        )
                    }
                }
            }

            // 3. Bảng dữ liệu thu gọn mặc định để không chiếm hết màn hình
            val table = widget.table
            if (table != null && table.rows.isNotEmpty()) {
                var tableExpanded by remember(widget.tableTitle, table.rows.size) { mutableStateOf(false) }
                Spacer(Modifier.height(10.dp))
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(10.dp))
                        .background(CanvasGray)
                        .clickable { tableExpanded = !tableExpanded }
                        .padding(horizontal = 10.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Text(
                        text = if (tableExpanded) "Ẩn bảng chi tiết" else "Xem bảng chi tiết (${table.rows.size} dòng)",
                        style = MaterialTheme.typography.labelMedium,
                        fontWeight = FontWeight.Medium,
                        color = InkDark,
                    )
                    Icon(
                        imageVector = if (tableExpanded) Icons.Filled.ExpandLess else Icons.Filled.ExpandMore,
                        contentDescription = null,
                        tint = InkMuted,
                        modifier = Modifier.size(18.dp),
                    )
                }
                AnimatedVisibility(
                    visible = tableExpanded,
                    enter = fadeIn() + expandVertically(),
                    exit = fadeOut() + shrinkVertically(),
                ) {
                    Column(
                        modifier = Modifier
                            .padding(top = 6.dp)
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(10.dp))
                            .border(1.dp, BorderGray, RoundedCornerShape(10.dp)),
                    ) {
                        if (table.columns.isNotEmpty()) {
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .background(CanvasGray)
                                    .padding(horizontal = 8.dp, vertical = 6.dp),
                            ) {
                                table.columns.take(4).forEach { col ->
                                    Text(
                                        text = col,
                                        style = MaterialTheme.typography.labelSmall,
                                        fontWeight = FontWeight.SemiBold,
                                        color = InkMuted,
                                        modifier = Modifier.weight(1f),
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis,
                                    )
                                }
                            }
                        }
                        table.rows.take(6).forEachIndexed { rIdx, row ->
                            HorizontalDivider(color = BorderGray)
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .background(if (rIdx % 2 == 1) CanvasGray.copy(alpha = 0.5f) else Color.White)
                                    .padding(horizontal = 8.dp, vertical = 6.dp),
                            ) {
                                row.take(4).forEach { rawCell ->
                                    val cell = when (rawCell.lowercase()) {
                                        "working" -> "Đang làm"
                                        "probation" -> "Thử việc"
                                        "resigned" -> "Đã nghỉ"
                                        "on_leave" -> "Nghỉ phép"
                                        else -> rawCell
                                    }
                                    Text(
                                        text = cell,
                                        style = MaterialTheme.typography.bodySmall,
                                        color = InkDark,
                                        modifier = Modifier.weight(1f),
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis,
                                    )
                                }
                            }
                        }
                    }
                }
            }

            // 4. Xem trực tiếp báo cáo Office (Excel / Word / Bản in A4) ngay trong app
            val exp = widget.export
            if (exp != null) {
                Spacer(Modifier.height(10.dp))
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(38.dp)
                        .clip(RoundedCornerShape(10.dp))
                        .background(BrandBlueSoft)
                        .clickable { onPreviewExport(widget.title, exp) },
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.Center,
                ) {
                    Icon(
                        imageVector = Icons.Filled.Visibility,
                        contentDescription = null,
                        tint = BrandBlue,
                        modifier = Modifier.size(16.dp),
                    )
                    Spacer(Modifier.width(6.dp))
                    Text(
                        text = "Xem bản Excel / Word / A4",
                        style = MaterialTheme.typography.labelMedium,
                        fontWeight = FontWeight.SemiBold,
                        color = BrandBlue,
                    )
                }
            }
        }
    }
}

/* ------------------------------- Nguồn trích dẫn --------------------------- */

@Composable
private fun SourcesSection(sources: List<ChatSource>) {
    var expanded by remember { mutableStateOf(false) }
    Column(modifier = Modifier.padding(top = 8.dp)) {
        Row(
            modifier = Modifier
                .clip(RoundedCornerShape(8.dp))
                .clickable { expanded = !expanded }
                .padding(horizontal = 4.dp, vertical = 2.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = "Nguồn trích dẫn (${sources.size})",
                style = MaterialTheme.typography.labelMedium,
                color = InkMuted,
                fontWeight = FontWeight.SemiBold,
            )
            Icon(
                imageVector = if (expanded) Icons.Filled.ExpandLess else Icons.Filled.ExpandMore,
                contentDescription = null,
                tint = InkMuted,
                modifier = Modifier.size(18.dp),
            )
        }
        AnimatedVisibility(
            visible = expanded,
            enter = fadeIn() + expandVertically(),
            exit = fadeOut() + shrinkVertically(),
        ) {
            Column(
                modifier = Modifier
                    .padding(top = 6.dp)
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(12.dp))
                    .background(Color.White)
                    .border(1.dp, BorderGray, RoundedCornerShape(12.dp))
                    .padding(horizontal = 10.dp, vertical = 8.dp),
            ) {
                sources.forEach { s ->
                    Row(
                        modifier = Modifier.fillMaxWidth().padding(vertical = 3.dp),
                        verticalAlignment = Alignment.Top,
                    ) {
                        Icon(
                            imageVector = Icons.Filled.Description,
                            contentDescription = null,
                            tint = BrandBlue,
                            modifier = Modifier.size(15.dp).padding(top = 1.dp),
                        )
                        Spacer(Modifier.width(6.dp))
                        Column {
                            Text(
                                text = s.title + (s.page?.let { " · trang $it" } ?: ""),
                                style = MaterialTheme.typography.labelMedium,
                                color = InkDark,
                                fontWeight = FontWeight.SemiBold,
                            )
                            if (s.excerpt.isNotBlank()) {
                                Text(
                                    text = s.excerpt,
                                    style = MaterialTheme.typography.bodySmall,
                                    color = InkMuted,
                                    maxLines = 3,
                                    overflow = TextOverflow.Ellipsis,
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}

/* -------------------------------- Thẻ hành động ---------------------------- */

@Composable
private fun ActionCard(
    msg: ChatMessage,
    onConfirm: () -> Unit,
    onCancel: () -> Unit,
) {
    val action = msg.action ?: return
    val status = msg.actionStatus
    HrmCard(modifier = Modifier.fillMaxWidth().listItemEnter(0)) {
        Column {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    text = action.displayTitle,
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.SemiBold,
                    color = InkDark,
                    modifier = Modifier.weight(1f),
                )
                when (status) {
                    ActionStatus.DONE ->
                        StatusChip("Đã thực hiện", BrandBlueSoft, SuccessGreen)
                    ActionStatus.FAILED ->
                        StatusChip("Chưa thực hiện được", Color(0xFFFFF1F2), DangerRed)
                    ActionStatus.CANCELLED ->
                        StatusChip("Đã huỷ", SurfaceSubtle, InkMuted)
                    ActionStatus.HISTORY ->
                        StatusChip("Từ lịch sử", SurfaceSubtle, InkMuted)
                    else -> Unit
                }
            }
            if (action.summary.isNotBlank()) {
                Spacer(Modifier.height(4.dp))
                Text(
                    text = action.summary,
                    style = MaterialTheme.typography.bodyMedium,
                    color = InkMuted,
                )
            }
            if (action.details.isNotEmpty()) {
                Spacer(Modifier.height(10.dp))
                action.details.forEach { d ->
                    Row(modifier = Modifier.fillMaxWidth().padding(vertical = 2.dp)) {
                        Text(
                            text = d.label,
                            style = MaterialTheme.typography.bodySmall,
                            color = InkMuted,
                            modifier = Modifier.width(108.dp),
                        )
                        Text(
                            text = d.value,
                            style = MaterialTheme.typography.bodySmall,
                            color = InkDark,
                            fontWeight = FontWeight.Medium,
                        )
                    }
                }
            }
            msg.actionError?.let { err ->
                Spacer(Modifier.height(10.dp))
                Box(
                    modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp))
                        .background(Color(0xFFFFF1F2)).padding(10.dp),
                ) {
                    Text(
                        text = err,
                        style = MaterialTheme.typography.bodySmall,
                        color = DangerRed,
                    )
                }
            }
            when (status) {
                ActionStatus.PENDING, ActionStatus.EXECUTING -> {
                    Spacer(Modifier.height(12.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(
                            onClick = onConfirm,
                            enabled = status == ActionStatus.PENDING,
                            colors = ButtonDefaults.buttonColors(
                                containerColor = CharcoalPrimary,
                                contentColor = Color.White,
                            ),
                            shape = RoundedCornerShape(10.dp),
                        ) {
                            if (status == ActionStatus.EXECUTING) {
                                CircularProgressIndicator(
                                    color = Color.White,
                                    modifier = Modifier.size(16.dp),
                                    strokeWidth = 2.dp,
                                )
                                Spacer(Modifier.width(8.dp))
                            }
                            Text("Xác nhận thực hiện")
                        }
                        OutlinedButton(
                            onClick = onCancel,
                            enabled = status == ActionStatus.PENDING,
                            shape = RoundedCornerShape(10.dp),
                        ) {
                            Text("Huỷ", color = InkDark)
                        }
                    }
                }
                ActionStatus.HISTORY -> {
                    Spacer(Modifier.height(8.dp))
                    Text(
                        text = "Thẻ từ lịch sử trò chuyện — nhắn lại yêu cầu nếu muốn Kora soạn thẻ mới.",
                        style = MaterialTheme.typography.bodySmall,
                        color = InkMuted,
                    )
                }
                else -> Unit
            }
        }
    }
}

/* --------------------------------- Chip chế độ ----------------------------- */

@Composable
private fun ModeRow(msg: ChatMessage, showTime: Boolean = false) {
    if (msg.isError) return
    val parts = buildList {
        when (msg.mode) {
            "live_data" -> add("Dữ liệu trực tiếp")
            "action" -> add("Thao tác 2 bước")
            "rag" -> {
                add("Tài liệu nội bộ")
                RETRIEVAL_LABELS[msg.retrievalMode]?.let { add(it) }
            }
        }
        msg.modelUsed?.takeIf { it.isNotBlank() }?.let { add(it) }
        if (showTime) {
            val parsed = Format.parseDateTime(msg.createdAt)
            if (parsed != null) {
                val label = if (parsed.toLocalDate() == LocalDate.now(Format.ICT)) {
                    Format.time(msg.createdAt)
                } else {
                    Format.dateTime(msg.createdAt)
                }
                add(label)
            }
        }
    }
    if (parts.isEmpty()) return
    Text(
        text = parts.joinToString(" · "),
        style = MaterialTheme.typography.labelSmall,
        color = InkMuted,
        modifier = Modifier.padding(top = 6.dp),
    )
}
