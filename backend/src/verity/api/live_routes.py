"""Routes for interactive Live Flagsmith connection, discovery, and guarded Canary execution."""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Cookie, HTTPException, Response
from pydantic import BaseModel, Field, SecretStr

from verity.canary import CanaryReport, CanarySpec, run_live_canary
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
)
from verity.models import CheckResult, VerificationStatus, aggregate_status
from verity.peek_guard import (
    ExperimentDecisionInput,
    PeekDecisionReport,
    evaluate_experiment_decision,
)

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
    api_url: str | None = None
    admin_api_key: SecretStr | None = None
    auth_scheme: Literal["Api-Key", "Token"] = "Api-Key"
    environment_key: SecretStr | None = None
    environment_name: str | None = None


class LiveSelectRequest(BaseModel):
    project_id: int | None = None
    environment_id: int | None = None
    manual_environment_key: SecretStr | None = None
    manual_environment_name: str | None = None
    experiment_id: int | None = None


class LiveCanaryGuardedRequest(BaseModel):
    spec: CanarySpec = CanarySpec()
    confirm_synthetic_ingestion: bool = False
    confirm_non_production_target: bool = False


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
    limitations: list[str] = Field(default_factory=list)


class LiveWorkspaceOverviewResponse(BaseModel):
    session: LiveSessionStateResponse
    selected_experiment_data: LiveExperimentDataView | None = None
    peek_decision: PeekDecisionReport | None = None
    overall_status: VerificationStatus
    headline: str
    explanation: str
    recommendation: str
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
        limitations=session.limitations,
    )


