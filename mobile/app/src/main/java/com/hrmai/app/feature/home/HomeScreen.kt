package com.hrmai.app.feature.home

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.animateIntAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Assessment
import androidx.compose.material.icons.filled.Assignment
import androidx.compose.material.icons.filled.CalendarToday
import androidx.compose.material.icons.filled.Campaign
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material.icons.filled.DynamicFeed
import androidx.compose.material.icons.filled.EmojiEvents
import androidx.compose.material.icons.filled.EventAvailable
import androidx.compose.material.icons.filled.FactCheck
import androidx.compose.material.icons.filled.Favorite
import androidx.compose.material.icons.filled.Fingerprint
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material.icons.filled.Payments
import androidx.compose.material.icons.filled.PersonAdd
import androidx.compose.material.icons.filled.QrCode
import androidx.compose.material.icons.filled.QrCodeScanner
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Timeline
import androidx.compose.material.icons.filled.TrendingUp
import androidx.compose.material3.Badge
import androidx.compose.material3.BadgedBox
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import com.hrmai.app.core.di.AppContainer
import com.hrmai.app.core.ui.EmptyState
import com.hrmai.app.core.ui.HrmCard
import com.hrmai.app.core.ui.InitialAvatar
import com.hrmai.app.core.ui.KoraMascotAvatar
import com.hrmai.app.core.ui.SectionHeader
import com.hrmai.app.core.ui.SkeletonBlock
import com.hrmai.app.core.ui.StatusChip
import com.hrmai.app.core.ui.listItemEnter
import com.hrmai.app.core.ui.pressable
import com.hrmai.app.core.ui.theme.BorderGray
import com.hrmai.app.core.ui.theme.BrandBlue
import com.hrmai.app.core.ui.theme.BrandBlueSoft
import com.hrmai.app.core.ui.theme.CanvasGray
import com.hrmai.app.core.ui.theme.CharcoalElevated
import com.hrmai.app.core.ui.theme.CharcoalPrimary
import com.hrmai.app.core.ui.theme.InkDark
import com.hrmai.app.core.ui.theme.InkMuted
import com.hrmai.app.core.ui.theme.OnDarkMuted
import com.hrmai.app.core.ui.theme.SuccessGreen
import com.hrmai.app.core.ui.theme.TealGlow
import com.hrmai.app.core.ui.theme.WarningAmber
import com.hrmai.app.core.ui.theme.WarningSoft
import com.hrmai.app.core.util.Format
import com.hrmai.app.navigation.Routes
import java.util.Locale

