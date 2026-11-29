import { useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  Info,
  KeyRound,
  Loader2,
  Lock,
  Server,
  ShieldCheck,
} from "lucide-react";
import { CheckRow } from "../components/CheckRow";
import { FormField } from "../components/FormField";
import { SectionCard } from "../components/SectionCard";
import { ErrorState } from "../components/States";
import { StatusBadge } from "../components/StatusBadge";
import type {
  AuthScheme,
  LiveConnectRequest,
  LiveSelectRequest,
  LiveSessionStateResponse,
} from "../types";

interface LiveConnectWizardPageProps {
  session: LiveSessionStateResponse;
  onConnect: (req: LiveConnectRequest) => Promise<LiveSessionStateResponse>;
  onSelectResources: (
    req: LiveSelectRequest,
  ) => Promise<LiveSessionStateResponse>;
  onFinishWizard: () => void;
  onBackToEntry: () => void;
}

const WIZARD_STEPS = [
  { num: 1, label: "Connection details" },
  { num: 2, label: "Verify connection" },
  { num: 3, label: "Discover resources" },
];

export function LiveConnectWizardPage({
  session,
  onConnect,
  onSelectResources,
  onFinishWizard,
  onBackToEntry,
}: LiveConnectWizardPageProps) {
  const [stage, setStage] = useState<1 | 2 | 3>(session.connected ? 3 : 1);
  const [apiUrl, setApiUrl] = useState(
    session.api_url ?? "http://localhost:8000",
  );
  const [authScheme, setAuthScheme] = useState<AuthScheme>(
    (session.auth_scheme as AuthScheme) ?? "Api-Key",
  );
  const [adminApiKey, setAdminApiKey] = useState("");
  const [environmentKey, setEnvironmentKey] = useState("");
  const [environmentName, setEnvironmentName] = useState("");

  const [manualEnvKey, setManualEnvKey] = useState("");
  const [manualEnvName, setManualEnvName] = useState("");

  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  async function handleConnectSubmit(useServerEnv: boolean) {
    setSubmitting(true);
    setErrorMsg(null);
    try {
      const result = await onConnect(
        useServerEnv
          ? { use_server_env: true }
          : {
              use_server_env: false,
              api_url: apiUrl.trim(),
              admin_api_key: adminApiKey,
              auth_scheme: authScheme,
              environment_key: environmentKey.trim() || undefined,
              environment_name: environmentName.trim() || undefined,
            },
      );
      // Clear secret inputs from React component state immediately after submission.
      setAdminApiKey("");
      setEnvironmentKey("");
      setStage(2);
      // Keep user on Stage 2 so they inspect real backend verification checks.
      void result;
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmitting(false);
    }
  }

  async function handleSelectEnvironment(envId: number) {
    setSubmitting(true);
    setErrorMsg(null);
    try {
      await onSelectResources({ environment_id: envId });
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmitting(false);
    }
  }

  async function handleApplyManualEnv() {
    if (!manualEnvKey.trim()) {
      setErrorMsg("Enter an Environment API key to select it manually.");
      return;
    }
    setSubmitting(true);
    setErrorMsg(null);
    try {
      await onSelectResources({
        manual_environment_key: manualEnvKey.trim(),
        manual_environment_name: manualEnvName.trim() || "Manual Environment",
      });
      setManualEnvKey("");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmitting(false);
    }
  }

  async function handleSelectExperiment(expId: number) {
    setSubmitting(true);
    setErrorMsg(null);
    try {
      await onSelectResources({ experiment_id: expId });
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmitting(false);
    }
  }

  const filteredEnvironments = session.selected_project_id
    ? session.environments.filter(
        (e) => e.project === null || e.project === session.selected_project_id,
      )
    : session.environments;

  return (
    <div className="wizard-shell">
      <header className="entry-topbar">
        <div className="entry-topbar-inner">
          <div className="brand-lockup">
            <div className="brand-icon" aria-hidden="true">
              <ShieldCheck size={18} strokeWidth={2.2} />
            </div>
            <div>
              <div className="brand-name-row">
                <span className="brand-name">Verity</span>
                <span className="mode-pill mode-pill-live">LIVE SETUP</span>
              </div>
              <div className="brand-descriptor">
                Connect self-hosted Flagsmith
              </div>
            </div>
          </div>

          <button type="button" className="btn btn-sm" onClick={onBackToEntry}>
            Exit to mode selection
          </button>
        </div>
      </header>

      <main className="wizard-main">
        <div className="stepper-bar" aria-label="Live connection progress">
          {WIZARD_STEPS.map((s) => {
            const stateClass =
              s.num === stage ? "active" : s.num < stage ? "done" : "";
            return (
              <div key={s.num} className={`stepper-item ${stateClass}`}>
                <span className="stepper-num">
                  {s.num < stage ? <Check size={13} /> : s.num}
                </span>
                <span>{s.label}</span>
              </div>
            );
          })}
        </div>

        {errorMsg && (
          <ErrorState message={errorMsg} onDismiss={() => setErrorMsg(null)} />
        )}

        {/* STAGE 1: Connection Details */}
        {stage === 1 && (
          <SectionCard
            title="Stage 1 — Flagsmith connection details"
            description="Provide the base URL and Management API credential for your self-hosted Flagsmith installation."
          >
            <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
              <div className="context-banner info">
                <Lock size={16} />
                <div>
                  <strong>Credential handling:</strong> Credentials are sent to
                  your Verity backend and held strictly in ephemeral server
                  memory tied to an <span className="mono">HttpOnly</span>{" "}
                  session cookie. They are never stored in{" "}
                  <span className="mono">localStorage</span>,{" "}
                  <span className="mono">sessionStorage</span>, logs, or API
                  responses, and Management API calls are strictly read-only (
                  <span className="mono">GET</span>).
                </div>
              </div>

              {session.server_env_available && (
                <div
                  className="form-group-card"
                  style={{
                    flexDirection: "row",
                    alignItems: "center",
                    justifyContent: "space-between",
                    flexWrap: "wrap",
                  }}
                >
                  <div>
                    <div style={{ fontWeight: 600, fontSize: 13.5 }}>
                      Server environment credentials detected
                    </div>
                    <div className="form-hint">
                      Your Verity server process already has{" "}
                      <span className="mono">VERITY_FLAGSMITH_*</span>{" "}
                      configured. You can verify and connect directly with those
                      credentials.
                    </div>
                  </div>
                  <button
                    type="button"
                    className="btn btn-sm"
                    disabled={submitting}
                    onClick={() => void handleConnectSubmit(true)}
                  >
                    <Server size={14} />
                    <span>Use server .env credentials</span>
                  </button>
                </div>
              )}

              <div className="form-grid-2">
                <FormField
                  id="live-api-url"
                  label="Flagsmith API base URL"
                  hint="Root URL of your self-hosted Flagsmith API (e.g. http://localhost:8000)."
                >
                  <input
                    id="live-api-url"
                    type="url"
                    className="form-input mono"
                    placeholder="http://localhost:8000"
                    value={apiUrl}
                    onChange={(e) => setApiUrl(e.target.value)}
                  />
                </FormField>

                <FormField
                  id="live-auth-scheme"
                  label="Management authentication scheme"
                  hint="Use Api-Key for Organisation Master API Keys or Token for admin user tokens."
                >
                  <select
                    id="live-auth-scheme"
                    className="form-select"
                    value={authScheme}
                    onChange={(e) =>
                      setAuthScheme(e.target.value as AuthScheme)
                    }
                  >
                    <option value="Api-Key">
                      Api-Key (Organisation Master API Key)
                    </option>
                    <option value="Token">Token (Admin Personal Token)</option>
                  </select>
                </FormField>
              </div>

              <FormField
                id="live-admin-key"
                label="Organisation Management API credential"
                hint="Read-only inspection credential used to discover organisations, projects, environments, warehouse connections, and experiments."
              >
                <input
                  id="live-admin-key"
                  type="password"
                  autoComplete="off"
                  className="form-input mono"
                  placeholder="Paste Master API Key or Admin Token"
                  value={adminApiKey}
                  onChange={(e) => setAdminApiKey(e.target.value)}
                />
              </FormField>

              <div className="form-grid-2">
                <FormField
                  id="live-env-key"
                  label="Environment API key (optional if auto-discovered)"
                  hint="Used for environment-scoped experimentation queries (/api/v1/environments/<key>/experiments/) and guarded Canary event ingestion."
                >
                  <input
                    id="live-env-key"
                    type="password"
                    autoComplete="off"
                    className="form-input mono"
                    placeholder="Leave blank to discover environments automatically"
                    value={environmentKey}
                    onChange={(e) => setEnvironmentKey(e.target.value)}
                  />
                </FormField>

                <FormField
                  id="live-env-label"
                  label="Environment label (optional)"
                  hint="Human-readable name when supplying an Environment API key directly (e.g. Development)."
                >
                  <input
                    id="live-env-label"
                    type="text"
                    className="form-input"
                    placeholder="e.g. Development"
                    value={environmentName}
                    onChange={(e) => setEnvironmentName(e.target.value)}
                  />
                </FormField>
              </div>

              <div className="wizard-footer">
                <button
                  type="button"
                  className="btn"
                  onClick={onBackToEntry}
                  disabled={submitting}
                >
                  <ArrowLeft size={15} />
                  <span>Back to workspaces</span>
                </button>

                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={submitting}
                  onClick={() => void handleConnectSubmit(false)}
                >
                  {submitting ? (
                    <Loader2 size={16} className="spin" />
                  ) : (
                    <KeyRound size={16} />
                  )}
                  <span>
                    {submitting
                      ? "Verifying Flagsmith connection..."
                      : "Verify and connect Flagsmith"}
                  </span>
                </button>
              </div>
            </div>
          </SectionCard>
        )}

        {/* STAGE 2: Verify Connection */}
        {stage === 2 && (
          <SectionCard
            title="Stage 2 — Live connection verification"
            description={`Real backend diagnostic probes executed against ${session.api_url ?? apiUrl}.`}
            action={
              <StatusBadge
                status={session.connection_status}
                label={`Connection: ${session.connection_status}`}
              />
            }
          >
            <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
              <div className="check-list">
                {session.connection_checks.map((check) => (
                  <CheckRow key={check.name} check={check} />
                ))}
              </div>

              {!session.connected && (
                <div className="context-banner sandbox">
                  <Info size={16} />
                  <div>
                    <strong>Connection could not be established:</strong> Verity
                    never fakes a connected session when the Flagsmith API is
                    unreachable or rejects authentication. Check your base URL,
                    credential, and authentication scheme, then retry.
                  </div>
                </div>
              )}

              <div className="wizard-footer">
                <button
                  type="button"
                  className="btn"
                  onClick={() => setStage(1)}
                >
                  <ArrowLeft size={15} />
                  <span>Edit connection details</span>
                </button>

                {session.connected && (
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => setStage(3)}
                  >
                    <span>Continue to resource discovery</span>
                    <ArrowRight size={15} />
                  </button>
                )}
              </div>
            </div>
          </SectionCard>
        )}

        {/* STAGE 3: Discover Available Resources */}
        {stage === 3 && (
          <SectionCard
            title="Stage 3 — Discovered Flagsmith resources"
            description="Select the Flagsmith project, environment, and experiment you want to inspect in your Live Workspace."
            action={
              <StatusBadge
                status={session.connected ? "GREEN" : "UNKNOWN"}
                label={session.connected ? "Authenticated" : "Unverified"}
              />
            }
          >
            <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
              <div className="kv-grid">
                <div className="kv-item">
                  <span className="kv-label">Organisations discovered</span>
                  <span className="kv-value">
                    {session.organisations.length > 0
                      ? session.organisations.map((o) => o.name).join(", ")
                      : "None listed"}
                  </span>
                  <span className="kv-sub">
                    {session.organisations.length} accessible
                  </span>
                </div>
                <div className="kv-item">
                  <span className="kv-label">Projects discovered</span>
                  <span className="kv-value">
                    {session.projects.length > 0
                      ? session.projects.map((p) => p.name).join(", ")
                      : "None listed"}
                  </span>
                  <span className="kv-sub">
                    {session.projects.length} accessible
                  </span>
                </div>
                <div className="kv-item">
                  <span className="kv-label">Selected environment</span>
                  <span className="kv-value">
                    {session.selected_environment_name ?? "None selected"}
                  </span>
                  <span className="kv-sub">
                    {session.warehouses.length > 0
                      ? `Warehouse: ${session.warehouses[0].warehouse_type} (${session.warehouses[0].status})`
                      : "Select an environment below"}
                  </span>
                </div>
              </div>

              {session.limitations.length > 0 && (
                <div className="context-banner info">
                  <Info size={16} />
                  <div>
                    <strong>Discovery notes:</strong>{" "}
                    {session.limitations.join(" ")}
                  </div>
                </div>
              )}

              {/* Project Filter if multiple projects */}
              {session.projects.length > 1 && (
                <FormField
                  id="wiz-proj-select"
                  label="Filter by Flagsmith project"
                >
                  <select
                    id="wiz-proj-select"
                    className="form-select"
                    value={session.selected_project_id ?? ""}
                    onChange={(e) => {
                      const val = e.target.value
                        ? Number(e.target.value)
                        : null;
                      void onSelectResources({ project_id: val });
                    }}
                  >
                    <option value="">All discovered projects</option>
                    {session.projects.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name} (#{p.id})
                      </option>
                    ))}
                  </select>
                </FormField>
              )}

              {/* Environment Selection */}
              <div>
                <div className="form-label" style={{ marginBottom: 8 }}>
                  Accessible Flagsmith environments
                </div>
                {filteredEnvironments.length > 0 ? (
                  <div className="selectable-grid">
                    {filteredEnvironments.map((env) => {
                      const isSelected =
                        session.selected_environment_id === env.id;
                      return (
                        <button
                          key={env.id}
                          type="button"
                          className={`selectable-card ${isSelected ? "selected" : ""}`}
                          disabled={submitting}
                          onClick={() => void handleSelectEnvironment(env.id)}
                        >
                          <div className="selectable-card-title">
                            <span>{env.name}</span>
                            <StatusBadge
                              status={
                                env.looks_like_production ? "YELLOW" : "GREEN"
                              }
                              label={
                                env.looks_like_production
                                  ? "Production"
                                  : "Non-prod"
                              }
                              size="sm"
                            />
                          </div>
                          <div className="selectable-card-desc">
                            Environment key <span className="mono">{env.key_hint}</span>{" "}
                            (redacted)
                          </div>
                        </button>
                      );
                    })}
                  </div>
                ) : (
                  <div className="context-banner info">
                    <Info size={16} />
                    <div>
                      No environments were returned automatically by{" "}
                      <span className="mono">/api/v1/environments/</span>. Enter
                      your Flagsmith Environment API key manually below.
                    </div>
                  </div>
                )}
              </div>

              {/* Manual Environment API key fallback */}
              <div className="form-group-card">
                <div className="form-group-title">
                  <span>Manual Environment API key fallback</span>
                  {session.has_selected_environment_key &&
                    session.selected_environment_id === null && (
                      <StatusBadge
                        status="GREEN"
                        label="Manual key active"
                        size="sm"
                      />
                    )}
                </div>
                <div className="form-grid-2">
                  <FormField
                    id="wiz-manual-env-key"
                    label="Environment API key"
                    hint="Use if your token is scoped to a single environment."
                  >
                    <input
                      id="wiz-manual-env-key"
                      type="password"
                      autoComplete="off"
                      className="form-input mono"
                      placeholder="Paste Flagsmith Environment API key"
                      value={manualEnvKey}
                      onChange={(e) => setManualEnvKey(e.target.value)}
                    />
                  </FormField>
                  <FormField
                    id="wiz-manual-env-name"
                    label="Environment name"
                    hint="e.g. Development or Staging (used for safety checks)."
                  >
                    <input
                      id="wiz-manual-env-name"
                      type="text"
                      className="form-input"
                      placeholder="Development"
                      value={manualEnvName}
                      onChange={(e) => setManualEnvName(e.target.value)}
                    />
                  </FormField>
                </div>
                <div>
                  <button
                    type="button"
                    className="btn btn-sm"
                    disabled={submitting}
                    onClick={() => void handleApplyManualEnv()}
                  >
                    Apply manual environment key
                  </button>
                </div>
              </div>

              {/* Discovered Experiments in Selected Environment */}
              {session.has_selected_environment_key && (
                <div>
                  <div className="form-label" style={{ marginBottom: 8 }}>
                    Experiments discovered in{" "}
                    {session.selected_environment_name ?? "selected environment"}{" "}
                    ({session.experiments.length})
                  </div>
                  {session.experiments.length === 0 ? (
                    <div className="context-banner info">
                      <Info size={16} />
                      <div>
                        Zero experiments exist in this environment yet. You can
                        still open the Live Workspace to inspect warehouse
                        status, run a guarded Canary check, or configure CI.
                      </div>
                    </div>
                  ) : (
                    <div className="selectable-grid">
                      {session.experiments.map((exp) => {
                        const isSelected =
                          session.selected_experiment_id === exp.id;
                        return (
                          <button
                            key={exp.id}
                            type="button"
                            className={`selectable-card ${isSelected ? "selected" : ""}`}
                            disabled={submitting}
                            onClick={() => void handleSelectExperiment(exp.id)}
                          >
                            <div className="selectable-card-title">
                              <span className="mono">{exp.name}</span>
                              <StatusBadge
                                status={
                                  exp.status === "running" ||
                                  exp.status === "concluded"
                                    ? "GREEN"
                                    : "UNKNOWN"
                                }
                                label={exp.status}
                                size="sm"
                              />
                            </div>
                            <div className="selectable-card-desc">
                              {exp.hypothesis || "No hypothesis recorded"}
                            </div>
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
              )}

              <div className="wizard-footer">
                <button
                  type="button"
                  className="btn"
                  onClick={() => setStage(2)}
                >
                  <ArrowLeft size={15} />
                  <span>Back to verification</span>
                </button>

                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={submitting}
                  onClick={onFinishWizard}
                >
                  <span>Open Live Workspace</span>
                  <ArrowRight size={15} />
                </button>
              </div>
            </div>
          </SectionCard>
        )}
      </main>
    </div>
  );
}
