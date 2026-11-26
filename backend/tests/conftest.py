import pytest

from verity.config import Settings


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove any VERITY_* variables so tests never depend on the developer's environment."""
    import os

    for name in list(os.environ):
        if name.startswith("VERITY_"):
            monkeypatch.delenv(name)


@pytest.fixture
def complete_settings() -> Settings:
    return Settings(
        _env_file=None,
        flagsmith_api_url="http://flagsmith.test:8000/",
        flagsmith_admin_api_key="super-secret-admin-key",
        flagsmith_environment_key="env-key-123",
    )
