package com.hrmai.app.navigation

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedContentTransitionScope
import androidx.compose.animation.ExperimentalSharedTransitionApi
import androidx.compose.animation.SharedTransitionLayout
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.scaleOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.Logout
import androidx.compose.material.icons.filled.AccountTree
import androidx.compose.material.icons.filled.Assessment
import androidx.compose.material.icons.filled.Assignment
import androidx.compose.material.icons.filled.Business
import androidx.compose.material.icons.filled.CalendarToday
import androidx.compose.material.icons.filled.Campaign
import androidx.compose.material.icons.filled.CardGiftcard
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Description
import androidx.compose.material.icons.filled.Devices
import androidx.compose.material.icons.filled.DynamicFeed
import androidx.compose.material.icons.outlined.DynamicFeed
import androidx.compose.material.icons.outlined.Fingerprint
import androidx.compose.material.icons.outlined.GridView
import androidx.compose.material.icons.outlined.Home
import androidx.compose.material.icons.outlined.SmartToy
import androidx.compose.material.icons.filled.EmojiEvents
import androidx.compose.material.icons.filled.EventAvailable
import androidx.compose.material.icons.filled.ExitToApp
import androidx.compose.material.icons.filled.FactCheck
import androidx.compose.material.icons.filled.Fingerprint
import androidx.compose.material.icons.filled.GridView
import androidx.compose.material.icons.filled.Group
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Map
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material.icons.filled.Payments
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.PersonAdd
import androidx.compose.material.icons.filled.Poll
import androidx.compose.material.icons.filled.QrCode
import androidx.compose.material.icons.filled.QrCodeScanner
import androidx.compose.material.icons.filled.Schedule
import androidx.compose.material.icons.filled.School
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.SmartToy
import androidx.compose.material.icons.filled.SwapHoriz
import androidx.compose.material.icons.filled.Timeline
import androidx.compose.material.icons.filled.TrendingUp
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material.icons.filled.Work
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.res.painterResource
import com.hrmai.app.R
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.navigation.NavDestination.Companion.hierarchy
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import com.hrmai.app.core.di.AppContainer
import com.hrmai.app.core.ui.EmptyState
import com.hrmai.app.core.ui.HrmCard
import com.hrmai.app.core.ui.InitialAvatar
import com.hrmai.app.core.ui.KoraMascotAvatar
import com.hrmai.app.core.ui.KoraMotion
import com.hrmai.app.core.ui.LoadingState
import com.hrmai.app.core.ui.pressable
import com.hrmai.app.core.ui.theme.BorderGray
import com.hrmai.app.core.ui.theme.BrandBlue
import com.hrmai.app.core.ui.theme.BrandBlueSoft
import com.hrmai.app.core.ui.theme.CanvasGray
import com.hrmai.app.core.ui.theme.CharcoalElevated
import com.hrmai.app.core.ui.theme.CharcoalPrimary
import com.hrmai.app.core.ui.theme.DangerRed
import com.hrmai.app.core.ui.theme.DangerSoft
import com.hrmai.app.core.ui.theme.InkDark
import com.hrmai.app.core.ui.theme.InkMuted
import com.hrmai.app.core.ui.theme.SurfaceSubtle
import com.hrmai.app.core.ui.theme.TealGlow
import com.hrmai.app.feature.admin.AdminRoute
import com.hrmai.app.feature.announcements.AnnouncementsRoute
import com.hrmai.app.feature.assets.AssetsRoute
import com.hrmai.app.feature.attendance.AttendanceRoute
import com.hrmai.app.feature.attrition.AttritionRoute
import com.hrmai.app.feature.auth.LoginRoute
import com.hrmai.app.feature.briefing.BriefingRoute
import com.hrmai.app.feature.chatbot.ChatbotRoute
import com.hrmai.app.feature.checkin.CheckinScanRoute
import com.hrmai.app.feature.checkinadmin.CheckinAdminRoute
import com.hrmai.app.feature.cvcheck.CvCheckRoute
import com.hrmai.app.feature.departments.DepartmentsRoute
import com.hrmai.app.feature.disciplinary.DisciplinaryRoute
import com.hrmai.app.feature.documents.DocumentsRoute
import com.hrmai.app.feature.employees.EmployeeDetailRoute
import com.hrmai.app.feature.employees.EmployeesRoute
import com.hrmai.app.feature.feed.FeedRoute
import com.hrmai.app.feature.home.HomeRoute
import com.hrmai.app.feature.jd.JdGeneratorRoute
import com.hrmai.app.feature.jobs.JobDetailRoute
import com.hrmai.app.feature.jobs.JobsRoute
import com.hrmai.app.feature.journey.JourneyRoute
import com.hrmai.app.feature.kudos.KudosRoute
import com.hrmai.app.feature.leave.LeaveRoute
import com.hrmai.app.feature.mockinterview.MockInterviewRoute
import com.hrmai.app.feature.notifications.NotificationsRoute
import com.hrmai.app.feature.offboarding.OffboardingRoute
import com.hrmai.app.feature.offerletters.OfferLettersRoute
import com.hrmai.app.feature.onboarding.OnboardingRoute
import com.hrmai.app.feature.orgchart.OrgChartRoute
import com.hrmai.app.feature.payroll.PayrollRoute
import com.hrmai.app.feature.payrolladmin.PayrollAdminRoute
import com.hrmai.app.feature.performance.PerformanceRoute
import com.hrmai.app.feature.profile.ProfileRoute
import com.hrmai.app.feature.recruitment.RecruitmentJobRoute
import com.hrmai.app.feature.recruitment.RecruitmentRoute
import com.hrmai.app.feature.reports.ReportsRoute
import com.hrmai.app.feature.rewards.RewardsRoute
import com.hrmai.app.feature.shifts.ShiftsRoute
import com.hrmai.app.feature.shiftswaps.ShiftSwapsRoute
import com.hrmai.app.feature.skills.SkillsRoute
import com.hrmai.app.feature.surveys.SurveysRoute
import com.hrmai.app.feature.teamcalendar.TeamCalendarRoute
import com.hrmai.app.feature.training.TrainingRoute
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

