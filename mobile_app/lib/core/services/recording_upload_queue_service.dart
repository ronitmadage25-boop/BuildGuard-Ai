import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../network/api_client.dart';
import 'native_call_recorder_service.dart';

enum RecordingUploadStage {
  pending,
  uploading,
  submitted,
  failed,
}

class PendingRecordingUpload {
  const PendingRecordingUpload({
    required this.businessCallId,
    required this.customerName,
    required this.filePath,
    required this.sha256Checksum,
    required this.durationSeconds,
    required this.sizeBytes,
    required this.recordedAtIso,
    required this.stage,
    this.attemptCount = 0,
    this.lastError,
    this.pipelineStatus,
  });

  final String businessCallId;
  final String customerName;
  final String filePath;
  final String sha256Checksum;
  final int durationSeconds;
  final int sizeBytes;
  final String recordedAtIso;
  final RecordingUploadStage stage;
  final int attemptCount;
  final String? lastError;
  final String? pipelineStatus;

  String get userStatusLabel => switch (stage) {
        RecordingUploadStage.pending => 'Upload Pending',
        RecordingUploadStage.uploading => 'Uploading',
        RecordingUploadStage.submitted => 'Recording Submitted',
        RecordingUploadStage.failed => 'Upload Failed — Retry',
      };

  PendingRecordingUpload copyWith({
    RecordingUploadStage? stage,
    int? attemptCount,
    String? lastError,
    bool clearError = false,
    String? pipelineStatus,
  }) {
    return PendingRecordingUpload(
      businessCallId: businessCallId,
      customerName: customerName,
      filePath: filePath,
      sha256Checksum: sha256Checksum,
      durationSeconds: durationSeconds,
      sizeBytes: sizeBytes,
      recordedAtIso: recordedAtIso,
      stage: stage ?? this.stage,
      attemptCount: attemptCount ?? this.attemptCount,
      lastError: clearError ? null : (lastError ?? this.lastError),
      pipelineStatus: pipelineStatus ?? this.pipelineStatus,
    );
  }

  Map<String, dynamic> toJson() => {
        'business_call_id': businessCallId,
        'customer_name': customerName,
        'file_path': filePath,
        'sha256_checksum': sha256Checksum,
        'duration_seconds': durationSeconds,
        'size_bytes': sizeBytes,
        'recorded_at_iso': recordedAtIso,
        'stage': stage.name,
        'attempt_count': attemptCount,
        'last_error': lastError,
        'pipeline_status': pipelineStatus,
      };

  factory PendingRecordingUpload.fromJson(Map<String, dynamic> json) {
    final stageName = (json['stage'] as String?) ?? 'pending';
    final parsedStage = RecordingUploadStage.values.firstWhere(
      (v) => v.name == stageName,
      orElse: () => RecordingUploadStage.pending,
    );
    return PendingRecordingUpload(
      businessCallId: json['business_call_id'] as String,
      customerName: (json['customer_name'] as String?) ?? 'Customer',
      filePath: json['file_path'] as String,
      sha256Checksum: (json['sha256_checksum'] as String?) ?? '',
      durationSeconds: (json['duration_seconds'] as num?)?.toInt() ?? 1,
      sizeBytes: (json['size_bytes'] as num?)?.toInt() ?? 0,
      recordedAtIso: (json['recorded_at_iso'] as String?) ?? '',
      stage: parsedStage == RecordingUploadStage.uploading
          ? RecordingUploadStage.pending
          : parsedStage,
      attemptCount: (json['attempt_count'] as num?)?.toInt() ?? 0,
      lastError: json['last_error'] as String?,
      pipelineStatus: json['pipeline_status'] as String?,
    );
  }
}

abstract class QueueKeyValueStore {
  Future<String?> read(String key);
  Future<void> write(String key, String value);
}

class SecureQueueKeyValueStore implements QueueKeyValueStore {
  SecureQueueKeyValueStore([FlutterSecureStorage? storage])
      : _storage = storage ??
            const FlutterSecureStorage(
              aOptions: AndroidOptions(encryptedSharedPreferences: true),
            );

  final FlutterSecureStorage _storage;

  @override
  Future<String?> read(String key) async {
    try {
      return await _storage.read(key: key);
    } catch (_) {
      return null;
    }
  }

  @override
  Future<void> write(String key, String value) async {
    try {
      await _storage.write(key: key, value: value);
    } catch (_) {
      // Ignore secure-storage errors on unsupported test hosts
    }
  }
}

typedef RecordingFileBytesReader = Future<Uint8List> Function(String filePath);

class RecordingUploadQueueService {
  RecordingUploadQueueService({
    QueueKeyValueStore? store,
    RecordingFileBytesReader? fileReader,
  })  : _store = store ?? SecureQueueKeyValueStore(),
        _fileReader = fileReader ?? ((path) => File(path).readAsBytes());

  static RecordingUploadQueueService _instance = RecordingUploadQueueService();
  static RecordingUploadQueueService get instance => _instance;

  static void overrideForTesting({
    required QueueKeyValueStore store,
    required RecordingFileBytesReader fileReader,
  }) {
    _instance.dispose();
    _instance = RecordingUploadQueueService(
      store: store,
      fileReader: fileReader,
    );
  }

  static void resetForTesting() {
    _instance.dispose();
    _instance = RecordingUploadQueueService();
  }

  static const _queueKey = 'bg_pending_recording_queue_v1';

  final QueueKeyValueStore _store;
  final RecordingFileBytesReader _fileReader;
  final ValueNotifier<Map<String, PendingRecordingUpload>> itemsNotifier =
      ValueNotifier<Map<String, PendingRecordingUpload>>(const {});

