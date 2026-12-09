/// Phase 6.5 Admin Mobile AI Intelligence DTOs (zero sensitive credential exposure).
class UnifiedIntelligenceOverviewMobile {
  const UnifiedIntelligenceOverviewMobile({
    required this.totalAuthorizedRecordings,
    required this.analyzedRecordings,
    required this.awaitingAnalysisRecordings,
    required this.currentlyProcessingRecordings,
    required this.completedAiReports,
    required this.needsAdminInputRecordings,
    required this.failedPipelineRecordings,
    required this.totalPolicyConcerns,
    required this.highPriorityFindings,
    required this.pendingReviews,
    required this.confirmedPolicyConcerns,
    required this.falsePositiveFindings,
    required this.resolvedFindings,
    required this.priceDiscrepancyCount,
    required this.verifiedPriceDiscrepancies,
    required this.unverifiedPriceDiscrepancies,
    required this.unreadNotificationsCount,
    required this.findingsByCategory,
    required this.overviewDisclaimer,
    this.noConcernsDetectedConversations = 0,
    this.conversationsRequiringReview = 0,
    this.analysisVolumeSeries = const [],
    this.recentConversationInsights = const [],
  });

  final int totalAuthorizedRecordings;
  final int analyzedRecordings;
  final int awaitingAnalysisRecordings;
  final int currentlyProcessingRecordings;
  final int completedAiReports;
  final int needsAdminInputRecordings;
  final int failedPipelineRecordings;
  final int totalPolicyConcerns;
  final int highPriorityFindings;
  final int pendingReviews;
  final int confirmedPolicyConcerns;
  final int falsePositiveFindings;
  final int resolvedFindings;
  final int priceDiscrepancyCount;
  final int verifiedPriceDiscrepancies;
  final int unverifiedPriceDiscrepancies;
  final int unreadNotificationsCount;
  final List<AiChartCountPoint> findingsByCategory;
  final String overviewDisclaimer;
  final int noConcernsDetectedConversations;
  final int conversationsRequiringReview;
  final List<AiChartDateSeriesMobile> analysisVolumeSeries;
  final List<RecentConversationInsightMobile> recentConversationInsights;

  factory UnifiedIntelligenceOverviewMobile.fromJson(Map<String, dynamic> j) {
    final cats = (j['findings_by_category'] as List<dynamic>? ?? const [])
        .map((e) => AiChartCountPoint.fromJson(e as Map<String, dynamic>))
        .toList();
    final vol = (j['analysis_volume_series'] as List<dynamic>? ?? const [])
        .map((e) =>
            AiChartDateSeriesMobile.fromJson(e as Map<String, dynamic>))
        .toList();
    final recents =
        (j['recent_conversation_insights'] as List<dynamic>? ?? const [])
            .map((e) => RecentConversationInsightMobile.fromJson(
                e as Map<String, dynamic>))
            .toList();
    return UnifiedIntelligenceOverviewMobile(
      totalAuthorizedRecordings:
          (j['total_authorized_recordings'] as num?)?.toInt() ?? 0,
      analyzedRecordings: (j['analyzed_recordings'] as num?)?.toInt() ?? 0,
      awaitingAnalysisRecordings:
          (j['awaiting_analysis_recordings'] as num?)?.toInt() ?? 0,
      currentlyProcessingRecordings:
          (j['currently_processing_recordings'] as num?)?.toInt() ?? 0,
      completedAiReports: (j['completed_ai_reports'] as num?)?.toInt() ?? 0,
      needsAdminInputRecordings:
          (j['needs_admin_input_recordings'] as num?)?.toInt() ?? 0,
      failedPipelineRecordings:
          (j['failed_pipeline_recordings'] as num?)?.toInt() ?? 0,
      totalPolicyConcerns: (j['total_policy_concerns'] as num?)?.toInt() ?? 0,
      highPriorityFindings:
          (j['high_priority_findings'] as num?)?.toInt() ?? 0,
      pendingReviews: (j['pending_reviews'] as num?)?.toInt() ?? 0,
      confirmedPolicyConcerns:
          (j['confirmed_policy_concerns'] as num?)?.toInt() ?? 0,
      falsePositiveFindings:
          (j['false_positive_findings'] as num?)?.toInt() ?? 0,
      resolvedFindings: (j['resolved_findings'] as num?)?.toInt() ?? 0,
      priceDiscrepancyCount:
          (j['price_discrepancy_count'] as num?)?.toInt() ?? 0,
      verifiedPriceDiscrepancies:
          (j['verified_price_discrepancies'] as num?)?.toInt() ?? 0,
      unverifiedPriceDiscrepancies:
          (j['unverified_price_discrepancies'] as num?)?.toInt() ?? 0,
      unreadNotificationsCount:
          (j['unread_notifications_count'] as num?)?.toInt() ?? 0,
      findingsByCategory: cats,
      overviewDisclaimer:
          (j['overview_disclaimer'] as String?) ??
          'All findings require human administrator verification.',
      noConcernsDetectedConversations:
          (j['no_concerns_detected_conversations'] as num?)?.toInt() ?? 0,
      conversationsRequiringReview:
          (j['conversations_requiring_review'] as num?)?.toInt() ?? 0,
      analysisVolumeSeries: vol,
      recentConversationInsights: recents,
    );
  }
}

