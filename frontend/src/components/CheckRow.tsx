import type { CheckResult } from "../types";
import { StatusBadge } from "./StatusBadge";

const CHECK_TITLES: Record<string, string> = {
  verity_process: "Verity API service",
  flagsmith_configuration: "Flagsmith environment configuration",
  flagsmith_api: "Flagsmith API liveness",
  api_reachable: "Flagsmith API reachable",
  authentication_accepted: "Authentication accepted",
  environment_accessible: "Environment accessible",
  warehouse_readable: "Warehouse configuration readable",
  warehouse_connection: "Experimentation warehouse connection",
  experiments_readable: "Experiments endpoint access",
  live_environment_selected: "Target environment selected",
  live_experiment_selected: "Target experiment selected",
  live_experiment_results: "Stored experiment results availability",
  live_canary_attribution: "Live Canary attribution verification",
  canary_pipeline: "Live Canary pipeline verification",
  pillar_canary_pipeline: "Ground-Truth Canary summary",
  pillar_peek_guard_decision: "Peek Guard decision-safety summary",
  canary_live_prerequisites: "Live Canary prerequisites",
  canary_event_ingestion: "Synthetic event ingestion",
  canary_exposures_attributed: "Variant exposure attribution",
  canary_conversions_attributed: "Conversion event attribution & join",
  canary_warehouse_observation: "Warehouse event observation",
  canary_variant_keys_configured: "Multivariate variation keys configured",
  canary_event_name_alignment: "Warehouse & metric event-name alignment",
  canary_variant_join: "Per-variant SQL join verification",
  peek_metric_compatibility: "Peek Guard metric-type compatibility",
  peek_session_staleness: "Verification record staleness",
  live_synthetic_canary_record: "Latest synthetic Canary run",
  peek_sample_ratio_balance: "Traffic allocation (Sample Ratio Mismatch)",
  peek_planned_sample_horizon: "Planned sample horizon",
  peek_multiple_looks_discipline: "Multiple-look statistical discipline",
};

export function humanizeCheckName(rawName: string): string {
  if (CHECK_TITLES[rawName]) {
    return CHECK_TITLES[rawName];
  }
  return rawName
    .replace(/_/g, " ")
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

interface CheckRowProps {
  check: CheckResult;
  extraEvidence?: string[];
}

export function CheckRow({ check, extraEvidence }: CheckRowProps) {
  const detailEntries = Object.entries(check.details ?? {});
  return (
    <div className="check-row">
      <div className="check-row-main">
        <div className="check-row-header">
          <span className="check-title">{humanizeCheckName(check.name)}</span>
          <span className="check-id">{check.name}</span>
          {!check.required && (
            <span className="evidence-chip">Optional check</span>
          )}
        </div>
        <div className="check-desc">{check.summary}</div>
        {(detailEntries.length > 0 || (extraEvidence && extraEvidence.length > 0)) && (
          <div className="check-evidence">
            {detailEntries.map(([k, v]) => (
              <span key={k} className="evidence-chip">
                {k}: <span className="mono">{v}</span>
              </span>
            ))}
            {extraEvidence?.map((item, idx) => (
              <span key={idx} className="evidence-chip">
                {item}
              </span>
            ))}
          </div>
        )}
      </div>
      <StatusBadge status={check.status} size="sm" />
    </div>
  );
}
