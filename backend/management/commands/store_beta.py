"""Operator-only beta list: named billing accounts may quote and run a preparing workflow."""
import json
import uuid

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from backend.models import BillingAccount, StoreBetaAccess, StoreBetaAudit, StoreWorkflow


class Command(BaseCommand):
    help = 'List, add or remove beta accounts for a workflow; changes need --confirm.'

    def add_arguments(self, parser):
        parser.add_argument('action', choices=('list', 'add', 'remove'))
        parser.add_argument('slug')
        parser.add_argument('--account', help='billing account id')
        parser.add_argument('--operator')
        parser.add_argument('--reason')
        parser.add_argument('--confirm', action='store_true')

    def handle(self, *args, **options):
        workflow = StoreWorkflow.objects.filter(pk=options['slug']).first()
        if workflow is None:
            raise CommandError('WORKFLOW_NOT_FOUND')
        if options['action'] == 'list':
            rows = StoreBetaAccess.objects.filter(workflow=workflow).select_related('account').order_by('created_at')
            self.stdout.write(json.dumps({'workflow': workflow.slug, 'accounts': [
                {'id': str(row.account_id), 'name': row.account.name, 'kind': row.account.kind,
                 'added_at': row.created_at.isoformat()} for row in rows]}, ensure_ascii=False))
            return
        operator, reason = (options['operator'] or '').strip(), (options['reason'] or '').strip()
        if not operator or not reason or len(operator) > 120 or len(reason) > 500:
            raise CommandError('INVALID_ARGUMENT: --operator and --reason are required')
        try:
            account = BillingAccount.objects.filter(pk=uuid.UUID(str(options['account']))).first()
        except ValueError:
            account = None
        if account is None:
            raise CommandError('ACCOUNT_NOT_FOUND')
        exists = StoreBetaAccess.objects.filter(workflow=workflow, account=account).exists()
        change = (options['action'] == 'add') != exists
        summary = {'workflow': workflow.slug, 'account': str(account.pk), 'account_name': account.name,
                   'action': options['action'], 'changed': False}
        if not change or not options['confirm']:
            self.stdout.write(json.dumps({**summary, 'dry_run': change}, ensure_ascii=False))
            return
        with transaction.atomic():
            if options['action'] == 'add':
                StoreBetaAccess.objects.get_or_create(workflow=workflow, account=account)
            else:
                StoreBetaAccess.objects.filter(workflow=workflow, account=account).delete()
            StoreBetaAudit.objects.create(workflow=workflow, account=account, action=options['action'],
                                          operator=operator, reason=reason)
        self.stdout.write(json.dumps({**summary, 'changed': True}, ensure_ascii=False))
