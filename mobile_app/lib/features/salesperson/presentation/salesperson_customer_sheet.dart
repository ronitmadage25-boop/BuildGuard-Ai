import 'package:material_ui/material_ui.dart';

import '../../../core/models/crm_models.dart';
import '../../../core/network/api_client.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/utils/formatters.dart';
import '../../../shared/widgets/app_widgets.dart';
import '../../calling/calling_flow_helpers.dart';

const _propertyRequirementOptions = [
  '1 RK',
  '1 BHK',
  '2 BHK',
  '3 BHK',
  '4 BHK',
  'COMMERCIAL',
  'OTHER',
];

const _purchaseTimelineOptions = [
  'Immediate',
  '1-3 Months',
  '3-6 Months',
  '6+ Months',
];

class SalesCustomerFormResult {
  const SalesCustomerFormResult({
    required this.customer,
    required this.callImmediately,
  });

  final CustomerItem customer;
  final bool callImmediately;
}

/// Open full or partial customer creation / editing sheet with Save and Save & Call actions.
Future<void> openSalesCustomerFlow(
  BuildContext context, {
  required ApiClient api,
  CustomerItem? existing,
  ValueChanged<CustomerItem>? onCustomerSaved,
  VoidCallback? onCallCompletedOrStarted,
}) async {
  final result = await showModalBottomSheet<SalesCustomerFormResult>(
    context: context,
    isScrollControlled: true,
    backgroundColor: AppColors.white,
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
    ),
    builder: (_) => _SalesCustomerFormSheet(api: api, existing: existing),
  );

  if (result == null || !context.mounted) return;
  onCustomerSaved?.call(result.customer);

  if (result.callImmediately && context.mounted) {
    await startVerifiedBusinessCallFlow(
      context,
      api: api,
      customerId: result.customer.id,
      customerName: result.customer.fullName,
      customerPhone: result.customer.primaryPhone,
      leadId: result.customer.initialLeadId,
      onCallCreated: onCallCompletedOrStarted,
    );
  }
}

/// Minimal quick-number workflow: enter Name + Mobile, save minimal record, and initiate verified call.
Future<void> openQuickNewNumberCallFlow(
  BuildContext context, {
  required ApiClient api,
  ValueChanged<CustomerItem>? onCustomerSaved,
  VoidCallback? onCallCreated,
}) async {
  final customer = await showModalBottomSheet<CustomerItem>(
    context: context,
    isScrollControlled: true,
    backgroundColor: AppColors.white,
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
    ),
    builder: (_) => _QuickNumberCallSheet(api: api),
  );
  if (customer == null || !context.mounted) return;
  onCustomerSaved?.call(customer);

  await startVerifiedBusinessCallFlow(
    context,
    api: api,
    customerId: customer.id,
    customerName: customer.fullName,
    customerPhone: customer.primaryPhone,
    leadId: customer.initialLeadId,
    onCallCreated: onCallCreated,
  );
}

String _normalizeCountryPhone(String raw) {
  final cleaned = raw.trim().replaceAll(RegExp(r'[\s\-()]'), '');
  if (cleaned.isEmpty) return '';
  if (cleaned.startsWith('+') || cleaned.startsWith('00')) return cleaned;
  if (RegExp(r'^[6-9]\d{9}$').hasMatch(cleaned)) return '+91$cleaned';
  return cleaned;
}

class _SalesCustomerFormSheet extends StatefulWidget {
  const _SalesCustomerFormSheet({required this.api, this.existing});

  final ApiClient api;
  final CustomerItem? existing;

  @override
  State<_SalesCustomerFormSheet> createState() =>
      _SalesCustomerFormSheetState();
}

class _SalesCustomerFormSheetState extends State<_SalesCustomerFormSheet> {
  final _formKey = GlobalKey<FormState>();
  late final TextEditingController _nameCtrl;
  late final TextEditingController _phoneCtrl;
  late final TextEditingController _altPhoneCtrl;
  late final TextEditingController _emailCtrl;
  late final TextEditingController _locationCtrl;
  late final TextEditingController _budgetMinCtrl;
  late final TextEditingController _budgetMaxCtrl;
  late final TextEditingController _requirementsCtrl;
  late final TextEditingController _notesCtrl;

  String? _propertyType;
  String? _purchasePurpose;
  String? _timeline;
  String? _projectId;
  DateTime? _followUpAt;
  List<ProjectItem> _projects = const [];
  bool _showExtended = true;
  bool _saving = false;
  String? _error;
  String? _ownedDuplicateCustomerId;

