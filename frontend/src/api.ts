import type {
  CanaryReport,
  CanarySpec,
  ExecutionMode,
  ExperimentDecisionInput,
  HealthReport,
  LiveCanaryGuardedRequest,
  LiveConnectRequest,
  LiveExperimentDataView,
  LivePeekEvaluateRequest,
  LiveSelectRequest,
  LiveSessionStateResponse,
  LiveWorkspaceOverviewResponse,
  PeekDecisionReport,
  PeekSimulationConfig,
  PeekSimulationResult,
  PresetsResponse,
  VerityVerdictReport,
} from "./types";

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!response.ok) {
    const text = await response.text();
    let cleanDetail = text.slice(0, 280);
    try {
      const parsed = JSON.parse(text) as { detail?: unknown };
      if (typeof parsed.detail === "string") {
        cleanDetail = parsed.detail;
      }
    } catch {
      // Keep raw text fallback when non-JSON error body is returned.
    }
    throw new Error(cleanDetail || `HTTP ${response.status}`);
  }
  return (await response.json()) as T;
}

/* ==========================================================================
   Offline / Demo & Core Statistical Endpoints (Never require Flagsmith creds)
   ========================================================================== */

export function fetchPresets(): Promise<PresetsResponse> {
  return requestJson<PresetsResponse>("/api/v1/presets");
}

export function fetchHealth(deep: boolean): Promise<HealthReport> {
  return requestJson<HealthReport>(deep ? "/health?deep=true" : "/health");
}

export function evaluateVerdict(
  mode: ExecutionMode,
  canarySpec: CanarySpec,
  decisionInput: ExperimentDecisionInput,
): Promise<VerityVerdictReport> {
  return requestJson<VerityVerdictReport>("/api/v1/verdict/evaluate", {
    method: "POST",
    body: JSON.stringify({
      mode,
      canary_spec: canarySpec,
      decision_input: decisionInput,
    }),
  });
}

export function runCanary(
  mode: ExecutionMode,
  spec: CanarySpec,
): Promise<CanaryReport> {
  return requestJson<CanaryReport>("/api/v1/canary/run", {
    method: "POST",
    body: JSON.stringify({ mode, spec }),
  });
}

export function runPeekSimulation(
  config: PeekSimulationConfig,
): Promise<PeekSimulationResult> {
  return requestJson<PeekSimulationResult>("/api/v1/peek/simulate", {
    method: "POST",
    body: JSON.stringify(config),
  });
}

export function runPeekAnalyze(
  input: ExperimentDecisionInput,
): Promise<PeekDecisionReport> {
  return requestJson<PeekDecisionReport>("/api/v1/peek/analyze", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

/* ==========================================================================
   Live Flagsmith Workspace Endpoints (Server-held session via HttpOnly cookie)
   ========================================================================== */

export function fetchLiveSession(): Promise<LiveSessionStateResponse> {
  return requestJson<LiveSessionStateResponse>("/api/v1/live/session");
}

export function connectLiveFlagsmith(
  req: LiveConnectRequest,
): Promise<LiveSessionStateResponse> {
  return requestJson<LiveSessionStateResponse>("/api/v1/live/connect", {
    method: "POST",
    body: JSON.stringify(req),
  });
}

export function disconnectLiveSession(): Promise<LiveSessionStateResponse> {
  return requestJson<LiveSessionStateResponse>("/api/v1/live/session", {
    method: "DELETE",
  });
}

export function selectLiveResources(
  req: LiveSelectRequest,
): Promise<LiveSessionStateResponse> {
  return requestJson<LiveSessionStateResponse>("/api/v1/live/select", {
    method: "POST",
    body: JSON.stringify(req),
  });
}

export function fetchLiveOverview(): Promise<LiveWorkspaceOverviewResponse> {
  return requestJson<LiveWorkspaceOverviewResponse>("/api/v1/live/overview");
}

export function fetchLiveExperimentDetail(
  experimentId: number,
  metricId?: number | null,
  treatmentKey?: string | null,
): Promise<LiveExperimentDataView> {
  const params = new URLSearchParams();
  if (metricId !== undefined && metricId !== null) {
    params.set("metric_id", String(metricId));
  }
  if (treatmentKey) {
    params.set("treatment_key", treatmentKey);
  }
  const qs = params.toString();
  return requestJson<LiveExperimentDataView>(
    `/api/v1/live/experiments/${experimentId}${qs ? `?${qs}` : ""}`,
  );
}

export function runLiveExperimentEvidenceInspection(): Promise<CanaryReport> {
  return requestJson<CanaryReport>("/api/v1/live/canary/inspect", {
    method: "POST",
  });
}

export function evaluateLivePeekGuard(
  req: LivePeekEvaluateRequest,
): Promise<PeekDecisionReport> {
  return requestJson<PeekDecisionReport>("/api/v1/live/peek/evaluate", {
    method: "POST",
    body: JSON.stringify(req),
  });
}

export function runGuardedLiveCanary(
  req: LiveCanaryGuardedRequest,
): Promise<CanaryReport> {
  return requestJson<CanaryReport>("/api/v1/live/canary/run", {
    method: "POST",
    body: JSON.stringify(req),
  });
}
