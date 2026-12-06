class CompanySummary {
  const CompanySummary({
    required this.id,
    required this.name,
    required this.slug,
    required this.status,
  });

  final String id;
  final String name;
  final String slug;
  final String status;

  factory CompanySummary.fromJson(Map<String, dynamic> json) {
    return CompanySummary(
      id: json['id'] as String,
      name: json['name'] as String,
      slug: json['slug'] as String,
      status: json['status'] as String,
    );
  }
}

class ProfileSummary {
  const ProfileSummary({
    required this.fullName,
    this.phone,
    this.employeeCode,
    this.designation,
  });

  final String fullName;
  final String? phone;
  final String? employeeCode;
  final String? designation;

  factory ProfileSummary.fromJson(Map<String, dynamic> json) {
    return ProfileSummary(
      fullName: json['full_name'] as String,
      phone: json['phone'] as String?,
      employeeCode: json['employee_code'] as String?,
      designation: json['designation'] as String?,
    );
  }
}

class AuthenticatedUser {
  const AuthenticatedUser({
    required this.id,
    required this.email,
    required this.role,
    required this.status,
    required this.isActive,
    required this.company,
    this.profile,
    this.lastLoginAt,
  });

  final String id;
  final String email;
  final String role;
  final String status;
  final bool isActive;
  final CompanySummary company;
  final ProfileSummary? profile;
  final DateTime? lastLoginAt;

  bool get isAdmin => role == 'ADMIN';
  bool get isSalesperson => role == 'SALESPERSON';

  String get displayName =>
      (profile?.fullName.trim().isNotEmpty ?? false) ? profile!.fullName : email;

  factory AuthenticatedUser.fromJson(Map<String, dynamic> json) {
    return AuthenticatedUser(
      id: json['id'] as String,
      email: json['email'] as String,
      role: json['role'] as String,
      status: json['status'] as String,
      isActive: json['is_active'] as bool,
      company: CompanySummary.fromJson(json['company'] as Map<String, dynamic>),
      profile: json['profile'] != null
          ? ProfileSummary.fromJson(json['profile'] as Map<String, dynamic>)
          : null,
      lastLoginAt: json['last_login_at'] != null
          ? DateTime.tryParse(json['last_login_at'] as String)
          : null,
    );
  }
}

class AuthTokens {
  const AuthTokens({
    required this.accessToken,
    required this.refreshToken,
  });

  final String accessToken;
  final String refreshToken;
}

class LoginResult {
  const LoginResult({
    required this.tokens,
    required this.user,
  });

  final AuthTokens tokens;
  final AuthenticatedUser user;
}

class EmployeeItem {
  const EmployeeItem({
    required this.id,
    required this.companyId,
    required this.email,
    required this.role,
    required this.status,
    required this.isActive,
    required this.fullName,
    this.phone,
    this.employeeCode,
    this.designation,
    this.createdAt,
  });

  final String id;
  final String companyId;
  final String email;
  final String role;
  final String status;
  final bool isActive;
  final String fullName;
  final String? phone;
  final String? employeeCode;
  final String? designation;
  final DateTime? createdAt;

  factory EmployeeItem.fromJson(Map<String, dynamic> json) {
    return EmployeeItem(
      id: json['id'] as String,
      companyId: json['company_id'] as String,
      email: json['email'] as String,
      role: json['role'] as String,
      status: json['status'] as String,
      isActive: json['is_active'] as bool,
      fullName: (json['full_name'] as String?) ?? '',
      phone: json['phone'] as String?,
      employeeCode: json['employee_code'] as String?,
      designation: json['designation'] as String?,
      createdAt: json['created_at'] != null
          ? DateTime.tryParse(json['created_at'] as String)
          : null,
    );
  }
}

class EmployeeCreateResult {
  const EmployeeCreateResult({
    required this.employee,
    this.activationToken,
  });

  final EmployeeItem employee;
  final String? activationToken;

  factory EmployeeCreateResult.fromJson(Map<String, dynamic> json) {
    return EmployeeCreateResult(
      employee: EmployeeItem.fromJson(json),
      activationToken: json['activation_token'] as String?,
    );
  }
}

class ActivationTokenValidation {
  const ActivationTokenValidation({
    required this.valid,
    required this.email,
    required this.fullName,
    required this.companyName,
    required this.role,
    this.expiresAt,
  });

  final bool valid;
  final String email;
  final String fullName;
  final String companyName;
  final String role;
  final DateTime? expiresAt;

  factory ActivationTokenValidation.fromJson(Map<String, dynamic> json) {
    return ActivationTokenValidation(
      valid: json['valid'] as bool? ?? false,
      email: (json['email'] as String?) ?? '',
      fullName: (json['full_name'] as String?) ?? '',
      companyName: (json['company_name'] as String?) ?? '',
      role: (json['role'] as String?) ?? '',
      expiresAt: json['expires_at'] != null
          ? DateTime.tryParse(json['expires_at'] as String)
          : null,
    );
  }
}

class ActivationResult {
  const ActivationResult({
    required this.message,
    required this.email,
    required this.role,
  });

  final String message;
  final String email;
  final String role;

  factory ActivationResult.fromJson(Map<String, dynamic> json) {
    return ActivationResult(
      message: (json['message'] as String?) ?? 'Account activated successfully.',
      email: (json['email'] as String?) ?? '',
      role: (json['role'] as String?) ?? '',
    );
  }
}

class ActivationTokenIssueResult {
  const ActivationTokenIssueResult({
    required this.employeeId,
    required this.email,
    required this.status,
    required this.activationToken,
    this.activationExpiresAt,
  });

  final String employeeId;
  final String email;
  final String status;
  final String activationToken;
  final DateTime? activationExpiresAt;

  factory ActivationTokenIssueResult.fromJson(Map<String, dynamic> json) {
    return ActivationTokenIssueResult(
      employeeId: (json['employee_id'] as String?) ?? '',
      email: (json['email'] as String?) ?? '',
      status: (json['status'] as String?) ?? '',
      activationToken: (json['activation_token'] as String?) ?? '',
      activationExpiresAt: json['activation_expires_at'] != null
          ? DateTime.tryParse(json['activation_expires_at'] as String)
          : null,
    );
  }
}