object Routes {
    const val HOME = "home"
    const val ATTENDANCE = "attendance"
    const val CHATBOT = "chatbot"
    const val FEED = "feed"
    const val MORE = "more"
    const val LEAVE = "leave"
    const val PAYROLL = "payroll"
    const val KUDOS = "kudos"
    const val ANNOUNCEMENTS = "announcements"
    const val NOTIFICATIONS = "notifications"
    const val PROFILE = "profile"
    // Mo rong dong bo voi ban web
    const val REWARDS = "rewards"
    const val JOURNEY = "journey"
    const val PERFORMANCE = "performance"
    const val TRAINING = "training"
    const val SHIFTS = "shifts"
    const val ASSETS = "assets"
    const val DOCUMENTS = "documents"
    const val ONBOARDING = "onboarding"
    const val SKILLS = "skills"
    const val SURVEYS = "surveys"
    const val TEAM_CALENDAR = "team-calendar"
    const val EMPLOYEES = "employees"
    const val EMPLOYEE_DETAIL = "employee/{employeeId}"
    const val DEPARTMENTS = "departments"
    const val ORG_CHART = "org-chart"
    const val RECRUITMENT = "recruitment"
    const val RECRUITMENT_JOB = "recruitment-job/{jobId}"
    const val REPORTS = "reports"
    const val ATTRITION = "attrition"
    const val OFFBOARDING = "offboarding"
    const val PAYROLL_ADMIN = "payroll-admin"
    const val ADMIN = "admin"
    const val JOBS = "jobs"
    const val JOB_DETAIL = "job/{jobId}"
    const val CV_CHECK = "cv-check"
    const val MOCK_INTERVIEW = "mock-interview"
    // Dong bo v6 (goi 3 ban web)
    const val CHECKIN_SCAN = "checkin-scan"
    const val CHECKIN_ADMIN = "checkin-admin"
    const val JD_GENERATOR = "jd-generator"
    const val BRIEFING = "briefing"
    // Port 3 tính năng mới từ web (11/2026) — parity mobile = web
    const val OFFER_LETTERS = "offer-letters"
    const val SHIFT_SWAPS = "shift-swaps"
    const val DISCIPLINARY = "disciplinary"
}

private data class Tab(
    val route: String,
    val label: String,
    val icon: ImageVector,
    val selectedIcon: ImageVector,
)

/** Ma trận quyền mobile — mirror bản web (router.jsx guardedPage + AppLayout NAV_ITEMS).
 *  Màn hình không thuộc về role/hồ sơ thì ẨN HẲN: điều hướng về Trang chủ,
 *  không hiện trang/banner lỗi (đúng luật hiển thị theo role của bản web). */
private fun isRouteAllowed(route: String, role: String?, hasEmployee: Boolean): Boolean {
    val managerUp = role in setOf("manager", "hr", "admin")
    val hrUp = role in setOf("hr", "admin")
    // Route chi tiết đi kèm id thật ("employee/5") — xét theo route gốc.
    val base = when {
        route.startsWith("employee/") -> Routes.EMPLOYEES
        route.startsWith("recruitment-job/") -> Routes.RECRUITMENT
        route.startsWith("job/") -> Routes.JOBS
        else -> route
    }
    return when (base) {
        Routes.EMPLOYEES, Routes.DEPARTMENTS, Routes.ORG_CHART,
        Routes.TEAM_CALENDAR, Routes.RECRUITMENT, Routes.REPORTS,
        Routes.ATTRITION, Routes.DISCIPLINARY -> managerUp
        Routes.ADMIN -> role == "admin"
        Routes.OFFBOARDING, Routes.CHECKIN_ADMIN, Routes.BRIEFING,
        Routes.PAYROLL_ADMIN, Routes.OFFER_LETTERS -> hrUp
        // Hành trình / cửa hàng đổi thưởng chỉ dành cho tài khoản có hồ sơ
        // nhân viên (vd tài khoản admin thuần hệ thống thì ẩn).
        Routes.REWARDS, Routes.JOURNEY -> hasEmployee
        else -> true
    }
}

private val TABS = listOf(
    Tab(Routes.HOME, "Trang chủ", Icons.Outlined.Home, Icons.Filled.Home),
    Tab(Routes.ATTENDANCE, "Chấm công", Icons.Outlined.Fingerprint, Icons.Filled.Fingerprint),
    Tab(Routes.CHATBOT, "Kora AI", Icons.Outlined.SmartToy, Icons.Filled.SmartToy),
    Tab(Routes.FEED, "Bảng tin", Icons.Outlined.DynamicFeed, Icons.Filled.DynamicFeed),
    Tab(Routes.MORE, "Thêm", Icons.Outlined.GridView, Icons.Filled.GridView),
)

private val DETAIL_TITLES = mapOf(
    Routes.LEAVE to "Nghỉ phép",
    Routes.PAYROLL to "Lương của tôi",
    Routes.KUDOS to "Vinh danh",
    Routes.ANNOUNCEMENTS to "Thông báo công ty",
    Routes.NOTIFICATIONS to "Thông báo",
    Routes.PROFILE to "Hồ sơ cá nhân",
    Routes.REWARDS to "Cửa hàng đổi thưởng",
    Routes.JOURNEY to "Hành trình của tôi",
    Routes.PERFORMANCE to "KPI & OKR",
    Routes.TRAINING to "Đào tạo",
    Routes.SHIFTS to "Ca làm việc",
    Routes.SHIFT_SWAPS to "Đổi ca làm việc",
    Routes.ASSETS to "Tài sản",
    Routes.DOCUMENTS to "Tài liệu & giấy xác nhận",
    Routes.ONBOARDING to "Onboarding",
    Routes.SKILLS to "Bản đồ kỹ năng",
    Routes.SURVEYS to "Khảo sát gắn kết",
    Routes.TEAM_CALENDAR to "Lịch nhóm",
    Routes.EMPLOYEES to "Nhân viên",
    Routes.EMPLOYEE_DETAIL to "Chi tiết nhân viên",
    Routes.DEPARTMENTS to "Phòng ban",
    Routes.ORG_CHART to "Sơ đồ tổ chức",
    Routes.RECRUITMENT to "Tuyển dụng",
    Routes.RECRUITMENT_JOB to "Chi tiết tuyển dụng",
    Routes.REPORTS to "Báo cáo",
    Routes.ATTRITION to "Rủi ro nghỉ việc",
    Routes.OFFBOARDING to "Quy trình nghỉ việc",
    Routes.DISCIPLINARY to "Kỷ luật",
    Routes.PAYROLL_ADMIN to "Quản lý lương",
    Routes.ADMIN to "Quản trị tài khoản",
    Routes.JOBS to "Việc làm đang mở",
    Routes.JOB_DETAIL to "Chi tiết việc làm",
    Routes.CV_CHECK to "Kiểm tra CV bằng AI",
    Routes.MOCK_INTERVIEW to "Phỏng vấn thử AI",
    Routes.CHECKIN_SCAN to "Chấm công QR + GPS",
    Routes.CHECKIN_ADMIN to "Mã QR chấm công",
    Routes.JD_GENERATOR to "Tạo JD bằng AI",
    Routes.BRIEFING to "Báo cáo điều hành",
    Routes.OFFER_LETTERS to "Thư mời nhận việc",
)