class AiChartDateSeriesMobile {
  const AiChartDateSeriesMobile({
    required this.date,
    required this.analyzedCount,
    required this.completedPipelinesCount,
    required this.conversationsRequiringReview,
    required this.completedReviews,
    required this.priceDiscrepanciesCount,
  });

  final String date;
  final int analyzedCount;
  final int completedPipelinesCount;
  final int conversationsRequiringReview;
  final int completedReviews;
  final int priceDiscrepanciesCount;

  factory AiChartDateSeriesMobile.fromJson(Map<String, dynamic> j) =>
      AiChartDateSeriesMobile(
        date: j['date'] as String? ?? '',
        analyzedCount: (j['analyzed_count'] as num?)?.toInt() ?? 0,
        completedPipelinesCount:
            (j['completed_pipelines_count'] as num?)?.toInt() ?? 0,
        conversationsRequiringReview:
            (j['conversations_requiring_review'] as num?)?.toInt() ?? 0,
        completedReviews: (j['completed_reviews'] as num?)?.toInt() ?? 0,
        priceDiscrepanciesCount:
            (j['price_discrepancies_count'] as num?)?.toInt() ?? 0,
      );
}

class RecentConversationInsightMobile {
  const RecentConversationInsightMobile({
    required this.recordingId,
    required this.title,
    required this.sourceType,
    required this.durationSeconds,
    required this.shortSummary,
    required this.businessStatus,
    required this.pendingReviewsCount,
    required this.hasPriceDiscrepancy,
    required this.qualityWarningsCount,
    this.businessCallId,
    this.customerName,
    this.employeeName,
    this.projectName,
    this.recordedAt,
  });

  final String recordingId;
  final String? businessCallId;
  final String title;
  final String sourceType;
  final String? customerName;
  final String? employeeName;
  final String? projectName;
  final String? recordedAt;
  final double durationSeconds;
  final String shortSummary;
  final String businessStatus;
  final int pendingReviewsCount;
  final bool hasPriceDiscrepancy;
  final int qualityWarningsCount;

  factory RecentConversationInsightMobile.fromJson(Map<String, dynamic> j) =>
      RecentConversationInsightMobile(
        recordingId: j['recording_id'] as String? ?? '',
        businessCallId: j['business_call_id'] as String?,
        title: j['title'] as String? ?? 'Conversation',
        sourceType: j['source_type'] as String? ?? '',
        customerName: j['customer_name'] as String?,
        employeeName: j['employee_name'] as String?,
        projectName: j['project_name'] as String?,
        recordedAt: j['recorded_at'] as String?,
        durationSeconds: (j['duration_seconds'] as num?)?.toDouble() ?? 0,
        shortSummary: j['short_summary'] as String? ?? '',
        businessStatus: j['business_status'] as String? ?? 'AWAITING_ANALYSIS',
        pendingReviewsCount:
            (j['pending_reviews_count'] as num?)?.toInt() ?? 0,
        hasPriceDiscrepancy: j['has_price_discrepancy'] as bool? ?? false,
        qualityWarningsCount:
            (j['quality_warnings_count'] as num?)?.toInt() ?? 0,
      );
}

class CustomerConversationInsightMobile {
  const CustomerConversationInsightMobile({
    required this.customerId,
    required this.customerName,
    required this.totalConversations,
    required this.analyzedConversations,
    required this.discussedProjects,
    required this.preferredConfigurations,
    required this.siteVisitInterestCount,
    required this.bookingInterestCount,
    required this.followUpCommitments,
    required this.discussedRequirements,
    this.lastConversationAt,
    this.budgetRangeInr,
    this.latestRecordingId,
    this.latestBusinessCallId,
    this.latestSummary,
  });

  final String customerId;
  final String customerName;
  final int totalConversations;
  final int analyzedConversations;
  final String? lastConversationAt;
  final List<String> discussedProjects;
  final List<String> preferredConfigurations;
  final String? budgetRangeInr;
  final int siteVisitInterestCount;
  final int bookingInterestCount;
  final List<String> followUpCommitments;
  final List<String> discussedRequirements;
  final String? latestRecordingId;
  final String? latestBusinessCallId;
  final String? latestSummary;

