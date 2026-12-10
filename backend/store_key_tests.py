"""Sage Store M4 tests: API keys, account budget, device-code grant and remote MCP."""
import hashlib
import json
import re
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from .models import (AuditEvent, BillingAccount, Membership, StoreApiKey, StoreDemandSignup,
                     StoreDeviceAuth, StoreKeyCall, StoreWorkflow)
from .store_keys import DEVICE_GRANT, KEY_LIMIT, install_url, mcp_url, site

FULL_KEY = re.compile(r'sk-sage-[0-9a-f]{4}-[a-z2-7]{32}')
TOOLS = ['sage_search', 'sage_describe', 'sage_upload', 'sage_quote', 'sage_run', 'sage_provide_input',
         'sage_get_run', 'sage_accept', 'sage_appeal', 'sage_balance']
SETTINGS = {'name': 'Codex', 'workflows': [], 'monthly_budget': 500, 'per_run_cap': 100, 'validity_days': 90}


def form(path, data, **headers):
    return Client().post(path, urlencode(data), content_type='application/x-www-form-urlencoded', **headers)


def make_user(name):
    return get_user_model().objects.create_user(username=name, first_name=name)


def personal(user):
    account = BillingAccount.objects.create(kind='personal', name=user.first_name + ' · 个人', personal_owner=user)
    Membership.objects.create(account=account, user=user, role='owner')
    return account


class StoreKeyBase(TestCase):
    def setUp(self):
        self.owner = make_user('owner')
        self.account = personal(self.owner)
        self.client = self.login(self.owner)

    def login(self, user, account=None):
        client = Client(enforce_csrf_checks=True)
        client.force_login(user)
        session = client.get('/api/auth/session').json()
        if account is not None and session['active_account_id'] != str(account.pk):
            client.post('/api/billing/accounts/select', json.dumps({'account_id': str(account.pk)}),
                        content_type='application/json', HTTP_X_CSRFTOKEN=session['csrf_token'])
            session = client.get('/api/auth/session').json()
        client.csrf, client.active = session['csrf_token'], session['active_account_id']
        return client

    def post(self, path, data, client=None, account=True):
        client = client or self.client
        headers = {'HTTP_X_CSRFTOKEN': client.csrf}
        if account:
            headers['HTTP_X_BILLING_ACCOUNT'] = client.active
        return client.post(path, json.dumps(data), content_type='application/json', **headers)

    def new_key(self, client=None, **changes):
        response = self.post('/api/store/keys', {**SETTINGS, **changes}, client)
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()

    def mcp(self, key, method, params=None, id_=1, **headers):
        body = {'jsonrpc': '2.0', 'method': method}
        if id_ is not None:
            body['id'] = id_
        if params is not None:
            body['params'] = params
        if key is not None:
            headers['HTTP_AUTHORIZATION'] = 'Bearer ' + key
        return Client().post('/mcp/v1', json.dumps(body), content_type='application/json', **headers)

    def call(self, key, name, arguments=None):
        response = self.mcp(key, 'tools/call', {'name': name, 'arguments': arguments or {}})
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()['result']


