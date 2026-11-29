import { AlertCircle, Inbox, Loader2, X } from "lucide-react";
import type { ReactNode } from "react";

export function LoadingState({ message = "Loading data..." }: { message?: string }) {
  return (
    <div className="state-box" role="status" aria-live="polite">
      <Loader2 size={22} className="spin" style={{ color: "var(--accent)" }} />
      <div style={{ fontWeight: 500, color: "var(--text-primary)" }}>{message}</div>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="state-box">
      <Inbox size={22} style={{ color: "var(--text-muted)" }} />
      <div style={{ fontWeight: 600, color: "var(--text-primary)" }}>{title}</div>
      <div style={{ fontSize: 13, color: "var(--text-secondary)", maxWidth: 460 }}>
        {description}
      </div>
      {action && <div style={{ marginTop: 6 }}>{action}</div>}
    </div>
  );
}

export function ErrorState({
  message,
  onDismiss,
}: {
  message: string;
  onDismiss?: () => void;
}) {
  return (
    <div className="error-alert" role="alert">
      <div style={{ display: "flex", alignItems: "flex-start", gap: 10 }}>
        <AlertCircle size={18} style={{ flexShrink: 0, marginTop: 1 }} />
        <div>
          <strong style={{ display: "block", marginBottom: 2 }}>Request failed</strong>
          <span>{message}</span>
        </div>
      </div>
      {onDismiss && (
        <button
          type="button"
          className="btn btn-sm"
          onClick={onDismiss}
          aria-label="Dismiss error"
        >
          <X size={14} />
        </button>
      )}
    </div>
  );
}
