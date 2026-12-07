import 'package:material_ui/material_ui.dart';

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
      final stats = await widget.authController.api.getSalespersonDashboardStats();
      if (mounted) setState(() => _stats = stats);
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

  @override
  Widget build(BuildContext context) {
    final user = widget.user;
    final api = widget.authController.api;

    final pages = [
      _SalesHomeTab(
        user: user,
        api: api,
        stats: _stats,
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
    required this.loading,
    required this.error,
    required this.onRefresh,
    required this.onNavigateTab,
    required this.onOpenMore,
  });

  final AuthenticatedUser user;
  final ApiClient api;
  final SalespersonStatsSummary? stats;
  final bool loading;
  final String? error;
  final Future<void> Function() onRefresh;
  final void Function(int) onNavigateTab;
  final void Function(SalesMoreSection) onOpenMore;

  @override
  Widget build(BuildContext context) {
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
                  label: 'Salesperson Workspace',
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
            Row(
              children: [
                Expanded(
                  child: _statCard(
                    'Assigned Leads',
                    '${stats?.assignedLeadsTotal ?? 0}',
                    '${stats?.activeLeads ?? 0} active · ${stats?.convertedLeads ?? 0} won',
                    () => onNavigateTab(1),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: _statCard(
                    'Follow-Ups',
                    '${stats?.upcomingFollowUps ?? 0}',
                    '${stats?.overdueFollowUps ?? 0} overdue',
                    () => onNavigateTab(1),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: _statCard(
                    'Booking Requests',
                    '${stats?.pendingBookings ?? 0}',
                    '${stats?.approvedBookings ?? 0} approved',
                    () => onNavigateTab(3),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: _statCard(
                    'Booked Value',
                    formatINRCompact(stats?.bookedPropertyValueInr),
                    'Approved flat value',
                    () => onNavigateTab(3),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 14),
            AppCard(
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  const Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Site Construction & Photos',
                          style: TextStyle(
                            fontSize: 14.5,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                        SizedBox(height: 2),
                        Text(
                          'Upload site photos for assigned projects',
                          style: TextStyle(
                            fontSize: 12,
                            color: AppColors.secondaryText,
                          ),
                        ),
                      ],
                    ),
                  ),
                  OutlinedButton(
                    onPressed: () => onOpenMore(SalesMoreSection.construction),
                    child: const Text('Open'),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 10),
            AppCard(
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  const Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'New Buyer Onboarding',
                          style: TextStyle(
                            fontSize: 14.5,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                        SizedBox(height: 2),
                        Text(
                          'Register a prospect and optionally call immediately',
                          style: TextStyle(
                            fontSize: 12,
                            color: AppColors.secondaryText,
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 8),
                  ElevatedButton.icon(
                    onPressed: () => openSalesCustomerFlow(
                      context,
                      api: api,
                      onCustomerSaved: (_) => onRefresh(),
                      onCallCompletedOrStarted: () => onRefresh(),
                    ),
                    icon: const Icon(Icons.person_add_outlined, size: 17),
                    label: const Text('Add Customer'),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 10),
            AppCard(
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  const Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Business Calling',
                          style: TextStyle(
                            fontSize: 14.5,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                        SizedBox(height: 2),
                        Text(
                          'Dial your customers on office network & view logs',
                          style: TextStyle(
                            fontSize: 12,
                            color: AppColors.secondaryText,
                          ),
                        ),
                      ],
                    ),
                  ),
                  OutlinedButton(
                    onPressed: () => onOpenMore(SalesMoreSection.calling),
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

  Widget _statCard(
    String title,
    String value,
    String sub,
    VoidCallback onTap,
  ) {
    return InkWell(
      borderRadius: BorderRadius.circular(AppRadius.md),
      onTap: onTap,
      child: AppCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              title,
              style: const TextStyle(
                fontSize: 12.5,
                color: AppColors.secondaryText,
              ),
            ),
            const SizedBox(height: 6),
            Text(
              value,
              style: const TextStyle(
                fontSize: 20,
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
