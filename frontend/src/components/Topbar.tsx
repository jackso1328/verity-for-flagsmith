import { Menu, Radio, Server } from "lucide-react";
import type { VerificationStatus } from "../types";
import { NAV_ITEMS, type NavPage } from "./AppSidebar";
import { StatusBadge } from "./StatusBadge";

interface TopbarProps {
  activePage: NavPage;
  flagsmithConfigured: boolean;
  healthStatus: VerificationStatus | null;
  onOpenMobileMenu: () => void;
  onNavigate: (page: NavPage) => void;
}

export function Topbar({
  activePage,
  flagsmithConfigured,
  healthStatus,
  onOpenMobileMenu,
  onNavigate,
}: TopbarProps) {
  const currentLabel =
    NAV_ITEMS.find((item) => item.id === activePage)?.label ?? "Overview";

  return (
    <header className="topbar">
      <div className="topbar-inner">
        <div className="topbar-left">
          <button
            type="button"
            className="mobile-menu-btn"
            onClick={onOpenMobileMenu}
            aria-label="Open navigation menu"
          >
            <Menu size={18} />
          </button>

          <nav className="breadcrumbs" aria-label="Breadcrumb">
            <span className="breadcrumb-root">Verity</span>
            <span className="breadcrumb-sep" aria-hidden="true">
              /
            </span>
            <span className="breadcrumb-current">{currentLabel}</span>
          </nav>
        </div>

        <div className="topbar-right">
          <span
            className={`env-indicator ${flagsmithConfigured ? "env-live" : "env-sandbox"}`}
            title={
              flagsmithConfigured
                ? "Self-hosted Flagsmith environment variables are set"
                : "Running in Sandbox / Offline mode; live Flagsmith credentials are not configured"
            }
          >
            {flagsmithConfigured ? <Server size={13} /> : <Radio size={13} />}
            <span>
              {flagsmithConfigured
                ? "Self-Hosted Flagsmith"
                : "Sandbox / Offline"}
            </span>
          </span>

          {healthStatus && (
            <StatusBadge
              status={healthStatus}
              label={`Health: ${healthStatus}`}
              size="sm"
            />
          )}

          {activePage !== "ci" && (
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => onNavigate("ci")}
            >
              Connection status
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
