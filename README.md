# Verity for Flagsmith

> **Flagsmith measures the experiment. Verity checks whether the measurement can be trusted.**

Verity is an open-source experimentation integrity and release-safety tool built around
**self-hosted [Flagsmith](https://github.com/Flagsmith/flagsmith)** for the WeMakeDevs *Toggle Wars:
Flagsmith Experimentation Hackathon* (**Track 03 — Build on Open Source Flagsmith**).

Flagsmith manages feature flags, variant rollouts, SDK event collection, and Bayesian experiment
results. Verity complements Flagsmith — **without ever creating, modifying, toggling, or deleting
feature flags** — by independently checking whether an experiment's telemetry and statistical
evidence are safe to act on before a human or CI pipeline ships a rollout:

1. **Ground-Truth Canary (Pipeline Integrity):** Inspects live Flagsmith experiment & warehouse
   evidence (Mode 2, read-only) or submits deterministic synthetic telemetry to a dedicated
   non-production test environment (Mode 1, explicit opt-in) to catch silent instrumentation bugs
   such as case-sensitive event mismatches (`"Purchase"` vs `"purchase"`), unkeyed multivariate
   options, quarantined multi-variant identities, or dropped events.
2. **Peek Guard (Statistical Decision Safety):** Validates that an experiment metric uses binary
   `occurrence` aggregation, checks Sample Ratio Mismatch (SRM), evaluates planned sample-horizon
   completion and multiple-looks stopping discipline, and runs reproducible Monte Carlo A/A
   simulations illustrating frequentist optional-stopping risk.
3. **Verity Verdict & CI Gate:** Combines pipeline and statistical checks into a fail-closed
   `GREEN` (`0`), `YELLOW` (`1`), `RED` (`2`), or `UNKNOWN` (`3`) verdict across the web workspace
   and `verity` CLI.

---

## Two Separated Workspaces

Opening the Verity web application presents two distinct modes so simulated demonstrations and live
Flagsmith data are never mixed:

| Workspace | Purpose | Credentials & Network | Navigation |
|---|---|---|---|
| **Demo Mode (`Explore Verity`)** | Guided 4-step walkthrough and interactive sandbox (`Checkout Platform` / `Development` / `checkout_redesign`). | **Zero credentials required.** Runs locally on synthetic data with zero Flagsmith network calls. | `Demo Overview`, `Ground-Truth Canary`, `Peek Guard`, `CI Guide`. |
| **Live Mode (`Connect your Flagsmith`)** | 3-step connection wizard, resource/experiment discovery, metric validation, source provenance, Canary, and Peek Guard against a real self-hosted Flagsmith server. | Real Flagsmith Management API credential + Environment API key (held strictly in ephemeral server memory). | `Live Overview`, `Experiments`, `Ground-Truth Canary`, `Peek Guard`, `Flagsmith CI`, `Connection Settings`. |

---

## Quick Start

### 1. Install and Run Verity (Demo Workspace works immediately without Docker)

Requires **Python 3.11+** (and **Node.js 20+** when building the frontend bundle).

```bash
# 1. Create virtual environment and install Verity backend + CLI
python -m venv .venv
# Windows: .venv\Scripts\activate      Linux/macOS: source .venv/bin/activate
pip install -e "./backend[dev]"

# 2. Build the React + TypeScript frontend
cd frontend
npm install
npm run build
cd ..

# 3. Start the Verity server at http://127.0.0.1:8080
verity serve
```

Open **<http://127.0.0.1:8080>** and click **Explore demo workspace** to run Demo Mode with zero
external dependencies.

---

### 2. Self-Host Flagsmith & Connect Live Mode

To run a disposable local self-hosted Flagsmith stack with Experimentation enabled (requires Docker
Engine & Docker Compose; see [infra/flagsmith/README.md](infra/flagsmith/README.md)):

```bash
# Download official upstream Flagsmith docker-compose.yml (includes postgres, migrate-db, flagsmith, task-processor)
curl -fsSL https://raw.githubusercontent.com/Flagsmith/flagsmith/main/docker-compose.yml -o flagsmith-compose.yml
docker compose -f flagsmith-compose.yml up -d
# Wait until http://localhost:8000/health/liveness/ returns HTTP 200
```

In Flagsmith (`http://localhost:8000`):
1. Create your initial admin account, Organisation, Project, and a non-production Environment (e.g.
   `Development` and an optional `Canary-Test` environment).
2. Under **Experimentation → Warehouse**, enable the evaluation **Flagsmith database** warehouse
   (or configure your supported warehouse).
3. Create an Organisation **Master API Key** with **Admin** permissions (`Authorization: Api-Key <key>`)
   — or use an Admin Personal Token (`Authorization: Token <token>`) with environment-admin access.
4. Open Verity (`http://127.0.0.1:8080`), choose **Connect your Flagsmith**, and enter:
   - **Flagsmith API base URL** (e.g. `http://localhost:8000`)
   - **Authentication scheme** (`Api-Key` or `Token`)
   - **Organisation Management API credential**
   - **Environment API key** (optional if your credential can list `/api/v1/environments/?project=<id>` automatically)

---

## Credential Handling & Security

- **No browser secret persistence:** Management API credentials and Environment API keys are never
  written to `localStorage`, `sessionStorage`, logs, verification records, error messages, or JSON
  responses. Discovered environments expose only a 4-character `key_hint`, and URL paths in error
  messages redact `/api/v1/environments/<key>/` segments automatically.
- **Server-memory session (`HttpOnly` cookie):** Live Mode stores `SecretStr` credentials in a
  bounded, thread-safe in-memory `LiveSessionStore` (`MAX_ACTIVE_SESSIONS = 32`, 2-hour idle TTL)
  keyed by an opaque `HttpOnly`, `SameSite=lax` cookie (`verity_live_session`). Sessions are
  isolated per browser client, invalidated when disconnected or expired, and cleared on server
  restart.
- **Deployment scope:** `LiveSessionStore` is designed for single-process local or internal team
  deployments (`verity serve`), not multi-instance public SaaS hosting.
- **Read-only Management API vs. Guarded Canary Write:**
  - All Flagsmith Management API calls in `FlagsmithClient` use `GET` only; Verity never mutates
    feature flags or experiments.
  - **Canary Mode 2 (Real experiment evidence inspection)** is 100% read-only (`GET` only).
  - **Canary Mode 1 (Live synthetic telemetry test)** is a write operation to `POST /api/v1/events/`.
    It blocks production-named environments (`Production`, `Prod`, `Live`) and requires explicit
    user confirmation (`confirm_synthetic_ingestion` + `confirm_non_production_target`, or CLI
    `--confirm-non-production`) targeting a dedicated non-production test environment.

---

## Metric Compatibility & What Verity Verifies vs. Simulates

| Capability | Verified Directly from Flagsmith / Warehouse | Calculated by Verity / User Policy | Not Verified via REST API Alone |
|---|---|---|---|
| **Experiment & Metric Discovery** | Org, project, environment, feature flag, multivariate option keys, rollout weights, `ExperimentMetric` & `Metric` event definitions (`definition.event`). | Compatibility validation (`occurrence` supported; `sum`, `mean`, `count` blocked from binomial conversion analysis; missing variants kept `None`). | Raw warehouse SQL tables when no warehouse connection is configured. |
| **Canary Mode 2 (Observational)** | Warehouse connection status, multivariate `key` presence, distinct warehouse event names (`$flag_exposure` + metric event), quarantined multi-variant count (`excluded_identities`), and post-exposure joined metric totals (`VariantStats`). | Root-cause discrepancy diagnosis (e.g. case-sensitive event mismatch). | Exact recall against a known synthetic ground-truth count (observational only). |
| **Canary Mode 1 (Synthetic Write)** | HTTP `/api/v1/events/` batch acceptance/rejection counts and distinct event-name arrival in warehouse metadata. | Deterministic synthetic `$flag_exposure` & conversion generation. | Per-identity SQL exposure-to-conversion join via REST metadata alone — honestly reported as **`YELLOW`** (*"Event ingestion verified; variant-level attribution not verified."*), never `GREEN`. |
| **Peek Guard** | Variant `n` (exposures), `sum` (unique conversions for `occurrence` metrics), `srm_p_value`, and Flagsmith's Bayesian `chance_to_win` / `lift`. | Frequentist two-proportion z-test, 1-df chi-square SRM p-value, Bonferroni threshold, and Monte Carlo A/A stopping-policy simulation. Planned sample horizon & interim look count are **user-supplied policy inputs** (`UNKNOWN` until provided). | Does **not** reproduce or audit Flagsmith's Bayesian posterior engine. |

---

## CLI Release Gate & Commands

Exit codes are consistent across all verification commands: **`0` = `GREEN`**, **`1` = `YELLOW`**,
**`2` = `RED`**, **`3` = `UNKNOWN`** (fails closed whenever required evidence or policy is missing).

```bash
# Validate .env configuration (secrets redacted)
verity config validate

# Check live Flagsmith liveness, warehouse status, and experiment readability
verity check flagsmith

# Gate a real self-hosted Flagsmith experiment in CI (Mode 2 evidence + Peek Guard policy)
verity check experiment --experiment-id 1 --metric-id 1 --planned-n-per-arm 2500 --looks 5

# Run guarded live synthetic Canary against a dedicated non-production environment
verity canary run --mode live_flagsmith --confirm-non-production --environment-name Canary-Test \
  --feature-name checkout_design_canary --expected-event purchase

# Offline Demo / Simulation CLI commands (no Flagsmith server needed)
verity canary run --mode sandbox_simulation --fault case_mismatch
verity peek simulate --simulations 5000 --baseline-rate 0.10 --max-n-per-arm 1000 --looks 10 --alpha 0.05 --seed 42
verity gate checkout_redesign --preset cleared_rollout_green
```

---

## Running Tests & End-to-End Integration Verification

```bash
# Backend lint, formatting, strict mypy, and unit + mocked Flagsmith HTTP tests
cd backend
ruff check .
ruff format --check .
mypy --strict
pytest -q

# Frontend strict TypeScript type-check & production Vite bundle
cd ../frontend
npx tsc -b
npm run build
```

- **Mocked vs. Real Integration Tests:** `pytest -m mocked_flagsmith` tests client/API edge cases
  with `httpx.MockTransport` and is **not** a substitute for a real Flagsmith instance.
- **Disposable Real Self-Hosted Flagsmith E2E Workflow:**
  [`.github/workflows/flagsmith-live-smoke.yml`](.github/workflows/flagsmith-live-smoke.yml) boots
  the real upstream Flagsmith Docker Compose stack (`postgres`, `migrate-db`, `flagsmith`,
  `flagsmith-task-processor`), creates a real multivariate feature, `occurrence` and `sum` metrics,
  and a running experiment, ingests real SDK events, waits for `flagsmith-task-processor` to compute
  warehouse exposures and results, and verifies Verity's CLI and Live Workspace API end-to-end.

---

## Known Limitations & Dependency Notes

- **Tested Flagsmith configuration:** Verified against self-hosted Flagsmith (`main` /
  `docker.flagsmith.com/flagsmith/flagsmith:latest`) using the Flagsmith-database PostgreSQL
  warehouse. External ClickHouse, Snowflake, Databricks, and BigQuery warehouses have not been
  tested at runtime.
- **Session persistence:** Live Mode sessions and `VerificationRecord`s are stored in single-process
  server memory (`verity serve` single worker) and marked `STALE` automatically whenever project,
  environment, experiment, or metric selection changes.
- **Frontend dev-dependency advisory:** `npm audit` reports `GHSA-67mh-4wv8-2f99` (`esbuild <=0.24.2`
  moderate / `vite <=6.4.3` high), which affects Vite's local dev server (`npm run dev`) only and
  requires a breaking major upgrade (`vite@8`) to remediate via `npm audit fix --force`. Production
  dependencies (`react`, `react-dom`, `lucide-react`) have `0` advisories, and `verity serve` serves
  precompiled static assets without running `esbuild` or the Vite dev server.

## Documentation

- [Flagsmith Integration & API Contract](docs/FLAGSMITH_INTEGRATION.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Competition & Project Blueprint](docs/COMPETITION_AND_PROJECT_PLAN.md)
- [Self-Hosted Flagsmith Setup](infra/flagsmith/README.md)

## License

MIT. See [LICENSE](LICENSE).
