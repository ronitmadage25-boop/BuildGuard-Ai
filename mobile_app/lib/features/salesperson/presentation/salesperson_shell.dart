import 'package:material_ui/material_ui.dart';

import '../../../core/config/brand_config.dart';
import '../../../core/models/auth_models.dart';
import '../../../core/models/crm_models.dart';
import '../../../core/network/api_client.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/utils/formatters.dart';
import '../../../shared/widgets/app_widgets.dart';
import '../../auth/auth_controller.dart';
import 'salesperson_bookings_tab.dart';
import 'salesperson_customer_sheet.dart';
import 'salesperson_inventory_tab.dart';
import 'salesperson_leads_tab.dart';
import 'salesperson_more_tab.dart';

class SalespersonShell extends StatefulWidget {
  const SalespersonShell({
    super.key,
    required this.user,
    required this.authController,
  });

  final AuthenticatedUser user;
  final AuthController authController;

  @override
  State<SalespersonShell> createState() => _SalespersonShellState();
}

class _SalespersonShellState extends State<SalespersonShell> {
  int _selectedIndex = 0;

  SalespersonStatsSummary? _stats;
  List<LeadItem> _upcomingTasks = const [];
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _loadStats();
  }

  Future<void> _loadStats() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        widget.authController.api.getSalespersonDashboardStats(),
        widget.authController.api.listLeads(pageSize: 8),
      ]);
      if (!mounted) return;
      final stats = results[0] as SalespersonStatsSummary;
      final leads = (results[1] as PaginatedList<LeadItem>).items;
      setState(() {
        _stats = stats;
        _upcomingTasks = leads
            .where((l) => !['CONVERTED', 'LOST'].contains(l.status))
            .take(4)
            .toList();
      });
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } catch (_) {
      if (mounted) setState(() => _error = 'Unable to load dashboard stats.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _openMore(SalesMoreSection section) {
    openSalesMoreDestination(
      context,
      section: section,
      user: widget.user,
      authController: widget.authController,
    );
  }

  void _showFollowUpNotifications() {
    final overdue = _stats?.overdueFollowUps ?? 0;
    final upcoming = _stats?.upcomingFollowUps ?? 0;
    showModalBottomSheet<void>(
      context: context,
      backgroundColor: AppColors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(22)),
      ),
      builder: (ctx) => Padding(
        padding: const EdgeInsets.fromLTRB(20, 18, 20, 24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Container(
                  width: 36,
                  height: 36,
                  decoration: BoxDecoration(
                    color: AppColors.softBlue,
                    borderRadius: BorderRadius.circular(10),
                  ),
                  child: const Icon(
                    Icons.notifications_outlined,
                    size: 19,
                    color: AppColors.primaryBlue,
                  ),
                ),
                const SizedBox(width: 10),
                const Expanded(
                  child: Text(
                    'Follow-Ups & Reminders',
                    style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 14),
            AppBanner(
              tone: overdue > 0 ? BannerTone.warning : BannerTone.info,
              title: overdue > 0
                  ? '$overdue Overdue Follow-Up(s)'
                  : '$upcoming Upcoming Follow-Up(s)',
              message:
                  'Review scheduled callbacks and site visits inside Assigned Leads.',
            ),
            const SizedBox(height: 14),
            ElevatedButton(
              onPressed: () {
                Navigator.of(ctx).pop();
                setState(() => _selectedIndex = 1);
              },
              child: const Text('Go to Leads & Follow-Ups'),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final user = widget.user;
    final api = widget.authController.api;
    final alertCount =
        (_stats?.overdueFollowUps ?? 0) + (_stats?.upcomingFollowUps ?? 0);

    final pages = [
      _SalesHomeTab(
        user: user,
        api: api,
        stats: _stats,
        tasks: _upcomingTasks,
        loading: _loading,
        error: _error,
        onRefresh: _loadStats,
        onNavigateTab: (idx) => setState(() => _selectedIndex = idx),
        onOpenMore: _openMore,
      ),
      SalespersonLeadsTab(api: api),
      SalespersonInventoryTab(
        api: api,
        onBookingCreated: () {
          _loadStats();
          setState(() => _selectedIndex = 3);
        },
      ),
      SalespersonBookingsTab(api: api),
      SalespersonMoreTab(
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
            tooltip: 'Follow-ups & Alerts',
            onPressed: _showFollowUpNotifications,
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
            child: AppBadge(label: 'SALESPERSON', tone: BadgeTone.primary),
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
              icon: Icon(Icons.home_outlined),
              selectedIcon: Icon(Icons.home),
              label: 'Home',
            ),
            NavigationDestination(
              icon: Icon(Icons.people_outline),
              selectedIcon: Icon(Icons.people),
              label: 'Leads',
            ),
            NavigationDestination(
              icon: Icon(Icons.apartment_outlined),
              selectedIcon: Icon(Icons.apartment),
              label: 'Inventory',
            ),
            NavigationDestination(
              icon: Icon(Icons.assignment_outlined),
              selectedIcon: Icon(Icons.assignment),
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

class _SalesHomeTab extends StatelessWidget {
  const _SalesHomeTab({
    required this.user,
    required this.api,
    required this.stats,
    required this.tasks,
    required this.loading,
    required this.error,
    required this.onRefresh,
    required this.onNavigateTab,
    required this.onOpenMore,
  });

  final AuthenticatedUser user;
  final ApiClient api;
  final SalespersonStatsSummary? stats;
  final List<LeadItem> tasks;
  final bool loading;
  final String? error;
  final Future<void> Function() onRefresh;
  final void Function(int) onNavigateTab;
  final void Function(SalesMoreSection) onOpenMore;

  String _greeting() {
    final hour = DateTime.now().hour;
    if (hour < 12) return 'Good Morning';
    if (hour < 17) return 'Good Afternoon';
    return 'Good Evening';
  }

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: onRefresh,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          StaggeredEntrance(
            delayIndex: 0,
            child: Row(
              children: [
                MonogramAvatar(name: user.displayName, size: 46),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '${_greeting()}, ${user.displayName}',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                          fontSize: 18,
                          fontWeight: FontWeight.w800,
                          color: AppColors.primaryText,
                          letterSpacing: -0.3,
                        ),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        user.profile?.designation?.isNotEmpty == true
                            ? user.profile!.designation!
                            : 'Sales Executive · ${user.company.name}',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                          fontSize: 12.5,
                          color: AppColors.secondaryText,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 16),
          StaggeredEntrance(
            delayIndex: 1,
            child: Container(
              decoration: BoxDecoration(
                gradient: AppColors.primaryCardGradient,
                borderRadius: BorderRadius.circular(AppRadius.lg),
                boxShadow: AppColors.elevatedShadows,
              ),
              clipBehavior: Clip.antiAlias,
              child: Stack(
                children: [
                  Positioned(
                    right: -12,
                    top: -12,
                    bottom: -12,
                    width: 145,
                    child: Opacity(
                      opacity: 0.16,
                      child: Image.asset(
                        'assets/images/property_residential.jpg',
                        fit: BoxFit.cover,
                        errorBuilder: (_, _, _) => const SizedBox.shrink(),
                      ),
                    ),
                  ),
                  Padding(
                    padding: const EdgeInsets.all(20),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Container(
                              padding: const EdgeInsets.symmetric(
                                horizontal: 10,
                                vertical: 4,
                              ),
                              decoration: BoxDecoration(
                                color: Colors.white.withValues(alpha: 0.16),
                                borderRadius: BorderRadius.circular(999),
                              ),
                              child: const Text(
                                'Sales Pipeline Overview',
                                style: TextStyle(
                                  fontSize: 11,
                                  fontWeight: FontWeight.w600,
                                  color: AppColors.white,
                                ),
                              ),
                            ),
                            const Icon(
                              Icons.trending_up_rounded,
                              color: Color(0xFF93C5FD),
                              size: 20,
                            ),
                          ],
                        ),
                        const SizedBox(height: 14),
                        const Text(
                          'Approved Booked Value',
                          style: TextStyle(
                            fontSize: 12,
                            color: Color(0xFFDBEAFE),
                          ),
                        ),
                        const SizedBox(height: 2),
                        Text(
                          formatINRCompact(stats?.bookedPropertyValueInr ?? 0),
                          style: const TextStyle(
                            fontSize: 28,
                            fontWeight: FontWeight.w800,
                            color: AppColors.white,
                            letterSpacing: -0.6,
                          ),
                        ),
                        const SizedBox(height: 8),
                        Text(
                          '${stats?.approvedBookings ?? 0} approved bookings · ${stats?.activeLeads ?? 0} active prospects',
                          style: const TextStyle(
                            fontSize: 12,
                            color: Color(0xFFDBEAFE),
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
            const SizedBox(height: 14),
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
            if ((stats?.overdueFollowUps ?? 0) > 0) ...[
              AppBanner(
                tone: BannerTone.warning,
                title: 'Overdue Follow-Ups',
                message:
                    'You have ${stats!.overdueFollowUps} overdue lead follow-up(s) requiring attention.',
                action: TextButton(
                  onPressed: () => onNavigateTab(1),
                  child: const Text('Open'),
                ),
              ),
              const SizedBox(height: 12),
            ],
            StaggeredEntrance(
              delayIndex: 2,
              child: Row(
                children: [
                  Expanded(
                    child: _statCard(
                      'Assigned Leads',
                      stats?.assignedLeadsTotal ?? 0,
                      '${stats?.activeLeads ?? 0} active · ${stats?.convertedLeads ?? 0} won',
                      Icons.people_outline,
                      AppColors.primaryBlue,
                      () => onNavigateTab(1),
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: _statCard(
                      'Follow-Ups',
                      stats?.upcomingFollowUps ?? 0,
                      '${stats?.overdueFollowUps ?? 0} overdue',
                      Icons.event_available_outlined,
                      AppColors.warning,
                      () => onNavigateTab(1),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 12),
            StaggeredEntrance(
              delayIndex: 3,
              child: Row(
                children: [
                  Expanded(
                    child: _statCard(
                      'Booking Requests',
                      stats?.pendingBookings ?? 0,
                      '${stats?.approvedBookings ?? 0} approved',
                      Icons.assignment_turned_in_outlined,
                      AppColors.success,
                      () => onNavigateTab(3),
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: _statCardText(
                      'Collected',
                      formatINRCompact(stats?.collectedRevenueInr ?? 0),
                      'Booking receipts',
                      Icons.account_balance_wallet_outlined,
                      AppColors.deepNavy,
                      () => onNavigateTab(3),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 20),
            const Text(
              'Quick Actions',
              style: TextStyle(
                fontSize: 15,
                fontWeight: FontWeight.w700,
                color: AppColors.primaryText,
              ),
            ),
            const SizedBox(height: 10),
            StaggeredEntrance(
              delayIndex: 4,
              child: Row(
                children: [
                  Expanded(
                    child: _quickActionTile(
                      icon: Icons.person_add_outlined,
                      label: 'Add Customer',
                      subtitle: 'Capture buyer',
                      bgColor: AppColors.softBlue,
                      iconColor: AppColors.primaryBlue,
                      onTap: () => openSalesCustomerFlow(
                        context,
                        api: api,
                        onCustomerSaved: (_) => onRefresh(),
                        onCallCompletedOrStarted: () =>
                            onOpenMore(SalesMoreSection.calling),
                      ),
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: _quickActionTile(
                      icon: Icons.dialpad,
                      label: 'Quick Call',
                      subtitle: 'Dial & record',
                      bgColor: AppColors.softSuccess,
                      iconColor: AppColors.success,
                      onTap: () => openQuickNewNumberCallFlow(
                        context,
                        api: api,
                        onCustomerSaved: (_) => onRefresh(),
                        onCallCreated: () =>
                            onOpenMore(SalesMoreSection.calling),
                      ),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 10),
            StaggeredEntrance(
              delayIndex: 4,
              child: Row(
                children: [
                  Expanded(
                    child: _quickActionTile(
                      icon: Icons.phone_in_talk_outlined,
                      label: 'Business Calling',
                      subtitle: 'Verified office line',
                      bgColor: AppColors.softNavy,
                      iconColor: AppColors.deepNavy,
                      onTap: () => onOpenMore(SalesMoreSection.calling),
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: _quickActionTile(
                      icon: Icons.apartment_outlined,
                      label: 'View Inventory',
                      subtitle: 'Approved flat rates',
                      bgColor: AppColors.softWarning,
                      iconColor: const Color(0xFFB45309),
                      onTap: () => onNavigateTab(2),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 20),
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                const Text(
                  'Active Follow-Up Queue',
                  style: TextStyle(
                    fontSize: 15,
                    fontWeight: FontWeight.w700,
                    color: AppColors.primaryText,
                  ),
                ),
                TextButton(
                  onPressed: () => onNavigateTab(1),
                  child: const Text('See All'),
                ),
              ],
            ),
            if (tasks.isEmpty)
              const EmptyStateCard(
                icon: Icons.task_alt_outlined,
                title: 'No open tasks right now',
                description:
                    'Add a new customer or review your pipeline under Leads.',
              )
            else
              ...tasks.map(
                (lead) => Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: AppCard(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 14,
                      vertical: 12,
                    ),
                    child: InkWell(
                      onTap: () => onNavigateTab(1),
                      child: Row(
                        children: [
                          Container(
                            width: 36,
                            height: 36,
                            decoration: BoxDecoration(
                              color: lead.priority == 'HIGH'
                                  ? AppColors.softError
                                  : AppColors.softBlue,
                              borderRadius: BorderRadius.circular(10),
                            ),
                            child: Icon(
                              Icons.schedule_outlined,
                              size: 18,
                              color: lead.priority == 'HIGH'
                                  ? AppColors.error
                                  : AppColors.primaryBlue,
                            ),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  lead.notes?.isNotEmpty == true
                                      ? lead.notes!
                                      : '${formatStatusLabel(lead.status)} Prospect Follow-Up',
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(
                                    fontSize: 13.5,
                                    fontWeight: FontWeight.w600,
                                    color: AppColors.primaryText,
                                  ),
                                ),
                                const SizedBox(height: 2),
                                Text(
                                  lead.nextFollowUpAt != null
                                      ? 'Due ${formatDateTime(lead.nextFollowUpAt)}'
                                      : 'Stage: ${formatStatusLabel(lead.status)}',
                                  style: const TextStyle(
                                    fontSize: 11.5,
                                    color: AppColors.secondaryText,
                                  ),
                                ),
                              ],
                            ),
                          ),
                          AppBadge(
                            label: formatStatusLabel(lead.priority),
                            tone: lead.priority == 'HIGH'
                                ? BadgeTone.error
                                : BadgeTone.primary,
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
          ],
        ],
      ),
    );
  }

  Widget _statCard(
    String label,
    int numericValue,
    String caption,
    IconData icon,
    Color tint,
    VoidCallback onTap,
  ) {
    return Material(
      color: AppColors.white,
      borderRadius: BorderRadius.circular(AppRadius.md),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(AppRadius.md),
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
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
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
                  const Icon(
                    Icons.arrow_forward_ios,
                    size: 12,
                    color: AppColors.secondaryText,
                  ),
                ],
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
              AnimatedCounterText(
                value: numericValue,
                style: const TextStyle(
                  fontSize: 22,
                  fontWeight: FontWeight.w800,
                  color: AppColors.primaryText,
                ),
              ),
              const SizedBox(height: 4),
              Text(
                caption,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  fontSize: 11,
                  color: AppColors.secondaryText,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _statCardText(
    String label,
    String valueText,
    String caption,
    IconData icon,
    Color tint,
    VoidCallback onTap,
  ) {
    return Material(
      color: AppColors.white,
      borderRadius: BorderRadius.circular(AppRadius.md),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(AppRadius.md),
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
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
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
                  const Icon(
                    Icons.arrow_forward_ios,
                    size: 12,
                    color: AppColors.secondaryText,
                  ),
                ],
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
                valueText,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  fontSize: 20,
                  fontWeight: FontWeight.w800,
                  color: AppColors.primaryText,
                ),
              ),
              const SizedBox(height: 4),
              Text(
                caption,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  fontSize: 11,
                  color: AppColors.secondaryText,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _quickActionTile({
    required IconData icon,
    required String label,
    required String subtitle,
    required Color bgColor,
    required Color iconColor,
    required VoidCallback onTap,
  }) {
    return Material(
      color: AppColors.white,
      borderRadius: BorderRadius.circular(AppRadius.md),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(AppRadius.md),
        child: Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(AppRadius.md),
            border: Border.all(color: AppColors.border),
            boxShadow: AppColors.cardShadows,
          ),
          child: Row(
            children: [
              Container(
                width: 40,
                height: 40,
                decoration: BoxDecoration(
                  color: bgColor,
                  borderRadius: BorderRadius.circular(11),
                ),
                child: Icon(icon, size: 20, color: iconColor),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      label,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        fontSize: 13.5,
                        fontWeight: FontWeight.w700,
                        color: AppColors.primaryText,
                      ),
                    ),
                    Text(
                      subtitle,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        fontSize: 11,
                        color: AppColors.secondaryText,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
