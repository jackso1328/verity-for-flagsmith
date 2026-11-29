import pytest

from verity.config import Settings


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove any VERITY_* variables so tests never depend on the developer's environment."""
    import os

    for name in list(os.environ):
        if name.startswith("VERITY_"):
            monkeypatch.delenv(name)
    # Disable Rich/Typer ANSI colour escape codes in CI runners (e.g. GitHub Actions xterm).
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("TERM", "dumb")
    monkeypatch.delenv("FORCE_COLOR", raising=False)


@pytest.fixture
def complete_settings() -> Settings:
    return Settings(
        _env_file=None,
        flagsmith_api_url="http://flagsmith.test:8000/",
        flagsmith_admin_api_key="super-secret-admin-key",
        flagsmith_environment_key="env-key-123",
    )
