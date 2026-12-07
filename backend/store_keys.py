"""Sage Store M4: API keys, the account monthly budget and the device-code grant."""
import csv
import hashlib
import io
import json
import re
import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import RequestDataTooBig
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.debug import sensitive_variables

from .http import client_ip, error
from .models import (AuditEvent, BillingAccount, Membership, StoreAccountBudget, StoreApiKey,
                     StoreDeviceAuth, StoreKeyCall, StoreWorkflow)
from .store import WORKFLOW_CATALOG, _https_origin, _site_url

KEY_LIMIT = 20
VALIDITY_DAYS = (90, 180, 365)
ROTATION_GRACE = timedelta(hours=24)
DEVICE_TTL = timedelta(minutes=15)
# Gives the polling tool time to collect a key approved near the end of the 15 minutes.
PICKUP_TTL = timedelta(minutes=10)
POLL_INTERVAL = 5
MAX_CREDITS = 10_000_000
CALLS_PAGE = 50
EXPORT_LIMIT = 10_000
DEVICE_GRANT = 'urn:ietf:params:oauth:grant-type:device_code'
KEY_PATTERN = re.compile(r'sk-sage-[0-9a-f]{4}-[a-z2-7]{32}')
_B32 = 'abcdefghijklmnopqrstuvwxyz234567'
_CODE_LETTERS = 'BCDFGHJKLMNPQRSTVWXZ'
_CODE_DIGITS = '23456789'
_ORDER = {slug: index for index, (slug, _, _) in enumerate(WORKFLOW_CATALOG)}


def site():
    return _site_url() or 'https://sagegogo.com'


def store_public():
    return _https_origin(getattr(settings, 'STORE_PUBLIC_URL', '')) or 'https://store.sagegogo.com'


def mcp_url():
    return store_public() + '/mcp/v1'


def install_url():
    return store_public() + '/install/market.md'


def cross_site(origin):
    return bool(origin) and origin not in (site(), store_public())


def key_hash(full):
    return hashlib.sha256(full.encode('ascii')).hexdigest()


def _random(length):
    return ''.join(secrets.choice(_B32) for _ in range(length))


def _compose(account, head, middle, tail):
    return f'sk-sage-{account.pk.hex[:4]}-{head}{middle}{tail}'


def usable(key, now=None):
    now = now or timezone.now()
    return (key.revoked_at is None and key.expires_at > now and
            (key.rotation_ends_at is None or key.rotation_ends_at > now))


def active_keys(account, now):
    return StoreApiKey.objects.filter(account=account, revoked_at__isnull=True, expires_at__gt=now).filter(
        Q(rotation_ends_at__isnull=True) | Q(rotation_ends_at__gt=now))


def _limit_reached(account, now):
    """Keys being rotated out do not hold a slot, so rotating never needs a free one."""
    return active_keys(account, now).filter(rotation_ends_at__isnull=True).count() >= KEY_LIMIT


def month_start(now):
    return timezone.localtime(now).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def month_spent(account, key=None):
    """Credits settled this calendar month by Store runs started with keys (net of appeal refunds)."""
    from .store_runs import month_spent as spent
    return spent(account, key)


def month_reserved(account, key=None):
    from .store_runs import month_reserved as reserved
    return reserved(account, key)


def display(key):
    return key.display_prefix + '…' + key.last4


def key_status(key, now):
    if key.rotation_ends_at is not None:
        return 'rotating'
    return 'expiring' if key.expires_at - now <= timedelta(days=7) else 'active'


def _recent(keys):
    return sorted(keys, key=lambda key: (key.last_used_at is None,
                                         -(key.last_used_at or key.created_at).timestamp()))


def key_dict(key, now):
    return {'id': str(key.pk), 'name': key.name, 'display': display(key), 'prefix': key.display_prefix,
            'last4': key.last4, 'workflows': list(key.workflows), 'monthly_budget': key.monthly_budget,
            'per_run_cap': key.per_run_cap, 'month_used': str(month_spent(key.account, key)),
            'reserved': str(month_reserved(key.account, key)),
            'validity_days': key.validity_days, 'expires_at': key.expires_at.isoformat(),
            'rotation_ends_at': key.rotation_ends_at.isoformat() if key.rotation_ends_at else None,
            'last_used_at': key.last_used_at.isoformat() if key.last_used_at else None,
            'created_at': key.created_at.isoformat(), 'created_by': key.created_by.first_name,
            'source': key.source, 'client_name': key.client_name, 'status': key_status(key, now)}