class KeyConsoleTests(StoreKeyBase):
    def test_console_requires_login_and_owner_or_admin(self):
        anonymous = Client()
        self.assertEqual(anonymous.get('/api/store/keys').status_code, 401)
        data = self.client.get('/api/store/keys').json()
        self.assertEqual((data['role'], data['can_manage'], data['count'], data['limit']), ('owner', True, 0, 20))
        self.assertEqual(data['budget'], {'monthly_budget': None, 'month_used': '0', 'remaining': None})
        self.assertEqual([item['slug'] for item in data['workflows']],
                         ['content-review', 'storyboard', 'data-collect', 'ad-diagnosis', 'viral-remake'])
        self.assertEqual((data['balance'], data['balance_scope']), ('0', 'account'))
        business = BillingAccount.objects.create(kind='business', name='众妙之门')
        Membership.objects.create(account=business, user=make_user('boss'), role='owner')
        member = make_user('member')
        Membership.objects.create(account=business, user=member, role='member')
        member_client = self.login(member)
        response = member_client.get('/api/store/keys')
        self.assertEqual((response.status_code, response.json()['error']['code']), (403, 'FORBIDDEN'))

    def test_create_shows_full_key_once_and_stores_only_hash(self):
        created = self.new_key()
        full = created['key']
        self.assertRegex(full, FULL_KEY)
        item = created['item']
        self.assertEqual(item['display'], full[:17] + '…' + full[-4:])
        self.assertEqual((item['status'], item['source'], item['validity_days']), ('active', 'manual', 90))
        row = StoreApiKey.objects.get()
        self.assertEqual(row.key_hash, hashlib.sha256(full.encode()).hexdigest())
        for field in row._meta.concrete_fields:
            self.assertNotIn(full, str(getattr(row, field.attname)))
        listed = self.client.get('/api/store/keys').json()
        self.assertNotIn(full, json.dumps(listed))
        self.assertEqual(listed['count'], 1)
        self.assertTrue(AuditEvent.objects.filter(action='store.key_created', account=self.account).exists())

    def test_create_validation(self):
        bad = [{'per_run_cap': 600}, {'validity_days': 30}, {'validity_days': True}, {'monthly_budget': 0},
               {'name': '  '}, {'name': 'x' * 61}, {'workflows': ['storyboard']}, {'workflows': ['nope']},
               {'workflows': 'content-review'}, {'monthly_budget': '500'}]
        for change in bad:
            response = self.post('/api/store/keys', {**SETTINGS, **change})
            self.assertEqual(response.status_code, 422, change)
        missing = self.client.post('/api/store/keys', json.dumps(SETTINGS), content_type='application/json',
                                   HTTP_X_CSRFTOKEN=self.client.csrf)
        self.assertEqual(missing.json()['error']['code'], 'ACCOUNT_CHANGED')
        no_csrf = self.client.post('/api/store/keys', json.dumps(SETTINGS), content_type='application/json',
                                   HTTP_X_BILLING_ACCOUNT=self.client.active)
        self.assertEqual(no_csrf.status_code, 403)
        StoreWorkflow.objects.filter(pk='content-review').update(status='listed')
        self.assertEqual(self.new_key(workflows=['content-review'])['item']['workflows'], ['content-review'])
        self.assertEqual(StoreApiKey.objects.count(), 1)

    def test_limit_of_twenty_and_rotation_at_the_limit(self):
        keys = [self.new_key(name=f'tool {index}') for index in range(KEY_LIMIT)]
        response = self.post('/api/store/keys', SETTINGS)
        self.assertEqual((response.status_code, response.json()['error']['code']), (409, 'KEY_LIMIT_REACHED'))
        self.assertTrue(self.client.get('/api/store/keys').json()['at_limit'])
        rotated = self.post(f"/api/store/keys/{keys[0]['item']['id']}/rotate", {})
        self.assertEqual(rotated.status_code, 201)
        self.assertEqual(self.client.get('/api/store/keys').json()['count'], KEY_LIMIT + 1)
        self.assertEqual(self.post('/api/store/keys', SETTINGS).status_code, 409)
        self.post(f"/api/store/keys/{keys[1]['item']['id']}/revoke", {})
        self.assertEqual(self.post('/api/store/keys', SETTINGS).status_code, 201)
        self.assertEqual(self.post('/api/store/keys', SETTINGS).status_code, 409)

    def test_rotation_keeps_old_key_for_24_hours(self):
        old = self.new_key()
        response = self.post(f"/api/store/keys/{old['item']['id']}/rotate", {})
        data = response.json()
        self.assertNotEqual(data['key'], old['key'])
        self.assertEqual((data['item']['name'], data['item']['monthly_budget']), ('Codex', 500))
        self.assertEqual(data['old']['status'], 'rotating')
        row = StoreApiKey.objects.get(pk=old['item']['id'])
        self.assertAlmostEqual((row.rotation_ends_at - timezone.now()).total_seconds(), 86400, delta=60)
        self.assertEqual(self.mcp(old['key'], 'ping').status_code, 200)
        self.assertEqual(self.mcp(data['key'], 'ping').status_code, 200)
        self.assertEqual(self.post(f"/api/store/keys/{old['item']['id']}/rotate", {}).json()['error']['code'],
                         'KEY_ROTATING')
        self.assertEqual(self.post(f"/api/store/keys/{old['item']['id']}/update", {'name': 'x'}).status_code, 409)
        StoreApiKey.objects.filter(pk=row.pk).update(rotation_ends_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.mcp(old['key'], 'ping').status_code, 401)
        self.assertEqual(self.mcp(data['key'], 'ping').status_code, 200)
        self.assertEqual(self.client.get('/api/store/keys').json()['count'], 1)

    def test_revoke_only_affects_that_key(self):
        first, second = self.new_key(name='Claude'), self.new_key(name='Cursor')
        self.assertEqual(self.post(f"/api/store/keys/{first['item']['id']}/revoke", {}).status_code, 200)
        response = self.mcp(first['key'], 'ping')
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()['error']['data']['code'], 'KEY_INVALID')
        self.assertEqual((response.json()['error']['data']['keys_url'], response.json()['error']['data']['install_url']),
                         ('https://sagegogo.com/pages/profile.html#api-keys', 'https://store.sagegogo.com/install/market.md'))
        self.assertIn('invalid_token', response['WWW-Authenticate'])
        self.assertEqual(self.mcp(second['key'], 'ping').status_code, 200)
        self.assertEqual(self.post(f"/api/store/keys/{first['item']['id']}/revoke", {}).status_code, 404)

    def test_update_and_owner_only_management(self):
        key = self.new_key()
        response = self.post(f"/api/store/keys/{key['item']['id']}/update", {'monthly_budget': 800, 'name': 'Codex 2'})
        self.assertEqual((response.json()['item']['monthly_budget'], response.json()['item']['name']), (800, 'Codex 2'))
        self.assertEqual(self.post(f"/api/store/keys/{key['item']['id']}/update", {'per_run_cap': 900}).status_code, 422)
        self.assertEqual(self.post(f"/api/store/keys/{key['item']['id']}/update", {}).status_code, 422)
        business = BillingAccount.objects.create(kind='business', name='众妙之门')
        boss, admin = make_user('boss'), make_user('admin')
        Membership.objects.create(account=business, user=boss, role='owner')
        Membership.objects.create(account=business, user=admin, role='billing_admin')
        boss_client, admin_client = self.login(boss), self.login(admin)
        shared = self.new_key(boss_client)
        self.assertEqual(admin_client.get('/api/store/keys').json()['can_manage'], False)
        for path, data in (('/api/store/keys', SETTINGS), ('/api/store/budget', {'monthly_budget': 10}),
                           (f"/api/store/keys/{shared['item']['id']}/rotate", {}),
                           (f"/api/store/keys/{shared['item']['id']}/update", {'name': 'x'})):
            response = self.post(path, data, admin_client)
            self.assertEqual(response.json()['error']['code'], 'OWNER_REQUIRED', path)
        self.assertEqual(self.post(f"/api/store/keys/{key['item']['id']}/revoke", {}, admin_client).status_code, 404)
        self.assertEqual(self.post(f"/api/store/keys/{shared['item']['id']}/revoke", {}, admin_client).status_code, 200)

    def test_account_budget(self):
        response = self.post('/api/store/budget', {'monthly_budget': 2000})
        self.assertEqual(response.json()['budget'], {'monthly_budget': 2000, 'month_used': '0', 'remaining': '2000'})
        self.assertEqual(self.post('/api/store/budget', {'monthly_budget': 0}).status_code, 422)
        self.assertIsNone(self.post('/api/store/budget', {'monthly_budget': None}).json()['budget']['monthly_budget'])

    def test_call_log_and_csv_export(self):
        key = self.new_key()
        self.call(key['key'], 'sage_search')
        self.call(key['key'], 'sage_run', {'quote_id': 'q', 'idempotency_key': 'idem-key-1'})
        data = self.client.get(f"/api/store/keys/{key['item']['id']}/calls").json()
        self.assertEqual([(row['tool'], row['outcome']) for row in data['items']],
                         [('sage_run', 'QUOTE_EXPIRED'), ('sage_search', 'ok')])
        self.assertEqual(data['items'][0]['ip'], '127.0.0.1')
        csv_response = self.client.get(f"/api/store/keys/{key['item']['id']}/calls", {'format': 'csv'})
        self.assertEqual(csv_response['Content-Type'], 'text/csv; charset=utf-8')
        text = csv_response.content.decode('utf-8-sig')
        self.assertTrue(text.startswith('时间,工具,运行编号,来源 IP,结果,credits'))
        self.assertIn('sage_run', text)
        self.assertEqual(self.client.get(f"/api/store/keys/{key['item']['id']}/calls", {'x': '1'}).status_code, 422)


