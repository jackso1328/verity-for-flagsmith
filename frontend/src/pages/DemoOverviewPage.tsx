import {
  Activity,
  ChevronDown,
  GitPullRequest,
  Info,
  Loader2,
  Play,
  ShieldAlert,
} from "lucide-react";
import { CheckRow } from "../components/CheckRow";
import { MetricCard } from "../components/MetricCard";
import { PageHeader } from "../components/PageHeader";
import { SectionCard } from "../components/SectionCard";
import { EmptyState, LoadingState } from "../components/States";
import { StatusBadge } from "../components/StatusBadge";
import { VerdictCard } from "../components/VerdictCard";
import type {
  DemoNavPage,
  ScenarioPreset,
  VerityVerdictReport,
} from "../types";

interface DemoOverviewPageProps {
  presets: ScenarioPreset[];
  selectedPresetId: string;
  onSelectPreset: (preset: ScenarioPreset) => void;
  verdict: VerityVerdictReport | null;
  loading: boolean;
  onNavigateDemo: (page: DemoNavPage) => void;
}

export function DemoOverviewPage({
  presets,
  selectedPresetId,
  onSelectPreset,
  verdict,
  loading,
  onNavigateDemo,
}: DemoOverviewPageProps) {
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
        eyebrow={
          <span className="mode-pill mode-pill-demo">
            Simulated Demo Workspace
          </span>
        }
        title="Demo Overview"
        subtitle="Explore how Verity evaluates telemetry integrity and statistical decision safety in a simulated Flagsmith workspace."
        actions={
          selectedPreset ? (
            <button
              type="button"
              className="btn btn-primary"
              disabled={loading}
              onClick={() => onSelectPreset(selectedPreset)}
            >
              {loading ? (
                <Loader2 size={15} className="spin" />
              ) : (
                <Play size={15} />
              )}
              <span>Re-run demo evaluation</span>
            </button>
          ) : undefined
        }
      />

      <div className="context-banner sandbox">
        <Info size={16} />
        <div>
          <strong>Simulated Flagsmith environment:</strong> Project{" "}
          <strong>Checkout Platform</strong> · Environment{" "}
          <strong>Development</strong> · Experiment{" "}
          <span className="mono">checkout_redesign</span>. All data on this page
          is synthetic and requires zero Flagsmith credentials.
        </div>
      </div>

      {/* Workspace Summary Strip */}
      <SectionCard
        title="Simulated workspace & readiness summary"
        description="Preconfigured sample experiment context loaded for interactive exploration."
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div className="kv-grid">
            <div className="kv-item">
              <span className="kv-label">Sample project</span>
              <span className="kv-value">Checkout Platform</span>
              <span className="kv-sub">Simulated workspace</span>
            </div>
            <div className="kv-item">
              <span className="kv-label">Sample environment</span>
              <span className="kv-value">Development</span>
              <span className="kv-sub">Offline sandbox</span>
            </div>
            <div className="kv-item">
              <span className="kv-label">Selected demo experiment</span>
              <span className="kv-value mono">checkout_redesign</span>
              <span className="kv-sub">control vs redesign · purchase event</span>
            </div>
            <div className="kv-item">
              <span className="kv-label">Demo capabilities</span>
              <span className="kv-value">Canary · Peek Guard · CI</span>
              <span className="kv-sub">All interactive checks available</span>
            </div>
          </div>

          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => onNavigateDemo("demo_canary")}
            >
              <Activity size={14} />
              <span>Try Ground-Truth Canary</span>
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => onNavigateDemo("demo_peek")}
            >
              <ShieldAlert size={14} />
              <span>Try Peek Guard</span>
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => onNavigateDemo("demo_ci")}
            >
              <GitPullRequest size={14} />
              <span>View CI Guide</span>
            </button>
          </div>
        </div>
      </SectionCard>

      {/* Scenario Switcher */}
      <SectionCard
        title="Sample experiment scenarios"
        description="Switch between three realistic states of checkout_redesign to see how Verity responds to clean rollouts, premature peeking, and broken telemetry."
      >
        {presets.length === 0 ? (
          <EmptyState
            title="No sample scenarios loaded"
            description="Ensure the local Verity API process is running."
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
                  onClick={() => onSelectPreset(preset)}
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
        <LoadingState message="Evaluating simulated experiment scenario..." />
      ) : verdict ? (
        <>
          <VerdictCard
            status={verdict.status}
            headline={verdict.headline}
            explanation={verdict.explanation}
            recommendation={verdict.recommendation}
            mode="sandbox_simulation"
          />

          <div className="metrics-grid-4">
            <MetricCard
              label="Canary / instrumentation"
              value={`${verdict.canary.events_accepted.toLocaleString()} / ${verdict.canary.events_generated.toLocaleString()}`}
              caption={
                verdict.canary.discrepancies.length > 0
                  ? verdict.canary.discrepancies[0].likely_cause
                  : "Synthetic events accepted & attributed"
              }
              status={verdict.canary.status}
            />

            <MetricCard
              label="Sample-ratio balance"
              value={
                verdict.peek_guard.srm_p_value !== null
                  ? `p = ${verdict.peek_guard.srm_p_value.toFixed(3)}`
                  : "UNKNOWN"
              }
              caption={
                verdict.peek_guard.srm_p_value !== null &&
                verdict.peek_guard.srm_p_value < 0.001
                  ? "Severe traffic allocation imbalance detected"
                  : "Visitor split matches expected 50/50 ratio"
              }
              status={srmCheck?.status ?? "UNKNOWN"}
            />

            <MetricCard
              label="Planned sample horizon"
              value={
                verdict.peek_guard.sample_progress_pct !== null
                  ? `${verdict.peek_guard.sample_progress_pct.toFixed(1)}%`
                  : "UNKNOWN"
              }
              progressPct={verdict.peek_guard.sample_progress_pct ?? undefined}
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
              caption={
                verdict.peek_guard.bonferroni_alpha !== null
                  ? `Schedule-safe threshold: p < ${verdict.peek_guard.bonferroni_alpha.toFixed(4)}`
                  : "Threshold unavailable"
              }
              status={disciplineCheck?.status ?? "UNKNOWN"}
            />
          </div>

          {/* Progressive disclosure for detailed technical checks */}
          <details className="disclosure-box">
            <summary className="disclosure-summary">
              <span>
                View all {verdict.checks.length} technical verification checks
              </span>
              <ChevronDown size={16} />
            </summary>
            <div className="disclosure-content" style={{ paddingTop: 16 }}>
              <div className="check-list">
                {verdict.checks.map((check, idx) => (
                  <CheckRow key={`${check.name}-${idx}`} check={check} />
                ))}
              </div>
            </div>
          </details>
        </>
      ) : null}
    </>
  );
}
