import '../utils/formatters.dart';

class PaginatedList<T> {
  const PaginatedList({
    required this.items,
    required this.total,
    required this.page,
    required this.pageSize,
  });

  final List<T> items;
  final int total;
  final int page;
  final int pageSize;
}

class ProjectItem {
  const ProjectItem({
    required this.id,
    required this.companyId,
    required this.name,
    required this.code,
    this.description,
    required this.address,
    required this.city,
    required this.state,
    required this.pinCode,
    this.reraNumber,
    required this.projectType,
    this.startDate,
    this.expectedCompletionDate,
    required this.status,
    required this.constructionProgressPercent,
    required this.isPublished,
    required this.isArchived,
  });

  final String id;
  final String companyId;
  final String name;
  final String code;
  final String? description;
  final String address;
  final String city;
  final String state;
  final String pinCode;
  final String? reraNumber;
  final String projectType;
  final String? startDate;
  final String? expectedCompletionDate;
  final String status;
  final double constructionProgressPercent;
  final bool isPublished;
  final bool isArchived;

  factory ProjectItem.fromJson(Map<String, dynamic> json) {
    return ProjectItem(
      id: json['id'] as String,
      companyId: json['company_id'] as String,
      name: json['name'] as String,
      code: json['code'] as String,
      description: json['description'] as String?,
      address: json['address'] as String,
      city: json['city'] as String,
      state: json['state'] as String,
      pinCode: json['pin_code'] as String,
      reraNumber: json['rera_number'] as String?,
      projectType: json['project_type'] as String,
      startDate: json['start_date'] as String?,
      expectedCompletionDate: json['expected_completion_date'] as String?,
      status: json['status'] as String,
      constructionProgressPercent:
          parseDecimal(json['construction_progress_percent']),
      isPublished: json['is_published'] as bool? ?? false,
      isArchived: json['is_archived'] as bool? ?? false,
    );
  }
}

class WingItem {
  const WingItem({
    required this.id,
    required this.projectId,
    required this.name,
    required this.code,
    required this.totalFloors,
    required this.constructionProgressPercent,
  });

  final String id;
  final String projectId;
  final String name;
  final String code;
  final int totalFloors;
  final double constructionProgressPercent;

  factory WingItem.fromJson(Map<String, dynamic> json) {
    return WingItem(
      id: json['id'] as String,
      projectId: json['project_id'] as String,
      name: json['name'] as String,
      code: json['code'] as String,
      totalFloors: (json['total_floors'] as num?)?.toInt() ?? 1,
      constructionProgressPercent:
          parseDecimal(json['construction_progress_percent']),
    );
  }
}

class FloorItem {
  const FloorItem({
    required this.id,
    required this.projectId,
    required this.wingId,
    required this.floorNumber,
    required this.label,
  });

  final String id;
  final String projectId;
  final String wingId;
  final int floorNumber;
  final String label;

  factory FloorItem.fromJson(Map<String, dynamic> json) {
    return FloorItem(
      id: json['id'] as String,
      projectId: json['project_id'] as String,
      wingId: json['wing_id'] as String,
      floorNumber: (json['floor_number'] as num?)?.toInt() ?? 0,
      label: json['label'] as String,
    );
  }
}

class PropertyUnitItem {
  const PropertyUnitItem({
    required this.id,
    required this.projectId,
    required this.wingId,
    required this.floorId,
    required this.unitNumber,
    required this.propertyType,
    required this.carpetAreaSqft,
    this.builtUpAreaSqft,
    this.facing,
    this.description,
    required this.approvedBasePrice,
    required this.additionalCharges,
    required this.applicableTaxes,
    required this.approvedTotalPrice,
    required this.pricingVersion,
    required this.availabilityStatus,
    required this.constructionStatus,
    required this.isPublished,
  });

  final String id;
  final String projectId;
  final String wingId;
  final String floorId;
  final String unitNumber;
  final String propertyType;
  final double carpetAreaSqft;
  final double? builtUpAreaSqft;
  final String? facing;
  final String? description;
  final double approvedBasePrice;
  final double additionalCharges;
  final double applicableTaxes;
  final double approvedTotalPrice;
  final int pricingVersion;
  final String availabilityStatus;
  final String constructionStatus;
  final bool isPublished;

