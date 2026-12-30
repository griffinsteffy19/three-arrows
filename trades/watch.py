"""Checks companies against their price limits and open trades against their exit rules."""

import logging
from datetime import datetime, timedelta

from django.utils import timezone

from arrows import sessions

from . import market, rules
from .models import ABOVE, BELOW, Company, Position

log = logging.getLogger(__name__)

# Once outside a limit, the price has to come back this far inside before it can alert again.
REARM = 0.02
# How long into a session a check may be missing before it is a problem.
LATE = timedelta(hours=1)


def check_all(now: datetime | None = None):
    for item, check in [
        *((company, check_company) for company in Company.objects.filter(is_active=True)),
        *((position, check_position) for position in Position.objects.filter(closed_on=None)),
    ]:
        try:
            check(item, now)
        except market.MarketError as exc:
            log.warning("%s: %s", item._meta.verbose_name, exc)
        except Exception:  # an unforeseen error in one must not leave the other trades unwatched
            log.exception("Checking a %s failed", item._meta.verbose_name)


def check_company(company: Company, now: datetime | None = None):
    company.price = price = market.quote(company.symbol).price
    company.checked_at = now or timezone.now()
    was = company.outside
    if company.floor and price <= company.floor * (1 + REARM * (was == BELOW)):
        company.outside = BELOW
    elif company.ceiling and price >= company.ceiling * (1 - REARM * (was == ABOVE)):
        company.outside = ABOVE
    else:
        company.outside = ""
    if company.outside != was:
        company.outside_since = timezone.localdate(now) if company.outside else None
    # Not the limits: they may have been edited while the price was downloading.
    company.save(update_fields=["price", "checked_at", "outside", "outside_since"])


def check_position(position: Position, now: datetime | None = None):
    if position.is_expired:
        return
    chain = market.chain(position.symbol, position.expiry, now)
    cost, dangers = 0.0, []
    for leg in rules.LEGS:
        strike = getattr(position, leg)
        if strike is None:
            continue
        side = chain.puts if leg.endswith("put") else chain.calls
        if strike not in side.index:
            raise market.MarketError(f"No quote for the {strike:g} strike")
        quote = side.loc[strike]
        cost += quote["fair"] * (1 if leg.startswith("short") else -1)
        if leg.startswith("short") and quote["delta"] == quote["delta"]:  # not NaN
            dangers.append((quote["delta"], quote["prob_otm"]))
    position.price, position.cost_to_close = chain.price, round(cost, 2)
    position.delta, position.prob_otm = max(dangers) if dangers else (None, None)
    position.checked_at = now or timezone.now()
    if not position.alert:
        position.alert = exit_reason(position, timezone.localdate(now))
    position.save(update_fields=["price", "cost_to_close", "delta", "prob_otm", "checked_at", "alert"])


def exit_reason(position: Position, today) -> str:
    """Why the trade needs attention now, or an empty string."""
    rule, price = position.rule, position.price
    last_day = today >= market.last_trading_day(position.symbol, position.expiry)
    if isinstance(rule, rules.Spread):
        close = f"Costs about {position.cost_to_close:.2f} a share to close."
        if position.delta is not None and position.delta >= rule.exit_delta:
            return f"EXIT, delta {position.delta:.2f} has reached {rule.exit_delta:.2f}. {close}"
        if position.prob_otm is not None and position.prob_otm < rule.exit_probability:
            return f"EXIT, chance of expiring worthless is {position.prob_otm:.0%}, under {rule.exit_probability:.0%}. {close}"
        near_put = position.short_put and price < position.short_put * (1 + rule.last_day_margin)
        near_call = position.short_call and price > position.short_call * (1 - rule.last_day_margin)
        if last_day and (near_put or near_call):
            return f"EXIT, last trading day and {price:,.2f} is within {rule.last_day_margin:.0%} of the short strike. {close}"
        return ""
    if isinstance(rule, rules.Hedge):
        vix = market.quote("^VIX")
        # The day's high catches a spike between checks, unless it came before the trade was opened.
        peak = vix.day_high if position.opened_on < today else vix.price
        if peak >= rule.exit_vix:
            return f"EXIT, the VIX reached {peak:.1f}. Worth about {-position.cost_to_close:.2f} a share."
        return "Last trading day." if last_day else ""
    if not last_day:
        return ""
    if position.short_put and price < position.short_put:
        after = f" {rule.after_put}" if rule.after_put else ""
        return (
            f"Expires today at {price:,.2f}, below the put: expect to buy at {position.short_put:g}.{after}"
        )
    if position.short_call and price > position.short_call:
        after = f" {rule.after_call}" if rule.after_call else ""
        return f"Expires today at {price:,.2f}, above the call: expect to sell at {position.short_call:g}.{after}"
    if isinstance(rule, rules.DeepCall) and price > position.long_call:
        return f"Expires today at {price:,.2f}, worth about {-position.cost_to_close:.2f} a share: sell it."
    return f"Expires today at {price:,.2f}, on course to expire worthless."


def problems(now: datetime | None = None) -> list[str]:
    """Checks that aren't happening. Shown without signing in, so nothing here names a trade or company."""
    now = now or timezone.now()
    opened = sessions.open_since(now)
    if opened is None or now - opened < LATE:
        return []
    found = []
    for name, items in (
        ("companies", Company.objects.filter(is_active=True)),
        ("open trades", [item for item in Position.objects.filter(closed_on=None) if not item.is_expired]),
    ):
        late = sum(item.checked_at is None or now - item.checked_at > LATE for item in items)
        if late:
            found.append(f"{late} of {len(items)} {name} not checked in the last hour")
    return found
