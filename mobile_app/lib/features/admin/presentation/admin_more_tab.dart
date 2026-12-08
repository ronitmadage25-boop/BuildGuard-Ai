import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../../core/config/app_config.dart';
import '../../../core/models/ai_models.dart';
import '../../../core/models/auth_models.dart';
import '../../../core/models/crm_models.dart';
import '../../../core/network/api_client.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/utils/formatters.dart';
import '../../../shared/widgets/app_widgets.dart';
import '../../../shared/widgets/profile_tab_view.dart';
import '../../../shared/widgets/project_showcase_media.dart';
import '../../../shared/widgets/protected_network_image.dart';
import '../../auth/auth_controller.dart';
import '../../calling/presentation/admin_calling_screens.dart';
import 'admin_ai_center_screen.dart';

enum AdminMoreSection {
  employees,
  projects,
  construction,
  calls,
  callingSettings,
  aiCenter,
  alerts,
  profile,
}

Future<void> openAdminMoreDestination(
  BuildContext context, {
  required AdminMoreSection section,
  required AuthenticatedUser user,
  required AuthController authController,
  List<EmployeeItem>? employees,
  bool loadingEmployees = false,
  String? employeeError,
  required Future<void> Function() onRefreshEmployees,
}) {
  if (section == AdminMoreSection.aiCenter) {
    return Navigator.of(context).push<void>(
      MaterialPageRoute<void>(
        builder: (_) => AdminAiCenterScreen(api: authController.api),
      ),
    );
  }

  final title = switch (section) {
    AdminMoreSection.employees => 'Employees',
    AdminMoreSection.projects => 'Projects',
    AdminMoreSection.construction => 'Construction Progress',
    AdminMoreSection.calls => 'Calls and Recordings',
    AdminMoreSection.callingSettings => 'Calling Settings',
    AdminMoreSection.aiCenter => 'AI Intelligence Center',
    AdminMoreSection.alerts => 'Notifications and Alerts',
    AdminMoreSection.profile => 'Profile and Settings',
  };

  final body = switch (section) {
    AdminMoreSection.employees => _AdminEmployeesSection(
        api: authController.api,
        currentUserId: user.id,
        employees: employees,
        loading: loadingEmployees,
        error: employeeError,
        onRefresh: onRefreshEmployees,
      ),
    AdminMoreSection.projects =>
      _AdminProjectsSection(api: authController.api),
    AdminMoreSection.construction =>
      _AdminConstructionSection(api: authController.api),
    AdminMoreSection.calls =>
      AdminCallsDashboardScreen(api: authController.api),
    AdminMoreSection.callingSettings =>
      AdminCallingSettingsScreen(api: authController.api),
    AdminMoreSection.aiCenter => AdminAiCenterScreen(api: authController.api),
    AdminMoreSection.alerts => _AdminAlertsSection(api: authController.api),
    AdminMoreSection.profile => ProfileTabView(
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

class AdminMoreTab extends StatelessWidget {
  const AdminMoreTab({
    super.key,
    required this.user,
    required this.authController,
    required this.employees,
    required this.loadingEmployees,
    required this.employeeError,
    required this.onRefreshEmployees,
  });

  final AuthenticatedUser user;
  final AuthController authController;
  final List<EmployeeItem>? employees;
  final bool loadingEmployees;
  final String? employeeError;
  final Future<void> Function() onRefreshEmployees;

  void _open(BuildContext context, AdminMoreSection section) {
    openAdminMoreDestination(
      context,
      section: section,
      user: user,
      authController: authController,
      employees: employees,
      loadingEmployees: loadingEmployees,
      employeeError: employeeError,
      onRefreshEmployees: onRefreshEmployees,
    );
  }

  @override
  Widget build(BuildContext context) {
    final pendingCount =
        employees?.where((e) => e.status == 'PENDING_ACTIVATION').length ?? 0;

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        const Text(
          'Administration & Workspace',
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
          icon: Icons.badge_outlined,
          title: 'Employees',
          description: 'Manage workforce, roles, access & activation links',
          trailing: pendingCount > 0
              ? AppBadge(
                  label: '$pendingCount pending',
                  tone: BadgeTone.warning,
                )
              : null,
          onTap: () => _open(context, AdminMoreSection.employees),
        ),
        const SizedBox(height: 10),
        MoreMenuTile(
          icon: Icons.domain_outlined,
          title: 'Projects',
          description: 'Manage residential/commercial towers, wings & teams',
          onTap: () => _open(context, AdminMoreSection.projects),
        ),
        const SizedBox(height: 10),
        MoreMenuTile(
          icon: Icons.engineering_outlined,
          title: 'Construction Progress',
          description: 'Review field updates, site photos & publish logs',
          onTap: () => _open(context, AdminMoreSection.construction),
        ),
        const SizedBox(height: 10),
        MoreMenuTile(
          icon: Icons.phone_callback_outlined,
          title: 'Calls and Recordings',
          description: 'Business call analytics, timelines & secure audio playback',
          onTap: () => _open(context, AdminMoreSection.calls),
        ),
        const SizedBox(height: 10),
        MoreMenuTile(
          icon: Icons.settings_phone_outlined,
          title: 'Calling Settings',
          description: 'Authorized office CIDRs, provider readiness & consent rules',
          onTap: () => _open(context, AdminMoreSection.callingSettings),
        ),
        const SizedBox(height: 10),
        MoreMenuTile(
          icon: Icons.auto_awesome_outlined,
          title: 'AI Intelligence Center',
          description:
              'Automated AI recordings, findings review, price verification & health',
          onTap: () => _open(context, AdminMoreSection.aiCenter),
        ),
        const SizedBox(height: 10),
        MoreMenuTile(
          icon: Icons.notifications_active_outlined,
          title: 'Notifications and Alerts',
          description: 'AI conversation alerts, price variance & integrity flags',
          onTap: () => _open(context, AdminMoreSection.alerts),
        ),
        const SizedBox(height: 10),
        MoreMenuTile(
          icon: Icons.manage_accounts_outlined,
          title: 'Profile and Settings',
          description: 'Account verification, company info & password change',
          onTap: () => _open(context, AdminMoreSection.profile),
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

class _AdminEmployeesSection extends StatefulWidget {
  const _AdminEmployeesSection({
    required this.api,
    required this.currentUserId,
    required this.employees,
    required this.loading,
    required this.error,
    required this.onRefresh,
  });

  final ApiClient api;
  final String currentUserId;
  final List<EmployeeItem>? employees;
  final bool loading;
  final String? error;
  final Future<void> Function() onRefresh;

  @override
  State<_AdminEmployeesSection> createState() => _AdminEmployeesSectionState();
}

class _AdminEmployeesSectionState extends State<_AdminEmployeesSection> {
  String _statusFilter = 'ALL';
  List<EmployeeItem>? _employees;
  bool _loading = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _employees = widget.employees;
    _loading = widget.loading;
    _error = widget.error;
    if (_employees == null) {
      _reload();
    }
  }

  Future<void> _reload() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final list = await widget.api.listEmployees();
      if (!mounted) return;
      setState(() => _employees = list);
      await widget.onRefresh();
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } catch (_) {
      if (mounted) setState(() => _error = 'Failed to load employees.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _showActivationShareDialog({
    required String title,
    required String subtitle,
    required String token,
  }) async {
    final activationLink = AppConfig.buildActivationLink(token);
    await showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(title),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(subtitle, style: const TextStyle(fontSize: 13)),
              const SizedBox(height: 12),
              const Text(
                'Activation Link (Share with Employee):',
                style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
              ),
              const SizedBox(height: 6),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: AppColors.softBlue,
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: const Color(0xFFBFDBFE)),
                ),
                child: SelectableText(
                  activationLink,
                  style: const TextStyle(fontSize: 12),
                ),
              ),
              const SizedBox(height: 10),
              const Text(
                'Single-Use Token (Mobile / Manual):',
                style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
              ),
              const SizedBox(height: 6),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: AppColors.background,
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: AppColors.border),
                ),
                child: SelectableText(
                  token,
                  style: const TextStyle(fontSize: 12),
                ),
              ),
              const SizedBox(height: 8),
              const Text(
                'Single-use link. Share manually with the employee for local setup (email dispatch not enabled).',
                style: TextStyle(fontSize: 11.5, color: AppColors.secondaryText),
              ),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () {
              Clipboard.setData(ClipboardData(text: activationLink));
              Navigator.of(ctx).pop();
              if (mounted) {
                ScaffoldMessenger.of(context).showSnackBar(
                  const SnackBar(
                    content: Text('Activation link copied to clipboard.'),
                  ),
                );
              }
            },
            child: const Text('Copy Link & Close'),
          ),
          TextButton(
            onPressed: () {
              Clipboard.setData(ClipboardData(text: token));
              Navigator.of(ctx).pop();
              if (mounted) {
                ScaffoldMessenger.of(context).showSnackBar(
                  const SnackBar(
                    content: Text('Activation token copied to clipboard.'),
                  ),
                );
              }
            },
            child: const Text('Copy Token'),
          ),
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(),
            child: const Text('Done'),
          ),
        ],
      ),
    );
  }

  Future<void> _openCreateEmployee() async {
    final created = await showModalBottomSheet<EmployeeCreateResult>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (_) => _CreateEmployeeSheet(api: widget.api),
    );

    if (created != null && mounted) {
      await _reload();
      if (!mounted || created.activationToken == null) return;
      await _showActivationShareDialog(
        title: 'Employee Provisioned',
        subtitle:
            '${created.employee.fullName} (${created.employee.email}) created as ${created.employee.role}.',
        token: created.activationToken!,
      );
    }
  }

  Future<void> _regenerateToken(EmployeeItem emp) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Regenerate Activation Link?'),
        content: Text(
          'Issue a new single-use activation link for ${emp.fullName}? Any previous unused link will stop working.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: const Text('Cancel'),
          ),
          ElevatedButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            child: const Text('Regenerate Link'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    try {
      final res = await widget.api.regenerateActivationToken(emp.id);
      if (!mounted) return;
      await _reload();
      if (!mounted) return;
      await _showActivationShareDialog(
        title: 'Activation Link Regenerated',
        subtitle: 'Share this updated single-use link with ${res.email}.',
        token: res.activationToken,
      );
    } on ApiException catch (err) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(err.message)));
      }
    }
  }

  Future<void> _revokeToken(EmployeeItem emp) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Revoke Activation Link?'),
        content: Text(
          'Revoke all pending activation links for ${emp.fullName}? They will not be able to activate until you generate a new link.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: const Text('Cancel'),
          ),
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            child: const Text(
              'Revoke Link',
              style: TextStyle(color: AppColors.error),
            ),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    try {
      await widget.api.revokeActivationToken(emp.id);
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Pending activation links revoked for ${emp.email}.'),
        ),
      );
      await _reload();
    } on ApiException catch (err) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(err.message)));
      }
    }
  }

  Future<void> _toggleStatus(EmployeeItem emp) async {
    final nextStatus = emp.status == 'DISABLED' ? 'ACTIVE' : 'DISABLED';
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(
          nextStatus == 'DISABLED'
              ? 'Disable Employee Account?'
              : 'Activate Employee Account?',
        ),
        content: Text(
          nextStatus == 'DISABLED'
              ? 'Disable ${emp.fullName}? All active tokens will be revoked immediately.'
              : 'Re-enable ${emp.fullName}?',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: const Text('Cancel'),
          ),
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            child: Text(
              nextStatus == 'DISABLED' ? 'Disable' : 'Activate',
              style: TextStyle(
                color: nextStatus == 'DISABLED'
                    ? AppColors.error
                    : AppColors.primaryBlue,
              ),
            ),
          ),
        ],
      ),
    );
    if (confirmed != true) return;
    try {
      await widget.api.updateEmployeeStatus(
        employeeId: emp.id,
        status: nextStatus,
      );
      await _reload();
    } on ApiException catch (err) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(err.message)));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final list = _employees ?? const <EmployeeItem>[];
    final activeAdminCount = list
        .where((e) => e.role == 'ADMIN' && e.status == 'ACTIVE')
        .length;
    final filtered = list.where((e) {
      return _statusFilter == 'ALL' || e.status == _statusFilter;
    }).toList();

    return Scaffold(
      backgroundColor: AppColors.background,
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _openCreateEmployee,
        backgroundColor: AppColors.primaryBlue,
        foregroundColor: AppColors.white,
        icon: const Icon(Icons.person_add_outlined),
        label: const Text('Add Employee'),
      ),
      body: RefreshIndicator(
        onRefresh: _reload,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 88),
          children: [
            const Text(
              'Employee Directory',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
            ),
            const SizedBox(height: 10),
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(
                children: ['ALL', 'ACTIVE', 'PENDING_ACTIVATION', 'DISABLED']
                    .map((st) {
                  return Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ChoiceChip(
                      label: Text(
                        st == 'PENDING_ACTIVATION'
                            ? 'Pending'
                            : formatStatusLabel(st),
                      ),
                      selected: _statusFilter == st,
                      onSelected: (_) => setState(() => _statusFilter = st),
                    ),
                  );
                }).toList(),
              ),
            ),
            const SizedBox(height: 12),
            if (_error != null)
              AppBanner(
                tone: BannerTone.error,
                message: _error!,
                action: TextButton(
                  onPressed: _reload,
                  child: const Text('Retry'),
                ),
              )
            else if (_loading && _employees == null)
              const SkeletonBox(height: 90)
            else if (filtered.isEmpty)
              const EmptyStateCard(
                icon: Icons.people_outline,
                title: 'No employees found',
                description: 'Add administrators or salespersons for your company.',
              )
            else
              ...filtered.map((emp) {
                final isSelf = emp.id == widget.currentUserId;
                final isLastActiveAdmin = emp.role == 'ADMIN' &&
                    emp.status == 'ACTIVE' &&
                    activeAdminCount <= 1;
                final blockDisable =
                    isSelf || (emp.status != 'DISABLED' && isLastActiveAdmin);

                return Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: AppCard(
                    padding: const EdgeInsets.all(14),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    emp.fullName,
                                    style: const TextStyle(
                                      fontSize: 15,
                                      fontWeight: FontWeight.w600,
                                    ),
                                  ),
                                  Text(
                                    emp.email,
                                    style: const TextStyle(
                                      fontSize: 12.5,
                                      color: AppColors.secondaryText,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                            const SizedBox(width: 8),
                            AppBadge(
                              label: emp.role,
                              tone: emp.role == 'ADMIN'
                                  ? BadgeTone.navy
                                  : BadgeTone.primary,
                            ),
                          ],
                        ),
                        const SizedBox(height: 10),
                        Wrap(
                          spacing: 8,
                          runSpacing: 6,
                          crossAxisAlignment: WrapCrossAlignment.center,
                          children: [
                            AppBadge(
                              label: emp.status == 'ACTIVE'
                                  ? 'Active'
                                  : emp.status == 'PENDING_ACTIVATION'
                                      ? 'Pending'
                                      : 'Disabled',
                              tone: emp.status == 'ACTIVE'
                                  ? BadgeTone.success
                                  : emp.status == 'PENDING_ACTIVATION'
                                      ? BadgeTone.warning
                                      : BadgeTone.error,
                            ),
                            if (isSelf)
                              const AppBadge(
                                label: 'Current Session',
                                tone: BadgeTone.neutral,
                              )
                            else if (isLastActiveAdmin)
                              const AppBadge(
                                label: 'Protected (Last Admin)',
                                tone: BadgeTone.neutral,
                              ),
                            if (emp.status == 'PENDING_ACTIVATION') ...[
                              TextButton.icon(
                                onPressed: () => _regenerateToken(emp),
                                icon: const Icon(Icons.refresh, size: 16),
                                label: const Text('Regenerate Link'),
                              ),
                              TextButton(
                                onPressed: () => _revokeToken(emp),
                                child: const Text(
                                  'Revoke Link',
                                  style: TextStyle(color: AppColors.warning),
                                ),
                              ),
                            ],
                            if (!blockDisable)
                              TextButton(
                                onPressed: () => _toggleStatus(emp),
                                child: Text(
                                  emp.status == 'DISABLED'
                                      ? 'Activate'
                                      : 'Disable',
                                  style: TextStyle(
                                    color: emp.status == 'DISABLED'
                                        ? AppColors.primaryBlue
                                        : AppColors.error,
                                  ),
                                ),
                              ),
                          ],
                        ),
                      ],
                    ),
                  ),
                );
              }),
          ],
        ),
      ),
    );
  }
}

