import { useEffect, useState } from "react";
import {
  evaluateVerdict,
  fetchHealth,
  fetchPresets,
  runCanary,
  runPeekAnalyze,
  runPeekSimulation,
} from "./api";
import type {
  CanaryReport,
  CanarySpec,
  ExecutionMode,
  ExperimentDecisionInput,
  FaultMode,
  HealthReport,
  PeekDecisionReport,
  PeekSimulationConfig,
  PeekSimulationResult,
  ScenarioPreset,
  VerificationStatus,
  VerityVerdictReport,
} from "./types";

type TabKey = "overview" | "canary" | "peek" | "ci";

const FAULT_LABELS: Record<FaultMode, { title: string; hint: string }> = {
  none: {
    title: "Healthy Instrumentation (No Fault)",
    hint: "Emits `$flag_exposure` with variant keys and matching `'purchase'` events.",
  },
  case_mismatch: {
    title: "Case Mismatch ('Purchase' vs 'purchase')",
    hint: "Simulates an SDK typo sending `'Purchase'` while the Flagsmith metric expects `'purchase'`.",
  },
  missing_variant_key: {
    title: "Missing Variation Key on Exposure",
    hint: "Simulates a multivariate option created without a variation key -> 0 exposures attributed.",
  },
  unidentified_conversion: {
    title: "Mismatched User Identity on Conversion",
    hint: "Exposure uses user ID while conversion uses anonymous session ID -> join fails.",
  },
  dropped_events: {
    title: "80% Dropped Conversion Telemetry",
    hint: "Simulates network/flush loss before buffered conversion events reach the warehouse.",
  },
};

function StatusBadge({
  status,
  label,
}: {
  status: VerificationStatus;
  label?: string;
}) {
  return (
    <span className={`badge badge-${status}`}>
      <span className="badge-dot" />
      {label ?? status}
    </span>
  );
}

