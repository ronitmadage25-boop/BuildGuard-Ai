import 'package:material_ui/material_ui.dart';

import '../../../core/models/auth_models.dart';
import '../../../core/models/crm_models.dart';
import '../../../core/network/api_client.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/utils/formatters.dart';
import '../../../shared/widgets/app_widgets.dart';

class AdminLeadsTab extends StatefulWidget {
  const AdminLeadsTab({super.key, required this.api});

  final ApiClient api;

  @override
  State<AdminLeadsTab> createState() => _AdminLeadsTabState();
}

class _AdminLeadsTabState extends State<AdminLeadsTab> {
  bool _showCustomers = false;
  String _leadFilter = 'ALL';
  String _search = '';

  List<LeadItem> _leads = const [];
  List<CustomerItem> _customers = const [];
  List<EmployeeItem> _employees = const [];
  List<ProjectItem> _projects = const [];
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
      final nowIso = DateTime.now().toUtc().toIso8601String();
      final results = await Future.wait([
        widget.api.listLeads(
          followUpBefore: _leadFilter == 'OVERDUE' ? nowIso : null,
          status: _leadFilter == 'CONVERTED' ? 'CONVERTED' : null,
          search: _search.trim().isNotEmpty ? _search.trim() : null,
          pageSize: 100,
        ),
        widget.api.listCustomers(
          search: _showCustomers && _search.trim().isNotEmpty
              ? _search.trim()
              : null,
          pageSize: 100,
        ),
        widget.api.listEmployees(),
        widget.api.listProjects(pageSize: 100),
      ]);
      if (!mounted) return;
      final leadRes = results[0] as PaginatedList<LeadItem>;
      final custRes = results[1] as PaginatedList<CustomerItem>;
      setState(() {
        _leads = _leadFilter == 'UNASSIGNED'
            ? leadRes.items.where((l) => l.assignedToUserId == null).toList()
            : leadRes.items;
        _customers = custRes.items;
        _employees = results[2] as List<EmployeeItem>;
        _projects = (results[3] as PaginatedList<ProjectItem>).items;
      });
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } catch (_) {
      if (mounted) setState(() => _error = 'Unable to load leads & customers.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _openCreateCustomer() async {
    final created = await showModalBottomSheet<CustomerItem>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (_) => _CreateCustomerSheet(api: widget.api),
    );
    if (created != null && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Customer ${created.fullName} registered.')),
      );
      await _load();
    }
  }

  Future<void> _openCreateLead() async {
    if (_customers.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Register a customer first.')),
      );
      return;
    }
    final created = await showModalBottomSheet<LeadItem>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (_) => _CreateLeadSheet(
        api: widget.api,
        customers: _customers,
        projects: _projects,
        salespersons: _employees
            .where((e) => e.role == 'SALESPERSON' && e.status == 'ACTIVE')
            .toList(),
      ),
    );
    if (created != null && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Lead created.')),
      );
      await _load();
    }
  }

  Future<void> _openLeadDetail(LeadItem lead) async {
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (_) => _AdminLeadDetailSheet(
        api: widget.api,
        leadId: lead.id,
        salespersons: _employees
            .where((e) => e.role == 'SALESPERSON' && e.status == 'ACTIVE')
            .toList(),
        onUpdated: _load,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final customerMap = {for (final c in _customers) c.id: c};
    final empMap = {for (final e in _employees) e.id: e};

    return Scaffold(
      backgroundColor: AppColors.background,
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _showCustomers ? _openCreateCustomer : _openCreateLead,
        backgroundColor: AppColors.primaryBlue,
        foregroundColor: AppColors.white,
        icon: const Icon(Icons.add),
        label: Text(_showCustomers ? 'Add Customer' : 'Add Lead'),
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 88),
          children: [
            Row(
              children: [
                Expanded(
                  child: SegmentedButton<bool>(
                    segments: [
                      ButtonSegment(
                        value: false,
                        label: Text('Leads (${_leads.length})'),
                      ),
                      ButtonSegment(
                        value: true,
                        label: Text('Customers (${_customers.length})'),
                      ),
                    ],
                    selected: {_showCustomers},
                    onSelectionChanged: (s) {
                      setState(() => _showCustomers = s.first);
                      _load();
                    },
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            TextField(
              onChanged: (v) {
                _search = v;
                _load();
              },
              decoration: InputDecoration(
                prefixIcon: const Icon(Icons.search, size: 18),
                hintText: _showCustomers
                    ? 'Search customer name or phone...'
                    : 'Search buyer or lead notes...',
              ),
            ),
            if (!_showCustomers) ...[
              const SizedBox(height: 10),
              SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: Row(
                  children: [
                    ('ALL', 'All Leads'),
                    ('UNASSIGNED', 'Unassigned'),
                    ('OVERDUE', 'Overdue Follow-ups'),
                    ('CONVERTED', 'Converted'),
                  ].map((pair) {
                    return Padding(
                      padding: const EdgeInsets.only(right: 8),
                      child: ChoiceChip(
                        label: Text(pair.$2),
                        selected: _leadFilter == pair.$1,
                        onSelected: (_) {
                          setState(() => _leadFilter = pair.$1);
                          _load();
                        },
                      ),
                    );
                  }).toList(),
                ),
              ),
            ],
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
                  SkeletonBox(height: 82),
                  SizedBox(height: 10),
                  SkeletonBox(height: 82),
                ],
              )
            else if (!_showCustomers)
              if (_leads.isEmpty)
                EmptyStateCard(
                  icon: Icons.people_outline,
                  title: 'No leads found',
                  description:
                      'Add prospective customers and create leads to assign them to your sales team.',
                  action: ElevatedButton(
                    onPressed: _openCreateCustomer,
                    child: const Text('Register Customer'),
                  ),
                )
              else
                ..._leads.map((lead) {
                  final cust = customerMap[lead.customerId];
                  final assignee = lead.assignedToUserId != null
                      ? empMap[lead.assignedToUserId!]
                      : null;
                  return Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: InkWell(
                      borderRadius: BorderRadius.circular(AppRadius.md),
                      onTap: () => _openLeadDetail(lead),
                      child: AppCard(
                        padding: const EdgeInsets.all(14),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              children: [
                                Expanded(
                                  child: Text(
                                    cust?.fullName ?? 'Buyer Lead',
                                    style: const TextStyle(
                                      fontSize: 15,
                                      fontWeight: FontWeight.w700,
                                    ),
                                  ),
                                ),
                                AppBadge(
                                  label: formatStatusLabel(lead.status),
                                  tone: lead.status == 'CONVERTED'
                                      ? BadgeTone.success
                                      : lead.status == 'LOST'
                                          ? BadgeTone.error
                                          : BadgeTone.primary,
                                ),
                              ],
                            ),
                            const SizedBox(height: 4),
                            Text(
                              '${cust?.primaryPhone ?? ''} · Assignee: ${assignee?.fullName ?? 'Unassigned'}',
                              style: const TextStyle(
                                fontSize: 12,
                                color: AppColors.secondaryText,
                              ),
                            ),
                            if (lead.nextFollowUpAt != null) ...[
                              const SizedBox(height: 6),
                              Text(
                                'Follow-up: ${formatDateTime(lead.nextFollowUpAt)}',
                                style: const TextStyle(
                                  fontSize: 12,
                                  fontWeight: FontWeight.w500,
                                  color: AppColors.primaryText,
                                ),
                              ),
                            ],
                          ],
                        ),
                      ),
                    ),
                  );
                })
            else if (_customers.isEmpty)
              EmptyStateCard(
                icon: Icons.person_add_outlined,
                title: 'No customers yet',
                description: 'Register prospective buyers with budget and flat preferences.',
                action: ElevatedButton(
                  onPressed: _openCreateCustomer,
                  child: const Text('Add Customer'),
                ),
              )
            else
              ..._customers.map(
                (c) => Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: AppCard(
                    padding: const EdgeInsets.all(14),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            Expanded(
                              child: Text(
                                c.fullName,
                                style: const TextStyle(
                                  fontSize: 15,
                                  fontWeight: FontWeight.w700,
                                ),
                              ),
                            ),
                            AppBadge(
                              label: formatStatusLabel(c.source),
                              tone: BadgeTone.neutral,
                            ),
                          ],
                        ),
                        const SizedBox(height: 4),
                        Text(
                          '${c.primaryPhone}${c.email != null ? ' · ${c.email}' : ''}',
                          style: const TextStyle(
                            fontSize: 12,
                            color: AppColors.secondaryText,
                          ),
                        ),
                        if (c.budgetMin != null || c.budgetMax != null) ...[
                          const SizedBox(height: 6),
                          Text(
                            'Budget: ${c.budgetMin != null ? formatINRCompact(c.budgetMin) : '—'} – ${c.budgetMax != null ? formatINRCompact(c.budgetMax) : '—'} · ${c.preferredPropertyType ?? 'Any'}',
                            style: const TextStyle(
                              fontSize: 12,
                              fontWeight: FontWeight.w600,
                              color: AppColors.primaryText,
                            ),
                          ),
                        ],
                      ],
                    ),
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class _AdminLeadDetailSheet extends StatefulWidget {
  const _AdminLeadDetailSheet({
    required this.api,
    required this.leadId,
    required this.salespersons,
    required this.onUpdated,
  });

  final ApiClient api;
  final String leadId;
  final List<EmployeeItem> salespersons;
  final Future<void> Function() onUpdated;

  @override
  State<_AdminLeadDetailSheet> createState() => _AdminLeadDetailSheetState();
}

