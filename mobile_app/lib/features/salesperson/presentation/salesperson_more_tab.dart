import 'dart:typed_data';

import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../../../core/models/auth_models.dart';
import '../../../core/models/crm_models.dart';
import '../../../core/network/api_client.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/utils/formatters.dart';
import '../../../shared/widgets/app_widgets.dart';
import '../../../shared/widgets/profile_tab_view.dart';
import '../../../shared/widgets/protected_network_image.dart';
import '../../auth/auth_controller.dart';

enum SalesMoreSection { construction, calling, profile }

Future<void> openSalesMoreDestination(
  BuildContext context, {
  required SalesMoreSection section,
  required AuthenticatedUser user,
  required AuthController authController,
}) {
  final title = switch (section) {
    SalesMoreSection.construction => 'Construction Updates',
    SalesMoreSection.calling => 'Business Calling',
    SalesMoreSection.profile => 'Profile & Settings',
  };

  final body = switch (section) {
    SalesMoreSection.construction =>
      _SalesConstructionView(api: authController.api),
    SalesMoreSection.calling => const _SalesCallingPlaceholderView(),
    SalesMoreSection.profile => ProfileTabView(
        user: user,
        authController: authController,
      ),
  };

  return Navigator.of(context).push<void>(
    MaterialPageRoute<void>(
      builder: (_) => Scaffold(
        backgroundColor: AppColors.background,
        appBar: AppBar(title: Text(title)),
        body: SafeArea(child: body),
      ),
    ),
  );
}

class SalespersonMoreTab extends StatelessWidget {
  const SalespersonMoreTab({
    super.key,
    required this.user,
    required this.authController,
  });

  final AuthenticatedUser user;
  final AuthController authController;

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        const Text(
          'More Options',
          style: TextStyle(
            fontSize: 18,
            fontWeight: FontWeight.w700,
            color: AppColors.primaryText,
          ),
        ),
        const SizedBox(height: 4),
        Text(
          '${user.displayName} · ${user.company.name}',
          style: const TextStyle(
            fontSize: 12.5,
            color: AppColors.secondaryText,
          ),
        ),
        const SizedBox(height: 16),
        MoreMenuTile(
          icon: Icons.construction_outlined,
          title: 'Construction Updates',
          description: 'Submit site progress photos and view approved logs',
          onTap: () => openSalesMoreDestination(
            context,
            section: SalesMoreSection.construction,
            user: user,
            authController: authController,
          ),
        ),
        const SizedBox(height: 10),
        MoreMenuTile(
          icon: Icons.phone_in_talk_outlined,
          title: 'Business Calling',
          description: 'Office-network calling status and Phase 5 rollout',
          trailing: const AppBadge(label: 'Phase 5', tone: BadgeTone.warning),
          onTap: () => openSalesMoreDestination(
            context,
            section: SalesMoreSection.calling,
            user: user,
            authController: authController,
          ),
        ),
        const SizedBox(height: 10),
        MoreMenuTile(
          icon: Icons.manage_accounts_outlined,
          title: 'Profile and Settings',
          description: 'Account details, role verification and password settings',
          onTap: () => openSalesMoreDestination(
            context,
            section: SalesMoreSection.profile,
            user: user,
            authController: authController,
          ),
        ),
        const SizedBox(height: 18),
        MoreMenuTile(
          icon: Icons.logout_outlined,
          title: 'Sign Out',
          description: 'Revoke local session and return to sign in',
          isDestructive: true,
          onTap: () => confirmAndSignOut(context, authController.logout),
        ),
      ],
    );
  }
}

class _SalesConstructionView extends StatefulWidget {
  const _SalesConstructionView({required this.api});

  final ApiClient api;

  @override
  State<_SalesConstructionView> createState() => _SalesConstructionViewState();
}

