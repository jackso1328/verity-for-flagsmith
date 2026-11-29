"""Routes for interactive Live Flagsmith connection, discovery, Peek Guard, and Canary."""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Cookie, HTTPException, Query, Response
from pydantic import BaseModel, Field, SecretStr

from verity.canary import (
    CanaryReport,
    CanarySpec,
    inspect_real_experiment_evidence,
    run_live_canary,
)
from verity.config import Settings
from verity.integrations.flagsmith.client import FlagsmithClient
from verity.integrations.flagsmith.discovery import (
    LiveExperimentDataView,
    inspect_live_experiment,
    verify_connection_and_discover,
)
from verity.integrations.flagsmith.errors import FlagsmithError
from verity.integrations.flagsmith.models import (
    ExperimentSummary,
    OrganisationInfo,
    ProjectInfo,
    RedactedEnvironmentInfo,
    WarehouseConnectionInfo,
)
from verity.integrations.flagsmith.parsing import (
    is_production_like_name,
    parse_experiments,
    parse_warehouse_connections,
)
from verity.live_session import (
    SESSION_COOKIE_NAME,
    LiveSessionData,
    LiveSessionStore,
    VerificationRecord,
)
from verity.models import CheckResult, VerificationStatus, aggregate_status
from verity.peek_guard import PeekDecisionReport, evaluate_live_peek_guard

ClientFactory = Callable[[str, SecretStr, str, float], FlagsmithClient]


def default_client_factory(
    base_url: str,
    api_key: SecretStr,
    auth_scheme: str,
    timeout: float,
) -> FlagsmithClient:
    return FlagsmithClient(
        base_url,
        api_key,
        auth_scheme=auth_scheme,
        timeout=timeout,
    )


class LiveConnectRequest(BaseModel):
    use_server_env: bool = False
    api_url: str | None = Field(default=None, max_length=500)
    admin_api_key: SecretStr | None = None
    auth_scheme: Literal["Api-Key", "Token"] = "Api-Key"
    environment_key: SecretStr | None = None
    environment_name: str | None = Field(default=None, max_length=200)


class LiveSelectRequest(BaseModel):
    project_id: int | None = None
    environment_id: int | None = None
    manual_environment_key: SecretStr | None = None
    manual_environment_name: str | None = Field(default=None, max_length=200)
    experiment_id: int | None = None
    metric_id: int | None = None
    treatment_key: str | None = Field(default=None, max_length=120)


class LiveCanaryGuardedRequest(BaseModel):
    spec: CanarySpec = CanarySpec()
    confirm_synthetic_ingestion: bool = False
    confirm_non_production_target: bool = False


class LivePeekEvaluateRequest(BaseModel):
    planned_n_per_arm: int = Field(ge=10, le=50_000_000)
    looks_performed: int = Field(ge=1, le=1000)
    nominal_alpha: float = Field(default=0.05, gt=0.0, lt=1.0)
    simulations: int = Field(default=2000, ge=200, le=50_000)
    seed: int = 42


class LiveSessionStateResponse(BaseModel):
    """Sanitized session snapshot returned to the browser. Never contains API keys."""

    connected: bool
    server_env_available: bool
    api_url: str | None = None
    auth_scheme: str | None = None
    connection_status: VerificationStatus = VerificationStatus.UNKNOWN
    connection_checks: list[CheckResult] = Field(default_factory=list)
    organisations: list[OrganisationInfo] = Field(default_factory=list)
    projects: list[ProjectInfo] = Field(default_factory=list)
    environments: list[RedactedEnvironmentInfo] = Field(default_factory=list)
    warehouses: list[WarehouseConnectionInfo] = Field(default_factory=list)
    experiments: list[ExperimentSummary] = Field(default_factory=list)
    selected_project_id: int | None = None
    selected_environment_id: int | None = None
    selected_environment_name: str | None = None
    selected_environment_is_production: bool = False
    has_selected_environment_key: bool = False
    selected_experiment_id: int | None = None
    selected_metric_id: int | None = None
    selected_treatment_key: str | None = None
    verification_records: list[VerificationRecord] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class LiveWorkspaceOverviewResponse(BaseModel):
    session: LiveSessionStateResponse
    selected_experiment_data: LiveExperimentDataView | None = None
    peek_decision: PeekDecisionReport | None = None
    latest_canary_report: CanaryReport | None = None
    latest_observational_report: CanaryReport | None = None
    verification_records: list[VerificationRecord] = Field(default_factory=list)
    overall_status: VerificationStatus
    headline: str
    explanation: str
    recommendation: str
    passed_checks: list[str] = Field(default_factory=list)
    failed_checks: list[str] = Field(default_factory=list)
    warning_checks: list[str] = Field(default_factory=list)
    unknown_checks: list[str] = Field(default_factory=list)
    checks: list[CheckResult]


