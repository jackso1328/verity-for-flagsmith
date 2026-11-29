import {
  AlertCircle,
  FlaskConical,
  Info,
  Loader2,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import { PageHeader } from "../components/PageHeader";
import { SectionCard } from "../components/SectionCard";
import { EmptyState, LoadingState } from "../components/States";
import { StatusBadge } from "../components/StatusBadge";
import type {
  ExperimentSummary,
  LiveExperimentDataView,
  LiveNavPage,
} from "../types";

interface LiveExperimentsPageProps {
  environmentName: string | null;
  experiments: ExperimentSummary[];
  selectedExperimentId: number | null;
  experimentData: LiveExperimentDataView | null;
  loading: boolean;
  onSelectExperiment: (experimentId: number) => void;
  onRefreshExperiment: () => void;
  onNavigateLive: (page: LiveNavPage) => void;
}

export function LiveExperimentsPage({
  environmentName,
  experiments,
  selectedExperimentId,
  experimentData,
  loading,
  onSelectExperiment,
  onRefreshExperiment,
  onNavigateLive,
}: LiveExperimentsPageProps) {
  return (
    <>
      <PageHeader
        eyebrow={
          <>
            <FlaskConical size={14} />
            <span>Live Flagsmith · Experiments</span>
          </>
        }
        title="Experiments"
        subtitle={`Real experiments discovered via Flagsmith's read-only Management API in ${environmentName ?? "your selected environment"}.`}
        actions={
          selectedExperimentId !== null ? (
            <button
              type="button"
              className="btn"
              disabled={loading}
              onClick={onRefreshExperiment}
            >
              {loading ? (
                <Loader2 size={15} className="spin" />
              ) : (
                <RefreshCw size={15} />
              )}
              <span>Refresh experiment</span>
            </button>
          ) : undefined
        }
      />

      <SectionCard
        title={`Discovered experiments (${experiments.length})`}
        description="Select an experiment to inspect its metadata, variant configuration, metrics, and stored statistical results."
      >
        {experiments.length === 0 ? (
          <EmptyState
            title="No experiments found in this environment"
            description="Create an experiment in your Flagsmith UI (or switch to another environment in Connection Settings), then click Refresh."
          />
        ) : (
          <div className="selectable-grid">
            {experiments.map((exp) => {
              const isSelected = exp.id === selectedExperimentId;
              const featLabel =
                typeof exp.feature === "object" && exp.feature !== null
                  ? exp.feature.name
                  : exp.feature !== null
                    ? `Feature #${exp.feature}`
                    : "Unlinked feature";
              return (
                <button
                  key={exp.id}
                  type="button"
                  className={`selectable-card ${isSelected ? "selected" : ""}`}
                  disabled={loading}
                  onClick={() => onSelectExperiment(exp.id)}
                >
                  <div className="selectable-card-title">
                    <span className="mono">{exp.name}</span>
                    <StatusBadge
                      status={
                        exp.status === "running" || exp.status === "concluded"
                          ? "GREEN"
                          : "UNKNOWN"
                      }
                      label={exp.status}
                      size="sm"
                    />
                  </div>
                  <div className="selectable-card-desc">
                    Flag: <span className="mono">{featLabel}</span> ·{" "}
                    {exp.metrics.length} metric(s)
                  </div>
                </button>
              );
            })}
          </div>
        )}
      </SectionCard>

      {loading && !experimentData ? (
        <LoadingState message="Fetching experiment detail and stored results from Flagsmith..." />
      ) : experimentData ? (
        <>
          {/* 1 & 2: Separated Metadata & Variant Configuration */}
          <SectionCard
            title={`Experiment #${experimentData.experiment_id}: ${experimentData.name}`}
            description={
              experimentData.hypothesis ||
              "No hypothesis description configured in Flagsmith."
            }
            action={
              <StatusBadge
                status={
                  experimentData.status === "running" ||
                  experimentData.status === "concluded"
                    ? "GREEN"
                    : "UNKNOWN"
                }
                label={`State: ${experimentData.status}`}
              />
            }
          >
            <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
              <div className="kv-grid">
                <div className="kv-item">
                  <span className="kv-label">Linked feature flag</span>
                  <span className="kv-value mono">
                    {experimentData.feature_name ??
                      (experimentData.feature_id
                        ? `Feature #${experimentData.feature_id}`
                        : "Not reported")}
                  </span>
                  <span className="kv-sub">
                    Control value:{" "}
                    <span className="mono">
                      {experimentData.control_value ?? "default"}
                    </span>
                  </span>
                </div>

                <div className="kv-item">
                  <span className="kv-label">Configured variant keys</span>
                  <span className="kv-value mono">
                    {experimentData.configured_variants.join(", ")}
                  </span>
                  <span className="kv-sub">
                    {experimentData.configured_variants.length} variant arm(s)
                  </span>
                </div>

                <div className="kv-item">
                  <span className="kv-label">Started at</span>
                  <span className="kv-value">
                    {experimentData.started_at
                      ? new Date(experimentData.started_at).toLocaleString()
                      : "Not started yet"}
                  </span>
                  <span className="kv-sub">
                    {experimentData.ended_at
                      ? `Ended: ${new Date(experimentData.ended_at).toLocaleString()}`
                      : "Active / open"}
                  </span>
                </div>
              </div>

              {/* 3: Configured Metrics */}
              <div>
                <div className="form-label" style={{ marginBottom: 8 }}>
                  Configured experiment metrics ({experimentData.metrics.length})
                </div>
                {experimentData.metrics.length === 0 ? (
                  <div className="context-banner info">
                    <Info size={16} />
                    <div>
                      No metrics are attached to this experiment in Flagsmith
                      yet.
                    </div>
                  </div>
                ) : (
                  <div className="data-table-wrap">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Metric</th>
                          <th>Aggregation</th>
                          <th>Expected direction</th>
                        </tr>
                      </thead>
                      <tbody>
                        {experimentData.metrics.map((m, idx) => (
                          <tr key={m.id ?? idx}>
                            <td className="mono">
                              {m.metric_name ??
                                (m.metric ? `Metric #${m.metric}` : "Unnamed")}
                            </td>
                            <td>{m.aggregation ?? "—"}</td>
                            <td>
                              {m.expected_direction ?? m.direction ?? "—"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
          </SectionCard>

          {/* 4: Actual Statistical Results (Never fabricated) */}
          <SectionCard
            title="Stored statistical results"
            description="Visitor exposure counts and metric totals read directly from Flagsmith's /results/ endpoint."
            action={
              <StatusBadge
                status={experimentData.results_accessible ? "GREEN" : "UNKNOWN"}
                label={
                  experimentData.results_accessible
                    ? "Results accessible"
                    : "Experiment results not accessible"
                }
              />
            }
          >
            {!experimentData.results_accessible ? (
              <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                <div className="context-banner sandbox">
                  <AlertCircle size={16} />
                  <div>
                    <strong>Experiment results not accessible</strong>
                    <div style={{ marginTop: 4 }}>
                      {experimentData.results_unavailable_reason ??
                        "Flagsmith did not return computed statistical counts for this experiment."}
                    </div>
                    {experimentData.missing_data_source && (
                      <div style={{ marginTop: 4 }}>
                        <strong>Missing data source:</strong>{" "}
                        {experimentData.missing_data_source}
                      </div>
                    )}
                  </div>
                </div>

                <div style={{ fontSize: 13, color: "var(--text-secondary)" }}>
                  Verity never fabricates or substitutes sample visitor counts
                  when Flagsmith results are uncomputed. You can still open{" "}
                  <strong>Peek Guard</strong> to run A/A simulations or enter a
                  manual snapshot explicitly.
                </div>

                <div>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => onNavigateLive("live_peek")}
                  >
                    <ShieldAlert size={14} />
                    <span>Open Peek Guard (manual fallback available)</span>
                  </button>
                </div>
              </div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                <div className="kv-grid">
                  <div className="kv-item">
                    <span className="kv-label">Results computed at</span>
                    <span className="kv-value">
                      {experimentData.results_as_of
                        ? new Date(
                            experimentData.results_as_of,
                          ).toLocaleString()
                        : "Reported"}
                    </span>
                    <span className="kv-sub">
                      {experimentData.results_is_final
                        ? "Final snapshot"
                        : "Interim snapshot"}
                    </span>
                  </div>

                  <div className="kv-item">
                    <span className="kv-label">Flagsmith SRM p-value</span>
                    <span className="kv-value mono">
                      {experimentData.srm_p_value !== null
                        ? experimentData.srm_p_value.toFixed(4)
                        : "Not reported"}
                    </span>
                    <span className="kv-sub">Sample Ratio Mismatch check</span>
                  </div>
                </div>

                <div className="data-table-wrap">
                  <table className="data-table tabular">
                    <thead>
                      <tr>
                        <th>Variant key</th>
                        <th>Observed exposures (n)</th>
                        <th>Metric sum</th>
                        <th>Reported relative lift</th>
                        <th>Reported win probability</th>
                      </tr>
                    </thead>
                    <tbody>
                      {experimentData.variant_counts.map((vc) => (
                        <tr key={vc.variant_key}>
                          <td className="mono">{vc.variant_key}</td>
                          <td>{vc.exposures.toLocaleString()}</td>
                          <td>{vc.total_metric_sum.toLocaleString()}</td>
                          <td>
                            {vc.relative_lift !== null
                              ? `${(vc.relative_lift * 100).toFixed(2)}%`
                              : "—"}
                          </td>
                          <td>
                            {vc.win_probability !== null
                              ? `${(vc.win_probability * 100).toFixed(1)}%`
                              : "—"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div>
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => onNavigateLive("live_peek")}
                  >
                    <ShieldAlert size={15} />
                    <span>Evaluate real counts in Peek Guard</span>
                  </button>
                </div>
              </div>
            )}
          </SectionCard>
        </>
      ) : null}
    </>
  );
}
