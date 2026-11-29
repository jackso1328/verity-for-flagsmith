import {
  Activity,
  AlertCircle,
  AlertTriangle,
  FlaskConical,
  Info,
  Loader2,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import { FormField } from "../components/FormField";
import { PageHeader } from "../components/PageHeader";
import { SectionCard } from "../components/SectionCard";
import { EmptyState, LoadingState } from "../components/States";
import { StatusBadge } from "../components/StatusBadge";
import type {
  DataProvenance,
  ExperimentSummary,
  LiveExperimentDataView,
  LiveNavPage,
} from "../types";

function provenanceLabel(prov: DataProvenance): string {
  switch (prov) {
    case "flagsmith_api":
      return "Retrieved directly from Flagsmith";
    case "warehouse":
      return "Retrieved from configured warehouse";
    case "verity_calculated":
      return "Calculated by Verity";
    case "user_supplied":
      return "User-supplied policy";
    default:
      return "Unavailable / not verified";
  }
}

interface LiveExperimentsPageProps {
  projectName: string | null;
  environmentName: string | null;
  experiments: ExperimentSummary[];
  selectedExperimentId: number | null;
  experimentData: LiveExperimentDataView | null;
  loading: boolean;
  onSelectExperiment: (experimentId: number) => void;
  onSelectMetric: (metricId: number) => void;
  onSelectTreatment: (treatmentKey: string) => void;
  onRefreshExperiment: () => void;
  onNavigateLive: (page: LiveNavPage) => void;
}

export function LiveExperimentsPage({
  projectName,
  environmentName,
  experiments,
  selectedExperimentId,
  experimentData,
  loading,
  onSelectExperiment,
  onSelectMetric,
  onSelectTreatment,
  onRefreshExperiment,
  onNavigateLive,
}: LiveExperimentsPageProps) {
  const activeMetric = experimentData?.selected_metric ?? null;
  const treatmentCandidates =
    experimentData?.configured_variants.filter((v) => v !== "control") ?? [];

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
        subtitle={`Real experiments discovered via Flagsmith's read-only Management API in ${projectName ? `${projectName} / ` : ""}${environmentName ?? "your selected environment"}.`}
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
              <span>Refresh from Flagsmith</span>
            </button>
          ) : undefined
        }
      />

      <SectionCard
        title={`Discovered experiments (${experiments.length})`}
        description="Select an experiment to inspect its metadata, variant allocations, attached metrics, source provenance, and stored statistical results."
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
                        exp.status === "running" || exp.status === "completed"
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
        <LoadingState message="Fetching experiment detail, metric definitions, exposures, and stored results from Flagsmith..." />
      ) : experimentData ? (
        <>
          {/* Metadata, Variants & Metric Selection */}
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
                  experimentData.status === "completed"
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
                  <span className="kv-label">Project / Environment</span>
                  <span className="kv-value">
                    {projectName ?? "Project"} / {environmentName ?? "Environment"}
                  </span>
                  <span className="kv-sub">
                    Source: {provenanceLabel("flagsmith_api")}
                  </span>
                </div>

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
                    {experimentData.rollout_percentage !== null
                      ? ` · Rollout ${experimentData.rollout_percentage}%`
                      : ""}
                  </span>
                </div>

                <div className="kv-item">
                  <span className="kv-label">Configured variant keys</span>
                  <span className="kv-value mono">
                    {experimentData.configured_variants.join(", ")}
                  </span>
                  <span className="kv-sub">
                    {experimentData.unkeyed_multivariate_options > 0
                      ? `${experimentData.unkeyed_multivariate_options} unkeyed option(s) detected!`
                      : "All multivariate options keyed"}
                  </span>
                </div>

                <div className="kv-item">
                  <span className="kv-label">Quarantined exposures</span>
                  <span className="kv-value">
                    {experimentData.excluded_quarantined_identities !== null
                      ? experimentData.excluded_quarantined_identities.toLocaleString()
                      : "Unavailable"}
                  </span>
                  <span className="kv-sub">
                    Source:{" "}
                    {provenanceLabel(
                      experimentData.provenance_summary["exposures_summary"] ??
                        "unavailable",
                    )}
                  </span>
                </div>
              </div>

              {experimentData.unkeyed_multivariate_options > 0 && (
                <div className="failure-callout">
                  <div className="failure-callout-title">
                    <AlertTriangle size={16} />
                    <span>Unkeyed multivariate option detected</span>
                  </div>
                  <div className="failure-callout-body">
                    {experimentData.unkeyed_multivariate_options} multivariate
                    option(s) on this feature flag have no variation{" "}
                    <span className="mono">key</span>. Flagsmith cannot
                    attribute exposure events to unkeyed options.
                  </div>
                </div>
              )}

              {/* Metric & Treatment Selectors */}
              {experimentData.metric_views.length > 0 && (
                <div className="form-grid-2">
                  <FormField
                    id="live-exp-metric-select"
                    label="Selected Flagsmith metric"
                    hint="Changing metric invalidates prior metric-scoped Peek Guard records."
                  >
                    <select
                      id="live-exp-metric-select"
                      className="form-select"
                      value={experimentData.selected_metric_id ?? ""}
                      onChange={(e) => {
                        const nextId = Number(e.target.value);
                        if (nextId) onSelectMetric(nextId);
                      }}
                    >
                      {experimentData.metric_views.map((mv) => (
                        <option key={mv.metric_id} value={mv.metric_id}>
                          {mv.metric_name} ({mv.aggregation}
                          {mv.event_name ? ` · event '${mv.event_name}'` : ""}) —{" "}
                          {mv.peek_guard_compatible
                            ? "Peek Guard compatible"
                            : "Unsupported for binomial Peek Guard"}
                        </option>
                      ))}
                    </select>
                  </FormField>

                  {treatmentCandidates.length > 1 && (
                    <FormField
                      id="live-exp-trt-select"
                      label="Treatment variant compared against control"
                      hint="Select which non-control variation arm Verity evaluates."
                    >
                      <select
                        id="live-exp-trt-select"
                        className="form-select mono"
                        value={experimentData.selected_treatment_key ?? ""}
                        onChange={(e) => {
                          if (e.target.value) onSelectTreatment(e.target.value);
                        }}
                      >
                        {treatmentCandidates.map((vKey) => (
                          <option key={vKey} value={vKey}>
                            {vKey}
                          </option>
                        ))}
                      </select>
                    </FormField>
                  )}
                </div>
              )}

              {/* Configured Metrics Table */}
              <div>
                <div className="form-label" style={{ marginBottom: 8 }}>
                  Attached experiment metrics ({experimentData.metric_views.length})
                </div>
                {experimentData.metric_views.length === 0 ? (
                  <div className="context-banner info">
                    <Info size={16} />
                    <div>
                      No metrics are attached to this experiment in Flagsmith.
                    </div>
                  </div>
                ) : (
                  <div className="data-table-wrap">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Metric</th>
                          <th>Aggregation</th>
                          <th>Warehouse event</th>
                          <th>Direction</th>
                          <th>Peek Guard compatibility</th>
                        </tr>
                      </thead>
                      <tbody>
                        {experimentData.metric_views.map((mv) => (
                          <tr key={mv.metric_id}>
                            <td className="mono">{mv.metric_name}</td>
                            <td className="mono">{mv.aggregation}</td>
                            <td className="mono">
                              {mv.event_name ?? "Not exposed"}
                            </td>
                            <td>
                              {mv.expected_direction || mv.direction || "—"}
                            </td>
                            <td>
                              <StatusBadge
                                status={
                                  mv.peek_guard_compatible
                                    ? "GREEN"
                                    : mv.compatibility_status ===
                                        "unsupported_aggregation"
                                      ? "YELLOW"
                                      : "UNKNOWN"
                                }
                                label={
                                  mv.peek_guard_compatible
                                    ? "Compatible (occurrence)"
                                    : mv.compatibility_status ===
                                        "unsupported_aggregation"
                                      ? `Unsupported (${mv.aggregation})`
                                      : "Missing / uncomputed"
                                }
                                size="sm"
                              />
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

          {/* Stored Statistical Results & Provenance */}
          <SectionCard
            title={
              activeMetric
                ? `Stored results for metric: ${activeMetric.metric_name} (${activeMetric.aggregation})`
                : "Stored statistical results"
            }
            description="Original Flagsmith values are preserved unaltered. Missing variants remain missing (never coerced to zero), and non-occurrence metrics are never converted into fake binary conversion counts."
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

                <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => onNavigateLive("live_canary")}
                  >
                    <Activity size={14} />
                    <span>Inspect pipeline evidence in Canary</span>
                  </button>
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
            ) : activeMetric ? (
              <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                {/* Metric Compatibility / Transformation Banner */}
                {!activeMetric.peek_guard_compatible ? (
                  <div className="context-banner sandbox">
                    <AlertTriangle size={16} />
                    <div>
                      <strong>Metric limitation:</strong>{" "}
                      {activeMetric.compatibility_explanation}
                    </div>
                  </div>
                ) : (
                  activeMetric.transformation_note && (
                    <div className="context-banner info">
                      <Info size={16} />
                      <div>
                        <strong>Metric interpretation:</strong>{" "}
                        {activeMetric.transformation_note}
                      </div>
                    </div>
                  )
                )}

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
                      {" · "}
                      {provenanceLabel(
                        experimentData.provenance_summary[
                          "experiment_results"
                        ] ?? "flagsmith_api",
                      )}
                    </span>
                  </div>

                  <div className="kv-item">
                    <span className="kv-label">Flagsmith SRM p-value</span>
                    <span className="kv-value mono">
                      {experimentData.srm_p_value !== null
                        ? experimentData.srm_p_value.toFixed(4)
                        : "Unavailable"}
                    </span>
                    <span className="kv-sub">
                      Source: {provenanceLabel(experimentData.srm_provenance)}
                    </span>
                  </div>

                  <div className="kv-item">
                    <span className="kv-label">Planned sample &amp; looks</span>
                    <span className="kv-value">Unavailable in Flagsmith</span>
                    <span className="kv-sub">
                      Not stored by Flagsmith API; supply in Peek Guard
                    </span>
                  </div>
                </div>

                <div className="data-table-wrap">
                  <table className="data-table tabular">
                    <thead>
                      <tr>
                        <th>Variant key</th>
                        <th>Rollout split</th>
                        <th>Exposures (n)</th>
                        <th>Raw metric sum</th>
                        <th>Validated conversions</th>
                        <th>Bayesian lift</th>
                        <th>Bayesian chance to win</th>
                        <th>Source provenance</th>
                      </tr>
                    </thead>
                    <tbody>
                      {activeMetric.variants.map((vc) => (
                        <tr key={vc.variant_key}>
                          <td className="mono">{vc.variant_key}</td>
                          <td>
                            {vc.configured_allocation_pct !== null
                              ? `${vc.configured_allocation_pct.toFixed(1)}%`
                              : "—"}
                          </td>
                          <td>
                            {vc.has_source_stats && vc.exposures_n !== null
                              ? vc.exposures_n.toLocaleString()
                              : "Missing in source"}
                          </td>
                          <td>
                            {vc.has_source_stats && vc.raw_metric_sum !== null
                              ? vc.raw_metric_sum.toLocaleString()
                              : "Missing in source"}
                          </td>
                          <td>
                            {vc.conversion_count !== null
                              ? vc.conversion_count.toLocaleString()
                              : activeMetric.aggregation !== "occurrence"
                                ? "N/A (non-occurrence)"
                                : "Missing"}
                          </td>
                          <td>
                            {vc.bayesian_lift !== null
                              ? `${(vc.bayesian_lift * 100).toFixed(2)}%`
                              : "—"}
                          </td>
                          <td>
                            {vc.bayesian_chance_to_win !== null
                              ? `${(vc.bayesian_chance_to_win * 100).toFixed(1)}%`
                              : "—"}
                          </td>
                          <td>
                            <span className="evidence-chip">
                              {provenanceLabel(vc.provenance)}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
                  <button
                    type="button"
                    className="btn"
                    onClick={() => onNavigateLive("live_canary")}
                  >
                    <Activity size={15} />
                    <span>Inspect pipeline evidence (Canary Mode 2)</span>
                  </button>
                  {activeMetric.peek_guard_compatible && (
                    <button
                      type="button"
                      className="btn btn-primary"
                      onClick={() => onNavigateLive("live_peek")}
                    >
                      <ShieldAlert size={15} />
                      <span>Evaluate in Peek Guard</span>
                    </button>
                  )}
                </div>
              </div>
            ) : null}
          </SectionCard>
        </>
      ) : null}
    </>
  );
}
