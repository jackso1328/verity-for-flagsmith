import { BarChart3, Info, Loader2, Play } from "lucide-react";
import { CheckRow } from "../components/CheckRow";
import { FormField } from "../components/FormField";
import { MetricCard } from "../components/MetricCard";
import { PageHeader } from "../components/PageHeader";
import { SectionCard } from "../components/SectionCard";
import { LoadingState } from "../components/States";
import { VerdictCard } from "../components/VerdictCard";
import type {
  ExperimentDecisionInput,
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
      "Evaluates the experiment once at the final planned sample size using the nominal significance level.",
    barColor: "#16a34a",
  },
  repeated_peeking: {
    name: "Repeated unadjusted peeking",
    explanation:
      "Checks results at every interim look using the unadjusted significance level and stops as soon as any look crosses the threshold.",
    barColor: "#dc2626",
  },
  bonferroni_peeking: {
    name: "Bonferroni-adjusted peeking",
    explanation:
      "Checks at every interim look using a conservative per-look threshold (significance level divided by number of looks).",
    barColor: "#4f46e5",
  },
};

interface PeekGuardPageProps {
  simConfig: PeekSimulationConfig;
  onChangeSimConfig: (cfg: PeekSimulationConfig) => void;
  onRunSimulation: () => void;
  simResult: PeekSimulationResult | null;
  simLoading: boolean;

  decisionInput: ExperimentDecisionInput;
  onChangeDecisionInput: (inp: ExperimentDecisionInput) => void;
  onAnalyzeExperiment: () => void;
  decisionReport: PeekDecisionReport | null;
  decisionLoading: boolean;
}

