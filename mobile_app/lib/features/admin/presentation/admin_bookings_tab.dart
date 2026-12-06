import 'package:material_ui/material_ui.dart';

import '../../../core/models/auth_models.dart';
import '../../../core/models/crm_models.dart';
import '../../../core/network/api_client.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/utils/formatters.dart';
import '../../../shared/widgets/app_widgets.dart';

class AdminBookingsTab extends StatefulWidget {
  const AdminBookingsTab({super.key, required this.api});

  final ApiClient api;

  @override
  State<AdminBookingsTab> createState() => _AdminBookingsTabState();
}

class _AdminBookingsTabState extends State<AdminBookingsTab> {
  String _statusFilter = 'PENDING_APPROVAL';
  List<BookingItem> _bookings = const [];
  List<CustomerItem> _customers = const [];
  List<PropertyUnitItem> _units = const [];
  List<EmployeeItem> _employees = const [];
  bool _loading = true;
  bool _expiring = false;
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
        widget.api.listBookings(
          status: _statusFilter == 'ALL' ? null : _statusFilter,
          pageSize: 50,
        ),
        widget.api.listCustomers(pageSize: 100),
        widget.api.listProperties(pageSize: 100),
        widget.api.listEmployees(),
      ]);
      if (!mounted) return;
      setState(() {
        _bookings = (results[0] as PaginatedList<BookingItem>).items;
        _customers = (results[1] as PaginatedList<CustomerItem>).items;
        _units = (results[2] as PaginatedList<PropertyUnitItem>).items;
        _employees = results[3] as List<EmployeeItem>;
      });
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } catch (_) {
      if (mounted) setState(() => _error = 'Unable to load booking requests.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _expireStale() async {
    setState(() => _expiring = true);
    try {
      final count = await widget.api.expireStaleBookings();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            count > 0
                ? '$count expired hold(s) released back to AVAILABLE.'
                : 'No stale reservations found.',
          ),
        ),
      );
      await _load();
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } finally {
      if (mounted) setState(() => _expiring = false);
    }
  }

  Future<void> _approveBooking(BookingItem booking) async {
    var authorizeException = false;
    final remarksCtrl = TextEditingController();
    final approved = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => AlertDialog(
          title: Text('Approve ${booking.bookingReference}?'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Official Snapshot: ${formatINR(booking.approvedTotalPriceSnapshot)}',
                  style: const TextStyle(fontSize: 13),
                ),
                const SizedBox(height: 4),
                Text(
                  'Proposed Price: ${formatINR(booking.proposedPrice)}',
                  style: const TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                if (booking.hasPriceException) ...[
                  const SizedBox(height: 10),
                  AppBanner(
                    tone: BannerTone.warning,
                    title: 'Price Mismatch Detected',
                    message:
                        'Variance: ${formatINR(booking.priceVarianceAmount)}. Check authorization below to approve.',
                  ),
                  CheckboxListTile(
                    contentPadding: EdgeInsets.zero,
                    value: authorizeException,
                    onChanged: (v) =>
                        setDialogState(() => authorizeException = v ?? false),
                    title: const Text(
                      'Explicitly authorize price exception',
                      style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600),
                    ),
                  ),
                ],
                const SizedBox(height: 10),
                TextField(
                  controller: remarksCtrl,
                  decoration: const InputDecoration(
                    labelText: 'Review Remarks (Optional)',
                  ),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(ctx).pop(false),
              child: const Text('Cancel'),
            ),
            ElevatedButton(
              onPressed: (booking.hasPriceException && !authorizeException)
                  ? null
                  : () => Navigator.of(ctx).pop(true),
              child: const Text('Approve'),
            ),
          ],
        ),
      ),
    );

    if (approved != true || !mounted) return;
    try {
      await widget.api.approveBooking(
        booking.id,
        authorizePriceException: booking.hasPriceException && authorizeException,
        reviewRemarks: remarksCtrl.text,
      );
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('${booking.bookingReference} approved.')),
        );
      }
      await _load();
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    }
  }

  Future<void> _rejectBooking(BookingItem booking) async {
    final remarksCtrl = TextEditingController();
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('Reject ${booking.bookingReference}?'),
        content: TextField(
          controller: remarksCtrl,
          decoration: const InputDecoration(
            labelText: 'Rejection Reason (Min 3 chars)',
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: const Text('Cancel'),
          ),
          ElevatedButton(
            style: ElevatedButton.styleFrom(backgroundColor: AppColors.error),
            onPressed: () {
              if (remarksCtrl.text.trim().length >= 3) {
                Navigator.of(ctx).pop(true);
              }
            },
            child: const Text('Reject'),
          ),
        ],
      ),
    );

    if (confirmed != true || !mounted) return;
    try {
      await widget.api.rejectBooking(
        booking.id,
        reviewRemarks: remarksCtrl.text,
      );
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('${booking.bookingReference} rejected.')),
        );
      }
      await _load();
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    }
  }

  BadgeTone _statusTone(String status) {
    switch (status) {
      case 'PENDING_APPROVAL':
        return BadgeTone.warning;
      case 'APPROVED':
        return BadgeTone.success;
      case 'REJECTED':
        return BadgeTone.error;
      default:
        return BadgeTone.neutral;
    }
  }

  @override
  Widget build(BuildContext context) {
    final custMap = {for (final c in _customers) c.id: c};
    final unitMap = {for (final u in _units) u.id: u};
    final empMap = {for (final e in _employees) e.id: e};

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Row(
            children: [
              const Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Bookings & Price Audit',
                      style: TextStyle(
                        fontSize: 18,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    SizedBox(height: 2),
                    Text(
                      'Review holds and price exception requests.',
                      style: TextStyle(
                        fontSize: 12.5,
                        color: AppColors.secondaryText,
                      ),
                    ),
                  ],
                ),
              ),
              OutlinedButton.icon(
                onPressed: _expiring ? null : _expireStale,
                icon: const Icon(Icons.timer_off_outlined, size: 16),
                label: const Text('Expire Stale'),
              ),
            ],
          ),
          const SizedBox(height: 12),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: ['PENDING_APPROVAL', 'APPROVED', 'REJECTED', 'EXPIRED', 'ALL']
                  .map((st) {
                return Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: ChoiceChip(
                    label: Text(formatStatusLabel(st)),
                    selected: _statusFilter == st,
                    onSelected: (_) {
                      setState(() => _statusFilter = st);
                      _load();
                    },
                  ),
                );
              }).toList(),
            ),
          ),
          const SizedBox(height: 14),
          if (_error != null) ...[
            AppBanner(
              tone: BannerTone.error,
              message: _error!,
              action: TextButton(onPressed: _load, child: const Text('Retry')),
            ),
            const SizedBox(height: 12),
          ],
          if (_loading)
            const Column(
              children: [
                SkeletonBox(height: 110),
                SizedBox(height: 10),
                SkeletonBox(height: 110),
              ],
            )
          else if (_bookings.isEmpty)
            EmptyStateCard(
              icon: Icons.assignment_turned_in_outlined,
              title: 'No bookings in this view',
              description:
                  'Salesperson booking requests and price mismatch approvals appear here automatically.',
            )
          else
            ..._bookings.map((bk) {
              final cust = custMap[bk.customerId];
              final unit = unitMap[bk.propertyUnitId];
              final sp = empMap[bk.salespersonId];
              final countdown =
                  formatReservationCountdown(bk.reservationExpiresAt);

              return Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: AppCard(
                  padding: const EdgeInsets.all(14),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Expanded(
                            child: Text(
                              bk.bookingReference,
                              style: const TextStyle(
                                fontSize: 15,
                                fontWeight: FontWeight.w700,
                              ),
                            ),
                          ),
                          AppBadge(
                            label: formatStatusLabel(bk.status),
                            tone: _statusTone(bk.status),
                          ),
                        ],
                      ),
                      const SizedBox(height: 6),
                      Text(
                        'Unit: ${unit?.unitNumber ?? bk.propertyUnitId} · Buyer: ${cust?.fullName ?? bk.customerId}',
                        style: const TextStyle(
                          fontSize: 12.5,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      Text(
                        'By: ${sp?.fullName ?? bk.salespersonId}',
                        style: const TextStyle(
                          fontSize: 12,
                          color: AppColors.secondaryText,
                        ),
                      ),
                      const SizedBox(height: 8),
                      if (bk.hasPriceException) ...[
                        AppBanner(
                          tone: BannerTone.warning,
                          message:
                              'Price Discrepancy: Official ${formatINR(bk.approvedTotalPriceSnapshot)} vs Quoted ${formatINR(bk.proposedPrice)} (${formatINR(bk.priceVarianceAmount)})',
                        ),
                        const SizedBox(height: 8),
                      ] else ...[
                        Text(
                          'Quoted Price: ${formatINR(bk.proposedPrice)} (Matches approved v${bk.pricingVersionSnapshot})',
                          style: const TextStyle(
                            fontSize: 12.5,
                            fontWeight: FontWeight.w600,
                            color: AppColors.success,
                          ),
                        ),
                        const SizedBox(height: 4),
                      ],
                      if (bk.status == 'PENDING_APPROVAL') ...[
                        Text(
                          'Hold: ${countdown.label}',
                          style: TextStyle(
                            fontSize: 12,
                            color: countdown.isExpired
                                ? AppColors.error
                                : AppColors.secondaryText,
                          ),
                        ),
                        const SizedBox(height: 10),
                        Row(
                          children: [
                            Expanded(
                              child: OutlinedButton(
                                onPressed: () => _rejectBooking(bk),
                                child: const Text('Reject'),
                              ),
                            ),
                            const SizedBox(width: 10),
                            Expanded(
                              child: ElevatedButton(
                                onPressed: () => _approveBooking(bk),
                                child: const Text('Approve'),
                              ),
                            ),
                          ],
                        ),
                      ],
                    ],
                  ),
                ),
              );
            }),
        ],
      ),
    );
  }
}
