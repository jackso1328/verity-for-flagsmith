import type { VerificationStatus } from "../types";

const DEFAULT_STATUS_LABELS: Record<VerificationStatus, string> = {
  GREEN: "Passed",
  YELLOW: "Warning",
  RED: "Failed",
  UNKNOWN: "Unverified",
};

interface StatusBadgeProps {
  status: VerificationStatus;
  label?: string;
  size?: "sm" | "md";
}

export function StatusBadge({ status, label, size = "md" }: StatusBadgeProps) {
  return (
    <span
      className={`status-badge status-${status} ${size === "sm" ? "status-badge-sm" : ""}`}
    >
      <span className="status-dot" aria-hidden="true" />
      <span>{label ?? DEFAULT_STATUS_LABELS[status]}</span>
    </span>
  );
}
