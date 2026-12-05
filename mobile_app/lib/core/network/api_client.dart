import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

import '../config/app_config.dart';
import '../models/auth_models.dart';
import '../storage/secure_session_storage.dart';

class ApiException implements Exception {
  const ApiException(this.statusCode, this.message);

  final int statusCode;
  final String message;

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
      return jsonDecode(response.body);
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
        default:
          throw ArgumentError('Unsupported HTTP method: $method');
      }

      if (response.statusCode >= 200 && response.statusCode < 300) {
        return response;
      }

      throw ApiException(response.statusCode, _extractErrorMessage(response));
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
    final decoded = jsonDecode(response.body);
    if (decoded is! Map<String, dynamic>) {
      throw const ApiException(500, 'Unexpected response payload from server.');
    }
    return decoded;
  }

  String _extractErrorMessage(http.Response response) {
    try {
      final decoded = jsonDecode(response.body);
      if (decoded is Map<String, dynamic>) {
        final detail = decoded['detail'];
        if (detail is String && detail.isNotEmpty) {
          return detail;
        }
        if (detail is List && detail.isNotEmpty) {
          final first = detail.first;
          if (first is Map<String, dynamic> && first['msg'] is String) {
            return first['msg'] as String;
          }
        }
      }
    } catch (_) {
      // Fallback below
    }
    return 'Request failed with status ${response.statusCode}.';
  }
}
