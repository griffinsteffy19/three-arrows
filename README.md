# Three Arrows

A small self-hosted dashboard that turns three indicators into buy and sell signals for broad ETFs. It downloads
daily prices by itself after each market close and tells Uptime Kuma when a ticker's signal changes direction.

| Arrow | Green when | Red when |
|---|---|---|
| **SMA** (10) | the close is above it | otherwise |
| **MACD** (8, 17, 9) | above zero and above its signal line | otherwise |
| **Stochastic** (14, 5) | above 80, or between 20 and 80 with %K above %D | below 20, or between with %K at or below %D |

Three green is **BUY**, three red is **SELL**. On mixed days the last full signal stands. The original notes are in
[docs/strategy.md](docs/strategy.md). This is a personal tool, not investment advice.

## Run it locally

```bash
cp .env.example .env     # set DJANGO_SECRET_KEY and POSTGRES_PASSWORD; DOCKER_REGISTRY can be "local"
cp docker-compose.override.yml.example docker-compose.override.yml
docker compose up -d --build
docker compose exec web python manage.py createsuperuser   # for /admin/
```

Open http://localhost:3333. Prices fill in within a minute. Set `DJANGO_DEBUG=True` locally, or the admin login
won't work over plain HTTP.

## How it works

Django and Postgres, with a Huey worker; one app, `arrows/`.

- **`tasks.py`**: every 15 minutes the worker checks whether a finished NYSE session is missing and, only then,
  downloads. That covers the daily update, retries, holidays, new tickers and downtime.
- **`refresh.py`**: each update replaces a ticker's whole history in one transaction, so gaps repair themselves and
  all prices share one dividend adjustment. Bad downloads are rejected and the stored days kept.
- **`indicators.py`**: the arrows, as pure functions.
- **`kuma.py`**: alerts, see [docs/uptime-kuma.md](docs/uptime-kuma.md).
- **`health.py`**: what `/status/` and `/healthz/full/` report.

Tickers are managed in `/admin/`. All other pages are readable without signing in.

| Command | Purpose |
|---|---|
| `./test` | Test suite, as a release runs it; `./test -k name` for some of it |
| `./release patch` | Cut a release ([RELEASE.md](RELEASE.md)) |
| `manage.py update_prices [SYMBOL ...]` | Download now |
| `manage.py kuma_test SYMBOL up\|down` | Send a test state to a monitor |

Deployment: [DEPLOYMENT.md](DEPLOYMENT.md).
