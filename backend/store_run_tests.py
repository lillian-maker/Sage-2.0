"""Sage Store run tests: quotes, beta, trial, queue, settlement, cancel, appeals and retention.

The content-review workbench is replaced by an in-process fake that follows
content-audit-mcp/v1 (review_submit / get_job / get_image / get_annotation / cancel).
"""
import base64
import json
import shutil
import tempfile
from datetime import timedelta
from io import StringIO
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import transaction
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from . import store_review, store_runs
from .commerce.billing import credits_summary, grant_credits
from .commerce.models import BillingNotification, CreditBatch
from .commerce.tests import FIXTURE_CHANNELS
from .models import (BillingAccount, Membership, StoreApiKey, StoreAppeal, StoreBetaAudit, StoreFile, StoreRun,
                     StoreTrialUse, StoreWorkflow)
from .store_key_tests import StoreKeyBase, make_user

PNG = b'\x89PNG\r\n\x1a\n' + b'\x00' * 40
ITEM = {'item_no': 1, 'rule_ref': {'control_code': 'L-01'}, 'category': 'legal', 'verdict': 'not_compliant',
        'severity': 'high', 'explanation': {'zh': '含绝对化用语', 'en': 'Absolute claim'},
        'suggestion': {'zh': '删去“最”', 'en': 'Remove the superlative'},
        'location': {'kind': 'text_span', 'quote': '最安静'}, 'internal': 'dropped'}
BENCH = dict(STORE_REVIEW_MCP_URL='https://bench.example.invalid/mcp', STORE_REVIEW_KEY='kid.secret')


class Bench:
    """Fake workbench: every image ends `reviewed` unless a test says otherwise."""

    def __init__(self):
        self.calls, self.jobs = [], {}
        self.states, self.coverage, self.annotated = {}, {}, set()
        self.rejected, self.submit_errors = [], []
        self.status = 'succeeded'

    def tools(self, name):
        return [args for tool, args in self.calls if tool == name]

    def __call__(self, account, tool, args):
        self.calls.append((tool, args))
        if tool == 'review_submit':
            if self.submit_errors:
                raise self.submit_errors.pop(0)
            job = 'job-' + args['request_id']
            self.jobs[job] = [image['image_id'] for image in args['images']]
            return {'job_id': job, 'job_status': 'queued', 'estimated_seconds': 60,
                    'rejected': [{'image_id': image, 'reason': 'unsupported'} for image in self.rejected]}
        if tool == 'review_get_job':
            images = []
            for image in self.jobs[args['job_id']]:
                state = 'rejected' if image in self.rejected else self.states.get(image, 'reviewed')
                # Like the production workbench, the job summary never flags annotations.
                images.append({'image_id': image, 'state': state, 'has_annotation': False,
                               'counts': {'not_compliant': 1, 'cannot_judge': 0}})
            return {'status': self.status, 'progress': {'done': len(images), 'total': len(images)}, 'images': images,
                    'snapshot': {'engine': {'rule_snapshot': 'rs-1', 'control_points_version': 'cp-1', 'x': 1}}}
        if tool == 'review_get_image':
            image = args['image_id']
            return {'items': [] if self.states.get(image) == 'no_content' else [ITEM], 'observations': [],
                    'coverage': self.coverage.get(image, {'coverage_state': 'full', 'uncovered_categories': []}),
                    'next_cursor': None}
        if tool == 'review_get_annotation':
            if args['image_id'] in self.annotated:
                return {'status': 'available', 'url': 'https://bench.example.invalid/mcp-artifacts/a.png'}
            return {'status': 'absent'}
        if tool == 'review_cancel':
            self.status = 'cancelled'
            return {'job_status': 'cancelled'}
        raise AssertionError(tool)


class BenchMixin:
    def start_bench(self):
        root = tempfile.mkdtemp(prefix='store-files-')
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        self.root = Path(root)
        overrides = override_settings(STORE_FILE_ROOT=self.root, **BENCH)
        overrides.enable()
        self.addCleanup(overrides.disable)
        self.bench = Bench()
        for target, value in (('backend.store_review.call', self.bench),
                              ('backend.store_review.fetch_annotation', lambda url: PNG)):
            patcher = patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def drive(self, number, passes=6):
        run = StoreRun.objects.get(number=number)
        for _ in range(passes):
            if run.state in store_runs.TERMINAL:
                break
            store_runs.advance(run.pk, force=True)
            run.refresh_from_db()
        return run

    def fetch(self, url):
        parts = urlsplit(url)
        return Client().get(parts.path + '?' + parts.query)


