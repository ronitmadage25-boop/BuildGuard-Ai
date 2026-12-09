package com.buildguardai.mobile_app.recording;

import android.os.ParcelFileDescriptor;

/**
 * Clean-room AIDL interface for BuildGuard AI authorized Shizuku UserService.
 * Runs in a separate privileged shell process (UID 2000) only during an
 * explicitly armed business call session. Audio bytes stream straight into an
 * app-owned private ParcelFileDescriptor so files never touch public storage.
 */
interface IRecorderShellService {
    int getUid() = 1;
    boolean hasAppOpsRecordAudio() = 2;
    String startCallCapture(in ParcelFileDescriptor outputFd, String businessCallId, int sampleRate, int channels) = 3;
    long stopCallCapture() = 4;
    boolean isCapturing() = 5;
    String getActiveCallId() = 6;
    String getLastError() = 7;

    // Shizuku reserved transaction ID invoked when unbinding with remove=true.
    void destroy() = 16777114;
}
