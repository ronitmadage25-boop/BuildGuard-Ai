import 'package:material_ui/material_ui.dart';

import '../../../core/models/calling_models.dart';
import '../../../core/network/api_client.dart';
import '../../../core/services/native_call_recorder_service.dart';
import '../../../core/services/recording_upload_queue_service.dart';
import '../../../core/theme/app_colors.dart';
import '../../../shared/widgets/app_widgets.dart';
import 'presentation/call_progress_screen.dart';

Future<void> startVerifiedBusinessCallFlow(
  BuildContext context, {
  required ApiClient api,
  required String customerId,
  required String customerName,
  required String customerPhone,
  String? leadId,
  String? propertyUnitId,
  VoidCallback? onCallCreated,
}) async {
  CallingEligibilityResult? eligibility;
  showDialog<void>(
    context: context,
    barrierDismissible: false,
    builder: (_) => const AlertDialog(
      content: Row(
        children: [
          SizedBox(
            width: 22,
            height: 22,
            child: CircularProgressIndicator(strokeWidth: 2.5),
          ),
          SizedBox(width: 14),
          Expanded(child: Text('Verifying office network and call eligibility...')),
        ],
      ),
    ),
  );

  try {
    eligibility = await api.checkCallingEligibility(customerId: customerId);
  } on ApiException catch (err) {
    if (context.mounted) {
      Navigator.of(context, rootNavigator: true).pop();
      await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('Unable to Verify Eligibility'),
          content: Text(err.message),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(ctx).pop(),
              child: const Text('Close'),
            ),
          ],
        ),
      );
    }
    return;
  } catch (_) {
    if (context.mounted) {
      Navigator.of(context, rootNavigator: true).pop();
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Network error verifying business calling eligibility.'),
        ),
      );
    }
    return;
  }

  if (!context.mounted) return;
  Navigator.of(context, rootNavigator: true).pop();

  if (!eligibility.eligible) {
    await showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Business Calling Blocked'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              AppBanner(
                tone: BannerTone.error,
                title: eligibility!.networkAuthorized
                    ? 'Calling Precondition Failed'
                    : 'Unauthorized Office Network',
                message: eligibility.reasons.isNotEmpty
                    ? eligibility.reasons.join(' ')
                    : 'Calls cannot be initiated right now.',
              ),
              const SizedBox(height: 12),
              Text(
                'Verified Server IP: ${eligibility.verifiedClientIp ?? 'Unknown'}',
                style: const TextStyle(fontSize: 12, color: AppColors.secondaryText),
              ),
              const SizedBox(height: 6),
              Text(
                eligibility.networkScopeNote,
                style: const TextStyle(fontSize: 12, color: AppColors.secondaryText),
              ),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(),
            child: const Text('OK'),
          ),
        ],
      ),
    );
    return;
  }

  final verifiedEligibility = eligibility;
  RecordingUploadQueueService.instance.bindApiClient(api);

  // For Call Again from call history, resolve unmasked customer phone if needed.
  var dialPhone = customerPhone;
  if (verifiedEligibility.deviceSimRecordingMode &&
      (dialPhone.contains('*') || dialPhone.trim().isEmpty)) {
    try {
      final customerDetail = await api.getCustomer(customerId);
      dialPhone = customerDetail.primaryPhone;
    } catch (_) {
      // Keep original phone if lookup fails; readiness check will handle below.
    }
  }

  DeviceRecorderReadiness? deviceReadiness;
  if (verifiedEligibility.deviceSimRecordingMode) {
    deviceReadiness = await NativeCallRecorderService.instance
        .checkReadiness(attemptBind: true);
    if (!context.mounted) return;
    if (!deviceReadiness.ready) {
      await showDialog<void>(
        context: context,
        builder: (ctx) => StatefulBuilder(
          builder: (ctx, setDialogState) {
            final current = deviceReadiness!;
            return AlertDialog(
              title: const Text('Recorder Setup Required'),
              content: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  AppBanner(
                    tone: BannerTone.warning,
                    title: current.userMessage,
                    message:
                        'Business calls require approved call recording on this phone. Ask your administrator to enable or re-verify recording setup (including after any device restart) before calling.',
                  ),
                ],
              ),
              actions: [
                TextButton(
                  onPressed: () async {
                    final refreshed = await NativeCallRecorderService.instance
                        .requestPermissions();
                    deviceReadiness = refreshed;
                    if (refreshed.ready && ctx.mounted) {
                      Navigator.of(ctx).pop();
                    } else if (ctx.mounted) {
                      setDialogState(() {});
                    }
                  },
                  child: const Text('Check Permissions'),
                ),
                TextButton(
                  onPressed: () => Navigator.of(ctx).pop(),
                  child: const Text('Close'),
                ),
              ],
            );
          },
        ),
      );
      if (deviceReadiness?.ready != true || !context.mounted) {
        return;
      }
    }
  }

  final idempotencyKey =
      'mob_${DateTime.now().millisecondsSinceEpoch}_${customerId.substring(0, customerId.length >= 6 ? 6 : customerId.length)}';

  if (!context.mounted) return;
  final initiatedCall = await showDialog<BusinessCallItem>(
    context: context,
    barrierDismissible: false,
    builder: (_) => _ConfirmBusinessCallDialog(
      api: api,
      eligibility: verifiedEligibility,
      customerId: customerId,
      customerName: customerName,
      customerPhone: dialPhone,
      leadId: leadId,
      propertyUnitId: propertyUnitId,
      idempotencyKey: idempotencyKey,
      deviceReadiness: deviceReadiness,
    ),
  );

  if (initiatedCall == null || !context.mounted) return;

  if (initiatedCall.providerName == 'AUTHORIZED_DEVICE_SIM') {
    final dialRes =
        await NativeCallRecorderService.instance.armAndDialBusinessCall(
      businessCallId: initiatedCall.id,
      phoneNumber: dialPhone,
      customerLabel: customerName,
    );
    if (!dialRes.started) {
      try {
        await api.reportDeviceCallState(
          callId: initiatedCall.id,
          status: 'FAILED',
          failureReason: dialRes.message ?? dialRes.statusCode,
        );
      } catch (_) {
        // Best-effort failure status report
      }
      if (!context.mounted) return;
      await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('Recorder Setup Required'),
          content: Text(
            dialRes.message ??
                'Unable to prepare business call recording on this phone.',
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(ctx).pop(),
              child: const Text('OK'),
            ),
          ],
        ),
      );
      return;
    }
  }

  if (!context.mounted) return;
  final navigator = Navigator.of(context);
  final pushFuture = navigator.push<void>(
    MaterialPageRoute<void>(
      builder: (_) => CallProgressScreen(
        api: api,
        initialCall: initiatedCall,
        customerName: customerName,
        customerPhone: dialPhone,
        onRetryCall: () {
          navigator.pop();
          startVerifiedBusinessCallFlow(
            context,
            api: api,
            customerId: customerId,
            customerName: customerName,
            customerPhone: dialPhone,
            leadId: leadId,
            propertyUnitId: propertyUnitId,
            onCallCreated: onCallCreated,
          );
        },
      ),
    ),
  );
  onCallCreated?.call();
  await pushFuture;
}

