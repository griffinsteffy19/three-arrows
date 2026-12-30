from huey.contrib.djhuey import db_periodic_task

from arrows import sessions
from huey import crontab

from . import alerts, scan, watch
from .models import Candidate


@db_periodic_task(crontab(minute="*/15"))
def check_trades():
    """Quotes only move during a session.."""
    if sessions.open_since():
        watch.check_all()
        alerts.push_all()
        if not Candidate.objects.exists():  # a rules file was just uploaded
            scan.scan_all()


@db_periodic_task(crontab(minute="50"))
def look_for_trades():
    if sessions.open_since():
        scan.scan_all()


@db_periodic_task(crontab(minute="*/5"))
def repeat_alerts():
    alerts.push_all()
