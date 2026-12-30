"""Reports a whole list of possible alerts through one Uptime Kuma push monitor.

The monitor is up while nothing needs attention and down while something does. Kuma only notifies on a change,
so a second alert on a monitor that is already down first brings it up for a moment. Repeating the state on
every heartbeat is quiet, and retries any push that failed."""

from arrows import kuma

from .models import Company, Monitor, Position


def report(monitor: Monitor, active: dict[str, str], calm: str) -> bool | None:
    """`active` maps each alert's lasting key to its message."""
    if not monitor.kuma_push_url:
        return None
    new = [key for key in active if key not in monitor.reported]
    if new and monitor.reported:
        if not kuma.send(monitor.kuma_push_url, monitor.key, "up", "New alert coming"):
            return False
    ordered = new + [key for key in active if key not in new]
    message = " | ".join(active[key] for key in ordered) or calm
    if not kuma.send(monitor.kuma_push_url, monitor.key, "down" if active else "up", message):
        return False
    if monitor.reported != list(active):
        monitor.reported = list(active)
        monitor.save(update_fields=["reported"])
    return True


def company_message(company: Company) -> str:
    limit, name = (company.floor, "floor") if company.outside == "below" else (company.ceiling, "ceiling")
    title = f"{company.symbol} ({company.name})" if company.name else company.symbol
    text = f"{title} {company.price:,.2f} is {company.outside} your {name} of {limit:,.2f}"
    text += f" ({abs(company.price / limit - 1):.1%})"
    if zone := company.zone:
        text += f". {zone['name']}: {company.price / company.sticker_price:.0%} of the {company.sticker_price:,.2f} sticker"
    return text


def push_all():
    monitors = {monitor.key: monitor for monitor in Monitor.objects.all()}
    trades = [position for position in Position.objects.filter(closed_on=None) if not position.is_expired]
    report(
        monitors[Monitor.TRADES],
        {str(position.pk): f"{position}: {position.alert}" for position in trades if position.alert},
        f"Nothing to do. Open trades: {len(trades)}",
    )
    companies = Company.objects.filter(is_active=True)
    report(
        monitors[Monitor.COMPANIES],
        {
            f"{company.symbol} {company.outside}": company_message(company)
            for company in companies
            if company.outside
        },
        f"Every company is inside its limits. Watching {len(companies)}",
    )