  bool get _isEditing => widget.existing != null;

  @override
  void initState() {
    super.initState();
    final ex = widget.existing;
    _nameCtrl = TextEditingController(text: ex?.fullName ?? '');
    _phoneCtrl = TextEditingController(text: ex?.primaryPhone ?? '+91');
    _altPhoneCtrl = TextEditingController(text: ex?.alternatePhone ?? '');
    _emailCtrl = TextEditingController(text: ex?.email ?? '');
    _locationCtrl = TextEditingController(text: ex?.preferredLocation ?? '');
    _budgetMinCtrl = TextEditingController(
      text: ex?.budgetMin != null ? ex!.budgetMin!.toStringAsFixed(0) : '',
    );
    _budgetMaxCtrl = TextEditingController(
      text: ex?.budgetMax != null ? ex!.budgetMax!.toStringAsFixed(0) : '',
    );
    _requirementsCtrl = TextEditingController(text: ex?.requirements ?? '');
    _notesCtrl = TextEditingController(text: ex?.notes ?? '');
    _propertyType = ex?.preferredPropertyType;
    _purchasePurpose = ex?.purchasePurpose;
    _timeline = ex?.expectedPurchaseTimeline;
    _showExtended = ex != null;
    if (!_isEditing) {
      _loadProjects();
    }
  }

  Future<void> _loadProjects() async {
    try {
      final res = await widget.api.listProjects(pageSize: 50);
      if (mounted) setState(() => _projects = res.items);
    } catch (_) {
      // Optional dropdown falls back gracefully when offline/unavailable.
    }
  }

  @override
  void dispose() {
    _nameCtrl.dispose();
    _phoneCtrl.dispose();
    _altPhoneCtrl.dispose();
    _emailCtrl.dispose();
    _locationCtrl.dispose();
    _budgetMinCtrl.dispose();
    _budgetMaxCtrl.dispose();
    _requirementsCtrl.dispose();
    _notesCtrl.dispose();
    super.dispose();
  }

  Future<void> _pickFollowUp() async {
    final now = DateTime.now();
    final date = await showDatePicker(
      context: context,
      initialDate: _followUpAt ?? now.add(const Duration(days: 1)),
      firstDate: now.subtract(const Duration(days: 1)),
      lastDate: now.add(const Duration(days: 365)),
    );
    if (date == null || !mounted) return;
    final time = await showTimePicker(
      context: context,
      initialTime: TimeOfDay.fromDateTime(_followUpAt ?? now),
    );
    if (!mounted) return;
    setState(() {
      _followUpAt = DateTime(
        date.year,
        date.month,
        date.day,
        time?.hour ?? 11,
        time?.minute ?? 0,
      );
    });
  }

