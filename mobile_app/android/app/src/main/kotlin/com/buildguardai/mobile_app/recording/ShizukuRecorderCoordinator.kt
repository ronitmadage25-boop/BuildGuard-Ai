package com.buildguardai.mobile_app.recording

import android.Manifest
import android.app.Activity
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.ServiceConnection
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import android.telephony.PhoneStateListener
import android.telephony.TelephonyCallback
import android.telephony.TelephonyManager
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import rikka.shizuku.Shizuku
import java.io.File
import java.io.RandomAccessFile
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.security.MessageDigest
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Coordinates Shizuku permission checks, UserService lifecycle, single-call scoped arming,
 * visible foreground notifications, SIM dialing, and post-call WAV finalization + SHA-256.
 *
 * Zero passive call surveillance: telephony listeners are registered ONLY while a single
 * authorized businessCallId is armed, and immediately unregistered when that call ends.
 */
class ShizukuRecorderCoordinator(
    private val appContext: Context,
    private val eventEmitter: (String, Map<String, Any?>) -> Unit,
) {
    private val mainHandler = Handler(Looper.getMainLooper())
    private val lock = Any()

    @Volatile
    private var shellService: IRecorderShellService? = null
    @Volatile
    private var bindInProgress = false
    private var pendingBindLatch: CountDownLatch? = null

    private var armedSession: ArmedCallSession? = null
    private var armTimeoutRunnable: Runnable? = null

    private var telephonyCallback: Any? = null
    @Suppress("DEPRECATION")
    private var legacyPhoneListener: PhoneStateListener? = null

    private val binderListenerRegistered = AtomicBoolean(false)

    private val userServiceArgs: Shizuku.UserServiceArgs by lazy {
        Shizuku.UserServiceArgs(
            ComponentName(appContext.packageName, RecorderShellService::class.java.name)
        )
            .daemon(false)
            .processNameSuffix("call_recorder_shell")
            .debuggable(false)
            .version(1)
    }

    private val binderDeadListener = Shizuku.OnBinderDeadListener {
        shellService = null
        synchronized(lock) {
            armedSession?.let { session ->
                abortSessionLocked(
                    session,
                    code = "SHIZUKU_BINDER_LOST",
                    message = "Recorder service stopped unexpectedly (possible device reboot or Shizuku stop).",
                )
            }
        }
        mainHandler.post {
            eventEmitter("onRecorderStatusChanged", checkReadiness(attemptBind = false))
        }
    }

    private val binderReceivedListener = Shizuku.OnBinderReceivedListener {
        mainHandler.post {
            eventEmitter("onRecorderStatusChanged", checkReadiness(attemptBind = true))
        }
    }

    private val shizukuPermissionResultListener =
        Shizuku.OnRequestPermissionResultListener { requestCode, grantResult ->
            if (requestCode == SHIZUKU_PERMISSION_REQUEST_CODE) {
                val granted = grantResult == PackageManager.PERMISSION_GRANTED
                if (granted) {
                    ensureUserServiceBound(timeoutMs = 2500)
                }
                mainHandler.post {
                    eventEmitter("onRecorderStatusChanged", checkReadiness(attemptBind = false))
                }
            }
        }

    private val userServiceConnection = object : ServiceConnection {
        override fun onServiceConnected(name: ComponentName?, binder: IBinder?) {
            shellService = IRecorderShellService.Stub.asInterface(binder)
            bindInProgress = false
            pendingBindLatch?.countDown()
            mainHandler.post {
                eventEmitter("onRecorderStatusChanged", checkReadiness(attemptBind = false))
            }
        }

        override fun onServiceDisconnected(name: ComponentName?) {
            shellService = null
            bindInProgress = false
            pendingBindLatch?.countDown()
        }
    }

    data class ArmedCallSession(
        val businessCallId: String,
        val customerLabel: String,
        val targetFile: File,
        val armedAtElapsedMs: Long,
        var offhookReached: Boolean = false,
        var offhookElapsedMs: Long = 0L,
        var capturingStarted: Boolean = false,
        var finalized: Boolean = false,
        var activePfd: ParcelFileDescriptor? = null,
    )

    fun startLifecycle() {
        if (binderListenerRegistered.compareAndSet(false, true)) {
            Shizuku.addBinderReceivedListenerSticky(binderReceivedListener)
            Shizuku.addBinderDeadListener(binderDeadListener)
            Shizuku.addRequestPermissionResultListener(shizukuPermissionResultListener)
        }
    }

    fun stopLifecycle() {
        if (binderListenerRegistered.compareAndSet(true, false)) {
            Shizuku.removeBinderReceivedListener(binderReceivedListener)
            Shizuku.removeBinderDeadListener(binderDeadListener)
            Shizuku.removeRequestPermissionResultListener(shizukuPermissionResultListener)
        }
        disarmStaleOrCompleted()
        try {
            Shizuku.unbindUserService(userServiceArgs, userServiceConnection, false)
        } catch (_: Throwable) {
        }
    }

    fun requestPermissions(activity: Activity) {
        val needed = mutableListOf(
            Manifest.permission.RECORD_AUDIO,
            Manifest.permission.READ_PHONE_STATE,
            Manifest.permission.CALL_PHONE,
        )
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            needed.add(Manifest.permission.POST_NOTIFICATIONS)
        }
        val missing = needed.filter {
            ContextCompat.checkSelfPermission(appContext, it) != PackageManager.PERMISSION_GRANTED
        }
        if (missing.isNotEmpty()) {
            ActivityCompat.requestPermissions(
                activity,
                missing.toTypedArray(),
                ANDROID_PERMISSION_REQUEST_CODE,
            )
        }

        if (isShizukuBinderAlive() && !hasShizukuPermission()) {
            try {
                Shizuku.requestPermission(SHIZUKU_PERMISSION_REQUEST_CODE)
            } catch (_: Throwable) {
            }
        }
    }

    fun openShizukuApp(): Boolean {
        val launch = appContext.packageManager.getLaunchIntentForPackage(SHIZUKU_PACKAGE)
            ?: return false
        launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        appContext.startActivity(launch)
        return true
    }

    fun checkReadiness(attemptBind: Boolean = true): Map<String, Any?> {
        val shizukuInstalled = isPackageInstalled(SHIZUKU_PACKAGE)
        val recordAudioGranted = hasPerm(Manifest.permission.RECORD_AUDIO)
        val readPhoneStateGranted = hasPerm(Manifest.permission.READ_PHONE_STATE)
        val callPhoneGranted = hasPerm(Manifest.permission.CALL_PHONE)
        val notificationsGranted = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            hasPerm(Manifest.permission.POST_NOTIFICATIONS)
        } else {
            true
        }

        val binderAlive = isShizukuBinderAlive()
        val shizukuPermGranted = if (binderAlive) hasShizukuPermission() else false

        if (attemptBind && binderAlive && shizukuPermGranted && shellService == null) {
            ensureUserServiceBound(timeoutMs = 2000)
        }
        val serviceBound = shellService?.asBinder()?.isBinderAlive == true
        val shellUid = try {
            if (serviceBound) shellService?.uid else null
        } catch (_: Throwable) {
            null
        }

        val ready = shizukuInstalled &&
            binderAlive &&
            shizukuPermGranted &&
            serviceBound &&
            recordAudioGranted &&
            readPhoneStateGranted

        val (statusCode, userMessage, diagnosticDetail) = when {
            !shizukuInstalled -> Triple(
                "SHIZUKU_NOT_INSTALLED",
                "Recorder Setup Required",
                "Shizuku Manager (moe.shizuku.privileged.api) is not installed on this device.",
            )
            !binderAlive -> Triple(
                "SHIZUKU_NOT_RUNNING",
                "Recorder Setup Required",
                "Shizuku service is not active. After a phone restart, Shizuku must be re-started by IT/Admin.",
            )
            !shizukuPermGranted -> Triple(
                "SHIZUKU_PERMISSION_REQUIRED",
                "Recorder Setup Required",
                "BuildGuard AI has not been authorized in Shizuku yet.",
            )
            !recordAudioGranted || !readPhoneStateGranted -> Triple(
                "ANDROID_PERMISSIONS_MISSING",
                "Recorder Setup Required",
                "Required phone/microphone permissions are not granted to BuildGuard AI.",
            )
            !serviceBound -> Triple(
                "RECORDER_SERVICE_UNBOUND",
                "Recorder Setup Required",
                "Shizuku is running, but BuildGuard AI call-capture UserService is not bound yet.",
            )
            else -> Triple(
                "READY",
                "Ready to Call",
                "Authorized native call recorder ready (Shizuku UserService UID ${shellUid ?: 2000}).",
            )
        }

        return mapOf(
            "ready" to ready,
            "statusCode" to statusCode,
            "userMessage" to userMessage,
            "diagnosticDetail" to diagnosticDetail,
            "shizukuInstalled" to shizukuInstalled,
            "shizukuRunning" to binderAlive,
            "shizukuPermissionGranted" to shizukuPermGranted,
            "userServiceBound" to serviceBound,
            "shellUid" to shellUid,
            "recordAudioGranted" to recordAudioGranted,
            "readPhoneStateGranted" to readPhoneStateGranted,
            "callPhoneGranted" to callPhoneGranted,
            "notificationsGranted" to notificationsGranted,
            "androidSdkInt" to Build.VERSION.SDK_INT,
            "deviceModel" to "${Build.MANUFACTURER} ${Build.MODEL}",
            "capturingNow" to (armedSession?.capturingStarted == true),
            "activeCallId" to armedSession?.businessCallId,
        )
    }

    fun armAndDialBusinessCall(
        businessCallId: String,
        phoneNumber: String,
        customerLabel: String,
    ): Map<String, Any?> {
        val readiness = checkReadiness(attemptBind = true)
        if (readiness["ready"] != true) {
            return mapOf(
                "started" to false,
                "statusCode" to (readiness["statusCode"] ?: "RECORDER_SETUP_REQUIRED"),
                "message" to (readiness["diagnosticDetail"] ?: "Recorder setup required before calling."),
            )
        }

        val sanitizedNumber = phoneNumber.replace(Regex("[^+0-9]"), "")
        if (sanitizedNumber.length < 7) {
            return mapOf(
                "started" to false,
                "statusCode" to "INVALID_PHONE",
                "message" to "Customer phone number is invalid for SIM dialing.",
            )
        }

        synchronized(lock) {
            if (armedSession != null) {
                return mapOf(
                    "started" to false,
                    "statusCode" to "CALL_ALREADY_ACTIVE",
                    "message" to "Another business call session is already active.",
                )
            }

            val storageDir = getPendingStorageDir()
            val outFile = File(storageDir, "${businessCallId}.wav")
            if (outFile.exists()) {
                outFile.delete()
            }

            val session = ArmedCallSession(
                businessCallId = businessCallId,
                customerLabel = customerLabel.ifBlank { "Customer" },
                targetFile = outFile,
                armedAtElapsedMs = SystemClock.elapsedRealtime(),
            )
            armedSession = session
            registerScopedTelephonyObserver()
            startForegroundIndicator(session.customerLabel, isCapturing = false)

            val timeoutTask = Runnable {
                synchronized(lock) {
                    val current = armedSession
                    if (current != null && current.businessCallId == businessCallId && !current.offhookReached) {
                        abortSessionLocked(
                            current,
                            code = "CALL_DIAL_TIMEOUT",
                            message = "SIM call did not connect within timeout; capture disarmed.",
                        )
                    }
                }
            }
            armTimeoutRunnable = timeoutTask
            mainHandler.postDelayed(timeoutTask, ARM_CONNECT_TIMEOUT_MS)
        }

        return try {
            val useDirectCall = hasPerm(Manifest.permission.CALL_PHONE)
            val dialIntent = Intent(
                if (useDirectCall) Intent.ACTION_CALL else Intent.ACTION_DIAL,
                Uri.parse("tel:$sanitizedNumber"),
            ).apply {
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            appContext.startActivity(dialIntent)
            mapOf(
                "started" to true,
                "statusCode" to "ARMED_AND_DIALING",
                "dialMethod" to if (useDirectCall) "ACTION_CALL" else "ACTION_DIAL",
                "businessCallId" to businessCallId,
            )
        } catch (t: Throwable) {
            synchronized(lock) {
                armedSession?.let {
                    abortSessionLocked(
                        it,
                        code = "DIALER_LAUNCH_FAILED",
                        message = "Unable to launch phone dialer: ${t.message}",
                    )
                }
            }
            mapOf(
                "started" to false,
                "statusCode" to "DIALER_LAUNCH_FAILED",
                "message" to (t.message ?: "Unable to launch SIM phone dialer."),
            )
        }
    }

    fun cancelArmedSession(businessCallId: String?): Boolean {
        synchronized(lock) {
            val current = armedSession ?: return false
            if (businessCallId != null && current.businessCallId != businessCallId) {
                return false
            }
            if (current.capturingStarted) {
                finalizeActiveCaptureLocked(current, endedReason = "CANCELED")
            } else {
                abortSessionLocked(
                    current,
                    code = "CALL_CANCELED",
                    message = "Business call canceled before conversation capture started.",
                )
            }
            return true
        }
    }

    fun deleteLocalRecording(filePath: String): Boolean {
        return try {
            val dir = getPendingStorageDir().canonicalFile
            val target = File(filePath).canonicalFile
            if (!target.path.startsWith(dir.path + File.separator)) {
                false
            } else if (target.exists()) {
                target.delete()
            } else {
                true
            }
        } catch (_: Throwable) {
            false
        }
    }

    private fun handleTelephonyCallStateChanged(state: Int) {
        synchronized(lock) {
            val session = armedSession ?: return
            when (state) {
                TelephonyManager.CALL_STATE_RINGING -> {
                    mainHandler.post {
                        eventEmitter(
                            "onCallStateEvent",
                            mapOf(
                                "businessCallId" to session.businessCallId,
                                "status" to "RINGING",
                            ),
                        )
                    }
                }
                TelephonyManager.CALL_STATE_OFFHOOK -> {
                    if (!session.offhookReached) {
                        session.offhookReached = true
                        session.offhookElapsedMs = SystemClock.elapsedRealtime()
                        cancelArmTimeoutLocked()
                        beginShellAudioCaptureLocked(session)
                    }
                }
                TelephonyManager.CALL_STATE_IDLE -> {
                    if (session.offhookReached && !session.finalized) {
                        finalizeActiveCaptureLocked(session, endedReason = "COMPLETED")
                    }
                }
            }
        }
    }

    private fun beginShellAudioCaptureLocked(session: ArmedCallSession) {
        val service = shellService
        if (service == null || !service.asBinder().isBinderAlive) {
            abortSessionLocked(
                session,
                code = "USER_SERVICE_DISCONNECTED",
                message = "Shizuku recording service disconnected before call audio capture started.",
            )
            return
        }

        try {
            session.targetFile.parentFile?.mkdirs()
            val pfd = ParcelFileDescriptor.open(
                session.targetFile,
                ParcelFileDescriptor.MODE_WRITE_ONLY or
                    ParcelFileDescriptor.MODE_CREATE or
                    ParcelFileDescriptor.MODE_TRUNCATE,
            )
            session.activePfd = pfd
            val startResult = service.startCallCapture(
                pfd,
                session.businessCallId,
                DEFAULT_SAMPLE_RATE,
                DEFAULT_CHANNELS,
            )
            // Keep app fd clean once Binder has transferred it to shell process.
            try {
                pfd.close()
            } catch (_: Throwable) {
            }
            session.activePfd = null

            if (startResult == null || !startResult.startsWith("STARTED:")) {
                abortSessionLocked(
                    session,
                    code = "CAPTURE_START_FAILED",
                    message = startResult ?: "Recorder failed to open call audio source.",
                )
                return
            }

            session.capturingStarted = true
            startForegroundIndicator(session.customerLabel, isCapturing = true)
            mainHandler.post {
                eventEmitter(
                    "onCallStateEvent",
                    mapOf(
                        "businessCallId" to session.businessCallId,
                        "status" to "IN_PROGRESS",
                        "recordingActive" to true,
                    ),
                )
            }
        } catch (t: Throwable) {
            abortSessionLocked(
                session,
                code = "CAPTURE_START_EXCEPTION",
                message = t.message ?: t.javaClass.simpleName,
            )
        }
    }

    private fun finalizeActiveCaptureLocked(session: ArmedCallSession, endedReason: String) {
        if (session.finalized) return
        session.finalized = true
        cancelArmTimeoutLocked()
        unregisterScopedTelephonyObserver()
        stopForegroundIndicator()

        val bytesCaptured = try {
            shellService?.stopCallCapture() ?: 0L
        } catch (_: Throwable) {
            0L
        }
        val shellError = try {
            shellService?.lastError
        } catch (_: Throwable) {
            null
        }
        armedSession = null

        val durationSeconds = ((SystemClock.elapsedRealtime() - session.offhookElapsedMs) / 1000L)
            .coerceAtLeast(0L)
            .toInt()
        val file = session.targetFile

        if (!file.exists() || file.length() <= 44L || bytesCaptured <= 0L) {
            file.delete()
            val detail = shellError ?: "No call audio samples were captured by device."
            mainHandler.post {
                eventEmitter(
                    "onRecordingFailed",
                    mapOf(
                        "businessCallId" to session.businessCallId,
                        "code" to "EMPTY_RECORDING",
                        "message" to detail,
                        "callEndedStatus" to endedReason,
                        "durationSeconds" to durationSeconds,
                    ),
                )
            }
            return
        }

        try {
            backfillWavHeaderSizes(file)
            val sha256 = computeFileSha256(file)
            val fileSize = file.length()
            mainHandler.post {
                eventEmitter(
                    "onRecordingCaptured",
                    mapOf(
                        "businessCallId" to session.businessCallId,
                        "filePath" to file.absolutePath,
                        "sha256Checksum" to sha256,
                        "sizeBytes" to fileSize,
                        "durationSeconds" to durationSeconds.coerceAtLeast(1),
                        "callEndedStatus" to endedReason,
                    ),
                )
            }
        } catch (t: Throwable) {
            file.delete()
            mainHandler.post {
                eventEmitter(
                    "onRecordingFailed",
                    mapOf(
                        "businessCallId" to session.businessCallId,
                        "code" to "WAV_FINALIZE_FAILED",
                        "message" to (t.message ?: "Failed to finalize WAV recording."),
                        "callEndedStatus" to endedReason,
                        "durationSeconds" to durationSeconds,
                    ),
                )
            }
        }
    }

    private fun abortSessionLocked(session: ArmedCallSession, code: String, message: String) {
        if (session.finalized) return
        session.finalized = true
        cancelArmTimeoutLocked()
        unregisterScopedTelephonyObserver()
        stopForegroundIndicator()
        try {
            shellService?.stopCallCapture()
        } catch (_: Throwable) {
        }
        try {
            session.activePfd?.close()
        } catch (_: Throwable) {
        }
        session.targetFile.delete()
        armedSession = null

        mainHandler.post {
            eventEmitter(
                "onRecordingFailed",
                mapOf(
                    "businessCallId" to session.businessCallId,
                    "code" to code,
                    "message" to message,
                    "callEndedStatus" to "FAILED",
                    "durationSeconds" to 0,
                ),
            )
        }
    }

    private fun disarmStaleOrCompleted() {
        synchronized(lock) {
            armedSession?.let {
                if (it.capturingStarted) {
                    finalizeActiveCaptureLocked(it, endedReason = "CANCELED")
                } else {
                    abortSessionLocked(it, code = "DISARMED", message = "Recorder disarmed.")
                }
            }
            cancelArmTimeoutLocked()
            unregisterScopedTelephonyObserver()
            stopForegroundIndicator()
        }
    }

    private fun cancelArmTimeoutLocked() {
        armTimeoutRunnable?.let { mainHandler.removeCallbacks(it) }
        armTimeoutRunnable = null
    }

    private fun registerScopedTelephonyObserver() {
        val tm = appContext.getSystemService(Context.TELEPHONY_SERVICE) as TelephonyManager
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            val cb = object : TelephonyCallback(), TelephonyCallback.CallStateListener {
                override fun onCallStateChanged(state: Int) {
                    handleTelephonyCallStateChanged(state)
                }
            }
            telephonyCallback = cb
            tm.registerTelephonyCallback(appContext.mainExecutor, cb)
        } else {
            @Suppress("DEPRECATION")
            val listener = object : PhoneStateListener() {
                @Deprecated("Deprecated in Java")
                override fun onCallStateChanged(state: Int, phoneNumber: String?) {
                    handleTelephonyCallStateChanged(state)
                }
            }
            legacyPhoneListener = listener
            @Suppress("DEPRECATION")
            tm.listen(listener, PhoneStateListener.LISTEN_CALL_STATE)
        }
    }

    private fun unregisterScopedTelephonyObserver() {
        val tm = appContext.getSystemService(Context.TELEPHONY_SERVICE) as TelephonyManager
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            (telephonyCallback as? TelephonyCallback)?.let {
                try {
                    tm.unregisterTelephonyCallback(it)
                } catch (_: Throwable) {
                }
            }
            telephonyCallback = null
        } else {
            @Suppress("DEPRECATION")
            legacyPhoneListener?.let {
                try {
                    tm.listen(it, PhoneStateListener.LISTEN_NONE)
                } catch (_: Throwable) {
                }
            }
            legacyPhoneListener = null
        }
    }

    private fun startForegroundIndicator(customerLabel: String, isCapturing: Boolean) {
        val intent = Intent(appContext, BusinessCallRecordingService::class.java).apply {
            action = if (isCapturing) {
                BusinessCallRecordingService.ACTION_UPDATE_CAPTURING
            } else {
                BusinessCallRecordingService.ACTION_START_ARMED
            }
            putExtra(BusinessCallRecordingService.EXTRA_CUSTOMER_LABEL, customerLabel)
            putExtra(BusinessCallRecordingService.EXTRA_IS_CAPTURING, isCapturing)
        }
        ContextCompat.startForegroundService(appContext, intent)
    }

    private fun stopForegroundIndicator() {
        try {
            val intent = Intent(appContext, BusinessCallRecordingService::class.java).apply {
                action = BusinessCallRecordingService.ACTION_STOP
            }
            appContext.startService(intent)
        } catch (_: Throwable) {
        }
    }

    private fun ensureUserServiceBound(timeoutMs: Long) {
        if (shellService?.asBinder()?.isBinderAlive == true) return
        if (!isShizukuBinderAlive() || !hasShizukuPermission()) return
        if (bindInProgress) {
            pendingBindLatch?.await(timeoutMs, TimeUnit.MILLISECONDS)
            return
        }
        bindInProgress = true
        val latch = CountDownLatch(1)
        pendingBindLatch = latch
        try {
            Shizuku.bindUserService(userServiceArgs, userServiceConnection)
            latch.await(timeoutMs, TimeUnit.MILLISECONDS)
        } catch (_: Throwable) {
            bindInProgress = false
            latch.countDown()
        }
    }

    private fun isShizukuBinderAlive(): Boolean =
        try {
            Shizuku.pingBinder()
        } catch (_: Throwable) {
            false
        }

    private fun hasShizukuPermission(): Boolean =
        try {
            if (Shizuku.isPreV11()) {
                false
            } else {
                Shizuku.checkSelfPermission() == PackageManager.PERMISSION_GRANTED
            }
        } catch (_: Throwable) {
            false
        }

    private fun hasPerm(permission: String): Boolean =
        ContextCompat.checkSelfPermission(appContext, permission) ==
            PackageManager.PERMISSION_GRANTED

    private fun isPackageInstalled(packageName: String): Boolean =
        try {
            @Suppress("DEPRECATION")
            appContext.packageManager.getPackageInfo(packageName, 0)
            true
        } catch (_: Throwable) {
            false
        }

    private fun getPendingStorageDir(): File {
        val dir = File(appContext.filesDir, "pending_business_calls")
        if (!dir.exists()) {
            dir.mkdirs()
        }
        return dir
    }

    private fun backfillWavHeaderSizes(wavFile: File) {
        val totalSize = wavFile.length()
        require(totalSize >= 44L) { "WAV file smaller than 44-byte header." }
        val riffChunkSize = (totalSize - 8L).toInt()
        val dataChunkSize = (totalSize - 44L).toInt()

        RandomAccessFile(wavFile, "rw").use { raf ->
            val buf4 = ByteBuffer.allocate(4).order(ByteOrder.LITTLE_ENDIAN)
            raf.seek(4L)
            buf4.putInt(riffChunkSize)
            raf.write(buf4.array())

            buf4.clear()
            raf.seek(40L)
            buf4.putInt(dataChunkSize)
            raf.write(buf4.array())
        }
    }

    private fun computeFileSha256(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        file.inputStream().use { input ->
            val buf = ByteArray(8192)
            while (true) {
                val read = input.read(buf)
                if (read <= 0) break
                digest.update(buf, 0, read)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it) }
    }

    companion object {
        private const val SHIZUKU_PACKAGE = "moe.shizuku.privileged.api"
        private const val SHIZUKU_PERMISSION_REQUEST_CODE = 5104
        private const val ANDROID_PERMISSION_REQUEST_CODE = 5105
        private const val ARM_CONNECT_TIMEOUT_MS = 45_000L
        private const val DEFAULT_SAMPLE_RATE = 16_000
        private const val DEFAULT_CHANNELS = 1
    }
}