class _AdminProjectsSection extends StatefulWidget {
  const _AdminProjectsSection({required this.api});

  final ApiClient api;

  @override
  State<_AdminProjectsSection> createState() => _AdminProjectsSectionState();
}

class _AdminProjectsSectionState extends State<_AdminProjectsSection> {
  List<ProjectItem> _projects = const [];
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
      final res = await widget.api.listProjects(pageSize: 100);
      if (mounted) setState(() => _projects = res.items);
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _openCreateProject() async {
    final nameCtrl = TextEditingController();
    final codeCtrl = TextEditingController();
    final addrCtrl = TextEditingController();
    final cityCtrl = TextEditingController();
    final stateCtrl = TextEditingController();
    final pinCtrl = TextEditingController();

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('New Project'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(
                  controller: nameCtrl,
                  decoration: const InputDecoration(labelText: 'Project Name')),
              const SizedBox(height: 8),
              TextField(
                  controller: codeCtrl,
                  decoration: const InputDecoration(labelText: 'Code (e.g. SKY-01)')),
              const SizedBox(height: 8),
              TextField(
                  controller: addrCtrl,
                  decoration: const InputDecoration(labelText: 'Address')),
              const SizedBox(height: 8),
              TextField(
                  controller: cityCtrl,
                  decoration: const InputDecoration(labelText: 'City')),
              const SizedBox(height: 8),
              TextField(
                  controller: stateCtrl,
                  decoration: const InputDecoration(labelText: 'State')),
              const SizedBox(height: 8),
              TextField(
                  controller: pinCtrl,
                  decoration: const InputDecoration(labelText: 'PIN Code')),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: const Text('Cancel'),
          ),
          ElevatedButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            child: const Text('Create'),
          ),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    try {
      await widget.api.createProject(
        name: nameCtrl.text,
        code: codeCtrl.text,
        address: addrCtrl.text,
        city: cityCtrl.text,
        state: stateCtrl.text,
        pinCode: pinCtrl.text,
      );
      await _load();
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.background,
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _openCreateProject,
        backgroundColor: AppColors.primaryBlue,
        foregroundColor: AppColors.white,
        icon: const Icon(Icons.add_business_outlined),
        label: const Text('New Project'),
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 88),
          children: [
            const Text(
              'Real Estate Projects',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
            ),
            const SizedBox(height: 12),
            if (_error != null)
              AppBanner(tone: BannerTone.error, message: _error!),
            if (_loading)
              const SkeletonBox(height: 90)
            else if (_projects.isEmpty)
              const EmptyStateCard(
                icon: Icons.apartment_outlined,
                title: 'No projects yet',
                description: 'Create your first real estate project here or via the Web Admin portal.',
              )
            else
              ..._projects.map(
                (p) => Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: AppCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            ProjectShowcaseMedia(
                              api: widget.api,
                              projectType: p.projectType,
                              width: 68,
                              height: 68,
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Row(
                                    children: [
                                      Expanded(
                                        child: Text(
                                          '${p.name} (${p.code})',
                                          style: const TextStyle(
                                            fontSize: 15,
                                            fontWeight: FontWeight.w700,
                                          ),
                                        ),
                                      ),
                                      AppBadge(
                                        label: formatStatusLabel(p.status),
                                        tone: BadgeTone.primary,
                                      ),
                                    ],
                                  ),
                                  const SizedBox(height: 4),
                                  Text(
                                    '${p.address}, ${p.city} · Progress ${p.constructionProgressPercent.toStringAsFixed(0)}%',
                                    style: const TextStyle(
                                      fontSize: 12.5,
                                      color: AppColors.secondaryText,
                                    ),
                                  ),
                                  const SizedBox(height: 8),
                                  AnimatedProgressBar(
                                    percent: p.constructionProgressPercent,
                                    height: 7,
                                  ),
                                ],
                              ),
                            ),
                          ],
                        ),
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

