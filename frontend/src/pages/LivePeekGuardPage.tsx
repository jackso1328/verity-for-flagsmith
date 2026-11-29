import { useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  FlaskConical,
  Info,
  Loader2,
  Play,
  ShieldAlert,
} from "lucide-react";
import { CheckRow } from "../components/CheckRow";
import { FormField } from "../components/FormField";
import { MetricCard } from "../components/MetricCard";
import { PageHeader } from "../components/PageHeader";
import { SectionCard } from "../components/SectionCard";
import { LoadingState } from "../components/States";
import { StatusBadge } from "../components/StatusBadge";
import { VerdictCard } from "../components/VerdictCard";
import type {
  ExperimentDecisionInput,
  LiveExperimentDataView,
  LiveNavPage,
  LivePeekEvaluateRequest,
  PeekDecisionReport,
  PeekSimulationConfig,
  PeekSimulationResult,
  PolicyResult,
} from "../types";

const POLICY_DESCRIPTIONS: Record<
  string,
  { name: string; explanation: string; barColor: string }
> = {
  fixed_horizon: {
    name: "Fixed-horizon testing",
    explanation:
      "Evaluates once at the final planned sample size using the nominal significance level.",
    barColor: "#16a34a",
  },
  repeated_peeking: {
    name: "Repeated unadjusted peeking",
    explanation:
      "Stops as soon as any interim look crosses the unadjusted significance level.",
    barColor: "#dc2626",
  },
  bonferroni_peeking: {
    name: "Bonferroni-adjusted peeking",
    explanation:
      "Applies a conservative per-look threshold (alpha divided by number of looks).",
    barColor: "#4f46e5",
  },
};

interface LivePeekGuardPageProps {
  projectName: string | null;
  environmentName: string | null;
  experimentData: LiveExperimentDataView | null;
  onSelectMetric: (metricId: number) => void;
  onEvaluateLivePeek: (req: LivePeekEvaluateRequest) => void;

  manualInput: ExperimentDecisionInput;
  onChangeManualInput: (inp: ExperimentDecisionInput) => void;
  onEvaluateManualFallback: () => void;

  decisionReport: PeekDecisionReport | null;
  decisionLoading: boolean;

  simConfig: PeekSimulationConfig;
  onChangeSimConfig: (cfg: PeekSimulationConfig) => void;
  onRunSimulation: () => void;
  simResult: PeekSimulationResult | null;
  simLoading: boolean;

  onNavigateLive: (page: LiveNavPage) => void;
}