class WebRunBase(BenchMixin, StoreKeyBase):
    def setUp(self):
        super().setUp()
        self.start_bench()
        StoreWorkflow.objects.filter(pk='content-review').update(status='listed')

    def grant(self, quantity='100', account=None):
        grant_credits(account or self.account, 'purchased', 'fixture-' + quantity, quantity,
                      timezone.now() + timedelta(days=30))

    def upload(self, count=1, client=None, purpose='input', name='poster.png'):
        client = client or self.client
        ids = []
        for index in range(count):
            response = client.post('/api/store/files', {
                'purpose': purpose, 'file': SimpleUploadedFile(f'{index + 1}-{name}', PNG, 'image/png')},
                HTTP_X_CSRFTOKEN=client.csrf, HTTP_X_BILLING_ACCOUNT=client.active)
            self.assertEqual(response.status_code, 201, response.content)
            ids.append(response.json()['file']['id'])
        return ids

    def quote(self, count=1, client=None, category='吸奶器', expect=201, **extra):
        ids = self.upload(count, client)
        response = self.post('/api/store/quotes', {'workflow': 'content-review', 'category': category,
                                                   'file_ids': ids, **extra}, client)
        self.assertEqual(response.status_code, expect, response.content)
        return response.json()['quote'] if expect == 201 else response.json()['error']

    def start(self, quote_id, client=None, expect=201):
        response = self.post('/api/store/runs', {'quote_id': quote_id}, client)
        self.assertEqual(response.status_code, expect, response.content)
        return response.json()['run'] if expect in (200, 201) else response.json()['error']

    def run_once(self, count=1, client=None):
        run = self.start(self.quote(count, client)['quote_id'], client)
        return self.drive(run['run_id'])

    def detail(self, number, client=None):
        response = (client or self.client).get(f'/api/store/runs/{number}')
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()['run']

    def balance(self, account=None):
        with transaction.atomic():
            return credits_summary(account or self.account)


