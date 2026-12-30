from datetime import timedelta

from django.db import connection
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from . import health
from .models import FetchRun, Ticker, WorkerHeartbeat
from .refresh import missing_days
from .signals import latest_bar, stance_changes

RANGES = {"3m": ("3 months", 91), "1y": ("1 year", 365), "5y": ("5 years", 1826), "max": ("All", None)}
DEFAULT_RANGE = "1y"


def _active(symbol):
    return get_object_or_404(Ticker, symbol=symbol.upper(), is_active=True)


def home(request):
    rows = []
    for ticker in Ticker.objects.filter(is_active=True):
        changes = stance_changes(ticker)
        rows.append({"ticker": ticker, "bar": latest_bar(ticker), "stance": changes[-1] if changes else None})
    return render(request, "arrows/home.html", {"rows": rows, "problems": health.problems()})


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
            "recent": item.bars.order_by("-date")[:15],
            "ranges": [(key, label) for key, (label, _) in RANGES.items()],
            "default_range": DEFAULT_RANGE,
        },
    )


def ticker_data(request, symbol):
    item = _active(symbol)
    _, days = RANGES.get(request.GET.get("range"), RANGES[DEFAULT_RANGE])
    bars = item.bars.order_by("date")
    if days:
        bars = bars.filter(date__gte=timezone.localdate() - timedelta(days=days))
    fields = ["date", "close", "sma", "macd", "macd_signal", "stoch_k", "stoch_d", "alignment"]
    columns = list(zip(*bars.values_list(*fields))) or [[] for _ in fields]
    data = {
        name: [round(value, 3) if isinstance(value, float) else value for value in column]
        for name, column in zip(fields, columns)
    }
    first = data["date"][0] if data["date"] else None
    data["changes"] = [
        {"date": change.since, "signal": change.signal, "close": round(change.close, 3)}
        for change in stance_changes(item)
        if first and change.since >= first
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
