import 'package:material_ui/material_ui.dart';

import '../../../core/models/auth_models.dart';
import '../../../core/models/calling_models.dart';
import '../../../core/models/crm_models.dart';
import '../../../core/network/api_client.dart';
import '../../../core/services/native_call_recorder_service.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/utils/formatters.dart';
import '../../../shared/widgets/app_widgets.dart';
import '../../admin/presentation/admin_ai_recording_detail_screen.dart';
import 'admin_audio_player_card.dart';

class AdminCallsDashboardScreen extends StatefulWidget {
  const AdminCallsDashboardScreen({
    super.key,
    required this.api,
    this.audioEngineFactory,
  });

  final ApiClient api;
  final CallingAudioEngine Function()? audioEngineFactory;

  @override
  State<AdminCallsDashboardScreen> createState() =>
      _AdminCallsDashboardScreenState();
}

class _AdminCallsDashboardScreenState extends State<AdminCallsDashboardScreen> {
  CallingSummaryResponse? _summary;
  TelephonyConfigItem? _config;
  List<EmployeeItem> _employees = const [];
  List<BusinessCallItem> _calls = const [];

  String _search = '';
  String? _employeeId;
  String _statusFilter = 'ALL';
  String _recordingFilter = 'ALL';
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    final statusParam = _statusFilter == 'ALL' ? null : _statusFilter;
    final recParam = _recordingFilter == 'ALL' ? null : _recordingFilter;
    final q = _search.trim().isNotEmpty ? _search.trim() : null;
    try {
      final results = await Future.wait([
        widget.api.getCallingSummary(
          employeeId: _employeeId,
          status: statusParam,
          recordingStatus: recParam,
          search: q,
        ),
        widget.api.listCompanyBusinessCalls(
          employeeId: _employeeId,
          status: statusParam,
          recordingStatus: recParam,
          search: q,
          pageSize: 50,
        ),
        widget.api.getTelephonyConfig(),
        widget.api.listEmployees(),
      ]);
      if (!mounted) return;
      setState(() {
        _summary = results[0] as CallingSummaryResponse;
        _calls = (results[1] as PaginatedList<BusinessCallItem>).items;
        _config = results[2] as TelephonyConfigItem;
        _employees = results[3] as List<EmployeeItem>;
      });
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } catch (_) {
      if (mounted) {
        setState(() => _error = 'Unable to load Calls & Recordings dashboard.');
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _openCallDetail(BusinessCallItem item) async {
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (_) => _AdminCallDetailSheet(
        api: widget.api,
        callId: item.id,
        onUpdated: _load,
        audioEngineFactory: widget.audioEngineFactory,
      ),
    );
  }

  Future<void> _retryRowRecording(String callId) async {
    try {
      await widget.api.retryRecordingDownload(callId);
      await _load();
    } on ApiException catch (err) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(err.message)));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = _summary;
    final cfg = _config;

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (cfg != null && cfg.isSimulationMode) ...[
            const AppBanner(
              tone: BannerTone.warning,
              title: 'Test Simulation Mode',
              message:
                  'Simulated test calls & sample audio are labeled explicitly and separated from live customer call metrics.',
            ),
            const SizedBox(height: 12),
          ],
          if (_error != null) ...[
            AppBanner(
              tone: BannerTone.error,
              message: _error!,
              action: TextButton(onPressed: _load, child: const Text('Retry')),
            ),
            const SizedBox(height: 12),
          ],
          if (_loading && s == null)
            const Column(
              children: [
                SkeletonBox(height: 88),
                SizedBox(height: 10),
                SkeletonBox(height: 88),
              ],
            )
          else ...[
            Row(
              children: [
                Expanded(
                  child: _kpi(
                    'Total Calls',
                    '${s?.totalCalls ?? 0}',
                    '${s?.realCalls ?? 0} live · ${s?.simulatedCalls ?? 0} test',
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: _kpi(
                    'Connected',
                    '${s?.connectedCalls ?? 0}',
                    'Duration: ${formatDurationSeconds(s?.totalConversationDurationSeconds)}',
                  ),
                ),
              ],
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                Expanded(
                  child: _kpi(
                    'Failed / Missed',
                    '${s?.failedAndUnansweredCalls ?? 0}',
                    'Busy, no answer, failed',
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: _kpi(
                    'Recordings Ready',
                    '${s?.availableRecordings ?? 0}',
                    '${s?.failedRecordingDownloads ?? 0} failed download',
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            if ((s?.employeeBreakdown ?? const []).isNotEmpty) ...[
              AppCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      'Employee Calling Activity',
                      style: TextStyle(
                        fontSize: 14.5,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    const SizedBox(height: 8),
                    ...s!.employeeBreakdown.map(
                      (eb) => Padding(
                        padding: const EdgeInsets.symmetric(vertical: 4),
                        child: Row(
                          children: [
                            Expanded(
                              child: Text(
                                eb.employeeName,
                                style: const TextStyle(
                                  fontSize: 12.5,
                                  fontWeight: FontWeight.w600,
                                ),
                              ),
                            ),
                            Text(
                              '${eb.totalCalls} calls · ${eb.connectedCalls} connected · ${eb.availableRecordings} rec',
                              style: const TextStyle(
                                fontSize: 11.5,
                                color: AppColors.secondaryText,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 12),
            ],
            TextField(
              onChanged: (v) {
                _search = v;
                _load();
              },
              decoration: const InputDecoration(
                prefixIcon: Icon(Icons.search, size: 18),
                hintText: 'Search customer, phone, or Call SID...',
              ),
            ),
            const SizedBox(height: 10),
            DropdownButtonFormField<String>(
              initialValue: _employeeId ?? 'ALL',
              decoration: const InputDecoration(labelText: 'Filter by Employee'),
              items: [
                const DropdownMenuItem(value: 'ALL', child: Text('All Employees')),
                ..._employees.map(
                  (e) => DropdownMenuItem(
                    value: e.id,
                    child: Text(e.fullName),
                  ),
                ),
              ],
              onChanged: (val) {
                setState(() => _employeeId = (val == null || val == 'ALL') ? null : val);
                _load();
              },
            ),
            const SizedBox(height: 10),
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(
                children: ['ALL', 'COMPLETED', 'IN_PROGRESS', 'FAILED', 'NO_ANSWER']
                    .map((st) {
                  return Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ChoiceChip(
                      label: Text(st == 'ALL' ? 'All Calls' : formatCallProgressLabel(st)),
                      selected: _statusFilter == st,
                      onSelected: (_) {
                        setState(() => _statusFilter = st);
                        _load();
                      },
                    ),
                  );
                }).toList(),
              ),
            ),
            const SizedBox(height: 6),
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(
                children: [
                  ('ALL', 'All Recordings'),
                  ('STORED', 'Available'),
                  ('FAILED_DOWNLOAD', 'Failed Download'),
                  ('DELETED', 'Deleted'),
                ].map((pair) {
                  return Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ChoiceChip(
                      label: Text(pair.$2),
                      selected: _recordingFilter == pair.$1,
                      onSelected: (_) {
                        setState(() => _recordingFilter = pair.$1);
                        _load();
                      },
                    ),
                  );
                }).toList(),
              ),
            ),
            const SizedBox(height: 12),
            if (_calls.isEmpty)
              const EmptyStateCard(
                icon: Icons.phone_callback_outlined,
                title: 'No calls recorded yet',
                description:
                    'Business calls initiated from authorized office networks appear here with status events and authorized playback.',
              )
            else
              ..._calls.map((call) {
                return Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: InkWell(
                    borderRadius: BorderRadius.circular(AppRadius.md),
                    onTap: () => _openCallDetail(call),
                    child: AppCard(
                      padding: const EdgeInsets.all(14),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Expanded(
                                child: Text(
                                  '${call.customerName ?? 'Customer'} · ${call.toNumberMasked}',
                                  style: const TextStyle(
                                    fontSize: 14.5,
                                    fontWeight: FontWeight.w700,
                                  ),
                                ),
                              ),
                              AppBadge(
                                label: formatCallProgressLabel(call.status),
                                tone: call.status == 'COMPLETED'
                                    ? BadgeTone.success
                                    : call.status == 'FAILED'
                                        ? BadgeTone.error
                                        : BadgeTone.primary,
                              ),
                            ],
                          ),
                          const SizedBox(height: 4),
                          Text(
                            '${call.employeeName ?? 'Salesperson'} · ${formatDateTime(call.initiatedAt)} · ${formatDurationSeconds(call.conversationDurationSeconds ?? call.durationSeconds)}',
                            style: const TextStyle(
                              fontSize: 12,
                              color: AppColors.secondaryText,
                            ),
                          ),
                          const SizedBox(height: 8),
                          Wrap(
                            spacing: 8,
                            runSpacing: 6,
                            crossAxisAlignment: WrapCrossAlignment.center,
                            children: [
                              AppBadge(
                                label: 'Recording: ${formatStatusLabel(call.recordingStatus)}',
                                tone: call.recordingStatus == 'STORED'
                                    ? BadgeTone.success
                                    : call.recordingStatus == 'FAILED_DOWNLOAD'
                                        ? BadgeTone.error
                                        : BadgeTone.neutral,
                              ),
                              if (call.isSimulated)
                                const AppBadge(
                                  label: 'Simulated',
                                  tone: BadgeTone.warning,
                                ),
                              if (call.recordingStatus == 'FAILED_DOWNLOAD')
                                TextButton(
                                  onPressed: () => _retryRowRecording(call.id),
                                  child: const Text('Retry Download'),
                                ),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ),
                );
              }),
          ],
        ],
      ),
    );
  }

  Widget _kpi(String label, String value, String sub) {
    return AppCard(
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            label,
            style: const TextStyle(fontSize: 12, color: AppColors.secondaryText),
          ),
          const SizedBox(height: 4),
          Text(
            value,
            style: const TextStyle(
              fontSize: 20,
              fontWeight: FontWeight.w700,
              color: AppColors.primaryText,
            ),
          ),
          const SizedBox(height: 2),
          Text(
            sub,
            style: const TextStyle(fontSize: 11, color: AppColors.secondaryText),
          ),
        ],
      ),
    );
  }
}

