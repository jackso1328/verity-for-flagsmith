"""Verity command line interface."""

from __future__ import annotations

from typing import Annotated

import typer

from verity import __version__
from verity.canary import (
    CanaryReport,
    CanarySpec,
    ExecutionMode,
    FaultMode,
    inspect_real_experiment_evidence,
    run_live_canary,
    run_sandbox_canary,
)
from verity.config import Settings, load_settings
from verity.integrations.flagsmith.checks import run_flagsmith_checks
from verity.integrations.flagsmith.client import FlagsmithClient
from verity.integrations.flagsmith.discovery import inspect_live_experiment
from verity.integrations.flagsmith.errors import FlagsmithError
from verity.integrations.flagsmith.parsing import (
    is_production_like_name,
    parse_warehouse_connections,
)
from verity.models import VerificationReport, VerificationStatus
from verity.peek_guard import (
    ExperimentDecisionInput,
    PeekDecisionReport,
    PeekSimulationConfig,
    PeekSimulationResult,
    evaluate_experiment_decision,
    evaluate_live_peek_guard,
    run_peek_simulation,
)
from verity.verdict import (
    SCENARIO_PRESETS,
    VerityVerdictReport,
    combine_verdict,
    evaluate_verity_verdict,
)

app = typer.Typer(
    help="Verity: check whether your Flagsmith experiment measurements can be trusted.",
    no_args_is_help=True,
    add_completion=False,
)
config_app = typer.Typer(help="Inspect and validate configuration.", no_args_is_help=True)
check_app = typer.Typer(help="Run read-only verification checks.", no_args_is_help=True)
peek_app = typer.Typer(
    help="Peek Guard: simulation and decision-safety checks for repeated peeking.",
    no_args_is_help=True,
)
canary_app = typer.Typer(
    help="Ground-Truth Canary: synthetic pipeline health and fault-injection checks.",
    no_args_is_help=True,
)
app.add_typer(config_app, name="config")
app.add_typer(check_app, name="check")
app.add_typer(peek_app, name="peek")
app.add_typer(canary_app, name="canary")

# Exit codes for `verity check ...` / `verity canary ...`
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
    """Run the Verity API and dashboard server."""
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


