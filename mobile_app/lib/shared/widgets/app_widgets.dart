import 'package:material_ui/material_ui.dart';

import '../../core/theme/app_colors.dart';

class BrandLogoMark extends StatelessWidget {
  const BrandLogoMark({
    super.key,
    this.size = 44,
    this.backgroundColor = AppColors.primaryBlue,
  });

  final double size;
  final Color backgroundColor;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [
            backgroundColor,
            AppColors.deepNavy,
          ],
        ),
        borderRadius: BorderRadius.circular(size * 0.27),
        border: Border.all(color: Colors.white.withValues(alpha: 0.16)),
        boxShadow: AppColors.cardShadows,
      ),
      child: CustomPaint(
        painter: _BrandShieldPainter(),
      ),
    );
  }
}

class _BrandShieldPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final w = size.width;
    final h = size.height;

    final shieldPaint = Paint()
      ..color = Colors.white.withValues(alpha: 0.16)
      ..style = PaintingStyle.fill;
    final shieldStroke = Paint()
      ..color = const Color(0xFF93C5FD)
      ..style = PaintingStyle.stroke
      ..strokeWidth = w * 0.055
      ..strokeJoin = StrokeJoin.round;

    final shieldPath = Path()
      ..moveTo(w * 0.5, h * 0.16)
      ..lineTo(w * 0.22, h * 0.28)
      ..lineTo(w * 0.22, h * 0.48)
      ..cubicTo(w * 0.22, h * 0.67, w * 0.34, h * 0.81, w * 0.5, h * 0.86)
      ..cubicTo(w * 0.66, h * 0.81, w * 0.78, h * 0.67, w * 0.78, h * 0.48)
      ..lineTo(w * 0.78, h * 0.28)
      ..close();

    canvas.drawPath(shieldPath, shieldPaint);
    canvas.drawPath(shieldPath, shieldStroke);

    final towerStroke = Paint()
      ..color = AppColors.white
      ..style = PaintingStyle.stroke
      ..strokeWidth = w * 0.06
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;

    final towerPath = Path()
      ..moveTo(w * 0.36, h * 0.68)
      ..lineTo(w * 0.36, h * 0.42)
      ..lineTo(w * 0.50, h * 0.35)
      ..lineTo(w * 0.64, h * 0.42)
      ..lineTo(w * 0.64, h * 0.68);
    canvas.drawPath(towerPath, towerStroke);
    canvas.drawLine(
      Offset(w * 0.50, h * 0.35),
      Offset(w * 0.50, h * 0.68),
      towerStroke,
    );
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}

class AppCard extends StatelessWidget {
  const AppCard({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.all(16),
    this.color = AppColors.white,
    this.borderColor = AppColors.border,
  });

  final Widget child;
  final EdgeInsetsGeometry padding;
  final Color color;
  final Color borderColor;

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: color,
        borderRadius: BorderRadius.circular(AppRadius.md),
        border: Border.all(color: borderColor),
        boxShadow: AppColors.cardShadows,
      ),
      padding: padding,
      child: child,
    );
  }
}

class MonogramAvatar extends StatelessWidget {
  const MonogramAvatar({
    super.key,
    required this.name,
    this.size = 42,
    this.backgroundColor,
    this.foregroundColor,
  });

  final String name;
  final double size;
  final Color? backgroundColor;
  final Color? foregroundColor;

  @override
  Widget build(BuildContext context) {
    final trimmed = name.trim();
    final parts = trimmed.split(RegExp(r'\s+'));
    String initials = 'BG';
    if (parts.isNotEmpty && parts.first.isNotEmpty) {
      initials = parts.length > 1 && parts.last.isNotEmpty
          ? '${parts.first[0]}${parts.last[0]}'.toUpperCase()
          : parts.first.substring(0, parts.first.length >= 2 ? 2 : 1).toUpperCase();
    }

    return Container(
      width: size,
      height: size,
      alignment: Alignment.center,
      decoration: BoxDecoration(
        color: backgroundColor ?? AppColors.softBlue,
        shape: BoxShape.circle,
        border: Border.all(color: const Color(0xFFBFDBFE)),
      ),
      child: Text(
        initials,
        style: TextStyle(
          fontSize: size * 0.36,
          fontWeight: FontWeight.w700,
          color: foregroundColor ?? AppColors.primaryBlue,
          letterSpacing: -0.3,
        ),
      ),
    );
  }
}

class StaggeredEntrance extends StatelessWidget {
  const StaggeredEntrance({
    super.key,
    required this.child,
    this.delayIndex = 0,
  });

  final Widget child;
  final int delayIndex;

  @override
  Widget build(BuildContext context) {
    final reduced = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    if (reduced) return child;

    final durationMs = 200 + (delayIndex.clamp(0, 6) * 35);
    return TweenAnimationBuilder<double>(
      tween: Tween<double>(begin: 0, end: 1),
      duration: Duration(milliseconds: durationMs),
      curve: Curves.easeOutCubic,
      builder: (_, value, childWidget) => Opacity(
        opacity: value,
        child: Transform.translate(
          offset: Offset(0, (1 - value) * 8),
          child: childWidget,
        ),
      ),
      child: child,
    );
  }
}

