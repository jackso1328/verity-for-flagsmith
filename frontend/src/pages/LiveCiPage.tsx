import { GitPullRequest } from "lucide-react";
import { CodeSnippet } from "../components/CodeSnippet";
import { PageHeader } from "../components/PageHeader";
import { SectionCard } from "../components/SectionCard";
import { StatusBadge } from "../components/StatusBadge";
import type {
  LiveExperimentDataView,
  LiveSessionStateResponse,
} from "../types";

interface LiveCiPageProps {
  session: LiveSessionStateResponse;
  experimentData: LiveExperimentDataView | null;
}

export function LiveCiPage({ session, experimentData }: LiveCiPageProps) {
  const apiUrl = session.api_url ?? "http://localhost:8000";
  const scheme = session.auth_scheme ?? "Api-Key";
  const expSlug = experimentData?.name ?? "checkout_redesign";
  const featSlug = experimentData?.feature_name ?? "checkout_design_canary";

  return (
    <>
      <PageHeader
        eyebrow={
          <>
            <GitPullRequest size={14} />
            <span>Live Flagsmith · CI Integration</span>
          </>
        }
        title="Flagsmith CI"
        subtitle="Enforce read-only Flagsmith connectivity and experiment readiness gates in pull requests for your connected workspace."
      />

      <SectionCard
        title="Selected Flagsmith CI context"
        description="Commands below are tailored to your currently connected Flagsmith URL, authentication scheme, and selected experiment."
      >
        <div className="kv-grid">
          <div className="kv-item">
            <span className="kv-label">Flagsmith API URL</span>
            <span className="kv-value mono">{apiUrl}</span>
            <span className="kv-sub">Scheme: {scheme}</span>
          </div>
          <div className="kv-item">
            <span className="kv-label">Selected environment</span>
            <span className="kv-value">
              {session.selected_environment_name ?? "Set in CI secrets"}
            </span>
            <span className="kv-sub">
              Secret key never exposed in browser
            </span>
          </div>
          <div className="kv-item">
            <span className="kv-label">Selected experiment</span>
            <span className="kv-value mono">{expSlug}</span>
            <span className="kv-sub">
              {experimentData
                ? `Experiment #${experimentData.experiment_id} (${experimentData.status})`
                : "Default identifier"}
            </span>
          </div>
        </div>
      </SectionCard>

      <SectionCard
        title="CLI & GitHub Actions integration snippets"
        description="Store API credentials as encrypted CI repository secrets—never commit keys into source control."
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          <CodeSnippet
            title="Environment variables (.env or CI secrets)"
            code={`VERITY_FLAGSMITH_API_URL=${apiUrl}
VERITY_FLAGSMITH_AUTH_SCHEME=${scheme}
VERITY_FLAGSMITH_ADMIN_API_KEY=<your-organisation-management-credential>
VERITY_FLAGSMITH_ENVIRONMENT_KEY=<your-flagsmith-environment-api-key>`}
          />

          <CodeSnippet
            title="CLI verification & non-production Canary commands"
            code={`# 1. Validate required environment variables
verity config validate

# 2. Run read-only liveness, warehouse, and experiment checks against ${apiUrl}
verity check flagsmith

# 3. Run synthetic Canary check (non-production testing environment only)
verity canary run --mode live_flagsmith --feature-name ${featSlug} --expected-event purchase`}
          />

          <CodeSnippet
            title="GitHub Actions workflow (.github/workflows/flagsmith-experiment-gate.yml)"
            code={`name: Flagsmith Experiment Safety Gate
on:
  pull_request:
  workflow_dispatch:

jobs:
  verity-check:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install -e "./backend"
      - name: Verify live self-hosted Flagsmith integration
        env:
          VERITY_FLAGSMITH_API_URL: \${{ secrets.VERITY_FLAGSMITH_API_URL }}
          VERITY_FLAGSMITH_AUTH_SCHEME: ${scheme}
          VERITY_FLAGSMITH_ADMIN_API_KEY: \${{ secrets.VERITY_FLAGSMITH_ADMIN_API_KEY }}
          VERITY_FLAGSMITH_ENVIRONMENT_KEY: \${{ secrets.VERITY_FLAGSMITH_ENVIRONMENT_KEY }}
        run: verity check flagsmith`}
          />
        </div>
      </SectionCard>

      <SectionCard
        title="Deterministic CLI exit codes"
        description="Automated pipelines use process exit codes to block unsafe rollouts while keeping flag mutations strictly human-controlled."
      >
        <div className="data-table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Status</th>
                <th>Exit code</th>
                <th>Meaning in CI</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>
                  <StatusBadge status="GREEN" label="GREEN" size="sm" />
                </td>
                <td className="mono">0</td>
                <td>All required Flagsmith checks passed with live evidence.</td>
              </tr>
              <tr>
                <td>
                  <StatusBadge status="YELLOW" label="YELLOW" size="sm" />
                </td>
                <td className="mono">1</td>
                <td>
                  Warning or incomplete evidence (for example no warehouse
                  enabled yet, or premature sample horizon).
                </td>
              </tr>
              <tr>
                <td>
                  <StatusBadge status="RED" label="RED" size="sm" />
                </td>
                <td className="mono">2</td>
                <td>
                  Unreachable Flagsmith server, rejected credentials, broken
                  event pipeline, or severe SRM.
                </td>
              </tr>
              <tr>
                <td>
                  <StatusBadge status="UNKNOWN" label="UNKNOWN" size="sm" />
                </td>
                <td className="mono">3</td>
                <td>
                  Missing configuration or unverified data source (fails
                  closed).
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </SectionCard>
    </>
  );
}
