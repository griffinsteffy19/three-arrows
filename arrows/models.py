from urllib.parse import urlsplit, urlunsplit

from django.core.validators import RegexValidator
from django.db import models

GREEN = "green"
RED = "red"
MIXED = "mixed"
ARROW_CHOICES = [(GREEN, "Green"), (RED, "Red")]
SIGNAL_NAMES = {GREEN: "BUY", RED: "SELL"}


def push_base(url: str) -> str:
    """Kuma shows its URL with sample parameters (?status=up&msg=OK&ping=); only the base is wanted."""
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


class Ticker(models.Model):
    symbol = models.CharField(
        max_length=12,
        unique=True,
        validators=[RegexValidator(r"^[A-Z0-9.\-^=]+$", "Use the Yahoo symbol, in capitals.")],
    )
    name = models.CharField(max_length=120, blank=True)
    is_active = models.BooleanField(
        default=True, help_text="Inactive tickers aren't updated, shown or alerted on."
    )
    index_symbol = models.CharField(
        max_length=12,
        blank=True,
        help_text="Yahoo symbol of the index this fund tracks (^GSPC for SPY). Supplies the years before the fund existed.",
    )
    own_since = models.DateField(
        null=True, blank=True, editable=False, help_text="First day with the fund's own prices."
    )
    position = models.PositiveSmallIntegerField(
        default=100, help_text="Order on the home page, lowest first."
    )
    kuma_push_url = models.URLField(
        "Uptime Kuma push URL",
        max_length=500,
        blank=True,
        help_text="From this ticker's Push monitor (docs/uptime-kuma.md). Anyone who has it can set the monitor's state.",
    )

    class Meta:
        ordering = ["position", "symbol"]

    def __str__(self):
        return self.symbol

    def save(self, *args, **kwargs):
        self.kuma_push_url = push_base(self.kuma_push_url)
        super().save(*args, **kwargs)


class DailyBar(models.Model):
    """One finished trading day, with what the monthly chart showed at its close (indicators.py). All of a
    ticker's rows are replaced together (refresh.py), never patched, so gaps can't build up."""

    ticker = models.ForeignKey(Ticker, on_delete=models.CASCADE, related_name="bars")
    date = models.DateField()
    open = models.FloatField()
    high = models.FloatField()
    low = models.FloatField()
    close = models.FloatField()
    volume = models.BigIntegerField()
    # Empty for the first two years of a ticker's history, until every indicator has enough months behind it.
    sma = models.FloatField(null=True)
    macd_hist = models.FloatField(null=True)
    stoch_k = models.FloatField(null=True)
    sma_arrow = models.CharField(max_length=5, choices=ARROW_CHOICES, blank=True)
    macd_arrow = models.CharField(max_length=5, choices=ARROW_CHOICES, blank=True)
    stoch_arrow = models.CharField(max_length=5, choices=ARROW_CHOICES, blank=True)
    alignment = models.CharField(max_length=5, choices=[*ARROW_CHOICES, (MIXED, "Mixed")], blank=True)

    class Meta:
        ordering = ["date"]
        constraints = [models.UniqueConstraint(fields=["ticker", "date"], name="one_bar_per_day")]

    @property
    def arrows(self):
        return [("SMA", self.sma_arrow), ("MACD", self.macd_arrow), ("Stochastic", self.stoch_arrow)]

    @property
    def signal(self):
        if self.alignment in SIGNAL_NAMES:
            return SIGNAL_NAMES[self.alignment]
        if not self.alignment:
            return ""
        greens = sum(color == GREEN for _, color in self.arrows)
        return "WEAK BUY" if greens == 2 else "WEAK SELL"


class FetchRun(models.Model):
    OK, WAITING, FAILED = "ok", "waiting", "failed"

    ticker = models.ForeignKey(Ticker, on_delete=models.CASCADE, related_name="runs")
    ran_at = models.DateTimeField(auto_now_add=True)
    result = models.CharField(
        max_length=7, choices=[(OK, "Updated"), (WAITING, "Latest day not published yet"), (FAILED, "Failed")]
    )
    detail = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-ran_at"]


class WorkerHeartbeat(models.Model):
    """A single row (pk 1) the worker touches every few minutes, so the web side can tell it is alive."""

    beat_at = models.DateTimeField()
