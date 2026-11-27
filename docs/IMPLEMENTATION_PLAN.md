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

## Phase 3: Canary ⬜

- Operator-created dedicated flag, metric and experiment (never production flags).
- Generate deterministic synthetic traffic (opaque IDs, no personal data) with known exposure/conversion counts.
- Send via the SDK events endpoint, then compare Flagsmith's exposures/results (and optionally the events table
  via read-only SQL) with the expected counts. Report GREEN/YELLOW/RED/UNKNOWN per check.

## Phase 4: Peek Guard ⬜

- Simulate repeated looks under no true effect; report false-positive rate of a naive threshold rule.
- Phrase results as limitations of interpretation, not as claims about Flagsmith's correctness.

## Phase 5: dashboard, CI, submission ⬜

React/TypeScript dashboard over the API, a CI-friendly exit-code workflow, a published README, and the demo video.
