# Verity for Flagsmith

> **Flagsmith measures the experiment. Verity checks whether the measurement can be trusted.**

Verity is an independent, open-source developer tool built around a **self-hosted
[Flagsmith](https://github.com/Flagsmith/flagsmith)** installation. It is being built for the
WeMakeDevs *Toggle Wars: Flagsmith Experimentation Hackathon*, Track 03 (Build on Open Source Flagsmith).

It does not replace Flagsmith and it is **read-only with respect to flag configuration**: it never
creates, changes, pauses or deletes your flags or experiments.

## Capabilities

| Capability | What it does | Status |
|---|---|---|
| **Canary** | Generate controlled synthetic traffic and check that the expected events and results show up in your real experimentation pipeline. | **Not implemented** (`UNKNOWN` until verified against a live Flagsmith environment) |
| **Peek Guard** | Reproducible offline Monte Carlo A/A simulation demonstrating how repeated looks at a fixed significance threshold inflate false-positive risk. | **Implemented** (`verity peek simulate`, offline) |

## What exists today

- Python package (`backend/`) with typed, environment-based configuration and secret redaction.
- A shared status model: `GREEN` / `YELLOW` / `RED` / `UNKNOWN`. Missing data or failed connectivity can never be GREEN.
- A **read-only** Flagsmith integration (config → HTTP client → response parsing → checks).
- **Peek Guard** (`verity peek simulate`): offline, deterministic Monte Carlo A/A simulator comparing fixed-horizon testing, repeated unadjusted peeking, and Bonferroni-adjusted peeking.
- `GET /health` (FastAPI) and a `verity` CLI (`config validate`, `check flagsmith`, `peek simulate`, `serve`).
- Unit tests and mocked HTTP tests (no live Flagsmith has been connected yet).

> [!IMPORTANT]
> **Honest status:**
> - **Peek Guard** (`verity peek simulate`) is **implemented** and runs completely offline.
> - **Canary** (`canary_pipeline`) is **not implemented** and always reports `UNKNOWN`, so Verity's overall health/check status is never `GREEN` yet.
> - **Live Flagsmith integration:** local development requires **no Docker**. A manual GitHub Actions workflow ([`.github/workflows/flagsmith-live-smoke.yml`](.github/workflows/flagsmith-live-smoke.yml)) has been added to spin up a real disposable self-hosted Flagsmith stack on `ubuntu-24.04` and run `verity check flagsmith` against it; live connectivity remains **pending** until that workflow is triggered and verified on GitHub.
> - See [docs/FLAGSMITH_INTEGRATION.md](docs/FLAGSMITH_INTEGRATION.md) for what is verified from Flagsmith's source/docs vs. still `UNVERIFIED` at runtime.

## Local development (no Docker required)

Docker is **not** required to develop, test, or lint Verity itself. You only need Docker (or a
separate Flagsmith host) when running a live self-hosted Flagsmith instance.

Requires Python 3.11+.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      Linux/macOS: source .venv/bin/activate
pip install -e "./backend[dev]"

cp .env.example .env        # optional for local tests; .env is git-ignored
verity --help
verity config validate      # exit 0 only if all required settings are present
verity check flagsmith      # live, read-only; exit 0 GREEN, 1 YELLOW, 2 RED, 3 UNKNOWN
verity peek simulate        # offline Monte Carlo A/A simulation (no Flagsmith connection needed)
verity serve                # http://127.0.0.1:8080/health  (add ?deep=true for live checks)
```

### Peek Guard: simulating repeated-testing risk (offline)

Run a reproducible synthetic A/A simulation locally without Docker or a Flagsmith server:

```bash
verity peek simulate \
  --simulations 5000 \
  --baseline-rate 0.10 \
  --max-n-per-arm 1000 \
  --looks 10 \
  --alpha 0.05 \
  --seed 42
```

- **Why repeated peeking inflates false positives:** A conventional fixed-horizon test sets a nominal one-sided threshold $\alpha$ (e.g. `0.05`) assuming you check the test **once** at the planned sample size. Checking cumulative data repeatedly and stopping as soon as $p < \alpha$ gives random noise multiple chances to cross the boundary.
- **What the A/A simulation demonstrates:** Both Control and Treatment are simulated with the **exact same true conversion rate** (`baseline-rate`), so there is **no true treatment effect** and every significant result is a false positive. Peek Guard compares:
  1. **Policy A — Fixed-horizon:** tests once at `max-n-per-arm` using $\alpha$.
  2. **Policy B — Repeated unadjusted peeking:** tests at all `looks` cumulative checkpoints using $\alpha$ at each look.
  3. **Policy C — Bonferroni-adjusted peeking:** tests at all `looks` checkpoints using $\alpha / \text{looks}$ per look.
- **Assumptions:** Independent Bernoulli conversions accumulated across scheduled looks; pooled one-sided two-proportion z-test ($H_1: p_{\text{treatment}} > p_{\text{control}}$) evaluated only when all four expected counts in the $2 \times 2$ contingency table are $\ge 5$ (insufficient-sample looks are skipped and never counted as significant); 95% Wilson score confidence intervals for the empirical false-positive rates.
- **Important scope note:** Peek Guard is an educational simulation of a classical frequentist threshold rule. It **does not reproduce, audit, or validate Flagsmith's Bayesian experiment engine**, and never claims that Flagsmith's probability-to-win metric is miscalibrated.

### Tests and static checks

```bash
cd backend
pytest                      # all local tests (unit + mocked Flagsmith)
pytest -m unit              # pure unit tests (config, status model, CLI)
pytest -m mocked_flagsmith  # mocked HTTP/source tests (NOT proof of live connectivity)
ruff check .
ruff format --check .
mypy --strict
```

| Test category | Command | Status |
|---|---|---|
| **Local unit tests** | `pytest -m unit` | Implemented and passing |
| **Mocked Flagsmith API tests** | `pytest -m mocked_flagsmith` | Implemented and passing (uses `httpx.MockTransport` and in-memory doubles) |
| **Live integration smoke test** | Manual GitHub Actions workflow `flagsmith-live-smoke.yml` (or local `verity check flagsmith`) | **Workflow created; live run pending** |

### Live Flagsmith verification (via GitHub Actions or local Docker)

You do **not** need Docker locally to work on Verity. To test Verity against a real self-hosted
Flagsmith server on GitHub's `ubuntu-24.04` runner:

1. Go to **Actions → Flagsmith Live Integration Smoke** on GitHub and click **Run workflow**.
2. The workflow downloads Flagsmith's upstream `docker-compose.yml` (`postgres`, `migrate-db`,
   `flagsmith`, `flagsmith-task-processor`) into a temporary directory, bootstraps a disposable
   environment with the **Flagsmith database** warehouse (*for evaluation only, not production*),
   runs `verity config validate` and `verity check flagsmith` with a read-only Master API key,
   publishes a sanitized Job Summary, and always destroys the containers and volumes afterwards.
3. While Canary is unimplemented, `verity check flagsmith` is expected to exit `3` (`Overall: UNKNOWN`)
   even when `flagsmith_configuration`, `flagsmith_api`, and `warehouse_connection` are `GREEN` and
   `experiments_readable` is `YELLOW`/`GREEN`.

See [infra/flagsmith/README.md](infra/flagsmith/README.md) for local Docker instructions as well.
Verity's root `docker-compose.yml` defines only the Verity API container for future use; its build
has not been verified yet.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Flagsmith integration findings (verified / unverified)](docs/FLAGSMITH_INTEGRATION.md)
- [Implementation plan](docs/IMPLEMENTATION_PLAN.md)

## Security

- Credentials are read only from environment variables (or a local, git-ignored `.env`).
- Secrets are never logged or printed (`verity config validate` shows only "set (hidden)").
- Synthetic events (later phases) will contain no personal data.

## License

MIT. See [LICENSE](LICENSE).
