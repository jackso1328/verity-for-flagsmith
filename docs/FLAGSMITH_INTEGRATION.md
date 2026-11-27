# Flagsmith integration findings

Re-verified on 2026-11-27 against `main` (`f4de714504934be8b5dd4308aa9e1fbab44d05ee`) of
[Flagsmith/flagsmith](https://github.com/Flagsmith/flagsmith),
[Flagsmith/ingestion-server](https://github.com/Flagsmith/ingestion-server),
<https://docs.flagsmith.com/experimentation/self-hosting>, and
<https://docs.flagsmith.com/getting-started/run-locally-with-a-coding-agent>.

Legend:

- **VERIFIED (source / official docs)**: confirmed directly in Flagsmith's source code or official documentation.
- **UNVERIFIED (runtime)**: consistent with the source/docs and wired into `.github/workflows/flagsmith-live-smoke.yml`,
  but **not yet confirmed by a completed live run**.
- **UNVERIFIED**: could not be confirmed from the sources.

`main` moves quickly and Experimentation is documented as **beta**; re-check before relying on any detail.

## 1. Self-hosted Docker Compose deployment

| Finding | Status |
|---|---|
| Upstream `docker-compose.yml` defines four services: `postgres` (`postgres:15.5-alpine`), one-off `migrate-db` (`docker.flagsmith.com/flagsmith/flagsmith:latest`, `migrate`), `flagsmith` (`serve`, port `8000:8000`), and `flagsmith-task-processor` (`run-task-processor`, port `8001:8000`). | VERIFIED (source) |
| Upstream `docker-compose.yml` sets `EXPERIMENTATION_ENABLED: 'true'` and `WAREHOUSE_CREDENTIALS_SECRET: secret` (placeholder secret; must be changed outside disposable local/CI trials). | VERIFIED (source) |
| Readiness/liveness checks: `run-locally-with-a-coding-agent` waits for `GET http://localhost:8000/health/liveness/` to return HTTP 200 and `migrate-db` to exit with code `0`; hosting guides also document `/health` for API/frontend health checks. | VERIFIED (official docs) |
| `GET /version/` returns `experimentation_enabled` (`bool`) and `self_hosted_data.has_users` (`false` on a fresh instance). | VERIFIED (source, official docs) |
| The Compose stack starts, migrates, and serves experimentation on a live host/runner. | UNVERIFIED (runtime) |
| Whether `docker.flagsmith.com/flagsmith/flagsmith:latest` matches the `main` commit inspected. | UNVERIFIED (runtime) |

**Documentation discrepancy:** `docs/experimentation/self-hosting.md` states under *Deploying → Docker* that
`docker-compose.yml` "runs every experimentation service, with a local ClickHouse". The actual upstream
`docker-compose.yml` on `main` contains **no** ClickHouse, Kafka, or `ingestion-server` services; it runs only
PostgreSQL and Flagsmith, supporting the **Flagsmith database** warehouse option out of the box.

## 2. Enabling experimentation and bootstrapping a disposable instance

| Finding | Status |
|---|---|
| Set `EXPERIMENTATION_ENABLED=true` on the Flagsmith API; Experimentation works in both Open Source and Enterprise self-hosted builds with no edition restriction. | VERIFIED (source, official docs) |
| `ExperimentationPermission` denies access with HTTP **403** when `EXPERIMENTATION_ENABLED` is false, when the environment key is unknown, or when the caller is not an administrator of the environment (`APIKeyUser.is_environment_admin` is supported for admin Master API keys). | VERIFIED (source) |
| Documented fresh-instance API bootstrap (`run-locally-with-a-coding-agent`): when `/version/` reports `self_hosted_data.has_users: false`, `POST /api/v1/auth/users/` with `{"email", "password", "re_password", "first_name", "last_name", "superuser": true}` creates the initial superuser and returns `key` (`Authorization: Token <key>` when `COOKIE_AUTH_ENABLED=false`, which is the default). | VERIFIED (source, official docs) |
| Documented resource creation: `POST /api/v1/organisations/` (`{"name"}`), `POST /api/v1/projects/` (`{"name", "organisation"}`), and `POST /api/v1/environments/` (`{"name", "project"}` → returns `api_key`). | VERIFIED (source, official docs) |
| Documented Flagsmith-database warehouse connection: `POST /api/v1/environments/<environment key>/warehouse-connections/` with `{"warehouse_type": "postgres", "config": {"source": "flagsmith_database"}}`, expected to return `"status": "connected"`. | VERIFIED (source, official docs) |
| Documented organisation Master API key creation: `POST /api/v1/organisations/<id>/master-api-keys/` with `{"name": "...", "is_admin": true}`, returning the one-time `key` used with `Authorization: Api-Key <key>`. | VERIFIED (source, official docs) |

**Evaluation-only warning:** Flagsmith's docs explicitly warn that the **Flagsmith database** warehouse is
*for evaluating experimentation only* — events share the PostgreSQL database that serves flags and can slow
Flagsmith down. Production self-hosted deployments should connect a dedicated warehouse.

## 3. Reading and managing experiments

All environment-scoped experimentation paths are under `/api/v1/environments/<environment key>/`
(`api/environments/urls.py`). Verity's `FlagsmithClient` is **GET-only** and never calls mutating endpoints.

| Operation | Endpoint | Status |
|---|---|---|
| List / retrieve warehouse connections | `GET warehouse-connections/` | VERIFIED (source); runtime UNVERIFIED |
| List / retrieve experiments | `GET experiments/` (`CustomPagination`, page size up to 999) | VERIFIED (source); runtime UNVERIFIED |
| Retrieve stored experiment results | `GET experiments/<id>/results/` (`{as_of, last_error_at, refresh_requested_at, payload, is_final}`) | VERIFIED (source); runtime UNVERIFIED |
| Experiment / metric creation & lifecycle (`POST`, `PATCH`) | `experiments/`, `experiments/<id>/start/`, `experiment-metrics/`, `results/refresh/` | VERIFIED (source); **not called by Verity** |

## 4. Exposure and conversion event ingestion (for future Canary work)

| Finding | Status |
|---|---|
| With the Flagsmith-database warehouse, SDKs send events to `POST <Flagsmith API>/api/v1/events/` (`SDK events URL` is `<Flagsmith API>/api/`, and SDKs append `v1/events`). | VERIFIED (source, official docs) |
| Payload: `{"events": [{"event", "timestamp" (epoch ms), "identifier", "value", "feature_name", "traits", "metadata"}]}`; `$flag_exposure` requires `feature_name` and carries the variation key in `value`. | VERIFIED (source) |
| Limits: timestamp ≤ 10 days old and ≤ 24 h in the future; batch ≤ 2 MiB; Flagsmith never deletes events. | VERIFIED (source, official docs) |
| Exact environment key behaviour on `/api/v1/events/` at runtime. | UNVERIFIED (runtime) |

## 5. Self-hosted external warehouse (ClickHouse)

| Finding | Status |
|---|---|
| Schema in `experimentation/clickhouse/events.sql` (`flagsmith_exp.events`): `environment_key, event, feature_name, timestamp, collected_at, identifier, value, traits, metadata, sdk_language, sdk_version`. | VERIFIED (source) |
| Connecting an external ClickHouse requires TLS (`HTTPS port`, `8443` default; TLS cannot be turned off in the UI) plus `ingestion-server`, Kafka, and `warehouse-delivery` (or `ingestion-server` with `SINK=clickhouse`). | VERIFIED (official docs, ingestion-server README) |
| End-to-end self-hosted ClickHouse stack. | UNVERIFIED (runtime) |

## 6. Interfaces implemented in Verity vs. unimplemented

| Capability / Interface | Status in Verity |
|---|---|
| `GET /health` + `GET warehouse-connections/` + `GET experiments/` | Implemented (read-only); mocked tests pass; manual CI workflow `.github/workflows/flagsmith-live-smoke.yml` created, **live run pending** |
| `GET experiments/<id>/results/` | Envelope parser implemented (`payload` kept as raw JSON; Verity never duplicates Flagsmith's Bayesian math); runtime UNVERIFIED |
| **Peek Guard** (`verity peek simulate`) | **Implemented** as an offline frequentist Monte Carlo A/A simulation (no Flagsmith API calls) |
| **Canary** (`canary_pipeline`) | **Not implemented** — always reported as `UNKNOWN` until live Flagsmith + event ingestion are verified |

## Blockers and unresolved assumptions

1. **Live CI smoke run pending:** `.github/workflows/flagsmith-live-smoke.yml` (`workflow_dispatch`) has been created so Flagsmith can run on GitHub's `ubuntu-24.04` runner without local Docker, but it must be triggered on GitHub and inspected before claiming live verification.
2. **Warehouse choice for Canary:** The evaluation-only Flagsmith-database warehouse (`postgres` / `flagsmith_database`) is supported directly by upstream `docker-compose.yml`, whereas self-hosted ClickHouse requires extra services and TLS.
3. **Results refresh policy:** `POST .../results/refresh/` mutates cached computation state in Flagsmith (though not flag config); Verity's client remains strictly GET-only in this phase.
4. **Dedicated Canary target:** When Canary is built later, it must use a dedicated non-production flag/experiment/environment created by the operator, never production flags.
