import pytest
from typer.testing import CliRunner

from verity import __version__
from verity.cli.main import app

pytestmark = pytest.mark.unit

runner = CliRunner()


@pytest.fixture(autouse=True)
def no_dotenv(monkeypatch: pytest.MonkeyPatch, tmp_path: pytest.TempPathFactory) -> None:
    monkeypatch.chdir(tmp_path)  # so a developer's local .env is never picked up


def test_help_lists_commands() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for word in ("version", "serve", "config", "check", "peek", "canary", "gate"):
        assert word in result.output


def test_version() -> None:
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert __version__ in result.output


def test_config_validate_fails_clearly_when_incomplete() -> None:
    result = runner.invoke(app, ["config", "validate"])
    assert result.exit_code == 2
    assert "VERITY_FLAGSMITH_API_URL" in result.output


def test_config_validate_passes_and_hides_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VERITY_FLAGSMITH_API_URL", "http://localhost:8000")
    monkeypatch.setenv("VERITY_FLAGSMITH_ADMIN_API_KEY", "very-secret-value")
    monkeypatch.setenv("VERITY_FLAGSMITH_ENVIRONMENT_KEY", "env-secret-value")
    result = runner.invoke(app, ["config", "validate"])
    assert result.exit_code == 0
    assert "very-secret-value" not in result.output
    assert "env-secret-value" not in result.output
    assert "not checked against Flagsmith" in result.output.replace("\n", " ")


def test_check_flagsmith_without_config_is_unknown_exit_3() -> None:
    result = runner.invoke(app, ["check", "flagsmith"])
    assert result.exit_code == 3
    assert "Overall: UNKNOWN" in result.output


def test_config_validate_rejects_invalid_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VERITY_FLAGSMITH_API_URL", "not-a-valid-url")
    result = runner.invoke(app, ["config", "validate"])
    assert result.exit_code == 2
    assert "Invalid configuration" in result.output
