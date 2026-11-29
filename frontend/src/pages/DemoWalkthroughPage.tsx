import { useState } from "react";
import {
  Activity,
  ArrowLeft,
  ArrowRight,
  Check,
  GitPullRequest,
  Info,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { SectionCard } from "../components/SectionCard";
import { StatusBadge } from "../components/StatusBadge";

interface DemoWalkthroughPageProps {
  onComplete: () => void;
  onBackToEntry: () => void;
}

const STEPS = [
  { num: 1, label: "Sample workspace" },
  { num: 2, label: "Experiment discovery" },
  { num: 3, label: "Verity capabilities" },
  { num: 4, label: "Demo readiness" },
];

export function DemoWalkthroughPage({
  onComplete,
  onBackToEntry,
}: DemoWalkthroughPageProps) {
  const [step, setStep] = useState(1);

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
                <span className="mode-pill mode-pill-demo">DEMO</span>
              </div>
              <div className="brand-descriptor">Guided workspace walkthrough</div>
            </div>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <button
              type="button"
              className="btn btn-sm"
              onClick={onComplete}
            >
              Skip walkthrough
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={onBackToEntry}
            >
              Exit to mode selection
            </button>
          </div>
        </div>
      </header>

      <main className="wizard-main">
        <div className="stepper-bar" aria-label="Onboarding progress">
          {STEPS.map((s) => {
            const stateClass =
              s.num === step ? "active" : s.num < step ? "done" : "";
            return (
              <div key={s.num} className={`stepper-item ${stateClass}`}>
                <span className="stepper-num">
                  {s.num < step ? <Check size={13} /> : s.num}
                </span>
                <span>{s.label}</span>
              </div>
            );
          })}
        </div>

        {step === 1 && (
          <SectionCard
            title="Stage 1 — Simulated Flagsmith workspace"
            description="Demo Mode loads a self-contained sample workspace in your browser and local Verity API. No Flagsmith server, Docker container, or API credentials are required."
            action={<span className="mode-pill mode-pill-demo">Simulated</span>}
          >
            <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
              <div className="kv-grid">
                <div className="kv-item">
                  <span className="kv-label">Sample project</span>
                  <span className="kv-value">Checkout Platform</span>
                  <span className="kv-sub">Simulated e-commerce storefront</span>
                </div>
                <div className="kv-item">
                  <span className="kv-label">Sample environment</span>
                  <span className="kv-value">Development</span>
                  <span className="kv-sub">Non-production sandbox target</span>
                </div>
                <div className="kv-item">
                  <span className="kv-label">Workspace status</span>
                  <span className="kv-value">Simulated</span>
                  <span className="kv-sub">Zero external network calls</span>
                </div>
              </div>

              <div className="context-banner sandbox">
                <Info size={16} />
                <div>
                  <strong>Simulated environment notice:</strong> Everything in this
                  workspace uses deterministic synthetic data modeled on Flagsmith&apos;s
                  experimentation schema. To inspect a real Flagsmith installation, switch
                  to <strong>Live Mode</strong> at any time.
                </div>
              </div>

              <div className="wizard-footer">
                <button
                  type="button"
                  className="btn"
                  onClick={onBackToEntry}
                >
                  <ArrowLeft size={15} />
                  <span>Back to workspaces</span>
                </button>
                <div style={{ display: "flex", gap: 10 }}>
                  <button
                    type="button"
                    className="btn"
                    onClick={onComplete}
                  >
                    Skip to Demo Dashboard
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => setStep(2)}
                  >
                    <span>Next: Experiment discovery</span>
                    <ArrowRight size={15} />
                  </button>
                </div>
              </div>
            </div>
          </SectionCard>
        )}

        {step === 2 && (
          <SectionCard
            title="Stage 2 — Example experiment discovery"
            description="Inside the simulated Development environment, Verity inspects an active multivariate checkout experiment and its sample event stream."
            action={<span className="mode-pill mode-pill-demo">Sample Data</span>}
          >
            <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
              <div className="kv-grid">
                <div className="kv-item">
                  <span className="kv-label">Experiment</span>
                  <span className="kv-value mono">checkout_redesign</span>
                  <span className="kv-sub">Sample A/B checkout test</span>
                </div>
                <div className="kv-item">
                  <span className="kv-label">Variants</span>
                  <span className="kv-value">
                    <span className="mono">control</span> vs{" "}
                    <span className="mono">redesign</span>
                  </span>
                  <span className="kv-sub">50% / 50% traffic allocation</span>
                </div>
                <div className="kv-item">
                  <span className="kv-label">Sample telemetry</span>
                  <span className="kv-value">
                    Exposures + <span className="mono">purchase</span>
                  </span>
                  <span className="kv-sub">Synthetic exposure &amp; conversion events</span>
                </div>
              </div>

              <div className="data-table-wrap">
                <table className="data-table tabular">
                  <thead>
                    <tr>
                      <th>Sample stream</th>
                      <th>Event / Variant</th>
                      <th>Role in Flagsmith experimentation</th>
                      <th>Data origin</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td>Feature evaluation</td>
                      <td className="mono">$exposure (control, redesign)</td>
                      <td>Assigns each user identity to a variant arm</td>
                      <td>
                        <span className="mode-pill mode-pill-demo">Sample data</span>
                      </td>
                    </tr>
                    <tr>
                      <td>Conversion tracking</td>
                      <td className="mono">purchase</td>
                      <td>Joined to prior exposure on matching user identity</td>
                      <td>
                        <span className="mode-pill mode-pill-demo">Sample data</span>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>

              <div className="wizard-footer">
                <button
                  type="button"
                  className="btn"
                  onClick={() => setStep(1)}
                >
                  <ArrowLeft size={15} />
                  <span>Back</span>
                </button>
                <div style={{ display: "flex", gap: 10 }}>
                  <button
                    type="button"
                    className="btn"
                    onClick={onComplete}
                  >
                    Skip
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => setStep(3)}
                  >
                    <span>Next: Verity capabilities</span>
                    <ArrowRight size={15} />
                  </button>
                </div>
              </div>
            </div>
          </SectionCard>
        )}

        {step === 3 && (
          <SectionCard
            title="Stage 3 — How Verity protects experimentation integrity"
            description="Verity adds three complementary verification layers around your Flagsmith experiments without modifying feature flags."
          >
            <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
              <div className="metrics-grid-3">
                <div className="metric-card">
                  <div className="metric-card-top">
                    <span className="metric-label">1. Pipeline integrity</span>
                    <Activity size={16} color="var(--accent)" />
                  </div>
                  <div style={{ fontSize: 15, fontWeight: 600 }}>
                    Ground-Truth Canary
                  </div>
                  <div className="metric-caption">
                    Detects broken experiment event pipelines—such as event-name
                    casing mismatches, missing variation keys, or anonymous conversion
                    IDs—using controlled synthetic traffic.
                  </div>
                </div>

                <div className="metric-card">
                  <div className="metric-card-top">
                    <span className="metric-label">2. Statistical discipline</span>
                    <ShieldAlert size={16} color="var(--accent)" />
                  </div>
                  <div style={{ fontSize: 15, fontWeight: 600 }}>Peek Guard</div>
                  <div className="metric-caption">
                    Demonstrates false-positive inflation from repeated peeking via
                    Monte Carlo A/A simulations and checks Sample Ratio Mismatch and
                    planned sample horizon.
                  </div>
                </div>

                <div className="metric-card">
                  <div className="metric-card-top">
                    <span className="metric-label">3. Automated release gate</span>
                    <GitPullRequest size={16} color="var(--accent)" />
                  </div>
                  <div style={{ fontSize: 15, fontWeight: 600 }}>Flagsmith CI</div>
                  <div className="metric-caption">
                    Enforces experiment readiness in pull requests using deterministic
                    exit codes (<span className="mono">0</span> GREEN,{" "}
                    <span className="mono">1</span> YELLOW,{" "}
                    <span className="mono">2</span> RED,{" "}
                    <span className="mono">3</span> UNKNOWN).
                  </div>
                </div>
              </div>

              <div className="wizard-footer">
                <button
                  type="button"
                  className="btn"
                  onClick={() => setStep(2)}
                >
                  <ArrowLeft size={15} />
                  <span>Back</span>
                </button>
                <div style={{ display: "flex", gap: 10 }}>
                  <button
                    type="button"
                    className="btn"
                    onClick={onComplete}
                  >
                    Skip
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => setStep(4)}
                  >
                    <span>Next: Demo readiness</span>
                    <ArrowRight size={15} />
                  </button>
                </div>
              </div>
            </div>
          </SectionCard>
        )}

        {step === 4 && (
          <SectionCard
            title="Stage 4 — Demo readiness report"
            description="Your simulated workspace is ready to explore. All interactive demonstrations run locally with zero external dependencies."
            action={<StatusBadge status="GREEN" label="Demo Ready" />}
          >
            <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
              <div className="check-list">
                {[
                  {
                    title: "Sample workspace loaded",
                    detail: "Project 'Checkout Platform' / Environment 'Development' (Simulated)",
                  },
                  {
                    title: "Example experiment selected",
                    detail: "checkout_redesign (control vs redesign, 'purchase' metric)",
                  },
                  {
                    title: "Canary demonstration available",
                    detail: "5 deterministic pipeline fault scenarios ready for interactive testing",
                  },
                  {
                    title: "Peek Guard demonstration available",
                    detail: "Monte Carlo A/A simulator and experiment snapshot analyzer ready",
                  },
                  {
                    title: "CI integration example available",
                    detail: "CLI release gate commands and GitHub Actions workflow template ready",
                  },
                ].map((item) => (
                  <div key={item.title} className="check-row">
                    <div className="check-row-main">
                      <span className="check-title">{item.title}</span>
                      <span className="check-desc">{item.detail}</span>
                    </div>
                    <StatusBadge status="GREEN" label="Ready" size="sm" />
                  </div>
                ))}
              </div>

              <div className="wizard-footer">
                <button
                  type="button"
                  className="btn"
                  onClick={() => setStep(3)}
                >
                  <ArrowLeft size={15} />
                  <span>Back</span>
                </button>
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={onComplete}
                >
                  <span>Open Demo Dashboard</span>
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
