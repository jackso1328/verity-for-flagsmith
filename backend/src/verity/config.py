"""Typed application configuration.

All configuration comes from environment variables (optionally a local ``.env`` file that is
never committed). Secrets are held as ``SecretStr`` so they are not printed by accident.
Loading never fails because a value is missing; use :meth:`Settings.missing_for_flagsmith`
or :meth:`Settings.require_flagsmith` to validate what a given feature needs.
"""

from __future__ import annotations

from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_PREFIX = "VERITY_"

# Variables required to talk to the Flagsmith Management API (read-only usage).
FLAGSMITH_REQUIRED_VARS = (
    "VERITY_FLAGSMITH_API_URL",
    "VERITY_FLAGSMITH_ADMIN_API_KEY",
    "VERITY_FLAGSMITH_ENVIRONMENT_KEY",
)


class ConfigurationError(Exception):
    """Raised when required configuration is missing or invalid."""

    def __init__(self, message: str, missing: list[str] | None = None) -> None:
        super().__init__(message)
        self.missing = missing or []


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix=ENV_PREFIX,
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Flagsmith -------------------------------------------------------------------------
    # Base URL of the self-hosted Flagsmith API, e.g. http://localhost:8000 (no trailing slash).
    flagsmith_api_url: str | None = None
    # Organisation (Master) API key or user token with admin rights on the environment.
    flagsmith_admin_api_key: SecretStr | None = None
    # "Api-Key" for Master API keys, "Token" for user tokens.
    flagsmith_auth_scheme: Literal["Api-Key", "Token"] = "Api-Key"
    # Environment API key (the key that appears in /api/v1/environments/<key>/... paths).
    flagsmith_environment_key: SecretStr | None = None
    flagsmith_request_timeout_seconds: float = Field(default=10.0, gt=0, le=120)

    # --- Warehouse (optional; for later phases that read the events table read-only) -------
    warehouse_clickhouse_url: str | None = None
    warehouse_clickhouse_user: str | None = None
    warehouse_clickhouse_password: SecretStr | None = None
    warehouse_clickhouse_database: str = "flagsmith_exp"

    # --- Verity application ----------------------------------------------------------------
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8080, ge=1, le=65535)

    @field_validator(
        "flagsmith_api_url",
        "flagsmith_admin_api_key",
        "flagsmith_environment_key",
        "warehouse_clickhouse_url",
        "warehouse_clickhouse_user",
        "warehouse_clickhouse_password",
        mode="before",
    )
    @classmethod
    def _blank_is_unset(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("flagsmith_api_url", "warehouse_clickhouse_url")
    @classmethod
    def _validate_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip().rstrip("/")
        parsed = urlparse(value)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("must be an http:// or https:// URL")
        return value

    # --- Validation helpers ----------------------------------------------------------------
    def missing_for_flagsmith(self) -> list[str]:
        """Names of the environment variables still needed to query Flagsmith."""
        present = {
            "VERITY_FLAGSMITH_API_URL": self.flagsmith_api_url is not None,
            "VERITY_FLAGSMITH_ADMIN_API_KEY": self.flagsmith_admin_api_key is not None,
            "VERITY_FLAGSMITH_ENVIRONMENT_KEY": self.flagsmith_environment_key is not None,
        }
        return [name for name in FLAGSMITH_REQUIRED_VARS if not present[name]]

    def require_flagsmith(self) -> None:
        missing = self.missing_for_flagsmith()
        if missing:
            raise ConfigurationError(
                "Flagsmith is not configured. Set: " + ", ".join(missing),
                missing=missing,
            )

    def redacted(self) -> dict[str, str]:
        """Configuration summary that never contains secret values."""

        def secret(value: SecretStr | None) -> str:
            return "set (hidden)" if value is not None else "not set"

        return {
            "flagsmith_api_url": self.flagsmith_api_url or "not set",
            "flagsmith_admin_api_key": secret(self.flagsmith_admin_api_key),
            "flagsmith_auth_scheme": self.flagsmith_auth_scheme,
            "flagsmith_environment_key": secret(self.flagsmith_environment_key),
            "warehouse_clickhouse_url": self.warehouse_clickhouse_url or "not set",
            "warehouse_clickhouse_password": secret(self.warehouse_clickhouse_password),
            "log_level": self.log_level,
        }


def load_settings() -> Settings:
    """Load settings from the environment (and a local ``.env`` file, if present)."""
    return Settings()
