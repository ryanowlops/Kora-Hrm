package com.hrmai.app.feature.chatbot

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
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.BarChart
import androidx.compose.material.icons.filled.Description
import androidx.compose.material.icons.filled.ExpandLess
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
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
        onRetryLast = vm::retryLast,
        onRetryHistory = vm::loadHistory,
        onConfirmAction = vm::confirmAction,
        onCancelAction = vm::cancelAction,
        onLoadExportPreview = vm::loadExportPreviewHtml,
    )
}

@Composable
private fun ChatbotScreen(
    state: ChatUiState,
    userName: String?,
    userRole: String?,
    onSend: (String) -> Unit,
    onRetryLast: () -> Unit,
    onRetryHistory: () -> Unit,
    onConfirmAction: (String) -> Unit,
    onCancelAction: (String) -> Unit,
    onLoadExportPreview: suspend (String, String, Int?, Int?) -> Result<String>,
) {
    var input by rememberSaveable { mutableStateOf("") }
    val listState = rememberLazyListState()
    val scope = rememberCoroutineScope()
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

    LaunchedEffect(state.messages.size, state.sending) {
        if (state.messages.isEmpty()) return@LaunchedEffect
        val lastIndex = state.messages.lastIndex
        val info = listState.layoutInfo
        val neverLaidOut = info.totalItemsCount == 0
        val lastVisibleIndex = info.visibleItemsInfo.lastOrNull()?.index ?: 0
        val nearBottom = lastVisibleIndex >= lastIndex - 1
        val lastIsMine = state.messages.last().fromUser
        if (neverLaidOut || nearBottom || lastIsMine) {
            listState.animateScrollToItem(lastIndex)
        }
    }

    fun submit(text: String) {
        val q = text.trim()
        if (q.isEmpty() || state.sending) return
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
                    contentPadding = PaddingValues(horizontal = 14.dp, vertical = 12.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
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
                }
            }
        }
        HorizontalDivider(color = BorderGray)
        InputBar(
            input = input,
            onInputChange = { input = it },
            sending = state.sending,
            onSubmit = { submit(input) },
        )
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
private fun ChatHeader(historyLoading: Boolean, sending: Boolean, onRefresh: () -> Unit) {
    Column(modifier = Modifier.fillMaxWidth().background(Color.White)) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            KoraMascotAvatar(
                sizeDp = 42,
                thinking = sending,
                showOnlineDot = true,
            )
            Spacer(Modifier.width(12.dp))
            Column(modifier = Modifier.weight(1f)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        text = "Kora AI",
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.Bold,
                        color = InkDark,
                    )
                    Spacer(Modifier.width(6.dp))
                    StatusChip(text = "RAG + Live DB", bg = BrandBlueSoft, fg = BrandBlue)
                }
                AnimatedContent(
                    targetState = sending,
                    transitionSpec = {
                        (fadeIn() + slideInVertically { it / 3 }) togetherWith fadeOut()
                    },
                    label = "headerStatus",
                ) { isBusy ->
                    Text(
                        text = if (isBusy) "Đang truy vấn dữ liệu thời gian thực…"
                        else "Sẵn sàng · 24 công cụ tra cứu & 11 thao tác",
                        style = MaterialTheme.typography.bodySmall,
                        color = if (isBusy) BrandBlue else InkMuted,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }
            IconButton(
                onClick = onRefresh,
                enabled = !historyLoading && !sending,
                modifier = Modifier.size(40.dp),
            ) {
                Icon(
                    imageVector = Icons.Filled.Refresh,
                    contentDescription = "Đồng bộ lịch sử",
                    tint = InkMuted,
                    modifier = Modifier.size(21.dp),
                )
            }
        }
        HorizontalDivider(color = BorderGray)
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
    onSubmit: () -> Unit,
) {
    val canSend = input.isNotBlank() && !sending
    val sendScale by animateFloatAsState(
        targetValue = if (canSend) 1f else 0.92f,
        animationSpec = spring(
            dampingRatio = Spring.DampingRatioMediumBouncy,
            stiffness = Spring.StiffnessMedium,
        ),
        label = "sendBtnScale",
    )
    Surface(color = Color.White, shadowElevation = 0.dp) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp),
            verticalAlignment = Alignment.Bottom,
        ) {
            OutlinedTextField(
                value = input,
                onValueChange = onInputChange,
                modifier = Modifier.weight(1f).onKeyEvent { event ->
                    if (event.key == Key.Enter && event.type == KeyEventType.KeyUp) {
                        onSubmit()
                        true
                    } else {
                        false
                    }
                },
                placeholder = { Text("Hỏi Kora về quy chế, số liệu, chấm công…", color = InkMuted) },
                maxLines = 4,
                shape = RoundedCornerShape(24.dp),
                colors = OutlinedTextFieldDefaults.colors(
                    focusedContainerColor = SurfaceSubtle,
                    unfocusedContainerColor = SurfaceSubtle,
                    disabledContainerColor = SurfaceSubtle,
                    focusedBorderColor = BrandBlue.copy(alpha = 0.4f),
                    unfocusedBorderColor = Color.Transparent,
                    disabledBorderColor = Color.Transparent,
                    cursorColor = BrandBlue,
                ),
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
                keyboardActions = KeyboardActions(onSend = { onSubmit() }),
            )
            Spacer(Modifier.width(8.dp))
            IconButton(
                onClick = onSubmit,
                enabled = canSend,
                modifier = Modifier
                    .size(46.dp)
                    .graphicsLayer { scaleX = sendScale; scaleY = sendScale }
                    .clip(CircleShape)
                    .background(if (canSend) CharcoalPrimary else SurfaceSubtle),
            ) {
                Icon(
                    imageVector = Icons.AutoMirrored.Filled.Send,
                    contentDescription = "Gửi câu hỏi",
                    tint = if (canSend) Color.White else InkMuted,
                    modifier = Modifier.size(20.dp),
                )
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
        Row(
            modifier = Modifier.fillMaxWidth().listItemEnter(0),
            horizontalArrangement = Arrangement.Start,
            verticalAlignment = Alignment.Top,
        ) {
            KoraMascotAvatar(
                sizeDp = 32,
                thinking = msg.isTyping,
                celebrate = msg.actionStatus == ActionStatus.DONE,
            )
            Spacer(Modifier.width(8.dp))
            Column(
                horizontalAlignment = Alignment.Start,
                modifier = Modifier.weight(1f),
            ) {
                when {
                    msg.isTyping -> AgentThinkingCard()
                    msg.isError -> {
                        Box(
                            modifier = Modifier
                                .clip(
                                    RoundedCornerShape(
                                        topStart = 4.dp,
                                        topEnd = 18.dp,
                                        bottomStart = 18.dp,
                                        bottomEnd = 18.dp,
                                    ),
                                )
                                .background(Color(0xFFFFF1F2))
                                .border(
                                    1.dp,
                                    Color(0xFFFECDD3),
                                    RoundedCornerShape(
                                        topStart = 4.dp,
                                        topEnd = 18.dp,
                                        bottomStart = 18.dp,
                                        bottomEnd = 18.dp,
                                    ),
                                )
                                .padding(horizontal = 14.dp, vertical = 10.dp),
                        ) {
                            Text(
                                text = msg.text,
                                style = MaterialTheme.typography.bodyMedium,
                                color = DangerRed,
                            )
                        }
                        if (showRetry) {
                            TextButton(onClick = onRetry) {
                                Text("Thử gửi lại", color = BrandBlue)
                            }
                        }
                    }
                    else -> {
                        val bubbleShape = RoundedCornerShape(
                            topStart = 4.dp,
                            topEnd = 18.dp,
                            bottomStart = 18.dp,
                            bottomEnd = 18.dp,
                        )
                        Box(
                            modifier = Modifier
                                .clip(bubbleShape)
                                .background(Color.White)
                                .border(1.dp, BorderGray, bubbleShape)
                                .padding(horizontal = 14.dp, vertical = 10.dp),
                        ) {
                            RevealBotText(
                                fullText = msg.text,
                                animate = msg.isFresh,
                            )
                        }
                        if (msg.widget != null) {
                            Spacer(Modifier.height(8.dp))
                            ChatAnalyticsCard(
                                widget = msg.widget,
                                onPreviewExport = onPreviewExport,
                            )
                        }
                        if (msg.sources.isNotEmpty()) {
                            SourcesSection(sources = msg.sources)
                        }
                        if (msg.action != null) {
                            Spacer(Modifier.height(8.dp))
                            ActionCard(
                                msg = msg,
                                onConfirm = { onConfirmAction(msg.id) },
                                onCancel = { onCancelAction(msg.id) },
                            )
                        }
                        ModeRow(msg)
                    }
                }
                if (!msg.isTyping && isLast) TimeLabel(msg.createdAt, alignEnd = false)
            }
        }
    }
}

