import 'dart:async';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../../core/models/ai_models.dart';
import '../../../core/network/api_client.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/utils/formatters.dart';
import '../../../shared/widgets/app_widgets.dart';
import '../../calling/presentation/admin_audio_player_card.dart';

class AdminAiRecordingDetailScreen extends StatefulWidget {
  const AdminAiRecordingDetailScreen({
    super.key,
    required this.api,
    required this.recordingId,
    this.initialTab = 0,
    this.initialSeekSeconds,
    this.audioEngineFactory,
  });

  final ApiClient api;
  final String recordingId;
  final int initialTab; // 0=Transcript, 1=Risk, 2=Price, 3=Pipeline/Report
  final double? initialSeekSeconds;
  final CallingAudioEngine Function()? audioEngineFactory;

  @override
  State<AdminAiRecordingDetailScreen> createState() =>
      _AdminAiRecordingDetailScreenState();
}

class _AdminAiRecordingDetailScreenState
    extends State<AdminAiRecordingDetailScreen>
    with SingleTickerProviderStateMixin {
  late TabController _tabs;
  AiRecordingDetailMobile? _detail;
  PriceVerificationWorkspaceMobile? _priceWs;
  bool _loading = true;
  bool _actionBusy = false;
  String? _error;
  String _search = '';

  // Audio player state
  CallingAudioEngine? _engine;
  StreamSubscription<Duration>? _posSub;
  StreamSubscription<Duration>? _durSub;
  StreamSubscription<bool>? _playSub;
  bool _loadingAudio = false;
  bool _audioLoaded = false;
  bool _isPlaying = false;
  Duration _position = Duration.zero;
  Duration _duration = Duration.zero;
  double _speed = 1.0;
  String? _audioError;
  String? _selectedUnitOverride;

  @override
  void initState() {
    super.initState();
    _tabs = TabController(
      length: 4,
      vsync: this,
      initialIndex: widget.initialTab.clamp(0, 3),
    );
    _loadAll();
  }

  @override
  void dispose() {
    _tabs.dispose();
    _posSub?.cancel();
    _durSub?.cancel();
    _playSub?.cancel();
    _engine?.dispose();
    super.dispose();
  }

  Future<void> _loadAll() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        widget.api.getAiRecordingDetail(widget.recordingId),
        widget.api.getAiPriceWorkspace(widget.recordingId),
      ]);
      if (!mounted) return;
      final det = results[0] as AiRecordingDetailMobile;
      final pw = results[1] as PriceVerificationWorkspaceMobile;
      setState(() {
        _detail = det;
        _priceWs = pw;
        if (det.summary.durationSeconds > 0 && _duration == Duration.zero) {
          _duration =
              Duration(milliseconds: (det.summary.durationSeconds * 1000).round());
        }
      });
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } catch (_) {
      if (mounted) {
        setState(() => _error = 'Failed loading recording details.');
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _ensureAudioLoaded() async {
    if (_audioLoaded || _loadingAudio) return;
    setState(() {
      _loadingAudio = true;
      _audioError = null;
    });
    try {
      final bytes = await widget.api.downloadAiRecordingAudioBytes(
        widget.recordingId,
      );
      final engine =
          widget.audioEngineFactory?.call() ?? DefaultCallingAudioEngine();
      _engine = engine;
      _posSub = engine.onPositionChanged.listen((p) {
        if (mounted) setState(() => _position = p);
      });
      _durSub = engine.onDurationChanged.listen((d) {
        if (mounted && d > Duration.zero) setState(() => _duration = d);
      });
      _playSub = engine.onPlayingChanged.listen((pl) {
        if (mounted) setState(() => _isPlaying = pl);
      });
      await engine.loadBytes(bytes, mimeType: _detail?.mimeType ?? 'audio/wav');
      if (mounted) {
        setState(() => _audioLoaded = true);
      }
      if (widget.initialSeekSeconds != null && widget.initialSeekSeconds! > 0) {
        await engine.seek(
          Duration(milliseconds: (widget.initialSeekSeconds! * 1000).round()),
        );
      }
    } on ApiException catch (err) {
      if (mounted) setState(() => _audioError = err.message);
    } on MissingPluginException {
      if (mounted) {
        setState(
          () => _audioError = 'Audio playback unavailable on this device.',
        );
      }
    } catch (_) {
      if (mounted) setState(() => _audioError = 'Unable to stream audio.');
    } finally {
      if (mounted) setState(() => _loadingAudio = false);
    }
  }

  Future<void> _togglePlay() async {
    await _ensureAudioLoaded();
    final eng = _engine;
    if (eng == null || _audioError != null) return;
    if (_isPlaying) {
      await eng.pause();
    } else {
      await eng.play();
    }
  }

  Future<void> _seekAndPlay(double seconds) async {
    await _ensureAudioLoaded();
    final eng = _engine;
    if (eng == null || _audioError != null) return;
    await eng.seek(Duration(milliseconds: (seconds * 1000).round()));
    if (!_isPlaying) {
      await eng.play();
    }
  }

  Future<void> _cycleSpeed() async {
    const rates = [1.0, 1.25, 1.5, 2.0];
    final next = rates[(rates.indexOf(_speed) + 1) % rates.length];
    setState(() => _speed = next);
    if (_audioLoaded && _engine != null) {
      await _engine!.setSpeed(next);
    }
  }

  Future<void> _runCompletePipeline({bool forceRecompute = false}) async {
    setState(() => _actionBusy = true);
    try {
      await widget.api.runCompleteAiPipeline(
        widget.recordingId,
        forceRecompute: forceRecompute,
      );
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Complete AI analysis pipeline queued.')),
        );
      }
      await _loadAll();
    } on ApiException catch (err) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(err.message)));
      }
    } finally {
      if (mounted) setState(() => _actionBusy = false);
    }
  }

  Future<void> _retryFailedStage(String runId) async {
    setState(() => _actionBusy = true);
    try {
      await widget.api.retryAiPipelineStage(runId);
      await _loadAll();
    } on ApiException catch (err) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(err.message)));
      }
    } finally {
      if (mounted) setState(() => _actionBusy = false);
    }
  }

  Future<void> _confirmPropertyUnit() async {
    final unitId = _selectedUnitOverride;
    if (unitId == null || unitId.isEmpty) return;
    setState(() => _actionBusy = true);
    try {
      await widget.api.confirmAiPropertyMatch(
        recordingId: widget.recordingId,
        propertyUnitId: unitId,
      );
      await _loadAll();
    } on ApiException catch (err) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(err.message)));
      }
    } finally {
      if (mounted) setState(() => _actionBusy = false);
    }
  }

  Future<void> _openReviewModal({
    required String sourceKind,
    required String entityId,
    required String currentStatus,
    String? currentNotes,
  }) async {
    var status = currentStatus == 'PENDING_REVIEW'
        ? (sourceKind == 'PRICE_DISCREPANCY'
            ? 'CONFIRMED_PRICE_DISCREPANCY'
            : 'CONFIRMED_POLICY_CONCERN')
        : currentStatus;
    final ctrl = TextEditingController(text: currentNotes ?? '');
    final ok = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.white,
      builder: (ctx) {
        return StatefulBuilder(
          builder: (ctx, setSheetState) {
            final inset = MediaQuery.of(ctx).viewInsets.bottom;
            final choices = sourceKind == 'PRICE_DISCREPANCY'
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
                    const Text(
                      'Audited Review Decision',
                      style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                    ),
                    const SizedBox(height: 12),
                    DropdownButtonFormField<String>(
                      initialValue:
                          choices.contains(status) ? status : choices.first,
                      isExpanded: true,
                      decoration: const InputDecoration(labelText: 'Decision'),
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
                        labelText:
                            'Administrator Notes (Required when confirming)',
                        border: OutlineInputBorder(),
                      ),
                    ),
                    const SizedBox(height: 14),
                    ElevatedButton(
                      onPressed: () => Navigator.of(ctx).pop(true),
                      child: const Text('Save Decision'),
                    ),
                  ],
                ),
              ),
            );
          },
        );
      },
    );
    final submittedNotes = ctrl.text;
    WidgetsBinding.instance.addPostFrameCallback((_) => ctrl.dispose());
    if (ok == true) {
      try {
        await widget.api.reviewAiFinding(
          recordingId: widget.recordingId,
          entityId: entityId,
          sourceKind: sourceKind,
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

  String _fmtSec(double s) {
    final total = s.floor().clamp(0, 86400);
    final m = (total ~/ 60).toString().padLeft(2, '0');
    final rem = (total % 60).toString().padLeft(2, '0');
    return '$m:$rem';
  }

  @override
  Widget build(BuildContext context) {
    final det = _detail;
    final run = det?.latestPipelineRun;

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: Text(det?.summary.title ?? 'Conversation Review'),
        actions: [
          IconButton(
            tooltip: 'Advanced Recovery Options',
            onPressed: () {
              showModalBottomSheet<void>(
                context: context,
                backgroundColor: AppColors.white,
                builder: (ctx) => Padding(
                  padding: const EdgeInsets.all(20),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      const Text(
                        'Analysis Recovery Options',
                        style: TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      const SizedBox(height: 6),
                      const Text(
                        'Conversations are analyzed automatically after recording delivery. Use these controls only if recovery is needed.',
                        style: TextStyle(
                          fontSize: 12.5,
                          color: AppColors.secondaryText,
                        ),
                      ),
                      const SizedBox(height: 14),
                      if (run?.overallStatus == 'FAILED')
                        ElevatedButton(
                          onPressed: _actionBusy
                              ? null
                              : () {
                                  Navigator.of(ctx).pop();
                                  _retryFailedStage(run!.id);
                                },
                          child: const Text('Retry Failed Analysis Step'),
                        ),
                      const SizedBox(height: 8),
                      OutlinedButton(
                        onPressed: _actionBusy
                            ? null
                            : () {
                                Navigator.of(ctx).pop();
                                _runCompletePipeline(forceRecompute: true);
                              },
                        child: const Text('Re-analyze Conversation'),
                      ),
                    ],
                  ),
                ),
              );
            },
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
          labelColor: AppColors.primaryBlue,
          unselectedLabelColor: AppColors.secondaryText,
          tabs: const [
            Tab(text: 'Transcript'),
            Tab(text: 'Risk'),
            Tab(text: 'Price'),
            Tab(text: 'Summary'),
          ],
        ),
      ),
      body: SafeArea(
        child: _loading && det == null
            ? const Padding(
                padding: EdgeInsets.all(16),
                child: Column(
                  children: [
                    SkeletonBox(height: 110),
                    SizedBox(height: 12),
                    SkeletonBox(height: 220),
                  ],
                ),
              )
            : _error != null && det == null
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
                : Column(
                    children: [
                      // Persistent Secure Audio Player & Pipeline Action Strip
                      Container(
                        color: AppColors.white,
                        padding: const EdgeInsets.fromLTRB(16, 12, 16, 10),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            Row(
                              children: [
                                IconButton.filled(
                                  onPressed: _loadingAudio ? null : _togglePlay,
                                  icon: _loadingAudio
                                      ? const SizedBox(
                                          width: 18,
                                          height: 18,
                                          child: CircularProgressIndicator(
                                            strokeWidth: 2,
                                            color: Colors.white,
                                          ),
                                        )
                                      : Icon(
                                          _isPlaying
                                              ? Icons.pause
                                              : Icons.play_arrow,
                                        ),
                                ),
                                const SizedBox(width: 8),
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      Slider(
                                        value: _position.inMilliseconds
                                            .toDouble()
                                            .clamp(
                                              0,
                                              _duration.inMilliseconds
                                                      .toDouble() >
                                                  0
                                                  ? _duration.inMilliseconds
                                                      .toDouble()
                                                  : 1,
                                            ),
                                        max: _duration.inMilliseconds
                                                    .toDouble() >
                                                0
                                            ? _duration.inMilliseconds
                                                .toDouble()
                                            : 1,
                                        onChanged: (v) async {
                                          await _ensureAudioLoaded();
                                          await _engine?.seek(
                                            Duration(milliseconds: v.round()),
                                          );
                                        },
                                      ),
                                      Row(
                                        mainAxisAlignment:
                                            MainAxisAlignment.spaceBetween,
                                        children: [
                                          Text(
                                            '${_fmtSec(_position.inSeconds.toDouble())} / ${_fmtSec(_duration.inSeconds.toDouble())}',
                                            style: const TextStyle(
                                              fontSize: 11,
                                              color: AppColors.secondaryText,
                                            ),
                                          ),
                                          Text(
                                            '${det?.summary.customerName ?? 'Unlinked'} · ${det?.summary.employeeName ?? 'Staff'}',
                                            style: const TextStyle(
                                              fontSize: 11,
                                              color: AppColors.secondaryText,
                                            ),
                                          ),
                                        ],
                                      ),
                                    ],
                                  ),
                                ),
                                TextButton(
                                  onPressed: _cycleSpeed,
                                  child: Text('${_speed}x'),
                                ),
                              ],
                            ),
                            if (_audioError != null)
                              Padding(
                                padding: const EdgeInsets.only(top: 6),
                                child: AppBanner(
                                  tone: BannerTone.error,
                                  message: _audioError!,
                                ),
                              ),
                            const SizedBox(height: 6),
                            Row(
                              children: [
                                Expanded(
                                  child: AppBadge(
                                    label: run?.overallStatus == 'COMPLETED'
                                        ? 'Analysis Completed'
                                        : run?.overallStatus == 'FAILED'
                                            ? 'Analysis Failed'
                                            : run?.overallStatus == 'NEEDS_ADMIN_INPUT'
                                                ? 'Confirmation Needed'
                                                : run != null
                                                    ? 'Analyzing Conversation'
                                                    : 'Awaiting Analysis',
                                    tone: run?.overallStatus == 'COMPLETED'
                                        ? BadgeTone.success
                                        : run?.overallStatus == 'FAILED'
                                            ? BadgeTone.error
                                            : BadgeTone.primary,
                                  ),
                                ),
                                if (run?.overallStatus == 'FAILED') ...[
                                  const SizedBox(width: 8),
                                  OutlinedButton(
                                    onPressed: _actionBusy
                                        ? null
                                        : () => _retryFailedStage(run!.id),
                                    child: const Text('Retry Analysis'),
                                  ),
                                ],
                              ],
                            ),
                          ],
                        ),
                      ),
                      const Divider(height: 1),
                      Expanded(
                        child: TabBarView(
                          controller: _tabs,
                          children: [
                            _buildTranscriptTab(det!),
                            _buildRiskTab(det),
                            _buildPriceTab(),
                            _buildPipelineTab(det),
                          ],
                        ),
                      ),
                    ],
                  ),
      ),
    );
  }

  Widget _buildTranscriptTab(AiRecordingDetailMobile det) {
    final q = _search.trim().toLowerCase();
    final filtered = q.isEmpty
        ? det.segments
        : det.segments.where((s) => s.text.toLowerCase().contains(q)).toList();

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        TextField(
          decoration: const InputDecoration(
            prefixIcon: Icon(Icons.search),
            hintText: 'Search transcript lines...',
            isDense: true,
          ),
          onChanged: (v) => setState(() => _search = v),
        ),
        const SizedBox(height: 12),
        if (filtered.isEmpty)
          const EmptyStateCard(
            icon: Icons.subtitles_off_outlined,
            title: 'No Transcript Segments Yet',
            badgeText: 'Transcript Pending',
            description:
                'The speaker-separated conversation transcript will appear automatically once analysis finishes.',
          )
        else
          ...filtered.map((s) {
            final speakerTag = s.displayName ??
                (s.assignedRole != null && s.assignedRole != 'UNKNOWN'
                    ? '${s.speakerLabel ?? 'Speaker'} (${s.assignedRole})'
                    : (s.speakerLabel ?? 'Transcript'));
            return Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: InkWell(
                onTap: () => _seekAndPlay(s.startSeconds),
                borderRadius: BorderRadius.circular(AppRadius.md),
                child: AppCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Text(
                            speakerTag,
                            style: const TextStyle(
                              fontSize: 12,
                              fontWeight: FontWeight.w700,
                              color: AppColors.primaryBlue,
                            ),
                          ),
                          AppBadge(
                            label: '${_fmtSec(s.startSeconds)} – ${_fmtSec(s.endSeconds)}',
                            tone: BadgeTone.navy,
                          ),
                        ],
                      ),
                      const SizedBox(height: 6),
                      Text(
                        s.text,
                        style: const TextStyle(
                          fontSize: 13.5,
                          height: 1.4,
                          color: AppColors.primaryText,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            );
          }),
      ],
    );
  }

  Widget _buildRiskTab(AiRecordingDetailMobile det) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        if (det.analysisOverview != null) ...[
          AppCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Conversation Summary',
                  style: TextStyle(fontSize: 14, fontWeight: FontWeight.w700),
                ),
                const SizedBox(height: 6),
                Text(
                  det.analysisOverview!,
                  style: const TextStyle(fontSize: 13, color: AppColors.primaryText),
                ),
              ],
            ),
          ),
          const SizedBox(height: 12),
        ],
        if (det.analysisFindings.isEmpty)
          const EmptyStateCard(
            icon: Icons.verified_user_outlined,
            title: 'No Policy Concerns Flagged',
            badgeText: 'Compliance Review',
            description: 'No contextual compliance risks flagged for this recording.',
          )
        else
          ...det.analysisFindings.map(
            (f) => Padding(
              padding: const EdgeInsets.only(bottom: 12),
              child: AppCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        AppBadge(
                          label: '${f.reviewPriority} · ${f.category.replaceAll('_', ' ')}',
                          tone: f.reviewPriority == 'HIGH'
                              ? BadgeTone.error
                              : BadgeTone.warning,
                        ),
                        AppBadge(
                          label: f.reviewStatus.replaceAll('_', ' '),
                          tone: BadgeTone.primary,
                        ),
                      ],
                    ),
                    const SizedBox(height: 8),
                    Text(
                      '"${f.exactQuote}"',
                      style: const TextStyle(
                        fontStyle: FontStyle.italic,
                        fontSize: 13,
                        color: AppColors.primaryText,
                      ),
                    ),
                    const SizedBox(height: 6),
                    Text(
                      f.reason,
                      style: const TextStyle(
                        fontSize: 12.5,
                        color: AppColors.secondaryText,
                      ),
                    ),
                    const SizedBox(height: 10),
                    Row(
                      children: [
                        OutlinedButton.icon(
                          onPressed: () => _seekAndPlay(f.startSeconds),
                          icon: const Icon(Icons.play_arrow, size: 16),
                          label: Text('Play ${_fmtSec(f.startSeconds)}'),
                        ),
                        const SizedBox(width: 8),
                        ElevatedButton(
                          onPressed: () => _openReviewModal(
                            sourceKind: 'ANALYSIS_CONCERN',
                            entityId: f.id,
                            currentStatus: f.reviewStatus,
                            currentNotes: f.adminReviewNotes,
                          ),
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
    );
  }

  Widget _buildPriceTab() {
    final pw = _priceWs;
    if (pw == null) {
      return const Center(child: Text('No price verification loaded.'));
    }
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        if (pw.overallOutcome != null) ...[
          AppBanner(
            tone: pw.overallOutcome == 'PRICE_MATCHED'
                ? BannerTone.success
                : BannerTone.warning,
            title: 'Price Outcome: ${pw.overallOutcome!.replaceAll('_', ' ')}',
            message: 'Matching Status: ${pw.matchingStatus ?? 'UNKNOWN'}',
          ),
          const SizedBox(height: 12),
        ],
        if (pw.candidates.isNotEmpty) ...[
          AppCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Confirm Matched Property Unit',
                  style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700),
                ),
                const SizedBox(height: 8),
                DropdownButtonFormField<String>(
                  initialValue: _selectedUnitOverride,
                  hint: const Text('Select property unit to confirm'),
                  items: pw.candidates
                      .map(
                        (c) => DropdownMenuItem(
                          value: c.propertyUnitId,
                          child: Text(
                            '${c.projectName} · ${c.wingCode}-${c.unitNumber} (${formatINR(c.approvedTotalPrice)})',
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                      )
                      .toList(),
                  onChanged: (v) => setState(() => _selectedUnitOverride = v),
                ),
                const SizedBox(height: 10),
                ElevatedButton(
                  onPressed:
                      _selectedUnitOverride == null || _actionBusy
                          ? null
                          : _confirmPropertyUnit,
                  child: const Text('Confirm Unit & Re-Verify'),
                ),
              ],
            ),
          ),
          const SizedBox(height: 12),
        ],
        if (pw.findings.isEmpty)
          const EmptyStateCard(
            icon: Icons.real_estate_agent_outlined,
            title: 'No Price Verification Findings Yet',
            badgeText: 'Ledger Audit',
            description:
                'Discussed prices are automatically compared against builder-approved pricing once analysis completes.',
          )
        else
          ...pw.findings.map(
            (pf) => Padding(
              padding: const EdgeInsets.only(bottom: 12),
              child: AppCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        AppBadge(
                          label: pf.outcome.replaceAll('_', ' '),
                          tone: pf.outcome == 'PRICE_MATCHED'
                              ? BadgeTone.success
                              : BadgeTone.error,
                        ),
                        AppBadge(
                          label: pf.reviewStatus.replaceAll('_', ' '),
                          tone: BadgeTone.primary,
                        ),
                      ],
                    ),
                    if (pf.propertyDisplayLabel != null) ...[
                      const SizedBox(height: 6),
                      Text(
                        pf.propertyDisplayLabel!,
                        style: const TextStyle(
                          fontWeight: FontWeight.w700,
                          fontSize: 13,
                        ),
                      ),
                    ],
                    const SizedBox(height: 6),
                    Text(
                      'Quoted: ${formatINR(pf.quotedAmount)} · Approved Expected: ${formatINR(pf.expectedDealValue)} · Diff: ${formatINR(pf.unexplainedDifference)}',
                      style: const TextStyle(fontSize: 12.5),
                    ),
                    const SizedBox(height: 6),
                    Text(
                      pf.explanation,
                      style: const TextStyle(
                        fontSize: 12.5,
                        color: AppColors.secondaryText,
                      ),
                    ),
                    const SizedBox(height: 10),
                    Row(
                      children: [
                        if (pf.startSeconds != null)
                          OutlinedButton.icon(
                            onPressed: () => _seekAndPlay(pf.startSeconds!),
                            icon: const Icon(Icons.play_arrow, size: 16),
                            label: Text('Play ${_fmtSec(pf.startSeconds!)}'),
                          ),
                        const SizedBox(width: 8),
                        ElevatedButton(
                          onPressed: () => _openReviewModal(
                            sourceKind: 'PRICE_DISCREPANCY',
                            entityId: pf.id,
                            currentStatus: pf.reviewStatus,
                            currentNotes: pf.adminReviewNotes,
                          ),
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
    );
  }

  Widget _buildPipelineTab(AiRecordingDetailMobile det) {
    final run = det.latestPipelineRun;
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        if (det.reportSummary != null) ...[
          AppCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Unified Report v${det.reportVersion ?? 1}',
                  style: const TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 6),
                Text(
                  det.reportSummary!,
                  style: const TextStyle(fontSize: 13),
                ),
              ],
            ),
          ),
          const SizedBox(height: 12),
        ],
        if (run == null)
          const EmptyStateCard(
            icon: Icons.summarize_outlined,
            title: 'Awaiting Automatic Analysis',
            badgeText: 'Summary Pending',
            description:
                'BuildGuard automatically transcribes, reviews compliance, and verifies pricing once the call recording arrives.',
          )
        else
          ...run.stages.map(
            (st) => Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: AppCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Text(
                          '${st.stageOrder}. ${st.stageName.replaceAll('_', ' ')}',
                          style: const TextStyle(
                            fontSize: 13,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        AppBadge(
                          label: st.reusedFromCache
                              ? 'Reused Cached'
                              : st.status.replaceAll('_', ' '),
                          tone: (st.status == 'COMPLETED' ||
                                  st.status == 'REUSED_CACHED')
                              ? BadgeTone.success
                              : st.status == 'FAILED'
                                  ? BadgeTone.error
                                  : BadgeTone.primary,
                        ),
                      ],
                    ),
                    if (st.durationSeconds != null)
                      Padding(
                        padding: const EdgeInsets.only(top: 4),
                        child: Text(
                          'Duration: ${st.durationSeconds!.toStringAsFixed(2)}s · Retries: ${st.retryCount}',
                          style: const TextStyle(
                            fontSize: 11.5,
                            color: AppColors.secondaryText,
                          ),
                        ),
                      ),
                    if (st.errorMessage != null || st.warningMessage != null)
                      Padding(
                        padding: const EdgeInsets.only(top: 4),
                        child: Text(
                          st.errorMessage ?? st.warningMessage!,
                          style: TextStyle(
                            fontSize: 11.5,
                            color: st.errorMessage != null
                                ? AppColors.error
                                : AppColors.warning,
                          ),
                        ),
                      ),
                  ],
                ),
              ),
            ),
          ),
      ],
    );
  }
}