def budget_dict(account):
    row = StoreAccountBudget.objects.filter(account=account).first()
    monthly = row.monthly_budget if row else None
    used = month_spent(account)
    return {'monthly_budget': monthly, 'month_used': str(used),
            'remaining': None if monthly is None else str(max(0, monthly - used))}


def workflows_list(account=None):
    """Beta accounts see their beta workflows as listed."""
    from .store_runs import beta_slugs
    beta = beta_slugs(account) if account is not None else set()
    rows = sorted(StoreWorkflow.objects.all(), key=lambda row: (_ORDER.get(row.slug, len(_ORDER)), row.slug))
    return [{'slug': row.slug, 'name_zh': row.name_zh, 'name_en': row.name_en,
             'status': 'listed' if row.slug in beta else row.status} for row in rows]


def account_balance(account):
    """Business keys spend only the company's shared Credits, never a member's seat Credits."""
    from .commerce.billing import _business_task_credit_scope, _lock_account, _text, credits_summary
    scope = 'business_shared' if account.kind == 'business' else 'account'
    try:
        if account.kind == 'business':
            with transaction.atomic():
                return _text(_business_task_credit_scope(_lock_account(account))['shared_available']), scope
        return credits_summary(account)['available'], scope
    except ValueError:
        return None, scope


def _audit(request, account, action, actor=True):
    AuditEvent.objects.create(actor=request.user if actor else None, account=account, action=action,
                              request_id=request.request_id)


def _credits(value):
    if type(value) is not int or not 1 <= value <= MAX_CREDITS:
        raise ValueError('INVALID_REQUEST')
    return value


def _name(value, limit=60):
    if not isinstance(value, str):
        raise ValueError('INVALID_REQUEST')
    value = value.strip()
    if not 1 <= len(value) <= limit or any(ord(char) < 32 or 127 <= ord(char) < 160 for char in value):
        raise ValueError('INVALID_REQUEST')
    return value


def _workflows(value, current=(), account=None):
    """Only listed (or beta, for this account) workflows can be newly enabled; ones already on the key may stay."""
    from .store_runs import beta_slugs
    if (not isinstance(value, list) or len(value) > len(_ORDER) or
            any(not isinstance(slug, str) for slug in value) or len(set(value)) != len(value)):
        raise ValueError('INVALID_REQUEST')
    listed = set(StoreWorkflow.objects.filter(status='listed').values_list('slug', flat=True))
    if account is not None:
        listed |= beta_slugs(account)
    if any(slug not in listed and slug not in current for slug in value):
        raise ValueError('INVALID_REQUEST')
    return sorted(value, key=lambda slug: _ORDER.get(slug, len(_ORDER)))


def _key_settings(data, account=None):
    result = {'name': _name(data['name']), 'workflows': _workflows(data['workflows'], account=account),
              'monthly_budget': _credits(data['monthly_budget']), 'per_run_cap': _credits(data['per_run_cap'])}
    if type(data['validity_days']) is not int or data['validity_days'] not in VALIDITY_DAYS:
        raise ValueError('INVALID_REQUEST')
    result['validity_days'] = data['validity_days']
    if result['per_run_cap'] > result['monthly_budget']:
        raise ValueError('INVALID_REQUEST')
    return result


@sensitive_variables()
def _create_key(user, account, settings_, *, source, client_name='', now, collect_later=False):
    """With collect_later the key cannot authenticate until the device grant completes it."""
    for _ in range(5):
        head, tail = _random(4), _random(4)
        full = None if collect_later else _compose(account, head, _random(24), tail)
        stored = key_hash(full) if full else hashlib.sha256(secrets.token_bytes(32)).hexdigest()
        try:
            with transaction.atomic():
                key = StoreApiKey.objects.create(
                    account=account, name=settings_['name'], display_prefix=f'sk-sage-{account.pk.hex[:4]}-{head}',
                    last4=tail, key_hash=stored, workflows=settings_['workflows'],
                    monthly_budget=settings_['monthly_budget'], per_run_cap=settings_['per_run_cap'],
                    validity_days=settings_['validity_days'],
                    expires_at=now + timedelta(days=settings_['validity_days']), source=source,
                    client_name=client_name, created_by=user)
            return key, full
        except IntegrityError:
            continue
    raise ValueError('CONFIG_INCOMPLETE')


