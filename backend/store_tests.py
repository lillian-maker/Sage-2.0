"""Sage Store M1 tests: catalog, signup, operator commands; providers are fixtures."""
import json
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, TestCase, override_settings

from .models import (AccountProfile, AuditEvent, LoginIdentity, StoreDemandSignup,
                     StoreLaunchNotice, StoreWorkflow, StoreWorkflowAudit)

SMS_READY = dict(AUTH_PHONE_ENABLED=True, SMS_REAL_DELIVERY_VERIFIED=True,
                 SMS_SECRET_ID='fixture', SMS_SECRET_KEY='fixture', SMS_REGION='ap-guangzhou',
                 SMS_SDK_APP_ID='1400000000', SMS_SIGN='Sage', SMS_ALLOWED_COUNTRY_CODES=('86',),
                 STORE_LAUNCH_SMS_TEMPLATE_ID='123', STORE_LAUNCH_SMS_TEMPLATE_APPROVED=True)
EMAIL_READY = dict(AUTH_EMAIL_ENABLED=True, AUTH_EMAIL_TRANSPORT='ses',
                   DEFAULT_FROM_EMAIL='sender@example.invalid', SES_SECRET_ID='fixture',
                   SES_SECRET_KEY='fixture', SES_REGION='ap-hongkong',
                   STORE_LAUNCH_SES_TEMPLATE_ID='124')


class StoreCatalogTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.session = self.client.get('/api/auth/session').json()
        self.user = get_user_model().objects.create_user(username='store-fixture')

    def post_signup(self, data, **headers):
        return self.client.post('/api/store/signups', json.dumps(data),
            content_type='application/json', HTTP_X_CSRFTOKEN=self.session['csrf_token'], **headers)

    def signup_row(self, slug='storyboard', user=None, notify=True):
        return StoreDemandSignup.objects.create(workflow_id=slug, user=user or self.user, notify=notify)

    def test_public_catalog_anonymous_vs_logged_in(self):
        response = self.client.get('/api/store/workflows')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual((data['authenticated'], data['product_updates']), (False, None))
        self.assertEqual([item['slug'] for item in data['items']], [
            'content-review', 'storyboard', 'data-collect', 'ad-diagnosis', 'viral-remake'])
        self.assertTrue(all(item['status'] == 'preparing' and item['signup'] is None
                            for item in data['items']))
        self.assertEqual(data['items'][1]['name_zh'], '商品分镜')
        self.assertEqual(data['items'][1]['name_en'], 'Product storyboard')
        self.assertEqual(response['Cache-Control'], 'no-store')
        row = self.signup_row(notify=False)
        self.client.force_login(self.user)
        data = self.client.get('/api/store/workflows').json()
        self.assertEqual((data['authenticated'], data['product_updates']), (True, True))
        mine = {item['slug']: item['signup'] for item in data['items']}
        self.assertEqual(mine['storyboard']['notify'], False)
        self.assertEqual(mine['storyboard']['created_at'], row.created_at.isoformat())
        self.assertTrue(all(mine[slug] is None for slug in mine if slug != 'storyboard'))
        AccountProfile.objects.create(user=self.user, product_updates=False)
        self.assertFalse(self.client.get('/api/store/workflows').json()['product_updates'])

    def test_query_params_and_methods_are_rejected(self):
        for query in ({'page': '1'}, {'x': ''}):
            self.assertEqual(self.client.get('/api/store/workflows', query).status_code, 422)
        self.assertEqual(self.client.post('/api/store/workflows', '{}',
            content_type='application/json',
            HTTP_X_CSRFTOKEN=self.session['csrf_token']).status_code, 405)
        self.assertEqual(self.client.get('/api/store/signups').status_code, 405)
        self.client.force_login(self.user)
        self.assertEqual(self.post_signup({'workflow': 'storyboard', 'notify': True},
            QUERY_STRING='extra=1').status_code, 422)

    def test_signup_requires_login_and_csrf(self):
        self.assertEqual(self.post_signup({'workflow': 'storyboard', 'notify': True}).status_code, 401)
        self.client.force_login(self.user)
        missing = self.client.post('/api/store/signups', json.dumps(
            {'workflow': 'storyboard', 'notify': True}), content_type='application/json')
        self.assertEqual(missing.status_code, 403)
        self.assertEqual(missing.json()['error']['code'], 'CSRF_FAILED')
        self.assertEqual(StoreDemandSignup.objects.count(), 0)

    def test_signup_body_validation_and_unknown_slug(self):
        self.client.force_login(self.user)
        for body in ({'workflow': 'storyboard'}, {'notify': True},
                     {'workflow': 'storyboard', 'notify': True, 'extra': 1},
                     {'workflow': 'storyboard', 'notify': 'yes'},
                     {'workflow': 1, 'notify': True}):
            response = self.post_signup(body)
            self.assertEqual(response.status_code, 422, (body, response.content))
        missing = self.post_signup({'workflow': 'not-a-workflow', 'notify': True})
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.json()['error']['code'], 'WORKFLOW_NOT_FOUND')
        self.assertEqual(StoreDemandSignup.objects.count(), 0)

    def test_first_signup_created_repeat_returns_stored_row(self):
        self.client.force_login(self.user)
        first = self.post_signup({'workflow': 'storyboard', 'notify': True})
        self.assertEqual(first.status_code, 201, first.content)
        self.assertEqual(first.json()['created'], True)
        repeat = self.post_signup({'workflow': 'storyboard', 'notify': False})
        self.assertEqual(repeat.status_code, 200)
        self.assertEqual(repeat.json(), {**first.json(), 'created': False})
        self.assertTrue(StoreDemandSignup.objects.get().notify)
        self.assertEqual(AuditEvent.objects.filter(action='store.demand_signup').count(), 1)

    def test_listed_workflow_rejects_signup(self):
        StoreWorkflow.objects.filter(pk='storyboard').update(status='listed')
        self.client.force_login(self.user)
        response = self.post_signup({'workflow': 'storyboard', 'notify': True})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()['error']['code'], 'WORKFLOW_NOT_PREPARING')

    def test_signup_throttle_per_user(self):
        self.client.force_login(self.user)
        for index in range(26):
            StoreWorkflow.objects.create(slug=f'fixture-wf-{index:02d}', name_zh='f', name_en='f')
        slugs = ['content-review', 'storyboard', 'data-collect', 'ad-diagnosis', 'viral-remake'] + [
            f'fixture-wf-{index:02d}' for index in range(26)]
        for slug in slugs[:30]:
            self.assertEqual(self.post_signup({'workflow': slug, 'notify': True}).status_code, 201)
        limited = self.post_signup({'workflow': slugs[30], 'notify': True})
        self.assertEqual(limited.status_code, 429)
        self.assertEqual(limited.json()['error']['code'], 'RATE_LIMITED')


