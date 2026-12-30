package com.hrmai.app.core.ui

import androidx.compose.animation.AnimatedVisibilityScope
import androidx.compose.animation.ExperimentalSharedTransitionApi
import androidx.compose.animation.SharedTransitionScope
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.SpringSpec
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Image
import androidx.compose.foundation.LocalIndication
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.dp
import com.hrmai.app.R
import com.hrmai.app.core.ui.theme.BorderGray
import com.hrmai.app.core.ui.theme.BrandBlue
import com.hrmai.app.core.ui.theme.KoraCream
import com.hrmai.app.core.ui.theme.SurfaceSubtle
import kotlinx.coroutines.delay

/**
 * Bộ token chuyển động chuẩn Material 3 Expressive (physics-based spring):
 * - expressiveSpring: có lực nảy nhẹ cho khoảnh khắc chính (chuyển tab, chấm công, nút CTA).
 * - standardSpring: gọn, dứt khoát, không rung thừa cho thao tác thường ngày.
 * - gentleSpring: xuất hiện êm cho thẻ/danh sách.
 */
object KoraMotion {
    fun <T> expressiveSpring(): SpringSpec<T> = spring(
        dampingRatio = 0.68f,
        stiffness = Spring.StiffnessMediumLow,
    )

    fun <T> standardSpring(): SpringSpec<T> = spring(
        dampingRatio = 0.86f,
        stiffness = Spring.StiffnessMedium,
    )

    fun <T> gentleSpring(): SpringSpec<T> = spring(
        dampingRatio = 0.78f,
        stiffness = Spring.StiffnessLow,
    )
}

/**
 * Spring entrance GPU-accelerated cho item trong LazyColumn:
 * trượt nhẹ + scale 0.97->1 + fade in, đọc progress.value BÊN TRONG graphicsLayer
 * (phase deferral chuẩn jetpack-compose-performance, 0 recomposition theo từng frame).
 */
@Composable
fun Modifier.listItemEnter(index: Int): Modifier {
    val progress = remember { Animatable(0f) }
    LaunchedEffect(Unit) {
        val staggerMs = index.coerceIn(0, 8) * 35L
        if (staggerMs > 0L) delay(staggerMs)
        progress.animateTo(
            targetValue = 1f,
            animationSpec = KoraMotion.gentleSpring(),
        )
    }
    return this.graphicsLayer {
        val p = progress.value
        alpha = p.coerceIn(0f, 1f)
        translationY = (1f - p) * 26f
        val s = 0.97f + 0.03f * p
        scaleX = s
        scaleY = s
    }
}

/** Cọ Warm Stone chạy ngang (shimmer) cho khung xương lúc tải dữ liệu. */
@Composable
fun shimmerBrush(): Brush {
    val transition = rememberInfiniteTransition(label = "shimmer")
    val x by transition.animateFloat(
        initialValue = -400f,
        targetValue = 1200f,
        animationSpec = infiniteRepeatable(
            tween(durationMillis = 1250, easing = FastOutSlowInEasing),
            RepeatMode.Restart,
        ),
        label = "shimmerX",
    )
    return Brush.linearGradient(
        colors = listOf(Color(0xFFEBEBE6), Color(0xFFF7F7F5), Color(0xFFEBEBE6)),
        start = Offset(x - 320f, 0f),
        end = Offset(x, 0f),
    )
}

/**
 * Thẻ bấm vào: nhún đàn hồi spring (0.96 -> 1.0) + rung nhẹ khi chạm.
 * NOTE: @Composable trực tiếp, không dùng Modifier.composed (Compose 1.7).
 */
@Composable
fun Modifier.pressable(onClick: () -> Unit): Modifier {
    val interactionSource = remember { MutableInteractionSource() }
    val pressed by interactionSource.collectIsPressedAsState()
    val scale by animateFloatAsState(
        targetValue = if (pressed) 0.96f else 1f,
        animationSpec = KoraMotion.expressiveSpring(),
        label = "pressScale",
    )
    val haptic = LocalHapticFeedback.current
    LaunchedEffect(pressed) {
        if (pressed) haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
    }
    return this
        .graphicsLayer { scaleX = scale; scaleY = scale }
        .clickable(
            interactionSource = interactionSource,
            indication = LocalIndication.current,
        ) { onClick() }
}

/**
 * Mascot Kora thống nhất toàn app (R.drawable.kora_logo):
 * - Idle: trôi nổi + thở nhẹ.
 * - thinking = true: 2 vòng sóng radar Deep Teal lan tỏa + nghiêng đầu suy nghĩ.
 * - celebrate = true: bật nảy spring.
 * - showOnlineDot = true: chấm xanh hoạt động đặt ngoài clip để không bị cắt.
 */