@check_app.command("experiment")
def check_experiment(
    experiment_id: int = typer.Option(..., "--experiment-id", help="Flagsmith experiment ID."),
    metric_id: int | None = typer.Option(
        None, "--metric-id", help="Optional Flagsmith metric ID to evaluate."
    ),
    planned_n_per_arm: int | None = typer.Option(
        None, "--planned-n-per-arm", help="User-supplied planned visitors per arm."
    ),
    looks: int | None = typer.Option(None, "--looks", help="User-supplied planned interim looks."),
    fail_on_yellow: bool = typer.Option(
        True,
        "--fail-on-yellow/--allow-yellow",
        help="Exit non-zero when verdict is YELLOW.",
    ),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON report."),
) -> None:
    """Evaluate a live Flagsmith experiment (read-only Mode 2 evidence + Peek Guard)."""
    settings = _load_or_exit()
    missing = settings.missing_for_flagsmith()
    if missing:
        typer.echo(
            "Flagsmith configuration incomplete (missing: " + ", ".join(missing) + ").",
            err=True,
        )
        raise typer.Exit(code=3)

    assert settings.flagsmith_api_url is not None
    assert settings.flagsmith_admin_api_key is not None
    assert settings.flagsmith_environment_key is not None
    env_key = settings.flagsmith_environment_key.get_secret_value()

    try:
        with FlagsmithClient(
            settings.flagsmith_api_url,
            settings.flagsmith_admin_api_key,
            auth_scheme=settings.flagsmith_auth_scheme,
            timeout=settings.flagsmith_request_timeout_seconds,
        ) as client:
            wh_items = client.get_paginated_list(
                f"/api/v1/environments/{env_key}/warehouse-connections/",
                what="warehouse connections",
            )
            warehouses = parse_warehouse_connections(wh_items)
            wh_id = warehouses[0].id if warehouses else None
            exp_view = inspect_live_experiment(
                client,
                env_key,
                experiment_id,
                selected_metric_id=metric_id,
                warehouse_connection_id=wh_id,
            )
    except FlagsmithError as exc:
        typer.echo(f"Live Flagsmith experiment check failed: {exc}", err=True)
        raise typer.Exit(code=3) from exc

    obs_canary = inspect_real_experiment_evidence(exp_view, warehouses)
    if not exp_view.results_accessible or (
        exp_view.selected_metric is None or not exp_view.selected_metric.peek_guard_compatible
    ):
        reason = (
            exp_view.results_unavailable_reason
            if not exp_view.results_accessible
            else (
                exp_view.selected_metric.compatibility_explanation
                if exp_view.selected_metric is not None
                else "No compatible occurrence metric attached."
            )
        ) or "Experiment results unavailable."
        from verity.models import CheckResult

        peek_rep = PeekDecisionReport(
            experiment_name=exp_view.name,
            status=VerificationStatus.UNKNOWN,
            headline="UNVERIFIED — Compatible occurrence results unavailable",
            recommendation=reason,
            control_rate=0.0,
            treatment_rate=0.0,
            relative_lift_pct=None,
            sample_progress_pct=None,
            srm_p_value=exp_view.srm_p_value,
            observed_one_sided_p_value=None,
            bonferroni_alpha=None,
            simulated_unadjusted_fp_rate=None,
            simulated_fixed_horizon_fp_rate=None,
            checks=[
                CheckResult(
                    name="peek_live_results_compatibility",
                    status=VerificationStatus.UNKNOWN,
                    summary=reason,
                )
            ],
        )
    else:
        peek_rep = evaluate_live_peek_guard(
            exp_view,
            planned_n_per_arm=planned_n_per_arm,
            looks_performed=looks,
        )

    combined = combine_verdict(obs_canary, peek_rep)
    if json_output:
        typer.echo(combined.model_dump_json(indent=2))
    else:
        _echo_verdict_report(combined)

    if combined.status is VerificationStatus.GREEN:
        raise typer.Exit(code=0)
    if combined.status is VerificationStatus.YELLOW and not fail_on_yellow:
        raise typer.Exit(code=0)
    raise typer.Exit(code=EXIT_CODES[combined.status])


@canary_app.command("run")
def canary_run(
    mode: Annotated[
        ExecutionMode,
        typer.Option(
            "--mode",
            help="Execution target: sandbox_simulation (offline) or live_flagsmith.",
        ),
    ] = ExecutionMode.SANDBOX_SIMULATION,
    fault: Annotated[
        FaultMode,
        typer.Option(
            "--fault",
            help="Optional fault-injection switch to verify Canary detects broken pipelines.",
        ),
    ] = FaultMode.NONE,
    exposures_per_arm: int = typer.Option(
        250, "--exposures-per-arm", help="Synthetic exposures generated per variant."
    ),
    expected_event: str = typer.Option(
        "purchase", "--expected-event", help="Case-sensitive conversion event name."
    ),
    feature_name: str = typer.Option(
        "checkout_design_canary", "--feature-name", help="Multivariate Canary flag name."
    ),
    environment_name: str | None = typer.Option(
        None, "--environment-name", help="Target Flagsmith environment label (blocked if prod)."
    ),
    confirm_non_production: bool = typer.Option(
        False,
        "--confirm-non-production",
        help="Required confirmation before sending synthetic events in live_flagsmith mode.",
    ),
    seed: int = typer.Option(42, "--seed", help="Random seed for deterministic generation."),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON report."),
) -> None:
    """Run Ground-Truth Canary to verify exposure and conversion attribution."""
    try:
        spec = CanarySpec(
            feature_name=feature_name,
            expected_event_name=expected_event,
            exposures_per_variant=exposures_per_arm,
            fault_mode=fault,
            seed=seed,
        )
    except ValueError as exc:
        typer.echo(f"Invalid Canary parameters:\n{exc}", err=True)
        raise typer.Exit(code=2) from exc

    if mode is ExecutionMode.LIVE_FLAGSMITH:
        settings = _load_or_exit()
        if not settings.missing_for_flagsmith():
            if environment_name and is_production_like_name(environment_name):
                typer.echo(
                    f"Safety block: refusing to send synthetic Canary events to "
                    f"production-like environment '{environment_name}'.",
                    err=True,
                )
                raise typer.Exit(code=2)
            if not confirm_non_production:
                typer.echo(
                    "Live Canary writes synthetic events to /api/v1/events/. Pass "
                    "--confirm-non-production after verifying your target environment is "
                    "a dedicated non-production test environment.",
                    err=True,
                )
                raise typer.Exit(code=2)
        report = run_live_canary(settings, spec, environment_name=environment_name)
    else:
        report = run_sandbox_canary(spec)

    if json_output:
        typer.echo(report.model_dump_json(indent=2))
    else:
        _echo_canary_report(report)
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


