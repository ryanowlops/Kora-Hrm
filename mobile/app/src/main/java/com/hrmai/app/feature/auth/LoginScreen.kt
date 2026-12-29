package com.hrmai.app.feature.auth

import android.app.Activity
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.filled.Bolt
import androidx.compose.material.icons.filled.Dns
import androidx.compose.material.icons.filled.Email
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.Shield
import androidx.compose.material.icons.filled.VerifiedUser
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material.icons.filled.VisibilityOff
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.view.WindowCompat
import androidx.lifecycle.viewmodel.compose.viewModel
import com.hrmai.app.core.di.AppContainer
import com.hrmai.app.core.ui.KoraMascotAvatar
import com.hrmai.app.core.ui.theme.BorderGray
import com.hrmai.app.core.ui.theme.BrandBlue
import com.hrmai.app.core.ui.theme.CanvasGray
import com.hrmai.app.core.ui.theme.DangerRed
import com.hrmai.app.core.ui.theme.DangerSoft
import com.hrmai.app.core.ui.theme.InkDark
import com.hrmai.app.core.ui.theme.InkMuted
import com.hrmai.app.core.ui.theme.SurfaceSubtle
import com.hrmai.app.core.ui.theme.TealGlow
import kotlinx.coroutines.delay
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

private val ObsidianTop = Color(0xFF0A0D0E)
private val ObsidianDeep = Color(0xFF101919)

