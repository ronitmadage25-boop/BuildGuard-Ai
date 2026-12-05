import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';

import 'package:mobile_app/core/models/auth_models.dart';
import 'package:mobile_app/core/network/api_client.dart';
import 'package:mobile_app/core/storage/secure_session_storage.dart';
import 'package:mobile_app/features/auth/auth_controller.dart';
import 'package:mobile_app/main.dart';

class InMemorySessionStorage implements SessionStorage {
  AuthTokens? _tokens;

  @override
  Future<void> clear() async {
    _tokens = null;
  }

  @override
  Future<AuthTokens?> readTokens() async => _tokens;

  @override
  Future<void> writeTokens(AuthTokens tokens) async {
    _tokens = tokens;
  }
}

Map<String, dynamic> _userJson({
  required String id,
  required String email,
  required String role,
  required String fullName,
  String companyName = 'Skyline Builders',
}) {
  return {
    'id': id,
    'email': email,
    'role': role,
    'status': 'ACTIVE',
    'is_active': true,
    'company': {
      'id': 'comp-1',
      'name': companyName,
      'slug': 'skyline-builders',
      'status': 'ACTIVE',
    },
    'profile': {
      'full_name': fullName,
      'phone': '+919820012345',
      'employee_code': 'EMP-01',
      'designation': role == 'ADMIN' ? 'Administrator' : 'Sales Executive',
    },
    'last_login_at': null,
  };
}