def _retire_grant(grant, now):
    """An approved grant the tool never collected leaves nobody holding the key; retire it."""
    if grant.api_key_id:
        StoreApiKey.objects.filter(pk=grant.api_key_id, revoked_at__isnull=True).update(revoked_at=now)
    if grant.replaced_key_id:
        StoreApiKey.objects.filter(pk=grant.replaced_key_id, revoked_at__isnull=True).update(
            rotation_ends_at=None, replaced_by=None)
    grant.state = 'unclaimed'
    grant.save(update_fields=['state'])


def _expire_unclaimed(account, now):
    for grant in StoreDeviceAuth.objects.select_for_update().filter(account=account, state='approved',
                                                                     expires_at__lte=now):
        _retire_grant(grant, now)


def _member(user, account_id):
    try:
        account_id = uuid.UUID(str(account_id))
    except (ValueError, TypeError, AttributeError):
        return None
    return Membership.objects.select_related('account').filter(
        user=user, account_id=account_id, is_active=True).first()


def _query(request, allowed):
    if set(request.GET) - set(allowed) or any(len(request.GET.getlist(name)) > 1 for name in request.GET):
        raise ValueError('INVALID_REQUEST')
    return request.GET


def _forbidden(request, owner=False):
    if owner:
        return error(request, 'OWNER_REQUIRED', 403, '只有账户所有者能做这项操作。')
    return error(request, 'FORBIDDEN', 403, '只有账户所有者和管理员可以查看 API Key。')


# ---- Key console: active account; the owner manages, billing admins view and revoke ----

def _console_member(request):
    from .views import membership
    member = membership(request)
    if member is None or member.role not in ('owner', 'billing_admin'):
        return None, _forbidden(request)
    expected = request.headers.get('X-Billing-Account')
    if (request.method != 'GET' and not expected) or (expected and expected != str(member.account_id)):
        return None, error(request, 'ACCOUNT_CHANGED', 409, '当前账户已改变，请刷新确认后重新操作。')
    return member, None


def console(request):
    member, denied = _console_member(request)
    if denied:
        return denied
    _query(request, ())
    now = timezone.now()
    account = member.account
    with transaction.atomic():
        _expire_unclaimed(account, now)
    keys = _recent(active_keys(account, now).select_related('created_by', 'account'))
    balance, scope = account_balance(account)
    return JsonResponse({
        'account': {'id': str(account.pk), 'name': account.name, 'kind': account.kind},
        'role': member.role, 'can_manage': member.role == 'owner', 'can_revoke': True,
        'limit': KEY_LIMIT, 'count': len(keys), 'at_limit': _limit_reached(account, now),
        'budget': budget_dict(account), 'balance': balance, 'balance_scope': scope,
        'keys': [key_dict(key, now) for key in keys], 'workflows': workflows_list(account)})


@sensitive_variables()
def create(request):
    from .views import payload
    member, denied = _console_member(request)
    if denied:
        return denied
    if member.role != 'owner':
        return _forbidden(request, owner=True)
    _query(request, ())
    settings_ = _key_settings(payload(request, ('name', 'workflows', 'monthly_budget', 'per_run_cap',
                                                'validity_days')), member.account)
    now = timezone.now()
    with transaction.atomic():
        account = BillingAccount.objects.select_for_update().get(pk=member.account_id)
        if _limit_reached(account, now):
            return error(request, 'KEY_LIMIT_REACHED', 409, '这个账户已有 20 把 Key，请先吊销不用的。')
        key, full = _create_key(request.user, account, settings_, source='manual', now=now)
        _audit(request, account, 'store.key_created')
    return JsonResponse({'key': full, 'item': key_dict(key, now)}, status=201)


def _locked_key(account_id, key_id, now):
    try:
        key_id = uuid.UUID(str(key_id))
    except ValueError:
        return None
    key = StoreApiKey.objects.select_for_update().select_related('created_by', 'account').filter(
        pk=key_id, account_id=account_id).first()
    return key if key is not None and usable(key, now) else None


def _missing_key(request):
    return error(request, 'KEY_NOT_FOUND', 404, '这把 Key 已失效或不存在，请刷新列表。')


