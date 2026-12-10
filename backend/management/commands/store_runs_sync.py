"""Advance unattended Sage Store runs (submit, queue retry, progress, results, settlement); cron every minute."""
import json

from django.core.management.base import BaseCommand

from backend import store_runs


class Command(BaseCommand):
    help = 'Advance due Sage Store runs once; safe to overlap with page refreshes.'

    def add_arguments(self, parser):
        parser.add_argument('--limit', type=int, default=50)

    def handle(self, *args, **options):
        count = store_runs.sync_due(max(1, min(options['limit'], 500)))
        self.stdout.write(json.dumps({'advanced': count}))
