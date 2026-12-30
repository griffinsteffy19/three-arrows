from django.core.management.base import BaseCommand, CommandError

from arrows import kuma
from arrows.models import Ticker


class Command(BaseCommand):
    help = "Send a test state to a ticker's Uptime Kuma monitor. The next heartbeat restores the real one."

    def add_arguments(self, parser):
        parser.add_argument("symbol")
        parser.add_argument("status", choices=["up", "down"])

    def handle(self, *args, symbol, status, **options):
        ticker = Ticker.objects.filter(symbol=symbol.upper()).first()
        if ticker is None or not ticker.kuma_push_url:
            raise CommandError(f"{symbol.upper()} isn't a ticker with a push URL (set it in /admin/)")
        if not kuma.send(ticker, status, f"TEST from Three Arrows, not a real {ticker} signal"):
            raise CommandError("The push failed; see the log line above")
        self.stdout.write(f"Sent '{status}' to {ticker}'s monitor")
