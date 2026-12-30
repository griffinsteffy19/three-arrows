from datetime import date

from django.core.validators import MinValueValidator, RegexValidator
from django.db import models, transaction
from django.utils import timezone

from arrows.models import Ticker, push_base

from . import market, rules

SYMBOL = RegexValidator(r"^[A-Z0-9.\-^=]+$", "Use the Yahoo symbol, in capitals.")
BELOW, ABOVE = "below", "above"


def label(symbol, strikes, expiry) -> str:
    strikes = "/".join(f"{strike:g}" for strike in strikes if strike is not None)
    return f"{symbol.lstrip('^')} {strikes}, {expiry:%b} {expiry.day} {expiry.year}"


class Settings(models.Model):
    """A single row (pk 1), edited in /admin/."""

    bankroll = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Money set aside for spreads. Sizes them.",
    )
    assets = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="The whole portfolio. Sizes the hedge.",
    )

    class Meta:
        verbose_name_plural = "settings"

    def __str__(self):
        return "Trade settings"

    @classmethod
    def load(cls):
        return cls.objects.get_or_create(pk=1)[0]


class RulesFile(models.Model):
    """The uploaded rules, a single row (pk 1). Read through book(), written through install()."""

    data = models.JSONField()
    name = models.CharField(max_length=200)
    uploaded_at = models.DateTimeField(auto_now=True)


def book() -> rules.Book:
    stored = RulesFile.objects.filter(pk=1).first()
    return rules.parse(stored.data) if stored else rules.Book()


def install(data, name: str) -> rules.Book:
    """Checks and applies a rules file. Trades and zones are replaced; listed tickers and companies are added
    or updated, and ones that aren't listed are left alone."""
    new = rules.parse(data)
    for position in Position.objects.filter(closed_on=None):
        kind = new.trades.get(position.kind)
        if kind is None or any(
            (getattr(position, leg) is not None) != (leg in kind.legs) for leg in rules.LEGS
        ):
            raise rules.RulesError(
                f"You have an open {position.rule.name} trade, which this file doesn't cover"
            )
    with transaction.atomic():
        RulesFile.objects.update_or_create(pk=1, defaults={"data": data, "name": name[:200]})
        # Only what the file states, so limits edited on the page survive a file that leaves them out.
        for place, entry in enumerate(data.get("tickers", []), start=1):
            Ticker.objects.update_or_create(symbol=entry["symbol"], defaults=entry | {"position": place * 10})
        for entry in data.get("companies", []):
            Company.objects.update_or_create(symbol=entry["symbol"], defaults=entry)
        Candidate.objects.all().delete()
    return new


class Level(models.Model):
    """The owner's own second floor or ceiling for an index, in place of the automatic one."""

    symbol = models.CharField(max_length=12, unique=True, validators=[SYMBOL])
    floor = models.FloatField("Second floor", null=True, blank=True)
    ceiling = models.FloatField("Second ceiling", null=True, blank=True)

    def __str__(self):
        return self.symbol


class Monitor(models.Model):
    """An Uptime Kuma push monitor that covers many things at once (alerts.py)."""

    TRADES, COMPANIES = "trades", "companies"

    key = models.CharField(max_length=20, unique=True, editable=False)
    kuma_push_url = models.URLField(
        "Uptime Kuma push URL",
        max_length=500,
        blank=True,
        help_text="From the Push monitor (docs/uptime-kuma.md).",
    )
    reported = models.JSONField(default=list, editable=False)  # the alerts Kuma has been told about

    def __str__(self):
        return self.key

    def save(self, *args, **kwargs):
        self.kuma_push_url = push_base(self.kuma_push_url)
        super().save(*args, **kwargs)