@Composable
fun HomeRoute(
    container: AppContainer,
    onOpenRoute: (String) -> Unit,
    onOpenNotifications: () -> Unit,
) {
    val vm: HomeViewModel = viewModel(
        factory = HomeViewModel.Factory(
            api = container.api(HomeApi::class.java),
            sessionStore = container.sessionStore,
        ),
    )
    val state by vm.state.collectAsState()
    HomeScreen(
        state = state,
        onRefresh = vm::refresh,
        onOpenRoute = onOpenRoute,
        onOpenNotifications = onOpenNotifications,
    )
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun HomeScreen(
    state: HomeUiState,
    onRefresh: () -> Unit,
    onOpenRoute: (String) -> Unit,
    onOpenNotifications: () -> Unit,
) {
    val role = state.user?.role
    // HR/Admin: lối tắt nghiệp vụ lên ngay sau thẻ chấm công, trước thống kê.
    val shortcutsFirst = role == "hr" || role == "admin"
    PullToRefreshBox(
        isRefreshing = state.refreshing,
        onRefresh = onRefresh,
        modifier = Modifier.fillMaxSize().background(CanvasGray),
    ) {
        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = androidx.compose.foundation.layout.PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            item(key = "header", contentType = "header") {
                HomeHeader(
                    state = state,
                    onOpenNotifications = onOpenNotifications,
                    modifier = Modifier.listItemEnter(0),
                )
            }

            item(key = "kora_banner", contentType = "banner") {
                KoraQuickAskBanner(
                    onClick = { onOpenRoute(Routes.CHATBOT) },
                    modifier = Modifier.listItemEnter(1),
                )
            }

            item(key = "attendance_card", contentType = "attendance") {
                TodayAttendanceCard(
                    block = state.today,
                    onOpenRoute = onOpenRoute,
                    onRetry = onRefresh,
                    modifier = Modifier.listItemEnter(2),
                )
            }

            item(key = "primary_row", contentType = if (shortcutsFirst) "shortcuts" else "stats") {
                if (shortcutsFirst) {
                    ShortcutsGrid(
                        role = role,
                        hasEmployee = state.user?.employeeId != null,
                        onOpenRoute = onOpenRoute,
                        modifier = Modifier.listItemEnter(2),
                    )
                } else {
                    StatsRow(state = state, modifier = Modifier.listItemEnter(2))
                }
            }

            item(key = "secondary_row", contentType = if (shortcutsFirst) "stats" else "shortcuts") {
                if (shortcutsFirst) {
                    StatsRow(state = state, modifier = Modifier.listItemEnter(3))
                } else {
                    ShortcutsGrid(
                        role = role,
                        hasEmployee = state.user?.employeeId != null,
                        onOpenRoute = onOpenRoute,
                        modifier = Modifier.listItemEnter(3),
                    )
                }
            }

            item(key = "ann_header", contentType = "section") {
                SectionHeader(
                    title = "Thông báo mới",
                    actionLabel = "Xem tất cả",
                    onAction = { onOpenRoute(Routes.ANNOUNCEMENTS) },
                )
            }
            when (val block = state.announcements) {
                is Block.Loading -> item(contentType = "skeleton") { SkeletonBlock(heightDp = 96) }
                is Block.Failed -> item(contentType = "error") {
                    Column {
                        Text(
                            text = "Chưa tải được thông báo.",
                            style = MaterialTheme.typography.bodySmall,
                            color = InkMuted,
                        )
                        TextButton(onClick = onRefresh) { Text("Thử lại") }
                    }
                }
                is Block.Content -> {
                    if (block.value.isEmpty()) {
                        item(contentType = "empty") { EmptyState("Chưa có thông báo nào.") }
                    } else {
                        itemsIndexed(
                            items = block.value,
                            key = { _, ann -> ann.id ?: ann.hashCode() },
                            contentType = { _, _ -> "announcement" },
                        ) { index, ann ->
                            AnnouncementRow(
                                announcement = ann,
                                onClick = { onOpenRoute(Routes.ANNOUNCEMENTS) },
                                modifier = Modifier.listItemEnter(index),
                            )
                        }
                    }
                }
            }

            item(key = "act_header", contentType = "section") { SectionHeader(title = "Hoạt động gần đây") }
            when (val block = state.activity) {
                is Block.Loading -> item(contentType = "skeleton") { SkeletonBlock(heightDp = 120) }
                is Block.Failed -> item(contentType = "error") {
                    Column {
                        Text(
                            text = "Chưa tải được hoạt động gần đây.",
                            style = MaterialTheme.typography.bodySmall,
                            color = InkMuted,
                        )
                        TextButton(onClick = onRefresh) { Text("Thử lại") }
                    }
                }
                is Block.Content -> {
                    if (block.value.isEmpty()) {
                        item(contentType = "empty") { EmptyState("Chưa có hoạt động nào gần đây.") }
                    } else {
                        itemsIndexed(
                            items = block.value,
                            key = { idx, act -> "act_${act.hashCode()}_$idx" },
                            contentType = { _, _ -> "activity" },
                        ) { index, act ->
                            ActivityRow(
                                activity = act,
                                modifier = Modifier.listItemEnter(index),
                            )
                        }
                    }
                }
            }

            item { Spacer(Modifier.height(4.dp)) }
        }
    }
}

