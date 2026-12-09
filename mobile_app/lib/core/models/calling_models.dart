class OfficeNetworkItem {
  const OfficeNetworkItem({
    required this.id,
    required this.companyId,
    required this.label,
    required this.cidr,
    required this.networkType,
    this.notes,
    required this.isActive,
    this.createdAt,
  });

  final String id;
  final String companyId;
  final String label;
  final String cidr;
  final String networkType;
  final String? notes;
  final bool isActive;
  final String? createdAt;

  factory OfficeNetworkItem.fromJson(Map<String, dynamic> json) {
    return OfficeNetworkItem(
      id: json['id'] as String,
      companyId: json['company_id'] as String,
      label: json['label'] as String,
      cidr: json['cidr'] as String,
      networkType: (json['network_type'] as String?) ?? 'OFFICE_STATIC_IP',
      notes: json['notes'] as String?,
      isActive: json['is_active'] as bool? ?? true,
      createdAt: json['created_at'] as String?,
    );
  }
}

class OfficeNetworkListResponse {
  const OfficeNetworkListResponse({
    required this.items,
    this.yourDetectedIp,
    required this.yourNetworkAuthorized,
    this.matchedNetworkLabel,
    required this.forwardedHeaderIgnored,
    this.ipDetectionNote,
  });

  final List<OfficeNetworkItem> items;
  final String? yourDetectedIp;
  final bool yourNetworkAuthorized;
  final String? matchedNetworkLabel;
  final bool forwardedHeaderIgnored;
  final String? ipDetectionNote;

  factory OfficeNetworkListResponse.fromJson(Map<String, dynamic> json) {
    final raw = json['items'] as List<dynamic>? ?? const [];
    return OfficeNetworkListResponse(
      items: raw
          .map((e) => OfficeNetworkItem.fromJson(e as Map<String, dynamic>))
          .toList(),
      yourDetectedIp: json['your_detected_ip'] as String?,
      yourNetworkAuthorized: json['your_network_authorized'] as bool? ?? false,
      matchedNetworkLabel: json['matched_network_label'] as String?,
      forwardedHeaderIgnored: json['forwarded_header_ignored'] as bool? ?? false,
      ipDetectionNote: json['ip_detection_note'] as String?,
    );
  }
}

class EmployeePhoneReadinessItem {
  const EmployeePhoneReadinessItem({
    required this.userId,
    required this.fullName,
    required this.email,
    required this.role,
    this.phone,
    required this.valid,
    this.reason,
  });

  final String userId;
  final String fullName;
  final String email;
  final String role;
  final String? phone;
  final bool valid;
  final String? reason;

  factory EmployeePhoneReadinessItem.fromJson(Map<String, dynamic> json) {
    return EmployeePhoneReadinessItem(
      userId: json['user_id'] as String,
      fullName: (json['full_name'] as String?) ?? '',
      email: (json['email'] as String?) ?? '',
      role: (json['role'] as String?) ?? 'SALESPERSON',
      phone: json['phone'] as String?,
      valid: json['valid'] as bool? ?? false,
      reason: json['reason'] as String?,
    );
  }
}

class TelephonyConfigItem {
  const TelephonyConfigItem({
    required this.companyId,
    required this.providerName,
    required this.isEnabled,
    required this.isSimulationMode,
    this.deviceSimRecordingMode = false,
    required this.kycVerified,
    this.callerIdNumber,
    required this.exotelSubdomain,
    this.flowAppId,
    required this.recordingEnabled,
    required this.recordingChannels,
    required this.recordingNoticeMode,
    required this.recordingNoticeText,
    required this.retentionDays,
    required this.exotelCredentialsConfigured,
    required this.exotelCallerIdConfigured,
    required this.webhookSecurityConfigured,
    this.publicWebhookUrlConfigured = false,
    required this.providerDisclosureConfigured,
    required this.exotelReadyForProduction,
    required this.blockingReasons,
    required this.providerNoticeLimitations,
    required this.employeePhoneReadiness,
  });

  final String companyId;
  final String providerName;
  final bool isEnabled;
  final bool isSimulationMode;
  final bool deviceSimRecordingMode;
  final bool kycVerified;
  final String? callerIdNumber;
  final String exotelSubdomain;
  final String? flowAppId;
  final bool recordingEnabled;
  final String recordingChannels;
  final String recordingNoticeMode;
  final String recordingNoticeText;
  final int retentionDays;
  final bool exotelCredentialsConfigured;
  final bool exotelCallerIdConfigured;
  final bool webhookSecurityConfigured;
  final bool publicWebhookUrlConfigured;
  final bool providerDisclosureConfigured;
  final bool exotelReadyForProduction;
  final List<String> blockingReasons;
  final List<String> providerNoticeLimitations;
  final List<EmployeePhoneReadinessItem> employeePhoneReadiness;

