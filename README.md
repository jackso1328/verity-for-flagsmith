# Verity for Flagsmith

> **Flagsmith measures the experiment. Verity checks whether the measurement can be trusted.**

Verity is an independent, open-source experimentation reliability and trust layer built around
**self-hosted [Flagsmith](https://github.com/Flagsmith/flagsmith)** for the WeMakeDevs *Toggle Wars:
The Flagsmith Experimentation Hackathon* (**Track 03 — Build on Open Source Flagsmith**).

Flagsmith helps teams run feature-flagged experiments and compute variant performance. Verity sits
alongside Flagsmith — **strictly read-only with respect to production flag configuration** — and
checks two independent questions before your team ships an experiment winner:

1. **Ground-Truth Canary (Pipeline Health):** Is your event pipeline actually recording exposures
   and attributing conversions accurately, or are silent bugs (like `"Purchase"` vs `"purchase"`
   case mismatches, missing variation keys, mismatched identities, or dropped events) corrupting the
   readout?
2. **Peek Guard (Decision Safety):** Has your experiment reached its planned sample horizon and
   respected multiple-looks discipline, or does repeated daily dashboard peeking inflate the chance
   of acting on random noise?

Think of a cricket match: **Flagsmith is the scoreboard; Canary checks whether the scoreboard is
recording runs accurately; Peek Guard checks whether it is too early to call the match; Verity
combines both into a single `GREEN` / `YELLOW` / `RED` / `UNKNOWN` verdict** across a CLI, a minimal
light-themed web dashboard, and a GitHub Actions CI release gate.

---

## Architecture & Workflow

```mermaid
flowchart LR
    App["App / Checkout Simulator"] -->|"SDK Events"| FS["Self-Hosted Flagsmith"]
    FS --> WH["Experiment Warehouse"]
    FS -->|"Read-Only Management API"| V["Verity Engine (Canary + Peek Guard)"]
    WH --> V
    V --> CLI["`verity` CLI"]
    V --> UI["Minimal Light Dashboard"]
    V --> CI["GitHub Actions Release Gate"]
```

- **Never mutates production flags:** `FlagsmithClient` exposes `GET` requests only. Verity never
  creates, modifies, pauses, or deletes production feature flags.
- **Honest status model (`RED > UNKNOWN > YELLOW > GREEN`):** Missing configuration or unreachable
  services always produce `UNKNOWN`, never `GREEN`. Sandbox simulations are explicitly labelled
  `sandbox_simulation` and never claim connectivity to a live Flagsmith server.

---

## Quick Start (No Docker Required for Local Development)

Requires **Python 3.11+** (and **Node.js 20+** if building the web dashboard).

```bash
# 1. Install the Verity Python package & CLI
python -m venv .venv
# Windows: .venv\Scripts\activate      Linux/macOS: source .venv/bin/activate
pip install -e "./backend[dev]"

# 2. Build the minimal light-themed React + TypeScript dashboard
cd frontend
npm install
npm run build
cd ..

# 3. Launch the unified API + Dashboard server at http://127.0.0.1:8080
verity serve
```

Open **<http://127.0.0.1:8080>** to explore:
1. **Combined Verdict:** Interactive checkout experiment presets (`YELLOW` premature peek, `RED`
   case-mismatch pipeline failure, `GREEN` cleared rollout).
2. **Checkout Demo & Canary:** Side-by-side checkout variants + 5 fault-injection switches with
   automated root-cause diagnosis.
3. **Peek Guard Lab:** Reproducible Monte Carlo A/A simulator + Experiment Decision-Safety Inspector.
4. **Self-Hosted Flagsmith & CI Gate:** Live `/health?deep=true` diagnostics + copyable CI YAML.

---

## CLI Commands

```bash
# Validate Flagsmith environment configuration (secrets are always redacted)
verity config validate

# Run live read-only checks against self-hosted Flagsmith
verity check flagsmith

# Run Ground-Truth Canary (healthy vs injected case-mismatch bug)
verity canary run --mode sandbox_simulation --fault none
verity canary run --mode sandbox_simulation --fault case_mismatch

# Run offline Monte Carlo A/A simulation of repeated peeking (5,000 runs)
verity peek simulate --simulations 5000 --baseline-rate 0.10 --max-n-per-arm 1000 --looks 10 --alpha 0.05 --seed 42

# Evaluate decision safety on an experiment snapshot
verity peek analyze --experiment checkout-redesign \
  --control-visitors 1000 --control-conversions 100 \
  --treatment-visitors 1000 --treatment-conversions 122 \
  --planned-n-per-arm 2500 --looks 7 --reported-win-prob 0.96

# Enforce the combined CI Experiment Safety Gate (exit 0 GREEN, 1 YELLOW, 2 RED, 3 UNKNOWN)
verity gate checkout-redesign --preset cleared_rollout_green
```

---

## Connecting a Self-Hosted Flagsmith Instance

- **Option A — GitHub Actions Live Smoke Workflow (no local Docker needed):** Trigger
  [`.github/workflows/flagsmith-live-smoke.yml`](.github/workflows/flagsmith-live-smoke.yml)
  (`Actions → Flagsmith Live Integration Smoke → Run workflow`) to boot Flagsmith's official
  Docker Compose stack (`postgres`, `migrate-db`, `flagsmith`, `flagsmith-task-processor`) on an
  isolated `ubuntu-24.04` runner, bootstrap a disposable environment with the evaluation-only
  **Flagsmith database** warehouse, run `verity check flagsmith`, and tear down all volumes.
- **Option B — Local Docker:** Copy `.env.example` to `.env` and follow
  [infra/flagsmith/README.md](infra/flagsmith/README.md).

> [!IMPORTANT]
> **Methodology & Verification Transparency:**
> - **Peek Guard** models a classical frequentist one-sided two-proportion z-test (minimum expected
>   cell count $\ge 5$) on synthetic A/A trials. It is an educational decision-safety tool and does
>   **not** reproduce or claim miscalibration of Flagsmith's Bayesian engine.
> - **Sandbox vs. Live Canary:** `--mode sandbox_simulation` emulates Flagsmith's verified ingestion
>   and per-identity join rules offline for instant local testing and CI demos; `--mode live_flagsmith`
>   posts synthetic telemetry to `<VERITY_FLAGSMITH_API_URL>/api/v1/events/` and queries warehouse
>   metadata via GET-only Management API calls (returning `UNKNOWN` whenever Flagsmith is unconfigured
>   or unreachable).

---

## Running Tests & Static Analysis

```bash
# Backend checks
cd backend
pytest                      # all unit + mocked Flagsmith tests
pytest -m unit              # pure local unit tests
pytest -m mocked_flagsmith  # mocked HTTP tests (httpx.MockTransport)
ruff check .
ruff format --check .
mypy --strict

# Frontend type-check & production build
cd ../frontend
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
