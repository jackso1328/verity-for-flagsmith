import {
  ArrowRight,
  CheckCircle2,
  Compass,
  Database,
  FlaskConical,
  GitPullRequest,
  Lock,
  PlayCircle,
  Server,
  ShieldCheck,
  Sparkles,
} from "lucide-react";

interface WorkspaceEntryPageProps {
  onSelectDemo: () => void;
  onSelectLive: () => void;
  hasActiveLiveSession: boolean;
  liveApiUrl: string | null;
}

export function WorkspaceEntryPage({
  onSelectDemo,
  onSelectLive,
  hasActiveLiveSession,
  liveApiUrl,
}: WorkspaceEntryPageProps) {
  return (
    <div className="entry-shell">
      <header className="entry-topbar">
        <div className="entry-topbar-inner">
          <div className="brand-lockup">
            <div className="brand-icon" aria-hidden="true">
              <ShieldCheck size={18} strokeWidth={2.2} />
            </div>
            <div>
              <div className="brand-name">Verity</div>
              <div className="brand-descriptor">
                Experimentation integrity for Flagsmith
              </div>
            </div>
          </div>

          <span style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
            Select a workspace mode
          </span>
        </div>
      </header>

      <main className="entry-main">
        <div className="entry-hero">
          <span className="entry-hero-eyebrow">Choose workspace</span>
          <h1 className="entry-hero-title">
            Verify whether experiment measurements are safe to act on
          </h1>
          <p className="entry-hero-subtitle">
            Flagsmith runs feature experiments and collects telemetry. Verity checks
            whether event instrumentation is intact and whether statistical results are
            ready for a rollout decision.
          </p>
        </div>

        <div className="entry-grid">
          {/* Choice 1: Demo Mode */}
          <section
            className="entry-card entry-card-demo"
            aria-labelledby="entry-demo-heading"
          >
            <div className="entry-card-top">
              <div className="entry-card-badge-row">
                <div className="entry-card-icon demo" aria-hidden="true">
                  <Compass size={20} />
                </div>
                <span className="mode-pill mode-pill-demo">Demo Mode</span>
              </div>

              <div>
                <h2 id="entry-demo-heading" className="entry-card-title">
                  Explore Verity
                </h2>
                <p className="entry-card-desc" style={{ marginTop: 6 }}>
                  Understand how Verity protects experimentation integrity using a
                  guided, simulated Flagsmith environment.
                </p>
              </div>

              <ul className="entry-feature-list">
                <li className="entry-feature-item">
                  <Sparkles size={15} />
                  <span>No credentials required</span>
                </li>
                <li className="entry-feature-item">
                  <Database size={15} />
                  <span>Preconfigured sample project (Checkout Platform)</span>
                </li>
                <li className="entry-feature-item">
                  <FlaskConical size={15} />
                  <span>Sample environment and experiment</span>
                </li>
                <li className="entry-feature-item">
                  <PlayCircle size={15} />
                  <span>Synthetic data</span>
                </li>
                <li className="entry-feature-item">
                  <CheckCircle2 size={15} />
                  <span>Interactive demonstrations</span>
                </li>
              </ul>
            </div>

            <button
              type="button"
              className="btn btn-primary"
              style={{ width: "100%", justifyContent: "space-between", padding: "11px 18px" }}
              onClick={onSelectDemo}
            >
              <span>Explore demo workspace</span>
              <ArrowRight size={16} />
            </button>
          </section>

          {/* Choice 2: Live Mode */}
          <section
            className="entry-card entry-card-live"
            aria-labelledby="entry-live-heading"
          >
            <div className="entry-card-top">
              <div className="entry-card-badge-row">
                <div className="entry-card-icon live" aria-hidden="true">
                  <Server size={20} />
                </div>
                <span className="mode-pill mode-pill-live">
                  {hasActiveLiveSession ? "Live · Connected" : "Live Mode"}
                </span>
              </div>

              <div>
                <h2 id="entry-live-heading" className="entry-card-title">
                  Connect your Flagsmith
                </h2>
                <p className="entry-card-desc" style={{ marginTop: 6 }}>
                  Connect your self-hosted Flagsmith instance and inspect your actual
                  experimentation environment.
                </p>
              </div>

              <ul className="entry-feature-list">
                <li className="entry-feature-item">
                  <Lock size={15} />
                  <span>Secure connection (credentials held in server memory only)</span>
                </li>
                <li className="entry-feature-item">
                  <Database size={15} />
                  <span>Project and environment discovery</span>
                </li>
                <li className="entry-feature-item">
                  <FlaskConical size={15} />
                  <span>Experiment discovery</span>
                </li>
                <li className="entry-feature-item">
                  <CheckCircle2 size={15} />
                  <span>Live verification (read-only Management API)</span>
                </li>
                <li className="entry-feature-item">
                  <GitPullRequest size={15} />
                  <span>CI integration</span>
                </li>
              </ul>
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              <button
                type="button"
                className="btn"
                style={{
                  width: "100%",
                  justifyContent: "space-between",
                  padding: "11px 18px",
                  borderColor: "var(--border-strong)",
                  fontWeight: 600,
                }}
                onClick={onSelectLive}
              >
                <span>
                  {hasActiveLiveSession && liveApiUrl
                    ? `Open connected Flagsmith (${liveApiUrl})`
                    : "Connect Flagsmith"}
                </span>
                <ArrowRight size={16} />
              </button>
            </div>
          </section>
        </div>
      </main>
    </div>
  );
}