class TrialAndSettlementTests(WebRunBase):
    def test_trial_then_paid_units_settle_only_qualified_images(self):
        self.grant()
        quote = self.quote(7)
        self.assertEqual((quote['units'], quote['trial_units'], quote['paid_units'], quote['max_credits']),
                         (7, 5, 2, 20))
        self.assertEqual(quote['summary'], '首次免费试用 5 张 + 2 张按价：最多 20 credits（10 credits / 图 · 占位价）')
        self.assertEqual((quote['funding']['available'], quote['blocked'], quote['needs_confirm']), ('100', None, False))
        self.bench.coverage['u6'] = {'coverage_state': 'missing'}
        self.bench.annotated.add('u1')
        run = self.start(quote['quote_id'])
        self.assertEqual((run['state'], run['reserved']), ('running', 20))
        self.assertEqual(self.balance()['reserved'], '20')
        submitted = self.bench.tools('review_submit')[0]
        self.assertEqual((submitted['request_id'], submitted['product_category'], submitted['knowledge_stage']),
                         (run['run_id'] + ':attempt-1', '吸奶器', 'internal_beta'))
        self.assertEqual([image['image_id'] for image in submitted['images']], [f'u{n}' for n in range(1, 8)])
        link = submitted['images'][0]['url']
        self.assertTrue(link.startswith('https://sagegogo.com/api/store/inputs/'))
        self.assertEqual(self.fetch(link).content, PNG)
        self.assertEqual(self.fetch(link[:-4] + '0000').status_code, 404)
        self.assertEqual(self.start(quote['quote_id'], expect=200)['run_id'], run['run_id'])

        run = self.drive(run['run_id'])
        self.assertEqual((run.state, run.billable_units, run.free_units, run.charged, run.list_charge),
                         ('delivered', 6, 5, 10, 10))
        self.assertEqual((self.balance()['available'], self.balance()['reserved']), ('90', '0'))
        self.assertTrue(StoreTrialUse.objects.filter(account=self.account, run=run).exists())
        data = self.detail(run.number)
        units = {unit['position']: unit for unit in data['unit_rows']}
        self.assertEqual((units[6]['billable'], units[7]['billable'], units[7]['free'], units[1]['free']),
                         (False, True, False, True))
        self.assertNotIn('internal', units[1]['items'][0])
        self.assertEqual(self.fetch(units[1]['annotation_url']).content, PNG)
        self.assertNotIn('annotation_url', units[2])
        self.assertEqual(data['engine']['snapshot'], {'rule_snapshot': 'rs-1', 'control_points_version': 'cp-1'})
        self.assertTrue(data['can_appeal'] and data['can_accept'])
        legal = next(row for row in data['categories'] if row['category'] == 'legal')
        self.assertEqual(legal['count'], 6)

        csv_zh = self.fetch(data['summary_csv']['zh'])
        self.assertEqual(csv_zh['Content-Disposition'], f'attachment; filename="sage-review-{run.number}-zh.csv"')
        text = csv_zh.content.decode('utf-8')
        self.assertTrue(text.startswith('\ufeff图片序号,文件名,状态,是否计费'))
        self.assertIn('不合格 · 未计费', text)
        self.assertIn('免费试用', text)
        self.assertIn('原文：最安静', text)
        self.assertTrue(self.fetch(data['summary_csv']['en']).content.decode('utf-8').startswith('\ufeffImage no.,File'))

        again = self.quote(1)
        self.assertEqual((again['trial_units'], again['max_credits']), (0, 10))
        self.assertEqual(again['summary'], '预计消耗 10 credits，最多 10 credits（10 credits / 图 × 1 张 · 占位价）')
        used = [unit['position'] for unit in data['unit_rows']][:1]
        reused = self.post('/api/store/quotes', {'workflow': 'content-review', 'category': '吸奶器',
                                                 'file_ids': [str(run.unit_rows.get(position=used[0]).file_id)]})
        self.assertEqual(reused.json()['error']['code'], 'INPUT_INVALID')

    def test_funding_view_reports_price_trial_and_balance(self):
        self.grant('30')
        data = self.client.get('/api/store/funding?workflow=content-review',
                               HTTP_X_BILLING_ACCOUNT=self.client.active).json()
        self.assertEqual((data['runnable'], data['beta'], data['unit_price'], data['price_placeholder']),
                         (True, False, 10, True))
        self.assertEqual((data['trial_units'], data['trial_available'], data['funding']['available']), (5, True, '30'))
        self.assertEqual((data['account']['id'], data['role']), (str(self.account.pk), 'owner'))
        self.run_once(1)
        self.assertFalse(self.client.get('/api/store/funding').json()['trial_available'])
        missing = self.client.get('/api/store/funding?workflow=nope')
        self.assertEqual((missing.status_code, missing.json()['error']['code']), (404, 'WORKFLOW_NOT_FOUND'))
        self.assertEqual(Client().get('/api/store/funding').status_code, 401)
        StoreWorkflow.objects.filter(pk='content-review').update(status='preparing')
        data = self.client.get('/api/store/funding').json()
        self.assertEqual((data['runnable'], data['trial_available']), (False, False))

    def test_quote_validation_and_insufficient_credits(self):
        error = self.quote(1, category='手机', expect=422)
        self.assertEqual(error['code'], 'INPUT_INVALID')
        self.assertIn('吸奶器、婴幼儿、家纺、家居、喂养、服纺、护肤、孕产、快消', error['message'])
        self.assertEqual(self.quote(1, category='Breast pumps')['category'], '吸奶器')
        self.run_once(1)  # uses the trial with zero balance
        quote = self.quote(2)
        self.assertEqual((quote['max_credits'], quote['blocked']), (20, 'INSUFFICIENT_CREDITS'))
        error = self.start(quote['quote_id'], expect=409)
        self.assertEqual((error['code'], error['needed']), ('INSUFFICIENT_CREDITS', 20))
        bad = self.client.post('/api/store/files', {'purpose': 'input', 'file': SimpleUploadedFile('a.gif', b'GIF89a...')},
                               HTTP_X_CSRFTOKEN=self.client.csrf, HTTP_X_BILLING_ACCOUNT=self.client.active)
        self.assertEqual((bad.status_code, bad.json()['error']['message']), (422, '只支持 png、jpg、webp 图片。'))
        stale = self.client.post('/api/store/files', {'file': SimpleUploadedFile('a.png', PNG)},
                                 HTTP_X_CSRFTOKEN=self.client.csrf)
        self.assertEqual(stale.json()['error']['code'], 'ACCOUNT_CHANGED')
        file_row = StoreFile.objects.order_by('created_at').first()
        self.assertEqual(oct((self.root / file_row.storage_name).stat().st_mode & 0o777), '0o600')
        quote = self.quote(1)
        StoreQuoteExpiry = __import__('backend.models', fromlist=['StoreQuote']).StoreQuote
        StoreQuoteExpiry.objects.filter(code=quote['quote_id']).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.start(quote['quote_id'], expect=409)['code'], 'QUOTE_EXPIRED')


class BetaTests(WebRunBase):
    def setUp(self):
        super().setUp()
        StoreWorkflow.objects.filter(pk='content-review').update(status='preparing')

    def test_beta_account_runs_free_and_trial_survives_listing(self):
        self.assertEqual(self.quote(1, expect=409)['code'], 'WORKFLOW_NOT_READY')
        out = StringIO()
        call_command('store_beta', 'add', 'content-review', '--account', str(self.account.pk), '--operator', 'LL',
                     '--reason', '内测', stdout=out)
        self.assertTrue(json.loads(out.getvalue())['dry_run'])
        call_command('store_beta', 'add', 'content-review', '--account', str(self.account.pk), '--operator', 'LL',
                     '--reason', '内测', '--confirm', stdout=StringIO())
        self.assertEqual(StoreBetaAudit.objects.count(), 1)
        listed = {item['slug']: item for item in self.client.get('/api/store/workflows').json()['items']}
        self.assertEqual((listed['content-review']['status'], listed['content-review']['runnable']), ('listed', True))
        self.assertEqual(Client().get('/api/store/workflows').json()['items'][0]['status'], 'preparing')

        quote = self.quote(7)
        self.assertEqual((quote['beta'], quote['trial_units'], quote['list_max'], quote['max_credits']), (True, 5, 20, 0))
        self.assertEqual(quote['summary'], '预计消耗 0 credit（内测期间不收费，原价 10 credits / 图，共 20 credits · 占位价）')
        run = self.drive(self.start(quote['quote_id'])['run_id'])
        self.assertEqual((run.state, run.reservation_id, run.charged, run.list_charge), ('delivered', '', 0, 20))
        text = self.fetch(self.detail(run.number)['summary_csv']['zh']).content.decode('utf-8')
        self.assertIn('内测不收费', text)

        call_command('store_beta', 'remove', 'content-review', '--account', str(self.account.pk), '--operator', 'LL',
                     '--reason', '结束', '--confirm', stdout=StringIO())
        self.assertEqual(self.quote(1, expect=409)['code'], 'WORKFLOW_NOT_READY')
        StoreWorkflow.objects.filter(pk='content-review').update(status='listed')
        self.assertEqual(self.quote(1)['trial_units'], 0)

    def test_beta_change_after_quote_requires_a_new_quote(self):
        StoreWorkflow.objects.filter(pk='content-review').update(status='listed')
        self.grant()
        quote = self.quote(1)
        StoreWorkflow.objects.filter(pk='content-review').update(status='preparing')
        self.assertEqual(self.start(quote['quote_id'], expect=409)['code'], 'QUOTE_EXPIRED')


