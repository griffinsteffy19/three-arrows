# Three Arrows rebuild: master plan

Status: **live; phases 6-8 built for v0.3.0**. Last updated 2026-12-30.

## Goal

Rebuild Three Arrows as a small Django app in Trainyard's style. It pulls prices by itself every trading day,
shows the arrows on a simple page, and tells Uptime Kuma when a ticker goes all green or all red.
Releases work like Trainyard's: `./release` on the Mac, then Restruo/Portainer updates the remote.

## Decisions

| # | Question | Proposed | Status |
|---|---|---|---|
| D1 | Which bars drive the arrows and alerts? | The monthly chart, as in Rule One, read at each day's close (first: daily bars) | changed 2026-12-30 |
| D2 | What does the stochastic arrow do below 20? | Red (see finding 1) | accepted 2026-12-30 |
| D7 | How often may arrows alert? | At most once a week on average. Daily checks average 0.2 a week for all five tickers | accepted 2026-12-30 |
| D8 | Where do years before a fund existed come from? | The index it tracks, scaled to the fund | accepted 2026-12-30 |
| D9 | Where do trade rules live? | In a JSON file the owner uploads; this public repo holds none of them | accepted 2026-12-30 |
| D3 | Which tickers? | SPY, QQQ, VTI, IWM, DIA; editable in `/admin/` | accepted 2026-12-30 |
| D4 | When does an alert go out? | When a ticker reaches the *opposite* full alignment (see phase 3) | accepted 2026-12-30 |
| D5 | Start over or refactor? | Start over; carry over the indicator math only | accepted 2026-12-30 |
| D6 | Stack | Django 5.2, Postgres 16, Huey worker, plain templates (same as Trainyard) | accepted 2026-12-30 |

## Findings in the old Streamlit app

1. **The stochastic arrow can never be red below 20.** `indicators.py` compares *share volume* to 20,000 and
   80,000. The notes' "> 20" and "< 80" look like stochastic levels. ETF volume is in the millions, so below 20 is
   always green, which blocks "all red" in the sharpest drops. SPY has 1,288 all-red days as coded and 2,361 with D2.
2. **Refreshing damages data.** Each refresh recalculates only the last 50 days. The first 13 rows of that window
   lose their signals, and MACD is wrong until it warms up. The local DB has 125 DIA days (2025-08 to 2026-04)
   and 13 SPY days with prices but no signal.
3. **Prices are on mixed scales.** Yahoo's prices are dividend-adjusted as of the download date, and old rows are
   never updated. Filling a gap joins two scales. Stored SPY for 2025-09-24 is 661.10; the adjusted value is now 651.92.
4. **Nothing runs on a schedule.** Data only moves when someone clicks a button.
5. The database file is committed to git, and there are no tests.

Yahoo returned full history to 2026-12-30 for all five tickers, so no old data has to be migrated.

### How often would it alert? (SPY, D2 applied)

| Bars | Every new alignment, per year | Changes of direction, per year |
|---|---|---|
| Daily | 42.5 | 20.8 |
| Weekly | 8.8 | 5.1 |
| Monthly | 1.5 | 0.7 |

The strategy note says "Monthly Timeline"; daily was chosen first because it matched the old app, then replaced (phase 6).

## Phases

| Phase | Result | Plan | Status |
|---|---|---|---|
| 1 | Django skeleton with Trainyard's Docker, `./test` and `./release` | [phase-1](phase-1-foundation.md) | built |
| 2 | Automatic daily data, no gaps, tested arrows | [phase-2](phase-2-data.md) | built |
| 3 | Uptime Kuma alerts | [phase-3](phase-3-alerts.md) | built |
| 4 | Web interface | [phase-4](phase-4-web.md) | built |
| 5 | First release and remote cutover | [phase-5](phase-5-cutover.md) | done |
| 6 | Monthly Rule One arrows, history back to 1927 | [phase-6](phase-6-monthly-arrows.md) | built |
| 7 | Option trades from an uploaded rules file: find, record, exit alerts | [phase-7](phase-7-trades.md) | built |
| 8 | Company floor and ceiling alerts | [phase-8](phase-8-companies.md) | built |

Phases run in order. Each ends with `./test` passing, a commit, and its status updated here.
Pushing, releasing and touching the remote wait for the owner's go-ahead.

## Out of scope

Placing trades, broker links, backtesting (Yahoo has no past option prices), user accounts beyond one admin.