  factory CustomerConversationInsightMobile.fromJson(Map<String, dynamic> j) =>
      CustomerConversationInsightMobile(
        customerId: j['customer_id'] as String? ?? '',
        customerName: j['customer_name'] as String? ?? 'Customer',
        totalConversations: (j['total_conversations'] as num?)?.toInt() ?? 0,
        analyzedConversations:
            (j['analyzed_conversations'] as num?)?.toInt() ?? 0,
        lastConversationAt: j['last_conversation_at'] as String?,
        discussedProjects: (j['discussed_projects'] as List<dynamic>? ?? const [])
            .map((e) => e.toString())
            .toList(),
        preferredConfigurations:
            (j['preferred_configurations'] as List<dynamic>? ?? const [])
                .map((e) => e.toString())
                .toList(),
        budgetRangeInr: j['budget_range_inr'] as String?,
        siteVisitInterestCount:
            (j['site_visit_interest_count'] as num?)?.toInt() ?? 0,
        bookingInterestCount:
            (j['booking_interest_count'] as num?)?.toInt() ?? 0,
        followUpCommitments:
            (j['follow_up_commitments'] as List<dynamic>? ?? const [])
                .map((e) => e.toString())
                .toList(),
        discussedRequirements:
            (j['discussed_requirements'] as List<dynamic>? ?? const [])
                .map((e) => e.toString())
                .toList(),
        latestRecordingId: j['latest_recording_id'] as String?,
        latestBusinessCallId: j['latest_business_call_id'] as String?,
        latestSummary: j['latest_summary'] as String?,
      );
}

class CustomerInsightsMobileResponse {
  const CustomerInsightsMobileResponse({
    required this.totalCustomersWithInsights,
    required this.totalAnalyzedCustomerConversations,
    required this.siteVisitInterestTotal,
    required this.bookingInterestTotal,
    required this.topDiscussedProjects,
    required this.topConfigurations,
    required this.topBudgetRanges,
    required this.commonRequirements,
    required this.customers,
  });

  final int totalCustomersWithInsights;
  final int totalAnalyzedCustomerConversations;
  final int siteVisitInterestTotal;
  final int bookingInterestTotal;
  final List<AiChartCountPoint> topDiscussedProjects;
  final List<AiChartCountPoint> topConfigurations;
  final List<AiChartCountPoint> topBudgetRanges;
  final List<AiChartCountPoint> commonRequirements;
  final List<CustomerConversationInsightMobile> customers;

  factory CustomerInsightsMobileResponse.fromJson(Map<String, dynamic> j) =>
      CustomerInsightsMobileResponse(
        totalCustomersWithInsights:
            (j['total_customers_with_insights'] as num?)?.toInt() ?? 0,
        totalAnalyzedCustomerConversations:
            (j['total_analyzed_customer_conversations'] as num?)?.toInt() ?? 0,
        siteVisitInterestTotal:
            (j['site_visit_interest_total'] as num?)?.toInt() ?? 0,
        bookingInterestTotal:
            (j['booking_interest_total'] as num?)?.toInt() ?? 0,
        topDiscussedProjects:
            (j['top_discussed_projects'] as List<dynamic>? ?? const [])
                .map((e) =>
                    AiChartCountPoint.fromJson(e as Map<String, dynamic>))
                .toList(),
        topConfigurations:
            (j['top_configurations'] as List<dynamic>? ?? const [])
                .map((e) =>
                    AiChartCountPoint.fromJson(e as Map<String, dynamic>))
                .toList(),
        topBudgetRanges:
            (j['top_budget_ranges'] as List<dynamic>? ?? const [])
                .map((e) =>
                    AiChartCountPoint.fromJson(e as Map<String, dynamic>))
                .toList(),
        commonRequirements:
            (j['common_requirements'] as List<dynamic>? ?? const [])
                .map((e) =>
                    AiChartCountPoint.fromJson(e as Map<String, dynamic>))
                .toList(),
        customers: (j['customers'] as List<dynamic>? ?? const [])
            .map((e) => CustomerConversationInsightMobile.fromJson(
                e as Map<String, dynamic>))
            .toList(),
      );
}

class AiChartCountPoint {
  const AiChartCountPoint({required this.label, required this.count, this.key});

  final String label;
  final int count;
  final String? key;

  factory AiChartCountPoint.fromJson(Map<String, dynamic> j) =>
      AiChartCountPoint(
        label: (j['label'] as String?) ?? '',
        count: (j['count'] as num?)?.toInt() ?? 0,
        key: j['key'] as String?,
      );
}

class AiPipelineStageMobile {
  const AiPipelineStageMobile({
    required this.id,
    required this.stageName,
    required this.stageOrder,
    required this.status,
    required this.reusedFromCache,
    required this.retryCount,
    this.warningMessage,
    this.errorMessage,
    this.durationSeconds,
  });

  final String id;
  final String stageName;
  final int stageOrder;
  final String status;
  final bool reusedFromCache;
  final int retryCount;
  final String? warningMessage;
  final String? errorMessage;
  final double? durationSeconds;

