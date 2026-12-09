import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:http/http.dart' as http;
import 'package:http_parser/http_parser.dart';

import '../config/app_config.dart';
import '../models/ai_models.dart';
import '../models/auth_models.dart';
import '../models/calling_models.dart';
import '../models/crm_models.dart';
import '../storage/secure_session_storage.dart';

class ApiException implements Exception {
  const ApiException(
    this.statusCode,
    this.message, {
    this.code,
    this.ownedByCaller,
    this.existingCustomerId,
  });

  final int statusCode;
  final String message;
  final String? code;
  final bool? ownedByCaller;
  final String? existingCustomerId;

  @override
  String toString() => message;
}

class ApiClient {
  ApiClient({
    required this.storage,
    http.Client? httpClient,
    String? baseUrl,
    this.onSessionInvalidated,
  })  : _httpClient = httpClient ?? http.Client(),
        _baseUrl = baseUrl ?? AppConfig.apiBaseUrl;

  final SessionStorage storage;
  final http.Client _httpClient;
  final String _baseUrl;
  final void Function(String? reason)? onSessionInvalidated;

  Future<AuthTokens?>? _refreshInFlight;

  Future<LoginResult> login({
    required String email,
    required String password,
  }) async {
    final response = await _sendRaw(
      'POST',
      '/api/v1/auth/login',
      body: {
        'email': email.trim(),
        'password': password,
        'client_type': 'MOBILE_APP',
      },
    );

    final body = _decodeJsonMap(response);
    final accessToken = body['access_token'] as String?;
    final refreshToken = body['refresh_token'] as String?;
    if (accessToken == null || refreshToken == null) {
      throw const ApiException(500, 'Invalid token response from server.');
    }

    final tokens = AuthTokens(
      accessToken: accessToken,
      refreshToken: refreshToken,
    );
    await storage.writeTokens(tokens);

    final verifiedUser = await getMe();
    return LoginResult(tokens: tokens, user: verifiedUser);
  }

  Future<AuthenticatedUser> getMe() async {
    final data = await _authorizedRequest('GET', '/api/v1/auth/me');
    return AuthenticatedUser.fromJson(data as Map<String, dynamic>);
  }

  Future<void> logout() async {
    final tokens = await storage.readTokens();
    try {
      if (tokens != null) {
        await _sendRaw(
          'POST',
          '/api/v1/auth/logout',
          headers: {'Authorization': 'Bearer ${tokens.accessToken}'},
          body: {'refresh_token': tokens.refreshToken, 'revoke_all': true},
        );
      }
    } catch (_) {
      // Clear local credentials even if network or session already expired.
    } finally {
      await storage.clear();
    }
  }

  Future<void> changePassword({
    required String currentPassword,
    required String newPassword,
  }) async {
    await _authorizedRequest(
      'POST',
      '/api/v1/auth/change-password',
      body: {
        'current_password': currentPassword,
        'new_password': newPassword,
      },
    );
    await storage.clear();
  }

  /// Validate a single-use employee activation token without consuming it.
  Future<ActivationTokenValidation> validateActivationToken(String token) async {
    final path = _withQuery('/api/v1/auth/activate/validate', {
      'token': token.trim(),
    });
    final response = await _sendRaw('GET', path);
    return ActivationTokenValidation.fromJson(_decodeJsonMap(response));
  }

  /// Activate a pending employee account with a single-use token and password.
  Future<ActivationResult> activateAccount({
    required String token,
    required String password,
  }) async {
    final response = await _sendRaw(
      'POST',
      '/api/v1/auth/activate',
      body: {
        'token': token.trim(),
        'password': password,
      },
    );
    return ActivationResult.fromJson(_decodeJsonMap(response));
  }

  Future<List<EmployeeItem>> listEmployees() async {
    final data = await _authorizedRequest('GET', '/api/v1/employees');
    final list = data as List<dynamic>;
    return list
        .map((e) => EmployeeItem.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<EmployeeCreateResult> createEmployee({
    required String fullName,
    required String email,
    String? phone,
    String? employeeCode,
    String? designation,
    required String role,
  }) async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/employees',
      body: {
        'full_name': fullName.trim(),
        'email': email.trim(),
        'phone': (phone?.trim().isNotEmpty ?? false) ? phone!.trim() : null,
        'employee_code': (employeeCode?.trim().isNotEmpty ?? false)
            ? employeeCode!.trim()
            : null,
        'designation': (designation?.trim().isNotEmpty ?? false)
            ? designation!.trim()
            : null,
        'role': role,
      },
    );
    return EmployeeCreateResult.fromJson(data as Map<String, dynamic>);
  }

  Future<EmployeeItem> updateEmployeeStatus({
    required String employeeId,
    required String status,
  }) async {
    final data = await _authorizedRequest(
      'PATCH',
      '/api/v1/employees/$employeeId/status',
      body: {'status': status},
    );
    return EmployeeItem.fromJson(data as Map<String, dynamic>);
  }

