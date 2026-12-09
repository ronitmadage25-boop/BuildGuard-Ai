import 'dart:async';

import 'package:audioplayers/audioplayers.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../../core/models/calling_models.dart';
import '../../../core/network/api_client.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/utils/formatters.dart';
import '../../../shared/widgets/app_widgets.dart';

abstract class CallingAudioEngine {
  Stream<Duration> get onPositionChanged;
  Stream<Duration> get onDurationChanged;
  Stream<bool> get onPlayingChanged;
  Future<void> loadBytes(Uint8List bytes, {String? mimeType});
  Future<void> play();
  Future<void> pause();
  Future<void> seek(Duration position);
  Future<void> setSpeed(double rate);
  Future<void> dispose();
}

class DefaultCallingAudioEngine implements CallingAudioEngine {
  DefaultCallingAudioEngine() : _player = AudioPlayer() {
    _stateSub = _player.onPlayerStateChanged.listen((state) {
      _playingController.add(state == PlayerState.playing);
    });
  }

  final AudioPlayer _player;
  final _playingController = StreamController<bool>.broadcast();
  StreamSubscription<PlayerState>? _stateSub;

  @override
  Stream<Duration> get onPositionChanged => _player.onPositionChanged;

  @override
  Stream<Duration> get onDurationChanged => _player.onDurationChanged;

  @override
  Stream<bool> get onPlayingChanged => _playingController.stream;

  @override
  Future<void> loadBytes(Uint8List bytes, {String? mimeType}) async {
    await _player.setSource(BytesSource(bytes, mimeType: mimeType));
  }

  @override
  Future<void> play() async => _player.resume();

  @override
  Future<void> pause() async => _player.pause();

  @override
  Future<void> seek(Duration position) async => _player.seek(position);

  @override
  Future<void> setSpeed(double rate) async => _player.setPlaybackRate(rate);

  @override
  Future<void> dispose() async {
    await _stateSub?.cancel();
    await _playingController.close();
    await _player.dispose();
  }
}

class AdminRecordingPlayerCard extends StatefulWidget {
  const AdminRecordingPlayerCard({
    super.key,
    required this.api,
    required this.callId,
    required this.recording,
    required this.isSimulated,
    required this.onUpdated,
    this.audioEngineFactory,
  });

  final ApiClient api;
  final String callId;
  final CallRecordingSummaryItem recording;
  final bool isSimulated;
  final Future<void> Function() onUpdated;
  final CallingAudioEngine Function()? audioEngineFactory;

  @override
  State<AdminRecordingPlayerCard> createState() =>
      _AdminRecordingPlayerCardState();
}

class _AdminRecordingPlayerCardState extends State<AdminRecordingPlayerCard> {
  CallingAudioEngine? _engine;
  StreamSubscription<Duration>? _posSub;
  StreamSubscription<Duration>? _durSub;
  StreamSubscription<bool>? _playSub;

  bool _loadingAudio = false;
  bool _audioLoaded = false;
  bool _isPlaying = false;
  bool _retrying = false;
  bool _deleting = false;
  Duration _position = Duration.zero;
  Duration _duration = Duration.zero;
  double _speed = 1.0;
  String? _error;

  @override
  void initState() {
    super.initState();
    if (widget.recording.durationSeconds != null) {
      _duration = Duration(seconds: widget.recording.durationSeconds!);
    }
  }

  @override
  void dispose() {
    _posSub?.cancel();
    _durSub?.cancel();
    _playSub?.cancel();
    _engine?.dispose();
    super.dispose();
  }

