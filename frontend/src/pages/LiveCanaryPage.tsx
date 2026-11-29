import { useState } from "react";
import {
  Activity,
  AlertTriangle,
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
  LiveNavPage,
  LiveSessionStateResponse,
  VerificationStatus,
} from "../types";

interface LiveCanaryPageProps {
  session: LiveSessionStateResponse;
  spec: CanarySpec;
  onChangeSpec: (spec: CanarySpec) => void;
  report: CanaryReport | null;
  loading: boolean;
  onRunLiveCanary: (req: LiveCanaryGuardedRequest) => void;
  onNavigateLive: (page: LiveNavPage) => void;
}

export function LiveCanaryPage({
  session,
  spec,
  onChangeSpec,
  report,
  loading,
  onRunLiveCanary,
  onNavigateLive,
}: LiveCanaryPageProps) {
  const [confirmIngestion, setConfirmIngestion] = useState(false);
  const [confirmNonProd, setConfirmNonProd] = useState(false);

  const isProdBlocked = session.selected_environment_is_production;
  const noEnvSelected = !session.has_selected_environment_key;
  const canExecute =
    !isProdBlocked &&
    !noEnvSelected &&
    confirmIngestion &&
    confirmNonProd &&
    !loading;

  const ingestionCheck = report?.checks.find(
    (c) => c.name === "canary_event_ingestion",
  );
  const warehouseObsCheck = report?.checks.find(
    (c) => c.name === "canary_warehouse_observation",
  );
  const joinCheck = report?.checks.find(
    (c) => c.name === "canary_variant_join",
  );

  const exposureAttrStatus: VerificationStatus = joinCheck?.status ?? "UNKNOWN";
  const conversionAttrStatus: VerificationStatus =
    joinCheck?.status ?? "UNKNOWN";

  return (
    <>
      <PageHeader
        eyebrow={
          <>
            <Activity size={14} />
            <span>Live Flagsmith · Guarded Canary</span>
          </>
        }
        title="Ground-Truth Canary"
        subtitle="Submit controlled synthetic telemetry to a dedicated non-production Flagsmith test environment and inspect warehouse ingestion."
      />

      {noEnvSelected && (
        <div className="failure-callout">
          <div className="failure-callout-title">
            <AlertTriangle size={16} />
            <span>No Flagsmith environment selected</span>
          </div>
          <div className="failure-callout-body">
            Select a non-production Flagsmith environment in Connection Settings
            before running a live Canary check.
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
            Live Canary submits synthetic exposure and conversion events to{" "}
            <span className="mono">/api/v1/events/</span>. Verity blocks
            synthetic telemetry submission when the target environment is named
            like a Production environment. Switch to a Development, Staging, or
            dedicated Canary environment first.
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
        title="Target environment & synthetic telemetry configuration"
        description="Review the target Flagsmith environment and configure the non-production Canary feature flag and event name."
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
          <div className="kv-grid">
            <div className="kv-item">
              <span className="kv-label">Target Flagsmith URL</span>
              <span className="kv-value mono">
                {session.api_url ?? "Not connected"}
              </span>
              <span className="kv-sub">POST /api/v1/events/</span>
            </div>
            <div className="kv-item">
              <span className="kv-label">Target environment</span>
              <span className="kv-value">
                {session.selected_environment_name ?? "None selected"}
              </span>
              <span className="kv-sub">
                {isProdBlocked
                  ? "Blocked (production-named)"
                  : "Eligible with explicit consent"}
              </span>
            </div>
            <div className="kv-item">
              <span className="kv-label">Production flag safety</span>
              <span className="kv-value">Read-only on flags</span>
              <span className="kv-sub">
                Verity never creates, edits, or toggles flags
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
              hint="Keep modest in live testing environments (10–1,000)."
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

          {/* Mandatory Explicit User Confirmation */}
          <div className="consent-box">
            <div style={{ fontWeight: 600, fontSize: 13.5 }}>
              Required confirmation before sending synthetic events
            </div>

            <label className="consent-item">
              <input
                type="checkbox"
                checked={confirmIngestion}
                disabled={isProdBlocked || noEnvSelected}
                onChange={(e) => setConfirmIngestion(e.target.checked)}
              />
              <span>
                I understand that Verity will submit synthetic{" "}
                <span className="mono">$exposure</span> and{" "}
                <span className="mono">{spec.expected_event_name}</span> events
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
              disabled={!canExecute}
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
                  ? "Submitting live Canary batch..."
                  : "Execute guarded Live Canary"}
              </span>
            </button>
          </div>
        </div>
      </SectionCard>

      {loading && !report ? (
        <LoadingState message="Submitting synthetic telemetry to Flagsmith and checking warehouse metadata..." />
      ) : !report ? (
        <EmptyState
          title="Live Canary has not been run in this session"
          description="Confirm both non-production safety checks above and click 'Execute guarded Live Canary'."
        />
      ) : (
        <SectionCard
          title="Live Canary verification breakdown"
          description={report.summary}
          action={<StatusBadge status={report.status} />}
        >
          <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
            <div className="context-banner info">
              <Info size={16} />
              <div>
                <strong>Honest verification boundary:</strong> Verity separates
                HTTP ingestion and warehouse event-name visibility from SQL
                per-variant join attribution. Because Flagsmith&apos;s
                Management API reports aggregate warehouse event names rather
                than per-identity SQL joins, per-variant attribution is never
                marked GREEN without direct warehouse SQL access.
              </div>
            </div>

            {/* Strictly separated 4 dimensions */}
            <div className="metrics-grid-2">
              <div className="metric-card">
                <div className="metric-card-top">
                  <span className="metric-label">
                    1. Event ingestion accepted
                  </span>
                  <StatusBadge
                    status={ingestionCheck?.status ?? "UNKNOWN"}
                    size="sm"
                  />
                </div>
                <div className="metric-value">
                  {report.events_accepted.toLocaleString()} /{" "}
                  {report.events_generated.toLocaleString()}
                </div>
                <div className="metric-caption">
                  {ingestionCheck?.summary ??
                    "HTTP response from Flagsmith /api/v1/events/."}
                </div>
              </div>

              <div className="metric-card">
                <div className="metric-card-top">
                  <span className="metric-label">2. Event names observed</span>
                  <StatusBadge
                    status={warehouseObsCheck?.status ?? "UNKNOWN"}
                    size="sm"
                  />
                </div>
                <div className="metric-value">
                  {report.observed_event_names.length > 0
                    ? report.observed_event_names.join(", ")
                    : "None observed"}
                </div>
                <div className="metric-caption">
                  {warehouseObsCheck?.summary ??
                    "Distinct event names reported by warehouse metadata."}
                </div>
              </div>

              <div className="metric-card">
                <div className="metric-card-top">
                  <span className="metric-label">
                    3. Per-variant exposure attribution verified
                  </span>
                  <StatusBadge status={exposureAttrStatus} size="sm" />
                </div>
                <div className="metric-value">Unverified via REST API</div>
                <div className="metric-caption">
                  Requires read-only SQL access to warehouse exposure rows;
                  Management API only exposes distinct event names.
                </div>
              </div>

              <div className="metric-card">
                <div className="metric-card-top">
                  <span className="metric-label">
                    4. Conversion attribution verified
                  </span>
                  <StatusBadge status={conversionAttrStatus} size="sm" />
                </div>
                <div className="metric-value">Unverified via REST API</div>
                <div className="metric-caption">
                  {joinCheck?.summary ??
                    "Per-identity exposure-to-conversion join requires read-only warehouse SQL verification."}
                </div>
              </div>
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
