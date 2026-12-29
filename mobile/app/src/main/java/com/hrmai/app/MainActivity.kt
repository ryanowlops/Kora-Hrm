package com.hrmai.app

import android.graphics.Color
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import com.hrmai.app.core.ui.theme.HrmTheme
import com.hrmai.app.core.update.UpdateNotice
import com.hrmai.app.navigation.HrmNavHost

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT),
        )
        val container = (application as HrmApplication).container
        setContent {
            HrmTheme {
                HrmNavHost(container = container)
                UpdateNotice()
            }
        }
    }
}
