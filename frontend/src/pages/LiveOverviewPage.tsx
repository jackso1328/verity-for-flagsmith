import {
  Activity,
  ChevronDown,
  Clock,
  FlaskConical,
  Info,
  Loader2,
  RefreshCw,
  Settings,
  ShieldAlert,
} from "lucide-react";
import { CheckRow } from "../components/CheckRow";
import { MetricCard } from "../components/MetricCard";
import { PageHeader } from "../components/PageHeader";
import { SectionCard } from "../components/SectionCard";
import { LoadingState } from "../components/States";
import { StatusBadge } from "../components/StatusBadge";
import { VerdictCard } from "../components/VerdictCard";
import type {
  LiveNavPage,
  LiveSessionStateResponse,
  LiveWorkspaceOverviewResponse,
} from "../types";

interface LiveOverviewPageProps {
  session: LiveSessionStateResponse;
  overview: LiveWorkspaceOverviewResponse | null;
  loading: boolean;
  onRefresh: () => void;
  onNavigateLive: (page: LiveNavPage) => void;
}

export function LiveOverviewPage({
  session,
  overview,
  loading,
  onRefresh,
  onNavigateLive,
}: LiveOverviewPageProps) {
  const activeProject = session.projects.find(
    (p) => p.id === session.selected_project_id,
  );
  const warehouse = session.warehouses[0] ?? null;
  const expData = overview?.selected_experiment_data ?? null;
  const selectedMetric = expData?.selected_metric ?? null;
  const records = overview?.verification_records ?? session.verification_records;

  return (
    <>
      <PageHeader
        eyebrow={
          <span className="mode-pill mode-pill-live">
            Live Flagsmith Workspace
          </span>
        }
        title="Live Overview"
        subtitle="Actual verification state for your connected Flagsmith instance, selected experiment, metric, and session verification records."
        actions={
          <button
            type="button"
            className="btn btn-primary"
            disabled={loading}
            onClick={onRefresh}
          >
            {loading ? (
              <Loader2 size={15} className="spin" />
            ) : (
              <RefreshCw size={15} />
            )}
            <span>Refresh from Flagsmith</span>
          </button>
        }
      />

      <div className="context-banner info">
        <Info size={16} />
        <div>
          <strong>Connection vs. experiment verification:</strong> Reaching your
          Flagsmith API only confirms connectivity. An experiment verdict
          reaches <strong>GREEN</strong> only when pipeline attribution and
          statistical stopping criteria are both verified with live evidence.
        </div>
      </div>

      {/* Connected Selection Context */}
      <SectionCard
        title="Selected Flagsmith context"
        description="Changing project, environment, experiment, or metric automatically marks previous verification records stale."
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div className="kv-grid">
            <div className="kv-item">
              <span className="kv-label">Flagsmith instance</span>
              <span className="kv-value mono">
                {session.api_url ?? "Not connected"}
              </span>
              <span className="kv-sub">
                Scheme: {session.auth_scheme ?? "Api-Key"} (GET-only Management
                API)
              </span>
            </div>

            <div className="kv-item">
              <span className="kv-label">Project / Environment</span>
              <span className="kv-value">
                {activeProject
                  ? activeProject.name
                  : session.organisations[0]?.name ?? "Unscoped"}{" "}
                / {session.selected_environment_name ?? "None"}
              </span>
              <span className="kv-sub">
                {session.selected_environment_is_production
                  ? "Production environment (Mode 1 Canary blocked)"
                  : "Non-production environment"}
              </span>
            </div>

            <div className="kv-item">
              <span className="kv-label">Selected experiment</span>
              <span className="kv-value mono">
                {expData
                  ? expData.name
                  : session.selected_experiment_id
                    ? `#${session.selected_experiment_id}`
                    : "None selected"}
              </span>
              <span className="kv-sub">
                {session.experiments.length} experiment(s) in environment
              </span>
            </div>

            <div className="kv-item">
              <span className="kv-label">Selected metric</span>
              <span className="kv-value mono">
                {selectedMetric
                  ? `${selectedMetric.metric_name} (${selectedMetric.aggregation})`
                  : "None selected"}
              </span>
              <span className="kv-sub">
                {selectedMetric
                  ? selectedMetric.peek_guard_compatible
                    ? `Compatible · event '${selectedMetric.event_name ?? "unexposed"}'`
                    : `Unsupported (${selectedMetric.aggregation})`
                  : "Select experiment to inspect metrics"}
              </span>
            </div>
          </div>

          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => onNavigateLive("live_experiments")}
            >
              <FlaskConical size={14} />
              <span>Experiments ({session.experiments.length})</span>
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => onNavigateLive("live_canary")}
            >
              <Activity size={14} />
              <span>Ground-Truth Canary</span>
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => onNavigateLive("live_peek")}
            >
              <ShieldAlert size={14} />
              <span>Peek Guard</span>
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => onNavigateLive("live_settings")}
            >
              <Settings size={14} />
              <span>Connection Settings</span>
            </button>
          </div>
        </div>
      </SectionCard>

      {loading && !overview ? (
        <LoadingState message="Querying live Flagsmith workspace status..." />
      ) : overview ? (
        <>
          <VerdictCard
            status={overview.overall_status}
            headline={overview.headline}
            explanation={overview.explanation}
            recommendation={overview.recommendation}
            mode="live_flagsmith"
          />

          <div className="metrics-grid-4">
            <MetricCard
              label="Connection health"
              value={session.connection_status}
              caption={`${session.connection_checks.filter((c) => c.status === "GREEN").length} / ${session.connection_checks.length} connection probes passed`}
              status={session.connection_status}
            />

            <MetricCard
              label="Warehouse connection"
              value={
                warehouse
                  ? `${warehouse.warehouse_type} (${warehouse.status})`
                  : "None configured"
              }
              caption={
                warehouse
                  ? warehouse.total_events_received !== null
                    ? `${warehouse.total_events_received.toLocaleString()} total events recorded`
                    : warehouse.name || "Warehouse registered"
                  : "No warehouse reported for this environment"
              }
              status={
                warehouse?.status === "connected"
                  ? "GREEN"
                  : warehouse?.status === "errored"
                    ? "RED"
                    : "YELLOW"
              }
            />

            <MetricCard
              label="Experiment results"
              value={
                expData
                  ? expData.results_accessible
                    ? "Accessible"
                    : "Not accessible"
                  : "No experiment"
              }
              caption={
                expData
                  ? expData.results_accessible
                    ? `Retrieved from Flagsmith (${selectedMetric?.aggregation ?? "metric"})`
                    : "Uncomputed in Flagsmith"
                  : "Select an experiment"
              }
              status={
                expData
                  ? expData.results_accessible
                    ? "GREEN"
                    : "UNKNOWN"
                  : "UNKNOWN"
              }
            />

            <MetricCard
              label="Check summary"
              value={`${overview.passed_checks.length} passed`}
              caption={`${overview.failed_checks.length} failed · ${overview.warning_checks.length} warnings · ${overview.unknown_checks.length} unknown`}
              status={overview.overall_status}
            />
          </div>

          {/* Session-Persisted Verification Records */}
          <SectionCard
            title={`Session verification records (${records.length})`}
            description="Actual verification runs recorded in this server session. Records marked STALE were invalidated by a subsequent resource selection change and do not contribute to a GREEN verdict."
          >
            {records.length === 0 ? (
              <div style={{ fontSize: 13.5, color: "var(--text-secondary)" }}>
                No Canary or Peek Guard verifications have been executed in this
                session yet. Run <strong>Mode 2 evidence inspection</strong> on
                Ground-Truth Canary and evaluate your stopping policy on{" "}
                <strong>Peek Guard</strong>.
              </div>
            ) : (
              <div className="check-list">
                {records.map((rec, idx) => (
                  <div
                    key={`${rec.verification_type}-${idx}`}
                    className="check-row"
                  >
                    <div className="check-row-main">
                      <div className="check-row-header">
                        <span className="check-title">
                          {rec.verification_type === "canary_observational"
                            ? "Canary Mode 2 (Real experiment evidence)"
                            : rec.verification_type === "canary_synthetic"
                              ? "Canary Mode 1 (Synthetic telemetry test)"
                              : "Peek Guard (Live experiment + user policy)"}
                        </span>
                        <span className="check-id">{rec.execution_mode}</span>
                        {rec.stale && (
                          <StatusBadge
                            status="YELLOW"
                            label="STALE (Invalidated)"
                            size="sm"
                          />
                        )}
                      </div>
                      <div className="check-desc">{rec.evidence_summary}</div>
                      {rec.stale && rec.stale_reason && (
                        <div
                          style={{
                            fontSize: 12.5,
                            color: "var(--amber-text)",
                            fontWeight: 500,
                          }}
                        >
                          Invalidated: {rec.stale_reason}
                        </div>
                      )}
                      <div className="check-evidence">
                        <span className="evidence-chip">
                          <Clock
                            size={11}
                            style={{ verticalAlign: "middle", marginRight: 4 }}
                          />
                          {new Date(rec.recorded_at).toLocaleTimeString()}
                        </span>
                        {rec.environment_name && (
                          <span className="evidence-chip">
                            Env: {rec.environment_name}
                          </span>
                        )}
                        {rec.experiment_name && (
                          <span className="evidence-chip mono">
                            Exp: {rec.experiment_name}
                          </span>
                        )}
                        {rec.metric_name && (
                          <span className="evidence-chip mono">
                            Metric: {rec.metric_name}
                          </span>
                        )}
                      </div>
                    </div>
                    <StatusBadge
                      status={rec.stale ? "UNKNOWN" : rec.status}
                      label={rec.stale ? "Stale" : rec.status}
                      size="sm"
                    />
                  </div>
                ))}
              </div>
            )}
          </SectionCard>

          <details className="disclosure-box" open>
            <summary className="disclosure-summary">
              <span>
                All live verification checks ({overview.checks.length})
              </span>
              <ChevronDown size={16} />
            </summary>
            <div className="disclosure-content" style={{ paddingTop: 16 }}>
              <div className="check-list">
                {overview.checks.map((check, idx) => (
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