  Future<void> _ensureEngineLoaded() async {
    if (_audioLoaded) return;
    setState(() {
      _loadingAudio = true;
      _error = null;
    });

    try {
      final bytes = await widget.api.downloadCallRecordingBytes(widget.callId);
      final engine =
          widget.audioEngineFactory?.call() ?? DefaultCallingAudioEngine();
      _engine = engine;
      _posSub = engine.onPositionChanged.listen((pos) {
        if (mounted) setState(() => _position = pos);
      });
      _durSub = engine.onDurationChanged.listen((dur) {
        if (mounted && dur > Duration.zero) setState(() => _duration = dur);
      });
      _playSub = engine.onPlayingChanged.listen((playing) {
        if (mounted) setState(() => _isPlaying = playing);
      });

      await engine.loadBytes(bytes, mimeType: widget.recording.mimeType);
      if (mounted) {
        setState(() {
          _audioLoaded = true;
          if (_duration == Duration.zero) {
            _duration = const Duration(seconds: 1);
          }
        });
      }
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } on MissingPluginException {
      if (mounted) {
        setState(
          () => _error =
              'Audio device channel unavailable on this host environment.',
        );
      }
    } catch (_) {
      if (mounted) {
        setState(() => _error = 'Failed to initialize secure audio playback.');
      }
    } finally {
      if (mounted) setState(() => _loadingAudio = false);
    }
  }

  Future<void> _togglePlayPause() async {
    if (!_audioLoaded) {
      await _ensureEngineLoaded();
      if (!_audioLoaded) return;
    }
    try {
      if (_isPlaying) {
        await _engine?.pause();
      } else {
        await _engine?.setSpeed(_speed);
        await _engine?.play();
      }
    } catch (_) {
      if (mounted) {
        setState(() => _error = 'Playback action failed.');
      }
    }
  }

  Future<void> _retryProviderDownload() async {
    setState(() {
      _retrying = true;
      _error = null;
    });
    try {
      await widget.api.retryRecordingDownload(widget.callId);
      await widget.onUpdated();
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } finally {
      if (mounted) setState(() => _retrying = false);
    }
  }

