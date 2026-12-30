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

// Bảng màu Kora People Operations (chuẩn mobile-design — một nhiệt độ màu ấm thống nhất):
// Warm Stone #F5F5F0 × Deep Charcoal #171918 × Deep Forest Teal #0D6E66.
// Mọi cặp chữ đạt WCAG AA >= 4.5:1 (InkMuted #5B5F5D đạt 6.3:1 trên #FFFFFF, 5.7:1 trên #F5F5F0).
// Giữ nguyên tên hằng số cũ (BrandBlue...) để 41 màn hình tự động ăn màu mới.
val BrandBlue = Color(0xFF0D6E66)      // Deep Forest Teal (primary accent, 5.8:1 trên trắng)
val BrandBlueDark = Color(0xFF0A544E)  // Deep Teal 800
val BrandBlueSoft = Color(0xFFE8F5F3)  // Teal-stone soft container
val TealGlow = Color(0xFF4FD1C5)       // Teal accent dịu hơn trên nền tối Obsidian/Charcoal
val CharcoalPrimary = Color(0xFF171918)
val CharcoalElevated = Color(0xFF232725)
val OnDarkMuted = Color(0xFFC5D0CC)    // Chữ phụ ánh xanh ấm trên thẻ tối (>= 9:1)
val KoraCream = Color(0xFFFFF9F2)
val SurfaceSubtle = Color(0xFFECECE6)  // Ô nhập / chip phụ đồng nhiệt độ ấm
val InkDark = Color(0xFF171918)        // 17.5:1 trên trắng
val InkMuted = Color(0xFF5B5F5D)       // 6.3:1 trên trắng (AA+)
val CanvasGray = Color(0xFFF5F5F0)     // Nền Warm Stone để thẻ trắng nổi tự nhiên bằng tương phản tonal
val BorderGray = Color(0xFFE0DFD7)     // Viền hairline ấm (không lẫn xám lạnh)
val SuccessGreen = Color(0xFF046C4E)   // 6.1:1 trên trắng
val SuccessSoft = Color(0xFFE6F4EE)
val WarningAmber = Color(0xFF9A4E08)   // 5.6:1 trên trắng
val WarningSoft = Color(0xFFFDF4E3)
val DangerRed = Color(0xFFB4173A)      // 5.9:1 trên trắng
val DangerSoft = Color(0xFFFDECEF)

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
    outlineVariant = Color(0xFFE9E8E1),
    error = DangerRed,
    onError = Color.White,
    errorContainer = DangerSoft,
    onErrorContainer = DangerRed,
)

// KHÔNG hardcode color trong Typography để Text luôn ăn LocalContentColor.
// Số lớn/KPI bật tabular figures ("tnum") để so sánh cột thẳng hàng.
private val KoraTypography = Typography(
    headlineMedium = TextStyle(
        fontSize = 24.sp,
        lineHeight = 30.sp,
        fontWeight = FontWeight.Bold,
        letterSpacing = (-0.5).sp,
        fontFeatureSettings = "tnum",
    ),
    headlineSmall = TextStyle(
        fontSize = 20.sp,
        lineHeight = 26.sp,
        fontWeight = FontWeight.Bold,
        letterSpacing = (-0.3).sp,
        fontFeatureSettings = "tnum",
    ),
    titleLarge = TextStyle(
        fontSize = 19.sp,
        lineHeight = 25.sp,
        fontWeight = FontWeight.SemiBold,
        letterSpacing = (-0.25).sp,
        fontFeatureSettings = "tnum",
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
        letterSpacing = (-0.05).sp,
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
        letterSpacing = 0.05.sp,
    ),
    labelSmall = TextStyle(
        fontSize = 11.sp,
        lineHeight = 14.sp,
        fontWeight = FontWeight.Medium,
        letterSpacing = 0.15.sp,
    ),
)

// Hệ bo góc đồng tâm: outer (18-22dp) = inner (10-12dp) + padding (8-10dp).
private val KoraShapes = Shapes(
    extraSmall = RoundedCornerShape(8.dp),
    small = RoundedCornerShape(12.dp),
    medium = RoundedCornerShape(16.dp),
    large = RoundedCornerShape(20.dp),
    extraLarge = RoundedCornerShape(24.dp),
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
