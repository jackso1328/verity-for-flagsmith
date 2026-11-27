# Implementation plan

Status key: ✅ done · 🔜 in progress / pending run · ⬜ later. Nothing below is claimed beyond its status.

## Phase 1: foundation ✅

- Python 3.11+ package, typed `VERITY_*` configuration with `SecretStr` redaction, shared status model
  (`GREEN` / `YELLOW` / `RED` / `UNKNOWN`), read-only `FlagsmithClient` (GET only), parsers, `/health`,
  and `verity` CLI.
- Local unit tests (`-m unit`) and mocked Flagsmith HTTP tests (`-m mocked_flagsmith`), all runnable without Docker.

## Phase 2: live Flagsmith integration verification (via GitHub Actions) 🔜

- Local development stays Docker-free (Docker Desktop is not installed on the developer machine).
- Created manual workflow `.github/workflows/flagsmith-live-smoke.yml` (`workflow_dispatch` on `ubuntu-24.04`) to:
  1. Download the upstream Flagsmith `docker-compose.yml` into a temporary directory and start `postgres`, `migrate-db`, `flagsmith`, and `flagsmith-task-processor`.
  2. Bootstrap a disposable superuser, organisation, project, Development environment, evaluation-only **Flagsmith database** warehouse (`{"warehouse_type": "postgres", "config": {"source": "flagsmith_database"}}`), and admin Master API key using masked ephemeral credentials.
  3. Run `verity config validate` and `verity check flagsmith` against the real running Flagsmith server, verifying individual checks (`flagsmith_configuration`, `flagsmith_api`, `warehouse_connection`, `experiments_readable`) while confirming overall status stays `UNKNOWN` (exit code `3`) because Canary is unimplemented.
  4. Always tear down containers and delete temporary volumes.
- **Pending:** Trigger the `workflow_dispatch` run on GitHub and inspect its actual live results before marking live connectivity verified.

## Phase 3: Peek Guard (offline statistical simulation) ✅

- Dedicated `verity.peek_guard` package using Python standard library + Pydantic.
- Reproducible Monte Carlo A/A simulation (`p_control == p_treatment`) comparing fixed-horizon testing,
  repeated unadjusted peeking, and Bonferroni-adjusted peeking with 95% Wilson intervals and a minimum
  expected cell count ($\ge 5$) guard on the one-sided two-proportion z-test.
- Exposed via `verity peek simulate` with clear disclaimers that it is an educational frequentist threshold
  simulation and does not reproduce Flagsmith's Bayesian calculations.

## Phase 4: Canary ⬜

- Requires confirmed live Flagsmith integration (Phase 2) first; remains `UNKNOWN` until then.
- Operator-created dedicated flag, metric, and experiment in a non-production environment (never production flags).
- Generate deterministic synthetic traffic (opaque IDs, no personal data) and verify expected exposures/conversions.

## Phase 5: dashboard, CI, submission ⬜

React/TypeScript dashboard over the API, CI workflows, final documentation, and demo video.