class QueueTests(WebRunBase):
    @override_settings(STORE_REVIEW_CONCURRENT_JOBS=1)
    def test_concurrency_queue_rate_limit_and_daily_quota(self):
        self.grant()
        first = self.start(self.quote(1)['quote_id'])
        self.assertEqual(first['state'], 'running')
        second_quote = self.quote(1)
        self.assertEqual(second_quote['trial_units'], 0)  # the running trial run holds the trial
        second = self.start(second_quote['quote_id'])
        self.assertEqual((second['state'], second['waiting']), ('queued', True))
        self.assertEqual(len(self.bench.tools('review_submit')), 1)
        self.drive(first['run_id'])
        self.assertEqual(self.drive(second['run_id'], passes=1).state, 'running')
        self.drive(second['run_id'])

        self.bench.submit_errors = [store_review.ReviewError('RATE_LIMITED', True, 5)]
        third = self.start(self.quote(1)['quote_id'])
        self.assertEqual((third['state'], third['waiting']), ('queued', True))
        run = self.drive(third['run_id'], passes=1)
        self.assertEqual((run.state, run.submit_attempts), ('running', 2))
        self.assertEqual(self.bench.tools('review_submit')[-1]['request_id'], run.number + ':attempt-2')
        self.drive(run.number)

        self.bench.submit_errors = [store_review.ReviewError('QUOTA_EXCEEDED')]
        failed = self.start(self.quote(2)['quote_id'])
        self.assertEqual((failed['state'], failed['failure_code'], failed['charged']), ('failed', 'DAILY_LIMIT_REACHED', 0))
        self.assertEqual(self.balance()['reserved'], '0')
        retry = self.post(f"/api/store/runs/{failed['run_id']}/retry", {})
        self.assertEqual((retry.status_code, retry.json()['quote']['units']), (201, 2))

        self.assertEqual(store_runs.daily_used(self.account), 3)  # the quota-failed run never reached the workbench
        with override_settings(STORE_REVIEW_DAILY_IMAGES=4):
            error = self.quote(2, expect=429)
        with override_settings(STORE_REVIEW_DAILY_SITE_IMAGES=4):
            self.assertEqual(self.quote(2, expect=429)['code'], 'DAILY_LIMIT_REACHED')
        self.assertEqual((error['code'], error['message']), ('DAILY_LIMIT_REACHED', '今天的审核量已满，请明天再试。'))

    def test_unconfigured_workbench_fails_and_releases(self):
        self.grant()
        self.run_once(1)
        with override_settings(STORE_REVIEW_KEY=''):
            run = self.start(self.quote(1)['quote_id'])
        self.assertEqual((run['state'], run['failure_code']), ('failed', 'ENGINE_UNAVAILABLE'))
        self.assertEqual(self.balance()['available'], '100')

    def test_sync_command_advances_due_runs(self):
        run = self.start(self.quote(1)['quote_id'])
        StoreRun.objects.filter(number=run['run_id']).update(next_sync_at=timezone.now() - timedelta(seconds=1))
        out = StringIO()
        call_command('store_runs_sync', stdout=out)
        self.assertEqual(json.loads(out.getvalue()), {'advanced': 1})
        self.assertEqual(StoreRun.objects.get(number=run['run_id']).state, 'delivered')


