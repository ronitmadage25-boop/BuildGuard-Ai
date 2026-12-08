"""Private loopback-restricted HTTP client for local Ollama inference (Qwen3 4B)."""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


class OllamaUnavailableError(RuntimeError):
    """Raised when local Ollama server or configured model is unreachable/unhealthy."""


class OllamaResponseError(RuntimeError):
    """Raised when Ollama returns malformed or schema-invalid output."""


@dataclass(frozen=True)
class OllamaHealthStatus:
    reachable: bool
    model_available: bool
    model_name: str
    version: str | None = None
    model_digest: str | None = None
    model_size_bytes: int | None = None
    parameter_size: str | None = None
    quantization_level: str | None = None
    loaded_in_memory: bool = False
    license_summary: str | None = None
    error: str | None = None


def validate_private_ollama_url(raw_url: str) -> str:
    """Enforce that local transcript data is only dispatched to loopback/localhost Ollama."""
    cleaned = (raw_url or "").strip().rstrip("/")
    parsed = urlparse(cleaned)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https") or host not in ("127.0.0.1", "localhost", "::1"):
        raise OllamaUnavailableError(
            "Security restriction: OLLAMA_BASE_URL must target local loopback (127.0.0.1/localhost) so private transcripts never leave the host."
        )
    return cleaned


def strip_hidden_reasoning(raw_text: str) -> str:
    return _THINK_BLOCK_RE.sub("", raw_text or "").strip()


class LocalOllamaClient:
    """Reusable HTTP client targeting local Ollama /api/* endpoints strictly."""

    def check_health(self, settings: Settings) -> OllamaHealthStatus:
        try:
            base = validate_private_ollama_url(settings.ollama_base_url)
        except OllamaUnavailableError as exc:
            return OllamaHealthStatus(
                reachable=False,
                model_available=False,
                model_name=settings.ollama_model,
                error=str(exc),
            )

        target_model = settings.ollama_model.strip()
        try:
            with httpx.Client(base_url=base, timeout=8.0) as client:
                ver_resp = client.get("/api/version")
                ver_resp.raise_for_status()
                version = ver_resp.json().get("version")

                tags_resp = client.get("/api/tags")
                tags_resp.raise_for_status()
                models = tags_resp.json().get("models") or []

                matched = None
                for m in models:
                    if m.get("name") == target_model or m.get("model") == target_model:
                        matched = m
                        break

                ps_resp = client.get("/api/ps")
                loaded = False
                if ps_resp.status_code == 200:
                    ps_models = ps_resp.json().get("models") or []
                    loaded = any(
                        pm.get("name") == target_model or pm.get("model") == target_model
                        for pm in ps_models
                    )

                if matched is None:
                    return OllamaHealthStatus(
                        reachable=True,
                        model_available=False,
                        model_name=target_model,
                        version=version,
                        loaded_in_memory=False,
                        error=f"Configured local model '{target_model}' was not found in Ollama. Run `ollama pull {target_model}`.",
                    )

                details = matched.get("details") or {}
                license_hint: str | None = None
                try:
                    show_resp = client.post("/api/show", json={"model": target_model})
                    if show_resp.status_code == 200:
                        raw_lic = (show_resp.json().get("license") or "").strip()
                        if "apache license" in raw_lic.lower():
                            license_hint = "Apache-2.0"
                        elif raw_lic:
                            license_hint = raw_lic.splitlines()[0][:80]
                except Exception:
                    pass

                return OllamaHealthStatus(
                    reachable=True,
                    model_available=True,
                    model_name=target_model,
                    version=version,
                    model_digest=matched.get("digest"),
                    model_size_bytes=matched.get("size"),
                    parameter_size=details.get("parameter_size"),
                    quantization_level=details.get("quantization_level"),
                    loaded_in_memory=loaded,
                    license_summary=license_hint,
                )
        except httpx.HTTPError as exc:
            return OllamaHealthStatus(
                reachable=False,
                model_available=False,
                model_name=target_model,
                error=f"Local Ollama service unreachable at {base}: {exc.__class__.__name__}",
            )

    def chat_structured_json(
        self,
        *,
        messages: list[dict[str, str]],
        json_schema: dict[str, Any],
        settings: Settings,
        max_attempts: int = 2,
    ) -> dict[str, Any]:
        base = validate_private_ollama_url(settings.ollama_base_url)
        timeout = httpx.Timeout(
            connect=10.0,
            read=float(max(30, settings.ollama_timeout_seconds)),
            write=30.0,
            pool=10.0,
        )
        payload: dict[str, Any] = {
            "model": settings.ollama_model.strip(),
            "messages": messages,
            "stream": False,
            "format": json_schema,
            "options": {
                "temperature": float(settings.ollama_temperature),
                "num_ctx": max(2048, int(settings.ollama_context_length)),
            },
            "keep_alive": settings.ollama_keep_alive,
        }
        if settings.ollama_disable_thinking:
            payload["think"] = False

        last_exc: Exception | None = None
        for attempt in range(1, max(1, max_attempts) + 1):
            try:
                with httpx.Client(base_url=base, timeout=timeout) as client:
                    resp = client.post("/api/chat", json=payload)
                if resp.status_code == 404:
                    raise OllamaUnavailableError(
                        f"Ollama model '{settings.ollama_model}' is not installed locally."
                    )
                if resp.status_code >= 500:
                    raise OllamaResponseError(
                        f"Ollama returned server status {resp.status_code}."
                    )
                resp.raise_for_status()
                body = resp.json()
                raw_content = ((body.get("message") or {}).get("content")) or ""
                cleaned = strip_hidden_reasoning(raw_content)
                if not cleaned:
                    raise OllamaResponseError("Ollama returned empty JSON content.")
                parsed = json.loads(cleaned)
                if not isinstance(parsed, dict):
                    raise OllamaResponseError("Ollama response JSON root must be an object.")
                return parsed
            except (httpx.ConnectError, httpx.TimeoutException) as exc:
                last_exc = OllamaUnavailableError(
                    f"Unable to reach local Ollama inference server ({exc.__class__.__name__})."
                )
            except (httpx.HTTPStatusError, OllamaResponseError, json.JSONDecodeError) as exc:
                last_exc = OllamaResponseError(f"Invalid Ollama response: {exc}")
            except OllamaUnavailableError:
                raise

            if attempt < max_attempts:
                time.sleep(1.5 * attempt)

        assert last_exc is not None
        raise last_exc

    def unload_model(self, settings: Settings) -> None:
        """Politely request Ollama to release RAM weights after heavy batch processing."""
        try:
            base = validate_private_ollama_url(settings.ollama_base_url)
            with httpx.Client(base_url=base, timeout=5.0) as client:
                client.post(
                    "/api/chat",
                    json={
                        "model": settings.ollama_model.strip(),
                        "messages": [],
                        "keep_alive": 0,
                    },
                )
        except Exception:
            logger.debug("Optional Ollama unload call skipped cleanly.")
