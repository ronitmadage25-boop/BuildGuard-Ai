import 'dart:typed_data';

import 'package:material_ui/material_ui.dart';

import '../../core/network/api_client.dart';
import '../../core/theme/app_colors.dart';
import 'app_widgets.dart';

class ProtectedNetworkImage extends StatefulWidget {
  const ProtectedNetworkImage({
    super.key,
    required this.api,
    required this.mediaId,
    this.width,
    this.height = 120,
    this.borderRadius = 8,
  });

  final ApiClient api;
  final String mediaId;
  final double? width;
  final double height;
  final double borderRadius;

  @override
  State<ProtectedNetworkImage> createState() => _ProtectedNetworkImageState();
}

class _ProtectedNetworkImageState extends State<ProtectedNetworkImage> {
  late Future<Uint8List> _bytesFuture;

  @override
  void initState() {
    super.initState();
    _bytesFuture = widget.api.downloadMediaBytes(widget.mediaId);
  }

  @override
  void didUpdateWidget(covariant ProtectedNetworkImage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.mediaId != widget.mediaId) {
      _bytesFuture = widget.api.downloadMediaBytes(widget.mediaId);
    }
  }

  @override
  Widget build(BuildContext context) {
    return ClipRRect(
      borderRadius: BorderRadius.circular(widget.borderRadius),
      child: SizedBox(
        width: widget.width,
        height: widget.height,
        child: FutureBuilder<Uint8List>(
          future: _bytesFuture,
          builder: (context, snapshot) {
            if (snapshot.connectionState == ConnectionState.waiting) {
              return SkeletonBox(
                width: widget.width ?? double.infinity,
                height: widget.height,
                radius: widget.borderRadius,
              );
            }
            if (snapshot.hasError || !snapshot.hasData) {
              return Container(
                color: AppColors.background,
                alignment: Alignment.center,
                child: const Icon(
                  Icons.broken_image_outlined,
                  color: AppColors.secondaryText,
                  size: 24,
                ),
              );
            }
            return Image.memory(
              snapshot.data!,
              fit: BoxFit.cover,
              width: widget.width,
              height: widget.height,
            );
          },
        ),
      ),
    );
  }
}
