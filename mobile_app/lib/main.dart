import 'package:material_ui/material_ui.dart';

import 'core/storage/secure_session_storage.dart';
import 'core/theme/app_theme.dart';
import 'features/admin/presentation/admin_shell.dart';
import 'features/auth/auth_controller.dart';
import 'features/auth/presentation/login_screen.dart';
import 'features/auth/presentation/splash_screen.dart';
import 'features/salesperson/presentation/salesperson_shell.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  final authController = AuthController(storage: FlutterSecureSessionStorage());
  authController.restoreSession();
  runApp(BuildGuardApp(authController: authController));
}

/// Root widget for the BuildGuard AI mobile application.
class BuildGuardApp extends StatefulWidget {
  const BuildGuardApp({super.key, this.authController});

  final AuthController? authController;

  @override
  State<BuildGuardApp> createState() => _BuildGuardAppState();
}

class _BuildGuardAppState extends State<BuildGuardApp> {
  late final AuthController _authController;
  late final bool _ownsController;

  @override
  void initState() {
    super.initState();
    _ownsController = widget.authController == null;
    if (widget.authController != null) {
      _authController = widget.authController!;
    } else {
      _authController = AuthController(storage: FlutterSecureSessionStorage())
        ..restoreSession();
    }
  }

  @override
  void dispose() {
    if (_ownsController) {
      _authController.dispose();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'BuildGuard AI',
      debugShowCheckedModeBanner: false,
      theme: AppTheme.light(),
      home: AnimatedBuilder(
        animation: _authController,
        builder: (context, _) {
          final Widget child;
          switch (_authController.status) {
            case AuthStateStatus.initializing:
              child = const SplashScreen(key: ValueKey('splash'));
            case AuthStateStatus.unauthenticated:
              child = LoginScreen(
                key: const ValueKey('login'),
                authController: _authController,
              );
            case AuthStateStatus.authenticated:
              final user = _authController.user;
              if (user == null) {
                child = LoginScreen(
                  key: const ValueKey('login-fallback'),
                  authController: _authController,
                );
              } else if (user.isAdmin) {
                child = AdminShell(
                  key: ValueKey('admin-${user.id}'),
                  user: user,
                  authController: _authController,
                );
              } else {
                child = SalespersonShell(
                  key: ValueKey('sales-${user.id}'),
                  user: user,
                  authController: _authController,
                );
              }
          }

          return AnimatedSwitcher(
            duration: const Duration(milliseconds: 220),
            child: child,
          );
        },
      ),
    );
  }
}
