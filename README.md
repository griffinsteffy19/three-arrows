# Three Arrows

A small self-hosted dashboard for three jobs, each with alerts through Uptime Kuma:

- **Arrows:** buy and sell signals for broad ETFs, from three indicators on the monthly chart.
- **Trades:** option trades by your own rules: the best one of each kind now, and exit alerts for the ones you have on.
- **Companies:** a price floor and ceiling per company.

The first page sums up all three, with anything that needs you at the top. It downloads everything by itself. Arrows update after each market close; trades and companies are checked every 15
minutes while the market is open.

| Arrow | Green when | Red when |
|---|---|---|
| **SMA** (10 months) | the close is above it | otherwise |
| **MACD** (8, 17, 9) | its histogram is above zero | otherwise |
| **Slow stochastic** (14, slowed by 3) | above 80 | below 20 |

Between 20 and 80 the stochastic goes along with the other two. If they disagree, it follows its own direction.
The current month counts as it stands at each day's close.

Three green is **BUY**, three red is **SELL**. On mixed days the last full signal stands. The original notes are in
[docs/strategy.md](docs/strategy.md); the rules for trades come from a JSON file you upload
([docs/config.md](docs/config.md)). This is a personal tool, not investment advice.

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

Django and Postgres, with a Huey worker; two apps, `arrows/` and `trades/`.

- **`tasks.py`**: every 15 minutes the worker checks whether a finished NYSE session is missing and, only then,
  downloads. That covers the daily update, retries, holidays, new tickers and downtime.
- **`refresh.py`**: each update replaces a ticker's whole history in one transaction, so gaps repair
  themselves. The index a fund tracks supplies the years before the fund existed (SPY reaches back to 1927). Bad downloads are rejected and the stored days kept.
- **`indicators.py`**: the arrows, as pure functions.
- **`trades/rules.py`**: what the rules file may contain, and its checks. `scan.py` looks for trades, `watch.py` checks open ones and
  companies, `alerts.py` reports them, `market.py` reads quotes and `options.py` has the formulas.
- **`kuma.py`**: alerts, see [docs/uptime-kuma.md](docs/uptime-kuma.md).
- **`health.py`**: what `/status/` and `/healthz/full/` report.

Tickers, push URLs and trade settings are managed in `/admin/`. Trades and companies need that login too; the arrows
and status pages are readable without it.

| Command | Purpose |
|---|---|
| `./test` | Test suite, as a release runs it; `./test -k name` for some of it |
| `./release patch` | Cut a release ([RELEASE.md](RELEASE.md)) |
| `manage.py update_prices [SYMBOL ...]` | Download now |
| `manage.py kuma_test NAME up\|down` | Send a test state to a monitor |

Deployment: [DEPLOYMENT.md](DEPLOYMENT.md).
