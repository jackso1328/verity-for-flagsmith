import { AlertTriangle, ChevronDown, Info, Loader2, Play } from "lucide-react";
import { CheckRow } from "../components/CheckRow";
import { FormField } from "../components/FormField";
import { MetricCard } from "../components/MetricCard";
import { PageHeader } from "../components/PageHeader";
import { SectionCard } from "../components/SectionCard";
import { EmptyState, LoadingState } from "../components/States";
import { StatusBadge } from "../components/StatusBadge";
import type { CanaryReport, CanarySpec, FaultMode } from "../types";

const FAULT_SCENARIOS: Array<{
  id: FaultMode;
  title: string;
  description: string;
}> = [
  {
    id: "none",
    title: "No fault",
    description:
      "Emits valid variation keys on exposures and matching conversion event names.",
  },
  {
    id: "case_mismatch",
    title: "Event name mismatch",
    description:
      "Application sends 'Purchase' while the experiment metric expects lowercase 'purchase'.",
  },
  {
    id: "missing_variant_key",
    title: "Missing variation key",
    description:
      "Exposures carry a blank variation key, preventing variant attribution.",
  },
  {
    id: "unidentified_conversion",
    title: "Unidentified conversion",
    description:
      "Conversions use an anonymous session ID instead of the exposure user identifier.",
  },
  {
    id: "dropped_events",
    title: "Dropped events",
    description:
      "Simulates 80% conversion telemetry loss before events reach the warehouse.",
  },
];

const INVESTIGATION_GUIDES: Record<string, string> = {
  event_name_mismatch:
    "Check the exact case-sensitive string passed to flagsmith.trackEvent(...) in your application code against the event name configured in your Flagsmith experiment metric.",
  exposure_loss:
    "Inspect your multivariate feature flag in Flagsmith and ensure every variation defines an explicit variation key (control, redesign, etc.), and confirm identify() runs before evaluating the flag.",
  identity_join_mismatch:
    "Confirm that both exposure evaluation and conversion tracking pass the exact same user identifier rather than switching between anonymous session tokens and logged-in IDs.",
  conversion_loss:
    "Verify that buffered SDK events are flushed (flushEvents()) before page unload or process exit, and check ingestion service health.",
  ingestion_rejection:
    "Inspect event payload timestamps (must be within the last 10 days and not >24h in the future) and field byte limits.",
};

interface DemoCanaryPageProps {
  spec: CanarySpec;
  onChangeSpec: (spec: CanarySpec) => void;
  onRunCanary: () => void;
  report: CanaryReport | null;
  loading: boolean;
}