class _ConfirmBusinessCallDialog extends StatefulWidget {
  const _ConfirmBusinessCallDialog({
    required this.api,
    required this.eligibility,
    required this.customerId,
    required this.customerName,
    required this.customerPhone,
    this.leadId,
    this.propertyUnitId,
    required this.idempotencyKey,
    this.deviceReadiness,
  });

  final ApiClient api;
  final CallingEligibilityResult eligibility;
  final String customerId;
  final String customerName;
  final String customerPhone;
  final String? leadId;
  final String? propertyUnitId;
  final String idempotencyKey;
  final DeviceRecorderReadiness? deviceReadiness;

  @override
  State<_ConfirmBusinessCallDialog> createState() =>
      _ConfirmBusinessCallDialogState();
}

class _ConfirmBusinessCallDialogState
    extends State<_ConfirmBusinessCallDialog> {
  bool _noticeAcknowledged = false;
  bool _submitting = false;
  String? _error;

  Future<void> _initiate() async {
    if (_submitting) return;
    if (widget.eligibility.recordingNoticeRequired && !_noticeAcknowledged) {
      setState(
        () => _error = 'Please acknowledge the recording disclosure notice.',
      );
      return;
    }

    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      final result = await widget.api.initiateBusinessCall(
        customerId: widget.customerId,
        leadId: widget.leadId,
        propertyUnitId: widget.propertyUnitId,
        idempotencyKey: widget.idempotencyKey,
        recordingNoticeAcknowledged:
            !widget.eligibility.recordingNoticeRequired || _noticeAcknowledged,
        recorderReady: widget.eligibility.deviceSimRecordingMode
            ? (widget.deviceReadiness?.ready ?? false)
            : null,
        deviceRecorderStatus: widget.eligibility.deviceSimRecordingMode
            ? (widget.deviceReadiness?.statusCode ?? 'RECORDER_SETUP_REQUIRED')
            : null,
      );
      if (mounted) {
        Navigator.of(context).pop(result);
      }
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } catch (_) {
      if (mounted) {
        setState(() => _error = 'Failed to initiate business call.');
      }
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final elig = widget.eligibility;
    return AlertDialog(
      title: const Text('Confirm Business Call'),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (elig.isSimulationMode) ...[
              const AppBanner(
                tone: BannerTone.warning,
                title: 'Test Simulation Mode',
                message:
                    'Calls will run in safe simulation mode and will NOT dial cellular phones.',
              ),
              const SizedBox(height: 10),
            ],
            Text(
              widget.customerName,
              style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
            ),
            Text(
              widget.customerPhone,
              style: const TextStyle(fontSize: 13, color: AppColors.secondaryText),
            ),
            const SizedBox(height: 8),
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [
                AppBadge(
                  label:
                      'Office Network Verified (${elig.matchedNetworkLabel ?? elig.verifiedClientIp ?? ''})',
                  tone: BadgeTone.success,
                ),
                AppBadge(
                  label: elig.isSimulationMode
                      ? 'Test Simulation'
                      : (elig.deviceSimRecordingMode
                          ? 'Business SIM Call'
                          : 'Cloud Telephony'),
                  tone: elig.isSimulationMode ? BadgeTone.warning : BadgeTone.navy,
                ),
                if (elig.deviceSimRecordingMode)
                  const AppBadge(
                    label: 'Ready to Call',
                    tone: BadgeTone.success,
                  ),
              ],
            ),
            const SizedBox(height: 12),
            if (elig.deviceSimRecordingMode)
              const AppBanner(
                tone: BannerTone.info,
                title: 'Authorized Business SIM Call',
                message:
                    'Your phone dialer will place a normal SIM call directly to the customer. Only this business call is recorded and submitted securely after hang-up.',
              )
            else
              const AppBanner(
                tone: BannerTone.info,
                title: 'How Click-to-Call Connects',
                message:
                    'Your registered mobile phone will receive an incoming call FIRST. After you pick up, the system will dial and bridge the customer.',
              ),
            if (elig.recordingNoticeRequired) ...[
              const SizedBox(height: 12),
              Container(
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: AppColors.background,
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: AppColors.border),
                ),
                child: Material(
                  type: MaterialType.transparency,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        elig.recordingNoticeText,
                        style: const TextStyle(
                          fontSize: 12,
                          fontStyle: FontStyle.italic,
                          color: AppColors.primaryText,
                        ),
                      ),
                      const SizedBox(height: 6),
                      CheckboxListTile(
                        contentPadding: EdgeInsets.zero,
                        dense: true,
                        controlAffinity: ListTileControlAffinity.leading,
                        value: _noticeAcknowledged,
                        onChanged: _submitting
                            ? null
                            : (val) => setState(
                                  () => _noticeAcknowledged = val ?? false,
                                ),
                        title: const Text(
                          'I acknowledge the business call recording notice.',
                          style: TextStyle(
                            fontSize: 12.5,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ],
            if (_error != null) ...[
              const SizedBox(height: 10),
              AppBanner(tone: BannerTone.error, message: _error!),
            ],
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: _submitting ? null : () => Navigator.of(context).pop(null),
          child: const Text('Cancel'),
        ),
        ElevatedButton.icon(
          onPressed: _submitting ? null : _initiate,
          icon: _submitting
              ? const SizedBox(
                  width: 16,
                  height: 16,
                  child: CircularProgressIndicator(
                    strokeWidth: 2,
                    color: AppColors.white,
                  ),
                )
              : const Icon(Icons.phone_in_talk, size: 18),
          label: Text(_submitting ? 'Starting...' : 'Call Customer'),
        ),
      ],
    );
  }
}
