import {
  Activity,
  ChevronDown,
  FlaskConical,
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

  return (
    <>
      <PageHeader
        eyebrow={
          <span className="mode-pill mode-pill-live">
            Live Flagsmith Workspace
          </span>
        }
        title="Live Overview"
        subtitle="Real-time read-only status of your connected Flagsmith installation, experimentation warehouse, and selected experiment."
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

      {/* Connected Infrastructure Context */}
      <SectionCard
        title="Connected Flagsmith workspace"
        description="Active server session state retrieved from your self-hosted Flagsmith API."
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div className="kv-grid">
            <div className="kv-item">
              <span className="kv-label">Flagsmith instance</span>
              <span className="kv-value mono">
                {session.api_url ?? "Not connected"}
              </span>
              <span className="kv-sub">
                Scheme: {session.auth_scheme ?? "Api-Key"} (read-only)
              </span>
            </div>

            <div className="kv-item">
              <span className="kv-label">Selected project</span>
              <span className="kv-value">
                {activeProject
                  ? activeProject.name
                  : session.organisations[0]?.name ?? "Unscoped / Manual"}
              </span>
              <span className="kv-sub">
                {session.projects.length} project(s) discovered
              </span>
            </div>

            <div className="kv-item">
              <span className="kv-label">Selected environment</span>
              <span className="kv-value">
                {session.selected_environment_name ?? "None selected"}
              </span>
              <span className="kv-sub">
                {session.selected_environment_is_production
                  ? "Production environment (Canary blocked)"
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
          </div>

          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => onNavigateLive("live_experiments")}
            >
              <FlaskConical size={14} />
              <span>Inspect experiments ({session.experiments.length})</span>
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => onNavigateLive("live_canary")}
            >
              <Activity size={14} />
              <span>Open Ground-Truth Canary</span>
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => onNavigateLive("live_peek")}
            >
              <ShieldAlert size={14} />
              <span>Open Peek Guard</span>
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

          <div className="metrics-grid-3">
            <MetricCard
              label="Connection health"
              value={session.connection_status}
              caption={`${session.connection_checks.filter((c) => c.status === "GREEN").length} / ${session.connection_checks.length} connection checks passed`}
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
                  : "No warehouse connection reported for this environment"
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
              label="Experiment results availability"
              value={
                expData
                  ? expData.results_accessible
                    ? "Accessible"
                    : "Not accessible"
                  : "No experiment selected"
              }
              caption={
                expData
                  ? expData.results_accessible
                    ? `${expData.variant_counts.length} variant(s) with computed counts`
                    : "Flagsmith has not computed statistical counts yet"
                  : "Select an experiment on the Experiments page"
              }
              status={
                expData
                  ? expData.results_accessible
                    ? "GREEN"
                    : "UNKNOWN"
                  : "UNKNOWN"
              }
            />
          </div>

          <details className="disclosure-box" open>
            <summary className="disclosure-summary">
              <span>
                Live workspace verification checks ({overview.checks.length})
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
