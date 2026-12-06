import 'package:flutter/services.dart';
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

enum AdminMoreSection { employees, projects, construction, alerts, profile }

class AdminMoreTab extends StatefulWidget {
  const AdminMoreTab({
    super.key,
    required this.user,
    required this.authController,
    required this.employees,
    required this.loadingEmployees,
    required this.employeeError,
    required this.onRefreshEmployees,
    this.initialSection = AdminMoreSection.employees,
  });

  final AuthenticatedUser user;
  final AuthController authController;
  final List<EmployeeItem>? employees;
  final bool loadingEmployees;
  final String? employeeError;
  final Future<void> Function() onRefreshEmployees;
  final AdminMoreSection initialSection;

  @override
  State<AdminMoreTab> createState() => _AdminMoreTabState();
}

class _AdminMoreTabState extends State<AdminMoreTab> {
  late AdminMoreSection _section;

  @override
  void initState() {
    super.initState();
    _section = widget.initialSection;
  }

  @override
  void didUpdateWidget(covariant AdminMoreTab oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.initialSection != widget.initialSection) {
      _section = widget.initialSection;
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Container(
          width: double.infinity,
          decoration: const BoxDecoration(
            color: AppColors.white,
            border: Border(bottom: BorderSide(color: AppColors.border)),
          ),
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
          child: SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                _chip('Employees', AdminMoreSection.employees),
                const SizedBox(width: 8),
                _chip('Projects', AdminMoreSection.projects),
                const SizedBox(width: 8),
                _chip('Construction', AdminMoreSection.construction),
                const SizedBox(width: 8),
                _chip('Alerts', AdminMoreSection.alerts),
                const SizedBox(width: 8),
                _chip('Profile', AdminMoreSection.profile),
              ],
            ),
          ),
        ),
        Expanded(
          child: switch (_section) {
            AdminMoreSection.employees => _AdminEmployeesSection(
                api: widget.authController.api,
                employees: widget.employees,
                loading: widget.loadingEmployees,
                error: widget.employeeError,
                onRefresh: widget.onRefreshEmployees,
              ),
            AdminMoreSection.projects =>
              _AdminProjectsSection(api: widget.authController.api),
            AdminMoreSection.construction =>
              _AdminConstructionSection(api: widget.authController.api),
            AdminMoreSection.alerts =>
              _AdminAlertsSection(api: widget.authController.api),
            AdminMoreSection.profile => ProfileTabView(
                user: widget.user,
                authController: widget.authController,
              ),
          },
        ),
      ],
    );
  }

  Widget _chip(String label, AdminMoreSection target) {
    return ChoiceChip(
      label: Text(label),
      selected: _section == target,
      onSelected: (_) => setState(() => _section = target),
    );
  }
}

class _AdminEmployeesSection extends StatefulWidget {
  const _AdminEmployeesSection({
    required this.api,
    required this.employees,
    required this.loading,
    required this.error,
    required this.onRefresh,
  });

  final ApiClient api;
  final List<EmployeeItem>? employees;
  final bool loading;
  final String? error;
  final Future<void> Function() onRefresh;

  @override
  State<_AdminEmployeesSection> createState() => _AdminEmployeesSectionState();
}

class _AdminEmployeesSectionState extends State<_AdminEmployeesSection> {
  String _statusFilter = 'ALL';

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
      await widget.onRefresh();
      if (!mounted) return;
      await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('Employee Provisioned'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                '${created.employee.fullName} (${created.employee.email}) created as ${created.employee.role}.',
                style: const TextStyle(fontSize: 13),
              ),
              if (created.activationToken != null) ...[
                const SizedBox(height: 12),
                const Text(
                  'One-time Activation Token (Dev):',
                  style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
                ),
                const SizedBox(height: 6),
                Container(
                  padding: const EdgeInsets.all(10),
                  decoration: BoxDecoration(
                    color: AppColors.softBlue,
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: const Color(0xFFBFDBFE)),
                  ),
                  child: SelectableText(
                    created.activationToken!,
                    style: const TextStyle(fontSize: 12),
                  ),
                ),
              ],
            ],
          ),
          actions: [
            if (created.activationToken != null)
              TextButton(
                onPressed: () {
                  Clipboard.setData(
                    ClipboardData(text: created.activationToken!),
                  );
                  Navigator.of(ctx).pop();
                },
                child: const Text('Copy & Close'),
              ),
            TextButton(
              onPressed: () => Navigator.of(ctx).pop(),
              child: const Text('Done'),
            ),
          ],
        ),
      );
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
      await widget.onRefresh();
    } on ApiException catch (err) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(err.message)));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final filtered = (widget.employees ?? const <EmployeeItem>[]).where((e) {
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
        onRefresh: widget.onRefresh,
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
            if (widget.error != null)
              AppBanner(
                tone: BannerTone.error,
                message: widget.error!,
                action: TextButton(
                  onPressed: widget.onRefresh,
                  child: const Text('Retry'),
                ),
              )
            else if (widget.loading)
              const SkeletonBox(height: 90)
            else if (filtered.isEmpty)
              const EmptyStateCard(
                icon: Icons.people_outline,
                title: 'No employees found',
                description: 'Add administrators or salespersons for your company.',
              )
            else
              ...filtered.map(
                (emp) => Padding(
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
                            AppBadge(
                              label: emp.role,
                              tone: emp.role == 'ADMIN'
                                  ? BadgeTone.navy
                                  : BadgeTone.primary,
                            ),
                          ],
                        ),
                        const SizedBox(height: 10),
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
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
                            TextButton(
                              onPressed: () => _toggleStatus(emp),
                              child: Text(
                                emp.status == 'DISABLED' ? 'Activate' : 'Disable',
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
                ),
              ),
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
      if (!mounted) return;
      final summary = results[0] as AdminDashboardSummary;
      final pending = (results[1] as PaginatedList<BookingItem>).items;
      setState(() {
        _summary = summary;
        _priceExceptions = pending.where((b) => b.hasPriceException).toList();
      });
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } finally {
      if (mounted) setState(() => _loading = false);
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
            'CRM & Integrity Alerts',
            style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 12),
          if (_error != null)
            AppBanner(tone: BannerTone.error, message: _error!),
          if (_loading)
            const SkeletonBox(height: 110)
          else ...[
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
              )
            else
              const EmptyStateCard(
                icon: Icons.notifications_none_outlined,
                title: 'No Pending Price Exceptions',
                badgeText: 'Phases 5–6 Calling AI Pending',
                description:
                    'Booking price discrepancies and overdue follow-up alerts appear here in real time. AI call-transcript alerts activate in Phase 6.',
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
