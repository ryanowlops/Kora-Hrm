package com.hrmai.app.feature.auth

import android.app.Activity
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.Image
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
import androidx.compose.material.icons.filled.Dns
import androidx.compose.material.icons.filled.Email
import androidx.compose.material.icons.filled.Lock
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
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.res.painterResource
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
import com.hrmai.app.R
import com.hrmai.app.core.di.AppContainer
import com.hrmai.app.core.ui.KoraMotion
import com.hrmai.app.core.ui.theme.BorderGray
import com.hrmai.app.core.ui.theme.BrandBlue
import com.hrmai.app.core.ui.theme.CanvasGray
import com.hrmai.app.core.ui.theme.DangerRed
import com.hrmai.app.core.ui.theme.DangerSoft
import com.hrmai.app.core.ui.theme.InkDark
import com.hrmai.app.core.ui.theme.InkMuted
import com.hrmai.app.core.ui.theme.SurfaceSubtle
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

private val ForestHeroTop = Color(0xFF0B3B36)
private val ForestHeroBottom = Color(0xFF0F6B62)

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

    // Gộp 4 LaunchedEffect(Unit) thành 1 khối duy nhất (chuẩn jetpack-compose-performance)
    val heroAnim = remember { Animatable(0f) }
    val badgeAnim = remember { Animatable(0f) }
    val cardAnim = remember { Animatable(0f) }
    val footerAnim = remember { Animatable(0f) }

    LaunchedEffect(Unit) {
        launch { heroAnim.animateTo(1f, KoraMotion.expressiveSpring()) }
        launch {
            delay(90L)
            badgeAnim.animateTo(1f, tween(380, easing = FastOutSlowInEasing))
        }
        launch {
            delay(150L)
            cardAnim.animateTo(1f, KoraMotion.standardSpring())
        }
        launch {
            delay(280L)
            footerAnim.animateTo(1f, tween(380, easing = FastOutSlowInEasing))
        }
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

    // Nền tổng thể là Warm Stone kín tới tận đáy màn hình -> không mảng đen thừa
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
                // ===== KHỐI HERO DEEP FOREST #0A2A27 ĐỒNG BỘ BẢN WEB (0 infinite loop) =====
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(bottomStart = 32.dp, bottomEnd = 32.dp))
                        .background(Brush.verticalGradient(listOf(ForestHeroTop, ForestHeroBottom)))
                        .drawWithCache {
                            val tealAmbient = Brush.radialGradient(
                                colors = listOf(
                                    Color(0xFF2DD4BF).copy(alpha = 0.32f),
                                    Color.Transparent,
                                ),
                                center = Offset(size.width * 0.90f, size.height * 0.12f),
                                radius = size.width * 0.85f,
                            )
                            val goldAmbient = Brush.radialGradient(
                                colors = listOf(
                                    Color(0xFFF59E0B).copy(alpha = 0.22f),
                                    Color.Transparent,
                                ),
                                center = Offset(size.width * 0.10f, size.height * 0.88f),
                                radius = size.width * 0.65f,
                            )
                            val strokePx = 1.dp.toPx()
                            val ringRadius = 68.dp.toPx()
                            onDrawBehind {
                                drawRect(tealAmbient)
                                drawRect(goldAmbient)
                                drawCircle(
                                    color = Color.White.copy(alpha = 0.09f),
                                    radius = ringRadius,
                                    center = Offset(size.width * 0.5f, size.height * 0.38f),
                                    style = Stroke(width = strokePx),
                                )
                            }
                        }
                        .statusBarsPadding()
                        .padding(start = 24.dp, end = 24.dp, top = 28.dp, bottom = 68.dp),
                ) {
                    Column(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        // Huy hiệu sứ Kora đồng bộ Splash (gõ 5 lần mở cấu hình máy chủ ẩn)
                        val logoInteraction = remember { MutableInteractionSource() }
                        Box(
                            modifier = Modifier
                                .graphicsLayer {
                                    val p = heroAnim.value
                                    val s = 0.82f + 0.18f * p
                                    scaleX = s
                                    scaleY = s
                                    alpha = p.coerceIn(0f, 1f)
                                }
                                .size(82.dp)
                                .clip(CircleShape)
                                .background(Color.White)
                                .border(1.dp, Color.White.copy(alpha = 0.45f), CircleShape)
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
                            Image(
                                painter = painterResource(R.drawable.kora_logo),
                                contentDescription = "Kora",
                                contentScale = ContentScale.Crop,
                                modifier = Modifier
                                    .fillMaxSize()
                                    .clip(CircleShape)
                                    .border(1.dp, Color(0xFFC83E32).copy(alpha = 0.22f), CircleShape),
                            )
                        }

                        Spacer(Modifier.height(16.dp))

                        Text(
                            text = "Kora HRM",
                            fontSize = 30.sp,
                            fontWeight = FontWeight.Bold,
                            letterSpacing = (-0.8).sp,
                            color = Color.White,
                            modifier = Modifier.graphicsLayer {
                                val p = heroAnim.value
                                alpha = p.coerceIn(0f, 1f)
                                translationY = (1f - p) * 12f
                            },
                        )

                        Spacer(Modifier.height(4.dp))

                        Text(
                            text = "PEOPLE OPERATIONS",
                            fontSize = 10.5.sp,
                            fontWeight = FontWeight.SemiBold,
                            letterSpacing = 2.8.sp,
                            color = Color(0xFFD8E9E6),
                            modifier = Modifier.graphicsLayer {
                                alpha = badgeAnim.value
                            },
                        )

                        Spacer(Modifier.height(10.dp))

                        Text(
                            text = "Cổng nhân sự nội bộ chuẩn doanh nghiệp",
                            style = MaterialTheme.typography.bodySmall,
                            color = Color.White.copy(alpha = 0.72f),
                            textAlign = TextAlign.Center,
                            modifier = Modifier.graphicsLayer {
                                val p = badgeAnim.value
                                alpha = p
                                translationY = (1f - p) * 10f
                            },
                        )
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

                        // Nút CTA Deep Forest Teal phẳng chuẩn doanh nghiệp + nhún M3 Expressive
                        FlagshipTealButton(
                            loading = state.loading,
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
private fun FlagshipTealButton(
    loading: Boolean,
    onClick: () -> Unit,
) {
    val interaction = remember { MutableInteractionSource() }
    val pressed by interaction.collectIsPressedAsState()
    val scale = animateFloatAsState(
        targetValue = if (pressed && !loading) 0.96f else 1f,
        animationSpec = KoraMotion.expressiveSpring(),
        label = "tealBtnScale",
    )

    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .height(54.dp)
            .graphicsLayer {
                val s = scale.value
                scaleX = s
                scaleY = s
            },
        shape = RoundedCornerShape(16.dp),
        shadowElevation = if (pressed) 1.dp else 4.dp,
        color = BrandBlue,
    ) {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .background(BrandBlue)
                .clickable(
                    enabled = !loading,
                    interactionSource = interaction,
                    indication = null,
                    onClick = onClick,
                ),
            contentAlignment = Alignment.Center,
        ) {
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
