"""Thin, read-only HTTP client for the Flagsmith Management API.

The client deliberately exposes only ``GET``. Verity must never change flag configuration.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

import httpx
from pydantic import SecretStr

from verity.integrations.flagsmith.errors import (
    FlagsmithAPIError,
    FlagsmithAuthError,
    FlagsmithNotFound,
    FlagsmithParseError,
    FlagsmithUnreachable,
)

DEFAULT_MAX_PAGES = 20
_ENV_PATH_RE = re.compile(r"(/api/v1/environments/)[^/?]+")


def _redact_path(path: str) -> str:
    """Mask environment API keys embedded in Flagsmith Management URL paths."""
    return _ENV_PATH_RE.sub(r"\1<redacted-env-key>", path)


class FlagsmithClient:
    def __init__(
        self,
        base_url: str,
        api_key: SecretStr,
        *,
        auth_scheme: str = "Api-Key",
        timeout: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        parsed = urlparse(self._base_url)
        self._origin = (parsed.scheme, parsed.netloc)
        self._auth_header = {"Authorization": f"{auth_scheme} {api_key.get_secret_value()}"}
        self._http = httpx.Client(
            base_url=self._base_url,
            timeout=timeout,
            transport=transport,
            follow_redirects=True,
        )

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> FlagsmithClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def ping(self) -> None:
        """Call Flagsmith's documented ``/health`` endpoint (unauthenticated liveness)."""
        self._request("/health", authenticated=False)

    def get_json(self, path: str, params: dict[str, Any] | None = None) -> Any:
        """GET an authenticated Management API path and return the decoded JSON body."""
        response = self._request(path, params=params, authenticated=True)
        try:
            return response.json()
        except ValueError as exc:
            safe_path = _redact_path(path)
            raise FlagsmithAPIError(f"GET {safe_path} returned a non-JSON body") from exc

    def get_paginated_list(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        *,
        what: str = "resources",
        max_pages: int = DEFAULT_MAX_PAGES,
    ) -> list[Any]:
        """Fetch all items from either a bare JSON list or a DRF paginated endpoint.

        Follows ``next`` links only when they target the same ``(scheme, netloc)`` origin as
        ``base_url`` so credentials are never sent to a third-party host.
        """
        collected: list[Any] = []
        next_target: str | None = path
        next_params: dict[str, Any] | None = params
        pages_fetched = 0

        while next_target is not None and pages_fetched < max_pages:
            payload = self.get_json(next_target, params=next_params)
            pages_fetched += 1
            next_params = None  # Subsequent `next` URLs already include query parameters.

            if isinstance(payload, list):
                collected.extend(payload)
                break

            if isinstance(payload, dict) and isinstance(payload.get("results"), list):
                collected.extend(payload["results"])
                raw_next = payload.get("next")
                if not isinstance(raw_next, str) or not raw_next.strip():
                    break
                next_target = self._resolve_same_origin_next(raw_next.strip())
                continue

            raise FlagsmithParseError(f"Unexpected {what} response shape")

        return collected

    def _resolve_same_origin_next(self, next_url: str) -> str | None:
        parsed = urlparse(next_url)
        if not parsed.scheme and not parsed.netloc:
            path = parsed.path or "/"
            return f"{path}?{parsed.query}" if parsed.query else path
        if (parsed.scheme, parsed.netloc) != self._origin:
            # Refuse cross-origin pagination links to prevent credential exfiltration.
            return None
        path = parsed.path or "/"
        return f"{path}?{parsed.query}" if parsed.query else path

    def _request(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        authenticated: bool,
    ) -> httpx.Response:
        headers = self._auth_header if authenticated else {}
        try:
            response = self._http.get(path, params=params, headers=headers)
        except httpx.TimeoutException as exc:
            raise FlagsmithUnreachable(
                f"Timed out contacting Flagsmith at {self._base_url}"
            ) from exc
        except httpx.TransportError as exc:
            raise FlagsmithUnreachable(
                f"Could not connect to Flagsmith at {self._base_url} ({type(exc).__name__})"
            ) from exc

        safe_path = _redact_path(path)
        if response.status_code in (401, 403):
            raise FlagsmithAuthError(
                f"GET {safe_path} was denied (HTTP {response.status_code}). Check the API key, "
                "that you are an administrator of the environment, and that "
                "EXPERIMENTATION_ENABLED=true."
            )
        if response.status_code == 404:
            raise FlagsmithNotFound(f"GET {safe_path} returned HTTP 404")
        if response.status_code >= 400:
            raise FlagsmithAPIError(f"GET {safe_path} returned HTTP {response.status_code}")
        return response