class AnimatedCounterText extends StatelessWidget {
  const AnimatedCounterText({
    super.key,
    required this.value,
    this.style,
    this.formatter,
  });

  final num value;
  final TextStyle? style;
  final String Function(num)? formatter;

  @override
  Widget build(BuildContext context) {
    final reduced = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    if (reduced) {
      return Text(
        formatter != null ? formatter!(value) : value.round().toString(),
        style: style,
      );
    }

    return TweenAnimationBuilder<double>(
      tween: Tween<double>(begin: 0, end: value.toDouble()),
      duration: const Duration(milliseconds: 420),
      curve: Curves.easeOutCubic,
      builder: (_, animValue, _) => Text(
        formatter != null ? formatter!(animValue) : animValue.round().toString(),
        style: style,
      ),
    );
  }
}

class AnimatedProgressBar extends StatelessWidget {
  const AnimatedProgressBar({
    super.key,
    required this.percent,
    this.height = 8,
    this.color = AppColors.primaryBlue,
  });

  final double percent;
  final double height;
  final Color color;

  @override
  Widget build(BuildContext context) {
    final clamped = (percent.clamp(0, 100)) / 100.0;
    return LayoutBuilder(
      builder: (_, constraints) {
        final fullWidth = constraints.maxWidth.isFinite ? constraints.maxWidth : 120.0;
        return Container(
          height: height,
          width: double.infinity,
          decoration: BoxDecoration(
            color: AppColors.softNavy,
            borderRadius: BorderRadius.circular(999),
          ),
          alignment: Alignment.centerLeft,
          child: TweenAnimationBuilder<double>(
            tween: Tween<double>(begin: 0, end: clamped),
            duration: const Duration(milliseconds: 420),
            curve: Curves.easeOutCubic,
            builder: (_, val, _) => Container(
              height: height,
              width: fullWidth * val,
              decoration: BoxDecoration(
                gradient: LinearGradient(
                  colors: [color, AppColors.brightBlue],
                ),
                borderRadius: BorderRadius.circular(999),
              ),
            ),
          ),
        );
      },
    );
  }
}

enum BadgeTone { primary, navy, success, warning, error, neutral }

class AppBadge extends StatelessWidget {
  const AppBadge({
    super.key,
    required this.label,
    this.tone = BadgeTone.neutral,
  });

  final String label;
  final BadgeTone tone;

  @override
  Widget build(BuildContext context) {
    late final Color bg;
    late final Color fg;
    late final Color border;

    switch (tone) {
      case BadgeTone.primary:
        bg = AppColors.softBlue;
        fg = AppColors.primaryBlue;
        border = const Color(0xFFBFDBFE);
      case BadgeTone.navy:
        bg = AppColors.midnightNavy;
        fg = AppColors.white;
        border = AppColors.midnightNavy;
      case BadgeTone.success:
        bg = AppColors.softSuccess;
        fg = const Color(0xFF047857);
        border = const Color(0xFFA7F3D0);
      case BadgeTone.warning:
        bg = AppColors.softWarning;
        fg = const Color(0xFFB45309);
        border = const Color(0xFFFDE68A);
      case BadgeTone.error:
        bg = AppColors.softError;
        fg = const Color(0xFFB91C1C);
        border = const Color(0xFFFECACA);
      case BadgeTone.neutral:
        bg = AppColors.background;
        fg = AppColors.secondaryText;
        border = AppColors.border;
    }

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: border),
      ),
      child: Text(
        label,
        style: TextStyle(
          fontSize: 11,
          fontWeight: FontWeight.w600,
          color: fg,
        ),
      ),
    );
  }
}

enum BannerTone { info, success, warning, error }

class AppBanner extends StatelessWidget {
  const AppBanner({
    super.key,
    required this.message,
    this.title,
    this.tone = BannerTone.info,
    this.action,
  });

  final String message;
  final String? title;
  final BannerTone tone;
  final Widget? action;

  @override
  Widget build(BuildContext context) {
    late final Color bg;
    late final Color border;
    late final Color fg;
    late final IconData icon;

    switch (tone) {
      case BannerTone.info:
        bg = AppColors.softBlue;
        border = const Color(0xFFBFDBFE);
        fg = const Color(0xFF1E3A8A);
        icon = Icons.info_outline;
      case BannerTone.success:
        bg = AppColors.softSuccess;
        border = const Color(0xFFA7F3D0);
        fg = const Color(0xFF065F46);
        icon = Icons.check_circle_outline;
      case BannerTone.warning:
        bg = AppColors.softWarning;
        border = const Color(0xFFFDE68A);
        fg = const Color(0xFF92400E);
        icon = Icons.warning_amber_outlined;
      case BannerTone.error:
        bg = AppColors.softError;
        border = const Color(0xFFFECACA);
        fg = const Color(0xFF991B1B);
        icon = Icons.error_outline;
    }

    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(AppRadius.sm),
        border: Border.all(color: border),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: 18, color: fg),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (title != null) ...[
                  Text(
                    title!,
                    style: TextStyle(
                      fontSize: 13,
                      fontWeight: FontWeight.w600,
                      color: fg,
                    ),
                  ),
                  const SizedBox(height: 2),
                ],
                Text(
                  message,
                  style: TextStyle(
                    fontSize: 12.5,
                    height: 1.4,
                    color: fg,
                  ),
                ),
              ],
            ),
          ),
          if (action != null) ...[
            const SizedBox(width: 8),
            action!,
          ],
        ],
      ),
    );
  }
}

