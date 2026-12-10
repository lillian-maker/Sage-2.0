"""Launch-notice dispatch for Sage Store; dry-run by default, never prints identifiers."""
import json

from django.core.management.base import BaseCommand, CommandError

from backend.models import StoreWorkflow
from backend.store import run_launch_notices


class Command(BaseCommand):
    help = 'Dry-run Sage Store launch notices; --send delivers only via approved channels.'

    def add_arguments(self, parser):
        parser.add_argument('slug')
        parser.add_argument('--send', action='store_true')

    def handle(self, *args, **options):
        workflow = StoreWorkflow.objects.filter(pk=options['slug']).first()
        if workflow is None:
            raise CommandError('WORKFLOW_NOT_FOUND')
        if options['send'] and workflow.status != 'listed':
            raise CommandError('WORKFLOW_NOT_LISTED')
        counts = run_launch_notices(workflow, send=options['send'])
        self.stdout.write(json.dumps({'mode': 'send' if options['send'] else 'dry-run',
                                      'workflow': workflow.slug, **counts}))
