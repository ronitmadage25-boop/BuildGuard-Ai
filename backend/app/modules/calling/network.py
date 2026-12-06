"""Server-side office network verification, proxy IP resolution, and E.164 helpers."""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from typing import Iterable

from fastapi import HTTPException, Request, status

from app.core.config import Settings

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network


@dataclass(frozen=True, slots=True)
class ClientIPResolution:
    """Result of resolving the trustworthy client IP address for a request."""

    client_ip: str | None
    parsed_ip: IPAddress | None
    verification_source: str  # VERIFIED_OFFICE_IP | VERIFIED_PROXY_IP
    peer_ip: str
    forwarded_header_ignored: bool
    reason: str | None = None


def normalize_cidr(raw_ip_or_cidr: str) -> str:
    """Validate and normalize an IPv4/IPv6 host IP or CIDR range (forbidding 0.0.0.0/0)."""
    candidate = raw_ip_or_cidr.strip()
    if not candidate:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Office network IP or CIDR cannot be empty.",
        )
    try:
        network = ipaddress.ip_network(candidate, strict=False)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Invalid IP address or CIDR specification: {candidate}",
        ) from exc

    if network.prefixlen == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Wildcard 0.0.0.0/0 or ::/0 networks are forbidden for office calling security.",
        )

    if (isinstance(network, ipaddress.IPv4Network) and network.prefixlen < 8) or (
        isinstance(network, ipaddress.IPv6Network) and network.prefixlen < 32
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Configured office network CIDR prefix is overly broad.",
        )

    return str(network)


def _parse_ip(raw_value: str) -> IPAddress | None:
    cleaned = raw_value.strip()
    if not cleaned:
        return None
    if cleaned.startswith("[") and "]" in cleaned:
        cleaned = cleaned[1 : cleaned.index("]")]
    elif cleaned.count(":") == 1 and "." in cleaned:
        # Handle IPv4:port format sent by some proxies
        cleaned = cleaned.split(":", 1)[0]
    try:
        return ipaddress.ip_address(cleaned)
    except ValueError:
        return None


def parse_trusted_networks(cidrs: Iterable[str]) -> list[IPNetwork]:
    """Parse configured CIDR strings into valid network objects."""
    parsed: list[IPNetwork] = []
    for raw in cidrs:
        text_val = raw.strip()
        if not text_val:
            continue
        try:
            net = ipaddress.ip_network(text_val, strict=False)
            if net.prefixlen > 0:
                parsed.append(net)
        except ValueError:
            continue
    return parsed


def resolve_verified_client_ip(
    request: Request, settings: Settings
) -> ClientIPResolution:
    """Resolve client IP safely without trusting spoofable forwarded headers."""
    peer_host = request.client.host if (request.client and request.client.host) else ""
    peer_ip = _parse_ip(peer_host)
    has_forwarded = any(
        header in request.headers
        for header in ("x-forwarded-for", "x-real-ip", "forwarded")
    )

    if peer_ip is None:
        return ClientIPResolution(
            client_ip=None,
            parsed_ip=None,
            verification_source="VERIFIED_OFFICE_IP",
            peer_ip=peer_host or "unknown",
            forwarded_header_ignored=has_forwarded,
            reason=(
                "Client socket peer address is not a verifiable IP address. "
                "Spoofed forwarding headers are rejected."
            ),
        )

    trusted_proxies = parse_trusted_networks(settings.trusted_proxy_cidrs)
    peer_is_trusted_proxy = any(peer_ip in net for net in trusted_proxies)

    if not peer_is_trusted_proxy:
        return ClientIPResolution(
            client_ip=str(peer_ip),
            parsed_ip=peer_ip,
            verification_source="VERIFIED_OFFICE_IP",
            peer_ip=str(peer_ip),
            forwarded_header_ignored=has_forwarded,
            reason=(
                "Ignored unverified forwarding headers because immediate peer IP is not a trusted proxy."
                if has_forwarded
                else None
            ),
        )

    xff_raw = request.headers.get("x-forwarded-for", "")
    if xff_raw.strip():
        # Right-most non-trusted proxy IP prevents client-side X-Forwarded-For spoofing.
        hops = [_parse_ip(part) for part in xff_raw.split(",") if part.strip()]
        if not hops or any(hop is None for hop in hops):
            return ClientIPResolution(
                client_ip=None,
                parsed_ip=None,
                verification_source="VERIFIED_PROXY_IP",
                peer_ip=str(peer_ip),
                forwarded_header_ignored=True,
                reason="Malformed X-Forwarded-For header from trusted proxy.",
            )
        for hop in reversed(hops):
            assert hop is not None
            if not any(hop in net for net in trusted_proxies):
                return ClientIPResolution(
                    client_ip=str(hop),
                    parsed_ip=hop,
                    verification_source="VERIFIED_PROXY_IP",
                    peer_ip=str(peer_ip),
                    forwarded_header_ignored=False,
                )
        return ClientIPResolution(
            client_ip=str(hops[0]),
            parsed_ip=hops[0],
            verification_source="VERIFIED_PROXY_IP",
            peer_ip=str(peer_ip),
            forwarded_header_ignored=False,
        )

    x_real_ip = _parse_ip(request.headers.get("x-real-ip", ""))
    if x_real_ip is not None:
        return ClientIPResolution(
            client_ip=str(x_real_ip),
            parsed_ip=x_real_ip,
            verification_source="VERIFIED_PROXY_IP",
            peer_ip=str(peer_ip),
            forwarded_header_ignored=False,
        )

    return ClientIPResolution(
        client_ip=str(peer_ip),
        parsed_ip=peer_ip,
        verification_source="VERIFIED_OFFICE_IP",
        peer_ip=str(peer_ip),
        forwarded_header_ignored=False,
    )


def ip_matches_cidr(parsed_ip: IPAddress, cidr: str) -> bool:
    """Return True if parsed_ip belongs to normalized cidr string."""
    try:
        network = ipaddress.ip_network(cidr, strict=False)
    except ValueError:
        return False
    return parsed_ip.version == network.version and parsed_ip in network


def normalize_phone_e164(raw_phone: str | None, *, field_label: str) -> str:
    """Normalize Indian local numbers or E.164 phone numbers cleanly."""
    cleaned = re.sub(r"[\s\-().]+", "", (raw_phone or "").strip())
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{field_label} phone number is missing.",
        )

    if cleaned.startswith("00"):
        cleaned = "+" + cleaned[2:]

    if cleaned.startswith("+"):
        if re.fullmatch(r"\+[1-9][0-9]{7,14}", cleaned):
            return cleaned
    elif re.fullmatch(r"[6-9][0-9]{9}", cleaned):
        return f"+91{cleaned}"
    elif re.fullmatch(r"0[6-9][0-9]{9}", cleaned):
        return f"+91{cleaned[1:]}"
    elif re.fullmatch(r"91[6-9][0-9]{9}", cleaned):
        return f"+{cleaned}"

    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail=f"{field_label} phone number is invalid for PSTN Click-to-Call dialing.",
    )
