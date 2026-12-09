import 'package:material_ui/material_ui.dart';

/// Centralized official BuildGuard AI branding identity & local asset paths.
class AppBrandConfig {
  AppBrandConfig._();

  static const String productName = 'BuildGuard AI';
  static const String tagline = 'AI-Powered Calling & Real Estate Management';

  // Extracted palette from the two approved official logos
  static const Color deepNavy = Color(0xFF021F3A);
  static const Color corporateNavy = Color(0xFF011933);
  static const Color royalBlue = Color(0xFF004CF1);
  static const Color secondaryBlue = Color(0xFF005BA9);
  static const Color tealAccent = Color(0xFF01A699);
  static const Color neutralSlate = Color(0xFF424D5A);

  // Horizontal corporate logo (Logo 1)
  static const String logoHorizontalLight = 'assets/branding/logo_horizontal.png';
  static const String logoHorizontalDark = 'assets/branding/logo_horizontal_dark.png';
  static const String logoHorizontalCompactLight =
      'assets/branding/logo_horizontal_compact.png';
  static const String logoHorizontalCompactDark =
      'assets/branding/logo_horizontal_compact_dark.png';

  // Primary stacked logo (Logo 2)
  static const String logoStackedLight = 'assets/branding/logo_stacked.png';
  static const String logoStackedDark = 'assets/branding/logo_stacked_dark.png';

  // Shield emblems
  static const String shieldPrimaryLight = 'assets/branding/shield_primary.png';
  static const String shieldPrimaryDark = 'assets/branding/shield_primary_dark.png';
  static const String shieldCorporateLight =
      'assets/branding/shield_corporate.png';
  static const String shieldCorporateDark =
      'assets/branding/shield_corporate_dark.png';
}