class _AdminCallDetailSheet extends StatefulWidget {
  const _AdminCallDetailSheet({
    required this.api,
    required this.callId,
    required this.onUpdated,
    this.audioEngineFactory,
  });

  final ApiClient api;
  final String callId;
  final Future<void> Function() onUpdated;
  final CallingAudioEngine Function()? audioEngineFactory;

  @override
  State<_AdminCallDetailSheet> createState() => _AdminCallDetailSheetState();
}

class _AdminCallDetailSheetState extends State<_AdminCallDetailSheet> {
  BusinessCallItem? _call;
  bool _loading = true;
  bool _syncing = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final d = await widget.api.getBusinessCall(widget.callId);
      if (mounted) setState(() => _call = d);
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _sync() async {
    setState(() => _syncing = true);
    try {
      final d = await widget.api.syncBusinessCall(widget.callId);
      if (mounted) setState(() => _call = d);
      await widget.onUpdated();
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } finally {
      if (mounted) setState(() => _syncing = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return DraggableScrollableSheet(
      expand: false,
      initialChildSize: 0.85,
      maxChildSize: 0.95,
      builder: (_, scrollCtrl) {
        if (_loading) {
          return const Padding(
            padding: EdgeInsets.all(20),
            child: SkeletonBox(height: 180),
          );
        }
        final call = _call;
        if (call == null) {
          return Padding(
            padding: const EdgeInsets.all(20),
            child: AppBanner(
              tone: BannerTone.error,
              message: _error ?? 'Call details unavailable.',
            ),
          );
        }

        return ListView(
          controller: scrollCtrl,
          padding: const EdgeInsets.all(20),
          children: [
            Text(
              '${call.customerName ?? 'Customer'} · ${call.toNumberMasked}',
              style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
            ),
            Text(
              'Handled by ${call.employeeName ?? 'Employee'} (${call.fromNumberMasked})',
              style: const TextStyle(
                fontSize: 12.5,
                color: AppColors.secondaryText,
              ),
            ),
            const SizedBox(height: 10),
            if (call.isSimulated) ...[
              AppBanner(
                tone: BannerTone.warning,
                title: 'Test Simulation Call',
                message: call.simulationDisclaimer ??
                    'Simulated test call only — not placed over a cellular line.',
              ),
              const SizedBox(height: 10),
            ],
            if (_error != null) ...[
              AppBanner(tone: BannerTone.error, message: _error!),
              const SizedBox(height: 10),
            ],
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                AppBadge(
                  label: formatCallProgressLabel(call.status),
                  tone: call.status == 'COMPLETED'
                      ? BadgeTone.success
                      : BadgeTone.primary,
                ),
                OutlinedButton.icon(
                  onPressed: _syncing ? null : _sync,
                  icon: const Icon(Icons.sync, size: 16),
                  label: Text(_syncing ? 'Syncing...' : 'Sync Status'),
                ),
              ],
            ),
            const SizedBox(height: 10),
            AppCard(
              padding: const EdgeInsets.all(12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Office IP: ${call.verifiedClientIp ?? '—'} (${call.networkVerificationStatus})',
                    style: const TextStyle(fontSize: 12),
                  ),
                  Text(
                    'Consent Status: ${call.consentNoticeStatus}',
                    style: const TextStyle(fontSize: 12),
                  ),
                  Text(
                    'Duration: ${formatDurationSeconds(call.conversationDurationSeconds ?? call.durationSeconds)}',
                    style: const TextStyle(fontSize: 12),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 12),
            if (call.recording != null)
              AdminRecordingPlayerCard(
                api: widget.api,
                callId: call.id,
                recording: call.recording!,
                isSimulated: call.isSimulated,
                onUpdated: () async {
                  await _load();
                  await widget.onUpdated();
                },
                audioEngineFactory: widget.audioEngineFactory,
              ),
            if (call.aiRecordingId != null) ...[
              const SizedBox(height: 10),
              ElevatedButton.icon(
                onPressed: () {
                  Navigator.of(context).push<void>(
                    MaterialPageRoute<void>(
                      builder: (_) => AdminAiRecordingDetailScreen(
                        api: widget.api,
                        recordingId: call.aiRecordingId!,
                        audioEngineFactory: widget.audioEngineFactory,
                      ),
                    ),
                  );
                },
                icon: const Icon(Icons.auto_awesome_outlined, size: 18),
                label: const Text('Open Conversation Intelligence'),
              ),
            ],
            const SizedBox(height: 14),
            Text(
              'Status Events (${call.events.length})',
              style: const TextStyle(
                fontSize: 13.5,
                fontWeight: FontWeight.w700,
              ),
            ),
            const SizedBox(height: 6),
            ...call.events.map(
              (ev) => Padding(
                padding: const EdgeInsets.only(bottom: 6),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Text(
                      '${ev.normalizedStatus} (${ev.eventSource})',
                      style: const TextStyle(fontSize: 12),
                    ),
                    Text(
                      formatDateTime(ev.eventTimestamp ?? ev.createdAt),
                      style: const TextStyle(
                        fontSize: 11.5,
                        color: AppColors.secondaryText,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ],
        );
      },
    );
  }
}

class AdminCallingSettingsScreen extends StatefulWidget {
  const AdminCallingSettingsScreen({super.key, required this.api});

  final ApiClient api;

  @override
  State<AdminCallingSettingsScreen> createState() =>
      _AdminCallingSettingsScreenState();
}

class _AdminCallingSettingsScreenState
    extends State<AdminCallingSettingsScreen> {
  OfficeNetworkListResponse? _networks;
  TelephonyConfigItem? _config;
  DeviceRecorderReadiness? _recorderDiag;
  bool _loading = true;
  bool _savingConfig = false;
  String? _error;

  String _providerName = 'MOCK';
  bool _isEnabled = true;
  bool _kycVerified = false;
  String _channels = 'dual';
  String _noticeMode = 'IN_APP_ONLY';
  final _callerIdCtrl = TextEditingController();
  final _flowIdCtrl = TextEditingController();
  final _retentionCtrl = TextEditingController(text: '180');
  final _noticeTextCtrl = TextEditingController();

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _callerIdCtrl.dispose();
    _flowIdCtrl.dispose();
    _retentionCtrl.dispose();
    _noticeTextCtrl.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        widget.api.listOfficeNetworks(),
        widget.api.getTelephonyConfig(),
        NativeCallRecorderService.instance.checkReadiness(attemptBind: true),
      ]);
      if (!mounted) return;
      final nets = results[0] as OfficeNetworkListResponse;
      final cfg = results[1] as TelephonyConfigItem;
      final diag = results[2] as DeviceRecorderReadiness;
      setState(() {
        _networks = nets;
        _config = cfg;
        _recorderDiag = diag;
        _providerName = cfg.providerName;
        _isEnabled = cfg.isEnabled;
        _kycVerified = cfg.kycVerified;
        _channels = cfg.recordingChannels;
        _noticeMode = cfg.recordingNoticeMode;
        _callerIdCtrl.text = cfg.callerIdNumber ?? '';
        _flowIdCtrl.text = cfg.flowAppId ?? '';
        _retentionCtrl.text = '${cfg.retentionDays}';
        _noticeTextCtrl.text = cfg.recordingNoticeText;
      });
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _openAddNetworkDialog({String? prefillCidr}) async {
    final labelCtrl = TextEditingController(
      text: prefillCidr != null ? 'Office Network' : '',
    );
    final cidrCtrl = TextEditingController(text: prefillCidr ?? '');
    String netType = 'OFFICE_STATIC_IP';

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Add Authorized Office Network'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(
                controller: labelCtrl,
                decoration: const InputDecoration(labelText: 'Label'),
              ),
              const SizedBox(height: 8),
              TextField(
                controller: cidrCtrl,
                decoration: const InputDecoration(
                  labelText: 'Office Public IP or Network Range',
                ),
              ),
              const SizedBox(height: 8),
              DropdownButtonFormField<String>(
                initialValue: netType,
                isExpanded: true,
                decoration: const InputDecoration(labelText: 'Network Type'),
                items: const [
                  DropdownMenuItem(
                    value: 'OFFICE_STATIC_IP',
                    child: Text('Office Static IP', overflow: TextOverflow.ellipsis),
                  ),
                  DropdownMenuItem(
                    value: 'OFFICE_CIDR',
                    child: Text('Office Network Range', overflow: TextOverflow.ellipsis),
                  ),
                  DropdownMenuItem(
                    value: 'CORPORATE_VPN',
                    child: Text('Corporate VPN', overflow: TextOverflow.ellipsis),
                  ),
                ],
                onChanged: (v) {
                  if (v != null) netType = v;
                },
              ),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: const Text('Cancel'),
          ),
          ElevatedButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            child: const Text('Add Network'),
          ),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    try {
      await widget.api.createOfficeNetwork(
        label: labelCtrl.text,
        cidr: cidrCtrl.text,
        networkType: netType,
      );
      await _load();
    } on ApiException catch (err) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(err.message)));
      }
    }
  }

  Future<void> _saveConfig() async {
    setState(() {
      _savingConfig = true;
      _error = null;
    });
    try {
      await widget.api.updateTelephonyConfig(
        providerName: _providerName,
        isEnabled: _isEnabled,
        kycVerified: _kycVerified,
        callerIdNumber: _callerIdCtrl.text,
        flowAppId: _flowIdCtrl.text,
        recordingEnabled: true,
        recordingChannels: _channels,
        recordingNoticeMode: _noticeMode,
        recordingNoticeText: _noticeTextCtrl.text,
        retentionDays: int.tryParse(_retentionCtrl.text) ?? 180,
      );
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Calling settings saved.')),
        );
      }
      await _load();
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } finally {
      if (mounted) setState(() => _savingConfig = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final nets = _networks;
    final cfg = _config;

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (_error != null) ...[
            AppBanner(tone: BannerTone.error, message: _error!),
            const SizedBox(height: 12),
          ],
          if (_loading && cfg == null)
            const SkeletonBox(height: 180)
          else ...[
            if (nets != null)
              AppCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        const Text(
                          'Verified IP Diagnostics',
                          style: TextStyle(
                            fontSize: 15,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        AppBadge(
                          label: nets.yourNetworkAuthorized
                              ? 'Authorized'
                              : 'Not Authorized',
                          tone: nets.yourNetworkAuthorized
                              ? BadgeTone.success
                              : BadgeTone.warning,
                        ),
                      ],
                    ),
                    const SizedBox(height: 8),
                    Text(
                      'Detected Server IP: ${nets.yourDetectedIp ?? 'Unknown'}',
                      style: const TextStyle(fontSize: 12.5),
                    ),
                    const SizedBox(height: 6),
                    const Text(
                      'Office network verification applies when initiating a business call. An ongoing cellular call continues uninterrupted if Wi-Fi changes.',
                      style: TextStyle(
                        fontSize: 11.5,
                        color: AppColors.secondaryText,
                      ),
                    ),
                    if (!nets.yourNetworkAuthorized &&
                        nets.yourDetectedIp != null) ...[
                      const SizedBox(height: 10),
                      OutlinedButton.icon(
                        onPressed: () =>
                            _openAddNetworkDialog(prefillCidr: nets.yourDetectedIp),
                        icon: const Icon(Icons.add, size: 16),
                        label: Text('Authorize Current IP (${nets.yourDetectedIp})'),
                      ),
                    ],
                  ],
                ),
              ),
            const SizedBox(height: 12),
            AppCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Text(
                        'Office Networks',
                        style: TextStyle(
                          fontSize: 15,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      TextButton.icon(
                        onPressed: () => _openAddNetworkDialog(),
                        icon: const Icon(Icons.add, size: 16),
                        label: const Text('Add'),
                      ),
                    ],
                  ),
                  if (nets == null || nets.items.isEmpty)
                    const Text(
                      'No authorized networks configured yet.',
                      style: TextStyle(
                        fontSize: 12.5,
                        color: AppColors.secondaryText,
                      ),
                    )
                  else
                    ...nets.items.map(
                      (net) => Padding(
                        padding: const EdgeInsets.only(top: 8),
                        child: Row(
                          children: [
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    '${net.label} (${net.cidr})',
                                    style: const TextStyle(
                                      fontSize: 13,
                                      fontWeight: FontWeight.w600,
                                    ),
                                  ),
                                  Text(
                                    net.networkType,
                                    style: const TextStyle(
                                      fontSize: 11.5,
                                      color: AppColors.secondaryText,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                            TextButton(
                              onPressed: () async {
                                await widget.api.updateOfficeNetwork(
                                  networkId: net.id,
                                  isActive: !net.isActive,
                                );
                                await _load();
                              },
                              child: Text(net.isActive ? 'Disable' : 'Enable'),
                            ),
                            IconButton(
                              icon: const Icon(
                                Icons.delete_outline,
                                size: 18,
                                color: AppColors.error,
                              ),
                              onPressed: () async {
                                await widget.api.deleteOfficeNetwork(net.id);
                                await _load();
                              },
                            ),
                          ],
                        ),
                      ),
                    ),
                ],
              ),
            ),
            const SizedBox(height: 12),
            if (cfg != null)
              AppCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    const Text(
                      'Provider & Recording Notice Policy',
                      style: TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    const SizedBox(height: 8),
                    if (_providerName == 'EXOTEL') ...[
                      Wrap(
                        spacing: 6,
                        runSpacing: 6,
                        children: [
                          AppBadge(
                            label: cfg.exotelCredentialsConfigured
                                ? 'Cloud Creds Ready'
                                : 'Cloud Creds Pending',
                            tone: cfg.exotelCredentialsConfigured
                                ? BadgeTone.success
                                : BadgeTone.warning,
                          ),
                          AppBadge(
                            label:
                                cfg.kycVerified ? 'KYC Verified' : 'KYC Pending',
                            tone: cfg.kycVerified
                                ? BadgeTone.success
                                : BadgeTone.warning,
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),
                    ],
                    DropdownButtonFormField<String>(
                      initialValue: _providerName,
                      isExpanded: true,
                      decoration: const InputDecoration(labelText: 'Calling Mode'),
                      items: const [
                        DropdownMenuItem(
                          value: 'MOCK',
                          child: Text(
                            'Simulation Mode (Testing Only)',
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                        DropdownMenuItem(
                          value: 'AUTHORIZED_DEVICE_SIM',
                          child: Text(
                            'Authorized Device SIM Calling',
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                        DropdownMenuItem(
                          value: 'EXOTEL',
                          child: Text(
                            'Cloud Telephony (Hold)',
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                      ],
                      onChanged: (v) {
                        if (v != null) {
                          setState(() {
                            _providerName = v;
                            if (v == 'AUTHORIZED_DEVICE_SIM' &&
                                _noticeMode != 'DEVICE_IN_CALL_DISCLOSURE' &&
                                _noticeMode != 'IN_APP_ONLY') {
                              _noticeMode = 'DEVICE_IN_CALL_DISCLOSURE';
                            }
                          });
                        }
                      },
                    ),
                    const SizedBox(height: 10),
                    DropdownButtonFormField<String>(
                      initialValue: _noticeMode,
                      isExpanded: true,
                      decoration:
                          const InputDecoration(labelText: 'Recording Notice Mode'),
                      items: const [
                        DropdownMenuItem(
                          value: 'IN_APP_ONLY',
                          child: Text(
                            'In-App Disclosure',
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                        DropdownMenuItem(
                          value: 'DEVICE_IN_CALL_DISCLOSURE',
                          child: Text(
                            'Device In-Call Disclosure (SIM)',
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                        DropdownMenuItem(
                          value: 'EXOTEL_FLOW_GREETING',
                          child: Text(
                            'Cloud Telephony Flow Greeting',
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                        DropdownMenuItem(
                          value: 'EXOTEL_WAIT_URL',
                          child: Text(
                            'Cloud Telephony Wait Prompt',
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                      ],
                      onChanged: (v) {
                        if (v != null) setState(() => _noticeMode = v);
                      },
                    ),
                    if (_providerName == 'EXOTEL') ...[
                      const SizedBox(height: 10),
                      TextField(
                        controller: _callerIdCtrl,
                        decoration: const InputDecoration(
                          labelText: 'Caller ID Number (Optional)',
                        ),
                      ),
                      const SizedBox(height: 10),
                      TextField(
                        controller: _flowIdCtrl,
                        decoration: const InputDecoration(
                          labelText: 'Cloud Telephony Flow ID',
                        ),
                      ),
                    ],
                    const SizedBox(height: 10),
                    TextField(
                      controller: _retentionCtrl,
                      keyboardType: TextInputType.number,
                      decoration: const InputDecoration(
                        labelText: 'Retention Days',
                      ),
                    ),
                    const SizedBox(height: 10),
                    TextField(
                      controller: _noticeTextCtrl,
                      maxLines: 2,
                      decoration: const InputDecoration(
                        labelText: 'Recording Disclosure Text',
                      ),
                    ),
                    Material(
                      type: MaterialType.transparency,
                      child: Column(
                        children: [
                          SwitchListTile(
                            contentPadding: EdgeInsets.zero,
                            title: const Text('Calling Enabled'),
                            value: _isEnabled,
                            onChanged: (v) => setState(() => _isEnabled = v),
                          ),
                          const SwitchListTile(
                            contentPadding: EdgeInsets.zero,
                            title: Text('Mandatory Call Recording (Always On)'),
                            value: true,
                            onChanged: null,
                          ),
                          if (_providerName == 'EXOTEL')
                            CheckboxListTile(
                              contentPadding: EdgeInsets.zero,
                              title: const Text('Confirm KYC Approved'),
                              value: _kycVerified,
                              onChanged: (v) =>
                                  setState(() => _kycVerified = v ?? false),
                            ),
                        ],
                      ),
                    ),
                    ElevatedButton(
                      onPressed: _savingConfig ? null : _saveConfig,
                      child: Text(
                        _savingConfig ? 'Saving...' : 'Save Calling Settings',
                      ),
                    ),
                  ],
                ),
              ),
            const SizedBox(height: 12),
            if (_recorderDiag != null)
              AppCard(
                padding: EdgeInsets.zero,
                child: ExpansionTile(
                  tilePadding: const EdgeInsets.symmetric(
                    horizontal: 16,
                    vertical: 4,
                  ),
                  childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 14),
                  shape: const Border(),
                  title: Row(
                    children: [
                      const Expanded(
                        child: Text(
                          'Advanced Device Recorder Diagnostics',
                          style: TextStyle(
                            fontSize: 14.5,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ),
                      AppBadge(
                        label: _recorderDiag!.ready ? 'Ready' : 'Setup Required',
                        tone: _recorderDiag!.ready
                            ? BadgeTone.success
                            : BadgeTone.warning,
                      ),
                    ],
                  ),
                  subtitle: Text(
                    _recorderDiag!.userMessage,
                    style: const TextStyle(
                      fontSize: 12,
                      color: AppColors.secondaryText,
                    ),
                  ),
                  children: [
                    Text(
                      _recorderDiag!.diagnosticDetail,
                      style: const TextStyle(
                        fontSize: 12.5,
                        color: AppColors.secondaryText,
                      ),
                    ),
                    const SizedBox(height: 8),
                    Wrap(
                      spacing: 6,
                      runSpacing: 6,
                      children: [
                        AppBadge(
                          label: _recorderDiag!.shizukuInstalled
                              ? 'Shizuku Installed'
                              : 'Shizuku Missing',
                          tone: _recorderDiag!.shizukuInstalled
                              ? BadgeTone.success
                              : BadgeTone.error,
                        ),
                        AppBadge(
                          label: _recorderDiag!.shizukuRunning
                              ? 'Shizuku Active'
                              : 'Shizuku Stopped',
                          tone: _recorderDiag!.shizukuRunning
                              ? BadgeTone.success
                              : BadgeTone.warning,
                        ),
                        AppBadge(
                          label: _recorderDiag!.userServiceBound
                              ? 'Shell Service Bound (UID ${_recorderDiag!.shellUid ?? 2000})'
                              : 'Shell Unbound',
                          tone: _recorderDiag!.userServiceBound
                              ? BadgeTone.success
                              : BadgeTone.warning,
                        ),
                        AppBadge(
                          label: _recorderDiag!.recordAudioGranted
                              ? 'Mic Perm OK'
                              : 'Mic Perm Missing',
                          tone: _recorderDiag!.recordAudioGranted
                              ? BadgeTone.success
                              : BadgeTone.warning,
                        ),
                        AppBadge(
                          label: _recorderDiag!.readPhoneStateGranted
                              ? 'Phone State OK'
                              : 'Phone State Missing',
                          tone: _recorderDiag!.readPhoneStateGranted
                              ? BadgeTone.success
                              : BadgeTone.warning,
                        ),
                      ],
                    ),
                    if (_recorderDiag!.deviceModel != null) ...[
                      const SizedBox(height: 6),
                      Text(
                        'Device: ${_recorderDiag!.deviceModel} (Android SDK ${_recorderDiag!.androidSdkInt ?? '?'})',
                        style: const TextStyle(
                          fontSize: 11.5,
                          color: AppColors.secondaryText,
                        ),
                      ),
                    ],
                    const SizedBox(height: 10),
                    Row(
                      children: [
                        Expanded(
                          child: OutlinedButton(
                            onPressed: () async {
                              final next = await NativeCallRecorderService
                                  .instance
                                  .requestPermissions();
                              if (!mounted) return;
                              setState(() => _recorderDiag = next);
                            },
                            child: const Text('Grant / Re-check'),
                          ),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: OutlinedButton(
                            onPressed: () async {
                              await NativeCallRecorderService.instance
                                  .openShizukuApp();
                            },
                            child: const Text('Open Shizuku'),
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
          ],
        ],
      ),
    );
  }
}
