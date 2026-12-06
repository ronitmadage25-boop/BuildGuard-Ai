import 'package:flutter/foundation.dart';

enum AppEnvironment { development, production }

/// Environment-specific API and security configuration.
class AppConfig {
  AppConfig._();

  static const String _rawEnv = String.fromEnvironment(
    'APP_ENV',
    defaultValue: '',
  );

  static const String _rawApiBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: '',
  );

  static const String _rawWebPortalUrl = String.fromEnvironment(
    'WEB_PORTAL_URL',
    defaultValue: '',
  );

  static AppEnvironment get environment {
    if (_rawEnv.toLowerCase() == 'production') {
      return AppEnvironment.production;
    }
    if (_rawEnv.toLowerCase() == 'development') {
      return AppEnvironment.development;
    }
    return kReleaseMode
        ? AppEnvironment.production
        : AppEnvironment.development;
  }

  static bool get isDevelopment => environment == AppEnvironment.development;

  static String get apiBaseUrl {
    final defaultDevUrl = defaultTargetPlatform == TargetPlatform.android
        ? 'http://10.0.2.2:8000'
        : 'http://127.0.0.1:8000';

    final resolved = (_rawApiBaseUrl.trim().isNotEmpty
            ? _rawApiBaseUrl.trim()
            : defaultDevUrl)
        .replaceAll(RegExp(r'/+$'), '');

    final uri = Uri.tryParse(resolved);
    if (uri == null || !uri.hasScheme || uri.host.isEmpty) {
      throw StateError('Invalid API_BASE_URL configuration: $resolved');
    }

    if (environment == AppEnvironment.production && uri.scheme != 'https') {
      throw StateError(
        'Production builds strictly require HTTPS for API_BASE_URL.',
      );
    }

    if (environment == AppEnvironment.development &&
        uri.scheme == 'http' &&
        uri.host != '10.0.2.2' &&
        uri.host != '127.0.0.1' &&
        uri.host != 'localhost') {
      throw StateError(
        'HTTP in development is restricted to local hosts (10.0.2.2, 127.0.0.1, localhost).',
      );
    }

    return resolved;
  }

  /// Base web portal URL used to format shareable employee activation links.
  static String get webPortalUrl {
    final configured = _rawWebPortalUrl.trim().replaceAll(RegExp(r'/+$'), '');
    if (configured.isNotEmpty) {
      return configured;
    }
    if (environment == AppEnvironment.development) {
      return 'http://localhost:5173';
    }
    return '';
  }

  /// Build an employee activation URL when a web portal origin is configured.
  static String buildActivationLink(String rawToken) {
    final encoded = Uri.encodeQueryComponent(rawToken.trim());
    final portal = webPortalUrl;
    if (portal.isEmpty) {
      return '/activate?token=$encoded';
    }
    return '$portal/activate?token=$encoded';
  }
}