def _serialize_session(
    session: LiveSessionData | None,
    settings: Settings,
) -> LiveSessionStateResponse:
    env_avail = len(settings.missing_for_flagsmith()) == 0
    if session is None:
        return LiveSessionStateResponse(
            connected=False,
            server_env_available=env_avail,
        )
    env_name = session.selected_environment_name or ""
    return LiveSessionStateResponse(
        connected=True,
        server_env_available=env_avail,
        api_url=session.api_url,
        auth_scheme=session.auth_scheme,
        connection_status=session.connection_status,
        connection_checks=session.connection_checks,
        organisations=session.organisations,
        projects=session.projects,
        environments=session.environments,
        warehouses=session.warehouses,
        experiments=session.experiments,
        selected_project_id=session.selected_project_id,
        selected_environment_id=session.selected_environment_id,
        selected_environment_name=session.selected_environment_name,
        selected_environment_is_production=(
            is_production_like_name(env_name) if env_name else False
        ),
        has_selected_environment_key=session.selected_environment_key is not None,
        selected_experiment_id=session.selected_experiment_id,
        selected_metric_id=session.selected_metric_id,
        selected_treatment_key=session.selected_treatment_key,
        verification_records=session.verification_records_list(),
        limitations=session.limitations,
    )


def _validate_http_url(raw_url: str | None) -> str:
    if not raw_url or not raw_url.strip():
        raise HTTPException(status_code=400, detail="Flagsmith API base URL is required.")
    cleaned = raw_url.strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise HTTPException(
            status_code=400,
            detail="Flagsmith API base URL must start with http:// or https://.",
        )
    if parsed.username or parsed.password:
        raise HTTPException(
            status_code=400,
            detail="Flagsmith API base URL must not embed credentials.",
        )
    return cleaned


def _scrub_session_secrets(text: str, session: LiveSessionData) -> str:
    """Guarantee no secret from the session can ever appear in an error string."""
    cleaned = text.replace(session.admin_api_key.get_secret_value(), "<redacted>")
    if session.selected_environment_key is not None:
        cleaned = cleaned.replace(
            session.selected_environment_key.get_secret_value(), "<redacted-env-key>"
        )
    for sec in session.env_keys_by_id.values():
        val = sec.get_secret_value()
        if val:
            cleaned = cleaned.replace(val, "<redacted-env-key>")
    return cleaned


