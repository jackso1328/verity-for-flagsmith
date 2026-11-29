import type { VerificationStatus } from "../types";
import { StatusBadge } from "./StatusBadge";

interface MetricCardProps {
  label: string;
  value: string;
  caption?: string;
  status?: VerificationStatus;
  statusLabel?: string;
  progressPct?: number;
}

export function MetricCard({
  label,
  value,
  caption,
  status,
  statusLabel,
  progressPct,
}: MetricCardProps) {
  return (
    <div className="metric-card">
      <div className="metric-card-top">
        <span className="metric-label">{label}</span>
        {status && <StatusBadge status={status} label={statusLabel} size="sm" />}
      </div>
      <div className="metric-value">{value}</div>
      {typeof progressPct === "number" && (
        <div
          className="progress-track"
          role="progressbar"
          aria-valuenow={Math.round(progressPct)}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-label={label}
        >
          <div
            className={`progress-fill ${status ? `fill-${status}` : ""}`}
            style={{ width: `${Math.max(0, Math.min(100, progressPct))}%` }}
          />
        </div>
      )}
      {caption && <div className="metric-caption">{caption}</div>}
    </div>
  );
}
