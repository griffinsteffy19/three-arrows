from datetime import timedelta

from django.db import connection
from django.db.models.functions import TruncMonth
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from . import health
from .models import FetchRun, Ticker, WorkerHeartbeat
from .refresh import missing_days
from .signals import current_stance, latest_bar, stance_changes

RANGES = {"5y": ("5 years", 5), "10y": ("10 years", 10), "25y": ("25 years", 25), "max": ("All", None)}
DEFAULT_RANGE = "10y"


def _active(symbol):
    return get_object_or_404(Ticker, symbol=symbol.upper(), is_active=True)


def _monthly(ticker):
    """The monthly chart, newest first: each month's last day, and the current month so far."""
    return ticker.bars.annotate(month=TruncMonth("date")).order_by("-month", "-date").distinct("month")


def arrow_rows():
    return [
        {"ticker": ticker, "bar": latest_bar(ticker), "stance": current_stance(ticker)}
        for ticker in Ticker.objects.filter(is_active=True)
    ]


def arrows(request):
    return render(request, "arrows/arrows.html", {"rows": arrow_rows(), "problems": health.problems()})


def ticker(request, symbol):
    item = _active(symbol)
    changes = stance_changes(item)
    return render(
        request,
        "arrows/ticker.html",
        {
            "ticker": item,
            "bar": latest_bar(item),
            "stance": changes[-1] if changes else None,
            "changes": changes[:-13:-1],
            "recent": _monthly(item)[:12],
            "first": item.bars.order_by("date").first(),
            "ranges": [(key, label) for key, (label, _) in RANGES.items()],
            "default_range": DEFAULT_RANGE,
        },
    )


def ticker_data(request, symbol):
    item = _active(symbol)
    _, years = RANGES.get(request.GET.get("range"), RANGES[DEFAULT_RANGE])
    bars = _monthly(item)
    if years:
        bars = bars.filter(date__gte=timezone.localdate() - timedelta(days=round(365.25 * years)))
    fields = ["date", "close", "sma", "macd_hist", "stoch_k"]
    # "month" has to be selected for the query to sort by it.
    columns = list(zip(*reversed(list(bars.values_list(*fields, "month"))))) or [[] for _ in fields]
    data = {
        name: [round(value, 3) if isinstance(value, float) else value for value in column]
        for name, column in zip(fields, columns)
    }
    month_ends = {(day.year, day.month): day for day in data["date"]}
    data["changes"] = [
        {"date": change.since, "month": month, "signal": change.signal, "close": round(change.close, 3)}
        for change in stance_changes(item)
        if (month := month_ends.get((change.since.year, change.since.month)))
    ]
    return JsonResponse(data)


def status(request):
    rows = []
    for item in Ticker.objects.filter(is_active=True):
        bar = latest_bar(item)
        rows.append(
            {
                "ticker": item,
                "first": item.bars.order_by("date").first(),
                "bar": bar,
                "days": item.bars.count(),
                "missing": missing_days(item),
                "run": item.runs.first(),
            }
        )
    context = {
        "rows": rows,
        "problems": health.problems(),
        "heartbeat": WorkerHeartbeat.objects.filter(pk=1).first(),
        "failures": FetchRun.objects.filter(result=FetchRun.FAILED).select_related("ticker")[:10],
    }
    return render(request, "arrows/status.html", context)


def healthz(request):
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok"})


def healthz_full(request):
    found = health.problems()
    return JsonResponse(
        {"status": "failing" if found else "ok", "problems": found}, status=503 if found else 200
    )
