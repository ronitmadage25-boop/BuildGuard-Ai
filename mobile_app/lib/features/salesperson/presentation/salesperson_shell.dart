import 'package:material_ui/material_ui.dart';

import '../../../core/models/auth_models.dart';
import '../../../core/theme/app_colors.dart';
import '../../../shared/widgets/app_widgets.dart';
import '../../../shared/widgets/profile_tab_view.dart';
import '../../auth/auth_controller.dart';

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

  @override
  Widget build(BuildContext context) {
    final user = widget.user;

    final pages = [
      _SalesHomeTab(
        user: user,
        onNavigateTab: (idx) => setState(() => _selectedIndex = idx),
      ),
      const _SalesLeadsTab(),
      const _SalesInventoryTab(),
      const _SalesCallingTab(),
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
            child: AppBadge(label: 'SALESPERSON', tone: BadgeTone.primary),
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
              icon: Icon(Icons.phone_outlined),
              selectedIcon: Icon(Icons.phone),
              label: 'Calling',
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

class _SalesHomeTab extends StatelessWidget {
  const _SalesHomeTab({
    required this.user,
    required this.onNavigateTab,
  });

  final AuthenticatedUser user;
  final void Function(int) onNavigateTab;

  @override
  Widget build(BuildContext context) {
    return ListView(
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
        EmptyStateCard(
          icon: Icons.people_outline,
          title: 'Assigned Leads',
          badgeText: 'Phase 4 — Not Implemented Yet',
          description:
              'View customers assigned to you, capture budgets and BHK preferences, and update deal stages once the CRM module is enabled.',
          action: OutlinedButton(
            onPressed: () => onNavigateTab(1),
            child: const Text('Open Leads Section'),
          ),
        ),
        const SizedBox(height: 12),
        const EmptyStateCard(
          icon: Icons.event_available_outlined,
          title: 'Follow-Ups & Site Visits',
          badgeText: 'Phase 4 — Not Implemented Yet',
          description:
              'Scheduled customer callbacks, site visit check-ins, and follow-up outcome notes will appear here after Phase 4 CRM rollout.',
        ),
      ],
    );
  }
}

class _SalesLeadsTab extends StatelessWidget {
  const _SalesLeadsTab();

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: const [
        EmptyStateCard(
          icon: Icons.people_outline,
          title: 'Assigned Leads Workspace',
          badgeText: 'Phase 4 — Not Implemented Yet',
          description:
              'Assigned buyer leads, new walk-in customer registration, requirements capture, and booking submissions are scheduled for Phase 4. Access to unassigned leads or peer records remains restricted.',
        ),
        SizedBox(height: 12),
        EmptyStateCard(
          icon: Icons.schedule_outlined,
          title: 'Follow-Up Queue',
          badgeText: 'Phase 4 — Not Implemented Yet',
          description:
              'Your pending customer follow-up reminders and site visit logs will sync here automatically once CRM endpoints are enabled.',
        ),
      ],
    );
  }
}

class _SalesInventoryTab extends StatelessWidget {
  const _SalesInventoryTab();

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: const [
        EmptyStateCard(
          icon: Icons.apartment_outlined,
          title: 'Property Inventory & Approved Prices',
          badgeText: 'Phase 4 — Not Implemented Yet',
          description:
              'Browse available projects, towers, floors, flats, and builder-approved prices (strictly read-only for salespersons) once inventory management is implemented in Phase 4.',
        ),
      ],
    );
  }
}

class _SalesCallingTab extends StatelessWidget {
  const _SalesCallingTab();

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
