"""Verity command line interface."""

from __future__ import annotations

import typer

from verity import __version__
from verity.config import Settings, load_settings
from verity.integrations.flagsmith.checks import run_flagsmith_checks
from verity.models import VerificationReport, VerificationStatus

app = typer.Typer(
    help="Verity: check whether your Flagsmith experiment measurements can be trusted.",
    no_args_is_help=True,
    add_completion=False,
)
config_app = typer.Typer(help="Inspect and validate configuration.", no_args_is_help=True)
check_app = typer.Typer(help="Run read-only verification checks.", no_args_is_help=True)
app.add_typer(config_app, name="config")
app.add_typer(check_app, name="check")

# Exit codes for `verity check ...`
EXIT_CODES = {
    VerificationStatus.GREEN: 0,
    VerificationStatus.YELLOW: 1,
    VerificationStatus.RED: 2,
    VerificationStatus.UNKNOWN: 3,
}


@app.command()
def version() -> None:
    """Print the Verity version."""
    typer.echo(__version__)


@app.command()
def serve(
    host: str = typer.Option(None, help="Bind address (default: VERITY_API_HOST)."),
    port: int = typer.Option(None, help="Port (default: VERITY_API_PORT)."),
) -> None:
    """Run the Verity API server."""
    import uvicorn

    settings = load_settings()
    uvicorn.run(
        "verity.api.app:create_app",
        factory=True,
        host=host or settings.api_host,
        port=port or settings.api_port,
        log_level=settings.log_level.lower(),
    )


@config_app.command("validate")
def config_validate() -> None:
    """Validate configuration. Exit code 0 if complete, 2 if required settings are missing."""
    settings = _load_or_exit()
    for key, value in settings.redacted().items():
        typer.echo(f"{key}: {value}")
    missing = settings.missing_for_flagsmith()
    if missing:
        typer.echo("\nConfiguration INCOMPLETE. Missing: " + ", ".join(missing), err=True)
        typer.echo("Copy .env.example to .env and fill in the values.", err=True)
        raise typer.Exit(code=2)
    typer.echo("\nConfiguration is complete. Values were not checked against Flagsmith.")


@check_app.command("flagsmith")
def check_flagsmith() -> None:
    """Run read-only checks against Flagsmith.

    Exit code: 0 GREEN, 1 YELLOW, 2 RED, 3 UNKNOWN.
    """
    settings = _load_or_exit()
    report = VerificationReport.from_checks(run_flagsmith_checks(settings))
    for check in report.checks:
        typer.echo(f"[{check.status.value:7}] {check.name}: {check.summary}")
        for key, value in check.details.items():
            typer.echo(f"           {key}: {value}")
    typer.echo(f"\nOverall: {report.status.value}")
    raise typer.Exit(code=EXIT_CODES[report.status])


def _load_or_exit() -> Settings:
    try:
        return load_settings()
    except ValueError as exc:  # pydantic ValidationError subclasses ValueError
        typer.echo(f"Invalid configuration:\n{exc}", err=True)
        raise typer.Exit(code=2) from exc