  ApiClient? _boundApi;
  Timer? _retryTimer;
  bool _hydrated = false;
  bool _flushing = false;

  void bindApiClient(ApiClient api) {
    _boundApi = api;
    unawaited(_hydrateAndFlush(api));
  }

  void _syncRetryTimer() {
    if (unresolvedUploads.isEmpty) {
      _retryTimer?.cancel();
      _retryTimer = null;
      return;
    }
    _retryTimer ??= Timer.periodic(const Duration(seconds: 30), (_) {
      final bound = _boundApi;
      if (bound != null && unresolvedUploads.isNotEmpty) {
        unawaited(flushPendingUploads(api: bound));
      } else if (unresolvedUploads.isEmpty) {
        _retryTimer?.cancel();
        _retryTimer = null;
      }
    });
  }

  void dispose() {
    _retryTimer?.cancel();
    _retryTimer = null;
  }

  PendingRecordingUpload? itemForCall(String businessCallId) =>
      itemsNotifier.value[businessCallId];

  List<PendingRecordingUpload> get unresolvedUploads => itemsNotifier.value.values
      .where((e) => e.stage != RecordingUploadStage.submitted)
      .toList();

  Future<void> _hydrateAndFlush(ApiClient api) async {
    await _ensureHydrated();
    await flushPendingUploads(api: api);
  }

  Future<void> _ensureHydrated() async {
    if (_hydrated) return;
    _hydrated = true;
    final raw = await _store.read(_queueKey);
    if (raw == null || raw.isEmpty) return;
    try {
      final decoded = jsonDecode(raw) as List<dynamic>;
      final map = <String, PendingRecordingUpload>{};
      for (final item in decoded) {
        if (item is Map<String, dynamic>) {
          final parsed = PendingRecordingUpload.fromJson(item);
          if (parsed.stage != RecordingUploadStage.submitted) {
            map[parsed.businessCallId] = parsed;
          }
        }
      }
      itemsNotifier.value = Map.unmodifiable(map);
    } catch (_) {
      // Ignore corrupt persisted cache
    }
  }

  Future<void> _persist() async {
    final persistable = itemsNotifier.value.values
        .where((e) => e.stage != RecordingUploadStage.submitted)
        .map((e) => e.toJson())
        .toList();
    await _store.write(_queueKey, jsonEncode(persistable));
  }

  void _updateItem(PendingRecordingUpload item) {
    final next = Map<String, PendingRecordingUpload>.from(itemsNotifier.value);
    next[item.businessCallId] = item;
    itemsNotifier.value = Map.unmodifiable(next);
    _syncRetryTimer();
    unawaited(_persist());
  }

  Future<PendingRecordingUpload> enqueueAndUpload({
    required ApiClient api,
    required CapturedRecordingEvent event,
    required String customerName,
  }) async {
    _boundApi = api;
    await _ensureHydrated();
    final queued = PendingRecordingUpload(
      businessCallId: event.businessCallId,
      customerName: customerName,
      filePath: event.filePath,
      sha256Checksum: event.sha256Checksum,
      durationSeconds: event.durationSeconds,
      sizeBytes: event.sizeBytes,
      recordedAtIso: DateTime.now().toUtc().toIso8601String(),
      stage: RecordingUploadStage.pending,
    );
    _updateItem(queued);
    return uploadCall(api: api, businessCallId: event.businessCallId);
  }

  Future<PendingRecordingUpload> uploadCall({
    required ApiClient api,
    required String businessCallId,
  }) async {
    _boundApi = api;
    await _ensureHydrated();
    final existing = itemsNotifier.value[businessCallId];
    if (existing == null) {
      throw StateError('No queued recording found for call $businessCallId');
    }
    if (existing.stage == RecordingUploadStage.submitted) {
      return existing;
    }

    var current = existing.copyWith(
      stage: RecordingUploadStage.uploading,
      attemptCount: existing.attemptCount + 1,
      clearError: true,
    );
    _updateItem(current);

    try {
      final bytes = await _fileReader(current.filePath);
      final res = await api.uploadAuthorizedDeviceCallRecording(
        callId: businessCallId,
        audioBytes: bytes,
        filename: '$businessCallId.wav',
        consentConfirmed: true,
        sha256Checksum: current.sha256Checksum.isNotEmpty
            ? current.sha256Checksum
            : null,
        recordedAtIso:
            current.recordedAtIso.isNotEmpty ? current.recordedAtIso : null,
      );

      await NativeCallRecorderService.instance
          .deleteLocalRecording(current.filePath);
      current = current.copyWith(
        stage: RecordingUploadStage.submitted,
        pipelineStatus: res.pipelineStatus,
        clearError: true,
      );
      _updateItem(current);
      return current;
    } on ApiException catch (err) {
      current = current.copyWith(
        stage: RecordingUploadStage.failed,
        lastError: err.message,
      );
      _updateItem(current);
      return current;
    } catch (_) {
      current = current.copyWith(
        stage: RecordingUploadStage.failed,
        lastError: 'Unable to upload recording right now. Tap Retry.',
      );
      _updateItem(current);
      return current;
    }
  }

  Future<void> flushPendingUploads({ApiClient? api}) async {
    final client = api ?? _boundApi;
    if (client == null || _flushing) return;
    _flushing = true;
    try {
      await _ensureHydrated();
      final pendingIds = itemsNotifier.value.values
          .where(
            (e) =>
                e.stage == RecordingUploadStage.pending ||
                e.stage == RecordingUploadStage.failed,
          )
          .map((e) => e.businessCallId)
          .toList();
      for (final callId in pendingIds) {
        await uploadCall(api: client, businessCallId: callId);
      }
    } finally {
      _flushing = false;
    }
  }
}
