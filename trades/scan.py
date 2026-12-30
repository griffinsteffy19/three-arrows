"""Looks for the best current trade of each kind and measures it against the rules."""

import logging
from datetime import date

from django.utils import timezone

from . import market, options, rules
from .models import Candidate, Company, Level, Position, Settings, book

log = logging.getLogger(__name__)

WIDTHS = (5, 25)  # narrowest and widest spread considered; the narrowest listed one is used


def check(name, value, limit, ok, required=True):
    return {"name": name, "value": value, "limit": limit, "ok": bool(ok), "required": required}


def passes(found) -> bool:
    return all(item["ok"] for item in found["checks"] if item["required"])


def scan_all():
    rulebook, settings = book(), Settings.load()
    kinds = rulebook.trades.values()
    spread_kinds = [kind for kind in kinds if isinstance(kind, rules.Spread)]
    for symbol in dict.fromkeys(symbol for kind in spread_kinds for symbol in kind.symbols):
        _guard(symbol, lambda: scan_index(symbol, rulebook, settings))
    for kind in kinds:
        if isinstance(kind, rules.Hedge):
            for symbol in kind.symbols:
                _guard(symbol, lambda: _save(kind, symbol, hedge(kind, symbol, settings)))
    company_kinds = [kind for kind in kinds if isinstance(kind, (rules.CashPut, rules.DeepCall))]
    companies = [company for company in Company.objects.filter(is_active=True) if company.target]
    for company in companies if company_kinds else []:
        _guard(company.symbol, lambda: scan_company(company, company_kinds))
    Candidate.objects.filter(kind__in=[kind.key for kind in company_kinds]).exclude(
        symbol__in=[company.symbol for company in companies]
    ).delete()


def _guard(symbol, scan):
    try:
        scan()
    except market.MarketError as exc:
        log.warning("Looking for %s trades: %s", symbol, exc)
    except Exception:  # one symbol's odd data must not stop the others
        log.exception("Looking for %s trades failed", symbol)


def _save(kind, symbol, found):
    if found is None:
        Candidate.objects.filter(kind=kind.key, symbol=symbol).delete()
        return
    qualifies = (
        any(item["ok"] for item in found["checks"]) if isinstance(kind, rules.Hedge) else passes(found)
    )
    Candidate.objects.update_or_create(
        kind=kind.key, symbol=symbol, defaults={"qualifies": qualifies, "data": found}
    )


def scan_index(symbol, rulebook, settings):
    kinds = [k for k in rulebook.trades.values() if isinstance(k, rules.Spread) and symbol in k.symbols]
    quote, own = market.quote(symbol), Level.objects.filter(symbol=symbol).first() or Level()
    floor = own.floor or options.second_floor(quote.price, quote.swing_high, quote.swing_low)
    ceiling = own.ceiling or options.second_ceiling(quote.price, quote.swing_high, quote.swing_low)
    today, longest = timezone.localdate(), max(kind.max_days for kind in kinds)
    chains = [
        market.chain(symbol, day)
        for day in market.expiries(symbol)
        if 0 < (day - today).days <= longest and market.is_monthly(day)
    ]
    for kind in kinds:
        found = []
        for chain in chains:
            if kind.min_days <= chain.days <= kind.max_days:
                if isinstance(kind, rules.Condor):
                    sides = rulebook.trades[kind.put_side], rulebook.trades[kind.call_side]
                    found += condors(kind, *sides, chain, floor, ceiling)
                else:
                    found += spreads(kind, chain, floor if kind.legs == rules.PUTS else ceiling)
        _save(kind, symbol, size(kind, best(kind, found), rulebook, settings))


def spreads(kind, chain, level) -> list[dict]:
    """Every out-of-the-money spread of this kind, measured."""
    is_put = rules.SHORT_PUT in kind.legs
    side = chain.puts if is_put else chain.calls
    found = []
    for short, quote in side.iterrows():
        if (short >= chain.price if is_put else short <= chain.price) or not 0.01 < quote["delta"] < 0.5:
            continue
        widths = [
            abs(short - strike) for strike in side.index if (strike < short) == is_put and strike != short
        ]
        width = min((width for width in widths if WIDTHS[0] <= width <= WIDTHS[1]), default=None)
        if width is None:
            continue
        long = short - width if is_put else short + width
        credit = quote["fair"] - side.at[long, "fair"]
        if 0 < credit < width:
            legs = dict(zip(kind.legs, (float(short), float(long))))
            found.append(
                measure(kind, chain, legs, float(credit), float(width), [(short, quote["delta"])], [level])
            )
    return found