class DeviceGrantTests(StoreKeyBase):
    def start(self, name='Codex'):
        response = form('/oauth/device', {'client_name': name})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response['Cache-Control'], 'no-store')
        return response.json()

    def poll(self, device_code):
        return form('/oauth/token', {'grant_type': DEVICE_GRANT, 'device_code': device_code})

    def confirm(self, code, client=None, account=None, **changes):
        return self.post('/api/store/device/confirm', {
            'code': code, 'account_id': str(account or self.account.pk), 'replace_key_id': None,
            **SETTINGS, **changes}, client, account=False)

    def test_full_device_flow(self):
        started = self.start()
        self.assertRegex(started['user_code'], r'^[B-Z]{4}-[2-9]{4}$')
        self.assertEqual(started['verification_uri'], 'https://sagegogo.com/pages/store-device.html')
        self.assertEqual(started['verification_uri_complete'], started['verification_uri'] + '?code=' + started['user_code'])
        self.assertEqual((started['expires_in'], started['interval']), (900, 5))
        self.assertNotIn(hashlib.sha256(started['device_code'].encode()).hexdigest(), started['device_code'])
        self.assertEqual(self.poll(started['device_code']).json()['error'], 'authorization_pending')
        self.assertEqual(self.poll(started['device_code']).json()['error'], 'slow_down')
        lookup = self.client.get('/api/store/device', {'code': started['user_code'].lower().replace('-', ' ')}).json()
        self.assertEqual((lookup['client_name'], lookup['user_code']), ('Codex', started['user_code']))
        self.assertEqual(lookup['accounts'][0]['role'], 'owner')
        self.assertEqual(lookup['accounts'][0]['balance'], '0')
        account_view = self.client.get('/api/store/device/account',
                                       {'code': started['user_code'], 'account_id': str(self.account.pk)}).json()
        self.assertEqual((account_view['count'], account_view['limit']), (0, 20))
        done = self.confirm(started['user_code'])
        self.assertEqual(done.status_code, 200, done.content)
        item = done.json()['item']
        self.assertEqual((item['source'], item['client_name'], item['name']), ('device', 'Codex', 'Codex'))
        grant = StoreDeviceAuth.objects.get()
        grant.last_polled_at = None
        grant.save()
        token = self.poll(started['device_code'])
        self.assertEqual(token.status_code, 200, token.content)
        body = token.json()
        self.assertRegex(body['access_token'], FULL_KEY)
        self.assertEqual(body['access_token'][:17] + '…' + body['access_token'][-4:], item['display'])
        self.assertEqual((body['token_type'], body['key_name'], body['mcp_url']),
                         ('Bearer', 'Codex', 'https://store.sagegogo.com/mcp/v1'))
        self.assertEqual(StoreApiKey.objects.get().key_hash, hashlib.sha256(body['access_token'].encode()).hexdigest())
        self.assertEqual(self.mcp(body['access_token'], 'ping').status_code, 200)
        self.assertEqual(self.poll(started['device_code']).json()['error'], 'invalid_grant')
        self.assertEqual(self.client.get('/api/store/device', {'code': started['user_code']}).json()['error']['code'],
                         'DEVICE_CODE_USED')

    def test_key_cannot_authenticate_before_collection(self):
        started = self.start()
        self.confirm(started['user_code'])
        key = StoreApiKey.objects.get()
        guess = key.display_prefix + 'a' * 24 + key.last4
        self.assertEqual(self.mcp(guess, 'ping').status_code, 401)

    def test_bad_codes_expiry_and_denial(self):
        self.assertEqual(self.client.get('/api/store/device', {'code': 'BBBB-2222'}).json()['error']['code'],
                         'DEVICE_CODE_INVALID')
        self.assertEqual(self.client.get('/api/store/device', {'code': '<script>'}).status_code, 404)
        started = self.start()
        StoreDeviceAuth.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        response = self.client.get('/api/store/device', {'code': started['user_code']})
        self.assertEqual((response.status_code, response.json()['error']['code']), (410, 'DEVICE_CODE_EXPIRED'))
        self.assertEqual(self.confirm(started['user_code']).status_code, 410)
        self.assertEqual(self.poll(started['device_code']).json()['error'], 'expired_token')
        denied = self.start('Cursor')
        self.assertEqual(self.post('/api/store/device/deny', {'code': denied['user_code']}, account=False).status_code, 200)
        self.assertEqual(self.poll(denied['device_code']).json()['error'], 'access_denied')
        self.assertEqual(self.poll('x' * 43).json()['error'], 'invalid_grant')
        wrong = form('/oauth/token', {'grant_type': 'password', 'device_code': 'x'})
        self.assertEqual(wrong.json()['error'], 'unsupported_grant_type')
        self.assertEqual(form('/oauth/device', {}).json()['error'], 'invalid_request')
        multipart = Client().post('/oauth/device', {'client_name': 'x'})
        self.assertEqual(multipart.json()['error'], 'invalid_request')
        self.assertEqual(Client().get('/oauth/device').status_code, 405)
        cross = form('/oauth/device', {'client_name': 'x'}, HTTP_ORIGIN='https://evil.example')
        self.assertEqual(cross.status_code, 400)
        for origin in ('https://sagegogo.com', 'https://store.sagegogo.com'):
            self.assertEqual(form('/oauth/device', {'client_name': 'x'}, HTTP_ORIGIN=origin).status_code, 200)
        json_start = Client().post('/oauth/device', json.dumps({'client_name': 'Claude Code'}),
                                   content_type='application/json')
        self.assertEqual(json_start.status_code, 200)

    def test_only_owner_confirms(self):
        business = BillingAccount.objects.create(kind='business', name='众妙之门')
        Membership.objects.create(account=business, user=make_user('boss'), role='owner')
        Membership.objects.create(account=business, user=self.owner, role='member')
        started = self.start()
        lookup = self.client.get('/api/store/device', {'code': started['user_code']}).json()
        self.assertEqual([(item['kind'], item['role'], item['balance']) for item in lookup['accounts']],
                         [('personal', 'owner', '0'), ('business', 'member', None)])
        response = self.client.get('/api/store/device/account',
                                   {'code': started['user_code'], 'account_id': str(business.pk)})
        self.assertEqual((response.status_code, response.json()['error']['code']), (403, 'OWNER_REQUIRED'))
        response = self.confirm(started['user_code'], account=business.pk)
        self.assertEqual(response.json()['error']['code'], 'OWNER_REQUIRED')
        self.assertEqual(response.json()['error']['message'], '请让账户所有者确认这次授权。')
        stranger = BillingAccount.objects.create(kind='business', name='别家')
        self.assertEqual(self.confirm(started['user_code'], account=stranger.pk).status_code, 403)
        self.assertEqual(StoreApiKey.objects.count(), 0)

    def test_replace_and_limit(self):
        existing = self.new_key(name='Codex')
        started = self.start()
        response = self.confirm(started['user_code'], replace_key_id=existing['item']['id'])
        self.assertEqual(response.json()['replaced']['status'], 'rotating')
        old = StoreApiKey.objects.get(pk=existing['item']['id'])
        self.assertIsNotNone(old.rotation_ends_at)
        for index in range(KEY_LIMIT - 1):
            self.new_key(name=f'tool {index}')
        more = self.start('Another')
        self.assertTrue(self.client.get('/api/store/device/account', {
            'code': more['user_code'], 'account_id': str(self.account.pk)}).json()['at_limit'])
        response = self.confirm(more['user_code'])
        self.assertEqual((response.status_code, response.json()['error']['code']), (409, 'KEY_LIMIT_REACHED'))

    def test_unclaimed_key_is_retired_and_replacement_undone(self):
        existing = self.new_key(name='Codex')
        started = self.start()
        self.confirm(started['user_code'], replace_key_id=existing['item']['id'])
        StoreDeviceAuth.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.poll(started['device_code']).json()['error'], 'expired_token')
        grant = StoreDeviceAuth.objects.get()
        self.assertEqual(grant.state, 'unclaimed')
        self.assertIsNotNone(StoreApiKey.objects.get(pk=grant.api_key_id).revoked_at)
        self.assertIsNone(StoreApiKey.objects.get(pk=existing['item']['id']).rotation_ends_at)
        self.assertEqual(self.client.get('/api/store/keys').json()['count'], 1)

    def test_two_tools_get_their_own_keys(self):
        tokens = []
        for name in ('社媒 Agent', 'VOC Agent'):
            started = self.start(name)
            self.confirm(started['user_code'], name=name)
            tokens.append(self.poll(started['device_code']).json()['access_token'])
        self.assertNotEqual(*tokens)
        first = StoreApiKey.objects.get(key_hash=hashlib.sha256(tokens[0].encode()).hexdigest())
        self.post(f'/api/store/keys/{first.pk}/revoke', {})
        self.assertEqual(self.mcp(tokens[0], 'ping').status_code, 401)
        self.assertEqual(self.mcp(tokens[1], 'ping').status_code, 200)


