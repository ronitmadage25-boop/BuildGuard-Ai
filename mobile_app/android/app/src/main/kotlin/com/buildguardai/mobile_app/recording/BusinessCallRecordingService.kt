package com.buildguardai.mobile_app.recording

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat
import com.buildguardai.mobile_app.MainActivity

/**
 * Visible Foreground Service required whenever an authorized BuildGuard AI
 * business call recording is armed or capturing. Never hides recording activity.
 */
class BusinessCallRecordingService : Service() {

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            stopForeground(STOP_FOREGROUND_REMOVE)
            stopSelf()
            return START_NOT_STICKY
        }

        val customerLabel = intent?.getStringExtra(EXTRA_CUSTOMER_LABEL) ?: "Customer"
        val isCapturing = intent?.getBooleanExtra(EXTRA_IS_CAPTURING, false) == true
        val notification = buildNotification(customerLabel, isCapturing)

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(
                NOTIFICATION_ID,
                notification,
                ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE,
            )
        } else {
            startForeground(NOTIFICATION_ID, notification)
        }
        return START_NOT_STICKY
    }

    private fun buildNotification(customerLabel: String, isCapturing: Boolean): Notification {
        val manager = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID,
                "Authorized Business Call Recording",
                NotificationManager.IMPORTANCE_LOW,
            ).apply {
                description = "Visible indicator active only during authorized BuildGuard AI business calls."
                setShowBadge(false)
            }
            manager.createNotificationChannel(channel)
        }

        val launchIntent = Intent(this, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP
        }
        val pendingIntent = PendingIntent.getActivity(
            this,
            0,
            launchIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

        val title = if (isCapturing) {
            "Recording Authorized Business Call"
        } else {
            "Authorized Business Call Ready"
        }
        val body = if (isCapturing) {
            "BuildGuard AI is recording this business call with $customerLabel."
        } else {
            "Prepared to record business call with $customerLabel."
        }

        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(android.R.drawable.ic_btn_speak_now)
            .setContentTitle(title)
            .setContentText(body)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setContentIntent(pendingIntent)
            .setCategory(NotificationCompat.CATEGORY_CALL)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .build()
    }

    companion object {
        private const val CHANNEL_ID = "bgai_business_call_recording"
        private const val NOTIFICATION_ID = 4102
        const val ACTION_START_ARMED = "com.buildguardai.mobile_app.recording.START_ARMED"
        const val ACTION_UPDATE_CAPTURING = "com.buildguardai.mobile_app.recording.UPDATE_CAPTURING"
        const val ACTION_STOP = "com.buildguardai.mobile_app.recording.STOP"
        const val EXTRA_CUSTOMER_LABEL = "customer_label"
        const val EXTRA_IS_CAPTURING = "is_capturing"
    }
}