  Future<ActivationTokenIssueResult> regenerateActivationToken(
    String employeeId,
  ) async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/employees/$employeeId/activation-token/regenerate',
    );
    return ActivationTokenIssueResult.fromJson(data as Map<String, dynamic>);
  }

  Future<void> revokeActivationToken(String employeeId) async {
    await _authorizedRequest(
      'POST',
      '/api/v1/employees/$employeeId/activation-token/revoke',
    );
  }

  // Phase 4: Dashboard & Analytics
  Future<AdminDashboardSummary> getAdminDashboardSummary() async {
    final data = await _authorizedRequest('GET', '/api/v1/dashboard/summary');
    return AdminDashboardSummary.fromJson(data as Map<String, dynamic>);
  }

  Future<SalespersonStatsSummary> getSalespersonDashboardStats({
    String? salespersonId,
  }) async {
    final path = _withQuery('/api/v1/dashboard/salesperson', {
      'salesperson_id': salespersonId,
    });
    final data = await _authorizedRequest('GET', path);
    return SalespersonStatsSummary.fromJson(data as Map<String, dynamic>);
  }

  // Phase 4: Projects, Wings, Floors
  Future<PaginatedList<ProjectItem>> listProjects({
    bool includeArchived = false,
    bool assignedOnly = false,
    String? status,
    String? search,
    int page = 1,
    int pageSize = 50,
  }) async {
    final path = _withQuery('/api/v1/projects', {
      'include_archived': includeArchived ? 'true' : null,
      'assigned_only': assignedOnly ? 'true' : null,
      'status': status,
      'search': search,
      'page': '$page',
      'page_size': '$pageSize',
    });
    final data = await _authorizedRequest('GET', path) as Map<String, dynamic>;
    final rawItems = data['items'] as List<dynamic>? ?? const [];
    return PaginatedList(
      items: rawItems
          .map((e) => ProjectItem.fromJson(e as Map<String, dynamic>))
          .toList(),
      total: (data['total'] as num?)?.toInt() ?? 0,
      page: (data['page'] as num?)?.toInt() ?? page,
      pageSize: (data['page_size'] as num?)?.toInt() ?? pageSize,
    );
  }

  Future<ProjectItem> createProject({
    required String name,
    required String code,
    required String address,
    required String city,
    required String state,
    required String pinCode,
    String? reraNumber,
    String projectType = 'RESIDENTIAL',
    String status = 'UNDER_CONSTRUCTION',
    bool isPublished = true,
  }) async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/projects',
      body: {
        'name': name.trim(),
        'code': code.trim().toUpperCase(),
        'address': address.trim(),
        'city': city.trim(),
        'state': state.trim(),
        'pin_code': pinCode.trim(),
        'rera_number':
            (reraNumber?.trim().isNotEmpty ?? false) ? reraNumber!.trim() : null,
        'project_type': projectType,
        'status': status,
        'is_published': isPublished,
      },
    );
    return ProjectItem.fromJson(data as Map<String, dynamic>);
  }

  Future<List<WingItem>> listWings(String projectId) async {
    final data = await _authorizedRequest(
      'GET',
      '/api/v1/projects/$projectId/wings',
    );
    return (data as List<dynamic>)
        .map((e) => WingItem.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<WingItem> createWing({
    required String projectId,
    required String name,
    required String code,
    int totalFloors = 10,
  }) async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/projects/$projectId/wings',
      body: {
        'name': name.trim(),
        'code': code.trim().toUpperCase(),
        'total_floors': totalFloors,
      },
    );
    return WingItem.fromJson(data as Map<String, dynamic>);
  }

  Future<List<FloorItem>> listFloors(String projectId, String wingId) async {
    final data = await _authorizedRequest(
      'GET',
      '/api/v1/projects/$projectId/wings/$wingId/floors',
    );
    return (data as List<dynamic>)
        .map((e) => FloorItem.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<FloorItem> createFloor({
    required String projectId,
    required String wingId,
    required int floorNumber,
    required String label,
  }) async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/projects/$projectId/wings/$wingId/floors',
      body: {
        'floor_number': floorNumber,
        'label': label.trim(),
      },
    );
    return FloorItem.fromJson(data as Map<String, dynamic>);
  }

  Future<void> assignSalespersonToProject({
    required String projectId,
    required String userId,
  }) async {
    await _authorizedRequest(
      'POST',
      '/api/v1/projects/$projectId/assignments',
      body: {'user_id': userId},
    );
  }

  // Phase 4: Property Inventory & Approved Pricing
  Future<PaginatedList<PropertyUnitItem>> listProperties({
    String? projectId,
    String? wingId,
    String? availabilityStatus,
    String? search,
    String sortBy = 'unit_asc',
    int page = 1,
    int pageSize = 50,
  }) async {
    final path = _withQuery('/api/v1/properties', {
      'project_id': projectId,
      'wing_id': wingId,
      'availability_status': availabilityStatus,
      'search': search,
      'sort_by': sortBy,
      'page': '$page',
      'page_size': '$pageSize',
    });
    final data = await _authorizedRequest('GET', path) as Map<String, dynamic>;
    final rawItems = data['items'] as List<dynamic>? ?? const [];
    return PaginatedList(
      items: rawItems
          .map((e) => PropertyUnitItem.fromJson(e as Map<String, dynamic>))
          .toList(),
      total: (data['total'] as num?)?.toInt() ?? 0,
      page: (data['page'] as num?)?.toInt() ?? page,
      pageSize: (data['page_size'] as num?)?.toInt() ?? pageSize,
    );
  }

  Future<PropertyUnitItem> createProperty({
    required String projectId,
    required String wingId,
    required String floorId,
    required String unitNumber,
    required String propertyType,
    required double carpetAreaSqft,
    required double approvedBasePrice,
    double additionalCharges = 0,
    double applicableTaxes = 0,
    String? facing,
    String priceReason = 'Initial builder-approved rate',
    bool isPublished = true,
  }) async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/properties',
      body: {
        'project_id': projectId,
        'wing_id': wingId,
        'floor_id': floorId,
        'unit_number': unitNumber.trim(),
        'property_type': propertyType,
        'carpet_area_sqft': carpetAreaSqft,
        'facing': (facing?.trim().isNotEmpty ?? false) ? facing!.trim() : null,
        'approved_base_price': approvedBasePrice,
        'additional_charges': additionalCharges,
        'applicable_taxes': applicableTaxes,
        'construction_status': 'IN_PROGRESS',
        'is_published': isPublished,
        'price_reason': priceReason.trim(),
      },
    );
    return PropertyUnitItem.fromJson(data as Map<String, dynamic>);
  }

  Future<PropertyUnitItem> updatePropertyPrice({
    required String unitId,
    required double approvedBasePrice,
    required double additionalCharges,
    required double applicableTaxes,
    required String reason,
  }) async {
    final data = await _authorizedRequest(
      'PATCH',
      '/api/v1/properties/$unitId/price',
      body: {
        'approved_base_price': approvedBasePrice,
        'additional_charges': additionalCharges,
        'applicable_taxes': applicableTaxes,
        'reason': reason.trim(),
      },
    );
    return PropertyUnitItem.fromJson(data as Map<String, dynamic>);
  }

  Future<List<PropertyPriceHistoryItem>> listPriceHistory(String unitId) async {
    final data = await _authorizedRequest(
      'GET',
      '/api/v1/properties/$unitId/price-history',
    );
    return (data as List<dynamic>)
        .map((e) => PropertyPriceHistoryItem.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<PropertyUnitItem> markPropertySold(String unitId) async {
    final data = await _authorizedRequest(
      'PATCH',
      '/api/v1/properties/$unitId/mark-sold',
    );
    return PropertyUnitItem.fromJson(data as Map<String, dynamic>);
  }

  // Phase 4: Customers & Leads
  Future<PaginatedList<CustomerItem>> listCustomers({
    String? search,
    int page = 1,
    int pageSize = 50,
  }) async {
    final path = _withQuery('/api/v1/customers', {
      'search': search,
      'page': '$page',
      'page_size': '$pageSize',
    });
    final data = await _authorizedRequest('GET', path) as Map<String, dynamic>;
    final rawItems = data['items'] as List<dynamic>? ?? const [];
    return PaginatedList(
      items: rawItems
          .map((e) => CustomerItem.fromJson(e as Map<String, dynamic>))
          .toList(),
      total: (data['total'] as num?)?.toInt() ?? 0,
      page: (data['page'] as num?)?.toInt() ?? page,
      pageSize: (data['page_size'] as num?)?.toInt() ?? pageSize,
    );
  }

  Future<CustomerItem> getCustomer(String customerId) async {
    final data =
        await _authorizedRequest('GET', '/api/v1/customers/$customerId')
            as Map<String, dynamic>;
    return CustomerItem.fromJson(data);
  }

  Future<CustomerItem> createCustomer({
    required String fullName,
    required String primaryPhone,
    String? alternatePhone,
    String? email,
    String? preferredLocation,
    double? budgetMin,
    double? budgetMax,
    String? preferredPropertyType,
    String? purchasePurpose,
    String? expectedPurchaseTimeline,
    String? requirements,
    String? notes,
    String? interestedProjectId,
    String? nextFollowUpAt,
    String priority = 'MEDIUM',
    String source = 'WALK_IN',
  }) async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/customers',
      body: {
        'full_name': fullName.trim(),
        'primary_phone': primaryPhone.trim(),
        if (alternatePhone != null && alternatePhone.trim().isNotEmpty)
          'alternate_phone': alternatePhone.trim(),
        'email': (email?.trim().isNotEmpty ?? false) ? email!.trim() : null,
        if (preferredLocation != null && preferredLocation.trim().isNotEmpty)
          'preferred_location': preferredLocation.trim(),
        'budget_min': budgetMin,
        'budget_max': budgetMax,
        'preferred_property_type': preferredPropertyType,
        if (purchasePurpose != null && purchasePurpose.isNotEmpty)
          'purchase_purpose': purchasePurpose,
        if (expectedPurchaseTimeline != null &&
            expectedPurchaseTimeline.trim().isNotEmpty)
          'expected_purchase_timeline': expectedPurchaseTimeline.trim(),
        'requirements': (requirements?.trim().isNotEmpty ?? false)
            ? requirements!.trim()
            : null,
        if (notes != null && notes.trim().isNotEmpty) 'notes': notes.trim(),
        if (interestedProjectId != null && interestedProjectId.isNotEmpty)
          'interested_project_id': interestedProjectId,
        if (nextFollowUpAt != null && nextFollowUpAt.isNotEmpty)
          'next_follow_up_at': nextFollowUpAt,
        'priority': priority,
        'source': source,
        'contact_consent': true,
        'preferred_channel': 'PHONE',
      },
    );
    return CustomerItem.fromJson(data as Map<String, dynamic>);
  }

  Future<CustomerItem> updateCustomer({
    required String customerId,
    String? fullName,
    String? alternatePhone,
    String? email,
    String? preferredLocation,
    double? budgetMin,
    double? budgetMax,
    String? preferredPropertyType,
    String? purchasePurpose,
    String? expectedPurchaseTimeline,
    String? requirements,
    String? notes,
  }) async {
    final data = await _authorizedRequest(
      'PATCH',
      '/api/v1/customers/$customerId',
      body: {
        if (fullName != null && fullName.trim().isNotEmpty)
          'full_name': fullName.trim(),
        if (alternatePhone != null)
          'alternate_phone':
              alternatePhone.trim().isNotEmpty ? alternatePhone.trim() : null,
        if (email != null)
          'email': email.trim().isNotEmpty ? email.trim() : null,
        if (preferredLocation != null)
          'preferred_location': preferredLocation.trim().isNotEmpty
              ? preferredLocation.trim()
              : null,
        'budget_min': ?budgetMin,
        'budget_max': ?budgetMax,
        'preferred_property_type': ?preferredPropertyType,
        'purchase_purpose': ?purchasePurpose,
        if (expectedPurchaseTimeline != null)
          'expected_purchase_timeline': expectedPurchaseTimeline.trim().isNotEmpty
              ? expectedPurchaseTimeline.trim()
              : null,
        if (requirements != null)
          'requirements': requirements.trim().isNotEmpty
              ? requirements.trim()
              : null,
        if (notes != null)
          'notes': notes.trim().isNotEmpty ? notes.trim() : null,
      },
    );
    return CustomerItem.fromJson(data as Map<String, dynamic>);
  }

  Future<PaginatedList<LeadItem>> listLeads({
    String? status,
    String? priority,
    String? assignedToUserId,
    String? followUpBefore,
    String? followUpAfter,
    String? search,
    String sortBy = 'newest',
    int page = 1,
    int pageSize = 50,
  }) async {
    final path = _withQuery('/api/v1/leads', {
      'status': status,
      'priority': priority,
      'assigned_to_user_id': assignedToUserId,
      'follow_up_before': followUpBefore,
      'follow_up_after': followUpAfter,
      'search': search,
      'sort_by': sortBy,
      'page': '$page',
      'page_size': '$pageSize',
    });
    final data = await _authorizedRequest('GET', path) as Map<String, dynamic>;
    final rawItems = data['items'] as List<dynamic>? ?? const [];
    return PaginatedList(
      items: rawItems
          .map((e) => LeadItem.fromJson(e as Map<String, dynamic>))
          .toList(),
      total: (data['total'] as num?)?.toInt() ?? 0,
      page: (data['page'] as num?)?.toInt() ?? page,
      pageSize: (data['page_size'] as num?)?.toInt() ?? pageSize,
    );
  }

  Future<LeadDetailItem> getLeadDetail(String leadId) async {
    final data = await _authorizedRequest('GET', '/api/v1/leads/$leadId');
    return LeadDetailItem.fromJson(data as Map<String, dynamic>);
  }

  Future<LeadItem> createLead({
    required String customerId,
    String? interestedProjectId,
    String? assignedToUserId,
    String priority = 'MEDIUM',
    String? nextFollowUpAt,
    String? notes,
  }) async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/leads',
      body: {
        'customer_id': customerId,
        'interested_project_id': interestedProjectId,
        'assigned_to_user_id': assignedToUserId,
        'priority': priority,
        'next_follow_up_at': nextFollowUpAt,
        'notes': (notes?.trim().isNotEmpty ?? false) ? notes!.trim() : null,
      },
    );
    return LeadItem.fromJson(data as Map<String, dynamic>);
  }

  Future<LeadItem> assignLead({
    required String leadId,
    required String assignedToUserId,
    String? note,
  }) async {
    final data = await _authorizedRequest(
      'PATCH',
      '/api/v1/leads/$leadId/assign',
      body: {
        'assigned_to_user_id': assignedToUserId,
        'note': (note?.trim().isNotEmpty ?? false) ? note!.trim() : null,
      },
    );
    return LeadItem.fromJson(data as Map<String, dynamic>);
  }

  Future<LeadItem> updateLead({
    required String leadId,
    String? status,
    String? priority,
    String? nextFollowUpAt,
    String? notes,
  }) async {
    final payload = <String, dynamic>{};
    if (status != null) payload['status'] = status;
    if (priority != null) payload['priority'] = priority;
    if (nextFollowUpAt != null) payload['next_follow_up_at'] = nextFollowUpAt;
    if (notes != null) payload['notes'] = notes;
    final data = await _authorizedRequest(
      'PATCH',
      '/api/v1/leads/$leadId',
      body: payload,
    );
    return LeadItem.fromJson(data as Map<String, dynamic>);
  }

  Future<LeadActivityItem> addLeadActivity({
    required String leadId,
    String activityType = 'NOTE_ADDED',
    required String note,
    String? followUpAt,
  }) async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/leads/$leadId/activities',
      body: {
        'activity_type': activityType,
        'note': note.trim(),
        'follow_up_at': followUpAt,
      },
    );
    return LeadActivityItem.fromJson(data as Map<String, dynamic>);
  }

  // Phase 4: Construction & Protected Media
  Future<List<MilestoneItem>> listMilestones(
    String projectId, {
    String? wingId,
  }) async {
    final path = _withQuery('/api/v1/construction/milestones', {
      'project_id': projectId,
      'wing_id': wingId,
    });
    final data = await _authorizedRequest('GET', path);
    return (data as List<dynamic>)
        .map((e) => MilestoneItem.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<MilestoneItem> createMilestone({
    required String projectId,
    String? wingId,
    required String name,
    String? targetDate,
    double completionPercent = 0,
    String status = 'IN_PROGRESS',
    int sortOrder = 1,
  }) async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/construction/milestones',
      body: {
        'project_id': projectId,
        'wing_id': wingId,
        'name': name.trim(),
        'target_date': targetDate,
        'completion_percent': completionPercent,
        'status': status,
        'sort_order': sortOrder,
      },
    );
    return MilestoneItem.fromJson(data as Map<String, dynamic>);
  }

  Future<List<ConstructionUpdateItem>> listConstructionUpdates({
    String? projectId,
    String? approvalStatus,
  }) async {
    final path = _withQuery('/api/v1/construction/updates', {
      'project_id': projectId,
      'approval_status': approvalStatus,
    });
    final data = await _authorizedRequest('GET', path);
    return (data as List<dynamic>)
        .map((e) => ConstructionUpdateItem.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<ConstructionUpdateItem> createConstructionUpdate({
    required String projectId,
    String? wingId,
    String? milestoneId,
    required String title,
    required String description,
    required String updateDate,
    required double progressPercent,
    bool publishImmediately = false,
  }) async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/construction/updates',
      body: {
        'project_id': projectId,
        'wing_id': wingId,
        'milestone_id': milestoneId,
        'title': title.trim(),
        'description': description.trim(),
        'update_date': updateDate,
        'progress_percent': progressPercent,
        'publish_immediately': publishImmediately,
      },
    );
    return ConstructionUpdateItem.fromJson(data as Map<String, dynamic>);
  }

  Future<ConstructionUpdateItem> reviewConstructionUpdate(
    String updateId, {
    required bool approve,
    bool publish = true,
    String? reviewNotes,
  }) async {
    final endpoint = approve
        ? '/api/v1/construction/updates/$updateId/approve'
        : '/api/v1/construction/updates/$updateId/reject';
    final data = await _authorizedRequest(
      'POST',
      endpoint,
      body: {
        'publish': approve && publish,
        'review_notes':
            (reviewNotes?.trim().isNotEmpty ?? false) ? reviewNotes!.trim() : null,
      },
    );
    return ConstructionUpdateItem.fromJson(data as Map<String, dynamic>);
  }

  Future<ConstructionMediaItem> uploadConstructionMedia({
    required String updateId,
    required String filename,
    required Uint8List bytes,
    bool allowRefreshRetry = true,
  }) async {
    final tokens = await storage.readTokens();
    if (tokens == null) {
      throw const ApiException(401, 'No active session.');
    }

    final mediaType = _sniffMediaType(bytes);
    final uri = Uri.parse('$_baseUrl/api/v1/construction/updates/$updateId/media');
    final request = http.MultipartRequest('POST', uri)
      ..headers['Authorization'] = 'Bearer ${tokens.accessToken}'
      ..files.add(
        http.MultipartFile.fromBytes(
          'file',
          bytes,
          filename: filename,
          contentType: mediaType,
        ),
      );

    try {
      final streamed = await _httpClient
          .send(request)
          .timeout(const Duration(seconds: 30));
      final response = await http.Response.fromStream(streamed);
      if (response.statusCode == 401 && allowRefreshRetry) {
        final refreshed = await refreshSessionTokens();
        if (refreshed != null) {
          return await uploadConstructionMedia(
            updateId: updateId,
            filename: filename,
            bytes: bytes,
            allowRefreshRetry: false,
          );
        }
        throw const ApiException(
          401,
          'Your session expired. Please sign in again.',
        );
      }
      if (response.statusCode < 200 || response.statusCode >= 300) {
        throw _buildApiException(response);
      }
      return ConstructionMediaItem.fromJson(_decodeJsonMap(response));
    } on TimeoutException {
      throw const ApiException(408, 'Image upload timed out.');
    } on SocketException {
      throw const ApiException(503, 'Cannot reach BuildGuard AI server.');
    }
  }

  Future<Uint8List> downloadMediaBytes(
    String mediaId, {
    bool allowRefreshRetry = true,
  }) async {
    final tokens = await storage.readTokens();
    if (tokens == null) {
      throw const ApiException(401, 'No active session.');
    }
    final uri = Uri.parse('$_baseUrl/api/v1/construction/media/$mediaId/download');
    final response = await _httpClient
        .get(
          uri,
          headers: {'Authorization': 'Bearer ${tokens.accessToken}'},
        )
        .timeout(const Duration(seconds: 20));

    if (response.statusCode == 401 && allowRefreshRetry) {
      final refreshed = await refreshSessionTokens();
      if (refreshed != null) {
        return downloadMediaBytes(mediaId, allowRefreshRetry: false);
      }
      throw const ApiException(401, 'Your session expired.');
    }
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw ApiException(response.statusCode, 'Unable to load image.');
    }
    return response.bodyBytes;
  }

  // Phase 4: Bookings & Approvals
  Future<PaginatedList<BookingItem>> listBookings({
    String? status,
    int page = 1,
    int pageSize = 50,
  }) async {
    final path = _withQuery('/api/v1/bookings', {
      'status': status,
      'page': '$page',
      'page_size': '$pageSize',
    });
    final data = await _authorizedRequest('GET', path) as Map<String, dynamic>;
    final rawItems = data['items'] as List<dynamic>? ?? const [];
    return PaginatedList(
      items: rawItems
          .map((e) => BookingItem.fromJson(e as Map<String, dynamic>))
          .toList(),
      total: (data['total'] as num?)?.toInt() ?? 0,
      page: (data['page'] as num?)?.toInt() ?? page,
      pageSize: (data['page_size'] as num?)?.toInt() ?? pageSize,
    );
  }

  Future<BookingItem> createBooking({
    required String customerId,
    required String propertyUnitId,
    String? leadId,
    double? proposedPrice,
    double? bookingAmount,
  }) async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/bookings',
      body: {
        'customer_id': customerId,
        'property_unit_id': propertyUnitId,
        'lead_id': leadId,
        'proposed_price': proposedPrice,
        'booking_amount': bookingAmount,
      },
    );
    return BookingItem.fromJson(data as Map<String, dynamic>);
  }

  Future<BookingItem> approveBooking(
    String bookingId, {
    required bool authorizePriceException,
    String? reviewRemarks,
  }) async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/bookings/$bookingId/approve',
      body: {
        'authorize_price_exception': authorizePriceException,
        'review_remarks':
            (reviewRemarks?.trim().isNotEmpty ?? false) ? reviewRemarks!.trim() : null,
      },
    );
    return BookingItem.fromJson(data as Map<String, dynamic>);
  }

  Future<BookingItem> rejectBooking(
    String bookingId, {
    required String reviewRemarks,
  }) async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/bookings/$bookingId/reject',
      body: {'review_remarks': reviewRemarks.trim()},
    );
    return BookingItem.fromJson(data as Map<String, dynamic>);
  }

  Future<BookingItem> cancelBooking(
    String bookingId, {
    String? reason,
  }) async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/bookings/$bookingId/cancel',
      body: {'reason': (reason?.trim().isNotEmpty ?? false) ? reason!.trim() : null},
    );
    return BookingItem.fromJson(data as Map<String, dynamic>);
  }

  Future<int> expireStaleBookings() async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/bookings/expire-stale',
    ) as Map<String, dynamic>;
    return (data['expired_count'] as num?)?.toInt() ?? 0;
  }

  // Phase 5: Business Calling, Office Networks & Recordings
  Future<EmployeeItem> updateEmployeePhone({
    required String employeeId,
    String? phone,
  }) async {
    final data = await _authorizedRequest(
      'PATCH',
      '/api/v1/employees/$employeeId/phone',
      body: {
        'phone': (phone?.trim().isNotEmpty ?? false) ? phone!.trim() : null,
      },
    );
    return EmployeeItem.fromJson(data as Map<String, dynamic>);
  }

  Future<OfficeNetworkListResponse> listOfficeNetworks() async {
    final data =
        await _authorizedRequest('GET', '/api/v1/calling/networks')
            as Map<String, dynamic>;
    return OfficeNetworkListResponse.fromJson(data);
  }

  Future<OfficeNetworkItem> createOfficeNetwork({
    required String label,
    required String cidr,
    required String networkType,
    String? notes,
  }) async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/calling/networks',
      body: {
        'label': label.trim(),
        'cidr': cidr.trim(),
        'network_type': networkType,
        'notes': (notes?.trim().isNotEmpty ?? false) ? notes!.trim() : null,
        'is_active': true,
      },
    );
    return OfficeNetworkItem.fromJson(data as Map<String, dynamic>);
  }

  Future<OfficeNetworkItem> updateOfficeNetwork({
    required String networkId,
    String? label,
    String? networkType,
    String? notes,
    bool? isActive,
  }) async {
    final data = await _authorizedRequest(
      'PATCH',
      '/api/v1/calling/networks/$networkId',
      body: {
        if (label case final String l) 'label': l.trim(),
        'network_type': ?networkType,
        if (notes case final String n)
          'notes': n.trim().isNotEmpty ? n.trim() : null,
        'is_active': ?isActive,
      },
    );
    return OfficeNetworkItem.fromJson(data as Map<String, dynamic>);
  }

  Future<void> deleteOfficeNetwork(String networkId) async {
    await _authorizedRequest('DELETE', '/api/v1/calling/networks/$networkId');
  }

  Future<TelephonyConfigItem> getTelephonyConfig() async {
    final data =
        await _authorizedRequest('GET', '/api/v1/calling/config')
            as Map<String, dynamic>;
    return TelephonyConfigItem.fromJson(data);
  }

  Future<TelephonyConfigItem> updateTelephonyConfig({
    required String providerName,
    required bool isEnabled,
    required bool kycVerified,
    String? callerIdNumber,
    String? exotelSubdomain,
    String? flowAppId,
    required bool recordingEnabled,
    required String recordingChannels,
    required String recordingNoticeMode,
    required String recordingNoticeText,
    required int retentionDays,
  }) async {
    final data = await _authorizedRequest(
      'PUT',
      '/api/v1/calling/config',
      body: {
        'provider_name': providerName,
        'is_enabled': isEnabled,
        'kyc_verified': kycVerified,
        'caller_id_number':
            (callerIdNumber?.trim().isNotEmpty ?? false)
                ? callerIdNumber!.trim()
                : null,
        'exotel_subdomain': exotelSubdomain,
        'flow_app_id':
            (flowAppId?.trim().isNotEmpty ?? false) ? flowAppId!.trim() : null,
        'recording_enabled': recordingEnabled,
        'recording_channels': recordingChannels,
        'recording_notice_mode': recordingNoticeMode,
        'recording_notice_text': recordingNoticeText.trim(),
        'retention_days': retentionDays,
      },
    );
    return TelephonyConfigItem.fromJson(data as Map<String, dynamic>);
  }

  Future<CallingEligibilityResult> checkCallingEligibility({
    String? customerId,
  }) async {
    final path = _withQuery('/api/v1/calling/eligibility', {
      'customer_id': customerId,
    });
    final data = await _authorizedRequest('GET', path) as Map<String, dynamic>;
    return CallingEligibilityResult.fromJson(data);
  }

  Future<BusinessCallItem> initiateBusinessCall({
    required String customerId,
    String? leadId,
    String? propertyUnitId,
    String? idempotencyKey,
    required bool recordingNoticeAcknowledged,
    bool? recorderReady,
    String? deviceRecorderStatus,
  }) async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/calling/calls',
      body: {
        'customer_id': customerId,
        'lead_id': leadId,
        'property_unit_id': propertyUnitId,
        'idempotency_key': idempotencyKey,
        'recording_notice_acknowledged': recordingNoticeAcknowledged,
        'recorder_ready': ?recorderReady,
        'device_recorder_status': ?deviceRecorderStatus,
      },
    );
    return BusinessCallItem.fromJson(data as Map<String, dynamic>);
  }

  Future<BusinessCallItem> reportDeviceCallState({
    required String callId,
    required String status,
    int? durationSeconds,
    int? conversationDurationSeconds,
    String? failureReason,
    String? clientEventKey,
    String? deviceInfo,
  }) async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/calling/calls/$callId/device-state',
      body: {
        'status': status,
        'duration_seconds': ?durationSeconds,
        'conversation_duration_seconds': ?conversationDurationSeconds,
        if (failureReason != null && failureReason.trim().isNotEmpty)
          'failure_reason': failureReason.trim(),
        if (clientEventKey != null && clientEventKey.trim().isNotEmpty)
          'client_event_key': clientEventKey.trim(),
        if (deviceInfo != null && deviceInfo.trim().isNotEmpty)
          'device_info': deviceInfo.trim(),
      },
    );
    return BusinessCallItem.fromJson(data as Map<String, dynamic>);
  }

  Future<DeviceRecordingUploadResult> uploadAuthorizedDeviceCallRecording({
    required String callId,
    required Uint8List audioBytes,
    required String filename,
    required bool consentConfirmed,
    String? sha256Checksum,
    String? recordedAtIso,
    bool allowRefreshRetry = true,
  }) async {
    final tokens = await storage.readTokens();
    if (tokens == null) {
      throw const ApiException(401, 'Your session expired. Sign in again.');
    }
    final uri = Uri.parse(
      '$_baseUrl/api/v1/calling/calls/$callId/device-recording',
    );
    final req = http.MultipartRequest('POST', uri)
      ..headers['Authorization'] = 'Bearer ${tokens.accessToken}'
      ..fields['consent_confirmed'] = consentConfirmed ? 'true' : 'false';
    if (sha256Checksum != null && sha256Checksum.isNotEmpty) {
      req.fields['sha256_checksum'] = sha256Checksum;
    }
    if (recordedAtIso != null && recordedAtIso.isNotEmpty) {
      req.fields['recorded_at'] = recordedAtIso;
    }
    req.files.add(
      http.MultipartFile.fromBytes(
        'audio_file',
        audioBytes,
        filename: filename,
        contentType: MediaType('audio', 'wav'),
      ),
    );

    try {
      final streamed =
          await _httpClient.send(req).timeout(const Duration(seconds: 60));
      final response = await http.Response.fromStream(streamed);
      if (response.statusCode == 401 && allowRefreshRetry) {
        final refreshed = await refreshSessionTokens();
        if (refreshed != null) {
          return await uploadAuthorizedDeviceCallRecording(
            callId: callId,
            audioBytes: audioBytes,
            filename: filename,
            consentConfirmed: consentConfirmed,
            sha256Checksum: sha256Checksum,
            recordedAtIso: recordedAtIso,
            allowRefreshRetry: false,
          );
        }
        throw const ApiException(401, 'Your session expired. Sign in again.');
      }
      if (response.statusCode < 200 || response.statusCode >= 300) {
        throw _buildApiException(response);
      }
      return DeviceRecordingUploadResult.fromJson(_decodeJsonMap(response));
    } on TimeoutException {
      throw const ApiException(
        408,
        'Upload timed out while submitting recording.',
      );
    } on SocketException {
      throw const ApiException(
        503,
        'No network connection. Recording remains queued for retry.',
      );
    } on http.ClientException catch (err) {
      throw ApiException(503, 'Upload failed: ${err.message}');
    }
  }

  Future<PaginatedList<BusinessCallItem>> listMyBusinessCalls({
    String? customerId,
    String? status,
    String? search,
    String? dateFrom,
    String? dateTo,
    int page = 1,
    int pageSize = 25,
  }) async {
    final path = _withQuery('/api/v1/calling/calls/my', {
      'customer_id': customerId,
      'status': status,
      'search': search,
      'date_from': dateFrom,
      'date_to': dateTo,
      'page': '$page',
      'page_size': '$pageSize',
    });
    final data = await _authorizedRequest('GET', path) as Map<String, dynamic>;
    final rawItems = data['items'] as List<dynamic>? ?? const [];
    return PaginatedList(
      items:
          rawItems
              .map((e) => BusinessCallItem.fromJson(e as Map<String, dynamic>))
              .toList(),
      total: (data['total'] as num?)?.toInt() ?? 0,
      page: (data['page'] as num?)?.toInt() ?? page,
      pageSize: (data['page_size'] as num?)?.toInt() ?? pageSize,
    );
  }

  Future<CallingSummaryResponse> getCallingSummary({
    String? employeeId,
    String? status,
    String? recordingStatus,
    bool? isSimulated,
    String? search,
    String? dateFrom,
    String? dateTo,
  }) async {
    final path = _withQuery('/api/v1/calling/summary', {
      'employee_id': employeeId,
      'status': status,
      'recording_status': recordingStatus,
      'is_simulated': isSimulated == null ? null : (isSimulated ? 'true' : 'false'),
      'search': search,
      'date_from': dateFrom,
      'date_to': dateTo,
    });
    final data = await _authorizedRequest('GET', path) as Map<String, dynamic>;
    return CallingSummaryResponse.fromJson(data);
  }

  Future<PaginatedList<BusinessCallItem>> listCompanyBusinessCalls({
    String? employeeId,
    String? customerId,
    String? status,
    String? recordingStatus,
    bool? isSimulated,
    String? search,
    String? dateFrom,
    String? dateTo,
    int page = 1,
    int pageSize = 25,
  }) async {
    final path = _withQuery('/api/v1/calling/calls', {
      'employee_id': employeeId,
      'customer_id': customerId,
      'status': status,
      'recording_status': recordingStatus,
      'is_simulated': isSimulated == null ? null : (isSimulated ? 'true' : 'false'),
      'search': search,
      'date_from': dateFrom,
      'date_to': dateTo,
      'page': '$page',
      'page_size': '$pageSize',
    });
    final data = await _authorizedRequest('GET', path) as Map<String, dynamic>;
    final rawItems = data['items'] as List<dynamic>? ?? const [];
    return PaginatedList(
      items:
          rawItems
              .map((e) => BusinessCallItem.fromJson(e as Map<String, dynamic>))
              .toList(),
      total: (data['total'] as num?)?.toInt() ?? 0,
      page: (data['page'] as num?)?.toInt() ?? page,
      pageSize: (data['page_size'] as num?)?.toInt() ?? pageSize,
    );
  }

  Future<BusinessCallItem> getBusinessCall(String callId) async {
    final data = await _authorizedRequest('GET', '/api/v1/calling/calls/$callId');
    return BusinessCallItem.fromJson(data as Map<String, dynamic>);
  }

  Future<BusinessCallItem> syncBusinessCall(String callId) async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/calling/calls/$callId/sync',
    );
    return BusinessCallItem.fromJson(data as Map<String, dynamic>);
  }

  Future<Uint8List> downloadCallRecordingBytes(
    String callId, {
    bool allowRefreshRetry = true,
  }) async {
    final tokens = await storage.readTokens();
    if (tokens == null) {
      throw const ApiException(401, 'No active session.');
    }
    final uri = Uri.parse('$_baseUrl/api/v1/calling/calls/$callId/recording/stream');
    final response = await _httpClient
        .get(uri, headers: {'Authorization': 'Bearer ${tokens.accessToken}'})
        .timeout(const Duration(seconds: 25));

    if (response.statusCode == 401 && allowRefreshRetry) {
      final refreshed = await refreshSessionTokens();
      if (refreshed != null) {
        return downloadCallRecordingBytes(callId, allowRefreshRetry: false);
      }
      throw const ApiException(401, 'Your session expired.');
    }
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw _buildApiException(response);
    }
    return response.bodyBytes;
  }

  Future<CallRecordingSummaryItem> retryRecordingDownload(String callId) async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/calling/calls/$callId/recording/retry-download',
    );
    return CallRecordingSummaryItem.fromJson(data as Map<String, dynamic>);
  }

  Future<CallRecordingSummaryItem> deleteCallRecording({
    required String callId,
    required String reason,
  }) async {
    final data = await _authorizedRequest(
      'DELETE',
      '/api/v1/calling/calls/$callId/recording',
      body: {'reason': reason.trim()},
    );
    return CallRecordingSummaryItem.fromJson(data as Map<String, dynamic>);
  }

  Future<int> purgeExpiredRecordings() async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/calling/recordings/purge-expired',
    ) as Map<String, dynamic>;
    return (data['purged_count'] as num?)?.toInt() ?? 0;
  }

  // ---------------------------------------------------------------------------
  // Phase 6.5 Admin-only Unified AI Intelligence Center APIs
  // ---------------------------------------------------------------------------

  Future<UnifiedIntelligenceOverviewMobile> getAiIntelligenceOverview({
    String? dateFrom,
    String? dateTo,
    String? employeeId,
    String? projectId,
  }) async {
    final path = _withQuery('/api/v1/ai/transcription/intelligence/overview', {
      'date_from': dateFrom,
      'date_to': dateTo,
      'employee_id': employeeId,
      'project_id': projectId,
    });
    final data = await _authorizedRequest('GET', path) as Map<String, dynamic>;
    return UnifiedIntelligenceOverviewMobile.fromJson(data);
  }

  Future<CustomerInsightsMobileResponse> getAiCustomerInsights({
    String? dateFrom,
    String? dateTo,
    String? employeeId,
    String? projectId,
  }) async {
    final path = _withQuery(
      '/api/v1/ai/transcription/intelligence/customer-insights',
      {
        'date_from': dateFrom,
        'date_to': dateTo,
        'employee_id': employeeId,
        'project_id': projectId,
      },
    );
    final data = await _authorizedRequest('GET', path) as Map<String, dynamic>;
    return CustomerInsightsMobileResponse.fromJson(data);
  }

  Future<PaginatedList<AiRecordingSummaryMobile>> listAiRecordings({
    String? search,
    int page = 1,
    int pageSize = 25,
  }) async {
    final path = _withQuery('/api/v1/ai/transcription/recordings', {
      'search': search,
      'page': '$page',
      'page_size': '$pageSize',
    });
    final data = await _authorizedRequest('GET', path) as Map<String, dynamic>;
    final raw = data['items'] as List<dynamic>? ?? const [];
    return PaginatedList(
      items: raw
          .map((e) =>
              AiRecordingSummaryMobile.fromJson(e as Map<String, dynamic>))
          .toList(),
      total: (data['total'] as num?)?.toInt() ?? 0,
      page: (data['page'] as num?)?.toInt() ?? page,
      pageSize: (data['page_size'] as num?)?.toInt() ?? pageSize,
    );
  }

  Future<AiRecordingDetailMobile> getAiRecordingDetail(
    String recordingId,
  ) async {
    final data = await _authorizedRequest(
      'GET',
      '/api/v1/ai/transcription/recordings/$recordingId',
    ) as Map<String, dynamic>;
    return AiRecordingDetailMobile.fromJson(data);
  }

  Future<Uint8List> downloadAiRecordingAudioBytes(
    String recordingId, {
    bool normalized = false,
    bool allowRefreshRetry = true,
  }) async {
    final tokens = await storage.readTokens();
    if (tokens == null) {
      throw const ApiException(401, 'No active session.');
    }
    final qs = normalized ? '?normalized=true' : '';
    final uri = Uri.parse(
      '$_baseUrl/api/v1/ai/transcription/recordings/$recordingId/stream$qs',
    );
    final response = await _httpClient
        .get(uri, headers: {'Authorization': 'Bearer ${tokens.accessToken}'})
        .timeout(const Duration(seconds: 30));
    if (response.statusCode == 401 && allowRefreshRetry) {
      final refreshed = await refreshSessionTokens();
      if (refreshed != null) {
        return downloadAiRecordingAudioBytes(
          recordingId,
          normalized: normalized,
          allowRefreshRetry: false,
        );
      }
      throw const ApiException(401, 'Your session expired.');
    }
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw _buildApiException(response);
    }
    return response.bodyBytes;
  }

  Future<PriceVerificationWorkspaceMobile> getAiPriceWorkspace(
    String recordingId,
  ) async {
    final data = await _authorizedRequest(
      'GET',
      '/api/v1/ai/transcription/recordings/$recordingId/price-verification',
    ) as Map<String, dynamic>;
    return PriceVerificationWorkspaceMobile.fromJson(data);
  }

  Future<void> confirmAiPropertyMatch({
    required String recordingId,
    required String propertyUnitId,
  }) async {
    await _authorizedRequest(
      'POST',
      '/api/v1/ai/transcription/recordings/$recordingId/price-verification/property-match',
      body: {'property_unit_id': propertyUnitId},
    );
  }

  Future<PaginatedList<UnifiedFindingMobile>> listUnifiedFindings({
    String? sourceKind,
    String? category,
    String? priority,
    String? reviewStatus,
    String? employeeId,
    String? projectId,
    String? dateFrom,
    String? dateTo,
    String? search,
    int page = 1,
    int pageSize = 25,
  }) async {
    final path = _withQuery('/api/v1/ai/transcription/intelligence/findings', {
      'source_kind': sourceKind,
      'category': category,
      'priority': priority,
      'review_status': reviewStatus,
      'employee_id': employeeId,
      'project_id': projectId,
      'date_from': dateFrom,
      'date_to': dateTo,
      'search': search,
      'page': '$page',
      'page_size': '$pageSize',
    });
    final data = await _authorizedRequest('GET', path) as Map<String, dynamic>;
    final raw = data['items'] as List<dynamic>? ?? const [];
    return PaginatedList(
      items: raw
          .map((e) => UnifiedFindingMobile.fromJson(e as Map<String, dynamic>))
          .toList(),
      total: (data['total'] as num?)?.toInt() ?? 0,
      page: (data['page'] as num?)?.toInt() ?? page,
      pageSize: (data['page_size'] as num?)?.toInt() ?? pageSize,
    );
  }

  Future<void> reviewAiFinding({
    required String recordingId,
    required String entityId,
    required String sourceKind,
    required String reviewStatus,
    String? notes,
  }) async {
    final isPrice = sourceKind == 'PRICE_DISCREPANCY';
    final path = isPrice
        ? '/api/v1/ai/transcription/recordings/$recordingId/price-verification/findings/$entityId'
        : '/api/v1/ai/transcription/recordings/$recordingId/analysis/findings/$entityId';
    await _authorizedRequest(
      'PATCH',
      path,
      body: {
        'review_status': reviewStatus,
        if (notes != null && notes.trim().isNotEmpty)
          'admin_review_notes': notes.trim(),
      },
    );
  }

  Future<AiPipelineRunMobile> runCompleteAiPipeline(
    String recordingId, {
    bool forceRecompute = false,
  }) async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/ai/transcription/recordings/$recordingId/pipeline/run',
      body: {
        'requested_language': 'auto',
        'force_recompute': forceRecompute,
      },
    ) as Map<String, dynamic>;
    return AiPipelineRunMobile.fromJson(data);
  }

  Future<AiPipelineRunMobile> retryAiPipelineStage(String runId) async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/ai/transcription/pipeline-runs/$runId/retry',
      body: <String, dynamic>{},
    ) as Map<String, dynamic>;
    return AiPipelineRunMobile.fromJson(data);
  }

  Future<AiPipelineRunMobile> cancelAiPipelineRun(String runId) async {
    final data = await _authorizedRequest(
      'POST',
      '/api/v1/ai/transcription/pipeline-runs/$runId/cancel',
    ) as Map<String, dynamic>;
    return AiPipelineRunMobile.fromJson(data);
  }

  Future<ProcessingQueueMobile> getAiProcessingQueue() async {
    final data = await _authorizedRequest(
      'GET',
      '/api/v1/ai/transcription/intelligence/queue',
    ) as Map<String, dynamic>;
    return ProcessingQueueMobile.fromJson(data);
  }

  Future<PaginatedNotificationsMobile> listAiNotifications({
    bool unreadOnly = false,
    int limit = 40,
  }) async {
    final path = _withQuery('/api/v1/ai/transcription/intelligence/notifications', {
      'unread_only': unreadOnly ? 'true' : 'false',
      'limit': '$limit',
    });
    final data = await _authorizedRequest('GET', path) as Map<String, dynamic>;
    return PaginatedNotificationsMobile.fromJson(data);
  }

  Future<void> markAiNotificationRead(String notificationId) async {
    await _authorizedRequest(
      'POST',
      '/api/v1/ai/transcription/intelligence/notifications/$notificationId/read',
    );
  }

  Future<void> markAllAiNotificationsRead() async {
    await _authorizedRequest(
      'POST',
      '/api/v1/ai/transcription/intelligence/notifications/read-all',
    );
  }

  Future<AiSystemStatusMobile> getAiSystemStatus() async {
    final data = await _authorizedRequest(
      'GET',
      '/api/v1/ai/transcription/intelligence/system-status',
    ) as Map<String, dynamic>;
    return AiSystemStatusMobile.fromJson(data);
  }

  String _withQuery(String basePath, Map<String, String?> params) {
    final cleaned = <String, String>{};
    params.forEach((key, value) {
      if (value != null && value.isNotEmpty) {
        cleaned[key] = value;
      }
    });
    if (cleaned.isEmpty) return basePath;
    return Uri(path: basePath, queryParameters: cleaned).toString();
  }

  MediaType _sniffMediaType(Uint8List bytes) {
    if (bytes.length >= 3 &&
        bytes[0] == 0xFF &&
        bytes[1] == 0xD8 &&
        bytes[2] == 0xFF) {
      return MediaType('image', 'jpeg');
    }
    if (bytes.length >= 4 &&
        bytes[0] == 0x89 &&
        bytes[1] == 0x50 &&
        bytes[2] == 0x4E &&
        bytes[3] == 0x47) {
      return MediaType('image', 'png');
    }
    if (bytes.length >= 12 &&
        bytes[0] == 0x52 &&
        bytes[1] == 0x49 &&
        bytes[2] == 0x46 &&
        bytes[3] == 0x46 &&
        bytes[8] == 0x57 &&
        bytes[9] == 0x45 &&
        bytes[10] == 0x42 &&
        bytes[11] == 0x50) {
      return MediaType('image', 'webp');
    }
    return MediaType('image', 'jpeg');
  }

  Future<AuthTokens?> refreshSessionTokens() {
    final active = _refreshInFlight;
    if (active != null) return active;

    final future = _performRefresh().whenComplete(() {
      _refreshInFlight = null;
    });
    _refreshInFlight = future;
    return future;
  }

  Future<AuthTokens?> _performRefresh() async {
    final existing = await storage.readTokens();
    if (existing == null) return null;

    try {
      final response = await _sendRaw(
        'POST',
        '/api/v1/auth/refresh',
        body: {'refresh_token': existing.refreshToken},
      );
      final body = _decodeJsonMap(response);
      final nextAccess = body['access_token'] as String?;
      final nextRefresh = body['refresh_token'] as String?;
      if (nextAccess == null || nextRefresh == null) {
        await storage.clear();
        return null;
      }
      final rotated = AuthTokens(
        accessToken: nextAccess,
        refreshToken: nextRefresh,
      );
      await storage.writeTokens(rotated);
      return rotated;
    } on ApiException catch (err) {
      await storage.clear();
      if (err.statusCode == 403) {
        onSessionInvalidated?.call(err.message);
      } else {
        onSessionInvalidated?.call(
          'Your session expired. Please sign in again.',
        );
      }
      return null;
    }
  }

  Future<dynamic> _authorizedRequest(
    String method,
    String path, {
    Object? body,
    bool allowRefreshRetry = true,
  }) async {
    final tokens = await storage.readTokens();
    if (tokens == null) {
      throw const ApiException(401, 'No active session.');
    }

    try {
      final response = await _sendRaw(
        method,
        path,
        headers: {'Authorization': 'Bearer ${tokens.accessToken}'},
        body: body,
      );
      return jsonDecode(utf8.decode(response.bodyBytes));
    } on ApiException catch (err) {
      if (err.statusCode == 401 && allowRefreshRetry) {
        final refreshed = await refreshSessionTokens();
        if (refreshed != null) {
          return _authorizedRequest(
            method,
            path,
            body: body,
            allowRefreshRetry: false,
          );
        }
        throw const ApiException(
          401,
          'Your session expired. Please sign in again.',
        );
      }

      if (err.statusCode == 403 &&
          err.message.toLowerCase().contains('disabled')) {
        await storage.clear();
        onSessionInvalidated?.call(err.message);
      }
      rethrow;
    }
  }

  Future<http.Response> _sendRaw(
    String method,
    String path, {
    Map<String, String>? headers,
    Object? body,
  }) async {
    final uri = Uri.parse('$_baseUrl$path');
    final requestHeaders = <String, String>{
      'Accept': 'application/json',
      if (body != null) 'Content-Type': 'application/json',
      ...?headers,
    };

    try {
      late http.Response response;
      final encodedBody = body != null ? jsonEncode(body) : null;

      switch (method) {
        case 'GET':
          response = await _httpClient
              .get(uri, headers: requestHeaders)
              .timeout(const Duration(seconds: 15));
        case 'POST':
          response = await _httpClient
              .post(uri, headers: requestHeaders, body: encodedBody)
              .timeout(const Duration(seconds: 15));
        case 'PATCH':
          response = await _httpClient
              .patch(uri, headers: requestHeaders, body: encodedBody)
              .timeout(const Duration(seconds: 15));
        case 'DELETE':
          response = await _httpClient
              .delete(uri, headers: requestHeaders, body: encodedBody)
              .timeout(const Duration(seconds: 15));
        default:
          throw ArgumentError('Unsupported HTTP method: $method');
      }

      if (response.statusCode >= 200 && response.statusCode < 300) {
        return response;
      }

      throw _buildApiException(response);
    } on TimeoutException {
      throw const ApiException(
        408,
        'Connection timed out. Check that the BuildGuard AI server is reachable.',
      );
    } on SocketException {
      throw const ApiException(
        503,
        'Cannot reach the BuildGuard AI server. Check your network connection.',
      );
    } on http.ClientException catch (err) {
      throw ApiException(503, 'Network request failed: ${err.message}');
    }
  }

  Map<String, dynamic> _decodeJsonMap(http.Response response) {
    final decoded = jsonDecode(utf8.decode(response.bodyBytes));
    if (decoded is! Map<String, dynamic>) {
      throw const ApiException(500, 'Unexpected response payload from server.');
    }
    return decoded;
  }

  ApiException _buildApiException(http.Response response) {
    String? code;
    bool? ownedByCaller;
    String? existingCustomerId;
    if (response.statusCode >= 500) {
      return ApiException(
        response.statusCode,
        'Something went wrong. Please try again.',
      );
    }
    var message = response.statusCode == 403
        ? 'You do not have permission to access this information.'
        : 'Unable to complete this request. Please try again.';
    try {
      final decoded = jsonDecode(utf8.decode(response.bodyBytes));
      if (decoded is Map<String, dynamic>) {
        final detail = decoded['detail'];
        if (detail is String && detail.isNotEmpty) {
          final lower = detail.toLowerCase();
          message = (lower.contains('cross-tenant') ||
                  lower.contains('tenant isolation'))
              ? 'You do not have permission to access this information.'
              : detail;
        } else if (detail is Map<String, dynamic>) {
          if (detail['message'] is String &&
              (detail['message'] as String).isNotEmpty) {
            message = detail['message'] as String;
          }
          code = detail['code'] as String?;
          ownedByCaller = detail['owned_by_caller'] as bool?;
          existingCustomerId = detail['existing_customer_id'] as String?;
        } else if (detail is List && detail.isNotEmpty) {
          final first = detail.first;
          if (first is Map<String, dynamic> && first['msg'] is String) {
            message = first['msg'] as String;
          }
        }
      }
    } catch (_) {
      // Fallback above
    }
    return ApiException(
      response.statusCode,
      message,
      code: code,
      ownedByCaller: ownedByCaller,
      existingCustomerId: existingCustomerId,
    );
  }
}