class Company(models.Model):
    symbol = models.CharField(max_length=12, unique=True, validators=[SYMBOL])
    name = models.CharField(max_length=120, blank=True)
    floor = models.FloatField(
        null=True, blank=True, validators=[MinValueValidator(0)], help_text="Alert at or below this price."
    )
    ceiling = models.FloatField(
        null=True, blank=True, validators=[MinValueValidator(0)], help_text="Alert at or above this price."
    )
    sticker_price = models.FloatField(
        null=True,
        blank=True,
        validators=[MinValueValidator(0.01)],
        help_text="What it is worth. Sets the trading zone.",
    )
    buy_price = models.FloatField(
        null=True,
        blank=True,
        validators=[MinValueValidator(0.01)],
        help_text="Used to find puts to sell. Left empty, a share of the sticker price.",
    )
    is_active = models.BooleanField("Watch", default=True)
    price = models.FloatField(null=True, editable=False)
    checked_at = models.DateTimeField(null=True, editable=False)
    outside = models.CharField(max_length=5, blank=True, editable=False)
    outside_since = models.DateField(null=True, editable=False)

    class Meta:
        ordering = ["symbol"]
        verbose_name_plural = "companies"

    def __str__(self):
        return self.symbol

    @property
    def target(self):
        return self.buy_price or (self.sticker_price and self.sticker_price * book().buy_share)

    @property
    def nearest_limit(self):
        """(how far the price has to move, "floor" or "ceiling") for the closer limit it hasn't passed."""
        gaps = []
        if self.price and self.floor and self.price > self.floor:
            gaps.append((1 - self.floor / self.price, "floor"))
        if self.price and self.ceiling and self.price < self.ceiling:
            gaps.append((self.ceiling / self.price - 1, "ceiling"))
        if gaps:
            gap, name = min(gaps)
            return {"percent": gap * 100, "name": name}

    @property
    def zone(self):
        if self.price and self.sticker_price:
            if found := book().zone(self.price, self.sticker_price):
                number, zone = found
                return {"number": number, "name": zone.name, "fits": zone.fits}


class Position(models.Model):
    """A trade the owner has on, or had. Prices are per share; money paid out is negative."""

    kind = models.CharField(max_length=20)  # a key from the rules file
    symbol = models.CharField(max_length=12, validators=[SYMBOL])
    expiry = models.DateField()
    short_put = models.FloatField(null=True, blank=True)
    long_put = models.FloatField(null=True, blank=True)
    short_call = models.FloatField(null=True, blank=True)
    long_call = models.FloatField(null=True, blank=True)
    credit = models.FloatField()
    contracts = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    stock_cost = models.FloatField("Cost per share of the 100 shares", null=True, blank=True)
    opened_on = models.DateField(default=timezone.localdate)
    note = models.TextField(blank=True)
    closed_on = models.DateField(null=True, blank=True)
    closing_cost = models.FloatField(null=True, blank=True)
    # From the last check.
    price = models.FloatField(null=True, editable=False)
    cost_to_close = models.FloatField(null=True, editable=False)
    delta = models.FloatField(null=True, editable=False)  # of the short strike in more danger
    prob_otm = models.FloatField(null=True, editable=False)
    checked_at = models.DateTimeField(null=True, editable=False)
    # Set when an exit rule fires and kept until the trade is closed, even if the price recovers.
    alert = models.CharField(
        max_length=300,
        blank=True,
        help_text="Clear this to silence the alert; it returns if the rule still holds.",
    )

    class Meta:
        ordering = ["closed_on", "expiry", "pk"]

    def __str__(self):
        return f"{self.rule.name} {self.label}"

    @property
    def rule(self):
        return book().trades.get(self.kind) or rules.Kind(key=self.kind, name=self.kind)

    @property
    def label(self):
        return label(self.symbol, [getattr(self, leg) for leg in rules.LEGS], self.expiry)

    @property
    def is_open(self):
        return self.closed_on is None

    @property
    def is_expired(self):
        return self.is_open and market.last_trading_day(self.symbol, self.expiry) < timezone.localdate()

    @property
    def shares(self):
        return 100 * self.contracts

    @property
    def risk(self):
        """What an index spread can lose, in dollars. None for other trades."""
        if not isinstance(self.rule, rules.Spread):
            return None
        widths = [
            abs(getattr(self, short) - getattr(self, long))
            for short, long in (rules.PUTS, rules.CALLS)
            if getattr(self, short) is not None
        ]
        return (max(widths) - self.credit) * self.shares

    @property
    def profit(self):
        """Of the options alone, in dollars: final once closed, otherwise as of the last check."""
        cost = self.cost_to_close if self.is_open else self.closing_cost
        return None if cost is None else (self.credit - cost) * self.shares

    @property
    def dollars(self):
        return abs(self.profit)


class Candidate(models.Model):
    """The best trade of a kind at the last scan, whether or not it meets the rules."""

    kind = models.CharField(max_length=20)
    symbol = models.CharField(max_length=12)
    found_at = models.DateTimeField(auto_now=True)
    qualifies = models.BooleanField()
    data = models.JSONField()  # expiry, legs, credit, checks, facts: scan.py

    class Meta:
        constraints = [models.UniqueConstraint(fields=["kind", "symbol"], name="one_candidate_per_kind")]

    @property
    def rule(self):
        return book().trades.get(self.kind) or rules.Kind(key=self.kind, name=self.kind)

    @property
    def label(self):
        legs = [self.data["legs"].get(leg) for leg in rules.LEGS]
        return label(self.symbol, legs, date.fromisoformat(self.data["expiry"]))

    @property
    def money(self):
        return abs(self.data["credit"])
