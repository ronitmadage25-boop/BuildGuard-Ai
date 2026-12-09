import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

class DeviceRecorderReadiness {
  const DeviceRecorderReadiness({
    required this.ready,
    required this.statusCode,
    required this.userMessage,
    required this.diagnosticDetail,
    this.shizukuInstalled = false,
    this.shizukuRunning = false,
    this.shizukuPermissionGranted = false,
    this.userServiceBound = false,
    this.shellUid,
    this.recordAudioGranted = false,
    this.readPhoneStateGranted = false,
    this.callPhoneGranted = false,
    this.notificationsGranted = false,
    this.androidSdkInt,
    this.deviceModel,
    this.capturingNow = false,
    this.activeCallId,
  });

  final bool ready;
  final String statusCode;
  final String userMessage;
  final String diagnosticDetail;
  final bool shizukuInstalled;
  final bool shizukuRunning;
  final bool shizukuPermissionGranted;
  final bool userServiceBound;
  final int? shellUid;
  final bool recordAudioGranted;
  final bool readPhoneStateGranted;
  final bool callPhoneGranted;
  final bool notificationsGranted;
  final int? androidSdkInt;
  final String? deviceModel;
  final bool capturingNow;
  final String? activeCallId;

  factory DeviceRecorderReadiness.fromMap(Map<Object?, Object?> raw) {
    return DeviceRecorderReadiness(
      ready: raw['ready'] == true,
      statusCode: (raw['statusCode'] as String?) ?? 'RECORDER_SETUP_REQUIRED',
      userMessage: (raw['userMessage'] as String?) ?? 'Recorder Setup Required',
      diagnosticDetail: (raw['diagnosticDetail'] as String?) ??
          'Call recording service readiness could not be verified.',
      shizukuInstalled: raw['shizukuInstalled'] == true,
      shizukuRunning: raw['shizukuRunning'] == true,
      shizukuPermissionGranted: raw['shizukuPermissionGranted'] == true,
      userServiceBound: raw['userServiceBound'] == true,
      shellUid: (raw['shellUid'] as num?)?.toInt(),
      recordAudioGranted: raw['recordAudioGranted'] == true,
      readPhoneStateGranted: raw['readPhoneStateGranted'] == true,
      callPhoneGranted: raw['callPhoneGranted'] == true,
      notificationsGranted: raw['notificationsGranted'] == true,
      androidSdkInt: (raw['androidSdkInt'] as num?)?.toInt(),
      deviceModel: raw['deviceModel'] as String?,
      capturingNow: raw['capturingNow'] == true,
      activeCallId: raw['activeCallId'] as String?,
    );
  }

  factory DeviceRecorderReadiness.unsupported({String? detail}) {
    return DeviceRecorderReadiness(
      ready: false,
      statusCode: 'UNSUPPORTED_PLATFORM',
      userMessage: 'Recorder Setup Required',
      diagnosticDetail: detail ??
          'Native SIM call recording requires the BuildGuard AI Android application provisioned via Shizuku.',
    );
  }
}

class DialLaunchResult {
  const DialLaunchResult({
    required this.started,
    required this.statusCode,
    this.message,
    this.dialMethod,
  });

  final bool started;
  final String statusCode;
  final String? message;
  final String? dialMethod;

  factory DialLaunchResult.fromMap(Map<Object?, Object?> raw) {
    return DialLaunchResult(
      started: raw['started'] == true,
      statusCode: (raw['statusCode'] as String?) ?? 'ERROR',
      message: raw['message'] as String?,
      dialMethod: raw['dialMethod'] as String?,
    );
  }
}

class DeviceCallLifecycleEvent {
  const DeviceCallLifecycleEvent({
    required this.businessCallId,
    required this.status,
    this.recordingActive = false,
  });

  final String businessCallId;
  final String status;
  final bool recordingActive;
}

class CapturedRecordingEvent {
  const CapturedRecordingEvent({
    required this.businessCallId,
    required this.filePath,
    required this.sha256Checksum,
    required this.sizeBytes,
    required this.durationSeconds,
    required this.callEndedStatus,
  });

  final String businessCallId;
  final String filePath;
  final String sha256Checksum;
  final int sizeBytes;
  final int durationSeconds;
  final String callEndedStatus;
}

class CaptureFailedEvent {
  const CaptureFailedEvent({
    required this.businessCallId,
    required this.code,
    required this.message,
    required this.callEndedStatus,
    this.durationSeconds = 0,
  });