  factory AiPipelineStageMobile.fromJson(Map<String, dynamic> j) =>
      AiPipelineStageMobile(
        id: j['id'] as String? ?? '',
        stageName: j['stage_name'] as String? ?? '',
        stageOrder: (j['stage_order'] as num?)?.toInt() ?? 0,
        status: j['status'] as String? ?? 'PENDING',
        reusedFromCache: j['reused_from_cache'] as bool? ?? false,
        retryCount: (j['retry_count'] as num?)?.toInt() ?? 0,
        warningMessage: j['warning_message'] as String?,
        errorMessage: j['error_message'] as String?,
        durationSeconds: (j['duration_seconds'] as num?)?.toDouble(),
      );
}

class AiPipelineRunMobile {
  const AiPipelineRunMobile({
    required this.id,
    required this.audioRecordingId,
    required this.overallStatus,
    required this.currentStage,
    required this.completedStagesCount,
    required this.totalStagesCount,
    required this.retryCount,
    required this.isStale,
    required this.createdAt,
    required this.stages,
    this.recordingTitle,
    this.errorStage,
    this.errorMessage,
    this.totalDurationSeconds,
  });

  final String id;
  final String audioRecordingId;
  final String? recordingTitle;
  final String overallStatus;
  final String currentStage;
  final int completedStagesCount;
  final int totalStagesCount;
  final int retryCount;
  final bool isStale;
  final String? errorStage;
  final String? errorMessage;
  final double? totalDurationSeconds;
  final String createdAt;
  final List<AiPipelineStageMobile> stages;

  factory AiPipelineRunMobile.fromJson(Map<String, dynamic> j) =>
      AiPipelineRunMobile(
        id: j['id'] as String? ?? '',
        audioRecordingId: j['audio_recording_id'] as String? ?? '',
        recordingTitle: j['recording_title'] as String?,
        overallStatus: j['overall_status'] as String? ?? 'NOT_STARTED',
        currentStage: j['current_stage'] as String? ?? '',
        completedStagesCount:
            (j['completed_stages_count'] as num?)?.toInt() ?? 0,
        totalStagesCount: (j['total_stages_count'] as num?)?.toInt() ?? 8,
        retryCount: (j['retry_count'] as num?)?.toInt() ?? 0,
        isStale: j['is_stale'] as bool? ?? false,
        errorStage: j['error_stage'] as String?,
        errorMessage: j['error_message'] as String?,
        totalDurationSeconds: (j['total_duration_seconds'] as num?)?.toDouble(),
        createdAt: j['created_at'] as String? ?? '',
        stages: (j['stages'] as List<dynamic>? ?? const [])
            .map((s) => AiPipelineStageMobile.fromJson(s as Map<String, dynamic>))
            .toList(),
      );
}

class AiRecordingSummaryMobile {
  const AiRecordingSummaryMobile({
    required this.id,
    required this.title,
    required this.sourceType,
    required this.durationSeconds,
    required this.status,
    required this.createdAt,
    required this.pipelineStatus,
    required this.pipelineCompletedStages,
    required this.pipelineTotalStages,
    required this.diarizationStatus,
    required this.analysisStatus,
    required this.priceVerificationStatus,
    this.customerName,
    this.employeeName,
    this.detectedLanguage,
    this.analysisPriority,
    this.analysisFindingsCount,
    this.priceVerificationOutcome,
    this.priceDiscrepancyCount,
    this.recordedAt,
  });

  final String id;
  final String title;
  final String sourceType;
  final double durationSeconds;
  final String status;
  final String createdAt;
  final String? recordedAt;
  final String? customerName;
  final String? employeeName;
  final String? detectedLanguage;
  final String pipelineStatus;
  final int pipelineCompletedStages;
  final int pipelineTotalStages;
  final String diarizationStatus;
  final String analysisStatus;
  final String? analysisPriority;
  final int? analysisFindingsCount;
  final String priceVerificationStatus;
  final String? priceVerificationOutcome;
  final int? priceDiscrepancyCount;

  factory AiRecordingSummaryMobile.fromJson(Map<String, dynamic> j) =>
      AiRecordingSummaryMobile(
        id: j['id'] as String? ?? '',
        title: j['title'] as String? ?? 'Recording',
        sourceType: j['source_type'] as String? ?? 'MANUAL_UPLOAD',
        durationSeconds: (j['duration_seconds'] as num?)?.toDouble() ?? 0,
        status: j['status'] as String? ?? 'AVAILABLE',
        createdAt: j['created_at'] as String? ?? '',
        recordedAt: j['recorded_at'] as String?,
        customerName: j['customer_name'] as String?,
        employeeName: j['employee_name'] as String?,
        detectedLanguage: j['detected_language'] as String?,
        pipelineStatus: j['pipeline_status'] as String? ?? 'NOT_STARTED',
        pipelineCompletedStages:
            (j['pipeline_completed_stages'] as num?)?.toInt() ?? 0,
        pipelineTotalStages:
            (j['pipeline_total_stages'] as num?)?.toInt() ?? 8,
        diarizationStatus: j['diarization_status'] as String? ?? 'NOT_STARTED',
        analysisStatus: j['analysis_status'] as String? ?? 'NOT_STARTED',
        analysisPriority: j['analysis_priority'] as String?,
        analysisFindingsCount:
            (j['analysis_findings_count'] as num?)?.toInt(),
        priceVerificationStatus:
            j['price_verification_status'] as String? ?? 'NOT_STARTED',
        priceVerificationOutcome:
            j['price_verification_outcome'] as String?,
        priceDiscrepancyCount:
            (j['price_discrepancy_count'] as num?)?.toInt(),
      );
}