def update(request, key_id):
    from .views import payload
    member, denied = _console_member(request)
    if denied:
        return denied
    if member.role != 'owner':
        return _forbidden(request, owner=True)
    _query(request, ())
    data = payload(request, (), optional=('name', 'workflows', 'monthly_budget', 'per_run_cap'))
    if not data:
        raise ValueError('INVALID_REQUEST')
    now = timezone.now()
    with transaction.atomic():
        key = _locked_key(member.account_id, key_id, now)
        if key is None:
            return _missing_key(request)
        if key.rotation_ends_at is not None:
            return error(request, 'KEY_ROTATING', 409, '轮换中的旧 Key 不能修改，请修改新 Key。')
        if 'name' in data:
            key.name = _name(data['name'])
        if 'workflows' in data:
            key.workflows = _workflows(data['workflows'], key.workflows, key.account)
        if 'monthly_budget' in data:
            key.monthly_budget = _credits(data['monthly_budget'])
        if 'per_run_cap' in data:
            key.per_run_cap = _credits(data['per_run_cap'])
        if key.per_run_cap > key.monthly_budget:
            raise ValueError('INVALID_REQUEST')
        key.save(update_fields=['name', 'workflows', 'monthly_budget', 'per_run_cap'])
        _audit(request, key.account, 'store.key_updated')
    return JsonResponse({'item': key_dict(key, now)})


@sensitive_variables()
def rotate(request, key_id):
    from .views import payload
    member, denied = _console_member(request)
    if denied:
        return denied
    if member.role != 'owner':
        return _forbidden(request, owner=True)
    _query(request, ())
    payload(request, ())
    now = timezone.now()
    with transaction.atomic():
        BillingAccount.objects.select_for_update().get(pk=member.account_id)
        old = _locked_key(member.account_id, key_id, now)
        if old is None:
            return _missing_key(request)
        if old.rotation_ends_at is not None:
            return error(request, 'KEY_ROTATING', 409, '这把 Key 已在轮换中。')
        key, full = _create_key(request.user, old.account, {
            'name': old.name, 'workflows': list(old.workflows), 'monthly_budget': old.monthly_budget,
            'per_run_cap': old.per_run_cap, 'validity_days': old.validity_days},
            source=old.source, client_name=old.client_name, now=now)
        old.rotation_ends_at, old.replaced_by = now + ROTATION_GRACE, key
        old.save(update_fields=['rotation_ends_at', 'replaced_by'])
        _audit(request, old.account, 'store.key_rotated')
    return JsonResponse({'key': full, 'item': key_dict(key, now), 'old': key_dict(old, now)}, status=201)


def revoke(request, key_id):
    from .views import payload
    member, denied = _console_member(request)
    if denied:
        return denied
    _query(request, ())
    payload(request, ())
    now = timezone.now()
    with transaction.atomic():
        key = _locked_key(member.account_id, key_id, now)
        if key is None:
            return _missing_key(request)
        key.revoked_at = now
        key.save(update_fields=['revoked_at'])
        _audit(request, key.account, 'store.key_revoked')
    return JsonResponse({'id': str(key.pk), 'revoked_at': now.isoformat()})