export function PeekGuardPage({
  simConfig,
  onChangeSimConfig,
  onRunSimulation,
  simResult,
  simLoading,
  decisionInput,
  onChangeDecisionInput,
  onAnalyzeExperiment,
  decisionReport,
  decisionLoading,
}: PeekGuardPageProps) {
  const policies: PolicyResult[] = simResult
    ? [
        simResult.fixed_horizon,
        simResult.repeated_peeking,
        simResult.bonferroni_peeking,
      ]
    : [];

  // Scale chart axis dynamically to fit the highest upper CI bound cleanly (at least 25%).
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
          <span className="mode-pill mode-pill-demo">
            Simulated Demo · Peek Guard
          </span>
        }
        title="Peek Guard"
        subtitle="Understand how repeated experiment checks affect false-positive risk and evaluate sample experiment snapshots offline."
      />

      <div className="context-banner sandbox">
        <Info size={16} />
        <div>
          <strong>Simulated sample snapshot:</strong> Counts below are preloaded
          with synthetic sample data from <span className="mono">checkout_redesign</span>{" "}
          (no Flagsmith credentials required). You can edit any parameter freely.
        </div>
      </div>

      {/* B & C: A/A Simulation Section */}
      <SectionCard
        title="Simulate repeated experiment checks"
        description="Run experiments with no true treatment effect to see how different decision policies behave when you repeatedly inspect results."
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
          <div className="form-grid-3">
            <FormField
              id="sim-count"
              label="Number of simulations"
              hint="Total synthetic A/A experiments to run (both arms identical)."
            >
              <input
                id="sim-count"
                type="number"
                min={100}
                max={50000}
                className="form-input"
                value={simConfig.simulations}
                onChange={(e) =>
                  onChangeSimConfig({
                    ...simConfig,
                    simulations: Math.max(1, Number(e.target.value) || 2000),
                  })
                }
              />
            </FormField>

            <FormField
              id="sim-baseline"
              label="Baseline conversion rate"
              hint="True conversion probability in both groups (e.g. 0.10 = 10%)."
            >
              <input
                id="sim-baseline"
                type="number"
                step="0.01"
                min={0.01}
                max={0.99}
                className="form-input"
                value={simConfig.baseline_rate}
                onChange={(e) =>
                  onChangeSimConfig({
                    ...simConfig,
                    baseline_rate: Number(e.target.value) || 0.1,
                  })
                }
              />
            </FormField>

            <FormField
              id="sim-max-n"
              label="Maximum visitors per arm"
              hint="Final planned cumulative sample size in each group."
            >
              <input
                id="sim-max-n"
                type="number"
                min={20}
                max={100000}
                className="form-input"
                value={simConfig.max_n_per_arm}
                onChange={(e) =>
                  onChangeSimConfig({
                    ...simConfig,
                    max_n_per_arm: Math.max(2, Number(e.target.value) || 1000),
                  })
                }
              />
            </FormField>

            <FormField
              id="sim-looks"
              label="Number of interim looks"
              hint="Equally spaced cumulative checkpoints inspected per experiment."
            >
              <input
                id="sim-looks"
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

            <FormField
              id="sim-alpha"
              label="Significance level"
              hint="Nominal one-sided alpha threshold (e.g. 0.05 = 5%)."
            >
              <input
                id="sim-alpha"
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

            <FormField
              id="sim-seed"
              label="Random seed"
              hint="Fixed integer seed for deterministic reproduction."
            >
              <input
                id="sim-seed"
                type="number"
                className="form-input"
                value={simConfig.seed}
                onChange={(e) =>
                  onChangeSimConfig({
                    ...simConfig,
                    seed: Number(e.target.value) || 42,
                  })
                }
              />
            </FormField>
          </div>

          <div>
            <button
              type="button"
              className="btn btn-primary"
              onClick={onRunSimulation}
              disabled={simLoading}
            >
              {simLoading ? (
                <Loader2 size={16} className="spin" />
              ) : (
                <BarChart3 size={16} />
              )}
              <span>
                {simLoading ? "Running simulation..." : "Run A/A simulation"}
              </span>
            </button>
          </div>

          {simLoading && !simResult ? (
            <LoadingState message="Simulating synthetic A/A experiments..." />
          ) : simResult ? (
            <div>
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  flexWrap: "wrap",
                  gap: 8,
                  paddingTop: 8,
                  borderTop: "1px solid var(--border)",
                }}
              >
                <div>
                  <h3
                    style={{
                      margin: 0,
                      fontSize: 14.5,
                      fontWeight: 600,
                      color: "var(--text-primary)",
                    }}
                  >
                    Policy comparison ({simResult.config.simulations.toLocaleString()} A/A runs,{" "}
                    {simResult.config.looks} scheduled looks)
                  </h3>
                  <p
                    style={{
                      margin: "2px 0 0",
                      fontSize: 12.5,
                      color: "var(--text-secondary)",
                    }}
                  >
                    Vertical marker indicates the nominal significance level (
                    {(simResult.config.alpha * 100).toFixed(1)}%). Horizontal whiskers show 95%
                    Wilson confidence intervals.
                  </p>
                </div>
              </div>

              <div
                className="policy-comparison-stack"
                role="region"
                aria-label="Empirical false-positive rate comparison across stopping policies"
              >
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
                  const ciLeftPct = Math.min(
                    100,
                    (policy.wilson_95_ci.lower / maxChartRate) * 100,
                  );
                  const ciRightPct = Math.min(
                    100,
                    (policy.wilson_95_ci.upper / maxChartRate) * 100,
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
                            95% CI [{ciLowPct.toFixed(2)}%, {ciHighPct.toFixed(2)}%]
                          </span>
                        </div>
                      </div>

                      <div
                        className="policy-bar-area"
                        role="img"
                        aria-label={`${meta.name}: ${ratePct.toFixed(2)}% empirical false-positive rate, 95% Wilson interval ${ciLowPct.toFixed(2)}% to ${ciHighPct.toFixed(2)}%`}
                      >
                        <div
                          className="policy-bar-fill"
                          style={{
                            width: `${barWidthPct}%`,
                            backgroundColor: meta.barColor,
                          }}
                        />
                        <div
                          className="policy-ci-whisker"
                          style={{
                            left: `${ciLeftPct}%`,
                            width: `${Math.max(0.5, ciRightPct - ciLeftPct)}%`,
                          }}
                          title={`95% Wilson CI: [${ciLowPct.toFixed(2)}%, ${ciHighPct.toFixed(2)}%]`}
                        />
                        <div
                          className="policy-alpha-marker"
                          style={{ left: `${alphaLinePct}%` }}
                          title={`Nominal significance level: ${(simResult.config.alpha * 100).toFixed(1)}%`}
                        />
                      </div>

                      <div className="policy-chart-caption">
                        <span>{meta.explanation}</span>
                        <span className="tabular">
                          {policy.false_positives.toLocaleString()} /{" "}
                          {policy.simulations.toLocaleString()} false positives · Per-look threshold{" "}
                          <span className="mono">{policy.per_look_alpha.toFixed(4)}</span>
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>

              <div className="context-banner info" style={{ marginTop: 16 }}>
                <Info size={16} />
                <div>
                  <strong>Statistical methodology note:</strong> Control and Treatment are simulated
                  with the exact same conversion probability ({simResult.config.baseline_rate}) under
                  independent Bernoulli trials and evaluated with a pooled one-sided two-proportion
                  z-test (requiring all expected contingency-table counts &ge;{" "}
                  {simResult.min_expected_cell_count}
                  {simResult.insufficient_sample_looks > 0
                    ? `; ${simResult.insufficient_sample_looks} insufficient-sample look checks were skipped and never counted as significant`
                    : ""}
                  ). This illustrates frequentist optional-stopping risk and does{" "}
                  <strong>not</strong> reproduce or audit Flagsmith&apos;s built-in Bayesian
                  experimentation engine.
                </div>
              </div>
            </div>
          ) : null}
        </div>
      </SectionCard>

      {/* D, E, F: Experiment Snapshot Inspector */}
      <SectionCard
        title="Evaluate an experiment"
        description="Check whether the current experiment has sufficient evidence to support a decision."
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
          <div className="form-grid-3">
            <div className="form-group-card">
              <h3 className="form-group-title">
                <span>Control group</span>
                <span style={{ fontSize: 12, fontWeight: 500, color: "var(--text-secondary)" }}>
                  {decisionInput.control_visitors > 0
                    ? `${((decisionInput.control_conversions / decisionInput.control_visitors) * 100).toFixed(2)}% rate`
                    : ""}
                </span>
              </h3>
              <FormField id="dec-ctrl-vis" label="Visitors">
                <input
                  id="dec-ctrl-vis"
                  type="number"
                  min={1}
                  className="form-input"
                  value={decisionInput.control_visitors}
                  onChange={(e) =>
                    onChangeDecisionInput({
                      ...decisionInput,
                      control_visitors: Math.max(1, Number(e.target.value) || 1),
                    })
                  }
                />
              </FormField>
              <FormField id="dec-ctrl-conv" label="Conversions">
                <input
                  id="dec-ctrl-conv"
                  type="number"
                  min={0}
                  className="form-input"
                  value={decisionInput.control_conversions}
                  onChange={(e) =>
                    onChangeDecisionInput({
                      ...decisionInput,
                      control_conversions: Math.max(0, Number(e.target.value) || 0),
                    })
                  }
                />
              </FormField>
            </div>

            <div className="form-group-card">
              <h3 className="form-group-title">
                <span>Treatment group</span>
                <span style={{ fontSize: 12, fontWeight: 500, color: "var(--text-secondary)" }}>
                  {decisionInput.treatment_visitors > 0
                    ? `${((decisionInput.treatment_conversions / decisionInput.treatment_visitors) * 100).toFixed(2)}% rate`
                    : ""}
                </span>
              </h3>
              <FormField id="dec-trt-vis" label="Visitors">
                <input
                  id="dec-trt-vis"
                  type="number"
                  min={1}
                  className="form-input"
                  value={decisionInput.treatment_visitors}
                  onChange={(e) =>
                    onChangeDecisionInput({
                      ...decisionInput,
                      treatment_visitors: Math.max(1, Number(e.target.value) || 1),
                    })
                  }
                />
              </FormField>
              <FormField id="dec-trt-conv" label="Conversions">
                <input
                  id="dec-trt-conv"
                  type="number"
                  min={0}
                  className="form-input"
                  value={decisionInput.treatment_conversions}
                  onChange={(e) =>
                    onChangeDecisionInput({
                      ...decisionInput,
                      treatment_conversions: Math.max(0, Number(e.target.value) || 0),
                    })
                  }
                />
              </FormField>
            </div>

            <div className="form-group-card">
              <h3 className="form-group-title">
                <span>Decision policy</span>
              </h3>
              <FormField
                id="dec-planned-n"
                label="Planned visitors per arm"
                hint="Target sample size before calling a winner."
              >
                <input
                  id="dec-planned-n"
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
                id="dec-looks"
                label="Number of planned interim looks"
                hint="How many times results are inspected."
              >
                <input
                  id="dec-looks"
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
              onClick={onAnalyzeExperiment}
              disabled={decisionLoading}
            >
              {decisionLoading ? (
                <Loader2 size={16} className="spin" />
              ) : (
                <Play size={16} />
              )}
              <span>
                {decisionLoading ? "Analyzing experiment..." : "Analyze experiment"}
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
              progressPct={decisionReport.sample_progress_pct ?? undefined}
              caption={
                decisionReport.sample_progress_pct !== null
                  ? `${decisionReport.sample_progress_pct.toFixed(1)}% of planned sample horizon`
                  : "Planned horizon unconfigured"
              }
              status={
                (decisionReport.sample_progress_pct ?? 0) >= 100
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
              caption={`${decisionInput.control_visitors.toLocaleString()} control vs ${decisionInput.treatment_visitors.toLocaleString()} treatment`}
              status={
                decisionReport.srm_p_value !== null &&
                decisionReport.srm_p_value < 0.001
                  ? "RED"
                  : "GREEN"
              }
            />

            <MetricCard
              label="Observed statistical result"
              value={
                decisionReport.observed_one_sided_p_value !== null
                  ? `p = ${decisionReport.observed_one_sided_p_value.toFixed(4)}`
                  : "Insufficient counts"
              }
              caption={
                decisionReport.bonferroni_alpha !== null
                  ? `Schedule-safe threshold across ${decisionInput.looks_performed} look(s): p < ${decisionReport.bonferroni_alpha.toFixed(4)}`
                  : "Threshold unavailable"
              }
              status={
                decisionReport.observed_one_sided_p_value !== null &&
                decisionReport.bonferroni_alpha !== null &&
                decisionReport.observed_one_sided_p_value <
                  decisionReport.bonferroni_alpha &&
                (decisionReport.sample_progress_pct ?? 0) >= 100
                  ? "GREEN"
                  : "YELLOW"
              }
            />
          </div>

          <SectionCard
            title="Decision diagnostic checks"
            description="Individual integrity and multiple-testing checks evaluated on your experiment snapshot."
          >
            <div className="check-list">
              {decisionReport.checks.map((check) => (
                <CheckRow
                  key={check.name}
                  check={check}
                  extraEvidence={
                    check.name === "peek_multiple_looks_discipline" &&
                    decisionReport.simulated_unadjusted_fp_rate !== null &&
                    decisionReport.simulated_fixed_horizon_fp_rate !== null
                      ? [
                          `Simulated unadjusted A/A FP risk: ${(decisionReport.simulated_unadjusted_fp_rate * 100).toFixed(1)}%`,
                          `Fixed-horizon A/A FP rate: ${(decisionReport.simulated_fixed_horizon_fp_rate * 100).toFixed(1)}%`,
                        ]
                      : undefined
                  }
                />
              ))}
            </div>
          </SectionCard>
        </>
      ) : null}
    </>
  );
}
