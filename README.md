# Verity for Flagsmith

> **Flagsmith measures the experiment. Verity checks whether the measurement can be trusted.**

Verity is an independent, open-source experimentation reliability and trust layer built around
**self-hosted [Flagsmith](https://github.com/Flagsmith/flagsmith)** for the WeMakeDevs *Toggle Wars:
The Flagsmith Experimentation Hackathon* (**Track 03 — Build on Open Source Flagsmith**).

Flagsmith helps engineering teams run feature-flagged experiments and collect telemetry. Verity sits
alongside Flagsmith — **strictly read-only with respect to feature flag configuration** — and checks
two independent questions before your team rolls out an experiment winner:

1. **Ground-Truth Canary (Pipeline Integrity):** Is your event pipeline actually recording exposures
   and attributing conversions, or are silent instrumentation bugs (such as `"Purchase"` vs
   `"purchase"` case mismatches, missing variation keys, anonymous conversion IDs, or dropped events)
   corrupting the readout?
2. **Peek Guard (Statistical Decision Safety):** Has your experiment reached its planned sample
   horizon and respected multiple-looks discipline, or does repeated interim peeking inflate
   false-positive risk?

---

## Two Distinct Workspace Modes

When you open the Verity web application, the landing screen presents two completely separated
product experiences:

| Mode | Purpose | Credentials & Network | User Journey |
|---|---|---|---|
| **Demo Mode (`Explore Verity`)** | Learn how Verity protects experimentation integrity in a simulated workspace (`Checkout Platform` / `Development` / `checkout_redesign`). | **Zero credentials required.** Runs 100% locally with synthetic data and zero Flagsmith network calls. | 4-stage guided walkthrough → **Demo Dashboard** (`Demo Overview`, `Ground-Truth Canary`, `Peek Guard`, `CI Guide`). |
| **Live Mode (`Connect your Flagsmith`)** | Connect to an actual self-hosted Flagsmith installation, discover resources, and inspect real experiment metadata and results. | Real Flagsmith Management API credential + Environment API key (held in server memory only). | 3-stage connection wizard (`Connection details` → `Verify connection` → `Discover resources`) → **Live Workspace** (`Live Overview`, `Experiments`, `Ground-Truth Canary`, `Peek Guard`, `Flagsmith CI`, `Connection Settings`). |

---

## Architecture & Security Design

```mermaid
flowchart LR
    Browser["Verity Web UI (Demo or Live)"] -->|"HttpOnly Session Cookie"| API["Verity FastAPI Backend"]
    API -->|"GET-Only Management API"| FS["Self-Hosted Flagsmith"]
    API -->|"Guarded Non-Prod Canary (/api/v1/events/)"| FS
    FS --> WH["Experimentation Warehouse"]
    CLI["`verity` CLI & GitHub Actions Gate"] -->|"Read-Only Checks"| FS
```

### Credential Handling & Session Model

- **Zero browser secret storage:** Flagsmith credentials submitted in the Live Connection Wizard are
  never stored in `localStorage`, `sessionStorage`, frontend state after submission, server logs, or
  JSON API responses. Discovered environments return only a redacted `key_hint` (last 4 characters).
- **Ephemeral server-memory session:** Authenticated Live Mode credentials are held in a bounded,
  thread-safe `LiveSessionStore` (`MAX_ACTIVE_SESSIONS = 32`, 2-hour TTL) inside the Verity Python
  process and referenced by an opaque `HttpOnly`, `SameSite=lax` cookie (`verity_live_session`).
  Clicking **Disconnect session** (or restarting `verity serve`) immediately wipes credentials from
  memory.
- **Single-process limitation:** Because `LiveSessionStore` is intentionally in-memory rather than
  persisted to disk or an external database, run `verity serve` with a single worker process for
  interactive Live Mode sessions.
- **Strictly read-only on flags:** `FlagsmithClient` exposes `GET` requests only. Verity never
  creates, edits, toggles, pauses, or deletes Flagsmith feature flags.
- **Guarded Live Canary:** Submitting synthetic events to `/api/v1/events/` in Live Mode blocks
  production-named environments (`Production`, `Prod`, `Live`) and requires explicit two-box user
  consent confirming non-production testing use.

---

## Required Flagsmith Credentials (Live Mode & CLI)

Flagsmith uses two distinct credential types (never a generic "Flagsmith ID"):

| Environment Variable | Flagsmith Credential | Purpose in Verity |
|---|---|---|
| `VERITY_FLAGSMITH_API_URL` | Base URL (e.g. `http://localhost:8000`) | Target self-hosted Flagsmith API root URL. |
| `VERITY_FLAGSMITH_ADMIN_API_KEY` | Organisation **Master API Key** (`is_admin=true`) or Admin User **Token** | Read-only Management API discovery (`/organisations/`, `/projects/`, `/environments/`, `/warehouse-connections/`, `/experiments/`). |
| `VERITY_FLAGSMITH_AUTH_SCHEME` | `Api-Key` (default) or `Token` | Matches `Authorization: Api-Key <key>` vs `Authorization: Token <token>`. |
| `VERITY_FLAGSMITH_ENVIRONMENT_KEY` | **Environment API key** | Identifies a specific Flagsmith environment for `/api/v1/environments/<key>/experiments/` and guarded non-production `/api/v1/events/` Canary ingestion. (Optional in the web wizard if your Management credential lists `/api/v1/environments/` automatically.) |

---

## Quick Start (No Docker Required for Demo Mode or Local Development)

Requires **Python 3.11+** (and **Node.js 20+** when building the frontend bundle).

```bash
# 1. Install the Verity Python backend & CLI
python -m venv .venv
# Windows: .venv\Scripts\activate      Linux/macOS: source .venv/bin/activate
pip install -e "./backend[dev]"

# 2. Build the React + TypeScript frontend
cd frontend
npm install
npm run build
cd ..

# 3. Launch Verity at http://127.0.0.1:8080
verity serve
```

Open **<http://127.0.0.1:8080>**:
- Choose **Explore Verity** to run the guided Demo Walkthrough and interactive Demo Dashboard with
  zero configuration.
- Choose **Connect your Flagsmith** to connect to a running self-hosted Flagsmith server via the UI
  wizard (or click **Use server .env credentials** if `.env` is configured).

---

## CLI Commands & CI Release Gate

```bash
# Validate Flagsmith environment configuration (secrets are always redacted)
verity config validate

# Run live read-only checks against self-hosted Flagsmith
verity check flagsmith

# Run Ground-Truth Canary (offline sandbox vs live non-production Flagsmith)
verity canary run --mode sandbox_simulation --fault none
verity canary run --mode sandbox_simulation --fault case_mismatch
verity canary run --mode live_flagsmith --feature-name verity_canary_flag --expected-event purchase

# Run reproducible Monte Carlo A/A simulation of repeated peeking
verity peek simulate --simulations 5000 --baseline-rate 0.10 --max-n-per-arm 1000 --looks 10 --alpha 0.05 --seed 42

# Evaluate decision safety on an experiment snapshot
verity peek analyze --experiment checkout_redesign \
  --control-visitors 1000 --control-conversions 100 \
  --treatment-visitors 1000 --treatment-conversions 122 \
  --planned-n-per-arm 2500 --looks 7 --reported-win-prob 0.96

# Enforce the CI Experiment Safety Gate (exit 0 GREEN, 1 YELLOW, 2 RED, 3 UNKNOWN)
verity gate checkout_redesign --preset cleared_rollout_green
```

---

## Data Discovery & Statistical Transparency

- **Honest status hierarchy (`RED > UNKNOWN > YELLOW > GREEN`):** Unconfigured, unreachable, or
  unverified data sources always report `UNKNOWN`, never `GREEN`.
- **Live experiment results availability:** Verity queries `GET /api/v1/environments/<key>/experiments/<id>/`
  and `GET .../results/`. When Flagsmith has computed a `ResultsSummary` payload with variant `n` and
  `sum` counts, Verity displays them and can populate Peek Guard directly. When `{"results": null}`
  is returned (for example before a warehouse refresh has run), Verity explicitly displays
  **"Experiment results not accessible"**, names the missing data source, never fabricates counts,
  and offers a clearly labeled manual snapshot fallback.
- **Live Canary attribution boundary:** Flagsmith's REST Management API exposes HTTP ingestion
  acceptance (`/api/v1/events/`) and distinct warehouse event names (`distinct_event_names`), not
  per-identity SQL join rows. Live Canary therefore verifies ingestion and event-name visibility
  while keeping per-variant SQL exposure/conversion join attribution `YELLOW`/`UNKNOWN` unless direct
  read-only warehouse SQL verification is configured.
- **Statistical methodology distinction:** Peek Guard runs frequentist two-proportion z-tests
  (requiring all expected contingency-table cells $\ge 5$) and chi-square Sample Ratio Mismatch
  checks. It illustrates optional-stopping risk and does **not** reproduce or audit Flagsmith's
  built-in Bayesian posterior engine.

---

## Connecting or Testing Against Self-Hosted Flagsmith

- **GitHub Actions Live Integration Smoke (no local Docker required):**
  [`.github/workflows/flagsmith-live-smoke.yml`](.github/workflows/flagsmith-live-smoke.yml) boots
  upstream Flagsmith (`postgres`, `migrate-db`, `flagsmith`, `flagsmith-task-processor`) on
  `ubuntu-24.04`, bootstraps an organisation, project, environment, and evaluation warehouse, and
  verifies both `verity check flagsmith` and `/api/v1/live/connect` resource discovery against the
  live container stack.
- **Local Docker Compose:** Copy `.env.example` to `.env` and follow
  [infra/flagsmith/README.md](infra/flagsmith/README.md).

---

## Running Tests & Static Analysis

```bash
# Backend lint, formatting, strict typing, and pytest suite
cd backend
ruff check .
ruff format --check .
mypy --strict
pytest -q

# Frontend strict TypeScript build & Vite production bundle
cd ../frontend
npx tsc -b
npm run build
```

## Documentation

- [Competition & Project Blueprint](docs/COMPETITION_AND_PROJECT_PLAN.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Flagsmith Integration Findings](docs/FLAGSMITH_INTEGRATION.md)
- [Implementation Plan](docs/IMPLEMENTATION_PLAN.md)
- [Self-Hosted Flagsmith Setup](infra/flagsmith/README.md)

## License

MIT. See [LICENSE](LICENSE).
