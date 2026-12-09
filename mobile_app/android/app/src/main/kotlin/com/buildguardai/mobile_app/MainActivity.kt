package com.buildguardai.mobile_app

import com.buildguardai.mobile_app.recording.ShizukuRecorderCoordinator
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    private var recorderChannel: MethodChannel? = null
    private var coordinator: ShizukuRecorderCoordinator? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)

        val channel = MethodChannel(
            flutterEngine.dartExecutor.binaryMessenger,
            RECORDER_CHANNEL_NAME,
        )
        recorderChannel = channel

        val coord = ShizukuRecorderCoordinator(applicationContext) { eventName, payload ->
            runOnUiThread {
                recorderChannel?.invokeMethod(eventName, payload)
            }
        }
        coord.startLifecycle()
        coordinator = coord

        channel.setMethodCallHandler { call, result ->
            when (call.method) {
                "checkReadiness" -> {
                    val attemptBind = call.argument<Boolean>("attemptBind") ?: true
                    result.success(coord.checkReadiness(attemptBind = attemptBind))
                }
                "requestPermissions" -> {
                    coord.requestPermissions(this)
                    result.success(coord.checkReadiness(attemptBind = true))
                }
                "openShizukuApp" -> {
                    result.success(coord.openShizukuApp())
                }
                "armAndDialBusinessCall" -> {
                    val businessCallId = call.argument<String>("businessCallId") ?: ""
                    val phoneNumber = call.argument<String>("phoneNumber") ?: ""
                    val customerLabel = call.argument<String>("customerLabel") ?: "Customer"
                    result.success(
                        coord.armAndDialBusinessCall(
                            businessCallId = businessCallId,
                            phoneNumber = phoneNumber,
                            customerLabel = customerLabel,
                        )
                    )
                }
                "cancelArmedSession" -> {
                    val businessCallId = call.argument<String>("businessCallId")
                    result.success(coord.cancelArmedSession(businessCallId))
                }
                "deleteLocalRecording" -> {
                    val filePath = call.argument<String>("filePath") ?: ""
                    result.success(coord.deleteLocalRecording(filePath))
                }
                else -> result.notImplemented()
            }
        }
    }

    override fun onDestroy() {
        coordinator?.stopLifecycle()
        coordinator = null
        recorderChannel?.setMethodCallHandler(null)
        recorderChannel = null
        super.onDestroy()
    }

    companion object {
        private const val RECORDER_CHANNEL_NAME =
            "com.buildguardai.mobile_app/business_call_recorder"
    }
}