class SkeletonBox extends StatelessWidget {
  const SkeletonBox({
    super.key,
    this.width = double.infinity,
    this.height = 16,
    this.radius = 8,
  });

  final double width;
  final double height;
  final double radius;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: width,
      height: height,
      decoration: BoxDecoration(
        gradient: const LinearGradient(
          colors: [Color(0xFFE2E8F0), Color(0xFFF1F5F9), Color(0xFFE2E8F0)],
        ),
        borderRadius: BorderRadius.circular(radius),
      ),
    );
  }
}

class EmptyStateCard extends StatelessWidget {
  const EmptyStateCard({
    super.key,
    required this.icon,
    required this.title,
    required this.description,
    this.badgeText,
    this.action,
  });

  final IconData icon;
  final String title;
  final String description;
  final String? badgeText;
  final Widget? action;

  @override
  Widget build(BuildContext context) {
    return AppCard(
      padding: const EdgeInsets.all(20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                width: 44,
                height: 44,
                decoration: BoxDecoration(
                  color: AppColors.softBlue,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: const Color(0xFFBFDBFE)),
                ),
                child: Icon(icon, size: 22, color: AppColors.primaryBlue),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      title,
                      style: const TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.w700,
                        color: AppColors.primaryText,
                      ),
                    ),
                    if (badgeText != null) ...[
                      const SizedBox(height: 4),
                      AppBadge(label: badgeText!, tone: BadgeTone.warning),
                    ],
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Text(
            description,
            style: const TextStyle(
              fontSize: 13,
              height: 1.45,
              color: AppColors.secondaryText,
            ),
          ),
          if (action != null) ...[
            const SizedBox(height: 16),
            action!,
          ],
        ],
      ),
    );
  }
}

class MoreMenuTile extends StatelessWidget {
  const MoreMenuTile({
    super.key,
    required this.icon,
    required this.title,
    required this.description,
    required this.onTap,
    this.trailing,
    this.isDestructive = false,
  });

  final IconData icon;
  final String title;
  final String description;
  final VoidCallback onTap;
  final Widget? trailing;
  final bool isDestructive;

  @override
  Widget build(BuildContext context) {
    final iconBg = isDestructive ? AppColors.softError : AppColors.softBlue;
    final iconColor = isDestructive ? AppColors.error : AppColors.primaryBlue;
    final titleColor =
        isDestructive ? const Color(0xFFB91C1C) : AppColors.primaryText;

    return Material(
      color: AppColors.white,
      borderRadius: BorderRadius.circular(AppRadius.md),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(AppRadius.md),
        child: Container(
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(AppRadius.md),
            border: Border.all(
              color: isDestructive ? const Color(0xFFFECACA) : AppColors.border,
            ),
            boxShadow: AppColors.cardShadows,
          ),
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
          child: Row(
            children: [
              Container(
                width: 42,
                height: 42,
                decoration: BoxDecoration(
                  color: iconBg,
                  borderRadius: BorderRadius.circular(11),
                ),
                child: Icon(icon, size: 20, color: iconColor),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      title,
                      style: TextStyle(
                        fontSize: 14.5,
                        fontWeight: FontWeight.w600,
                        color: titleColor,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      description,
                      style: const TextStyle(
                        fontSize: 12,
                        height: 1.35,
                        color: AppColors.secondaryText,
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 8),
              trailing ??
                  Icon(
                    Icons.chevron_right,
                    size: 20,
                    color: isDestructive
                        ? const Color(0xFFDC2626)
                        : AppColors.secondaryText,
                  ),
            ],
          ),
        ),
      ),
    );
  }
}

Future<void> confirmAndSignOut(
  BuildContext context,
  Future<void> Function() onSignOut,
) async {
  final confirmed = await showDialog<bool>(
    context: context,
    builder: (ctx) => AlertDialog(
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(AppRadius.md),
      ),
      title: const Row(
        children: [
          Icon(Icons.logout, size: 20, color: AppColors.error),
          SizedBox(width: 8),
          Text(
            'Sign out of BuildGuard AI?',
            style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
          ),
        ],
      ),
      content: const Text(
        'Your current session token on this device will be revoked immediately.',
        style: TextStyle(fontSize: 13.5, color: AppColors.secondaryText),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(ctx).pop(false),
          child: const Text('Cancel'),
        ),
        ElevatedButton(
          style: ElevatedButton.styleFrom(
            backgroundColor: AppColors.error,
            minimumSize: const Size(0, 40),
          ),
          onPressed: () => Navigator.of(ctx).pop(true),
          child: const Text('Sign Out'),
        ),
      ],
    ),
  );
  if (confirmed == true) {
    await onSignOut();
  }
}
