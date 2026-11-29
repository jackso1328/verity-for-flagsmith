import { ArrowLeftRight, Menu, Radio, Server } from "lucide-react";
import type { DemoNavPage, LiveNavPage, VerificationStatus } from "../types";
import { DEMO_NAV_ITEMS, LIVE_NAV_ITEMS } from "./AppSidebar";
import { StatusBadge } from "./StatusBadge";

interface TopbarProps {
  workspaceKind: "demo" | "live";
  activePage: DemoNavPage | LiveNavPage;
  liveEnvName?: string | null;
  liveStatus?: VerificationStatus | null;
  onOpenMobileMenu: () => void;
  onSwitchWorkspace: () => void;
}

export function Topbar({
  workspaceKind,
  activePage,
  liveEnvName,
  liveStatus,
  onOpenMobileMenu,
  onSwitchWorkspace,
}: TopbarProps) {
  const isDemo = workspaceKind === "demo";
  const currentLabel = isDemo
    ? (DEMO_NAV_ITEMS.find((item) => item.id === activePage)?.label ??
      "Demo Overview")
    : (LIVE_NAV_ITEMS.find((item) => item.id === activePage)?.label ??
      "Live Overview");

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
            <span className="breadcrumb-root">
              {isDemo ? "Demo Workspace" : "Live Flagsmith"}
            </span>
            <span className="breadcrumb-sep" aria-hidden="true">
              /
            </span>
            <span className="breadcrumb-current">{currentLabel}</span>
          </nav>
        </div>

        <div className="topbar-right">
          {isDemo ? (
            <span
              className="env-indicator env-sandbox"
              title="Simulated Flagsmith environment — no Flagsmith credentials or network calls"
            >
              <Radio size={13} />
              <span>DEMO · Checkout Platform / Development</span>
            </span>
          ) : (
            <>
              <span
                className="env-indicator env-live"
                title="Connected to live self-hosted Flagsmith instance"
              >
                <Server size={13} />
                <span>LIVE · {liveEnvName || "Select environment"}</span>
              </span>
              {liveStatus && (
                <StatusBadge
                  status={liveStatus}
                  label={`Status: ${liveStatus}`}
                  size="sm"
                />
              )}
            </>
          )}

          <button
            type="button"
            className="btn btn-sm"
            onClick={onSwitchWorkspace}
          >
            <ArrowLeftRight size={13} />
            <span>Switch mode</span>
          </button>
        </div>
      </div>
    </header>
  );
}
