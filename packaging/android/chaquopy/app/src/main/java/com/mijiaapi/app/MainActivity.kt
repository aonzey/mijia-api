package com.mijiaapi.app

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.text.InputType
import android.view.ViewGroup
import android.widget.Button
import android.widget.EditText
import android.widget.ImageButton
import android.widget.LinearLayout
import android.widget.RelativeLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import org.json.JSONObject
import java.io.File

class MainActivity : Activity() {
    private lateinit var statusView: TextView
    private lateinit var apiKeyInput: EditText
    private lateinit var eyeButton: ImageButton
    private var passwordHidden = true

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

                API Key 用于 MacroDroid 等 App 调用接口，
                尤其是 /api/v1/system/shutdown 必须带 Key。
                修改后请点“停止服务 / 退出”，再重新打开本 App 生效。
            """.trimIndent()
            setPadding(40, 40, 40, 8)
        }

        statusView = TextView(this).apply {
            textSize = 15f
            setPadding(40, 8, 40, 8)
        }

        apiKeyInput = EditText(this).apply {
            hint = "留空表示不修改"
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
            // Leave room on the right for the eye icon.
            setPadding(40, 20, 140, 20)
        }

        eyeButton = ImageButton(this).apply {
            setImageResource(android.R.drawable.ic_menu_view)
            contentDescription = "显示 API Key"
            background = null
            setPadding(24, 20, 24, 20)
            setOnClickListener { togglePasswordVisibility() }
        }

        // Input field with the eye icon anchored to its right edge.
        val inputRow = RelativeLayout(this).apply {
            addView(apiKeyInput, LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            ))
            addView(eyeButton, RelativeLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            ).apply {
                addRule(RelativeLayout.ALIGN_PARENT_END)
                addRule(RelativeLayout.CENTER_VERTICAL)
            })
        }

        val saveButton = Button(this).apply {
            text = "保存 API Key"
            setOnClickListener { onSaveClicked() }
        }

        val clearButton = Button(this).apply {
            text = "清除 API Key"
            setOnClickListener { onClearClicked() }
        }

        val stopButton = Button(this).apply {
            text = "停止服务 / 退出"
            setOnClickListener { stopServiceAndExit() }
        }

        val lp = LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        )
        val root = ScrollView(this).apply {
            addView(LinearLayout(this@MainActivity).apply {
                orientation = LinearLayout.VERTICAL
                addView(info, lp)
                addView(statusView, lp)
                addView(inputRow, lp)
                addView(saveButton, lp)
                addView(clearButton, lp)
                addView(stopButton, lp)
            })
        }
        setContentView(root)

        refreshStatus()
        apiKeyInput.text.clear()

        if (Build.VERSION.SDK_INT >= 33 &&
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1001)
        }

        startForegroundService(Intent(this, MijiaService::class.java))
    }

    // ---- Config helpers -------------------------------------------------

    private fun configFile(): File = File(filesDir, "config.json")

    private fun readJson(): JSONObject = try {
        val file = configFile()
        if (file.exists()) JSONObject(file.readText()) else JSONObject()
    } catch (_: Exception) {
        JSONObject()
    }

    /** Raw stored value (encrypted blob for new configs, plaintext for legacy). */
    private fun readStoredApiKey(): String = readJson().optString("api_key", "")

    /** Plaintext API Key decrypted in memory; never persisted in clear text. */
    private fun readApiKey(): String = ApiKeyCrypto.decrypt(readStoredApiKey())

    private fun readApiKeyHint(): String = readJson().optString("api_key_hint", "")

    private fun writeConfig(key: String, hint: String) {
        val obj = readJson()
        obj.put("api_key", ApiKeyCrypto.encrypt(key))
        obj.put("api_key_hint", hint)
        configFile().writeText(obj.toString(2))
    }

    private fun restartHintMessage(action: String) =
        "$action；请点“停止服务 / 退出”，再重新打开本 App 生效"

    // ---- UI state -------------------------------------------------------

    private fun refreshStatus() {
        val key = readApiKey()
        val hint = readApiKeyHint()
        statusView.text = if (key.isNotEmpty()) {
            if (hint.isNotEmpty()) "已设置 APIKey（您的密码提示:$hint）" else "已设置 APIKey"
        } else {
            "请输入 APIKey（留空表示不启用）"
        }
    }

    private fun togglePasswordVisibility() {
        passwordHidden = !passwordHidden
        if (passwordHidden) {
            apiKeyInput.inputType =
                InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
            eyeButton.setImageResource(android.R.drawable.ic_menu_view)
            eyeButton.contentDescription = "显示 API Key"
        } else {
            apiKeyInput.inputType =
                InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD
            eyeButton.setImageResource(android.R.drawable.ic_menu_close_clear_cancel)
            eyeButton.contentDescription = "隐藏 API Key"
        }
        apiKeyInput.setSelection(apiKeyInput.text.length)
    }

    // ---- Save -----------------------------------------------------------

    private fun onSaveClicked() {
        val newKey = apiKeyInput.text.toString().trim()
        if (newKey.isEmpty()) {
            Toast.makeText(this, "留空表示不修改现有 API Key", Toast.LENGTH_SHORT).show()
            return
        }
        if (readApiKey().isNotEmpty()) {
            promptVerifyOldKey(onVerified = { promptHint(newKey) })
        } else {
            promptHint(newKey)
        }
    }

    private fun promptVerifyOldKey(onVerified: () -> Unit) {
        val input = EditText(this).apply {
            hint = "请输入原 API Key"
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
            setPadding(40, 24, 40, 24)
        }
        AlertDialog.Builder(this)
            .setTitle("验证原 API Key")
            .setMessage("覆盖已设置的 Key 之前，需要验证当前原 Key")
            .setView(input)
            .setPositiveButton("确定") { _, _ ->
                if (input.text.toString().trim() == readApiKey()) {
                    onVerified()
                } else {
                    Toast.makeText(this, "原 API Key 不正确，未做修改", Toast.LENGTH_LONG).show()
                }
            }
            .setNegativeButton("取消", null)
            .show()
    }

    private fun promptHint(newKey: String) {
        val input = EditText(this).apply {
            hint = "密码提示（可选，留空则不显示）"
            setPadding(40, 24, 40, 24)
        }
        AlertDialog.Builder(this)
            .setTitle("设置密码提示（可选）")
            .setMessage("写一段只有你自己看得懂的提示，便于忘记 Key 时想起。留空则不保存提示。")
            .setView(input)
            .setPositiveButton("保存") { _, _ ->
                writeConfig(newKey, input.text.toString().trim())
                apiKeyInput.text.clear()
                refreshStatus()
                Toast.makeText(
                    this,
                    restartHintMessage("已保存新 API Key"),
                    Toast.LENGTH_LONG
                ).show()
            }
            .setNegativeButton("取消", null)
            .show()
    }

    // ---- Clear ----------------------------------------------------------

    private fun onClearClicked() {
        if (readApiKey().isEmpty()) {
            Toast.makeText(this, "当前未设置 API Key", Toast.LENGTH_SHORT).show()
            return
        }
        val input = EditText(this).apply {
            hint = "请输入原 API Key"
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
            setPadding(40, 24, 40, 24)
        }
        AlertDialog.Builder(this)
            .setTitle("清除 API Key")
            .setMessage("清除后接口将不再要求鉴权，且 shutdown 接口会不可用。请输入原 Key 确认。")
            .setView(input)
            .setPositiveButton("确认清除") { _, _ ->
                if (input.text.toString().trim() == readApiKey()) {
                    writeConfig("", "")
                    apiKeyInput.text.clear()
                    refreshStatus()
                    Toast.makeText(
                        this,
                        restartHintMessage("已清除 API Key"),
                        Toast.LENGTH_LONG
                    ).show()
                } else {
                    Toast.makeText(this, "原 API Key 不正确，未清除", Toast.LENGTH_LONG).show()
                }
            }
            .setNegativeButton("取消", null)
            .show()
    }

    // ---- Exit -----------------------------------------------------------

    private fun stopServiceAndExit() {
        val intent = Intent(this, MijiaService::class.java).setAction(MijiaService.ACTION_STOP)
        startService(intent)
        Toast.makeText(this, "服务已停止，重新打开 App 可再次启动", Toast.LENGTH_LONG).show()
        finish()
    }
}