private enum class AppStage { SPLASH, LOGIN, MAIN }

@Composable
fun HrmNavHost(container: AppContainer) {
    val session by container.sessionStore.sessionFlow.collectAsState()
    val sessionKnown by container.sessionStore.sessionKnown.collectAsState()
    // Giữ màn mở app tối thiểu 1050ms để nhịp thương hiệu Kora chạy trọn vẹn, không bị chớp.
    var introDone by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) {
        delay(1050L)
        introDone = true
    }
    val stage = when {
        !sessionKnown || !introDone -> AppStage.SPLASH
        session == null -> AppStage.LOGIN
        else -> AppStage.MAIN
    }
    AnimatedContent(
        targetState = stage,
        transitionSpec = {
            (fadeIn(tween(340, easing = FastOutSlowInEasing)) +
                scaleIn(tween(340, easing = FastOutSlowInEasing), initialScale = 0.985f)) togetherWith
                fadeOut(tween(240))
        },
        label = "appStage",
    ) { target ->
        when (target) {
            AppStage.SPLASH -> SessionSplash()
            AppStage.LOGIN -> LoginRoute(container)
            AppStage.MAIN -> MainShell(container)
        }
    }
}

/** Màn mở app Kora: phong cách Warm Ivory Editorial, huy hiệu sứ và đường kẻ kiến trúc mảnh. */
@Composable
private fun SessionSplash() {
    val frameProgress = remember { Animatable(0f) }
    val medallionProgress = remember { Animatable(0f) }
    val textProgress = remember { Animatable(0f) }
    val ruleProgress = remember { Animatable(0f) }
    val sheenProgress = remember { Animatable(0f) }
    val barProgress = remember { Animatable(0f) }

    LaunchedEffect(Unit) {
        frameProgress.animateTo(
            targetValue = 1f,
            animationSpec = tween(620, easing = FastOutSlowInEasing),
        )
    }
    LaunchedEffect(Unit) {
        medallionProgress.animateTo(
            targetValue = 1f,
            animationSpec = spring(
                dampingRatio = 0.82f,
                stiffness = Spring.StiffnessMediumLow,
            ),
        )
    }
    LaunchedEffect(Unit) {
        delay(160L)
        textProgress.animateTo(
            targetValue = 1f,
            animationSpec = tween(420, easing = FastOutSlowInEasing),
        )
    }
    LaunchedEffect(Unit) {
        delay(240L)
        ruleProgress.animateTo(
            targetValue = 1f,
            animationSpec = tween(400, easing = FastOutSlowInEasing),
        )
    }
    LaunchedEffect(Unit) {
        delay(340L)
        sheenProgress.animateTo(
            targetValue = 1f,
            animationSpec = tween(560, easing = FastOutSlowInEasing),
        )
    }
    LaunchedEffect(Unit) {
        delay(260L)
        barProgress.animateTo(
            targetValue = 1f,
            animationSpec = tween(650, easing = FastOutSlowInEasing),
        )
    }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(
                Brush.verticalGradient(
                    listOf(Color(0xFFF8F7F2), Color(0xFFEFECE3)),
                ),
            ),
        contentAlignment = Alignment.Center,
    ) {
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 32.dp)
                .graphicsLayer { translationY = -20.dp.toPx() },
        ) {
            // Neo vòng tròn kiến trúc trực tiếp vào tâm huy hiệu sứ để luôn đồng tâm mọi tỷ lệ màn hình
            Box(contentAlignment = Alignment.Center) {
                Canvas(modifier = Modifier.size(112.dp)) {
                    val f = frameProgress.value
                    val strokePx = 1.dp.toPx()
                    val lineColor = Color(0xFFD9D5C9)

                    drawCircle(
                        color = lineColor.copy(alpha = 0.62f * f),
                        radius = 84.dp.toPx(),
                        center = center,
                        style = Stroke(width = strokePx),
                    )
                    drawCircle(
                        color = lineColor.copy(alpha = 0.34f * f),
                        radius = 126.dp.toPx(),
                        center = center,
                        style = Stroke(width = strokePx),
                    )

                    val halfSpan = 165.dp.toPx() * f
                    drawLine(
                        color = lineColor.copy(alpha = 0.45f * f),
                        start = Offset(center.x - halfSpan, center.y),
                        end = Offset(center.x + halfSpan, center.y),
                        strokeWidth = strokePx,
                    )
                }

                // Huy hiệu sứ Kora viền ấm 1dp + ánh lướt chéo 1 nhịp
                Box(
                    modifier = Modifier
                        .graphicsLayer {
                            val p = medallionProgress.value
                            scaleX = 0.88f + 0.12f * p
                            scaleY = 0.88f + 0.12f * p
                            translationY = (1f - p) * 18f
                            alpha = p.coerceIn(0f, 1f)
                        }
                        .size(112.dp)
                        .shadow(
                            elevation = 10.dp,
                            shape = CircleShape,
                            ambientColor = Color(0x1A171918),
                            spotColor = Color(0x1A171918),
                        )
                        .clip(CircleShape)
                        .background(Color.White)
                        .border(1.dp, Color(0xFFE2DDD0), CircleShape)
                        .padding(6.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    Image(
                        painter = painterResource(R.drawable.kora_logo),
                        contentDescription = "Kora",
                        contentScale = ContentScale.Crop,
                        modifier = Modifier
                            .fillMaxSize()
                            .clip(CircleShape)
                            .border(1.dp, Color(0xFFC83E32).copy(alpha = 0.22f), CircleShape),
                    )
                    Canvas(
                        modifier = Modifier
                            .fillMaxSize()
                            .clip(CircleShape),
                    ) {
                        val s = sheenProgress.value
                        if (s in 0.01f..0.99f) {
                            val x = size.width * (-0.5f + 2.0f * s)
                            val band = size.width * 0.42f
                            drawRect(
                                brush = Brush.linearGradient(
                                    colors = listOf(
                                        Color.Transparent,
                                        Color.White.copy(alpha = 0.26f),
                                        Color.Transparent,
                                    ),
                                    start = Offset(x - band, 0f),
                                    end = Offset(x + band, size.height),
                                ),
                            )
                        }
                    }
                }
            }

            Spacer(Modifier.height(22.dp))

            Column(
                horizontalAlignment = Alignment.CenterHorizontally,
                modifier = Modifier.graphicsLayer {
                    val p = textProgress.value
                    alpha = p
                    translationY = (1f - p) * 14f
                },
            ) {
                Text(
                    text = "Kora",
                    fontSize = 38.sp,
                    fontWeight = FontWeight.ExtraBold,
                    letterSpacing = (-1.2).sp,
                    color = InkDark,
                )
                Spacer(Modifier.height(10.dp))
                Box(
                    modifier = Modifier
                        .width((28f * ruleProgress.value).dp)
                        .height(2.dp)
                        .clip(RoundedCornerShape(50))
                        .background(BrandBlue),
                )
                Spacer(Modifier.height(10.dp))
                Text(
                    text = "PEOPLE OPERATIONS",
                    fontSize = 11.sp,
                    fontWeight = FontWeight.SemiBold,
                    letterSpacing = 3.2.sp,
                    color = InkMuted,
                )
            }

            Spacer(Modifier.height(28.dp))

            // Đường nạp mực siêu mảnh
            Box(
                modifier = Modifier
                    .width(56.dp)
                    .height(2.dp)
                    .clip(RoundedCornerShape(50))
                    .background(InkDark.copy(alpha = 0.10f)),
            ) {
                Box(
                    modifier = Modifier
                        .fillMaxWidth(barProgress.value.coerceIn(0f, 1f))
                        .height(2.dp)
                        .clip(RoundedCornerShape(50))
                        .background(InkDark.copy(alpha = 0.72f)),
                )
            }
        }

        Text(
            text = "Kora Workspace",
            fontSize = 11.5.sp,
            fontWeight = FontWeight.Medium,
            letterSpacing = 1.2.sp,
            color = Color(0xFF8B887E),
            modifier = Modifier
                .align(Alignment.BottomCenter)
                .navigationBarsPadding()
                .padding(bottom = 28.dp),
        )
    }
}

