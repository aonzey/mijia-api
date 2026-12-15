package com.mijiaapi.app

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.widget.LinearLayout
import android.widget.TextView

class MainActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val view = TextView(this).apply {
            textSize = 16f
            text = """
                MijiaApiApp 已启动

                本机接口:  http://127.0.0.1:8787/api/v1
                接口文档:  http://127.0.0.1:8787/docs
                局域网:    http://<手机IP>:8787

                服务以后台前台服务方式持续运行，
                其他 App 可直接调用上述 HTTP 接口。
                首次使用请在文档页通过 /auth/login/start 扫码登录米家。
            """.trimIndent()
            setPadding(48, 64, 48, 48)
        }
        setContentView(
            LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                addView(view)
            }
        )

        if (Build.VERSION.SDK_INT >= 33 &&
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1001)
        }

        startForegroundService(Intent(this, MijiaService::class.java))
    }
}