def calls(request, key_id):
    member, denied = _console_member(request)
    if denied:
        return denied
    query = _query(request, ('offset', 'format', 'lang'))
    raw_offset = query.get('offset', '0')
    if (not re.fullmatch(r'[0-9]{1,6}', raw_offset) or query.get('format', 'json') not in ('json', 'csv') or
            query.get('lang', 'zh') not in ('zh', 'en')):
        raise ValueError('INVALID_REQUEST')
    try:
        key_id = uuid.UUID(key_id)
    except ValueError:
        return _missing_key(request)
    key = StoreApiKey.objects.filter(pk=key_id, account_id=member.account_id).first()
    if key is None:
        return _missing_key(request)
    rows = StoreKeyCall.objects.filter(key=key).order_by('-created_at', '-id')
    if query.get('format') == 'csv':
        english = query.get('lang') == 'en'
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(['Time', 'Tool', 'Run ID', 'Source IP', 'Result', 'Credits'] if english else
                        ['时间', '工具', '运行编号', '来源 IP', '结果', 'credits'])
        for row in rows[:EXPORT_LIMIT]:
            writer.writerow([timezone.localtime(row.created_at).isoformat(timespec='seconds'), row.tool,
                             row.run_id, row.ip, row.outcome, row.credits])
        response = HttpResponse('\ufeff' + output.getvalue(), content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = f'attachment; filename="sage-key-{key.last4}-calls.csv"'
        return response
    offset = int(raw_offset)
    page = list(rows[offset:offset + CALLS_PAGE + 1])
    return JsonResponse({'offset': offset, 'next_offset': offset + CALLS_PAGE if len(page) > CALLS_PAGE else None,
                         'items': [{'created_at': row.created_at.isoformat(), 'tool': row.tool,
                                    'run_id': row.run_id, 'ip': row.ip, 'outcome': row.outcome,
                                    'credits': row.credits} for row in page[:CALLS_PAGE]]})


def set_budget(request):
    from .views import payload
    member, denied = _console_member(request)
    if denied:
        return denied
    if member.role != 'owner':
        return _forbidden(request, owner=True)
    _query(request, ())
    value = payload(request, ('monthly_budget',))['monthly_budget']
    if value is not None:
        value = _credits(value)
    with transaction.atomic():
        account = BillingAccount.objects.select_for_update().get(pk=member.account_id)
        row = StoreAccountBudget.objects.filter(account=account).first() or StoreAccountBudget(account=account)
        row.monthly_budget, row.updated_by = value, request.user
        row.save()
        _audit(request, account, 'store.budget_updated')
    return JsonResponse({'budget': budget_dict(account)})


# ---- Device grant, browser side (signed-in user holding the code) ----

def normalize_code(value):
    if not isinstance(value, str) or len(value) > 20:
        return None
    value = re.sub(r'[\s\-\u2010-\u2015]', '', value).upper()
    return value if re.fullmatch(f'[{_CODE_LETTERS}]{{4}}[{_CODE_DIGITS}]{{4}}', value) else None


def format_code(code):
    return code[:4] + '-' + code[4:]


def _grant_for(request, raw_code, *, lock=False):
    """Returns (grant, error_response); lookups are throttled per user against code guessing."""
    from .views import throttle
    with transaction.atomic():
        allowed = throttle('store-device-lookup:' + str(request.user.pk), 60)
    if not allowed:
        return None, error(request, 'RATE_LIMITED', 429, '尝试次数过多，请稍后再试。')
    code = normalize_code(raw_code)
    grant = None
    if code is not None:
        rows = StoreDeviceAuth.objects.select_for_update() if lock else StoreDeviceAuth.objects
        grant = rows.filter(user_code=code).first()
    if grant is None:
        return None, error(request, 'DEVICE_CODE_INVALID', 404, '码不正确，请核对后重输。')
    if grant.state == 'pending' and grant.expires_at <= timezone.now():
        return None, error(request, 'DEVICE_CODE_EXPIRED', 410,
                           '这个码已过期（15 分钟有效），请让 AI 工具重新发起授权。')
    if grant.state != 'pending':
        return None, error(request, 'DEVICE_CODE_USED', 409, '这个码已经处理过，请让 AI 工具重新发起授权。')
    return grant, None


def device_lookup(request):
    grant, failed = _grant_for(request, _query(request, ('code',)).get('code'))
    if failed:
        return failed
    accounts = []
    for item in Membership.objects.select_related('account').filter(user=request.user, is_active=True).order_by('id'):
        balance = account_balance(item.account)[0] if item.role == 'owner' else None
        accounts.append({'id': str(item.account_id), 'name': item.account.name, 'kind': item.account.kind,
                         'role': item.role, 'balance': balance})
    return JsonResponse({'user_code': format_code(grant.user_code), 'client_name': grant.client_name,
                         'expires_at': grant.expires_at.isoformat(), 'accounts': accounts})


def device_account(request):
    query = _query(request, ('code', 'account_id'))
    grant, failed = _grant_for(request, query.get('code'))
    if failed:
        return failed
    member = _member(request.user, query.get('account_id'))
    if member is None:
        return error(request, 'FORBIDDEN', 403, '无权访问此账户。')
    if member.role != 'owner':
        return error(request, 'OWNER_REQUIRED', 403, '请让账户所有者确认这次授权。')
    now = timezone.now()
    with transaction.atomic():
        _expire_unclaimed(member.account, now)
    keys = _recent(active_keys(member.account, now))
    return JsonResponse({'keys': [{'id': str(key.pk), 'name': key.name, 'display': display(key),
                                   'last_used_at': key.last_used_at.isoformat() if key.last_used_at else None,
                                   'status': key_status(key, now)} for key in keys],
                         'count': len(keys), 'limit': KEY_LIMIT, 'at_limit': _limit_reached(member.account, now),
                         'budget': budget_dict(member.account), 'workflows': workflows_list(member.account)})


def device_confirm(request):
    from .views import payload
    _query(request, ())
    data = payload(request, ('code', 'account_id', 'replace_key_id', 'name', 'workflows', 'monthly_budget',
                             'per_run_cap', 'validity_days'))
    settings_ = _key_settings(data, getattr(_member(request.user, data['account_id']), 'account', None))
    now = timezone.now()
    with transaction.atomic():
        grant, failed = _grant_for(request, data['code'], lock=True)
        if failed:
            return failed
        member = _member(request.user, data['account_id'])
        if member is None:
            return error(request, 'FORBIDDEN', 403, '无权访问此账户。')
        if member.role != 'owner':
            return error(request, 'OWNER_REQUIRED', 403, '请让账户所有者确认这次授权。')
        account = BillingAccount.objects.select_for_update().get(pk=member.account_id)
        _expire_unclaimed(account, now)
        replaced = None
        if data['replace_key_id'] is not None:
            replaced = _locked_key(account.pk, data['replace_key_id'], now)
            if replaced is None or replaced.rotation_ends_at is not None:
                return error(request, 'KEY_NOT_FOUND', 404, '要替换的 Key 已失效或在轮换中，请刷新后重选。')
        elif _limit_reached(account, now):
            return error(request, 'KEY_LIMIT_REACHED', 409, '这个账户已有 20 把 Key，请先吊销不用的。')
        key, _ = _create_key(request.user, account, settings_, source='device', client_name=grant.client_name,
                             now=now, collect_later=True)
        if replaced is not None:
            replaced.rotation_ends_at, replaced.replaced_by = now + ROTATION_GRACE, key
            replaced.save(update_fields=['rotation_ends_at', 'replaced_by'])
        grant.state, grant.account, grant.approved_by = 'approved', account, request.user
        grant.api_key, grant.replaced_key = key, replaced
        grant.expires_at = max(grant.expires_at, now + PICKUP_TTL)
        grant.save(update_fields=['state', 'account', 'approved_by', 'api_key', 'replaced_key', 'expires_at'])
        _audit(request, account, 'store.device_approved')
    return JsonResponse({'item': key_dict(key, now),
                         'account': {'id': str(account.pk), 'name': account.name, 'kind': account.kind},
                         'replaced': key_dict(replaced, now) if replaced else None})


def device_deny(request):
    from .views import payload
    _query(request, ())
    data = payload(request, ('code',))
    with transaction.atomic():
        grant, failed = _grant_for(request, data['code'], lock=True)
        if failed:
            return failed
        grant.state = 'denied'
        grant.save(update_fields=['state'])
    return JsonResponse({'state': 'denied'})


# ---- Device grant, tool side (public, RFC 8628 shapes) ----

def _oauth_error(code, description, status=400):
    response = JsonResponse({'error': code, 'error_description': description}, status=status)
    response['Cache-Control'] = 'no-store'
    return response


def _form(request):
    """RFC 8628 clients send form bodies; JSON is accepted for agents that only speak JSON."""
    try:
        raw = request.body
    except RequestDataTooBig:
        return None
    if len(raw) > 4096:
        return None
    if request.content_type == 'application/json':
        try:
            data = json.loads(raw)
        except (ValueError, UnicodeDecodeError, RecursionError):
            return None
        return data if isinstance(data, dict) else None
    if request.content_type == 'application/x-www-form-urlencoded':
        if any(len(request.POST.getlist(name)) > 1 for name in request.POST):
            return None
        return request.POST.dict()
    return None


def _cross_site(request):
    return cross_site(request.headers.get('Origin'))


@csrf_exempt
def device_start(request):
    from .views import throttle
    if request.method != 'POST':
        response = _oauth_error('invalid_request', 'Use POST.', 405)
        response['Allow'] = 'POST'
        return response
    if _cross_site(request) or request.GET:
        return _oauth_error('invalid_request', 'Request rejected.')
    data = _form(request)
    if data is None or set(data) - {'client_name'} or 'client_name' not in data:
        return _oauth_error('invalid_request', 'Send client_name (1-60 characters), the name of your AI tool.')
    try:
        client_name = _name(data['client_name'])
    except ValueError:
        return _oauth_error('invalid_request', 'client_name must be 1-60 characters.')
    with transaction.atomic():
        allowed = throttle('store-device-start:' + client_ip(request), 20)
    if not allowed:
        return _oauth_error('slow_down', 'Too many authorization requests from this address; retry later.', 429)
    now = timezone.now()
    device_code = secrets.token_urlsafe(32)
    for _ in range(8):
        code = (''.join(secrets.choice(_CODE_LETTERS) for _ in range(4)) +
                ''.join(secrets.choice(_CODE_DIGITS) for _ in range(4)))
        try:
            with transaction.atomic():
                StoreDeviceAuth.objects.create(device_code_hash=key_hash(device_code), user_code=code,
                                               client_name=client_name, expires_at=now + DEVICE_TTL,
                                               interval=POLL_INTERVAL)
            break
        except IntegrityError:
            continue
    else:
        return _oauth_error('temporarily_unavailable', 'Retry the request.', 503)
    page = site() + '/pages/store-device.html'
    response = JsonResponse({'device_code': device_code, 'user_code': format_code(code),
                             'verification_uri': page,
                             'verification_uri_complete': page + '?code=' + format_code(code),
                             'expires_in': int(DEVICE_TTL.total_seconds()), 'interval': POLL_INTERVAL})
    response['Cache-Control'] = 'no-store'
    return response


@csrf_exempt
@sensitive_variables()
def token(request):
    if request.method != 'POST':
        response = _oauth_error('invalid_request', 'Use POST.', 405)
        response['Allow'] = 'POST'
        return response
    if _cross_site(request) or request.GET:
        return _oauth_error('invalid_request', 'Request rejected.')
    data = _form(request)
    if data is None or set(data) - {'grant_type', 'device_code', 'client_id'}:
        return _oauth_error('invalid_request', 'Send grant_type and device_code.')
    if data.get('grant_type') != DEVICE_GRANT:
        return _oauth_error('unsupported_grant_type', 'Only ' + DEVICE_GRANT + ' is supported.')
    device_code = data.get('device_code')
    if not isinstance(device_code, str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}', device_code):
        return _oauth_error('invalid_grant', 'Unknown device_code.')
    now = timezone.now()
    with transaction.atomic():
        grant = StoreDeviceAuth.objects.select_for_update().select_related('api_key', 'account').filter(
            device_code_hash=key_hash(device_code)).first()
        if grant is None or grant.state == 'consumed':
            return _oauth_error('invalid_grant', 'Unknown or already used device_code.')
        if grant.state == 'denied':
            return _oauth_error('access_denied', 'The user cancelled this authorization.')
        if grant.state == 'unclaimed' or grant.expires_at <= now:
            if grant.state == 'approved':
                _retire_grant(grant, now)
            return _oauth_error('expired_token', 'The code expired; start a new authorization.')
        if grant.state == 'pending':
            early = grant.last_polled_at and (now - grant.last_polled_at).total_seconds() < grant.interval
            if early:
                grant.interval = min(grant.interval + 5, 60)
            grant.last_polled_at = now
            grant.save(update_fields=['interval', 'last_polled_at'])
            if early:
                return _oauth_error('slow_down', f'Poll every {grant.interval} seconds.')
            return _oauth_error('authorization_pending', 'Waiting for the user to confirm in the browser.')
        key = StoreApiKey.objects.select_for_update().get(pk=grant.api_key_id)
        if not usable(key, now):
            grant.state = 'consumed'
            grant.save(update_fields=['state'])
            return _oauth_error('access_denied', 'The key for this authorization was revoked.')
        if not key.display_prefix.startswith('sk-sage-' + key.account.pk.hex[:4] + '-'):
            raise ValueError('CONFIG_INCOMPLETE')
        head = key.display_prefix.rsplit('-', 1)[1]
        full = _compose(key.account, head, _random(24), key.last4)
        key.key_hash = key_hash(full)
        key.save(update_fields=['key_hash'])
        grant.state = 'consumed'
        grant.save(update_fields=['state'])
    response = JsonResponse({'access_token': full, 'token_type': 'Bearer',
                             'expires_in': int((key.expires_at - now).total_seconds()),
                             'key_name': key.name, 'mcp_url': mcp_url()})
    response['Cache-Control'] = 'no-store'
    response['Pragma'] = 'no-cache'
    return response