@OptIn(ExperimentalMaterial3Api::class, ExperimentalSharedTransitionApi::class)
@Composable
private fun MainShell(container: AppContainer) {
    val navController = rememberNavController()
    val backStack by navController.currentBackStackEntryAsState()
    val currentRoute = backStack?.destination?.route
    val isTab = TABS.any { it.route == currentRoute }
    val scope = rememberCoroutineScope()
    val session by container.sessionStore.sessionFlow.collectAsState()
    val sessionUser = session?.user

    fun openRoute(route: String) {
        // Guard lặng theo role/hồ sơ: route không thuộc về người dùng thì về
        // Trang chủ thay vì mở màn hình rồi báo lỗi (mirror RouteGuard web).
        val target = if (isRouteAllowed(route, sessionUser?.role, sessionUser?.employeeId != null)) {
            route
        } else {
            Routes.HOME
        }
        navController.navigate(target) {
            popUpTo(navController.graph.findStartDestination().id) { saveState = true }
            launchSingleTop = true
            restoreState = true
        }
    }

    Scaffold(
        containerColor = CanvasGray,
        topBar = {
            // 3 man chi tiet co tieu de + nut quay lai rieng trong man hinh
            val hasOwnHeader = currentRoute in setOf(
                Routes.EMPLOYEE_DETAIL, Routes.RECRUITMENT_JOB, Routes.JOB_DETAIL,
            )
            if (!isTab && currentRoute != null && !hasOwnHeader) {
                Column(modifier = Modifier.background(Color.White)) {
                    TopAppBar(
                        title = {
                            Text(
                                text = DETAIL_TITLES[currentRoute] ?: "",
                                style = MaterialTheme.typography.titleMedium,
                                fontWeight = FontWeight.Bold,
                                color = InkDark,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                        },
                        colors = TopAppBarDefaults.topAppBarColors(
                            containerColor = Color.White,
                            navigationIconContentColor = InkDark,
                        ),
                        navigationIcon = {
                            Box(
                                modifier = Modifier
                                    .padding(start = 12.dp, end = 6.dp)
                                    .size(36.dp)
                                    .clip(RoundedCornerShape(12.dp))
                                    .background(SurfaceSubtle)
                                    .pressable { navController.popBackStack() },
                                contentAlignment = Alignment.Center,
                            ) {
                                Icon(
                                    Icons.AutoMirrored.Filled.ArrowBack,
                                    contentDescription = "Quay lại",
                                    tint = InkDark,
                                    modifier = Modifier.size(18.dp),
                                )
                            }
                        },
                    )
                    HorizontalDivider(color = BorderGray)
                }
            }
        },
        bottomBar = {
            val haptic = LocalHapticFeedback.current
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(Color.Transparent)
                    .navigationBarsPadding()
                    .padding(horizontal = 14.dp, vertical = 10.dp),
                contentAlignment = Alignment.Center,
            ) {
                Surface(
                    modifier = Modifier
                        .fillMaxWidth()
                        .border(1.dp, BorderGray, RoundedCornerShape(26.dp)),
                    shape = RoundedCornerShape(26.dp),
                    color = Color.White,
                    shadowElevation = 8.dp,
                    tonalElevation = 0.dp,
                ) {
                    // Pill trượt spring đa sắc bằng drawBehind (phase deferral: 0 recomposition theo từng frame)
                    val selectedIndex = TABS.indexOfFirst { tab ->
                        backStack?.destination?.hierarchy?.any { it.route == tab.route } == true
                    }.coerceAtLeast(0)
                    val tabPillColors = listOf(
                        Color(0xFFCCFBF1) to Color(0xFF0D9488), // Trang chủ: Emerald Teal
                        Color(0xFFE0F2FE) to Color(0xFF0284C7), // Chấm công: Sky Blue
                        CharcoalPrimary to Color.White,          // Kora AI: Charcoal
                        Color(0xFFFEF3C7) to Color(0xFFD97706), // Bảng tin: Warm Amber
                        Color(0xFFEDE9FE) to Color(0xFF7C3AED), // Thêm: Vivid Violet
                    )
                    val indicatorSlot = animateFloatAsState(
                        targetValue = selectedIndex.toFloat(),
                        animationSpec = KoraMotion.expressiveSpring(),
                        label = "dockIndicatorSlot",
                    )
                    val indicatorColor = animateColorAsState(
                        targetValue = tabPillColors[selectedIndex % tabPillColors.size].first,
                        animationSpec = tween(220, easing = FastOutSlowInEasing),
                        label = "dockIndicatorColor",
                    )
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 6.dp, vertical = 6.dp)
                            .drawBehind {
                                val slotWidth = size.width / TABS.size
                                val left = indicatorSlot.value * slotWidth
                                val r = 20.dp.toPx()
                                drawRoundRect(
                                    color = indicatorColor.value,
                                    topLeft = Offset(left, 0f),
                                    size = Size(slotWidth, size.height),
                                    cornerRadius = CornerRadius(r, r),
                                )
                            },
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        TABS.forEachIndexed { tabIdx, tab ->
                            val selected = backStack?.destination?.hierarchy?.any { it.route == tab.route } == true
                            val isKora = tab.route == Routes.CHATBOT
                            val iconScale = animateFloatAsState(
                                targetValue = if (selected) 1.12f else 1f,
                                animationSpec = KoraMotion.expressiveSpring(),
                                label = "navIconScale",
                            )
                            val fg by animateColorAsState(
                                targetValue = if (selected) tabPillColors[tabIdx % tabPillColors.size].second else InkMuted,
                                animationSpec = tween(180),
                                label = "navFgColor",
                            )
                            val interaction = remember { MutableInteractionSource() }
                            Column(
                                modifier = Modifier
                                    .weight(1f)
                                    .clip(RoundedCornerShape(20.dp))
                                    .clickable(
                                        interactionSource = interaction,
                                        indication = null,
                                    ) {
                                        haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                                        openRoute(tab.route)
                                    }
                                    .padding(vertical = 7.dp, horizontal = 4.dp),
                                horizontalAlignment = Alignment.CenterHorizontally,
                                verticalArrangement = Arrangement.Center,
                            ) {
                                Box(
                                    modifier = Modifier.graphicsLayer {
                                        val s = iconScale.value
                                        scaleX = s
                                        scaleY = s
                                    },
                                ) {
                                    if (isKora) {
                                        KoraMascotAvatar(
                                            sizeDp = 26,
                                            celebrate = selected,
                                        )
                                    } else {
                                        Icon(
                                            imageVector = if (selected) tab.selectedIcon else tab.icon,
                                            contentDescription = tab.label,
                                            tint = fg,
                                            modifier = Modifier.size(22.dp),
                                        )
                                    }
                                }
                                Spacer(Modifier.height(3.dp))
                                Text(
                                    text = tab.label,
                                    style = MaterialTheme.typography.labelSmall,
                                    fontWeight = if (selected) FontWeight.Bold else FontWeight.Medium,
                                    color = fg,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                            }
                        }
                    }
                }
            }
        },
    ) { padding ->
        SharedTransitionLayout(modifier = Modifier.fillMaxSize().padding(padding)) {
            val sharedScope = this
            NavHost(
                navController = navController,
                startDestination = Routes.HOME,
                modifier = Modifier.fillMaxSize(),
            enterTransition = {
                slideIntoContainer(
                    AnimatedContentTransitionScope.SlideDirection.Left,
                    tween(280, easing = FastOutSlowInEasing),
                ) { it / 5 } + fadeIn(tween(240)) + scaleIn(tween(280), initialScale = 0.97f)
            },
            exitTransition = {
                slideOutOfContainer(
                    AnimatedContentTransitionScope.SlideDirection.Left,
                    tween(240, easing = FastOutSlowInEasing),
                ) { it / 8 } + fadeOut(tween(180)) + scaleOut(tween(240), targetScale = 0.98f)
            },
            popEnterTransition = {
                slideIntoContainer(
                    AnimatedContentTransitionScope.SlideDirection.Right,
                    tween(280, easing = FastOutSlowInEasing),
                ) { it / 5 } + fadeIn(tween(240)) + scaleIn(tween(280), initialScale = 0.98f)
            },
            popExitTransition = {
                slideOutOfContainer(
                    AnimatedContentTransitionScope.SlideDirection.Right,
                    tween(240, easing = FastOutSlowInEasing),
                ) { it / 8 } + fadeOut(tween(180)) + scaleOut(tween(240), targetScale = 0.97f)
            },
        ) {
            composable(Routes.HOME) {
                HomeRoute(
                    container = container,
                    onOpenRoute = { openRoute(it) },
                    onOpenNotifications = { navController.navigate(Routes.NOTIFICATIONS) },
                )
            }
            composable(Routes.ATTENDANCE) { AttendanceRoute(container) }
            composable(Routes.CHATBOT) { ChatbotRoute(container) }
            composable(Routes.FEED) { FeedRoute(container) }
            composable(Routes.MORE) {
                MoreRoute(
                    container = container,
                    onOpenRoute = { route ->
                        // Menu đã ẩn mục không thuộc role; đây là chốt chặn
                        // cuối nếu route lọt qua bằng đường khác.
                        if (isRouteAllowed(route, sessionUser?.role, sessionUser?.employeeId != null)) {
                            navController.navigate(route)
                        }
                    },
                    onLogout = { scope.launch { container.sessionStore.clear() } },
                )
            }
            composable(Routes.LEAVE) { LeaveRoute(container) }
            composable(Routes.PAYROLL) { PayrollRoute(container) }
            composable(Routes.KUDOS) { KudosRoute(container) }
            composable(Routes.ANNOUNCEMENTS) { AnnouncementsRoute(container) }
            composable(Routes.NOTIFICATIONS) { NotificationsRoute(container) }
            composable(Routes.PROFILE) { ProfileRoute(container) }
            // ===== Mo rong dong bo ban web =====
            composable(Routes.REWARDS) { RewardsRoute(container) }
            composable(Routes.JOURNEY) { JourneyRoute(container) }
            composable(Routes.PERFORMANCE) { PerformanceRoute(container) }
            composable(Routes.TRAINING) { TrainingRoute(container) }
            composable(Routes.SHIFTS) { ShiftsRoute(container) }
            composable(Routes.ASSETS) { AssetsRoute(container) }
            composable(Routes.DOCUMENTS) { DocumentsRoute(container) }
            composable(Routes.ONBOARDING) { OnboardingRoute(container) }
            composable(Routes.SKILLS) { SkillsRoute(container) }
            composable(Routes.SURVEYS) { SurveysRoute(container) }
            composable(Routes.TEAM_CALENDAR) { TeamCalendarRoute(container) }
            composable(Routes.EMPLOYEES) {
                EmployeesRoute(
                    container,
                    onOpenEmployee = { id -> navController.navigate("employee/$id") },
                    sharedTransitionScope = sharedScope,
                    animatedVisibilityScope = this,
                )
            }
            composable(
                Routes.EMPLOYEE_DETAIL,
                arguments = listOf(navArgument("employeeId") { type = NavType.IntType }),
            ) { entry ->
                EmployeeDetailRoute(
                    container,
                    entry.arguments?.getInt("employeeId") ?: 0,
                    onBack = { navController.popBackStack() },
                    sharedTransitionScope = sharedScope,
                    animatedVisibilityScope = this,
                )
            }
            composable(Routes.DEPARTMENTS) { DepartmentsRoute(container) }
            composable(Routes.ORG_CHART) { OrgChartRoute(container) }
            composable(Routes.RECRUITMENT) {
                RecruitmentRoute(
                    container,
                    onOpenJob = { id -> navController.navigate("recruitment-job/$id") },
                    onOpenJdGenerator = { navController.navigate(Routes.JD_GENERATOR) },
                )
            }
            composable(
                Routes.RECRUITMENT_JOB,
                arguments = listOf(navArgument("jobId") { type = NavType.IntType }),
            ) { entry ->
                RecruitmentJobRoute(
                    container,
                    entry.arguments?.getInt("jobId") ?: 0,
                    onBack = { navController.popBackStack() },
                )
            }
            composable(Routes.REPORTS) { ReportsRoute(container) }
            composable(Routes.ATTRITION) { AttritionRoute(container) }
            composable(Routes.OFFBOARDING) { OffboardingRoute(container) }
            composable(Routes.PAYROLL_ADMIN) { PayrollAdminRoute(container) }
            composable(Routes.ADMIN) { AdminRoute(container) }
            composable(Routes.JOBS) {
                JobsRoute(
                    container,
                    onOpenJob = { id -> navController.navigate("job/$id") },
                    sharedTransitionScope = sharedScope,
                    animatedVisibilityScope = this,
                )
            }
            composable(
                Routes.JOB_DETAIL,
                arguments = listOf(navArgument("jobId") { type = NavType.IntType }),
            ) { entry ->
                JobDetailRoute(
                    container,
                    entry.arguments?.getInt("jobId") ?: 0,
                    onBack = { navController.popBackStack() },
                    sharedTransitionScope = sharedScope,
                    animatedVisibilityScope = this,
                )
            }
            composable(Routes.CV_CHECK) { CvCheckRoute(container) }
            composable(Routes.MOCK_INTERVIEW) { MockInterviewRoute(container) }
            // ===== Dong bo v6 =====
            composable(Routes.CHECKIN_SCAN) { CheckinScanRoute(container) }
            composable(Routes.CHECKIN_ADMIN) { CheckinAdminRoute(container) }
            composable(Routes.JD_GENERATOR) { JdGeneratorRoute(container) }
            composable(Routes.BRIEFING) { BriefingRoute(container) }
            // Port 3 tính năng mới từ web (11/2026)
            composable(Routes.OFFER_LETTERS) { OfferLettersRoute(container) }
            composable(Routes.SHIFT_SWAPS) { ShiftSwapsRoute(container) }
            composable(Routes.DISCIPLINARY) { DisciplinaryRoute(container) }
            }
        }
    }
}

