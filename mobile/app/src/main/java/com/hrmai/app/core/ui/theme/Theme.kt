package com.hrmai.app.core.ui.theme

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

// Bảng màu Kora People Operations (đồng bộ bản web):
// Warm Stone #F7F7F5 × Charcoal #18181B × Deep Forest Teal #0F766E.
// Giữ nguyên tên hằng số cũ (BrandBlue...) để 41 màn hình tự động ăn màu mới.
val BrandBlue = Color(0xFF0F766E)      // Deep Forest Teal (primary accent)
val BrandBlueDark = Color(0xFF115E59)  // Deep Teal 800
val BrandBlueSoft = Color(0xFFF0FDFA)  // Teal 50 soft tint
val TealGlow = Color(0xFF2DD4BF)       // Teal 400 accent trên nền tối Charcoal
val CharcoalPrimary = Color(0xFF18181B)
val CharcoalElevated = Color(0xFF27272A)
val KoraCream = Color(0xFFFFF9F2)
val SurfaceSubtle = Color(0xFFF1F1EE)
val InkDark = Color(0xFF18181B)
val InkMuted = Color(0xFF71717A)
val CanvasGray = Color(0xFFF6F6F3)
val BorderGray = Color(0xFFE6E6E1)
val SuccessGreen = Color(0xFF047857)
val SuccessSoft = Color(0xFFECFDF5)
val WarningAmber = Color(0xFFB45309)
val WarningSoft = Color(0xFFFFFBEB)
val DangerRed = Color(0xFFBE123C)
val DangerSoft = Color(0xFFFFF1F2)

private val LightScheme = lightColorScheme(
    primary = BrandBlue,
    onPrimary = Color.White,
    primaryContainer = BrandBlueSoft,
    onPrimaryContainer = BrandBlueDark,
    secondary = CharcoalPrimary,
    onSecondary = Color.White,
    background = CanvasGray,
    onBackground = InkDark,
    surface = Color.White,
    onSurface = InkDark,
    surfaceVariant = SurfaceSubtle,
    onSurfaceVariant = InkMuted,
    outline = BorderGray,
    outlineVariant = Color(0xFFEEEEEC),
    error = DangerRed,
    onError = Color.White,
    errorContainer = DangerSoft,
    onErrorContainer = DangerRed,
)

// KHÔNG hardcode color trong Typography — để Color.Unspecified cho Text tự ăn LocalContentColor
// (vd chữ trắng trên nút Charcoal/Teal, chữ tối trên nền sáng).
private val KoraTypography = Typography(
    headlineMedium = TextStyle(
        fontSize = 24.sp,
        lineHeight = 30.sp,
        fontWeight = FontWeight.Bold,
        letterSpacing = (-0.5).sp,
    ),
    headlineSmall = TextStyle(
        fontSize = 20.sp,
        lineHeight = 26.sp,
        fontWeight = FontWeight.Bold,
        letterSpacing = (-0.3).sp,
    ),
    titleLarge = TextStyle(
        fontSize = 19.sp,
        lineHeight = 25.sp,
        fontWeight = FontWeight.SemiBold,
        letterSpacing = (-0.25).sp,
    ),
    titleMedium = TextStyle(
        fontSize = 16.sp,
        lineHeight = 22.sp,
        fontWeight = FontWeight.SemiBold,
        letterSpacing = (-0.15).sp,
    ),
    titleSmall = TextStyle(
        fontSize = 14.sp,
        lineHeight = 20.sp,
        fontWeight = FontWeight.SemiBold,
        letterSpacing = (-0.1).sp,
    ),
    bodyLarge = TextStyle(
        fontSize = 15.sp,
        lineHeight = 22.sp,
        fontWeight = FontWeight.Normal,
    ),
    bodyMedium = TextStyle(
        fontSize = 14.sp,
        lineHeight = 20.sp,
        fontWeight = FontWeight.Normal,
    ),
    bodySmall = TextStyle(
        fontSize = 12.5.sp,
        lineHeight = 18.sp,
        fontWeight = FontWeight.Normal,
    ),
    labelLarge = TextStyle(
        fontSize = 13.5.sp,
        lineHeight = 18.sp,
        fontWeight = FontWeight.SemiBold,
    ),
    labelMedium = TextStyle(
        fontSize = 12.sp,
        lineHeight = 16.sp,
        fontWeight = FontWeight.Medium,
        letterSpacing = 0.1.sp,
    ),
    labelSmall = TextStyle(
        fontSize = 11.sp,
        lineHeight = 14.sp,
        fontWeight = FontWeight.Medium,
        letterSpacing = 0.2.sp,
    ),
)

private val KoraShapes = Shapes(
    extraSmall = RoundedCornerShape(8.dp),
    small = RoundedCornerShape(12.dp),
    medium = RoundedCornerShape(18.dp),
    large = RoundedCornerShape(22.dp),
    extraLarge = RoundedCornerShape(28.dp),
)

@Composable
fun HrmTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = LightScheme,
        typography = KoraTypography,
        shapes = KoraShapes,
        content = content,
    )
}