def _validate_http_url(raw_url: str | None) -> str:
    if not raw_url or not raw_url.strip():
        raise HTTPException(
            status_code=400, detail="Flagsmith API base URL is required."
        )
    cleaned = raw_url.strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise HTTPException(
            status_code=400,
            detail="Flagsmith API base URL must start with http:// or https://.",
        )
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
            api_url = settings.flagsmith_api_url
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
            checks, overall_status, disc, warehouses, experiments = (
                verify_connection_and_discover(
                    client,
                    initial_env_key.get_secret_value() if initial_env_key else None,
                )
            )

        # Match supplied environment key against discovered environments if present.
        env_keys_map = {e.id: SecretStr(e.api_key) for e in disc.environments}
        selected_env_id: int | None = None
        selected_proj_id: int | None = (
            disc.projects[0].id if len(disc.projects) == 1 else None
        )
        selected_env_secret = initial_env_key
        selected_env_label = initial_env_name

        if initial_env_key is not None:
            raw_supplied = initial_env_key.get_secret_value()
            matched = next(
                (e for e in disc.environments if e.api_key == raw_supplied), None
            )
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

        # Only create an authenticated session if API reached & auth accepted!
        auth_check = next(
            (c for c in checks if c.name == "authentication_accepted"), None
        )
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
                status_code=401, detail="No active Live Flagsmith session."
            )

        if req.project_id is not None:
            session.selected_project_id = req.project_id

        env_changed = False
        if req.environment_id is not None:
            secret_key = session.env_keys_by_id.get(req.environment_id)
            if secret_key is None:
                raise HTTPException(
                    status_code=400,
                    detail="Selected environment ID is not in the discovered session list.",
                )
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
            env_changed = True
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
            raw_env_key = session.selected_environment_key.get_secret_value()
            with client_factory(
                session.api_url,
                session.admin_api_key,
                session.auth_scheme,
                session.timeout_seconds,
            ) as client:
                try:
                    session.warehouses = parse_warehouse_connections(
                        client.get_json(
                            f"/api/v1/environments/{raw_env_key}/warehouse-connections/"
                        )
                    )
                    session.experiments = parse_experiments(
                        client.get_json(
                            f"/api/v1/environments/{raw_env_key}/experiments/"
                        )
                    )
                except FlagsmithError as exc:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Could not read selected environment from Flagsmith: {exc}",
                    ) from exc
            session.selected_experiment_id = (
                session.experiments[0].id if len(session.experiments) == 1 else None
            )

        if req.experiment_id is not None:
            session.selected_experiment_id = req.experiment_id

        return _serialize_session(session, settings)

    @router.get("/experiments/{experiment_id}", response_model=LiveExperimentDataView)
    def get_live_experiment_detail(
        experiment_id: int,
        verity_live_session: str | None = Cookie(default=None),
    ) -> LiveExperimentDataView:
        session = session_store.get(verity_live_session)
        if session is None or session.selected_environment_key is None:
            raise HTTPException(
                status_code=401,
                detail="Connect Flagsmith and select an environment first.",
            )
        with client_factory(
            session.api_url,
            session.admin_api_key,
            session.auth_scheme,
            session.timeout_seconds,
        ) as client:
            try:
                return inspect_live_experiment(
                    client,
                    session.selected_environment_key.get_secret_value(),
                    experiment_id,
                )
            except FlagsmithError as exc:
                raise HTTPException(
                    status_code=400,
                    detail=f"Failed to retrieve experiment #{experiment_id}: {exc}",
                ) from exc

    @router.get("/overview", response_model=LiveWorkspaceOverviewResponse)
    def get_live_overview(
        verity_live_session: str | None = Cookie(default=None),
    ) -> LiveWorkspaceOverviewResponse:
        session = session_store.get(verity_live_session)
        if session is None:
            raise HTTPException(
                status_code=401, detail="No active Live Flagsmith session."
            )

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
                    )
                except FlagsmithError as exc:
                    exp_id = session.selected_experiment_id
                    checks.append(
                        CheckResult(
                            name="live_experiment_results",
                            status=VerificationStatus.UNKNOWN,
                            summary=f"Could not read selected experiment #{exp_id}: {exc}",
                        )
                    )

            if exp_view is not None:
                if exp_view.results_accessible and exp_view.can_populate_peek_guard:
                    assert exp_view.mapped_control_visitors is not None
                    assert exp_view.mapped_control_conversions is not None
                    assert exp_view.mapped_treatment_visitors is not None
                    assert exp_view.mapped_treatment_conversions is not None
                    peek_report = evaluate_experiment_decision(
                        ExperimentDecisionInput(
                            experiment_name=exp_view.name,
                            control_visitors=exp_view.mapped_control_visitors,
                            control_conversions=exp_view.mapped_control_conversions,
                            treatment_visitors=exp_view.mapped_treatment_visitors,
                            treatment_conversions=exp_view.mapped_treatment_conversions,
                            planned_n_per_arm=max(
                                1000,
                                exp_view.mapped_control_visitors,
                                exp_view.mapped_treatment_visitors,
                            ),
                            looks_performed=5,
                            reported_win_probability=exp_view.mapped_reported_win_prob,
                            simulations=1000,
                        )
                    )
                    checks.extend(peek_report.checks)
                else:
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
        else:
            checks.append(
                CheckResult(
                    name="live_experiment_selected",
                    status=VerificationStatus.YELLOW,
                    summary=(
                        "No experiment is selected in this environment "
                        f"({len(session.experiments)} experiment(s) discovered)."
                    ),
                )
            )

        checks.append(
            CheckResult(
                name="live_canary_attribution",
                status=VerificationStatus.UNKNOWN,
                summary=(
                    "Live Canary has not been executed in this session (requires explicit "
                    "non-production confirmation on the Ground-Truth Canary page)."
                ),
            )
        )

        overall = aggregate_status(c.effective_status for c in checks)
        if overall is VerificationStatus.RED:
            headline = "Action blocked — Flagsmith connection, warehouse, or SRM check failed"
            explanation = (
                "One or more live Flagsmith or statistical integrity checks reported "
                "a material failure."
            )
            recommendation = "Inspect the failed check below before trusting experiment results."
        elif exp_view is not None and not exp_view.results_accessible:
            headline = "Connected to Flagsmith — Experiment results not accessible yet"
            explanation = (
                exp_view.results_unavailable_reason
                or (
                    "Experiment metadata was retrieved, but statistical visitor and "
                    "conversion counts are not available."
                )
            )
            recommendation = (
                "Ensure warehouse events are flowing and Flagsmith has computed "
                "experiment results, or evaluate a manual snapshot on the Peek Guard page."
            )
        elif session.selected_experiment_id is None:
            env_desc = session.selected_environment_name or "no environment selected"
            headline = "Connected to Flagsmith — Select or create an experiment"
            explanation = (
                f"Connected to {session.api_url} ({env_desc}). "
                f"Found {len(session.experiments)} experiment(s) in the selected environment."
            )
            recommendation = (
                "Open the Experiments page to select an active experiment, or run a "
                "guarded Canary check in a non-production environment."
            )
        else:
            headline = "Live workspace connected — Partial evidence (Canary unverified)"
            explanation = (
                "Flagsmith metadata and stored results were retrieved, while live Canary "
                "attribution remains unverified until explicitly executed in a "
                "non-production test environment."
            )
            recommendation = (
                peek_report.recommendation
                if peek_report is not None
                else "Review experiment checks below."
            )

        return LiveWorkspaceOverviewResponse(
            session=_serialize_session(session, settings),
            selected_experiment_data=exp_view,
            peek_decision=peek_report,
            overall_status=overall,
            headline=headline,
            explanation=explanation,
            recommendation=recommendation,
            checks=checks,
        )

    @router.post("/canary/run", response_model=CanaryReport)
    def run_guarded_live_canary(
        req: LiveCanaryGuardedRequest,
        verity_live_session: str | None = Cookie(default=None),
    ) -> CanaryReport:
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
        return run_live_canary(
            temp_settings,
            req.spec,
            ingest_transport=ingest_transport,
            mgmt_transport=mgmt_transport,
        )

    return router