@Composable
fun LoginRoute(container: AppContainer) {
    val vm: LoginViewModel = viewModel(factory = LoginViewModel.Factory(container.sessionStore))
    val state by vm.state.collectAsState()
    val haptic = LocalHapticFeedback.current

    // Icon status bar trắng sắc nét trên nền Hero Obsidian, tự trả lại icon đen khi vào Home
    val view = LocalView.current
    DisposableEffect(view) {
        val window = (view.context as? Activity)?.window
        val controller = window?.let { WindowCompat.getInsetsController(it, view) }
        controller?.isAppearanceLightStatusBars = false
        onDispose {
            controller?.isAppearanceLightStatusBars = true
        }
    }

    // Nhấn nhanh 5 lần vào logo Kora để mở cấu hình máy chủ ẩn (không hiển thị ngoài UI doanh nghiệp)
    var secretTapCount by remember { mutableIntStateOf(0) }
    LaunchedEffect(secretTapCount) {
        if (secretTapCount > 0) {
            delay(1500L)
            secretTapCount = 0
        }
    }

    // Biên đạo xuất hiện 4 tầng mượt bằng spring
    val heroAnim = remember { Animatable(0f) }
    val badgeAnim = remember { Animatable(0f) }
    val cardAnim = remember { Animatable(0f) }
    val footerAnim = remember { Animatable(0f) }

    LaunchedEffect(Unit) {
        heroAnim.animateTo(
            targetValue = 1f,
            animationSpec = spring(
                dampingRatio = Spring.DampingRatioMediumBouncy,
                stiffness = Spring.StiffnessMediumLow,
            ),
        )
    }
    LaunchedEffect(Unit) {
        delay(100L)
        badgeAnim.animateTo(1f, tween(420, easing = FastOutSlowInEasing))
    }
    LaunchedEffect(Unit) {
        delay(170L)
        cardAnim.animateTo(
            targetValue = 1f,
            animationSpec = spring(
                dampingRatio = 0.80f,
                stiffness = Spring.StiffnessMediumLow,
            ),
        )
    }
    LaunchedEffect(Unit) {
        delay(320L)
        footerAnim.animateTo(1f, tween(420, easing = FastOutSlowInEasing))
    }

    val errorShake = remember { Animatable(0f) }
    LaunchedEffect(state.error) {
        if (state.error != null) {
            haptic.performHapticFeedback(HapticFeedbackType.LongPress)
            listOf(-14f, 14f, -10f, 10f, -5f, 5f, 0f).forEach { target ->
                errorShake.animateTo(target, tween(40))
            }
        }
    }

    // Chuyển động ánh sáng aurora & vệt sáng nút CTA
    val infinite = rememberInfiniteTransition(label = "loginFlagship")
    val orbit by infinite.animateFloat(
        initialValue = 0f,
        targetValue = (2.0 * PI).toFloat(),
        animationSpec = infiniteRepeatable(
            tween(durationMillis = 11000, easing = LinearEasing),
            RepeatMode.Restart,
        ),
        label = "auroraOrbit",
    )
    val haloWave by infinite.animateFloat(
        initialValue = 0f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(
            tween(durationMillis = 2600, easing = FastOutSlowInEasing),
            RepeatMode.Restart,
        ),
        label = "mascotHalo",
    )
    val buttonSheen by infinite.animateFloat(
        initialValue = -0.35f,
        targetValue = 1.35f,
        animationSpec = infiniteRepeatable(
            tween(durationMillis = 2800, delayMillis = 1000, easing = FastOutSlowInEasing),
            RepeatMode.Restart,
        ),
        label = "ctaSheen",
    )

    // Nền tổng thể là Warm Stone kín tới tận đáy màn hình -> TUYỆT ĐỐI không còn mảng đen thừa
    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(CanvasGray),
    ) {
        BoxWithConstraints(
            modifier = Modifier
                .fillMaxSize()
                .navigationBarsPadding()
                .imePadding(),
        ) {
            val minScreenHeight = maxHeight
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = minScreenHeight)
                    .verticalScroll(rememberScrollState()),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                // ===== KHỐI HERO OBSIDIAN × DEEP TEAL AURORA SANG TRỌNG =====
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(bottomStart = 34.dp, bottomEnd = 34.dp))
                        .background(Brush.verticalGradient(listOf(ObsidianTop, ObsidianDeep)))
                        .statusBarsPadding()
                        .padding(start = 24.dp, end = 24.dp, top = 26.dp, bottom = 68.dp),
                ) {
                    // Aurora đa tầng + lưới chấm kỹ thuật siêu mịn
                    Canvas(modifier = Modifier.matchParentSize()) {
                        val cx1 = size.width * (0.82f + 0.10f * cos(orbit))
                        val cy1 = size.height * (0.20f + 0.08f * sin(orbit))
                        val r1 = size.width * 0.72f
                        drawCircle(
                            brush = Brush.radialGradient(
                                colors = listOf(
                                    Color(0xFF14B8A6).copy(alpha = 0.34f),
                                    BrandBlue.copy(alpha = 0.14f),
                                    Color.Transparent,
                                ),
                                center = Offset(cx1, cy1),
                                radius = r1,
                            ),
                            center = Offset(cx1, cy1),
                            radius = r1,
                        )
                        val cx2 = size.width * (0.14f - 0.08f * sin(orbit))
                        val cy2 = size.height * (0.82f + 0.06f * cos(orbit))
                        val r2 = size.width * 0.56f
                        drawCircle(
                            brush = Brush.radialGradient(
                                colors = listOf(
                                    BrandBlue.copy(alpha = 0.28f),
                                    Color.Transparent,
                                ),
                                center = Offset(cx2, cy2),
                                radius = r2,
                            ),
                            center = Offset(cx2, cy2),
                            radius = r2,
                        )
                        // Lưới chấm mờ tạo chất công nghệ doanh nghiệp
                        val step = 28.dp.toPx()
                        var x = step * 0.5f
                        while (x < size.width) {
                            var y = step * 0.5f
                            while (y < size.height) {
                                drawCircle(
                                    color = Color.White.copy(alpha = 0.045f),
                                    radius = 1.1.dp.toPx(),
                                    center = Offset(x, y),
                                )
                                y += step
                            }
                            x += step
                        }
                    }

                    Column(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        // Logo Kora phát sáng với vòng sóng radar mềm
                        Box(
                            contentAlignment = Alignment.Center,
                            modifier = Modifier
                                .size(102.dp)
                                .graphicsLayer {
                                    val p = heroAnim.value
                                    scaleX = 0.72f + 0.28f * p
                                    scaleY = 0.72f + 0.28f * p
                                    alpha = p.coerceIn(0f, 1f)
                                },
                        ) {
                            Box(
                                modifier = Modifier
                                    .size(84.dp)
                                    .graphicsLayer {
                                        val s = 1f + haloWave * 0.34f
                                        scaleX = s
                                        scaleY = s
                                        alpha = (1f - haloWave) * 0.45f
                                    }
                                    .border(1.5.dp, TealGlow, CircleShape),
                            )
                            val logoInteraction = remember { MutableInteractionSource() }
                            Box(
                                modifier = Modifier
                                    .size(84.dp)
                                    .clip(CircleShape)
                                    .background(Color.White.copy(alpha = 0.12f))
                                    .border(1.5.dp, TealGlow.copy(alpha = 0.55f), CircleShape)
                                    .clickable(
                                        interactionSource = logoInteraction,
                                        indication = null,
                                    ) {
                                        secretTapCount += 1
                                        if (secretTapCount >= 5) {
                                            secretTapCount = 0
                                            haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                                            vm.toggleServerField()
                                        }
                                    }
                                    .padding(4.dp),
                                contentAlignment = Alignment.Center,
                            ) {
                                KoraMascotAvatar(
                                    sizeDp = 76,
                                    thinking = state.loading,
                                    showOnlineDot = true,
                                )
                            }
                        }

                        Spacer(Modifier.height(14.dp))

                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            modifier = Modifier.graphicsLayer {
                                val p = heroAnim.value
                                alpha = p.coerceIn(0f, 1f)
                                translationY = (1f - p) * 14f
                            },
                        ) {
                            Text(
                                text = "Kora",
                                fontSize = 34.sp,
                                fontWeight = FontWeight.Bold,
                                letterSpacing = (-1.0).sp,
                                color = Color.White,
                            )
                            Spacer(Modifier.width(4.dp))
                            Box(
                                modifier = Modifier
                                    .size(8.dp)
                                    .offset(y = 6.dp)
                                    .clip(CircleShape)
                                    .background(TealGlow),
                            )
                        }

                        Spacer(Modifier.height(4.dp))

                        Text(
                            text = "PEOPLE OPERATIONS",
                            fontSize = 11.sp,
                            fontWeight = FontWeight.Bold,
                            letterSpacing = 2.6.sp,
                            color = TealGlow,
                            modifier = Modifier.graphicsLayer {
                                alpha = badgeAnim.value
                            },
                        )

                        Spacer(Modifier.height(12.dp))

                        Text(
                            text = "Vận hành đội ngũ thông minh & minh bạch",
                            style = MaterialTheme.typography.bodyMedium,
                            color = Color.White.copy(alpha = 0.78f),
                            textAlign = TextAlign.Center,
                            modifier = Modifier.graphicsLayer {
                                val p = badgeAnim.value
                                alpha = p
                                translationY = (1f - p) * 12f
                            },
                        )

                        Spacer(Modifier.height(16.dp))

                        // 3 huy hiệu kính tối nổi bật
                        Row(
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            modifier = Modifier.graphicsLayer {
                                val p = badgeAnim.value
                                alpha = p
                                translationY = (1f - p) * 10f
                            },
                        ) {
                            GlassFeatureChip(Icons.Filled.AutoAwesome, "Kora AI")
                            GlassFeatureChip(Icons.Filled.Shield, "RBAC Động")
                            GlassFeatureChip(Icons.Filled.Bolt, "Realtime")
                        }
                    }
                }

                // ===== THẺ ĐĂNG NHẬP NỔI VƯỢT RÃNH (OVERLAPPING ELEVATED CARD) =====
                Surface(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 20.dp)
                        .offset(y = (-42).dp)
                        .graphicsLayer {
                            val p = cardAnim.value
                            val s = 0.95f + 0.05f * p
                            scaleX = s
                            scaleY = s
                            translationY = (1f - p) * 44f
                            alpha = p.coerceIn(0f, 1f)
                            translationX = errorShake.value
                        }
                        .border(1.dp, BorderGray, RoundedCornerShape(28.dp)),
                    shape = RoundedCornerShape(28.dp),
                    color = Color.White,
                    shadowElevation = 14.dp,
                    tonalElevation = 0.dp,
                ) {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 22.dp, vertical = 24.dp),
                    ) {
                        Text(
                            text = "Chào mừng trở lại",
                            style = MaterialTheme.typography.headlineSmall,
                            fontWeight = FontWeight.Bold,
                            color = InkDark,
                        )
                        Spacer(Modifier.height(4.dp))
                        Text(
                            text = "Đăng nhập bằng tài khoản công ty để tiếp tục.",
                            style = MaterialTheme.typography.bodySmall,
                            color = InkMuted,
                        )

                        Spacer(Modifier.height(22.dp))

                        val fieldColors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = BrandBlue,
                            unfocusedBorderColor = BorderGray,
                            focusedLabelColor = BrandBlue,
                            focusedLeadingIconColor = BrandBlue,
                            unfocusedLeadingIconColor = InkMuted,
                            focusedContainerColor = Color.White,
                            unfocusedContainerColor = SurfaceSubtle.copy(alpha = 0.55f),
                            cursorColor = BrandBlue,
                        )

                        OutlinedTextField(
                            value = state.email,
                            onValueChange = vm::onEmailChange,
                            label = { Text("Email công ty") },
                            placeholder = { Text("ten@congty.vn", color = InkMuted) },
                            leadingIcon = {
                                Icon(
                                    Icons.Filled.Email,
                                    contentDescription = null,
                                    modifier = Modifier.size(19.dp),
                                )
                            },
                            singleLine = true,
                            shape = RoundedCornerShape(16.dp),
                            colors = fieldColors,
                            keyboardOptions = KeyboardOptions(
                                keyboardType = KeyboardType.Email,
                                imeAction = ImeAction.Next,
                            ),
                            modifier = Modifier.fillMaxWidth(),
                        )

                        Spacer(Modifier.height(14.dp))

                        OutlinedTextField(
                            value = state.password,
                            onValueChange = vm::onPasswordChange,
                            label = { Text("Mật khẩu") },
                            leadingIcon = {
                                Icon(
                                    Icons.Filled.Lock,
                                    contentDescription = null,
                                    modifier = Modifier.size(19.dp),
                                )
                            },
                            singleLine = true,
                            shape = RoundedCornerShape(16.dp),
                            colors = fieldColors,
                            visualTransformation = if (state.showPassword) VisualTransformation.None else PasswordVisualTransformation(),
                            keyboardOptions = KeyboardOptions(
                                keyboardType = KeyboardType.Password,
                                imeAction = ImeAction.Done,
                            ),
                            keyboardActions = KeyboardActions(onDone = { vm.login() }),
                            trailingIcon = {
                                IconButton(onClick = vm::togglePasswordVisibility) {
                                    Icon(
                                        imageVector = if (state.showPassword) Icons.Filled.VisibilityOff else Icons.Filled.Visibility,
                                        contentDescription = if (state.showPassword) "Ẩn mật khẩu" else "Hiện mật khẩu",
                                        tint = InkMuted,
                                    )
                                }
                            },
                            modifier = Modifier.fillMaxWidth(),
                        )

                        // Cấu hình API ẩn hoàn toàn — chỉ hiện khi gõ 5 lần vào logo Kora
                        AnimatedVisibility(
                            visible = state.showServerField,
                            enter = fadeIn() + expandVertically(),
                            exit = fadeOut() + shrinkVertically(),
                        ) {
                            Column(Modifier.fillMaxWidth()) {
                                Spacer(Modifier.height(14.dp))
                                OutlinedTextField(
                                    value = state.baseUrl,
                                    onValueChange = vm::onBaseUrlChange,
                                    label = { Text("Địa chỉ máy chủ API") },
                                    leadingIcon = {
                                        Icon(
                                            Icons.Filled.Dns,
                                            contentDescription = null,
                                            modifier = Modifier.size(19.dp),
                                        )
                                    },
                                    singleLine = true,
                                    shape = RoundedCornerShape(16.dp),
                                    colors = fieldColors,
                                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
                                    modifier = Modifier.fillMaxWidth(),
                                )
                            }
                        }

                        AnimatedVisibility(
                            visible = state.error != null,
                            enter = fadeIn() + expandVertically(),
                            exit = fadeOut() + shrinkVertically(),
                        ) {
                            Column(Modifier.fillMaxWidth()) {
                                Spacer(Modifier.height(14.dp))
                                Box(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .clip(RoundedCornerShape(14.dp))
                                        .background(DangerSoft)
                                        .border(1.dp, DangerRed.copy(alpha = 0.24f), RoundedCornerShape(14.dp))
                                        .padding(horizontal = 14.dp, vertical = 11.dp),
                                ) {
                                    Text(
                                        text = state.error ?: "",
                                        color = DangerRed,
                                        style = MaterialTheme.typography.bodySmall,
                                    )
                                }
                            }
                        }

                        Spacer(Modifier.height(22.dp))

                        // Nút CTA Deep Teal Gradient nổi bật + ánh sáng lướt + nhún spring
                        FlagshipTealButton(
                            loading = state.loading,
                            sheenProgress = buttonSheen,
                            onClick = {
                                haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                                vm.login()
                            },
                        )

                        Spacer(Modifier.height(16.dp))

                        Text(
                            text = "Quên mật khẩu hoặc cần cấp tài khoản? Liên hệ phòng Nhân sự (HR).",
                            style = MaterialTheme.typography.bodySmall,
                            color = InkMuted,
                            textAlign = TextAlign.Center,
                            modifier = Modifier.fillMaxWidth(),
                        )
                    }
                }

                Spacer(Modifier.weight(1f))

                // Dải bảo mật doanh nghiệp ở chân trang
                Column(
                    horizontalAlignment = Alignment.CenterHorizontally,
                    modifier = Modifier
                        .padding(bottom = 20.dp)
                        .graphicsLayer {
                            val p = footerAnim.value
                            alpha = p
                            translationY = (1f - p) * 14f
                        },
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.Center,
                        modifier = Modifier
                            .clip(RoundedCornerShape(50))
                            .background(Color.White)
                            .border(1.dp, BorderGray, RoundedCornerShape(50))
                            .padding(horizontal = 14.dp, vertical = 7.dp),
                    ) {
                        Icon(
                            imageVector = Icons.Filled.VerifiedUser,
                            contentDescription = null,
                            tint = BrandBlue,
                            modifier = Modifier.size(14.dp),
                        )
                        Spacer(Modifier.width(6.dp))
                        Text(
                            text = "Bảo mật chuẩn doanh nghiệp · JWT & RBAC",
                            style = MaterialTheme.typography.labelSmall,
                            fontWeight = FontWeight.SemiBold,
                            color = InkMuted,
                        )
                    }
                    Spacer(Modifier.height(10.dp))
                    Text(
                        text = "© 2026 Kora · People Operations",
                        style = MaterialTheme.typography.labelSmall,
                        color = InkMuted.copy(alpha = 0.78f),
                    )
                }
            }
        }
    }
}

