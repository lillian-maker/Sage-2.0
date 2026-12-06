"""Operator-only workflow status changes; no admin UI or API writes."""
import json

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from backend import store_catalog
from backend.models import StoreWorkflow, StoreWorkflowAudit


class Command(BaseCommand):
    help = 'Change a Sage Store workflow status; without --confirm only prints the change.'

    def add_arguments(self, parser):
        parser.add_argument('slug')
        parser.add_argument('status', choices=('preparing', 'listed'))
        parser.add_argument('--operator', required=True)
        parser.add_argument('--reason', required=True)
        parser.add_argument('--confirm', action='store_true')

    def handle(self, *args, **options):
        workflow = StoreWorkflow.objects.filter(pk=options['slug']).first()
        if workflow is None:
            raise CommandError('WORKFLOW_NOT_FOUND')
        operator = options['operator'].strip()
        reason = options['reason'].strip()
        if not operator or not reason or len(operator) > 120 or len(reason) > 500:
            raise CommandError('INVALID_ARGUMENT')
        if workflow.status == options['status']:
            self.stdout.write(json.dumps({'workflow': workflow.slug, 'status': workflow.status,
                                          'changed': False}))
            return
        if options['status'] == 'listed' and store_catalog.PRICES.get(workflow.slug, (None, True))[1]:
            raise CommandError('PRICE_PLACEHOLDER: set the real price before listing this workflow')
        if not options['confirm']:
            self.stdout.write(json.dumps({'workflow': workflow.slug, 'from_status': workflow.status,
                                          'to_status': options['status'], 'changed': False,
                                          'dry_run': True}))
            return
        with transaction.atomic():
            row = StoreWorkflow.objects.select_for_update().get(pk=workflow.pk)
            if row.status == options['status']:
                self.stdout.write(json.dumps({'workflow': row.slug, 'status': row.status,
                                              'changed': False}))
                return
            from_status = row.status
            row.status = options['status']
            row.status_changed_at = timezone.now()
            row.save(update_fields=['status', 'status_changed_at'])
            StoreWorkflowAudit.objects.create(workflow=row, from_status=from_status,
                                              to_status=row.status, operator=operator,
                                              reason=reason)
        self.stdout.write(json.dumps({'workflow': row.slug, 'from_status': from_status,
                                      'to_status': row.status, 'changed': True}))
