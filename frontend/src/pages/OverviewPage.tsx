import { Info, Loader2, Play } from "lucide-react";
import { CheckRow } from "../components/CheckRow";
import { CodeSnippet } from "../components/CodeSnippet";
import { MetricCard } from "../components/MetricCard";
import { PageHeader } from "../components/PageHeader";
import { SectionCard } from "../components/SectionCard";
import { EmptyState, LoadingState } from "../components/States";
import { StatusBadge } from "../components/StatusBadge";
import { VerdictCard } from "../components/VerdictCard";
import type {
  ExecutionMode,
  ScenarioPreset,
  VerityVerdictReport,
} from "../types";

interface OverviewPageProps {
  presets: ScenarioPreset[];
  selectedPresetId: string;
  evalMode: ExecutionMode;
  onChangeEvalMode: (mode: ExecutionMode) => void;
  onSelectPreset: (preset: ScenarioPreset, mode: ExecutionMode) => void;
  verdict: VerityVerdictReport | null;
  loading: boolean;
  flagsmithConfigured: boolean;
}

export function OverviewPage({
  presets,
  selectedPresetId,
  evalMode,
  onChangeEvalMode,
  onSelectPreset,
  verdict,
  loading,
  flagsmithConfigured,
}: OverviewPageProps) {
  const srmCheck = verdict?.peek_guard.checks.find(
    (c) => c.name === "peek_sample_ratio_balance",
  );
  const horizonCheck = verdict?.peek_guard.checks.find(
    (c) => c.name === "peek_planned_sample_horizon",
  );
  const disciplineCheck = verdict?.peek_guard.checks.find(
    (c) => c.name === "peek_multiple_looks_discipline",
  );

  const selectedPreset = presets.find((p) => p.id === selectedPresetId);

  return (
    <>
      <PageHeader
        title="Experiment health"
        subtitle="Verity checks pipeline telemetry integrity and statistical decision safety before your team acts on experiment results."
        actions={
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <select
              aria-label="Evaluation mode"
              className="form-select"
              style={{ width: "auto" }}
              value={evalMode}
              onChange={(e) => {
                const nextMode = e.target.value as ExecutionMode;
                onChangeEvalMode(nextMode);
                if (selectedPreset) {
                  onSelectPreset(selectedPreset, nextMode);
                }
              }}
            >
              <option value="sandbox_simulation">Mode: Sandbox simulation</option>
              <option value="live_flagsmith">Mode: Live Flagsmith</option>
            </select>
            {selectedPreset && (
              <button
                type="button"
                className="btn btn-primary"
                disabled={loading}
                onClick={() => onSelectPreset(selectedPreset, evalMode)}
              >
                {loading ? (
                  <Loader2 size={15} className="spin" />
                ) : (
                  <Play size={15} />
                )}
                <span>Re-evaluate</span>
              </button>
            )}
          </div>
        }
      />

      {evalMode === "sandbox_simulation" ? (
        <div className="context-banner sandbox">
          <Info size={16} />
          <div>
            <strong>Sandbox simulation active:</strong> Reference scenarios below run offline against
            Flagsmith&apos;s verified ingestion and join rules. Switch mode to{" "}
            <strong>Live Flagsmith</strong> once{" "}
            <span className="mono">VERITY_FLAGSMITH_*</span> credentials are configured.
          </div>
        </div>
      ) : !flagsmithConfigured ? (
        <div className="context-banner sandbox">
          <Info size={16} />
          <div>
            <strong>Live Flagsmith mode selected without credentials:</strong> Because required
            environment variables are missing, Verity honestly reports{" "}
            <strong>UNKNOWN</strong> rather than producing a false green status.
          </div>
        </div>
      ) : null}

      <SectionCard
        title="Reference experiment scenarios"
        description="Inspect how Verity combines Ground-Truth Canary and Peek Guard across common checkout experiment states."
      >
        {presets.length === 0 ? (
          <EmptyState
            title="No scenarios loaded"
            description="Ensure the Verity API server is running and reachable."
          />
        ) : (
          <div className="selectable-grid">
            {presets.map((preset) => {
              const isSelected = preset.id === selectedPresetId;
              return (
                <button
                  key={preset.id}
                  type="button"
                  className={`selectable-card ${isSelected ? "selected" : ""}`}
                  onClick={() => onSelectPreset(preset, evalMode)}
                  disabled={loading}
                >
                  <div className="selectable-card-title">
                    <span>{preset.title.replace(/\s*\([A-Z]+\)\s*$/, "")}</span>
                    <StatusBadge status={preset.expected_verdict} size="sm" />
                  </div>
                  <div className="selectable-card-desc">{preset.subtitle}</div>
                </button>
              );
            })}
          </div>
        )}
      </SectionCard>

      {loading && !verdict ? (
        <LoadingState message="Evaluating experiment integrity and decision safety..." />
      ) : verdict ? (
        <>
          <VerdictCard
            status={verdict.status}
            headline={verdict.headline}
            explanation={verdict.explanation}
            recommendation={verdict.recommendation}
            mode={verdict.mode}
          />

          <div className="metrics-grid-4">
            <MetricCard
              label="Canary / instrumentation"
              value={`${verdict.canary.events_accepted.toLocaleString()} / ${verdict.canary.events_generated.toLocaleString()}`}
              caption={
                verdict.canary.discrepancies.length > 0
                  ? verdict.canary.discrepancies[0].likely_cause
                  : "Synthetic events accepted by pipeline"
              }
              status={verdict.canary.status}
            />

            <MetricCard
              label="Sample-ratio balance"
              value={`p = ${verdict.peek_guard.srm_p_value.toFixed(3)}`}
              caption={
                verdict.peek_guard.srm_p_value < 0.001
                  ? "Severe traffic allocation imbalance detected"
                  : "Visitor split is consistent with expected ratio"
              }
              status={srmCheck?.status ?? "UNKNOWN"}
            />

            <MetricCard
              label="Planned sample horizon"
              value={`${verdict.peek_guard.sample_progress_pct.toFixed(1)}%`}
              progressPct={verdict.peek_guard.sample_progress_pct}
              caption="Completion toward planned visitors per arm"
              status={horizonCheck?.status ?? "UNKNOWN"}
            />

            <MetricCard
              label="Peeking discipline"
              value={
                verdict.peek_guard.observed_one_sided_p_value !== null
                  ? `p = ${verdict.peek_guard.observed_one_sided_p_value.toFixed(4)}`
                  : "Insufficient data"
              }
              caption={`Schedule-safe threshold: p < ${verdict.peek_guard.bonferroni_alpha.toFixed(4)}`}
              status={disciplineCheck?.status ?? "UNKNOWN"}
            />
          </div>

          <SectionCard
            title="Detailed verification checks"
            description="Every check executed to produce the overall verdict, with its status and supporting explanation."
          >
            <div className="check-list">
              {verdict.checks.map((check, idx) => (
                <CheckRow key={`${check.name}-${idx}`} check={check} />
              ))}
            </div>
          </SectionCard>

          <SectionCard
            title="Automate this check in CI"
            description="Run the exact same evaluation from your terminal or pull-request workflow."
          >
            <CodeSnippet
              title="Release gate CLI command"
              code={`verity gate ${verdict.experiment_name} --preset ${selectedPresetId} --mode ${verdict.mode}`}
            />
          </SectionCard>
        </>
      ) : null}
    </>
  );
}
