import 'package:material_ui/material_ui.dart';

import '../../../core/models/crm_models.dart';
import '../../../core/network/api_client.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/utils/formatters.dart';
import '../../../shared/widgets/app_widgets.dart';

class SalespersonBookingsTab extends StatefulWidget {
  const SalespersonBookingsTab({super.key, required this.api});

  final ApiClient api;

  @override
  State<SalespersonBookingsTab> createState() => _SalespersonBookingsTabState();
}

class _SalespersonBookingsTabState extends State<SalespersonBookingsTab> {
  List<BookingItem> _bookings = const [];
  List<CustomerItem> _customers = const [];
  List<PropertyUnitItem> _units = const [];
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
        widget.api.listBookings(pageSize: 50),
        widget.api.listCustomers(pageSize: 100),
        widget.api.listProperties(pageSize: 100),
      ]);
      if (!mounted) return;
      setState(() {
        _bookings = (results[0] as PaginatedList<BookingItem>).items;
        _customers = (results[1] as PaginatedList<CustomerItem>).items;
        _units = (results[2] as PaginatedList<PropertyUnitItem>).items;
      });
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } catch (_) {
      if (mounted) setState(() => _error = 'Unable to load bookings.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _openCreateBookingSheet() async {
    final availableUnits =
        _units.where((u) => u.availabilityStatus == 'AVAILABLE').toList();
    if (_customers.isEmpty || availableUnits.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'Need an assigned customer and an AVAILABLE flat to submit a booking.',
          ),
        ),
      );
      return;
    }

    String custId = _customers.first.id;
    String unitId = availableUnits.first.id;
    final quoteCtrl = TextEditingController(
      text: availableUnits.first.approvedTotalPrice.toStringAsFixed(0),
    );
    final amountCtrl = TextEditingController(text: '100000');
    String? sheetError;
    var submitting = false;

    final created = await showModalBottomSheet<BookingItem>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setSheetState) {
          final inset = MediaQuery.of(ctx).viewInsets.bottom;
          final selectedUnit =
              availableUnits.firstWhere((u) => u.id == unitId);

          return Padding(
            padding: EdgeInsets.fromLTRB(20, 20, 20, 20 + inset),
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const Text(
                    'Submit Booking Request',
                    style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
                  ),
                  if (sheetError != null) ...[
                    const SizedBox(height: 10),
                    AppBanner(tone: BannerTone.error, message: sheetError!),
                  ],
                  const SizedBox(height: 12),
                  DropdownButtonFormField<String>(
                    initialValue: custId,
                    decoration: const InputDecoration(labelText: 'Customer'),
                    items: _customers
                        .map(
                          (c) => DropdownMenuItem(
                            value: c.id,
                            child: Text(c.fullName),
                          ),
                        )
                        .toList(),
                    onChanged: (v) {
                      if (v != null) setSheetState(() => custId = v);
                    },
                  ),
                  const SizedBox(height: 10),
                  DropdownButtonFormField<String>(
                    initialValue: unitId,
                    isExpanded: true,
                    decoration:
                        const InputDecoration(labelText: 'Available Unit'),
                    items: availableUnits
                        .map(
                          (u) => DropdownMenuItem(
                            value: u.id,
                            child: Text(
                              '${u.unitNumber} — ${formatINR(u.approvedTotalPrice)}',
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                        )
                        .toList(),
                    onChanged: (v) {
                      if (v != null) {
                        final matched =
                            availableUnits.firstWhere((u) => u.id == v);
                        setSheetState(() {
                          unitId = v;
                          quoteCtrl.text =
                              matched.approvedTotalPrice.toStringAsFixed(0);
                        });
                      }
                    },
                  ),
                  const SizedBox(height: 6),
                  Text(
                    'Approved Rate (v${selectedUnit.pricingVersion}): ${formatINR(selectedUnit.approvedTotalPrice)}',
                    style: const TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w600,
                      color: AppColors.primaryBlue,
                    ),
                  ),
                  const SizedBox(height: 10),
                  TextField(
                    controller: quoteCtrl,
                    keyboardType: TextInputType.number,
                    decoration: const InputDecoration(
                      labelText: 'Quoted Price (₹)',
                    ),
                  ),
                  const SizedBox(height: 10),
                  TextField(
                    controller: amountCtrl,
                    keyboardType: TextInputType.number,
                    decoration: const InputDecoration(
                      labelText: 'Booking Token Amount (₹)',
                    ),
                  ),
                  const SizedBox(height: 16),
                  ElevatedButton(
                    onPressed: submitting
                        ? null
                        : () async {
                            setSheetState(() {
                              submitting = true;
                              sheetError = null;
                            });
                            try {
                              final res = await widget.api.createBooking(
                                customerId: custId,
                                propertyUnitId: unitId,
                                proposedPrice:
                                    double.tryParse(quoteCtrl.text.trim()),
                                bookingAmount:
                                    double.tryParse(amountCtrl.text.trim()),
                              );
                              if (ctx.mounted) Navigator.of(ctx).pop(res);
                            } on ApiException catch (err) {
                              setSheetState(() {
                                submitting = false;
                                sheetError = err.message;
                              });
                            }
                          },
                    child: Text(
                      submitting ? 'Submitting...' : 'Submit Booking Hold',
                    ),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );

    if (created != null && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Booking ${created.bookingReference} submitted.'),
        ),
      );
      await _load();
    }
  }

  BadgeTone _tone(String status) {
    switch (status) {
      case 'APPROVED':
        return BadgeTone.success;
      case 'PENDING_APPROVAL':
        return BadgeTone.warning;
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

    return Scaffold(
      backgroundColor: AppColors.background,
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _openCreateBookingSheet,
        backgroundColor: AppColors.primaryBlue,
        foregroundColor: AppColors.white,
        icon: const Icon(Icons.add),
        label: const Text('New Booking'),
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 88),
          children: [
            const Text(
              'My Booking Requests',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
            ),
            const SizedBox(height: 4),
            const Text(
              'Track admin review status, reservation hold countdowns, and official rate compliance.',
              style: TextStyle(fontSize: 12.5, color: AppColors.secondaryText),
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
              const SkeletonBox(height: 100)
            else if (_bookings.isEmpty)
              EmptyStateCard(
                icon: Icons.assignment_outlined,
                title: 'No bookings submitted yet',
                description:
                    'Submit a booking hold from Inventory or use New Booking below.',
                action: ElevatedButton(
                  onPressed: _openCreateBookingSheet,
                  child: const Text('Submit Booking Request'),
                ),
              )
            else
              ..._bookings.map((bk) {
                final cust = custMap[bk.customerId];
                final unit = unitMap[bk.propertyUnitId];
                final countdown =
                    formatReservationCountdown(bk.reservationExpiresAt);

                return Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: AppCard(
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
                              tone: _tone(bk.status),
                            ),
                          ],
                        ),
                        const SizedBox(height: 6),
                        Text(
                          'Unit: ${unit?.unitNumber ?? bk.propertyUnitId} · Buyer: ${cust?.fullName ?? bk.customerId}',
                          style: const TextStyle(
                            fontSize: 13,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                        const SizedBox(height: 6),
                        Text(
                          'Approved Rate: ${formatINR(bk.approvedTotalPriceSnapshot)} · Quoted: ${formatINR(bk.proposedPrice)}',
                          style: const TextStyle(
                            fontSize: 12,
                            color: AppColors.secondaryText,
                          ),
                        ),
                        if (bk.hasPriceException) ...[
                          const SizedBox(height: 8),
                          AppBanner(
                            tone: BannerTone.warning,
                            message:
                                'Flagged for Admin Price Exception Review (${formatINR(bk.priceVarianceAmount)}).',
                          ),
                        ],
                        if (bk.status == 'PENDING_APPROVAL') ...[
                          const SizedBox(height: 8),
                          Text(
                            'Hold: ${countdown.label}',
                            style: const TextStyle(
                              fontSize: 12,
                              color: AppColors.primaryBlue,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                        ],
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