  factory TelephonyConfigItem.fromJson(Map<String, dynamic> json) {
    final readinessRaw =
        json['employee_phone_readiness'] as List<dynamic>? ?? const [];
    return TelephonyConfigItem(
      companyId: json['company_id'] as String,
      providerName: (json['provider_name'] as String?) ?? 'MOCK',
      isEnabled: json['is_enabled'] as bool? ?? true,
      isSimulationMode: json['is_simulation_mode'] as bool? ?? true,
      deviceSimRecordingMode:
          json['device_sim_recording_mode'] as bool? ??
              ((json['provider_name'] as String?) == 'AUTHORIZED_DEVICE_SIM'),
      kycVerified: json['kyc_verified'] as bool? ?? false,
      callerIdNumber: json['caller_id_number'] as String?,
      exotelSubdomain:
          (json['exotel_subdomain'] as String?) ?? 'api.in.exotel.com',
      flowAppId: json['flow_app_id'] as String?,
      recordingEnabled: json['recording_enabled'] as bool? ?? true,
      recordingChannels: (json['recording_channels'] as String?) ?? 'dual',
      recordingNoticeMode:
          (json['recording_notice_mode'] as String?) ?? 'IN_APP_ONLY',
      recordingNoticeText: (json['recording_notice_text'] as String?) ?? '',
      retentionDays: (json['retention_days'] as num?)?.toInt() ?? 180,
      exotelCredentialsConfigured:
          json['exotel_credentials_configured'] as bool? ?? false,
      exotelCallerIdConfigured:
          json['exotel_caller_id_configured'] as bool? ?? false,
      webhookSecurityConfigured:
          json['webhook_security_configured'] as bool? ?? false,
      publicWebhookUrlConfigured:
          json['public_webhook_url_configured'] as bool? ?? false,
      providerDisclosureConfigured:
          json['provider_disclosure_configured'] as bool? ?? false,
      exotelReadyForProduction:
          json['exotel_ready_for_production'] as bool? ?? false,
      blockingReasons: (json['blocking_reasons'] as List<dynamic>? ?? const [])
          .map((e) => e.toString())
          .toList(),
      providerNoticeLimitations:
          (json['provider_notice_limitations'] as List<dynamic>? ?? const [])
              .map((e) => e.toString())
              .toList(),
      employeePhoneReadiness: readinessRaw
          .map(
            (e) =>
                EmployeePhoneReadinessItem.fromJson(e as Map<String, dynamic>),
          )
          .toList(),
    );
  }
}

class CallingEligibilityResult {
  const CallingEligibilityResult({
    required this.eligible,
    required this.networkAuthorized,
    this.verifiedClientIp,
    this.matchedNetworkLabel,
    required this.forwardedHeaderIgnored,
    required this.employeePhoneConfigured,
    this.customerEligible,
    required this.providerName,
    required this.isSimulationMode,
    this.deviceSimRecordingMode = false,
    this.allowsInAppSimCalling = false,
    required this.callingEnabled,
    required this.recordingNoticeRequired,
    required this.recordingNoticeText,
    required this.consentNoticeMode,
    required this.networkScopeNote,
    required this.reasons,
  });

  final bool eligible;
  final bool networkAuthorized;
  final String? verifiedClientIp;
  final String? matchedNetworkLabel;
  final bool forwardedHeaderIgnored;
  final bool employeePhoneConfigured;
  final bool? customerEligible;
  final String providerName;
  final bool isSimulationMode;
  final bool deviceSimRecordingMode;
  final bool allowsInAppSimCalling;
  final bool callingEnabled;
  final bool recordingNoticeRequired;
  final String recordingNoticeText;
  final String consentNoticeMode;
  final String networkScopeNote;
  final List<String> reasons;