class _SalesConstructionViewState extends State<_SalesConstructionView> {
  List<ProjectItem> _projects = const [];
  List<ConstructionUpdateItem> _updates = const [];
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        widget.api.listProjects(assignedOnly: true, pageSize: 50),
        widget.api.listConstructionUpdates(),
      ]);
      if (!mounted) return;
      setState(() {
        _projects = (results[0] as PaginatedList<ProjectItem>).items;
        _updates = results[1] as List<ConstructionUpdateItem>;
      });
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } catch (_) {
      if (mounted) {
        setState(() => _error = 'Unable to load construction updates.');
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _openSubmitSheet() async {
    if (_projects.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'You must be assigned to an active project by an admin to submit site updates.',
          ),
        ),
      );
      return;
    }

    String projectId = _projects.first.id;
    final titleCtrl = TextEditingController();
    final descCtrl = TextEditingController();
    final progCtrl = TextEditingController(text: '45');
    Uint8List? pickedBytes;
    String? pickedName;
    String? sheetError;
    var submitting = false;

    final submitted = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setSheetState) {
          final inset = MediaQuery.of(ctx).viewInsets.bottom;

          Future<void> pickPhoto(ImageSource source) async {
            try {
              final picker = ImagePicker();
              final xfile = await picker.pickImage(
                source: source,
                maxWidth: 1920,
                imageQuality: 85,
              );
              if (xfile == null) return;
              final bytes = await xfile.readAsBytes();
              if (bytes.length > 5 * 1024 * 1024) {
                setSheetState(
                    () => sheetError = 'Photo exceeds 5 MB upload limit.');
                return;
              }
              setSheetState(() {
                pickedBytes = bytes;
                pickedName = xfile.name;
                sheetError = null;
              });
            } catch (_) {
              setSheetState(() => sheetError = 'Could not read selected image.');
            }
          }

          return Padding(
            padding: EdgeInsets.fromLTRB(20, 20, 20, 20 + inset),
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const Text(
                    'Submit Site Progress Update',
                    style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
                  ),
                  const SizedBox(height: 4),
                  const Text(
                    'Updates require Administrator approval before publishing.',
                    style:
                        TextStyle(fontSize: 12, color: AppColors.secondaryText),
                  ),
                  if (sheetError != null) ...[
                    const SizedBox(height: 10),
                    AppBanner(tone: BannerTone.error, message: sheetError!),
                  ],
                  const SizedBox(height: 12),
                  DropdownButtonFormField<String>(
                    initialValue: projectId,
                    decoration:
                        const InputDecoration(labelText: 'Assigned Project'),
                    items: _projects
                        .map(
                          (p) => DropdownMenuItem(
                            value: p.id,
                            child: Text(p.name),
                          ),
                        )
                        .toList(),
                    onChanged: (v) {
                      if (v != null) setSheetState(() => projectId = v);
                    },
                  ),
                  const SizedBox(height: 10),
                  TextField(
                    controller: titleCtrl,
                    decoration: const InputDecoration(labelText: 'Update Title'),
                  ),
                  const SizedBox(height: 10),
                  TextField(
                    controller: progCtrl,
                    keyboardType: TextInputType.number,
                    decoration:
                        const InputDecoration(labelText: 'Progress Percent (%)'),
                  ),
                  const SizedBox(height: 10),
                  TextField(
                    controller: descCtrl,
                    maxLines: 3,
                    decoration:
                        const InputDecoration(labelText: 'Field Inspection Notes'),
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
                        child: OutlinedButton.icon(
                          onPressed: () => pickPhoto(ImageSource.gallery),
                          icon: const Icon(Icons.photo_library_outlined, size: 17),
                          label: const Text('Gallery Photo'),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: OutlinedButton.icon(
                          onPressed: () => pickPhoto(ImageSource.camera),
                          icon: const Icon(Icons.camera_alt_outlined, size: 17),
                          label: const Text('Camera'),
                        ),
                      ),
                    ],
                  ),
                  if (pickedName != null) ...[
                    const SizedBox(height: 8),
                    AppBanner(
                      tone: BannerTone.success,
                      message:
                          'Attached: $pickedName (${((pickedBytes?.length ?? 0) / 1024).toStringAsFixed(0)} KB)',
                    ),
                  ],
                  const SizedBox(height: 16),
                  ElevatedButton(
                    onPressed: submitting
                        ? null
                        : () async {
                            if (titleCtrl.text.trim().length < 2 ||
                                descCtrl.text.trim().length < 3) {
                              setSheetState(() => sheetError =
                                  'Enter update title and description.');
                              return;
                            }
                            setSheetState(() {
                              submitting = true;
                              sheetError = null;
                            });
                            try {
                              final created =
                                  await widget.api.createConstructionUpdate(
                                projectId: projectId,
                                title: titleCtrl.text,
                                description: descCtrl.text,
                                updateDate: DateTime.now()
                                    .toIso8601String()
                                    .substring(0, 10),
                                progressPercent:
                                    double.tryParse(progCtrl.text.trim()) ?? 0,
                                publishImmediately: false,
                              );
                              if (pickedBytes != null) {
                                await widget.api.uploadConstructionMedia(
                                  updateId: created.id,
                                  filename: pickedName ?? 'site-photo.jpg',
                                  bytes: pickedBytes!,
                                );
                              }
                              if (ctx.mounted) Navigator.of(ctx).pop(true);
                            } on ApiException catch (err) {
                              setSheetState(() {
                                submitting = false;
                                sheetError = err.message;
                              });
                            }
                          },
                    child: Text(
                      submitting ? 'Uploading...' : 'Submit for Approval',
                    ),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );

    if (submitted == true && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Site update submitted for Admin review.'),
        ),
      );
      await _load();
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.background,
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _openSubmitSheet,
        backgroundColor: AppColors.primaryBlue,
        foregroundColor: AppColors.white,
        icon: const Icon(Icons.add_a_photo_outlined),
        label: const Text('Submit Update'),
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 88),
          children: [
            const Text(
              'Site Progress & Submissions',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
            ),
            const SizedBox(height: 12),
            if (_error != null)
              AppBanner(
                tone: BannerTone.error,
                message: _error!,
                action: TextButton(onPressed: _load, child: const Text('Retry')),
              ),
            if (_loading)
              const SkeletonBox(height: 100)
            else if (_updates.isEmpty)
              EmptyStateCard(
                icon: Icons.construction_outlined,
                title: 'No site updates yet',
                description:
                    'Submit construction updates and site inspection photos for projects assigned to you.',
                action: ElevatedButton(
                  onPressed: _openSubmitSheet,
                  child: const Text('Submit Site Update'),
                ),
              )
            else
              ..._updates.map(
                (u) => Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: AppCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            Expanded(
                              child: Text(
                                u.title,
                                style: const TextStyle(
                                  fontSize: 15,
                                  fontWeight: FontWeight.w700,
                                ),
                              ),
                            ),
                            AppBadge(
                              label: formatStatusLabel(u.approvalStatus),
                              tone: u.approvalStatus == 'APPROVED'
                                  ? BadgeTone.success
                                  : u.approvalStatus == 'REJECTED'
                                      ? BadgeTone.error
                                      : BadgeTone.warning,
                            ),
                          ],
                        ),
                        const SizedBox(height: 4),
                        Text(
                          '${formatDate(u.updateDate)} · ${u.progressPercent.toStringAsFixed(0)}%',
                          style: const TextStyle(
                            fontSize: 12,
                            color: AppColors.secondaryText,
                          ),
                        ),
                        const SizedBox(height: 6),
                        Text(u.description, style: const TextStyle(fontSize: 12.5)),
                        if (u.mediaItems.isNotEmpty) ...[
                          const SizedBox(height: 10),
                          SizedBox(
                            height: 100,
                            child: ListView.separated(
                              scrollDirection: Axis.horizontal,
                              itemCount: u.mediaItems.length,
                              separatorBuilder: (_, _) =>
                                  const SizedBox(width: 8),
                              itemBuilder: (_, i) => ProtectedNetworkImage(
                                api: widget.api,
                                mediaId: u.mediaItems[i].id,
                                width: 130,
                                height: 100,
                              ),
                            ),
                          ),
                        ],
                      ],
                    ),
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class _SalesCallingPlaceholderView extends StatelessWidget {
  const _SalesCallingPlaceholderView();

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        const AppBanner(
          tone: BannerTone.info,
          title: 'Office Network Gatekeeper Inactive',
          message:
              'Server-enforced office network verification and cloud telephony calling are not implemented yet. No network status is simulated.',
        ),
        const SizedBox(height: 14),
        EmptyStateCard(
          icon: Icons.phone_disabled_outlined,
          title: 'In-App Business Calling',
          badgeText: 'Phase 5 — Not Implemented Yet',
          description:
              'Authorized office-network calling to customer SIM numbers, automated recording disclosure, and your personal business call history will activate in Phase 5 after telephony verification.',
          action: SizedBox(
            width: double.infinity,
            child: OutlinedButton.icon(
              onPressed: null,
              icon: const Icon(Icons.phone_outlined, size: 18),
              label: const Text('Business Calling Unavailable (Phase 5)'),
            ),
          ),
        ),
      ],
    );
  }
}