class AiTranscriptSegmentMobile {
  const AiTranscriptSegmentMobile({
    required this.sequenceIndex,
    required this.startSeconds,
    required this.endSeconds,
    required this.text,
    this.speakerLabel,
    this.displayName,
    this.assignedRole,
  });

  final int sequenceIndex;
  final double startSeconds;
  final double endSeconds;
  final String text;
  final String? speakerLabel;
  final String? displayName;
  final String? assignedRole;
}

class AiAnalysisFindingMobile {
  const AiAnalysisFindingMobile({
    required this.id,
    required this.category,
    required this.reviewPriority,
    required this.exactQuote,
    required this.reason,
    required this.startSeconds,
    required this.endSeconds,
    required this.reviewStatus,
    this.speakerLabel,
    this.verifiedSpeakerRole,
    this.adminReviewNotes,
  });

  final String id;
  final String category;
  final String reviewPriority;
  final String exactQuote;
  final String reason;
  final double startSeconds;
  final double endSeconds;
  final String reviewStatus;
  final String? speakerLabel;
  final String? verifiedSpeakerRole;
  final String? adminReviewNotes;

  factory AiAnalysisFindingMobile.fromJson(Map<String, dynamic> j) =>
      AiAnalysisFindingMobile(
        id: j['id'] as String? ?? '',
        category: j['category'] as String? ?? '',
        reviewPriority: j['review_priority'] as String? ?? 'LOW',
        exactQuote: j['exact_quote'] as String? ?? '',
        reason: j['reason'] as String? ?? '',
        startSeconds: (j['start_seconds'] as num?)?.toDouble() ?? 0,
        endSeconds: (j['end_seconds'] as num?)?.toDouble() ?? 0,
        reviewStatus: j['review_status'] as String? ?? 'PENDING_REVIEW',
        speakerLabel: j['speaker_label'] as String?,
        verifiedSpeakerRole: j['verified_speaker_role'] as String?,
        adminReviewNotes: j['admin_review_notes'] as String?,
      );
}

class AiRecordingDetailMobile {
  const AiRecordingDetailMobile({
    required this.summary,
    required this.mimeType,
    required this.segments,
    required this.analysisOverview,
    required this.analysisFindings,
    this.latestPipelineRun,
    this.reportVersion,
    this.reportSummary,
  });

  final AiRecordingSummaryMobile summary;
  final String mimeType;
  final List<AiTranscriptSegmentMobile> segments;
  final String? analysisOverview;
  final List<AiAnalysisFindingMobile> analysisFindings;
  final AiPipelineRunMobile? latestPipelineRun;
  final int? reportVersion;
  final String? reportSummary;

  factory AiRecordingDetailMobile.fromJson(Map<String, dynamic> j) {
    final summary = AiRecordingSummaryMobile.fromJson(j);
    final latestDiar = j['latest_diarization_result'] as Map<String, dynamic>?;
    final latestTx = j['latest_result'] as Map<String, dynamic>?;

    final segs = <AiTranscriptSegmentMobile>[];
    if (latestDiar != null &&
        (latestDiar['attributed_segments'] as List<dynamic>?)?.isNotEmpty ==
            true) {
      for (final raw
          in (latestDiar['attributed_segments'] as List<dynamic>)) {
        final s = raw as Map<String, dynamic>;
        segs.add(
          AiTranscriptSegmentMobile(
            sequenceIndex: (s['sequence_index'] as num?)?.toInt() ?? 0,
            startSeconds: (s['start_seconds'] as num?)?.toDouble() ?? 0,
            endSeconds: (s['end_seconds'] as num?)?.toDouble() ?? 0,
            text: s['text'] as String? ?? '',
            speakerLabel: s['speaker_label'] as String?,
            displayName: s['display_name'] as String?,
            assignedRole: s['assigned_role'] as String?,
          ),
        );
      }
    } else if (latestTx != null) {
      for (final raw in (latestTx['segments'] as List<dynamic>? ?? const [])) {
        final s = raw as Map<String, dynamic>;
        segs.add(
          AiTranscriptSegmentMobile(
            sequenceIndex: (s['sequence_index'] as num?)?.toInt() ?? 0,
            startSeconds: (s['start_seconds'] as num?)?.toDouble() ?? 0,
            endSeconds: (s['end_seconds'] as num?)?.toDouble() ?? 0,
            text: s['text'] as String? ?? '',
          ),
        );
      }
    }

    final latestAn = j['latest_analysis_result'] as Map<String, dynamic>?;
    final findings = (latestAn?['findings'] as List<dynamic>? ?? const [])
        .map((f) => AiAnalysisFindingMobile.fromJson(f as Map<String, dynamic>))
        .toList();

    final latestPipe = j['latest_pipeline_run'] as Map<String, dynamic>?;
    final latestRep = j['latest_report'] as Map<String, dynamic>?;
    final repPayload = latestRep?['payload'] as Map<String, dynamic>?;

    return AiRecordingDetailMobile(
      summary: summary,
      mimeType: j['mime_type'] as String? ?? 'audio/wav',
      segments: segs,
      analysisOverview: latestAn?['conversation_overview'] as String?,
      analysisFindings: findings,
      latestPipelineRun:
          latestPipe != null ? AiPipelineRunMobile.fromJson(latestPipe) : null,
      reportVersion: (latestRep?['report_version'] as num?)?.toInt(),
      reportSummary: repPayload?['conversation_summary'] as String?,
    );
  }
}

