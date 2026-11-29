import { Info, Loader2, RefreshCw, Server } from "lucide-react";
import { CheckRow } from "../components/CheckRow";
import { CodeSnippet } from "../components/CodeSnippet";
import { PageHeader } from "../components/PageHeader";
import { SectionCard } from "../components/SectionCard";
import { EmptyState } from "../components/States";
import { StatusBadge } from "../components/StatusBadge";
import type { HealthReport } from "../types";

interface FlagsmithCiPageProps {
  flagsmithConfigured: boolean;
  missingVars: string[];
  healthReport: HealthReport | null;
  healthLoading: boolean;
  lastCheckWasDeep: boolean;
  onRunHealthCheck: (deep: boolean) => void;
}

export function FlagsmithCiPage({
  flagsmithConfigured,
  missingVars,
  healthReport,
  healthLoading,
  lastCheckWasDeep,
  onRunHealthCheck,
}: FlagsmithCiPageProps) {
  return (
    <>
      <PageHeader
        title="Flagsmith CI & Integration"
        subtitle="Verify read-only connectivity to self-hosted Flagsmith and configure automated experiment release gates in your CI pipeline."
        actions={
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <button
              type="button"
              className="btn"
              onClick={() => onRunHealthCheck(false)}
              disabled={healthLoading}
            >
              <RefreshCw size={15} />
              <span>Check API status</span>
            </button>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => onRunHealthCheck(true)}
              disabled={healthLoading}
            >
              {healthLoading ? (
                <Loader2 size={15} className="spin" />
              ) : (
                <Server size={15} />
              )}
              <span>Verify live Flagsmith connection</span>
            </button>
          </div>
        }
      />

      <SectionCard
        title="Flagsmith connection & integration checks"
        description={
          lastCheckWasDeep
            ? "Results from the latest live read-only check against your configured Flagsmith server."
            : "Shallow API check (live Flagsmith network probes have not been requested in this session yet; click 'Verify live Flagsmith connection' to run them)."
        }
        action={
          healthReport ? (
            <StatusBadge
              status={healthReport.status}
              label={`Overall: ${healthReport.status}`}
            />
          ) : undefined
        }
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          {!flagsmithConfigured && (
            <div className="context-banner sandbox">
              <Info size={16} />
              <div>
                <strong>Flagsmith environment variables are not configured locally:</strong> Missing{" "}
                <span className="mono">{missingVars.join(", ")}</span>. Until configured, live
                Flagsmith checks report <strong>UNKNOWN</strong> so missing evidence is never
                mistaken for a healthy integration.
              </div>
            </div>
          )}

          {healthReport ? (
            <div className="check-list">
              {healthReport.checks.map((check) => (
                <CheckRow key={check.name} check={check} />
              ))}
            </div>
          ) : (
            <EmptyState
              title="No health report loaded"
              description="Click 'Verify live Flagsmith connection' above to query the backend."
            />
          )}
        </div>
      </SectionCard>

      <SectionCard
        title="CI release gate exit-code contract"
        description="Verity returns deterministic process exit codes so CI workflows can block unsafe feature rollouts without modifying production flags automatically."
      >
        <div className="data-table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Status</th>
                <th>CLI exit code</th>
                <th>Meaning in CI workflow</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>
                  <StatusBadge status="GREEN" label="GREEN" size="sm" />
                </td>
                <td className="mono">0</td>
                <td>
                  Required pipeline and statistical checks passed with verified evidence.
                </td>
              </tr>
              <tr>
                <td>
                  <StatusBadge status="YELLOW" label="YELLOW" size="sm" />
                </td>
                <td className="mono">1</td>
                <td>
                  Decision risk or incomplete sample horizon (blocks by default unless{" "}
                  <span className="mono">--allow-yellow</span> is passed).
                </td>
              </tr>
              <tr>
                <td>
                  <StatusBadge status="RED" label="RED" size="sm" />
                </td>
                <td className="mono">2</td>
                <td>
                  Material pipeline failure (lost/mismatched events) or severe Sample Ratio Mismatch.
                </td>
              </tr>
              <tr>
                <td>
                  <StatusBadge status="UNKNOWN" label="UNKNOWN" size="sm" />
                </td>
                <td className="mono">3</td>
                <td>
                  Required Flagsmith data source is unconfigured, unreachable, or unverified.
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </SectionCard>

      <SectionCard
        title="Configuration & workflow snippets"
        description="Copy these templates to connect Verity to your self-hosted Flagsmith deployment and enforce experiment gates in GitHub Actions."
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          <CodeSnippet
            title="Environment configuration (.env)"
            code={`VERITY_FLAGSMITH_API_URL=http://localhost:8000
VERITY_FLAGSMITH_ADMIN_API_KEY=replace-with-organisation-master-api-key
VERITY_FLAGSMITH_AUTH_SCHEME=Api-Key
VERITY_FLAGSMITH_ENVIRONMENT_KEY=replace-with-environment-key`}
          />

          <CodeSnippet
            title="Local CLI verification commands"
            code={`verity config validate
verity check flagsmith
verity canary run --mode live_flagsmith --feature-name checkout_design_canary --expected-event purchase`}
          />

          <CodeSnippet
            title="GitHub Actions pull-request gate (.github/workflows/experiment-gate.yml)"
            code={`name: Experiment Safety Gate
on:
  pull_request:
  workflow_dispatch:

jobs:
  verity-gate:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install -e "./backend"
      - name: Verify Flagsmith connection and experiment readiness
        env:
          VERITY_FLAGSMITH_API_URL: \${{ secrets.VERITY_FLAGSMITH_API_URL }}
          VERITY_FLAGSMITH_ADMIN_API_KEY: \${{ secrets.VERITY_FLAGSMITH_ADMIN_API_KEY }}
          VERITY_FLAGSMITH_ENVIRONMENT_KEY: \${{ secrets.VERITY_FLAGSMITH_ENVIRONMENT_KEY }}
        run: verity check flagsmith`}
          />
        </div>
      </SectionCard>
    </>
  );
}