class CancelTests(WebRunBase):
    def test_cancel_keeps_reviewed_images_and_releases_the_rest(self):
        self.grant()
        self.run_once(1)
        self.bench.status, self.bench.states = 'running', {'u2': 'reviewing', 'u3': 'pending'}
        run = self.start(self.quote(3)['quote_id'])
        self.drive(run['run_id'], passes=1)
        response = self.post(f"/api/store/runs/{run['run_id']}/cancel", {})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(len(self.bench.tools('review_cancel')), 1)
        run = StoreRun.objects.get(number=run['run_id'])
        self.assertEqual((run.state, run.billable_units, run.charged), ('cancelled', 1, 10))
        self.assertEqual(sorted(run.unit_rows.values_list('state', flat=True)), ['cancelled', 'cancelled', 'reviewed'])
        self.assertEqual(self.balance()['available'], '90')
        again = self.post(f'/api/store/runs/{run.number}/cancel', {})
        self.assertEqual(again.json()['error']['code'], 'RUN_FINISHED')


class AppealTests(WebRunBase):
    def test_appeal_decision_refunds_upheld_charged_images_once(self):
        self.grant()
        self.run_once(1)
        run = self.run_once(2)
        self.assertEqual(run.charged, 20)
        attachment = self.upload(1, purpose='appeal')
        response = self.post(f'/api/store/runs/{run.number}/appeal',
                             {'units': ['1', '2'], 'item': 'legal', 'reason': '第 1 张不是绝对化用语', 'file_ids': attachment})
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()['run']
        self.assertEqual((data['appeal']['state'], data['can_accept'], data['can_appeal']), ('open', False, False))
        self.assertEqual((data['appeal']['files'], data['appeal']['materials']), (1, []))
        self.assertEqual(self.post(f'/api/store/runs/{run.number}/appeal', {'reason': 'x'}).json()['error']['code'],
                         'APPEAL_EXISTS')
        self.assertEqual(self.post(f'/api/store/runs/{run.number}/accept', {}).json()['error']['code'], 'APPEAL_OPEN')
        added = self.post(f'/api/store/runs/{run.number}/materials', {'note': '补充截图'})
        self.assertEqual([row['note'] for row in added.json()['run']['appeal']['materials']], ['补充截图'])
        too_many = self.upload(6, purpose='appeal')
        response = self.post(f'/api/store/runs/{run.number}/materials', {'file_ids': too_many})
        self.assertEqual(response.json()['error']['code'], 'INPUT_INVALID')
        listed = self.client.get('/api/store/runs', {'view': 'appeals'}).json()
        self.assertEqual(([item['run_id'] for item in listed['items']], listed['counts']['appeals_open']), ([run.number], 1))

        appeal = StoreAppeal.objects.get(run=run)
        out = StringIO()
        call_command('store_appeal_decide', appeal.number, '--upheld', '1', '--rejected', '2', '--reason', '第 1 张误判',
                     '--operator', 'LL', stdout=out)
        self.assertEqual(json.loads(out.getvalue())['refund_credits'], 10)
        self.assertEqual(StoreAppeal.objects.get(pk=appeal.pk).state, 'open')
        with self.assertRaisesMessage(CommandError, 'decide exactly these units'):
            call_command('store_appeal_decide', appeal.number, '--upheld', '1', '--reason', 'x', '--operator', 'LL',
                         '--confirm', stdout=StringIO())
        out = StringIO()
        call_command('store_appeal_decide', appeal.number, '--upheld', '1', '--rejected', '2', '--reason', '第 1 张误判',
                     '--operator', 'LL', '--confirm', stdout=out)
        result = json.loads(out.getvalue())
        self.assertEqual((result['refund_credits'], result['notice_state']), (10, 'failed'))
        appeal.refresh_from_db()
        self.assertEqual((appeal.notice_failure, appeal.decided_by), ('NO_CONTACT', 'LL'))
        batch = CreditBatch.objects.get(source_key=f'store-appeal:{appeal.number}')
        self.assertEqual((batch.source, batch.initial_quantity), ('purchased', '10'))
        self.assertGreater(batch.expires_at, timezone.now() + timedelta(days=364))
        self.assertEqual(StoreRun.objects.get(pk=run.pk).refunded, 10)
        self.assertEqual(self.balance()['available'], '90')
        self.assertTrue(BillingNotification.objects.filter(type='store_appeal_decided', recipient_user=self.owner).exists())
        with self.assertRaisesMessage(CommandError, 'APPEAL_DECIDED'):
            call_command('store_appeal_decide', appeal.number, '--upheld', '1', '--rejected', '2', '--reason', 'x',
                         '--operator', 'LL', '--confirm', stdout=StringIO())
        detail = self.detail(run.number)
        decided = detail['appeal']
        self.assertEqual((decided['decisions'], decided['refund_credits']), ({'1': 'upheld', '2': 'rejected'}, 10))
        self.assertEqual((detail['can_accept'], detail['can_appeal']), (False, False))
        self.assertEqual(self.post(f'/api/store/runs/{run.number}/accept', {}).json()['error']['code'], 'APPEAL_DECIDED')
        review = self.client.get('/api/store/runs', {'view': 'review'}).json()
        self.assertNotIn(run.number, [item['run_id'] for item in review['items']])
        usage = self.client.get('/api/store/usage', {'group': 'workflow'}).json()['items'][0]
        self.assertEqual((usage['id'], usage['charged'], usage['refunded'], usage['units']), ('content-review', 20, 10, 3))

    def test_accept_and_window(self):
        self.grant()
        run = self.run_once(1)
        self.assertEqual(self.client.get('/api/store/runs', {'view': 'review'}).json()['counts']['review'], 1)
        accepted = self.post(f'/api/store/runs/{run.number}/accept', {}).json()['run']
        self.assertIsNotNone(accepted['accepted_at'])
        self.assertEqual(self.post(f'/api/store/runs/{run.number}/appeal', {'reason': 'x'}).json()['error']['code'],
                         'APPEAL_WINDOW_CLOSED')
        late = self.run_once(1)
        StoreRun.objects.filter(pk=late.pk).update(appeal_deadline=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.post(f'/api/store/runs/{late.number}/appeal', {'reason': 'x'}).json()['error']['code'],
                         'APPEAL_WINDOW_CLOSED')
        self.assertEqual(self.client.get('/api/store/runs', {'view': 'review'}).json()['counts']['review'], 0)