  factory PropertyUnitItem.fromJson(Map<String, dynamic> json) {
    return PropertyUnitItem(
      id: json['id'] as String,
      projectId: json['project_id'] as String,
      wingId: json['wing_id'] as String,
      floorId: json['floor_id'] as String,
      unitNumber: json['unit_number'] as String,
      propertyType: json['property_type'] as String,
      carpetAreaSqft: parseDecimal(json['carpet_area_sqft']),
      builtUpAreaSqft: json['built_up_area_sqft'] != null
          ? parseDecimal(json['built_up_area_sqft'])
          : null,
      facing: json['facing'] as String?,
      description: json['description'] as String?,
      approvedBasePrice: parseDecimal(json['approved_base_price']),
      additionalCharges: parseDecimal(json['additional_charges']),
      applicableTaxes: parseDecimal(json['applicable_taxes']),
      approvedTotalPrice: parseDecimal(json['approved_total_price']),
      pricingVersion: (json['pricing_version'] as num?)?.toInt() ?? 1,
      availabilityStatus: json['availability_status'] as String,
      constructionStatus: json['construction_status'] as String,
      isPublished: json['is_published'] as bool? ?? false,
    );
  }
}

class PropertyPriceHistoryItem {
  const PropertyPriceHistoryItem({
    required this.id,
    required this.pricingVersion,
    this.oldTotalPrice,
    required this.newTotalPrice,
    required this.changeReason,
    required this.createdAt,
  });

  final String id;
  final int pricingVersion;
  final double? oldTotalPrice;
  final double newTotalPrice;
  final String changeReason;
  final String createdAt;

  factory PropertyPriceHistoryItem.fromJson(Map<String, dynamic> json) {
    return PropertyPriceHistoryItem(
      id: json['id'] as String,
      pricingVersion: (json['pricing_version'] as num?)?.toInt() ?? 1,
      oldTotalPrice: json['old_total_price'] != null
          ? parseDecimal(json['old_total_price'])
          : null,
      newTotalPrice: parseDecimal(json['new_total_price']),
      changeReason: json['change_reason'] as String,
      createdAt: json['created_at'] as String,
    );
  }
}

class CustomerItem {
  const CustomerItem({
    required this.id,
    required this.fullName,
    required this.primaryPhone,
    this.alternatePhone,
    this.email,
    this.budgetMin,
    this.budgetMax,
    this.preferredLocation,
    this.preferredPropertyType,
    this.purchasePurpose,
    this.expectedPurchaseTimeline,
    this.requirements,
    this.notes,
    required this.source,
    required this.contactConsent,
    required this.preferredChannel,
    this.createdByName,
    this.assignedToUserId,
    this.assignedToName,
    this.initialLeadId,
  });

  final String id;
  final String fullName;
  final String primaryPhone;
  final String? alternatePhone;
  final String? email;
  final double? budgetMin;
  final double? budgetMax;
  final String? preferredLocation;
  final String? preferredPropertyType;
  final String? purchasePurpose;
  final String? expectedPurchaseTimeline;
  final String? requirements;
  final String? notes;
  final String source;
  final bool contactConsent;
  final String preferredChannel;
  final String? createdByName;
  final String? assignedToUserId;
  final String? assignedToName;
  final String? initialLeadId;

  factory CustomerItem.fromJson(Map<String, dynamic> json) {
    return CustomerItem(
      id: json['id'] as String,
      fullName: json['full_name'] as String,
      primaryPhone: json['primary_phone'] as String,
      alternatePhone: json['alternate_phone'] as String?,
      email: json['email'] as String?,
      budgetMin: json['budget_min'] != null
          ? parseDecimal(json['budget_min'])
          : null,
      budgetMax: json['budget_max'] != null
          ? parseDecimal(json['budget_max'])
          : null,
      preferredLocation: json['preferred_location'] as String?,
      preferredPropertyType: json['preferred_property_type'] as String?,
      purchasePurpose: json['purchase_purpose'] as String?,
      expectedPurchaseTimeline: json['expected_purchase_timeline'] as String?,
      requirements: json['requirements'] as String?,
      notes: json['notes'] as String?,
      source: json['source'] as String? ?? 'WALK_IN',
      contactConsent: json['contact_consent'] as bool? ?? true,
      preferredChannel: json['preferred_channel'] as String? ?? 'PHONE',
      createdByName: json['created_by_name'] as String?,
      assignedToUserId: json['assigned_to_user_id'] as String?,
      assignedToName: json['assigned_to_name'] as String?,
      initialLeadId: json['initial_lead_id'] as String?,
    );
  }
}

class LeadItem {
  const LeadItem({
    required this.id,
    required this.customerId,
    this.interestedProjectId,
    this.interestedUnitId,
    this.assignedToUserId,
    required this.priority,
    required this.status,
    this.nextFollowUpAt,
    this.notes,
    required this.createdAt,
  });

