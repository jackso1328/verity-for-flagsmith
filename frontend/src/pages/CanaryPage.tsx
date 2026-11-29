import { AlertTriangle, Info, Loader2, Play } from "lucide-react";
import { CheckRow } from "../components/CheckRow";
import { FormField } from "../components/FormField";
import { MetricCard } from "../components/MetricCard";
import { PageHeader } from "../components/PageHeader";
import { SectionCard } from "../components/SectionCard";
import { EmptyState, LoadingState } from "../components/States";
import { StatusBadge } from "../components/StatusBadge";
import type {
  CanaryReport,
  CanarySpec,
  ExecutionMode,
  FaultMode,
} from "../types";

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
    "Check the exact case-sensitive string passed to `flagsmith.trackEvent(...)` in your application code against the event name configured in your Flagsmith experiment metric.",
  exposure_loss:
    "Inspect your multivariate feature flag in Flagsmith and ensure every variation defines an explicit variation key (`control`, `redesign`, etc.), and confirm `identify()` runs before evaluating the flag.",
  identity_join_mismatch:
    "Confirm that both exposure evaluation and conversion tracking pass the exact same user identifier rather than switching between anonymous session tokens and logged-in IDs.",
  conversion_loss:
    "Verify that buffered SDK events are flushed (`flushEvents()`) before page unload or process exit, and check ingestion service health.",
  ingestion_rejection:
    "Inspect event payload timestamps (must be within the last 10 days and not >24h in the future) and field byte limits.",
};

interface CanaryPageProps {
  mode: ExecutionMode;
  onChangeMode: (mode: ExecutionMode) => void;
  spec: CanarySpec;
  onChangeSpec: (spec: CanarySpec) => void;
  onRunCanary: () => void;
  report: CanaryReport | null;
  loading: boolean;
  flagsmithConfigured: boolean;
}

