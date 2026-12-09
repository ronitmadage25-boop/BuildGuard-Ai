import 'package:material_ui/material_ui.dart';

import '../../../core/models/crm_models.dart';
import '../../../core/network/api_client.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/utils/formatters.dart';
import '../../../shared/widgets/app_widgets.dart';
import '../../../shared/widgets/project_showcase_media.dart';

class SalespersonInventoryTab extends StatefulWidget {
  const SalespersonInventoryTab({
    super.key,
    required this.api,
    required this.onBookingCreated,
  });

  final ApiClient api;
  final VoidCallback onBookingCreated;

  @override
  State<SalespersonInventoryTab> createState() =>
      _SalespersonInventoryTabState();
}

class _SalespersonInventoryTabState extends State<SalespersonInventoryTab> {
  List<ProjectItem> _projects = const [];
  List<PropertyUnitItem> _units = const [];
  String? _projectId;
  String _availabilityFilter = 'AVAILABLE';
  String _search = '';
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
        widget.api.listProjects(pageSize: 100),
        widget.api.listProperties(
          projectId: _projectId,
          availabilityStatus:
              _availabilityFilter == 'ALL' ? null : _availabilityFilter,
          search: _search.trim().isNotEmpty ? _search.trim() : null,
          pageSize: 100,
        ),
      ]);
      if (!mounted) return;
      setState(() {
        _projects = (results[0] as PaginatedList<ProjectItem>).items;
        _units = (results[1] as PaginatedList<PropertyUnitItem>).items;
      });
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } catch (_) {
      if (mounted) {
        setState(() => _error = 'Unable to load published inventory.');
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _openUnitDetail(PropertyUnitItem unit) async {
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (_) => _ReadOnlyUnitDetailSheet(
        api: widget.api,
        unit: unit,
        onBookingSubmitted: () async {
          await _load();
          widget.onBookingCreated();
        },
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final projectMap = {for (final p in _projects) p.id: p};

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          const Text(
            'Published Property Inventory',
            style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 4),
          const Text(
            'Official builder-approved flat prices (read-only).',
            style: TextStyle(fontSize: 12.5, color: AppColors.secondaryText),
          ),
          const SizedBox(height: 12),
          TextField(
            onChanged: (v) {
              _search = v;
              _load();
            },
            decoration: const InputDecoration(
              prefixIcon: Icon(Icons.search, size: 18),
              hintText: 'Search flat unit or facing...',
            ),
          ),
          const SizedBox(height: 10),
          if (_projects.isNotEmpty) ...[
            DropdownButtonFormField<String>(
              initialValue: _projectId ?? '',
              isExpanded: true,
              decoration: const InputDecoration(labelText: 'Project'),
              items: [
                const DropdownMenuItem(value: '', child: Text('All Projects')),
                ..._projects.map(
                  (p) => DropdownMenuItem(
                    value: p.id,
                    child: Text(p.name, overflow: TextOverflow.ellipsis),
                  ),
                ),
              ],
              onChanged: (v) {
                setState(() => _projectId = (v == null || v.isEmpty) ? null : v);
                _load();
              },
            ),
            const SizedBox(height: 10),
          ],
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: ['AVAILABLE', 'ALL', 'RESERVED', 'BOOKED', 'SOLD']
                  .map((st) {
                return Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: ChoiceChip(
                    label: Text(formatStatusLabel(st)),
                    selected: _availabilityFilter == st,
                    onSelected: (_) {
                      setState(() => _availabilityFilter = st);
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
                SkeletonBox(height: 88),
                SizedBox(height: 10),
                SkeletonBox(height: 88),
              ],
            )
          else if (_units.isEmpty)
            const EmptyStateCard(
              icon: Icons.apartment_outlined,
              title: 'No published flats available',
              description:
                  'Approved projects and available property units published by your builder appear here.',
            )
          else
            ..._units.map((unit) {
              final proj = projectMap[unit.projectId];
              return Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: InkWell(
                  borderRadius: BorderRadius.circular(AppRadius.md),
                  onTap: () => _openUnitDetail(unit),
                  child: AppCard(
                    padding: const EdgeInsets.all(14),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        ProjectShowcaseMedia(
                          api: widget.api,
                          projectType: proj?.projectType ?? 'RESIDENTIAL',
                          width: 72,
                          height: 76,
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
                                      '${unit.unitNumber} · ${unit.propertyType}',
                                      style: const TextStyle(
                                        fontSize: 15,
                                        fontWeight: FontWeight.w700,
                                      ),
                                    ),
                                  ),
                                  AppBadge(
                                    label: formatStatusLabel(
                                      unit.availabilityStatus,
                                    ),
                                    tone: unit.availabilityStatus == 'AVAILABLE'
                                        ? BadgeTone.success
                                        : unit.availabilityStatus == 'RESERVED'
                                            ? BadgeTone.primary
                                            : BadgeTone.neutral,
                                  ),
                                ],
                              ),
                              const SizedBox(height: 4),
                              Text(
                                '${proj?.name ?? 'Project'} · ${unit.carpetAreaSqft.toStringAsFixed(0)} sq.ft${unit.facing != null ? ' · ${unit.facing}' : ''}',
                                style: const TextStyle(
                                  fontSize: 12,
                                  color: AppColors.secondaryText,
                                ),
                              ),
                              const SizedBox(height: 8),
                              Row(
                                mainAxisAlignment:
                                    MainAxisAlignment.spaceBetween,
                                children: [
                                  Text(
                                    'Approved: ${formatINR(unit.approvedTotalPrice)}',
                                    style: const TextStyle(
                                      fontSize: 14,
                                      fontWeight: FontWeight.w700,
                                      color: AppColors.primaryBlue,
                                    ),
                                  ),
                                  Text(
                                    'v${unit.pricingVersion}',
                                    style: const TextStyle(
                                      fontSize: 11.5,
                                      color: AppColors.secondaryText,
                                    ),
                                  ),
                                ],
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              );
            }),
        ],
      ),
    );
  }
}

