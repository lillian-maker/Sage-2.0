"""Operator decision on a Sage Store appeal; upheld charged units are refunded as Credits."""
import json

from django.core.management.base import BaseCommand, CommandError

from backend import store_runs
from backend.models import StoreAppeal


def _units(value):
    return [item.strip() for item in (value or '').split(',') if item.strip()]


class Command(BaseCommand):
    help = ('Show an appeal, decide it per unit (--upheld 1,3 --rejected 2) with --reason/--operator/--confirm, '
            'or resend the result notice (--resend).')

    def add_arguments(self, parser):
        parser.add_argument('appeal')
        parser.add_argument('--upheld', default='')
        parser.add_argument('--rejected', default='')
        parser.add_argument('--reason')
        parser.add_argument('--operator')
        parser.add_argument('--confirm', action='store_true')
        parser.add_argument('--resend', action='store_true')

    def handle(self, *args, **options):
        appeal = StoreAppeal.objects.select_related('run', 'key', 'created_by').filter(
            number=options['appeal'].strip().upper()).first()
        if appeal is None:
            raise CommandError('APPEAL_NOT_FOUND')
        if options['resend']:
            if appeal.state != 'decided' or appeal.notice_state == 'sent':
                raise CommandError('NOTHING_TO_RESEND')
            if appeal.notice_state == 'sending':
                raise CommandError('OUTCOME_UNKNOWN: a previous send may have gone out; check the provider first')
            if not options['confirm']:
                self.stdout.write(json.dumps({'appeal': appeal.number, 'notice_state': appeal.notice_state,
                                              'dry_run': True}))
                return
            self.stdout.write(json.dumps({'appeal': appeal.number,
                                          'notice_state': store_runs.send_appeal_notice(appeal)}))
            return
        upheld, rejected = _units(options['upheld']), _units(options['rejected'])
        if not upheld and not rejected:
            run = appeal.run
            self.stdout.write(json.dumps({
                'appeal': appeal.number, 'run': run.number, 'state': appeal.state, 'units': appeal.units,
                'item': appeal.item, 'reason': appeal.reason, 'charged': run.charged, 'refunded': run.refunded,
                'decisions': appeal.decisions, 'notice_state': appeal.notice_state, 'files': appeal.file_ids,
                'materials': [{'note': row.note, 'files': row.file_ids} for row in appeal.materials.all()]},
                ensure_ascii=False))
            return
        if set(upheld) & set(rejected):
            raise CommandError('INVALID_ARGUMENT: a unit cannot be both upheld and rejected')
        decisions = {**{ref: 'upheld' for ref in upheld}, **{ref: 'rejected' for ref in rejected}}
        operator = (options['operator'] or '').strip()
        if not operator or len(operator) > 120 or not (options['reason'] or '').strip():
            raise CommandError('INVALID_ARGUMENT: --operator and --reason are required')
        if set(decisions) != set(appeal.units):
            raise CommandError('INVALID_ARGUMENT: decide exactly these units: ' + ','.join(appeal.units))
        if appeal.state != 'open':
            raise CommandError('APPEAL_DECIDED')
        refund = store_runs.refund_for(appeal, decisions)
        if not options['confirm']:
            self.stdout.write(json.dumps({'appeal': appeal.number, 'decisions': decisions, 'refund_credits': refund,
                                          'dry_run': True}))
            return
        try:
            appeal = store_runs.decide_appeal(appeal, decisions, options['reason'], operator)
        except store_runs.StoreError as exc:
            raise CommandError(exc.code) from None
        state = store_runs.send_appeal_notice(appeal)
        self.stdout.write(json.dumps({'appeal': appeal.number, 'decisions': decisions,
                                      'refund_credits': appeal.refund_credits, 'notice_state': state}))