export function CanaryPage({
  mode,
  onChangeMode,
  spec,
  onChangeSpec,
  onRunCanary,
  report,
  loading,
  flagsmithConfigured,
}: CanaryPageProps) {
  const hasObservedVariantBreakdown =
    report !== null && Object.keys(report.observed_exposures).length > 0;

  const passedChecks = report?.checks.filter((c) => c.status === "GREEN") ?? [];
  const nonPassedChecks =
    report?.checks.filter((c) => c.status !== "GREEN") ?? [];

  return (
    <>
      <PageHeader
        title="Ground-Truth Canary"
        subtitle="Validate whether experiment exposure and conversion instrumentation is behaving as expected."
      />

      <SectionCard
        title="Canary configuration"
        description="Configure synthetic traffic parameters, choose an execution mode, and optionally inject an instrumentation fault to test detection."
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
          <div>
            <div className="form-label" style={{ marginBottom: 8 }}>
              Execution mode
            </div>
            <div className="form-grid-2">
              <button
                type="button"
                className={`selectable-card ${mode === "sandbox_simulation" ? "selected" : ""}`}
                onClick={() => onChangeMode("sandbox_simulation")}
              >
                <div className="selectable-card-title">
                  <span>Sandbox simulation</span>
                  <StatusBadge status="YELLOW" label="Offline" size="sm" />
                </div>
                <div className="selectable-card-desc">
                  Evaluates synthetic events locally against Flagsmith&apos;s verified ingestion and
                  per-identity join rules. Does not contact a Flagsmith server.
                </div>
              </button>

              <button
                type="button"
                className={`selectable-card ${mode === "live_flagsmith" ? "selected" : ""}`}
                onClick={() => onChangeMode("live_flagsmith")}
              >
                <div className="selectable-card-title">
                  <span>Live Flagsmith</span>
                  <StatusBadge
                    status={flagsmithConfigured ? "GREEN" : "UNKNOWN"}
                    label={flagsmithConfigured ? "Configured" : "Unconfigured"}
                    size="sm"
                  />
                </div>
                <div className="selectable-card-desc">
                  Posts synthetic telemetry to <span className="mono">/api/v1/events/</span> on your
                  self-hosted Flagsmith instance and checks warehouse event metadata (read-only on
                  flags).
                </div>
              </button>
            </div>
          </div>

          <div>
            <div className="form-label" style={{ marginBottom: 8 }}>
              Synthetic traffic settings
            </div>
            <div className="form-grid-3">
              <FormField
                id="canary-feature"
                label="Feature flag identifier"
                hint="Dedicated non-production Canary multivariate flag."
              >
                <input
                  id="canary-feature"
                  type="text"
                  className="form-input mono"
                  value={spec.feature_name}
                  onChange={(e) =>
                    onChangeSpec({ ...spec, feature_name: e.target.value })
                  }
                />
              </FormField>

              <FormField
                id="canary-event"
                label="Conversion event name"
                hint="Case-sensitive event name expected by your metric."
              >
                <input
                  id="canary-event"
                  type="text"
                  className="form-input mono"
                  value={spec.expected_event_name}
                  onChange={(e) =>
                    onChangeSpec({ ...spec, expected_event_name: e.target.value })
                  }
                />
              </FormField>

              <FormField
                id="canary-identities"
                label="Synthetic identities per variant"
                hint="Visitors generated for each variant (10–10,000)."
              >
                <input
                  id="canary-identities"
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
                id="canary-control-rate"
                label="Control conversion rate"
                hint="Expected conversion share for control (0–1)."
              >
                <input
                  id="canary-control-rate"
                  type="number"
                  step="0.01"
                  min={0.01}
                  max={0.99}
                  className="form-input"
                  value={spec.control_conversion_rate}
                  onChange={(e) =>
                    onChangeSpec({
                      ...spec,
                      control_conversion_rate: Number(e.target.value) || 0.1,
                    })
                  }
                />
              </FormField>

              <FormField
                id="canary-treatment-rate"
                label="Treatment conversion rate"
                hint="Expected conversion share for treatment (0–1)."
              >
                <input
                  id="canary-treatment-rate"
                  type="number"
                  step="0.01"
                  min={0.01}
                  max={0.99}
                  className="form-input"
                  value={spec.treatment_conversion_rate}
                  onChange={(e) =>
                    onChangeSpec({
                      ...spec,
                      treatment_conversion_rate: Number(e.target.value) || 0.14,
                    })
                  }
                />
              </FormField>

              <FormField
                id="canary-seed"
                label="Random seed"
                hint="Ensures deterministic synthetic event batches."
              >
                <input
                  id="canary-seed"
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

          <div>
            <div className="form-label" style={{ marginBottom: 8 }}>
              Fault scenario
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
              <span>{loading ? "Running Canary check..." : "Run Canary check"}</span>
            </button>
          </div>
        </div>
      </SectionCard>

      {loading && !report ? (
        <LoadingState message="Executing Ground-Truth Canary check..." />
      ) : !report ? (
        <EmptyState
          title="No Canary check executed yet"
          description="Choose a configuration above and click 'Run Canary check' to inspect pipeline behaviour."
        />
      ) : (
        <SectionCard
          title="Canary diagnostic results"
          description={report.summary}
          action={<StatusBadge status={report.status} />}
        >
          <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
            <div
              className={`context-banner ${report.mode === "sandbox_simulation" ? "sandbox" : "info"}`}
            >
              <Info size={16} />
              <div>
                {report.mode === "sandbox_simulation" ? (
                  <>
                    <strong>Sandbox simulation result:</strong> Verified against Verity&apos;s
                    offline Flagsmith pipeline rules. This run did not contact a live Flagsmith
                    instance.
                  </>
                ) : (
                  <>
                    <strong>Live Flagsmith result:</strong> Events were sent to your configured
                    Flagsmith server. Note that Management API metadata confirms event ingestion and
                    distinct event names; per-variant SQL join attribution requires read-only
                    warehouse SQL access and is never assumed green without direct evidence.
                  </>
                )}
              </div>
            </div>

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
                    : report.status === "UNKNOWN"
                      ? "UNKNOWN"
                      : "RED"
                }
              />
              <MetricCard
                label="Checks passed"
                value={`${passedChecks.length} / ${report.checks.length}`}
                caption={`${nonPassedChecks.length} warning, failed, or unverified`}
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
                    : "No warehouse events observed"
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
                    <strong>Expected:</strong> <span className="mono">{d.expected}</span>
                  </div>
                  <div>
                    <strong>Observed:</strong> <span className="mono">{d.observed}</span>
                  </div>
                  {INVESTIGATION_GUIDES[d.category] && (
                    <div style={{ marginTop: 6 }}>
                      <strong>How to investigate:</strong>{" "}
                      {INVESTIGATION_GUIDES[d.category]}
                    </div>
                  )}
                </div>
              </div>
            ))}

            {hasObservedVariantBreakdown ? (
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
            ) : (
              <div className="context-banner info">
                <Info size={16} />
                <div>
                  <strong>Per-variant attribution breakdown unavailable:</strong>{" "}
                  {report.mode === "live_flagsmith"
                    ? "The Management API reports aggregate warehouse event names rather than per-variant SQL row counts, so Verity does not fabricate per-variant numbers."
                    : "Run a sandbox check to inspect per-variant attribution counts."}
                </div>
              </div>
            )}

            <div>
              <div className="form-label" style={{ marginBottom: 8 }}>
                Verification checks ({passedChecks.length} passed, {nonPassedChecks.length} other)
              </div>
              <div className="check-list">
                {report.checks.map((check) => (
                  <CheckRow key={check.name} check={check} />
                ))}
              </div>
            </div>
          </div>
        </SectionCard>
      )}
    </>
  );
}
