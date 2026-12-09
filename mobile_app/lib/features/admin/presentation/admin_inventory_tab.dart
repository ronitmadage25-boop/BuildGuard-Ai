import 'package:material_ui/material_ui.dart';

import '../../../core/models/crm_models.dart';
import '../../../core/network/api_client.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/utils/formatters.dart';
import '../../../shared/widgets/app_widgets.dart';
import '../../../shared/widgets/project_showcase_media.dart';

class AdminInventoryTab extends StatefulWidget {
  const AdminInventoryTab({super.key, required this.api});

  final ApiClient api;

  @override
  State<AdminInventoryTab> createState() => _AdminInventoryTabState();
}

class _AdminInventoryTabState extends State<AdminInventoryTab> {
  List<ProjectItem> _projects = const [];
  List<PropertyUnitItem> _units = const [];
  String? _selectedProjectId;
  String _availabilityFilter = 'ALL';
  String _searchQuery = '';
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
          projectId: _selectedProjectId,
          availabilityStatus:
              _availabilityFilter == 'ALL' ? null : _availabilityFilter,
          search: _searchQuery.trim().isNotEmpty ? _searchQuery.trim() : null,
          pageSize: 100,
        ),
      ]);
      if (!mounted) return;
      final projRes = results[0] as PaginatedList<ProjectItem>;
      final propRes = results[1] as PaginatedList<PropertyUnitItem>;
      setState(() {
        _projects = projRes.items;
        _units = propRes.items;
      });
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } catch (_) {
      if (mounted) {
        setState(() => _error = 'Unable to load property inventory.');
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _openCreateUnitSheet() async {
    if (_projects.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Create a project, wing, and floor first (via More → Projects).'),
        ),
      );
      return;
    }
    final created = await showModalBottomSheet<PropertyUnitItem>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (_) => _CreateUnitSheet(api: widget.api, projects: _projects),
    );
    if (created != null && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Unit ${created.unitNumber} added.')),
      );
      await _load();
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
      builder: (_) => _AdminUnitDetailSheet(
        api: widget.api,
        unit: unit,
        onUpdated: () async {
          await _load();
        },
      ),
    );
  }

  BadgeTone _availabilityTone(String status) {
    switch (status) {
      case 'AVAILABLE':
        return BadgeTone.success;
      case 'ON_HOLD':
        return BadgeTone.warning;
      case 'RESERVED':
        return BadgeTone.primary;
      case 'BOOKED':
        return BadgeTone.navy;
      default:
        return BadgeTone.neutral;
    }
  }

  @override
  Widget build(BuildContext context) {
    final projectMap = {for (final p in _projects) p.id: p};

    return Scaffold(
      backgroundColor: AppColors.background,
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _openCreateUnitSheet,
        backgroundColor: AppColors.primaryBlue,
        foregroundColor: AppColors.white,
        icon: const Icon(Icons.add),
        label: const Text('Add Unit'),
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 88),
          children: [
            const Text(
              'Inventory & Approved Rates',
              style: TextStyle(
                fontSize: 18,
                fontWeight: FontWeight.w700,
                color: AppColors.primaryText,
              ),
            ),
            const SizedBox(height: 4),
            const Text(
              'Tap any flat to inspect price history, adjust official rates, or mark SOLD.',
              style: TextStyle(fontSize: 12.5, color: AppColors.secondaryText),
            ),
            const SizedBox(height: 12),
            TextField(
              onChanged: (v) {
                _searchQuery = v;
                _load();
              },
              decoration: const InputDecoration(
                prefixIcon: Icon(Icons.search, size: 18),
                hintText: 'Search unit no. or facing...',
              ),
            ),
            const SizedBox(height: 10),
            if (_projects.isNotEmpty)
              DropdownButtonFormField<String>(
                initialValue: _selectedProjectId ?? '',
                isExpanded: true,
                decoration: const InputDecoration(labelText: 'Filter by Project'),
                items: [
                  const DropdownMenuItem(value: '', child: Text('All Projects')),
                  ..._projects.map(
                    (p) => DropdownMenuItem(
                      value: p.id,
                      child: Text(p.name, overflow: TextOverflow.ellipsis),
                    ),
                  ),
                ],
                onChanged: (val) {
                  setState(() {
                    _selectedProjectId = (val == null || val.isEmpty) ? null : val;
                  });
                  _load();
                },
              ),
            const SizedBox(height: 10),
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(
                children: ['ALL', 'AVAILABLE', 'ON_HOLD', 'RESERVED', 'BOOKED', 'SOLD']
                    .map((status) {
                  final selected = _availabilityFilter == status;
                  return Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ChoiceChip(
                      label: Text(formatStatusLabel(status)),
                      selected: selected,
                      onSelected: (_) {
                        setState(() => _availabilityFilter = status);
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
                  SkeletonBox(height: 86),
                  SizedBox(height: 10),
                  SkeletonBox(height: 86),
                ],
              )
            else if (_units.isEmpty)
              EmptyStateCard(
                icon: Icons.apartment_outlined,
                title: 'No property units found',
                description:
                    'Register projects, wings, and floors first, then add flat units with builder-approved rates.',
                action: ElevatedButton(
                  onPressed: _openCreateUnitSheet,
                  child: const Text('Add Property Unit'),
                ),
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
                                          color: AppColors.primaryText,
                                        ),
                                      ),
                                    ),
                                    AppBadge(
                                      label: formatStatusLabel(
                                        unit.availabilityStatus,
                                      ),
                                      tone: _availabilityTone(
                                        unit.availabilityStatus,
                                      ),
                                    ),
                                  ],
                                ),
                                const SizedBox(height: 4),
                                Text(
                                  '${proj?.name ?? 'Project'} · ${unit.carpetAreaSqft.toStringAsFixed(0)} sq.ft · v${unit.pricingVersion}',
                                  style: const TextStyle(
                                    fontSize: 12,
                                    color: AppColors.secondaryText,
                                  ),
                                ),
                                const SizedBox(height: 10),
                                Row(
                                  mainAxisAlignment:
                                      MainAxisAlignment.spaceBetween,
                                  children: [
                                    Text(
                                      formatINR(unit.approvedTotalPrice),
                                      style: const TextStyle(
                                        fontSize: 15,
                                        fontWeight: FontWeight.w700,
                                        color: AppColors.primaryBlue,
                                      ),
                                    ),
                                    Text(
                                      formatINRCompact(unit.approvedTotalPrice),
                                      style: const TextStyle(
                                        fontSize: 12,
                                        fontWeight: FontWeight.w600,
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
      ),
    );
  }
}

class _AdminUnitDetailSheet extends StatefulWidget {
  const _AdminUnitDetailSheet({
    required this.api,
    required this.unit,
    required this.onUpdated,
  });

  final ApiClient api;
  final PropertyUnitItem unit;
  final Future<void> Function() onUpdated;

  @override
  State<_AdminUnitDetailSheet> createState() => _AdminUnitDetailSheetState();
}

class _AdminUnitDetailSheetState extends State<_AdminUnitDetailSheet> {
  late PropertyUnitItem _unit;
  List<PropertyPriceHistoryItem> _history = const [];
  bool _loadingHistory = true;
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _unit = widget.unit;
    _loadHistory();
  }

  Future<void> _loadHistory() async {
    setState(() => _loadingHistory = true);
    try {
      final rows = await widget.api.listPriceHistory(_unit.id);
      if (mounted) setState(() => _history = rows);
    } catch (_) {
      // Non-fatal
    } finally {
      if (mounted) setState(() => _loadingHistory = false);
    }
  }

  Future<void> _openPriceEditor() async {
    final updated = await showDialog<PropertyUnitItem>(
      context: context,
      builder: (_) => _UpdatePriceDialog(api: widget.api, unit: _unit),
    );
    if (updated != null && mounted) {
      setState(() => _unit = updated);
      await _loadHistory();
      await widget.onUpdated();
    }
  }

  Future<void> _markSold() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final updated = await widget.api.markPropertySold(_unit.id);
      if (!mounted) return;
      setState(() => _unit = updated);
      await widget.onUpdated();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('${updated.unitNumber} marked as SOLD.')),
        );
      }
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return DraggableScrollableSheet(
      expand: false,
      initialChildSize: 0.78,
      maxChildSize: 0.94,
      builder: (ctx, scrollCtrl) => ListView(
        controller: scrollCtrl,
        padding: const EdgeInsets.all(20),
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  'Unit ${_unit.unitNumber} · ${_unit.propertyType}',
                  style: const TextStyle(
                    fontSize: 18,
                    fontWeight: FontWeight.w700,
                    color: AppColors.primaryText,
                  ),
                ),
              ),
              AppBadge(label: 'v${_unit.pricingVersion}', tone: BadgeTone.primary),
            ],
          ),
          const SizedBox(height: 12),
          if (_error != null) ...[
            AppBanner(tone: BannerTone.error, message: _error!),
            const SizedBox(height: 12),
          ],
          AppCard(
            color: AppColors.background,
            child: Column(
              children: [
                _priceRow('Approved Base Price', _unit.approvedBasePrice),
                const SizedBox(height: 6),
                _priceRow('Additional Charges', _unit.additionalCharges),
                const SizedBox(height: 6),
                _priceRow('Applicable Taxes', _unit.applicableTaxes),
                const Divider(height: 18),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text(
                      'Approved Total Price',
                      style: TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
                    ),
                    Text(
                      formatINR(_unit.approvedTotalPrice),
                      style: const TextStyle(
                        fontWeight: FontWeight.w700,
                        fontSize: 16,
                        color: AppColors.primaryBlue,
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),
          Row(
            children: [
              Expanded(
                child: ElevatedButton.icon(
                  onPressed: _busy ? null : _openPriceEditor,
                  icon: const Icon(Icons.currency_rupee, size: 17),
                  label: const Text('Update Official Price'),
                ),
              ),
              if (_unit.availabilityStatus == 'BOOKED') ...[
                const SizedBox(width: 10),
                Expanded(
                  child: OutlinedButton(
                    onPressed: _busy ? null : _markSold,
                    child: const Text('Mark SOLD'),
                  ),
                ),
              ],
            ],
          ),
          const SizedBox(height: 20),
          const Text(
            'Immutable Price History',
            style: TextStyle(
              fontSize: 14,
              fontWeight: FontWeight.w700,
              color: AppColors.primaryText,
            ),
          ),
          const SizedBox(height: 10),
          if (_loadingHistory)
            const SkeletonBox(height: 70)
          else if (_history.isEmpty)
            const Text(
              'No pricing changes recorded yet.',
              style: TextStyle(fontSize: 12.5, color: AppColors.secondaryText),
            )
          else
            ..._history.map(
              (h) => Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: AppCard(
                  padding: const EdgeInsets.all(12),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          AppBadge(
                            label: 'Version v${h.pricingVersion}',
                            tone: BadgeTone.navy,
                          ),
                          Text(
                            formatDateTime(h.createdAt),
                            style: const TextStyle(
                              fontSize: 11,
                              color: AppColors.secondaryText,
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 6),
                      Text(
                        h.oldTotalPrice != null
                            ? '${formatINR(h.oldTotalPrice)} → ${formatINR(h.newTotalPrice)}'
                            : 'Initial Rate: ${formatINR(h.newTotalPrice)}',
                        style: const TextStyle(
                          fontSize: 13,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      const SizedBox(height: 3),
                      Text(
                        'Reason: ${h.changeReason}',
                        style: const TextStyle(
                          fontSize: 12,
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
    );
  }

  Widget _priceRow(String label, double value) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: [
        Text(label,
            style: const TextStyle(fontSize: 12.5, color: AppColors.secondaryText)),
        Text(formatINR(value),
            style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600)),
      ],
    );
  }
}

class _UpdatePriceDialog extends StatefulWidget {
  const _UpdatePriceDialog({required this.api, required this.unit});

  final ApiClient api;
  final PropertyUnitItem unit;

  @override
  State<_UpdatePriceDialog> createState() => _UpdatePriceDialogState();
}

class _UpdatePriceDialogState extends State<_UpdatePriceDialog> {
  final _formKey = GlobalKey<FormState>();
  late final TextEditingController _baseCtrl;
  late final TextEditingController _chargesCtrl;
  late final TextEditingController _taxCtrl;
  final _reasonCtrl = TextEditingController();
  bool _confirmed = false;
  bool _saving = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _baseCtrl = TextEditingController(
      text: widget.unit.approvedBasePrice.toStringAsFixed(0),
    );
    _chargesCtrl = TextEditingController(
      text: widget.unit.additionalCharges.toStringAsFixed(0),
    );
    _taxCtrl = TextEditingController(
      text: widget.unit.applicableTaxes.toStringAsFixed(0),
    );
  }

  @override
  void dispose() {
    _baseCtrl.dispose();
    _chargesCtrl.dispose();
    _taxCtrl.dispose();
    _reasonCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    setState(() => _error = null);
    if (!(_formKey.currentState?.validate() ?? false)) return;
    if (!_confirmed) {
      setState(() => _error = 'Confirm official price revision first.');
      return;
    }
    setState(() => _saving = true);
    try {
      final updated = await widget.api.updatePropertyPrice(
        unitId: widget.unit.id,
        approvedBasePrice: double.parse(_baseCtrl.text.trim()),
        additionalCharges: double.tryParse(_chargesCtrl.text.trim()) ?? 0,
        applicableTaxes: double.tryParse(_taxCtrl.text.trim()) ?? 0,
        reason: _reasonCtrl.text.trim(),
      );
      if (mounted) Navigator.of(context).pop(updated);
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text('Update Price — ${widget.unit.unitNumber}'),
      content: SingleChildScrollView(
        child: Form(
          key: _formKey,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (_error != null) ...[
                AppBanner(tone: BannerTone.error, message: _error!),
                const SizedBox(height: 10),
              ],
              TextFormField(
                controller: _baseCtrl,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(labelText: 'Base Price (₹)'),
                validator: (v) =>
                    (double.tryParse(v ?? '') ?? 0) <= 0 ? 'Required' : null,
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _chargesCtrl,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(labelText: 'Extra Charges (₹)'),
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _taxCtrl,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(labelText: 'Applicable Taxes (₹)'),
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _reasonCtrl,
                decoration: const InputDecoration(
                  labelText: 'Mandatory Revision Reason',
                ),
                validator: (v) =>
                    (v == null || v.trim().length < 3) ? 'Enter reason' : null,
              ),
              const SizedBox(height: 10),
              CheckboxListTile(
                contentPadding: EdgeInsets.zero,
                value: _confirmed,
                onChanged: (v) => setState(() => _confirmed = v ?? false),
                title: const Text(
                  'Authorize immutable rate ledger entry',
                  style: TextStyle(fontSize: 12.5),
                ),
              ),
            ],
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(),
          child: const Text('Cancel'),
        ),
        ElevatedButton(
          onPressed: _saving ? null : _submit,
          child: Text(_saving ? 'Saving...' : 'Save Rate'),
        ),
      ],
    );
  }
}

class _CreateUnitSheet extends StatefulWidget {
  const _CreateUnitSheet({required this.api, required this.projects});

  final ApiClient api;
  final List<ProjectItem> projects;

  @override
  State<_CreateUnitSheet> createState() => _CreateUnitSheetState();
}

class _CreateUnitSheetState extends State<_CreateUnitSheet> {
  final _formKey = GlobalKey<FormState>();
  final _unitCtrl = TextEditingController();
  final _areaCtrl = TextEditingController(text: '920');
  final _basePriceCtrl = TextEditingController(text: '5000000');
  final _reasonCtrl =
      TextEditingController(text: 'Initial builder-approved rate sheet');

  late String _projectId;
  String? _wingId;
  String? _floorId;
  String _propertyType = '2 BHK';
  List<WingItem> _wings = const [];
  List<FloorItem> _floors = const [];
  bool _saving = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _projectId = widget.projects.first.id;
    _loadWings(_projectId);
  }

  @override
  void dispose() {
    _unitCtrl.dispose();
    _areaCtrl.dispose();
    _basePriceCtrl.dispose();
    _reasonCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadWings(String projectId) async {
    try {
      final rows = await widget.api.listWings(projectId);
      if (!mounted) return;
      setState(() {
        _wings = rows;
        _wingId = rows.isNotEmpty ? rows.first.id : null;
        _floors = const [];
        _floorId = null;
      });
      if (_wingId != null) {
        await _loadFloors(projectId, _wingId!);
      }
    } catch (_) {
      // Ignore
    }
  }

  Future<void> _loadFloors(String projectId, String wingId) async {
    try {
      final rows = await widget.api.listFloors(projectId, wingId);
      if (!mounted) return;
      setState(() {
        _floors = rows;
        _floorId = rows.isNotEmpty ? rows.first.id : null;
      });
    } catch (_) {
      // Ignore
    }
  }

  Future<void> _submit() async {
    setState(() => _error = null);
    if (!(_formKey.currentState?.validate() ?? false)) return;
    if (_wingId == null || _floorId == null) {
      setState(() => _error = 'Project requires at least one Wing and Floor first.');
      return;
    }
    setState(() => _saving = true);
    try {
      final created = await widget.api.createProperty(
        projectId: _projectId,
        wingId: _wingId!,
        floorId: _floorId!,
        unitNumber: _unitCtrl.text,
        propertyType: _propertyType,
        carpetAreaSqft: double.parse(_areaCtrl.text.trim()),
        approvedBasePrice: double.parse(_basePriceCtrl.text.trim()),
        priceReason: _reasonCtrl.text,
      );
      if (mounted) Navigator.of(context).pop(created);
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final inset = MediaQuery.of(context).viewInsets.bottom;
    return Padding(
      padding: EdgeInsets.fromLTRB(20, 20, 20, 20 + inset),
      child: SingleChildScrollView(
        child: Form(
          key: _formKey,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Text(
                'Add Property Unit',
                style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
              ),
              if (_error != null) ...[
                const SizedBox(height: 10),
                AppBanner(tone: BannerTone.error, message: _error!),
              ],
              const SizedBox(height: 12),
              DropdownButtonFormField<String>(
                initialValue: _projectId,
                isExpanded: true,
                decoration: const InputDecoration(labelText: 'Project'),
                items: widget.projects
                    .map(
                      (p) => DropdownMenuItem(
                        value: p.id,
                        child: Text(p.name, overflow: TextOverflow.ellipsis),
                      ),
                    )
                    .toList(),
                onChanged: (v) {
                  if (v != null) {
                    setState(() => _projectId = v);
                    _loadWings(v);
                  }
                },
              ),
              const SizedBox(height: 10),
              DropdownButtonFormField<String>(
                initialValue: _wingId,
                isExpanded: true,
                decoration: const InputDecoration(labelText: 'Wing / Tower'),
                items: _wings
                    .map(
                      (w) => DropdownMenuItem(
                        value: w.id,
                        child: Text(w.name, overflow: TextOverflow.ellipsis),
                      ),
                    )
                    .toList(),
                onChanged: (v) {
                  if (v != null) {
                    setState(() => _wingId = v);
                    _loadFloors(_projectId, v);
                  }
                },
              ),
              const SizedBox(height: 10),
              DropdownButtonFormField<String>(
                initialValue: _floorId,
                isExpanded: true,
                decoration: const InputDecoration(labelText: 'Floor'),
                items: _floors
                    .map(
                      (f) => DropdownMenuItem(
                        value: f.id,
                        child: Text(f.label, overflow: TextOverflow.ellipsis),
                      ),
                    )
                    .toList(),
                onChanged: (v) => setState(() => _floorId = v),
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _unitCtrl,
                decoration: const InputDecoration(labelText: 'Unit / Flat No.'),
                validator: (v) =>
                    (v == null || v.trim().isEmpty) ? 'Required' : null,
              ),
              const SizedBox(height: 10),
              DropdownButtonFormField<String>(
                initialValue: _propertyType,
                isExpanded: true,
                decoration: const InputDecoration(labelText: 'Type'),
                items: const ['1 BHK', '2 BHK', '3 BHK', 'PENTHOUSE', 'SHOP']
                    .map((t) => DropdownMenuItem(value: t, child: Text(t)))
                    .toList(),
                onChanged: (v) {
                  if (v != null) setState(() => _propertyType = v);
                },
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _areaCtrl,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(labelText: 'Carpet Area (sq.ft)'),
                validator: (v) =>
                    (double.tryParse(v ?? '') ?? 0) <= 0 ? 'Required' : null,
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _basePriceCtrl,
                keyboardType: TextInputType.number,
                decoration:
                    const InputDecoration(labelText: 'Approved Base Price (₹)'),
                validator: (v) =>
                    (double.tryParse(v ?? '') ?? 0) <= 0 ? 'Required' : null,
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _reasonCtrl,
                decoration: const InputDecoration(labelText: 'Pricing Reason'),
                validator: (v) =>
                    (v == null || v.trim().length < 3) ? 'Required' : null,
              ),
              const SizedBox(height: 16),
              ElevatedButton(
                onPressed: _saving ? null : _submit,
                child: Text(_saving ? 'Creating...' : 'Create Property Unit'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