export function LivePeekGuardPage({
  projectName,
  environmentName,
  experimentData,
  onSelectMetric,
  onEvaluateLivePeek,
  manualInput,
  onChangeManualInput,
  onEvaluateManualFallback,
  decisionReport,
  decisionLoading,
  simConfig,
  onChangeSimConfig,
  onRunSimulation,
  simResult,
  simLoading,
  onNavigateLive,
}: LivePeekGuardPageProps) {
  const [plannedN, setPlannedN] = useState(2500);
  const [plannedLooks, setPlannedLooks] = useState(5);
  const [nominalAlpha, setNominalAlpha] = useState(0.05);
  const [showManualFallback, setShowManualFallback] = useState(false);

  const selectedMetric = experimentData?.selected_metric ?? null;
  const isLiveCompatible = Boolean(
    experimentData?.results_accessible && selectedMetric?.peek_guard_compatible,
  );

  const policies: PolicyResult[] = simResult
    ? [
        simResult.fixed_horizon,
        simResult.repeated_peeking,
        simResult.bonferroni_peeking,
      ]
    : [];

  const maxChartRate = simResult
    ? Math.max(
        0.25,
        simResult.config.alpha * 2,
        ...policies.map((p) => p.wilson_95_ci.upper * 1.15),
      )
    : 0.3;

  return (
    <>
      <PageHeader
        eyebrow={
          <>
            <ShieldAlert size={14} />
            <span>Live Flagsmith · Peek Guard</span>
          </>
        }
        title="Peek Guard"
        subtitle="Validate metric compatibility, check Sample Ratio Mismatch, and evaluate optional-stopping discipline on real Flagsmith experiment counts."
      />

      {/* Context & Metric Validation Card */}
      <SectionCard
        title="Selected Flagsmith experiment & metric validation"
        description="Peek Guard validates metric aggregation before running two-proportion statistical checks, and separates Flagsmith's Bayesian inference from Verity's frequentist stopping analysis."
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          <div className="kv-grid">
            <div className="kv-item">
              <span className="kv-label">Project / Environment</span>
              <span className="kv-value">
                {projectName ?? "Project"} / {environmentName ?? "Environment"}
              </span>
              <span className="kv-sub">Retrieved from Flagsmith</span>
            </div>
            <div className="kv-item">
              <span className="kv-label">Selected experiment</span>
              <span className="kv-value mono">
                {experimentData?.name ?? "None selected"}
              </span>
              <span className="kv-sub">
                {experimentData
                  ? `Status: ${experimentData.status}`
                  : "Select on Experiments page"}
              </span>
            </div>
            <div className="kv-item">
              <span className="kv-label">Selected metric</span>
              <span className="kv-value mono">
                {selectedMetric
                  ? `${selectedMetric.metric_name} (${selectedMetric.aggregation})`
                  : "None"}
              </span>
              <span className="kv-sub">
                Event: <span className="mono">{selectedMetric?.event_name ?? "unexposed"}</span>
              </span>
            </div>
            <div className="kv-item">
              <span className="kv-label">Compared variants</span>
              <span className="kv-value mono">
                control vs {selectedMetric?.selected_treatment_key ?? "—"}
              </span>
              <span className="kv-sub">
                {selectedMetric?.expected_treatment_traffic_share !== null &&
                selectedMetric?.expected_treatment_traffic_share !== undefined
                  ? `Expected treatment share: ${(selectedMetric.expected_treatment_traffic_share * 100).toFixed(1)}%`
                  : "Rollout share unavailable"}
              </span>
            </div>
          </div>

          {experimentData && experimentData.metric_views.length > 1 && (
            <FormField
              id="peek-metric-selector"
              label="Switch attached Flagsmith metric"
            >
              <select
                id="peek-metric-selector"
                className="form-select"
                value={experimentData.selected_metric_id ?? ""}
                onChange={(e) => {
                  const id = Number(e.target.value);
                  if (id) onSelectMetric(id);
                }}
              >
                {experimentData.metric_views.map((mv) => (
                  <option key={mv.metric_id} value={mv.metric_id}>
                    {mv.metric_name} ({mv.aggregation}) —{" "}
                    {mv.peek_guard_compatible ? "Compatible" : "Unsupported"}
                  </option>
                ))}
              </select>
            </FormField>
          )}

          {!experimentData ? (
            <div className="context-banner sandbox">
              <AlertCircle size={16} />
              <div>
                <strong>No live experiment selected:</strong> Choose an
                experiment on the <strong>Experiments</strong> page to inspect
                live Flagsmith data.
                <div style={{ marginTop: 8 }}>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => onNavigateLive("live_experiments")}
                  >
                    <FlaskConical size={14} />
                    <span>Open Experiments</span>
                  </button>
                </div>
              </div>
            </div>
          ) : !experimentData.results_accessible ? (
            <div className="context-banner sandbox">
              <AlertCircle size={16} />
              <div>
                <strong>
                  Experiment results not accessible for{" "}
                  <span className="mono">{experimentData.name}</span>
                </strong>
                <div style={{ marginTop: 4 }}>
                  {experimentData.results_unavailable_reason}
                </div>
                <div style={{ marginTop: 6 }}>
                  Verity never invents missing counts. Trigger a results refresh
                  in Flagsmith once events arrive, or toggle the explicit manual
                  fallback below.
                </div>
              </div>
            </div>
          ) : selectedMetric && !selectedMetric.peek_guard_compatible ? (
            <div className="failure-callout">
              <div className="failure-callout-title">
                <AlertTriangle size={16} />
                <span>
                  Metric not supported by Peek Guard binomial analysis
                </span>
              </div>
              <div className="failure-callout-body">
                {selectedMetric.compatibility_explanation} Verity refuses to run
                an invalid conversion-proportion analysis on unsupported or
                incomplete metric data.
              </div>
            </div>
          ) : (
            selectedMetric && (
              <div
                className="context-banner"
                style={{
                  background: "var(--green-bg)",
                  borderColor: "var(--green-border)",
                  color: "var(--green-text)",
                }}
              >
                <CheckCircle2 size={16} />
                <div>
                  <strong>
                    Validated live occurrence data (retrieved directly from
                    Flagsmith):
                  </strong>{" "}
                  Control{" "}
                  {selectedMetric.mapped_control_visitors?.toLocaleString()}{" "}
                  visitors ({selectedMetric.mapped_control_conversions}{" "}
                  conversions) vs{" "}
                  <span className="mono">
                    {selectedMetric.selected_treatment_key}
                  </span>{" "}
                  {selectedMetric.mapped_treatment_visitors?.toLocaleString()}{" "}
                  visitors ({selectedMetric.mapped_treatment_conversions}{" "}
                  conversions).
                  {selectedMetric.mapped_bayesian_win_prob !== null && (
                    <>
                      {" "}
                      Flagsmith Bayesian chance-to-win:{" "}
                      <strong>
                        {(
                          selectedMetric.mapped_bayesian_win_prob * 100
                        ).toFixed(1)}
                        %
                      </strong>{" "}
                      (Bayesian posterior probability, distinct from frequentist
                      p-values).
                    </>
                  )}
                </div>
              </div>
            )
          )}
        </div>
      </SectionCard>

      {/* Live Peek Guard Policy Form (ONLY enabled when live metric is validated compatible!) */}
      {isLiveCompatible && selectedMetric && (
        <SectionCard
          title="Supply stopping policy for live Flagsmith evaluation"
          description="Flagsmith's API does not store planned sample horizons or interim look counts. Supply your team's operating policy below to evaluate the live counts above."
          action={
            <StatusBadge
              status="GREEN"
              label="Counts: Flagsmith · Policy: User-supplied"
              size="sm"
            />
          }
        >
          <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
            <div className="form-grid-3">
              <FormField
                id="live-pol-n"
                label="Planned visitors per arm (user policy)"
                hint="Target sample size per variant before declaring a winner."
              >
                <input
                  id="live-pol-n"
                  type="number"
                  min={10}
                  className="form-input"
                  value={plannedN}
                  onChange={(e) =>
                    setPlannedN(Math.max(10, Number(e.target.value) || 1000))
                  }
                />
              </FormField>

              <FormField
                id="live-pol-looks"
                label="Planned interim looks (user policy)"
                hint="Total scheduled inspections across the experiment."
              >
                <input
                  id="live-pol-looks"
                  type="number"
                  min={1}
                  max={1000}
                  className="form-input"
                  value={plannedLooks}
                  onChange={(e) =>
                    setPlannedLooks(Math.max(1, Number(e.target.value) || 5))
                  }
                />
              </FormField>

              <FormField
                id="live-pol-alpha"
                label="Nominal one-sided alpha"
                hint="Frequentist family-wise significance target (default 0.05)."
              >
                <input
                  id="live-pol-alpha"
                  type="number"
                  step="0.01"
                  min={0.005}
                  max={0.25}
                  className="form-input"
                  value={nominalAlpha}
                  onChange={(e) =>
                    setNominalAlpha(Number(e.target.value) || 0.05)
                  }
                />
              </FormField>
            </div>

            <div>
              <button
                type="button"
                className="btn btn-primary"
                disabled={decisionLoading}
                onClick={() =>
                  onEvaluateLivePeek({
                    planned_n_per_arm: plannedN,
                    looks_performed: plannedLooks,
                    nominal_alpha: nominalAlpha,
                  })
                }
              >
                {decisionLoading ? (
                  <Loader2 size={16} className="spin" />
                ) : (
                  <Play size={16} />
                )}
                <span>
                  {decisionLoading
                    ? "Evaluating live experiment..."
                    : "Evaluate live Flagsmith experiment"}
                </span>
              </button>
            </div>
          </div>
        </SectionCard>
      )}

      {/* Optional Manual Fallback (Clearly separated & never labeled as live evidence!) */}
      <SectionCard
        title="Manual snapshot calculator (fallback — user-supplied counts)"
        description="Optional standalone calculator when Flagsmith results have not been computed yet. Results from manual entry are never persisted as live Flagsmith verification."
        action={
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => setShowManualFallback((v) => !v)}
          >
            {showManualFallback ? "Hide manual calculator" : "Open manual calculator"}
          </button>
        }
      >
        {!showManualFallback ? (
          <div style={{ fontSize: 13, color: "var(--text-secondary)" }}>
            Manual entry is collapsed by default so user-typed numbers are never
            mistaken for live Flagsmith telemetry.
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
            <div className="context-banner sandbox">
              <Info size={16} />
              <div>
                <strong>User-supplied manual snapshot:</strong> Numbers entered
                here are not read from Flagsmith and do not update Live Overview
                verification status.
              </div>
            </div>
            <div className="form-grid-3">
              <div className="form-group-card">
                <h3 className="form-group-title">Control (manual)</h3>
                <FormField id="man-c-vis" label="Visitors">
                  <input
                    id="man-c-vis"
                    type="number"
                    min={1}
                    className="form-input"
                    value={manualInput.control_visitors}
                    onChange={(e) =>
                      onChangeManualInput({
                        ...manualInput,
                        control_visitors: Math.max(
                          1,
                          Number(e.target.value) || 1,
                        ),
                      })
                    }
                  />
                </FormField>
                <FormField id="man-c-conv" label="Conversions">
                  <input
                    id="man-c-conv"
                    type="number"
                    min={0}
                    className="form-input"
                    value={manualInput.control_conversions}
                    onChange={(e) =>
                      onChangeManualInput({
                        ...manualInput,
                        control_conversions: Math.max(
                          0,
                          Number(e.target.value) || 0,
                        ),
                      })
                    }
                  />
                </FormField>
              </div>

              <div className="form-group-card">
                <h3 className="form-group-title">Treatment (manual)</h3>
                <FormField id="man-t-vis" label="Visitors">
                  <input
                    id="man-t-vis"
                    type="number"
                    min={1}
                    className="form-input"
                    value={manualInput.treatment_visitors}
                    onChange={(e) =>
                      onChangeManualInput({
                        ...manualInput,
                        treatment_visitors: Math.max(
                          1,
                          Number(e.target.value) || 1,
                        ),
                      })
                    }
                  />
                </FormField>
                <FormField id="man-t-conv" label="Conversions">
                  <input
                    id="man-t-conv"
                    type="number"
                    min={0}
                    className="form-input"
                    value={manualInput.treatment_conversions}
                    onChange={(e) =>
                      onChangeManualInput({
                        ...manualInput,
                        treatment_conversions: Math.max(
                          0,
                          Number(e.target.value) || 0,
                        ),
                      })
                    }
                  />
                </FormField>
              </div>

              <div className="form-group-card">
                <h3 className="form-group-title">Policy (manual)</h3>
                <FormField id="man-plan-n" label="Planned visitors per arm">
                  <input
                    id="man-plan-n"
                    type="number"
                    min={10}
                    className="form-input"
                    value={manualInput.planned_n_per_arm}
                    onChange={(e) =>
                      onChangeManualInput({
                        ...manualInput,
                        planned_n_per_arm: Math.max(
                          10,
                          Number(e.target.value) || 1000,
                        ),
                      })
                    }
                  />
                </FormField>
                <FormField id="man-looks" label="Interim looks">
                  <input
                    id="man-looks"
                    type="number"
                    min={1}
                    className="form-input"
                    value={manualInput.looks_performed}
                    onChange={(e) =>
                      onChangeManualInput({
                        ...manualInput,
                        looks_performed: Math.max(
                          1,
                          Number(e.target.value) || 1,
                        ),
                      })
                    }
                  />
                </FormField>
              </div>
            </div>

            <div>
              <button
                type="button"
                className="btn"
                disabled={decisionLoading}
                onClick={onEvaluateManualFallback}
              >
                <span>Evaluate manual snapshot</span>
              </button>
            </div>
          </div>
        )}
      </SectionCard>

      {/* Peek Guard Decision Report */}
      {decisionLoading && !decisionReport ? (
        <LoadingState message="Evaluating statistical decision safety..." />
      ) : decisionReport ? (
        <>
          <VerdictCard
            status={decisionReport.status}
            headline={decisionReport.headline}
            explanation={`Counts provenance: ${decisionReport.data_provenance === "flagsmith_api" ? "Retrieved directly from Flagsmith" : "Manual user input"} · Policy provenance: ${decisionReport.policy_provenance === "user_supplied" ? "User-supplied stopping policy" : "Unconfigured"}. Control ${(decisionReport.control_rate * 100).toFixed(2)}% vs Treatment ${(decisionReport.treatment_rate * 100).toFixed(2)}%.`}
            recommendation={decisionReport.recommendation}
          />

          <div className="metrics-grid-3">
            <MetricCard
              label="Sample horizon progress"
              value={
                decisionReport.sample_progress_pct !== null
                  ? `${decisionReport.sample_progress_pct.toFixed(1)}%`
                  : "UNKNOWN"
              }
              progressPct={decisionReport.sample_progress_pct ?? undefined}
              caption={
                decisionReport.sample_progress_pct !== null
                  ? "Calculated by Verity against user-supplied horizon"
                  : "Flagsmith does not store planned sample size"
              }
              status={
                decisionReport.sample_progress_pct === null
                  ? "UNKNOWN"
                  : decisionReport.sample_progress_pct >= 100
                    ? "GREEN"
                    : "YELLOW"
              }
            />

            <MetricCard
              label="Traffic allocation (SRM)"
              value={
                decisionReport.srm_p_value !== null
                  ? `p = ${decisionReport.srm_p_value.toFixed(3)}`
                  : "UNKNOWN"
              }
              caption="Chi-square Sample Ratio Mismatch check"
              status={
                decisionReport.srm_p_value === null
                  ? "UNKNOWN"
                  : decisionReport.srm_p_value < 0.001
                    ? "RED"
                    : "GREEN"
              }
            />

            <MetricCard
              label="Frequentist one-sided z-test"
              value={
                decisionReport.observed_one_sided_p_value !== null
                  ? `p = ${decisionReport.observed_one_sided_p_value.toFixed(4)}`
                  : "Insufficient counts"
              }
              caption={
                decisionReport.bonferroni_alpha !== null
                  ? `Bonferroni threshold: p < ${decisionReport.bonferroni_alpha.toFixed(4)}`
                  : "Supply look schedule to compute adjusted threshold"
              }
              status={
                decisionReport.bonferroni_alpha === null
                  ? "UNKNOWN"
                  : decisionReport.observed_one_sided_p_value !== null &&
                      decisionReport.observed_one_sided_p_value <
                        decisionReport.bonferroni_alpha &&
                      (decisionReport.sample_progress_pct ?? 0) >= 100
                    ? "GREEN"
                    : "YELLOW"
              }
            />
          </div>

          <SectionCard
            title="Peek Guard diagnostic checks"
            description="Bayesian win probabilities from Flagsmith are never conflated with frequentist p-values, and simulated A/A false-positive rates characterize the stopping policy under a null model rather than the connected experiment."
          >
            <div className="check-list">
              {decisionReport.checks.map((check) => (
                <CheckRow key={check.name} check={check} />
              ))}
            </div>
          </SectionCard>
        </>
      ) : null}

      {/* Reproducible Monte Carlo A/A Simulator */}
      <SectionCard
        title="Monte Carlo A/A stopping-policy simulator (calculated by Verity)"
        description="Simulates synthetic null-effect A/A experiments to illustrate how repeated unadjusted peeking inflates false-positive rates under a frequentist stopping rule."
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
          <div className="form-grid-3">
            <FormField id="live-sim-count" label="Number of A/A simulations">
              <input
                id="live-sim-count"
                type="number"
                min={100}
                max={50000}
                className="form-input"
                value={simConfig.simulations}
                onChange={(e) =>
                  onChangeSimConfig({
                    ...simConfig,
                    simulations: Math.max(100, Number(e.target.value) || 2000),
                  })
                }
              />
            </FormField>

            <FormField id="live-sim-looks" label="Scheduled interim looks">
              <input
                id="live-sim-looks"
                type="number"
                min={1}
                max={200}
                className="form-input"
                value={simConfig.looks}
                onChange={(e) =>
                  onChangeSimConfig({
                    ...simConfig,
                    looks: Math.max(1, Number(e.target.value) || 10),
                  })
                }
              />
            </FormField>

            <FormField id="live-sim-alpha" label="Nominal significance level">
              <input
                id="live-sim-alpha"
                type="number"
                step="0.01"
                min={0.005}
                max={0.25}
                className="form-input"
                value={simConfig.alpha}
                onChange={(e) =>
                  onChangeSimConfig({
                    ...simConfig,
                    alpha: Number(e.target.value) || 0.05,
                  })
                }
              />
            </FormField>
          </div>

          <div>
            <button
              type="button"
              className="btn"
              onClick={onRunSimulation}
              disabled={simLoading}
            >
              {simLoading ? (
                <Loader2 size={16} className="spin" />
              ) : (
                <BarChart3 size={16} />
              )}
              <span>Run A/A simulation</span>
            </button>
          </div>

          {simResult && (
            <>
              <div className="policy-comparison-stack">
                {policies.map((policy) => {
                  const meta = POLICY_DESCRIPTIONS[policy.key] ?? {
                    name: policy.label,
                    explanation: "",
                    barColor: "var(--accent)",
                  };
                  const ratePct = policy.empirical_false_positive_rate * 100;
                  const ciLowPct = policy.wilson_95_ci.lower * 100;
                  const ciHighPct = policy.wilson_95_ci.upper * 100;
                  const barWidthPct = Math.min(
                    100,
                    (policy.empirical_false_positive_rate / maxChartRate) * 100,
                  );
                  const alphaLinePct = Math.min(
                    100,
                    (simResult.config.alpha / maxChartRate) * 100,
                  );

                  return (
                    <div key={policy.key} className="policy-chart-row">
                      <div className="policy-chart-header">
                        <span className="policy-chart-name">{meta.name}</span>
                        <div className="policy-chart-stats">
                          <span className="policy-rate-main">
                            {ratePct.toFixed(2)}% policy FP rate
                          </span>
                          <span className="policy-rate-ci">
                            95% CI [{ciLowPct.toFixed(2)}%,{" "}
                            {ciHighPct.toFixed(2)}%]
                          </span>
                        </div>
                      </div>
                      <div className="policy-bar-area">
                        <div
                          className="policy-bar-fill"
                          style={{
                            width: `${barWidthPct}%`,
                            backgroundColor: meta.barColor,
                          }}
                        />
                        <div
                          className="policy-alpha-marker"
                          style={{ left: `${alphaLinePct}%` }}
                        />
                      </div>
                      <div className="policy-chart-caption">
                        <span>{meta.explanation}</span>
                      </div>
                    </div>
                  );
                })}
              </div>

              <div className="context-banner info">
                <Info size={16} />
                <div>
                  <strong>Statistical methodology distinction:</strong> Simulated
                  false-positive rates above measure stopping-policy behavior on
                  synthetic null A/A Bernoulli trials; they are not observed
                  properties of your connected Flagsmith experiment and do not
                  reproduce Flagsmith&apos;s Bayesian engine.
                </div>
              </div>
            </>
          )}
        </div>
      </SectionCard>
    </>
  );
}
