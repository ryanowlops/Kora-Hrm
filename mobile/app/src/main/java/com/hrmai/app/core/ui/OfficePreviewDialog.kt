package com.hrmai.app.core.ui

import android.annotation.SuppressLint
import android.webkit.WebView
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.hrmai.app.core.ui.theme.BorderGray
import com.hrmai.app.core.ui.theme.BrandBlue
import com.hrmai.app.core.ui.theme.CanvasGray
import com.hrmai.app.core.ui.theme.CharcoalPrimary
import com.hrmai.app.core.ui.theme.InkDark
import com.hrmai.app.core.ui.theme.InkMuted
import com.hrmai.app.core.ui.theme.SurfaceSubtle

/** Hộp thoại toàn màn hình xem trực tiếp tài liệu Office (Word / Excel / A4 / CSV) bằng WebView gốc. */
@SuppressLint("SetJavaScriptEnabled")
@Composable
fun OfficePreviewDialog(
    title: String,
    htmlContent: String?,
    loading: Boolean,
    error: String?,
    formatTabs: List<Pair<String, String>> = emptyList(),
    selectedFormat: String? = null,
    onSelectFormat: ((String) -> Unit)? = null,
    onRetry: (() -> Unit)? = null,
    onDismiss: () -> Unit,
) {
    Dialog(
        onDismissRequest = onDismiss,
        properties = DialogProperties(usePlatformDefaultWidth = false),
    ) {
        Surface(
            modifier = Modifier.fillMaxSize(),
            color = CanvasGray,
        ) {
            Column(modifier = Modifier.fillMaxSize()) {
                // Thanh tiêu đề gọn + nút đóng
                Column(modifier = Modifier.fillMaxWidth().background(Color.White)) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(start = 16.dp, end = 6.dp, top = 12.dp, bottom = 10.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = title,
                                style = MaterialTheme.typography.titleMedium,
                                fontWeight = FontWeight.Bold,
                                color = InkDark,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                            Text(
                                text = "Chế độ xem trực tiếp · chụm 2 ngón để phóng to",
                                style = MaterialTheme.typography.labelSmall,
                                color = InkMuted,
                            )
                        }
                        IconButton(onClick = onDismiss) {
                            Icon(
                                imageVector = Icons.Filled.Close,
                                contentDescription = "Đóng",
                                tint = InkDark,
                            )
                        }
                    }

                    if (formatTabs.isNotEmpty() && onSelectFormat != null) {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(start = 16.dp, end = 16.dp, bottom = 10.dp),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            formatTabs.forEach { (key, label) ->
                                val active = key == selectedFormat
                                Box(
                                    modifier = Modifier
                                        .clip(RoundedCornerShape(10.dp))
                                        .background(if (active) CharcoalPrimary else SurfaceSubtle)
                                        .border(
                                            1.dp,
                                            if (active) CharcoalPrimary else BorderGray,
                                            RoundedCornerShape(10.dp),
                                        )
                                        .clickable { onSelectFormat(key) }
                                        .padding(horizontal = 14.dp, vertical = 7.dp),
                                    contentAlignment = Alignment.Center,
                                ) {
                                    Text(
                                        text = label,
                                        style = MaterialTheme.typography.labelMedium,
                                        fontWeight = FontWeight.SemiBold,
                                        color = if (active) Color.White else InkDark,
                                    )
                                }
                            }
                        }
                    }
                    HorizontalDivider(color = BorderGray)
                }

                Box(modifier = Modifier.weight(1f).fillMaxWidth()) {
                    when {
                        loading -> {
                            Column(
                                modifier = Modifier.align(Alignment.Center),
                                horizontalAlignment = Alignment.CenterHorizontally,
                            ) {
                                CircularProgressIndicator(
                                    color = BrandBlue,
                                    strokeWidth = 3.dp,
                                    modifier = Modifier.size(32.dp),
                                )
                                Spacer(Modifier.height(10.dp))
                                Text(
                                    text = "Đang dựng bản xem trước…",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = InkMuted,
                                )
                            }
                        }
                        error != null -> {
                            Box(
                                modifier = Modifier
                                    .align(Alignment.Center)
                                    .padding(24.dp),
                            ) {
                                ErrorState(
                                    message = error,
                                    onRetry = { onRetry?.invoke() },
                                )
                            }
                        }
                        !htmlContent.isNullOrBlank() -> {
                            AndroidView(
                                modifier = Modifier.fillMaxSize(),
                                factory = { ctx ->
                                    WebView(ctx).apply {
                                        settings.builtInZoomControls = true
                                        settings.displayZoomControls = false
                                        settings.loadWithOverviewMode = true
                                        settings.useWideViewPort = true
                                        settings.javaScriptEnabled = false
                                        setBackgroundColor(android.graphics.Color.parseColor("#F6F6F3"))
                                    }
                                },
                                update = { webView ->
                                    webView.loadDataWithBaseURL(
                                        null,
                                        htmlContent,
                                        "text/html",
                                        "UTF-8",
                                        null,
                                    )
                                },
                            )
                        }
                    }
                }
            }
        }
    }
}
