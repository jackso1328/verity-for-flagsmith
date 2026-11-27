# Implementation plan

Status key: ✅ done · 🔜 next · ⬜ later. Nothing below is claimed beyond its status.

## Phase 1: foundation ✅

Package, typed config, status model, read-only Flagsmith client/parser/checks, `/health`, CLI, tests, docs.
Strengthened with mocked HTTP tests (`httpx.MockTransport`) and `unit` / `mocked_flagsmith` markers.
Not done: live verification against a running Flagsmith (Docker is not installed on the current machine).

## Phase 2: run Flagsmith and verify the integration 🔜

1. On a machine with Docker (or a separate Flagsmith host), run Flagsmith from its `docker-compose.yml` (`infra/flagsmith/README.md`).
2. Enable the **Flagsmith database** warehouse, create a project, an environment, and an organisation API key.
3. Run `verity check flagsmith` and `GET /health?deep=true` against it; record real response bodies and
   replace the hand-written test doubles with captured fixtures.
4. Decide the warehouse path (Flagsmith DB for the demo vs. ClickHouse via ingestion-server) and the refresh question.
5. Confirm which environment key the events endpoint accepts.
*(Blocked on the current developer machine because Docker is not installed; arranged separately before final submission.)*

## Phase 3: Peek Guard (offline statistical simulation) ✅

- Dedicated `verity.peek_guard` package using Python standard library + Pydantic (no heavy dependencies).
- Reproducible Monte Carlo A/A simulation (`p_control == p_treatment`) comparing fixed-horizon testing,
  repeated unadjusted peeking, and Bonferroni-adjusted peeking with 95% Wilson intervals and a minimum
  expected cell count ($\ge 5$) guard on the one-sided two-proportion z-test.
- Exposed via `verity peek simulate` with clear scope disclaimers confirming it is a frequentist threshold
  simulation and does not reproduce Flagsmith's Bayesian calculations.

## Phase 4: Canary ⬜

- Requires live Flagsmith verification (Phase 2) first; remains `UNKNOWN` until then.
- Operator-created dedicated flag, metric and experiment (never production flags).
- Generate deterministic synthetic traffic (opaque IDs, no personal data) with known exposure/conversion counts.
- Send via the SDK events endpoint, then compare Flagsmith's exposures/results (and optionally the events table
  via read-only SQL) with the expected counts. Report GREEN/YELLOW/RED/UNKNOWN per check.

## Phase 5: dashboard, CI, submission ⬜

React/TypeScript dashboard over the API, a CI-friendly exit-code workflow, a published README, and the demo video.
