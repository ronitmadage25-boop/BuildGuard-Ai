import 'package:material_ui/material_ui.dart';

import '../../../core/config/brand_config.dart';
import '../../../core/models/ai_models.dart';
import '../../../core/models/auth_models.dart';
import '../../../core/models/crm_models.dart';
import '../../../core/network/api_client.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/utils/formatters.dart';
import '../../../shared/widgets/app_widgets.dart';
import '../../../shared/widgets/mobile_analytics_charts.dart';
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
  UnifiedIntelligenceOverviewMobile? _aiOverview;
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
      UnifiedIntelligenceOverviewMobile? aiOv;
      try {
        aiOv = await widget.authController.api.getAiIntelligenceOverview();
      } catch (_) {
        // Optional AI summary degrades cleanly without breaking CRM overview
      }
      if (!mounted) return;
      setState(() {
        _employees = results[0] as List<EmployeeItem>;
        _summary = results[1] as AdminDashboardSummary;
        _aiOverview = aiOv;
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
    final alertCount = (_summary?.pendingBookingApprovals ?? 0) +
        (_summary?.overdueFollowUps ?? 0) +
        (_aiOverview?.unreadNotificationsCount ?? 0);

    final pages = [
      _AdminOverviewTab(
        user: user,
        summary: _summary,
        aiOverview: _aiOverview,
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
            const BrandLogoMark(
              size: 32,
              variant: BrandMarkVariant.corporateShield,
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    AppBrandConfig.productName,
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
        actions: [
          IconButton(
            tooltip: 'Alerts',
            onPressed: () => _openMore(AdminMoreSection.alerts),
            icon: Stack(
              clipBehavior: Clip.none,
              children: [
                const Icon(Icons.notifications_outlined, size: 22),
                if (alertCount > 0)
                  Positioned(
                    right: -2,
                    top: -2,
                    child: Container(
                      width: 9,
                      height: 9,
                      decoration: const BoxDecoration(
                        color: AppColors.error,
                        shape: BoxShape.circle,
                      ),
                    ),
                  ),
              ],
            ),
          ),
          const Padding(
            padding: EdgeInsets.only(right: 14),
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
          boxShadow: [
            BoxShadow(
              color: Color(0x0A0F172A),
              blurRadius: 10,
              offset: Offset(0, -2),
            ),
          ],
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
    this.aiOverview,
    required this.employees,
    required this.loading,
    required this.error,
    required this.onRefresh,
    required this.onGoToTab,
    required this.onOpenMore,
  });

  final AuthenticatedUser user;
  final AdminDashboardSummary? summary;
  final UnifiedIntelligenceOverviewMobile? aiOverview;
  final List<EmployeeItem>? employees;
  final bool loading;
  final String? error;
  final Future<void> Function() onRefresh;
  final void Function(int) onGoToTab;
  final void Function(AdminMoreSection) onOpenMore;

  String _greeting() {
    final hour = DateTime.now().hour;
    if (hour < 12) return 'Good Morning';
    if (hour < 17) return 'Good Afternoon';
    return 'Good Evening';
  }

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
          StaggeredEntrance(
            delayIndex: 0,
            child: Container(
              decoration: BoxDecoration(
                gradient: AppColors.navyHeaderGradient,
                borderRadius: BorderRadius.circular(AppRadius.lg),
                boxShadow: AppColors.elevatedShadows,
              ),
              clipBehavior: Clip.antiAlias,
              child: Stack(
                children: [
                  Positioned(
                    right: -10,
                    top: -10,
                    bottom: -10,
                    width: 135,
                    child: Opacity(
                      opacity: 0.16,
                      child: Image.asset(
                        'assets/images/hero_residence.jpg',
                        fit: BoxFit.cover,
                        errorBuilder: (_, _, _) => const SizedBox.shrink(),
                      ),
                    ),
                  ),
                  Padding(
                    padding: const EdgeInsets.all(18),
                    child: Row(
                      children: [
                        MonogramAvatar(
                          name: user.displayName,
                          size: 48,
                          backgroundColor: const Color(0xFF1E3A8A),
                          foregroundColor: AppColors.white,
                        ),
                        const SizedBox(width: 14),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const AppBadge(
                                label: 'Builder Executive View',
                                tone: BadgeTone.primary,
                              ),
                              const SizedBox(height: 8),
                              Text(
                                '${_greeting()}, ${user.displayName}',
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(
                                  fontSize: 18,
                                  fontWeight: FontWeight.w800,
                                  color: AppColors.white,
                                ),
                              ),
                              const SizedBox(height: 2),
                              Text(
                                '${user.company.name} · ${user.email}',
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(
                                  fontSize: 12,
                                  color: Color(0xFFCBD5E1),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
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
            StaggeredEntrance(
              delayIndex: 1,
              child: Row(
                children: [
                  Expanded(
                    child: _kpiTile(
                      label: 'Projects',
                      value: '${summary?.totalProjects ?? 0}',
                      sub: '${summary?.publishedProjects ?? 0} published',
                      icon: Icons.domain_outlined,
                      tint: AppColors.primaryBlue,
                      onTap: () => onOpenMore(AdminMoreSection.projects),
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: _kpiTile(
                      label: 'Available Units',
                      value: '${summary?.availableUnits ?? 0}',
                      sub: 'of ${summary?.totalUnits ?? 0} total',
                      icon: Icons.apartment_outlined,
                      tint: AppColors.success,
                      onTap: () => onGoToTab(1),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 12),
            StaggeredEntrance(
              delayIndex: 2,
              child: Row(
                children: [
                  Expanded(
                    child: _kpiTile(
                      label: 'Booked & Sold',
                      value:
                          '${(summary?.bookedUnits ?? 0) + (summary?.soldUnits ?? 0)}',
                      sub: formatINRCompact(summary?.bookedPropertyValueInr),
                      icon: Icons.verified_outlined,
                      tint: AppColors.deepNavy,
                      onTap: () => onGoToTab(3),
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: _kpiTile(
                      label: 'Active Leads',
                      value: '${summary?.activeLeads ?? 0}',
                      sub: '${summary?.overdueFollowUps ?? 0} overdue',
                      icon: Icons.people_outline,
                      tint: AppColors.warning,
                      onTap: () => onGoToTab(2),
                    ),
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
            const SizedBox(height: 14),
            StaggeredEntrance(
              delayIndex: 3,
              child: AppCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        const Text(
                          'Unit Availability Mix',
                          style: TextStyle(
                            fontSize: 14.5,
                            fontWeight: FontWeight.w700,
                            color: AppColors.primaryText,
                          ),
                        ),
                        Text(
                          '${summary?.totalUnits ?? 0} Units',
                          style: const TextStyle(
                            fontSize: 12,
                            fontWeight: FontWeight.w600,
                            color: AppColors.primaryBlue,
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    MobileInventoryDonutChart(
                      totalUnits: summary?.totalUnits ?? 0,
                      slices: [
                        InventoryStatusSlice(
                          label: 'Available',
                          count: summary?.availableUnits ?? 0,
                          color: AppColors.success,
                        ),
                        InventoryStatusSlice(
                          label: 'On Hold',
                          count: summary?.onHoldUnits ?? 0,
                          color: AppColors.warning,
                        ),
                        InventoryStatusSlice(
                          label: 'Reserved',
                          count: summary?.reservedUnits ?? 0,
                          color: AppColors.brightBlue,
                        ),
                        InventoryStatusSlice(
                          label: 'Booked',
                          count: summary?.bookedUnits ?? 0,
                          color: AppColors.deepNavy,
                        ),
                        InventoryStatusSlice(
                          label: 'Sold',
                          count: summary?.soldUnits ?? 0,
                          color: const Color(0xFF94A3B8),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 12),
            StaggeredEntrance(
              delayIndex: 4,
              child: AppCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      'Lead Pipeline Stage Distribution',
                      style: TextStyle(
                        fontSize: 14.5,
                        fontWeight: FontWeight.w700,
                        color: AppColors.primaryText,
                      ),
                    ),
                    const SizedBox(height: 12),
                    MobileLeadFunnelBarChart(
                      counts: summary?.leadsByStatus ?? const {},
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 12),
            AppCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Text(
                        'Construction Portfolio Progress',
                        style: TextStyle(
                          fontSize: 14,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      Text(
                        '${(summary?.averageConstructionProgressPercent ?? 0).toStringAsFixed(0)}%',
                        style: const TextStyle(
                          fontSize: 14,
                          fontWeight: FontWeight.w800,
                          color: AppColors.primaryBlue,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  AnimatedProgressBar(
                    percent: summary?.averageConstructionProgressPercent ?? 0,
                  ),
                  const SizedBox(height: 10),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Expanded(
                        child: Text(
                          '${formatINRCompact(summary?.bookedPropertyValueInr)} booked · ${formatINR(summary?.collectedRevenueInr)} collected',
                          style: const TextStyle(
                            fontSize: 12,
                            color: AppColors.secondaryText,
                          ),
                        ),
                      ),
                      TextButton(
                        onPressed: () =>
                            onOpenMore(AdminMoreSection.construction),
                        child: const Text('Site Logs'),
                      ),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(height: 12),
            AppCard(
              color: const Color(0xFFFFFBEB),
              borderColor: const Color(0xFFFDE68A),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Container(
                        width: 40,
                        height: 40,
                        decoration: BoxDecoration(
                          color: AppColors.deepNavy,
                          borderRadius: BorderRadius.circular(10),
                        ),
                        child: const Icon(
                          Icons.auto_awesome_outlined,
                          size: 20,
                          color: AppColors.white,
                        ),
                      ),
                      const SizedBox(width: 12),
                      const Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              'AI Insights',
                              style: TextStyle(
                                fontSize: 14,
                                fontWeight: FontWeight.w700,
                                color: AppColors.primaryText,
                              ),
                            ),
                            Text(
                              'Understand conversations & protect pricing',
                              style: TextStyle(
                                fontSize: 12,
                                color: AppColors.secondaryText,
                              ),
                            ),
                          ],
                        ),
                      ),
                      TextButton(
                        onPressed: () =>
                            onOpenMore(AdminMoreSection.aiCenter),
                        child: const Text('Open'),
                      ),
                    ],
                  ),
                  if (aiOverview != null) ...[
                    const SizedBox(height: 10),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Text(
                          'Awaiting: ${aiOverview!.awaitingAnalysisRecordings}',
                          style: const TextStyle(fontSize: 11.5),
                        ),
                        Text(
                          'Pending Reviews: ${aiOverview!.pendingReviews}',
                          style: const TextStyle(
                            fontSize: 11.5,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                        Text(
                          'High: ${aiOverview!.highPriorityFindings} · Price: ${aiOverview!.priceDiscrepancyCount}',
                          style: const TextStyle(
                            fontSize: 11.5,
                            fontWeight: FontWeight.w600,
                            color: AppColors.error,
                          ),
                        ),
                      ],
                    ),
                  ],
                ],
              ),
            ),
            const SizedBox(height: 12),
            AppCard(
              color: AppColors.softBlue,
              borderColor: const Color(0xFFBFDBFE),
              child: Row(
                children: [
                  Container(
                    width: 40,
                    height: 40,
                    decoration: BoxDecoration(
                      color: AppColors.primaryBlue,
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: const Icon(
                      Icons.phone_in_talk_outlined,
                      size: 20,
                      color: AppColors.white,
                    ),
                  ),
                  const SizedBox(width: 12),
                  const Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Calls & Compliance',
                          style: TextStyle(
                            fontSize: 14,
                            fontWeight: FontWeight.w700,
                            color: AppColors.primaryText,
                          ),
                        ),
                        Text(
                          'Review team call recordings and conversation insights.',
                          style: TextStyle(
                            fontSize: 12,
                            color: AppColors.secondaryText,
                          ),
                        ),
                      ],
                    ),
                  ),
                  ElevatedButton(
                    style: ElevatedButton.styleFrom(
                      minimumSize: const Size(0, 38),
                    ),
                    onPressed: () => onOpenMore(AdminMoreSection.calls),
                    child: const Text('Open'),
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
    required IconData icon,
    required Color tint,
    required VoidCallback onTap,
  }) {
    return Material(
      color: AppColors.white,
      borderRadius: BorderRadius.circular(AppRadius.md),
      child: InkWell(
        borderRadius: BorderRadius.circular(AppRadius.md),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(AppRadius.md),
            border: Border.all(color: AppColors.border),
            boxShadow: AppColors.cardShadows,
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                width: 30,
                height: 30,
                decoration: BoxDecoration(
                  color: tint.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Icon(icon, size: 17, color: tint),
              ),
              const SizedBox(height: 10),
              Text(
                label,
                style: const TextStyle(
                  fontSize: 12,
                  fontWeight: FontWeight.w500,
                  color: AppColors.secondaryText,
                ),
              ),
              const SizedBox(height: 4),
              Text(
                value,
                style: const TextStyle(
                  fontSize: 22,
                  fontWeight: FontWeight.w800,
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
      ),
    );
  }
}
