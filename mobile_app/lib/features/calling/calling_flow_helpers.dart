import 'package:material_ui/material_ui.dart';

import '../../../core/models/calling_models.dart';
import '../../../core/network/api_client.dart';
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
  final idempotencyKey =
      'mob_${DateTime.now().millisecondsSinceEpoch}_${customerId.substring(0, customerId.length >= 6 ? 6 : customerId.length)}';

  final initiatedCall = await showDialog<BusinessCallItem>(
    context: context,
    barrierDismissible: false,
    builder: (_) => _ConfirmBusinessCallDialog(
      api: api,
      eligibility: verifiedEligibility,
      customerId: customerId,
      customerName: customerName,
      customerPhone: customerPhone,
      leadId: leadId,
      propertyUnitId: propertyUnitId,
      idempotencyKey: idempotencyKey,
    ),
  );

  if (initiatedCall == null || !context.mounted) return;
  final navigator = Navigator.of(context);
  final pushFuture = navigator.push<void>(
    MaterialPageRoute<void>(
      builder: (_) => CallProgressScreen(
        api: api,
        initialCall: initiatedCall,
        customerName: customerName,
        onRetryCall: () {
          navigator.pop();
          startVerifiedBusinessCallFlow(
            context,
            api: api,
            customerId: customerId,
            customerName: customerName,
            customerPhone: customerPhone,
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
  });

  final ApiClient api;
  final CallingEligibilityResult eligibility;
  final String customerId;
  final String customerName;
  final String customerPhone;
  final String? leadId;
  final String? propertyUnitId;
  final String idempotencyKey;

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
                title: 'Simulation Mode (MOCK)',
                message:
                    'Calls will use the development simulator and will NOT dial cellular phones.',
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
                      'Office IP Verified (${elig.matchedNetworkLabel ?? elig.verifiedClientIp ?? ''})',
                  tone: BadgeTone.success,
                ),
                AppBadge(
                  label: elig.isSimulationMode ? 'MOCK Simulator' : elig.providerName,
                  tone: elig.isSimulationMode ? BadgeTone.warning : BadgeTone.navy,
                ),
              ],
            ),
            const SizedBox(height: 12),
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
