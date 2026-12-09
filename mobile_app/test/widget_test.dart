import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';

import 'package:mobile_app/core/models/auth_models.dart';
import 'package:mobile_app/core/network/api_client.dart';
import 'package:mobile_app/core/services/native_call_recorder_service.dart';
import 'package:mobile_app/core/services/recording_upload_queue_service.dart';
import 'package:mobile_app/core/storage/secure_session_storage.dart';
import 'package:mobile_app/features/auth/auth_controller.dart';
import 'package:mobile_app/features/calling/presentation/admin_audio_player_card.dart';
import 'package:mobile_app/features/calling/presentation/admin_calling_screens.dart';
import 'package:mobile_app/features/calling/presentation/salesperson_calling_screen.dart';
import 'package:mobile_app/features/admin/presentation/admin_ai_center_screen.dart';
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

class FakeCallingAudioEngine implements CallingAudioEngine {
  final _posCtrl = StreamController<Duration>.broadcast();
  final _durCtrl = StreamController<Duration>.broadcast();
  final _playCtrl = StreamController<bool>.broadcast();
  bool loaded = false;
  bool playing = false;
  double speed = 1.0;

  @override
  Stream<Duration> get onPositionChanged => _posCtrl.stream;

  @override
  Stream<Duration> get onDurationChanged => _durCtrl.stream;

  @override
  Stream<bool> get onPlayingChanged => _playCtrl.stream;

  @override
  Future<void> loadBytes(Uint8List bytes, {String? mimeType}) async {
    loaded = bytes.isNotEmpty;
    _durCtrl.add(const Duration(seconds: 8));
  }

  @override
  Future<void> play() async {
    playing = true;
    _playCtrl.add(true);
  }

  @override
  Future<void> pause() async {
    playing = false;
    _playCtrl.add(false);
  }

  @override
  Future<void> seek(Duration position) async {
    _posCtrl.add(position);
  }

  @override
  Future<void> setSpeed(double rate) async {
    speed = rate;
  }