@Composable
private fun GlassFeatureChip(icon: ImageVector, label: String) {
    Row(
        modifier = Modifier
            .clip(RoundedCornerShape(50))
            .background(Color.White.copy(alpha = 0.08f))
            .border(1.dp, Color.White.copy(alpha = 0.14f), RoundedCornerShape(50))
            .padding(horizontal = 11.dp, vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(
            imageVector = icon,
            contentDescription = null,
            tint = TealGlow,
            modifier = Modifier.size(13.dp),
        )
        Spacer(Modifier.width(5.dp))
        Text(
            text = label,
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.SemiBold,
            color = Color.White.copy(alpha = 0.92f),
        )
    }
}

@Composable
private fun FlagshipTealButton(
    loading: Boolean,
    sheenProgress: Float,
    onClick: () -> Unit,
) {
    val interaction = remember { MutableInteractionSource() }
    val pressed by interaction.collectIsPressedAsState()
    val scale by animateFloatAsState(
        targetValue = if (pressed && !loading) 0.965f else 1f,
        animationSpec = spring(
            dampingRatio = Spring.DampingRatioMediumBouncy,
            stiffness = Spring.StiffnessMedium,
        ),
        label = "tealBtnScale",
    )

    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .height(56.dp)
            .graphicsLayer {
                scaleX = scale
                scaleY = scale
            },
        shape = RoundedCornerShape(18.dp),
        shadowElevation = if (pressed) 2.dp else 8.dp,
        color = BrandBlue,
    ) {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .background(
                    Brush.horizontalGradient(
                        listOf(Color(0xFF0F766E), Color(0xFF0D9488), Color(0xFF0F766E)),
                    ),
                )
                .clickable(
                    enabled = !loading,
                    interactionSource = interaction,
                    indication = null,
                    onClick = onClick,
                ),
            contentAlignment = Alignment.Center,
        ) {
            if (!loading) {
                Canvas(modifier = Modifier.matchParentSize()) {
                    val x = size.width * sheenProgress
                    val band = size.width * 0.26f
                    drawRect(
                        brush = Brush.linearGradient(
                            colors = listOf(
                                Color.Transparent,
                                Color.White.copy(alpha = 0.22f),
                                Color.Transparent,
                            ),
                            start = Offset(x - band, 0f),
                            end = Offset(x + band, size.height),
                        ),
                    )
                }
            }

            AnimatedContent(
                targetState = loading,
                transitionSpec = { fadeIn(tween(180)) togetherWith fadeOut(tween(140)) },
                label = "loginBtnContent",
            ) { isLoading ->
                if (isLoading) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        CircularProgressIndicator(
                            color = Color.White,
                            modifier = Modifier.size(18.dp),
                            strokeWidth = 2.2.dp,
                        )
                        Spacer(Modifier.width(10.dp))
                        Text(
                            text = "Đang xác thực…",
                            style = MaterialTheme.typography.titleSmall,
                            fontWeight = FontWeight.Bold,
                            color = Color.White,
                        )
                    }
                } else {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            text = "Đăng nhập",
                            style = MaterialTheme.typography.titleMedium,
                            fontWeight = FontWeight.Bold,
                            color = Color.White,
                        )
                        Spacer(Modifier.width(8.dp))
                        Icon(
                            imageVector = Icons.AutoMirrored.Filled.ArrowForward,
                            contentDescription = null,
                            tint = Color.White,
                            modifier = Modifier.size(19.dp),
                        )
                    }
                }
            }
        }
    }
}