void main() {
  setUpAll(() {
    GoogleFonts.config.allowRuntimeFetching = false;
  });

  testWidgets('Unauthenticated boot shows login form without role selector', (
    WidgetTester tester,
  ) async {
    final storage = InMemorySessionStorage();
    final mockClient = MockClient((_) async => http.Response('{}', 404));
    final apiClient = ApiClient(
      storage: storage,
      httpClient: mockClient,
      baseUrl: 'http://10.0.2.2:8000',
    );
    final auth = AuthController(storage: storage, apiClient: apiClient);
    await auth.restoreSession();

    await tester.pumpWidget(BuildGuardApp(authController: auth));
    await tester.pumpAndSettle();

    expect(find.text('Welcome back'), findsOneWidget);
    expect(find.text('Sign in'), findsOneWidget);
    // Role must never be manually selected by the user
    expect(find.text('Select Role'), findsNothing);
  });

  testWidgets('Admin login navigates to AdminShell and displays employees', (
    WidgetTester tester,
  ) async {
    final storage = InMemorySessionStorage();
    final adminUser = _userJson(
      id: 'u-admin',
      email: 'admin@skyline.in',
      role: 'ADMIN',
      fullName: 'Aarav Mehta',
    );

    final mockClient = MockClient((request) async {
      if (request.url.path == '/api/v1/auth/login') {
        return http.Response(
          jsonEncode({
            'access_token': 'acc-admin',
            'refresh_token': 'ref-admin',
            'token_type': 'bearer',
            'expires_in': 900,
            'user': adminUser,
          }),
          200,
        );
      }
      if (request.url.path == '/api/v1/auth/me') {
        return http.Response(jsonEncode(adminUser), 200);
      }
      if (request.url.path == '/api/v1/employees') {
        return http.Response(
          jsonEncode([
            {
              'id': 'u-admin',
              'company_id': 'comp-1',
              'email': 'admin@skyline.in',
              'role': 'ADMIN',
              'status': 'ACTIVE',
              'is_active': true,
              'full_name': 'Aarav Mehta',
              'phone': '+919820012345',
              'employee_code': 'EMP-01',
              'designation': 'Administrator',
              'last_login_at': null,
              'created_at': '2026-12-05T10:00:00Z',
            }
          ]),
          200,
        );
      }
      return http.Response('{}', 404);
    });

    final apiClient = ApiClient(
      storage: storage,
      httpClient: mockClient,
      baseUrl: 'http://10.0.2.2:8000',
    );
    final auth = AuthController(storage: storage, apiClient: apiClient);
    await auth.restoreSession();

    await tester.pumpWidget(BuildGuardApp(authController: auth));
    await tester.pumpAndSettle();

    await tester.enterText(
      find.byType(TextFormField).at(0),
      'admin@skyline.in',
    );
    await tester.enterText(
      find.byType(TextFormField).at(1),
      'StrongPassword123',
    );
    await tester.tap(find.text('Sign in'));
    await tester.pumpAndSettle();

    expect(find.text('ADMIN'), findsOneWidget);
    expect(find.text('Workforce Overview'), findsOneWidget);
    expect(find.text('Aarav Mehta'), findsOneWidget);
  });

  testWidgets(
      'Salesperson login navigates to SalespersonShell without fake calling status',
      (WidgetTester tester) async {
    final storage = InMemorySessionStorage();
    final salesUser = _userJson(
      id: 'u-sales',
      email: 'sales@skyline.in',
      role: 'SALESPERSON',
      fullName: 'Priya Kulkarni',
    );

    final mockClient = MockClient((request) async {
      if (request.url.path == '/api/v1/auth/login') {
        return http.Response(
          jsonEncode({
            'access_token': 'acc-sales',
            'refresh_token': 'ref-sales',
            'token_type': 'bearer',
            'expires_in': 900,
            'user': salesUser,
          }),
          200,
        );
      }
      if (request.url.path == '/api/v1/auth/me') {
        return http.Response(jsonEncode(salesUser), 200);
      }
      return http.Response('{}', 404);
    });

    final apiClient = ApiClient(
      storage: storage,
      httpClient: mockClient,
      baseUrl: 'http://10.0.2.2:8000',
    );
    final auth = AuthController(storage: storage, apiClient: apiClient);
    await auth.restoreSession();

    await tester.pumpWidget(BuildGuardApp(authController: auth));
    await tester.pumpAndSettle();

    await tester.enterText(
      find.byType(TextFormField).at(0),
      'sales@skyline.in',
    );
    await tester.enterText(
      find.byType(TextFormField).at(1),
      'StrongPassword123',
    );
    await tester.tap(find.text('Sign in'));
    await tester.pumpAndSettle();

    expect(find.text('SALESPERSON'), findsOneWidget);
    expect(find.text('Assigned Leads'), findsOneWidget);
    expect(find.text('Follow-Ups & Site Visits'), findsOneWidget);

    await tester.tap(find.text('Calling'));
    await tester.pumpAndSettle();

    expect(find.text('Office Network Gatekeeper Inactive'), findsOneWidget);
    expect(
      find.text('Business Calling Unavailable (Phase 5)'),
      findsOneWidget,
    );
  });

  testWidgets('Invalid login shows server error and session restore/logout works',
      (WidgetTester tester) async {
    final storage = InMemorySessionStorage();
    await storage.writeTokens(
      const AuthTokens(accessToken: 'stored-acc', refreshToken: 'stored-ref'),
    );
    final adminUser = _userJson(
      id: 'u-admin',
      email: 'admin@skyline.in',
      role: 'ADMIN',
      fullName: 'Aarav Mehta',
    );

    final mockClient = MockClient((request) async {
      if (request.url.path == '/api/v1/auth/me') {
        return http.Response(jsonEncode(adminUser), 200);
      }
      if (request.url.path == '/api/v1/employees') {
        return http.Response('[]', 200);
      }
      if (request.url.path == '/api/v1/auth/logout') {
        return http.Response('{"message":"Logged out successfully."}', 200);
      }
      if (request.url.path == '/api/v1/auth/login') {
        return http.Response(
          jsonEncode({'detail': 'Invalid email or password.'}),
          401,
        );
      }
      return http.Response('{}', 404);
    });

    final apiClient = ApiClient(
      storage: storage,
      httpClient: mockClient,
      baseUrl: 'http://10.0.2.2:8000',
    );
    final auth = AuthController(storage: storage, apiClient: apiClient);
    await auth.restoreSession();

    await tester.pumpWidget(BuildGuardApp(authController: auth));
    await tester.pumpAndSettle();

    // Restored directly into AdminShell
    expect(find.text('Workforce Overview'), findsOneWidget);

    // Navigate to Profile tab and log out
    await tester.tap(find.text('Profile'));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('Sign out'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Sign out'));
    await tester.pumpAndSettle();

    expect(await storage.readTokens(), isNull);
    expect(find.text('Welcome back'), findsOneWidget);

    // Attempt invalid login
    await tester.enterText(
      find.byType(TextFormField).at(0),
      'admin@skyline.in',
    );
    await tester.enterText(
      find.byType(TextFormField).at(1),
      'WrongPass123',
    );
    await tester.tap(find.text('Sign in'));
    await tester.pumpAndSettle();

    expect(find.text('Invalid email or password.'), findsOneWidget);
  });
}