@Composable
fun KoraMascotAvatar(
    sizeDp: Int = 40,
    thinking: Boolean = false,
    celebrate: Boolean = false,
    showOnlineDot: Boolean = false,
    modifier: Modifier = Modifier,
) {
    val infinite = rememberInfiniteTransition(label = "koraMascot")
    val floatY by infinite.animateFloat(
        initialValue = -1.5f,
        targetValue = 1.5f,
        animationSpec = infiniteRepeatable(
            tween(durationMillis = if (thinking) 700 else 2200, easing = FastOutSlowInEasing),
            RepeatMode.Reverse,
        ),
        label = "koraFloatY",
    )
    val wobbleDeg by infinite.animateFloat(
        initialValue = if (thinking) -4.5f else -1f,
        targetValue = if (thinking) 4.5f else 1f,
        animationSpec = infiniteRepeatable(
            tween(durationMillis = if (thinking) 650 else 3000, easing = FastOutSlowInEasing),
            RepeatMode.Reverse,
        ),
        label = "koraWobble",
    )
    val radar1 by infinite.animateFloat(
        initialValue = 0f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(
            tween(durationMillis = 1500, easing = LinearEasing),
            RepeatMode.Restart,
        ),
        label = "radar1",
    )
    val radar2 by infinite.animateFloat(
        initialValue = 0f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(
            tween(durationMillis = 1500, delayMillis = 750, easing = LinearEasing),
            RepeatMode.Restart,
        ),
        label = "radar2",
    )
    val celebrateScale by animateFloatAsState(
        targetValue = if (celebrate) 1.08f else 1f,
        animationSpec = spring(
            dampingRatio = Spring.DampingRatioMediumBouncy,
            stiffness = Spring.StiffnessMediumLow,
        ),
        label = "celebrateScale",
    )

    Box(
        modifier = modifier.size(sizeDp.dp),
        contentAlignment = Alignment.Center,
    ) {
        if (thinking) {
            listOf(radar1, radar2).forEach { wave ->
                val ringScale = 1f + wave * 0.55f
                val ringAlpha = (1f - wave) * 0.42f
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .graphicsLayer {
                            scaleX = ringScale
                            scaleY = ringScale
                            alpha = ringAlpha
                        }
                        .border(1.5.dp, BrandBlue, CircleShape),
                )
            }
        }

        Box(
            modifier = Modifier
                .fillMaxSize()
                .graphicsLayer {
                    translationY = floatY
                    rotationZ = wobbleDeg
                    scaleX = celebrateScale
                    scaleY = celebrateScale
                }
                .clip(CircleShape)
                .background(KoraCream)
                .border(
                    width = if (thinking) 1.5.dp else 1.dp,
                    color = if (thinking) BrandBlue else BorderGray,
                    shape = CircleShape,
                ),
            contentAlignment = Alignment.Center,
        ) {
            Image(
                painter = painterResource(R.drawable.kora_logo),
                contentDescription = "Kora",
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize(),
            )
        }

        if (showOnlineDot) {
            val dotSize = (sizeDp * 0.28f).coerceIn(9f, 13f).dp
            Box(
                modifier = Modifier
                    .size(dotSize)
                    .align(Alignment.BottomEnd)
                    .clip(CircleShape)
                    .background(Color(0xFF0D9488))
                    .border(2.dp, Color.White, CircleShape),
            )
        }
    }
}

/** Thanh tiến độ chạy mượt bằng spring cho thẻ thống kê Kora AI. */
@Composable
fun AnimatedProgressBar(
    progress: Float,
    modifier: Modifier = Modifier,
    color: Color = BrandBlue,
    trackColor: Color = SurfaceSubtle,
    heightDp: Int = 7,
) {
    val target = progress.coerceIn(0f, 1f)
    val animated = remember { Animatable(0f) }
    LaunchedEffect(target) {
        animated.animateTo(
            targetValue = target,
            animationSpec = spring(
                dampingRatio = 0.82f,
                stiffness = Spring.StiffnessLow,
            ),
        )
    }
    Box(
        modifier = modifier
            .fillMaxWidth()
            .height(heightDp.dp)
            .clip(RoundedCornerShape(50))
            .background(trackColor),
    ) {
        Box(
            modifier = Modifier
                .fillMaxWidth(animated.value.coerceAtLeast(0.02f))
                .height(heightDp.dp)
                .clip(RoundedCornerShape(50))
                .background(color),
        )
    }
}

/**
 * Shared element giữa 2 màn (vd tiêu đề Job ở list -> màn chi tiết).
 * Trả về đúng Modifier gốc khi chưa có scope (gọi độc lập vẫn an toàn).
 */
@OptIn(ExperimentalSharedTransitionApi::class)
@Composable
fun Modifier.sharedContent(
    scope: SharedTransitionScope?,
    animatedVisibilityScope: AnimatedVisibilityScope?,
    key: String,
): Modifier {
    if (scope == null || animatedVisibilityScope == null) return this
    return with(scope) {
        this@sharedContent.sharedElement(
            state = rememberSharedContentState(key = key),
            animatedVisibilityScope = animatedVisibilityScope,
        )
    }
}
