import { useState } from "react";
import { KeyRound, LogOut, Settings } from "lucide-react";
import { CheckRow } from "../components/CheckRow";
import { FormField } from "../components/FormField";
import { PageHeader } from "../components/PageHeader";
import { SectionCard } from "../components/SectionCard";
import { StatusBadge } from "../components/StatusBadge";
import type { LiveSelectRequest, LiveSessionStateResponse } from "../types";

interface LiveSettingsPageProps {
  session: LiveSessionStateResponse;
  onSelectResources: (
    req: LiveSelectRequest,
  ) => Promise<LiveSessionStateResponse>;
  onOpenWizard: () => void;
  onDisconnect: () => void;
}

export function LiveSettingsPage({
  session,
  onSelectResources,
  onOpenWizard,
  onDisconnect,
}: LiveSettingsPageProps) {
  const [manualKey, setManualKey] = useState("");
  const [manualName, setManualName] = useState("");
  const [busy, setBusy] = useState(false);

  async function handleSelectEnv(envId: number) {
    setBusy(true);
    try {
      await onSelectResources({ environment_id: envId });
    } finally {
      setBusy(false);
    }
  }

  async function handleManualSubmit() {
    if (!manualKey.trim()) return;
    setBusy(true);
    try {
      await onSelectResources({
        manual_environment_key: manualKey.trim(),
        manual_environment_name: manualName.trim() || "Manual Environment",
      });
      setManualKey("");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader
        eyebrow={
          <>
            <Settings size={14} />
            <span>Live Flagsmith · Connection Settings</span>
          </>
        }
        title="Connection Settings"
        subtitle="Manage your active server-memory Flagsmith session, switch target environments, or disconnect."
        actions={
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <button type="button" className="btn" onClick={onOpenWizard}>
              <KeyRound size={15} />
              <span>Reconfigure credentials</span>
            </button>
            <button type="button" className="btn" onClick={onDisconnect}>
              <LogOut size={15} />
              <span>Disconnect session</span>
            </button>
          </div>
        }
      />

      <SectionCard
        title="Active session & credential security"
        description="Credentials live exclusively in your Verity backend process memory (2-hour TTL) and are wiped immediately on Disconnect or server restart."
        action={
          <StatusBadge
            status={session.connection_status}
            label={`Connection: ${session.connection_status}`}
          />
        }
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          <div className="kv-grid">
            <div className="kv-item">
              <span className="kv-label">Flagsmith API base URL</span>
              <span className="kv-value mono">
                {session.api_url ?? "Disconnected"}
              </span>
              <span className="kv-sub">
                Auth scheme: {session.auth_scheme ?? "—"}
              </span>
            </div>
            <div className="kv-item">
              <span className="kv-label">Active environment</span>
              <span className="kv-value">
                {session.selected_environment_name ?? "None selected"}
              </span>
              <span className="kv-sub">
                {session.selected_environment_is_production
                  ? "Production environment"
                  : "Non-production environment"}
              </span>
            </div>
            <div className="kv-item">
              <span className="kv-label">Browser storage</span>
              <span className="kv-value">Zero secrets stored</span>
              <span className="kv-sub">
                Opaque HttpOnly cookie only
              </span>
            </div>
          </div>

          <div className="check-list">
            {session.connection_checks.map((check) => (
              <CheckRow key={check.name} check={check} />
            ))}
          </div>
        </div>
      </SectionCard>

      <SectionCard
        title="Switch target environment"
        description="Select another discovered Flagsmith environment or supply an Environment API key manually."
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          {session.environments.length > 0 && (
            <div className="selectable-grid">
              {session.environments.map((env) => {
                const isSelected = session.selected_environment_id === env.id;
                return (
                  <button
                    key={env.id}
                    type="button"
                    className={`selectable-card ${isSelected ? "selected" : ""}`}
                    disabled={busy}
                    onClick={() => void handleSelectEnv(env.id)}
                  >
                    <div className="selectable-card-title">
                      <span>{env.name}</span>
                      <StatusBadge
                        status={env.looks_like_production ? "YELLOW" : "GREEN"}
                        label={
                          env.looks_like_production ? "Production" : "Non-prod"
                        }
                        size="sm"
                      />
                    </div>
                    <div className="selectable-card-desc">
                      Key <span className="mono">{env.key_hint}</span>
                    </div>
                  </button>
                );
              })}
            </div>
          )}

          <div className="form-group-card">
            <div className="form-group-title">
              <span>Manual Environment API key</span>
            </div>
            <div className="form-grid-2">
              <FormField id="set-manual-key" label="Environment API key">
                <input
                  id="set-manual-key"
                  type="password"
                  autoComplete="off"
                  className="form-input mono"
                  placeholder="Paste Environment API key"
                  value={manualKey}
                  onChange={(e) => setManualKey(e.target.value)}
                />
              </FormField>
              <FormField id="set-manual-name" label="Environment label">
                <input
                  id="set-manual-name"
                  type="text"
                  className="form-input"
                  placeholder="Development"
                  value={manualName}
                  onChange={(e) => setManualName(e.target.value)}
                />
              </FormField>
            </div>
            <div>
              <button
                type="button"
                className="btn btn-sm"
                disabled={busy || !manualKey.trim()}
                onClick={() => void handleManualSubmit()}
              >
                Apply manual environment key
              </button>
            </div>
          </div>
        </div>
      </SectionCard>
    </>
  );
}