def build_live_router(
    settings: Settings,
    session_store: LiveSessionStore,
    client_factory: ClientFactory = default_client_factory,
    ingest_transport: httpx.BaseTransport | None = None,
    mgmt_transport: httpx.BaseTransport | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/live", tags=["live"])

    @router.get("/session", response_model=LiveSessionStateResponse)
    def get_live_session(
        verity_live_session: str | None = Cookie(default=None),
    ) -> LiveSessionStateResponse:
        session = session_store.get(verity_live_session)
        return _serialize_session(session, settings)

    @router.post("/connect", response_model=LiveSessionStateResponse)
    def connect_live_flagsmith(
        req: LiveConnectRequest,
        response: Response,
        verity_live_session: str | None = Cookie(default=None),
    ) -> LiveSessionStateResponse:
        if req.use_server_env:
            missing = settings.missing_for_flagsmith()
            if missing:
                missing_str = ", ".join(missing)
                raise HTTPException(
                    status_code=400,
                    detail=f"Server .env configuration is incomplete (missing: {missing_str}).",
                )
            assert settings.flagsmith_api_url is not None
            assert settings.flagsmith_admin_api_key is not None
            api_url = _validate_http_url(settings.flagsmith_api_url)
            admin_key = settings.flagsmith_admin_api_key
            scheme: Literal["Api-Key", "Token"] = settings.flagsmith_auth_scheme
            initial_env_key = settings.flagsmith_environment_key
            initial_env_name: str | None = req.environment_name or "Configured Environment"
        else:
            api_url = _validate_http_url(req.api_url)
            if req.admin_api_key is None or not req.admin_api_key.get_secret_value().strip():
                raise HTTPException(
                    status_code=400,
                    detail="Organisation Management API credential is required.",
                )
            admin_key = SecretStr(req.admin_api_key.get_secret_value().strip())
            scheme = req.auth_scheme
            raw_env_k = (
                req.environment_key.get_secret_value().strip() if req.environment_key else ""
            )
            initial_env_key = SecretStr(raw_env_k) if raw_env_k else None
            initial_env_name = req.environment_name.strip() if req.environment_name else None

        with client_factory(
            api_url,
            admin_key,
            scheme,
            settings.flagsmith_request_timeout_seconds,
        ) as client:
            checks, overall_status, disc, warehouses, experiments = verify_connection_and_discover(
                client,
                initial_env_key.get_secret_value() if initial_env_key else None,
            )

        env_keys_map = {e.id: SecretStr(e.api_key) for e in disc.environments}
        selected_env_id: int | None = None
        selected_proj_id: int | None = disc.projects[0].id if len(disc.projects) == 1 else None
        selected_env_secret = initial_env_key
        selected_env_label = initial_env_name

        if initial_env_key is not None:
            raw_supplied = initial_env_key.get_secret_value()
            matched = next((e for e in disc.environments if e.api_key == raw_supplied), None)
            if matched is not None:
                selected_env_id = matched.id
                selected_env_label = matched.name
                selected_proj_id = matched.project or selected_proj_id
            elif not selected_env_label:
                selected_env_label = "Manual Environment"
        elif len(disc.environments) == 1:
            only_env = disc.environments[0]
            selected_env_id = only_env.id
            selected_env_secret = SecretStr(only_env.api_key)
            selected_env_label = only_env.name
            selected_proj_id = only_env.project or selected_proj_id

        selected_exp_id = experiments[0].id if len(experiments) == 1 else None

        auth_check = next((c for c in checks if c.name == "authentication_accepted"), None)
        if auth_check is None or auth_check.status is not VerificationStatus.GREEN:
            return LiveSessionStateResponse(
                connected=False,
                server_env_available=len(settings.missing_for_flagsmith()) == 0,
                api_url=api_url,
                auth_scheme=scheme,
                connection_status=overall_status,
                connection_checks=checks,
                limitations=disc.limitations,
            )

        session_data = LiveSessionData(
            session_id="",
            api_url=api_url,
            admin_api_key=admin_key,
            auth_scheme=scheme,
            timeout_seconds=settings.flagsmith_request_timeout_seconds,
            env_keys_by_id=env_keys_map,
            selected_environment_key=selected_env_secret,
            selected_environment_name=selected_env_label,
            selected_project_id=selected_proj_id,
            selected_environment_id=selected_env_id,
            selected_experiment_id=selected_exp_id,
            connection_status=overall_status,
            connection_checks=checks,
            organisations=disc.organisations,
            projects=disc.projects,
            environments=disc.redacted_environments,
            warehouses=warehouses,
            experiments=experiments,
            limitations=disc.limitations,
        )
        new_sid = session_store.create_or_replace(verity_live_session, session_data)
        response.set_cookie(
            key=SESSION_COOKIE_NAME,
            value=new_sid,
            httponly=True,
            samesite="lax",
            max_age=7200,
        )
        return _serialize_session(session_data, settings)

    @router.delete("/session", response_model=LiveSessionStateResponse)
    def disconnect_live_session(
        response: Response,
        verity_live_session: str | None = Cookie(default=None),
    ) -> LiveSessionStateResponse:
        session_store.delete(verity_live_session)
        response.delete_cookie(key=SESSION_COOKIE_NAME)
        return _serialize_session(None, settings)

    @router.post("/select", response_model=LiveSessionStateResponse)
    def select_live_resources(
        req: LiveSelectRequest,
        verity_live_session: str | None = Cookie(default=None),
    ) -> LiveSessionStateResponse:
        session = session_store.get(verity_live_session)
        if session is None:
            raise HTTPException(
                status_code=401,
                detail="No active Live Flagsmith session (expired or disconnected).",
            )

        if req.project_id is not None and req.project_id != session.selected_project_id:
            session.selected_project_id = req.project_id
            session.invalidate_for_environment_change("Selected Flagsmith project changed.")

        env_changed = False
        if req.environment_id is not None:
            secret_key = session.env_keys_by_id.get(req.environment_id)
            if secret_key is None:
                raise HTTPException(
                    status_code=400,
                    detail="Selected environment ID is not in the discovered session list.",
                )
            if session.selected_environment_id != req.environment_id:
                env_changed = True
            session.selected_environment_id = req.environment_id
            session.selected_environment_key = secret_key
            matched_meta = next(
                (e for e in session.environments if e.id == req.environment_id), None
            )
            session.selected_environment_name = (
                matched_meta.name if matched_meta else f"Environment #{req.environment_id}"
            )
            if matched_meta and matched_meta.project is not None:
                session.selected_project_id = matched_meta.project
        elif (
            req.manual_environment_key is not None
            and req.manual_environment_key.get_secret_value().strip()
        ):
            session.selected_environment_id = None
            session.selected_environment_key = SecretStr(
                req.manual_environment_key.get_secret_value().strip()
            )
            session.selected_environment_name = (
                req.manual_environment_name.strip()
                if req.manual_environment_name and req.manual_environment_name.strip()
                else "Manual Environment"
            )
            env_changed = True

        if env_changed and session.selected_environment_key is not None:
            session.invalidate_for_environment_change(
                f"Target environment changed to '{session.selected_environment_name}'."
            )
            session.selected_metric_id = None
            session.selected_treatment_key = None
            raw_env_key = session.selected_environment_key.get_secret_value()
            with client_factory(
                session.api_url,
                session.admin_api_key,
                session.auth_scheme,
                session.timeout_seconds,
            ) as client:
                try:
                    wh_items = client.get_paginated_list(
                        f"/api/v1/environments/{raw_env_key}/warehouse-connections/",
                        what="warehouse connections",
                    )
                    session.warehouses = parse_warehouse_connections(wh_items)
                    exp_items = client.get_paginated_list(
                        f"/api/v1/environments/{raw_env_key}/experiments/",
                        what="experiments",
                    )
                    session.experiments = parse_experiments(exp_items)
                except FlagsmithError as exc:
                    safe_msg = _scrub_session_secrets(str(exc), session)
                    raise HTTPException(
                        status_code=400,
                        detail=f"Could not read selected environment from Flagsmith: {safe_msg}",
                    ) from exc
            session.selected_experiment_id = (
                session.experiments[0].id if len(session.experiments) == 1 else None
            )

        if req.experiment_id is not None and req.experiment_id != session.selected_experiment_id:
            session.selected_experiment_id = req.experiment_id
            session.selected_metric_id = None
            session.selected_treatment_key = None
            session.invalidate_for_experiment_or_metric_change(
                f"Selected experiment changed to #{req.experiment_id}."
            )

        if req.metric_id is not None and req.metric_id != session.selected_metric_id:
            session.selected_metric_id = req.metric_id
            session.invalidate_for_experiment_or_metric_change(
                f"Selected metric changed to #{req.metric_id}."
            )

        if (
            req.treatment_key is not None
            and req.treatment_key.strip()
            and req.treatment_key.strip() != session.selected_treatment_key
        ):
            session.selected_treatment_key = req.treatment_key.strip()
            session.invalidate_for_experiment_or_metric_change(
                f"Selected treatment variant changed to '{session.selected_treatment_key}'."
            )

        return _serialize_session(session, settings)

    @router.get("/experiments/{experiment_id}", response_model=LiveExperimentDataView)
    def get_live_experiment_detail(
        experiment_id: int,
        metric_id: int | None = Query(default=None),
        treatment_key: str | None = Query(default=None),
        verity_live_session: str | None = Cookie(default=None),
    ) -> LiveExperimentDataView:
        session = session_store.get(verity_live_session)
        if session is None or session.selected_environment_key is None:
            raise HTTPException(
                status_code=401,
                detail="Connect Flagsmith and select an environment first.",
            )
        wh_id = session.warehouses[0].id if session.warehouses else None
        eff_metric_id = metric_id if metric_id is not None else session.selected_metric_id
        eff_trt = treatment_key if treatment_key is not None else session.selected_treatment_key

        with client_factory(
            session.api_url,
            session.admin_api_key,
            session.auth_scheme,
            session.timeout_seconds,
        ) as client:
            try:
                view = inspect_live_experiment(
                    client,
                    session.selected_environment_key.get_secret_value(),
                    experiment_id,
                    selected_metric_id=eff_metric_id,
                    selected_treatment_key=eff_trt,
                    warehouse_connection_id=wh_id,
                )
            except FlagsmithError as exc:
                safe_msg = _scrub_session_secrets(str(exc), session)
                raise HTTPException(
                    status_code=400,
                    detail=f"Failed to retrieve experiment #{experiment_id}: {safe_msg}",
                ) from exc

        if session.selected_experiment_id == experiment_id:
            if session.selected_metric_id is None and view.selected_metric_id is not None:
                session.selected_metric_id = view.selected_metric_id
            if session.selected_treatment_key is None and view.selected_treatment_key is not None:
                session.selected_treatment_key = view.selected_treatment_key
        return view

    @router.post("/canary/inspect", response_model=CanaryReport)
    def run_live_experiment_evidence_inspection(
        verity_live_session: str | None = Cookie(default=None),
    ) -> CanaryReport:
        """Mode 2: Read-only inspection of actual experiment and warehouse evidence."""
        session = session_store.get(verity_live_session)
        if session is None or session.selected_environment_key is None:
            raise HTTPException(
                status_code=401,
                detail="Connect Flagsmith and select an environment first.",
            )
        if session.selected_experiment_id is None:
            raise HTTPException(
                status_code=400,
                detail="Select an experiment before inspecting live experiment evidence.",
            )

        wh_id = session.warehouses[0].id if session.warehouses else None
        with client_factory(
            session.api_url,
            session.admin_api_key,
            session.auth_scheme,
            session.timeout_seconds,
        ) as client:
            try:
                exp_view = inspect_live_experiment(
                    client,
                    session.selected_environment_key.get_secret_value(),
                    session.selected_experiment_id,
                    selected_metric_id=session.selected_metric_id,
                    selected_treatment_key=session.selected_treatment_key,
                    warehouse_connection_id=wh_id,
                )
            except FlagsmithError as exc:
                safe_msg = _scrub_session_secrets(str(exc), session)
                exp_id = session.selected_experiment_id
                raise HTTPException(
                    status_code=400,
                    detail=f"Could not inspect experiment #{exp_id}: {safe_msg}",
                ) from exc

        report = inspect_real_experiment_evidence(
            exp_view,
            session.warehouses,
            environment_name=session.selected_environment_name,
        )
        session.latest_observational_report = report
        session.canary_observational_record = VerificationRecord(
            verification_type="canary_observational",
            project_id=session.selected_project_id,
            environment_id=session.selected_environment_id,
            environment_name=session.selected_environment_name,
            experiment_id=exp_view.experiment_id,
            experiment_name=exp_view.name,
            metric_id=exp_view.selected_metric_id,
            metric_name=(
                exp_view.selected_metric.metric_name if exp_view.selected_metric else None
            ),
            treatment_key=exp_view.selected_treatment_key,
            execution_mode=report.mode.value,
            checks=report.checks,
            evidence_summary=report.summary,
            status=report.status,
            limitations=report.limitations,
            stale=False,
        )
        return report

    @router.post("/peek/evaluate", response_model=PeekDecisionReport)
    def run_live_peek_guard_evaluation(
        req: LivePeekEvaluateRequest,
        verity_live_session: str | None = Cookie(default=None),
    ) -> PeekDecisionReport:
        """Evaluate Peek Guard on validated live Flagsmith experiment counts + user policy."""
        session = session_store.get(verity_live_session)
        if session is None or session.selected_environment_key is None:
            raise HTTPException(
                status_code=401,
                detail="Connect Flagsmith and select an environment first.",
            )
        if session.selected_experiment_id is None:
            raise HTTPException(
                status_code=400,
                detail="Select a live Flagsmith experiment before running live Peek Guard.",
            )

        wh_id = session.warehouses[0].id if session.warehouses else None
        with client_factory(
            session.api_url,
            session.admin_api_key,
            session.auth_scheme,
            session.timeout_seconds,
        ) as client:
            try:
                exp_view = inspect_live_experiment(
                    client,
                    session.selected_environment_key.get_secret_value(),
                    session.selected_experiment_id,
                    selected_metric_id=session.selected_metric_id,
                    selected_treatment_key=session.selected_treatment_key,
                    warehouse_connection_id=wh_id,
                )
            except FlagsmithError as exc:
                safe_msg = _scrub_session_secrets(str(exc), session)
                raise HTTPException(
                    status_code=400,
                    detail=f"Failed to read live experiment: {safe_msg}",
                ) from exc

        if not exp_view.results_accessible:
            raise HTTPException(
                status_code=400,
                detail=(
                    exp_view.results_unavailable_reason
                    or "Experiment results not accessible in Flagsmith."
                ),
            )

        try:
            report = evaluate_live_peek_guard(
                exp_view,
                planned_n_per_arm=req.planned_n_per_arm,
                looks_performed=req.looks_performed,
                nominal_alpha=req.nominal_alpha,
                simulations=req.simulations,
                seed=req.seed,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        session.latest_peek_report = report
        session.peek_guard_record = VerificationRecord(
            verification_type="peek_guard",
            project_id=session.selected_project_id,
            environment_id=session.selected_environment_id,
            environment_name=session.selected_environment_name,
            experiment_id=exp_view.experiment_id,
            experiment_name=exp_view.name,
            metric_id=exp_view.selected_metric_id,
            metric_name=(
                exp_view.selected_metric.metric_name if exp_view.selected_metric else None
            ),
            treatment_key=exp_view.selected_treatment_key,
            execution_mode="live_flagsmith",
            checks=report.checks,
            evidence_summary=f"{report.headline} — {report.recommendation}",
            status=report.status,
            limitations=report.limitations,
            stale=False,
        )
        return report

    @router.post("/canary/run", response_model=CanaryReport)
    def run_guarded_live_canary(
        req: LiveCanaryGuardedRequest,
        verity_live_session: str | None = Cookie(default=None),
    ) -> CanaryReport:
        """Mode 1: Submit synthetic telemetry to an explicitly confirmed non-production target."""
        session = session_store.get(verity_live_session)
        if session is None or session.selected_environment_key is None:
            raise HTTPException(
                status_code=401,
                detail="Connect Flagsmith and select a non-production environment first.",
            )

        env_name = session.selected_environment_name or "Selected Environment"
        if is_production_like_name(env_name):
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Safety block: environment '{env_name}' appears to be a Production "
                    "environment. Switch to an explicitly designated non-production testing "
                    "environment (e.g. Development or Canary) before sending synthetic events."
                ),
            )

        if not req.confirm_synthetic_ingestion or not req.confirm_non_production_target:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Explicit user confirmation is required: you must confirm both that "
                    "synthetic telemetry will be submitted and that the target environment "
                    "is a non-production testing environment."
                ),
            )

        temp_settings = Settings(
            _env_file=None,
            flagsmith_api_url=session.api_url,
            flagsmith_admin_api_key=session.admin_api_key,
            flagsmith_auth_scheme=session.auth_scheme,
            flagsmith_environment_key=session.selected_environment_key,
            flagsmith_request_timeout_seconds=session.timeout_seconds,
        )
        report = run_live_canary(
            temp_settings,
            req.spec,
            environment_name=env_name,
            ingest_transport=ingest_transport,
            mgmt_transport=mgmt_transport,
        )
        session.latest_canary_report = report
        session.canary_synthetic_record = VerificationRecord(
            verification_type="canary_synthetic",
            project_id=session.selected_project_id,
            environment_id=session.selected_environment_id,
            environment_name=env_name,
            experiment_id=session.selected_experiment_id,
            experiment_name=req.spec.experiment_name,
            execution_mode=report.mode.value,
            checks=report.checks,
            evidence_summary=report.summary,
            status=report.status,
            limitations=report.limitations,
            stale=False,
        )
        return report

    @router.get("/overview", response_model=LiveWorkspaceOverviewResponse)
    def get_live_overview(
        verity_live_session: str | None = Cookie(default=None),
    ) -> LiveWorkspaceOverviewResponse:
        session = session_store.get(verity_live_session)
        if session is None:
            raise HTTPException(status_code=401, detail="No active Live Flagsmith session.")

        checks: list[CheckResult] = list(session.connection_checks)
        exp_view: LiveExperimentDataView | None = None
        peek_report: PeekDecisionReport | None = None

        if session.selected_environment_key is None:
            checks.append(
                CheckResult(
                    name="live_environment_selected",
                    status=VerificationStatus.UNKNOWN,
                    summary="No Flagsmith environment is selected yet.",
                )
            )
        elif session.selected_experiment_id is not None:
            wh_id = session.warehouses[0].id if session.warehouses else None
            with client_factory(
                session.api_url,
                session.admin_api_key,
                session.auth_scheme,
                session.timeout_seconds,
            ) as client:
                try:
                    exp_view = inspect_live_experiment(
                        client,
                        session.selected_environment_key.get_secret_value(),
                        session.selected_experiment_id,
                        selected_metric_id=session.selected_metric_id,
                        selected_treatment_key=session.selected_treatment_key,
                        warehouse_connection_id=wh_id,
                    )
                except FlagsmithError as exc:
                    safe_msg = _scrub_session_secrets(str(exc), session)
                    exp_id = session.selected_experiment_id
                    checks.append(
                        CheckResult(
                            name="live_experiment_results",
                            status=VerificationStatus.UNKNOWN,
                            summary=f"Could not read selected experiment #{exp_id}: {safe_msg}",
                        )
                    )

            if exp_view is not None:
                if session.selected_metric_id is None and exp_view.selected_metric_id is not None:
                    session.selected_metric_id = exp_view.selected_metric_id
                if (
                    session.selected_treatment_key is None
                    and exp_view.selected_treatment_key is not None
                ):
                    session.selected_treatment_key = exp_view.selected_treatment_key

                # Peek Guard pillar: use non-stale session record if valid, else policy-free check!
                active_peek_rec = session.peek_guard_record
                if (
                    active_peek_rec is not None
                    and not active_peek_rec.stale
                    and active_peek_rec.experiment_id == exp_view.experiment_id
                    and active_peek_rec.metric_id == exp_view.selected_metric_id
                    and session.latest_peek_report is not None
                ):
                    peek_report = session.latest_peek_report
                    checks.extend(peek_report.checks)
                elif not exp_view.results_accessible:
                    checks.append(
                        CheckResult(
                            name="live_experiment_results",
                            status=VerificationStatus.UNKNOWN,
                            summary=(
                                exp_view.results_unavailable_reason
                                or "Experiment results not accessible."
                            ),
                        )
                    )
                elif (
                    exp_view.selected_metric is None
                    or not exp_view.selected_metric.peek_guard_compatible
                ):
                    incompat_msg = (
                        exp_view.selected_metric.compatibility_explanation
                        if exp_view.selected_metric is not None
                        else "No compatible occurrence metric is attached to this experiment."
                    )
                    checks.append(
                        CheckResult(
                            name="peek_metric_compatibility",
                            status=VerificationStatus.UNKNOWN,
                            summary=incompat_msg,
                        )
                    )
                else:
                    # Results exist and metric is compatible, but user hasn't supplied policy yet
                    # (or previous policy evaluation became stale after selection change).
                    peek_report = evaluate_live_peek_guard(exp_view)
                    if active_peek_rec is not None and active_peek_rec.stale:
                        checks.append(
                            CheckResult(
                                name="peek_session_staleness",
                                status=VerificationStatus.YELLOW,
                                summary=(
                                    f"Previous Peek Guard evaluation was marked stale "
                                    f"({active_peek_rec.stale_reason}); re-evaluate on Peek Guard."
                                ),
                                required=False,
                            )
                        )
                    checks.extend(peek_report.checks)
        else:
            checks.append(
                CheckResult(
                    name="live_experiment_selected",
                    status=VerificationStatus.UNKNOWN,
                    summary=(
                        "No experiment is selected in this environment "
                        f"({len(session.experiments)} experiment(s) discovered)."
                    ),
                )
            )

        # Pipeline / Canary pillar: use non-stale session verification records!
        obs_rec = session.canary_observational_record
        syn_rec = session.canary_synthetic_record
        active_obs = (
            obs_rec
            if obs_rec is not None
            and not obs_rec.stale
            and obs_rec.experiment_id == session.selected_experiment_id
            else None
        )
        active_syn = syn_rec if syn_rec is not None and not syn_rec.stale else None

        if active_obs is not None:
            checks.extend(active_obs.checks)
            if active_syn is not None:
                syn_env = active_syn.environment_name
                checks.append(
                    CheckResult(
                        name="live_synthetic_canary_record",
                        status=active_syn.status,
                        summary=f"Synthetic Canary ({syn_env}): {active_syn.evidence_summary}",
                        required=False,
                    )
                )
        elif active_syn is not None:
            checks.extend(active_syn.checks)
        else:
            stale_notes = [
                f"{r.verification_type} invalidated ({r.stale_reason})"
                for r in (obs_rec, syn_rec)
                if r is not None and r.stale
            ]
            stale_suffix = f" Note: {'; '.join(stale_notes)}." if stale_notes else ""
            checks.append(
                CheckResult(
                    name="live_canary_attribution",
                    status=VerificationStatus.UNKNOWN,
                    summary=(
                        "Pipeline telemetry verification has not been executed for the current "
                        "selection. Run Mode 2 (Inspect real experiment evidence) or Mode 1 "
                        f"(Guarded synthetic Canary in a non-production environment).{stale_suffix}"
                    ),
                )
            )

        overall = aggregate_status(c.effective_status for c in checks)
        passed = [c.name for c in checks if c.status is VerificationStatus.GREEN]
        failed = [c.name for c in checks if c.status is VerificationStatus.RED]
        warnings = [c.name for c in checks if c.status is VerificationStatus.YELLOW]
        unknowns = [c.name for c in checks if c.status is VerificationStatus.UNKNOWN]

        if overall is VerificationStatus.RED:
            headline = "BLOCKED — Live Flagsmith pipeline, warehouse, or SRM check failed"
            explanation = (
                f"Material failure detected in {', '.join(failed)}. "
                "Do not rely on this experiment readout until the failure is resolved."
            )
            recommendation = "Inspect the failed check(s) below before acting on results."
        elif overall is VerificationStatus.GREEN:
            headline = "VERIFIED — Live experiment evidence and stopping policy checks passed"
            explanation = (
                f"All {len(passed)} required checks passed with live Flagsmith evidence and "
                "your configured Peek Guard stopping policy."
            )
            recommendation = (
                "Review the provenance and assumptions below, then make your rollout decision in "
                "Flagsmith (Verity never modifies feature flags)."
            )
        elif overall is VerificationStatus.YELLOW:
            headline = "PARTIAL VERIFICATION — Live warnings or incomplete attribution/horizon"
            explanation = (
                f"{len(passed)} check(s) passed, {len(warnings)} reported warnings "
                f"({', '.join(warnings)})."
            )
            recommendation = (
                peek_report.recommendation
                if peek_report is not None and peek_report.status is VerificationStatus.YELLOW
                else "Inspect YELLOW checks below; partial evidence is not a full verification."
            )
        elif exp_view is not None and not exp_view.results_accessible:
            headline = "CONNECTED (UNVERIFIED) — Experiment results not accessible yet"
            explanation = (
                exp_view.results_unavailable_reason
                or "Connected to Flagsmith, but computed statistical counts are not available."
            )
            recommendation = (
                "Ensure warehouse events are flowing and trigger an experiment results refresh "
                "in Flagsmith, or inspect pipeline readiness on Ground-Truth Canary."
            )
        elif session.selected_experiment_id is None:
            env_desc = session.selected_environment_name or "no environment selected"
            headline = "CONNECTED (UNVERIFIED) — Select or create an experiment"
            explanation = (
                f"Connected to {session.api_url} ({env_desc}; {len(session.experiments)} "
                "experiment(s) discovered). Connection alone is not experiment verification."
            )
            recommendation = (
                "Select an experiment on the Experiments page or run a guarded Canary check "
                "in a dedicated non-production test environment."
            )
        else:
            headline = "CONNECTED (INCOMPLETE EVIDENCE) — Pipeline or stopping policy unverified"
            explanation = (
                f"{len(passed)} check(s) passed, while {len(unknowns)} required check(s) remain "
                f"UNKNOWN ({', '.join(unknowns)}). Missing evidence never produces GREEN."
            )
            recommendation = (
                "Run Mode 2 (Real experiment evidence inspection) on Ground-Truth Canary and "
                "supply your planned sample horizon & look schedule on Peek Guard."
            )

        return LiveWorkspaceOverviewResponse(
            session=_serialize_session(session, settings),
            selected_experiment_data=exp_view,
            peek_decision=peek_report,
            latest_canary_report=(
                session.latest_canary_report if syn_rec is not None and not syn_rec.stale else None
            ),
            latest_observational_report=(
                session.latest_observational_report if active_obs is not None else None
            ),
            verification_records=session.verification_records_list(),
            overall_status=overall,
            headline=headline,
            explanation=explanation,
            recommendation=recommendation,
            passed_checks=passed,
            failed_checks=failed,
            warning_checks=warnings,
            unknown_checks=unknowns,
            checks=checks,
        )

    return router