  @override
  Future<void> dispose() async {
    await _posCtrl.close();
    await _durCtrl.close();
    await _playCtrl.close();
  }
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
    'Salesperson login shows CRM stats, read-only inventory, bookings & Business Calling Click-to-Call flow',
    (WidgetTester tester) async {
      final storage = InMemorySessionStorage();
      final salesUser = _userJson(
        id: 'u-sales',
        email: 'sales@skyline.in',
        role: 'SALESPERSON',
        fullName: 'Priya Kulkarni',
      );
      bool callCompleted = false;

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
        if (path == '/api/v1/calling/eligibility') {
          return http.Response(
            jsonEncode({
              'eligible': true,
              'network_authorized': true,
              'verified_client_ip': '203.0.113.10',
              'matched_network_label': 'Baner Office Fiber',
              'forwarded_header_ignored': false,
              'employee_phone_configured': true,
              'customer_checked': true,
              'customer_eligible': true,
              'provider_name': 'MOCK',
              'is_simulation_mode': true,
              'calling_enabled': true,
              'recording_notice_required': true,
              'recording_notice_text':
                  'This business call is recorded for quality and pricing accuracy.',
              'consent_notice_mode': 'IN_APP_ONLY',
              'network_scope_note': 'Enforced at call initiation.',
              'reasons': [],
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
                  'primary_phone': '+919820022222',
                  'budget_max': '6000000.00',
                  'preferred_property_type': '2 BHK',
                  'source': 'WALK_IN',
                  'contact_consent': true,
                  'preferred_channel': 'PHONE',
                }
              ],
              'total': 1,
              'page': 1,
              'page_size': 100,
            }),
            200,
          );
        }
        if (path == '/api/v1/leads') {
          return http.Response(
            jsonEncode({'items': [], 'total': 0, 'page': 1, 'page_size': 100}),
            200,
          );
        }
        if (path == '/api/v1/calling/calls' && request.method == 'POST') {
          return http.Response(
            jsonEncode({
              'id': 'call-1',
              'company_id': 'comp-1',
              'employee_id': 'u-sales',
              'employee_name': 'Priya Kulkarni',
              'customer_id': 'cust-1',
              'customer_name': 'Rohan Kapoor',
              'lead_id': null,
              'provider_name': 'MOCK',
              'is_simulated': true,
              'provider_call_sid': 'mock_call_1',
              'from_number_masked': '+91******1111',
              'to_number_masked': '+91******2222',
              'caller_id_number': '+910000000000',
              'direction': 'OUTBOUND_BRIDGE',
              'status': 'INITIATED',
              'recording_status': 'PENDING',
              'consent_notice_status': 'IN_APP_ACKNOWLEDGED',
              'consent_notice_text': 'Notice acknowledged.',
              'verified_client_ip': '203.0.113.10',
              'network_verification_status': 'VERIFIED_OFFICE_IP',
              'deduplicated': false,
              'simulation_disclaimer': 'Simulated mock call - no PSTN call placed.',
              'initiated_at': '2026-12-06T12:00:00Z',
              'created_at': '2026-12-06T12:00:00Z',
              'events': [],
              'recording': null,
            }),
            201,
          );
        }
        if (path == '/api/v1/calling/calls/call-1/sync' ||
            path == '/api/v1/calling/calls/call-1') {
          if (path.endsWith('/sync')) callCompleted = true;
          return http.Response(
            jsonEncode({
              'id': 'call-1',
              'company_id': 'comp-1',
              'employee_id': 'u-sales',
              'employee_name': 'Priya Kulkarni',
              'customer_id': 'cust-1',
              'customer_name': 'Rohan Kapoor',
              'lead_id': null,
              'provider_name': 'MOCK',
              'is_simulated': true,
              'provider_call_sid': 'mock_call_1',
              'from_number_masked': '+91******1111',
              'to_number_masked': '+91******2222',
              'caller_id_number': '+910000000000',
              'direction': 'OUTBOUND_BRIDGE',
              'status': callCompleted ? 'COMPLETED' : 'INITIATED',
              'recording_status': callCompleted ? 'STORED' : 'PENDING',
              'consent_notice_status': 'IN_APP_ACKNOWLEDGED',
              'verified_client_ip': '203.0.113.10',
              'network_verification_status': 'VERIFIED_OFFICE_IP',
              'duration_seconds': callCompleted ? 12 : null,
              'conversation_duration_seconds': callCompleted ? 8 : null,
              'deduplicated': false,
              'simulation_disclaimer': 'Simulated mock call - no PSTN call placed.',
              'initiated_at': '2026-12-06T12:00:00Z',
              'created_at': '2026-12-06T12:00:00Z',
              'events': [],
              'recording': null,
            }),
            200,
          );
        }
        if (path == '/api/v1/calling/calls/my') {
          return http.Response(
            jsonEncode({'items': [], 'total': 0, 'page': 1, 'page_size': 50}),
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

      // Open vertical More menu -> Business Calling Click-to-Call flow
      await tester.tap(find.text('More'));
      await tester.pumpAndSettle();
      expect(find.text('Construction Updates'), findsOneWidget);
      expect(find.text('Profile and Settings'), findsOneWidget);
      expect(find.text('Sign Out'), findsOneWidget);

      await tester.tap(find.text('Business Calling'));
      await tester.pumpAndSettle();

      expect(find.text('Test Simulation Mode'), findsOneWidget);
      expect(find.text('Rohan Kapoor'), findsOneWidget);

      await tester.tap(find.text('Call Customer').first);
      await tester.pumpAndSettle();
      expect(find.text('Confirm Business Call'), findsOneWidget);
      expect(find.text('How Click-to-Call Connects'), findsOneWidget);

      // Acknowledge recording disclosure & start call
      await tester.ensureVisible(find.byType(CheckboxListTile));
      await tester.pumpAndSettle();
      await tester.tap(find.byType(CheckboxListTile));
      await tester.pumpAndSettle();
      await tester.tap(find.widgetWithText(ElevatedButton, 'Call Customer'));
      await tester.pumpAndSettle();

      expect(find.text('Business Call Progress'), findsOneWidget);
      expect(find.text('Native Cellular Call Handling'), findsOneWidget);
      await tester.scrollUntilVisible(
        find.text('Complete Test Call'),
        150,
        scrollable: find.byType(Scrollable).last,
      );
      await tester.pumpAndSettle();
      expect(find.text('Complete Test Call'), findsOneWidget);

      await tester.tap(find.text('Complete Test Call'));
      await tester.pumpAndSettle();
      await tester.drag(find.byType(ListView).first, const Offset(0, 500));
      await tester.pumpAndSettle();
      expect(find.text('Completed'), findsWidgets);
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
    expect(find.text('Calls and Recordings'), findsOneWidget);
    expect(find.text('Calling Settings'), findsOneWidget);
    await tester.scrollUntilVisible(
      find.text('Notifications and Alerts'),
      150,
      scrollable: find.byType(Scrollable).last,
    );
    expect(find.text('Notifications and Alerts'), findsOneWidget);

    await tester.scrollUntilVisible(
      find.text('Profile and Settings'),
      150,
      scrollable: find.byType(Scrollable).last,
    );
    await tester.ensureVisible(find.text('Profile and Settings'));
    await tester.pumpAndSettle();
    expect(find.text('Profile and Settings'), findsOneWidget);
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

  testWidgets(
    'Salesperson outside office network is blocked clearly without native dialer launch',
    (WidgetTester tester) async {
      final storage = InMemorySessionStorage();
      final salesUser = _userJson(
        id: 'u-sales',
        email: 'sales@skyline.in',
        role: 'SALESPERSON',
        fullName: 'Priya Kulkarni',
      );
      await storage.writeTokens(
        const AuthTokens(accessToken: 'acc-sales', refreshToken: 'ref-sales'),
      );

      final mockClient = MockClient((request) async {
        final path = request.url.path;
        if (path == '/api/v1/auth/me') {
          return http.Response(jsonEncode(salesUser), 200);
        }
        if (path == '/api/v1/dashboard/salesperson') {
          return http.Response(jsonEncode(_salesStatsJson()), 200);
        }
        if (path == '/api/v1/calling/eligibility') {
          return http.Response(
            jsonEncode({
              'eligible': false,
              'network_authorized': false,
              'verified_client_ip': '198.51.100.77',
              'forwarded_header_ignored': true,
              'employee_phone_configured': true,
              'customer_checked': true,
              'customer_eligible': true,
              'provider_name': 'MOCK',
              'is_simulation_mode': true,
              'calling_enabled': true,
              'recording_notice_required': true,
              'recording_notice_text': 'Notice',
              'consent_notice_mode': 'IN_APP_ONLY',
              'network_scope_note': 'CRM remains usable on mobile data.',
              'reasons': [
                'Current request IP is not within any active authorized office network CIDR.'
              ],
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
                  'primary_phone': '+919820022222',
                  'contact_consent': true,
                  'preferred_channel': 'PHONE',
                  'source': 'WALK_IN',
                }
              ],
              'total': 1,
              'page': 1,
              'page_size': 100,
            }),
            200,
          );
        }
        if (path == '/api/v1/leads') {
          return http.Response(
            jsonEncode({'items': [], 'total': 0, 'page': 1, 'page_size': 100}),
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

      await tester.tap(find.text('More'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Business Calling'));
      await tester.pumpAndSettle();

      expect(find.text('Connect to Office Network'), findsOneWidget);
      await tester.tap(find.text('Call Customer').first);
      await tester.pumpAndSettle();

      expect(find.text('Business Calling Blocked'), findsOneWidget);
      expect(find.text('Unauthorized Office Network'), findsOneWidget);
    },
  );

  testWidgets(
    'Admin Calls Dashboard & Secure Audio Player load metrics, play bytes, and respect Bearer auth',
    (WidgetTester tester) async {
      final storage = InMemorySessionStorage();
      await storage.writeTokens(
        const AuthTokens(accessToken: 'acc-admin', refreshToken: 'ref-admin'),
      );
      String? capturedAudioAuth;
      final fakeAudio = FakeCallingAudioEngine();

      final mockClient = MockClient((request) async {
        final path = request.url.path;
        if (path == '/api/v1/calling/summary') {
          return http.Response(
            jsonEncode({
              'total_calls': 1,
              'connected_calls': 1,
              'failed_and_unanswered_calls': 0,
              'total_conversation_duration_seconds': 8,
              'total_duration_seconds': 12,
              'available_recordings': 1,
              'failed_recording_downloads': 0,
              'simulated_calls': 1,
              'real_calls': 0,
              'employee_breakdown': [
                {
                  'employee_id': 'u-sales',
                  'employee_name': 'Priya Kulkarni',
                  'total_calls': 1,
                  'connected_calls': 1,
                  'failed_or_unanswered': 0,
                  'total_conversation_duration_seconds': 8,
                  'available_recordings': 1,
                }
              ],
            }),
            200,
          );
        }
        if (path == '/api/v1/calling/calls') {
          return http.Response(
            jsonEncode({
              'items': [
                {
                  'id': 'call-1',
                  'company_id': 'comp-1',
                  'employee_id': 'u-sales',
                  'employee_name': 'Priya Kulkarni',
                  'customer_id': 'cust-1',
                  'customer_name': 'Rohan Kapoor',
                  'lead_id': null,
                  'provider_name': 'MOCK',
                  'is_simulated': true,
                  'provider_call_sid': 'mock_call_1',
                  'from_number_masked': '+91******1111',
                  'to_number_masked': '+91******2222',
                  'caller_id_number': '+910000000000',
                  'direction': 'OUTBOUND_BRIDGE',
                  'status': 'COMPLETED',
                  'recording_status': 'STORED',
                  'consent_notice_status': 'IN_APP_ACKNOWLEDGED',
                  'verified_client_ip': '203.0.113.10',
                  'network_verification_status': 'VERIFIED_OFFICE_IP',
                  'duration_seconds': 12,
                  'conversation_duration_seconds': 8,
                  'deduplicated': false,
                  'simulation_disclaimer': 'Simulated mock call.',
                  'initiated_at': '2026-12-06T12:00:00Z',
                  'created_at': '2026-12-06T12:00:00Z',
                  'events': [],
                  'recording': null,
                }
              ],
              'total': 1,
              'page': 1,
              'page_size': 50,
            }),
            200,
          );
        }
        if (path == '/api/v1/calling/calls/call-1') {
          return http.Response(
            jsonEncode({
              'id': 'call-1',
              'company_id': 'comp-1',
              'employee_id': 'u-sales',
              'employee_name': 'Priya Kulkarni',
              'customer_id': 'cust-1',
              'customer_name': 'Rohan Kapoor',
              'lead_id': null,
              'provider_name': 'MOCK',
              'is_simulated': true,
              'provider_call_sid': 'mock_call_1',
              'from_number_masked': '+91******1111',
              'to_number_masked': '+91******2222',
              'caller_id_number': '+910000000000',
              'direction': 'OUTBOUND_BRIDGE',
              'status': 'COMPLETED',
              'recording_status': 'STORED',
              'consent_notice_status': 'IN_APP_ACKNOWLEDGED',
              'verified_client_ip': '203.0.113.10',
              'network_verification_status': 'VERIFIED_OFFICE_IP',
              'duration_seconds': 12,
              'conversation_duration_seconds': 8,
              'deduplicated': false,
              'simulation_disclaimer': 'Simulated mock call.',
              'initiated_at': '2026-12-06T12:00:00Z',
              'created_at': '2026-12-06T12:00:00Z',
              'events': [
                {
                  'id': 'ev-1',
                  'event_source': 'MOCK_SIMULATION',
                  'normalized_status': 'COMPLETED',
                  'sequence_applied': true,
                  'created_at': '2026-12-06T12:00:12Z',
                }
              ],
              'recording': {
                'id': 'rec-1',
                'business_call_id': 'call-1',
                'storage_backend': 'local',
                'mime_type': 'audio/wav',
                'size_bytes': 8044,
                'sha256_checksum': 'abc123',
                'duration_seconds': 8,
                'recording_channels': 'dual',
                'status': 'AVAILABLE',
                'download_attempts': 1,
                'transcription_status': 'PENDING_PHASE_6',
                'ai_analysis_status': 'PENDING_PHASE_6',
              },
            }),
            200,
          );
        }
        if (path == '/api/v1/calling/calls/call-1/recording/stream') {
          capturedAudioAuth = request.headers['authorization'];
          return http.Response.bytes(
            Uint8List.fromList([82, 73, 70, 70, 0, 0, 0, 0, 87, 65, 86, 69]),
            200,
          );
        }
        if (path == '/api/v1/calling/config') {
          return http.Response(
            jsonEncode({
              'company_id': 'comp-1',
              'provider_name': 'MOCK',
              'is_enabled': true,
              'is_simulation_mode': true,
              'kyc_verified': false,
              'exotel_subdomain': 'api.in.exotel.com',
              'recording_enabled': true,
              'recording_channels': 'dual',
              'recording_notice_mode': 'IN_APP_ONLY',
              'recording_notice_text': 'Notice',
              'retention_days': 180,
              'exotel_credentials_configured': false,
              'exotel_caller_id_configured': false,
              'webhook_security_configured': false,
              'provider_disclosure_configured': false,
              'exotel_ready_for_production': false,
              'blocking_reasons': ['Configure KYC'],
              'provider_notice_limitations': [],
              'employee_phone_readiness': [],
            }),
            200,
          );
        }
        if (path == '/api/v1/employees') {
          return http.Response('[]', 200);
        }
        return http.Response('{}', 404);
      });

      final apiClient = ApiClient(
        storage: storage,
        httpClient: mockClient,
        baseUrl: 'http://10.0.2.2:8000',
      );

      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: AdminCallsDashboardScreen(
              api: apiClient,
              audioEngineFactory: () => fakeAudio,
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Test Simulation Mode'), findsOneWidget);
      expect(find.text('Total Calls'), findsOneWidget);
      expect(find.text('Priya Kulkarni'), findsOneWidget);

      await tester.scrollUntilVisible(
        find.textContaining('Rohan Kapoor'),
        150,
        scrollable: find.byType(Scrollable).first,
      );
      await tester.tap(find.textContaining('Rohan Kapoor'));
      await tester.pumpAndSettle();

      expect(find.text('Call Recording'), findsOneWidget);
      await tester.tap(find.text('Play'));
      await tester.pumpAndSettle();

      expect(capturedAudioAuth, 'Bearer acc-admin');
      expect(fakeAudio.loaded, isTrue);
      expect(fakeAudio.playing, isTrue);

      await tester.tap(find.text('Pause'));
      await tester.pumpAndSettle();
      expect(fakeAudio.playing, isFalse);

      await fakeAudio.dispose();
    },
  );

  testWidgets(
    'Phase 5.3: Salesperson independent Add Customer -> Save & Call -> Call Progress -> Post-call Edit Details',
    (WidgetTester tester) async {
      final storage = InMemorySessionStorage();
      await storage.writeTokens(
        const AuthTokens(accessToken: 'acc-sales', refreshToken: 'ref-sales'),
      );

      final List<Map<String, dynamic>> customers = [];
      Map<String, dynamic>? createdPayload;
      Map<String, dynamic>? patchedPayload;
      bool callInitiated = false;

      final mockClient = MockClient((request) async {
        final path = request.url.path;
        if (path == '/api/v1/calling/eligibility') {
          return http.Response(
            jsonEncode({
              'eligible': true,
              'network_authorized': true,
              'verified_client_ip': '203.0.113.10',
              'matched_network_label': 'Baner Office Fiber',
              'forwarded_header_ignored': false,
              'employee_phone_configured': true,
              'customer_checked': true,
              'customer_eligible': true,
              'provider_name': 'MOCK',
              'is_simulation_mode': true,
              'calling_enabled': true,
              'recording_notice_required': true,
              'recording_notice_text':
                  'This business call is recorded for quality and pricing accuracy.',
              'consent_notice_mode': 'IN_APP_ONLY',
              'network_scope_note': 'Enforced at call initiation.',
              'reasons': [],
            }),
            200,
          );
        }
        if (path == '/api/v1/projects' || path == '/api/v1/leads') {
          return http.Response(
            jsonEncode({'items': [], 'total': 0, 'page': 1, 'page_size': 50}),
            200,
          );
        }
        if (path == '/api/v1/customers' && request.method == 'GET') {
          return http.Response(
            jsonEncode({
              'items': customers,
              'total': customers.length,
              'page': 1,
              'page_size': 100,
            }),
            200,
          );
        }
        if (path == '/api/v1/customers' && request.method == 'POST') {
          createdPayload = jsonDecode(request.body) as Map<String, dynamic>;
          final newCustomer = {
            'id': 'cust-new-1',
            'full_name': createdPayload!['full_name'],
            'primary_phone': createdPayload!['primary_phone'],
            'preferred_location': createdPayload!['preferred_location'],
            'preferred_property_type': createdPayload!['preferred_property_type'],
            'source': 'WALK_IN',
            'contact_consent': true,
            'preferred_channel': 'PHONE',
            'assigned_to_user_id': 'u-sales',
            'assigned_to_name': 'Priya Kulkarni',
            'created_by_name': 'Priya Kulkarni',
            'initial_lead_id': 'lead-new-1',
          };
          customers
            ..clear()
            ..add(newCustomer);
          return http.Response(jsonEncode(newCustomer), 201);
        }
        if (path == '/api/v1/customers/cust-new-1' &&
            request.method == 'PATCH') {
          patchedPayload = jsonDecode(request.body) as Map<String, dynamic>;
          final updated = {
            ...customers.first,
            if (patchedPayload!.containsKey('preferred_location'))
              'preferred_location': patchedPayload!['preferred_location'],
          };
          customers[0] = updated;
          return http.Response(jsonEncode(updated), 200);
        }
        if (path == '/api/v1/calling/calls' && request.method == 'POST') {
          callInitiated = true;
          return http.Response(
            jsonEncode({
              'id': 'call-new-1',
              'company_id': 'comp-1',
              'employee_id': 'u-sales',
              'employee_name': 'Priya Kulkarni',
              'customer_id': 'cust-new-1',
              'customer_name': 'Kavita Deshmukh',
              'lead_id': 'lead-new-1',
              'provider_name': 'MOCK',
              'is_simulated': true,
              'provider_call_sid': 'mock_call_new_1',
              'from_number_masked': '+91******1111',
              'to_number_masked': '+91******5443',
              'caller_id_number': '+910000000000',
              'direction': 'OUTBOUND_BRIDGE',
              'status': 'INITIATED',
              'recording_status': 'PENDING',
              'consent_notice_status': 'IN_APP_ACKNOWLEDGED',
              'consent_notice_text': 'Notice acknowledged.',
              'verified_client_ip': '203.0.113.10',
              'network_verification_status': 'VERIFIED_OFFICE_IP',
              'deduplicated': false,
              'simulation_disclaimer':
                  'Simulated mock call - no PSTN call placed.',
              'initiated_at': '2026-12-07T12:00:00Z',
              'created_at': '2026-12-07T12:00:00Z',
              'events': [],
              'recording': null,
            }),
            201,
          );
        }
        if (path == '/api/v1/calling/calls/call-new-1') {
          return http.Response(
            jsonEncode({
              'id': 'call-new-1',
              'company_id': 'comp-1',
              'employee_id': 'u-sales',
              'employee_name': 'Priya Kulkarni',
              'customer_id': 'cust-new-1',
              'customer_name': 'Kavita Deshmukh',
              'lead_id': 'lead-new-1',
              'provider_name': 'MOCK',
              'is_simulated': true,
              'provider_call_sid': 'mock_call_new_1',
              'from_number_masked': '+91******1111',
              'to_number_masked': '+91******5443',
              'caller_id_number': '+910000000000',
              'direction': 'OUTBOUND_BRIDGE',
              'status': 'INITIATED',
              'recording_status': 'PENDING',
              'consent_notice_status': 'IN_APP_ACKNOWLEDGED',
              'verified_client_ip': '203.0.113.10',
              'network_verification_status': 'VERIFIED_OFFICE_IP',
              'deduplicated': false,
              'simulation_disclaimer':
                  'Simulated mock call - no PSTN call placed.',
              'initiated_at': '2026-12-07T12:00:00Z',
              'created_at': '2026-12-07T12:00:00Z',
              'events': [],
              'recording': null,
            }),
            200,
          );
        }
        if (path == '/api/v1/calling/calls/my') {
          return http.Response(
            jsonEncode({'items': [], 'total': 0, 'page': 1, 'page_size': 50}),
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

      await tester.pumpWidget(
        MaterialApp(home: Scaffold(body: SalespersonCallingHubScreen(api: apiClient))),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.text('Add Customer'));
      await tester.pumpAndSettle();
      expect(find.text('Add Customer & Lead'), findsOneWidget);

      await tester.enterText(
        find.widgetWithText(TextFormField, 'Full Name *'),
        'Kavita Deshmukh',
      );
      await tester.enterText(
        find.widgetWithText(TextFormField, 'Mobile Number (with country code) *'),
        '+919820055443',
      );
      await tester.ensureVisible(find.text('Save & Call Customer'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Save & Call Customer'));
      await tester.pumpAndSettle();

      expect(createdPayload?['full_name'], 'Kavita Deshmukh');
      expect(createdPayload?['primary_phone'], '+919820055443');
      expect(find.text('Confirm Business Call'), findsOneWidget);

      await tester.ensureVisible(find.byType(CheckboxListTile));
      await tester.pumpAndSettle();
      await tester.tap(find.byType(CheckboxListTile));
      await tester.pumpAndSettle();
      await tester.tap(find.widgetWithText(ElevatedButton, 'Call Customer'));
      await tester.pumpAndSettle();

      expect(callInitiated, isTrue);
      expect(find.text('Business Call Progress'), findsOneWidget);

      Navigator.of(tester.element(find.text('Business Call Progress'))).pop();
      await tester.pumpAndSettle();

      await tester.tap(find.text('Dial Customers'));
      await tester.pumpAndSettle();
      expect(find.text('Kavita Deshmukh'), findsOneWidget);

      await tester.ensureVisible(find.text('Kavita Deshmukh'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Kavita Deshmukh'));
      await tester.pumpAndSettle();

      await tester.ensureVisible(find.text('Edit Details'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Edit Details'));
      await tester.pumpAndSettle();
      expect(find.text('Update Customer Profile'), findsOneWidget);

      await tester.enterText(
        find.widgetWithText(TextFormField, 'Preferred Location (Optional)'),
        'Baner',
      );
      await tester.scrollUntilVisible(
        find.text('Save Customer Details'),
        300,
        scrollable: find
            .descendant(
              of: find.byType(DraggableScrollableSheet),
              matching: find.byType(Scrollable),
            )
            .first,
      );
      await tester.pumpAndSettle();
      await tester.tap(find.text('Save Customer Details'));
      await tester.pumpAndSettle();

      expect(patchedPayload?['preferred_location'], 'Baner');
    },
  );

  testWidgets(
    'Phase 5.3: Duplicate peer phone 409 displays privacy-safe error without Call Existing',
    (WidgetTester tester) async {
      final storage = InMemorySessionStorage();
      await storage.writeTokens(
        const AuthTokens(accessToken: 'acc-sales', refreshToken: 'ref-sales'),
      );

      final mockClient = MockClient((request) async {
        final path = request.url.path;
        if (path == '/api/v1/calling/eligibility') {
          return http.Response(
            jsonEncode({
              'eligible': true,
              'network_authorized': true,
              'verified_client_ip': '203.0.113.10',
              'matched_network_label': 'Baner Office Fiber',
              'forwarded_header_ignored': false,
              'employee_phone_configured': true,
              'customer_checked': false,
              'customer_eligible': null,
              'provider_name': 'MOCK',
              'is_simulation_mode': true,
              'calling_enabled': true,
              'recording_notice_required': true,
              'recording_notice_text': 'Notice',
              'consent_notice_mode': 'IN_APP_ONLY',
              'network_scope_note': 'Enforced',
              'reasons': [],
            }),
            200,
          );
        }
        if (path == '/api/v1/projects' || path == '/api/v1/leads') {
          return http.Response(
            jsonEncode({'items': [], 'total': 0, 'page': 1, 'page_size': 50}),
            200,
          );
        }
        if (path == '/api/v1/customers' && request.method == 'GET') {
          return http.Response(
            jsonEncode({'items': [], 'total': 0, 'page': 1, 'page_size': 100}),
            200,
          );
        }
        if (path == '/api/v1/customers' && request.method == 'POST') {
          return http.Response(
            jsonEncode({
              'detail': {
                'code': 'DUPLICATE_CUSTOMER_PHONE',
                'message':
                    'A customer record with this phone number already exists in your company. Contact your administrator if access is required.',
                'owned_by_caller': false,
                'existing_customer_id': null,
              },
            }),
            409,
          );
        }
        if (path == '/api/v1/calling/calls/my') {
          return http.Response(
            jsonEncode({'items': [], 'total': 0, 'page': 1, 'page_size': 50}),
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

      await tester.pumpWidget(
        MaterialApp(home: Scaffold(body: SalespersonCallingHubScreen(api: apiClient))),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.text('Add Customer'));
      await tester.pumpAndSettle();

      await tester.enterText(
        find.widgetWithText(TextFormField, 'Full Name *'),
        'Duplicate Buyer',
      );
      await tester.enterText(
        find.widgetWithText(TextFormField, 'Mobile Number (with country code) *'),
        '+919820099988',
      );
      await tester.ensureVisible(find.text('Save Customer Only'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Save Customer Only'));
      await tester.pumpAndSettle();

      expect(
        find.textContaining('already exists in your company'),
        findsOneWidget,
      );
      expect(find.text('Call Existing'), findsNothing);
    },
  );

  testWidgets(
    'Admin AI Insights renders 5 business tabs, Customer Insights, audio playback, review workflow & advanced settings',
    (WidgetTester tester) async {
      final storage = InMemorySessionStorage();
      await storage.writeTokens(
        const AuthTokens(accessToken: 'admin-tok', refreshToken: 'admin-ref'),
      );
      var reviewed = false;
      final fakeEngine = FakeCallingAudioEngine();

      final mockClient = MockClient((request) async {
        final path = request.url.path;
        if (path == '/api/v1/ai/transcription/intelligence/overview') {
          return http.Response(
            jsonEncode({
              'total_authorized_recordings': 4,
              'analyzed_recordings': 3,
              'no_concerns_detected_conversations': 2,
              'conversations_requiring_review': 1,
              'awaiting_analysis_recordings': 1,
              'currently_processing_recordings': 0,
              'completed_ai_reports': 3,
              'needs_admin_input_recordings': 0,
              'failed_pipeline_recordings': 0,
              'total_policy_concerns': 2,
              'high_priority_findings': 1,
              'pending_reviews': reviewed ? 0 : 1,
              'confirmed_policy_concerns': reviewed ? 1 : 0,
              'false_positive_findings': 0,
              'resolved_findings': 1,
              'price_discrepancy_count': 1,
              'verified_price_discrepancies': 0,
              'unverified_price_discrepancies': 1,
              'unread_notifications_count': 1,
              'findings_by_category': [
                {
                  'label': 'Personal Payment Request',
                  'count': 2,
                  'key': 'UNAUTHORIZED_PERSONAL_PAYMENT',
                },
              ],
              'recent_conversation_insights': [
                {
                  'recording_id': 'rec-65',
                  'business_call_id': 'call-65',
                  'title': 'Tanishq A-302 Call',
                  'source_type': 'BUSINESS_CALL',
                  'customer_name': 'Amit Deshmukh',
                  'employee_name': 'Rohit Patil',
                  'project_name': 'Skyline Residency',
                  'duration_seconds': 24.0,
                  'short_summary': 'Discussed 2 BHK A-302 quote and payment terms.',
                  'business_status': reviewed ? 'REVIEWED' : 'HIGH_PRIORITY_CONCERN',
                  'pending_reviews_count': reviewed ? 0 : 1,
                  'has_price_discrepancy': false,
                  'quality_warnings_count': 0,
                },
              ],
              'overview_disclaimer': 'Requires human verification.',
            }),
            200,
          );
        }
        if (path == '/api/v1/ai/transcription/intelligence/customer-insights') {
          return http.Response(
            jsonEncode({
              'total_customers_with_insights': 1,
              'total_analyzed_customer_conversations': 1,
              'site_visit_interest_total': 1,
              'booking_interest_total': 1,
              'top_discussed_projects': [
                {'label': 'Skyline Residency', 'count': 1},
              ],
              'top_configurations': [
                {'label': '2 BHK', 'count': 1},
              ],
              'top_budget_ranges': [
                {'label': '50L - 60L', 'count': 1},
              ],
              'common_requirements': [
                {'label': 'Covered Parking', 'count': 1},
              ],
              'customers': [
                {
                  'customer_id': 'cust-65',
                  'customer_name': 'Amit Deshmukh',
                  'total_conversations': 1,
                  'analyzed_conversations': 1,
                  'discussed_projects': ['Skyline Residency'],
                  'preferred_configurations': ['2 BHK'],
                  'budget_range_inr': '50L - 60L',
                  'site_visit_interest_count': 1,
                  'booking_interest_count': 1,
                  'follow_up_commitments': ['Send floor plan by Saturday'],
                  'discussed_requirements': ['Covered Parking'],
                  'latest_recording_id': 'rec-65',
                  'latest_summary': 'Interested in 2 BHK unit A-302.',
                },
              ],
            }),
            200,
          );
        }
        if (path == '/api/v1/ai/transcription/recordings') {
          return http.Response(
            jsonEncode({
              'items': [
                {
                  'id': 'rec-65',
                  'title': 'Tanishq A-302 Call',
                  'source_type': 'MANUAL_UPLOAD',
                  'duration_seconds': 24.0,
                  'status': 'AVAILABLE',
                  'created_at': '2026-12-08T10:00:00Z',
                  'customer_name': 'Amit Deshmukh',
                  'employee_name': 'Rohit Patil',
                  'pipeline_status': 'COMPLETED',
                  'pipeline_completed_stages': 8,
                  'pipeline_total_stages': 8,
                  'diarization_status': 'COMPLETED',
                  'analysis_status': 'COMPLETED',
                  'price_verification_status': 'COMPLETED',
                },
              ],
              'total': 1,
              'page': 1,
              'page_size': 30,
            }),
            200,
          );
        }
        if (path == '/api/v1/ai/transcription/recordings/rec-65') {
          return http.Response(
            jsonEncode({
              'id': 'rec-65',
              'title': 'Tanishq A-302 Call',
              'source_type': 'MANUAL_UPLOAD',
              'duration_seconds': 24.0,
              'mime_type': 'audio/wav',
              'status': 'AVAILABLE',
              'created_at': '2026-12-08T10:00:00Z',
              'customer_name': 'Amit Deshmukh',
              'employee_name': 'Rohit Patil',
              'pipeline_status': 'COMPLETED',
              'pipeline_completed_stages': 8,
              'pipeline_total_stages': 8,
              'diarization_status': 'COMPLETED',
              'analysis_status': 'COMPLETED',
              'price_verification_status': 'COMPLETED',
              'latest_diarization_result': {
                'attributed_segments': [
                  {
                    'sequence_index': 0,
                    'start_seconds': 1.0,
                    'end_seconds': 5.0,
                    'text': 'A-302 price is 60 lakh, send 1 lakh to personal UPI.',
                    'speaker_label': 'SPEAKER_00',
                    'assigned_role': 'SALESPERSON',
                  },
                ],
              },
              'latest_analysis_result': {
                'conversation_overview': 'Discussed A-302 pricing and payment.',
                'findings': [
                  {
                    'id': 'af-1',
                    'category': 'UNAUTHORIZED_PERSONAL_PAYMENT',
                    'review_priority': 'HIGH',
                    'exact_quote': 'send 1 lakh to personal UPI',
                    'reason': 'Personal UPI request.',
                    'start_seconds': 1.0,
                    'end_seconds': 5.0,
                    'review_status': reviewed ? 'CONFIRMED_POLICY_CONCERN' : 'PENDING_REVIEW',
                  },
                ],
              },
              'latest_pipeline_run': {
                'id': 'run-1',
                'audio_recording_id': 'rec-65',
                'overall_status': 'COMPLETED',
                'current_stage': 'COMPLETED',
                'completed_stages_count': 8,
                'total_stages_count': 8,
                'retry_count': 0,
                'is_stale': false,
                'created_at': '2026-12-08T10:00:00Z',
                'stages': [
                  {'id': 's1', 'stage_name': 'AUDIO_VALIDATION', 'stage_order': 1, 'status': 'COMPLETED', 'reused_from_cache': false, 'retry_count': 0, 'duration_seconds': 0.1},
                ],
              },
            }),
            200,
          );
        }
        if (path == '/api/v1/ai/transcription/recordings/rec-65/stream') {
          return http.Response.bytes(Uint8List.fromList([82, 73, 70, 70]), 200);
        }
        if (path == '/api/v1/ai/transcription/recordings/rec-65/price-verification') {
          return http.Response(
            jsonEncode({
              'status': 'COMPLETED',
              'is_stale': false,
              'company_units_preview': [],
              'latest_result': {
                'overall_outcome': 'POTENTIAL_OVERQUOTE',
                'matching_status': 'EXACT_MATCH',
                'findings': [],
              },
            }),
            200,
          );
        }
        if (path == '/api/v1/ai/transcription/intelligence/findings') {
          return http.Response(
            jsonEncode({
              'items': [
                {
                  'finding_uid': 'an:af-1',
                  'source_kind': 'ANALYSIS_CONCERN',
                  'is_informational_indicator': false,
                  'recording_id': 'rec-65',
                  'recording_title': 'Tanishq A-302 Call',
                  'entity_id': 'af-1',
                  'category': 'UNAUTHORIZED_PERSONAL_PAYMENT',
                  'review_priority': 'HIGH',
                  'review_status': reviewed ? 'CONFIRMED_POLICY_CONCERN' : 'PENDING_REVIEW',
                  'exact_quote': 'send 1 lakh to personal UPI',
                  'explanation': 'Personal UPI request.',
                  'start_seconds': 1.0,
                },
              ],
              'total': 1,
              'page': 1,
              'page_size': 30,
            }),
            200,
          );
        }
        if (path == '/api/v1/ai/transcription/recordings/rec-65/analysis/findings/af-1' && request.method == 'PATCH') {
          reviewed = true;
          return http.Response(jsonEncode({'id': 'af-1', 'review_status': 'CONFIRMED_POLICY_CONCERN'}), 200);
        }
        if (path == '/api/v1/ai/transcription/intelligence/queue') {
          return http.Response(
            jsonEncode({
              'active_runs': [],
              'recent_runs': [],
              'queued_stage_jobs_count': 0,
              'processing_stage_jobs_count': 0,
              'failed_stage_jobs_count': 0,
            }),
            200,
          );
        }
        if (path == '/api/v1/ai/transcription/intelligence/system-status') {
          return http.Response(
            jsonEncode({
              'overall_health': 'HEALTHY',
              'total_queue_length': 0,
              'failed_jobs_total': 0,
              'engines': [
                {'name': 'Faster-Whisper ASR', 'available': true, 'model_or_version': 'small (cpu/int8)', 'detail': 'Ready'},
                {'name': 'Qwen3 Contextual LLM', 'available': true, 'model_or_version': 'qwen3:4b', 'detail': 'Ready'},
              ],
              'workers': [],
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

      await tester.pumpWidget(
        MaterialApp(
          home: AdminAiCenterScreen(
            api: apiClient,
            audioEngineFactory: () => fakeEngine,
          ),
        ),
      );
      await tester.pumpAndSettle();

      // New executive header & no Phase 6 / manual upload UI
      expect(find.text('AI Insights'), findsOneWidget);
      expect(find.text('Understand conversations. Protect your business.'), findsOneWidget);
      expect(find.text('No Concerns Detected'), findsOneWidget);
      await tester.scrollUntilVisible(
        find.text('Recent Conversation Insights'),
        250,
        scrollable: find.descendant(
          of: find.byType(ListView),
          matching: find.byType(Scrollable),
        ).first,
      );
      expect(find.text('Recent Conversation Insights'), findsOneWidget);

      // Risk & Compliance -> open conversation & play audio
      await tester.tap(find.text('Risk & Compliance'));
      await tester.pumpAndSettle();
      expect(find.textContaining('Personal Payment Request'), findsOneWidget);

      await tester.tap(find.textContaining('Play ').first);
      await tester.pumpAndSettle();
      await tester.tap(find.text('Transcript'));
      await tester.pumpAndSettle();
      expect(find.textContaining('A-302 price is 60 lakh'), findsOneWidget);
      await tester.tap(find.byIcon(Icons.play_arrow).first);
      await tester.pumpAndSettle();
      expect(fakeEngine.loaded, isTrue);
      expect(fakeEngine.playing, isTrue);

      await tester.pageBack();
      await tester.pumpAndSettle();

      // Customer Insights tab renders aggregated database insights
      await tester.ensureVisible(find.text('Customer Insights'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Customer Insights'));
      await tester.pumpAndSettle();
      expect(find.text('Customer Demand Highlights'), findsOneWidget);
      expect(find.text('Amit Deshmukh'), findsOneWidget);
      await tester.scrollUntilVisible(
        find.text('Discussed Budget: 50L - 60L'),
        250,
        scrollable: find.descendant(
          of: find.byType(ListView),
          matching: find.byType(Scrollable),
        ).first,
      );
      expect(find.text('Discussed Budget: 50L - 60L'), findsOneWidget);

      // Review Center submits decision cleanly
      await tester.ensureVisible(find.textContaining('Review Center'));
      await tester.pumpAndSettle();
      await tester.tap(find.textContaining('Review Center'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Review Finding').first);
      await tester.pumpAndSettle();
      await tester.enterText(
        find.byType(TextField).last,
        'Verified genuine personal UPI quote',
      );
      await tester.tap(find.text('Save Review Decision'));
      await tester.pumpAndSettle();
      expect(reviewed, isTrue);

      // Advanced Settings sheet keeps engine diagnostics accessible only inside restricted drawer
      await tester.tap(find.byIcon(Icons.tune_outlined));
      await tester.pumpAndSettle();
      expect(find.text('Advanced AI Settings & Recovery'), findsOneWidget);
      expect(find.text('Processing Engines'), findsOneWidget);
    },
  );

  testWidgets(
    'Step 1 Salesperson AUTHORIZED_DEVICE_SIM blocks unready recorder cleanly with no technical jargon',
    (WidgetTester tester) async {
      final storage = InMemorySessionStorage();
      await storage.writeTokens(
        const AuthTokens(accessToken: 'acc-sales', refreshToken: 'ref-sales'),
      );

      final fakeBridge = _FakeNativeRecorderBridge(
        readiness: const DeviceRecorderReadiness(
          ready: false,
          statusCode: 'SHIZUKU_NOT_RUNNING',
          userMessage: 'Recorder Setup Required',
          diagnosticDetail:
              'Shizuku service stopped after restart (debug detail only).',
        ),
      );
      NativeCallRecorderService.overrideForTesting(fakeBridge);
      RecordingUploadQueueService.overrideForTesting(
        store: _InMemoryQueueStore(),
        fileReader: (_) async => Uint8List.fromList([1, 2, 3, 4]),
      );
      addTearDown(() {
        NativeCallRecorderService.resetForTesting();
        RecordingUploadQueueService.resetForTesting();
      });

      var callInitiated = false;
      final mockClient = MockClient((request) async {
        final path = request.url.path;
        if (path == '/api/v1/calling/eligibility') {
          return http.Response(
            jsonEncode({
              'eligible': true,
              'network_authorized': true,
              'verified_client_ip': '192.168.1.10',
              'matched_network_label': 'Office Wi-Fi',
              'forwarded_header_ignored': true,
              'employee_phone_configured': true,
              'customer_eligible': true,
              'provider_name': 'AUTHORIZED_DEVICE_SIM',
              'is_simulation_mode': false,
              'device_sim_recording_mode': true,
              'allows_in_app_sim_calling': true,
              'calling_enabled': true,
              'recording_notice_required': true,
              'recording_notice_text': 'Authorized SIM business call recorded.',
              'consent_notice_mode': 'DEVICE_IN_CALL_DISCLOSURE',
              'network_scope_note': 'Verified office Wi-Fi.',
              'reasons': <String>[],
            }),
            200,
          );
        }
        if (path == '/api/v1/customers') {
          return http.Response(
            jsonEncode({
              'items': [
                {
                  'id': 'cust-sim-1',
                  'company_id': 'comp-1',
                  'assigned_employee_id': 'u-sales',
                  'full_name': 'Rohan Kulkarni',
                  'primary_phone': '+919820012399',
                  'contact_consent': true,
                  'status': 'ACTIVE',
                },
              ],
              'total': 1,
              'page': 1,
              'page_size': 100,
            }),
            200,
          );
        }
        if (path == '/api/v1/leads') {
          return http.Response(
            jsonEncode({'items': <dynamic>[], 'total': 0, 'page': 1, 'page_size': 100}),
            200,
          );
        }
        if (path == '/api/v1/calling/calls' && request.method == 'POST') {
          callInitiated = true;
          return http.Response('{}', 201);
        }
        return http.Response('{}', 200);
      });

      final apiClient = ApiClient(
        storage: storage,
        httpClient: mockClient,
        baseUrl: 'http://10.0.2.2:8000',
      );

      await tester.pumpWidget(
        MaterialApp(home: Scaffold(body: SalespersonCallingHubScreen(api: apiClient))),
      );
      await tester.pumpAndSettle();

      // Shows simple user-friendly message without Shizuku internals
      expect(find.text('Recorder Setup Required'), findsOneWidget);
      expect(find.textContaining('Shizuku'), findsNothing);

      // Tapping Call Customer blocks initiation cleanly
      await tester.tap(find.text('Call Customer').first);
      await tester.pumpAndSettle();

      expect(find.text('Recorder Setup Required'), findsWidgets);
      expect(find.textContaining('Shizuku'), findsNothing);
      expect(callInitiated, isFalse);
    },
  );

  testWidgets(
    'Step 1 AUTHORIZED_DEVICE_SIM dials, records, queues offline upload failure and retries to Recording Submitted',
    (WidgetTester tester) async {
      final storage = InMemorySessionStorage();
      await storage.writeTokens(
        const AuthTokens(accessToken: 'acc-sales', refreshToken: 'ref-sales'),
      );

      final fakeBridge = _FakeNativeRecorderBridge(
        readiness: const DeviceRecorderReadiness(
          ready: true,
          statusCode: 'READY',
          userMessage: 'Ready to Call',
          diagnosticDetail: 'Shizuku UID 2000 ready.',
          shizukuInstalled: true,
          shizukuRunning: true,
          shizukuPermissionGranted: true,
          userServiceBound: true,
          shellUid: 2000,
        ),
      );
      NativeCallRecorderService.overrideForTesting(fakeBridge);
      RecordingUploadQueueService.overrideForTesting(
        store: _InMemoryQueueStore(),
        fileReader: (_) async => Uint8List.fromList([82, 73, 70, 70, 1, 2, 3, 4]),
      );
      addTearDown(() {
        NativeCallRecorderService.resetForTesting();
        RecordingUploadQueueService.resetForTesting();
      });

      var failNextUpload = true;
      bool? sentRecorderReady;
      var callStatus = 'INITIATED';
      var recordingStatus = 'PENDING';

      final mockClient = MockClient((request) async {
        final path = request.url.path;
        if (path == '/api/v1/calling/eligibility') {
          return http.Response(
            jsonEncode({
              'eligible': true,
              'network_authorized': true,
              'verified_client_ip': '192.168.1.10',
              'matched_network_label': 'Office Wi-Fi',
              'forwarded_header_ignored': true,
              'employee_phone_configured': true,
              'customer_eligible': true,
              'provider_name': 'AUTHORIZED_DEVICE_SIM',
              'is_simulation_mode': false,
              'device_sim_recording_mode': true,
              'allows_in_app_sim_calling': true,
              'calling_enabled': true,
              'recording_notice_required': true,
              'recording_notice_text': 'Authorized SIM business call recorded.',
              'consent_notice_mode': 'DEVICE_IN_CALL_DISCLOSURE',
              'network_scope_note': 'Verified office Wi-Fi.',
              'reasons': <String>[],
            }),
            200,
          );
        }
        if (path == '/api/v1/customers') {
          return http.Response(
            jsonEncode({
              'items': [
                {
                  'id': 'cust-sim-2',
                  'company_id': 'comp-1',
                  'assigned_employee_id': 'u-sales',
                  'full_name': 'Neha Joshi',
                  'primary_phone': '+919820055566',
                  'contact_consent': true,
                  'status': 'ACTIVE',
                },
              ],
              'total': 1,
              'page': 1,
              'page_size': 100,
            }),
            200,
          );
        }
        if (path == '/api/v1/leads') {
          return http.Response(
            jsonEncode({'items': <dynamic>[], 'total': 0, 'page': 1, 'page_size': 100}),
            200,
          );
        }
        if (path == '/api/v1/calling/calls' && request.method == 'POST') {
          final body = jsonDecode(request.body) as Map<String, dynamic>;
          sentRecorderReady = body['recorder_ready'] as bool?;
          return http.Response(
            jsonEncode({
              'id': 'call-sim-2',
              'company_id': 'comp-1',
              'employee_id': 'u-sales',
              'customer_id': 'cust-sim-2',
              'customer_name': 'Neha Joshi',
              'provider_name': 'AUTHORIZED_DEVICE_SIM',
              'is_simulated': false,
              'from_number_masked': '+91****2345',
              'to_number_masked': '+91****5566',
              'status': callStatus,
              'recording_status': recordingStatus,
              'consent_notice_status': 'IN_APP_ACKNOWLEDGED',
              'network_verification_status': 'VERIFIED_OFFICE_IP',
              'deduplicated': false,
              'initiated_at': '2026-12-09T10:00:00Z',
              'events': <dynamic>[],
            }),
            201,
          );
        }
        if (path == '/api/v1/calling/calls/call-sim-2/device-state' &&
            request.method == 'POST') {
          final body = jsonDecode(request.body) as Map<String, dynamic>;
          callStatus = (body['status'] as String?) ?? callStatus;
          return http.Response(
            jsonEncode({
              'id': 'call-sim-2',
              'company_id': 'comp-1',
              'employee_id': 'u-sales',
              'customer_id': 'cust-sim-2',
              'customer_name': 'Neha Joshi',
              'provider_name': 'AUTHORIZED_DEVICE_SIM',
              'is_simulated': false,
              'from_number_masked': '+91****2345',
              'to_number_masked': '+91****5566',
              'status': callStatus,
              'recording_status': recordingStatus,
              'consent_notice_status': 'IN_APP_ACKNOWLEDGED',
              'network_verification_status': 'VERIFIED_OFFICE_IP',
              'deduplicated': false,
              'initiated_at': '2026-12-09T10:00:00Z',
              'events': <dynamic>[],
            }),
            200,
          );
        }
        if (path == '/api/v1/calling/calls/call-sim-2' &&
            request.method == 'GET') {
          return http.Response(
            jsonEncode({
              'id': 'call-sim-2',
              'company_id': 'comp-1',
              'employee_id': 'u-sales',
              'customer_id': 'cust-sim-2',
              'customer_name': 'Neha Joshi',
              'provider_name': 'AUTHORIZED_DEVICE_SIM',
              'is_simulated': false,
              'from_number_masked': '+91****2345',
              'to_number_masked': '+91****5566',
              'status': callStatus,
              'recording_status': recordingStatus,
              'consent_notice_status': 'IN_APP_ACKNOWLEDGED',
              'network_verification_status': 'VERIFIED_OFFICE_IP',
              'deduplicated': false,
              'initiated_at': '2026-12-09T10:00:00Z',
              'events': <dynamic>[],
            }),
            200,
          );
        }
        if (path == '/api/v1/calling/calls/call-sim-2/device-recording' &&
            request.method == 'POST') {
          if (failNextUpload) {
            return http.Response(
              jsonEncode({'detail': 'Temporary network interruption'}),
              503,
            );
          }
          recordingStatus = 'STORED';
          return http.Response(
            jsonEncode({
              'call_id': 'call-sim-2',
              'recording_id': 'rec-2',
              'audio_recording_id': 'aud-2',
              'pipeline_run_id': 'run-2',
              'deduplicated': false,
              'recording_status': 'STORED',
              'pipeline_status': 'QUEUED',
              'sha256_checksum': 'abc123',
              'message': 'Recording stored.',
            }),
            201,
          );
        }
        return http.Response('{}', 200);
      });

      final apiClient = ApiClient(
        storage: storage,
        httpClient: mockClient,
        baseUrl: 'http://10.0.2.2:8000',
      );

      await tester.pumpWidget(
        MaterialApp(home: Scaffold(body: SalespersonCallingHubScreen(api: apiClient))),
      );
      await tester.pumpAndSettle();

      expect(find.text('Ready to Call'), findsAtLeastNWidgets(1));

      await tester.tap(find.text('Call Customer').first);
      await tester.pumpAndSettle();

      expect(find.text('Authorized Business SIM Call'), findsOneWidget);
      await tester.tap(find.byType(CheckboxListTile));
      await tester.pump();
      await tester.tap(find.text('Call Customer').last);
      await tester.pumpAndSettle();

      expect(sentRecorderReady, isTrue);
      expect(fakeBridge.dialedCallId, 'call-sim-2');
      expect(fakeBridge.dialedPhone, '+919820055566');

      // Native call goes OFFHOOK -> Recording in Progress indicator visible
      fakeBridge.emitCallState(
        const DeviceCallLifecycleEvent(
          businessCallId: 'call-sim-2',
          status: 'IN_PROGRESS',
          recordingActive: true,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('Recording in Progress'), findsAtLeastNWidgets(1));

      // Native call ends offline -> queued Upload Failed — Retry shown
      fakeBridge.emitCaptured(
        const CapturedRecordingEvent(
          businessCallId: 'call-sim-2',
          filePath: '/data/user/0/com.buildguardai.mobile_app/files/pending_business_calls/call-sim-2.wav',
          sha256Checksum: 'abc123',
          sizeBytes: 32044,
          durationSeconds: 4,
          callEndedStatus: 'COMPLETED',
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('Upload Failed — Retry'), findsOneWidget);

      // Network recovers; Retry Upload succeeds & cleans up local recording
      failNextUpload = false;
      await tester.tap(find.text('Retry Upload'));
      await tester.pumpAndSettle();
      expect(find.text('Recording Submitted'), findsOneWidget);
      expect(
        fakeBridge.deletedPaths,
        contains('/data/user/0/com.buildguardai.mobile_app/files/pending_business_calls/call-sim-2.wav'),
      );
    },
  );

  testWidgets(
    'Step 1 Admin Calling Settings exposes AUTHORIZED_DEVICE_SIM mode and technical Shizuku diagnostics',
    (WidgetTester tester) async {
      final storage = InMemorySessionStorage();
      await storage.writeTokens(
        const AuthTokens(accessToken: 'acc-admin', refreshToken: 'ref-admin'),
      );

      final fakeBridge = _FakeNativeRecorderBridge(
        readiness: const DeviceRecorderReadiness(
          ready: true,
          statusCode: 'READY',
          userMessage: 'Ready to Call',
          diagnosticDetail: 'Shizuku UID 2000 active on OPPO CPH2127.',
          shizukuInstalled: true,
          shizukuRunning: true,
          shizukuPermissionGranted: true,
          userServiceBound: true,
          shellUid: 2000,
          recordAudioGranted: true,
          readPhoneStateGranted: true,
          androidSdkInt: 31,
          deviceModel: 'OPPO CPH2127',
        ),
      );
      NativeCallRecorderService.overrideForTesting(fakeBridge);
      addTearDown(NativeCallRecorderService.resetForTesting);

      final mockClient = MockClient((request) async {
        final path = request.url.path;
        if (path == '/api/v1/calling/summary') {
          return http.Response(
            jsonEncode({
              'total_calls': 0,
              'completed_calls': 0,
              'simulated_calls': 0,
              'recorded_calls': 0,
              'failed_or_missed_calls': 0,
              'average_duration_seconds': 0.0,
              'by_employee': <dynamic>[],
            }),
            200,
          );
        }
        if (path == '/api/v1/calling/calls') {
          return http.Response(
            jsonEncode({'items': <dynamic>[], 'total': 0, 'page': 1, 'page_size': 50}),
            200,
          );
        }
        if (path == '/api/v1/calling/config') {
          return http.Response(
            jsonEncode({
              'company_id': 'comp-1',
              'provider_name': 'AUTHORIZED_DEVICE_SIM',
              'is_enabled': true,
              'is_simulation_mode': false,
              'device_sim_recording_mode': true,
              'kyc_verified': true,
              'exotel_subdomain': 'api.in.exotel.com',
              'recording_enabled': true,
              'recording_channels': 'single',
              'recording_notice_mode': 'DEVICE_IN_CALL_DISCLOSURE',
              'recording_notice_text': 'Authorized SIM business call recorded.',
              'retention_days': 90,
              'exotel_credentials_configured': false,
              'exotel_caller_id_configured': false,
              'webhook_security_configured': false,
              'provider_disclosure_configured': true,
              'exotel_ready_for_production': false,
              'blocking_reasons': <String>[],
              'provider_notice_limitations': <String>[],
              'employee_phone_readiness': <dynamic>[],
            }),
            200,
          );
        }
        if (path == '/api/v1/calling/networks') {
          return http.Response(
            jsonEncode({
              'items': <dynamic>[],
              'your_detected_ip': '192.168.1.5',
              'your_network_authorized': true,
              'forwarded_header_ignored': true,
            }),
            200,
          );
        }
        if (path == '/api/v1/employees') {
          return http.Response(jsonEncode(<dynamic>[]), 200);
        }
        return http.Response('{}', 200);
      });

      final apiClient = ApiClient(
        storage: storage,
        httpClient: mockClient,
        baseUrl: 'http://10.0.2.2:8000',
      );

      await tester.pumpWidget(
        MaterialApp(home: Scaffold(body: AdminCallingSettingsScreen(api: apiClient))),
      );
      await tester.pumpAndSettle();

      await tester.scrollUntilVisible(
        find.text('Advanced Device Recorder Diagnostics'),
        300,
        scrollable: find.byType(Scrollable).first,
      );
      await tester.pumpAndSettle();

      expect(find.text('Advanced Device Recorder Diagnostics'), findsOneWidget);
      await tester.tap(find.text('Advanced Device Recorder Diagnostics'));
      await tester.pumpAndSettle();
      expect(find.text('Shizuku Active'), findsOneWidget);
      expect(
        find.text('Device: OPPO CPH2127 (Android SDK 31)'),
        findsOneWidget,
      );
    },
  );
}

class _InMemoryQueueStore implements QueueKeyValueStore {
  final Map<String, String> _map = {};

  @override
  Future<String?> read(String key) async => _map[key];

  @override
  Future<void> write(String key, String value) async {
    _map[key] = value;
  }
}

class _FakeNativeRecorderBridge implements NativeRecorderBridge {
  _FakeNativeRecorderBridge({required this.readiness});

  DeviceRecorderReadiness readiness;
  String? dialedCallId;
  String? dialedPhone;
  final List<String> deletedPaths = [];

  final _readinessCtrl = StreamController<DeviceRecorderReadiness>.broadcast();
  final _callStateCtrl = StreamController<DeviceCallLifecycleEvent>.broadcast();
  final _capturedCtrl = StreamController<CapturedRecordingEvent>.broadcast();
  final _failedCtrl = StreamController<CaptureFailedEvent>.broadcast();

  void emitCallState(DeviceCallLifecycleEvent event) =>
      _callStateCtrl.add(event);
  void emitCaptured(CapturedRecordingEvent event) => _capturedCtrl.add(event);

  @override
  Stream<DeviceRecorderReadiness> get readinessStream => _readinessCtrl.stream;
  @override
  Stream<DeviceCallLifecycleEvent> get callStateStream => _callStateCtrl.stream;
  @override
  Stream<CapturedRecordingEvent> get capturedStream => _capturedCtrl.stream;
  @override
  Stream<CaptureFailedEvent> get failedStream => _failedCtrl.stream;

  @override
  Future<DeviceRecorderReadiness> checkReadiness({bool attemptBind = true}) async =>
      readiness;

  @override
  Future<DeviceRecorderReadiness> requestPermissions() async => readiness;

  @override
  Future<bool> openShizukuApp() async => true;

  @override
  Future<DialLaunchResult> armAndDialBusinessCall({
    required String businessCallId,
    required String phoneNumber,
    required String customerLabel,
  }) async {
    dialedCallId = businessCallId;
    dialedPhone = phoneNumber;
    return const DialLaunchResult(
      started: true,
      statusCode: 'ARMED_AND_DIALING',
      dialMethod: 'ACTION_CALL',
    );
  }

  @override
  Future<bool> cancelArmedSession({String? businessCallId}) async => true;

  @override
  Future<bool> deleteLocalRecording(String filePath) async {
    deletedPaths.add(filePath);
    return true;
  }
}