@peek_app.command("analyze")
def peek_analyze(
    experiment: str = typer.Option("checkout-redesign", "--experiment", help="Experiment name."),
    control_visitors: int = typer.Option(1000, "--control-visitors", help="Control visitors."),
    control_conversions: int = typer.Option(
        100, "--control-conversions", help="Control conversions."
    ),
    treatment_visitors: int = typer.Option(
        1000, "--treatment-visitors", help="Treatment visitors."
    ),
    treatment_conversions: int = typer.Option(
        101, "--treatment-conversions", help="Treatment conversions."
    ),
    planned_n_per_arm: int = typer.Option(
        2500, "--planned-n-per-arm", help="Planned sample size per arm."
    ),
    looks: int = typer.Option(7, "--looks", help="Number of dashboard looks performed."),
    alpha: float = typer.Option(0.05, "--alpha", help="Nominal one-sided alpha."),
    reported_win_prob: float | None = typer.Option(
        None, "--reported-win-prob", help="Optional reported dashboard win probability (0..1)."
    ),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON report."),
) -> None:
    """Evaluate whether an experiment's readout is safe to act on under repeated peeking."""
    try:
        inp = ExperimentDecisionInput(
            experiment_name=experiment,
            control_visitors=control_visitors,
            control_conversions=control_conversions,
            treatment_visitors=treatment_visitors,
            treatment_conversions=treatment_conversions,
            planned_n_per_arm=planned_n_per_arm,
            looks_performed=looks,
            nominal_alpha=alpha,
            reported_win_probability=reported_win_prob,
        )
        report = evaluate_experiment_decision(inp)
    except ValueError as exc:
        typer.echo(f"Invalid decision parameters:\n{exc}", err=True)
        raise typer.Exit(code=2) from exc

    if json_output:
        typer.echo(report.model_dump_json(indent=2))
    else:
        _echo_peek_decision(report)
    raise typer.Exit(code=EXIT_CODES[report.status])


@app.command("gate")
def release_gate(
    experiment_name: str = typer.Argument(
        "checkout-redesign", help="Experiment identifier being gated in CI."
    ),
    preset: str = typer.Option(
        "checkout_peeking_yellow",
        "--preset",
        help="Preset: checkout_peeking_yellow | broken_pipeline_red | cleared_rollout_green.",
    ),
    mode: Annotated[
        ExecutionMode,
        typer.Option(
            "--mode",
            help="Execution target: sandbox_simulation or live_flagsmith.",
        ),
    ] = ExecutionMode.SANDBOX_SIMULATION,
    fail_on_yellow: bool = typer.Option(
        True,
        "--fail-on-yellow/--allow-yellow",
        help="Exit non-zero when verdict is YELLOW (premature decision risk).",
    ),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON report."),
) -> None:
    """CI Experiment Safety Gate combining Ground-Truth Canary and Peek Guard."""
    if preset not in SCENARIO_PRESETS:
        valid = ", ".join(SCENARIO_PRESETS)
        typer.echo(f"Unknown preset '{preset}'. Choose from: {valid}", err=True)
        raise typer.Exit(code=2)

    chosen = SCENARIO_PRESETS[preset]
    decision_inp = chosen.decision_input.model_copy(update={"experiment_name": experiment_name})
    settings = _load_or_exit() if mode is ExecutionMode.LIVE_FLAGSMITH else None
    report = evaluate_verity_verdict(
        canary_spec=chosen.canary_spec,
        decision_input=decision_inp,
        mode=mode,
        settings=settings,
    )

    if json_output:
        typer.echo(report.model_dump_json(indent=2))
    else:
        _echo_verdict_report(report)

    if report.status is VerificationStatus.GREEN:
        raise typer.Exit(code=0)
    if report.status is VerificationStatus.YELLOW and not fail_on_yellow:
        raise typer.Exit(code=0)
    raise typer.Exit(code=EXIT_CODES[report.status])


