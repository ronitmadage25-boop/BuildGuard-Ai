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
  final int initialTab; // 0=Overview, 1=Recordings, 2=Findings, 3=Notifications, 4=Queue&Health
  final CallingAudioEngine Function()? audioEngineFactory;

  @override
  State<AdminAiCenterScreen> createState() => _AdminAiCenterScreenState();
}

class _AdminAiCenterScreenState extends State<AdminAiCenterScreen>
    with SingleTickerProviderStateMixin {
  late TabController _tabs;
  UnifiedIntelligenceOverviewMobile? _overview;
  List<AiRecordingSummaryMobile> _recordings = const [];
  List<UnifiedFindingMobile> _findings = const [];
  PaginatedNotificationsMobile? _notifications;
  ProcessingQueueMobile? _queue;
  AiSystemStatusMobile? _sysStatus;

  bool _loading = true;
  bool _busyAction = false;
  String? _error;
  String _searchQuery = '';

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

  Future<void> _loadAll() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final res = await Future.wait([
        widget.api.getAiIntelligenceOverview(),
        widget.api.listAiRecordings(search: _searchQuery.trim(), pageSize: 30),
        widget.api.listUnifiedFindings(pageSize: 30),
        widget.api.listAiNotifications(limit: 40),
        widget.api.getAiProcessingQueue(),
        widget.api.getAiSystemStatus(),
      ]);
      if (!mounted) return;
      setState(() {
        _overview = res[0] as UnifiedIntelligenceOverviewMobile;
        _recordings = (res[1] as PaginatedList<AiRecordingSummaryMobile>).items;
        _findings = (res[2] as PaginatedList<UnifiedFindingMobile>).items;
        _notifications = res[3] as PaginatedNotificationsMobile;
        _queue = res[4] as ProcessingQueueMobile;
        _sysStatus = res[5] as AiSystemStatusMobile;
      });
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } catch (_) {
      if (mounted) setState(() => _error = 'Failed loading AI Intelligence.');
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

  Future<void> _runPipelineOnRecording(String recId) async {
    setState(() => _busyAction = true);
    try {
      await widget.api.runCompleteAiPipeline(recId);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Complete AI analysis pipeline started.')),
        );
      }
      await _loadAll();
    } on ApiException catch (err) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(err.message)));
      }
    } finally {
      if (mounted) setState(() => _busyAction = false);
    }
  }

  Future<void> _reviewUnifiedFinding(UnifiedFindingMobile f) async {
    var status = f.sourceKind == 'PRICE_DISCREPANCY'
        ? 'CONFIRMED_PRICE_DISCREPANCY'
        : 'CONFIRMED_POLICY_CONCERN';
    final ctrl = TextEditingController(text: f.adminReviewNotes ?? '');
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
          return Padding(
            padding: EdgeInsets.fromLTRB(20, 20, 20, 20 + inset),
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    'Review Finding · ${f.recordingTitle}',
                    style: const TextStyle(
                      fontSize: 16,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  const SizedBox(height: 12),
                  DropdownButtonFormField<String>(
                    initialValue: status,
                    isExpanded: true,
                    items: choices
                        .map(
                          (c) => DropdownMenuItem(
                            value: c,
                            child: Text(
                              c.replaceAll('_', ' '),
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                        )
                        .toList(),
                    onChanged: (v) {
                      if (v != null) setSheetState(() => status = v);
                    },
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: ctrl,
                    maxLines: 3,
                    decoration: const InputDecoration(
                      labelText: 'Administrator Review Notes',
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 14),
                  ElevatedButton(
                    onPressed: () => Navigator.of(ctx).pop(true),
                    child: const Text('Submit Review'),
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
        await _loadAll();
      } on ApiException catch (err) {
        if (mounted) {
          ScaffoldMessenger.of(context)
              .showSnackBar(SnackBar(content: Text(err.message)));
        }
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final unread = _notifications?.unreadCount ?? 0;

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: const Text('AI Intelligence Center'),
        actions: [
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
            const Tab(text: 'Recordings'),
            const Tab(text: 'Findings'),
            Tab(text: unread > 0 ? 'Alerts ($unread)' : 'Alerts'),
            const Tab(text: 'Pipeline & Health'),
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
                      _buildRecordingsTab(),
                      _buildFindingsTab(),
                      _buildNotificationsTab(),
                      _buildSystemQueueTab(),
                    ],
                  ),
      ),
    );
  }

  Widget _buildOverviewTab() {
    final ov = _overview;
    if (ov == null) return const SizedBox.shrink();
    final cats = ov.findingsByCategory.where((c) => c.count > 0).toList();

    return RefreshIndicator(
      onRefresh: _loadAll,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Row(
            children: [
              Expanded(
                child: _statCard(
                  'Analyzed Calls',
                  '${ov.analyzedRecordings}/${ov.totalAuthorizedRecordings}',
                  AppColors.primaryBlue,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _statCard(
                  'Active Jobs',
                  '${ov.currentlyProcessingRecordings}',
                  AppColors.warning,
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
                  AppColors.warning,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _statCard(
                  'High-Priority Flags',
                  '${ov.highPriorityFindings}',
                  AppColors.error,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: _statCard(
                  'Price Discrepancies',
                  '${ov.priceDiscrepancyCount}',
                  AppColors.deepNavy,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _statCard(
                  'Completed Reports',
                  '${ov.completedAiReports}',
                  AppColors.success,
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
                  'Findings by Category',
                  style: TextStyle(fontSize: 14.5, fontWeight: FontWeight.w700),
                ),
                const SizedBox(height: 12),
                if (cats.isEmpty)
                  const Text(
                    'No contextual findings flagged yet.',
                    style: TextStyle(fontSize: 12.5, color: AppColors.secondaryText),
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
                            sideTitles: SideTitles(showTitles: true, reservedSize: 28),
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

  Widget _buildRecordingsTab() {
    return RefreshIndicator(
      onRefresh: _loadAll,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          const AppBanner(
            tone: BannerTone.info,
            title: 'Audio Uploads via Admin Web Studio',
            message:
                'To upload new authorized audio files (MP3/WAV/M4A), use the BuildGuard Admin Web AI Intelligence Center. All uploaded recordings appear here for mobile review and pipeline control.',
          ),
          const SizedBox(height: 10),
          TextField(
            decoration: const InputDecoration(
              prefixIcon: Icon(Icons.search),
              hintText: 'Search recordings...',
              isDense: true,
            ),
            onSubmitted: (v) {
              _searchQuery = v;
              _loadAll();
            },
          ),
          const SizedBox(height: 12),
          if (_recordings.isEmpty)
            const EmptyStateCard(
              icon: Icons.mic_none_outlined,
              title: 'No Recordings Found',
              badgeText: 'Recording Library',
              description: 'No authorized recordings match your search.',
            )
          else
            ..._recordings.map(
              (rec) => Padding(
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
                              rec.title,
                              style: const TextStyle(
                                fontSize: 14,
                                fontWeight: FontWeight.w700,
                              ),
                            ),
                          ),
                          AppBadge(
                            label:
                                '${rec.pipelineStatus.replaceAll('_', ' ')} (${rec.pipelineCompletedStages}/${rec.pipelineTotalStages})',
                            tone: rec.pipelineStatus == 'COMPLETED'
                                ? BadgeTone.success
                                : rec.pipelineStatus == 'FAILED'
                                    ? BadgeTone.error
                                    : BadgeTone.primary,
                          ),
                        ],
                      ),
                      const SizedBox(height: 4),
                      Text(
                        '${rec.durationSeconds.toStringAsFixed(0)}s · ${rec.customerName ?? 'Unlinked Customer'} · ${rec.employeeName ?? 'Staff'}',
                        style: const TextStyle(
                          fontSize: 12,
                          color: AppColors.secondaryText,
                        ),
                      ),
                      const SizedBox(height: 8),
                      Row(
                        children: [
                          OutlinedButton.icon(
                            onPressed: () => _openRecording(rec.id),
                            icon: const Icon(Icons.open_in_new, size: 16),
                            label: const Text('Open Workspace'),
                          ),
                          const SizedBox(width: 8),
                          ElevatedButton.icon(
                            onPressed: _busyAction ||
                                    rec.pipelineStatus == 'QUEUED' ||
                                    rec.pipelineStatus == 'PROCESSING'
                                ? null
                                : () => _runPipelineOnRecording(rec.id),
                            icon: const Icon(Icons.auto_awesome, size: 16),
                            label: const Text('Run Complete AI'),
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

  Widget _buildFindingsTab() {
    return RefreshIndicator(
      onRefresh: _loadAll,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (_findings.isEmpty)
            const EmptyStateCard(
              icon: Icons.fact_check_outlined,
              title: 'No Pending Review Items',
              badgeText: 'Review Center',
              description:
                  'Flagged contextual concerns, price variances, and quality alerts appear here.',
            )
          else
            ..._findings.map(
              (f) => Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: AppCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          AppBadge(
                            label: f.isInformationalIndicator
                                ? 'Informational'
                                : '${f.reviewPriority} Concern',
                            tone: f.isInformationalIndicator
                                ? BadgeTone.neutral
                                : f.reviewPriority == 'HIGH'
                                    ? BadgeTone.error
                                    : BadgeTone.warning,
                          ),
                          AppBadge(
                            label: f.reviewStatus.replaceAll('_', ' '),
                            tone: BadgeTone.primary,
                          ),
                        ],
                      ),
                      const SizedBox(height: 6),
                      Text(
                        '${f.category.replaceAll('_', ' ')} · ${f.recordingTitle}',
                        style: const TextStyle(
                          fontWeight: FontWeight.w700,
                          fontSize: 13.5,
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
                      if (f.quotedAmountInr != null ||
                          f.expectedAmountInr != null) ...[
                        const SizedBox(height: 4),
                        Text(
                          'Quoted ${formatINR(f.quotedAmountInr)} vs Expected ${formatINR(f.expectedAmountInr)}',
                          style: const TextStyle(
                            fontSize: 12,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ],
                      const SizedBox(height: 8),
                      Row(
                        children: [
                          OutlinedButton.icon(
                            onPressed: () => _openRecording(
                              f.recordingId,
                              initialTab: f.sourceKind == 'PRICE_DISCREPANCY'
                                  ? 2
                                  : 1,
                              initialSeekSeconds: f.startSeconds,
                            ),
                            icon: const Icon(Icons.play_arrow, size: 16),
                            label: const Text('Play Evidence'),
                          ),
                          const SizedBox(width: 8),
                          if (!f.isInformationalIndicator)
                            ElevatedButton(
                              onPressed: () => _reviewUnifiedFinding(f),
                              child: const Text('Review'),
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

  Widget _buildNotificationsTab() {
    final notes = _notifications?.items ?? const <AdminNotificationMobile>[];
    return RefreshIndicator(
      onRefresh: _loadAll,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if ((_notifications?.unreadCount ?? 0) > 0)
            Align(
              alignment: Alignment.centerRight,
              child: TextButton(
                onPressed: () async {
                  await widget.api.markAllAiNotificationsRead();
                  await _loadAll();
                },
                child: const Text('Mark all as read'),
              ),
            ),
          if (notes.isEmpty)
            const EmptyStateCard(
              icon: Icons.notifications_none,
              title: 'No AI Notifications',
              badgeText: 'Up to Date',
              description:
                  'Completion, high-priority finding, price discrepancy, and pipeline alerts appear here.',
            )
          else
            ...notes.map(
              (n) => Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: InkWell(
                  onTap: () async {
                    if (!n.isRead) {
                      await widget.api.markAiNotificationRead(n.id);
                    }
                    if (!mounted) return;
                    if (n.audioRecordingId != null) {
                      _openRecording(n.audioRecordingId!);
                    } else {
                      await _loadAll();
                    }
                  },
                  child: AppCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Expanded(
                              child: Text(
                                n.title,
                                style: TextStyle(
                                  fontWeight: n.isRead
                                      ? FontWeight.w500
                                      : FontWeight.w700,
                                  fontSize: 13.5,
                                ),
                              ),
                            ),
                            AppBadge(
                              label: n.severity,
                              tone: n.severity == 'HIGH'
                                  ? BadgeTone.error
                                  : n.severity == 'MEDIUM'
                                      ? BadgeTone.warning
                                      : BadgeTone.primary,
                            ),
                          ],
                        ),
                        const SizedBox(height: 4),
                        Text(
                          n.message,
                          style: const TextStyle(
                            fontSize: 12.5,
                            color: AppColors.secondaryText,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }

  Widget _buildSystemQueueTab() {
    final sys = _sysStatus;
    final runs = [
      ...?_queue?.activeRuns,
      ...?_queue?.recentRuns,
    ];

    return RefreshIndicator(
      onRefresh: _loadAll,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (sys != null) ...[
            AppBanner(
              tone: sys.overallHealth == 'HEALTHY'
                  ? BannerTone.success
                  : BannerTone.warning,
              title: 'Local AI Stack: ${sys.overallHealth}',
              message:
                  'Queued/Active Jobs: ${sys.totalQueueLength} · Failed Jobs: ${sys.failedJobsTotal}',
            ),
            const SizedBox(height: 12),
            ...sys.engines.map(
              (e) => Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: AppCard(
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
                        tone: e.available ? BadgeTone.success : BadgeTone.error,
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ],
          const SizedBox(height: 12),
          const Text(
            'Recent AI Pipeline Runs',
            style: TextStyle(fontSize: 14.5, fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 8),
          if (runs.isEmpty)
            const Text(
              'No pipeline runs queued yet.',
              style: TextStyle(fontSize: 12.5, color: AppColors.secondaryText),
            )
          else
            ...runs.map(
              (r) => Padding(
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
                              r.recordingTitle ?? r.audioRecordingId,
                              style: const TextStyle(
                                fontWeight: FontWeight.w700,
                                fontSize: 13.5,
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
                      const SizedBox(height: 6),
                      Row(
                        children: [
                          OutlinedButton(
                            onPressed: () =>
                                _openRecording(r.audioRecordingId, initialTab: 3),
                            child: const Text('View Stages'),
                          ),
                          const SizedBox(width: 8),
                          if (r.overallStatus == 'FAILED')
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
                                      await _loadAll();
                                    },
                              child: const Text('Retry Stage'),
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