  factory CallingEligibilityResult.fromJson(Map<String, dynamic> json) {
    return CallingEligibilityResult(
      eligible: json['eligible'] as bool? ?? false,
      networkAuthorized: json['network_authorized'] as bool? ?? false,
      verifiedClientIp: json['verified_client_ip'] as String?,
      matchedNetworkLabel: json['matched_network_label'] as String?,
      forwardedHeaderIgnored: json['forwarded_header_ignored'] as bool? ?? false,
      employeePhoneConfigured:
          json['employee_phone_configured'] as bool? ?? false,
      customerEligible: json['customer_eligible'] as bool?,
      providerName: (json['provider_name'] as String?) ?? 'MOCK',
      isSimulationMode: json['is_simulation_mode'] as bool? ?? true,
      deviceSimRecordingMode:
          json['device_sim_recording_mode'] as bool? ??
              ((json['provider_name'] as String?) == 'AUTHORIZED_DEVICE_SIM'),
      allowsInAppSimCalling: json['allows_in_app_sim_calling'] as bool? ??
          ((json['calling_enabled'] as bool? ?? false) &&
              (json['provider_name'] as String?) == 'AUTHORIZED_DEVICE_SIM'),
      callingEnabled: json['calling_enabled'] as bool? ?? false,
      recordingNoticeRequired:
          json['recording_notice_required'] as bool? ?? true,
      recordingNoticeText: (json['recording_notice_text'] as String?) ?? '',
      consentNoticeMode:
          (json['consent_notice_mode'] as String?) ?? 'IN_APP_ONLY',
      networkScopeNote: (json['network_scope_note'] as String?) ?? '',
      reasons: (json['reasons'] as List<dynamic>? ?? const [])
          .map((e) => e.toString())
          .toList(),
    );
  }
}

class DeviceRecordingUploadResult {
  const DeviceRecordingUploadResult({
    required this.callId,
    required this.recordingId,
    this.audioRecordingId,
    this.pipelineRunId,
    required this.deduplicated,
    required this.recordingStatus,
    this.pipelineStatus,
    required this.sha256Checksum,
    this.durationSeconds,
    this.sizeBytes,
    required this.message,
  });

  final String callId;
  final String recordingId;
  final String? audioRecordingId;
  final String? pipelineRunId;
  final bool deduplicated;
  final String recordingStatus;
  final String? pipelineStatus;
  final String sha256Checksum;
  final double? durationSeconds;
  final int? sizeBytes;
  final String message;

  factory DeviceRecordingUploadResult.fromJson(Map<String, dynamic> json) {
    return DeviceRecordingUploadResult(
      callId: json['call_id'] as String,
      recordingId: json['recording_id'] as String,
      audioRecordingId: json['audio_recording_id'] as String?,
      pipelineRunId: json['pipeline_run_id'] as String?,
      deduplicated: json['deduplicated'] as bool? ?? false,
      recordingStatus: (json['recording_status'] as String?) ?? 'STORED',
      pipelineStatus: json['pipeline_status'] as String?,
      sha256Checksum: (json['sha256_checksum'] as String?) ?? '',
      durationSeconds: (json['duration_seconds'] as num?)?.toDouble(),
      sizeBytes: (json['size_bytes'] as num?)?.toInt(),
      message: (json['message'] as String?) ?? 'Recording uploaded.',
    );
  }
}

class CallStatusEventItem {
  const CallStatusEventItem({
    required this.id,
    required this.eventSource,
    required this.normalizedStatus,
    this.rawStatus,
    required this.sequenceApplied,
    this.eventTimestamp,
    required this.createdAt,
  });

  final String id;
  final String eventSource;
  final String normalizedStatus;
  final String? rawStatus;
  final bool sequenceApplied;
  final String? eventTimestamp;
  final String createdAt;

  factory CallStatusEventItem.fromJson(Map<String, dynamic> json) {
    return CallStatusEventItem(
      id: json['id'] as String,
      eventSource: (json['event_source'] as String?) ?? '',
      normalizedStatus: (json['normalized_status'] as String?) ?? '',
      rawStatus: json['raw_status'] as String?,
      sequenceApplied: json['sequence_applied'] as bool? ?? true,
      eventTimestamp: json['event_timestamp'] as String?,
      createdAt: (json['created_at'] as String?) ?? '',
    );
  }
}

class CallRecordingSummaryItem {
  const CallRecordingSummaryItem({
    required this.id,
    required this.businessCallId,
    required this.storageBackend,
    this.mimeType,
    this.sizeBytes,
    this.sha256Checksum,
    this.durationSeconds,
    this.recordingChannels,
    required this.status,
    required this.downloadAttempts,
    this.lastError,
    this.retentionExpiresAt,
    this.deletedAt,
    this.deletionReason,
    required this.transcriptionStatus,
    required this.aiAnalysisStatus,
  });

  final String id;
  final String businessCallId;
  final String storageBackend;
  final String? mimeType;
  final int? sizeBytes;
  final String? sha256Checksum;
  final int? durationSeconds;
  final String? recordingChannels;
  final String status;
  final int downloadAttempts;
  final String? lastError;
  final String? retentionExpiresAt;
  final String? deletedAt;
  final String? deletionReason;
  final String transcriptionStatus;
  final String aiAnalysisStatus;