def _echo_canary_report(report: CanaryReport) -> None:
    mode_label = (
        "LIVE SELF-HOSTED FLAGSMITH"
        if report.mode is ExecutionMode.LIVE_FLAGSMITH
        else "SANDBOX PIPELINE SIMULATION (OFFLINE)"
    )
    typer.echo(f"Verity Ground-Truth Canary — [{mode_label}]")
    typer.echo("=" * 72)
    typer.echo(f"Status          : {report.status.value}")
    typer.echo(
        f"Feature / Event : {report.spec.feature_name} / '{report.spec.expected_event_name}'"
    )
    typer.echo(f"Fault injection : {report.spec.fault_mode.value}")
    typer.echo(
        f"Events          : {report.events_generated} generated, "
        f"{report.events_accepted} accepted, {report.events_rejected} rejected"
    )
    if report.observed_exposures:
        typer.echo(
            f"Exposures       : expected {report.expected_exposures} | "
            f"observed {report.observed_exposures}"
        )
    if report.observed_attributed_conversions:
        typer.echo(
            f"Conversions     : expected {report.expected_conversions} | "
            f"observed {report.observed_attributed_conversions}"
        )
    for d in report.discrepancies:
        typer.echo(f"\nDiscrepancy [{d.category}]:")
        typer.echo(f"  Expected     : {d.expected}")
        typer.echo(f"  Observed     : {d.observed}")
        typer.echo(f"  Likely cause : {d.likely_cause}")
    typer.echo(f"\nSummary: {report.summary}")


def _echo_peek_decision(report: PeekDecisionReport) -> None:
    typer.echo(f"Verity Peek Guard Decision Check — {report.experiment_name}")
    typer.echo("=" * 72)
    typer.echo(f"Verdict         : {report.status.value} — {report.headline}")
    typer.echo(
        f"Conversion rate : Control {report.control_rate * 100:.2f}% vs "
        f"Treatment {report.treatment_rate * 100:.2f}%"
    )
    if report.sample_progress_pct is not None:
        typer.echo(f"Sample progress : {report.sample_progress_pct:.1f}% of planned horizon")
    else:
        typer.echo("Sample progress : UNKNOWN (no planned sample horizon configured)")
    if report.simulated_unadjusted_fp_rate is not None:
        typer.echo(
            f"Unadjusted peek : ~{report.simulated_unadjusted_fp_rate * 100:.1f}% "
            "simulated A/A policy false-positive risk"
        )
    typer.echo(f"Recommendation  : {report.recommendation}")


def _echo_verdict_report(report: VerityVerdictReport) -> None:
    mode_label = (
        "LIVE SELF-HOSTED FLAGSMITH (SYNTHETIC)"
        if report.mode is ExecutionMode.LIVE_FLAGSMITH
        else "LIVE SELF-HOSTED FLAGSMITH (OBSERVATIONAL)"
        if report.mode is ExecutionMode.OBSERVATIONAL_EVIDENCE
        else "SANDBOX DEMO MODE (OFFLINE)"
    )
    typer.echo(f"VERITY EXPERIMENT GATE — {report.experiment_name} [{mode_label}]")
    typer.echo("=" * 72)
    typer.echo(f"Canary (Pipeline)    : {report.canary.status.value} — {report.canary.summary}")
    typer.echo(
        f"Peek Guard (Decision): {report.peek_guard.status.value} — {report.peek_guard.headline}"
    )
    typer.echo("-" * 72)
    typer.echo(f"VERITY VERDICT       : {report.status.value}")
    typer.echo(f"Headline             : {report.headline}")
    typer.echo(f"Recommendation       : {report.recommendation}")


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