class _AdminLeadDetailSheetState extends State<_AdminLeadDetailSheet> {
  LeadDetailItem? _detail;
  bool _loading = true;
  bool _saving = false;
  String? _error;
  String? _selectedSalespersonId;
  final _noteCtrl = TextEditingController();

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _noteCtrl.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final d = await widget.api.getLeadDetail(widget.leadId);
      if (mounted) {
        setState(() {
          _detail = d;
          _selectedSalespersonId = d.assignedToUserId ??
              (widget.salespersons.isNotEmpty ? widget.salespersons.first.id : null);
        });
      }
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _assign() async {
    if (_selectedSalespersonId == null) return;
    setState(() => _saving = true);
    try {
      await widget.api.assignLead(
        leadId: widget.leadId,
        assignedToUserId: _selectedSalespersonId!,
        note: 'Assigned via Admin mobile app',
      );
      await _load();
      await widget.onUpdated();
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _addNote() async {
    if (_noteCtrl.text.trim().isEmpty) return;
    setState(() => _saving = true);
    try {
      await widget.api.addLeadActivity(
        leadId: widget.leadId,
        note: _noteCtrl.text.trim(),
      );
      _noteCtrl.clear();
      await _load();
      await widget.onUpdated();
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return DraggableScrollableSheet(
      expand: false,
      initialChildSize: 0.78,
      maxChildSize: 0.94,
      builder: (ctx, scrollCtrl) {
        if (_loading) {
          return const Padding(
            padding: EdgeInsets.all(20),
            child: SkeletonBox(height: 160),
          );
        }
        final lead = _detail;
        if (lead == null) {
          return Padding(
            padding: const EdgeInsets.all(20),
            child: AppBanner(
              tone: BannerTone.error,
              message: _error ?? 'Lead not found.',
            ),
          );
        }
        return ListView(
          controller: scrollCtrl,
          padding: const EdgeInsets.all(20),
          children: [
            Text(
              lead.customer.fullName,
              style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
            ),
            Text(
              '${lead.customer.primaryPhone} · ${formatStatusLabel(lead.status)}',
              style: const TextStyle(fontSize: 12.5, color: AppColors.secondaryText),
            ),
            if (_error != null) ...[
              const SizedBox(height: 10),
              AppBanner(tone: BannerTone.error, message: _error!),
            ],
            const SizedBox(height: 14),
            if (widget.salespersons.isNotEmpty) ...[
              DropdownButtonFormField<String>(
                initialValue: _selectedSalespersonId,
                isExpanded: true,
                decoration: const InputDecoration(labelText: 'Assign Salesperson'),
                items: widget.salespersons
                    .map(
                      (sp) => DropdownMenuItem(
                        value: sp.id,
                        child: Text(sp.fullName, overflow: TextOverflow.ellipsis),
                      ),
                    )
                    .toList(),
                onChanged: (v) => setState(() => _selectedSalespersonId = v),
              ),
              const SizedBox(height: 8),
              ElevatedButton(
                onPressed: _saving ? null : _assign,
                child: const Text('Save Lead Assignment'),
              ),
              const SizedBox(height: 16),
            ],
            TextField(
              controller: _noteCtrl,
              decoration: const InputDecoration(
                labelText: 'Append Activity Note',
                hintText: 'Add follow-up instructions...',
              ),
            ),
            const SizedBox(height: 8),
            OutlinedButton(
              onPressed: _saving ? null : _addNote,
              child: const Text('Log Note'),
            ),
            const SizedBox(height: 18),
            const Text(
              'Activity History',
              style: TextStyle(fontSize: 14, fontWeight: FontWeight.w700),
            ),
            const SizedBox(height: 8),
            ...lead.activities.map(
              (a) => Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: AppCard(
                  padding: const EdgeInsets.all(12),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        formatStatusLabel(a.activityType),
                        style: const TextStyle(
                          fontSize: 12.5,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      if (a.note != null) ...[
                        const SizedBox(height: 4),
                        Text(a.note!, style: const TextStyle(fontSize: 12.5)),
                      ],
                      const SizedBox(height: 4),
                      Text(
                        formatDateTime(a.createdAt),
                        style: const TextStyle(
                          fontSize: 11,
                          color: AppColors.secondaryText,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ],
        );
      },
    );
  }
}

class _CreateCustomerSheet extends StatefulWidget {
  const _CreateCustomerSheet({required this.api});

  final ApiClient api;

  @override
  State<_CreateCustomerSheet> createState() => _CreateCustomerSheetState();
}

class _CreateCustomerSheetState extends State<_CreateCustomerSheet> {
  final _formKey = GlobalKey<FormState>();
  final _nameCtrl = TextEditingController();
  final _phoneCtrl = TextEditingController();
  final _emailCtrl = TextEditingController();
  final _budgetMaxCtrl = TextEditingController();
  final _reqCtrl = TextEditingController();
  String _preferredType = '2 BHK';
  bool _saving = false;
  String? _error;

  @override
  void dispose() {
    _nameCtrl.dispose();
    _phoneCtrl.dispose();
    _emailCtrl.dispose();
    _budgetMaxCtrl.dispose();
    _reqCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!(_formKey.currentState?.validate() ?? false)) return;
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      final created = await widget.api.createCustomer(
        fullName: _nameCtrl.text,
        primaryPhone: _phoneCtrl.text,
        email: _emailCtrl.text,
        budgetMax: double.tryParse(_budgetMaxCtrl.text.trim()),
        preferredPropertyType: _preferredType,
        requirements: _reqCtrl.text,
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
                'Register Customer',
                style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
              ),
              if (_error != null) ...[
                const SizedBox(height: 10),
                AppBanner(tone: BannerTone.error, message: _error!),
              ],
              const SizedBox(height: 12),
              TextFormField(
                controller: _nameCtrl,
                decoration: const InputDecoration(labelText: 'Full Name'),
                validator: (v) =>
                    (v == null || v.trim().length < 2) ? 'Required' : null,
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _phoneCtrl,
                keyboardType: TextInputType.phone,
                decoration: const InputDecoration(labelText: 'Primary Phone'),
                validator: (v) =>
                    (v == null || v.trim().length < 7) ? 'Required' : null,
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _emailCtrl,
                keyboardType: TextInputType.emailAddress,
                decoration: const InputDecoration(labelText: 'Email (Optional)'),
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _budgetMaxCtrl,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(labelText: 'Max Budget (₹)'),
              ),
              const SizedBox(height: 10),
              DropdownButtonFormField<String>(
                initialValue: _preferredType,
                decoration: const InputDecoration(labelText: 'Preferred Unit'),
                items: const ['1 BHK', '2 BHK', '3 BHK', 'PENTHOUSE']
                    .map((t) => DropdownMenuItem(value: t, child: Text(t)))
                    .toList(),
                onChanged: (v) {
                  if (v != null) setState(() => _preferredType = v);
                },
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _reqCtrl,
                decoration: const InputDecoration(labelText: 'Requirements'),
              ),
              const SizedBox(height: 16),
              ElevatedButton(
                onPressed: _saving ? null : _submit,
                child: Text(_saving ? 'Saving...' : 'Save Customer'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _CreateLeadSheet extends StatefulWidget {
  const _CreateLeadSheet({
    required this.api,
    required this.customers,
    required this.projects,
    required this.salespersons,
  });

  final ApiClient api;
  final List<CustomerItem> customers;
  final List<ProjectItem> projects;
  final List<EmployeeItem> salespersons;

  @override
  State<_CreateLeadSheet> createState() => _CreateLeadSheetState();
}

class _CreateLeadSheetState extends State<_CreateLeadSheet> {
  late String _customerId;
  String? _projectId;
  String? _assigneeId;
  String _priority = 'MEDIUM';
  final _notesCtrl = TextEditingController();
  bool _saving = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _customerId = widget.customers.first.id;
  }

  @override
  void dispose() {
    _notesCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      final created = await widget.api.createLead(
        customerId: _customerId,
        interestedProjectId: _projectId,
        assignedToUserId: _assigneeId,
        priority: _priority,
        notes: _notesCtrl.text,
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
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text(
              'Create Sales Lead',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
            ),
            if (_error != null) ...[
              const SizedBox(height: 10),
              AppBanner(tone: BannerTone.error, message: _error!),
            ],
            const SizedBox(height: 12),
            DropdownButtonFormField<String>(
              initialValue: _customerId,
              decoration: const InputDecoration(labelText: 'Customer'),
              items: widget.customers
                  .map(
                    (c) => DropdownMenuItem(
                      value: c.id,
                      child: Text('${c.fullName} (${c.primaryPhone})'),
                    ),
                  )
                  .toList(),
              onChanged: (v) {
                if (v != null) setState(() => _customerId = v);
              },
            ),
            const SizedBox(height: 10),
            if (widget.projects.isNotEmpty) ...[
              DropdownButtonFormField<String>(
                initialValue: _projectId ?? '',
                decoration:
                    const InputDecoration(labelText: 'Interested Project'),
                items: [
                  const DropdownMenuItem(value: '', child: Text('Any Project')),
                  ...widget.projects.map(
                    (p) => DropdownMenuItem(value: p.id, child: Text(p.name)),
                  ),
                ],
                onChanged: (v) => setState(
                    () => _projectId = (v == null || v.isEmpty) ? null : v),
              ),
              const SizedBox(height: 10),
            ],
            if (widget.salespersons.isNotEmpty) ...[
              DropdownButtonFormField<String>(
                initialValue: _assigneeId ?? '',
                decoration: const InputDecoration(labelText: 'Assign Salesperson'),
                items: [
                  const DropdownMenuItem(value: '', child: Text('Unassigned')),
                  ...widget.salespersons.map(
                    (s) =>
                        DropdownMenuItem(value: s.id, child: Text(s.fullName)),
                  ),
                ],
                onChanged: (v) => setState(
                    () => _assigneeId = (v == null || v.isEmpty) ? null : v),
              ),
              const SizedBox(height: 10),
            ],
            DropdownButtonFormField<String>(
              initialValue: _priority,
              decoration: const InputDecoration(labelText: 'Priority'),
              items: const ['HIGH', 'MEDIUM', 'LOW']
                  .map((p) => DropdownMenuItem(value: p, child: Text(p)))
                  .toList(),
              onChanged: (v) {
                if (v != null) setState(() => _priority = v);
              },
            ),
            const SizedBox(height: 10),
            TextFormField(
              controller: _notesCtrl,
              decoration: const InputDecoration(labelText: 'Lead Notes'),
            ),
            const SizedBox(height: 16),
            ElevatedButton(
              onPressed: _saving ? null : _submit,
              child: Text(_saving ? 'Creating...' : 'Create Lead'),
            ),
          ],
        ),
      ),
    );
  }
}