/** Gõ chữ mượt cho câu trả lời vừa nhận (lịch sử hiện ngay không trễ). */
@Composable
private fun RevealBotText(fullText: String, animate: Boolean) {
    if (!animate || fullText.length <= 12) {
        Text(
            text = fullText,
            style = MaterialTheme.typography.bodyMedium,
            color = InkDark,
        )
        return
    }
    var shownCount by remember(fullText) { mutableIntStateOf(0) }
    LaunchedEffect(fullText) {
        val step = (fullText.length / 40).coerceIn(4, 18)
        while (shownCount < fullText.length) {
            shownCount = (shownCount + step).coerceAtMost(fullText.length)
            delay(16L)
        }
    }
    val finished = shownCount >= fullText.length
    Text(
        text = if (finished) fullText else fullText.take(shownCount) + "▌",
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

            // 3. Bảng dữ liệu rút gọn
            val table = widget.table
            if (table != null && table.rows.isNotEmpty()) {
                Spacer(Modifier.height(12.dp))
                if (widget.tableTitle.isNotBlank()) {
                    Text(
                        text = widget.tableTitle,
                        style = MaterialTheme.typography.labelMedium,
                        fontWeight = FontWeight.SemiBold,
                        color = InkMuted,
                    )
                    Spacer(Modifier.height(6.dp))
                }
                Column(
                    modifier = Modifier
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
                            row.take(4).forEach { cell ->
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

            // 4. Xem trực tiếp báo cáo Office (Excel / Word / Bản in A4) ngay trong app
            val exp = widget.export
            if (exp != null) {
                Spacer(Modifier.height(12.dp))
                OutlinedButton(
                    onClick = { onPreviewExport(widget.title, exp) },
                    modifier = Modifier.fillMaxWidth().height(42.dp),
                    shape = RoundedCornerShape(12.dp),
                    colors = ButtonDefaults.outlinedButtonColors(
                        containerColor = BrandBlueSoft,
                        contentColor = BrandBlue,
                    ),
                ) {
                    Icon(
                        imageVector = Icons.Filled.Visibility,
                        contentDescription = null,
                        modifier = Modifier.size(17.dp),
                    )
                    Spacer(Modifier.width(6.dp))
                    Text(
                        text = "Xem trực tiếp (Excel / Word / A4)",
                        style = MaterialTheme.typography.labelLarge,
                        fontWeight = FontWeight.SemiBold,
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
private fun ModeRow(msg: ChatMessage) {
    if (msg.isError) return
    Row(
        modifier = Modifier.padding(top = 6.dp),
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        when (msg.mode) {
            "live_data" ->
                StatusChip("Dữ liệu trực tiếp", BrandBlueSoft, SuccessGreen)
            "action" ->
                StatusChip("Thao tác 2 bước", Color(0xFFF4F3FF), Color(0xFF5B21B6))
            "rag" -> {
                StatusChip("Tài liệu nội bộ", BrandBlueSoft, BrandBlue)
                RETRIEVAL_LABELS[msg.retrievalMode]?.let { label ->
                    Text(
                        text = label,
                        style = MaterialTheme.typography.labelSmall,
                        color = InkMuted,
                    )
                }
            }
            else -> Unit
        }
    }
}
