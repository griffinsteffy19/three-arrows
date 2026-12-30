# Uptime Kuma

Each ticker gets a **Push** monitor: **up means BUY, down means SELL**. Every five minutes the worker reports the last
full signal. Kuma notifies only when the state changes, so you hear about a change of direction and nothing else:

    three green -> mixed -> three green    quiet
    three green -> mixed -> three red      "SPY SELL: all three arrows turned red on ..."

## One monitor per ticker

| Setting | Value | Why |
|---|---|---|
| Monitor type | Push | |
| Friendly name | `SPY arrows` | |
| Heartbeat interval | 86400 (one day) | A short outage then doesn't look like a SELL |
| Retries | **0** | Otherwise a SELL is held back as "pending" |
| Resend notification | **0** | Otherwise it repeats for as long as the SELL lasts |
| Upside down mode | off | |

Copy the push URL into the ticker at `/admin/`, then try it:

```bash
docker compose exec web python manage.py kuma_test SPY down
docker compose exec web python manage.py kuma_test SPY up
```

Within five minutes the real state is restored. A new monitor may notify once with the current signal.

If the app is silent for a whole day, Kuma marks the monitor down with its own "No heartbeat" message. That is an
outage, not a SELL: real signals always start with the ticker and BUY or SELL.

## One monitor for the app

Add an **HTTP(s)** monitor on `/healthz/full/`. It fails when the worker has stopped or a day's prices are more than
six hours late, well before the push monitors would react.
