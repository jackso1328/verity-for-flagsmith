"""Thin, read-only HTTP client for the Flagsmith Management API.

The client deliberately exposes only ``GET``. Verity must never change flag configuration.
"""

from __future__ import annotations

from typing import Any

import httpx
from pydantic import SecretStr

from verity.integrations.flagsmith.errors import (
    FlagsmithAPIError,
    FlagsmithAuthError,
    FlagsmithNotFound,
    FlagsmithUnreachable,
)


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
            raise FlagsmithAPIError(f"GET {path} returned a non-JSON body") from exc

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

        if response.status_code in (401, 403):
            raise FlagsmithAuthError(
                f"GET {path} was denied (HTTP {response.status_code}). Check the API key, that you "
                "are an administrator of the environment, and that EXPERIMENTATION_ENABLED=true."
            )
        if response.status_code == 404:
            raise FlagsmithNotFound(f"GET {path} returned HTTP 404")
        if response.status_code >= 400:
            raise FlagsmithAPIError(f"GET {path} returned HTTP {response.status_code}")
        return response
