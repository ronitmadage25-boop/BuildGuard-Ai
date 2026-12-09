"""Modular telephony provider interface, Exotel adapter, and honest mock provider."""

from __future__ import annotations

import hashlib
import hmac
import io
import ipaddress
import struct
import uuid
import wave
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.core.config import Settings
from app.core.storage import validate_and_sniff_audio
from app.modules.calling.network import parse_trusted_networks


class TelephonyProviderError(Exception):
    """Structured non-secret telephony integration error."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 502,
        retryable: bool = False,
        provider_code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.retryable = retryable
        self.provider_code = provider_code


class WebhookAuthError(Exception):
    """Raised when an incoming provider callback fails authentication or allowlist checks."""

    def __init__(self, message: str, *, status_code: int = 401) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True, slots=True)
class ProviderInitiateRequest:
    internal_call_id: uuid.UUID
    from_number: str
    to_number: str
    caller_id: str | None
    record: bool
    recording_channels: str
    status_callback_url: str | None
    wait_url: str | None
    flow_url: str | None


@dataclass(frozen=True, slots=True)
class ProviderInitiateResult:
    provider_name: str
    is_simulated: bool
    provider_call_sid: str
    normalized_status: str
    raw_status: str
    caller_id_used: str | None
    raw_payload: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ProviderCallStatusResult:
    provider_name: str
    provider_call_sid: str
    normalized_status: str
    raw_status: str
    duration_seconds: int | None
    conversation_duration_seconds: int | None
    recording_url: str | None
    raw_payload: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ProviderWebhookEvent:
    provider_name: str
    provider_call_sid: str | None
    custom_call_id: uuid.UUID | None
    event_key: str
    event_type: str
    normalized_status: str
    raw_status: str
    duration_seconds: int | None
    conversation_duration_seconds: int | None
    recording_url: str | None
    sanitized_payload: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ProviderRecordingDownload:
    content: bytes
    mime_type: str
    extension: str
    size_bytes: int
    sha256_checksum: str
    redacted_source_url: str | None


EXOTEL_STATUS_MAP: dict[str, str] = {
    "initiated": "INITIATED",
    "queued": "QUEUED",
    "ringing": "RINGING",
    "in-progress": "IN_PROGRESS",
    "answered": "IN_PROGRESS",
    "completed": "COMPLETED",
    "busy": "BUSY",
    "no-answer": "NO_ANSWER",
    "no_answer": "NO_ANSWER",
    "failed": "FAILED",
    "canceled": "CANCELED",
    "cancelled": "CANCELED",
}

ALLOWED_EXOTEL_SUBDOMAINS = {"api.in.exotel.com", "api.exotel.com"}


def normalize_provider_status(raw_status: str | None) -> str:
    cleaned = (raw_status or "").strip().lower()
    return EXOTEL_STATUS_MAP.get(cleaned, "INITIATED")


def redact_url(raw_url: str | None) -> str | None:
    """Strip query strings and credentials from recording/callback URLs before logging."""
    if not raw_url:
        return None
    parts = urlsplit(raw_url.strip())
    if not parts.scheme or not parts.netloc:
        return None
    host = parts.hostname or ""
    if parts.port:
        host = f"{host}:{parts.port}"
    return f"{parts.scheme}://{host}{parts.path}"


def _safe_int(val: Any) -> int | None:
    if val is None or val == "":
        return None
    try:
        parsed = int(float(str(val).strip()))
        return max(parsed, 0)
    except (ValueError, TypeError):
        return None


def _sanitize_dict_for_storage(payload: dict[str, Any]) -> dict[str, Any]:
    """Strip sensitive query signatures or auth keys from stored webhook payloads."""
    sanitized: dict[str, Any] = {}
    for key, value in payload.items():
        lower_k = key.lower()
        if any(secret_term in lower_k for secret_term in ("token", "secret", "password", "auth")):
            sanitized[key] = "[REDACTED]"
        elif "url" in lower_k and isinstance(value, str):
            sanitized[key] = redact_url(value)
        elif isinstance(value, dict):
            sanitized[key] = _sanitize_dict_for_storage(value)
        else:
            sanitized[key] = value
    return sanitized


def build_silent_wav_bytes(*, duration_ms: int = 250, sample_rate: int = 8000) -> bytes:
    """Generate a tiny valid PCM WAV sample exclusively for dev/test mock recordings."""
    buf = io.BytesIO()
    num_frames = int(sample_rate * (duration_ms / 1000.0))
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(struct.pack("<" + "h" * (num_frames * 2), *([0] * (num_frames * 2))))
    return buf.getvalue()


class TelephonyProvider(ABC):
    """Abstract telephony provider interface."""

    provider_name: str
    is_simulated: bool

    @abstractmethod
    def initiate_call(self, req: ProviderInitiateRequest) -> ProviderInitiateResult:
        """Request outbound two-leg bridged call."""

    @abstractmethod
    def get_call_status(self, provider_call_sid: str) -> ProviderCallStatusResult:
        """Retrieve current call status and recording reference."""

    @abstractmethod
    def download_recording(
        self, recording_url: str, *, max_size_bytes: int
    ) -> ProviderRecordingDownload:
        """Download and validate call recording bytes from provider."""

    @abstractmethod
    def verify_and_parse_webhook(
        self,
        *,
        raw_body: bytes,
        payload: dict[str, Any],
        headers: dict[str, str],
        query_params: dict[str, str],
        verified_peer_ip: str | None,
    ) -> ProviderWebhookEvent:
        """Verify provider webhook authenticity and normalize payload."""


class ExotelTelephonyProvider(TelephonyProvider):
    """Exotel Voice v1 Connect Two Numbers adapter."""

    provider_name = "EXOTEL"
    is_simulated = False

    def __init__(
        self,
        settings: Settings,
        *,
        subdomain_override: str | None = None,
        http_client: httpx.Client | None = None,
        allow_insecure_test_hosts: bool = False,
    ) -> None:
        self._settings = settings
        self._http_client = http_client
        self._allow_insecure_test_hosts = allow_insecure_test_hosts
        sub = (subdomain_override or settings.exotel_subdomain or "api.in.exotel.com").strip().lower()
        if sub not in ALLOWED_EXOTEL_SUBDOMAINS:
            raise TelephonyProviderError(
                f"Unsupported Exotel cluster subdomain '{sub}'. Use api.in.exotel.com or api.exotel.com.",
                status_code=422,
            )
        self._subdomain = sub

    def _require_credentials(self) -> tuple[str, str, str]:
        sid = self._settings.exotel_account_sid.strip()
        key = self._settings.exotel_api_key.strip()
        token = self._settings.exotel_api_token.strip()
        if not sid or not key or not token:
            raise TelephonyProviderError(
                "Exotel API credentials are not configured in backend environment variables.",
                status_code=503,
                retryable=False,
                provider_code="EXOTEL_NOT_CONFIGURED",
            )
        return sid, key, token

    def _client_ctx(self) -> httpx.Client:
        if self._http_client is not None:
            return self._http_client
        return httpx.Client(timeout=self._settings.exotel_request_timeout_seconds)

    def initiate_call(self, req: ProviderInitiateRequest) -> ProviderInitiateResult:
        sid, api_key, api_token = self._require_credentials()
        if not req.caller_id:
            raise TelephonyProviderError(
                "No Exotel virtual number (ExoPhone CallerId) is configured for outbound bridging.",
                status_code=503,
                retryable=False,
                provider_code="EXOTEL_CALLER_ID_MISSING",
            )

        url = f"https://{self._subdomain}/v1/Accounts/{sid}/Calls/connect.json"
        form_data: dict[str, str] = {
            "From": req.from_number,
            "To": req.to_number,
            "CallerId": req.caller_id,
            "CallType": "trans",
            "Record": "true" if req.record else "false",
            "RecordingChannels": req.recording_channels,
            "CustomField": str(req.internal_call_id),
        }
        if req.flow_url:
            form_data["Url"] = req.flow_url
        if req.wait_url:
            form_data["WaitUrl"] = req.wait_url
        if req.status_callback_url:
            form_data["StatusCallback"] = req.status_callback_url
            form_data["StatusCallbackContentType"] = "application/json"
            form_data["StatusCallbackEvents[0]"] = "terminal"
            form_data["StatusCallbackEvents[1]"] = "answered"

        close_after = self._http_client is None
        client = self._client_ctx()
        try:
            response = client.post(url, data=form_data, auth=(api_key, api_token))
        except httpx.TimeoutException as exc:
            raise TelephonyProviderError(
                "Exotel API request timed out while initiating the call.",
                status_code=504,
                retryable=True,
                provider_code="EXOTEL_TIMEOUT",
            ) from exc
        except httpx.RequestError as exc:
            raise TelephonyProviderError(
                "Network error communicating with Exotel API.",
                status_code=502,
                retryable=True,
                provider_code="EXOTEL_NETWORK_ERROR",
            ) from exc
        finally:
            if close_after:
                client.close()

        payload = self._decode_exotel_json(response)
        if response.status_code >= 400 or payload.get("RestException"):
            err_msg = self._extract_exotel_error(response.status_code, payload)
            raise TelephonyProviderError(
                err_msg,
                status_code=502 if response.status_code >= 500 else 400,
                retryable=response.status_code >= 500 or response.status_code == 429,
                provider_code=f"EXOTEL_HTTP_{response.status_code}",
            )

        call_obj = payload.get("Call") if isinstance(payload.get("Call"), dict) else payload
        call_sid = str(call_obj.get("Sid") or call_obj.get("CallSid") or "").strip()
        if not call_sid:
            raise TelephonyProviderError(
                "Exotel API returned success without a Call Sid.",
                status_code=502,
                retryable=False,
            )

        raw_status = str(call_obj.get("Status") or "queued").strip()
        return ProviderInitiateResult(
            provider_name=self.provider_name,
            is_simulated=False,
            provider_call_sid=call_sid,
            normalized_status=normalize_provider_status(raw_status),
            raw_status=raw_status,
            caller_id_used=req.caller_id,
            raw_payload=_sanitize_dict_for_storage(call_obj),
        )

    def get_call_status(self, provider_call_sid: str) -> ProviderCallStatusResult:
        sid, api_key, api_token = self._require_credentials()
        url = f"https://{self._subdomain}/v1/Accounts/{sid}/Calls/{provider_call_sid}.json"
        close_after = self._http_client is None
        client = self._client_ctx()
        try:
            response = client.get(url, auth=(api_key, api_token))
        except httpx.TimeoutException as exc:
            raise TelephonyProviderError(
                "Exotel call status check timed out.",
                status_code=504,
                retryable=True,
            ) from exc
        except httpx.RequestError as exc:
            raise TelephonyProviderError(
                "Network error polling Exotel call status.",
                status_code=502,
                retryable=True,
            ) from exc
        finally:
            if close_after:
                client.close()

        payload = self._decode_exotel_json(response)
        if response.status_code >= 400 or payload.get("RestException"):
            raise TelephonyProviderError(
                self._extract_exotel_error(response.status_code, payload),
                status_code=502 if response.status_code >= 500 else 400,
                retryable=response.status_code >= 500,
            )

        call_obj = payload.get("Call") if isinstance(payload.get("Call"), dict) else payload
        raw_status = str(call_obj.get("Status") or "queued")
        rec_url = call_obj.get("PreSignedRecordingUrl") or call_obj.get("RecordingUrl")
        return ProviderCallStatusResult(
            provider_name=self.provider_name,
            provider_call_sid=provider_call_sid,
            normalized_status=normalize_provider_status(raw_status),
            raw_status=raw_status,
            duration_seconds=_safe_int(call_obj.get("Duration")),
            conversation_duration_seconds=_safe_int(
                call_obj.get("ConversationDuration") or call_obj.get("DialCallDuration")
            ),
            recording_url=str(rec_url).strip() if rec_url else None,
            raw_payload=_sanitize_dict_for_storage(call_obj),
        )

    def _validate_recording_host(self, url_str: str) -> tuple[bool, bool]:
        """Validate recording download URL against SSRF rules. Return (is_exotel_host, is_presigned)."""
        parts = urlsplit(url_str)
        host = (parts.hostname or "").lower()
        scheme = parts.scheme.lower()

        if not self._allow_insecure_test_hosts:
            if scheme != "https" or not host:
                raise TelephonyProviderError(
                    "Recording download URL must use HTTPS.",
                    status_code=400,
                )
            try:
                ip_obj = ipaddress.ip_address(host)
                if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local:
                    raise TelephonyProviderError(
                        "Recording download target cannot point to a private/loopback IP.",
                        status_code=400,
                    )
            except ValueError:
                pass
            allowed = (
                host.endswith(".exotel.com")
                or host.endswith(".exotel.in")
                or host.endswith(".amazonaws.com")
            )
            if not allowed:
                raise TelephonyProviderError(
                    f"Recording host '{host}' is not an approved Exotel/S3 storage domain.",
                    status_code=400,
                )

        is_exotel = host.endswith(".exotel.com") or host.endswith(".exotel.in")
        query_lower = parts.query.lower()
        is_presigned = (
            "x-amz-signature=" in query_lower or "signature=" in query_lower
        )
        return is_exotel, is_presigned

    def download_recording(
        self, recording_url: str, *, max_size_bytes: int
    ) -> ProviderRecordingDownload:
        is_exotel, is_presigned = self._validate_recording_host(recording_url)
        auth: tuple[str, str] | None = None
        if is_exotel and not is_presigned:
            _, api_key, api_token = self._require_credentials()
            auth = (api_key, api_token)

        close_after = self._http_client is None
        client = self._client_ctx()
        try:
            response = client.get(recording_url, auth=auth, follow_redirects=True)
        except httpx.TimeoutException as exc:
            raise TelephonyProviderError(
                "Timed out downloading recording from Exotel.",
                status_code=504,
                retryable=True,
            ) from exc
        except httpx.RequestError as exc:
            raise TelephonyProviderError(
                "Network error downloading recording from Exotel.",
                status_code=502,
                retryable=True,
            ) from exc
        finally:
            if close_after:
                client.close()

        if response.status_code >= 400:
            raise TelephonyProviderError(
                f"Exotel recording fetch failed with HTTP {response.status_code}.",
                status_code=502,
                retryable=response.status_code >= 500 or response.status_code == 429,
            )

        mime_type, ext, size_bytes, checksum = validate_and_sniff_audio(
            content=response.content,
            declared_mime=response.headers.get("content-type"),
            max_size_bytes=max_size_bytes,
        )
        return ProviderRecordingDownload(
            content=response.content,
            mime_type=mime_type,
            extension=ext,
            size_bytes=size_bytes,
            sha256_checksum=checksum,
            redacted_source_url=redact_url(recording_url),
        )

    def verify_and_parse_webhook(
        self,
        *,
        raw_body: bytes,
        payload: dict[str, Any],
        headers: dict[str, str],
        query_params: dict[str, str],
        verified_peer_ip: str | None,
    ) -> ProviderWebhookEvent:
        lower_headers = {k.lower(): v for k, v in headers.items()}
        hmac_secret = self._settings.exotel_webhook_hmac_secret.strip()
        shared_token = self._settings.exotel_webhook_token.strip()
        allowed_cidrs = self._settings.exotel_webhook_allowed_cidrs

        has_any_check = bool(hmac_secret or shared_token or allowed_cidrs)
        if not has_any_check:
            raise WebhookAuthError(
                "Exotel webhook authentication is not configured on this server.",
                status_code=403,
            )

        if allowed_cidrs:
            if not verified_peer_ip:
                raise WebhookAuthError("Unverifiable webhook peer IP.", status_code=403)
            try:
                peer_obj = ipaddress.ip_address(verified_peer_ip)
            except ValueError as exc:
                raise WebhookAuthError("Malformed webhook peer IP.", status_code=403) from exc
            parsed_nets = parse_trusted_networks(allowed_cidrs)
            if not any(peer_obj in net for net in parsed_nets):
                raise WebhookAuthError(
                    "Webhook request origin is not in Exotel allowlisted CIDRs.",
                    status_code=403,
                )

        if shared_token:
            provided_token = (
                query_params.get("token")
                or lower_headers.get("x-webhook-token")
                or ""
            ).strip()
            if not provided_token or not hmac.compare_digest(provided_token, shared_token):
                raise WebhookAuthError("Invalid webhook verification token.", status_code=401)

        if hmac_secret:
            sig_header = (
                lower_headers.get("x-exotel-signature")
                or lower_headers.get("x-cqa-signature")
                or lower_headers.get("x-signature")
                or ""
            ).strip()
            if not sig_header:
                raise WebhookAuthError("Missing Exotel webhook HMAC signature.", status_code=401)
            expected_hex = hmac.new(
                hmac_secret.encode("utf-8"), raw_body, hashlib.sha256
            ).hexdigest()
            provided_hex = sig_header[7:] if sig_header.startswith("sha256=") else sig_header
            if not hmac.compare_digest(provided_hex.lower(), expected_hex.lower()):
                raise WebhookAuthError("Invalid Exotel webhook HMAC signature.", status_code=401)

        call_sid = str(payload.get("CallSid") or payload.get("Sid") or "").strip() or None
        raw_custom = str(payload.get("CustomField") or "").strip()
        custom_call_id: uuid.UUID | None = None
        if raw_custom:
            try:
                custom_call_id = uuid.UUID(raw_custom)
            except ValueError:
                custom_call_id = None

        raw_status = str(payload.get("Status") or "queued").strip()
        event_type = str(payload.get("EventType") or raw_status or "status").strip().lower()
        normalized_status = normalize_provider_status(raw_status)
        rec_url = payload.get("PreSignedRecordingUrl") or payload.get("RecordingUrl")
        rec_str = str(rec_url).strip() if rec_url else None

        digest_basis = "|".join(
            [
                call_sid or str(custom_call_id or ""),
                event_type,
                raw_status.lower(),
                str(payload.get("StartTime") or ""),
                str(payload.get("EndTime") or ""),
                redact_url(rec_str) or "",
            ]
        )
        event_key = hashlib.sha256(digest_basis.encode("utf-8")).hexdigest()[:40]

        return ProviderWebhookEvent(
            provider_name=self.provider_name,
            provider_call_sid=call_sid,
            custom_call_id=custom_call_id,
            event_key=event_key,
            event_type=event_type,
            normalized_status=normalized_status,
            raw_status=raw_status,
            duration_seconds=_safe_int(payload.get("Duration")),
            conversation_duration_seconds=_safe_int(
                payload.get("ConversationDuration") or payload.get("DialCallDuration")
            ),
            recording_url=rec_str,
            sanitized_payload=_sanitize_dict_for_storage(payload),
        )

    @staticmethod
    def _decode_exotel_json(response: httpx.Response) -> dict[str, Any]:
        try:
            data = response.json()
            return data if isinstance(data, dict) else {"raw": data}
        except ValueError:
            return {"raw_text": response.text[:300]}

    @staticmethod
    def _extract_exotel_error(status_code: int, payload: dict[str, Any]) -> str:
        rest_exc = payload.get("RestException")
        if isinstance(rest_exc, dict) and rest_exc.get("Message"):
            return f"Exotel API error ({status_code}): {rest_exc['Message']}"
        if payload.get("message"):
            return f"Exotel API error ({status_code}): {payload['message']}"
        return f"Exotel API rejected request with HTTP {status_code}."


class MockTelephonyProvider(TelephonyProvider):
    """Explicitly labeled development simulator when live Exotel credentials are absent."""

    provider_name = "MOCK"
    is_simulated = True

    def initiate_call(self, req: ProviderInitiateRequest) -> ProviderInitiateResult:
        mock_sid = f"mock_{uuid.uuid4().hex[:20]}"
        return ProviderInitiateResult(
            provider_name=self.provider_name,
            is_simulated=True,
            provider_call_sid=mock_sid,
            normalized_status="INITIATED",
            raw_status="SIMULATED_MOCK_INITIATED",
            caller_id_used=req.caller_id or "+910000000000",
            raw_payload={
                "simulated": True,
                "notice": "Simulated development call (mock provider) — no PSTN call was placed.",
                "internal_call_id": str(req.internal_call_id),
            },
        )

    def get_call_status(self, provider_call_sid: str) -> ProviderCallStatusResult:
        return ProviderCallStatusResult(
            provider_name=self.provider_name,
            provider_call_sid=provider_call_sid,
            normalized_status="COMPLETED",
            raw_status="SIMULATED_MOCK_COMPLETED",
            duration_seconds=12,
            conversation_duration_seconds=8,
            recording_url=f"mock://recording/{provider_call_sid}",
            raw_payload={
                "simulated": True,
                "notice": "Simulated mock call synchronization.",
            },
        )

    def download_recording(
        self, recording_url: str, *, max_size_bytes: int
    ) -> ProviderRecordingDownload:
        wav_bytes = build_silent_wav_bytes()
        mime_type, ext, size_bytes, checksum = validate_and_sniff_audio(
            content=wav_bytes,
            declared_mime="audio/wav",
            max_size_bytes=max_size_bytes,
        )
        return ProviderRecordingDownload(
            content=wav_bytes,
            mime_type=mime_type,
            extension=ext,
            size_bytes=size_bytes,
            sha256_checksum=checksum,
            redacted_source_url="mock://simulated-recording",
        )

    def verify_and_parse_webhook(
        self,
        *,
        raw_body: bytes,
        payload: dict[str, Any],
        headers: dict[str, str],
        query_params: dict[str, str],
        verified_peer_ip: str | None,
    ) -> ProviderWebhookEvent:
        raise WebhookAuthError(
            "Mock provider cannot validate live Exotel callbacks.", status_code=400
        )


class AuthorizedDeviceSimProvider(TelephonyProvider):
    """Authorized company-device cellular SIM calling with explicit in-app consented recording."""

    provider_name = "AUTHORIZED_DEVICE_SIM"
    is_simulated = False

    def initiate_call(self, req: ProviderInitiateRequest) -> ProviderInitiateResult:
        device_sid = f"sim_{req.internal_call_id.hex}"
        return ProviderInitiateResult(
            provider_name=self.provider_name,
            is_simulated=False,
            provider_call_sid=device_sid,
            normalized_status="INITIATED",
            raw_status="DEVICE_SIM_AWAITING_DIALER",
            caller_id_used=req.from_number,
            raw_payload={
                "mode": "AUTHORIZED_DEVICE_SIM",
                "internal_call_id": str(req.internal_call_id),
                "recording_channels": req.recording_channels,
                "notice": "Authorized SIM call initialized; local Shizuku-assisted recorder armed cleanly.",
            },
        )

    def get_call_status(self, provider_call_sid: str) -> ProviderCallStatusResult:
        raise TelephonyProviderError(
            "Authorized device SIM calls report lifecycle status and recordings directly from the salesperson's device.",
            status_code=400,
            retryable=False,
            provider_code="DEVICE_SIM_CLIENT_REPORTED",
        )

    def download_recording(
        self, recording_url: str, *, max_size_bytes: int
    ) -> ProviderRecordingDownload:
        raise TelephonyProviderError(
            "Authorized device SIM recordings are uploaded directly by the authenticated device client.",
            status_code=400,
            retryable=False,
            provider_code="DEVICE_SIM_DIRECT_UPLOAD",
        )

    def verify_and_parse_webhook(
        self,
        *,
        raw_body: bytes,
        payload: dict[str, Any],
        headers: dict[str, str],
        query_params: dict[str, str],
        verified_peer_ip: str | None,
    ) -> ProviderWebhookEvent:
        raise WebhookAuthError(
            "Authorized device SIM provider does not accept external telephony webhooks.",
            status_code=400,
        )


def get_telephony_provider(
    provider_name: str,
    settings: Settings,
    *,
    exotel_subdomain: str | None = None,
    http_client: httpx.Client | None = None,
    allow_insecure_test_hosts: bool = False,
) -> TelephonyProvider:
    """Resolve active telephony adapter by company/environment setting."""
    normalized = provider_name.strip().upper()
    if normalized == "EXOTEL":
        return ExotelTelephonyProvider(
            settings,
            subdomain_override=exotel_subdomain,
            http_client=http_client,
            allow_insecure_test_hosts=allow_insecure_test_hosts,
        )
    if normalized == "AUTHORIZED_DEVICE_SIM":
        return AuthorizedDeviceSimProvider()
    if normalized == "MOCK":
        return MockTelephonyProvider()
    raise TelephonyProviderError(
        f"Unsupported telephony provider '{provider_name}'.",
        status_code=400,
    )
