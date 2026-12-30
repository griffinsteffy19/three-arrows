# The rules file

The app ships with the machinery only. Which trades exist, their numbers, the tickers and the companies come from one
JSON file, uploaded under **Trades > Rules**. It is stored in the database, behind the admin login, and can be downloaded
again there. Keep your own copy outside this repository. [example-rules.json](example-rules.json) shows every kind of
entry with made-up numbers; the tests use it.

Uploading replaces all trades and zones. Tickers and companies in the file are added or updated, and the others stay as
they are. A file with a mistake is refused with the reason and changes nothing, and so is one that drops a kind of
trade you still have open. Push URLs, the bankroll and your own floors and ceilings are set in `/admin/`, not here.

All shares are fractions (0.25 is 25%), and every section is optional.

| Section | Holds |
|---|---|
| `tickers` | `symbol`, `name`, `index_symbol` (supplies the years before the fund existed), in display order |
| `companies` | `symbol`, `name`, `floor`, `ceiling`, `sticker_price`, `buy_price` |
| `zones` | bands of price against the sticker price, lowest first: `up_to`, `name`, `fits` (leave `up_to` out of the last) |
| `max_bankroll_share` | the most of the bankroll all spreads together may risk |
| `buy_share` | the buy price as a share of the sticker price, for companies without their own |
| `trades` | see below |

## Trades

Each has a `type`, a unique `key`, a `name`, and optionally `about`. Keep a key once you have recorded trades under it.

**`spread`**, a credit spread on an index. Monthly expirations are searched every hour while the market is open.

| Setting | Meaning |
|---|---|
| `symbols` | Yahoo index symbols, such as `^RUT` |
| `legs` | `["short_put", "long_put"]` or `["short_call", "long_call"]` |
| `min_days`, `max_days` | to expiry |
| `max_delta` | of the option sold |
| `min_adjusted_otm` | distance from the price / (days / 45) |
| `min_arorc`, `target_arorc` | annualized return on risk: premium / risk x 365 / days. With a target the nearest one is picked, without it the spread furthest from the price |
| `min_kelly`, `average_loss` | W - (1 - W) / R, where W = 1 - delta and R = premium / (risk x average loss) |
| `level_buffer`, `level_required` | how far past the second floor or ceiling the strike belongs, and whether that is a must or advice |
| `exit_delta`, `exit_probability` | alert when delta rises to the one, or the chance of expiring worthless falls below the other |
| `last_day_margin` | on the last trading day, alert when the price is this close to the option sold |

**`condor`** has the same settings without `legs`, plus `put_side` and `call_side`: the keys of the two spreads.

**`hedge`**, a long-dated put: `symbols`, `days` to expiry, `otm` below the price, `exit_vix`, and optionally
`asset_share` for sizing. It qualifies on any one of: a new high with the VIX under `new_high_vix`, the VIX under
`low_vix`, or a cost under `max_cost` of the strike.

**`cash_put`**, on each company with a buy price: `min_days`, `max_days`, `min_arorc` (on strike - premium). The strike less
the premium has to be at or below the buy price.

**`deep_call`**, on the same companies: the longest-dated call costing about `cost` of the share price.

**`manual`**, recorded by hand and watched until it expires: `legs`, `needs_stock`, and `after_put` and `after_call`, what
the last day's alert should say to do next. `symbols` limits it to some; without it any company fits.

## How the numbers are found

- **Quotes** come from Yahoo, up to 15 minutes late. Use the app to notice things and your broker to decide.
- **Floors and ceilings** are Fibonacci levels between the last six months' high and low.
- **Premiums** of spreads are read off a smooth volatility curve through all quotes, because rounding distorts a narrow
  spread.
- **The last trading day** of monthly index options is the day before they expire.
