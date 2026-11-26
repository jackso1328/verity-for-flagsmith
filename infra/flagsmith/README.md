# Running Flagsmith for Verity

> **Status: not verified.** The steps below come from Flagsmith's own documentation and compose file.
> They were **not run** in Phase 1 because Docker was unavailable. Verity's root `docker-compose.yml`
> intentionally does not define Flagsmith services for that reason.

## Quick start (Flagsmith database warehouse, for evaluation only)

```bash
curl -o infra/flagsmith/docker-compose.upstream.yml \
  https://raw.githubusercontent.com/Flagsmith/flagsmith/main/docker-compose.yml
docker compose -f infra/flagsmith/docker-compose.upstream.yml up
```

The downloaded file is git-ignored. It sets `EXPERIMENTATION_ENABLED: 'true'` and placeholder secrets
(`DJANGO_SECRET_KEY`, `WAREHOUSE_CREDENTIALS_SECRET`): change them for anything beyond a local trial.

Then:

1. Open <http://localhost:8000> and create the admin account and an organisation.
2. Create a project and an environment; note the **environment key**.
3. In **Environment Settings → Warehouse**, choose **Flagsmith database** and enable it
   (events go to `http://localhost:8000/api/v1/events/`).
4. Create an organisation (Master) API key, or use a user token that administers the environment.
5. Put the values in Verity's `.env` (see `.env.example`) and run `verity check flagsmith`.

The Flagsmith-database option is documented as *"for evaluating experimentation only"* because events
share the database that serves flags. For ClickHouse see `docs/FLAGSMITH_INTEGRATION.md` §6: the stock
compose file does **not** include ClickHouse, Kafka or the ingestion service.