class _AdminConstructionSection extends StatefulWidget {
  const _AdminConstructionSection({required this.api});

  final ApiClient api;

  @override
  State<_AdminConstructionSection> createState() =>
      _AdminConstructionSectionState();
}

class _AdminConstructionSectionState extends State<_AdminConstructionSection> {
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
      final rows = await widget.api.listConstructionUpdates();
      if (mounted) setState(() => _updates = rows);
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _review(ConstructionUpdateItem upd, bool approve) async {
    try {
      await widget.api.reviewConstructionUpdate(
        upd.id,
        approve: approve,
        publish: approve,
        reviewNotes: approve
            ? 'Verified by administrator on mobile'
            : 'Rejected during inspection review',
      );
      await _load();
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          const Text(
            'Site Progress & Photo Approvals',
            style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 12),
          if (_error != null)
            AppBanner(tone: BannerTone.error, message: _error!),
          if (_loading)
            const SkeletonBox(height: 110)
          else if (_updates.isEmpty)
            const EmptyStateCard(
              icon: Icons.construction_outlined,
              title: 'No site updates submitted',
              description:
                  'Construction updates and site inspection photos submitted by your team appear here.',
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
                        'Date: ${formatDate(u.updateDate)} · ${u.progressPercent.toStringAsFixed(0)}% progress',
                        style: const TextStyle(
                          fontSize: 12,
                          color: AppColors.secondaryText,
                        ),
                      ),
                      const SizedBox(height: 8),
                      Text(u.description, style: const TextStyle(fontSize: 12.5)),
                      if (u.mediaItems.isNotEmpty) ...[
                        const SizedBox(height: 10),
                        SizedBox(
                          height: 110,
                          child: ListView.separated(
                            scrollDirection: Axis.horizontal,
                            itemCount: u.mediaItems.length,
                            separatorBuilder: (_, _) => const SizedBox(width: 8),
                            itemBuilder: (_, idx) => ProtectedNetworkImage(
                              api: widget.api,
                              mediaId: u.mediaItems[idx].id,
                              width: 140,
                              height: 110,
                            ),
                          ),
                        ),
                      ],
                      if (u.approvalStatus == 'PENDING_APPROVAL') ...[
                        const SizedBox(height: 12),
                        Row(
                          children: [
                            Expanded(
                              child: OutlinedButton(
                                onPressed: () => _review(u, false),
                                child: const Text('Reject'),
                              ),
                            ),
                            const SizedBox(width: 10),
                            Expanded(
                              child: ElevatedButton(
                                onPressed: () => _review(u, true),
                                child: const Text('Approve & Publish'),
                              ),
                            ),
                          ],
                        ),
                      ],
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

class _AdminAlertsSection extends StatefulWidget {
  const _AdminAlertsSection({required this.api});

  final ApiClient api;

  @override
  State<_AdminAlertsSection> createState() => _AdminAlertsSectionState();
}

class _AdminAlertsSectionState extends State<_AdminAlertsSection> {
  List<BookingItem> _priceExceptions = const [];
  List<AdminNotificationMobile> _aiNotifications = const [];
  AdminDashboardSummary? _summary;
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
        widget.api.getAdminDashboardSummary(),
        widget.api.listBookings(status: 'PENDING_APPROVAL', pageSize: 50),
      ]);
      List<AdminNotificationMobile> aiNotes = const [];
      try {
        final noteRes = await widget.api.listAiNotifications(limit: 20);
        aiNotes = noteRes.items;
      } catch (_) {
        // Non-blocking fallback when testing non-AI flows
      }
      if (!mounted) return;
      final summary = results[0] as AdminDashboardSummary;
      final pending = (results[1] as PaginatedList<BookingItem>).items;
      setState(() {
        _summary = summary;
        _priceExceptions = pending.where((b) => b.hasPriceException).toList();
        _aiNotifications = aiNotes;
      });
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final hasAnyAlert =
        (_summary?.overdueFollowUps ?? 0) > 0 ||
        _priceExceptions.isNotEmpty ||
        _aiNotifications.isNotEmpty;

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text(
                'CRM & AI Alerts',
                style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
              ),
              TextButton(
                onPressed: () {
                  Navigator.of(context).push<void>(
                    MaterialPageRoute<void>(
                      builder: (_) => AdminAiCenterScreen(
                        api: widget.api,
                        initialTab: 3,
                      ),
                    ),
                  );
                },
                child: const Text('AI Alert Center'),
              ),
            ],
          ),
          const SizedBox(height: 12),
          if (_error != null)
            AppBanner(tone: BannerTone.error, message: _error!),
          if (_loading)
            const SkeletonBox(height: 110)
          else ...[
            if (_aiNotifications.isNotEmpty)
              ..._aiNotifications.map(
                (n) => Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: AppBanner(
                    tone: n.severity == 'HIGH'
                        ? BannerTone.error
                        : BannerTone.warning,
                    title: n.title,
                    message: n.message,
                  ),
                ),
              ),
            if ((_summary?.overdueFollowUps ?? 0) > 0) ...[
              AppBanner(
                tone: BannerTone.warning,
                title: 'Overdue Sales Follow-Ups',
                message:
                    '${_summary!.overdueFollowUps} active lead(s) have missed scheduled follow-up deadlines.',
              ),
              const SizedBox(height: 10),
            ],
            if (_priceExceptions.isNotEmpty)
              ..._priceExceptions.map(
                (bk) => Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: AppBanner(
                    tone: BannerTone.warning,
                    title: 'Price Mismatch Alert — ${bk.bookingReference}',
                    message:
                        'Approved ${formatINR(bk.approvedTotalPriceSnapshot)} vs Proposed ${formatINR(bk.proposedPrice)} (${formatINR(bk.priceVarianceAmount)}). Open Bookings tab to review.',
                  ),
                ),
              ),
            if (!hasAnyAlert)
              const EmptyStateCard(
                icon: Icons.notifications_none_outlined,
                title: 'No Pending Alerts',
                badgeText: 'All Systems Active',
                description:
                    'Booking price discrepancies, overdue follow-ups, and AI call intelligence notifications appear here in real time.',
              ),
          ],
        ],
      ),
    );
  }
}

