import 'package:material_ui/material_ui.dart';

import '../../../core/models/calling_models.dart';
import '../../../core/models/crm_models.dart';
import '../../../core/network/api_client.dart';
import '../../../core/services/native_call_recorder_service.dart';
import '../../../core/services/recording_upload_queue_service.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/utils/formatters.dart';
import '../../../shared/widgets/app_widgets.dart';
import '../../salesperson/presentation/salesperson_customer_sheet.dart';
import '../calling_flow_helpers.dart';
import 'call_progress_screen.dart';

class SalespersonCallingHubScreen extends StatefulWidget {
  const SalespersonCallingHubScreen({
    super.key,
    required this.api,
    this.initialTabIndex = 0,
  });

  final ApiClient api;
  final int initialTabIndex;

  @override
  State<SalespersonCallingHubScreen> createState() =>
      _SalespersonCallingHubScreenState();
}

class _SalespersonCallingHubScreenState
    extends State<SalespersonCallingHubScreen>
    with SingleTickerProviderStateMixin {
  late final TabController _tabController;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(
      length: 2,
      vsync: this,
      initialIndex: widget.initialTabIndex,
    );
  }

  @override
  void dispose() {
    _tabController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Container(
          color: AppColors.white,
          child: TabBar(
            controller: _tabController,
            labelColor: AppColors.primaryBlue,
            unselectedLabelColor: AppColors.secondaryText,
            indicatorColor: AppColors.primaryBlue,
            tabs: const [
              Tab(text: 'Dial Customers'),
              Tab(text: 'My Call History'),
            ],
          ),
        ),
        Expanded(
          child: TabBarView(
            controller: _tabController,
            children: [
              _SalesDialCustomersTab(
                api: widget.api,
                onCallInitiated: () => _tabController.animateTo(1),
              ),
              _SalesCallHistoryTab(api: widget.api),
            ],
          ),
        ),
      ],
    );
  }
}

class _SalesDialCustomersTab extends StatefulWidget {
  const _SalesDialCustomersTab({
    required this.api,
    required this.onCallInitiated,
  });

  final ApiClient api;
  final VoidCallback onCallInitiated;

  @override
  State<_SalesDialCustomersTab> createState() => _SalesDialCustomersTabState();
}