  factory CallRecordingSummaryItem.fromJson(Map<String, dynamic> json) {
    return CallRecordingSummaryItem(
      id: json['id'] as String,
      businessCallId: json['business_call_id'] as String,
      storageBackend: (json['storage_backend'] as String?) ?? 'local',
      mimeType: json['mime_type'] as String?,
      sizeBytes: (json['size_bytes'] as num?)?.toInt(),
      sha256Checksum: json['sha256_checksum'] as String?,
      durationSeconds: (json['duration_seconds'] as num?)?.toInt(),
      recordingChannels: json['recording_channels'] as String?,
      status: (json['status'] as String?) ?? 'PENDING',
      downloadAttempts: (json['download_attempts'] as num?)?.toInt() ?? 0,
      lastError: json['last_error'] as String?,
      retentionExpiresAt: json['retention_expires_at'] as String?,
      deletedAt: json['deleted_at'] as String?,
      deletionReason: json['deletion_reason'] as String?,
      transcriptionStatus:
          (json['transcription_status'] as String?) ?? 'PENDING_PHASE_6',
      aiAnalysisStatus:
          (json['ai_analysis_status'] as String?) ?? 'PENDING_PHASE_6',
    );
  }
}

class BusinessCallItem {
  const BusinessCallItem({
    required this.id,
    required this.companyId,
    required this.employeeId,
    this.employeeName,
    required this.customerId,
    this.customerName,
    this.leadId,
    required this.providerName,
    required this.isSimulated,
    this.providerCallSid,
    required this.fromNumberMasked,
    required this.toNumberMasked,
    this.callerIdNumber,
    required this.status,
    required this.recordingStatus,
    required this.consentNoticeStatus,
    this.consentNoticeText,
    this.salespersonNoticeAcknowledgedAt,
    this.verifiedClientIp,
    required this.networkVerificationStatus,
    this.failureReason,
    this.durationSeconds,
    this.conversationDurationSeconds,
    required this.deduplicated,
    this.simulationDisclaimer,
    required this.initiatedAt,
    this.answeredAt,
    this.endedAt,
    required this.events,
    this.recording,
    this.aiRecordingId,
    this.aiBusinessStatus,
  });

  final String id;
  final String companyId;
  final String employeeId;
  final String? employeeName;
  final String customerId;
  final String? customerName;
  final String? leadId;
  final String providerName;
  final bool isSimulated;
  final String? providerCallSid;
  final String fromNumberMasked;
  final String toNumberMasked;
  final String? callerIdNumber;
  final String status;
  final String recordingStatus;
  final String consentNoticeStatus;
  final String? consentNoticeText;
  final String? salespersonNoticeAcknowledgedAt;
  final String? verifiedClientIp;
  final String networkVerificationStatus;
  final String? failureReason;
  final int? durationSeconds;
  final int? conversationDurationSeconds;
  final bool deduplicated;
  final String? simulationDisclaimer;
  final String initiatedAt;
  final String? answeredAt;
  final String? endedAt;
  final List<CallStatusEventItem> events;
  final CallRecordingSummaryItem? recording;
  final String? aiRecordingId;
  final String? aiBusinessStatus;

  bool get isTerminal => const {
        'COMPLETED',
        'BUSY',
        'NO_ANSWER',
        'FAILED',
        'CANCELED',
      }.contains(status);

  factory BusinessCallItem.fromJson(Map<String, dynamic> json) {
    final evRaw = json['events'] as List<dynamic>? ?? const [];
    final recRaw = json['recording'] as Map<String, dynamic>?;
    return BusinessCallItem(
      id: json['id'] as String,
      companyId: json['company_id'] as String,
      employeeId: json['employee_id'] as String,
      employeeName: json['employee_name'] as String?,
      customerId: json['customer_id'] as String,
      customerName: json['customer_name'] as String?,
      leadId: json['lead_id'] as String?,
      providerName: (json['provider_name'] as String?) ?? 'MOCK',
      isSimulated: json['is_simulated'] as bool? ?? false,
      providerCallSid: json['provider_call_sid'] as String?,
      fromNumberMasked: (json['from_number_masked'] as String?) ?? '****',
      toNumberMasked: (json['to_number_masked'] as String?) ?? '****',
      callerIdNumber: json['caller_id_number'] as String?,
      status: (json['status'] as String?) ?? 'INITIATED',
      recordingStatus: (json['recording_status'] as String?) ?? 'PENDING',
      consentNoticeStatus:
          (json['consent_notice_status'] as String?) ?? 'IN_APP_ACKNOWLEDGED',
      consentNoticeText: json['consent_notice_text'] as String?,
      salespersonNoticeAcknowledgedAt:
          json['salesperson_notice_acknowledged_at'] as String?,
      verifiedClientIp: json['verified_client_ip'] as String?,
      networkVerificationStatus:
          (json['network_verification_status'] as String?) ??
              'VERIFIED_OFFICE_IP',
      failureReason: json['failure_reason'] as String?,
      durationSeconds: (json['duration_seconds'] as num?)?.toInt(),
      conversationDurationSeconds:
          (json['conversation_duration_seconds'] as num?)?.toInt(),
      deduplicated: json['deduplicated'] as bool? ?? false,
      simulationDisclaimer: json['simulation_disclaimer'] as String?,
      initiatedAt: (json['initiated_at'] as String?) ?? '',
      answeredAt: json['answered_at'] as String?,
      endedAt: json['ended_at'] as String?,
      events: evRaw
          .map((e) => CallStatusEventItem.fromJson(e as Map<String, dynamic>))
          .toList(),
      recording:
          recRaw != null ? CallRecordingSummaryItem.fromJson(recRaw) : null,
      aiRecordingId: json['ai_recording_id'] as String?,
      aiBusinessStatus: json['ai_business_status'] as String?,
    );
  }
}

