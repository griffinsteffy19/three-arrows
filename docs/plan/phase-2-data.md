# Phase 2: data and arrows

**Models:** `Ticker`; `DailyBar` (prices, indicators, three arrows, alignment; unique on ticker and date);
`FetchRun` (time, result, error).

**Main idea:** every run downloads each ticker's *full* history (about 8,500 rows for SPY), recalculates everything and
replaces that ticker's rows in one transaction. Gaps repair themselves, all prices share one scale, and MACD
always has full warm-up. There is no separate gap-filling code.

- [x] Port SMA 10, MACD (8, 17, 9) and stochastic (14, 5) as pure functions
- [x] Apply D1 and D2; handle a zero high-low range; no arrows until all indicators have enough history
- [x] Yahoo fetcher with timeout and retries; reject empty, much shorter or stale results and keep the old rows
- [x] Ignore today's bar until the market has closed: Yahoo returns a partial one during the day
- [x] Huey job on weekdays after the close (New York time), with a later retry and a catch-up when the worker starts
- [x] `manage.py update_prices [SYMBOL]` for manual runs
- [x] Gap check against the NYSE calendar after each run, shown on the status page

**Tests:** known values for each indicator, each stochastic zone, a removed week is restored, a failed or short
download changes nothing, a partial bar is ignored, running twice gives the same rows.

**Done when:** an empty database fills itself with no clicks and the gap check is clean for every ticker.
