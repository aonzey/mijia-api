package com.mijiaapi.app

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.IBinder
import android.util.Log
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform

class MijiaService : Service() {

    companion object {
        private const val TAG = "MijiaApiApp"
        private const val CHANNEL_ID = "mijiaapiapp"
    }

    private var worker: Thread? = null

    override fun onCreate() {
        super.onCreate()
        createChannel()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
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

    override fun onDestroy() {
        worker?.interrupt()
        super.onDestroy()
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
        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(this, CHANNEL_ID)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(this)
        }
        return builder
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle("MijiaApiApp")
            .setContentText("米家 HTTP API 正在 127.0.0.1:8787 运行")
            .setOngoing(true)
            .build()
    }
}