class StoreWorkflowStatusCommandTests(TestCase):
    def run_command(self, *args, **kwargs):
        out = StringIO()
        call_command('store_workflow_status', *args, stdout=out, **kwargs)
        return json.loads(out.getvalue())

    def test_placeholder_price_blocks_listing(self):
        with self.assertRaisesMessage(CommandError, 'PRICE_PLACEHOLDER'):
            self.run_command('storyboard', 'listed', operator='ops fixture', reason='fixture review', confirm=True)
        self.assertEqual(StoreWorkflow.objects.get(pk='storyboard').status, 'preparing')
        self.assertEqual(StoreWorkflowAudit.objects.count(), 0)

    @patch.dict('backend.store_catalog.PRICES', {'storyboard': (300, False)})
    def test_dry_run_confirm_and_audit(self):
        dry = self.run_command('storyboard', 'listed', operator='ops fixture', reason='fixture review')
        self.assertEqual(dry, {'workflow': 'storyboard', 'from_status': 'preparing',
                               'to_status': 'listed', 'changed': False, 'dry_run': True})
        self.assertEqual(StoreWorkflow.objects.get(pk='storyboard').status, 'preparing')
        self.assertEqual(StoreWorkflowAudit.objects.count(), 0)
        done = self.run_command('storyboard', 'listed', operator='ops fixture',
                                reason='fixture review', confirm=True)
        self.assertEqual(done, {'workflow': 'storyboard', 'from_status': 'preparing',
                                'to_status': 'listed', 'changed': True})
        workflow = StoreWorkflow.objects.get(pk='storyboard')
        self.assertEqual(workflow.status, 'listed')
        self.assertIsNotNone(workflow.status_changed_at)
        audit = StoreWorkflowAudit.objects.get()
        self.assertEqual((audit.workflow_id, audit.from_status, audit.to_status,
                          audit.operator, audit.reason),
                         ('storyboard', 'preparing', 'listed', 'ops fixture', 'fixture review'))
        again = self.run_command('storyboard', 'listed', operator='ops fixture',
                                 reason='fixture review', confirm=True)
        self.assertEqual(again, {'workflow': 'storyboard', 'status': 'listed', 'changed': False})
        self.assertEqual(StoreWorkflowAudit.objects.count(), 1)

    def test_unknown_slug_and_bad_arguments(self):
        with self.assertRaises(CommandError):
            call_command('store_workflow_status', 'missing', 'listed', operator='o', reason='r',
                         stdout=StringIO())
        with self.assertRaises(CommandError):
            call_command('store_workflow_status', 'storyboard', 'listed', operator='  ',
                         reason='r', stdout=StringIO())