class PriceVerificationFindingMobile {
  const PriceVerificationFindingMobile({
    required this.id,
    required this.outcome,
    required this.reviewPriority,
    required this.reviewStatus,
    required this.explanation,
    this.propertyDisplayLabel,
    this.quotedAmount,
    this.expectedDealValue,
    this.unexplainedDifference,
    this.variancePercentage,
    this.exactQuote,
    this.startSeconds,
    this.adminReviewNotes,
  });

  final String id;
  final String outcome;
  final String reviewPriority;
  final String reviewStatus;
  final String explanation;
  final String? propertyDisplayLabel;
  final String? quotedAmount;
  final String? expectedDealValue;
  final String? unexplainedDifference;
  final String? variancePercentage;
  final String? exactQuote;
  final double? startSeconds;
  final String? adminReviewNotes;

  factory PriceVerificationFindingMobile.fromJson(Map<String, dynamic> j) =>
      PriceVerificationFindingMobile(
        id: j['id'] as String? ?? '',
        outcome: j['outcome'] as String? ?? '',
        reviewPriority: j['review_priority'] as String? ?? 'LOW',
        reviewStatus: j['review_status'] as String? ?? 'PENDING_REVIEW',
        explanation: j['explanation'] as String? ?? '',
        propertyDisplayLabel: j['property_display_label'] as String?,
        quotedAmount: j['quoted_amount'] as String?,
        expectedDealValue: j['expected_deal_value'] as String?,
        unexplainedDifference: j['unexplained_difference'] as String?,
        variancePercentage: j['variance_percentage'] as String?,
        exactQuote: j['exact_quote'] as String?,
        startSeconds: (j['start_seconds'] as num?)?.toDouble(),
        adminReviewNotes: j['admin_review_notes'] as String?,
      );
}

class PriceCandidatePreviewMobile {
  const PriceCandidatePreviewMobile({
    required this.propertyUnitId,
    required this.projectName,
    required this.wingCode,
    required this.unitNumber,
    required this.propertyType,
    required this.approvedTotalPrice,
  });

  final String propertyUnitId;
  final String projectName;
  final String wingCode;
  final String unitNumber;
  final String propertyType;
  final String approvedTotalPrice;

  factory PriceCandidatePreviewMobile.fromJson(Map<String, dynamic> j) =>
      PriceCandidatePreviewMobile(
        propertyUnitId: j['property_unit_id'] as String? ?? '',
        projectName: j['project_name'] as String? ?? '',
        wingCode: j['wing_code'] as String? ?? '',
        unitNumber: j['unit_number'] as String? ?? '',
        propertyType: j['property_type'] as String? ?? '',
        approvedTotalPrice: j['approved_total_price'] as String? ?? '0',
      );
}

class PriceVerificationWorkspaceMobile {
  const PriceVerificationWorkspaceMobile({
    required this.status,
    required this.isStale,
    required this.candidates,
    required this.findings,
    this.overallOutcome,
    this.matchingStatus,
  });

  final String status;
  final bool isStale;
  final String? overallOutcome;
  final String? matchingStatus;
  final List<PriceCandidatePreviewMobile> candidates;
  final List<PriceVerificationFindingMobile> findings;

  factory PriceVerificationWorkspaceMobile.fromJson(Map<String, dynamic> j) {
    final res = j['latest_result'] as Map<String, dynamic>?;
    final rawF = (res?['findings'] as List<dynamic>? ?? const [])
        .map((e) =>
            PriceVerificationFindingMobile.fromJson(e as Map<String, dynamic>))
        .toList();
    final cands =
        (j['company_units_preview'] as List<dynamic>? ?? const [])
            .map((e) =>
                PriceCandidatePreviewMobile.fromJson(e as Map<String, dynamic>))
            .toList();
    return PriceVerificationWorkspaceMobile(
      status: j['status'] as String? ?? 'NOT_STARTED',
      isStale: j['is_stale'] as bool? ?? false,
      overallOutcome: res?['overall_outcome'] as String?,
      matchingStatus: res?['matching_status'] as String?,
      candidates: cands,
      findings: rawF,
    );
  }
}