export function DemoCanaryPage({
  spec,
  onChangeSpec,
  onRunCanary,
  report,
  loading,
}: DemoCanaryPageProps) {
  const passedChecks = report?.checks.filter((c) => c.status === "GREEN") ?? [];
  const nonPassedChecks =
    report?.checks.filter((c) => c.status !== "GREEN") ?? [];

  return (
    <>
      <PageHeader
        eyebrow={
          <span className="mode-pill mode-pill-demo">
            Simulated Demo · Canary
          </span>
        }
        title="Ground-Truth Canary"
        subtitle="Simulate experiment telemetry and inject realistic pipeline faults to see how Verity catches broken instrumentation before a rollout."
      />

      <div className="context-banner sandbox">
        <Info size={16} />
        <div>
          <strong>Simulated pipeline run:</strong> Synthetic exposures and{" "}
          <span className="mono">{spec.expected_event_name}</span> conversions
          are evaluated locally against Flagsmith&apos;s verified ingestion and
          per-identity join rules. No live Flagsmith server is contacted.
        </div>
      </div>

      <SectionCard
        title="Simulated Canary configuration"
        description="Choose a pipeline fault scenario and synthetic traffic volume for Checkout Platform / Development."
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
          <div>
            <div className="form-label" style={{ marginBottom: 8 }}>
              Inject pipeline fault scenario
            </div>
            <div className="selectable-grid">
              {FAULT_SCENARIOS.map((fault) => {
                const isSelected = spec.fault_mode === fault.id;
                return (
                  <button
                    key={fault.id}
                    type="button"
                    className={`selectable-card ${isSelected ? "selected" : ""}`}
                    onClick={() =>
                      onChangeSpec({ ...spec, fault_mode: fault.id })
                    }
                  >
                    <div className="selectable-card-title">
                      <span>{fault.title}</span>
                    </div>
                    <div className="selectable-card-desc">
                      {fault.description}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          <details className="disclosure-box">
            <summary className="disclosure-summary">
              <span>Customize synthetic traffic parameters</span>
              <ChevronDown size={16} />
            </summary>
            <div className="disclosure-content" style={{ paddingTop: 16 }}>
              <div className="form-grid-3">
                <FormField
                  id="demo-canary-feature"
                  label="Sample feature flag"
                  hint="Simulated multivariate feature flag."
                >
                  <input
                    id="demo-canary-feature"
                    type="text"
                    className="form-input mono"
                    value={spec.feature_name}
                    onChange={(e) =>
                      onChangeSpec({ ...spec, feature_name: e.target.value })
                    }
                  />
                </FormField>

                <FormField
                  id="demo-canary-event"
                  label="Expected conversion event"
                  hint="Case-sensitive event name expected by metric."
                >
                  <input
                    id="demo-canary-event"
                    type="text"
                    className="form-input mono"
                    value={spec.expected_event_name}
                    onChange={(e) =>
                      onChangeSpec({
                        ...spec,
                        expected_event_name: e.target.value,
                      })
                    }
                  />
                </FormField>

                <FormField
                  id="demo-canary-identities"
                  label="Synthetic visitors per variant"
                  hint="Identities generated per arm (10–10,000)."
                >
                  <input
                    id="demo-canary-identities"
                    type="number"
                    min={10}
                    max={10000}
                    className="form-input"
                    value={spec.exposures_per_variant}
                    onChange={(e) =>
                      onChangeSpec({
                        ...spec,
                        exposures_per_variant: Math.max(
                          10,
                          Number(e.target.value) || 250,
                        ),
                      })
                    }
                  />
                </FormField>

                <FormField
                  id="demo-canary-ctrl-rate"
                  label="Control conversion rate"
                  hint="Simulated conversion probability (0–1)."
                >
                  <input
                    id="demo-canary-ctrl-rate"
                    type="number"
                    step="0.01"
                    min={0.01}
                    max={0.99}
                    className="form-input"
                    value={spec.control_conversion_rate}
                    onChange={(e) =>
                      onChangeSpec({
                        ...spec,
                        control_conversion_rate:
                          Number(e.target.value) || 0.1,
                      })
                    }
                  />
                </FormField>

                <FormField
                  id="demo-canary-trt-rate"
                  label="Treatment conversion rate"
                  hint="Simulated conversion probability (0–1)."
                >
                  <input
                    id="demo-canary-trt-rate"
                    type="number"
                    step="0.01"
                    min={0.01}
                    max={0.99}
                    className="form-input"
                    value={spec.treatment_conversion_rate}
                    onChange={(e) =>
                      onChangeSpec({
                        ...spec,
                        treatment_conversion_rate:
                          Number(e.target.value) || 0.14,
                      })
                    }
                  />
                </FormField>

                <FormField
                  id="demo-canary-seed"
                  label="Random seed"
                  hint="Deterministic batch seed."
                >
                  <input
                    id="demo-canary-seed"
                    type="number"
                    className="form-input"
                    value={spec.seed}
                    onChange={(e) =>
                      onChangeSpec({
                        ...spec,
                        seed: Number(e.target.value) || 42,
                      })
                    }
                  />
                </FormField>
              </div>
            </div>
          </details>

          <div>
            <button
              type="button"
              className="btn btn-primary"
              onClick={onRunCanary}
              disabled={loading}
            >
              {loading ? (
                <Loader2 size={16} className="spin" />
              ) : (
                <Play size={16} />
              )}
              <span>
                {loading
                  ? "Running simulated Canary..."
                  : "Run simulated Canary check"}
              </span>
            </button>
          </div>
        </div>
      </SectionCard>

      {loading && !report ? (
        <LoadingState message="Running simulated Canary check..." />
      ) : !report ? (
        <EmptyState
          title="No simulated Canary run yet"
          description="Select a fault scenario above and click 'Run simulated Canary check'."
        />
      ) : (
        <SectionCard
          title="Simulated Canary diagnostic results"
          description={report.summary}
          action={<StatusBadge status={report.status} />}
        >
          <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
            <div className="metrics-grid-4">
              <MetricCard
                label="Synthetic events generated"
                value={report.events_generated.toLocaleString()}
                caption="Exposures and conversions prepared"
              />
              <MetricCard
                label="Events accepted"
                value={report.events_accepted.toLocaleString()}
                caption={`${report.events_rejected} rejected`}
                status={
                  report.events_accepted === report.events_generated &&
                  report.events_generated > 0
                    ? "GREEN"
                    : "RED"
                }
              />
              <MetricCard
                label="Checks passed"
                value={`${passedChecks.length} / ${report.checks.length}`}
                caption={`${nonPassedChecks.length} warning or failed`}
              />
              <MetricCard
                label="Observed event names"
                value={
                  report.observed_event_names.length > 0
                    ? String(report.observed_event_names.length)
                    : "None"
                }
                caption={
                  report.observed_event_names.length > 0
                    ? report.observed_event_names.join(", ")
                    : "No events observed"
                }
              />
            </div>

            {report.discrepancies.map((d, idx) => (
              <div key={idx} className="failure-callout">
                <div className="failure-callout-title">
                  <AlertTriangle size={16} />
                  <span>Likely root cause: {d.likely_cause}</span>
                </div>
                <div className="failure-callout-body">
                  <div>
                    <strong>Expected:</strong>{" "}
                    <span className="mono">{d.expected}</span>
                  </div>
                  <div>
                    <strong>Observed:</strong>{" "}
                    <span className="mono">{d.observed}</span>
                  </div>
                  {INVESTIGATION_GUIDES[d.category] && (
                    <div style={{ marginTop: 6 }}>
                      <strong>How to fix in production:</strong>{" "}
                      {INVESTIGATION_GUIDES[d.category]}
                    </div>
                  )}
                </div>
              </div>
            ))}

            <div className="data-table-wrap">
              <table className="data-table tabular">
                <thead>
                  <tr>
                    <th>Variant</th>
                    <th>Expected exposures</th>
                    <th>Observed exposures</th>
                    <th>Expected conversions</th>
                    <th>Observed attributed conversions</th>
                  </tr>
                </thead>
                <tbody>
                  {[report.spec.control_key, report.spec.treatment_key].map(
                    (variantKey) => (
                      <tr key={variantKey}>
                        <td className="mono">{variantKey}</td>
                        <td>
                          {(
                            report.expected_exposures[variantKey] ?? 0
                          ).toLocaleString()}
                        </td>
                        <td>
                          {(
                            report.observed_exposures[variantKey] ?? 0
                          ).toLocaleString()}
                        </td>
                        <td>
                          {(
                            report.expected_conversions[variantKey] ?? 0
                          ).toLocaleString()}
                        </td>
                        <td>
                          {(
                            report.observed_attributed_conversions[
                              variantKey
                            ] ?? 0
                          ).toLocaleString()}
                        </td>
                      </tr>
                    ),
                  )}
                </tbody>
              </table>
            </div>

            <div className="check-list">
              {report.checks.map((check) => (
                <CheckRow key={check.name} check={check} />
              ))}
            </div>
          </div>
        </SectionCard>
      )}
    </>
  );
}
