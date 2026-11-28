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

type TabKey = "verdict" | "canary" | "peek" | "ci";

const FAULTS: Record<FaultMode, { label: string; desc: string }> = {
  none: {
    label: "none (healthy pipeline)",
    desc: "Sends valid `$flag_exposure` variation keys and matching `'purchase'` events.",
  },
  case_mismatch: {
    label: "case_mismatch ('Purchase' != 'purchase')",
    desc: "Injects case typo: emits `'Purchase'` while metric expects `'purchase'`.",
  },
  missing_variant_key: {
    label: "missing_variant_key (blank exposure value)",
    desc: "Emits exposures with empty variation key -> 0 attributed exposures.",
  },
  unidentified_conversion: {
    label: "unidentified_conversion (id mismatch)",
    desc: "Emits conversion under anonymous session ID instead of exposure user ID.",
  },
  dropped_events: {
    label: "dropped_events (80% loss)",
    desc: "Drops 4 of every 5 conversion events prior to ingestion.",
  },
};

function Tag({ status, text }: { status: VerificationStatus; text?: string }) {
  return <span className={`tag tag-${status}`}>{text ?? status}</span>;
}

export default function App() {
  const [tab, setTab] = useState<TabKey>("verdict");
  const [presets, setPresets] = useState<ScenarioPreset[]>([]);
  const [flagsmithConfigured, setFlagsmithConfigured] = useState(false);
  const [missingVars, setMissingVars] = useState<string[]>([]);
  const [selectedPresetId, setSelectedPresetId] = useState("checkout_peeking_yellow");
  const [copied, setCopied] = useState(false);

  const [verdict, setVerdict] = useState<VerityVerdictReport | null>(null);
  const [verdictBusy, setVerdictBusy] = useState(false);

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
  const [canaryBusy, setCanaryBusy] = useState(false);

  const [simConfig, setSimConfig] = useState<PeekSimulationConfig>({
    simulations: 5000,
    baseline_rate: 0.1,
    max_n_per_arm: 1000,
    looks: 10,
    alpha: 0.05,
    seed: 42,
  });
  const [simResult, setSimResult] = useState<PeekSimulationResult | null>(null);
  const [simBusy, setSimBusy] = useState(false);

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
  const [decisionBusy, setDecisionBusy] = useState(false);

  const [health, setHealth] = useState<HealthReport | null>(null);
  const [healthBusy, setHealthBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    void (async () => {
      try {
        const meta = await fetchPresets();
        setPresets(meta.presets);
        setFlagsmithConfigured(meta.flagsmith_configured);
        setMissingVars(meta.missing_flagsmith_vars);

        const first = meta.presets[0];
        if (first) {
          setSelectedPresetId(first.id);
          const v = await evaluateVerdict(
            "sandbox_simulation",
            first.canary_spec,
            first.decision_input,
          );
          setVerdict(v);
          setCanaryReport(v.canary);
          setDecisionReport(v.peek_guard);
          setSimResult(v.peek_guard.simulation);
        }
        setHealth(await fetchHealth(false));
      } catch (e) {
        setErr(e instanceof Error ? e.message : String(e));
      }
    })();
  }, []);

  async function selectPreset(p: ScenarioPreset) {
    setSelectedPresetId(p.id);
    setVerdictBusy(true);
    setErr(null);
    try {
      setVerdict(await evaluateVerdict("sandbox_simulation", p.canary_spec, p.decision_input));
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setVerdictBusy(false);
    }
  }

  async function triggerCanary() {
    setCanaryBusy(true);
    setErr(null);
    try {
      setCanaryReport(await runCanary(canaryMode, canarySpec));
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setCanaryBusy(false);
    }
  }

  async function triggerSim() {
    setSimBusy(true);
    setErr(null);
    try {
      setSimResult(await runPeekSimulation(simConfig));
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setSimBusy(false);
    }
  }

  async function triggerDecision() {
    setDecisionBusy(true);
    setErr(null);
    try {
      setDecisionReport(await runPeekAnalyze(decisionInput));
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setDecisionBusy(false);
    }
  }

  async function triggerHealth(deep: boolean) {
    setHealthBusy(true);
    setErr(null);
    try {
      setHealth(await fetchHealth(deep));
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setHealthBusy(false);
    }
  }

  function copyCmd(text: string) {
    void navigator.clipboard?.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1400);
  }

  const gateCmd = verdict
    ? `verity gate ${verdict.experiment_name} --preset ${selectedPresetId}`
    : "verity gate checkout-redesign";

  return (
    <div className="page">
      <div className="column">
        <header className="header">
          <div className="header-top">
            <div>
              <span className="tool-name mono">verity</span>
              <span className="tool-ver mono">v0.1.0 · read-only flagsmith inspector</span>
            </div>
            <Tag
              status={flagsmithConfigured ? "GREEN" : "UNKNOWN"}
              text={flagsmithConfigured ? "env: configured" : "env: sandbox (offline)"}
            />
          </div>
          <p className="tool-tagline">
            Flagsmith measures the experiment. Verity checks whether the pipeline is healthy and the
            decision is safe to act on.
          </p>
        </header>

        <nav className="tabs" aria-label="Primary views">
          {(
            [
              ["verdict", "./verdict"],
              ["canary", "./canary"],
              ["peek", "./peek-guard"],
              ["ci", "./flagsmith-ci"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              className={`tab-btn ${tab === key ? "active" : ""}`}
              onClick={() => setTab(key)}
            >
              {label}
            </button>
          ))}
        </nav>

        <main className="stack">
          {err && (
            <div className="alert-err mono">
              error: {err}
            </div>
          )}

          {tab === "verdict" && (
            <>
              <section className="panel">
                <div className="panel-head">
                  <h2 className="panel-title">Scenario Preset</h2>
                  <span className="mono" style={{ fontSize: 11, color: "var(--ink-muted)" }}>
                    checkout-redesign
                  </span>
                </div>
                <div className="preset-list">
                  {presets.map((p) => (
                    <button
                      key={p.id}
                      type="button"
                      className={`preset-row ${selectedPresetId === p.id ? "selected" : ""}`}
                      onClick={() => void selectPreset(p)}
                      disabled={verdictBusy}
                    >
                      <div>
                        <div className="preset-id mono">{p.id}</div>
                        <div className="preset-sub">{p.subtitle}</div>
                      </div>
                      <Tag status={p.expected_verdict} />
                    </button>
                  ))}
                </div>
              </section>

              {verdict && (
                <>
                  <section className={`verdict-box v-${verdict.status}`}>
                    <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                      <Tag status={verdict.status} text={`VERDICT: ${verdict.status}`} />
                      <span className="mono" style={{ fontSize: 11, color: "var(--ink-muted)" }}>
                        target={verdict.mode}
                      </span>
                    </div>
                    <h1 className="verdict-title">{verdict.headline}</h1>
                    <p className="verdict-body">{verdict.explanation}</p>
                    <div className="verdict-next">
                      <span className="mono" style={{ fontWeight: 600 }}>
                        next:{" "}
                      </span>
                      {verdict.recommendation}
                    </div>
                  </section>

                  <section className="panel">
                    <div className="panel-head">
                      <h2 className="panel-title">1. Ground-Truth Canary (Pipeline)</h2>
                      <Tag status={verdict.canary.status} />
                    </div>
                    <table className="kv-table">
                      <thead>
                        <tr>
                          <th>signal</th>
                          <th>expected</th>
                          <th>observed</th>
                        </tr>
                      </thead>
                      <tbody className="mono">
                        <tr>
                          <td>flag / event</td>
                          <td>{verdict.canary.spec.feature_name}</td>
                          <td>&apos;{verdict.canary.spec.expected_event_name}&apos;</td>
                        </tr>
                        <tr>
                          <td>exposures</td>
                          <td>
                            {Object.values(verdict.canary.expected_exposures).reduce(
                              (a, b) => a + b,
                              0,
                            )}
                          </td>
                          <td>
                            {Object.values(verdict.canary.observed_exposures).reduce(
                              (a, b) => a + b,
                              0,
                            )}
                          </td>
                        </tr>
                        <tr>
                          <td>attributed_conversions</td>
                          <td>
                            {Object.values(verdict.canary.expected_conversions).reduce(
                              (a, b) => a + b,
                              0,
                            )}
                          </td>
                          <td>
                            {Object.values(verdict.canary.observed_attributed_conversions).reduce(
                              (a, b) => a + b,
                              0,
                            )}
                          </td>
                        </tr>
                      </tbody>
                    </table>
                    {verdict.canary.discrepancies.map((d, i) => (
                      <div key={i} className="alert-err" style={{ marginTop: 10 }}>
                        <strong className="mono">[{d.category}]</strong> {d.likely_cause}
                      </div>
                    ))}
                  </section>

                  <section className="panel">
                    <div className="panel-head">
                      <h2 className="panel-title">2. Peek Guard (Decision Safety)</h2>
                      <Tag status={verdict.peek_guard.status} />
                    </div>
                    <table className="kv-table">
                      <tbody className="mono">
                        <tr>
                          <td>conversion_rate (control vs redesign)</td>
                          <td>
                            {(verdict.peek_guard.control_rate * 100).toFixed(2)}% vs{" "}
                            {(verdict.peek_guard.treatment_rate * 100).toFixed(2)}%
                          </td>
                        </tr>
                        <tr>
                          <td>sample_horizon_progress</td>
                          <td>{verdict.peek_guard.sample_progress_pct.toFixed(1)}%</td>
                        </tr>
                        <tr>
                          <td>unadjusted_peek_aa_fp_risk</td>
                          <td>
                            {(verdict.peek_guard.simulated_unadjusted_fp_rate * 100).toFixed(1)}%
                          </td>
                        </tr>
                        <tr>
                          <td>bonferroni_threshold</td>
                          <td>p &lt; {verdict.peek_guard.bonferroni_alpha.toFixed(4)}</td>
                        </tr>
                      </tbody>
                    </table>
                  </section>

                  <section className="panel">
                    <div className="panel-head">
                      <h2 className="panel-title">CLI Release Gate</h2>
                      <button
                        type="button"
                        className="btn"
                        onClick={() => copyCmd(gateCmd)}
                      >
                        {copied ? "copied" : "copy"}
                      </button>
                    </div>
                    <div className="cmd-bar mono">
                      <span>$ {gateCmd}</span>
                    </div>
                  </section>
                </>
              )}
            </>
          )}

          {tab === "canary" && (
            <>
              <section className="panel">
                <div className="panel-head">
                  <h2 className="panel-title">Synthetic Checkout Canary</h2>
                  <span className="mono" style={{ fontSize: 11, color: "var(--ink-muted)" }}>
                    control ({(canarySpec.control_conversion_rate * 100).toFixed(0)}%) vs redesign (
                    {(canarySpec.treatment_conversion_rate * 100).toFixed(0)}%)
                  </span>
                </div>
                <p className="section-note">
                  Generates deterministic synthetic exposures and conversions, applies an optional
                  fault-injection switch, and checks whether observed telemetry matches ground truth.
                </p>

                <div className="controls-grid-2">
                  <div className="ctrl" style={{ gridColumn: "1 / -1" }}>
                    <label htmlFor="fault-mode">--fault</label>
                    <select
                      id="fault-mode"
                      value={canarySpec.fault_mode}
                      onChange={(e) =>
                        setCanarySpec({ ...canarySpec, fault_mode: e.target.value as FaultMode })
                      }
                    >
                      {(Object.keys(FAULTS) as FaultMode[]).map((k) => (
                        <option key={k} value={k}>
                          {FAULTS[k].label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="ctrl">
                    <label htmlFor="exec-mode">--mode</label>
                    <select
                      id="exec-mode"
                      value={canaryMode}
                      onChange={(e) => setCanaryMode(e.target.value as ExecutionMode)}
                    >
                      <option value="sandbox_simulation">sandbox_simulation</option>
                      <option value="live_flagsmith">live_flagsmith</option>
                    </select>
                  </div>
                  <div className="ctrl">
                    <label htmlFor="exp-arm">--exposures-per-arm</label>
                    <input
                      id="exp-arm"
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

                <div className="note-muted" style={{ marginBottom: 12 }}>
                  {FAULTS[canarySpec.fault_mode].desc}
                </div>

                <button
                  type="button"
                  className="btn btn-dark"
                  onClick={() => void triggerCanary()}
                  disabled={canaryBusy}
                >
                  {canaryBusy ? "running..." : "$ verity canary run"}
                </button>
              </section>

              {canaryReport && (
                <section className="panel">
                  <div className="panel-head">
                    <h2 className="panel-title">Canary Output</h2>
                    <Tag status={canaryReport.status} />
                  </div>
                  <p className="section-note">{canaryReport.summary}</p>

                  {canaryReport.discrepancies.map((d, idx) => (
                    <div key={idx} className="alert-err" style={{ marginBottom: 12 }}>
                      <div className="mono" style={{ fontWeight: 600, marginBottom: 3 }}>
                        [{d.category}]
                      </div>
                      <div>{d.likely_cause}</div>
                      <div className="mono" style={{ fontSize: 11.5, marginTop: 4 }}>
                        expected: {d.expected} | observed: {d.observed}
                      </div>
                    </div>
                  ))}

                  {Object.keys(canaryReport.observed_exposures).length > 0 && (
                    <table className="kv-table" style={{ marginBottom: 12 }}>
                      <thead>
                        <tr>
                          <th>variant</th>
                          <th>exp_exposures</th>
                          <th>obs_exposures</th>
                          <th>exp_conversions</th>
                          <th>obs_conversions</th>
                        </tr>
                      </thead>
                      <tbody className="mono">
                        {[canaryReport.spec.control_key, canaryReport.spec.treatment_key].map(
                          (vk) => (
                            <tr key={vk}>
                              <td>{vk}</td>
                              <td>{canaryReport.expected_exposures[vk] ?? 0}</td>
                              <td>{canaryReport.observed_exposures[vk] ?? 0}</td>
                              <td>{canaryReport.expected_conversions[vk] ?? 0}</td>
                              <td>{canaryReport.observed_attributed_conversions[vk] ?? 0}</td>
                            </tr>
                          ),
                        )}
                      </tbody>
                    </table>
                  )}

                  <div className="check-lines">
                    {canaryReport.checks.map((c) => (
                      <div key={c.name} className="check-line">
                        <div>
                          <div className="mono" style={{ fontWeight: 600, fontSize: 12 }}>
                            {c.name}
                          </div>
                          <div style={{ color: "var(--ink-secondary)" }}>{c.summary}</div>
                        </div>
                        <Tag status={c.status} />
                      </div>
                    ))}
                  </div>
                </section>
              )}
            </>
          )}

          {tab === "peek" && (
            <>
              <section className="panel">
                <div className="panel-head">
                  <h2 className="panel-title">Monte Carlo A/A Simulator (Offline)</h2>
                  <span className="mono" style={{ fontSize: 11, color: "var(--ink-muted)" }}>
                    p_control == p_treatment
                  </span>
                </div>
                <p className="section-note">
                  Simulates A/A experiments with zero true effect to measure how repeated looks at a
                  fixed significance threshold inflate false positives.
                </p>

                <div className="controls-grid">
                  <div className="ctrl">
                    <label>--simulations</label>
                    <input
                      type="number"
                      min={200}
                      max={20000}
                      value={simConfig.simulations}
                      onChange={(e) =>
                        setSimConfig({
                          ...simConfig,
                          simulations: Number(e.target.value) || 2000,
                        })
                      }
                    />
                  </div>
                  <div className="ctrl">
                    <label>--baseline-rate</label>
                    <input
                      type="number"
                      step="0.01"
                      min={0.01}
                      max={0.99}
                      value={simConfig.baseline_rate}
                      onChange={(e) =>
                        setSimConfig({
                          ...simConfig,
                          baseline_rate: Number(e.target.value) || 0.1,
                        })
                      }
                    />
                  </div>
                  <div className="ctrl">
                    <label>--max-n-per-arm</label>
                    <input
                      type="number"
                      min={50}
                      max={50000}
                      value={simConfig.max_n_per_arm}
                      onChange={(e) =>
                        setSimConfig({
                          ...simConfig,
                          max_n_per_arm: Number(e.target.value) || 1000,
                        })
                      }
                    />
                  </div>
                  <div className="ctrl">
                    <label>--looks</label>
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
                  <div className="ctrl">
                    <label>--alpha</label>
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
                  <div className="ctrl">
                    <label>--seed</label>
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
                  className="btn btn-dark"
                  onClick={() => void triggerSim()}
                  disabled={simBusy}
                >
                  {simBusy ? "simulating..." : "$ verity peek simulate"}
                </button>

                {simResult && (
                  <div style={{ marginTop: 14 }}>
                    {[
                      { p: simResult.fixed_horizon, warn: false },
                      { p: simResult.repeated_peeking, warn: true },
                      { p: simResult.bonferroni_peeking, warn: false },
                    ].map(({ p, warn }) => {
                      const pct = p.empirical_false_positive_rate * 100;
                      return (
                        <div key={p.key} className="rate-row">
                          <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                            <span style={{ fontWeight: 500, fontSize: 12.5 }}>{p.label}</span>
                            <span className="mono" style={{ fontSize: 12 }}>
                              {pct.toFixed(2)}%{" "}
                              <span style={{ color: "var(--ink-muted)" }}>
                                [{(p.wilson_95_ci.lower * 100).toFixed(2)}%,{" "}
                                {(p.wilson_95_ci.upper * 100).toFixed(2)}%]
                              </span>
                            </span>
                          </div>
                          <div className="rate-track">
                            <div
                              className={`rate-fill ${warn ? "warn" : ""}`}
                              style={{ width: `${Math.min(100, pct * 2.5)}%` }}
                            />
                          </div>
                        </div>
                      );
                    })}
                    <div className="note-muted" style={{ marginTop: 10 }}>
                      Note: Frequentist 1-sided two-proportion z-test simulation (min expected cell
                      count &ge; {simResult.min_expected_cell_count}). Does not reproduce or audit
                      Flagsmith&apos;s Bayesian engine.
                    </div>
                  </div>
                )}
              </section>

              <section className="panel">
                <div className="panel-head">
                  <h2 className="panel-title">Experiment Snapshot Inspector</h2>
                  {decisionReport && <Tag status={decisionReport.status} />}
                </div>
                <div className="controls-grid">
                  <div className="ctrl">
                    <label>--control-visitors</label>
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
                  <div className="ctrl">
                    <label>--control-conversions</label>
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
                  <div className="ctrl">
                    <label>--treatment-visitors</label>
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
                  <div className="ctrl">
                    <label>--treatment-conversions</label>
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
                  <div className="ctrl">
                    <label>--planned-n-per-arm</label>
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
                  <div className="ctrl">
                    <label>--looks</label>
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
                  className="btn btn-dark"
                  onClick={() => void triggerDecision()}
                  disabled={decisionBusy}
                >
                  {decisionBusy ? "evaluating..." : "$ verity peek analyze"}
                </button>

                {decisionReport && (
                  <div style={{ marginTop: 14 }}>
                    <div className="verdict-next" style={{ marginBottom: 10 }}>
                      <strong>{decisionReport.headline}</strong> — {decisionReport.recommendation}
                    </div>
                    <div className="check-lines">
                      {decisionReport.checks.map((c) => (
                        <div key={c.name} className="check-line">
                          <div>
                            <div className="mono" style={{ fontWeight: 600, fontSize: 12 }}>
                              {c.name}
                            </div>
                            <div style={{ color: "var(--ink-secondary)" }}>{c.summary}</div>
                          </div>
                          <Tag status={c.status} />
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </section>
            </>
          )}

          {tab === "ci" && (
            <>
              <section className="panel">
                <div className="panel-head">
                  <h2 className="panel-title">Self-Hosted Flagsmith Health</h2>
                  <div style={{ display: "flex", gap: 6 }}>
                    <button
                      type="button"
                      className="btn"
                      onClick={() => void triggerHealth(false)}
                      disabled={healthBusy}
                    >
                      GET /health
                    </button>
                    <button
                      type="button"
                      className="btn btn-dark"
                      onClick={() => void triggerHealth(true)}
                      disabled={healthBusy}
                    >
                      {healthBusy ? "checking..." : "GET /health?deep=true"}
                    </button>
                  </div>
                </div>

                {missingVars.length > 0 && (
                  <div className="note-muted mono" style={{ marginBottom: 12 }}>
                    missing env: {missingVars.join(", ")}
                  </div>
                )}

                {health && (
                  <div className="check-lines">
                    {health.checks.map((c) => (
                      <div key={c.name} className="check-line">
                        <div>
                          <div className="mono" style={{ fontWeight: 600, fontSize: 12 }}>
                            {c.name}
                          </div>
                          <div style={{ color: "var(--ink-secondary)" }}>{c.summary}</div>
                        </div>
                        <Tag status={c.status} />
                      </div>
                    ))}
                  </div>
                )}
              </section>

              <section className="panel">
                <div className="panel-head">
                  <h2 className="panel-title">GitHub Actions Experiment Gate</h2>
                  <span className="mono" style={{ fontSize: 11, color: "var(--ink-muted)" }}>
                    .github/workflows/verity-ci.yml
                  </span>
                </div>
                <pre className="code-pre mono">{`name: Experiment Safety Check
on: [pull_request, workflow_dispatch]

jobs:
  verity-gate:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install -e "./backend"
      - run: verity gate checkout-redesign --preset cleared_rollout_green`}</pre>
              </section>
            </>
          )}
        </main>

        <footer className="footer mono">
          <span>verity · mit license</span>
          <span>read-only flagsmith experimentation checks</span>
        </footer>
      </div>
    </div>
  );
}
