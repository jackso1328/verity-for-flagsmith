import { useState } from "react";
import {
  Activity,
  AlertTriangle,
  Eye,
  FlaskConical,
  Info,
  Loader2,
  Play,
  Settings,
  ShieldAlert,
} from "lucide-react";
import { CheckRow } from "../components/CheckRow";
import { FormField } from "../components/FormField";
import { PageHeader } from "../components/PageHeader";
import { SectionCard } from "../components/SectionCard";
import { EmptyState, LoadingState } from "../components/States";
import { StatusBadge } from "../components/StatusBadge";
import type {
  CanaryReport,
  CanarySpec,
  LiveCanaryGuardedRequest,
  LiveExperimentDataView,
  LiveNavPage,
  LiveSessionStateResponse,
} from "../types";

interface LiveCanaryPageProps {
  session: LiveSessionStateResponse;
  experimentData: LiveExperimentDataView | null;
  spec: CanarySpec;
  onChangeSpec: (spec: CanarySpec) => void;
  syntheticReport: CanaryReport | null;
  observationalReport: CanaryReport | null;
  loading: boolean;
  onInspectRealEvidence: () => void;
  onRunLiveCanary: (req: LiveCanaryGuardedRequest) => void;
  onNavigateLive: (page: LiveNavPage) => void;
}