def condors(kind, put_side, call_side, chain, floor, ceiling) -> list[dict]:
    put = best(put_side, spreads(put_side, chain, floor))
    call = best(call_side, spreads(call_side, chain, ceiling))
    if put is None or call is None:
        return []
    shorts = [(put["legs"]["short_put"], put["delta"]), (call["legs"]["short_call"], call["delta"])]
    width = max(put["width"], call["width"])
    legs = put["legs"] | call["legs"]
    return [measure(kind, chain, legs, put["credit"] + call["credit"], width, shorts, [floor, ceiling])]


def measure(kind, chain, legs, credit, width, shorts, levels) -> dict:
    """`shorts` holds (strike, delta) and `levels` the matching second floor or ceiling."""
    risk = width - credit
    delta = max(delta for _, delta in shorts)
    adjusted = min(options.adjusted_otm(chain.price, strike, chain.days) for strike, _ in shorts)
    annual = options.arorc(credit, risk, chain.days)
    kelly = options.kelly(1 - sum(delta for _, delta in shorts), credit, risk, kind.average_loss)
    checks = [
        check("Delta", f"{delta:.2f}", f"{kind.max_delta:.2f} or less", delta <= kind.max_delta),
        check(
            "Adjusted OTM",
            f"{adjusted:.1%}",
            f"{kind.min_adjusted_otm:.0%} or more",
            adjusted >= kind.min_adjusted_otm,
        ),
        check("ARORC", f"{annual:.0%}", f"{kind.min_arorc:.0%} or more", annual >= kind.min_arorc),
        check("Kelly", f"{kelly:.0%}", f"{kind.min_kelly:.0%} or more", kelly >= kind.min_kelly),
    ]
    for (strike, _), level in zip(shorts, levels):
        below = strike < chain.price
        if level is None:
            continue
        limit = level * (1 - kind.level_buffer if below else 1 + kind.level_buffer)
        ok = strike <= limit if below else strike >= limit
        name = "Second floor" if below else "Second ceiling"
        words = f"{'at or below' if below else 'at or above'} {limit:,.0f}"
        checks.append(check(name, f"{strike:g}", words, ok, kind.level_required))
    return {
        "expiry": chain.expiry.isoformat(),
        "days": chain.days,
        "price": chain.price,
        "legs": legs,
        "credit": round(credit, 2),
        "width": width,
        "delta": float(delta),
        "arorc": float(annual),
        "kelly": float(kelly),
        "distance": float(adjusted),
        "checks": checks,
        "facts": [],
    }


def best(kind, found) -> dict | None:
    """Of those that qualify, the one nearest the target return, or furthest from the price where the rule
    has no target. If none does, the one that misses the fewest rules, by the least."""
    if not found:
        return None
    if good := [item for item in found if passes(item)]:
        if kind.target_arorc:
            return min(good, key=lambda item: abs(item["arorc"] - kind.target_arorc))
        return max(good, key=lambda item: item["distance"])
    return min(
        found,
        key=lambda item: (
            sum(not one["ok"] for one in item["checks"] if one["required"]),
            abs(item["arorc"] / kind.min_arorc - 1) + max(item["delta"] / kind.max_delta - 1, 0),
        ),
    )


def size(kind, found, rulebook, settings) -> dict | None:
    if found and settings.bankroll:
        used = sum(position.risk or 0 for position in Position.objects.filter(closed_on=None))
        bankroll = float(settings.bankroll)
        stake = min(
            max(found["kelly"], 0) * max(bankroll - used, 0), bankroll * rulebook.max_bankroll_share - used
        )
        most = max(int(stake / ((found["width"] - found["credit"]) * 100)), 0)
        found["facts"].append(["Most contracts", str(most)])
    return found