class RetentionTests(WebRunBase):
    def test_cleanup_deletes_bytes_after_retention_and_keeps_the_ledger(self):
        self.grant()
        self.bench.annotated.add('u1')
        run = self.run_once(1)
        data = self.detail(run.number)
        links = [data['unit_rows'][0]['input_url'], data['unit_rows'][0]['annotation_url'], data['summary_csv']['zh']]
        self.assertTrue(all(self.fetch(link).status_code == 200 for link in links))
        unused = self.upload(1)[0]
        later = timezone.now() + timedelta(days=31)
        with patch('django.utils.timezone.now', return_value=later):
            out = StringIO()
            call_command('store_cleanup', stdout=out)
        self.assertEqual(json.loads(out.getvalue())['removed'], 3)
        self.assertFalse(any(path.is_file() for path in self.root.rglob('*')))
        self.assertIsNotNone(StoreFile.objects.get(pk=unused).deleted_at)
        run.refresh_from_db()
        self.assertIsNotNone(run.purged_at)
        self.assertEqual(run.charged, 0)
        self.assertEqual(run.unit_rows.get().items, [])
        self.assertTrue(all(self.fetch(link).status_code == 404 for link in links))
        self.assertTrue(self.detail(run.number)['purged'])


class AgentRunTests(WebRunBase):
    def setUp(self):
        super().setUp()
        self.grant()
        self.key = self.new_key(workflows=['content-review'], per_run_cap=10)['key']

    def tool(self, name, arguments):
        return self.call(self.key, name, arguments)['structuredContent']

    def agent_quote(self, count):
        ids = [self.tool('sage_upload', {'filename': f'{n}.png', 'content_base64': base64.b64encode(PNG).decode()})['file_id']
               for n in range(count)]
        return self.tool('sage_quote', {'workflow': 'content-review', 'inputs': {'category': 'Breast pumps'},
                                        'file_ids': ids})

    def test_over_cap_quote_waits_for_web_confirmation(self):
        quote = self.agent_quote(8)
        self.assertEqual((quote['category'], quote['trial_units'], quote['max_credits'], quote['needs_confirm']),
                         ('吸奶器', 5, 30, True))
        self.assertTrue(quote['confirm_url'].startswith('https://sagegogo.com/pages/store-confirm.html?quote=Q'))
        error = self.tool('sage_run', {'quote_id': quote['quote_id'], 'idempotency_key': 'idem-0001'})['error']
        self.assertEqual((error['code'], error['confirm_url']), ('NEEDS_WEB_CONFIRM', quote['confirm_url']))
        page = self.client.get(f"/api/store/quotes/{quote['quote_id']}").json()['quote']
        self.assertEqual((page['can_decide'], page['key']['per_run_cap']), (True, 10))
        self.assertEqual(self.post(f"/api/store/quotes/{quote['quote_id']}/confirm", {}).status_code, 200)
        self.assertEqual(self.post(f"/api/store/quotes/{quote['quote_id']}/reject", {}).json()['error']['code'],
                         'QUOTE_PROCESSED')
        run = self.tool('sage_run', {'quote_id': quote['quote_id'], 'idempotency_key': 'idem-0001'})
        self.assertEqual((run['state'], run['confirmed_by'], run['source']), ('running', 'owner', 'agent'))
        again = self.tool('sage_run', {'quote_id': quote['quote_id'], 'idempotency_key': 'idem-0001'})
        self.assertEqual(again['run_id'], run['run_id'])
        self.drive(run['run_id'])
        done = self.tool('sage_get_run', {'run_id': run['run_id']})
        self.assertEqual((done['state'], done['charged']), ('delivered', 30))
        self.assertEqual(self.tool('sage_balance', {})['key_budget']['month_used'], '30')

        other = self.agent_quote(1)
        self.assertEqual((other['trial_units'], other['needs_confirm']), (0, False))
        conflict = self.tool('sage_run', {'quote_id': other['quote_id'], 'idempotency_key': 'idem-0001'})['error']
        self.assertEqual(conflict['code'], 'IDEMPOTENCY_CONFLICT')
        rejected = self.agent_quote(2)
        self.assertTrue(rejected['needs_confirm'])
        self.post(f"/api/store/quotes/{rejected['quote_id']}/reject", {})
        error = self.tool('sage_run', {'quote_id': rejected['quote_id'], 'idempotency_key': 'idem-0002'})['error']
        self.assertEqual(error['code'], 'QUOTE_REJECTED')
        appeal = self.tool('sage_appeal', {'run_id': run['run_id'], 'units': ['1.png'], 'reason': '误判'})
        self.assertEqual(appeal['appeal']['units'], ['2'])

    def test_member_sees_own_runs_and_cannot_confirm(self):
        business = BillingAccount.objects.create(kind='business', name='众妙之门')
        Membership.objects.create(account=business, user=self.owner, role='owner')
        employee = make_user('employee')
        Membership.objects.create(account=business, user=employee, role='member')
        key = StoreApiKey.objects.create(account=business, name='Codex', display_prefix='sk-sage-0000-', last4='abcd',
                                         key_hash='0' * 64, workflows=['content-review'], monthly_budget=500,
                                         per_run_cap=1, validity_days=90, expires_at=timezone.now() + timedelta(days=90),
                                         source='manual', created_by=self.owner)
        files = [store_runs.save_file(business, 'input', f'{n}.png', PNG, key=key).pk for n in range(6)]
        quote = store_runs.create_quote(business, 'content-review', source='agent', key=key, category='家纺',
                                        file_ids=files)
        self.assertTrue(quote.needs_confirm)
        member_client = self.login(employee, business)
        response = self.post(f'/api/store/quotes/{quote.code}/confirm', {}, member_client)
        self.assertEqual((response.status_code, response.json()['error']['message']),
                         (403, '请让账户所有者或计费管理员确认。'))
        listed = member_client.get('/api/store/runs').json()
        self.assertEqual((listed['scope'], listed['items']), ('mine', []))
        hidden = member_client.get(f'/api/store/quotes/{quote.code}')
        self.assertEqual((hidden.status_code, hidden.json()['error']['message']), (403, '请让账户所有者或计费管理员确认。'))
        self.assertNotIn('quote', hidden.json())
        boss = self.login(self.owner, business)
        self.assertTrue(boss.get(f'/api/store/quotes/{quote.code}').json()['quote']['can_decide'])