  final String businessCallId;
  final String code;
  final String message;
  final String callEndedStatus;
  final int durationSeconds;
}

abstract class NativeRecorderBridge {
  Stream<DeviceRecorderReadiness> get readinessStream;
  Stream<DeviceCallLifecycleEvent> get callStateStream;
  Stream<CapturedRecordingEvent> get capturedStream;
  Stream<CaptureFailedEvent> get failedStream;

  Future<DeviceRecorderReadiness> checkReadiness({bool attemptBind = true});
  Future<DeviceRecorderReadiness> requestPermissions();
  Future<bool> openShizukuApp();
  Future<DialLaunchResult> armAndDialBusinessCall({
    required String businessCallId,
    required String phoneNumber,
    required String customerLabel,
  });
  Future<bool> cancelArmedSession({String? businessCallId});
  Future<bool> deleteLocalRecording(String filePath);
}

class MethodChannelNativeRecorderBridge implements NativeRecorderBridge {
  MethodChannelNativeRecorderBridge() {
    _channel.setMethodCallHandler(_handleNativeMethodCall);
  }

  static const MethodChannel _channel = MethodChannel(
    'com.buildguardai.mobile_app/business_call_recorder',
  );

  final _readinessCtrl = StreamController<DeviceRecorderReadiness>.broadcast();
  final _callStateCtrl = StreamController<DeviceCallLifecycleEvent>.broadcast();
  final _capturedCtrl = StreamController<CapturedRecordingEvent>.broadcast();
  final _failedCtrl = StreamController<CaptureFailedEvent>.broadcast();

  bool get _isAndroid => !kIsWeb && defaultTargetPlatform == TargetPlatform.android;

  @override
  Stream<DeviceRecorderReadiness> get readinessStream => _readinessCtrl.stream;

  @override
  Stream<DeviceCallLifecycleEvent> get callStateStream => _callStateCtrl.stream;

  @override
  Stream<CapturedRecordingEvent> get capturedStream => _capturedCtrl.stream;

  @override
  Stream<CaptureFailedEvent> get failedStream => _failedCtrl.stream;

  Future<void> _handleNativeMethodCall(MethodCall call) async {
    final args = (call.arguments as Map<Object?, Object?>?) ?? const {};
    switch (call.method) {
      case 'onRecorderStatusChanged':
        _readinessCtrl.add(DeviceRecorderReadiness.fromMap(args));
      case 'onCallStateEvent':
        _callStateCtrl.add(
          DeviceCallLifecycleEvent(
            businessCallId: (args['businessCallId'] as String?) ?? '',
            status: (args['status'] as String?) ?? 'IN_PROGRESS',
            recordingActive: args['recordingActive'] == true,
          ),
        );
      case 'onRecordingCaptured':
        _capturedCtrl.add(
          CapturedRecordingEvent(
            businessCallId: (args['businessCallId'] as String?) ?? '',
            filePath: (args['filePath'] as String?) ?? '',
            sha256Checksum: (args['sha256Checksum'] as String?) ?? '',
            sizeBytes: (args['sizeBytes'] as num?)?.toInt() ?? 0,
            durationSeconds: (args['durationSeconds'] as num?)?.toInt() ?? 1,
            callEndedStatus:
                (args['callEndedStatus'] as String?) ?? 'COMPLETED',
          ),
        );
      case 'onRecordingFailed':
        _failedCtrl.add(
          CaptureFailedEvent(
            businessCallId: (args['businessCallId'] as String?) ?? '',
            code: (args['code'] as String?) ?? 'CAPTURE_FAILED',
            message: (args['message'] as String?) ??
                'Call recording could not complete.',
            callEndedStatus: (args['callEndedStatus'] as String?) ?? 'FAILED',
            durationSeconds: (args['durationSeconds'] as num?)?.toInt() ?? 0,
          ),
        );
    }
  }

  @override
  Future<DeviceRecorderReadiness> checkReadiness({bool attemptBind = true}) async {
    if (!_isAndroid) {
      return DeviceRecorderReadiness.unsupported();
    }
    try {
      final raw = await _channel.invokeMapMethod<Object?, Object?>(
        'checkReadiness',
        {'attemptBind': attemptBind},
      );
      if (raw == null) return DeviceRecorderReadiness.unsupported();
      return DeviceRecorderReadiness.fromMap(raw);
    } on MissingPluginException {
      return DeviceRecorderReadiness.unsupported();
    } on PlatformException catch (e) {
      return DeviceRecorderReadiness.unsupported(detail: e.message);
    }
  }