export default function App() {
  const [activeTab, setActiveTab] = useState<TabKey>("overview");
  const [presets, setPresets] = useState<ScenarioPreset[]>([]);
  const [flagsmithConfigured, setFlagsmithConfigured] = useState(false);
  const [missingVars, setMissingVars] = useState<string[]>([]);
  const [selectedPresetId, setSelectedPresetId] = useState("checkout_peeking_yellow");

  const [verdict, setVerdict] = useState<VerityVerdictReport | null>(null);
  const [verdictLoading, setVerdictLoading] = useState(false);

  const [canaryMode, setCanaryMode] = useState<ExecutionMode>("sandbox_simulation");
  const [canarySpec, setCanarySpec] = useState<CanarySpec>({
    experiment_name: "checkout-canary",
    feature_name: "checkout_design_canary",
    expected_event_name: "purchase",
    control_key: "control",
    treatment_key: "redesign",
    exposures_per_variant: 500,
    control_conversion_rate: 0.1,
    treatment_conversion_rate: 0.14,
    fault_mode: "none",
    seed: 42,
  });
  const [canaryReport, setCanaryReport] = useState<CanaryReport | null>(null);
  const [canaryLoading, setCanaryLoading] = useState(false);

  const [simConfig, setSimConfig] = useState<PeekSimulationConfig>({
    simulations: 5000,
    baseline_rate: 0.1,
    max_n_per_arm: 1000,
    looks: 10,
    alpha: 0.05,
    seed: 42,
  });
  const [simResult, setSimResult] = useState<PeekSimulationResult | null>(null);
  const [simLoading, setSimLoading] = useState(false);

  const [decisionInput, setDecisionInput] = useState<ExperimentDecisionInput>({
    experiment_name: "checkout-redesign",
    control_visitors: 1000,
    control_conversions: 100,
    treatment_visitors: 1000,
    treatment_conversions: 122,
    planned_n_per_arm: 2500,
    looks_performed: 7,
    nominal_alpha: 0.05,
    expected_treatment_traffic_share: 0.5,
    reported_win_probability: 0.96,
    simulations: 2000,
    seed: 42,
  });
  const [decisionReport, setDecisionReport] = useState<PeekDecisionReport | null>(null);
  const [decisionLoading, setDecisionLoading] = useState(false);

  const [healthReport, setHealthReport] = useState<HealthReport | null>(null);
  const [healthLoading, setHealthLoading] = useState(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  useEffect(() => {
    void (async () => {
      try {
        const meta = await fetchPresets();
        setPresets(meta.presets);
        setFlagsmithConfigured(meta.flagsmith_configured);
        setMissingVars(meta.missing_flagsmith_vars);

        const initial = meta.presets[0];
        if (initial) {
          setSelectedPresetId(initial.id);
          const v = await evaluateVerdict(
            "sandbox_simulation",
            initial.canary_spec,
            initial.decision_input,
          );
          setVerdict(v);
          setCanaryReport(v.canary);
          setDecisionReport(v.peek_guard);
          setSimResult(v.peek_guard.simulation);
        }
        const shallow = await fetchHealth(false);
        setHealthReport(shallow);
      } catch (err) {
        setErrorBanner(err instanceof Error ? err.message : String(err));
      }
    })();
  }, []);

  async function handleSelectPreset(preset: ScenarioPreset) {
    setSelectedPresetId(preset.id);
    setVerdictLoading(true);
    setErrorBanner(null);
    try {
      const next = await evaluateVerdict(
        "sandbox_simulation",
        preset.canary_spec,
        preset.decision_input,
      );
      setVerdict(next);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setVerdictLoading(false);
    }
  }

  async function handleRunCanary() {
    setCanaryLoading(true);
    setErrorBanner(null);
    try {
      const res = await runCanary(canaryMode, canarySpec);
      setCanaryReport(res);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setCanaryLoading(false);
    }
  }

  async function handleRunSimulation() {
    setSimLoading(true);
    setErrorBanner(null);
    try {
      const res = await runPeekSimulation(simConfig);
      setSimResult(res);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setSimLoading(false);
    }
  }

  async function handleAnalyzeDecision() {
    setDecisionLoading(true);
    setErrorBanner(null);
    try {
      const res = await runPeekAnalyze(decisionInput);
      setDecisionReport(res);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setDecisionLoading(false);
    }
  }

  async function handleCheckHealth(deep: boolean) {
    setHealthLoading(true);
    setErrorBanner(null);
    try {
      const res = await fetchHealth(deep);
      setHealthReport(res);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setHealthLoading(false);
    }
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <div className="brand-mark">V</div>
            <div>
              <div className="brand-title">Verity for Flagsmith</div>
              <div className="brand-subtitle">
                Flagsmith measures the experiment. Verity checks whether the measurement can be trusted.
              </div>
            </div>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <StatusBadge
              status={flagsmithConfigured ? "GREEN" : "UNKNOWN"}
              label={
                flagsmithConfigured
                  ? "Flagsmith Env Configured"
                  : "Sandbox Mode · Live Flagsmith Unconfigured"
              }
            />
          </div>
        </div>
      </header>

      <nav className="nav-bar">
        <div className="nav-inner">
          {(
            [
              ["overview", "1. Combined Verdict"],
              ["canary", "2. Checkout Demo & Canary"],
              ["peek", "3. Peek Guard Lab"],
              ["ci", "4. Self-Hosted Flagsmith & CI Gate"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              className={`nav-tab ${activeTab === key ? "active" : ""}`}
              onClick={() => setActiveTab(key)}
            >
              {label}
            </button>
          ))}
        </div>
      </nav>

      <main className="main-container">
        {errorBanner && (
          <div className="discrepancy-box">
            <strong>Request Error:</strong> {errorBanner}
          </div>
        )}

        {activeTab === "overview" && (
          <>
            <section className="card">
              <div className="card-header">
                <div>
                  <h2 className="card-title">Interactive Checkout Experiment Scenarios</h2>
                  <p className="card-subtitle">
                    Select a scenario to see how Verity combines Ground-Truth Canary (pipeline health) and
                    Peek Guard (decision safety) into one actionable verdict.
                  </p>
                </div>
              </div>

              <div className="grid-3">
                {presets.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    className={`preset-btn ${selectedPresetId === p.id ? "selected" : ""}`}
                    onClick={() => void handleSelectPreset(p)}
                    disabled={verdictLoading}
                  >
                    <StatusBadge status={p.expected_verdict} />
                    <div className="preset-title">{p.title}</div>
                    <p className="preset-desc">{p.subtitle}</p>
                  </button>
                ))}
              </div>
            </section>

            {verdict && (
              <>
                <section className={`verdict-banner status-${verdict.status}`}>
                  <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
                    <StatusBadge status={verdict.status} label={`VERITY VERDICT · ${verdict.status}`} />
                    <span className="mono" style={{ fontSize: 12, color: "var(--text-muted)" }}>
                      mode:{" "}
                      {verdict.mode === "live_flagsmith"
                        ? "live_flagsmith"
                        : "sandbox_simulation (offline)"}
                    </span>
                  </div>
                  <h1 className="verdict-headline">{verdict.headline}</h1>
                  <p className="verdict-explanation">{verdict.explanation}</p>
                  <div className="verdict-rec">
                    <strong>Recommendation:</strong> {verdict.recommendation}
                  </div>
                </section>

                <div className="grid-2">
                  <section className="card">
                    <div className="card-header">
                      <div>
                        <h3 className="card-title">Ground-Truth Canary · Pipeline Health</h3>
                        <p className="card-subtitle">
                          Feature <span className="mono">{verdict.canary.spec.feature_name}</span> · Event{" "}
                          <span className="mono">&apos;{verdict.canary.spec.expected_event_name}&apos;</span>
                        </p>
                      </div>
                      <StatusBadge status={verdict.canary.status} />
                    </div>
                    <p style={{ margin: "0 0 12px", color: "var(--text-secondary)", fontSize: 13 }}>
                      {verdict.canary.summary}
                    </p>
                    <table className="data-table tabular">
                      <thead>
                        <tr>
                          <th>Metric</th>
                          <th>Expected</th>
                          <th>Observed</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr>
                          <td>Total Exposures</td>
                          <td className="mono">
                            {Object.values(verdict.canary.expected_exposures).reduce((a, b) => a + b, 0)}
                          </td>
                          <td className="mono">
                            {Object.values(verdict.canary.observed_exposures).reduce((a, b) => a + b, 0)}
                          </td>
                        </tr>
                        <tr>
                          <td>Attributed Conversions</td>
                          <td className="mono">
                            {Object.values(verdict.canary.expected_conversions).reduce((a, b) => a + b, 0)}
                          </td>
                          <td className="mono">
                            {Object.values(verdict.canary.observed_attributed_conversions).reduce(
                              (a, b) => a + b,
                              0,
                            )}
                          </td>
                        </tr>
                      </tbody>
                    </table>
                    {verdict.canary.discrepancies.map((d, i) => (
                      <div key={i} className="discrepancy-box" style={{ marginTop: 12 }}>
                        <strong>Root-cause diagnosis ({d.category}):</strong> {d.likely_cause}
                      </div>
                    ))}
                  </section>

                  <section className="card">
                    <div className="card-header">
                      <div>
                        <h3 className="card-title">Peek Guard · Decision Safety</h3>
                        <p className="card-subtitle">
                          Experiment <span className="mono">{verdict.peek_guard.experiment_name}</span>
                        </p>
                      </div>
                      <StatusBadge status={verdict.peek_guard.status} />
                    </div>
                    <p style={{ margin: "0 0 12px", color: "var(--text-secondary)", fontSize: 13 }}>
                      {verdict.peek_guard.headline}
                    </p>
                    <table className="data-table tabular">
                      <tbody>
                        <tr>
                          <td>Conversion Rate (Control vs Redesign)</td>
                          <td className="mono">
                            {(verdict.peek_guard.control_rate * 100).toFixed(2)}% vs{" "}
                            {(verdict.peek_guard.treatment_rate * 100).toFixed(2)}%
                          </td>
                        </tr>
                        <tr>
                          <td>Planned Sample Progress</td>
                          <td className="mono">{verdict.peek_guard.sample_progress_pct.toFixed(1)}%</td>
                        </tr>
                        <tr>
                          <td>Simulated Unadjusted Peek FP Risk</td>
                          <td className="mono">
                            {(verdict.peek_guard.simulated_unadjusted_fp_rate * 100).toFixed(1)}%
                          </td>
                        </tr>
                        <tr>
                          <td>Schedule-Safe Threshold (Bonferroni)</td>
                          <td className="mono">p &lt; {verdict.peek_guard.bonferroni_alpha.toFixed(4)}</td>
                        </tr>
                      </tbody>
                    </table>
                  </section>
                </div>

                <section className="card">
                  <div className="card-header">
                    <div>
                      <h3 className="card-title">CLI Release Gate Equivalent</h3>
                      <p className="card-subtitle">
                        Run the exact same check in your terminal or CI pipeline (non-zero exit blocks unsafe
                        releases; never modifies production flags).
                      </p>
                    </div>
                  </div>
                  <pre className="code-block mono">
                    {`verity gate ${verdict.experiment_name} --preset ${selectedPresetId}`}
                  </pre>
                </section>
              </>
            )}
          </>
        )}

        {activeTab === "canary" && (
          <>
            <section className="card">
              <div className="card-header">
                <div>
                  <h2 className="card-title">Demo Checkout Experiment & Fault-Injection Switches</h2>
                  <p className="card-subtitle">
                    Generate deterministic exposures and conversions for Version A vs Version B, inject real
                    instrumentation bugs, and verify that Ground-Truth Canary diagnoses the root cause.
                  </p>
                </div>
              </div>

              <div className="grid-2" style={{ marginBottom: 18 }}>
                <div className="checkout-mock">
                  <div style={{ fontSize: 11.5, color: "var(--text-muted)", fontWeight: 600 }}>
                    VARIANT KEY: <span className="mono">control</span>
                  </div>
                  <div style={{ fontWeight: 600, marginTop: 4 }}>Version A — Standard Multi-Step Checkout</div>
                  <div style={{ fontSize: 12.5, color: "var(--text-secondary)", marginTop: 2 }}>
                    Baseline conversion rate {(canarySpec.control_conversion_rate * 100).toFixed(0)}%
                  </div>
                  <span className="checkout-cta">Continue to Billing →</span>
                </div>
                <div className="checkout-mock">
                  <div style={{ fontSize: 11.5, color: "var(--text-muted)", fontWeight: 600 }}>
                    VARIANT KEY: <span className="mono">redesign</span>
                  </div>
                  <div style={{ fontWeight: 600, marginTop: 4 }}>Version B — One-Page Express Checkout</div>
                  <div style={{ fontSize: 12.5, color: "var(--text-secondary)", marginTop: 2 }}>
                    Simulated conversion rate {(canarySpec.treatment_conversion_rate * 100).toFixed(0)}%
                  </div>
                  <span className="checkout-cta">Complete Order · $49.00</span>
                </div>
              </div>

              <div className="form-grid" style={{ marginBottom: 14 }}>
                <div className="field" style={{ gridColumn: "span 2" }}>
                  <label htmlFor="fault-select">Fault-Injection Switch</label>
                  <select
                    id="fault-select"
                    value={canarySpec.fault_mode}
                    onChange={(e) =>
                      setCanarySpec({ ...canarySpec, fault_mode: e.target.value as FaultMode })
                    }
                  >
                    {(Object.keys(FAULT_LABELS) as FaultMode[]).map((k) => (
                      <option key={k} value={k}>
                        {FAULT_LABELS[k].title}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="field">
                  <label htmlFor="mode-select">Execution Target</label>
                  <select
                    id="mode-select"
                    value={canaryMode}
                    onChange={(e) => setCanaryMode(e.target.value as ExecutionMode)}
                  >
                    <option value="sandbox_simulation">Sandbox Simulation (Offline)</option>
                    <option value="live_flagsmith">Live Self-Hosted Flagsmith</option>
                  </select>
                </div>

                <div className="field">
                  <label htmlFor="exp-per-arm">Exposures / Variant</label>
                  <input
                    id="exp-per-arm"
                    type="number"
                    min={20}
                    max={5000}
                    value={canarySpec.exposures_per_variant}
                    onChange={(e) =>
                      setCanarySpec({
                        ...canarySpec,
                        exposures_per_variant: Number(e.target.value) || 250,
                      })
                    }
                  />
                </div>
              </div>

              <div className="notice-box" style={{ marginBottom: 14 }}>
                {FAULT_LABELS[canarySpec.fault_mode].hint}
              </div>

              <button
                type="button"
                className="btn btn-primary"
                onClick={() => void handleRunCanary()}
                disabled={canaryLoading}
              >
                {canaryLoading ? "Running Canary..." : "Run Ground-Truth Canary"}
              </button>
            </section>

            {canaryReport && (
              <section className="card">
                <div className="card-header">
                  <div>
                    <h3 className="card-title">Canary Verification Report</h3>
                    <p className="card-subtitle">{canaryReport.summary}</p>
                  </div>
                  <StatusBadge status={canaryReport.status} />
                </div>

                {canaryReport.discrepancies.map((d, idx) => (
                  <div key={idx} className="discrepancy-box" style={{ marginBottom: 14 }}>
                    <div style={{ fontWeight: 600, marginBottom: 4 }}>
                      Likely cause ({d.category}): {d.likely_cause}
                    </div>
                    <div className="mono" style={{ fontSize: 12 }}>
                      Expected: {d.expected} | Observed: {d.observed}
                    </div>
                  </div>
                ))}

                {Object.keys(canaryReport.observed_exposures).length > 0 && (
                  <table className="data-table tabular" style={{ marginBottom: 16 }}>
                    <thead>
                      <tr>
                        <th>Variant</th>
                        <th>Expected Exposures</th>
                        <th>Observed Exposures</th>
                        <th>Expected Conversions</th>
                        <th>Observed Attributed Conversions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {[canaryReport.spec.control_key, canaryReport.spec.treatment_key].map((vk) => (
                        <tr key={vk}>
                          <td className="mono">{vk}</td>
                          <td className="mono">{canaryReport.expected_exposures[vk] ?? 0}</td>
                          <td className="mono">{canaryReport.observed_exposures[vk] ?? 0}</td>
                          <td className="mono">{canaryReport.expected_conversions[vk] ?? 0}</td>
                          <td className="mono">
                            {canaryReport.observed_attributed_conversions[vk] ?? 0}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}

                <div className="check-list">
                  {canaryReport.checks.map((c) => (
                    <div key={c.name} className="check-row">
                      <div>
                        <div className="check-name mono">{c.name}</div>
                        <div className="check-summary">{c.summary}</div>
                      </div>
                      <StatusBadge status={c.status} />
                    </div>
                  ))}
                </div>
              </section>
            )}
          </>
        )}

        {activeTab === "peek" && (
          <>
            <div className="grid-2">
              <section className="card">
                <div className="card-header">
                  <div>
                    <h2 className="card-title">Monte Carlo A/A Peeking Simulator</h2>
                    <p className="card-subtitle">
                      Both arms share the exact same true conversion rate (no real effect). Compare how often
                      each stopping policy declares a false winner.
                    </p>
                  </div>
                </div>

                <div className="form-grid" style={{ marginBottom: 14 }}>
                  <div className="field">
                    <label>Simulations</label>
                    <input
                      type="number"
                      min={200}
                      max={20000}
                      value={simConfig.simulations}
                      onChange={(e) =>
                        setSimConfig({ ...simConfig, simulations: Number(e.target.value) || 2000 })
                      }
                    />
                  </div>
                  <div className="field">
                    <label>True Baseline Rate (p)</label>
                    <input
                      type="number"
                      step="0.01"
                      min={0.01}
                      max={0.99}
                      value={simConfig.baseline_rate}
                      onChange={(e) =>
                        setSimConfig({ ...simConfig, baseline_rate: Number(e.target.value) || 0.1 })
                      }
                    />
                  </div>
                  <div className="field">
                    <label>Max N / Arm</label>
                    <input
                      type="number"
                      min={50}
                      max={50000}
                      value={simConfig.max_n_per_arm}
                      onChange={(e) =>
                        setSimConfig({ ...simConfig, max_n_per_arm: Number(e.target.value) || 1000 })
                      }
                    />
                  </div>
                  <div className="field">
                    <label>Scheduled Looks</label>
                    <input
                      type="number"
                      min={1}
                      max={100}
                      value={simConfig.looks}
                      onChange={(e) =>
                        setSimConfig({ ...simConfig, looks: Number(e.target.value) || 10 })
                      }
                    />
                  </div>
                  <div className="field">
                    <label>Nominal Alpha (1-sided)</label>
                    <input
                      type="number"
                      step="0.01"
                      min={0.005}
                      max={0.25}
                      value={simConfig.alpha}
                      onChange={(e) =>
                        setSimConfig({ ...simConfig, alpha: Number(e.target.value) || 0.05 })
                      }
                    />
                  </div>
                  <div className="field">
                    <label>Random Seed</label>
                    <input
                      type="number"
                      value={simConfig.seed}
                      onChange={(e) =>
                        setSimConfig({ ...simConfig, seed: Number(e.target.value) || 42 })
                      }
                    />
                  </div>
                </div>

                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => void handleRunSimulation()}
                  disabled={simLoading}
                >
                  {simLoading ? "Simulating..." : "Run A/A Simulation"}
                </button>

                {simResult && (
                  <div style={{ marginTop: 18 }}>
                    {[
                      { p: simResult.fixed_horizon, color: "#10b981" },
                      { p: simResult.repeated_peeking, color: "#ef4444" },
                      { p: simResult.bonferroni_peeking, color: "#3b82f6" },
                    ].map(({ p, color }) => {
                      const pct = p.empirical_false_positive_rate * 100;
                      return (
                        <div key={p.key} className="policy-bar-row">
                          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}>
                            <span style={{ fontWeight: 600 }}>{p.label}</span>
                            <span className="mono">
                              {pct.toFixed(2)}%{" "}
                              <span style={{ color: "var(--text-muted)", fontSize: 11.5 }}>
                                [{(p.wilson_95_ci.lower * 100).toFixed(2)}%,{" "}
                                {(p.wilson_95_ci.upper * 100).toFixed(2)}%]
                              </span>
                            </span>
                          </div>
                          <div className="policy-track">
                            <div
                              className="policy-fill"
                              style={{
                                width: `${Math.min(100, pct * 2.5)}%`,
                                background: color,
                              }}
                            />
                          </div>
                        </div>
                      );
                    })}

                    <div className="notice-box" style={{ marginTop: 12 }}>
                      <strong>Methodology note:</strong> Educational simulation of a classical one-sided
                      two-proportion z-test (min expected cell count &ge; {simResult.min_expected_cell_count}).
                      This does not reproduce or claim miscalibration of Flagsmith&apos;s Bayesian engine.
                    </div>
                  </div>
                )}
              </section>

              <section className="card">
                <div className="card-header">
                  <div>
                    <h2 className="card-title">Experiment Decision-Safety Inspector</h2>
                    <p className="card-subtitle">
                      Check whether an observed experiment snapshot has reached its planned horizon and safe
                      multiple-looks threshold.
                    </p>
                  </div>
                </div>

                <div className="form-grid" style={{ marginBottom: 14 }}>
                  <div className="field">
                    <label>Control Visitors</label>
                    <input
                      type="number"
                      min={10}
                      value={decisionInput.control_visitors}
                      onChange={(e) =>
                        setDecisionInput({
                          ...decisionInput,
                          control_visitors: Number(e.target.value) || 1000,
                        })
                      }
                    />
                  </div>
                  <div className="field">
                    <label>Control Conversions</label>
                    <input
                      type="number"
                      min={0}
                      value={decisionInput.control_conversions}
                      onChange={(e) =>
                        setDecisionInput({
                          ...decisionInput,
                          control_conversions: Number(e.target.value) || 0,
                        })
                      }
                    />
                  </div>
                  <div className="field">
                    <label>Treatment Visitors</label>
                    <input
                      type="number"
                      min={10}
                      value={decisionInput.treatment_visitors}
                      onChange={(e) =>
                        setDecisionInput({
                          ...decisionInput,
                          treatment_visitors: Number(e.target.value) || 1000,
                        })
                      }
                    />
                  </div>
                  <div className="field">
                    <label>Treatment Conversions</label>
                    <input
                      type="number"
                      min={0}
                      value={decisionInput.treatment_conversions}
                      onChange={(e) =>
                        setDecisionInput({
                          ...decisionInput,
                          treatment_conversions: Number(e.target.value) || 0,
                        })
                      }
                    />
                  </div>
                  <div className="field">
                    <label>Planned N / Arm</label>
                    <input
                      type="number"
                      min={50}
                      value={decisionInput.planned_n_per_arm}
                      onChange={(e) =>
                        setDecisionInput({
                          ...decisionInput,
                          planned_n_per_arm: Number(e.target.value) || 2500,
                        })
                      }
                    />
                  </div>
                  <div className="field">
                    <label>Dashboard Looks So Far</label>
                    <input
                      type="number"
                      min={1}
                      max={200}
                      value={decisionInput.looks_performed}
                      onChange={(e) =>
                        setDecisionInput({
                          ...decisionInput,
                          looks_performed: Number(e.target.value) || 1,
                        })
                      }
                    />
                  </div>
                </div>

                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => void handleAnalyzeDecision()}
                  disabled={decisionLoading}
                >
                  {decisionLoading ? "Evaluating..." : "Evaluate Decision Safety"}
                </button>

                {decisionReport && (
                  <div style={{ marginTop: 18 }}>
                    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 8 }}>
                      <strong style={{ fontSize: 14 }}>{decisionReport.headline}</strong>
                      <StatusBadge status={decisionReport.status} />
                    </div>
                    <div className="verdict-rec" style={{ marginBottom: 12 }}>
                      {decisionReport.recommendation}
                    </div>
                    <div className="check-list">
                      {decisionReport.checks.map((c) => (
                        <div key={c.name} className="check-row">
                          <div>
                            <div className="check-name mono">{c.name}</div>
                            <div className="check-summary">{c.summary}</div>
                          </div>
                          <StatusBadge status={c.status} />
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </section>
            </div>
          </>
        )}

        {activeTab === "ci" && (
          <>
            <section className="card">
              <div className="card-header">
                <div>
                  <h2 className="card-title">Self-Hosted Flagsmith Read-Only Connection</h2>
                  <p className="card-subtitle">
                    Verity connects to your self-hosted Flagsmith Management API using read-only GET requests
                    and never alters production feature flags.
                  </p>
                </div>
                <div style={{ display: "flex", gap: 8 }}>
                  <button
                    type="button"
                    className="btn"
                    onClick={() => void handleCheckHealth(false)}
                    disabled={healthLoading}
                  >
                    Shallow Health
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => void handleCheckHealth(true)}
                    disabled={healthLoading}
                  >
                    {healthLoading ? "Checking..." : "Run Live Flagsmith Check"}
                  </button>
                </div>
              </div>

              {missingVars.length > 0 && (
                <div className="notice-box" style={{ marginBottom: 14 }}>
                  <strong>Unconfigured locally:</strong> Set{" "}
                  <span className="mono">{missingVars.join(", ")}</span> in <span className="mono">.env</span>{" "}
                  to connect to a running self-hosted Flagsmith server, or trigger{" "}
                  <span className="mono">.github/workflows/flagsmith-live-smoke.yml</span> on GitHub Actions.
                </div>
              )}

              {healthReport && (
                <div className="check-list">
                  {healthReport.checks.map((c) => (
                    <div key={c.name} className="check-row">
                      <div>
                        <div className="check-name mono">{c.name}</div>
                        <div className="check-summary">{c.summary}</div>
                      </div>
                      <StatusBadge status={c.status} />
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section className="card">
              <div className="card-header">
                <div>
                  <h2 className="card-title">GitHub Actions Experiment Safety Gate</h2>
                  <p className="card-subtitle">
                    Block premature rollouts or broken telemetry pipelines automatically in CI while keeping
                    humans in control of flag changes.
                  </p>
                </div>
              </div>
              <pre className="code-block mono">{`name: Experiment Safety Check
on:
  pull_request:
  workflow_dispatch:

jobs:
  verity-gate:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install -e "./backend"
      - name: Enforce Canary + Peek Guard before rollout
        run: verity gate checkout-redesign --preset cleared_rollout_green`}</pre>
            </section>
          </>
        )}
      </main>

      <footer className="footer">
        Verity v0.1.0 · Open-source experimentation reliability layer for self-hosted Flagsmith · MIT License
      </footer>
    </div>
  );
}