def hedge(kind, symbol, settings) -> dict | None:
    """Any one of the checks is enough."""
    quote, vix = market.quote(symbol, full=True), market.quote("^VIX")
    today = timezone.localdate()
    expiry = min(market.expiries(symbol), key=lambda day: abs((day - today).days - kind.days))
    chain = market.chain(symbol, expiry)
    if chain.puts.empty:
        return None
    strike = float(min(chain.puts.index, key=lambda one: abs(one - chain.price * (1 - kind.otm))))
    mark = float(chain.puts.at[strike, "mark"])
    facts = [["Cost of one contract", f"${mark * 100:,.0f}"]]
    if settings.assets and kind.asset_share:
        budget = float(settings.assets) * kind.asset_share
        facts.append([f"Contracts for {kind.asset_share:.0%} of assets", str(int(budget / (mark * 100)))])
    calm = quote.record and vix.price < kind.new_high_vix
    cheap = mark / strike < kind.max_cost
    return {
        "expiry": expiry.isoformat(),
        "days": chain.days,
        "price": chain.price,
        "legs": {rules.LONG_PUT: strike},
        "credit": round(-mark, 2),
        "checks": [
            check(
                f"New high with VIX under {kind.new_high_vix:g}",
                "new high" if quote.record else "no new high",
                f"VIX {vix.price:.1f}",
                calm,
            ),
            check("Cost of the strike", f"{mark / strike:.1%}", f"under {kind.max_cost:.1%}", cheap),
            check("VIX", f"{vix.price:.1f}", f"under {kind.low_vix:g}", vix.price < kind.low_vix),
        ],
        "facts": facts,
    }


def scan_company(company, kinds):
    days = market.expiries(company.symbol)
    for kind in kinds if days else []:
        found = (
            cash_put(kind, company, days)
            if isinstance(kind, rules.CashPut)
            else deep_call(kind, company, max(days))
        )
        _save(kind, company.symbol, found)


def cash_put(kind, company, days: list[date]) -> dict | None:
    today, found = timezone.localdate(), []
    for day in days:
        if not (market.is_monthly(day) and kind.min_days <= (day - today).days <= kind.max_days):
            continue
        chain = market.chain(company.symbol, day)
        puts = chain.puts[(chain.puts.index <= chain.price) & (chain.puts["bid"] > 0)]
        for strike, mark in puts["mark"].items():
            cost, annual = strike - mark, options.arorc(mark, strike - mark, chain.days)
            checks = [
                check(
                    "Cost if put", f"{cost:,.2f}", f"{company.target:,.2f} or less", cost <= company.target
                ),
                check("ARORC", f"{annual:.0%}", f"{kind.min_arorc:.0%} or more", annual >= kind.min_arorc),
            ]
            found.append(
                {
                    "expiry": day.isoformat(),
                    "days": chain.days,
                    "price": chain.price,
                    "legs": {rules.SHORT_PUT: float(strike)},
                    "credit": round(float(mark), 2),
                    "arorc": float(annual),
                    "checks": checks,
                    "facts": [["Cash to set aside", f"${strike * 100:,.0f}"]],
                }
            )
    affordable = [item for item in found if item["checks"][0]["ok"]]
    return max(affordable, key=lambda item: item["arorc"], default=None)


def deep_call(kind, company, expiry: date) -> dict | None:
    chain = market.chain(company.symbol, expiry)
    calls = chain.calls[(chain.calls.index < chain.price) & (chain.calls["bid"] > 0)]
    if calls.empty:
        return None
    strike = float((calls["mark"] - chain.price * kind.cost).abs().idxmin())
    mark = float(calls.at[strike, "mark"])
    return {
        "expiry": expiry.isoformat(),
        "days": chain.days,
        "price": chain.price,
        "legs": {rules.LONG_CALL: strike},
        "credit": round(-mark, 2),
        "checks": [
            check(
                "Share price",
                f"{chain.price:,.2f}",
                f"{company.target:,.2f} or less",
                chain.price <= company.target,
            )
        ],
        "facts": [
            ["Cost against the shares", f"{mark / chain.price:.0%}"],
            ["Break-even", f"{strike + mark:,.2f}"],
        ],
    }