@override_settings(BILLING_SALES_ENABLED=True, BILLING_APPROVED_CHANNELS=FIXTURE_CHANNELS,
                   BILLING_TERMS_DOCUMENTS={'fixture-1': {'approved': True,
                                                          'zh': {'title': '测试', 'paragraphs': ['仅供本地测试']},
                                                          'en': {'title': 'Fixture', 'paragraphs': ['Local test only']}}})
class BusinessFundingTests(BenchMixin, TransactionTestCase):
    """Members spend their seat, then company-shared Credits up to their cap; keys spend shared only."""

    def setUp(self):
        from .commerce.models import PaidSeat
        from .commerce.subscription_tests import SubscriptionTests
        from .commerce.subscriptions import assign_seat
        SubscriptionTests.setUp(self)
        SubscriptionTests.activate(self, SubscriptionTests.business_paid(self, 'seat_included'))
        self.employee = make_user('employee')
        self.member = Membership.objects.create(account=self.account, user=self.employee, role='member')
        seat = PaidSeat.objects.order_by('position').first()
        assign_seat(self.account, self.user, seat.pk, self.member.pk, expected_version=0, request_key='store-seat')
        grant_credits(self.account, 'purchased', 'store-shared', '10', self.anchor + timedelta(days=2))
        # Earlier TransactionTestCases flush the rows the migration seeded.
        StoreWorkflow.objects.get_or_create(slug='content-review', defaults={
            'name_zh': '工业级内容审核', 'name_en': 'Industrial-grade content review'})
        StoreWorkflow.objects.filter(pk='content-review').update(status='listed')
        self.start_bench()

    def quote(self, count, **who):
        who = who or {'user': self.employee, 'membership': self.member}
        source = 'agent' if 'key' in who else 'web'
        files = [store_runs.save_file(self.account, 'input', f'{n}.png', PNG, user=who.get('user'),
                                      key=who.get('key')).pk for n in range(count)]
        return store_runs.create_quote(self.account, 'content-review', source=source, category='护肤',
                                       file_ids=files, **who)

    def cap(self, quantity, version):
        from .commerce.billing import set_shared_limit
        with transaction.atomic():
            set_shared_limit(self.account, self.user, self.member.pk, quantity, expected_version=version,
                             request_key=f'store-cap-{version}')

    def test_member_cap_and_key_shared_only(self):
        quote = self.quote(7)
        with transaction.atomic():
            fund = store_runs.quote_dict(quote, membership=self.member)['funding']
        self.assertEqual((fund['scope'], fund['seat'], fund['shared'], fund['available']),
                         ('business_member', '17.25', '10', '27.25'))
        self.cap('0', 0)
        with transaction.atomic():
            data = store_runs.quote_dict(quote, membership=self.member)
        self.assertEqual((data['blocked'], data['funding']['cap']['reached']), ('MEMBER_SHARED_CAP_REACHED', True))
        with self.assertRaises(store_runs.StoreError) as caught:
            store_runs.start_run(self.account, quote.code, user=self.employee, membership=self.member)
        self.assertEqual(caught.exception.code, 'MEMBER_SHARED_CAP_REACHED')
        self.cap(None, 1)
        run, created = store_runs.start_run(self.account, quote.code, user=self.employee, membership=self.member)
        self.assertTrue(created)
        self.assertEqual(run.membership_id, self.member.pk)

        key = StoreApiKey.objects.create(account=self.account, name='Codex', display_prefix='sk-sage-0000-', last4='abcd',
                                         key_hash='1' * 64, workflows=['content-review'], monthly_budget=500,
                                         per_run_cap=100, validity_days=90, expires_at=self.anchor + timedelta(days=90),
                                         source='manual', created_by=self.user)
        agent = self.quote(1, key=key)
        self.assertEqual(agent.max_credits, 10)
        with transaction.atomic():
            fund = store_runs.quote_dict(agent)['funding']
        self.assertEqual((fund['scope'], fund['available']), ('business_shared', '7.25'))
        from .commerce.subscriptions import organization_summary
        with transaction.atomic():
            pool = organization_summary(self.account, admin_actor=self.user)['shared_credits']
            own = organization_summary(self.account, viewer=self.employee)
        self.assertEqual(pool, {'available': '7.25', 'members_used': '0'})
        self.assertNotIn('shared_credits', own)
        done = self.drive(run.number)
        self.assertEqual((done.state, done.charged), ('delivered', 20))
        with transaction.atomic():
            pool = organization_summary(self.account, admin_actor=self.user)['shared_credits']
        self.assertEqual(pool, {'available': '7.25', 'members_used': '2.75'})
        with self.assertRaises(store_runs.StoreError) as caught:
            store_runs.start_run(self.account, agent.code, key=key, idempotency_key='idem-shared')
        self.assertEqual(caught.exception.code, 'INSUFFICIENT_CREDITS')

    def test_store_reservation_skips_batches_expiring_within_margin(self):
        from .commerce.billing import reserve_credits, store_credit_batches
        grant_credits(self.account, 'purchased', 'store-soon', '5', timezone.now() + timedelta(hours=3))
        soon = str(CreditBatch.objects.get(account=self.account, source_key='store-soon').pk)
        cutoff = timezone.now() + store_runs.EXPIRY_MARGIN
        with transaction.atomic():
            listed = lambda **kw: {str(batch.pk) for batch, _ in
                                   store_credit_batches(self.account, shared_only=True, **kw)[4]}
            self.assertIn(soon, listed())
            self.assertNotIn(soon, listed(usable_after=cutoff))
        # 10 shared Credits last past the margin; the 5 expiring in 3 hours cannot back a Store run.
        with self.assertRaises(ValueError) as caught:
            reserve_credits(self.account, 'store-margin-1', '12', shared_only=True, usable_after=cutoff)
        self.assertEqual(str(caught.exception), 'INSUFFICIENT_CREDITS')
        held = reserve_credits(self.account, 'store-margin-2', '12', shared_only=True)
        self.assertEqual(float(held['quantity']), 12)
    def test_shared_limit_endpoint_requires_sensitive_confirmation(self):
        from .commerce.subscription_tests import EnterpriseManagementTests
        client = Client()
        client.force_login(self.user)
        session = client.session
        session['active_account_id'] = str(self.account.pk)
        session.save()
        endpoint = '/api/billing/organization/members/shared-limit'
        body = {'membership_id': self.member.pk, 'quantity': 50, 'expected_version': 0, 'request_key': 'http-cap',
                'confirm': True}
        headers = {'HTTP_X_BILLING_ACCOUNT': str(self.account.pk)}
        response = client.post(endpoint, json.dumps(body), content_type='application/json', **headers)
        self.assertEqual(response.json()['error']['code'], 'SENSITIVE_CONFIRMATION_REQUIRED')
        client = EnterpriseManagementTests.sensitive_client(self)
        response = client.post(endpoint, json.dumps(body), content_type='application/json', **headers)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual((response.json()['version'], response.json()['quantity']), (1, '50'))
        stale = client.post(endpoint, json.dumps({**body, 'request_key': 'http-cap-2'}),
                            content_type='application/json', **headers)
        self.assertEqual((stale.status_code, stale.json()['error']['code']), (409, 'LIMIT_CHANGED'))
        bad = client.post(endpoint, json.dumps({**body, 'quantity': -1, 'expected_version': 1, 'request_key': 'x-3'}),
                          content_type='application/json', **headers)
        self.assertEqual(bad.status_code, 422)
