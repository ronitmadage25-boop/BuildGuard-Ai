import 'package:fl_chart/fl_chart.dart';
import 'package:material_ui/material_ui.dart';

import '../../../core/models/ai_models.dart';
import '../../../core/models/crm_models.dart';
import '../../../core/network/api_client.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/utils/formatters.dart';
import '../../../shared/widgets/app_widgets.dart';
import '../../calling/presentation/admin_audio_player_card.dart';
import 'admin_ai_recording_detail_screen.dart';

class AdminAiCenterScreen extends StatefulWidget {
  const AdminAiCenterScreen({
    super.key,
    required this.api,
    this.initialTab = 0,
    this.audioEngineFactory,
  });

  final ApiClient api;
  // 0=Overview, 1=Risk & Compliance, 2=Price Verification, 3=Customer Insights, 4=Review Center
  final int initialTab;
  final CallingAudioEngine Function()? audioEngineFactory;

  @override
  State<AdminAiCenterScreen> createState() => _AdminAiCenterScreenState();
}

class _AdminAiCenterScreenState extends State<AdminAiCenterScreen>
    with SingleTickerProviderStateMixin {
  late TabController _tabs;
  UnifiedIntelligenceOverviewMobile? _overview;
  CustomerInsightsMobileResponse? _customerInsights;
  List<UnifiedFindingMobile> _findings = const [];

  bool _loading = true;
  bool _busyAction = false;
  String? _error;

  String _datePreset = 'ALL'; // ALL | 7D | 30D
  String _searchQuery = '';
  String _riskFilter = 'ALL'; // ALL | PENDING | HIGH | CONFIRMED | RESOLVED
  String _reviewFilter = 'PENDING_REVIEW'; // PENDING_REVIEW | CONFIRMED | CLOSED | ALL

  @override
  void initState() {
    super.initState();
    _tabs = TabController(
      length: 5,
      vsync: this,
      initialIndex: widget.initialTab.clamp(0, 4),
    );
    _loadAll();
  }

  @override
  void dispose() {
    _tabs.dispose();
    super.dispose();
  }

  String? _computedDateFrom() {
    final now = DateTime.now().toUtc();
    if (_datePreset == '7D') {
      return now.subtract(const Duration(days: 7)).toIso8601String();
    }
    if (_datePreset == '30D') {
      return now.subtract(const Duration(days: 30)).toIso8601String();
    }
    return null;
  }

  Future<void> _loadAll() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    final dateFrom = _computedDateFrom();
    try {
      final res = await Future.wait([
        widget.api.getAiIntelligenceOverview(dateFrom: dateFrom),
        widget.api.listUnifiedFindings(
          dateFrom: dateFrom,
          search: _searchQuery.trim().isEmpty ? null : _searchQuery.trim(),
          pageSize: 60,
        ),
        widget.api.getAiCustomerInsights(dateFrom: dateFrom),
      ]);
      if (!mounted) return;
      setState(() {
        _overview = res[0] as UnifiedIntelligenceOverviewMobile;
        _findings = (res[1] as PaginatedList<UnifiedFindingMobile>).items;
        _customerInsights = res[2] as CustomerInsightsMobileResponse;
      });
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } catch (_) {
      if (mounted) setState(() => _error = 'Failed loading AI Insights.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _openRecording(
    String recordingId, {
    int initialTab = 0,
    double? initialSeekSeconds,
  }) {
    Navigator.of(context)
        .push<void>(
          MaterialPageRoute<void>(
            builder: (_) => AdminAiRecordingDetailScreen(
              api: widget.api,
              recordingId: recordingId,
              initialTab: initialTab,
              initialSeekSeconds: initialSeekSeconds,
              audioEngineFactory: widget.audioEngineFactory,
            ),
          ),
        )
        .then((_) => _loadAll());
  }

  String _formatCategoryLabel(String raw) {
    return switch (raw) {
      'UNAUTHORIZED_PERSONAL_PAYMENT' => 'Personal Payment Request',
      'CONCEALMENT_FROM_COMPANY' || 'CONCEALMENT' => 'Possible Concealment',
      'UNOFFICIAL_PAYMENT_PROCESS' ||
      'UNOFFICIAL_TRANSACTION' =>
        'Unofficial Transaction',
      'UNAUTHORIZED_COMMITMENT' => 'Unauthorized Commitment',
      'PRICE_MANIPULATION_MENTION' => 'Price Manipulation Discussion',
      'POTENTIAL_OVERQUOTE' => 'Potential Over-Quotation',
      'POTENTIAL_UNAUTHORIZED_DISCOUNT' => 'Potential Unauthorized Discount',
      'UNVERIFIED_ADDITIONAL_CHARGE' => 'Unverified Additional Charge',
      'AMBIGUOUS_PROPERTY_MATCH' => 'Property Confirmation Needed',
      'INSUFFICIENT_PRICE_EVIDENCE' ||
      'UNCLEAR_MONETARY_EVIDENCE' =>
        'Unclear Monetary Evidence',
      'PRICE_MATCHED' => 'Approved Price Matched',
      'AUTHORIZED_DIFFERENCE' => 'Authorized Price Variance',
      'HISTORICAL_PRICE_UNAVAILABLE' => 'Historical Price Pending',
      'ADDITIONAL_SPEAKER_INFO' => 'Additional Speaker Present',
      _ => raw.replaceAll('_', ' '),
    };
  }

  String _formatReviewLabel(String raw) {
    return switch (raw) {
      'PENDING_REVIEW' => 'Pending Review',
      'CONFIRMED_POLICY_CONCERN' => 'Confirmed Policy Concern',
      'CONFIRMED_PRICE_DISCREPANCY' => 'Confirmed Price Discrepancy',
      'AUTHORIZED_DIFFERENCE' => 'Authorized Difference',
      'FALSE_POSITIVE' => 'Not an Issue',
      'INSUFFICIENT_EVIDENCE' => 'Needs Verification',
      'RESOLVED' => 'Resolved',
      _ => raw.replaceAll('_', ' '),
    };
  }

  (String, BadgeTone) _conversationStatusMeta(String status) {
    return switch (status) {
      'NO_CONCERNS_DETECTED' => ('No Concerns Detected', BadgeTone.success),
      'HIGH_PRIORITY_CONCERN' => ('High-Priority Concern', BadgeTone.error),
      'REQUIRES_REVIEW' => ('Requires Review', BadgeTone.warning),
      'INFORMATION_REQUIRED' => ('Information Required', BadgeTone.warning),
      'ANALYZING' ||
      'ANALYZING_CONVERSATION' =>
        ('Analyzing Conversation', BadgeTone.primary),
      'ANALYSIS_FAILED' => ('Analysis Failed', BadgeTone.error),
      'REVIEWED' => ('Reviewed', BadgeTone.success),
      'RECORDING_UNAVAILABLE' => ('Recording Unavailable', BadgeTone.neutral),
      _ => ('Awaiting Analysis', BadgeTone.neutral),
    };
  }

  String _fmtSec(double s) {
    final total = s.floor().clamp(0, 86400);
    final m = (total ~/ 60).toString().padLeft(2, '0');
    final rem = (total % 60).toString().padLeft(2, '0');
    return '$m:$rem';
  }

  Future<void> _reviewUnifiedFinding(UnifiedFindingMobile f) async {
    var status = f.reviewStatus == 'PENDING_REVIEW'
        ? (f.sourceKind == 'PRICE_DISCREPANCY'
            ? 'CONFIRMED_PRICE_DISCREPANCY'
            : 'CONFIRMED_POLICY_CONCERN')
        : f.reviewStatus;
    final ctrl = TextEditingController(text: f.adminReviewNotes ?? '');
    String? validationError;

    final ok = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.white,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setSheetState) {
          final inset = MediaQuery.of(ctx).viewInsets.bottom;
          final choices = f.sourceKind == 'PRICE_DISCREPANCY'
              ? const [
                  'CONFIRMED_PRICE_DISCREPANCY',
                  'AUTHORIZED_DIFFERENCE',
                  'FALSE_POSITIVE',
                  'INSUFFICIENT_EVIDENCE',
                  'RESOLVED',
                ]
              : const [
                  'CONFIRMED_POLICY_CONCERN',
                  'FALSE_POSITIVE',
                  'INSUFFICIENT_EVIDENCE',
                  'RESOLVED',
                ];
          final needsNotes = status.startsWith('CONFIRMED');
          return Padding(
            padding: EdgeInsets.fromLTRB(20, 20, 20, 20 + inset),
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    'Review Decision · ${_formatCategoryLabel(f.category)}',
                    style: const TextStyle(
                      fontSize: 16,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    '${f.customerName ?? 'Unlinked Customer'} · ${f.employeeName ?? 'Salesperson'}',
                    style: const TextStyle(
                      fontSize: 12.5,
                      color: AppColors.secondaryText,
                    ),
                  ),
                  const SizedBox(height: 12),
                  DropdownButtonFormField<String>(
                    initialValue:
                        choices.contains(status) ? status : choices.first,
                    isExpanded: true,
                    decoration: const InputDecoration(
                      labelText: 'Administrator Decision',
                    ),
                    items: choices
                        .map(
                          (c) => DropdownMenuItem(
                            value: c,
                            child: Text(
                              _formatReviewLabel(c),
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                        )
                        .toList(),
                    onChanged: (v) {
                      if (v != null) {
                        setSheetState(() {
                          status = v;
                          validationError = null;
                        });
                      }
                    },
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: ctrl,
                    maxLines: 3,
                    decoration: InputDecoration(
                      labelText: needsNotes
                          ? 'Review Notes (Required to confirm)'
                          : 'Administrator Review Notes (Optional)',
                      border: const OutlineInputBorder(),
                      errorText: validationError,
                    ),
                  ),
                  const SizedBox(height: 14),
                  ElevatedButton(
                    onPressed: () {
                      if (needsNotes && ctrl.text.trim().isEmpty) {
                        setSheetState(() {
                          validationError =
                              'Please record brief verification notes before confirming.';
                        });
                        return;
                      }
                      Navigator.of(ctx).pop(true);
                    },
                    child: const Text('Save Review Decision'),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
    final submittedNotes = ctrl.text;
    WidgetsBinding.instance.addPostFrameCallback((_) => ctrl.dispose());
    if (ok == true) {
      try {
        await widget.api.reviewAiFinding(
          recordingId: f.recordingId,
          entityId: f.entityId,
          sourceKind: f.sourceKind,
          reviewStatus: status,
          notes: submittedNotes,
        );
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(content: Text('Review decision saved.')),
          );
        }
        await _loadAll();
      } on ApiException catch (err) {
        if (mounted) {
          ScaffoldMessenger.of(context)
              .showSnackBar(SnackBar(content: Text(err.message)));
        }
      }
    }
  }

  Future<void> _openAdvancedSettingsSheet() async {
    ProcessingQueueMobile? queue;
    AiSystemStatusMobile? sys;
    String? loadErr;
    var loadingSheet = true;

    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setSheetState) {
          if (loadingSheet) {
            loadingSheet = false;
            Future.wait([
              widget.api.getAiProcessingQueue(),
              widget.api.getAiSystemStatus(),
            ]).then((res) {
              if (ctx.mounted) {
                setSheetState(() {
                  queue = res[0] as ProcessingQueueMobile;
                  sys = res[1] as AiSystemStatusMobile;
                });
              }
            }).catchError((_) {
              if (ctx.mounted) {
                setSheetState(() {
                  loadErr = 'Unable to load diagnostic details right now.';
                });
              }
            });
          }

          final runs = <AiPipelineRunMobile>[
            ...?queue?.activeRuns,
            ...?queue?.recentRuns,
          ];

          return DraggableScrollableSheet(
            initialChildSize: 0.72,
            minChildSize: 0.45,
            maxChildSize: 0.92,
            expand: false,
            builder: (_, scrollCtrl) => ListView(
              controller: scrollCtrl,
              padding: const EdgeInsets.all(20),
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Advanced AI Settings & Recovery',
                          style: TextStyle(
                            fontSize: 16,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        Text(
                          'Restricted administrator operational controls',
                          style: TextStyle(
                            fontSize: 12,
                            color: AppColors.secondaryText,
                          ),
                        ),
                      ],
                    ),
                    IconButton(
                      onPressed: () => Navigator.of(ctx).pop(),
                      icon: const Icon(Icons.close),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                if (loadErr != null)
                  AppBanner(tone: BannerTone.error, message: loadErr!)
                else if (sys == null)
                  const Padding(
                    padding: EdgeInsets.symmetric(vertical: 24),
                    child: Center(child: CircularProgressIndicator()),
                  )
                else ...[
                  AppBanner(
                    tone: sys!.overallHealth == 'HEALTHY'
                        ? BannerTone.success
                        : BannerTone.warning,
                    title: 'System Health: ${sys!.overallHealth}',
                    message:
                        'Active/Queued: ${sys!.totalQueueLength} · Failed Jobs: ${sys!.failedJobsTotal}',
                  ),
                  const SizedBox(height: 12),
                  const Text(
                    'Processing Engines',
                    style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700),
                  ),
                  const SizedBox(height: 6),
                  ...sys!.engines.map(
                    (e) => Padding(
                      padding: const EdgeInsets.only(bottom: 6),
                      child: AppCard(
                        padding: const EdgeInsets.all(12),
                        child: Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    e.name,
                                    style: const TextStyle(
                                      fontWeight: FontWeight.w700,
                                      fontSize: 13,
                                    ),
                                  ),
                                  Text(
                                    e.modelOrVersion,
                                    style: const TextStyle(
                                      fontSize: 11.5,
                                      color: AppColors.secondaryText,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                            AppBadge(
                              label: e.available ? 'Ready' : 'Offline',
                              tone: e.available
                                  ? BadgeTone.success
                                  : BadgeTone.error,
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                  const SizedBox(height: 12),
                  const Text(
                    'Recent Processing Runs',
                    style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700),
                  ),
                  const SizedBox(height: 6),
                  if (runs.isEmpty)
                    const Text(
                      'No recent background processing runs.',
                      style: TextStyle(
                        fontSize: 12.5,
                        color: AppColors.secondaryText,
                      ),
                    )
                  else
                    ...runs.map(
                      (r) => Padding(
                        padding: const EdgeInsets.only(bottom: 8),
                        child: AppCard(
                          padding: const EdgeInsets.all(12),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                mainAxisAlignment:
                                    MainAxisAlignment.spaceBetween,
                                children: [
                                  Expanded(
                                    child: Text(
                                      r.recordingTitle ?? r.audioRecordingId,
                                      style: const TextStyle(
                                        fontWeight: FontWeight.w700,
                                        fontSize: 13,
                                      ),
                                    ),
                                  ),
                                  AppBadge(
                                    label:
                                        '${r.overallStatus.replaceAll('_', ' ')} (${r.completedStagesCount}/${r.totalStagesCount})',
                                    tone: r.overallStatus == 'COMPLETED'
                                        ? BadgeTone.success
                                        : r.overallStatus == 'FAILED'
                                            ? BadgeTone.error
                                            : BadgeTone.primary,
                                  ),
                                ],
                              ),
                              if (r.overallStatus == 'FAILED') ...[
                                const SizedBox(height: 8),
                                ElevatedButton(
                                  onPressed: _busyAction
                                      ? null
                                      : () async {
                                          setState(() => _busyAction = true);
                                          await widget.api
                                              .retryAiPipelineStage(r.id);
                                          if (mounted) {
                                            setState(() => _busyAction = false);
                                          }
                                          if (ctx.mounted) {
                                            Navigator.of(ctx).pop();
                                          }
                                          await _loadAll();
                                        },
                                  child: const Text('Retry Failed Stage'),
                                ),
                              ],
                            ],
                          ),
                        ),
                      ),
                    ),
                ],
              ],
            ),
          );
        },
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final pendingCount = _overview?.pendingReviews ?? 0;

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        titleSpacing: 16,
        title: const Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'AI Insights',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
            ),
            Text(
              'Understand conversations. Protect your business.',
              style: TextStyle(
                fontSize: 11.5,
                fontWeight: FontWeight.w400,
                color: AppColors.secondaryText,
              ),
            ),
          ],
        ),
        actions: [
          PopupMenuButton<String>(
            tooltip: 'Date Filter',
            icon: const Icon(Icons.date_range_outlined),
            initialValue: _datePreset,
            onSelected: (v) {
              setState(() => _datePreset = v);
              _loadAll();
            },
            itemBuilder: (_) => const [
              PopupMenuItem(value: 'ALL', child: Text('All Dates')),
              PopupMenuItem(value: '7D', child: Text('Last 7 Days')),
              PopupMenuItem(value: '30D', child: Text('Last 30 Days')),
            ],
          ),
          IconButton(
            tooltip: 'Advanced Settings & Diagnostics',
            onPressed: _openAdvancedSettingsSheet,
            icon: const Icon(Icons.tune_outlined),
          ),
          IconButton(
            tooltip: 'Refresh',
            onPressed: _loadAll,
            icon: const Icon(Icons.refresh),
          ),
        ],
        bottom: TabBar(
          controller: _tabs,
          isScrollable: true,
          labelColor: AppColors.primaryBlue,
          unselectedLabelColor: AppColors.secondaryText,
          tabs: [
            const Tab(text: 'Overview'),
            const Tab(text: 'Risk & Compliance'),
            const Tab(text: 'Price Verification'),
            const Tab(text: 'Customer Insights'),
            Tab(
              text: pendingCount > 0
                  ? 'Review Center ($pendingCount)'
                  : 'Review Center',
            ),
          ],
        ),
      ),
      body: SafeArea(
        child: _error != null && _overview == null
            ? Padding(
                padding: const EdgeInsets.all(16),
                child: AppBanner(
                  tone: BannerTone.error,
                  message: _error!,
                  action: TextButton(
                    onPressed: _loadAll,
                    child: const Text('Retry'),
                  ),
                ),
              )
            : _loading && _overview == null
                ? const Padding(
                    padding: EdgeInsets.all(16),
                    child: Column(
                      children: [
                        SkeletonBox(height: 92),
                        SizedBox(height: 12),
                        SkeletonBox(height: 180),
                      ],
                    ),
                  )
                : TabBarView(
                    controller: _tabs,
                    children: [
                      _buildOverviewTab(),
                      _buildRiskTab(),
                      _buildPriceTab(),
                      _buildCustomerInsightsTab(),
                      _buildReviewCenterTab(),
                    ],
                  ),
      ),
    );
  }

  Widget _buildOverviewTab() {
    final ov = _overview;
    if (ov == null) return const SizedBox.shrink();

    final cats = ov.findingsByCategory
        .where(
          (c) =>
              c.count > 0 &&
              c.key != 'ADDITIONAL_SPEAKER_INFO' &&
              !c.label.toLowerCase().contains('additional speaker'),
        )
        .toList();

    final urgentItems = _findings
        .where(
          (f) =>
              !f.isInformationalIndicator &&
              (f.reviewStatus == 'PENDING_REVIEW' ||
                  f.reviewPriority == 'HIGH'),
        )
        .take(4)
        .toList();

    return RefreshIndicator(
      onRefresh: _loadAll,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Row(
            children: [
              Expanded(
                child: _statCard(
                  'Analyzed Conversations',
                  '${ov.analyzedRecordings}',
                  AppColors.primaryBlue,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _statCard(
                  'No Concerns Detected',
                  '${ov.noConcernsDetectedConversations}',
                  AppColors.success,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: _statCard(
                  'Requiring Review',
                  '${ov.conversationsRequiringReview}',
                  AppColors.warning,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _statCard(
                  'Price Discrepancies',
                  '${ov.priceDiscrepancyCount}',
                  AppColors.deepNavy,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: _statCard(
                  'Pending Reviews',
                  '${ov.pendingReviews}',
                  AppColors.error,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _statCard(
                  'Awaiting Analysis',
                  '${ov.awaitingAnalysisRecordings}',
                  AppColors.secondaryText,
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),
          AppCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Concern Distribution',
                  style: TextStyle(fontSize: 14.5, fontWeight: FontWeight.w700),
                ),
                const SizedBox(height: 4),
                const Text(
                  'Excludes informational participant notices.',
                  style: TextStyle(fontSize: 11.5, color: AppColors.secondaryText),
                ),
                const SizedBox(height: 12),
                if (cats.isEmpty)
                  const Text(
                    'No concern categories recorded in this period.',
                    style: TextStyle(
                      fontSize: 12.5,
                      color: AppColors.secondaryText,
                    ),
                  )
                else
                  SizedBox(
                    height: 180,
                    child: BarChart(
                      BarChartData(
                        borderData: FlBorderData(show: false),
                        gridData: const FlGridData(show: false),
                        titlesData: FlTitlesData(
                          topTitles: const AxisTitles(
                            sideTitles: SideTitles(showTitles: false),
                          ),
                          rightTitles: const AxisTitles(
                            sideTitles: SideTitles(showTitles: false),
                          ),
                          leftTitles: const AxisTitles(
                            sideTitles:
                                SideTitles(showTitles: true, reservedSize: 28),
                          ),
                          bottomTitles: AxisTitles(
                            sideTitles: SideTitles(
                              showTitles: true,
                              getTitlesWidget: (val, _) {
                                final idx = val.toInt();
                                if (idx < 0 || idx >= cats.length) {
                                  return const SizedBox.shrink();
                                }
                                final txt = cats[idx].label.split(' ').first;
                                return Padding(
                                  padding: const EdgeInsets.only(top: 4),
                                  child: Text(
                                    txt,
                                    style: const TextStyle(fontSize: 10),
                                  ),
                                );
                              },
                            ),
                          ),
                        ),
                        barGroups: List.generate(
                          cats.length,
                          (i) => BarChartGroupData(
                            x: i,
                            barRods: [
                              BarChartRodData(
                                toY: cats[i].count.toDouble(),
                                color: AppColors.primaryBlue,
                                width: 18,
                                borderRadius: BorderRadius.circular(4),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(height: 14),
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text(
                'Requires Your Attention',
                style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
              ),
              TextButton(
                onPressed: () => _tabs.animateTo(4),
                child: const Text('Review Center'),
              ),
            ],
          ),
          if (urgentItems.isEmpty)
            const AppCard(
              child: Text(
                'No high-priority or unresolved findings awaiting review.',
                style: TextStyle(fontSize: 12.5, color: AppColors.secondaryText),
              ),
            )
          else
            ...urgentItems.map(
              (f) => Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: _findingCard(f, showContext: false),
              ),
            ),
          const SizedBox(height: 14),
          const Text(
            'Recent Conversation Insights',
            style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 8),
          if (ov.recentConversationInsights.isEmpty)
            const AppCard(
              child: Text(
                'Completed call analyses and summaries will appear here automatically.',
                style: TextStyle(fontSize: 12.5, color: AppColors.secondaryText),
              ),
            )
          else
            ...ov.recentConversationInsights.map((c) {
              final (statusLabel, statusTone) =
                  _conversationStatusMeta(c.businessStatus);
              return Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: AppCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Expanded(
                            child: Text(
                              c.customerName ?? c.title,
                              style: const TextStyle(
                                fontSize: 14,
                                fontWeight: FontWeight.w700,
                              ),
                            ),
                          ),
                          AppBadge(label: statusLabel, tone: statusTone),
                        ],
                      ),
                      const SizedBox(height: 4),
                      Text(
                        '${c.employeeName ?? 'Salesperson'} · ${c.durationSeconds.toStringAsFixed(0)}s${c.projectName != null ? ' · ${c.projectName}' : ''}',
                        style: const TextStyle(
                          fontSize: 12,
                          color: AppColors.secondaryText,
                        ),
                      ),
                      if (c.shortSummary.isNotEmpty) ...[
                        const SizedBox(height: 6),
                        Text(
                          c.shortSummary,
                          maxLines: 3,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(fontSize: 12.5, height: 1.35),
                        ),
                      ],
                      const SizedBox(height: 8),
                      OutlinedButton.icon(
                        onPressed: () => _openRecording(c.recordingId),
                        icon: const Icon(Icons.forum_outlined, size: 16),
                        label: const Text('View Conversation'),
                      ),
                    ],
                  ),
                ),
              );
            }),
          const SizedBox(height: 12),
          AppBanner(
            tone: BannerTone.info,
            title: 'Human Verification Governance',
            message: ov.overviewDisclaimer,
          ),
        ],
      ),
    );
  }

  Widget _buildRiskTab() {
    final riskFindings = _findings.where((f) {
      if (f.sourceKind == 'PRICE_DISCREPANCY') return false;
      if (_riskFilter == 'PENDING') return f.reviewStatus == 'PENDING_REVIEW';
      if (_riskFilter == 'HIGH') return f.reviewPriority == 'HIGH';
      if (_riskFilter == 'CONFIRMED') {
        return f.reviewStatus.startsWith('CONFIRMED');
      }
      if (_riskFilter == 'RESOLVED') {
        return f.reviewStatus == 'RESOLVED' ||
            f.reviewStatus == 'FALSE_POSITIVE';
      }
      return true;
    }).toList();

    return RefreshIndicator(
      onRefresh: _loadAll,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          TextField(
            decoration: const InputDecoration(
              prefixIcon: Icon(Icons.search),
              hintText: 'Search by customer, employee, quote or topic...',
              isDense: true,
            ),
            onSubmitted: (v) {
              _searchQuery = v;
              _loadAll();
            },
          ),
          const SizedBox(height: 10),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                for (final item in const [
                  ('ALL', 'All'),
                  ('PENDING', 'Pending'),
                  ('HIGH', 'High Priority'),
                  ('CONFIRMED', 'Confirmed'),
                  ('RESOLVED', 'Closed'),
                ])
                  Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ChoiceChip(
                      label: Text(item.$2),
                      selected: _riskFilter == item.$1,
                      onSelected: (_) => setState(() => _riskFilter = item.$1),
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(height: 12),
          if (riskFindings.isEmpty)
            const EmptyStateCard(
              icon: Icons.verified_user_outlined,
              title: 'No Risk Concerns Match Filter',
              badgeText: 'Risk & Compliance',
              description:
                  'Potential personal payments, concealment, unofficial transactions, or commitments appear here with exact quotes.',
            )
          else
            ...riskFindings.map(
              (f) => Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: _findingCard(f, showContext: true),
              ),
            ),
        ],
      ),
    );
  }

  Widget _buildPriceTab() {
    final priceFindings = _findings
        .where((f) => f.sourceKind == 'PRICE_DISCREPANCY')
        .toList();

    return RefreshIndicator(
      onRefresh: _loadAll,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          AppBanner(
            tone: BannerTone.info,
            title: 'Approved Ledger Comparison',
            message:
                'Quotes are verified against builder-approved pricing versions. Customer budgets are never compared as salesperson quotes.',
          ),
          const SizedBox(height: 12),
          if (priceFindings.isEmpty)
            const EmptyStateCard(
              icon: Icons.real_estate_agent_outlined,
              title: 'No Price Discrepancies Found',
              badgeText: 'Price Verification',
              description:
                  'Potential over-quotations, unauthorized discounts, and unverified charges appear here for administrator verification.',
            )
          else
            ...priceFindings.map(
              (f) => Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: AppCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Flexible(
                            child: AppBadge(
                              label: _formatCategoryLabel(f.category),
                              tone: f.category == 'PRICE_MATCHED' ||
                                      f.category == 'AUTHORIZED_DIFFERENCE'
                                  ? BadgeTone.success
                                  : f.reviewPriority == 'HIGH'
                                      ? BadgeTone.error
                                      : BadgeTone.warning,
                            ),
                          ),
                          const SizedBox(width: 8),
                          AppBadge(
                            label: _formatReviewLabel(f.reviewStatus),
                            tone: BadgeTone.primary,
                          ),
                        ],
                      ),
                      const SizedBox(height: 8),
                      Text(
                        f.propertyUnitLabel ?? f.recordingTitle,
                        style: const TextStyle(
                          fontWeight: FontWeight.w700,
                          fontSize: 14,
                        ),
                      ),
                      Text(
                        '${f.customerName ?? 'Unlinked Customer'} · ${f.employeeName ?? 'Salesperson'}',
                        style: const TextStyle(
                          fontSize: 12,
                          color: AppColors.secondaryText,
                        ),
                      ),
                      const SizedBox(height: 8),
                      Container(
                        padding: const EdgeInsets.all(10),
                        decoration: BoxDecoration(
                          color: AppColors.background,
                          borderRadius: BorderRadius.circular(AppRadius.sm),
                          border: Border.all(color: AppColors.border),
                        ),
                        child: Column(
                          children: [
                            if (f.approvedBasePriceInr != null)
                              _priceRow(
                                'Approved Base Price',
                                formatINR(f.approvedBasePriceInr),
                              ),
                            if (f.verifiedChargesInr != null &&
                                f.verifiedChargesInr != '0' &&
                                f.verifiedChargesInr != '0.00')
                              _priceRow(
                                'Verified Charges',
                                formatINR(f.verifiedChargesInr),
                              ),
                            if (f.authorizedDiscountInr != null &&
                                f.authorizedDiscountInr != '0' &&
                                f.authorizedDiscountInr != '0.00')
                              _priceRow(
                                'Authorized Discount',
                                '-${formatINR(f.authorizedDiscountInr)}',
                              ),
                            _priceRow(
                              'Approved Expected Price',
                              formatINR(f.expectedAmountInr),
                            ),
                            _priceRow(
                              'Quoted Comparable Price',
                              formatINR(f.quotedAmountInr),
                              bold: true,
                            ),
                            _priceRow(
                              'Potential Difference',
                              '${formatINR(f.unexplainedDifferenceInr)}${f.variancePercentage != null ? ' (${f.variancePercentage}%)' : ''}',
                              bold: true,
                              tint: AppColors.error,
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 8),
                      Text(
                        f.explanation,
                        style: const TextStyle(
                          fontSize: 12.5,
                          color: AppColors.secondaryText,
                        ),
                      ),
                      const SizedBox(height: 10),
                      Wrap(
                        spacing: 8,
                        runSpacing: 8,
                        children: [
                          OutlinedButton.icon(
                            onPressed: () => _openRecording(
                              f.recordingId,
                              initialTab: 2,
                              initialSeekSeconds: f.startSeconds,
                            ),
                            icon: const Icon(Icons.play_arrow, size: 16),
                            label: Text(
                              f.startSeconds != null
                                  ? 'Play ${_fmtSec(f.startSeconds!)}'
                                  : 'Play Evidence',
                            ),
                          ),
                          OutlinedButton(
                            onPressed: () => _openRecording(f.recordingId),
                            child: const Text('View Conversation'),
                          ),
                          ElevatedButton(
                            onPressed: () => _reviewUnifiedFinding(f),
                            child: const Text('Review Finding'),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }

  Widget _buildCustomerInsightsTab() {
    final ci = _customerInsights;
    if (ci == null || ci.customers.isEmpty) {
      return RefreshIndicator(
        onRefresh: _loadAll,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: const [
            EmptyStateCard(
              icon: Icons.people_outline,
              title: 'No Customer Conversation Insights Yet',
              badgeText: 'Customer Insights',
              description:
                  'Once business conversations with customers are analyzed, discussed budgets, configurations, projects, site visit plans, and follow-up commitments will appear here automatically.',
            ),
          ],
        ),
      );
    }

    return RefreshIndicator(
      onRefresh: _loadAll,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Row(
            children: [
              Expanded(
                child: _statCard(
                  'Customers Discussed',
                  '${ci.totalCustomersWithInsights}',
                  AppColors.primaryBlue,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _statCard(
                  'Analyzed Calls',
                  '${ci.totalAnalyzedCustomerConversations}',
                  AppColors.deepNavy,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: _statCard(
                  'Site Visit Signals',
                  '${ci.siteVisitInterestTotal}',
                  AppColors.success,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _statCard(
                  'Booking Intent Signals',
                  '${ci.bookingInterestTotal}',
                  AppColors.warning,
                ),
              ),
            ],
          ),
          if (ci.topDiscussedProjects.isNotEmpty ||
              ci.topConfigurations.isNotEmpty) ...[
            const SizedBox(height: 14),
            AppCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Customer Demand Highlights',
                    style: TextStyle(fontSize: 14.5, fontWeight: FontWeight.w700),
                  ),
                  const SizedBox(height: 8),
                  if (ci.topDiscussedProjects.isNotEmpty) ...[
                    const Text(
                      'Top Discussed Projects',
                      style: TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                        color: AppColors.secondaryText,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Wrap(
                      spacing: 6,
                      runSpacing: 6,
                      children: ci.topDiscussedProjects
                          .take(5)
                          .map(
                            (p) => AppBadge(
                              label: '${p.label} (${p.count})',
                              tone: BadgeTone.primary,
                            ),
                          )
                          .toList(),
                    ),
                    const SizedBox(height: 10),
                  ],
                  if (ci.topConfigurations.isNotEmpty) ...[
                    const Text(
                      'Preferred Configurations',
                      style: TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                        color: AppColors.secondaryText,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Wrap(
                      spacing: 6,
                      runSpacing: 6,
                      children: ci.topConfigurations
                          .take(5)
                          .map(
                            (c) => AppBadge(
                              label: '${c.label} (${c.count})',
                              tone: BadgeTone.navy,
                            ),
                          )
                          .toList(),
                    ),
                  ],
                ],
              ),
            ),
          ],
          const SizedBox(height: 14),
          const Text(
            'Customer Preference Profiles',
            style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 8),
          ...ci.customers.map(
            (cust) => Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: AppCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Expanded(
                          child: Text(
                            cust.customerName,
                            style: const TextStyle(
                              fontWeight: FontWeight.w700,
                              fontSize: 14.5,
                            ),
                          ),
                        ),
                        AppBadge(
                          label: '${cust.analyzedConversations} Analyzed',
                          tone: BadgeTone.primary,
                        ),
                      ],
                    ),
                    const SizedBox(height: 6),
                    if (cust.budgetRangeInr != null)
                      Text(
                        'Discussed Budget: ${cust.budgetRangeInr}',
                        style: const TextStyle(
                          fontSize: 12.5,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    if (cust.discussedProjects.isNotEmpty)
                      Text(
                        'Projects: ${cust.discussedProjects.join(', ')}',
                        style: const TextStyle(
                          fontSize: 12,
                          color: AppColors.secondaryText,
                        ),
                      ),
                    if (cust.preferredConfigurations.isNotEmpty)
                      Text(
                        'Configurations: ${cust.preferredConfigurations.join(', ')}',
                        style: const TextStyle(
                          fontSize: 12,
                          color: AppColors.secondaryText,
                        ),
                      ),
                    if (cust.discussedRequirements.isNotEmpty)
                      Padding(
                        padding: const EdgeInsets.only(top: 4),
                        child: Text(
                          'Requirements: ${cust.discussedRequirements.join('; ')}',
                          style: const TextStyle(fontSize: 12),
                        ),
                      ),
                    if (cust.followUpCommitments.isNotEmpty)
                      Padding(
                        padding: const EdgeInsets.only(top: 4),
                        child: Text(
                          'Follow-up: ${cust.followUpCommitments.first}',
                          style: const TextStyle(
                            fontSize: 12,
                            color: AppColors.primaryBlue,
                          ),
                        ),
                      ),
                    if (cust.latestSummary != null &&
                        cust.latestSummary!.isNotEmpty)
                      Padding(
                        padding: const EdgeInsets.only(top: 6),
                        child: Text(
                          cust.latestSummary!,
                          maxLines: 3,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            fontSize: 12,
                            color: AppColors.secondaryText,
                          ),
                        ),
                      ),
                    if (cust.latestRecordingId != null) ...[
                      const SizedBox(height: 8),
                      OutlinedButton.icon(
                        onPressed: () =>
                            _openRecording(cust.latestRecordingId!),
                        icon: const Icon(Icons.forum_outlined, size: 16),
                        label: const Text('View Latest Conversation'),
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildReviewCenterTab() {
    final items = _findings.where((f) {
      if (f.isInformationalIndicator) return false;
      if (_reviewFilter == 'PENDING_REVIEW') {
        return f.reviewStatus == 'PENDING_REVIEW';
      }
      if (_reviewFilter == 'CONFIRMED') {
        return f.reviewStatus.startsWith('CONFIRMED');
      }
      if (_reviewFilter == 'CLOSED') {
        return f.reviewStatus == 'RESOLVED' ||
            f.reviewStatus == 'FALSE_POSITIVE' ||
            f.reviewStatus == 'AUTHORIZED_DIFFERENCE';
      }
      return true;
    }).toList();

    return RefreshIndicator(
      onRefresh: _loadAll,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                for (final item in const [
                  ('PENDING_REVIEW', 'Pending Review'),
                  ('CONFIRMED', 'Confirmed'),
                  ('CLOSED', 'Closed / Authorized'),
                  ('ALL', 'All Decisions'),
                ])
                  Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ChoiceChip(
                      label: Text(item.$2),
                      selected: _reviewFilter == item.$1,
                      onSelected: (_) =>
                          setState(() => _reviewFilter = item.$1),
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(height: 12),
          if (items.isEmpty)
            const EmptyStateCard(
              icon: Icons.fact_check_outlined,
              title: 'Review Queue Clear',
              badgeText: 'Review Center',
              description:
                  'No findings currently match this administrator review filter.',
            )
          else
            ...items.map(
              (f) => Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: _findingCard(f, showContext: true),
              ),
            ),
        ],
      ),
    );
  }

  Widget _findingCard(UnifiedFindingMobile f, {required bool showContext}) {
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              AppBadge(
                label: f.isInformationalIndicator
                    ? 'Informational Note'
                    : '${f.reviewPriority} Priority',
                tone: f.isInformationalIndicator
                    ? BadgeTone.neutral
                    : f.reviewPriority == 'HIGH'
                        ? BadgeTone.error
                        : BadgeTone.warning,
              ),
              AppBadge(
                label: _formatReviewLabel(f.reviewStatus),
                tone: f.reviewStatus == 'PENDING_REVIEW'
                    ? BadgeTone.warning
                    : BadgeTone.primary,
              ),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            '${_formatCategoryLabel(f.category)} · ${f.recordingTitle}',
            style: const TextStyle(
              fontWeight: FontWeight.w700,
              fontSize: 13.5,
            ),
          ),
          Text(
            '${f.customerName ?? 'Unlinked Customer'} · ${f.employeeName ?? 'Salesperson'}',
            style: const TextStyle(
              fontSize: 12,
              color: AppColors.secondaryText,
            ),
          ),
          if (f.exactQuote != null && f.exactQuote!.isNotEmpty) ...[
            const SizedBox(height: 6),
            Text(
              '"${f.exactQuote!}"',
              style: const TextStyle(
                fontStyle: FontStyle.italic,
                fontSize: 12.5,
              ),
            ),
          ],
          const SizedBox(height: 4),
          Text(
            f.explanation,
            style: const TextStyle(
              fontSize: 12,
              color: AppColors.secondaryText,
            ),
          ),
          if (showContext &&
              f.recommendedAction != null &&
              f.recommendedAction!.isNotEmpty) ...[
            const SizedBox(height: 4),
            Text(
              'Recommended Check: ${f.recommendedAction!}',
              style: const TextStyle(
                fontSize: 12,
                color: AppColors.primaryBlue,
              ),
            ),
          ],
          if (f.adminReviewNotes != null && f.adminReviewNotes!.isNotEmpty) ...[
            const SizedBox(height: 4),
            Text(
              'Admin Note: ${f.adminReviewNotes!}',
              style: const TextStyle(
                fontSize: 11.5,
                color: AppColors.deepNavy,
                fontWeight: FontWeight.w600,
              ),
            ),
          ],
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              OutlinedButton.icon(
                onPressed: () => _openRecording(
                  f.recordingId,
                  initialTab: f.sourceKind == 'PRICE_DISCREPANCY' ? 2 : 1,
                  initialSeekSeconds: f.startSeconds,
                ),
                icon: const Icon(Icons.play_arrow, size: 16),
                label: Text(
                  f.startSeconds != null
                      ? 'Play ${_fmtSec(f.startSeconds!)}'
                      : 'Play Evidence',
                ),
              ),
              OutlinedButton(
                onPressed: () => _openRecording(f.recordingId),
                child: const Text('View Conversation'),
              ),
              if (!f.isInformationalIndicator)
                ElevatedButton(
                  onPressed: () => _reviewUnifiedFinding(f),
                  child: const Text('Review Finding'),
                ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _priceRow(String label, String value, {bool bold = false, Color? tint}) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 2),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(
            label,
            style: const TextStyle(fontSize: 12, color: AppColors.secondaryText),
          ),
          Text(
            value,
            style: TextStyle(
              fontSize: 12.5,
              fontWeight: bold ? FontWeight.w700 : FontWeight.w600,
              color: tint ?? AppColors.primaryText,
            ),
          ),
        ],
      ),
    );
  }

  Widget _statCard(String label, String val, Color tint) {
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            label,
            style: const TextStyle(
              fontSize: 11.5,
              fontWeight: FontWeight.w600,
              color: AppColors.secondaryText,
            ),
          ),
          const SizedBox(height: 6),
          Text(
            val,
            style: TextStyle(
              fontSize: 22,
              fontWeight: FontWeight.w800,
              color: tint,
            ),
          ),
        ],
      ),
    );
  }
}
