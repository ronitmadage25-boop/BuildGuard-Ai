import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../../core/models/auth_models.dart';
import '../../../core/network/api_client.dart';
import '../../../core/theme/app_colors.dart';
import '../../../shared/widgets/app_widgets.dart';
import '../../../shared/widgets/profile_tab_view.dart';
import '../../auth/auth_controller.dart';

class AdminShell extends StatefulWidget {
  const AdminShell({
    super.key,
    required this.user,
    required this.authController,
  });

  final AuthenticatedUser user;
  final AuthController authController;

  @override
  State<AdminShell> createState() => _AdminShellState();
}

class _AdminShellState extends State<AdminShell> {
  int _selectedIndex = 0;
  List<EmployeeItem>? _employees;
  bool _loadingEmployees = true;
  String? _employeeError;
  String _statusFilter = 'ALL';

  @override
  void initState() {
    super.initState();
    _loadEmployees();
  }

  Future<void> _loadEmployees() async {
    setState(() {
      _loadingEmployees = true;
      _employeeError = null;
    });
    try {
      final list = await widget.authController.api.listEmployees();
      if (mounted) {
        setState(() {
          _employees = list;
          _loadingEmployees = false;
        });
      }
    } on ApiException catch (err) {
      if (mounted) {
        setState(() {
          _employeeError = err.message;
          _loadingEmployees = false;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _employeeError = 'Unable to load employees.';
          _loadingEmployees = false;
        });
      }
    }
  }

  Future<void> _openCreateEmployeeSheet() async {
    final created = await showModalBottomSheet<EmployeeCreateResult>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (ctx) => _CreateEmployeeSheet(
        api: widget.authController.api,
      ),
    );

