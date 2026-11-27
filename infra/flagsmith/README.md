# Running Flagsmith for Verity

> **Live verification status:** Local Docker is not installed on the current development machine, so
> Flagsmith has **not** been run locally here. A manual GitHub Actions workflow
> ([`.github/workflows/flagsmith-live-smoke.yml`](../../.github/workflows/flagsmith-live-smoke.yml))
> is provided to boot a disposable self-hosted Flagsmith instance on `ubuntu-24.04` and run Verity's
> read-only checks against it. Do not treat live integration as verified until that workflow has run
> and succeeded.

## Option A: GitHub Actions disposable smoke test (no local Docker required)

1. Open the repository on GitHub → **Actions** → **Flagsmith Live Integration Smoke**.
2. Click **Run workflow** on branch `main`.
3. Inspect the job logs and **Job Summary**:
   - Upstream Flagsmith `docker-compose.yml` (`postgres`, `migrate-db`, `flagsmith`, `flagsmith-task-processor`) is downloaded at runtime into a temporary directory outside the repo.
   - Disposable credentials are generated at runtime, masked in logs, never persisted, and destroyed with `docker compose down -v` in an `always()` cleanup step.
   - `verity check flagsmith` is expected to report `GREEN` for `flagsmith_configuration`, `flagsmith_api`, and `warehouse_connection`, `YELLOW` (or `GREEN`) for `experiments_readable`, and `UNKNOWN` overall (exit code `3`) because `canary_pipeline` is intentionally not implemented yet.

## Option B: Local machine with Docker

Upstream `https://raw.githubusercontent.com/Flagsmith/flagsmith/main/docker-compose.yml` runs four
services:

- `postgres` (`postgres:15.5-alpine`)
- `migrate-db` (`docker.flagsmith.com/flagsmith/flagsmith:latest`, `migrate`)
- `flagsmith` (`docker.flagsmith.com/flagsmith/flagsmith:latest`, `serve` on port `8000`)
- `flagsmith-task-processor` (`docker.flagsmith.com/flagsmith/flagsmith:latest`, `run-task-processor` on port `8001`)

It sets `EXPERIMENTATION_ENABLED: 'true'` and default placeholder secrets (`DJANGO_SECRET_KEY`,
`WAREHOUSE_CREDENTIALS_SECRET`) — change those before anything beyond an isolated local trial. Note
that despite wording in Flagsmith's self-hosting docs, this stock `docker-compose.yml` does **not**
include ClickHouse, Kafka, or `ingestion-server`.

```bash
curl -fsSL -o infra/flagsmith/docker-compose.upstream.yml \
  https://raw.githubusercontent.com/Flagsmith/flagsmith/main/docker-compose.yml
docker compose -f infra/flagsmith/docker-compose.upstream.yml up -d
```

Wait until `http://localhost:8000/health/liveness/` returns HTTP `200` and `migrate-db` exits `0`.
Then either follow Flagsmith's
[Run Locally with a Coding Agent](https://docs.flagsmith.com/getting-started/run-locally-with-a-coding-agent)
API bootstrap or use the dashboard at <http://localhost:8000>:

1. Create the initial admin account, an organisation, a project, and a `Development` environment.
2. Connect the **Flagsmith database** warehouse (`Environment Settings → Warehouse → Flagsmith database`,
   or `POST /api/v1/environments/<environment key>/warehouse-connections/` with
   `{"warehouse_type": "postgres", "config": {"source": "flagsmith_database"}}`).
   - **Evaluation only:** Events share Flagsmith's PostgreSQL database and can slow flag serving;
     for production, connect a dedicated external warehouse.
3. Create an admin Master API key (`Organisation Settings → API Keys`).
4. Populate Verity's git-ignored `.env` from `.env.example` and run `verity check flagsmith`.
5. Tear down with `docker compose -f infra/flagsmith/docker-compose.upstream.yml down -v`.
