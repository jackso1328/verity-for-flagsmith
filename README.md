# Verity

[![Verity CI](https://github.com/jackso1328/verity-for-flagsmith/actions/workflows/verity-ci.yml/badge.svg)](https://github.com/jackso1328/verity-for-flagsmith/actions/workflows/verity-ci.yml)
[![Flagsmith Live Integration](https://github.com/jackso1328/verity-for-flagsmith/actions/workflows/flagsmith-live-smoke.yml/badge.svg)](https://github.com/jackso1328/verity-for-flagsmith/actions/workflows/flagsmith-live-smoke.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

> Flagsmith measures the experiment. Verity checks whether the measurement can be trusted.

Verity is an experimentation verification layer and CI release gate built for self-hosted [Flagsmith](https://github.com/Flagsmith/flagsmith). It does not manage feature flags or replace Flagsmith's Bayesian engine. Instead, it sits beside a Flagsmith installation and checks two things before a team acts on an experiment result:

1. **Telemetry integrity (`Ground-Truth Canary`):** Are SDK exposures and metric events actually landing in the warehouse, matching the metric definition's event name, and joining cleanly across variants without quarantined multi-variant identities?
2. **Stopping discipline (`Peek Guard`):** Does the experiment have Sample Ratio Mismatch (SRM), is the metric compatible with binary conversion testing (`occurrence`), and did the team reach its planned sample horizon without inflating false positives through repeated interim peeks?

Verity never creates, edits, toggles, or deletes feature flags. Its Flagsmith management client issues `GET` requests only.

## Why This Exists

Suppose you run a `checkout_redesign` A/B test in Flagsmith. Three days in, the dashboard shows Treatment at a 96% chance to win. Two common failure modes are invisible from that number alone:

- **Silent instrumentation drift:** Mobile shipped `"Purchase"` while the Flagsmith metric tracks `"purchase"`, or a multivariate option was created without an analytics `key`, or users switching devices got quarantined (`excluded_identities`). The numbers look plausible, but half the funnel was dropped.
- **Repeated peeking:** Checking a nominal 5% threshold ten times while traffic trickles in pushes the false-positive rate past 19% under a true null (A/A) test. Stopping the moment a dashboard turns green ships noise.

Verity turns both checks into explicit, auditable pass/warn/fail gates in a local web UI and a CLI exit code.

## Architecture

```mermaid
flowchart LR
    subgraph Flagsmith["Self-Hosted Flagsmith Stack"]
        FS_API["Flagsmith API (:8000)"]
        FS_TP["flagsmith-task-processor"]
        FS_WH[("Postgres Warehouse")]
        FS_API --> FS_WH
        FS_TP --> FS_WH
    end

    subgraph Verity["Verity (:8080)"]
        CLIENT["FlagsmithClient (GET only)"]
        DISC["Discovery & Metric Validator"]
        CANARY_M2["Canary Mode 2 (Read-Only Evidence)"]
        CANARY_M1["Canary Mode 1 (Opt-In Non-Prod Probe)"]
        PEEK["Peek Guard (SRM + Z-Test + A/A Sim)"]
        VERDICT["Fail-Closed Verdict Engine"]
        SESSION["In-Memory LiveSessionStore"]

        CLIENT --> DISC
        DISC --> CANARY_M2
        DISC --> PEEK
        CANARY_M2 --> VERDICT
        CANARY_M1 --> VERDICT
        PEEK --> VERDICT
        VERDICT --> SESSION
    end

    subgraph Surfaces["Developer Surfaces"]
        UI["React Workspace (:5173 / :8080)"]
        CLI["verity CLI (CI Gate)"]
    end

    FS_API -- "Orgs, Projects, Envs, Metrics, Exposures, Results" --> CLIENT
    CANARY_M1 -. "POST /api/v1/events/ (Non-Prod Only)" .-> FS_API
    UI <--> SESSION
    CLI --> CLIENT
```

## Live Verification Flow

```mermaid
sequenceDiagram
    actor Dev as Developer / CI
    participant V as Verity
    participant FS as Self-Hosted Flagsmith

    Dev->>V: Connect (Base URL + Api-Key/Token + Env Key)
    V->>FS: GET /organisations/, /projects/, /environments/?project=id
    V->>FS: GET /warehouse-connections/, /experiments/, /experiment-metrics/
    FS-->>V: Discovered hierarchy + metric definitions
    V-->>Dev: Ephemeral session cookie (zero secrets in browser storage)

    Dev->>V: Select experiment + occurrence metric
    V->>FS: GET /experiments/{id}/exposures/ & /results/
    V->>FS: GET /warehouse-connections/{id}/events/
    FS-->>V: Variant exposures, excluded_identities, Bayesian & conversion stats

    Dev->>V: Run Canary Mode 2 + supply Peek Guard policy (planned N, looks)
    V->>V: Check event join, SRM chi-square, horizon %, Bonferroni alpha
    V-->>Dev: Combined Verdict (GREEN=0, YELLOW=1, RED=2, UNKNOWN=3)
```

## Running Locally

Prerequisites: **Python 3.11+** (with [`uv`](https://docs.astral.sh/uv/) or `pip`) and **Node.js 20+**.

### Development Mode (Backend + Vite Hot Reload)

Run these in two terminals from the repository root:

```powershell
# Terminal 1 — Backend API on http://127.0.0.1:8080
cd backend
uv run verity serve
```

*(Or directly via uvicorn: `uv run uvicorn verity.api.app:create_app --factory --port 8080`)*

```powershell
# Terminal 2 — Frontend Dev Server on http://localhost:5173
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api` and `/health` to `127.0.0.1:8080`.

### Single-Server Production Build

If you build the frontend once, FastAPI serves the static bundle directly on port `8080`:

```bash
cd frontend && npm install && npm run build && cd ..
cd backend && uv run verity serve
# Open http://127.0.0.1:8080
```

## Two Workspaces: Demo vs. Live

The landing screen separates offline exploration from real Flagsmith connections so synthetic and live numbers never mix:

| Workspace | What It Uses | Credentials Required |
|---|---|---|
| **Explore Verity (Demo Mode)** | Built-in deterministic fault injections (`case_mismatch`, `missing_variant_key`, `partial_loss`) and Monte Carlo A/A simulations. | None. Works completely offline without Docker or Flagsmith. |
| **Connect Flagsmith (Live Mode)** | Live Flagsmith REST API + warehouse metadata for your own environments, experiments, and metrics. | Flagsmith base URL, Management key (`Api-Key` or `Token`), and Environment key. |

## Connecting a Self-Hosted Flagsmith Instance

If you have Docker installed, bring up the official Flagsmith stack (PostgreSQL, `migrate-db`, `flagsmith`, and `flagsmith-task-processor`):

```bash
curl -fsSL https://raw.githubusercontent.com/Flagsmith/flagsmith/main/docker-compose.yml -o flagsmith-compose.yml
docker compose -f flagsmith-compose.yml up -d
```

Once `http://localhost:8000/health/liveness/` returns `200`:

1. Create an admin user, Organisation, Project, and non-production Environment (for example `Development`).
2. Under **Experimentation -> Warehouse**, enable the **Flagsmith database** PostgreSQL warehouse.
3. Generate an Organisation **Master API Key** (`Api-Key` scheme, starts with `ser.`) or use a personal Auth Token (`Token` scheme), and copy your Environment SDK Key.
4. Open Verity, choose **Connect Self-Hosted Flagsmith**, and connect.

## Verdict Hierarchy & Fail-Closed Rules

Verity aggregates checks using strict precedence: **`RED` > `UNKNOWN` > `YELLOW` > `GREEN`**. Missing evidence or unconfigured stopping policies never silently pass.

```mermaid
flowchart TD
    START["Evaluate Experiment"] --> CHECK_PIPE{"Pipeline / SRM Broken?"}
    CHECK_PIPE -- "Warehouse down, 0 conversions, or SRM p < 0.001" --> RED["RED (Exit Code 2) — Block Rollout"]
    CHECK_PIPE -- "No" --> CHECK_DATA{"Metric & Policy Complete?"}
    CHECK_DATA -- "Metric is sum/mean/count, missing variant, or no stopping policy" --> UNKNOWN["UNKNOWN (Exit Code 3) — Unverified"]
    CHECK_DATA -- "occurrence metric + policy provided" --> CHECK_WARN{"Premature Peek or Unverified Attribution?"}
    CHECK_WARN -- "Sample < planned N, p >= adjusted alpha, or Mode 1 Canary" --> YELLOW["YELLOW (Exit Code 1) — Hold / Caution"]
    CHECK_WARN -- "Mode 2 verified + horizon reached + p < adjusted alpha" --> GREEN["GREEN (Exit Code 0) — Safe for Human Review"]
```

### Key Engineering Design Choices

- **Two Canary Modes:**
  - **Mode 2 (Real Experiment Evidence Inspection):** Default for live experiments. Issues `GET` requests only to verify exposures, quarantined identities (`excluded_identities`), variant keys, warehouse event names, and post-exposure metric joins.
  - **Mode 1 (Synthetic Telemetry Probe):** Explicit opt-in write to `POST /api/v1/events/` for pre-launch smoke testing on non-production environments. Production-named environments (`prod`, `production`, `live`) are blocked (`HTTP 403` / exit `2`). Because Flagsmith's `/warehouse-connections/{id}/events/` endpoint exposes aggregate event counts rather than per-identity rows, Mode 1 caps its verdict at `YELLOW` (*"Event ingestion verified; variant-level attribution not verified"*), never `GREEN`.
- **Metric Aggregation Validation:** Binomial conversion z-tests and A/A stopping simulations are mathematically valid only for binary `occurrence` metrics. Continuous metrics (`sum`, `mean`, `count`) still display Flagsmith's native summary statistics, but Peek Guard marks them incompatible (`UNKNOWN`) instead of forcing continuous sums into a proportion test.
- **Data Provenance:** Every metric and check carries an explicit source tag (`flagsmith_api`, `warehouse`, `verity_calculated`, `user_supplied`, or `unavailable`), and Live Overview automatically marks cached verdicts `STALE` whenever you switch environment, experiment, metric, or treatment arm.

## CLI Reference

Set environment variables (or a `.env` file in `backend/`, see [`.env.example`](.env.example)):

```bash
export VERITY_FLAGSMITH_API_URL="http://127.0.0.1:8000"
export VERITY_FLAGSMITH_ADMIN_API_KEY="ser.your_master_key"
export VERITY_FLAGSMITH_AUTH_SCHEME="Api-Key"
export VERITY_FLAGSMITH_ENVIRONMENT_KEY="your_env_sdk_key"
```

Run checks from the command line or CI:

```bash
# Validate config (redacts keys)
verity config validate

# Check Flagsmith health, warehouse connection, and experiment list
verity check flagsmith

# Gate a live experiment end-to-end (Canary Mode 2 + Peek Guard)
verity check experiment --experiment-id 1 --metric-id 1 --planned-n-per-arm 80 --looks 2

# Opt-in synthetic probe against a non-production environment
verity canary run --mode live_flagsmith --confirm-non-production \
  --environment-name Canary-Test --feature-name checkout_flow --expected-event checkout_completed

# Offline fault-injection & peeking simulations (no Flagsmith server needed)
verity canary run --mode sandbox_simulation --fault case_mismatch
verity peek simulate --simulations 5000 --baseline-rate 0.10 --max-n-per-arm 1000 --looks 10 --alpha 0.05 --seed 42
```

Example terminal output from `verity check experiment` against a live self-hosted Flagsmith container:

```text
VERITY EXPERIMENT GATE — checkout_redesign [LIVE SELF-HOSTED FLAGSMITH (OBSERVATIONAL)]
========================================================================
Canary (Pipeline)    : GREEN — Real experiment evidence inspection (GREEN): Exposures, warehouse event names, and post-exposure metric joins observed across configured variants.
Peek Guard (Decision): GREEN — DECISION SAFE — Planned sample horizon and adjusted threshold satisfied
------------------------------------------------------------------------
VERITY VERDICT       : GREEN
Headline             : CLEARED — Pipeline verified and statistical stopping criteria met
Recommendation       : Evidence is reliable enough for a human release decision. Verity never alters flags automatically; review and roll out in Flagsmith when ready.
```

## Testing & Live CI Verification

```bash
# Backend checks (lint, formatting, strict mypy, 117 pytest cases)
cd backend
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest -q

# Frontend strict TypeScript check & production build
cd ../frontend
npx tsc -b
npm run build
```

In addition to unit and `httpx.MockTransport` contract tests, [`.github/workflows/flagsmith-live-smoke.yml`](.github/workflows/flagsmith-live-smoke.yml) boots a real upstream Flagsmith Docker Compose stack on GitHub Actions, provisions an organisation, three environments (`Development`, `Canary-Test`, `Production`), a Postgres warehouse, a multivariate feature, `occurrence` and `sum` metrics, and a running experiment, ingests 160 exposures and 68 conversion/revenue events, waits for `flagsmith-task-processor` to compute results, and asserts both the CLI and Live Workspace API end-to-end.

## Repository Structure

```text
verity-for-flagsmith/
├── backend/
│   ├── src/verity/
│   │   ├── api/                 # FastAPI app factory, Demo routes, Live session routes
│   │   ├── canary/              # Mode 1 synthetic probe, Mode 2 live inspector, offline sandbox
│   │   ├── cli/                 # Typer CLI (`verity serve`, `check`, `canary`, `peek`, `gate`)
│   │   ├── integrations/        # Read-only Flagsmith HTTP client, pagination, discovery, parsers
│   │   ├── peek_guard/          # SRM chi-square, two-proportion z-test, Monte Carlo A/A engine
│   │   ├── live_session.py      # Ephemeral in-memory session store + stale-verdict invalidation
│   │   └── verdict.py           # Fail-closed RED > UNKNOWN > YELLOW > GREEN combiner
│   └── tests/                   # Unit, statistical, security, and Flagsmith contract tests
├── frontend/
│   └── src/
│       ├── components/          # Shared check rows, badges, layout primitives
│       └── pages/               # Separated Demo Workspace and Live Flagsmith Workspace views
├── docs/                        # Flagsmith API contract notes, architecture, project plan
├── infra/flagsmith/             # Local self-hosted Flagsmith Docker Compose notes
└── .github/workflows/           # CI lint/type/test gate + live self-hosted Flagsmith E2E smoke test
```

## Security & Current Limitations

- **Zero browser credential storage:** API keys are never written to `localStorage`, `sessionStorage`, JSON payloads, or logs. Live sessions hold `SecretStr` credentials in server memory (`LiveSessionStore`, 2-hour idle TTL) behind an `HttpOnly` cookie, and error formatters scrub `/api/v1/environments/<key>/` path segments automatically.
- **Warehouse coverage:** Live end-to-end tests run against Flagsmith's built-in PostgreSQL warehouse (`warehouse_type: postgres`). External ClickHouse, Snowflake, BigQuery, and Databricks warehouses have not been tested at runtime.
- **Single-process session store:** `LiveSessionStore` is built for local or single-instance internal use (`verity serve`), so restarting the backend clears active browser sessions.

## Further Reading

- [Flagsmith Integration & API Contract](docs/FLAGSMITH_INTEGRATION.md)
- [Architecture Overview](docs/ARCHITECTURE.md)
- [Self-Hosted Flagsmith Setup](infra/flagsmith/README.md)

## License

MIT — see [LICENSE](LICENSE).
