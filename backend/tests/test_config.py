import pytest

from verity.config import ConfigurationError, Settings

pytestmark = pytest.mark.unit


def test_empty_environment_reports_all_flagsmith_vars_missing() -> None:
    settings = Settings(_env_file=None)
    assert settings.missing_for_flagsmith() == [
        "VERITY_FLAGSMITH_API_URL",
        "VERITY_FLAGSMITH_ADMIN_API_KEY",
        "VERITY_FLAGSMITH_ENVIRONMENT_KEY",
    ]


def test_require_flagsmith_raises_with_clear_message() -> None:
    with pytest.raises(ConfigurationError) as info:
        Settings(_env_file=None).require_flagsmith()
    assert "VERITY_FLAGSMITH_API_URL" in str(info.value)
    assert info.value.missing


def test_complete_settings_pass(complete_settings: Settings) -> None:
    assert complete_settings.missing_for_flagsmith() == []
    complete_settings.require_flagsmith()


def test_url_is_normalised(complete_settings: Settings) -> None:
    assert complete_settings.flagsmith_api_url == "http://flagsmith.test:8000"


def test_invalid_url_is_rejected() -> None:
    with pytest.raises(ValueError):
        Settings(_env_file=None, flagsmith_api_url="localhost:8000")


def test_blank_values_count_as_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VERITY_FLAGSMITH_API_URL", "")
    monkeypatch.setenv("VERITY_FLAGSMITH_ADMIN_API_KEY", "   ")
    settings = Settings(_env_file=None)
    assert settings.flagsmith_api_url is None
    assert "VERITY_FLAGSMITH_ADMIN_API_KEY" in settings.missing_for_flagsmith()


def test_settings_read_prefixed_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VERITY_FLAGSMITH_API_URL", "https://flags.example.com")
    assert Settings(_env_file=None).flagsmith_api_url == "https://flags.example.com"


def test_redacted_never_contains_secret_values(complete_settings: Settings) -> None:
    dumped = str(complete_settings.redacted())
    assert "super-secret-admin-key" not in dumped
    assert "env-key-123" not in dumped
    assert "set (hidden)" in dumped
    assert "super-secret-admin-key" not in repr(complete_settings)


def test_invalid_auth_scheme_and_port_are_rejected() -> None:
    with pytest.raises(ValueError):
        Settings(_env_file=None, flagsmith_auth_scheme="Bearer")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        Settings(_env_file=None, api_port=70000)
    with pytest.raises(ValueError):
        Settings(_env_file=None, flagsmith_request_timeout_seconds=0)


def test_warehouse_url_is_validated_and_normalised() -> None:
    settings = Settings(_env_file=None, warehouse_clickhouse_url="http://localhost:8123/")
    assert settings.warehouse_clickhouse_url == "http://localhost:8123"
    with pytest.raises(ValueError):
        Settings(_env_file=None, warehouse_clickhouse_url="not-a-url")
