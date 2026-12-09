# BuildGuard AI — Native Authorized Business SIM Call Recording (Step 1)

## 1. Architecture Summary & Open-Source Licensing

BuildGuard AI implements native, authorized business SIM call recording using an original clean-room Kotlin + AIDL implementation paired with Shizuku's MIT-licensed client libraries.

### License Boundaries
- **Shizuku Client & Provider Libraries** (`dev.rikka.shizuku:api:13.1.5`, `dev.rikka.shizuku:provider:13.1.5` from `RikkaApps/Shizuku-API`): **MIT License**.
- **Shizuku Manager App** (`moe.shizuku.privileged.api`, installed separately by IT/Admin from `RikkaApps/Shizuku`): **Apache License 2.0**.
- **BuildGuard AI Native Recorder** (`IRecorderShellService.aidl`, `RecorderShellService.kt`, `BusinessCallRecordingService.kt`, `ShizukuRecorderCoordinator.kt`): **Original proprietary clean-room Kotlin/AIDL** owned by BuildGuard AI.
- **Strict GPL Separation**: Zero code was copied from `kitsumed/ShizuCallRecorder` (GPL-3.0). Notice/attribution for Shizuku MIT/Apache-2.0 components should be included in release distribution notices.

### How Single-Call Scoped Recording Works
1. Administrator enables `AUTHORIZED_DEVICE_SIM` in **Calling Settings** and adds office Wi-Fi CIDR(s).
2. Before dialing a customer, Flutter verifies:
   - Server-side **Office Network Wi-Fi** and customer `contact_consent`.
   - On-device **Recorder Readiness** (`RECORD_AUDIO`, `READ_PHONE_STATE`, `CALL_PHONE`, Shizuku active, and `IRecorderShellService` bound). If unready (for example after a device restart), BuildGuard AI **fails closed** with `Recorder Setup Required` (`HTTP 400` on backend and blocked dialog in mobile app).
3. Salesperson confirms the business call recording notice. Backend creates a `BusinessCall` (`provider_name = AUTHORIZED_DEVICE_SIM`).
4. `ShizukuRecorderCoordinator` arms strictly for that single `businessCallId` (45-second dial timeout), starts the visible `BusinessCallRecordingService` foreground notification (`Recording Authorized Business Call`), registers a scoped `TelephonyCallback`/`PhoneStateListener`, and dials via `Intent.ACTION_CALL`.
5. When cellular state enters `OFFHOOK`, `RecorderShellService` (UID `2000` shell process) opens `AudioRecord(MediaRecorder.AudioSource.VOICE_CALL, 16000Hz, PCM_16BIT)` and streams PCM audio directly through an app-owned `ParcelFileDescriptor` into private `files/pending_business_calls/<businessCallId>.wav` storage (zero exposure to public `/sdcard/` or media scanner).
6. When cellular state returns to `IDLE`, capture stops immediately, the telephony listener unregisters, WAV header sizes & `SHA-256` checksum are finalized, `RecordingUploadQueueService` persists and uploads the WAV file to `POST /api/v1/calling/calls/{call_id}/device-recording`, deletes the local file after verified backend storage, and automatically starts the **Phase 6.5 8-stage AI pipeline**.

---

## 2. Administrator Provisioning Guide (OPPO A53 — ColorOS / Android 12)

Perform this one-time setup on each company-managed Android salesperson phone:

1. **Install Required Applications**
   - Install the updated **BuildGuard AI** APK.
   - Install the official **Shizuku** app (`moe.shizuku.privileged.api`) from official `RikkaApps/Shizuku` GitHub releases.
2. **Enable ColorOS & Developer Options (OPPO A53 Required)**
   - Go to **Settings -> About Device -> Version** and tap **Build Number** 7 times.
   - Go to **Settings -> System Settings -> Developer Options**:
     - Enable **USB Debugging** (and **Wireless Debugging** if re-starting away from a PC).
     - Enable **Disable Permission Monitoring** (mandatory on OPPO/ColorOS so UID 2000 Shizuku `CAPTURE_AUDIO_OUTPUT` works without ColorOS blocks).
3. **Battery & Background Protection (OPPO A53 ColorOS)**
   - **Settings -> Apps -> App Management -> BuildGuard AI -> Battery Usage**: enable **Allow foreground activity** and **Allow background activity**, and disable **Auto-optimize / App Quick Freeze**.
   - Repeat for **Shizuku**.
   - **Permissions**: Ensure notifications are allowed for BuildGuard AI so the `Recording Authorized Business Call` status indicator remains visible.
4. **Start Shizuku Service**
   - Connect via USB ADB (or pair via Wireless Debugging inside Shizuku app):
     ```powershell
     adb shell sh /sdcard/Android/data/moe.shizuku.privileged.api/start.sh
     ```
   - Confirm Shizuku shows **"Shizuku is running"**.
