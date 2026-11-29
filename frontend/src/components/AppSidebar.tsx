import {
  Activity,
  ArrowLeftRight,
  Compass,
  FlaskConical,
  GitPullRequest,
  LayoutDashboard,
  Settings,
  ShieldAlert,
  ShieldCheck,
  X,
} from "lucide-react";
import type { DemoNavPage, LiveNavPage, VerificationStatus } from "../types";
import { StatusBadge } from "./StatusBadge";

export type NavItemDef<T extends string> = {
  id: T;
  label: string;
  icon: typeof LayoutDashboard;
};

export const DEMO_NAV_ITEMS: Array<NavItemDef<DemoNavPage>> = [
  { id: "demo_overview", label: "Demo Overview", icon: LayoutDashboard },
  { id: "demo_canary", label: "Ground-Truth Canary", icon: Activity },
  { id: "demo_peek", label: "Peek Guard", icon: ShieldAlert },
  { id: "demo_ci", label: "CI Guide", icon: GitPullRequest },
];

export const LIVE_NAV_ITEMS: Array<NavItemDef<LiveNavPage>> = [
  { id: "live_overview", label: "Live Overview", icon: LayoutDashboard },
  { id: "live_experiments", label: "Experiments", icon: FlaskConical },
  { id: "live_canary", label: "Ground-Truth Canary", icon: Activity },
  { id: "live_peek", label: "Peek Guard", icon: ShieldAlert },
  { id: "live_ci", label: "Flagsmith CI", icon: GitPullRequest },
  { id: "live_settings", label: "Connection Settings", icon: Settings },
];

interface AppSidebarProps {
  workspaceKind: "demo" | "live";
  activePage: DemoNavPage | LiveNavPage;
  onNavigateDemo?: (page: DemoNavPage) => void;
  onNavigateLive?: (page: LiveNavPage) => void;
  onSwitchWorkspace: () => void;
  onReplayWalkthrough?: () => void;
  liveApiUrl?: string | null;
  liveEnvName?: string | null;
  liveConnectionStatus?: VerificationStatus;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

export function AppSidebar({
  workspaceKind,
  activePage,
  onNavigateDemo,
  onNavigateLive,
  onSwitchWorkspace,
  onReplayWalkthrough,
  liveApiUrl,
  liveEnvName,
  liveConnectionStatus = "UNKNOWN",
  mobileOpen,
  onCloseMobile,
}: AppSidebarProps) {
  const isDemo = workspaceKind === "demo";

  return (
    <>
      <div
        className={`sidebar-backdrop ${mobileOpen ? "open" : ""}`}
        onClick={onCloseMobile}
        aria-hidden="true"
      />
      <aside
        className={`sidebar ${mobileOpen ? "open" : ""}`}
        aria-label="Primary sidebar"
      >
        <div className="sidebar-brand">
          <div className="brand-lockup">
            <div className="brand-icon" aria-hidden="true">
              <ShieldCheck size={18} strokeWidth={2.2} />
            </div>
            <div>
              <div className="brand-name-row">
                <span className="brand-name">Verity</span>
                <span
                  className={`mode-pill ${isDemo ? "mode-pill-demo" : "mode-pill-live"}`}
                >
                  {isDemo ? "DEMO" : "LIVE"}
                </span>
              </div>
              <div className="brand-descriptor">
                {isDemo ? "Simulated workspace" : "Self-hosted Flagsmith"}
              </div>
            </div>
          </div>
          <button
            type="button"
            className="sidebar-close-btn"
            onClick={onCloseMobile}
            aria-label="Close navigation menu"
          >
            <X size={18} />
          </button>
        </div>

        <nav className="sidebar-nav" aria-label="Workspace navigation">
          <div className="sidebar-nav-label">
            {isDemo ? "Demo Workspace" : "Live Workspace"}
          </div>

          {isDemo
            ? DEMO_NAV_ITEMS.map(({ id, label, icon: Icon }) => {
                const isActive = activePage === id;
                return (
                  <button
                    key={id}
                    type="button"
                    className={`nav-item ${isActive ? "active" : ""}`}
                    onClick={() => {
                      onNavigateDemo?.(id);
                      onCloseMobile();
                    }}
                    aria-current={isActive ? "page" : undefined}
                  >
                    <Icon size={17} strokeWidth={2} />
                    <span>{label}</span>
                  </button>
                );
              })
            : LIVE_NAV_ITEMS.map(({ id, label, icon: Icon }) => {
                const isActive = activePage === id;
                return (
                  <button
                    key={id}
                    type="button"
                    className={`nav-item ${isActive ? "active" : ""}`}
                    onClick={() => {
                      onNavigateLive?.(id);
                      onCloseMobile();
                    }}
                    aria-current={isActive ? "page" : undefined}
                  >
                    <Icon size={17} strokeWidth={2} />
                    <span>{label}</span>
                  </button>
                );
              })}

          {isDemo && onReplayWalkthrough && (
            <div style={{ marginTop: 14, paddingTop: 12, borderTop: "1px solid var(--border)" }}>
              <div className="sidebar-nav-label">Onboarding</div>
              <button
                type="button"
                className="nav-item"
                onClick={() => {
                  onReplayWalkthrough();
                  onCloseMobile();
                }}
              >
                <Compass size={17} strokeWidth={2} />
                <span>Guided walkthrough</span>
              </button>
            </div>
          )}
        </nav>

        <div className="sidebar-footer">
          <div className="sidebar-env-card">
            {isDemo ? (
              <>
                <div className="sidebar-env-title">
                  <span>Checkout Platform</span>
                  <span className="mode-pill mode-pill-demo">SIMULATED</span>
                </div>
                <div className="sidebar-env-detail">
                  Environment: <strong>Development</strong> · Experiment:{" "}
                  <span className="mono">checkout_redesign</span>. Zero Flagsmith
                  network calls.
                </div>
              </>
            ) : (
              <>
                <div className="sidebar-env-title">
                  <span>{liveEnvName || "No environment"}</span>
                  <StatusBadge
                    status={liveConnectionStatus}
                    label={liveConnectionStatus}
                    size="sm"
                  />
                </div>
                <div className="sidebar-env-detail">
                  {liveApiUrl ? (
                    <>
                      Connected to <span className="mono">{liveApiUrl}</span>{" "}
                      (read-only Management API).
                    </>
                  ) : (
                    "Not connected to a Flagsmith server."
                  )}
                </div>
              </>
            )}

            <button
              type="button"
              className="btn btn-sm"
              style={{ width: "100%", marginTop: 6 }}
              onClick={onSwitchWorkspace}
            >
              <ArrowLeftRight size={13} />
              <span>Switch workspace</span>
            </button>
          </div>
        </div>
      </aside>
    </>
  );
}