class RemoteMcpTests(StoreKeyBase):
    def setUp(self):
        super().setUp()
        self.key = self.new_key()['key']

    def test_protocol_basics(self):
        self.assertEqual(self.mcp(None, 'initialize').status_code, 401)
        response = self.mcp(self.key, 'initialize', {'protocolVersion': '2025-03-26', 'capabilities': {},
                                                     'clientInfo': {'name': 'test', 'version': '1'}})
        result = response.json()['result']
        self.assertEqual((result['protocolVersion'], result['serverInfo']['name']), ('2025-03-26', 'sage-store'))
        self.assertIn('tools', result['capabilities'])
        self.assertTrue(result['instructions'].endswith('https://store.sagegogo.com/install/market.md'))
        self.assertEqual(self.mcp(self.key, 'initialize', {'protocolVersion': '1999-01-01'}).json()['result'][
            'protocolVersion'], '2025-06-18')
        self.assertEqual(self.mcp(self.key, 'notifications/initialized', id_=None).status_code, 202)
        tools = self.mcp(self.key, 'tools/list').json()['result']['tools']
        self.assertEqual([tool['name'] for tool in tools], TOOLS)
        self.assertTrue(all(tool['inputSchema']['type'] == 'object' for tool in tools))
        self.assertEqual(self.mcp(self.key, 'resources/list').json()['error']['code'], -32601)
        self.assertEqual(Client().get('/mcp/v1').status_code, 405)
        batch = Client().post('/mcp/v1', '[]', content_type='application/json', HTTP_AUTHORIZATION='Bearer ' + self.key)
        self.assertEqual(batch.status_code, 400)
        self.assertEqual(Client().post('/mcp/v1', '{', content_type='application/json').json()['error']['code'], -32700)
        cross = self.mcp(self.key, 'ping', HTTP_ORIGIN='https://evil.example')
        self.assertEqual(cross.status_code, 403)
        self.assertEqual(self.mcp(self.key, 'ping', HTTP_ORIGIN='https://store.sagegogo.com').status_code, 200)
        self.assertEqual(self.mcp(self.key, 'tools/call', {'name': 'sage.search'}).json()['error']['code'], -32602)
        self.assertEqual(self.mcp('sk-sage-0000-' + 'a' * 32, 'ping').status_code, 401)

    def test_search_describe_and_balance(self):
        result = self.call(self.key, 'sage_search')
        self.assertEqual(result['structuredContent']['items'], [])
        self.assertIn('include_market', result['structuredContent']['hint'])
        market = self.call(self.key, 'sage_search', {'include_market': True})['structuredContent']['items']
        self.assertEqual([item['workflow'] for item in market],
                         ['content-review', 'storyboard', 'data-collect', 'ad-diagnosis', 'viral-remake'])
        self.assertEqual((market[0]['status'], market[0]['available'], market[0]['price']),
                         ('preparing', False, '10 credits / 图（占位价）'))
        filtered = self.call(self.key, 'sage_search', {'include_market': True, 'query': '分镜'})['structuredContent']
        self.assertEqual([item['workflow'] for item in filtered['items']], ['storyboard'])
        english = self.call(self.key, 'sage_describe', {'workflow': 'content-review', 'lang': 'en'})['structuredContent']
        self.assertEqual(english['name'], 'Industrial-grade content review')
        self.assertTrue(english['detail_url'].endswith('/pages/store-content-review-en.html'))
        self.assertIn('appeal', english)
        self.assertEqual(json.loads(self.call(self.key, 'sage_describe', {'workflow': 'x'})['content'][0]['text'])[
            'error']['code'], 'WORKFLOW_NOT_FOUND')
        balance = self.call(self.key, 'sage_balance')['structuredContent']
        self.assertEqual((balance['credits_available'], balance['credits_scope'], balance['per_run_cap']),
                         ('0', 'account', 100))
        self.assertEqual(balance['key_budget'], {'monthly_budget': 500, 'month_used': '0', 'reserved': '0',
                                                 'remaining': '500'})

    def test_quote_gates_and_unknown_runs(self):
        result = self.call(self.key, 'sage_quote', {'workflow': 'storyboard', 'inputs': {}})
        self.assertTrue(result['isError'])
        self.assertEqual(result['structuredContent']['error']['code'], 'WORKFLOW_NOT_READY')
        self.assertEqual(result['structuredContent']['error']['message'], '这个工作流正在准备，暂不能报价，请到网页登记需求。')
        self.assertEqual(result['structuredContent']['error']['detail_url'],
                         'https://sagegogo.com/pages/store-storyboard.html')
        self.call(self.key, 'sage_quote', {'workflow': 'storyboard', 'inputs': {}})
        self.assertEqual(StoreDemandSignup.objects.count(), 0)
        StoreWorkflow.objects.filter(pk='content-review').update(status='listed')
        result = self.call(self.key, 'sage_quote', {'workflow': 'content-review', 'inputs': {}})
        self.assertEqual(result['structuredContent']['error']['code'], 'WORKFLOW_NOT_ENABLED')
        self.assertIn('#api-keys', result['structuredContent']['error']['enable_url'])
        codes = {name: self.call(self.key, name, args)['structuredContent']['error']['code'] for name, args in (
            ('sage_upload', {'filename': 'a.png', 'content_base64': ''}),
            ('sage_run', {'quote_id': 'q', 'idempotency_key': 'idem-key-1'}),
            ('sage_provide_input', {'run_id': 'r', 'answers': {}}), ('sage_get_run', {'run_id': 'r'}),
            ('sage_accept', {'run_id': 'r'}), ('sage_appeal', {'run_id': 'r', 'reason': 'x'}))}
        self.assertEqual(codes, {'sage_upload': 'INPUT_INVALID', 'sage_run': 'QUOTE_EXPIRED',
                                 'sage_provide_input': 'RUN_NOT_FOUND', 'sage_get_run': 'RUN_NOT_FOUND',
                                 'sage_accept': 'RUN_NOT_FOUND', 'sage_appeal': 'RUN_NOT_FOUND'})
        for args in ({'workflow': 1, 'inputs': {}}, {'workflow': 'x'}, {'workflow': 'x', 'inputs': {}, 'extra': 1}):
            result = self.call(self.key, 'sage_quote', args)
            self.assertEqual(result['structuredContent']['error']['code'], 'INVALID_ARGUMENTS', args)
        self.assertEqual(self.call(self.key, 'sage_search', {'lang': 'fr'})['structuredContent']['error']['code'],
                         'INVALID_ARGUMENTS')
        self.assertEqual(StoreKeyCall.objects.filter(tool='sage_quote').count(), 6)

    def test_rate_limit_per_key(self):
        other = self.new_key(name='other')['key']
        for _ in range(60):
            self.assertEqual(self.mcp(self.key, 'ping').status_code, 200)
        limited = self.mcp(self.key, 'ping')
        self.assertEqual(limited.status_code, 429)
        self.assertEqual(limited.json()['error']['data']['code'], 'RATE_LIMITED')
        self.assertTrue(1 <= int(limited['Retry-After']) <= 60)
        self.assertEqual(self.mcp(other, 'ping').status_code, 200)
        StoreApiKey.objects.filter(key_hash=hashlib.sha256(self.key.encode()).hexdigest()).update(
            rate_window_at=timezone.now() - timedelta(seconds=61))
        self.assertEqual(self.mcp(self.key, 'ping').status_code, 200)

    def test_last_used_is_recorded(self):
        self.mcp(self.key, 'ping')
        self.assertIsNotNone(StoreApiKey.objects.get().last_used_at)


