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

Map<String, dynamic> _adminSummaryJson() => {
      'total_projects': 2,
      'published_projects': 1,
      'total_units': 10,
      'available_units': 7,
      'on_hold_units': 1,
      'reserved_units': 1,
      'booked_units': 1,
      'sold_units': 0,
      'total_customers': 4,
      'active_leads': 3,
      'leads_by_status': {'NEW': 1, 'SITE_VISIT': 2},
      'upcoming_follow_ups': 2,
      'overdue_follow_ups': 0,
      'pending_booking_approvals': 1,
      'average_construction_progress_percent': '55.00',
      'booked_property_value_inr': '5000000.00',
      'pending_booking_value_inr': '6000000.00',
      'requested_booking_amount_inr': '200000.00',
      'collected_revenue_inr': '0.00',
      'revenue_classification_note': 'Booked value distinct from collected.',
      'salesperson_breakdown': <dynamic>[],
    };

Map<String, dynamic> _salesStatsJson() => {
      'salesperson_id': 'u-sales',
      'full_name': 'Priya Kulkarni',
      'email': 'sales@skyline.in',
      'assigned_leads_total': 2,
      'active_leads': 2,
      'converted_leads': 0,
      'upcoming_follow_ups': 1,
      'overdue_follow_ups': 0,
      'pending_bookings': 1,
      'approved_bookings': 0,
      'booked_property_value_inr': '0.00',
      'collected_revenue_inr': '0.00',
    };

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
    expect(find.text('Select Role'), findsNothing);
  });

  testWidgets(
    'Admin login loads Phase 4 dashboard KPIs, inventory, bookings with price exception & employees',
    (WidgetTester tester) async {
      final storage = InMemorySessionStorage();
      final adminUser = _userJson(
        id: 'u-admin',
        email: 'admin@skyline.in',
        role: 'ADMIN',
        fullName: 'Aarav Mehta',
      );

      final mockClient = MockClient((request) async {
        final path = request.url.path;
        if (path == '/api/v1/auth/login') {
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
        if (path == '/api/v1/auth/me') {
          return http.Response(jsonEncode(adminUser), 200);
        }
        if (path == '/api/v1/employees') {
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
        if (path == '/api/v1/dashboard/summary') {
          return http.Response(jsonEncode(_adminSummaryJson()), 200);
        }
        if (path == '/api/v1/projects') {
          return http.Response(
            jsonEncode({
              'items': [
                {
                  'id': 'proj-1',
                  'company_id': 'comp-1',
                  'name': 'Skyline Residency',
                  'code': 'SKY-01',
                  'description': 'Luxury flats',
                  'address': 'Baner Road',
                  'city': 'Pune',
                  'state': 'Maharashtra',
                  'pin_code': '411045',
                  'rera_number': 'P52100045678',
                  'project_type': 'RESIDENTIAL',
                  'status': 'UNDER_CONSTRUCTION',
                  'construction_progress_percent': '55.00',
                  'is_published': true,
                  'is_archived': false,
                }
              ],
              'total': 1,
              'page': 1,
              'page_size': 50,
            }),
            200,
          );
        }
        if (path == '/api/v1/properties') {
          return http.Response(
            jsonEncode({
              'items': [
                {
                  'id': 'unit-1',
                  'project_id': 'proj-1',
                  'wing_id': 'wing-1',
                  'floor_id': 'floor-1',
                  'unit_number': 'A-701',
                  'property_type': '2 BHK',
                  'carpet_area_sqft': '920.00',
                  'approved_base_price': '4500000.00',
                  'additional_charges': '250000.00',
                  'applicable_taxes': '250000.00',
                  'approved_total_price': '5000000.00',
                  'pricing_version': 1,
                  'availability_status': 'RESERVED',
                  'construction_status': 'IN_PROGRESS',
                  'is_published': true,
                }
              ],
              'total': 1,
              'page': 1,
              'page_size': 50,
            }),
            200,
          );
        }
        if (path == '/api/v1/customers') {
          return http.Response(
            jsonEncode({
              'items': [
                {
                  'id': 'cust-1',
                  'full_name': 'Rohan Kapoor',
                  'primary_phone': '+919811122233',
                  'budget_max': '6000000.00',
                  'preferred_property_type': '2 BHK',
                  'source': 'WALK_IN',
                  'contact_consent': true,
                  'preferred_channel': 'PHONE',
                }
              ],
              'total': 1,
              'page': 1,
              'page_size': 50,
            }),
            200,
          );
        }
        if (path == '/api/v1/bookings') {
          return http.Response(
            jsonEncode({
              'items': [
                {
                  'id': 'bk-1',
                  'booking_reference': 'BK-2026-0001',
                  'customer_id': 'cust-1',
                  'lead_id': null,
                  'property_unit_id': 'unit-1',
                  'salesperson_id': 'u-admin',
                  'approved_total_price_snapshot': '5000000.00',
                  'pricing_version_snapshot': 1,
                  'proposed_price': '6000000.00',
                  'has_price_exception': true,
                  'price_variance_amount': '1000000.00',
                  'price_exception_authorized': false,
                  'booking_amount': '100000.00',
                  'status': 'PENDING_APPROVAL',
                  'reservation_expires_at': DateTime.now()
                      .toUtc()
                      .add(const Duration(hours: 24))
                      .toIso8601String(),
                  'requested_at': DateTime.now().toUtc().toIso8601String(),
                }
              ],
              'total': 1,
              'page': 1,
              'page_size': 50,
            }),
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
      expect(find.text('Available Units'), findsOneWidget);
      expect(find.text('Booking Approvals Waiting'), findsOneWidget);
      await tester.drag(find.byType(ListView).first, const Offset(0, -350));
      await tester.pumpAndSettle();
      expect(find.text('Workforce Overview'), findsOneWidget);

      // Navigate to Inventory tab and verify Indian formatting + pricing
      await tester.tap(find.text('Inventory'));
      await tester.pumpAndSettle();
      expect(find.text('A-701 · 2 BHK'), findsOneWidget);
      expect(find.text('₹50,00,000'), findsOneWidget);

      // Navigate to Bookings tab and verify price mismatch discrepancy warning
      await tester.tap(find.text('Bookings'));
      await tester.pumpAndSettle();
      expect(find.text('BK-2026-0001'), findsOneWidget);
      expect(find.textContaining('Price Discrepancy'), findsOneWidget);
    },
  );

  testWidgets(
    'Salesperson login shows CRM stats, read-only inventory, bookings & honest Calling placeholder',
    (WidgetTester tester) async {
      final storage = InMemorySessionStorage();
      final salesUser = _userJson(
        id: 'u-sales',
        email: 'sales@skyline.in',
        role: 'SALESPERSON',
        fullName: 'Priya Kulkarni',
      );

      final mockClient = MockClient((request) async {
        final path = request.url.path;
        if (path == '/api/v1/auth/login') {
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
        if (path == '/api/v1/auth/me') {
          return http.Response(jsonEncode(salesUser), 200);
        }
        if (path == '/api/v1/dashboard/salesperson') {
          return http.Response(jsonEncode(_salesStatsJson()), 200);
        }
        if (path == '/api/v1/projects') {
          return http.Response(
            jsonEncode({
              'items': [
                {
                  'id': 'proj-1',
                  'company_id': 'comp-1',
                  'name': 'Skyline Residency',
                  'code': 'SKY-01',
                  'address': 'Baner Road',
                  'city': 'Pune',
                  'state': 'Maharashtra',
                  'pin_code': '411045',
                  'project_type': 'RESIDENTIAL',
                  'status': 'UNDER_CONSTRUCTION',
                  'construction_progress_percent': '55.00',
                  'is_published': true,
                  'is_archived': false,
                }
              ],
              'total': 1,
              'page': 1,
              'page_size': 50,
            }),
            200,
          );
        }
        if (path == '/api/v1/properties') {
          return http.Response(
            jsonEncode({
              'items': [
                {
                  'id': 'unit-1',
                  'project_id': 'proj-1',
                  'wing_id': 'wing-1',
                  'floor_id': 'floor-1',
                  'unit_number': 'B-202',
                  'property_type': '3 BHK',
                  'carpet_area_sqft': '1250.00',
                  'approved_base_price': '7500000.00',
                  'additional_charges': '0.00',
                  'applicable_taxes': '0.00',
                  'approved_total_price': '7500000.00',
                  'pricing_version': 2,
                  'availability_status': 'AVAILABLE',
                  'construction_status': 'FINISHING',
                  'is_published': true,
                }
              ],
              'total': 1,
              'page': 1,
              'page_size': 50,
            }),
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

      // Verify Inventory shows read-only approved price without any Admin price edit button
      await tester.tap(find.text('Inventory'));
      await tester.pumpAndSettle();
      expect(find.text('B-202 · 3 BHK'), findsOneWidget);
      expect(find.text('Approved: ₹75,00,000'), findsOneWidget);
      await tester.tap(find.text('B-202 · 3 BHK'));
      await tester.pumpAndSettle();
      expect(find.text('Submit Booking Request'), findsOneWidget);
      expect(find.text('Update Official Price'), findsNothing);
      await tester.tapAt(const Offset(10, 10));
      await tester.pumpAndSettle();

      // Open vertical More menu -> Business Calling honest placeholder
      await tester.tap(find.text('More'));
      await tester.pumpAndSettle();
      expect(find.text('Construction Updates'), findsOneWidget);
      expect(find.text('Profile and Settings'), findsOneWidget);
      expect(find.text('Sign Out'), findsOneWidget);

      await tester.tap(find.text('Business Calling'));
      await tester.pumpAndSettle();

      expect(find.text('Office Network Gatekeeper Inactive'), findsOneWidget);
      expect(
        find.text('Business Calling Unavailable (Phase 5)'),
        findsOneWidget,
      );
    },
  );

  testWidgets('Invalid login shows server error and session restore/logout works', (
    WidgetTester tester,
  ) async {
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
      if (request.url.path == '/api/v1/dashboard/summary') {
        return http.Response(jsonEncode(_adminSummaryJson()), 200);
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
    expect(find.text('ADMIN'), findsOneWidget);
    expect(find.text('Available Units'), findsOneWidget);

    // Navigate to vertical More menu -> verify options & open Profile and Settings -> Sign out
    await tester.tap(find.text('More'));
    await tester.pumpAndSettle();
    expect(find.text('Employees'), findsOneWidget);
    expect(find.text('Projects'), findsOneWidget);
    expect(find.text('Construction Progress'), findsOneWidget);
    expect(find.text('Notifications and Alerts'), findsOneWidget);
    expect(find.text('Profile and Settings'), findsOneWidget);

    await tester.scrollUntilVisible(
      find.text('Profile and Settings'),
      150,
      scrollable: find.byType(Scrollable).last,
    );
    await tester.tap(find.text('Profile and Settings'));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(
      find.text('Sign out'),
      150,
      scrollable: find.byType(Scrollable).last,
    );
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

  testWidgets(
    'Employee Activate Account screen handles invalid/expired token and succeeds with URL link',
    (WidgetTester tester) async {
      final storage = InMemorySessionStorage();
      final mockClient = MockClient((request) async {
        if (request.url.path == '/api/v1/auth/activate/validate') {
          final token = request.url.queryParameters['token'];
          if (token == 'expired-token') {
            return http.Response(
              jsonEncode({'detail': 'Activation link has expired.'}),
              400,
            );
          }
          if (token == 'valid-tok-123') {
            return http.Response(
              jsonEncode({
                'valid': true,
                'email': 'riya@skyline.in',
                'full_name': 'Riya Deshmukh',
                'company_name': 'Skyline Builders',
                'role': 'SALESPERSON',
                'expires_at': '2026-12-10T10:00:00Z',
              }),
              200,
            );
          }
          return http.Response(
            jsonEncode({'detail': 'Invalid activation link or token.'}),
            400,
          );
        }
        if (request.url.path == '/api/v1/auth/activate') {
          final body = jsonDecode(request.body) as Map<String, dynamic>;
          if (body['token'] == 'valid-tok-123') {
            return http.Response(
              jsonEncode({
                'message': 'Account activated successfully.',
                'email': 'riya@skyline.in',
                'role': 'SALESPERSON',
              }),
              200,
            );
          }
          return http.Response(
            jsonEncode({'detail': 'Activation link invalid.'}),
            400,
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

      // Open Activate Account from Login
      await tester.tap(find.text('Activate Account'));
      await tester.pumpAndSettle();
      expect(find.text('Employee Onboarding'), findsOneWidget);

      // Expired token shows clear server error
      await tester.enterText(find.byType(TextField).first, 'expired-token');
      await tester.tap(find.text('Verify Activation Link'));
      await tester.pumpAndSettle();
      expect(find.text('Activation link has expired.'), findsOneWidget);

      // Valid full activation URL extracts token cleanly
      await tester.enterText(
        find.byType(TextField).first,
        'http://localhost:5173/activate?token=valid-tok-123',
      );
      await tester.tap(find.text('Verify Activation Link'));
      await tester.pumpAndSettle();

      expect(find.text('Riya Deshmukh'), findsOneWidget);
      expect(find.text('Skyline Builders'), findsOneWidget);

      // Fill matching strong password and activate
      await tester.scrollUntilVisible(
        find.widgetWithText(ElevatedButton, 'Activate Account'),
        150,
        scrollable: find.byType(Scrollable).last,
      );
      await tester.pumpAndSettle();
      await tester.enterText(
        find.byType(TextFormField).at(0),
        'RiyaStrongPass2026',
      );
      await tester.enterText(
        find.byType(TextFormField).at(1),
        'RiyaStrongPass2026',
      );
      await tester.tap(find.widgetWithText(ElevatedButton, 'Activate Account'));
      await tester.pumpAndSettle();

      expect(find.text('Account activated'), findsOneWidget);
      await tester.tap(find.text('Proceed to Sign In'));
      await tester.pumpAndSettle();

      // Returned to Login with email pre-filled
      expect(find.text('Welcome back'), findsOneWidget);
      expect(find.text('riya@skyline.in'), findsOneWidget);
    },
  );

  testWidgets(
    'Admin Employees screen protects self/last-admin and regenerates/revokes pending links',
    (WidgetTester tester) async {
      final storage = InMemorySessionStorage();
      final adminUser = _userJson(
        id: 'u-admin',
        email: 'admin@skyline.in',
        role: 'ADMIN',
        fullName: 'Aarav Mehta',
      );
      bool revoked = false;

      final mockClient = MockClient((request) async {
        final path = request.url.path;
        if (path == '/api/v1/auth/me') {
          return http.Response(jsonEncode(adminUser), 200);
        }
        if (path == '/api/v1/dashboard/summary') {
          return http.Response(jsonEncode(_adminSummaryJson()), 200);
        }
        if (path == '/api/v1/employees') {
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
              },
              {
                'id': 'u-pending',
                'company_id': 'comp-1',
                'email': 'pending@skyline.in',
                'role': 'SALESPERSON',
                'status': 'PENDING_ACTIVATION',
                'is_active': false,
                'full_name': 'Pending Exec',
                'phone': null,
                'employee_code': null,
                'designation': null,
                'last_login_at': null,
                'created_at': '2026-12-06T10:00:00Z',
              },
            ]),
            200,
          );
        }
        if (path == '/api/v1/employees/u-pending/activation-token/regenerate') {
          return http.Response(
            jsonEncode({
              'employee_id': 'u-pending',
              'email': 'pending@skyline.in',
              'status': 'PENDING_ACTIVATION',
              'activation_expires_at': '2026-12-09T10:00:00Z',
              'activation_token': 'fresh-tok-999',
            }),
            200,
          );
        }
        if (path == '/api/v1/employees/u-pending/activation-token/revoke') {
          revoked = true;
          return http.Response(
            jsonEncode({'message': 'Pending activation tokens revoked.'}),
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
      await storage.writeTokens(
        const AuthTokens(accessToken: 'acc', refreshToken: 'ref'),
      );
      final auth = AuthController(storage: storage, apiClient: apiClient);
      await auth.restoreSession();

      await tester.pumpWidget(BuildGuardApp(authController: auth));
      await tester.pumpAndSettle();

      await tester.tap(find.text('More'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Employees'));
      await tester.pumpAndSettle();

      // Current logged-in admin shows Current Session instead of Disable button
      expect(find.text('Current Session'), findsOneWidget);
      // Pending employee exposes Regenerate Link and Revoke Link
      expect(find.text('Regenerate Link'), findsOneWidget);
      expect(find.text('Revoke Link'), findsOneWidget);

      await tester.tap(find.text('Regenerate Link'));
      await tester.pumpAndSettle();
      expect(find.text('Regenerate Activation Link?'), findsOneWidget);
      await tester.tap(find.widgetWithText(ElevatedButton, 'Regenerate Link'));
      await tester.pumpAndSettle();

      expect(find.text('Activation Link Regenerated'), findsOneWidget);
      expect(find.textContaining('fresh-tok-999'), findsWidgets);
      await tester.tap(find.text('Done'));
      await tester.pumpAndSettle();

      await tester.tap(find.text('Revoke Link'));
      await tester.pumpAndSettle();
      await tester.tap(find.widgetWithText(TextButton, 'Revoke Link').last);
      await tester.pumpAndSettle();
      expect(revoked, isTrue);
    },
  );
}