class StoreLaunchNoticeTests(TestCase):
    def setUp(self):
        self.workflow = StoreWorkflow.objects.get(pk='storyboard')
        StoreWorkflow.objects.filter(pk='storyboard').update(status='listed')
        users = get_user_model().objects
        self.phone_user = users.create_user(username='store-phone-fixture')
        self.email_user = users.create_user(username='store-email-fixture')
        self.google_user = users.create_user(username='store-google-fixture')
        LoginIdentity.objects.create(user=self.phone_user, method='phone', identifier='+8613800000000')
        LoginIdentity.objects.create(user=self.email_user, method='email',
                                     identifier='fixture@example.invalid')
        LoginIdentity.objects.create(user=self.google_user, method='google',
                                     identifier='google-subject-fixture',
                                     provider_email='google-fixture@example.invalid')

    def signup(self, user, notify=True):
        return StoreDemandSignup.objects.create(workflow=self.workflow, user=user, notify=notify)

    def run_notices(self, **kwargs):
        out = StringIO()
        call_command('send_store_launch_notices', 'storyboard', stdout=out, **kwargs)
        return json.loads(out.getvalue())

    def test_dry_run_writes_nothing_and_send_refuses_preparing(self):
        StoreWorkflow.objects.filter(pk='storyboard').update(status='preparing')
        self.signup(self.email_user)
        with patch('backend.email.send_store_launch_notice') as sender:
            result = self.run_notices()
        self.assertEqual(result['mode'], 'dry-run')
        self.assertEqual(result['waiting_email_channel'], 1)
        self.assertEqual(StoreLaunchNotice.objects.count(), 0)
        sender.assert_not_called()
        with self.assertRaisesRegex(CommandError, 'WORKFLOW_NOT_LISTED'):
            self.run_notices(send=True)

    def test_phone_user_waits_for_sms_channel_and_never_falls_back_to_email(self):
        self.signup(self.phone_user)
        with patch('backend.email.send_store_launch_notice') as mailer, \
                patch('backend.sms.send_notice') as texter:
            result = self.run_notices(send=True)
        self.assertEqual(result['waiting_sms_channel'], 1)
        self.assertEqual(result['sent'], 0)
        self.assertEqual(StoreLaunchNotice.objects.count(), 0)
        mailer.assert_not_called()
        texter.assert_not_called()

    @override_settings(**SMS_READY)
    def test_phone_user_receives_one_sms_and_rerun_does_not_resend(self):
        self.signup(self.phone_user)
        with patch('backend.sms.send_notice', return_value='serial-fixture') as texter:
            result = self.run_notices(send=True)
            self.assertEqual((result['eligible_sms'], result['sent']), (1, 1))
            texter.assert_called_once_with('+8613800000000', '123', ['商品分镜'])
            notice = StoreLaunchNotice.objects.get()
            self.assertEqual((notice.state, notice.channel, notice.attempts,
                              notice.provider_reference), ('sent', 'sms', 1, 'serial-fixture'))
            self.assertIsNotNone(notice.sent_at)
            again = self.run_notices(send=True)
            self.assertEqual(again['already_sent'], 1)
            self.assertEqual(texter.call_count, 1)

    @override_settings(**EMAIL_READY)
    def test_email_and_google_users_receive_template_with_detail_url(self):
        self.signup(self.email_user)
        self.signup(self.google_user)
        with patch('backend.email.send_store_launch_notice', return_value='message-fixture') as mailer:
            result = self.run_notices(send=True)
        self.assertEqual((result['eligible_email'], result['sent']), (2, 2))
        expected = {'workflow_name': '商品分镜', 'workflow_name_en': 'Product storyboard',
                    'detail_url': 'https://sagegogo.com/pages/store-storyboard.html'}
        calls = {call.args[0]: call.args for call in mailer.call_args_list}
        self.assertEqual(calls['fixture@example.invalid'],
                         ('fixture@example.invalid', '124', expected))
        self.assertEqual(calls['google-fixture@example.invalid'],
                         ('google-fixture@example.invalid', '124', expected))
        self.assertEqual(StoreLaunchNotice.objects.filter(state='sent').count(), 2)

    @override_settings(**EMAIL_READY)
    def test_opt_outs_are_skipped_and_preference_change_applies_on_rerun(self):
        self.signup(self.email_user, notify=False)
        row = self.signup(self.google_user)
        AccountProfile.objects.create(user=self.google_user, product_updates=False)
        with patch('backend.email.send_store_launch_notice', return_value='m') as mailer:
            result = self.run_notices(send=True)
            self.assertEqual(result['skipped_notify_off'], 1)
            self.assertEqual(result['skipped_product_updates_off'], 1)
            mailer.assert_not_called()
            AccountProfile.objects.filter(user=self.google_user).update(product_updates=True)
            again = self.run_notices(send=True)
            self.assertEqual((again['eligible_email'], again['sent']), (1, 1))
            self.assertEqual(mailer.call_count, 1)
        self.assertTrue(StoreLaunchNotice.objects.get(signup=row).state == 'sent')

    @override_settings(**EMAIL_READY)
    def test_missing_contact_is_skipped(self):
        user = get_user_model().objects.create_user(username='store-no-contact-fixture')
        self.signup(user)
        with patch('backend.email.send_store_launch_notice') as mailer:
            result = self.run_notices(send=True)
        self.assertEqual(result['skipped_no_contact'], 1)
        self.assertEqual(StoreLaunchNotice.objects.count(), 0)
        mailer.assert_not_called()

    @override_settings(**SMS_READY)
    def test_provider_failure_is_recorded_and_retried_on_rerun(self):
        self.signup(self.phone_user)
        with patch('backend.sms.send_notice', side_effect=OSError('SMS_DELIVERY_FAILED')) as texter:
            result = self.run_notices(send=True)
        self.assertEqual(result['failed'], 1)
        notice = StoreLaunchNotice.objects.get()
        self.assertEqual((notice.state, notice.failure_reason, notice.attempts),
                         ('failed', 'DELIVERY_FAILED', 1))
        with patch('backend.sms.send_notice', return_value='serial-retry') as texter:
            again = self.run_notices(send=True)
        self.assertEqual((again['eligible_sms'], again['sent']), (1, 1))
        notice.refresh_from_db()
        self.assertEqual((notice.state, notice.attempts, notice.provider_reference),
                         ('sent', 2, 'serial-retry'))

    @override_settings(**SMS_READY)
    def test_stuck_sending_is_reported_unknown_and_never_retried(self):
        row = self.signup(self.phone_user)
        StoreLaunchNotice.objects.create(signup=row, channel='sms', state='sending', attempts=1)
        with patch('backend.sms.send_notice') as texter:
            result = self.run_notices(send=True)
        self.assertEqual(result['outcome_unknown'], 1)
        self.assertEqual(result['sent'], 0)
        texter.assert_not_called()
        self.assertEqual(StoreLaunchNotice.objects.get().state, 'sending')

    @override_settings(**SMS_READY, **EMAIL_READY)
    def test_command_output_never_contains_identifiers(self):
        self.signup(self.phone_user)
        self.signup(self.email_user)
        with patch('backend.sms.send_notice', return_value='serial-x'), \
                patch('backend.email.send_store_launch_notice', return_value='message-x'):
            out = StringIO()
            call_command('send_store_launch_notices', 'storyboard', send=True, stdout=out)
        output = out.getvalue()
        self.assertNotIn('+8613800000000', output)
        self.assertNotIn('13800000000', output)
        self.assertNotIn('fixture@example.invalid', output)
        result = json.loads(output)
        self.assertEqual(result['sent'], 2)
