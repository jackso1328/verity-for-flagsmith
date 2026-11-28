# Toggle Wars Competition Summary & Verity Project Blueprint

## 1. Competition Facts (`wemakedevs.org/hackathons/flagsmith`)

| Item | Verified Detail |
|---|---|
| **Event** | Toggle Wars: The Flagsmith Experimentation Hackathon (WeMakeDevs × Flagsmith) |
| **Window** | **Nov 26, 2026 (8:00 AM IST) → Nov 29, 2026 (8:00 PM IST)** (strict deadline; online, global) |
| **Team size** | 1–4 members (solo allowed); multi-track submission explicitly allowed (Rule 05) |
| **Required deliverables** | 1. Public GitHub repository · 2. README with setup steps and how Flagsmith is used · 3. Short demo video of the working project (Rule 08) |
| **Tracks & Prizes** | **Track 01:** Test Something Real ($2,000) · **Track 02:** AI Agents & Feature Flags ($1,000) · **Track 03 (Primary Target):** Build on Open Source Flagsmith (**PS5 + GTA 6 Bundle**) · **Track 04:** Flagsmith Agent Skills ($500) · **Bonus:** Star Flagsmith on GitHub (AirPods draw) |
| **Judge's Scorecard** | 1. **Use of Flagsmith** · 2. **Impact** · 3. **Creativity** · 4. **Demo Video** |
| **Track 03 Checklist** | *Self-hosted Flagsmith · Integrations and plugins · Developer tools · Easy for others to reuse* |

## 2. Product Identity

> **"Flagsmith measures the experiment. Verity checks whether the measurement can be trusted."**

Think of a cricket match:
- **Flagsmith is the scoreboard:** it allocates variants, collects events, and displays which version is ahead.
- **Ground-Truth Canary checks whether the scoreboard is wired properly:** it sends deterministic synthetic exposures and conversions through the pipeline (with optional fault-injection switches) and diagnoses dropped or mismatched telemetry (e.g., `"Purchase"` vs `"purchase"`).
- **Peek Guard checks whether it is safe to call the match:** it simulates repeated dashboard looks on synthetic A/A experiments and checks whether the planned sample horizon and multiple-looks discipline have been respected.
- **Verity combines both into one verdict (`GREEN` / `YELLOW` / `RED` / `UNKNOWN`)** across a CLI, a minimal light-themed web dashboard, and a GitHub Actions release gate — without ever modifying production flags automatically.

## 3. End-to-End Workflow

```mermaid
flowchart TD
    A["Self-Hosted Flagsmith + Warehouse"] --> B["Checkout A/B Experiment Running"]
    B --> C["Developer or CI Runs Verity"]
    C --> D["Ground-Truth Canary (Pipeline Health)"]
    C --> E["Peek Guard (Decision Safety)"]
    D --> F["Combined Verity Verdict"]
    E --> F
    F -->|"GREEN: Cleared"| G["Human Reviews & Rolls Out Winner in Flagsmith"]
    F -->|"YELLOW: Decision Risk"| H["Wait & Continue Collecting Planned Sample"]
    F -->|"RED: Pipeline / SRM Failure"| I["Block Release Gate & Fix Root Cause"]
    F -->|"UNKNOWN: Unconfigured / Unreachable"| J["Configure Self-Hosted Flagsmith Connection"]
```

## 4. 3-Minute Demo Video Script for Judges

1. **0:00–0:25 — The Problem:** Show the checkout redesign scenario: Flagsmith says Version B has a 96% win probability, yet two silent traps exist — broken event instrumentation (`"Purchase"` vs `"purchase"`) and premature daily peeking.
2. **0:25–1:15 — Combined Verdict & Minimal Light Dashboard:** Open `verity serve` (`http://127.0.0.1:8080`). Click through the three checkout presets (`YELLOW` premature peek, `RED` case-mismatch pipeline failure with instant root-cause diagnosis, `GREEN` cleared rollout).
3. **1:15–1:55 — Fault-Injection Lab & Peek Guard Simulator:** Toggle fault switches in the **Checkout Demo & Canary** tab, then run a 5,000-trial A/A simulation in **Peek Guard Lab** showing repeated unadjusted peeking inflating false positives from ~5% to ~16.4%.
4. **1:55–2:40 — CLI, Self-Hosted Flagsmith & CI Release Gate:** Run `verity canary run --fault case_mismatch`, `verity peek simulate`, and `verity gate checkout-redesign`, plus show `.github/workflows/verity-ci.yml` and `.github/workflows/flagsmith-live-smoke.yml` verifying self-hosted Flagsmith integration.
