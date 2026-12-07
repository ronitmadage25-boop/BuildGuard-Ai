import 'package:material_ui/material_ui.dart';

import '../../core/network/api_client.dart';
import '../../core/theme/app_colors.dart';
import 'protected_network_image.dart';

/// Displays verified backend-uploaded property/site photos first, with a clean
/// local architectural fallback when no photo has been uploaded yet.
class ProjectShowcaseMedia extends StatelessWidget {
  const ProjectShowcaseMedia({
    super.key,
    required this.api,
    this.mediaId,
    this.projectType = 'RESIDENTIAL',
    this.isConstruction = false,
    this.width = 76,
    this.height = 76,
    this.borderRadius = 12,
  });

  final ApiClient api;
  final String? mediaId;
  final String projectType;
  final bool isConstruction;
  final double width;
  final double height;
  final double borderRadius;

  String get _fallbackAsset {
    if (isConstruction) return 'assets/images/construction_site.jpg';
    if (projectType.toUpperCase() == 'COMMERCIAL') {
      return 'assets/images/property_commercial.jpg';
    }
    return 'assets/images/property_residential.jpg';
  }

  @override
  Widget build(BuildContext context) {
    if (mediaId != null && mediaId!.trim().isNotEmpty) {
      return ClipRRect(
        borderRadius: BorderRadius.circular(borderRadius),
        child: ProtectedNetworkImage(
          api: api,
          mediaId: mediaId!,
          width: width,
          height: height,
        ),
      );
    }

    return ClipRRect(
      borderRadius: BorderRadius.circular(borderRadius),
      child: Stack(
        children: [
          Image.asset(
            _fallbackAsset,
            width: width,
            height: height,
            fit: BoxFit.cover,
            errorBuilder: (_, _, _) => Container(
              width: width,
              height: height,
              color: AppColors.softBlue,
              child: const Icon(
                Icons.apartment_outlined,
                color: AppColors.primaryBlue,
              ),
            ),
          ),
          Positioned.fill(
            child: DecoratedBox(
              decoration: BoxDecoration(
                gradient: LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  colors: [
                    Colors.transparent,
                    AppColors.midnightNavy.withValues(alpha: 0.28),
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
