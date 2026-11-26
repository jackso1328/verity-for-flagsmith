# Flagsmith integration findings

Investigated on 2026-11-26 from the `main` branch of
[Flagsmith/flagsmith](https://github.com/Flagsmith/flagsmith) (source and the docs under `docs/docs/`),
[Flagsmith/ingestion-server](https://github.com/Flagsmith/ingestion-server), and docs.flagsmith.com.

Legend:

- **VERIFIED (source)**: read directly in Flagsmith's source or documentation in the repository.
- **UNVERIFIED (runtime)**: consistent with the source but **not exercised on a running instance**
  (Docker was not available in the Phase 1 environment).
- **UNVERIFIED**: could not be confirmed from the sources.

`main` moves quickly and Experimentation is documented as **beta**; re-check before relying on any detail.

## 1. Self-hosted Docker deployment

| Finding | Status |
|---|---|
| Flagsmith's `docker-compose.yml` runs `postgres:15.5-alpine`, a `migrate-db` job, the `flagsmith` API/UI on port 8000, and a task processor, using `docker.flagsmith.com/flagsmith/flagsmith:latest`. | VERIFIED (source) |
| That compose file sets `EXPERIMENTATION_ENABLED: 'true'` with the comment "Lets you try out experimentation by storing SDK events in the Postgres database above. For production, connect a dedicated warehouse." | VERIFIED (source) |
| It also sets `WAREHOUSE_CREDENTIALS_SECRET` (placeholder `secret`; must be changed outside local use). | VERIFIED (source) |
| The compose stack starts and serves experimentation. | UNVERIFIED (runtime) |
| Whether the `:latest` image contains the experimentation code that matches `main`. | UNVERIFIED |

**Documentation inconsistency:** `docs/experimentation/self-hosting.md` says the Docker compose file "runs every
experimentation service, with a local ClickHouse". The actual `docker-compose.yml` on `main` has no ClickHouse,
Kafka or ingestion service; it only supports the **Flagsmith database** option. Treat the ClickHouse path as
needing separate, manual deployment.

## 2. Enabling experimentation

| Finding | Status |
|---|---|
| Set `EXPERIMENTATION_ENABLED=true` on the Flagsmith API; the Warehouse tab does not appear without it. | VERIFIED (source) |
| Experimentation API views are guarded by `ExperimentationPermission`: it denies access when `EXPERIMENTATION_ENABLED` is false, when the environment key is unknown, or when the caller is not an administrator of the environment. A disabled feature therefore appears as **403**, indistinguishable from a bad key. | VERIFIED (source) |
| Experimentation works in the Open Source and Enterprise editions "with no edition restriction" when self-hosted. Plan restrictions (Scale-Up/Enterprise) apply to **Flagsmith Cloud** only. | VERIFIED (source, docs) |
| The managed "Flagsmith warehouse" is available on Flagsmith Cloud only. | VERIFIED (source, docs) |

## 3. Creating and retrieving experiments

All paths are under `/api/v1/environments/<environment key>/` (`api/environments/urls.py`).

| Operation | Endpoint | Status |
|---|---|---|
| List / create / retrieve / update / delete experiments | `experiments/` (`ExperimentViewSet`) | VERIFIED (source) |
| Experiment lifecycle | `POST experiments/<id>/start/`, `pause`, `complete`, `rollout` (status transitions: created→running→paused/completed) | VERIFIED (source) |
| Exposures | `GET experiments/<id>/exposures/`, `POST experiments/<id>/exposures/refresh/` | VERIFIED (source) |
| Results | `GET experiments/<id>/results/`, `POST experiments/<id>/results/refresh/` | VERIFIED (source) |
| Create metrics | `experiment-metrics/` with `{name, aggregation, direction, definition: {version: 1, event}}`; aggregations: count, sum, mean, occurrence | VERIFIED (source) |
| Warehouse connections | `warehouse-connections/` (+ `<id>/events/` to list event names, `test-warehouse-connection`) | VERIFIED (source) |
| An experiment can only be created for a **multivariate** flag; every variation needs a **key** or no exposures are recorded; the flag is locked while the experiment runs. | VERIFIED (source, docs) |
| Authentication: DRF `TokenAuthentication` (`Authorization: Token <key>`) and Master API keys (`Authorization: Api-Key <key>`, used in Flagsmith's own docs). | VERIFIED (source, docs) |
| Pagination for `experiments/`: `CustomPagination` (DRF page-number style, page size up to 999). Verity's parser accepts a bare list or `{"results": [...]}`. | VERIFIED (source); exact JSON UNVERIFIED (runtime) |
| Documented setup route for agents: Flagsmith CLI v2 (`flagsmith api <path>`); the agent prompt states that the Flagsmith **MCP server cannot start experiments**. | VERIFIED (docs) |

Note: `POST .../results/refresh/` triggers a recomputation (a write to Flagsmith's own state, although not to
flag configuration). Verity's client is GET-only; whether refresh is acceptable under the read-only rule is an
open design decision (see Blockers).

## 4. Exposure and conversion ingestion

| Finding | Status |
|---|---|
| SDKs send events to `POST <events URL>/v1/events`; with the Flagsmith-database warehouse the URL is `<Flagsmith API>/api/v1/events/`. | VERIFIED (source, docs) |
| Body: `{"events": [{"event", "timestamp" (epoch ms), "identifier", "value", "feature_name", "traits", "metadata"}]}`. `event` and `timestamp` are required; `$flag_exposure` is a reserved event that requires `feature_name` and carries the variation key in `value`. | VERIFIED (source) |
| Limits: timestamp ≤ 10 days old and ≤ 24 h in the future; batch ≤ 2 MiB; `event` ≤ 256 chars; `value` ≤ 128 KiB; `traits` ≤ 32 KiB; `metadata` ≤ 8 KiB. | VERIFIED (source) |
| The events endpoint authenticates with `EnvironmentKeyAuthentication` (environment key) and returns 404 unless the environment's warehouse is the Flagsmith database. The ingestion-server requires header `X-Environment-Key`. | VERIFIED (source) |
| Which exact key type (client-side vs server-side) the SDK events endpoint accepts at runtime. | UNVERIFIED (runtime) |
| Event-sending SDKs: JavaScript, React, Python, Java, Node.js, Go, Flutter (minimum versions in the docs). | VERIFIED (docs) |
| A conversion is joined to an exposure **per identity**; exposure and conversion events must use the same identifier. | VERIFIED (docs) |
| Flagsmith never deletes events; monitor storage. | VERIFIED (docs) |

## 5. Results calculation and retrieval

| Finding | Status |
|---|---|
| Results are computed on demand by `POST .../results/refresh/` (minimum interval 5 minutes) and stored; `GET .../results/` returns `{as_of, last_error_at, refresh_requested_at, payload, is_final}`. | VERIFIED (source) |
| `payload` is a `ResultsSummary`: `srm_p_value`, per-metric variant statistics (`n`, `sum`, `sum_squares`), inference per variant (lift, credible interval, chance to win), exposure time series. Fewer than 50 identities (or 5 conversions) per variant shows "collecting data". | VERIFIED (source); exact JSON UNVERIFIED (runtime) |
| Statistics are in `api/experimentation/stats.py` (delta-method normal approximation, Bayesian-style credible interval and chance to win, SRM chi-square). | VERIFIED (source) |

Verity treats `payload` as opaque JSON and does not re-implement these calculations.

## 6. Self-hosted warehouse (ClickHouse)

| Finding | Status |
|---|---|
| Supported warehouse types: `flagsmith` (Flagsmith database), `clickhouse`, `databricks`, `postgres`; `snowflake` exists in the model but is documented as "coming soon". | VERIFIED (source) |
| The **Flagsmith database** option is documented "for evaluating experimentation only"; events share the database that serves flags and may slow Flagsmith. It requires PostgreSQL. | VERIFIED (docs) |
| ClickHouse schema: `flagsmith_exp.events` exactly as in `experimentation/clickhouse/events.sql` (Flagsmith "doesn't create or alter the table"); columns: `environment_key, event, feature_name, timestamp, collected_at, identifier, value, traits, metadata, sdk_language, sdk_version`. The PostgreSQL equivalent is in the docs. | VERIFIED (source) |
| Connecting ClickHouse needs HTTPS (TLS cannot be disabled) and, when self-hosting, the **event ingestion service, Kafka and warehouse delivery**. | VERIFIED (docs) |
| The ingestion-server also has a `SINK=clickhouse` mode that writes straight to ClickHouse without Kafka; it needs `DATABASE_URL` (Flagsmith's Postgres, with an `experimentation_environment_keys` view and a dedicated role). | VERIFIED (ingestion-server README) |
| Whether a local plain-HTTP ClickHouse can be connected from a self-hosted Flagsmith for a demo (TLS is mandatory in the UI). | UNVERIFIED |
| The `warehouse-delivery` service (not inspected) and the Helm chart's experimentation services. | UNVERIFIED |
| A complete local ClickHouse + ingestion + Flagsmith stack works end to end. | UNVERIFIED (runtime) |

## 7. Interfaces planned for Verity

| Need | Interface | Status |
|---|---|---|
| Is the API alive? | `GET /health` | VERIFIED (docs); not run |
| Is a warehouse connected? | `GET warehouse-connections/` → `status`, `status_detail`, `total_events_received` | Implemented, VERIFIED (source), not run |
| What experiments exist? | `GET experiments/` | Implemented, VERIFIED (source), not run |
| What results does Flagsmith show? | `GET experiments/<id>/results/` | Parsing implemented against the envelope fields; not wired into a check; payload shape UNVERIFIED (runtime) |
| What events actually arrived? | Read-only SQL on `flagsmith_exp.events` | Not implemented; schema VERIFIED |
| Send synthetic events | `POST <events URL>/v1/events` | Not implemented; payload VERIFIED (source) |

## Blockers and unresolved assumptions

1. No runtime verification: Docker and `gh` were not installed, so nothing was started or called.
2. The warehouse path for Phase 2 is a decision: start with the Flagsmith database option (simple, evaluation
   only) and treat self-hosted ClickHouse as a stretch, or deploy ingestion-server + ClickHouse manually.
3. Whether Canary may use `results/refresh` (a Flagsmith-side write) under the read-only rule.
4. Where Canary's synthetic experiment lives: Verity must not touch production flags, so Canary needs a
   dedicated flag/experiment (ideally a dedicated environment) created by the operator.
5. Flagsmith main may change before the hackathon deadline; the documentation calls Experimentation beta.