  final String id;
  final String customerId;
  final String? interestedProjectId;
  final String? interestedUnitId;
  final String? assignedToUserId;
  final String priority;
  final String status;
  final String? nextFollowUpAt;
  final String? notes;
  final String createdAt;

  factory LeadItem.fromJson(Map<String, dynamic> json) {
    return LeadItem(
      id: json['id'] as String,
      customerId: json['customer_id'] as String,
      interestedProjectId: json['interested_project_id'] as String?,
      interestedUnitId: json['interested_unit_id'] as String?,
      assignedToUserId: json['assigned_to_user_id'] as String?,
      priority: json['priority'] as String,
      status: json['status'] as String,
      nextFollowUpAt: json['next_follow_up_at'] as String?,
      notes: json['notes'] as String?,
      createdAt: json['created_at'] as String,
    );
  }
}

class LeadActivityItem {
  const LeadActivityItem({
    required this.id,
    required this.activityType,
    this.previousStatus,
    this.newStatus,
    this.note,
    this.followUpAt,
    required this.createdAt,
  });

  final String id;
  final String activityType;
  final String? previousStatus;
  final String? newStatus;
  final String? note;
  final String? followUpAt;
  final String createdAt;

  factory LeadActivityItem.fromJson(Map<String, dynamic> json) {
    return LeadActivityItem(
      id: json['id'] as String,
      activityType: json['activity_type'] as String,
      previousStatus: json['previous_status'] as String?,
      newStatus: json['new_status'] as String?,
      note: json['note'] as String?,
      followUpAt: json['follow_up_at'] as String?,
      createdAt: json['created_at'] as String,
    );
  }
}

class LeadDetailItem extends LeadItem {
  const LeadDetailItem({
    required super.id,
    required super.customerId,
    super.interestedProjectId,
    super.interestedUnitId,
    super.assignedToUserId,
    required super.priority,
    required super.status,
    super.nextFollowUpAt,
    super.notes,
    required super.createdAt,
    required this.customer,
    required this.activities,
  });

  final CustomerItem customer;
  final List<LeadActivityItem> activities;

  factory LeadDetailItem.fromJson(Map<String, dynamic> json) {
    final activitiesJson = json['activities'] as List<dynamic>? ?? const [];
    return LeadDetailItem(
      id: json['id'] as String,
      customerId: json['customer_id'] as String,
      interestedProjectId: json['interested_project_id'] as String?,
      interestedUnitId: json['interested_unit_id'] as String?,
      assignedToUserId: json['assigned_to_user_id'] as String?,
      priority: json['priority'] as String,
      status: json['status'] as String,
      nextFollowUpAt: json['next_follow_up_at'] as String?,
      notes: json['notes'] as String?,
      createdAt: json['created_at'] as String,
      customer: CustomerItem.fromJson(json['customer'] as Map<String, dynamic>),
      activities: activitiesJson
          .map((e) => LeadActivityItem.fromJson(e as Map<String, dynamic>))
          .toList(),
    );
  }
}

class MilestoneItem {
  const MilestoneItem({
    required this.id,
    required this.projectId,
    this.wingId,
    required this.name,
    this.description,
    this.targetDate,
    required this.completionPercent,
    required this.status,
    required this.sortOrder,
  });

  final String id;
  final String projectId;
  final String? wingId;
  final String name;
  final String? description;
  final String? targetDate;
  final double completionPercent;
  final String status;
  final int sortOrder;

  factory MilestoneItem.fromJson(Map<String, dynamic> json) {
    return MilestoneItem(
      id: json['id'] as String,
      projectId: json['project_id'] as String,
      wingId: json['wing_id'] as String?,
      name: json['name'] as String,
      description: json['description'] as String?,
      targetDate: json['target_date'] as String?,
      completionPercent: parseDecimal(json['completion_percent']),
      status: json['status'] as String,
      sortOrder: (json['sort_order'] as num?)?.toInt() ?? 0,
    );
  }
}

class ConstructionMediaItem {
  const ConstructionMediaItem({
    required this.id,
    required this.originalFilename,
    required this.mimeType,
    required this.sizeBytes,
  });

  final String id;
  final String originalFilename;
  final String mimeType;
  final int sizeBytes;

  factory ConstructionMediaItem.fromJson(Map<String, dynamic> json) {
    return ConstructionMediaItem(
      id: json['id'] as String,
      originalFilename: json['original_filename'] as String,
      mimeType: json['mime_type'] as String,
      sizeBytes: (json['size_bytes'] as num?)?.toInt() ?? 0,
    );
  }
}

