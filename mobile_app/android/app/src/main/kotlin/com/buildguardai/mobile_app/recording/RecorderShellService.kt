package com.buildguardai.mobile_app.recording

import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.ParcelFileDescriptor
import android.os.Process
import androidx.annotation.Keep
import java.io.FileOutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.system.exitProcess

/**
 * Original clean-room Shizuku UserService executing authorized business-call
 * audio capture using standard Android AudioRecord APIs.
 */
@Keep
class RecorderShellService : IRecorderShellService.Stub {

    @Suppress("unused")
    private val serviceContext: Context?

    @Keep
    constructor() {
        this.serviceContext = null
    }

    @Keep
    constructor(context: Context) {
        this.serviceContext = context
    }

    private val lock = Any()
    private val capturing = AtomicBoolean(false)

    private var audioRecord: AudioRecord? = null
    private var captureThread: Thread? = null
    private var outputPfd: ParcelFileDescriptor? = null
    private var activeCallId: String? = null
    private var lastError: String? = null
    @Volatile
    private var bytesCaptured: Long = 0L

    override fun destroy() {
        stopCallCapture()
        exitProcess(0)
    }

    override fun getUid(): Int = Process.myUid()

    override fun hasAppOpsRecordAudio(): Boolean {
        val ctx = serviceContext ?: return true
        return ctx.checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) ==
            PackageManager.PERMISSION_GRANTED
    }

    @SuppressLint("MissingPermission")
    override fun startCallCapture(
        outputFd: ParcelFileDescriptor?,
        businessCallId: String?,
        sampleRate: Int,
        channels: Int,
    ): String {
        if (outputFd == null || businessCallId.isNullOrBlank()) {
            outputFd?.close()
            lastError = "Missing output descriptor or businessCallId."
            return "ERROR:$lastError"
        }

        synchronized(lock) {
            if (capturing.get()) {
                outputFd.close()
                lastError = "A call capture session is already active."
                return "ERROR:$lastError"
            }

            val safeRate = if (sampleRate > 8000) sampleRate else 16000
            val channelMask =
                if (channels >= 2) AudioFormat.CHANNEL_IN_STEREO else AudioFormat.CHANNEL_IN_MONO
            val actualChannels = if (channels >= 2) 2 else 1
            val minBuf = AudioRecord.getMinBufferSize(
                safeRate,
                channelMask,
                AudioFormat.ENCODING_PCM_16BIT,
            )
            if (minBuf <= 0) {
                outputFd.close()
                lastError = "Device returned invalid AudioRecord buffer size ($minBuf)."
                return "ERROR:$lastError"
            }

            val recorder = createVoiceCallAudioRecord(
                safeRate,
                channelMask,
                maxOf(minBuf * 2, 8192),
            )
            if (recorder == null) {
                outputFd.close()
                return "ERROR:${lastError ?: "Unable to initialize VOICE_CALL AudioRecord."}"
            }

            try {
                val fos = FileOutputStream(outputFd.fileDescriptor)
                // Reserve canonical 44-byte RIFF/PCM header; Coordinator backfills sizes on stop.
                fos.write(buildPlaceholderWavHeader(safeRate, actualChannels))
                fos.flush()

                recorder.startRecording()
                if (recorder.recordingState != AudioRecord.RECORDSTATE_RECORDING) {
                    recorder.release()
                    outputFd.close()
                    lastError = "AudioRecord did not enter RECORDSTATE_RECORDING."
                    return "ERROR:$lastError"
                }

                audioRecord = recorder
                outputPfd = outputFd
                activeCallId = businessCallId
                lastError = null
                bytesCaptured = 0L
                capturing.set(true)

                val readBuffer = ByteArray(maxOf(minBuf, 4096))
                val thread = Thread(
                    {
                        try {
                            while (capturing.get()) {
                                val read = recorder.read(readBuffer, 0, readBuffer.size)
                                if (read > 0) {
                                    fos.write(readBuffer, 0, read)
                                    bytesCaptured += read.toLong()
                                } else if (read < 0) {
                                    lastError = "AudioRecord read error code $read"
                                    break
                                }
                            }
                            fos.flush()
                        } catch (t: Throwable) {
                            lastError = t.message ?: t.javaClass.simpleName
                        } finally {
                            capturing.set(false)
                        }
                    },
                    "bgai-call-capture",
                )
                captureThread = thread
                thread.start()
                return "STARTED:VOICE_CALL"
            } catch (t: Throwable) {
                capturing.set(false)
                try {
                    recorder.release()
                } catch (_: Throwable) {
                }
                try {
                    outputFd.close()
                } catch (_: Throwable) {
                }
                lastError = t.message ?: t.javaClass.simpleName
                return "ERROR:$lastError"
            }
        }
    }

    override fun stopCallCapture(): Long {
        synchronized(lock) {
            capturing.set(false)
            try {
                audioRecord?.stop()
            } catch (_: Throwable) {
            }
            try {
                captureThread?.join(1500)
            } catch (_: Throwable) {
            }
            try {
                audioRecord?.release()
            } catch (_: Throwable) {
            }
            try {
                outputPfd?.close()
            } catch (_: Throwable) {
            }
            audioRecord = null
            captureThread = null
            outputPfd = null
            activeCallId = null
            return bytesCaptured
        }
    }

    override fun isCapturing(): Boolean = capturing.get()

    override fun getActiveCallId(): String? = activeCallId

    override fun getLastError(): String? = lastError

    @SuppressLint("MissingPermission")
    private fun createVoiceCallAudioRecord(
        sampleRate: Int,
        channelMask: Int,
        bufferSizeBytes: Int,
    ): AudioRecord? {
        return try {
            val rec = AudioRecord(
                MediaRecorder.AudioSource.VOICE_CALL,
                sampleRate,
                channelMask,
                AudioFormat.ENCODING_PCM_16BIT,
                bufferSizeBytes,
            )
            if (rec.state == AudioRecord.STATE_INITIALIZED) {
                rec
            } else {
                rec.release()
                lastError =
                    "AudioRecord(VOICE_CALL) failed to initialize on UID ${Process.myUid()}."
                null
            }
        } catch (se: SecurityException) {
            lastError = "Missing CAPTURE_AUDIO_OUTPUT / RECORD_AUDIO privilege: ${se.message}"
            null
        } catch (t: Throwable) {
            lastError = t.message ?: t.javaClass.simpleName
            null
        }
    }

    private fun buildPlaceholderWavHeader(sampleRate: Int, channels: Int): ByteArray {
        val byteRate = sampleRate * channels * 2
        val blockAlign = (channels * 2).toShort()
        val buf = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN)
        buf.put("RIFF".toByteArray(Charsets.US_ASCII))
        buf.putInt(36)
        buf.put("WAVE".toByteArray(Charsets.US_ASCII))
        buf.put("fmt ".toByteArray(Charsets.US_ASCII))
        buf.putInt(16)
        buf.putShort(1.toShort())
        buf.putShort(channels.toShort())
        buf.putInt(sampleRate)
        buf.putInt(byteRate)
        buf.putShort(blockAlign)
        buf.putShort(16.toShort())
        buf.put("data".toByteArray(Charsets.US_ASCII))
        buf.putInt(0)
        return buf.array()
    }
}
