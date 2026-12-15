package com.mijiaapi.app

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.view.ViewGroup
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import org.json.JSONObject
import java.io.File

class MainActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val info = TextView(this).apply {
            textSize = 16f
            text = """
                MijiaApiApp 已启动

                本机接口:  http://127.0.0.1:8787/api/v1
                接口文档:  http://127.0.0.1:8787/docs
                局域网:    http://<手机IP>:8787

                服务以后台前台服务方式持续运行，
                其他 App 可直接调用上述 HTTP 接口。
                首次使用请通过 /auth/login/start 扫码登录米家。

                API Key：用于 MacroDroid 等 App 调用接口，
                尤其是 /api/v1/system/shutdown 必须带 Key。
                保存后请点“停止服务 / 退出”，再重新打开本 App 生效。
            """.trimIndent()
            setPadding(40, 48, 40, 16)
        }

        val apiKeyInput = EditText(this).apply {
            hint = "API Key（留空表示不启用）"
            setText(readApiKey())
            setPadding(40, 24, 40, 24)
        }

        val saveKeyButton = Button(this).apply {
            text = "保存 API Key"
            setOnClickListener { saveApiKey(apiKeyInput.text.toString().trim()) }
        }

        val stopButton = Button(this).apply {
            text = "停止服务 / 退出"
            setOnClickListener { stopServiceAndExit() }
        }

        setContentView(
            LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                val lp = LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT
                )
                addView(info, lp)
                addView(apiKeyInput, lp)
                addView(saveKeyButton, lp)
                addView(stopButton, lp)
            }
        )

        if (Build.VERSION.SDK_INT >= 33 &&
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1001)
        }

        startForegroundService(Intent(this, MijiaService::class.java))
    }

    private fun configFile(): File = File(filesDir, "config.json")

    private fun readApiKey(): String {
        val file = configFile()
        if (!file.exists()) return ""
        return try {
            JSONObject(file.readText()).optString("api_key", "")
        } catch (_: Exception) {
            ""
        }
    }

    private fun saveApiKey(key: String) {
        val file = configFile()
        try {
            val obj = if (file.exists()) JSONObject(file.readText()) else JSONObject()
            obj.put("api_key", key)
            file.writeText(obj.toString(2))
            val msg = if (key.isEmpty()) {
                "已清除 API Key；请停止服务并重新打开 App 生效"
            } else {
                "已保存 API Key；请停止服务并重新打开 App 生效"
            }
            Toast.makeText(this, msg, Toast.LENGTH_LONG).show()
        } catch (e: Exception) {
            Toast.makeText(this, "保存失败：${e.message}", Toast.LENGTH_LONG).show()
        }
    }

    private fun stopServiceAndExit() {
        val intent = Intent(this, MijiaService::class.java).setAction(MijiaService.ACTION_STOP)
        startService(intent)
        Toast.makeText(this, "服务已停止，重新打开 App 可再次启动", Toast.LENGTH_LONG).show()
        finish()
    }
}