  Future<void> _submit({required bool callAfter}) async {
    if (_saving) return;
    if (!(_formKey.currentState?.validate() ?? false)) return;

    final bMin = double.tryParse(_budgetMinCtrl.text.trim());
    final bMax = double.tryParse(_budgetMaxCtrl.text.trim());
    if (bMin != null && bMax != null && bMax < bMin) {
      setState(
        () => _error = 'Maximum budget must be greater than or equal to minimum budget.',
      );
      return;
    }

    setState(() {
      _saving = true;
      _error = null;
      _ownedDuplicateCustomerId = null;
    });

    try {
      final CustomerItem saved;
      if (_isEditing) {
        saved = await widget.api.updateCustomer(
          customerId: widget.existing!.id,
          fullName: _nameCtrl.text.trim(),
          alternatePhone: _normalizeCountryPhone(_altPhoneCtrl.text),
          email: _emailCtrl.text.trim(),
          preferredLocation: _locationCtrl.text.trim(),
          budgetMin: bMin,
          budgetMax: bMax,
          preferredPropertyType: _propertyType,
          purchasePurpose: _purchasePurpose,
          expectedPurchaseTimeline: _timeline,
          requirements: _requirementsCtrl.text.trim(),
          notes: _notesCtrl.text.trim(),
        );
      } else {
        saved = await widget.api.createCustomer(
          fullName: _nameCtrl.text.trim(),
          primaryPhone: _normalizeCountryPhone(_phoneCtrl.text),
          alternatePhone: _altPhoneCtrl.text.trim().isNotEmpty
              ? _normalizeCountryPhone(_altPhoneCtrl.text)
              : null,
          email: _emailCtrl.text.trim(),
          preferredLocation: _locationCtrl.text.trim(),
          budgetMin: bMin,
          budgetMax: bMax,
          preferredPropertyType: _propertyType,
          purchasePurpose: _purchasePurpose,
          expectedPurchaseTimeline: _timeline,
          requirements: _requirementsCtrl.text.trim(),
          notes: _notesCtrl.text.trim(),
          interestedProjectId: _projectId,
          nextFollowUpAt: _followUpAt?.toUtc().toIso8601String(),
        );
      }

      if (mounted) {
        Navigator.of(context).pop(
          SalesCustomerFormResult(
            customer: saved,
            callImmediately: callAfter,
          ),
        );
      }
    } on ApiException catch (err) {
      if (mounted) {
        setState(() {
          _error = err.message;
          if (err.code == 'DUPLICATE_CUSTOMER_PHONE' &&
              (err.ownedByCaller ?? false)) {
            _ownedDuplicateCustomerId = err.existingCustomerId;
          }
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() => _error = 'Unable to save customer right now.');
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _callExistingDuplicate() async {
    final dupId = _ownedDuplicateCustomerId;
    if (dupId == null) return;
    setState(() => _saving = true);
    try {
      final list = await widget.api.listCustomers(pageSize: 100);
      final match = list.items.where((c) => c.id == dupId).firstOrNull;
      if (match != null && mounted) {
        Navigator.of(context).pop(
          SalesCustomerFormResult(customer: match, callImmediately: true),
        );
        return;
      }
      if (mounted) {
        setState(() => _error = 'Open customer from Business Calling list.');
      }
    } catch (_) {
      if (mounted) {
        setState(() => _error = 'Unable to load existing customer.');
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final bottomInset = MediaQuery.of(context).viewInsets.bottom;
    return Padding(
      padding: EdgeInsets.fromLTRB(20, 18, 20, 20 + bottomInset),
      child: DraggableScrollableSheet(
        expand: false,
        initialChildSize: 0.88,
        maxChildSize: 0.96,
        minChildSize: 0.55,
        builder: (_, scrollCtrl) => Form(
          key: _formKey,
          child: ListView(
            controller: scrollCtrl,
            children: [
              Text(
                _isEditing ? 'Update Customer Profile' : 'Add Customer & Lead',
                style: const TextStyle(
                  fontSize: 18,
                  fontWeight: FontWeight.w700,
                  color: AppColors.primaryText,
                ),
              ),
              const SizedBox(height: 4),
              Text(
                _isEditing
                    ? 'Complete remaining buyer requirements anytime after your conversation.'
                    : 'Only name and mobile number are required upfront. You can fill extra requirements now or after calling.',
                style: const TextStyle(
                  fontSize: 12,
                  color: AppColors.secondaryText,
                ),
              ),
              const SizedBox(height: 12),
              if (_error != null) ...[
                AppBanner(
                  tone: BannerTone.error,
                  message: _error!,
                  action: _ownedDuplicateCustomerId != null
                      ? TextButton(
                          onPressed: _saving ? null : _callExistingDuplicate,
                          child: const Text('Call Existing'),
                        )
                      : null,
                ),
                const SizedBox(height: 12),
              ],
              TextFormField(
                controller: _nameCtrl,
                decoration: const InputDecoration(labelText: 'Full Name *'),
                textCapitalization: TextCapitalization.words,
                validator: (v) => (v == null || v.trim().length < 2)
                    ? 'Enter customer full name'
                    : null,
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _phoneCtrl,
                enabled: !_isEditing,
                keyboardType: TextInputType.phone,
                decoration: const InputDecoration(
                  labelText: 'Mobile Number (with country code) *',
                  hintText: '+919820011223',
                ),
                validator: (v) {
                  final normalized = _normalizeCountryPhone(v ?? '');
                  if (!RegExp(r'^\+?[0-9]{8,15}$').hasMatch(normalized)) {
                    return 'Enter valid phone number with country code';
                  }
                  return null;
                },
              ),
              const SizedBox(height: 10),
              Align(
                alignment: Alignment.centerLeft,
                child: TextButton.icon(
                  onPressed: () =>
                      setState(() => _showExtended = !_showExtended),
                  icon: Icon(
                    _showExtended ? Icons.expand_less : Icons.expand_more,
                    size: 18,
                  ),
                  label: Text(
                    _showExtended
                        ? 'Hide Optional Requirements'
                        : 'Add Budget, Project & Requirements (Optional)',
                  ),
                ),
              ),
              if (_showExtended) ...[
                const SizedBox(height: 4),
                TextFormField(
                  controller: _altPhoneCtrl,
                  keyboardType: TextInputType.phone,
                  decoration: const InputDecoration(
                    labelText: 'Alternative Mobile (Optional)',
                    hintText: '+91...',
                  ),
                ),
                const SizedBox(height: 10),
                TextFormField(
                  controller: _emailCtrl,
                  keyboardType: TextInputType.emailAddress,
                  decoration: const InputDecoration(labelText: 'Email (Optional)'),
                ),
                const SizedBox(height: 10),
                TextFormField(
                  controller: _locationCtrl,
                  decoration: const InputDecoration(
                    labelText: 'Preferred Location (Optional)',
                    hintText: 'Baner / Wakad / Kharadi',
                  ),
                ),
                const SizedBox(height: 10),
                const Text(
                  'Property Requirement (Optional)',
                  style: TextStyle(
                    fontSize: 12.5,
                    fontWeight: FontWeight.w600,
                    color: AppColors.secondaryText,
                  ),
                ),
                const SizedBox(height: 6),
                Wrap(
                  spacing: 6,
                  runSpacing: 6,
                  children: _propertyRequirementOptions.map((opt) {
                    final label = opt == 'COMMERCIAL'
                        ? 'Commercial'
                        : opt == 'OTHER'
                            ? 'Other'
                            : opt;
                    return ChoiceChip(
                      label: Text(label),
                      selected: _propertyType == opt,
                      onSelected: (selected) => setState(
                        () => _propertyType = selected ? opt : null,
                      ),
                    );
                  }).toList(),
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(
                      child: TextFormField(
                        controller: _budgetMinCtrl,
                        keyboardType: TextInputType.number,
                        decoration: const InputDecoration(
                          labelText: 'Min Budget (₹)',
                        ),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: TextFormField(
                        controller: _budgetMaxCtrl,
                        keyboardType: TextInputType.number,
                        decoration: const InputDecoration(
                          labelText: 'Max Budget (₹)',
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                if (!_isEditing && _projects.isNotEmpty) ...[
                  DropdownButtonFormField<String>(
                    initialValue: _projectId,
                    isExpanded: true,
                    decoration: const InputDecoration(
                      labelText: 'Interested Project (Optional)',
                    ),
                    items: _projects
                        .map(
                          (p) => DropdownMenuItem(
                            value: p.id,
                            child: Text(p.name, overflow: TextOverflow.ellipsis),
                          ),
                        )
                        .toList(),
                    onChanged: (v) => setState(() => _projectId = v),
                  ),
                  const SizedBox(height: 10),
                ],
                Row(
                  children: [
                    Expanded(
                      child: DropdownButtonFormField<String>(
                        initialValue: _purchasePurpose,
                        isExpanded: true,
                        decoration: const InputDecoration(
                          labelText: 'Purchase Purpose',
                        ),
                        items: const [
                          DropdownMenuItem(
                            value: 'SELF_USE',
                            child: Text('Self-Use', overflow: TextOverflow.ellipsis),
                          ),
                          DropdownMenuItem(
                            value: 'INVESTMENT',
                            child: Text('Investment', overflow: TextOverflow.ellipsis),
                          ),
                        ],
                        onChanged: (v) => setState(() => _purchasePurpose = v),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: DropdownButtonFormField<String>(
                        initialValue: _purchaseTimelineOptions.contains(_timeline)
                            ? _timeline
                            : null,
                        isExpanded: true,
                        decoration: const InputDecoration(
                          labelText: 'Purchase Timeline',
                        ),
                        items: _purchaseTimelineOptions
                            .map(
                              (t) => DropdownMenuItem(
                                value: t,
                                child: Text(t, overflow: TextOverflow.ellipsis),
                              ),
                            )
                            .toList(),
                        onChanged: (v) => setState(() => _timeline = v),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                TextFormField(
                  controller: _requirementsCtrl,
                  maxLines: 2,
                  decoration: const InputDecoration(
                    labelText: 'Additional Requirements (Optional)',
                  ),
                ),
                const SizedBox(height: 10),
                TextFormField(
                  controller: _notesCtrl,
                  maxLines: 2,
                  decoration: const InputDecoration(
                    labelText: 'Initial Notes (Optional)',
                  ),
                ),
                if (!_isEditing) ...[
                  const SizedBox(height: 10),
                  OutlinedButton.icon(
                    onPressed: _pickFollowUp,
                    icon: const Icon(Icons.calendar_today_outlined, size: 16),
                    label: Text(
                      _followUpAt != null
                          ? 'Follow-up: ${formatDateTime(_followUpAt!.toIso8601String())}'
                          : 'Set Follow-Up Date (Optional)',
                    ),
                  ),
                ],
              ],
              const SizedBox(height: 16),
              if (_isEditing)
                ElevatedButton(
                  onPressed: _saving ? null : () => _submit(callAfter: false),
                  child: Text(_saving ? 'Saving...' : 'Save Customer Details'),
                )
              else
                Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    ElevatedButton.icon(
                      onPressed:
                          _saving ? null : () => _submit(callAfter: true),
                      icon: const Icon(Icons.phone_in_talk, size: 18),
                      label: Text(
                        _saving ? 'Saving...' : 'Save & Call Customer',
                      ),
                    ),
                    const SizedBox(height: 8),
                    OutlinedButton(
                      onPressed:
                          _saving ? null : () => _submit(callAfter: false),
                      child: const Text('Save Customer Only'),
                    ),
                  ],
                ),
            ],
          ),
        ),
      ),
    );
  }
}

class _QuickNumberCallSheet extends StatefulWidget {
  const _QuickNumberCallSheet({required this.api});

  final ApiClient api;

  @override
  State<_QuickNumberCallSheet> createState() => _QuickNumberCallSheetState();
}

class _QuickNumberCallSheetState extends State<_QuickNumberCallSheet> {
  final _formKey = GlobalKey<FormState>();
  final _nameCtrl = TextEditingController();
  final _phoneCtrl = TextEditingController(text: '+91');
  final _noteCtrl = TextEditingController();
  bool _saving = false;
  String? _error;

  @override
  void dispose() {
    _nameCtrl.dispose();
    _phoneCtrl.dispose();
    _noteCtrl.dispose();
    super.dispose();
  }

  Future<void> _createAndCall() async {
    if (_saving || !(_formKey.currentState?.validate() ?? false)) return;
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      final cust = await widget.api.createCustomer(
        fullName: _nameCtrl.text.trim(),
        primaryPhone: _normalizeCountryPhone(_phoneCtrl.text),
        notes: _noteCtrl.text.trim(),
        source: 'PHONE',
      );
      if (mounted) Navigator.of(context).pop(cust);
    } on ApiException catch (err) {
      if (mounted) {
        if (err.code == 'DUPLICATE_CUSTOMER_PHONE' &&
            (err.ownedByCaller ?? false) &&
            err.existingCustomerId != null) {
          final existing = await widget.api.listCustomers(pageSize: 100);
          final found = existing.items
              .where((c) => c.id == err.existingCustomerId)
              .firstOrNull;
          if (found != null && mounted) {
            Navigator.of(context).pop(found);
            return;
          }
        }
        setState(() => _error = err.message);
      }
    } catch (_) {
      if (mounted) {
        setState(() => _error = 'Unable to create customer record.');
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final bottomInset = MediaQuery.of(context).viewInsets.bottom;
    return Padding(
      padding: EdgeInsets.fromLTRB(20, 20, 20, 22 + bottomInset),
      child: SingleChildScrollView(
        child: Form(
          key: _formKey,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Text(
                'Quick New-Number Business Call',
                style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
              ),
              const SizedBox(height: 4),
              const Text(
                'Creates a minimal customer and lead associated with you, then initiates a verified recorded business call.',
                style: TextStyle(fontSize: 12, color: AppColors.secondaryText),
              ),
              const SizedBox(height: 12),
              if (_error != null) ...[
                AppBanner(tone: BannerTone.error, message: _error!),
                const SizedBox(height: 10),
              ],
              TextFormField(
                controller: _nameCtrl,
                decoration: const InputDecoration(
                  labelText: 'Prospect Name *',
                  hintText: 'e.g. Neha Sharma',
                ),
                validator: (v) => (v == null || v.trim().length < 2)
                    ? 'Enter at least 2 characters'
                    : null,
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _phoneCtrl,
                keyboardType: TextInputType.phone,
                decoration: const InputDecoration(
                  labelText: 'Mobile Number (with country code) *',
                  hintText: '+919820011223',
                ),
                validator: (v) {
                  final normalized = _normalizeCountryPhone(v ?? '');
                  if (!RegExp(r'^\+?[0-9]{8,15}$').hasMatch(normalized)) {
                    return 'Enter valid phone number';
                  }
                  return null;
                },
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _noteCtrl,
                decoration: const InputDecoration(
                  labelText: 'Quick Call Context (Optional)',
                ),
              ),
              const SizedBox(height: 16),
              ElevatedButton.icon(
                onPressed: _saving ? null : _createAndCall,
                icon: const Icon(Icons.phone_in_talk, size: 18),
                label: Text(_saving ? 'Creating...' : 'Save & Call Customer'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
