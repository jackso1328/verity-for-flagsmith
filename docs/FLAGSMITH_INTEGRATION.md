# Flagsmith Integration Reference & Verified API Contract

Verified against self-hosted [Flagsmith/flagsmith](https://github.com/Flagsmith/flagsmith) (`main`,
`EXPERIMENTATION_ENABLED=true`) and exercised automatically on every push in
[`.github/workflows/flagsmith-live-smoke.yml`](../.github/workflows/flagsmith-live-smoke.yml).

---

## 1. Self-Hosted Deployment Architecture

- Upstream Flagsmith `docker-compose.yml` starts four services:
  1. `postgres` (`postgres:15.5-alpine`)
  2. `migrate-db` (`docker.flagsmith.com/flagsmith/flagsmith:latest`, one-off schema migration)
  3. `flagsmith` (`serve` on port `8000`)
  4. `flagsmith-task-processor` (`run-task-processor`, executes `@register_task_handler` jobs
     including `compute_experiment_exposures` and `compute_experiment_results`)
- Out of the box, upstream `docker-compose.yml` supports the **Flagsmith database** PostgreSQL
  warehouse (`{"warehouse_type": "postgres", "config": {"source": "flagsmith_database"}}`).
  Flagsmith documents this warehouse option as **for evaluation and testing** rather than
  high-volume production traffic (which should use an external warehouse such as ClickHouse,
  Snowflake, Databricks, or dedicated PostgreSQL).

---

## 2. Verified HTTP Endpoints & Permissions Used by Verity

### A. Read-Only Management API (`FlagsmithClient` — strictly `GET`)

Requires an Organisation **Master API Key** (`is_admin=true`, `Authorization: Api-Key <key>`) or an
authenticated **Admin Personal Token** (`Authorization: Token <token>`) with environment-admin
permissions and `EXPERIMENTATION_ENABLED=true`:

| Endpoint | Pagination | Purpose in Verity |
|---|---|---|
| `GET /health` | None (unauthenticated) | API liveness probe (`api_reachable`). |
| `GET /api/v1/organisations/` | DRF paginated (`results`, `next`) | Discover accessible organisations. |
| `GET /api/v1/projects/` | Unpaginated list | Discover accessible projects. |
| `GET /api/v1/environments/?project=<id>` | Unpaginated / DRF list (requires `project` query param) | Discover environments per project; raw `api_key` values are redacted to 4-char hints before leaving server memory. |
| `GET /api/v1/environments/<key>/warehouse-connections/` | Unpaginated list | Inspect warehouse `warehouse_type`, `status`, and `total_events_received`. |
| `GET /api/v1/environments/<key>/warehouse-connections/<id>/events/` | Object (`{"events": [...], "is_truncated": bool}`) | Read distinct event names observed in the warehouse (supported for Flagsmith-DB Postgres & ClickHouse; returns HTTP 400 when unsupported). |
| `GET /api/v1/environments/<key>/experiment-metrics/` | DRF paginated | Resolve full `Metric` definitions including `aggregation` (`occurrence`, `count`, `sum`, `mean`) and `definition.event`. |
| `GET /api/v1/environments/<key>/experiments/` | DRF `CustomPagination` | Discover experiments in the selected environment. |
| `GET /api/v1/environments/<key>/experiments/<id>/` | Object (`ExperimentDetailSerializer`) | Retrieve feature config, keyed vs. unkeyed `multivariate_options`, attached `metrics`, and `experiment_rollout` variant weights. |
| `GET /api/v1/environments/<key>/experiments/<id>/exposures/` | Object (`{"exposures": {...} \| null}`) | Retrieve `excluded_identities` (multi-variant quarantined users) and exposure buckets. |
| `GET /api/v1/environments/<key>/experiments/<id>/results/` | Object (`{"results": {...} \| null}`) | Retrieve computed `ResultsSummary` (`srm_p_value`, per-metric `VariantStats(n, sum, sum_squares)`, and Bayesian `Inference(lift, ci_low, ci_high, chance_to_win)`). |

### B. Guarded Non-Production Event Ingestion (`send_events_to_flagsmith` — `POST`)

Used **exclusively** by **Canary Mode 1 (Live synthetic telemetry test)**:

- **Endpoint:** `POST /api/v1/events/` with header `X-Environment-Key: <environment_api_key>`.
- **Write disclosure & guards:** Although feature flag configurations are never modified, Mode 1
  writes synthetic `$flag_exposure` and conversion events to the environment's event table. Verity
  therefore blocks production-named environments (`Production`, `Prod`, `Live`) and requires
  explicit user confirmation (`confirm_synthetic_ingestion` + `confirm_non_production_target` in the
  API/UI, or `--confirm-non-production` in the CLI).

---

## 3. Metric Validation & Statistical Boundaries

- **Supported by Peek Guard binomial analysis:** `aggregation == "occurrence"` (*event happened at
  least once per exposed identity*). In Flagsmith's `results_query.py`, each enrolled non-quarantined
  identity contributes `0` or `1`, so `VariantStats.sum` equals unique converted visitors (`0 <= sum <= n`).
- **Unsupported by Peek Guard binomial analysis:** `sum` (continuous value totals such as revenue),
  `mean` (per-identity numeric averages), `count` (multiple events per visitor), or missing metric
  definitions. Verity preserves raw `n` and `sum` values for display, marks `peek_guard_compatible = False`,
  and refuses to run two-proportion conversion tests on non-occurrence metrics.
- **Missing variants:** If a configured variant is absent from `MetricResult.variants`, Verity keeps
  it `None` (`has_source_stats = False`) rather than coercing it to `0`.
- **Bayesian vs. Frequentist separation:** Flagsmith computes Bayesian `chance_to_win` and credible
  intervals. Verity's Peek Guard computes frequentist one-sided two-proportion z-tests, chi-square
  SRM p-values, and Monte Carlo null A/A stopping-policy false-positive rates. Because Flagsmith's
  API does not store planned sample sizes per arm or interim look counts, Verity reports `UNKNOWN`
  until the operator explicitly supplies their stopping policy.

---

## 4. Known Limitations

1. **Mode 1 REST attribution boundary:** `GET /warehouse-connections/<id>/events/` returns distinct
   event names rather than per-identity SQL rows. Mode 1 Synthetic Canary therefore reports `YELLOW`
   (*"Event ingestion verified; variant-level attribution not verified."*) unless verified via
   computed experiment results (Mode 2) or direct warehouse SQL.
2. **External warehouses untested at runtime:** Only Flagsmith's self-hosted PostgreSQL warehouse
   (`flagsmith_database`) is exercised in automated CI; external ClickHouse, Snowflake, Databricks,
   and BigQuery deployments are not tested in CI.
3. **Single-process session store:** Interactive Live Mode credentials are stored in ephemeral
   in-memory `LiveSessionStore` (`MAX_ACTIVE_SESSIONS = 32`, 2-hour TTL) for single-worker local or
   team deployments, not multi-instance horizontal scaling.
