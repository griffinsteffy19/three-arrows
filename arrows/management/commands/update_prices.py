from django.core.management.base import BaseCommand, CommandError

from arrows.models import FetchRun, Ticker
from arrows.refresh import missing_days, refresh


class Command(BaseCommand):
    help = "Download prices and recalculate arrows now, whether or not an update is due."

    def add_arguments(self, parser):
        parser.add_argument("symbols", nargs="*", help="Default: every active ticker")

    def handle(self, *args, symbols, **options):
        tickers = Ticker.objects.filter(is_active=True)
        if symbols:
            symbols = {symbol.upper() for symbol in symbols}
            tickers = Ticker.objects.filter(symbol__in=symbols)
            if unknown := symbols - {ticker.symbol for ticker in tickers}:
                raise CommandError(f"Not a known ticker: {', '.join(sorted(unknown))}")
        failed = []
        for ticker in tickers:
            run = refresh(ticker)
            self.stdout.write(
                f"{ticker}: {run.get_result_display()} - {run.detail}; {len(missing_days(ticker))} missing days"
            )
            if run.result == FetchRun.FAILED:
                failed.append(ticker.symbol)
        if failed:
            raise CommandError(f"Failed: {', '.join(failed)}")