export function LiveCanaryPage({
  session,
  experimentData,
  spec,
  onChangeSpec,
  syntheticReport,
  observationalReport,
  loading,
  onInspectRealEvidence,
  onRunLiveCanary,
  onNavigateLive,
}: LiveCanaryPageProps) {
  const [canaryTab, setCanaryTab] = useState<"observational" | "synthetic">(
    "observational",
  );
  const [confirmIngestion, setConfirmIngestion] = useState(false);
  const [confirmNonProd, setConfirmNonProd] = useState(false);

  const isProdBlocked = session.selected_environment_is_production;
  const noEnvSelected = !session.has_selected_environment_key;
  const canExecuteSynthetic =
    !isProdBlocked &&
    !noEnvSelected &&
    confirmIngestion &&
    confirmNonProd &&
    !loading;

  const expectedSyntheticConversions =
    Math.round(spec.exposures_per_variant * spec.control_conversion_rate) +
    Math.round(spec.exposures_per_variant * spec.treatment_conversion_rate);
  const expectedSyntheticExposures = spec.exposures_per_variant * 2;

  const activeReport =
    canaryTab === "observational" ? observationalReport : syntheticReport;

  return (
    <>
      <PageHeader
        eyebrow={
          <>
            <Activity size={14} />
            <span>Live Flagsmith · Ground-Truth Canary</span>
          </>
        }
        title="Ground-Truth Canary"
        subtitle="Verify pipeline telemetry integrity using two distinct modes: read-only inspection of your actual Flagsmith experiment evidence, or an opt-in synthetic telemetry test in a dedicated non-production environment."
      />

      {/* Mode Selector: Mode 2 (Read-only real evidence) vs Mode 1 (Synthetic write) */}
      <SectionCard
        title="Select verification mode"
        description="Synthetic test traffic and real application experiment data are strictly separated so Verity never overstates what each mode proves."
      >
        <div className="form-grid-2">
          <button
            type="button"
            className={`selectable-card ${canaryTab === "observational" ? "selected" : ""}`}
            onClick={() => setCanaryTab("observational")}
          >
            <div className="selectable-card-title">
              <span>Mode 2 — Real experiment evidence inspection</span>
              <StatusBadge status="GREEN" label="Read-only" size="sm" />
            </div>
            <div className="selectable-card-desc">
              Inspects actual available Flagsmith warehouse status, multivariate
              keys, distinct warehouse event names, quarantined exposures, and
              post-exposure conversion joins. Sends zero synthetic events.
            </div>
          </button>

          <button
            type="button"
            className={`selectable-card ${canaryTab === "synthetic" ? "selected" : ""}`}
            onClick={() => setCanaryTab("synthetic")}
          >
            <div className="selectable-card-title">
              <span>Mode 1 — Live synthetic telemetry test</span>
              <StatusBadge
                status="YELLOW"
                label="Writes synthetic events"
                size="sm"
              />
            </div>
            <div className="selectable-card-desc">
              Submits deterministic synthetic <span className="mono">$flag_exposure</span>{" "}
              and conversion events to <span className="mono">/api/v1/events/</span>{" "}
              in an explicitly confirmed non-production test environment.
            </div>
          </button>
        </div>
      </SectionCard>

      {noEnvSelected && (
        <div className="failure-callout">
          <div className="failure-callout-title">
            <AlertTriangle size={16} />
            <span>No Flagsmith environment selected</span>
          </div>
          <div className="failure-callout-body">
            Select a Flagsmith environment in Connection Settings first.
            <div style={{ marginTop: 10 }}>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => onNavigateLive("live_settings")}
              >
                <Settings size={14} />
                <span>Open Connection Settings</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* MODE 2: Real Experiment Evidence Inspection */}
      {canaryTab === "observational" && (
        <SectionCard
          title="Mode 2 — Inspect real Flagsmith experiment evidence (read-only)"
          description="Evaluates actual Flagsmith Management API & warehouse metadata for your selected experiment without writing any events."
        >
          <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
            <div className="kv-grid">
              <div className="kv-item">
                <span className="kv-label">Selected environment</span>
                <span className="kv-value">
                  {session.selected_environment_name ?? "None selected"}
                </span>
                <span className="kv-sub">Strictly GET-only inspection</span>
              </div>
              <div className="kv-item">
                <span className="kv-label">Selected experiment</span>
                <span className="kv-value mono">
                  {experimentData?.name ?? "None selected"}
                </span>
                <span className="kv-sub">
                  {experimentData
                    ? `Feature: ${experimentData.feature_name ?? "unlinked"}`
                    : "Choose an experiment first"}
                </span>
              </div>
              <div className="kv-item">
                <span className="kv-label">Selected metric &amp; event</span>
                <span className="kv-value mono">
                  {experimentData?.selected_metric
                    ? `${experimentData.selected_metric.metric_name} (${experimentData.selected_metric.event_name ?? "event unexposed"})`
                    : "None"}
                </span>
                <span className="kv-sub">Retrieved from Flagsmith API</span>
              </div>
            </div>

            {!experimentData ? (
              <div className="context-banner sandbox">
                <Info size={16} />
                <div>
                  Select an experiment on the <strong>Experiments</strong> page
                  before running Mode 2 evidence inspection.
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
            ) : (
              <div>
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={loading || noEnvSelected}
                  onClick={onInspectRealEvidence}
                >
                  {loading ? (
                    <Loader2 size={16} className="spin" />
                  ) : (
                    <Eye size={16} />
                  )}
                  <span>
                    {loading
                      ? "Inspecting live experiment evidence..."
                      : "Inspect real experiment evidence"}
                  </span>
                </button>
              </div>
            )}
          </div>
        </SectionCard>
      )}

      {/* MODE 1: Guarded Live Synthetic Telemetry Test */}
      {canaryTab === "synthetic" && (
        <>
          {isProdBlocked && (
            <div className="failure-callout">
              <div className="failure-callout-title">
                <ShieldAlert size={16} />
                <span>
                  Safety block: Production environment (
                  {session.selected_environment_name})
                </span>
              </div>
              <div className="failure-callout-body">
                Mode 1 Synthetic Canary is a telemetry write operation to{" "}
                <span className="mono">/api/v1/events/</span>. Verity refuses to
                send synthetic events to environments identified as Production or
                Live. Switch to a dedicated non-production test environment in
                Connection Settings.
                <div style={{ marginTop: 10 }}>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => onNavigateLive("live_settings")}
                  >
                    <Settings size={14} />
                    <span>Switch environment in Connection Settings</span>
                  </button>
                </div>
              </div>
            </div>
          )}

          <SectionCard
            title="Mode 1 — Live synthetic telemetry test (non-production only)"
            description="Flagsmith Management API calls remain GET-only (feature flags are untouched), while Mode 1 explicitly writes synthetic SDK events to /api/v1/events/."
          >
            <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
              <div className="kv-grid">
                <div className="kv-item">
                  <span className="kv-label">Target environment</span>
                  <span className="kv-value">
                    {session.selected_environment_name ?? "None selected"}
                  </span>
                  <span className="kv-sub">
                    {isProdBlocked
                      ? "Blocked (production-named)"
                      : "Non-production target"}
                  </span>
                </div>
                <div className="kv-item">
                  <span className="kv-label">Synthetic exposure events</span>
                  <span className="kv-value mono">
                    $flag_exposure ({expectedSyntheticExposures})
                  </span>
                  <span className="kv-sub">
                    {spec.exposures_per_variant} control +{" "}
                    {spec.exposures_per_variant} {spec.treatment_key}
                  </span>
                </div>
                <div className="kv-item">
                  <span className="kv-label">Synthetic conversion events</span>
                  <span className="kv-value mono">
                    {spec.expected_event_name} ({expectedSyntheticConversions})
                  </span>
                  <span className="kv-sub">
                    Total batch:{" "}
                    {expectedSyntheticExposures + expectedSyntheticConversions}{" "}
                    events
                  </span>
                </div>
              </div>

              <div className="form-grid-3">
                <FormField
                  id="live-canary-feature"
                  label="Canary feature flag name"
                  hint="Dedicated non-production multivariate flag."
                >
                  <input
                    id="live-canary-feature"
                    type="text"
                    className="form-input mono"
                    value={spec.feature_name}
                    onChange={(e) =>
                      onChangeSpec({
                        ...spec,
                        feature_name: e.target.value,
                        fault_mode: "none",
                      })
                    }
                  />
                </FormField>

                <FormField
                  id="live-canary-event"
                  label="Expected conversion event name"
                  hint="Case-sensitive event name expected in warehouse."
                >
                  <input
                    id="live-canary-event"
                    type="text"
                    className="form-input mono"
                    value={spec.expected_event_name}
                    onChange={(e) =>
                      onChangeSpec({
                        ...spec,
                        expected_event_name: e.target.value,
                        fault_mode: "none",
                      })
                    }
                  />
                </FormField>

                <FormField
                  id="live-canary-count"
                  label="Synthetic identities per variant"
                  hint="Keep modest in testing environments (10–1,000)."
                >
                  <input
                    id="live-canary-count"
                    type="number"
                    min={10}
                    max={1000}
                    className="form-input"
                    value={spec.exposures_per_variant}
                    onChange={(e) =>
                      onChangeSpec({
                        ...spec,
                        exposures_per_variant: Math.max(
                          10,
                          Math.min(1000, Number(e.target.value) || 50),
                        ),
                        fault_mode: "none",
                      })
                    }
                  />
                </FormField>
              </div>

              <div className="consent-box">
                <div style={{ fontWeight: 600, fontSize: 13.5 }}>
                  Explicit telemetry write confirmation required
                </div>

                <label className="consent-item">
                  <input
                    type="checkbox"
                    checked={confirmIngestion}
                    disabled={isProdBlocked || noEnvSelected}
                    onChange={(e) => setConfirmIngestion(e.target.checked)}
                  />
                  <span>
                    I understand Mode 1 writes{" "}
                    {expectedSyntheticExposures + expectedSyntheticConversions}{" "}
                    synthetic events (<span className="mono">$flag_exposure</span>{" "}
                    and <span className="mono">{spec.expected_event_name}</span>)
                    to <span className="mono">{session.api_url}/api/v1/events/</span>.
                  </span>
                </label>

                <label className="consent-item">
                  <input
                    type="checkbox"
                    checked={confirmNonProd}
                    disabled={isProdBlocked || noEnvSelected}
                    onChange={(e) => setConfirmNonProd(e.target.checked)}
                  />
                  <span>
                    I confirm that{" "}
                    <strong>
                      {session.selected_environment_name ?? "the selected target"}
                    </strong>{" "}
                    is a dedicated non-production testing environment.
                  </span>
                </label>
              </div>

              <div>
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={!canExecuteSynthetic}
                  onClick={() =>
                    onRunLiveCanary({
                      spec: { ...spec, fault_mode: "none" },
                      confirm_synthetic_ingestion: confirmIngestion,
                      confirm_non_production_target: confirmNonProd,
                    })
                  }
                >
                  {loading ? (
                    <Loader2 size={16} className="spin" />
                  ) : (
                    <Play size={16} />
                  )}
                  <span>
                    {loading
                      ? "Submitting synthetic Canary batch..."
                      : "Execute guarded synthetic Canary"}
                  </span>
                </button>
              </div>
            </div>
          </SectionCard>
        </>
      )}

      {/* Results Display */}
      {loading && !activeReport ? (
        <LoadingState message="Running pipeline verification against Flagsmith..." />
      ) : !activeReport ? (
        <EmptyState
          title={
            canaryTab === "observational"
              ? "Mode 2 inspection has not been run for the current selection"
              : "Mode 1 synthetic Canary has not been run for the current environment"
          }
          description={
            canaryTab === "observational"
              ? "Click 'Inspect real experiment evidence' above to check live exposures, warehouse events, and variant joins."
              : "Confirm both non-production safety checkboxes above and click 'Execute guarded synthetic Canary'."
          }
        />
      ) : (
        <SectionCard
          title={
            activeReport.mode === "observational_evidence"
              ? "Mode 2 — Real experiment evidence results"
              : "Mode 1 — Synthetic Canary diagnostic results"
          }
          description={activeReport.summary}
          action={<StatusBadge status={activeReport.status} />}
        >
          <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
            {activeReport.limitations && activeReport.limitations.length > 0 && (
              <div className="context-banner info">
                <Info size={16} />
                <div>
                  <strong>Verification scope &amp; limitations:</strong>{" "}
                  {activeReport.limitations.join(" ")}
                </div>
              </div>
            )}

            {activeReport.mode === "live_flagsmith" &&
              activeReport.emitted_event_counts && (
                <div className="kv-grid">
                  <div className="kv-item">
                    <span className="kv-label">Events accepted / submitted</span>
                    <span className="kv-value">
                      {activeReport.events_accepted} /{" "}
                      {activeReport.events_generated} (
                      {activeReport.events_rejected} rejected)
                    </span>
                    <span className="kv-sub">POST /api/v1/events/</span>
                  </div>
                  <div className="kv-item">
                    <span className="kv-label">Synthetic events emitted</span>
                    <span className="kv-value mono">
                      {Object.entries(activeReport.emitted_event_counts)
                        .map(([k, v]) => `${k}: ${v}`)
                        .join(", ")}
                    </span>
                    <span className="kv-sub">Deterministic synthetic batch</span>
                  </div>
                  <div className="kv-item">
                    <span className="kv-label">Variant-level attribution</span>
                    <span className="kv-value">
                      {activeReport.attribution_verified
                        ? "Verified"
                        : "Not verified via REST"}
                    </span>
                    <span className="kv-sub">
                      Unverified attribution never produces GREEN
                    </span>
                  </div>
                </div>
              )}

            {activeReport.discrepancies.map((d, idx) => (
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
                </div>
              </div>
            ))}

            <div className="check-list">
              {activeReport.checks.map((check) => (
                <CheckRow key={check.name} check={check} />
              ))}
            </div>
          </div>
        </SectionCard>
      )}
    </>
  );
}
