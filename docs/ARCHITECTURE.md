# Verity architecture

## Data flow

```
Application or checkout simulator
        │  Flagsmith SDK / `/api/v1/events/`  (exposure + conversion events)
        ▼
Self-hosted Flagsmith  ──►  Experiment event collection  ──►  Experiment data warehouse
 (flags, experiments,        (API `/api/v1/events/` for the     (Flagsmith database for evaluation;
  results computation)        "Flagsmith database" option;       ClickHouse, PostgreSQL, Databricks)
                              ingestion service otherwise)
        │
        │ Management API (strictly read-only GET)
        ▼
                       Verity verification engine
         (Ground-Truth Canary  •  Peek Guard  •  Combined Verdict)
                                 │
        `verity` CLI  •  FastAPI  •  Minimal Light Dashboard  •  CI Gate
```

## Responsibilities

| Concern | Owner |
|---|---|
| Flags, multivariate variants, bucketing, experiment lifecycle | **Flagsmith** |
| Event ingestion, warehouse storage, Bayesian results calculation | **Flagsmith** |
| Generating deterministic synthetic telemetry & diagnosing pipeline bugs (Ground-Truth Canary) | **Verity** (`verity.canary`: `sandbox_simulation` + `live_flagsmith` modes) |
| Simulating A/A repeated-peeking risk & checking sample-horizon / SRM discipline (Peek Guard) | **Verity** (`verity.peek_guard`: `simulator.py` + `evaluator.py`) |
| Combining pipeline health + decision safety into `GREEN` / `YELLOW` / `RED` / `UNKNOWN` | **Verity** (`verity.verdict` + `verity.models`) |
| Never mutating production flag configuration | **Verity**, by construction (`FlagsmithClient` exposes `GET` only) |

## Code layout

| Path | Purpose |
|---|---|
| `backend/src/verity/config.py` | Typed settings from `VERITY_*` env vars; `SecretStr` redaction |
| `backend/src/verity/models/` | `VerificationStatus`, `aggregate_status`, `CheckResult`, `VerificationReport`, `HealthReport` |
| `backend/src/verity/integrations/flagsmith/` | Read-only `httpx` client (`GET` only), parsers, `ExperimentationSource`, live health checks |
| `backend/src/verity/canary/` | `CanarySpec`, `FaultMode`, deterministic checkout event generator, pipeline emulator, live `/api/v1/events/` sender, root-cause diagnostics |
| `backend/src/verity/peek_guard/` | Offline Monte Carlo A/A simulator (`simulator.py`, `stats.py`) + experiment decision-safety evaluator (`evaluator.py`) |
| `backend/src/verity/verdict.py` | Combined `VerityVerdictReport` + built-in checkout experiment presets |
| `backend/src/verity/api/` | FastAPI app (`/health`, `/api/v1/presets`, `/api/v1/canary/run`, `/api/v1/peek/*`, `/api/v1/verdict/evaluate`) + static serving of `frontend/dist` |
| `backend/src/verity/cli/main.py` | Typer CLI (`config validate`, `check flagsmith`, `canary run`, `peek simulate`, `peek analyze`, `gate`, `serve`) |
| `frontend/` | Minimal, light-themed React 18 + TypeScript + Vite dashboard |
| `.github/workflows/` | `verity-ci.yml` (lint, strict mypy, pytest, frontend build, release gate) + `flagsmith-live-smoke.yml` (manual disposable self-hosted Flagsmith smoke test) |

## Honesty & status guarantees

- Missing configuration or unreachable Flagsmith always produces **`UNKNOWN`**, never `GREEN`.
- `/health?deep=true` and `verity check flagsmith` keep `canary_pipeline` as `UNKNOWN` until an explicit Canary check is executed against a live self-hosted Flagsmith environment.
- Every Canary and Verdict report carries an explicit `mode` field (`sandbox_simulation` vs `live_flagsmith`) so simulated offline runs are never confused with live Flagsmith runs.
