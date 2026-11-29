import { useEffect, useState } from "react";
import {
  AlertCircle,
  BarChart3,
  CheckCircle2,
  Download,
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
  experimentData: LiveExperimentDataView | null;
  decisionInput: ExperimentDecisionInput;
  onChangeDecisionInput: (inp: ExperimentDecisionInput) => void;
  onAnalyzeExperiment: (overrideInput?: ExperimentDecisionInput) => void;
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
  experimentData,
  decisionInput,
  onChangeDecisionInput,
  onAnalyzeExperiment,
  decisionReport,
  decisionLoading,
  simConfig,
  onChangeSimConfig,
  onRunSimulation,
  simResult,
  simLoading,
  onNavigateLive,
}: LivePeekGuardPageProps) {
  const [dataOrigin, setDataOrigin] = useState<"live_flagsmith" | "manual">(
    experimentData?.can_populate_peek_guard ? "live_flagsmith" : "manual",
  );

  useEffect(() => {
    if (
      experimentData?.can_populate_peek_guard &&
      experimentData.mapped_control_visitors !== null &&
      experimentData.mapped_control_conversions !== null &&
      experimentData.mapped_treatment_visitors !== null &&
      experimentData.mapped_treatment_conversions !== null
    ) {
      const nextInput: ExperimentDecisionInput = {
        ...decisionInput,
        experiment_name: experimentData.name,
        control_visitors: experimentData.mapped_control_visitors,
        control_conversions: experimentData.mapped_control_conversions,
        treatment_visitors: experimentData.mapped_treatment_visitors,
        treatment_conversions: experimentData.mapped_treatment_conversions,
        reported_win_probability: experimentData.mapped_reported_win_prob,
      };
      onChangeDecisionInput(nextInput);
      setDataOrigin("live_flagsmith");
    } else {
      setDataOrigin("manual");
    }
    // Sync when selected experiment data changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [experimentData?.experiment_id, experimentData?.can_populate_peek_guard]);

  function handleReloadLiveCounts() {
    if (
      !experimentData?.can_populate_peek_guard ||
      experimentData.mapped_control_visitors === null ||
      experimentData.mapped_control_conversions === null ||
      experimentData.mapped_treatment_visitors === null ||
      experimentData.mapped_treatment_conversions === null
    ) {
      return;
    }
    const synced: ExperimentDecisionInput = {
      ...decisionInput,
      experiment_name: experimentData.name,
      control_visitors: experimentData.mapped_control_visitors,
      control_conversions: experimentData.mapped_control_conversions,
      treatment_visitors: experimentData.mapped_treatment_visitors,
      treatment_conversions: experimentData.mapped_treatment_conversions,
      reported_win_probability: experimentData.mapped_reported_win_prob,
    };
    onChangeDecisionInput(synced);
    setDataOrigin("live_flagsmith");
    onAnalyzeExperiment(synced);
  }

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

  const minCurrentArmVisitors = Math.min(
    decisionInput.control_visitors,
    decisionInput.treatment_visitors,
  );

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
        subtitle="Evaluate real Flagsmith experiment counts for Sample Ratio Mismatch and peeking risk, or use explicit manual snapshot fallback when results are uncomputed."
      />

      {/* Live Experiment Data Source Status */}
      {!experimentData ? (
        <div className="context-banner sandbox">
          <AlertCircle size={16} />
          <div>
            <strong>No live experiment selected:</strong> Select an experiment on
            the <strong>Experiments</strong> page to load live Flagsmith counts,
            or evaluate a manual snapshot below.
            <div style={{ marginTop: 8 }}>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => onNavigateLive("live_experiments")}
              >
                <FlaskConical size={14} />
                <span>Select experiment</span>
              </button>
            </div>
          </div>
        </div>
      ) : experimentData.can_populate_peek_guard ? (
        <div
          className="context-banner"
          style={{
            background: "var(--green-bg)",
            borderColor: "var(--green-border)",
            color: "var(--green-text)",
          }}
        >
          <CheckCircle2 size={16} />
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              width: "100%",
              gap: 12,
              flexWrap: "wrap",
            }}
          >
            <div>
              <strong>
                Live Flagsmith results loaded for{" "}
                <span className="mono">{experimentData.name}</span>:
              </strong>{" "}
              Control {experimentData.mapped_control_visitors?.toLocaleString()}{" "}
              visitors ({experimentData.mapped_control_conversions} conversions)
              · Treatment{" "}
              {experimentData.mapped_treatment_visitors?.toLocaleString()}{" "}
              visitors ({experimentData.mapped_treatment_conversions}{" "}
              conversions).
            </div>
            <button
              type="button"
              className="btn btn-sm"
              onClick={handleReloadLiveCounts}
            >
              <Download size={14} />
              <span>Sync &amp; evaluate live counts</span>
            </button>
          </div>
        </div>
      ) : (
        <div className="context-banner sandbox">
          <AlertCircle size={16} />
          <div>
            <strong>
              Experiment results not accessible for{" "}
              <span className="mono">{experimentData.name}</span>
            </strong>
            <div style={{ marginTop: 4 }}>
              {experimentData.results_unavailable_reason ??
                "Flagsmith has not returned computed visitor and conversion counts for this experiment."}
            </div>
            {experimentData.missing_data_source && (
              <div style={{ marginTop: 4 }}>
                <strong>Missing data source:</strong>{" "}
                {experimentData.missing_data_source}
              </div>
            )}
            <div style={{ marginTop: 6 }}>
              Verity never invents live numbers. Use the{" "}
              <strong>Manual experiment snapshot fallback</strong> below if you
              want to test specific visitor and conversion counts manually.
            </div>
          </div>
        </div>
      )}

      {/* Snapshot Evaluation (Live-populated or Manual Fallback) */}
      <SectionCard
        title={
          dataOrigin === "live_flagsmith"
            ? `Evaluate live experiment (${decisionInput.experiment_name})`
            : "Manual experiment snapshot fallback"
        }
        description={
          dataOrigin === "live_flagsmith"
            ? "Visitor and conversion counts below were populated from Flagsmith's stored results endpoint. Set your planned sample horizon and number of interim looks."
            : "Explicit manual entry fallback — counts below are user-supplied, not read from Flagsmith."
        }
        action={
          <StatusBadge
            status={dataOrigin === "live_flagsmith" ? "GREEN" : "YELLOW"}
            label={
              dataOrigin === "live_flagsmith"
                ? "Live Flagsmith data"
                : "Manual fallback"
            }
          />
        }
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
          <div className="form-grid-3">
            <div className="form-group-card">
              <h3 className="form-group-title">
                <span>Control group</span>
                <span
                  style={{
                    fontSize: 12,
                    fontWeight: 500,
                    color: "var(--text-secondary)",
                  }}
                >
                  {decisionInput.control_visitors > 0
                    ? `${((decisionInput.control_conversions / decisionInput.control_visitors) * 100).toFixed(2)}%`
                    : ""}
                </span>
              </h3>
              <FormField id="live-dec-ctrl-vis" label="Visitors">
                <input
                  id="live-dec-ctrl-vis"
                  type="number"
                  min={1}
                  className="form-input"
                  value={decisionInput.control_visitors}
                  onChange={(e) => {
                    setDataOrigin("manual");
                    onChangeDecisionInput({
                      ...decisionInput,
                      control_visitors: Math.max(
                        1,
                        Number(e.target.value) || 1,
                      ),
                    });
                  }}
                />
              </FormField>
              <FormField id="live-dec-ctrl-conv" label="Conversions">
                <input
                  id="live-dec-ctrl-conv"
                  type="number"
                  min={0}
                  className="form-input"
                  value={decisionInput.control_conversions}
                  onChange={(e) => {
                    setDataOrigin("manual");
                    onChangeDecisionInput({
                      ...decisionInput,
                      control_conversions: Math.max(
                        0,
                        Number(e.target.value) || 0,
                      ),
                    });
                  }}
                />
              </FormField>
            </div>

            <div className="form-group-card">
              <h3 className="form-group-title">
                <span>Treatment group</span>
                <span
                  style={{
                    fontSize: 12,
                    fontWeight: 500,
                    color: "var(--text-secondary)",
                  }}
                >
                  {decisionInput.treatment_visitors > 0
                    ? `${((decisionInput.treatment_conversions / decisionInput.treatment_visitors) * 100).toFixed(2)}%`
                    : ""}
                </span>
              </h3>
              <FormField id="live-dec-trt-vis" label="Visitors">
                <input
                  id="live-dec-trt-vis"
                  type="number"
                  min={1}
                  className="form-input"
                  value={decisionInput.treatment_visitors}
                  onChange={(e) => {
                    setDataOrigin("manual");
                    onChangeDecisionInput({
                      ...decisionInput,
                      treatment_visitors: Math.max(
                        1,
                        Number(e.target.value) || 1,
                      ),
                    });
                  }}
                />
              </FormField>
              <FormField id="live-dec-trt-conv" label="Conversions">
                <input
                  id="live-dec-trt-conv"
                  type="number"
                  min={0}
                  className="form-input"
                  value={decisionInput.treatment_conversions}
                  onChange={(e) => {
                    setDataOrigin("manual");
                    onChangeDecisionInput({
                      ...decisionInput,
                      treatment_conversions: Math.max(
                        0,
                        Number(e.target.value) || 0,
                      ),
                    });
                  }}
                />
              </FormField>
            </div>

            <div className="form-group-card">
              <h3 className="form-group-title">
                <span>Decision policy</span>
              </h3>
              <FormField
                id="live-dec-planned-n"
                label="Planned visitors per arm"
                hint="Target sample size before calling a winner."
              >
                <input
                  id="live-dec-planned-n"
                  type="number"
                  min={10}
                  className="form-input"
                  value={decisionInput.planned_n_per_arm}
                  onChange={(e) =>
                    onChangeDecisionInput({
                      ...decisionInput,
                      planned_n_per_arm: Math.max(
                        10,
                        Number(e.target.value) || 2500,
                      ),
                    })
                  }
                />
              </FormField>
              <FormField
                id="live-dec-looks"
                label="Planned interim looks"
                hint="Number of times results are inspected."
              >
                <input
                  id="live-dec-looks"
                  type="number"
                  min={1}
                  max={1000}
                  className="form-input"
                  value={decisionInput.looks_performed}
                  onChange={(e) =>
                    onChangeDecisionInput({
                      ...decisionInput,
                      looks_performed: Math.max(1, Number(e.target.value) || 1),
                    })
                  }
                />
              </FormField>
            </div>
          </div>

          <div>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => onAnalyzeExperiment()}
              disabled={decisionLoading}
            >
              {decisionLoading ? (
                <Loader2 size={16} className="spin" />
              ) : (
                <Play size={16} />
              )}
              <span>
                {decisionLoading
                  ? "Evaluating snapshot..."
                  : dataOrigin === "live_flagsmith"
                    ? "Evaluate live Flagsmith counts"
                    : "Evaluate manual snapshot"}
              </span>
            </button>
          </div>
        </div>
      </SectionCard>

      {decisionLoading && !decisionReport ? (
        <LoadingState message="Evaluating experiment decision safety..." />
      ) : decisionReport ? (
        <>
          <VerdictCard
            status={decisionReport.status}
            headline={decisionReport.headline}
            explanation={`Control converted at ${(decisionReport.control_rate * 100).toFixed(2)}% vs Treatment at ${(decisionReport.treatment_rate * 100).toFixed(2)}%${decisionReport.relative_lift_pct !== null ? ` (${decisionReport.relative_lift_pct >= 0 ? "+" : ""}${decisionReport.relative_lift_pct.toFixed(1)}% relative change)` : ""}.`}
            recommendation={decisionReport.recommendation}
          />

          <div className="metrics-grid-3">
            <MetricCard
              label="Current vs planned visitors per arm"
              value={`${minCurrentArmVisitors.toLocaleString()} / ${decisionInput.planned_n_per_arm.toLocaleString()}`}
              progressPct={decisionReport.sample_progress_pct}
              caption={`${decisionReport.sample_progress_pct.toFixed(1)}% of planned sample horizon`}
              status={
                decisionReport.sample_progress_pct >= 100 ? "GREEN" : "YELLOW"
              }
            />

            <MetricCard
              label="Traffic allocation (SRM)"
              value={`p = ${decisionReport.srm_p_value.toFixed(3)}`}
              caption={`${decisionInput.control_visitors.toLocaleString()} control vs ${decisionInput.treatment_visitors.toLocaleString()} treatment`}
              status={decisionReport.srm_p_value < 0.001 ? "RED" : "GREEN"}
            />

            <MetricCard
              label="Observed statistical result"
              value={
                decisionReport.observed_one_sided_p_value !== null
                  ? `p = ${decisionReport.observed_one_sided_p_value.toFixed(4)}`
                  : "Insufficient counts"
              }
              caption={`Schedule-safe threshold across ${decisionInput.looks_performed} look(s): p < ${decisionReport.bonferroni_alpha.toFixed(4)}`}
              status={
                decisionReport.observed_one_sided_p_value !== null &&
                decisionReport.observed_one_sided_p_value <
                  decisionReport.bonferroni_alpha &&
                decisionReport.sample_progress_pct >= 100
                  ? "GREEN"
                  : "YELLOW"
              }
            />
          </div>

          <SectionCard
            title="Decision diagnostic checks"
            description="Individual integrity and multiple-testing checks evaluated on this snapshot."
          >
            <div className="check-list">
              {decisionReport.checks.map((check) => (
                <CheckRow key={check.name} check={check} />
              ))}
            </div>
          </SectionCard>
        </>
      ) : null}

      {/* Monte Carlo A/A Simulator */}
      <SectionCard
        title="Monte Carlo A/A false-positive simulator"
        description="Simulate null-effect experiments under your look schedule to quantify unadjusted optional-stopping risk."
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
          <div className="form-grid-3">
            <FormField id="live-sim-count" label="Number of simulations">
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

            <FormField id="live-sim-looks" label="Number of interim looks">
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
                            {ratePct.toFixed(2)}% false-positive rate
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
                  <strong>Statistical methodology distinction:</strong> Peek
                  Guard evaluates frequentist two-proportion z-tests and Sample
                  Ratio Mismatch chi-square checks. It does{" "}
                  <strong>not</strong> reproduce or audit Flagsmith&apos;s
                  built-in Bayesian posterior engine.
                </div>
              </div>
            </>
          )}
        </div>
      </SectionCard>
    </>
  );
}
