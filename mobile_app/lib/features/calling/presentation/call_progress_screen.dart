import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../../../core/models/calling_models.dart';
import '../../../core/network/api_client.dart';
import '../../../core/services/native_call_recorder_service.dart';
import '../../../core/services/recording_upload_queue_service.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/utils/formatters.dart';
import '../../../shared/widgets/app_widgets.dart';

class CallProgressScreen extends StatefulWidget {
  const CallProgressScreen({
    super.key,
    required this.api,
    required this.initialCall,
    required this.customerName,
    this.customerPhone,
    this.onRetryCall,
  });

  final ApiClient api;
  final BusinessCallItem initialCall;
  final String customerName;
  final String? customerPhone;
  final VoidCallback? onRetryCall;

  @override
  State<CallProgressScreen> createState() => _CallProgressScreenState();
}

class _CallProgressScreenState extends State<CallProgressScreen>
    with WidgetsBindingObserver {
  late BusinessCallItem _call;
  Timer? _pollTimer;
  StreamSubscription<DeviceCallLifecycleEvent>? _deviceCallSub;
  StreamSubscription<CapturedRecordingEvent>? _capturedSub;
  StreamSubscription<CaptureFailedEvent>? _failedSub;
  bool _refreshing = false;
  bool _syncing = false;
  bool _deviceRecordingActive = false;
  String? _error;

  bool get _isDeviceSim => _call.providerName == 'AUTHORIZED_DEVICE_SIM';

  @override
  void initState() {
    super.initState();
    _call = widget.initialCall;
    WidgetsBinding.instance.addObserver(this);
    _startPollingIfActive();
    if (_isDeviceSim) {
      RecordingUploadQueueService.instance.bindApiClient(widget.api);
      _listenNativeRecorderStreams();
    }
  }

  @override
  void dispose() {
    _pollTimer?.cancel();
    _deviceCallSub?.cancel();
    _capturedSub?.cancel();
    _failedSub?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  void _listenNativeRecorderStreams() {
    final svc = NativeCallRecorderService.instance;
    _deviceCallSub = svc.callStateStream.listen((ev) async {
      if (ev.businessCallId != _call.id) return;
      if (mounted) {
        setState(() => _deviceRecordingActive = ev.recordingActive);
      }
      try {
        final updated = await widget.api.reportDeviceCallState(
          callId: _call.id,
          status: ev.status,
        );
        if (mounted) {
          setState(() => _call = updated);
        }
      } catch (_) {
        // Non-fatal; periodic refresh / end-state will reconcile
      }
    });

    _capturedSub = svc.capturedStream.listen((ev) async {
      if (ev.businessCallId != _call.id) return;
      if (mounted) {
        setState(() => _deviceRecordingActive = false);
      }
      try {
        final updated = await widget.api.reportDeviceCallState(
          callId: _call.id,
          status: ev.callEndedStatus == 'CANCELED' ? 'CANCELED' : 'COMPLETED',
          durationSeconds: ev.durationSeconds,
        );
        if (mounted) {
          setState(() => _call = updated);
        }
      } catch (_) {
        // Proceed directly to queued upload
      }
      await RecordingUploadQueueService.instance.enqueueAndUpload(
        api: widget.api,
        event: ev,
        customerName: widget.customerName,
      );
      if (mounted) {
        await _refreshCall(silent: true);
      }
    });

    _failedSub = svc.failedStream.listen((ev) async {
      if (ev.businessCallId != _call.id) return;
      if (mounted) {
        setState(() {
          _deviceRecordingActive = false;
          _error = ev.message;
        });
      }
      try {
        final status = ev.callEndedStatus == 'CANCELED' ? 'CANCELED' : 'FAILED';
        final updated = await widget.api.reportDeviceCallState(
          callId: _call.id,
          status: status,
          durationSeconds: ev.durationSeconds > 0 ? ev.durationSeconds : null,
          failureReason: ev.message,
        );
        if (mounted) {
          setState(() => _call = updated);
        }
      } catch (_) {
        // Ignore report error when offline
      }
    });
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed && !_call.isTerminal) {
      _refreshCall();
    }
  }

  void _startPollingIfActive() {
    _pollTimer?.cancel();
    if (_call.isTerminal) return;
    _pollTimer = Timer.periodic(const Duration(seconds: 3), (_) {
      if (mounted && !_call.isTerminal && !_refreshing) {
        _refreshCall(silent: true);
      }
    });
  }

  Future<void> _refreshCall({bool silent = false}) async {
    if (!silent) {
      setState(() {
        _refreshing = true;
        _error = null;
      });
    }
    try {
      final latest = await widget.api.getBusinessCall(_call.id);
      if (!mounted) return;
      setState(() => _call = latest);
      if (_call.isTerminal) {
        _pollTimer?.cancel();
      }
    } on ApiException catch (err) {
      if (mounted && !silent) setState(() => _error = err.message);
    } catch (_) {
      if (mounted && !silent) {
        setState(() => _error = 'Unable to refresh live call status.');
      }
    } finally {
      if (mounted && !silent) setState(() => _refreshing = false);
    }
  }

  Future<void> _syncFromProvider() async {
    setState(() {
      _syncing = true;
      _error = null;
    });
    try {
      final synced = await widget.api.syncBusinessCall(_call.id);
      if (!mounted) return;
      setState(() => _call = synced);
      if (_call.isTerminal) {
        _pollTimer?.cancel();
      }
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } catch (_) {
      if (mounted) {
        setState(() => _error = 'Could not sync call status with provider.');
      }
    } finally {
      if (mounted) setState(() => _syncing = false);
    }
  }

  int _activeStepIndex(String status) {
    return switch (status) {
      'INITIATED' => 0,
      'QUEUED' || 'RINGING' => 1,
      'SALESPERSON_ANSWERED' => 2,
      'IN_PROGRESS' => 3,
      'COMPLETED' || 'BUSY' || 'NO_ANSWER' || 'FAILED' || 'CANCELED' => 4,
      _ => 0,
    };
  }

  BadgeTone _statusTone(String status) {
    return switch (status) {
      'COMPLETED' => BadgeTone.success,
      'IN_PROGRESS' || 'INITIATED' || 'QUEUED' || 'SALESPERSON_ANSWERED' =>
        BadgeTone.primary,
      'RINGING' || 'BUSY' || 'NO_ANSWER' => BadgeTone.warning,
      'FAILED' => BadgeTone.error,
      _ => BadgeTone.neutral,
    };
  }

  @override
  Widget build(BuildContext context) {
    final stepIdx = _activeStepIndex(_call.status);
    final terminalLabel = _call.isTerminal
        ? formatCallProgressLabel(_call.status)
        : 'Call completion';

    final steps = _isDeviceSim
        ? [
            ('Ready to Call', 'Verified office network & authorized recorder'),
            ('Dialing Customer', 'Phone dialer opens your SIM line'),
            ('Connecting Customer', 'SIM call connecting to customer'),
            ('Recording in Progress', 'Capturing authorized business conversation'),
            (terminalLabel, 'Uploading recording for AI review'),
          ]
        : [
            ('Initiating call', 'Submitting Click-to-Call request to backend'),
            ('Waiting for salesperson pickup', 'Provider dials your registered phone first'),
            ('Connecting customer', 'Bridging customer mobile after pickup'),
            ('Connected', 'Cellular PSTN conversation active'),
            (terminalLabel, 'Final status and recording synchronization'),
          ];

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(title: const Text('Business Call Progress')),
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: () => _refreshCall(),
          child: ListView(
            padding: const EdgeInsets.all(16),
            children: [
              if (_call.isSimulated) ...[
                AppBanner(
                  tone: BannerTone.warning,
                  title: 'Test Simulation Mode',
                  message: _call.simulationDisclaimer ??
                      'Simulated test call only — no cellular call was placed.',
                ),
                const SizedBox(height: 12),
              ],
              if (_isDeviceSim && _deviceRecordingActive) ...[
                const AppBanner(
                  tone: BannerTone.warning,
                  title: 'Recording in Progress',
                  message:
                      'BuildGuard AI is actively recording this authorized business conversation.',
                ),
                const SizedBox(height: 12),
              ],
              if (_isDeviceSim)
                ValueListenableBuilder<Map<String, PendingRecordingUpload>>(
                  valueListenable:
                      RecordingUploadQueueService.instance.itemsNotifier,
                  builder: (context, queueMap, _) {
                    final item = queueMap[_call.id];
                    if (item == null) {
                      return const SizedBox.shrink();
                    }
                    final tone = switch (item.stage) {
                      RecordingUploadStage.submitted => BannerTone.success,
                      RecordingUploadStage.failed => BannerTone.error,
                      _ => BannerTone.info,
                    };
                    return Padding(
                      padding: const EdgeInsets.only(bottom: 12),
                      child: AppBanner(
                        tone: tone,
                        title: item.userStatusLabel,
                        message: switch (item.stage) {
                          RecordingUploadStage.pending =>
                            'Call ended. Recording is queued safely and will upload automatically.',
                          RecordingUploadStage.uploading =>
                            'Uploading verified business call recording securely...',
                          RecordingUploadStage.submitted =>
                            'Recording submitted safely for administrator & AI review.',
                          RecordingUploadStage.failed =>
                            item.lastError ??
                                'Upload paused due to network issue. Tap Retry below.',
                        },
                        action: item.stage == RecordingUploadStage.failed ||
                                item.stage == RecordingUploadStage.pending
                            ? TextButton(
                                onPressed: () => RecordingUploadQueueService
                                    .instance
                                    .uploadCall(
                                  api: widget.api,
                                  businessCallId: _call.id,
                                ),
                                child: const Text('Retry Upload'),
                              )
                            : null,
                      ),
                    );
                  },
                ),
              if (_error != null) ...[
                AppBanner(tone: BannerTone.error, message: _error!),
                const SizedBox(height: 12),
              ],
              Container(
                padding: const EdgeInsets.all(20),
                decoration: BoxDecoration(
                  gradient: AppColors.navyHeaderGradient,
                  borderRadius: BorderRadius.circular(AppRadius.lg),
                  boxShadow: AppColors.elevatedShadows,
                ),
                child: Column(
                  children: [
                    Wrap(
                      spacing: 8,
                      runSpacing: 6,
                      alignment: WrapAlignment.center,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        AppBadge(
                          label: formatCallProgressLabel(_call.status),
                          tone: _statusTone(_call.status),
                        ),
                        if (_call.isSimulated)
                          const AppBadge(
                            label: 'TEST SIMULATION',
                            tone: BadgeTone.warning,
                          )
                        else
                          AppBadge(
                            label: formatCallingProviderLabel(_call.providerName),
                            tone: BadgeTone.primary,
                          ),
                      ],
                    ),
                    const SizedBox(height: 18),
                    Container(
                      padding: const EdgeInsets.all(6),
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        border: Border.all(
                          color: _call.isTerminal
                              ? AppColors.success.withValues(alpha: 0.45)
                              : AppColors.brightBlue.withValues(alpha: 0.55),
                          width: 2,
                        ),
                      ),
                      child: MonogramAvatar(
                        name: widget.customerName,
                        size: 64,
                        backgroundColor: const Color(0xFF1E3A8A),
                        foregroundColor: AppColors.white,
                      ),
                    ),
                    const SizedBox(height: 12),
                    Text(
                      widget.customerName,
                      textAlign: TextAlign.center,
                      style: const TextStyle(
                        fontSize: 21,
                        fontWeight: FontWeight.w800,
                        color: AppColors.white,
                        letterSpacing: -0.3,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      'Customer: ${_call.toNumberMasked} · Your line: ${_call.fromNumberMasked}',
                      textAlign: TextAlign.center,
                      style: const TextStyle(
                        fontSize: 12.5,
                        color: Color(0xFFCBD5E1),
                      ),
                    ),
                    if (_call.callerIdNumber != null) ...[
                      const SizedBox(height: 2),
                      Text(
                        'Business Caller ID: ${_call.callerIdNumber}',
                        style: const TextStyle(
                          fontSize: 11.5,
                          color: Color(0xFF93C5FD),
                        ),
                      ),
                    ],
                    const SizedBox(height: 14),
                    // Decorative visual pulse bar indicator (simulation/backend state only)
                    Row(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: List.generate(14, (i) {
                        final h = _call.isTerminal
                            ? 6.0
                            : (10.0 + ((i * 7) % 16));
                        return Container(
                          width: 3,
                          height: h,
                          margin: const EdgeInsets.symmetric(horizontal: 2),
                          decoration: BoxDecoration(
                            color: _call.isTerminal
                                ? const Color(0xFF475569)
                                : AppColors.brightBlue,
                            borderRadius: BorderRadius.circular(999),
                          ),
                        );
                      }),
                    ),
                    const SizedBox(height: 14),
                    Row(
                      children: [
                        Expanded(
                          child: _metricPill(
                            'Talk Duration',
                            formatDurationSeconds(
                              _call.conversationDurationSeconds ??
                                  _call.durationSeconds,
                            ),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: _metricPill(
                            'Recording',
                            formatStatusLabel(_call.recordingStatus),
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 12),
              if (_call.failureReason != null) ...[
                AppBanner(
                  tone: BannerTone.error,
                  title: 'Call Failed',
                  message: _call.failureReason!,
                ),
                const SizedBox(height: 12),
              ],
              if (_call.isSimulated) ...[
                AppBanner(
                  tone: BannerTone.info,
                  title: 'Native Cellular Call Handling',
                  message:
                      'Answer the incoming bridged cellular call on your phone. Audio, mute, speaker, and hang-up controls remain in your native Phone application while this screen tracks backend status.',
                ),
              ] else if (_isDeviceSim) ...[
                AppBanner(
                  tone: BannerTone.info,
                  title: 'Authorized Business SIM Call',
                  message:
                      'Speak normally on your SIM phone call. Audio is captured during this call only, indicated in your status bar, and uploaded automatically when the call ends.',
                ),
              ] else ...[
                const AppBanner(
                  tone: BannerTone.info,
                  title: 'Native Cellular Call Handling',
                  message:
                      'Answer the incoming bridged cellular call on your phone. Audio, mute, speaker, and hang-up controls remain in your native Phone application while this screen tracks backend status.',
                ),
              ],
              const SizedBox(height: 14),
              AppCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      'Call Lifecycle States',
                      style: TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.w700,
                        color: AppColors.primaryText,
                      ),
                    ),
                    const SizedBox(height: 12),
                    ...List.generate(steps.length, (idx) {
                      final done =
                          idx < stepIdx || (idx == stepIdx && _call.isTerminal);
                      final current = idx == stepIdx && !_call.isTerminal;
                      final item = steps[idx];
                      return Padding(
                        padding: EdgeInsets.only(
                          bottom: idx == steps.length - 1 ? 0 : 12,
                        ),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Container(
                              width: 24,
                              height: 24,
                              decoration: BoxDecoration(
                                shape: BoxShape.circle,
                                color: done
                                    ? AppColors.softSuccess
                                    : current
                                        ? AppColors.softBlue
                                        : AppColors.background,
                                border: Border.all(
                                  color: done
                                      ? AppColors.success
                                      : current
                                          ? AppColors.primaryBlue
                                          : AppColors.border,
                                ),
                              ),
                              child: Icon(
                                done
                                    ? Icons.check
                                    : current
                                        ? Icons.phone_forwarded
                                        : Icons.circle_outlined,
                                size: 14,
                                color: done
                                    ? AppColors.success
                                    : current
                                        ? AppColors.primaryBlue
                                        : AppColors.secondaryText,
                              ),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    item.$1,
                                    style: TextStyle(
                                      fontSize: 13.5,
                                      fontWeight: (current || done)
                                          ? FontWeight.w700
                                          : FontWeight.w500,
                                      color: (current || done)
                                          ? AppColors.primaryText
                                          : AppColors.secondaryText,
                                    ),
                                  ),
                                  Text(
                                    item.$2,
                                    style: const TextStyle(
                                      fontSize: 11.5,
                                      color: AppColors.secondaryText,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ],
                        ),
                      );
                    }),
                  ],
                ),
              ),
              const SizedBox(height: 12),
              AppCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      'Timestamps & Verification',
                      style: TextStyle(
                        fontSize: 14.5,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    const SizedBox(height: 8),
                    _kv('Initiated', formatDateTime(_call.initiatedAt)),
                    if (_call.answeredAt != null)
                      _kv('Answered', formatDateTime(_call.answeredAt)),
                    if (_call.endedAt != null)
                      _kv('Ended', formatDateTime(_call.endedAt)),
                    _kv(
                      'Office IP',
                      '${_call.verifiedClientIp ?? '—'} (${_call.networkVerificationStatus})',
                    ),
                    _kv(
                      'Notice Status',
                      formatStatusLabel(_call.consentNoticeStatus),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 14),
              Row(
                children: [
                  Expanded(
                    child: OutlinedButton.icon(
                      onPressed: _refreshing ? null : () => _refreshCall(),
                      icon: const Icon(Icons.refresh, size: 18),
                      label: Text(_refreshing ? 'Refreshing...' : 'Refresh'),
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: _isDeviceSim && !_call.isTerminal
                        ? OutlinedButton.icon(
                            onPressed: () async {
                              await NativeCallRecorderService.instance
                                  .cancelArmedSession(
                                businessCallId: _call.id,
                              );
                            },
                            icon: const Icon(Icons.close, size: 18),
                            label: const Text('Cancel Capture'),
                          )
                        : ElevatedButton.icon(
                            onPressed: _syncing ? null : _syncFromProvider,
                            icon: const Icon(Icons.sync, size: 18),
                            label: Text(
                              _call.isSimulated && !_call.isTerminal
                                  ? (_syncing ? 'Completing...' : 'Complete Test Call')
                                  : (_syncing ? 'Syncing...' : 'Sync Status'),
                            ),
                          ),
                  ),
                ],
              ),
              if (_call.isTerminal &&
                  (_call.status == 'FAILED' ||
                      _call.status == 'NO_ANSWER' ||
                      _call.status == 'BUSY') &&
                  widget.onRetryCall != null) ...[
                const SizedBox(height: 10),
                OutlinedButton.icon(
                  onPressed: widget.onRetryCall,
                  icon: const Icon(Icons.phone_outlined, size: 18),
                  label: const Text('Retry Call with Fresh Eligibility'),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }

  Widget _metricPill(String label, String value) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      decoration: BoxDecoration(
        color: const Color(0xFF1E293B),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: const Color(0xFF334155)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            label,
            style: const TextStyle(fontSize: 11, color: Color(0xFF94A3B8)),
          ),
          const SizedBox(height: 2),
          Text(
            value,
            style: const TextStyle(
              fontSize: 15,
              fontWeight: FontWeight.w700,
              color: AppColors.white,
            ),
          ),
        ],
      ),
    );
  }

  Widget _kv(String label, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 110,
            child: Text(
              label,
              style: const TextStyle(
                fontSize: 12,
                color: AppColors.secondaryText,
              ),
            ),
          ),
          Expanded(
            child: Text(
              value,
              style: const TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w500,
                color: AppColors.primaryText,
              ),
            ),
          ),
        ],
      ),
    );
  }
}