5. **Authorize BuildGuard AI Inside Admin Settings**
   - Open **BuildGuard AI**, log in as **Administrator**, navigate to **Calls -> Settings & Networks -> Admin Device Recorder Diagnostics**.
   - Tap **Grant / Re-check**, allow Android Phone, Microphone, Call, and Notification permissions, then tap **Allow all the time** in the Shizuku authorization prompt.
   - Confirm diagnostics badge shows **`READY`** (`Shell Service Bound (UID 2000)`).
   - Set **Provider Mode** to `AUTHORIZED_DEVICE_SIM`, **Recording Notice Mode** to `DEVICE_IN_CALL_DISCLOSURE` or `IN_APP_ONLY`, and tap **Save Calling Settings**.
   - Verify the phone's office Wi-Fi public IP/CIDR is added under **Office Networks**.

### Reboot Recovery Procedure
Because Android resets non-root ADB shell (`UID 2000`) processes on device reboot:
- After any phone restart, BuildGuard AI automatically detects Shizuku is stopped and blocks business calls with **`Recorder Setup Required`**.
- Open **Shizuku** -> start via **Wireless Debugging** (or PC ADB) -> return to BuildGuard AI to resume calling (`Ready to Call`).

---

## 3. Compatibility, Security & Licensing Limitations

- **OEM `VOICE_CALL` Enforcement**: Unrooted stock Android requires `CAPTURE_AUDIO_OUTPUT` (privileged UID 2000 via Shizuku `UserService`). Emulators and non-Shizuku devices will fail closed with `Recorder Setup Required`. Certain OEM firmware updates or carrier VoWiFi codecs may restrict uplink/downlink mixing; verify per phone model before field rollout.
- **No Personal Call Recording**: BuildGuard AI only listens to call state inside an armed single-call window initiated from a verified CRM customer record. Personal outgoing or incoming calls placed outside BuildGuard AI are never intercepted or stored.
- **Salesperson Access Isolation**: Salespersons only hold scoped rights to upload recordings for their own active `BusinessCall` (`employee_id == user_id`). Salespersons receive HTTP `403` on playback, recording download, AI recording library, transcripts, and AI findings.
- **APK Size / ABI**: Standard debug & split APKs support `armeabi-v7a` and `arm64-v8a` (OPPO A53 uses `arm64-v8a`).

---

## 4. Remaining Physical-Device Verification Checklist (OPPO A53 — Android 12)

> [!IMPORTANT]
> Emulator tests, unit tests, and Android Gradle builds confirm compilation, permission UI, fail-closed gating, API contracts, upload queue recovery, and Phase 6.5 AI ingestion. Real cellular audio capture **cannot** be claimed until the following physical OPPO A53 tests are completed on live SIM telephony:

- [ ] **Two-Way Cellular Audio Clarity**: Place a real SIM call to an external test mobile (PSTN/VoLTE). Verify in Admin Web playback & Whisper/Pyannote transcript that both salesperson microphone AND customer downlink voice are clear and audible without echo/clipping.
- [ ] **Personal Call Isolation**: After closing or backgrounding BuildGuard AI, place a normal phone call directly from the Android Phone app and receive an incoming personal call. Verify ZERO persistent notification appears and ZERO `.wav` file is written inside app private storage.
- [ ] **Device Reboot Recovery**: Reboot the OPPO A53. Launch BuildGuard AI before restarting Shizuku and verify `Call Customer` is blocked with `Recorder Setup Required`. Restart Shizuku via Wireless Debugging, tap `Check Setup`, verify transition back to `Ready to Call`, and complete a test call.
- [ ] **Bluetooth / Wired Headset Call**: Connect a Bluetooth earpiece/headset during an authorized `AUTHORIZED_DEVICE_SIM` call and verify whether both sides remain audible in the uploaded WAV recording.
- [ ] **Call Waiting / Incoming Interruption**: Trigger an incoming second call or brief GSM network drop mid-call and confirm `RecorderShellService` stops cleanly without leaving stuck foreground notifications or corrupted WAV headers.
- [ ] **Offline -> Wi-Fi Reconnect Queue**: Turn off Wi-Fi + mobile data before hanging up, verify status displays `Upload Failed — Retry` / `Upload Pending`, reconnect to Wi-Fi, verify automatic retry reaches `Recording Submitted`, local temp WAV is removed, and Phase 6.5 AI pipeline completes end-to-end.
- [ ] **Cancel Before Answer**: Initiate a business call in BuildGuard AI and cancel/hang up before recipient answers; verify `BusinessCall` closes cleanly without uploading empty noise or breaking subsequent calls.
