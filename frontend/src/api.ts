import type {
  CanaryReport,
  CanarySpec,
  ExecutionMode,
  ExperimentDecisionInput,
  HealthReport,
  PeekDecisionReport,
  PeekSimulationConfig,
  PeekSimulationResult,
  PresetsResponse,
  VerityVerdictReport,
} from "./types";

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!response.ok) {
    const text = await response.text();
    throw new Error(`HTTP ${response.status}: ${text.slice(0, 240)}`);
  }
  return (await response.json()) as T;
}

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
