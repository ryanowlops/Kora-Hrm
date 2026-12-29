package com.hrmai.app.core.update

import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import com.hrmai.app.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject
import java.util.concurrent.TimeUnit

/**
 * Thông báo bản APK mới theo kiểu "nhẹ":
 * - Tối đa 1 lần kiểm tra / 6 giờ, đọc version.json đính kèm GitHub Release
 *   `mobile-latest` (CI tự sinh khi build, xem .github/workflows/mobile.yml).
 * - Có bản mới -> hộp thoại 1 lần, bấm "Để sau" thì hoãn nhắc 24 giờ.
 * - Chỉ khi bản đang dùng cũ hơn minSupportedVersionCode (API đã đổi không
 *   tương thích) mới bắt buộc cập nhật và không cho hoãn.
 * Không dùng push notification cho bản thường để tránh làm phiền.
 */
private const val VERSION_URL =
    "https://github.com/ryanowlops/Kora-Hrm/releases/download/mobile-latest/version.json"
private const val PREFS = "kora_update"
private const val KEY_LAST_CHECK = "last_check_ms"
private const val KEY_SNOOZE_UNTIL = "snooze_until_ms"
private const val KEY_SNOOZED_VERSION = "snoozed_version_code"
private val CHECK_INTERVAL_MS = TimeUnit.HOURS.toMillis(6)
private val SNOOZE_MS = TimeUnit.HOURS.toMillis(24)

private data class AppUpdate(
    val versionCode: Int,
    val versionName: String,
    val apkUrl: String,
    val notes: String,
    val minSupportedVersionCode: Int,
) {
    val mandatory: Boolean get() = BuildConfig.VERSION_CODE < minSupportedVersionCode
}

private suspend fun fetchLatest(): AppUpdate? = withContext(Dispatchers.IO) {
    runCatching {
        val client = OkHttpClient.Builder()
            .connectTimeout(10, TimeUnit.SECONDS)
            .readTimeout(10, TimeUnit.SECONDS)
            .build()
        val request = Request.Builder().url(VERSION_URL).build()
        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) return@runCatching null
            val json = JSONObject(response.body?.string().orEmpty())
            AppUpdate(
                versionCode = json.optInt("versionCode", 0),
                versionName = json.optString("versionName"),
                apkUrl = json.optString("apkUrl"),
                notes = json.optString("notes"),
                minSupportedVersionCode = json.optInt("minSupportedVersionCode", 1),
            )
        }
    }.getOrNull()
}

@Composable
fun UpdateNotice() {
    val context = LocalContext.current
    var update by remember { mutableStateOf<AppUpdate?>(null) }

    LaunchedEffect(Unit) {
        val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val now = System.currentTimeMillis()
        if (now - prefs.getLong(KEY_LAST_CHECK, 0L) < CHECK_INTERVAL_MS) return@LaunchedEffect
        prefs.edit().putLong(KEY_LAST_CHECK, now).apply()

        val latest = fetchLatest() ?: return@LaunchedEffect
        if (latest.versionCode <= BuildConfig.VERSION_CODE || latest.apkUrl.isBlank()) {
            return@LaunchedEffect
        }
        val snoozed = prefs.getInt(KEY_SNOOZED_VERSION, 0) == latest.versionCode &&
            now < prefs.getLong(KEY_SNOOZE_UNTIL, 0L)
        if (snoozed && !latest.mandatory) return@LaunchedEffect
        update = latest
    }

    val current = update ?: return
    val dismiss = {
        if (!current.mandatory) {
            context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
                .putInt(KEY_SNOOZED_VERSION, current.versionCode)
                .putLong(KEY_SNOOZE_UNTIL, System.currentTimeMillis() + SNOOZE_MS)
                .apply()
            update = null
        }
    }

    AlertDialog(
        onDismissRequest = dismiss,
        title = {
            Text(
                if (current.mandatory) "Cần cập nhật ứng dụng"
                else "Có bản cập nhật mới ${current.versionName}"
            )
        },
        text = {
            Text(
                buildString {
                    if (current.mandatory) {
                        append("Phiên bản đang dùng đã quá cũ và không còn tương thích với hệ thống. ")
                    }
                    if (current.notes.isNotBlank()) append(current.notes)
                    else append("Cập nhật để dùng tính năng và bản sửa lỗi mới nhất.")
                }
            )
        },
        confirmButton = {
            TextButton(onClick = {
                context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(current.apkUrl)))
                if (!current.mandatory) update = null
            }) { Text("Tải bản mới") }
        },
        dismissButton = if (current.mandatory) null else {
            { TextButton(onClick = dismiss) { Text("Để sau") } }
        },
    )
}