class UnifiedFindingMobile {
  const UnifiedFindingMobile({
    required this.findingUid,
    required this.sourceKind,
    required this.isInformationalIndicator,
    required this.recordingId,
    required this.recordingTitle,
    required this.entityId,
    required this.category,
    required this.reviewPriority,
    required this.reviewStatus,
    required this.explanation,
    this.customerName,
    this.employeeName,
    this.propertyUnitLabel,
    this.exactQuote,
    this.startSeconds,
    this.quotedAmountInr,
    this.expectedAmountInr,
    this.unexplainedDifferenceInr,
    this.adminReviewNotes,
    this.businessCallId,
    this.projectId,
    this.propertyUnitId,
    this.surroundingContext,
    this.alternativeInterpretation,
    this.recommendedAction,
    this.approvedBasePriceInr,
    this.verifiedChargesInr,
    this.verifiedTaxesInr,
    this.authorizedDiscountInr,
    this.variancePercentage,
    this.pricingVersionUsed,
    this.pricingEffectiveAt,
    this.createdAt,
  });

  final String findingUid;
  final String sourceKind;
  final bool isInformationalIndicator;
  final String recordingId;
  final String recordingTitle;
  final String? customerName;
  final String? employeeName;
  final String? propertyUnitLabel;
  final String entityId;
  final String category;
  final String reviewPriority;
  final String reviewStatus;
  final String? exactQuote;
  final String explanation;
  final double? startSeconds;
  final String? quotedAmountInr;
  final String? expectedAmountInr;
  final String? unexplainedDifferenceInr;
  final String? adminReviewNotes;
  final String? businessCallId;
  final String? projectId;
  final String? propertyUnitId;
  final String? surroundingContext;
  final String? alternativeInterpretation;
  final String? recommendedAction;
  final String? approvedBasePriceInr;
  final String? verifiedChargesInr;
  final String? verifiedTaxesInr;
  final String? authorizedDiscountInr;
  final String? variancePercentage;
  final String? pricingVersionUsed;
  final String? pricingEffectiveAt;
  final String? createdAt;

  factory UnifiedFindingMobile.fromJson(Map<String, dynamic> j) =>
      UnifiedFindingMobile(
        findingUid: j['finding_uid'] as String? ?? '',
        sourceKind: j['source_kind'] as String? ?? '',
        isInformationalIndicator:
            j['is_informational_indicator'] as bool? ?? false,
        recordingId: j['recording_id'] as String? ?? '',
        recordingTitle: j['recording_title'] as String? ?? 'Recording',
        customerName: j['customer_name'] as String?,
        employeeName: j['employee_name'] as String?,
        propertyUnitLabel: j['property_unit_label'] as String?,
        entityId: j['entity_id'] as String? ?? '',
        category: j['category'] as String? ?? '',
        reviewPriority: j['review_priority'] as String? ?? 'LOW',
        reviewStatus: j['review_status'] as String? ?? 'PENDING_REVIEW',
        exactQuote: j['exact_quote'] as String?,
        explanation: j['explanation'] as String? ?? '',
        startSeconds: (j['start_seconds'] as num?)?.toDouble(),
        quotedAmountInr: j['quoted_amount_inr'] as String?,
        expectedAmountInr: j['expected_amount_inr'] as String?,
        unexplainedDifferenceInr: j['unexplained_difference_inr'] as String?,
        adminReviewNotes: j['admin_review_notes'] as String?,
        businessCallId: j['business_call_id'] as String?,
        projectId: j['project_id'] as String?,
        propertyUnitId: j['property_unit_id'] as String?,
        surroundingContext: j['surrounding_context'] as String?,
        alternativeInterpretation: j['alternative_interpretation'] as String?,
        recommendedAction: j['recommended_action'] as String?,
        approvedBasePriceInr: j['approved_base_price_inr'] as String?,
        verifiedChargesInr: j['verified_charges_inr'] as String?,
        verifiedTaxesInr: j['verified_taxes_inr'] as String?,
        authorizedDiscountInr: j['authorized_discount_inr'] as String?,
        variancePercentage: j['variance_percentage'] as String?,
        pricingVersionUsed: j['pricing_version_used'] as String?,
        pricingEffectiveAt: j['pricing_effective_at'] as String?,
        createdAt: j['created_at'] as String?,
      );
}

class AdminNotificationMobile {
  const AdminNotificationMobile({
    required this.id,
    required this.eventType,
    required this.severity,
    required this.title,
    required this.message,
    required this.isRead,
    required this.createdAt,
    this.audioRecordingId,
  });

  final String id;
  final String eventType;
  final String severity;
  final String title;
  final String message;
  final bool isRead;
  final String createdAt;
  final String? audioRecordingId;

