import 'package:material_ui/material_ui.dart';

import '../../../core/models/crm_models.dart';
import '../../../core/network/api_client.dart';
import '../../../core/theme/app_colors.dart';
import '../../../core/utils/formatters.dart';
import '../../../shared/widgets/app_widgets.dart';
import '../../calling/calling_flow_helpers.dart';
import 'salesperson_customer_sheet.dart';

class SalespersonLeadsTab extends StatefulWidget {
  const SalespersonLeadsTab({super.key, required this.api});

  final ApiClient api;

  @override
  State<SalespersonLeadsTab> createState() => _SalespersonLeadsTabState();
}

class _SalespersonLeadsTabState extends State<SalespersonLeadsTab> {
  String _filter = 'ALL';
  String _search = '';
  List<LeadItem> _leads = const [];
  List<CustomerItem> _customers = const [];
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
          status: (_filter == 'SITE_VISIT' || _filter == 'NEGOTIATION')
              ? _filter
              : null,
          followUpBefore: _filter == 'OVERDUE' ? nowIso : null,
          followUpAfter: _filter == 'UPCOMING' ? nowIso : null,
          search: _search.trim().isNotEmpty ? _search.trim() : null,
          sortBy: (_filter == 'OVERDUE' || _filter == 'UPCOMING')
              ? 'follow_up_asc'
              : 'newest',
          pageSize: 100,
        ),
        widget.api.listCustomers(pageSize: 100),
      ]);
      if (!mounted) return;
      setState(() {
        _leads = (results[0] as PaginatedList<LeadItem>).items;
        _customers = (results[1] as PaginatedList<CustomerItem>).items;
      });
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } catch (_) {
      if (mounted) setState(() => _error = 'Unable to load assigned leads.');
    } finally {
      if (mounted) setState(() => _loading = false);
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
      builder: (_) => _SalesLeadDetailSheet(
        api: widget.api,
        leadId: lead.id,
        onUpdated: _load,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final customerMap = {for (final c in _customers) c.id: c};

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'My Assigned Leads',
                      style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
                    ),
                    SizedBox(height: 4),
                    Text(
                      'Create prospects or manage leads assigned to you. Update stages and follow-ups.',
                      style: TextStyle(
                        fontSize: 12.5,
                        color: AppColors.secondaryText,
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 10),
              ElevatedButton.icon(
                onPressed: () => openSalesCustomerFlow(
                  context,
                  api: widget.api,
                  onCustomerSaved: (_) => _load(),
                  onCallCompletedOrStarted: () => _load(),
                ),
                icon: const Icon(Icons.person_add_outlined, size: 17),
                label: const Text('Add Customer'),
              ),
            ],
          ),
          const SizedBox(height: 12),
          TextField(
            onChanged: (v) {
              _search = v;
              _load();
            },
            decoration: const InputDecoration(
              prefixIcon: Icon(Icons.search, size: 18),
              hintText: 'Search assigned buyer or notes...',
            ),
          ),
          const SizedBox(height: 10),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                ('ALL', 'All Assigned'),
                ('UPCOMING', 'Upcoming Follow-ups'),
                ('OVERDUE', 'Overdue'),
                ('SITE_VISIT', 'Site Visit'),
                ('NEGOTIATION', 'Negotiation'),
              ].map((pair) {
                return Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: ChoiceChip(
                    label: Text(pair.$2),
                    selected: _filter == pair.$1,
                    onSelected: (_) {
                      setState(() => _filter = pair.$1);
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
          else if (_leads.isEmpty)
            const EmptyStateCard(
              icon: Icons.people_outline,
              title: 'No leads found right now',
              description:
                  'Tap Add Customer above to register a prospect directly, or wait for administrator assignments. Peer leads remain restricted.',
            )
          else
            ..._leads.map((lead) {
              final cust = customerMap[lead.customerId];
              return Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: InkWell(
                  borderRadius: BorderRadius.circular(AppRadius.md),
                  onTap: () => _openLeadDetail(lead),
                  child: AppCard(
                    padding: const EdgeInsets.all(14),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        MonogramAvatar(
                          name: cust?.fullName ?? 'Assigned Buyer',
                          size: 42,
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
                                      cust?.fullName ?? 'Assigned Buyer',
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
                                '${cust?.primaryPhone ?? ''} · ${cust?.preferredPropertyType ?? 'Requirement Pending'}',
                                style: const TextStyle(
                                  fontSize: 12,
                                  color: AppColors.secondaryText,
                                ),
                              ),
                              if (cust?.budgetMax != null) ...[
                                const SizedBox(height: 4),
                                Text(
                                  'Budget up to ${formatINRCompact(cust!.budgetMax)}',
                                  style: const TextStyle(
                                    fontSize: 12,
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                              ],
                              if (lead.nextFollowUpAt != null) ...[
                                const SizedBox(height: 6),
                                Row(
                                  children: [
                                    const Icon(
                                      Icons.schedule,
                                      size: 13,
                                      color: AppColors.primaryBlue,
                                    ),
                                    const SizedBox(width: 4),
                                    Expanded(
                                      child: Text(
                                        'Follow-up: ${formatDateTime(lead.nextFollowUpAt)}',
                                        style: const TextStyle(
                                          fontSize: 12,
                                          color: AppColors.primaryBlue,
                                          fontWeight: FontWeight.w600,
                                        ),
                                      ),
                                    ),
                                  ],
                                ),
                              ],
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

class _SalesLeadDetailSheet extends StatefulWidget {
  const _SalesLeadDetailSheet({
    required this.api,
    required this.leadId,
    required this.onUpdated,
  });

  final ApiClient api;
  final String leadId;
  final Future<void> Function() onUpdated;

  @override
  State<_SalesLeadDetailSheet> createState() => _SalesLeadDetailSheetState();
}

class _SalesLeadDetailSheetState extends State<_SalesLeadDetailSheet> {
  static const _allowedStages = [
    'NEW',
    'CONTACTED',
    'SITE_VISIT',
    'NEGOTIATION',
    'LOST',
  ];

  LeadDetailItem? _detail;
  String _stage = 'NEW';
  String _activityType = 'NOTE_ADDED';
  DateTime? _followUpDateTime;
  final _noteCtrl = TextEditingController();
  bool _loading = true;
  bool _saving = false;
  String? _error;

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
          _stage = _allowedStages.contains(d.status) ? d.status : 'NEGOTIATION';
          _followUpDateTime = d.nextFollowUpAt != null
              ? DateTime.tryParse(d.nextFollowUpAt!)?.toLocal()
              : null;
        });
      }
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _pickFollowUpDate() async {
    final now = DateTime.now();
    final date = await showDatePicker(
      context: context,
      initialDate: _followUpDateTime ?? now.add(const Duration(days: 1)),
      firstDate: now.subtract(const Duration(days: 1)),
      lastDate: now.add(const Duration(days: 365)),
    );
    if (date == null || !mounted) return;
    final time = await showTimePicker(
      context: context,
      initialTime: TimeOfDay.fromDateTime(_followUpDateTime ?? now),
    );
    if (!mounted) return;
    setState(() {
      _followUpDateTime = DateTime(
        date.year,
        date.month,
        date.day,
        time?.hour ?? 11,
        time?.minute ?? 0,
      );
    });
  }

  Future<void> _saveStageAndFollowUp() async {
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      await widget.api.updateLead(
        leadId: widget.leadId,
        status: _stage,
        nextFollowUpAt: _followUpDateTime?.toUtc().toIso8601String(),
      );
      await _load();
      await widget.onUpdated();
    } on ApiException catch (err) {
      if (mounted) setState(() => _error = err.message);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _logActivity() async {
    if (_noteCtrl.text.trim().isEmpty) return;
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      await widget.api.addLeadActivity(
        leadId: widget.leadId,
        activityType: _activityType,
        note: _noteCtrl.text.trim(),
        followUpAt: _activityType == 'FOLLOW_UP_SCHEDULED'
            ? _followUpDateTime?.toUtc().toIso8601String()
            : null,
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
      initialChildSize: 0.82,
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
            const SizedBox(height: 12),
            AppCard(
              color: AppColors.background,
              padding: const EdgeInsets.all(12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Budget: ${lead.customer.budgetMin != null ? formatINRCompact(lead.customer.budgetMin) : '—'} – ${lead.customer.budgetMax != null ? formatINRCompact(lead.customer.budgetMax) : '—'}',
                    style: const TextStyle(
                      fontSize: 12.5,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    'Preference: ${lead.customer.preferredPropertyType ?? 'Any'} · ${lead.customer.preferredLocation ?? 'Location flexible'}',
                    style: const TextStyle(
                      fontSize: 12,
                      color: AppColors.secondaryText,
                    ),
                  ),
                  if (lead.customer.purchasePurpose != null ||
                      lead.customer.expectedPurchaseTimeline != null) ...[
                    const SizedBox(height: 4),
                    Text(
                      'Purpose: ${lead.customer.purchasePurpose != null ? formatStatusLabel(lead.customer.purchasePurpose!) : '—'} · Timeline: ${lead.customer.expectedPurchaseTimeline ?? '—'}',
                      style: const TextStyle(
                        fontSize: 12,
                        color: AppColors.secondaryText,
                      ),
                    ),
                  ],
                  if ((lead.customer.requirements ?? '').isNotEmpty) ...[
                    const SizedBox(height: 4),
                    Text(
                      lead.customer.requirements!,
                      style: const TextStyle(
                        fontSize: 12,
                        color: AppColors.secondaryText,
                      ),
                    ),
                  ],
                ],
              ),
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: ElevatedButton.icon(
                    onPressed: lead.customer.contactConsent
                        ? () => startVerifiedBusinessCallFlow(
                              context,
                              api: widget.api,
                              customerId: lead.customer.id,
                              customerName: lead.customer.fullName,
                              customerPhone: lead.customer.primaryPhone,
                              leadId: lead.id,
                              propertyUnitId: lead.interestedUnitId,
                              onCallCreated: () {
                                _load();
                                widget.onUpdated();
                              },
                            )
                        : null,
                    icon: const Icon(Icons.phone_in_talk, size: 18),
                    label: Text(
                      lead.customer.contactConsent
                          ? 'Call Customer'
                          : 'No Consent',
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                OutlinedButton.icon(
                  onPressed: () => openSalesCustomerFlow(
                    context,
                    api: widget.api,
                    existing: lead.customer,
                    onCustomerSaved: (_) {
                      _load();
                      widget.onUpdated();
                    },
                  ),
                  icon: const Icon(Icons.edit_outlined, size: 16),
                  label: const Text('Edit Buyer'),
                ),
              ],
            ),
            const SizedBox(height: 14),
            DropdownButtonFormField<String>(
              initialValue: _stage,
              isExpanded: true,
              decoration: const InputDecoration(labelText: 'Update Lead Stage'),
              items: _allowedStages
                  .map(
                    (s) => DropdownMenuItem(
                      value: s,
                      child: Text(formatStatusLabel(s)),
                    ),
                  )
                  .toList(),
              onChanged: (v) {
                if (v != null) setState(() => _stage = v);
              },
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: _pickFollowUpDate,
                    icon: const Icon(Icons.calendar_today_outlined, size: 16),
                    label: Text(
                      _followUpDateTime != null
                          ? formatDateTime(_followUpDateTime!.toIso8601String())
                          : 'Set Follow-Up',
                    ),
                  ),
                ),
                const SizedBox(width: 10),
                ElevatedButton(
                  onPressed: _saving ? null : _saveStageAndFollowUp,
                  child: const Text('Save'),
                ),
              ],
            ),
            const SizedBox(height: 16),
            DropdownButtonFormField<String>(
              initialValue: _activityType,
              isExpanded: true,
              decoration: const InputDecoration(labelText: 'Activity Type'),
              items: const [
                DropdownMenuItem(value: 'NOTE_ADDED', child: Text('Note Added')),
                DropdownMenuItem(
                    value: 'FOLLOW_UP_SCHEDULED',
                    child: Text('Follow-Up Scheduled')),
                DropdownMenuItem(
                    value: 'FOLLOW_UP_COMPLETED',
                    child: Text('Follow-Up Completed')),
              ],
              onChanged: (v) {
                if (v != null) setState(() => _activityType = v);
              },
            ),
            const SizedBox(height: 8),
            TextField(
              controller: _noteCtrl,
              decoration: const InputDecoration(
                labelText: 'Activity Outcome / Notes',
              ),
            ),
            const SizedBox(height: 8),
            ElevatedButton(
              onPressed: _saving ? null : _logActivity,
              child: const Text('Log Follow-Up Activity'),
            ),
            const SizedBox(height: 16),
            const Text(
              'Activity Timeline',
              style: TextStyle(fontSize: 14, fontWeight: FontWeight.w700),
            ),
            const SizedBox(height: 8),
            ...lead.activities.map(
              (act) => Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: AppCard(
                  padding: const EdgeInsets.all(12),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        formatStatusLabel(act.activityType),
                        style: const TextStyle(
                          fontSize: 12.5,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      if (act.note != null) ...[
                        const SizedBox(height: 4),
                        Text(act.note!, style: const TextStyle(fontSize: 12.5)),
                      ],
                      const SizedBox(height: 4),
                      Text(
                        formatDateTime(act.createdAt),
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