@Composable
private fun HomeHeader(
    state: HomeUiState,
    onOpenNotifications: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val user = state.user
    Row(
        modifier = modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        InitialAvatar(user?.fullName, 52)
        Column(modifier = Modifier.weight(1f).padding(start = 12.dp)) {
            Text(
                text = Format.greeting(),
                style = MaterialTheme.typography.bodyMedium,
                color = InkMuted,
            )
            Text(
                text = user?.fullName ?: "Bạn",
                style = MaterialTheme.typography.titleLarge,
                fontWeight = FontWeight.SemiBold,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            val sub = listOfNotNull(user?.positionName, user?.departmentName)
                .filter { it.isNotBlank() }
                .joinToString(" · ")
            if (sub.isNotBlank()) {
                Text(
                    text = sub,
                    style = MaterialTheme.typography.bodySmall,
                    color = InkMuted,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            // Dòng mô tả theo role (employee giữ nguyên phần chức danh · phòng ban ở trên).
            val roleTagline = when (user?.role) {
                "hr" -> "Quản lý nhân sự, tuyển dụng và vận hành hôm nay"
                "manager" -> "Theo dõi team và duyệt đơn đang chờ"
                "admin" -> "Quản trị hệ thống và toàn công ty"
                else -> null
            }
            if (roleTagline != null) {
                Text(
                    text = roleTagline,
                    style = MaterialTheme.typography.bodySmall,
                    color = InkMuted,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }
        Box(
            modifier = Modifier
                .size(44.dp)
                .clip(RoundedCornerShape(14.dp))
                .background(Color.White)
                .border(1.dp, BorderGray, RoundedCornerShape(14.dp))
                .pressable { onOpenNotifications() },
            contentAlignment = Alignment.Center,
        ) {
            BadgedBox(
                badge = {
                    if (state.unreadCount > 0) {
                        Badge(containerColor = Color(0xFFBE123C)) {
                            Text(if (state.unreadCount > 99) "99+" else state.unreadCount.toString())
                        }
                    }
                },
            ) {
                Icon(
                    Icons.Filled.Notifications,
                    contentDescription = "Thông báo",
                    tint = InkDark,
                    modifier = Modifier.size(21.dp),
                )
            }
        }
    }
}

@Composable
private fun KoraQuickAskBanner(
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Box(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(20.dp))
            .background(Color.White)
            .border(
                width = 1.2.dp,
                brush = Brush.horizontalGradient(
                    listOf(Color(0xFF0D9488), Color(0xFF6366F1), Color(0xFFF59E0B)),
                ),
                shape = RoundedCornerShape(20.dp),
            )
            .pressable { onClick() }
            .padding(horizontal = 14.dp, vertical = 12.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            KoraMascotAvatar(sizeDp = 36, showOnlineDot = true)
            Column(modifier = Modifier.weight(1f).padding(horizontal = 12.dp)) {
                Text(
                    text = "Hỏi trợ lý Kora AI",
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.Bold,
                    color = InkDark,
                )
                Text(
                    text = "Tra cứu quy chế, phép năm, lương, báo cáo...",
                    style = MaterialTheme.typography.bodySmall,
                    color = InkMuted,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            Box(
                modifier = Modifier
                    .size(32.dp)
                    .clip(CircleShape)
                    .background(Brush.linearGradient(listOf(Color(0xFF0D9488), Color(0xFF4F46E5)))),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    Icons.Filled.ChevronRight,
                    contentDescription = "Mở Kora AI",
                    tint = Color.White,
                    modifier = Modifier.size(18.dp),
                )
            }
        }
    }
}

@Composable
private fun TodayAttendanceCard(
    block: Block<TodayAttendanceResponse>,
    onOpenRoute: (String) -> Unit,
    onRetry: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Box(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(20.dp))
            .background(
                Brush.linearGradient(
                    listOf(Color(0xFF0B3B36), Color(0xFF0F5E55), Color(0xFF147E71)),
                ),
            )
            .border(1.dp, Color.White.copy(alpha = 0.12f), RoundedCornerShape(20.dp))
            .padding(16.dp),
    ) {
        when (block) {
            is Block.Loading -> SkeletonBlock(heightDp = 92)
            is Block.Failed -> Column {
                Text(
                    text = "Chấm công hôm nay",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.Bold,
                    color = Color.White,
                )
                Spacer(Modifier.height(6.dp))
                Text(
                    text = block.message,
                    style = MaterialTheme.typography.bodySmall,
                    color = Color.White.copy(alpha = 0.72f),
                )
                TextButton(onClick = onRetry) {
                    Text("Thử lại", color = TealGlow)
                }
            }
            is Block.Content -> {
                val resp = block.value
                val record = resp.data
                val checkedIn = resp.hasCheckedIn ?: (record?.checkInAt != null)
                val checkedOut = resp.hasCheckedOut ?: (record?.checkOutAt != null)
                val pillText = when {
                    checkedOut -> "Đã hoàn thành"
                    checkedIn -> "Đang làm việc"
                    else -> "Chưa chấm công"
                }
                val pillColor = when {
                    checkedOut -> Color(0xFF34D399)
                    checkedIn -> TealGlow
                    else -> Color(0xFFFBBF24)
                }
                Column {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween,
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Box(
                                modifier = Modifier
                                    .size(38.dp)
                                    .clip(RoundedCornerShape(12.dp))
                                    .background(BrandBlue.copy(alpha = 0.28f))
                                    .border(1.dp, TealGlow.copy(alpha = 0.3f), RoundedCornerShape(12.dp)),
                                contentAlignment = Alignment.Center,
                            ) {
                                Icon(
                                    Icons.Filled.Fingerprint,
                                    contentDescription = null,
                                    tint = TealGlow,
                                    modifier = Modifier.size(21.dp),
                                )
                            }
                            Column(modifier = Modifier.padding(start = 10.dp)) {
                                Text(
                                    text = "Chấm công hôm nay",
                                    style = MaterialTheme.typography.titleSmall,
                                    fontWeight = FontWeight.Bold,
                                    color = Color.White,
                                )
                                Text(
                                    text = Format.dateOf(Format.today()),
                                    style = MaterialTheme.typography.labelSmall,
                                    color = OnDarkMuted,
                                )
                            }
                        }
                        Row(
                            modifier = Modifier
                                .clip(RoundedCornerShape(50))
                                .background(pillColor.copy(alpha = 0.16f))
                                .border(1.dp, pillColor.copy(alpha = 0.35f), RoundedCornerShape(50))
                                .padding(horizontal = 10.dp, vertical = 4.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Box(
                                modifier = Modifier
                                    .size(6.dp)
                                    .clip(CircleShape)
                                    .background(pillColor),
                            )
                            Spacer(Modifier.width(6.dp))
                            Text(
                                text = pillText,
                                style = MaterialTheme.typography.labelSmall,
                                fontWeight = FontWeight.SemiBold,
                                color = pillColor,
                            )
                        }
                    }

                    Spacer(Modifier.height(14.dp))

                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        DarkTimeChip(
                            label = "Giờ vào",
                            value = if (checkedIn) Format.time(record?.checkInAt) else "— : —",
                            modifier = Modifier.weight(1f),
                        )
                        DarkTimeChip(
                            label = "Giờ ra",
                            value = if (checkedOut) Format.time(record?.checkOutAt) else "— : —",
                            modifier = Modifier.weight(1f),
                        )
                    }

                    val statusNote = when (record?.status) {
                        "late" -> "Hôm nay bạn đi muộn."
                        "leave", "on_leave" -> "Hôm nay bạn đang nghỉ phép."
                        "absent" -> "Hôm nay bạn được ghi nhận vắng."
                        else -> null
                    }
                    if (statusNote != null && checkedIn) {
                        Spacer(Modifier.height(8.dp))
                        Text(
                            text = statusNote,
                            style = MaterialTheme.typography.bodySmall,
                            color = Color(0xFFFDE68A),
                        )
                    }

                    Spacer(Modifier.height(14.dp))
                    Button(
                        onClick = { onOpenRoute(Routes.ATTENDANCE) },
                        modifier = Modifier.fillMaxWidth().height(46.dp),
                        colors = ButtonDefaults.buttonColors(
                            containerColor = Color(0xFF10B981),
                            contentColor = Color.White,
                        ),
                        shape = RoundedCornerShape(14.dp),
                    ) {
                        Text(
                            text = if (checkedIn && !checkedOut) "Đi chấm công ra" else "Đi chấm công ngay",
                            style = MaterialTheme.typography.labelLarge,
                            fontWeight = FontWeight.Bold,
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun DarkTimeChip(label: String, value: String, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier
            .clip(RoundedCornerShape(12.dp))
            .background(Color.White.copy(alpha = 0.08f))
            .border(1.dp, Color.White.copy(alpha = 0.12f), RoundedCornerShape(12.dp))
            .padding(horizontal = 12.dp, vertical = 10.dp),
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelSmall,
            color = OnDarkMuted,
        )
        Spacer(Modifier.height(2.dp))
        Text(
            text = value,
            style = MaterialTheme.typography.titleMedium.copy(fontFeatureSettings = "tnum"),
            fontWeight = FontWeight.Bold,
            color = Color.White,
        )
    }
}

@Composable
private fun StatsRow(state: HomeUiState, modifier: Modifier = Modifier) {
    Row(
        modifier = modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        // Phép còn (Sky Blue accent)
        HrmCard(modifier = Modifier.weight(1f)) {
            Column {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Box(
                        modifier = Modifier
                            .size(28.dp)
                            .clip(RoundedCornerShape(8.dp))
                            .background(Color(0xFFE0F2FE)),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(
                            Icons.Filled.CalendarToday,
                            contentDescription = null,
                            tint = Color(0xFF0284C7),
                            modifier = Modifier.size(15.dp),
                        )
                    }
                    Spacer(Modifier.width(8.dp))
                    Text("Phép còn", style = MaterialTheme.typography.labelMedium, color = InkMuted)
                }
                Spacer(Modifier.height(8.dp))
                when (state.leaveBalances) {
                    is Block.Loading -> SkeletonBlock(heightDp = 28)
                    is Block.Failed -> Text("—", style = MaterialTheme.typography.titleLarge)
                    is Block.Content -> {
                        val total = state.totalLeaveRemaining ?: 0.0
                        val animated by animateFloatAsState(
                            targetValue = total.toFloat(),
                            animationSpec = tween(800),
                            label = "leaveRemaining",
                        )
                        Text(
                            text = formatDays(animated.toDouble()),
                            style = MaterialTheme.typography.titleLarge,
                            fontWeight = FontWeight.Bold,
                            color = Color(0xFF0284C7),
                        )
                    }
                }
                Text("ngày", style = MaterialTheme.typography.bodySmall, color = InkMuted)
            }
        }
        // Điểm thưởng (Warm Gold accent)
        HrmCard(modifier = Modifier.weight(1f)) {
            Column {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Box(
                        modifier = Modifier
                            .size(28.dp)
                            .clip(RoundedCornerShape(8.dp))
                            .background(Color(0xFFFEF3C7)),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(
                            Icons.Filled.EmojiEvents,
                            contentDescription = null,
                            tint = Color(0xFFD97706),
                            modifier = Modifier.size(16.dp),
                        )
                    }
                    Spacer(Modifier.width(8.dp))
                    Text("Điểm thưởng", style = MaterialTheme.typography.labelMedium, color = InkMuted)
                }
                Spacer(Modifier.height(8.dp))
                when (val block = state.points) {
                    is Block.Loading -> SkeletonBlock(heightDp = 28)
                    is Block.Failed -> Text("—", style = MaterialTheme.typography.titleLarge)
                    is Block.Content -> {
                        val animated by animateIntAsState(
                            targetValue = block.value.balance ?: 0,
                            animationSpec = tween(800),
                            label = "pointsBalance",
                        )
                        Text(
                            text = animated.toString(),
                            style = MaterialTheme.typography.titleLarge,
                            fontWeight = FontWeight.Bold,
                            color = Color(0xFFD97706),
                        )
                    }
                }
                Text("điểm", style = MaterialTheme.typography.bodySmall, color = InkMuted)
            }
        }
        // Huy hiệu gần nhất — chỉ hiện khi đã có huy hiệu đạt được
        val badge = (state.latestBadge as? Block.Content)?.value
        if (badge != null) {
            HrmCard(modifier = Modifier.weight(1f)) {
                Column {
                    Text("Huy hiệu", style = MaterialTheme.typography.labelMedium, color = InkMuted)
                    Spacer(Modifier.height(4.dp))
                    Text(
                        text = badge.emoji ?: "🏅",
                        style = MaterialTheme.typography.titleLarge,
                    )
                    Text(
                        text = badge.name ?: "",
                        style = MaterialTheme.typography.bodySmall,
                        color = InkMuted,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }
        }
    }
}

@Composable
private fun ShortcutsGrid(
    role: String?,
    hasEmployee: Boolean,
    onOpenRoute: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    // Bộ lối tắt theo role — mọi route đều lấy từ Routes; "Duyệt đơn team" trỏ vào
    // màn Nghỉ phép (nơi có tab duyệt đơn của manager/HR).
    // Hành trình cá nhân cần hồ sơ nhân viên (needsEmployee, như bản web).
    val shortcuts = when (role) {
        "manager" -> listOf(
            Triple(Routes.LEAVE, "Duyệt đơn team", Icons.Filled.FactCheck),
            Triple(Routes.TEAM_CALENDAR, "Lịch team", Icons.Filled.CalendarToday),
            Triple(Routes.CHECKIN_SCAN, "Quét QR chấm công", Icons.Filled.QrCodeScanner),
            Triple(Routes.LEAVE, "Nghỉ phép", Icons.Filled.EventAvailable),
        )
        "hr" -> listOf(
            Triple(Routes.CHECKIN_ADMIN, "Mã QR chấm công", Icons.Filled.QrCode),
            Triple(Routes.JD_GENERATOR, "Tạo JD bằng AI", Icons.Filled.Assignment),
            Triple(Routes.BRIEFING, "Báo cáo điều hành", Icons.Filled.Assessment),
            Triple(Routes.CHECKIN_SCAN, "Quét QR chấm công", Icons.Filled.QrCodeScanner),
        )
        "admin" -> listOf(
            Triple(Routes.ADMIN, "Quản trị tài khoản", Icons.Filled.Settings),
            Triple(Routes.CHECKIN_ADMIN, "Mã QR chấm công", Icons.Filled.QrCode),
            Triple(Routes.BRIEFING, "Báo cáo điều hành", Icons.Filled.Assessment),
            Triple(Routes.REPORTS, "Báo cáo & tổng quan", Icons.Filled.TrendingUp),
        )
        else -> buildList {
            add(Triple(Routes.CHECKIN_SCAN, "Quét QR chấm công", Icons.Filled.QrCodeScanner))
            add(Triple(Routes.LEAVE, "Nghỉ phép", Icons.Filled.EventAvailable))
            add(Triple(Routes.PAYROLL, "Phiếu lương", Icons.Filled.Payments))
            if (hasEmployee) {
                add(Triple(Routes.JOURNEY, "Hành trình của tôi", Icons.Filled.Timeline))
            }
        }
    }
    val shortcutPalettes = listOf(
        Color(0xFFEEF2FF) to Color(0xFF4F46E5), // Royal Indigo
        Color(0xFFCCFBF1) to Color(0xFF0D9488), // Emerald Teal
        Color(0xFFFEF3C7) to Color(0xFFD97706), // Warm Amber
        Color(0xFFFFE4E6) to Color(0xFFE11D48), // Vivid Rose
    )
    HrmCard(modifier = modifier.fillMaxWidth()) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            shortcuts.forEachIndexed { idx, (route, label, icon) ->
                val (tileBg, iconTint) = shortcutPalettes[idx % shortcutPalettes.size]
                ShortcutItem(
                    label = label,
                    icon = icon,
                    tileBg = tileBg,
                    iconTint = iconTint,
                    onClick = { onOpenRoute(route) },
                )
            }
        }
    }
}

@Composable
private fun ShortcutItem(
    label: String,
    icon: ImageVector,
    tileBg: Color,
    iconTint: Color,
    onClick: () -> Unit,
) {
    Column(
        modifier = Modifier
            .width(80.dp)
            .clip(RoundedCornerShape(14.dp))
            .pressable { onClick() }
            .padding(horizontal = 4.dp, vertical = 6.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Box(
            modifier = Modifier
                .size(48.dp)
                .clip(RoundedCornerShape(15.dp))
                .background(tileBg),
            contentAlignment = Alignment.Center,
        ) {
            Icon(icon, contentDescription = label, tint = iconTint, modifier = Modifier.size(22.dp))
        }
        Spacer(Modifier.height(7.dp))
        Text(
            text = label,
            style = MaterialTheme.typography.labelMedium,
            fontWeight = FontWeight.Medium,
            color = InkDark,
            textAlign = TextAlign.Center,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

@Composable
private fun AnnouncementRow(
    announcement: AnnouncementDto,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    HrmCard(
        modifier = modifier.fillMaxWidth().pressable { onClick() },
    ) {
        Column {
            Row(verticalAlignment = Alignment.CenterVertically) {
                if (announcement.isPinned == true) {
                    StatusChip(text = "Đã ghim", bg = BrandBlueSoft, fg = BrandBlue)
                    Spacer(Modifier.width(8.dp))
                }
                Text(
                    text = announcement.title ?: "Thông báo",
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.SemiBold,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            val excerpt = announcement.content?.trim()?.take(120)
            if (!excerpt.isNullOrBlank()) {
                Spacer(Modifier.height(4.dp))
                Text(
                    text = excerpt,
                    style = MaterialTheme.typography.bodyMedium,
                    color = InkMuted,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            Spacer(Modifier.height(6.dp))
            Text(
                text = listOfNotNull(announcement.authorName, Format.date(announcement.createdAt))
                    .joinToString(" · "),
                style = MaterialTheme.typography.bodySmall,
                color = InkMuted,
            )
        }
    }
}

@Composable
private fun ActivityRow(activity: ActivityDto, modifier: Modifier = Modifier) {
    val (icon, tint) = when (activity.type) {
        "kudo" -> Icons.Filled.Favorite to Color(0xFFB42318)
        "announcement" -> Icons.Filled.Campaign to BrandBlue
        "new_employee" -> Icons.Filled.PersonAdd to SuccessGreen
        "attendance" -> Icons.Filled.Fingerprint to BrandBlue
        "post" -> Icons.Filled.DynamicFeed to Color(0xFF6941C6)
        else -> Icons.Filled.DynamicFeed to InkMuted
    }
    Row(
        modifier = modifier.fillMaxWidth().padding(vertical = 2.dp),
        verticalAlignment = Alignment.Top,
    ) {
        Box(
            modifier = Modifier.size(36.dp).clip(CircleShape).background(BrandBlueSoft),
            contentAlignment = Alignment.Center,
        ) {
            Icon(icon, contentDescription = null, tint = tint, modifier = Modifier.size(18.dp))
        }
        Column(modifier = Modifier.weight(1f).padding(start = 10.dp)) {
            Text(
                text = activity.text ?: "",
                style = MaterialTheme.typography.bodyMedium,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            Text(
                text = Format.dateTime(activity.at),
                style = MaterialTheme.typography.bodySmall,
                color = InkMuted,
            )
        }
    }
}

/** 12.0 -> "12"; 12.5 -> "12,5" (giờ Việt Nam). */
private fun formatDays(value: Double): String =
    if (value % 1.0 == 0.0) value.toInt().toString()
    else String.format(Locale("vi", "VN"), "%.1f", value)