  factory AdminNotificationMobile.fromJson(Map<String, dynamic> j) =>
      AdminNotificationMobile(
        id: j['id'] as String? ?? '',
        eventType: j['event_type'] as String? ?? '',
        severity: j['severity'] as String? ?? 'INFO',
        title: j['title'] as String? ?? '',
        message: j['message'] as String? ?? '',
        isRead: j['is_read'] as bool? ?? false,
        createdAt: j['created_at'] as String? ?? '',
        audioRecordingId: j['audio_recording_id'] as String?,
      );
}

class PaginatedNotificationsMobile {
  const PaginatedNotificationsMobile({
    required this.items,
    required this.total,
    required this.unreadCount,
  });

  final List<AdminNotificationMobile> items;
  final int total;
  final int unreadCount;

  factory PaginatedNotificationsMobile.fromJson(Map<String, dynamic> j) =>
      PaginatedNotificationsMobile(
        items: (j['items'] as List<dynamic>? ?? const [])
            .map((e) =>
                AdminNotificationMobile.fromJson(e as Map<String, dynamic>))
            .toList(),
        total: (j['total'] as num?)?.toInt() ?? 0,
        unreadCount: (j['unread_count'] as num?)?.toInt() ?? 0,
      );
}

class AiSystemStatusMobile {
  const AiSystemStatusMobile({
    required this.overallHealth,
    required this.totalQueueLength,
    required this.failedJobsTotal,
    required this.engines,
    required this.workers,
  });

  final String overallHealth;
  final int totalQueueLength;
  final int failedJobsTotal;
  final List<AiEngineStateMobile> engines;
  final List<AiWorkerStateMobile> workers;

  factory AiSystemStatusMobile.fromJson(Map<String, dynamic> j) =>
      AiSystemStatusMobile(
        overallHealth: j['overall_health'] as String? ?? 'DEGRADED',
        totalQueueLength: (j['total_queue_length'] as num?)?.toInt() ?? 0,
        failedJobsTotal: (j['failed_jobs_total'] as num?)?.toInt() ?? 0,
        engines: (j['engines'] as List<dynamic>? ?? const [])
            .map((e) => AiEngineStateMobile.fromJson(e as Map<String, dynamic>))
            .toList(),
        workers: (j['workers'] as List<dynamic>? ?? const [])
            .map((w) => AiWorkerStateMobile.fromJson(w as Map<String, dynamic>))
            .toList(),
      );
}

class AiEngineStateMobile {
  const AiEngineStateMobile({
    required this.name,
    required this.available,
    required this.modelOrVersion,
    required this.detail,
  });

  final String name;
  final bool available;
  final String modelOrVersion;
  final String detail;

  factory AiEngineStateMobile.fromJson(Map<String, dynamic> j) =>
      AiEngineStateMobile(
        name: j['name'] as String? ?? '',
        available: j['available'] as bool? ?? false,
        modelOrVersion: j['model_or_version'] as String? ?? '',
        detail: j['detail'] as String? ?? '',
      );
}

class AiWorkerStateMobile {
  const AiWorkerStateMobile({
    required this.workerKind,
    required this.status,
    required this.queuedCount,
    required this.processingCount,
    required this.failedCount,
  });

  final String workerKind;
  final String status;
  final int queuedCount;
  final int processingCount;
  final int failedCount;

  factory AiWorkerStateMobile.fromJson(Map<String, dynamic> j) =>
      AiWorkerStateMobile(
        workerKind: j['worker_kind'] as String? ?? '',
        status: j['status'] as String? ?? 'IDLE',
        queuedCount: (j['queued_count'] as num?)?.toInt() ?? 0,
        processingCount: (j['processing_count'] as num?)?.toInt() ?? 0,
        failedCount: (j['failed_count'] as num?)?.toInt() ?? 0,
      );
}

class ProcessingQueueMobile {
  const ProcessingQueueMobile({
    required this.activeRuns,
    required this.recentRuns,
    required this.queuedStageJobsCount,
    required this.processingStageJobsCount,
    required this.failedStageJobsCount,
  });

  final List<AiPipelineRunMobile> activeRuns;
  final List<AiPipelineRunMobile> recentRuns;
  final int queuedStageJobsCount;
  final int processingStageJobsCount;
  final int failedStageJobsCount;

  factory ProcessingQueueMobile.fromJson(Map<String, dynamic> j) =>
      ProcessingQueueMobile(
        activeRuns: (j['active_runs'] as List<dynamic>? ?? const [])
            .map((e) => AiPipelineRunMobile.fromJson(e as Map<String, dynamic>))
            .toList(),
        recentRuns: (j['recent_runs'] as List<dynamic>? ?? const [])
            .map((e) => AiPipelineRunMobile.fromJson(e as Map<String, dynamic>))
            .toList(),
        queuedStageJobsCount:
            (j['queued_stage_jobs_count'] as num?)?.toInt() ?? 0,
        processingStageJobsCount:
            (j['processing_stage_jobs_count'] as num?)?.toInt() ?? 0,
        failedStageJobsCount:
            (j['failed_stage_jobs_count'] as num?)?.toInt() ?? 0,
      );
}
