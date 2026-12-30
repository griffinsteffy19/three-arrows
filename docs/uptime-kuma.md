# Uptime Kuma

## Arrows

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

## Trades and companies

Two more **Push** monitors with the same settings, named `Trades` and `Companies`. Each covers everything of its kind.
Copy their push URLs into `/admin/` under **Monitors**; `kuma_test trades down` and `kuma_test companies down` try them.

**Up means nothing to do, down means something needs you**, and the message says what:

    KO (Coca-Cola) 59.40 is below your floor of 60.00 (1.0%). Undervalued: 59% of the 100.00 sticker
    Example put spread RUT 2360/2350, Feb 19 2027: EXIT, delta 0.46 has reached 0.45. Costs about 2.04 a share to close.

- Several alerts at once share one message, newest first. A new one on a monitor that is already down sends a short
  "New alert coming" up message before it, because Kuma only notifies on a change.
- A company alerts again only after its price has come 2% back inside the limit.
- An exit alert stays until the trade is closed on the Trades page, even if the price recovers.

Kuma passes the message on unchanged. In Home Assistant it is part of the notification's text.

## If the app goes quiet

If the app is silent for a whole day, Kuma marks the monitor down with its own "No heartbeat" message. That is an
outage, not an alert: real ones always name the ticker or trade.

## One monitor for the app

Add an **HTTP(s)** monitor on `/healthz/full/`. It fails when the worker has stopped or a day's prices are more than
six hours late, or when trades and companies haven't been checked for an hour of market time, well before the push monitors would react.
