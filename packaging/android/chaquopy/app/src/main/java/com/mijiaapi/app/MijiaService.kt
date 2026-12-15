package com.mijiaapi.app

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.IBinder
import android.util.Log
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import org.json.JSONObject
import java.io.File
import java.util.concurrent.atomic.AtomicBoolean

class MijiaService : Service() {

    companion object {
        private const val TAG = "MijiaApiApp"
        private const val CHANNEL_ID = "mijiaapiapp"
        const val ACTION_STOP = "com.mijiaapi.app.STOP"
    }

    private var worker: Thread? = null
    private val stopping = AtomicBoolean(false)

    override fun onCreate() {
        super.onCreate()
        createChannel()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            requestShutdown()
            return START_NOT_STICKY
        }

        startForeground(1, buildNotification())
        if (worker?.isAlive != true) {
            worker = Thread {
                try {
                    if (!Python.isStarted()) {
                        Python.start(AndroidPlatform(this@MijiaService))
                    }
                    val py = Python.getInstance()
                    val main = py.getModule("mijia_service.main")
                    main.callAttr("set_data_dir", applicationContext.filesDir.absolutePath)
                    main.callAttr("set_api_key", readDecryptedApiKey())
                    main.callAttr("set_shutdown_callback", StopBridge(this@MijiaService))
                    main.callAttr("run_server")
                } catch (e: Exception) {
                    Log.e(TAG, "Python HTTP server stopped", e)
                }
            }.apply {
                name = "mijia-http-server"
                isDaemon = true
                start()
            }
        }
        return START_STICKY
    }

    override fun onBind(intent: Intent?): IBinder? = null

    /** Decrypt the Keystore-backed API key so Python gets plaintext in memory. */
    private fun readDecryptedApiKey(): String {
        return try {
            val file = File(applicationContext.filesDir, "config.json")
            if (!file.exists()) return ""
            val obj = JSONObject(file.readText())
            val stored = obj.optString("api_key", "")
            if (stored.isEmpty()) return ""
            if (!ApiKeyCrypto.isEncrypted(stored)) {
                // Migrate a legacy plaintext key to encrypted storage at rest.
                obj.put("api_key", ApiKeyCrypto.encrypt(stored))
                file.writeText(obj.toString(2))
                Log.i(TAG, "Migrated legacy API key to Keystore-encrypted storage")
                return stored
            }
            ApiKeyCrypto.decrypt(stored)
        } catch (e: Exception) {
            Log.w(TAG, "Failed to read API key, starting without one", e)
            ""
        }
    }

    override fun onDestroy() {
        stopping.set(true)
        worker?.interrupt()
        super.onDestroy()
    }

    /** Called from the UI button, notification action, or Python shutdown API. */
    fun requestShutdown() {
        if (!stopping.compareAndSet(false, true)) return

        try {
            if (Python.isStarted()) {
                Python.getInstance()
                    .getModule("mijia_service.main")
                    .callAttr("request_shutdown")
            }
        } catch (e: Exception) {
            Log.w(TAG, "Python shutdown hook failed", e)
        }

        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N) {
                stopForeground(STOP_FOREGROUND_REMOVE)
            } else {
                @Suppress("DEPRECATION")
                stopForeground(true)
            }
        } catch (e: Exception) {
            Log.w(TAG, "stopForeground failed", e)
        }
        stopSelf()
    }

    /** Java-facing bridge called by Python's request_shutdown(). */
    inner class StopBridge(private val service: MijiaService) {
        fun stopService() {
            service.requestShutdown()
        }
    }

    private fun createChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID,
                "MijiaApiApp 服务",
                NotificationManager.IMPORTANCE_LOW
            )
            getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
        }
    }

    private fun buildNotification(): Notification {
        val flags =
            PendingIntent.FLAG_UPDATE_CURRENT or
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) PendingIntent.FLAG_IMMUTABLE else 0

        val openApp = PendingIntent.getActivity(
            this,
            2,
            Intent(this, MainActivity::class.java),
            flags
        )
        val stopIntent = PendingIntent.getService(
            this,
            3,
            Intent(this, MijiaService::class.java).setAction(ACTION_STOP),
            flags
        )

        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(this, CHANNEL_ID)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(this)
        }
        return builder
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle("MijiaApiApp")
            .setContentText("HTTP API 运行中 · 点“退出”停止服务")
            .setContentIntent(openApp)
            .addAction(android.R.drawable.ic_menu_close_clear_cancel, "退出", stopIntent)
            .setOngoing(true)
            .build()
    }
}