    if (created != null && mounted) {
      await _loadEmployees();
      if (!mounted) return;
      await _showActivationTokenDialog(created);
    }
  }

  Future<void> _showActivationTokenDialog(EmployeeCreateResult result) async {
    await showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Employee Provisioned'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '${result.employee.fullName} (${result.employee.email}) created as ${result.employee.role}.',
              style: const TextStyle(fontSize: 13),
            ),
            if (result.activationToken != null) ...[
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
                  result.activationToken!,
                  style: const TextStyle(fontSize: 12),
                ),
              ),
            ],
          ],
        ),
        actions: [
          if (result.activationToken != null)
            TextButton(
              onPressed: () {
                Clipboard.setData(ClipboardData(text: result.activationToken!));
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

  Future<void> _toggleEmployeeStatus(EmployeeItem emp) async {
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
      await widget.authController.api.updateEmployeeStatus(
        employeeId: emp.id,
        status: nextStatus,
      );
      await _loadEmployees();
    } on ApiException catch (err) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(err.message)),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final user = widget.user;

    final pages = [
      _AdminOverviewTab(
        user: user,
        employees: _employees,
        loading: _loadingEmployees,
        error: _employeeError,
        onRefresh: _loadEmployees,
        onGoToEmployees: () => setState(() => _selectedIndex = 1),
      ),
      _AdminEmployeesTab(
        currentUser: user,
        employees: _employees,
        loading: _loadingEmployees,
        error: _employeeError,
        statusFilter: _statusFilter,
        onFilterChanged: (value) => setState(() => _statusFilter = value),
        onRefresh: _loadEmployees,
        onCreatePressed: _openCreateEmployeeSheet,
        onToggleStatus: _toggleEmployeeStatus,
      ),
      const _AdminNotificationsTab(),
      ProfileTabView(
        user: user,
        authController: widget.authController,
      ),
    ];

    return Scaffold(
      appBar: AppBar(
        bottom: PreferredSize(
          preferredSize: const Size.fromHeight(1),
          child: Container(height: 1, color: AppColors.border),
        ),
        title: Row(
          children: [
            const BrandLogoMark(size: 32),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'BuildGuard AI',
                    style: TextStyle(
                      fontSize: 15,
                      fontWeight: FontWeight.w700,
                      color: AppColors.primaryText,
                    ),
                  ),
                  Text(
                    user.company.name,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      fontSize: 11.5,
                      color: AppColors.secondaryText,
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
        actions: const [
          Padding(
            padding: EdgeInsets.only(right: 16),
            child: AppBadge(label: 'ADMIN', tone: BadgeTone.navy),
          ),
        ],
      ),
      body: SafeArea(
        child: pages[_selectedIndex],
      ),
      bottomNavigationBar: Container(
        decoration: const BoxDecoration(
          border: Border(top: BorderSide(color: AppColors.border)),
        ),
        child: NavigationBar(
          selectedIndex: _selectedIndex,
          onDestinationSelected: (index) =>
              setState(() => _selectedIndex = index),
          destinations: const [
            NavigationDestination(
              icon: Icon(Icons.dashboard_outlined),
              selectedIcon: Icon(Icons.dashboard),
              label: 'Overview',
            ),
            NavigationDestination(
              icon: Icon(Icons.people_outline),
              selectedIcon: Icon(Icons.people),
              label: 'Employees',
            ),
            NavigationDestination(
              icon: Icon(Icons.notifications_outlined),
              selectedIcon: Icon(Icons.notifications),
              label: 'Alerts',
            ),
            NavigationDestination(
              icon: Icon(Icons.person_outline),
              selectedIcon: Icon(Icons.person),
              label: 'Profile',
            ),
          ],
        ),
      ),
    );
  }
}

class _AdminOverviewTab extends StatelessWidget {
  const _AdminOverviewTab({
    required this.user,
    required this.employees,
    required this.loading,
    required this.error,
    required this.onRefresh,
    required this.onGoToEmployees,
  });

  final AuthenticatedUser user;
  final List<EmployeeItem>? employees;
  final bool loading;
  final String? error;
  final Future<void> Function() onRefresh;
  final VoidCallback onGoToEmployees;

  @override
  Widget build(BuildContext context) {
    final total = employees?.length ?? 0;
    final active =
        employees?.where((e) => e.status == 'ACTIVE').length ?? 0;
    final pending =
        employees?.where((e) => e.status == 'PENDING_ACTIVATION').length ?? 0;
    final disabled =
        employees?.where((e) => e.status == 'DISABLED').length ?? 0;

    return RefreshIndicator(
      onRefresh: onRefresh,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Container(
            padding: const EdgeInsets.all(18),
            decoration: BoxDecoration(
              color: AppColors.midnightNavy,
              borderRadius: BorderRadius.circular(AppRadius.md),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const AppBadge(
                  label: 'Admin Mobile Command',
                  tone: BadgeTone.primary,
                ),
                const SizedBox(height: 10),
                Text(
                  user.displayName,
                  style: const TextStyle(
                    fontSize: 19,
                    fontWeight: FontWeight.w700,
                    color: AppColors.white,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  '${user.company.name} · ${user.email}',
                  style: const TextStyle(
                    fontSize: 12.5,
                    color: Color(0xFFCBD5E1),
                  ),
                ),
              ],
            ),
          ),
          if (error != null) ...[
            const SizedBox(height: 14),
            AppBanner(
              tone: BannerTone.error,
              message: error!,
              action: TextButton(
                onPressed: onRefresh,
                child: const Text('Retry'),
              ),
            ),
          ],
          const SizedBox(height: 16),
          const Text(
            'Workforce Overview',
            style: TextStyle(
              fontSize: 14,
              fontWeight: FontWeight.w600,
              color: AppColors.primaryText,
            ),
          ),
          const SizedBox(height: 10),
          GridView.count(
            crossAxisCount: 2,
            mainAxisSpacing: 10,
            crossAxisSpacing: 10,
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            childAspectRatio: 1.6,
            children: [
              _StatTile(
                label: 'Total Staff',
                value: '$total',
                loading: loading && employees == null,
                accent: AppColors.primaryBlue,
              ),
              _StatTile(
                label: 'Active',
                value: '$active',
                loading: loading && employees == null,
                accent: AppColors.success,
              ),
              _StatTile(
                label: 'Pending',
                value: '$pending',
                loading: loading && employees == null,
                accent: AppColors.warning,
              ),
              _StatTile(
                label: 'Disabled',
                value: '$disabled',
                loading: loading && employees == null,
                accent: AppColors.error,
              ),
            ],
          ),
          const SizedBox(height: 14),
          ElevatedButton.icon(
            onPressed: onGoToEmployees,
            icon: const Icon(Icons.manage_accounts_outlined, size: 18),
            label: const Text('Manage Employees'),
          ),
          const SizedBox(height: 18),
          const EmptyStateCard(
            icon: Icons.apartment_outlined,
            title: 'Inventory, Bookings & AI Modules',
            badgeText: 'Phases 4–6 Scheduled',
            description:
                'Property inventory, approved flat pricing, booking approvals, business calling, and AI mismatch alerts will connect here as backend modules launch.',
          ),
        ],
      ),
    );
  }
}

class _StatTile extends StatelessWidget {
  const _StatTile({
    required this.label,
    required this.value,
    required this.loading,
    required this.accent,
  });

  final String label;
  final String value;
  final bool loading;
  final Color accent;

