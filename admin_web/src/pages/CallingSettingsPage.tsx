import { useCallback, useEffect, useState, type FormEvent } from 'react'
import {
  CheckCircle2,
  Network,
  Pencil,
  Phone,
  Plus,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  XCircle,
} from 'lucide-react'
import { Link } from 'react-router-dom'

import { Button } from '../components/ui/Button'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { AlertBanner } from '../components/ui/Feedback'
import { Select, Textarea } from '../components/ui/FormControls'
import { Input } from '../components/ui/Input'
import { Modal } from '../components/ui/Modal'
import { Badge, Card, Skeleton } from '../components/ui/Primitives'
import { ApiError, callingApi, employeesApi } from '../lib/api'
import type {
  EmployeePhoneReadinessItem,
  NetworkType,
  NoticeMode,
  OfficeNetworkItem,
  OfficeNetworkListResponse,
  ProviderMode,
  RecordingChannels,
  TelephonyConfigItem,
} from '../types/api'

function ReadinessRow({
  label,
  ok,
}: {
  label: string
  ok: boolean
}) {
  return (
    <div className="flex items-center justify-between gap-2 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2 text-xs">
      <span className="font-medium text-[#0F172A]">{label}</span>
      {ok ? (
        <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
          <CheckCircle2 className="h-3.5 w-3.5" /> Ready
        </span>
      ) : (
        <span className="inline-flex items-center gap-1 font-semibold text-amber-700">
          <XCircle className="h-3.5 w-3.5" /> Action Needed
        </span>
      )}
    </div>
  )
}

