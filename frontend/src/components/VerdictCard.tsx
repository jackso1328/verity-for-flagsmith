import { ArrowRight } from "lucide-react";
import type { ExecutionMode, VerificationStatus } from "../types";
import { StatusBadge } from "./StatusBadge";

const VERDICT_LABELS: Record<VerificationStatus, string> = {
  GREEN: "GREEN · Cleared",
  YELLOW: "YELLOW · Decision risk",
  RED: "RED · Action blocked",
  UNKNOWN: "UNKNOWN · Unverified",
};

interface VerdictCardProps {
  status: VerificationStatus;
  headline: string;
  explanation: string;
  recommendation: string;
  mode?: ExecutionMode;
}

export function VerdictCard({
  status,
  headline,
  explanation,
  recommendation,
  mode,
}: VerdictCardProps) {
  return (
    <section className={`verdict-card verdict-${status}`} aria-label="Overall verdict">
      <div className="verdict-top">
        <StatusBadge status={status} label={VERDICT_LABELS[status]} />
        {mode && (
          <span
            className={`env-indicator ${mode === "live_flagsmith" ? "env-live" : "env-sandbox"}`}
          >
            {mode === "live_flagsmith"
              ? "Verified against live Flagsmith"
              : "Sandbox simulation · Not live Flagsmith evidence"}
          </span>
        )}
      </div>

      <div>
        <h2 className="verdict-headline">{headline}</h2>
        <p className="verdict-explanation">{explanation}</p>
      </div>

      <div className="verdict-action-box">
        <ArrowRight size={18} style={{ color: "var(--accent)", marginTop: 2, flexShrink: 0 }} />
        <div>
          <div className="verdict-action-label">Recommended next action</div>
          <div className="verdict-action-text">{recommendation}</div>
        </div>
      </div>
    </section>
  );
}
