import 'package:material_ui/material_ui.dart';

/// Shared BuildGuard AI enterprise design system palette and elevation tokens.
class AppColors {
  AppColors._();

  static const Color midnightNavy = Color(0xFF0F172A);
  static const Color deepNavy = Color(0xFF021F3A);
  static const Color primaryBlue = Color(0xFF2563EB);
  static const Color brightBlue = Color(0xFF3B82F6);
  static const Color primaryBlueDark = Color(0xFF1D4ED8);
  static const Color tealAccent = Color(0xFF01A699);
  static const Color background = Color(0xFFF8FAFC);
  static const Color white = Color(0xFFFFFFFF);
  static const Color primaryText = Color(0xFF0F172A);
  static const Color secondaryText = Color(0xFF64748B);
  static const Color border = Color(0xFFE2E8F0);
  static const Color success = Color(0xFF10B981);
  static const Color warning = Color(0xFFF59E0B);
  static const Color error = Color(0xFFEF4444);

  static const Color softBlue = Color(0xFFEFF6FF);
  static const Color softSuccess = Color(0xFFECFDF5);
  static const Color softWarning = Color(0xFFFFFBEB);
  static const Color softError = Color(0xFFFEF2F2);
  static const Color softNavy = Color(0xFFF1F5F9);

  static const LinearGradient navyHeaderGradient = LinearGradient(
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
    colors: [deepNavy, midnightNavy],
  );

  static const LinearGradient primaryCardGradient = LinearGradient(
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
    colors: [primaryBlue, primaryBlueDark, deepNavy],
  );

  static const List<BoxShadow> cardShadows = [
    BoxShadow(
      color: Color(0x0A0F172A),
      blurRadius: 12,
      offset: Offset(0, 3),
    ),
    BoxShadow(
      color: Color(0x050F172A),
      blurRadius: 4,
      offset: Offset(0, 1),
    ),
  ];

  static const List<BoxShadow> elevatedShadows = [
    BoxShadow(
      color: Color(0x1F2563EB),
      blurRadius: 18,
      offset: Offset(0, 6),
    ),
  ];
}

class AppSpacing {
  AppSpacing._();

  static const double xs = 4;
  static const double sm = 8;
  static const double md = 16;
  static const double lg = 24;
  static const double xl = 32;
}

class AppRadius {
  AppRadius._();

  static const double sm = 10;
  static const double md = 14;
  static const double lg = 18;
  static const double xl = 24;
}