private data class MenuSection(val title: String?, val items: List<Triple<String, String, ImageVector>>)

@Composable
private fun MoreRoute(
    container: AppContainer,
    onOpenRoute: (String) -> Unit,
    onLogout: () -> Unit,
) {
    var showLogoutDialog by remember { mutableStateOf(false) }
    val session by container.sessionStore.sessionFlow.collectAsState()
    val user = session?.user
    val role = user?.role ?: "employee"
    val isManagerUp = role in listOf("manager", "hr", "admin")
    val isHrUp = role in listOf("hr", "admin")
    // Tài khoản thuần hệ thống (vd admin) không gắn hồ sơ nhân viên thì ẩn
    // các mục cá nhân cần hồ sơ — mirror needsEmployee của bản web.
    val hasEmployee = user?.employeeId != null

    val sections = buildList {
        add(
            MenuSection(
                null,
                buildList {
                    add(Triple(Routes.LEAVE, "Nghỉ phép", Icons.Filled.EventAvailable))
                    add(Triple(Routes.CHECKIN_SCAN, "Chấm công QR + GPS", Icons.Filled.QrCodeScanner))
                    add(Triple(Routes.PAYROLL, "Lương của tôi", Icons.Filled.Payments))
                    add(Triple(Routes.KUDOS, "Vinh danh & điểm thưởng", Icons.Filled.EmojiEvents))
                    if (hasEmployee) {
                        add(Triple(Routes.REWARDS, "Cửa hàng đổi thưởng", Icons.Filled.CardGiftcard))
                        add(Triple(Routes.JOURNEY, "Hành trình của tôi", Icons.Filled.Timeline))
                    }
                    add(Triple(Routes.ANNOUNCEMENTS, "Thông báo công ty", Icons.Filled.Campaign))
                    add(Triple(Routes.NOTIFICATIONS, "Thông báo cá nhân", Icons.Filled.Notifications))
                    add(Triple(Routes.PROFILE, "Hồ sơ cá nhân", Icons.Filled.Person))
                },
            )
        )
        add(
            MenuSection(
                "Công việc & phát triển",
                buildList {
                    add(Triple(Routes.PERFORMANCE, "KPI & OKR", Icons.Filled.TrendingUp))
                    add(Triple(Routes.TRAINING, "Đào tạo", Icons.Filled.School))
                    add(Triple(Routes.SHIFTS, "Ca làm việc", Icons.Filled.Schedule))
                    add(Triple(Routes.SHIFT_SWAPS, "Đổi ca làm việc", Icons.Filled.SwapHoriz))
                    add(Triple(Routes.ASSETS, "Tài sản của tôi", Icons.Filled.Devices))
                    add(Triple(Routes.DOCUMENTS, "Tài liệu & giấy xác nhận", Icons.Filled.Description))
                    add(Triple(Routes.ONBOARDING, "Onboarding", Icons.Filled.PersonAdd))
                    add(Triple(Routes.SKILLS, "Bản đồ kỹ năng", Icons.Filled.Map))
                    add(Triple(Routes.SURVEYS, "Khảo sát gắn kết", Icons.Filled.Poll))
                    // Lịch team chỉ dành cho manager trở lên (bản web cũng vậy).
                    if (isManagerUp) {
                        add(Triple(Routes.TEAM_CALENDAR, "Lịch nhóm", Icons.Filled.CalendarToday))
                    }
                },
            )
        )
        if (isManagerUp) {
            add(
                MenuSection(
                    "Quản lý",
                    buildList {
                        add(Triple(Routes.EMPLOYEES, "Nhân viên", Icons.Filled.Group))
                        add(Triple(Routes.DEPARTMENTS, "Phòng ban", Icons.Filled.Business))
                        add(Triple(Routes.ORG_CHART, "Sơ đồ tổ chức", Icons.Filled.AccountTree))
                        add(Triple(Routes.RECRUITMENT, "Tuyển dụng", Icons.Filled.Assignment))
                        add(Triple(Routes.REPORTS, "Báo cáo", Icons.Filled.Assessment))
                        add(Triple(Routes.ATTRITION, "Rủi ro nghỉ việc", Icons.Filled.Warning))
                        add(Triple(Routes.DISCIPLINARY, "Kỷ luật", Icons.Filled.Warning))
                    },
                )
            )
        }
        if (isHrUp) {
            add(
                MenuSection(
                    "HR & hệ thống",
                    buildList {
                        add(Triple(Routes.CHECKIN_ADMIN, "Mã QR chấm công", Icons.Filled.QrCode))
                        add(Triple(Routes.BRIEFING, "Báo cáo điều hành", Icons.Filled.Assessment))
                        add(Triple(Routes.OFFBOARDING, "Quy trình nghỉ việc", Icons.Filled.ExitToApp))
                        add(Triple(Routes.OFFER_LETTERS, "Thư mời nhận việc", Icons.Filled.Description))
                        add(Triple(Routes.PAYROLL_ADMIN, "Quản lý lương", Icons.Filled.Payments))
                        if (role == "admin") {
                            add(Triple(Routes.ADMIN, "Quản trị tài khoản", Icons.Filled.Settings))
                        }
                    },
                )
            )
        }
        add(
            MenuSection(
                "Trải nghiệm ứng viên",
                listOf(
                    Triple(Routes.JOBS, "Việc làm đang mở", Icons.Filled.Work),
                    Triple(Routes.CV_CHECK, "Kiểm tra CV bằng AI", Icons.Filled.FactCheck),
                    Triple(Routes.MOCK_INTERVIEW, "Phỏng vấn thử AI", Icons.Filled.SmartToy),
                ),
            )
        )
    }

    // Thứ tự nhóm theo role: nhóm liên quan nhất của role hiện lên đầu.
    // Chỉ đổi thứ tự hiển thị — nội dung và quyền hiển thị (gating) của từng nhóm giữ nguyên.
    val sectionOrder: List<String?> = when (role) {
        "hr", "admin" -> listOf("HR & hệ thống", "Quản lý", null, "Công việc & phát triển", "Trải nghiệm ứng viên")
        "manager" -> listOf("Quản lý", null, "Công việc & phát triển", "Trải nghiệm ứng viên", "HR & hệ thống")
        else -> listOf(null, "Công việc & phát triển", "Quản lý", "HR & hệ thống", "Trải nghiệm ứng viên")
    }
    val orderedSections = sections.sortedBy { sectionOrder.indexOf(it.title) }

    var query by remember { mutableStateOf("") }
    val normalizedQuery = query.trim().lowercase()
    val filteredSections = remember(orderedSections, normalizedQuery) {
        if (normalizedQuery.isEmpty()) orderedSections
        else orderedSections.mapNotNull { sec ->
            val matched = sec.items.filter { (_, label, _) ->
                label.lowercase().contains(normalizedQuery)
            }
            if (matched.isEmpty()) null else sec.copy(items = matched)
        }
    }
    val roleLabel = when (role) {
        "admin" -> "Quản trị viên"
        "hr" -> "Nhân sự (HR)"
        "manager" -> "Quản lý"
        else -> "Nhân viên"
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(CanvasGray)
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 16.dp, vertical = 14.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        // Thẻ hồ sơ Charcoal × Deep Teal — bấm để mở Hồ sơ cá nhân
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(22.dp))
                .background(
                    Brush.linearGradient(
                        listOf(CharcoalPrimary, CharcoalElevated),
                    ),
                )
                .pressable { onOpenRoute(Routes.PROFILE) }
                .padding(16.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                InitialAvatar(user?.fullName, 54)
                Column(
                    modifier = Modifier
                        .weight(1f)
                        .padding(start = 14.dp),
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            user?.fullName ?: "—",
                            style = MaterialTheme.typography.titleMedium,
                            fontWeight = FontWeight.Bold,
                            color = Color.White,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f, fill = false),
                        )
                        Spacer(Modifier.width(8.dp))
                        Box(
                            modifier = Modifier
                                .clip(RoundedCornerShape(50))
                                .background(BrandBlue.copy(alpha = 0.28f))
                                .border(1.dp, TealGlow.copy(alpha = 0.35f), RoundedCornerShape(50))
                                .padding(horizontal = 8.dp, vertical = 2.dp),
                        ) {
                            Text(
                                text = roleLabel,
                                style = MaterialTheme.typography.labelSmall,
                                color = TealGlow,
                                fontWeight = FontWeight.SemiBold,
                            )
                        }
                    }
                    val subtitle = listOfNotNull(user?.positionName, user?.departmentName)
                        .filter { it.isNotBlank() }
                        .joinToString(" · ")
                    if (subtitle.isNotBlank()) {
                        Spacer(Modifier.height(3.dp))
                        Text(
                            subtitle,
                            style = MaterialTheme.typography.bodySmall,
                            color = Color.White.copy(alpha = 0.72f),
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                }
                Icon(
                    Icons.Filled.ChevronRight,
                    contentDescription = "Xem hồ sơ",
                    tint = Color.White.copy(alpha = 0.6f),
                )
            }
        }

        // Thanh lọc nhanh chức năng (30+ màn hình HRM)
        OutlinedTextField(
            value = query,
            onValueChange = { query = it },
            placeholder = {
                Text(
                    "Tìm nhanh chức năng...",
                    style = MaterialTheme.typography.bodyMedium,
                    color = InkMuted,
                )
            },
            leadingIcon = {
                Icon(
                    Icons.Filled.Search,
                    contentDescription = null,
                    tint = InkMuted,
                    modifier = Modifier.size(20.dp),
                )
            },
            trailingIcon = {
                if (query.isNotEmpty()) {
                    IconButton(onClick = { query = "" }) {
                        Icon(
                            Icons.Filled.Close,
                            contentDescription = "Xóa",
                            tint = InkMuted,
                            modifier = Modifier.size(18.dp),
                        )
                    }
                }
            },
            singleLine = true,
            shape = RoundedCornerShape(16.dp),
            colors = OutlinedTextFieldDefaults.colors(
                focusedContainerColor = Color.White,
                unfocusedContainerColor = Color.White,
                focusedBorderColor = BrandBlue,
                unfocusedBorderColor = BorderGray,
            ),
            modifier = Modifier.fillMaxWidth(),
        )

        if (filteredSections.isEmpty()) {
            EmptyState("Không tìm thấy chức năng khớp với \"$query\".")
        } else {
            filteredSections.forEach { section ->
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (section.title != null) {
                        Text(
                            section.title,
                            style = MaterialTheme.typography.titleSmall,
                            fontWeight = FontWeight.SemiBold,
                            color = InkMuted,
                            modifier = Modifier.padding(start = 4.dp, top = 6.dp),
                        )
                    }
                    HrmCard(
                        modifier = Modifier.fillMaxWidth(),
                        contentPadding = PaddingValues(horizontal = 8.dp, vertical = 4.dp),
                    ) {
                        Column {
                            section.items.forEachIndexed { index, (route, label, icon) ->
                                MoreMenuRow(
                                    label = label,
                                    icon = icon,
                                    onClick = { onOpenRoute(route) },
                                )
                                if (index < section.items.lastIndex) {
                                    HorizontalDivider(
                                        color = BorderGray.copy(alpha = 0.75f),
                                        modifier = Modifier.padding(start = 54.dp, end = 8.dp),
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }

        HrmCard(
            modifier = Modifier.fillMaxWidth(),
            contentPadding = PaddingValues(horizontal = 8.dp, vertical = 4.dp),
        ) {
            MoreMenuRow(
                label = "Đăng xuất",
                icon = Icons.AutoMirrored.Filled.Logout,
                tint = DangerRed,
                iconBg = DangerSoft,
                labelColor = DangerRed,
                showChevron = false,
                onClick = { showLogoutDialog = true },
            )
        }

        Text(
            "Kora Mobile v2.0 · Đồng bộ thời gian thực với bản web",
            style = MaterialTheme.typography.labelSmall,
            color = InkMuted,
            modifier = Modifier
                .align(Alignment.CenterHorizontally)
                .padding(top = 4.dp, bottom = 8.dp),
        )
    }

    if (showLogoutDialog) {
        AlertDialog(
            onDismissRequest = { showLogoutDialog = false },
            title = { Text("Đăng xuất?") },
            text = { Text("Bạn sẽ cần đăng nhập lại để tiếp tục sử dụng ứng dụng.") },
            confirmButton = {
                TextButton(
                    onClick = {
                        showLogoutDialog = false
                        onLogout()
                    },
                ) { Text("Đăng xuất", color = DangerRed) }
            },
            dismissButton = {
                TextButton(onClick = { showLogoutDialog = false }) { Text("Huỷ") }
            },
        )
    }
}

/** Một hàng mục menu hiện đại: huy hiệu icon bo góc 36dp + nhãn + chevron. */
@Composable
private fun MoreMenuRow(
    label: String,
    icon: ImageVector,
    tint: Color? = null,
    iconBg: Color? = null,
    labelColor: Color? = null,
    showChevron: Boolean = true,
    onClick: () -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .height(54.dp)
            .clip(RoundedCornerShape(14.dp))
            .pressable { onClick() }
            .padding(horizontal = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(
            modifier = Modifier
                .size(36.dp)
                .clip(RoundedCornerShape(10.dp))
                .background(iconBg ?: BrandBlueSoft),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                icon,
                contentDescription = label,
                tint = tint ?: BrandBlue,
                modifier = Modifier.size(19.dp),
            )
        }
        Text(
            label,
            style = MaterialTheme.typography.bodyLarge,
            fontWeight = FontWeight.Medium,
            color = labelColor ?: InkDark,
            modifier = Modifier.padding(start = 12.dp).weight(1f),
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
        if (showChevron) {
            Icon(
                Icons.Filled.ChevronRight,
                contentDescription = null,
                tint = InkMuted.copy(alpha = 0.7f),
                modifier = Modifier.size(20.dp),
            )
        }
    }
}
