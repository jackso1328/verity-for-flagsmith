# Implementation plan

Status key: ✅ done · 🔜 pending live CI trigger.

## Phase 1: Foundation ✅
- Python 3.11+ package, typed `VERITY_*` configuration with `SecretStr` redaction, `GREEN` / `YELLOW` / `RED` / `UNKNOWN` status model, read-only `FlagsmithClient`, unit + mocked HTTP tests.

## Phase 2: Self-Hosted Flagsmith Live Smoke Workflow 🔜
- Manual GitHub Actions workflow `.github/workflows/flagsmith-live-smoke.yml` (`workflow_dispatch` on `ubuntu-24.04`) boots upstream Flagsmith Docker Compose, bootstraps ephemeral credentials + evaluation-only **Flagsmith database** warehouse, runs `verity check flagsmith`, and tears down volumes.
- Ready to trigger manually on GitHub Actions to record live runtime results.

## Phase 3: Peek Guard (A/A Simulator + Decision Evaluator) ✅
- Offline reproducible Monte Carlo A/A simulator (`verity peek simulate`) comparing fixed-horizon, repeated unadjusted peeking, and Bonferroni-adjusted peeking with 95% Wilson CIs and a minimum expected cell count ($\ge 5$) guard.
- Experiment decision-safety evaluator (`verity peek analyze`) checking SRM balance, planned sample horizon progress, and multiple-looks discipline.

## Phase 4: Ground-Truth Canary & Combined Verdict Engine ✅
- Deterministic checkout A/B traffic generator (`verity.canary`) with 5 fault-injection modes (`none`, `case_mismatch`, `missing_variant_key`, `unidentified_conversion`, `dropped_events`) and automated root-cause diagnosis.
- Supports offline `sandbox_simulation` mode and `live_flagsmith` mode (`POST /api/v1/events/` + GET-only warehouse verification; returns `UNKNOWN` honestly when Flagsmith is unconfigured/unreachable).
- Combined `VerityVerdictReport` (`verity.verdict`) and `verity gate` CLI release gate.

## Phase 5: Minimal Light-Themed Dashboard & CI Gate ✅
- Clean, minimal, light-themed React 18 + TypeScript + Vite dashboard (`frontend/`) served automatically by `verity serve` when built.
- Automated CI workflow `.github/workflows/verity-ci.yml` running `ruff`, `mypy --strict`, `pytest`, frontend production build, and `verity gate` exit-code verification.
