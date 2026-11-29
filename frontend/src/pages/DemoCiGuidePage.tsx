import { ArrowRight, GitPullRequest, Info, Server } from "lucide-react";
import { CodeSnippet } from "../components/CodeSnippet";
import { PageHeader } from "../components/PageHeader";
import { SectionCard } from "../components/SectionCard";
import { StatusBadge } from "../components/StatusBadge";

interface DemoCiGuidePageProps {
  onOpenLiveWizard: () => void;
}

export function DemoCiGuidePage({ onOpenLiveWizard }: DemoCiGuidePageProps) {
  return (
    <>
      <PageHeader
        eyebrow={
          <>
            <GitPullRequest size={14} />
            <span>Simulated Demo · CI Reference</span>
          </>
        }
        title="CI Guide"
        subtitle="See how teams embed Verity as an automated pull-request release gate before cleaning up an experiment feature flag."
        actions={
          <button
            type="button"
            className="btn btn-primary"
            onClick={onOpenLiveWizard}
          >
            <Server size={15} />
            <span>Connect live Flagsmith</span>
            <ArrowRight size={15} />
          </button>
        }
      />

      <div className="context-banner sandbox">
        <Info size={16} />
        <div>
          <strong>Demo reference guide:</strong> Commands below demonstrate offline
          preset evaluation and how live CI gates behave once connected to a real
          self-hosted Flagsmith instance. Verity never modifies or disables flags
          automatically.
        </div>
      </div>

      <SectionCard
        title="Release gate exit-code contract"
        description="Every Verity CLI command returns a deterministic process exit code so CI pipelines fail closed when evidence is broken or missing."
      >
        <div className="data-table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Verdict</th>
                <th>Exit code</th>
                <th>Pipeline behavior</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>
                  <StatusBadge status="GREEN" label="GREEN" size="sm" />
                </td>
                <td className="mono">0</td>
                <td>
                  Instrumentation and statistical checks passed with verified
                  evidence. Pull request gate succeeds.
                </td>
              </tr>
              <tr>
                <td>
                  <StatusBadge status="YELLOW" label="YELLOW" size="sm" />
                </td>
                <td className="mono">1</td>
                <td>
                  Premature peeking or incomplete sample horizon. Fails gate by
                  default unless <span className="mono">--allow-yellow</span> is
                  explicitly set.
                </td>
              </tr>
              <tr>
                <td>
                  <StatusBadge status="RED" label="RED" size="sm" />
                </td>
                <td className="mono">2</td>
                <td>
                  Broken event pipeline or severe Sample Ratio Mismatch. Blocks
                  release.
                </td>
              </tr>
              <tr>
                <td>
                  <StatusBadge status="UNKNOWN" label="UNKNOWN" size="sm" />
                </td>
                <td className="mono">3</td>
                <td>
                  Required Flagsmith data source is unconfigured, unreachable, or
                  unverified. Fails closed rather than assuming green.
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </SectionCard>

      <SectionCard
        title="Try the release gate locally (no credentials needed)"
        description="Run the offline Demo presets directly from your terminal using the Verity CLI."
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <CodeSnippet
            title="Offline Demo CLI commands"
            code={`# Passes with exit code 0 (GREEN)
verity gate checkout_redesign --preset cleared_rollout_green

# Blocks with exit code 1 (YELLOW — premature peeking at 40% horizon)
verity gate checkout_redesign --preset checkout_peeking_yellow

# Blocks with exit code 2 (RED — case mismatch 'Purchase' vs 'purchase')
verity gate checkout_redesign --preset broken_pipeline_red`}
          />

          <CodeSnippet
            title="Example GitHub Actions pull-request gate (.github/workflows/experiment-gate.yml)"
            code={`name: Experiment Rollout Gate
on:
  pull_request:

jobs:
  verify-experiment:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install -e "./backend"
      - name: Verify live Flagsmith connection & experiment readiness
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
