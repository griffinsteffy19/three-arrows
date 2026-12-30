from django.db import migrations, models

INDEXES = {"SPY": "^GSPC", "QQQ": "^NDX", "VTI": "^W5000", "IWM": "^RUT", "DIA": "^DJI"}


def start_over(apps, schema_editor):
    """The stored days carry the old daily rules. Dropping them, and the record of recent downloads, makes the
    worker fetch everything again as soon as it starts."""
    apps.get_model("arrows", "DailyBar").objects.all().delete()
    apps.get_model("arrows", "FetchRun").objects.all().delete()
    Ticker = apps.get_model("arrows", "Ticker")
    for symbol, index in INDEXES.items():
        Ticker.objects.filter(symbol=symbol).update(index_symbol=index)


class Migration(migrations.Migration):
    dependencies = [("arrows", "0002_default_tickers")]
    # Postgres refuses to alter a table in the transaction that just deleted its rows.
    atomic = False

    operations = [
        migrations.AddField(
            "ticker",
            "index_symbol",
            models.CharField(
                blank=True,
                default="",
                help_text="Yahoo symbol of the index this fund tracks (^GSPC for SPY). Supplies the years before the fund existed.",
                max_length=12,
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            "ticker",
            "own_since",
            models.DateField(
                blank=True, editable=False, help_text="First day with the fund's own prices.", null=True
            ),
        ),
        migrations.RunPython(start_over, migrations.RunPython.noop),
        migrations.RemoveField("dailybar", "macd"),
        migrations.RemoveField("dailybar", "macd_signal"),
        migrations.RemoveField("dailybar", "stoch_d"),
        migrations.AddField("dailybar", "macd_hist", models.FloatField(null=True)),
    ]
