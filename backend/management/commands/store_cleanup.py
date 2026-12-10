"""Delete Sage Store input, appeal and report image bytes past the 30-day retention; cron daily."""
import json

from django.core.management.base import BaseCommand

from backend import store_runs


class Command(BaseCommand):
    help = 'Remove expired Sage Store files and report contents; ledger rows are kept.'

    def handle(self, *args, **options):
        self.stdout.write(json.dumps({'removed': store_runs.purge_expired()}))