class ConstructionUpdateItem {
  const ConstructionUpdateItem({
    required this.id,
    required this.projectId,
    this.wingId,
    this.milestoneId,
    required this.title,
    required this.description,
    required this.updateDate,
    required this.progressPercent,
    required this.approvalStatus,
    required this.isPublished,
    this.reviewNotes,
    required this.mediaItems,
    required this.createdAt,
  });

  final String id;
  final String projectId;
  final String? wingId;
  final String? milestoneId;
  final String title;
  final String description;
  final String updateDate;
  final double progressPercent;
  final String approvalStatus;
  final bool isPublished;
  final String? reviewNotes;
  final List<ConstructionMediaItem> mediaItems;
  final String createdAt;

  factory ConstructionUpdateItem.fromJson(Map<String, dynamic> json) {
    final mediaJson = json['media_items'] as List<dynamic>? ?? const [];
    return ConstructionUpdateItem(
      id: json['id'] as String,
      projectId: json['project_id'] as String,
      wingId: json['wing_id'] as String?,
      milestoneId: json['milestone_id'] as String?,
      title: json['title'] as String,
      description: json['description'] as String,
      updateDate: json['update_date'] as String,
      progressPercent: parseDecimal(json['progress_percent']),
      approvalStatus: json['approval_status'] as String,
      isPublished: json['is_published'] as bool? ?? false,
      reviewNotes: json['review_notes'] as String?,
      mediaItems: mediaJson
          .map((e) => ConstructionMediaItem.fromJson(e as Map<String, dynamic>))
          .toList(),
      createdAt: json['created_at'] as String,
    );
  }
}

class BookingItem {
  const BookingItem({
    required this.id,
    required this.bookingReference,
    required this.customerId,
    this.leadId,
    required this.propertyUnitId,
    required this.salespersonId,
    required this.approvedTotalPriceSnapshot,
    required this.pricingVersionSnapshot,
    required this.proposedPrice,
    required this.hasPriceException,
    required this.priceVarianceAmount,
    required this.priceExceptionAuthorized,
    this.bookingAmount,
    required this.status,
    required this.reservationExpiresAt,
    required this.requestedAt,
    this.reviewRemarks,
  });

  final String id;
  final String bookingReference;
  final String customerId;
  final String? leadId;
  final String propertyUnitId;
  final String salespersonId;
  final double approvedTotalPriceSnapshot;
  final int pricingVersionSnapshot;
  final double proposedPrice;
  final bool hasPriceException;
  final double priceVarianceAmount;
  final bool priceExceptionAuthorized;
  final double? bookingAmount;
  final String status;
  final String reservationExpiresAt;
  final String requestedAt;
  final String? reviewRemarks;

  factory BookingItem.fromJson(Map<String, dynamic> json) {
    return BookingItem(
      id: json['id'] as String,
      bookingReference: json['booking_reference'] as String,
      customerId: json['customer_id'] as String,
      leadId: json['lead_id'] as String?,
      propertyUnitId: json['property_unit_id'] as String,
      salespersonId: json['salesperson_id'] as String,
      approvedTotalPriceSnapshot:
          parseDecimal(json['approved_total_price_snapshot']),
      pricingVersionSnapshot:
          (json['pricing_version_snapshot'] as num?)?.toInt() ?? 1,
      proposedPrice: parseDecimal(json['proposed_price']),
      hasPriceException: json['has_price_exception'] as bool? ?? false,
      priceVarianceAmount: parseDecimal(json['price_variance_amount']),
      priceExceptionAuthorized:
          json['price_exception_authorized'] as bool? ?? false,
      bookingAmount: json['booking_amount'] != null
          ? parseDecimal(json['booking_amount'])
          : null,
      status: json['status'] as String,
      reservationExpiresAt: json['reservation_expires_at'] as String,
      requestedAt: json['requested_at'] as String,
      reviewRemarks: json['review_remarks'] as String?,
    );
  }
}

class SalespersonStatsSummary {
  const SalespersonStatsSummary({
    required this.salespersonId,
    required this.fullName,
    required this.email,
    required this.assignedLeadsTotal,
    required this.activeLeads,
    required this.convertedLeads,
    required this.upcomingFollowUps,
    required this.overdueFollowUps,
    required this.pendingBookings,
    required this.approvedBookings,
    required this.bookedPropertyValueInr,
    required this.collectedRevenueInr,
  });

  final String salespersonId;
  final String fullName;
  final String email;
  final int assignedLeadsTotal;
  final int activeLeads;
  final int convertedLeads;
  final int upcomingFollowUps;
  final int overdueFollowUps;
  final int pendingBookings;
  final int approvedBookings;
  final double bookedPropertyValueInr;
  final double collectedRevenueInr;

