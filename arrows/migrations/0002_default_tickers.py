from django.db import migrations

TICKERS = [
    ("SPY", "S&P 500"),
    ("QQQ", "Nasdaq-100"),
    ("VTI", "Total US stock market"),
    ("IWM", "Russell 2000"),
    ("DIA", "Dow Jones Industrial Average"),
]


def add(apps, schema_editor):
    Ticker = apps.get_model("arrows", "Ticker")
    for position, (symbol, name) in enumerate(TICKERS, start=1):
        Ticker.objects.get_or_create(symbol=symbol, defaults={"name": name, "position": position * 10})


class Migration(migrations.Migration):
    dependencies = [("arrows", "0001_initial")]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
