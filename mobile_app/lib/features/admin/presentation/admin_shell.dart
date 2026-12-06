import 'package:material_ui/material_ui.dart';

import '../../../core/models/auth_models.dart';
import '../../../core/models/crm_models.dart';
import '../../../core/network/api_client.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/utils/formatters.dart';
import '../../../shared/widgets/app_widgets.dart';
import '../../auth/auth_controller.dart';
import 'admin_bookings_tab.dart';
import 'admin_inventory_tab.dart';
import 'admin_leads_tab.dart';
import 'admin_more_tab.dart';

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

  AdminDashboardSummary? _summary;
  List<EmployeeItem>? _employees;
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _loadOverview();
  }

  Future<void> _loadOverview() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        widget.authController.api.listEmployees(),
        widget.authController.api.getAdminDashboardSummary(),
      ]);
      if (!mounted) return;
      setState(() {
        _employees = results[0] as List<EmployeeItem>;
        _summary = results[1] as AdminDashboardSummary;
      });
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } catch (_) {
      if (mounted) setState(() => _error = 'Unable to load admin dashboard.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _loadEmployeesOnly() async {
    try {
      final list = await widget.authController.api.listEmployees();
      if (mounted) setState(() => _employees = list);
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    }
  }

  void _openMore(AdminMoreSection section) {
    openAdminMoreDestination(
      context,
      section: section,
      user: widget.user,
      authController: widget.authController,
      employees: _employees,
      loadingEmployees: _loading,
      employeeError: _error,
      onRefreshEmployees: _loadEmployeesOnly,
    );
  }

  @override
  Widget build(BuildContext context) {
    final user = widget.user;
    final api = widget.authController.api;

    final pages = [
      _AdminOverviewTab(
        user: user,
        summary: _summary,
        employees: _employees,
        loading: _loading,
        error: _error,
        onRefresh: _loadOverview,
        onGoToTab: (idx) => setState(() => _selectedIndex = idx),
        onOpenMore: _openMore,
      ),
      AdminInventoryTab(api: api),
      AdminLeadsTab(api: api),
      AdminBookingsTab(api: api),
      AdminMoreTab(
        user: user,
        authController: widget.authController,
        employees: _employees,
        loadingEmployees: _loading,
        employeeError: _error,
        onRefreshEmployees: _loadEmployeesOnly,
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
        child: AnimatedSwitcher(
          duration: const Duration(milliseconds: 180),
          child: KeyedSubtree(
            key: ValueKey(_selectedIndex),
            child: pages[_selectedIndex],
          ),
        ),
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
              icon: Icon(Icons.apartment_outlined),
              selectedIcon: Icon(Icons.apartment),
              label: 'Inventory',
            ),
            NavigationDestination(
              icon: Icon(Icons.people_outline),
              selectedIcon: Icon(Icons.people),
              label: 'Leads',
            ),
            NavigationDestination(
              icon: Icon(Icons.assignment_turned_in_outlined),
              selectedIcon: Icon(Icons.assignment_turned_in),
              label: 'Bookings',
            ),
            NavigationDestination(
              icon: Icon(Icons.grid_view_outlined),
              selectedIcon: Icon(Icons.grid_view),
              label: 'More',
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
    required this.summary,
    required this.employees,
    required this.loading,
    required this.error,
    required this.onRefresh,
    required this.onGoToTab,
    required this.onOpenMore,
  });

  final AuthenticatedUser user;
  final AdminDashboardSummary? summary;
  final List<EmployeeItem>? employees;
  final bool loading;
  final String? error;
  final Future<void> Function() onRefresh;
  final void Function(int) onGoToTab;
  final void Function(AdminMoreSection) onOpenMore;

  @override
  Widget build(BuildContext context) {
    final totalEmp = employees?.length ?? 0;
    final activeEmp =
        employees?.where((e) => e.status == 'ACTIVE').length ?? 0;
    final pendingEmp =
        employees?.where((e) => e.status == 'PENDING_ACTIVATION').length ?? 0;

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
                  label: 'Builder Executive View',
                  tone: BadgeTone.primary,
                ),
                const SizedBox(height: 10),
                Text(
                  user.displayName,
                  style: const TextStyle(
                    fontSize: 20,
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
          const SizedBox(height: 16),
          if (error != null) ...[
            AppBanner(
              tone: BannerTone.error,
              message: error!,
              action: TextButton(onPressed: onRefresh, child: const Text('Retry')),
            ),
            const SizedBox(height: 16),
          ],
          if (loading)
            const Column(
              children: [
                SkeletonBox(height: 92),
                SizedBox(height: 12),
                SkeletonBox(height: 92),
              ],
            )
          else ...[
            if ((summary?.pendingBookingApprovals ?? 0) > 0) ...[
              AppBanner(
                tone: BannerTone.warning,
                title: 'Booking Approvals Waiting',
                message:
                    '${summary!.pendingBookingApprovals} booking request(s) pending review (${formatINRCompact(summary!.pendingBookingValueInr)}).',
                action: TextButton(
                  onPressed: () => onGoToTab(3),
                  child: const Text('Review'),
                ),
              ),
              const SizedBox(height: 14),
            ],
            Row(
              children: [
                Expanded(
                  child: _kpiTile(
                    label: 'Projects',
                    value: '${summary?.totalProjects ?? 0}',
                    sub: '${summary?.publishedProjects ?? 0} published',
                    onTap: () => onOpenMore(AdminMoreSection.projects),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: _kpiTile(
                    label: 'Available Units',
                    value: '${summary?.availableUnits ?? 0}',
                    sub: 'of ${summary?.totalUnits ?? 0} total',
                    onTap: () => onGoToTab(1),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: _kpiTile(
                    label: 'Booked & Sold',
                    value:
                        '${(summary?.bookedUnits ?? 0) + (summary?.soldUnits ?? 0)}',
                    sub: formatINRCompact(summary?.bookedPropertyValueInr),
                    onTap: () => onGoToTab(1),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: _kpiTile(
                    label: 'Active Leads',
                    value: '${summary?.activeLeads ?? 0}',
                    sub: '${summary?.overdueFollowUps ?? 0} overdue',
                    onTap: () => onGoToTab(2),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            AppCard(
              child: Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text(
                          'Booked Property Value vs Collected',
                          style: TextStyle(
                            fontSize: 12.5,
                            color: AppColors.secondaryText,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          '${formatINRCompact(summary?.bookedPropertyValueInr)} booked · ${formatINR(summary?.collectedRevenueInr)} collected',
                          style: const TextStyle(
                            fontSize: 14,
                            fontWeight: FontWeight.w700,
                            color: AppColors.primaryText,
                          ),
                        ),
                      ],
                    ),
                  ),
                  TextButton(
                    onPressed: () => onOpenMore(AdminMoreSection.construction),
                    child: const Text('Site Logs'),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 12),
            AppCard(
              child: Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text(
                          'Workforce Overview',
                          style: TextStyle(
                            fontSize: 15,
                            fontWeight: FontWeight.w600,
                            color: AppColors.primaryText,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          '$totalEmp staff · $activeEmp active · $pendingEmp pending',
                          style: const TextStyle(
                            fontSize: 12.5,
                            color: AppColors.secondaryText,
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 10),
                  OutlinedButton(
                    onPressed: () => onOpenMore(AdminMoreSection.employees),
                    child: const Text('Manage'),
                  ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _kpiTile({
    required String label,
    required String value,
    required String sub,
    required VoidCallback onTap,
  }) {
    return InkWell(
      borderRadius: BorderRadius.circular(AppRadius.md),
      onTap: onTap,
      child: AppCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              label,
              style: const TextStyle(
                fontSize: 12.5,
                fontWeight: FontWeight.w500,
                color: AppColors.secondaryText,
              ),
            ),
            const SizedBox(height: 6),
            Text(
              value,
              style: const TextStyle(
                fontSize: 22,
                fontWeight: FontWeight.w700,
                color: AppColors.primaryText,
              ),
            ),
            const SizedBox(height: 2),
            Text(
              sub,
              style: const TextStyle(
                fontSize: 11.5,
                color: AppColors.secondaryText,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