class EmployeeCallingSummaryItem {
  const EmployeeCallingSummaryItem({
    required this.employeeId,
    required this.employeeName,
    required this.totalCalls,
    required this.connectedCalls,
    required this.failedOrUnanswered,
    required this.totalConversationDurationSeconds,
    required this.availableRecordings,
  });

  final String employeeId;
  final String employeeName;
  final int totalCalls;
  final int connectedCalls;
  final int failedOrUnanswered;
  final int totalConversationDurationSeconds;
  final int availableRecordings;

  factory EmployeeCallingSummaryItem.fromJson(Map<String, dynamic> json) {
    return EmployeeCallingSummaryItem(
      employeeId: json['employee_id'] as String,
      employeeName: (json['employee_name'] as String?) ?? 'Employee',
      totalCalls: (json['total_calls'] as num?)?.toInt() ?? 0,
      connectedCalls: (json['connected_calls'] as num?)?.toInt() ?? 0,
      failedOrUnanswered:
          (json['failed_or_unanswered'] as num?)?.toInt() ?? 0,
      totalConversationDurationSeconds:
          (json['total_conversation_duration_seconds'] as num?)?.toInt() ?? 0,
      availableRecordings:
          (json['available_recordings'] as num?)?.toInt() ?? 0,
    );
  }
}

class CallingSummaryResponse {
  const CallingSummaryResponse({
    required this.totalCalls,
    required this.connectedCalls,
    required this.failedAndUnansweredCalls,
    required this.totalConversationDurationSeconds,
    required this.totalDurationSeconds,
    required this.availableRecordings,
    required this.failedRecordingDownloads,
    required this.simulatedCalls,
    required this.realCalls,
    required this.employeeBreakdown,
  });

  final int totalCalls;
  final int connectedCalls;
  final int failedAndUnansweredCalls;
  final int totalConversationDurationSeconds;
  final int totalDurationSeconds;
  final int availableRecordings;
  final int failedRecordingDownloads;
  final int simulatedCalls;
  final int realCalls;
  final List<EmployeeCallingSummaryItem> employeeBreakdown;

  factory CallingSummaryResponse.fromJson(Map<String, dynamic> json) {
    final breakdownRaw =
        json['employee_breakdown'] as List<dynamic>? ?? const [];
    return CallingSummaryResponse(
      totalCalls: (json['total_calls'] as num?)?.toInt() ?? 0,
      connectedCalls: (json['connected_calls'] as num?)?.toInt() ?? 0,
      failedAndUnansweredCalls:
          (json['failed_and_unanswered_calls'] as num?)?.toInt() ?? 0,
      totalConversationDurationSeconds:
          (json['total_conversation_duration_seconds'] as num?)?.toInt() ?? 0,
      totalDurationSeconds:
          (json['total_duration_seconds'] as num?)?.toInt() ?? 0,
      availableRecordings:
          (json['available_recordings'] as num?)?.toInt() ?? 0,
      failedRecordingDownloads:
          (json['failed_recording_downloads'] as num?)?.toInt() ?? 0,
      simulatedCalls: (json['simulated_calls'] as num?)?.toInt() ?? 0,
      realCalls: (json['real_calls'] as num?)?.toInt() ?? 0,
      employeeBreakdown: breakdownRaw
          .map(
            (e) =>
                EmployeeCallingSummaryItem.fromJson(e as Map<String, dynamic>),
          )
          .toList(),
    );
  }
}