  @override
  Future<DeviceRecorderReadiness> requestPermissions() async {
    if (!_isAndroid) {
      return DeviceRecorderReadiness.unsupported();
    }
    try {
      final raw = await _channel.invokeMapMethod<Object?, Object?>(
        'requestPermissions',
      );
      if (raw == null) return DeviceRecorderReadiness.unsupported();
      return DeviceRecorderReadiness.fromMap(raw);
    } on MissingPluginException {
      return DeviceRecorderReadiness.unsupported();
    }
  }

  @override
  Future<bool> openShizukuApp() async {
    if (!_isAndroid) return false;
    try {
      return (await _channel.invokeMethod<bool>('openShizukuApp')) ?? false;
    } on MissingPluginException {
      return false;
    }
  }

  @override
  Future<DialLaunchResult> armAndDialBusinessCall({
    required String businessCallId,
    required String phoneNumber,
    required String customerLabel,
  }) async {
    if (!_isAndroid) {
      return const DialLaunchResult(
        started: false,
        statusCode: 'UNSUPPORTED_PLATFORM',
        message: 'Native SIM calling requires an Android device.',
      );
    }
    try {
      final raw = await _channel.invokeMapMethod<Object?, Object?>(
        'armAndDialBusinessCall',
        {
          'businessCallId': businessCallId,
          'phoneNumber': phoneNumber,
          'customerLabel': customerLabel,
        },
      );
      if (raw == null) {
        return const DialLaunchResult(
          started: false,
          statusCode: 'ERROR',
          message: 'No response from native call recorder.',
        );
      }
      return DialLaunchResult.fromMap(raw);
    } on MissingPluginException {
      return const DialLaunchResult(
        started: false,
        statusCode: 'MISSING_PLUGIN',
        message: 'Native call recorder bridge unavailable.',
      );
    }
  }

  @override
  Future<bool> cancelArmedSession({String? businessCallId}) async {
    if (!_isAndroid) return false;
    try {
      return (await _channel.invokeMethod<bool>(
            'cancelArmedSession',
            {'businessCallId': businessCallId},
          )) ??
          false;
    } on MissingPluginException {
      return false;
    }
  }

  @override
  Future<bool> deleteLocalRecording(String filePath) async {
    if (!_isAndroid || filePath.isEmpty) return false;
    try {
      return (await _channel.invokeMethod<bool>(
            'deleteLocalRecording',
            {'filePath': filePath},
          )) ??
          false;
    } on MissingPluginException {
      return false;
    }
  }
}

class NativeCallRecorderService {
  NativeCallRecorderService._(this.bridge);

  static NativeCallRecorderService _instance =
      NativeCallRecorderService._(MethodChannelNativeRecorderBridge());

  static NativeCallRecorderService get instance => _instance;

  static void overrideForTesting(NativeRecorderBridge bridge) {
    _instance = NativeCallRecorderService._(bridge);
  }

  static void resetForTesting() {
    _instance =
        NativeCallRecorderService._(MethodChannelNativeRecorderBridge());
  }

  final NativeRecorderBridge bridge;

  Stream<DeviceRecorderReadiness> get readinessStream => bridge.readinessStream;
  Stream<DeviceCallLifecycleEvent> get callStateStream => bridge.callStateStream;
  Stream<CapturedRecordingEvent> get capturedStream => bridge.capturedStream;
  Stream<CaptureFailedEvent> get failedStream => bridge.failedStream;

  Future<DeviceRecorderReadiness> checkReadiness({bool attemptBind = true}) =>
      bridge.checkReadiness(attemptBind: attemptBind);

  Future<DeviceRecorderReadiness> requestPermissions() =>
      bridge.requestPermissions();

  Future<bool> openShizukuApp() => bridge.openShizukuApp();

  Future<DialLaunchResult> armAndDialBusinessCall({
    required String businessCallId,
    required String phoneNumber,
    required String customerLabel,
  }) =>
      bridge.armAndDialBusinessCall(
        businessCallId: businessCallId,
        phoneNumber: phoneNumber,
        customerLabel: customerLabel,
      );

  Future<bool> cancelArmedSession({String? businessCallId}) =>
      bridge.cancelArmedSession(businessCallId: businessCallId);

  Future<bool> deleteLocalRecording(String filePath) =>
      bridge.deleteLocalRecording(filePath);
}
