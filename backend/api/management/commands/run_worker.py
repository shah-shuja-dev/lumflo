"""The worker process: poll for QUEUED runs and execute them one at a time, so
inference never blocks the API (plan s4.1).

ponytail: DB-polled queue, one run at a time. Swap to Redis/Celery only if
concurrent runs ever matter; for a single-user local box this is enough.
"""
import time

from django.core.management.base import BaseCommand

from api.models import Run
from api.runner import execute_run


class Command(BaseCommand):
    help = "Run queued workflows until interrupted."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true",
                            help="drain the queue, then exit (tests/CI)")
        parser.add_argument("--poll", type=float, default=1.0,
                            help="seconds between polls when idle")

    def handle(self, *args, **opts):
        self.stdout.write("lumflo worker: polling for queued runs")
        while True:
            run = (Run.objects.filter(status=Run.QUEUED)
                   .order_by("created_at").first())
            if run:
                self.stdout.write(f"run #{run.pk}: starting")
                r = execute_run(run.pk)
                self.stdout.write(
                    f"run #{run.pk}: {r.status} ({r.frames} frames, "
                    f"{r.dropped} dropped, {r.records_count} records)")
                continue
            if opts["once"]:
                break
            time.sleep(opts["poll"])
