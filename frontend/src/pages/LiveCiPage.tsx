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
  const expId = experimentData?.experiment_id ?? session.selected_experiment_id ?? 1;
  const expSlug = experimentData?.name ?? "checkout_redesign";
  const featSlug = experimentData?.feature_name ?? "checkout_design_canary";
  const metricFlag =
    experimentData?.selected_metric_id !== null &&
      experimentData?.selected_metric_id !== undefined
      ? ` --metric-id ${experimentData.selected_metric_id}`
      : "";

  return (
    <>
      <PageHeader
        eyebrow={
          <>
            <GitPullRequest size={14} />
            <span>Live Flagsmith · CI Release Gate</span>
          </>
        }
        title="Flagsmith CI"
        subtitle="Enforce fail-closed Flagsmith experiment verification in pull requests without modifying production feature flags."
      />

      <SectionCard
        title="Selected Flagsmith CI context"
        description="Commands below use your connected Flagsmith URL, authentication scheme, and selected experiment ID."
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
            <span className="kv-sub">Secret key never exposed in browser</span>
          </div>
          <div className="kv-item">
            <span className="kv-label">Selected experiment</span>
            <span className="kv-value mono">
              {expSlug} (#{expId})
            </span>
            <span className="kv-sub">
              {experimentData?.selected_metric
                ? `Metric: ${experimentData.selected_metric.metric_name}`
                : "Default metric"}
            </span>
          </div>
        </div>
      </SectionCard>

      <SectionCard
        title="CLI & GitHub Actions integration snippets"
        description="Store API credentials as encrypted CI repository secrets. Missing or unverified evidence always fails closed with exit code 3 (UNKNOWN)."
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
            title="Live Flagsmith CLI commands"
            code={`# 1. Validate required environment variables (secrets redacted)
verity config validate

# 2. Check Flagsmith liveness, warehouse status, and experiment readability
verity check flagsmith

# 3. Gate live Flagsmith experiment #${expId} (Mode 2 read-only evidence + Peek Guard policy)
verity check experiment --experiment-id ${expId}${metricFlag} --planned-n-per-arm 2500 --looks 5

# 4. Opt-in synthetic Canary (dedicated non-production test environment ONLY)
verity canary run --mode live_flagsmith --confirm-non-production --environment-name Canary-Test --feature-name ${featSlug} --expected-event purchase`}
          />

          <CodeSnippet
            title="GitHub Actions pull-request gate (.github/workflows/flagsmith-experiment-gate.yml)"
            code={`name: Flagsmith Experiment Safety Gate
on:
  pull_request:
  workflow_dispatch:

jobs:
  verity-experiment-gate:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install -e "./backend"
      - name: Verify live Flagsmith experiment #${expId} readiness
        env:
          VERITY_FLAGSMITH_API_URL: \${{ secrets.VERITY_FLAGSMITH_API_URL }}
          VERITY_FLAGSMITH_AUTH_SCHEME: ${scheme}
          VERITY_FLAGSMITH_ADMIN_API_KEY: \${{ secrets.VERITY_FLAGSMITH_ADMIN_API_KEY }}
          VERITY_FLAGSMITH_ENVIRONMENT_KEY: \${{ secrets.VERITY_FLAGSMITH_ENVIRONMENT_KEY }}
        run: verity check experiment --experiment-id ${expId}${metricFlag} --planned-n-per-arm 2500 --looks 5`}
          />
        </div>
      </SectionCard>

      <SectionCard
        title="Fail-closed CLI exit-code contract"
        description="Automated pipelines use deterministic exit codes so missing, partial, or broken evidence blocks unsafe rollouts."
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
                <td>
                  All required live pipeline and Peek Guard stopping checks
                  passed with verified evidence.
                </td>
              </tr>
              <tr>
                <td>
                  <StatusBadge status="YELLOW" label="YELLOW" size="sm" />
                </td>
                <td className="mono">1</td>
                <td>
                  Partial verification, unverified variant attribution, or
                  incomplete sample horizon (blocks by default).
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
                  Missing configuration, uncomputed results, unsupported metric
                  type, or unconfigured stopping policy (fails closed).
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </SectionCard>
    </>
  );
}