class _CreateEmployeeSheet extends StatefulWidget {
  const _CreateEmployeeSheet({required this.api});

  final ApiClient api;

  @override
  State<_CreateEmployeeSheet> createState() => _CreateEmployeeSheetState();
}

class _CreateEmployeeSheetState extends State<_CreateEmployeeSheet> {
  final _formKey = GlobalKey<FormState>();
  final _nameCtrl = TextEditingController();
  final _emailCtrl = TextEditingController();
  final _phoneCtrl = TextEditingController();
  String _role = 'SALESPERSON';
  bool _saving = false;
  String? _error;

  @override
  void dispose() {
    _nameCtrl.dispose();
    _emailCtrl.dispose();
    _phoneCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    setState(() => _error = null);
    if (!(_formKey.currentState?.validate() ?? false)) return;

    setState(() => _saving = true);
    try {
      final result = await widget.api.createEmployee(
        fullName: _nameCtrl.text,
        email: _emailCtrl.text,
        phone: _phoneCtrl.text,
        role: _role,
      );
      if (mounted) Navigator.of(context).pop(result);
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } catch (_) {
      if (mounted) setState(() => _error = 'Failed to create employee.');
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final bottomInset = MediaQuery.of(context).viewInsets.bottom;

    return Padding(
      padding: EdgeInsets.fromLTRB(20, 20, 20, 20 + bottomInset),
      child: SingleChildScrollView(
        child: Form(
          key: _formKey,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Text(
                'Add Employee',
                style: TextStyle(
                  fontSize: 18,
                  fontWeight: FontWeight.w700,
                  color: AppColors.primaryText,
                ),
              ),
              const SizedBox(height: 4),
              const Text(
                'Creates a pending employee account with single-use activation.',
                style: TextStyle(fontSize: 12.5, color: AppColors.secondaryText),
              ),
              if (_error != null) ...[
                const SizedBox(height: 12),
                AppBanner(tone: BannerTone.error, message: _error!),
              ],
              const SizedBox(height: 16),
              TextFormField(
                controller: _nameCtrl,
                decoration: const InputDecoration(labelText: 'Full name'),
                validator: (v) =>
                    (v == null || v.trim().length < 2) ? 'Required' : null,
              ),
              const SizedBox(height: 12),
              TextFormField(
                controller: _emailCtrl,
                keyboardType: TextInputType.emailAddress,
                decoration: const InputDecoration(labelText: 'Work email'),
                validator: (v) => (v == null || !v.contains('@'))
                    ? 'Enter valid email'
                    : null,
              ),
              const SizedBox(height: 12),
              TextFormField(
                controller: _phoneCtrl,
                keyboardType: TextInputType.phone,
                decoration: const InputDecoration(
                  labelText: 'Phone (optional)',
                ),
              ),
              const SizedBox(height: 12),
              DropdownButtonFormField<String>(
                initialValue: _role,
                decoration: const InputDecoration(labelText: 'Role'),
                items: const [
                  DropdownMenuItem(
                    value: 'SALESPERSON',
                    child: Text('SALESPERSON'),
                  ),
                  DropdownMenuItem(value: 'ADMIN', child: Text('ADMIN')),
                ],
                onChanged: (value) {
                  if (value != null) setState(() => _role = value);
                },
              ),
              const SizedBox(height: 18),
              ElevatedButton(
                onPressed: _saving ? null : _submit,
                child: Text(_saving ? 'Creating...' : 'Create Employee'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
