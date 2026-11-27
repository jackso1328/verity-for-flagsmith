# Verity for Flagsmith

> **Flagsmith measures the experiment. Verity checks whether the measurement can be trusted.**

Verity is an independent, open-source developer tool built around a **self-hosted
[Flagsmith](https://github.com/Flagsmith/flagsmith)** installation. It is being built for the
WeMakeDevs *Toggle Wars: Flagsmith Experimentation Hackathon*, Track 03 (Build on Open Source Flagsmith).

It does not replace Flagsmith and it is **read-only with respect to flag configuration**: it never
creates, changes, pauses or deletes your flags or experiments.

## Planned capabilities

| Capability | What it will do | Status |
|---|---|---|
| **Canary** | Generate controlled synthetic traffic and check that the expected events and results show up in your real experimentation pipeline. | **Not implemented** (planned Phase 2+) |
| **Peek Guard** | Simulate repeated "looks" at an experiment and explain the risk of treating a nominal probability threshold as a guarantee. | **Not implemented** (planned) |

## What exists today (Phase 1 foundation)

- Python package (`backend/`) with typed, environment-based configuration and secret redaction.
- A shared status model: `GREEN` / `YELLOW` / `RED` / `UNKNOWN`. Missing data or failed connectivity can never be GREEN.
- A **read-only** Flagsmith integration (config → HTTP client → response parsing → checks).
- `GET /health` (FastAPI) and a `verity` CLI (`config validate`, `check flagsmith`, `serve`).
- Unit tests, using test doubles for HTTP (no live Flagsmith was available in Phase 1).

> [!IMPORTANT]
> **Honest status:** the live Flagsmith integration has **not** been exercised against a running
> Flagsmith instance. `verity check flagsmith` and `/health?deep=true` are implemented and unit-tested
> with test doubles only. Until Canary exists, the overall status is always `UNKNOWN`, by design.
> See [docs/FLAGSMITH_INTEGRATION.md](docs/FLAGSMITH_INTEGRATION.md) for what is verified from
> Flagsmith's source and what is still `UNVERIFIED`.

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
verity serve                # http://127.0.0.1:8080/health  (add ?deep=true for live checks)
```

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
| **Live integration tests** | `verity check flagsmith` / `/health?deep=true` | **Pending** — requires a running self-hosted Flagsmith server |

### Running Flagsmith (for future live integration)

See [infra/flagsmith/README.md](infra/flagsmith/README.md). In short, Flagsmith's own
`docker-compose.yml` sets `EXPERIMENTATION_ENABLED: 'true'` and lets you pick the **Flagsmith
database** warehouse for evaluation. Verity's `docker-compose.yml` defines only the Verity API for
future containerised deployment; its build has not been verified yet.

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