class _ReadOnlyUnitDetailSheet extends StatefulWidget {
  const _ReadOnlyUnitDetailSheet({
    required this.api,
    required this.unit,
    required this.onBookingSubmitted,
  });

  final ApiClient api;
  final PropertyUnitItem unit;
  final Future<void> Function() onBookingSubmitted;

  @override
  State<_ReadOnlyUnitDetailSheet> createState() =>
      _ReadOnlyUnitDetailSheetState();
}

class _ReadOnlyUnitDetailSheetState extends State<_ReadOnlyUnitDetailSheet> {
  Future<void> _openRequestBooking() async {
    List<CustomerItem> customers = const [];
    try {
      customers = (await widget.api.listCustomers(pageSize: 100)).items;
    } catch (_) {
      // Handled cleanly below
    }
    if (!mounted) return;
    if (customers.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('No assigned customer leads found to link to booking.'),
        ),
      );
      return;
    }

    String selectedCustomerId = customers.first.id;
    final quoteCtrl = TextEditingController(
      text: widget.unit.approvedTotalPrice.toStringAsFixed(0),
    );
    final tokenCtrl = TextEditingController(text: '100000');
    String? dialogError;
    var submitting = false;

    final created = await showDialog<BookingItem>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => AlertDialog(
          title: Text('Request Hold — ${widget.unit.unitNumber}'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Official Approved Total: ${formatINR(widget.unit.approvedTotalPrice)}',
                  style: const TextStyle(
                    fontSize: 12.5,
                    fontWeight: FontWeight.w600,
                    color: AppColors.primaryBlue,
                  ),
                ),
                const SizedBox(height: 8),
                if (dialogError != null) ...[
                  AppBanner(tone: BannerTone.error, message: dialogError!),
                  const SizedBox(height: 8),
                ],
                DropdownButtonFormField<String>(
                  initialValue: selectedCustomerId,
                  isExpanded: true,
                  decoration: const InputDecoration(labelText: 'Customer'),
                  items: customers
                      .map(
                        (c) => DropdownMenuItem(
                          value: c.id,
                          child: Text(c.fullName, overflow: TextOverflow.ellipsis),
                        ),
                      )
                      .toList(),
                  onChanged: (v) {
                    if (v != null) {
                      setDialogState(() => selectedCustomerId = v);
                    }
                  },
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: quoteCtrl,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(
                    labelText: 'Proposed Total Price (₹)',
                  ),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: tokenCtrl,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(
                    labelText: 'Booking Token Amount (₹)',
                  ),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(ctx).pop(),
              child: const Text('Cancel'),
            ),
            ElevatedButton(
              onPressed: submitting
                  ? null
                  : () async {
                      setDialogState(() {
                        submitting = true;
                        dialogError = null;
                      });
                      try {
                        final res = await widget.api.createBooking(
                          customerId: selectedCustomerId,
                          propertyUnitId: widget.unit.id,
                          proposedPrice: double.tryParse(quoteCtrl.text.trim()),
                          bookingAmount: double.tryParse(tokenCtrl.text.trim()),
                        );
                        if (ctx.mounted) Navigator.of(ctx).pop(res);
                      } on ApiException catch (err) {
                        setDialogState(() {
                          submitting = false;
                          dialogError = err.message;
                        });
                      }
                    },
              child: Text(submitting ? 'Submitting...' : 'Submit Hold'),
            ),
          ],
        ),
      ),
    );

    if (created != null && mounted) {
      Navigator.of(context).pop();
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            'Booking request ${created.bookingReference} submitted for Admin approval.',
          ),
        ),
      );
      await widget.onBookingSubmitted();
    }
  }

  @override
  Widget build(BuildContext context) {
    final unit = widget.unit;
    return DraggableScrollableSheet(
      expand: false,
      initialChildSize: 0.68,
      maxChildSize: 0.9,
      builder: (ctx, scrollCtrl) => ListView(
        controller: scrollCtrl,
        padding: const EdgeInsets.all(20),
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  'Unit ${unit.unitNumber} · ${unit.propertyType}',
                  style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
                ),
              ),
              AppBadge(
                label: 'Approved v${unit.pricingVersion}',
                tone: BadgeTone.primary,
              ),
            ],
          ),
          const SizedBox(height: 12),
          const AppBanner(
            tone: BannerTone.info,
            message:
                'Approved prices are locked by the administrator. Quotes differing from official pricing require explicit admin exception approval.',
          ),
          const SizedBox(height: 12),
          AppCard(
            color: AppColors.background,
            child: Column(
              children: [
                _row('Base Price', formatINR(unit.approvedBasePrice)),
                const SizedBox(height: 6),
                _row('Additional Charges', formatINR(unit.additionalCharges)),
                const SizedBox(height: 6),
                _row('Applicable Taxes', formatINR(unit.applicableTaxes)),
                const Divider(height: 16),
                _row(
                  'Approved Total',
                  formatINR(unit.approvedTotalPrice),
                  highlight: true,
                ),
              ],
            ),
          ),
          const SizedBox(height: 12),
          Text(
            'Carpet Area: ${unit.carpetAreaSqft.toStringAsFixed(0)} sq.ft · Construction: ${formatStatusLabel(unit.constructionStatus)}',
            style: const TextStyle(fontSize: 12.5, color: AppColors.secondaryText),
          ),
          if (unit.availabilityStatus == 'AVAILABLE') ...[
            const SizedBox(height: 18),
            ElevatedButton.icon(
              onPressed: _openRequestBooking,
              icon: const Icon(Icons.assignment_add, size: 18),
              label: const Text('Submit Booking Request'),
            ),
          ],
        ],
      ),
    );
  }

  Widget _row(String label, String val, {bool highlight = false}) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: [
        Text(
          label,
          style: TextStyle(
            fontSize: highlight ? 14 : 12.5,
            fontWeight: highlight ? FontWeight.w700 : FontWeight.w400,
            color: highlight ? AppColors.primaryText : AppColors.secondaryText,
          ),
        ),
        Text(
          val,
          style: TextStyle(
            fontSize: highlight ? 16 : 12.5,
            fontWeight: FontWeight.w700,
            color: highlight ? AppColors.primaryBlue : AppColors.primaryText,
          ),
        ),
      ],
    );
  }
}
