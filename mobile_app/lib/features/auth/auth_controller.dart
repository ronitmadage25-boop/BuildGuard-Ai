import 'package:flutter/foundation.dart';

import '../../core/models/auth_models.dart';
import '../../core/network/api_client.dart';
import '../../core/storage/secure_session_storage.dart';

enum AuthStateStatus { initializing, unauthenticated, authenticated }

class AuthController extends ChangeNotifier {
  AuthController({
    required SessionStorage storage,
    ApiClient? apiClient,
  }) : _storage = storage {
    _apiClient = apiClient ??
        ApiClient(
          storage: storage,
          onSessionInvalidated: _handleSessionInvalidated,
        );
  }

  final SessionStorage _storage;
  late final ApiClient _apiClient;

  AuthStateStatus _status = AuthStateStatus.initializing;
  AuthenticatedUser? _user;
  String? _noticeMessage;

  AuthStateStatus get status => _status;
  AuthenticatedUser? get user => _user;
  String? get noticeMessage => _noticeMessage;
  ApiClient get api => _apiClient;

  void _handleSessionInvalidated(String? reason) {
    _user = null;
    _status = AuthStateStatus.unauthenticated;
    _noticeMessage = reason ?? 'Your session has ended. Please sign in again.';
    notifyListeners();
  }

  void clearNotice() {
    if (_noticeMessage != null) {
      _noticeMessage = null;
      notifyListeners();
    }
  }

  /// Restore persisted session tokens cleanly during splash initialization.
  Future<void> restoreSession() async {
    _status = AuthStateStatus.initializing;
    notifyListeners();

    final tokens = await _storage.readTokens();
    if (tokens == null) {
      _user = null;
      _status = AuthStateStatus.unauthenticated;
      notifyListeners();
      return;
    }

    try {
      final verifiedUser = await _apiClient.getMe();
      _user = verifiedUser;
      _status = AuthStateStatus.authenticated;
    } on ApiException catch (err) {
      await _storage.clear();
      _user = null;
      _status = AuthStateStatus.unauthenticated;
      if (err.statusCode == 403 || err.statusCode == 401) {
        _noticeMessage = err.message;
      }
    } catch (_) {
      await _storage.clear();
      _user = null;
      _status = AuthStateStatus.unauthenticated;
    }
    notifyListeners();
  }

  Future<void> login({
    required String email,
    required String password,
  }) async {
    _noticeMessage = null;
    final result = await _apiClient.login(email: email, password: password);
    _user = result.user;
    _status = AuthStateStatus.authenticated;
    notifyListeners();
  }

  Future<void> logout() async {
    await _apiClient.logout();
    _user = null;
    _noticeMessage = null;
    _status = AuthStateStatus.unauthenticated;
    notifyListeners();
  }

  Future<void> changePassword({
    required String currentPassword,
    required String newPassword,
  }) async {
    await _apiClient.changePassword(
      currentPassword: currentPassword,
      newPassword: newPassword,
    );
    _user = null;
    _status = AuthStateStatus.unauthenticated;
    _noticeMessage =
        'Password updated. All active sessions were revoked — please sign in again.';
    notifyListeners();
  }
}