class InstallGuideTests(TestCase):
    def test_market_md_matches_the_service(self):
        text = (Path(settings.BASE_DIR) / 'install' / 'market.md').read_text(encoding='utf-8')
        self.assertTrue(text.startswith('---\nname: sage-store\n'))
        for name in TOOLS:
            self.assertIn('`' + name + '`', text)
        self.assertNotRegex(text, r'sage\.[a-z]')
        for url in ('https://store.sagegogo.com/mcp/v1', 'https://store.sagegogo.com/oauth/device',
                    'https://store.sagegogo.com/oauth/token', DEVICE_GRANT,
                    'https://sagegogo.com/pages/profile.html#api-keys'):
            self.assertIn(url, text)
        self.assertNotRegex(text, r'https://sagegogo\.com/(mcp|oauth)/')
        self.assertNotRegex(text, r'sk-sage-[0-9a-f]{4}-[a-z2-7]{8}')
        self.assertIn('不要替用户登记', text)

    def test_public_store_origin_is_configurable(self):
        with override_settings(STORE_PUBLIC_URL='https://store.example.test/'):
            self.assertEqual((mcp_url(), install_url()),
                             ('https://store.example.test/mcp/v1', 'https://store.example.test/install/market.md'))
            self.assertEqual(site(), 'https://sagegogo.com')
        for unsafe in ('http://store.sagegogo.com', 'https://store.sagegogo.com/?x=1', ''):
            with override_settings(STORE_PUBLIC_URL=unsafe):
                self.assertEqual(mcp_url(), 'https://store.sagegogo.com/mcp/v1')
