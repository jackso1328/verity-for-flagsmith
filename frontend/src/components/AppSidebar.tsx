import {
  Activity,
  GitPullRequest,
  LayoutDashboard,
  ShieldAlert,
  ShieldCheck,
  X,
} from "lucide-react";
import { StatusBadge } from "./StatusBadge";

export type NavPage = "overview" | "canary" | "peek" | "ci";

export const NAV_ITEMS: Array<{
  id: NavPage;
  label: string;
  icon: typeof LayoutDashboard;
}> = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "canary", label: "Ground-Truth Canary", icon: Activity },
  { id: "peek", label: "Peek Guard", icon: ShieldAlert },
  { id: "ci", label: "Flagsmith CI", icon: GitPullRequest },
];

interface AppSidebarProps {
  activePage: NavPage;
  onNavigate: (page: NavPage) => void;
  flagsmithConfigured: boolean;
  missingVarsCount: number;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

export function AppSidebar({
  activePage,
  onNavigate,
  flagsmithConfigured,
  missingVarsCount,
  mobileOpen,
  onCloseMobile,
}: AppSidebarProps) {
  function selectPage(page: NavPage) {
    onNavigate(page);
    onCloseMobile();
  }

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
              <div className="brand-name">Verity</div>
              <div className="brand-descriptor">Experimentation integrity</div>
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

        <nav className="sidebar-nav" aria-label="Main navigation">
          <div className="sidebar-nav-label">Platform</div>
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
            const isActive = activePage === id;
            return (
              <button
                key={id}
                type="button"
                className={`nav-item ${isActive ? "active" : ""}`}
                onClick={() => selectPage(id)}
                aria-current={isActive ? "page" : undefined}
              >
                <Icon size={17} strokeWidth={2} />
                <span>{label}</span>
              </button>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          <div className="sidebar-env-card">
            <div className="sidebar-env-title">
              <span>Flagsmith target</span>
              <StatusBadge
                status={flagsmithConfigured ? "GREEN" : "UNKNOWN"}
                label={flagsmithConfigured ? "Configured" : "Offline"}
                size="sm"
              />
            </div>
            <div className="sidebar-env-detail">
              {flagsmithConfigured
                ? "Environment credentials loaded (read-only Management API)."
                : `Sandbox / offline mode (${missingVarsCount} env var${missingVarsCount === 1 ? "" : "s"} unset).`}
            </div>
          </div>
        </div>
      </aside>
    </>
  );
}