  factory SalespersonStatsSummary.fromJson(Map<String, dynamic> json) {
    return SalespersonStatsSummary(
      salespersonId: json['salesperson_id'] as String,
      fullName: json['full_name'] as String,
      email: json['email'] as String,
      assignedLeadsTotal: (json['assigned_leads_total'] as num?)?.toInt() ?? 0,
      activeLeads: (json['active_leads'] as num?)?.toInt() ?? 0,
      convertedLeads: (json['converted_leads'] as num?)?.toInt() ?? 0,
      upcomingFollowUps: (json['upcoming_follow_ups'] as num?)?.toInt() ?? 0,
      overdueFollowUps: (json['overdue_follow_ups'] as num?)?.toInt() ?? 0,
      pendingBookings: (json['pending_bookings'] as num?)?.toInt() ?? 0,
      approvedBookings: (json['approved_bookings'] as num?)?.toInt() ?? 0,
      bookedPropertyValueInr:
          parseDecimal(json['booked_property_value_inr']),
      collectedRevenueInr: parseDecimal(json['collected_revenue_inr']),
    );
  }
}

class AdminDashboardSummary {
  const AdminDashboardSummary({
    required this.totalProjects,
    required this.publishedProjects,
    required this.totalUnits,
    required this.availableUnits,
    required this.onHoldUnits,
    required this.reservedUnits,
    required this.bookedUnits,
    required this.soldUnits,
    required this.totalCustomers,
    required this.activeLeads,
    required this.leadsByStatus,
    required this.upcomingFollowUps,
    required this.overdueFollowUps,
    required this.pendingBookingApprovals,
    required this.averageConstructionProgressPercent,
    required this.bookedPropertyValueInr,
    required this.pendingBookingValueInr,
    required this.requestedBookingAmountInr,
    required this.collectedRevenueInr,
    required this.revenueClassificationNote,
  });

  final int totalProjects;
  final int publishedProjects;
  final int totalUnits;
  final int availableUnits;
  final int onHoldUnits;
  final int reservedUnits;
  final int bookedUnits;
  final int soldUnits;
  final int totalCustomers;
  final int activeLeads;
  final Map<String, int> leadsByStatus;
  final int upcomingFollowUps;
  final int overdueFollowUps;
  final int pendingBookingApprovals;
  final double averageConstructionProgressPercent;
  final double bookedPropertyValueInr;
  final double pendingBookingValueInr;
  final double requestedBookingAmountInr;
  final double collectedRevenueInr;
  final String revenueClassificationNote;

  factory AdminDashboardSummary.fromJson(Map<String, dynamic> json) {
    final rawMap = json['leads_by_status'] as Map<String, dynamic>? ?? const {};
    return AdminDashboardSummary(
      totalProjects: (json['total_projects'] as num?)?.toInt() ?? 0,
      publishedProjects: (json['published_projects'] as num?)?.toInt() ?? 0,
      totalUnits: (json['total_units'] as num?)?.toInt() ?? 0,
      availableUnits: (json['available_units'] as num?)?.toInt() ?? 0,
      onHoldUnits: (json['on_hold_units'] as num?)?.toInt() ?? 0,
      reservedUnits: (json['reserved_units'] as num?)?.toInt() ?? 0,
      bookedUnits: (json['booked_units'] as num?)?.toInt() ?? 0,
      soldUnits: (json['sold_units'] as num?)?.toInt() ?? 0,
      totalCustomers: (json['total_customers'] as num?)?.toInt() ?? 0,
      activeLeads: (json['active_leads'] as num?)?.toInt() ?? 0,
      leadsByStatus: rawMap.map(
        (key, value) => MapEntry(key, (value as num?)?.toInt() ?? 0),
      ),
      upcomingFollowUps: (json['upcoming_follow_ups'] as num?)?.toInt() ?? 0,
      overdueFollowUps: (json['overdue_follow_ups'] as num?)?.toInt() ?? 0,
      pendingBookingApprovals:
          (json['pending_booking_approvals'] as num?)?.toInt() ?? 0,
      averageConstructionProgressPercent:
          parseDecimal(json['average_construction_progress_percent']),
      bookedPropertyValueInr:
          parseDecimal(json['booked_property_value_inr']),
      pendingBookingValueInr:
          parseDecimal(json['pending_booking_value_inr']),
      requestedBookingAmountInr:
          parseDecimal(json['requested_booking_amount_inr']),
      collectedRevenueInr: parseDecimal(json['collected_revenue_inr']),
      revenueClassificationNote:
          json['revenue_classification_note'] as String? ?? '',
    );
  }
}
