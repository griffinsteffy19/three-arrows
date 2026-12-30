from django.core.management.base import BaseCommand, CommandError

from arrows import kuma
from arrows.models import Ticker
from trades.models import Monitor


class Command(BaseCommand):
    help = "Send a test state to an Uptime Kuma monitor. The next heartbeat restores the real one."

    def add_arguments(self, parser):
        parser.add_argument("name", help="A ticker, or 'trades' or 'companies'")
        parser.add_argument("status", choices=["up", "down"])

    def handle(self, *args, name, status, **options):
        target = (
            Monitor.objects.filter(key=name.lower()).first()
            or Ticker.objects.filter(symbol=name.upper()).first()
        )
        if target is None or not target.kuma_push_url:
            raise CommandError(f"{name} has no push URL (set it in /admin/)")
        if not kuma.send(
            target.kuma_push_url, str(target), status, f"TEST from Three Arrows, not a real {target} alert"
        ):
            raise CommandError("The push failed; see the log line above")
        self.stdout.write(f"Sent '{status}' to the {target} monitor")