  @override
  Widget build(BuildContext context) {
    return AppCard(
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Row(
            children: [
              Container(
                width: 8,
                height: 8,
                decoration: BoxDecoration(color: accent, shape: BoxShape.circle),
              ),
              const SizedBox(width: 6),
              Text(
                label,
                style: const TextStyle(
                  fontSize: 12,
                  color: AppColors.secondaryText,
                  fontWeight: FontWeight.w500,
                ),
              ),
            ],
          ),
          if (loading)
            const SkeletonBox(width: 48, height: 24)
          else
            Text(
              value,
              style: const TextStyle(
                fontSize: 22,
                fontWeight: FontWeight.w700,
                color: AppColors.primaryText,
              ),
            ),
        ],
      ),
    );
  }
}

class _AdminEmployeesTab extends StatelessWidget {
  const _AdminEmployeesTab({
    required this.currentUser,
    required this.employees,
    required this.loading,
    required this.error,
    required this.statusFilter,
    required this.onFilterChanged,
    required this.onRefresh,
    required this.onCreatePressed,
    required this.onToggleStatus,
  });

  final AuthenticatedUser currentUser;
  final List<EmployeeItem>? employees;
  final bool loading;
  final String? error;
  final String statusFilter;
  final void Function(String) onFilterChanged;
  final Future<void> Function() onRefresh;
  final VoidCallback onCreatePressed;
  final Future<void> Function(EmployeeItem) onToggleStatus;

  @override
  Widget build(BuildContext context) {
    final filtered = (employees ?? []).where((e) {
      if (statusFilter == 'ALL') return true;
      return e.status == statusFilter;
    }).toList();

    return RefreshIndicator(
      onRefresh: onRefresh,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text(
                'Company Employees',
                style: TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w700,
                  color: AppColors.primaryText,
                ),
              ),
              ElevatedButton.icon(
                onPressed: onCreatePressed,
                style: ElevatedButton.styleFrom(
                  minimumSize: const Size(0, 40),
                  padding: const EdgeInsets.symmetric(horizontal: 14),
                ),
                icon: const Icon(Icons.person_add_outlined, size: 17),
                label: const Text('Add'),
              ),
            ],
          ),
          const SizedBox(height: 12),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                for (final item in const [
                  ('ALL', 'All'),
                  ('ACTIVE', 'Active'),
                  ('PENDING_ACTIVATION', 'Pending'),
                  ('DISABLED', 'Disabled'),
                ])
                  Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ChoiceChip(
                      label: Text(item.$2),
                      selected: statusFilter == item.$1,
                      onSelected: (_) => onFilterChanged(item.$1),
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(height: 12),
          if (error != null)
            AppBanner(tone: BannerTone.error, message: error!)
          else if (loading && employees == null)
            const Column(
              children: [
                AppCard(child: SkeletonBox(height: 60)),
                SizedBox(height: 10),
                AppCard(child: SkeletonBox(height: 60)),
              ],
            )
          else if (filtered.isEmpty)
            const EmptyStateCard(
              icon: Icons.people_outline,
              title: 'No employees found',
              description: 'Try another filter or add a new employee.',
            )
          else
            for (final emp in filtered) ...[
              AppCard(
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
                                  fontSize: 14.5,
                                  fontWeight: FontWeight.w600,
                                  color: AppColors.primaryText,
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
                          label: emp.status,
                          tone: emp.status == 'ACTIVE'
                              ? BadgeTone.success
                              : emp.status == 'DISABLED'
                                  ? BadgeTone.error
                                  : BadgeTone.warning,
                        ),
                        if (emp.id == currentUser.id)
                          const Text(
                            'Current session',
                            style: TextStyle(
                              fontSize: 12,
                              color: AppColors.secondaryText,
                            ),
                          )
                        else
                          TextButton(
                            onPressed: () => onToggleStatus(emp),
                            child: Text(
                              emp.status == 'DISABLED' ? 'Activate' : 'Disable',
                              style: TextStyle(
                                fontWeight: FontWeight.w600,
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
              const SizedBox(height: 10),
            ],
        ],
      ),
    );
  }
}

class _AdminNotificationsTab extends StatelessWidget {
  const _AdminNotificationsTab();

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: const [
        EmptyStateCard(
          icon: Icons.notifications_none_outlined,
          title: 'Notifications & Integrity Alerts Foundation',
          badgeText: 'Phase 5–6 Scheduled',
          description:
              'Real-time WebSocket notifications for booking approvals and AI-flagged potential price mismatches (e.g., quoted price above approved flat price) will appear here once calling and AI analysis are connected.',
        ),
      ],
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