export function CallingSettingsPage() {
  const [networksInfo, setNetworksInfo] =
    useState<OfficeNetworkListResponse | null>(null)
  const [config, setConfig] = useState<TelephonyConfigItem | null>(null)

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [successMsg, setSuccessMsg] = useState<string | null>(null)

  // Add Office Network state
  const [netLabel, setNetLabel] = useState('')
  const [netCidr, setNetCidr] = useState('')
  const [netType, setNetType] = useState<NetworkType>('OFFICE_STATIC_IP')
  const [netNotes, setNetNotes] = useState('')
  const [addingNet, setAddingNet] = useState(false)

  // Edit / Delete Office Network
  const [editingNet, setEditingNet] = useState<OfficeNetworkItem | null>(null)
  const [editNetLabel, setEditNetLabel] = useState('')
  const [editNetType, setEditNetType] = useState<NetworkType>('OFFICE_STATIC_IP')
  const [editNetNotes, setEditNetNotes] = useState('')
  const [savingNetEdit, setSavingNetEdit] = useState(false)
  const [deletingNet, setDeletingNet] = useState<OfficeNetworkItem | null>(null)
  const [deletingInProgress, setDeletingInProgress] = useState(false)

  // Provider Config form state
  const [providerName, setProviderName] = useState<ProviderMode>('MOCK')
  const [callingEnabled, setCallingEnabled] = useState(true)
  const [kycVerified, setKycVerified] = useState(false)
  const [callerIdNumber, setCallerIdNumber] = useState('')
  const [exotelSubdomain, setExotelSubdomain] = useState('api.in.exotel.com')
  const [flowAppId, setFlowAppId] = useState('')
  const [recordingChannels, setRecordingChannels] =
    useState<RecordingChannels>('dual')
  const [noticeMode, setNoticeMode] = useState<NoticeMode>('IN_APP_ONLY')
  const [noticeText, setNoticeText] = useState('')
  const [retentionDays, setRetentionDays] = useState('180')
  const [savingCfg, setSavingCfg] = useState(false)
  const [purgingExpired, setPurgingExpired] = useState(false)

  // Employee Phone Update
  const [editingPhoneEmp, setEditingPhoneEmp] =
    useState<EmployeePhoneReadinessItem | null>(null)
  const [phoneInput, setPhoneInput] = useState('')
  const [savingPhone, setSavingPhone] = useState(false)

  const syncFormFromConfig = useCallback((cfg: TelephonyConfigItem) => {
    setProviderName(cfg.provider_name)
    setCallingEnabled(cfg.is_enabled)
    setKycVerified(cfg.kyc_verified)
    setCallerIdNumber(cfg.caller_id_number || '')
    setExotelSubdomain(cfg.exotel_subdomain || 'api.in.exotel.com')
    setFlowAppId(cfg.flow_app_id || '')
    setRecordingChannels(cfg.recording_channels)
    setNoticeMode(cfg.recording_notice_mode)
    setNoticeText(cfg.recording_notice_text)
    setRetentionDays(String(cfg.retention_days))
  }, [])

  const loadAll = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [netsRes, cfgRes] = await Promise.all([
        callingApi.listNetworks(),
        callingApi.getConfig(),
      ])
      setNetworksInfo(netsRes)
      setConfig(cfgRes)
      syncFormFromConfig(cfgRes)
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Unable to load calling settings.',
      )
    } finally {
      setLoading(false)
    }
  }, [syncFormFromConfig])

  useEffect(() => {
    let active = true
    Promise.all([callingApi.listNetworks(), callingApi.getConfig()])
      .then(([netsRes, cfgRes]) => {
        if (!active) return
        setNetworksInfo(netsRes)
        setConfig(cfgRes)
        syncFormFromConfig(cfgRes)
        setError(null)
      })
      .catch((err) => {
        if (!active) return
        setError(
          err instanceof ApiError
            ? err.message
            : 'Unable to load calling settings.',
        )
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [syncFormFromConfig])

  async function handleAddNetwork(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setSuccessMsg(null)
    setAddingNet(true)
    try {
      await callingApi.createNetwork({
        label: netLabel.trim(),
        cidr: netCidr.trim(),
        network_type: netType,
        notes: netNotes.trim() || null,
        is_active: true,
      })
      setNetLabel('')
      setNetCidr('')
      setNetNotes('')
      setSuccessMsg('Authorized office network added cleanly.')
      await loadAll()
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Unable to add office network.',
      )
    } finally {
      setAddingNet(false)
    }
  }

  async function handleToggleNetwork(net: OfficeNetworkItem) {
    setError(null)
    try {
      await callingApi.updateNetwork(net.id, { is_active: !net.is_active })
      await loadAll()
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Unable to toggle network state.',
      )
    }
  }

  function openEditNetwork(net: OfficeNetworkItem) {
    setEditingNet(net)
    setEditNetLabel(net.label)
    setEditNetType(net.network_type)
    setEditNetNotes(net.notes || '')
  }

  async function handleSaveNetworkEdit(e: FormEvent) {
    e.preventDefault()
    if (!editingNet) return
    setSavingNetEdit(true)
    setError(null)
    try {
      await callingApi.updateNetwork(editingNet.id, {
        label: editNetLabel.trim(),
        network_type: editNetType,
        notes: editNetNotes.trim() || null,
      })
      setEditingNet(null)
      setSuccessMsg('Office network updated.')
      await loadAll()
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Unable to save network changes.',
      )
    } finally {
      setSavingNetEdit(false)
    }
  }

  async function handleConfirmDeleteNetwork() {
    if (!deletingNet) return
    setDeletingInProgress(true)
    setError(null)
    try {
      await callingApi.deleteNetwork(deletingNet.id)
      setDeletingNet(null)
      setSuccessMsg('Office network removed.')
      await loadAll()
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Unable to delete office network.',
      )
    } finally {
      setDeletingInProgress(false)
    }
  }

  async function handleSaveConfig(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setSuccessMsg(null)
    setSavingCfg(true)
    try {
      const updated = await callingApi.updateConfig({
        provider_name: providerName,
        is_enabled: callingEnabled,
        kyc_verified: kycVerified,
        caller_id_number: callerIdNumber.trim() || null,
        exotel_subdomain: exotelSubdomain.trim() || 'api.in.exotel.com',
        flow_app_id: flowAppId.trim() || null,
        recording_enabled: true,
        recording_channels: recordingChannels,
        recording_notice_mode: noticeMode,
        recording_notice_text: noticeText.trim(),
        retention_days: Math.max(1, Math.min(3650, Number(retentionDays) || 180)),
      })
      setConfig(updated)
      syncFormFromConfig(updated)
      setSuccessMsg('Telephony and recording compliance settings saved.')
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Unable to save calling configuration.',
      )
    } finally {
      setSavingCfg(false)
    }
  }

  async function handlePurgeExpired() {
    setPurgingExpired(true)
    setError(null)
    setSuccessMsg(null)
    try {
      const res = await callingApi.purgeExpiredRecordings()
      setSuccessMsg(
        `Retention purge complete: removed ${res.purged_count} expired recording(s).`,
      )
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Failed to purge expired recordings.',
      )
    } finally {
      setPurgingExpired(false)
    }
  }

  async function handleSaveEmployeePhone(e: FormEvent) {
    e.preventDefault()
    if (!editingPhoneEmp) return
    setSavingPhone(true)
    setError(null)
    setSuccessMsg(null)
    try {
      await employeesApi.updatePhone(
        editingPhoneEmp.user_id,
        phoneInput.trim() || null,
      )
      setEditingPhoneEmp(null)
      setSuccessMsg('Employee cellular number validated and updated.')
      await loadAll()
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Unable to update employee phone number.',
      )
    } finally {
      setSavingPhone(false)
    }
  }

  if (loading && !config) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    )
  }

  const invalidPhones =
    config?.employee_phone_readiness.filter((e) => !e.valid).length ?? 0

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-[#0F172A]">
            Business Calling Settings &amp; Office Networks
          </h1>
          <p className="text-sm text-[#64748B]">
            Configure server-verified office Wi-Fi networks, authorized SIM recording consent policies, and employee calling numbers.
          </p>
        </div>
        <div className="flex gap-2">
          <Link to="/calls">
            <Button variant="outline">Back to Calls &amp; Recordings</Button>
          </Link>
          <Button
            variant="outline"
            onClick={loadAll}
            leftIcon={<RefreshCw className="h-4 w-4" />}
          >
            Refresh
          </Button>
        </div>
      </div>

      {error && <AlertBanner tone="error">{error}</AlertBanner>}
      {successMsg && <AlertBanner tone="success">{successMsg}</AlertBanner>}

      {/* Verified Office IP Diagnostics */}
      {networksInfo && (
        <Card className="p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <Network className="h-5 w-5 text-[#2563EB]" />
              <div>
                <h2 className="text-base font-semibold text-[#0F172A]">
                  Office Network Connection Status
                </h2>
                <p className="text-xs text-[#64748B]">
                  Current connection address verified directly by the server.
                </p>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={networksInfo.your_network_authorized ? 'success' : 'warning'}>
                {networksInfo.your_network_authorized
                  ? `Authorized (${networksInfo.matched_network_label})`
                  : 'Current IP Not Authorized'}
              </Badge>
              {networksInfo.your_detected_ip && !networksInfo.your_network_authorized && (
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    setNetLabel('Current Office Connection')
                    setNetCidr(networksInfo.your_detected_ip || '')
                    setNetType('OFFICE_STATIC_IP')
                  }}
                >
                  Prefill My IP ({networksInfo.your_detected_ip})
                </Button>
              )}
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-3 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-xs">
            <div>
              <span className="text-[#64748B]">Verified IP Address</span>
              <p className="mt-0.5 font-mono font-semibold text-[#0F172A]">
                {networksInfo.your_detected_ip || 'Unverifiable peer address'}
              </p>
            </div>
            <div>
              <span className="text-[#64748B]">Security Verification</span>
              <p className="mt-0.5 font-medium text-[#0F172A]">
                {networksInfo.forwarded_header_ignored
                  ? 'Direct Server Verification Active'
                  : 'Trusted Network Check Active'}
              </p>
            </div>
            <div>
              <span className="text-[#64748B]">Verification Boundary</span>
              <p className="mt-0.5 text-[#0F172A]">
                Controls call initiation only
              </p>
            </div>
          </div>

          <AlertBanner tone="info" title="Office Network Calling Boundary">
            Office Wi-Fi or IP verification is enforced when starting a business call. An ongoing cellular call continues uninterrupted if office Wi-Fi later disconnects, while CRM workflows work normally on mobile data.
          </AlertBanner>
        </Card>
      )}

      {/* Authorized Office Networks Management */}
      <div className="grid gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-5 p-5 space-y-4">
          <h2 className="text-base font-semibold text-[#0F172A]">
            Add Authorized Office Network
          </h2>
          <form onSubmit={handleAddNetwork} className="space-y-3.5">
            <Input
              id="net-label"
              label="Office / Gateway Label"
              placeholder="e.g. Baner HQ Static Fiber"
              value={netLabel}
              onChange={(e) => setNetLabel(e.target.value)}
              required
            />
            <Input
              id="net-cidr"
              label="Office Public IP or Network Range"
              placeholder="203.0.113.10 or 203.0.113.0/24"
              hint="Single IPs match your office gateway directly; broad open wildcards are blocked."
              value={netCidr}
              onChange={(e) => setNetCidr(e.target.value)}
              required
            />
            <Select
              id="net-type"
              label="Network Type"
              value={netType}
              onChange={(e) => setNetType(e.target.value as NetworkType)}
            >
              <option value="OFFICE_STATIC_IP">Office Static IP</option>
              <option value="OFFICE_CIDR">Office Subnet CIDR</option>
              <option value="CORPORATE_VPN">Corporate VPN Egress</option>
            </Select>
            <Textarea
              id="net-notes"
              label="Notes (optional)"
              placeholder="Branch router / ISP dynamic IP cadence details..."
              value={netNotes}
              onChange={(e) => setNetNotes(e.target.value)}
              rows={2}
            />
            <Button
              type="submit"
              isLoading={addingNet}
              leftIcon={<Plus className="h-4 w-4" />}
              className="w-full"
            >
              Add Office Network
            </Button>
          </form>
        </Card>

        <Card className="lg:col-span-7 p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-[#0F172A]">
              Configured Office Networks ({networksInfo?.items.length ?? 0})
            </h2>
          </div>
          {!networksInfo || networksInfo.items.length === 0 ? (
            <AlertBanner tone="warning">
              No authorized office networks configured yet. All salesperson business call initiations are currently blocked until at least one active IP/CIDR is added.
            </AlertBanner>
          ) : (
            <div className="divide-y divide-[#E2E8F0] rounded-lg border border-[#E2E8F0]">
              {networksInfo.items.map((net) => (
                <div
                  key={net.id}
                  className="flex flex-wrap items-center justify-between gap-3 p-3.5"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-sm text-[#0F172A]">
                        {net.label}
                      </span>
                      <Badge tone={net.is_active ? 'success' : 'neutral'}>
                        {net.is_active ? 'Active' : 'Disabled'}
                      </Badge>
                      <Badge tone="primary">
                        {net.network_type.replaceAll('_', ' ')}
                      </Badge>
                    </div>
                    <p className="font-mono text-xs text-[#64748B]">{net.cidr}</p>
                    {net.notes && (
                      <p className="text-xs text-[#64748B]">{net.notes}</p>
                    )}
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => openEditNetwork(net)}
                      leftIcon={<Pencil className="h-3.5 w-3.5" />}
                    >
                      Edit
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => handleToggleNetwork(net)}
                    >
                      {net.is_active ? 'Disable' : 'Enable'}
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      className="text-[#EF4444] hover:bg-red-50"
                      onClick={() => setDeletingNet(net)}
                      aria-label={`Delete ${net.label}`}
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      {/* Telephony Provider, Recording Notice & Retention Policy */}
      {config && (
        <div className="grid gap-6 lg:grid-cols-12">
          <Card className="lg:col-span-5 p-5 space-y-4">
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-5 w-5 text-[#2563EB]" />
              <h2 className="text-base font-semibold text-[#0F172A]">
                {config.provider_name === 'AUTHORIZED_DEVICE_SIM'
                  ? 'Business SIM Calling Readiness'
                  : config.provider_name === 'MOCK'
                    ? 'Test Simulation Mode'
                    : 'Cloud Telephony Readiness'}
              </h2>
            </div>
            {config.provider_name === 'AUTHORIZED_DEVICE_SIM' ? (
              <div className="space-y-2.5 text-xs text-[#475569]">
                <AlertBanner tone="success" title="Business SIM Calling Active">
                  Salespersons place normal cellular calls directly from provisioned Android phones while on an authorized office Wi-Fi network, with pre-call recording disclosure and automatic submission.
                </AlertBanner>
                <ReadinessRow
                  label="Office Wi-Fi Authorization"
                  ok={Boolean(networksInfo?.items.some((n) => n.is_active))}
                />
                <ReadinessRow
                  label="Mandatory Recording & Consent Disclosure"
                  ok={config.recording_enabled}
                />
                <p className="text-[11px] text-[#64748B]">
                  Employee device setup and permissions can be inspected on each provisioned Android phone under Admin Calling Settings.
                </p>
              </div>
            ) : config.provider_name === 'MOCK' ? (
              <div className="space-y-2.5 text-xs text-[#475569]">
                <AlertBanner tone="warning" title="Test Simulation Mode Active">
                  Calls run in safe simulation mode for verification without placing real cellular calls.
                </AlertBanner>
                <ReadinessRow
                  label="Office Network Policy Ready"
                  ok={Boolean(networksInfo?.items.some((n) => n.is_active))}
                />
                <ReadinessRow
                  label="In-App Disclosure Configured"
                  ok={config.recording_notice_text.trim().length > 0}
                />
              </div>
            ) : (
              <>
                <p className="text-xs text-[#64748B]">
                  API keys and tokens live strictly in server environment variables and are never sent to browser or mobile clients.
                </p>
                <div className="space-y-2">
                  <ReadinessRow
                    label="Server Telephony Credentials"
                    ok={config.exotel_credentials_configured}
                  />
                  <ReadinessRow
                    label="Verified Caller ID"
                    ok={config.exotel_caller_id_configured}
                  />
                  <ReadinessRow
                    label="Webhook Security Auth"
                    ok={config.webhook_security_configured}
                  />
                  <ReadinessRow
                    label="Indian Entity KYC Verified"
                    ok={config.kyc_verified}
                  />
                </div>
              </>
            )}

            <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-xs text-[#64748B] space-y-1.5">
              <p className="font-semibold text-[#0F172A]">
                Telecom &amp; Consent Safeguards
              </p>
              {config.provider_notice_limitations.map((item, idx) => (
                <p key={idx}>• {item}</p>
              ))}
            </div>
          </Card>

          <Card className="lg:col-span-7 p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-semibold text-[#0F172A]">
                Provider Mode, Recording Notice &amp; Retention
              </h2>
              <Button
                size="sm"
                variant="outline"
                onClick={handlePurgeExpired}
                isLoading={purgingExpired}
              >
                Purge Expired Recordings
              </Button>
            </div>

            <form onSubmit={handleSaveConfig} className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <Select
                  id="cfg-provider"
                  label="Calling Method"
                  value={providerName}
                  onChange={(e) => setProviderName(e.target.value as ProviderMode)}
                >
                  <option value="MOCK">Test Simulation (Verification Only)</option>
                  <option value="AUTHORIZED_DEVICE_SIM">
                    Business SIM Calling (Provisioned Android)
                  </option>
                  <option value="EXOTEL">Cloud Bridge Telephony (Optional)</option>
                </Select>

                <Select
                  id="cfg-channels"
                  label="Recording Channels"
                  value={recordingChannels}
                  onChange={(e) =>
                    setRecordingChannels(e.target.value as RecordingChannels)
                  }
                >
                  <option value="dual">Dual Channel (Stereo · Sales vs Customer)</option>
                  <option value="single">Single Channel (Standard Mono)</option>
                </Select>

                <Select
                  id="cfg-notice-mode"
                  label="Recording Notice Mode"
                  value={noticeMode}
                  onChange={(e) => setNoticeMode(e.target.value as NoticeMode)}
                >
                  <option value="IN_APP_ONLY">
                    In-App Disclosure Only
                  </option>
                  <option value="DEVICE_IN_CALL_DISCLOSURE">
                    Device In-Call Disclosure (Business SIM)
                  </option>
                  {providerName === 'EXOTEL' && (
                    <>
                      <option value="EXOTEL_FLOW_GREETING">
                        Cloud Telephony Greeting Prompt
                      </option>
                      <option value="EXOTEL_WAIT_URL">
                        Cloud Telephony Wait Audio Prompt
                      </option>
                    </>
                  )}
                </Select>

                {providerName === 'EXOTEL' && (
                  <>
                    <Select
                      id="cfg-subdomain"
                      label="Cloud Telephony Region"
                      value={exotelSubdomain}
                      onChange={(e) => setExotelSubdomain(e.target.value)}
                    >
                      <option value="api.in.exotel.com">Mumbai Cluster</option>
                      <option value="api.exotel.com">Singapore Cluster</option>
                    </Select>

                    <Input
                      id="cfg-caller-id"
                      label="Business Caller ID Number"
                      placeholder="+9180XXXXXXXX"
                      value={callerIdNumber}
                      onChange={(e) => setCallerIdNumber(e.target.value)}
                    />

                    <Input
                      id="cfg-flow-app"
                      label="Greeting Flow ID (Optional)"
                      placeholder="e.g. 849201"
                      value={flowAppId}
                      onChange={(e) => setFlowAppId(e.target.value)}
                    />
                  </>
                )}
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <Input
                  id="cfg-retention"
                  label="Recording Retention (Days)"
                  type="number"
                  min={1}
                  max={3650}
                  value={retentionDays}
                  onChange={(e) => setRetentionDays(e.target.value)}
                  required
                />
                <div className="flex flex-col justify-center gap-2 rounded-lg border border-[#E2E8F0] px-3.5 py-2.5 text-xs">
                  <label className="flex items-center gap-2 font-medium text-[#0F172A] cursor-pointer">
                    <input
                      type="checkbox"
                      checked={callingEnabled}
                      onChange={(e) => setCallingEnabled(e.target.checked)}
                    />
                    Enable Business Calling for Company
                  </label>
                  <label className="flex items-center gap-2 font-medium text-[#0F172A]">
                    <input
                      type="checkbox"
                      checked
                      disabled
                      readOnly
                    />
                    Mandatory Business Call Recording (Always On)
                  </label>
                  {providerName === 'EXOTEL' && (
                    <label className="flex items-center gap-2 font-medium text-[#0F172A] cursor-pointer">
                      <input
                        type="checkbox"
                        checked={kycVerified}
                        onChange={(e) => setKycVerified(e.target.checked)}
                      />
                      Confirm Business KYC Approved
                    </label>
                  )}
                </div>
              </div>

              <Textarea
                id="cfg-notice-text"
                label="In-App Pre-Call Recording Notice Text"
                value={noticeText}
                onChange={(e) => setNoticeText(e.target.value)}
                rows={2}
                required
              />

              <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" />
                <span>
                  Participants must be informed before or at call start when business recording is active. Recording safeguards and consent notices remain enforced for every business conversation.
                </span>
              </div>

              <Button type="submit" isLoading={savingCfg}>
                Save Calling Settings
              </Button>
            </form>
          </Card>
        </div>
      )}

      {/* Employee Cellular Number Validation Table */}
      {config && (
        <Card className="p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-[#0F172A]">
                Employee Cellular Number Validation
              </h2>
              <p className="text-xs text-[#64748B]">
                Active mobile numbers registered for authorized salespersons placing business calls.
              </p>
            </div>
            <Badge tone={invalidPhones === 0 ? 'success' : 'warning'}>
              {invalidPhones === 0
                ? 'All Active Employees Ready'
                : `${invalidPhones} Employee Number(s) Missing / Invalid`}
            </Badge>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[#E2E8F0] text-[#64748B]">
                  <th className="py-2 pr-4 font-semibold">Employee</th>
                  <th className="py-2 pr-4 font-semibold">Role</th>
                  <th className="py-2 pr-4 font-semibold">Registered Mobile</th>
                  <th className="py-2 pr-4 font-semibold">Dialing Readiness</th>
                  <th className="py-2 text-right font-semibold">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0]">
                {config.employee_phone_readiness.map((emp) => (
                  <tr key={emp.user_id} className="hover:bg-[#F8FAFC]">
                    <td className="py-2.5 pr-4">
                      <div className="font-medium text-[#0F172A]">{emp.full_name}</div>
                      <div className="text-[#64748B]">{emp.email}</div>
                    </td>
                    <td className="py-2.5 pr-4">
                      <Badge tone={emp.role === 'ADMIN' ? 'navy' : 'primary'}>
                        {emp.role}
                      </Badge>
                    </td>
                    <td className="py-2.5 pr-4 font-mono text-[#0F172A]">
                      {emp.phone || 'Not set'}
                    </td>
                    <td className="py-2.5 pr-4">
                      {emp.valid ? (
                        <Badge tone="success">PSTN Ready</Badge>
                      ) : (
                        <span className="text-red-700 font-medium">
                          {emp.reason || 'Invalid number'}
                        </span>
                      )}
                    </td>
                    <td className="py-2.5 text-right">
                      <Button
                        size="sm"
                        variant="outline"
                        leftIcon={<Phone className="h-3.5 w-3.5" />}
                        onClick={() => {
                          setEditingPhoneEmp(emp)
                          setPhoneInput(emp.phone || '')
                        }}
                      >
                        Edit Mobile
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* Edit Office Network Modal */}
      <Modal
        open={editingNet !== null}
        onClose={() => setEditingNet(null)}
        title={`Edit Network · ${editingNet?.cidr || ''}`}
      >
        <form onSubmit={handleSaveNetworkEdit} className="space-y-4">
          <Input
            id="edit-net-label"
            label="Label"
            value={editNetLabel}
            onChange={(e) => setEditNetLabel(e.target.value)}
            required
          />
          <Select
            id="edit-net-type"
            label="Network Type"
            value={editNetType}
            onChange={(e) => setEditNetType(e.target.value as NetworkType)}
          >
            <option value="OFFICE_STATIC_IP">Office Static IP</option>
            <option value="OFFICE_CIDR">Office Subnet CIDR</option>
            <option value="CORPORATE_VPN">Corporate VPN Egress</option>
          </Select>
          <Textarea
            id="edit-net-notes"
            label="Notes"
            value={editNetNotes}
            onChange={(e) => setEditNetNotes(e.target.value)}
            rows={2}
          />
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setEditingNet(null)}
            >
              Cancel
            </Button>
            <Button type="submit" isLoading={savingNetEdit}>
              Save Changes
            </Button>
          </div>
        </form>
      </Modal>

      {/* Delete Office Network Confirm */}
      <ConfirmDialog
        open={deletingNet !== null}
        onClose={() => setDeletingNet(null)}
        onConfirm={handleConfirmDeleteNetwork}
        title={`Delete Office Network "${deletingNet?.label || ''}"?`}
        description="Calls already recorded keep their historical IP logs, but future call initiation from this CIDR will be blocked."
        confirmLabel="Delete Network"
        tone="danger"
        isLoading={deletingInProgress}
      />

      {/* Edit Employee Mobile Modal */}
      <Modal
        open={editingPhoneEmp !== null}
        onClose={() => setEditingPhoneEmp(null)}
        title={`Update Mobile · ${editingPhoneEmp?.full_name || ''}`}
        description="Enter an Indian 10-digit mobile number or full E.164 format (+9198XXXXXXXX)."
      >
        <form onSubmit={handleSaveEmployeePhone} className="space-y-4">
          <Input
            id="emp-phone-input"
            label="Employee Cellular Phone Number"
            placeholder="+919820012345 or 9820012345"
            value={phoneInput}
            onChange={(e) => setPhoneInput(e.target.value)}
          />
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setEditingPhoneEmp(null)}
            >
              Cancel
            </Button>
            <Button type="submit" isLoading={savingPhone}>
              Validate &amp; Save
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