class _SalesDialCustomersTabState extends State<_SalesDialCustomersTab> {
  CallingEligibilityResult? _eligibility;
  DeviceRecorderReadiness? _deviceReadiness;
  List<CustomerItem> _customers = const [];
  List<LeadItem> _leads = const [];
  String _search = '';
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    RecordingUploadQueueService.instance.bindApiClient(widget.api);
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        widget.api.checkCallingEligibility(),
        widget.api.listCustomers(
          search: _search.trim().isNotEmpty ? _search.trim() : null,
          pageSize: 100,
        ),
        widget.api.listLeads(pageSize: 100),
      ]);
      final elig = results[0] as CallingEligibilityResult;
      DeviceRecorderReadiness? devReadiness;
      if (elig.deviceSimRecordingMode) {
        devReadiness = await NativeCallRecorderService.instance
            .checkReadiness(attemptBind: true);
      }
      if (!mounted) return;
      setState(() {
        _eligibility = elig;
        _deviceReadiness = devReadiness;
        _customers = (results[1] as PaginatedList<CustomerItem>).items;
        _leads = (results[2] as PaginatedList<LeadItem>).items;
      });
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } catch (_) {
      if (mounted) {
        setState(() => _error = 'Unable to load calling workspace.');
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  LeadItem? _leadForCustomer(String customerId) {
    for (final lead in _leads) {
      if (lead.customerId == customerId) return lead;
    }
    return null;
  }

  Future<void> _openCustomerDetailSheet(CustomerItem cust) async {
    final lead = _leadForCustomer(cust.id);
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (ctx) => Padding(
        padding: const EdgeInsets.fromLTRB(20, 20, 20, 24),
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                cust.fullName,
                style: const TextStyle(
                  fontSize: 18,
                  fontWeight: FontWeight.w700,
                ),
              ),
              const SizedBox(height: 4),
              Text(
                cust.primaryPhone,
                style: const TextStyle(
                  fontSize: 13.5,
                  color: AppColors.secondaryText,
                ),
              ),
              const SizedBox(height: 12),
              AppCard(
                color: AppColors.background,
                padding: const EdgeInsets.all(12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Property Interest: ${cust.preferredPropertyType ?? 'Not specified'}',
                      style: const TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      'Budget: ${cust.budgetMin != null ? formatINRCompact(cust.budgetMin) : '—'} – ${cust.budgetMax != null ? formatINRCompact(cust.budgetMax) : '—'}',
                      style: const TextStyle(fontSize: 12.5),
                    ),
                    if ((cust.requirements ?? '').isNotEmpty) ...[
                      const SizedBox(height: 4),
                      Text(
                        'Notes: ${cust.requirements}',
                        style: const TextStyle(
                          fontSize: 12,
                          color: AppColors.secondaryText,
                        ),
                      ),
                    ],
                  ],
                ),
              ),
              const SizedBox(height: 16),
              Row(
                children: [
                  Expanded(
                    child: OutlinedButton.icon(
                      onPressed: () {
                        Navigator.of(ctx).pop();
                        openSalesCustomerFlow(
                          context,
                          api: widget.api,
                          existing: cust,
                          onCustomerSaved: (_) => _load(),
                        );
                      },
                      icon: const Icon(Icons.edit_outlined, size: 16),
                      label: const Text('Edit Details'),
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: ElevatedButton.icon(
                      onPressed: cust.contactConsent
                          ? () {
                              Navigator.of(ctx).pop();
                              startVerifiedBusinessCallFlow(
                                context,
                                api: widget.api,
                                customerId: cust.id,
                                customerName: cust.fullName,
                                customerPhone: cust.primaryPhone,
                                leadId: lead?.id,
                                propertyUnitId: lead?.interestedUnitId,
                                onCallCreated: widget.onCallInitiated,
                              );
                            }
                          : null,
                      icon: const Icon(Icons.phone_in_talk, size: 18),
                      label: Text(
                        cust.contactConsent ? 'Call Customer' : 'No Consent',
                      ),
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final elig = _eligibility;

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (elig != null) ...[
            if (elig.isSimulationMode) ...[
              const AppBanner(
                tone: BannerTone.warning,
                title: 'Simulation Mode (MOCK Provider)',
                message:
                    'Calls placed in this environment use the backend simulator and do not connect to real cellular lines.',
              ),
              const SizedBox(height: 10),
            ],
            AppBanner(
              tone: elig.eligible ? BannerTone.success : BannerTone.error,
              title: elig.networkAuthorized
                  ? 'Office Network Verified (${elig.matchedNetworkLabel ?? elig.verifiedClientIp})'
                  : 'Outside Authorized Office Network',
              message: elig.eligible
                  ? (elig.deviceSimRecordingMode
                      ? 'Ready for authorized SIM business calls.'
                      : 'Ready for server-initiated Click-to-Call.')
                  : (elig.reasons.isNotEmpty
                      ? elig.reasons.join(' ')
                      : 'Calling unavailable right now. Ordinary CRM features continue to work.'),
            ),
            if (elig.deviceSimRecordingMode && _deviceReadiness != null) ...[
              const SizedBox(height: 10),
              AppBanner(
                tone: _deviceReadiness!.ready
                    ? BannerTone.success
                    : BannerTone.warning,
                title: _deviceReadiness!.userMessage,
                message: _deviceReadiness!.ready
                    ? 'Business call recording is ready on this device.'
                    : 'Call recording setup is required on this device before placing business calls. Ask your administrator to verify phone setup.',
                action: _deviceReadiness!.ready
                    ? null
                    : TextButton(
                        onPressed: () async {
                          final refreshed = await NativeCallRecorderService
                              .instance
                              .requestPermissions();
                          if (!mounted) return;
                          setState(() => _deviceReadiness = refreshed);
                        },
                        child: const Text('Check Setup'),
                      ),
              ),
            ],
            const SizedBox(height: 12),
          ],
          ValueListenableBuilder<Map<String, PendingRecordingUpload>>(
            valueListenable:
                RecordingUploadQueueService.instance.itemsNotifier,
            builder: (context, queueMap, _) {
              final unresolved = queueMap.values
                  .where((e) => e.stage != RecordingUploadStage.submitted)
                  .toList();
              if (unresolved.isEmpty) {
                return const SizedBox.shrink();
              }
              final latest = unresolved.first;
              return Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: AppBanner(
                  tone: latest.stage == RecordingUploadStage.failed
                      ? BannerTone.error
                      : BannerTone.info,
                  title:
                      '${latest.userStatusLabel} (${unresolved.length} recording${unresolved.length == 1 ? '' : 's'})',
                  message: latest.lastError ??
                      'Pending business call recording for ${latest.customerName} is queued for secure upload.',
                  action: TextButton(
                    onPressed: () => RecordingUploadQueueService.instance
                        .flushPendingUploads(api: widget.api),
                    child: const Text('Retry'),
                  ),
                ),
              );
            },
          ),
          Row(
            children: [
              Expanded(
                child: ElevatedButton.icon(
                  onPressed: () => openSalesCustomerFlow(
                    context,
                    api: widget.api,
                    onCustomerSaved: (_) => _load(),
                    onCallCompletedOrStarted: widget.onCallInitiated,
                  ),
                  icon: const Icon(Icons.person_add_outlined, size: 17),
                  label: const Text('Add Customer'),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: () => openQuickNewNumberCallFlow(
                    context,
                    api: widget.api,
                    onCustomerSaved: (_) => _load(),
                    onCallCreated: widget.onCallInitiated,
                  ),
                  icon: const Icon(Icons.dialpad, size: 17),
                  label: const Text('Quick Number Call'),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          TextField(
            onChanged: (v) {
              _search = v;
              _load();
            },
            decoration: const InputDecoration(
              prefixIcon: Icon(Icons.search, size: 18),
              hintText: 'Search customer by name or phone...',
            ),
          ),
          const SizedBox(height: 12),
          if (_error != null) ...[
            AppBanner(
              tone: BannerTone.error,
              message: _error!,
              action: TextButton(onPressed: _load, child: const Text('Retry')),
            ),
            const SizedBox(height: 12),
          ],
          if (_loading)
            const Column(
              children: [
                SkeletonBox(height: 90),
                SizedBox(height: 10),
                SkeletonBox(height: 90),
              ],
            )
          else if (_customers.isEmpty)
            const EmptyStateCard(
              icon: Icons.contacts_outlined,
              title: 'No customers ready to dial yet',
              description:
                  'Tap Add Customer or Quick Number Call above to register a prospect and start a recorded business call.',
            )
          else
            ..._customers.map((cust) {
              final lead = _leadForCustomer(cust.id);
              return Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: InkWell(
                  borderRadius: BorderRadius.circular(AppRadius.md),
                  onTap: () => _openCustomerDetailSheet(cust),
                  child: AppCard(
                    padding: const EdgeInsets.all(14),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            MonogramAvatar(name: cust.fullName, size: 40),
                            const SizedBox(width: 10),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    cust.fullName,
                                    style: const TextStyle(
                                      fontSize: 15,
                                      fontWeight: FontWeight.w700,
                                    ),
                                  ),
                                  Text(
                                    cust.primaryPhone,
                                    style: const TextStyle(
                                      fontSize: 12.5,
                                      color: AppColors.secondaryText,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                            OutlinedButton.icon(
                              onPressed: cust.contactConsent
                                  ? () => startVerifiedBusinessCallFlow(
                                        context,
                                        api: widget.api,
                                        customerId: cust.id,
                                        customerName: cust.fullName,
                                        customerPhone: cust.primaryPhone,
                                        leadId: lead?.id,
                                        propertyUnitId: lead?.interestedUnitId,
                                        onCallCreated: widget.onCallInitiated,
                                      )
                                  : null,
                              icon: const Icon(Icons.phone_outlined, size: 16),
                              label: const Text('Call Customer'),
                            ),
                          ],
                        ),
                        const SizedBox(height: 8),
                        Wrap(
                          spacing: 8,
                          runSpacing: 6,
                          children: [
                            if (cust.preferredPropertyType != null)
                              AppBadge(
                                label: cust.preferredPropertyType!,
                                tone: BadgeTone.primary,
                              ),
                            if (cust.budgetMax != null || cust.budgetMin != null)
                              AppBadge(
                                label:
                                    'Budget: ${formatINRCompact(cust.budgetMax ?? cust.budgetMin)}',
                                tone: BadgeTone.neutral,
                              ),
                            if (!cust.contactConsent)
                              const AppBadge(
                                label: 'No Call Consent',
                                tone: BadgeTone.error,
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
      ),
    );
  }
}

class _SalesCallHistoryTab extends StatefulWidget {
  const _SalesCallHistoryTab({required this.api});

  final ApiClient api;

  @override
  State<_SalesCallHistoryTab> createState() => _SalesCallHistoryTabState();
}

class _SalesCallHistoryTabState extends State<_SalesCallHistoryTab> {
  List<BusinessCallItem> _calls = const [];
  String _search = '';
  String _statusFilter = 'ALL';
  String _dateRangeFilter = 'ALL';
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  String? _computeDateFromIso() {
    final now = DateTime.now().toUtc();
    return switch (_dateRangeFilter) {
      'TODAY' =>
        DateTime.utc(now.year, now.month, now.day).toIso8601String(),
      'WEEK' => now.subtract(const Duration(days: 7)).toIso8601String(),
      'MONTH' => now.subtract(const Duration(days: 30)).toIso8601String(),
      _ => null,
    };
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final res = await widget.api.listMyBusinessCalls(
        status: _statusFilter == 'ALL' ? null : _statusFilter,
        search: _search.trim().isNotEmpty ? _search.trim() : null,
        dateFrom: _computeDateFromIso(),
        pageSize: 50,
      );
      if (!mounted) return;
      setState(() => _calls = res.items);
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } catch (_) {
      if (mounted) setState(() => _error = 'Unable to load call history.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _openCallDetail(BusinessCallItem summaryCall) async {
    BusinessCallItem detail = summaryCall;
    try {
      detail = await widget.api.getBusinessCall(summaryCall.id);
    } catch (_) {
      // Fallback to summary item if detail lookup temporarily fails.
    }
    if (!mounted) return;

    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (ctx) => Padding(
        padding: const EdgeInsets.fromLTRB(20, 20, 20, 24),
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                detail.customerName ?? 'Customer Call',
                style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
              ),
              const SizedBox(height: 4),
              Text(
                '${detail.toNumberMasked} · ${formatCallProgressLabel(detail.status)}',
                style: const TextStyle(
                  fontSize: 12.5,
                  color: AppColors.secondaryText,
                ),
              ),
              if (detail.isSimulated) ...[
                const SizedBox(height: 10),
                AppBanner(
                  tone: BannerTone.warning,
                  title: 'Simulated Call',
                  message: detail.simulationDisclaimer ??
                      'Simulated call record — no real cellular call took place.',
                ),
              ],
              const SizedBox(height: 12),
              Text(
                'Initiated: ${formatDateTime(detail.initiatedAt)}',
                style: const TextStyle(fontSize: 12.5),
              ),
              Text(
                'Talk Duration: ${formatDurationSeconds(detail.conversationDurationSeconds ?? detail.durationSeconds)}',
                style: const TextStyle(fontSize: 12.5),
              ),
              Text(
                'Recording Status: ${formatStatusLabel(detail.recordingStatus)} (Playback restricted to Administrators)',
                style: const TextStyle(
                  fontSize: 12,
                  color: AppColors.secondaryText,
                ),
              ),
              const SizedBox(height: 14),
              Row(
                children: [
                  Expanded(
                    child: OutlinedButton(
                      onPressed: () {
                        Navigator.of(ctx).pop();
                        Navigator.of(context).push<void>(
                          MaterialPageRoute<void>(
                            builder: (_) => CallProgressScreen(
                              api: widget.api,
                              initialCall: detail,
                              customerName: detail.customerName ?? 'Customer',
                            ),
                          ),
                        );
                      },
                      child: const Text('Open Timeline'),
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: ElevatedButton.icon(
                      onPressed: () async {
                        Navigator.of(ctx).pop();
                        await startVerifiedBusinessCallFlow(
                          context,
                          api: widget.api,
                          customerId: detail.customerId,
                          customerName: detail.customerName ?? 'Customer',
                          customerPhone: detail.toNumberMasked,
                          leadId: detail.leadId,
                          onCallCreated: _load,
                        );
                      },
                      icon: const Icon(Icons.phone_outlined, size: 17),
                      label: const Text('Call Again'),
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          TextField(
            onChanged: (v) {
              _search = v;
              _load();
            },
            decoration: const InputDecoration(
              prefixIcon: Icon(Icons.search, size: 18),
              hintText: 'Search your call history by customer...',
            ),
          ),
          const SizedBox(height: 10),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                ('ALL', 'All Dates'),
                ('TODAY', 'Today'),
                ('WEEK', '7 Days'),
                ('MONTH', '30 Days'),
              ].map((pair) {
                return Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: ChoiceChip(
                    label: Text(pair.$2),
                    selected: _dateRangeFilter == pair.$1,
                    onSelected: (_) {
                      setState(() => _dateRangeFilter = pair.$1);
                      _load();
                    },
                  ),
                );
              }).toList(),
            ),
          ),
          const SizedBox(height: 8),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                ('ALL', 'All Statuses'),
                ('COMPLETED', 'Completed'),
                ('IN_PROGRESS', 'Connected'),
                ('NO_ANSWER', 'No Answer'),
                ('BUSY', 'Busy'),
                ('FAILED', 'Failed'),
              ].map((pair) {
                return Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: ChoiceChip(
                    label: Text(pair.$2),
                    selected: _statusFilter == pair.$1,
                    onSelected: (_) {
                      setState(() => _statusFilter = pair.$1);
                      _load();
                    },
                  ),
                );
              }).toList(),
            ),
          ),
          const SizedBox(height: 12),
          if (_error != null) ...[
            AppBanner(
              tone: BannerTone.error,
              message: _error!,
              action: TextButton(onPressed: _load, child: const Text('Retry')),
            ),
            const SizedBox(height: 12),
          ],
          if (_loading)
            const Column(
              children: [
                SkeletonBox(height: 84),
                SizedBox(height: 10),
                SkeletonBox(height: 84),
              ],
            )
          else if (_calls.isEmpty)
            const EmptyStateCard(
              icon: Icons.history_outlined,
              title: 'No call history found',
              description:
                  'Your office-network Click-to-Call logs will appear here. Recording playback remains restricted to company administrators.',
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
                                call.customerName ?? 'Customer',
                                style: const TextStyle(
                                  fontSize: 15,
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
                          '${call.toNumberMasked} · ${formatDateTime(call.initiatedAt)}',
                          style: const TextStyle(
                            fontSize: 12,
                            color: AppColors.secondaryText,
                          ),
                        ),
                        const SizedBox(height: 8),
                        Wrap(
                          spacing: 8,
                          runSpacing: 6,
                          children: [
                            AppBadge(
                              label:
                                  'Duration: ${formatDurationSeconds(call.conversationDurationSeconds ?? call.durationSeconds)}',
                              tone: BadgeTone.neutral,
                            ),
                            if (call.isSimulated)
                              const AppBadge(
                                label: 'Simulated',
                                tone: BadgeTone.warning,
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
      ),
    );
  }
}
