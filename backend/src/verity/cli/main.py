"""Verity command line interface."""

from __future__ import annotations

import typer

from verity import __version__
from verity.config import Settings, load_settings
from verity.integrations.flagsmith.checks import run_flagsmith_checks
from verity.models import VerificationReport, VerificationStatus
from verity.peek_guard import PeekSimulationConfig, PeekSimulationResult, run_peek_simulation

app = typer.Typer(
    help="Verity: check whether your Flagsmith experiment measurements can be trusted.",
    no_args_is_help=True,
    add_completion=False,
)
config_app = typer.Typer(help="Inspect and validate configuration.", no_args_is_help=True)
check_app = typer.Typer(help="Run read-only verification checks.", no_args_is_help=True)
peek_app = typer.Typer(
    help="Peek Guard: offline simulation of repeated-testing false-positive risk.",
    no_args_is_help=True,
)
app.add_typer(config_app, name="config")
app.add_typer(check_app, name="check")
app.add_typer(peek_app, name="peek")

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


@peek_app.command("simulate")
def peek_simulate(
    simulations: int = typer.Option(5000, "--simulations", help="Number of A/A experiments."),
    baseline_rate: float = typer.Option(
        0.10, "--baseline-rate", help="True conversion probability in both arms (0 < p < 1)."
    ),
    max_n_per_arm: int = typer.Option(
        1000, "--max-n-per-arm", help="Final cumulative sample size per arm."
    ),
    looks: int = typer.Option(
        10, "--looks", help="Number of scheduled cumulative looks (1 <= looks <= max-n-per-arm)."
    ),
    alpha: float = typer.Option(
        0.05, "--alpha", help="Nominal one-sided significance threshold (0 < alpha < 1)."
    ),
    seed: int = typer.Option(42, "--seed", help="Random seed for deterministic reproduction."),
) -> None:
    """Simulate repeated peeking on synthetic A/A experiments (offline, no Flagsmith calls)."""
    try:
        config = PeekSimulationConfig(
            simulations=simulations,
            baseline_rate=baseline_rate,
            max_n_per_arm=max_n_per_arm,
            looks=looks,
            alpha=alpha,
            seed=seed,
        )
    except ValueError as exc:
        typer.echo(f"Invalid simulation parameters:\n{exc}", err=True)
        raise typer.Exit(code=2) from exc

    result = run_peek_simulation(config)
    _echo_peek_result(result)


def _echo_peek_result(result: PeekSimulationResult) -> None:
    cfg = result.config
    schedule_preview = (
        ", ".join(str(n) for n in result.look_schedule)
        if len(result.look_schedule) <= 12
        else (
            ", ".join(str(n) for n in result.look_schedule[:5])
            + ", ..., "
            + ", ".join(str(n) for n in result.look_schedule[-2:])
        )
    )
    typer.echo("Verity Peek Guard — Synthetic A/A Simulation (Offline)")
    typer.echo("=" * 72)
    typer.echo("Notice:")
    typer.echo("  - Synthetic A/A simulation: Control and Treatment have the EXACT same")
    typer.echo(
        f"    true conversion rate ({cfg.baseline_rate:.4f}); there is NO true treatment effect."
    )
    typer.echo("  - Results are empirical estimates under independent Bernoulli trials and a")
    typer.echo(
        "    one-sided two-proportion z-test "
        f"(min expected cell count >= {result.min_expected_cell_count:g})."
    )
    typer.echo("  - Educational frequentist threshold simulation ONLY: this does NOT reproduce,")
    typer.echo("    audit, or validate Flagsmith's Bayesian experiment engine.")
    typer.echo("")
    typer.echo("Parameters:")
    typer.echo(f"  Simulations          : {cfg.simulations}")
    typer.echo(f"  Baseline rate (p)    : {cfg.baseline_rate:.4f} (both Control and Treatment)")
    typer.echo(f"  Max N per arm        : {cfg.max_n_per_arm}")
    typer.echo(f"  Scheduled looks      : {cfg.looks} ({schedule_preview})")
    typer.echo(f"  Nominal alpha (1-sd) : {cfg.alpha:.4f}")
    typer.echo(f"  Random seed          : {cfg.seed}")
    if result.insufficient_sample_looks > 0:
        typer.echo(
            f"  Skipped look checks  : {result.insufficient_sample_looks} "
            "(below min expected cell count; never counted as significant)"
        )
    typer.echo("")
    typer.echo(
        f"{'Policy':<44} {'Alpha/Look':>10} {'FP Rate':>9} {'95% Wilson CI':>19} {'FP / Sims':>13}"
    )
    typer.echo("-" * 99)
    for policy in result.policies:
        ci = policy.wilson_95_ci
        ci_text = f"[{ci.lower * 100:5.2f}%, {ci.upper * 100:5.2f}%]"
        fp_counts = f"{policy.false_positives}/{policy.simulations}"
        typer.echo(
            f"{policy.label:<44} {policy.per_look_alpha:>10.5f} "
            f"{policy.empirical_false_positive_rate * 100:>8.2f}% {ci_text:>19} {fp_counts:>13}"
        )


def _load_or_exit() -> Settings:
    try:
        return load_settings()
    except ValueError as exc:  # pydantic ValidationError subclasses ValueError
        typer.echo(f"Invalid configuration:\n{exc}", err=True)
        raise typer.Exit(code=2) from exc