  Future<void> _deleteRecording() async {
    final reasonCtrl = TextEditingController(
      text: 'Compliance & retention removal',
    );
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Delete Call Recording?'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'Permanently deletes the audio file from storage. Audit logs are retained.',
              style: TextStyle(fontSize: 12.5),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: reasonCtrl,
              decoration: const InputDecoration(labelText: 'Deletion Reason'),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: const Text('Cancel'),
          ),
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            child: const Text(
              'Delete',
              style: TextStyle(color: AppColors.error),
            ),
          ),
        ],
      ),
    );
    if (ok != true || !mounted) return;

    setState(() {
      _deleting = true;
      _error = null;
    });
    try {
      await widget.api.deleteCallRecording(
        callId: widget.callId,
        reason: reasonCtrl.text.trim().isEmpty
            ? 'Administrator deletion'
            : reasonCtrl.text.trim(),
      );
      await widget.onUpdated();
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } finally {
      if (mounted) setState(() => _deleting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final rec = widget.recording;
    final maxMs = _duration.inMilliseconds > 0
        ? _duration.inMilliseconds.toDouble()
        : 1000.0;
    final posMs = _position.inMilliseconds.toDouble().clamp(0.0, maxMs);

    return AppCard(
      color: AppColors.background,
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Wrap(
            spacing: 8,
            runSpacing: 6,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              const Icon(Icons.volume_up_outlined,
                  size: 18, color: AppColors.primaryBlue),
              const Text(
                'Call Recording',
                style: TextStyle(fontSize: 14.5, fontWeight: FontWeight.w700),
              ),
              AppBadge(
                label: rec.status,
                tone: rec.status == 'AVAILABLE'
                    ? BadgeTone.success
                    : rec.status == 'FAILED_DOWNLOAD'
                        ? BadgeTone.error
                        : BadgeTone.neutral,
              ),
              if (widget.isSimulated)
                const AppBadge(
                  label: 'Simulated Audio',
                  tone: BadgeTone.warning,
                ),
            ],
          ),
          const SizedBox(height: 10),
          if (_error != null) ...[
            AppBanner(tone: BannerTone.error, message: _error!),
            const SizedBox(height: 10),
          ],
          if (rec.status == 'DELETED')
            AppBanner(
              tone: BannerTone.warning,
              title: 'Recording Deleted',
              message:
                  'Removed ${formatDateTime(rec.deletedAt)} (${rec.deletionReason ?? 'Retention removal'}).',
            )
          else if (rec.status == 'FAILED_DOWNLOAD')
            AppBanner(
              tone: BannerTone.error,
              title: 'Recording Retrieval Failed',
              message:
                  'Attempts: ${rec.downloadAttempts}. ${rec.lastError ?? ''}',
              action: TextButton(
                onPressed: _retrying ? null : _retryProviderDownload,
                child: Text(_retrying ? 'Retrying...' : 'Retry'),
              ),
            )
          else if (rec.status == 'AVAILABLE') ...[
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: AppColors.white,
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: AppColors.border),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(
                    children: [
                      ElevatedButton.icon(
                        onPressed: _loadingAudio ? null : _togglePlayPause,
                        icon: _loadingAudio
                            ? const SizedBox(
                                width: 16,
                                height: 16,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2,
                                  color: AppColors.white,
                                ),
                              )
                            : Icon(
                                _isPlaying ? Icons.pause : Icons.play_arrow,
                                size: 18,
                              ),
                        label: Text(
                          _loadingAudio
                              ? 'Loading'
                              : _isPlaying
                                  ? 'Pause'
                                  : 'Play',
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Slider(
                          value: posMs,
                          min: 0,
                          max: maxMs,
                          onChanged: _audioLoaded
                              ? (v) => _engine?.seek(
                                    Duration(milliseconds: v.round()),
                                  )
                              : null,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 6),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: List.generate(26, (idx) {
                      final ratio = maxMs > 0 ? posMs / maxMs : 0.0;
                      final active = idx / 26 <= ratio && _audioLoaded;
                      final h = 6.0 + ((idx * 11) % 18);
                      return Container(
                        width: 4,
                        height: h,
                        decoration: BoxDecoration(
                          color: active
                              ? AppColors.primaryBlue
                              : const Color(0xFFCBD5E1),
                          borderRadius: BorderRadius.circular(999),
                        ),
                      );
                    }),
                  ),
                  const SizedBox(height: 4),
                  const Text(
                    'Decorative audio bar · Admin playback verified by Bearer auth',
                    style: TextStyle(
                      fontSize: 10.5,
                      color: AppColors.secondaryText,
                    ),
                  ),
                  const SizedBox(height: 8),
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '${formatDurationSeconds(_position.inSeconds)} / ${formatDurationSeconds(_duration.inSeconds)}',
                        style: const TextStyle(
                          fontSize: 11.5,
                          color: AppColors.secondaryText,
                        ),
                      ),
                      const SizedBox(height: 8),
                      Wrap(
                        spacing: 6,
                        runSpacing: 6,
                        children: [0.75, 1.0, 1.25, 1.5, 2.0].map((rate) {
                          return ChoiceChip(
                            label: Text('${rate}x'),
                            selected: _speed == rate,
                            onSelected: (_) async {
                              setState(() => _speed = rate);
                              await _engine?.setSpeed(rate);
                            },
                          );
                        }).toList(),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  Align(
                    alignment: Alignment.centerRight,
                    child: TextButton.icon(
                      onPressed: _deleting ? null : _deleteRecording,
                      icon: const Icon(
                        Icons.delete_outline,
                        size: 16,
                        color: AppColors.error,
                      ),
                      label: Text(
                        _deleting ? 'Deleting...' : 'Delete Recording',
                        style: const TextStyle(color: AppColors.error),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ] else
            const AppBanner(
              tone: BannerTone.info,
              message: 'Recording has not been delivered yet.',
            ),
          const SizedBox(height: 10),
          Text(
            'Format: ${rec.mimeType ?? '—'} · Size: ${formatBytesCompact(rec.sizeBytes)} · Channels: ${rec.recordingChannels ?? '—'}',
            style: const TextStyle(fontSize: 11.5, color: AppColors.secondaryText),
          ),
          Text(
            'Conversation Analysis: ${rec.aiAnalysisStatus == 'AVAILABLE' || rec.aiAnalysisStatus == 'COMPLETED' ? 'Ready' : rec.aiAnalysisStatus.replaceAll('PENDING_PHASE_6', 'Awaiting Analysis').replaceAll('_', ' ')}',
            style: const TextStyle(fontSize: 11.5, color: AppColors.secondaryText),
          ),
        ],
      ),
    );
  }
}
