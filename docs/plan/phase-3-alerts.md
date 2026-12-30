# Phase 3: Uptime Kuma alerts

One **Push monitor per ticker**. All green sends `up`, all red sends `down`, and mixed arrows repeat the last full
alignment. Kuma alerts when a monitor changes state, so each alert means the signal changed direction:

    all green -> mixed -> all green    no alert
    all green -> mixed -> all red      alert: "SPY all red (SELL), close 000.00 on YYYY-MM-DD"

**Limit:** Kuma also marks a push monitor down when pushes stop, which could look like a SELL. So:

- the worker pushes on a steady heartbeat, and the monitor's interval is much longer than that heartbeat
- the message always names the signal; Kuma's own missed-push message doesn't
- a separate HTTP monitor on `/healthz/full/` reports the app, worker or data being unhealthy

- [x] `Ticker.kuma_push_url`, set in `/admin/` and never logged or shown on public pages
- [x] The last full alignment is read from the stored days, so there is no separate state to keep; history never triggers alerts
- [x] Retry failed pushes on the next heartbeat
- [x] `/healthz/full/` fails when prices are stale or the worker has stopped
- [x] `manage.py kuma_test SYMBOL up|down`
- [x] `docs/uptime-kuma.md` with the monitor settings

**Tests:** green to mixed to green, green to mixed to red, first load, Kuma unreachable.

**Done when:** a test push in each direction produces the expected notification from the real Kuma.
Kuma's source (1.23 and 2.0) confirms the rules above; the real-Kuma test push happens in phase 5.
