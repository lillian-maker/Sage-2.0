"""Sage Store runs: input files, quotes, runs on the content-review workbench, settlement, appeals."""
import csv
import io
import json
import logging
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone as dt_timezone
from fractions import Fraction
from pathlib import Path

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q, Sum
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac

from . import store_catalog, store_review
from .models import (BillingAccount, LoginIdentity, StoreAccountBudget, StoreAppeal, StoreAppealMaterial,
                     StoreBetaAccess, StoreFile, StoreQuote, StoreRun, StoreRunUnit, StoreTrialUse, StoreWorkflow)

logger = logging.getLogger('sage')
RUNNABLE = ('content-review',)
# Runs a signed-in member starts by hand, as opposed to an AI tool through a Store key.
MEMBER_SOURCES = ('web', 'app')
QUOTE_TTL = timedelta(minutes=30)
RETENTION = timedelta(days=30)
LINK_TTL = timedelta(days=7)
INPUT_LINK_TTL = timedelta(hours=24)
APPEAL_WINDOW = timedelta(days=3)
UNUSED_FILE_TTL = timedelta(hours=24)
# Store reservations skip batches expiring this soon, so a run can still settle when it ends.
EXPIRY_MARGIN = timedelta(hours=6)
RUN_DEADLINE = timedelta(hours=5)
BUSY_DEADLINE = timedelta(hours=2)
RETRY_DEADLINE = timedelta(minutes=30)
LEASE = timedelta(seconds=45)
TRIAL_UNITS = 5
MAX_UNITS = 20
INPUT_MAX_BYTES = 20 * 1024 * 1024
APPEAL_MAX_BYTES = 5 * 1024 * 1024
APPEAL_MAX_FILES = 5
APPEAL_MAX_MATERIALS = 10
TEXT_LIMIT = 1000
REFUND_VALIDITY = timedelta(days=365)
TERMINAL = ('delivered', 'failed', 'cancelled')
JOB_TERMINAL = ('succeeded', 'partially_succeeded', 'failed', 'cancelled')
UNIT_STATES = {'pending': 'queued', 'queued': 'queued', 'reviewing': 'reviewing', 'reviewed': 'reviewed',
               'no_content': 'no_content', 'rejected': 'rejected', 'failed': 'failed', 'cancelled': 'cancelled'}
UNIT_DONE = ('reviewed', 'no_content', 'rejected', 'failed', 'cancelled')
_CODE = '23456789ABCDEFGHJKMNPQRSTVWXYZ'


class StoreError(Exception):
    def __init__(self, code, status, message, **extra):
        super().__init__(code)
        self.code, self.status, self.message, self.extra = code, status, message, extra


def _code(prefix, length):
    return prefix + ''.join(secrets.choice(_CODE) for _ in range(length))


def _clean_text(value, limit=TEXT_LIMIT, required=False):
    if value is None:
        value = ''
    if not isinstance(value, str):
        raise StoreError('INPUT_INVALID', 422, '内容格式不对。')
    value = value.strip()
    if len(value) > limit or any(ord(char) < 32 and char not in '\n\t' for char in value):
        raise StoreError('INPUT_INVALID', 422, f'内容最多 {limit} 个字。')
    if required and not value:
        raise StoreError('INPUT_INVALID', 422, '请写明原因。')
    return value


# ---- Files ----

def _root():
    return Path(settings.STORE_FILE_ROOT)


def _sniff(content):
    if content.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image/png'
    if content[:3] == b'\xff\xd8\xff':
        return 'image/jpeg'
    if content[:4] == b'RIFF' and content[8:12] == b'WEBP':
        return 'image/webp'
    return None


def clean_filename(name):
    name = str(name or '').replace('\\', '/').rsplit('/', 1)[-1].strip()
    name = ''.join(char for char in name if ord(char) >= 32 and not 127 <= ord(char) < 160)
    if not name:
        raise StoreError('INPUT_INVALID', 422, '文件名不能为空。')
    return name[:120]


def _write(storage_name, content):
    path = _root() / storage_name
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_name(path.name + '.part')
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, 'wb') as handle:
        handle.write(content)
    os.replace(temporary, path)


def read_file(storage_name):
    path = (_root() / storage_name).resolve()
    if _root().resolve() not in path.parents or not path.is_file():
        return None
    return path.read_bytes()


def _remove(storage_name):
    if storage_name:
        try:
            (_root() / storage_name).unlink()
        except FileNotFoundError:
            pass


def save_file(account, purpose, filename, content, *, user=None, key=None):
    import hashlib
    limit = INPUT_MAX_BYTES if purpose == 'input' else APPEAL_MAX_BYTES
    if not isinstance(content, (bytes, bytearray)) or not content:
        raise StoreError('INPUT_INVALID', 422, '文件是空的。')
    if len(content) > limit:
        raise StoreError('INPUT_INVALID', 422, f'单个文件不能超过 {limit // (1024 * 1024)} MB。')
    content_type = _sniff(bytes(content[:16]))
    if content_type is None:
        raise StoreError('INPUT_INVALID', 422, '只支持 png、jpg、webp 图片。')
    filename = clean_filename(filename)
    row_id = uuid.uuid4()
    storage_name = f'{account.pk.hex}/{row_id.hex}'
    _write(storage_name, bytes(content))
    return StoreFile.objects.create(
        id=row_id, account=account, purpose=purpose, filename=filename, content_type=content_type,
        size=len(content), sha256=hashlib.sha256(content).hexdigest(), storage_name=storage_name,
        uploaded_by=user, key=key, expires_at=timezone.now() + UNUSED_FILE_TTL)


def file_dict(row):
    return {'id': str(row.pk), 'filename': row.filename, 'size': row.size, 'content_type': row.content_type,
            'expires_at': row.expires_at.isoformat()}


# ---- Signed links (workbench input fetch, deliverable downloads) ----

def _signature(kind, ident, exp):
    return salted_hmac('sage-store-link-v1', f'{kind}:{ident}:{exp}', algorithm='sha256').hexdigest()


def signed_link(kind, ident, expires_at):
    from .store_keys import site
    exp = int(expires_at.timestamp())
    base = '/api/store/inputs/' if kind == 'input' else '/api/store/downloads/'
    return f'{site()}{base}{ident}?exp={exp}&sig={_signature(kind, ident, exp)}'


def link_valid(kind, ident, exp, sig):
    if not isinstance(exp, str) or not exp.isdigit() or len(exp) > 12 or not isinstance(sig, str):
        return False
    return int(exp) > time_now() and constant_time_compare(_signature(kind, ident, int(exp)), sig)


def time_now():
    return int(timezone.now().timestamp())


# ---- Catalog, access and pricing ----

def workflow_row(slug):
    return StoreWorkflow.objects.filter(pk=slug).first() if isinstance(slug, str) else None


def access(account, row):
    """'listed', 'beta' (named account sees a listed workflow, free during beta) or 'preparing'."""
    if row.status == 'listed':
        return 'listed'
    if account is not None and StoreBetaAccess.objects.filter(workflow=row, account=account).exists():
        return 'beta'
    return 'preparing'


def beta_slugs(account):
    return set(StoreBetaAccess.objects.filter(account=account).values_list('workflow_id', flat=True))


def normalize_category(value):
    if not isinstance(value, str):
        return None
    value = value.strip()
    for zh, en in store_review.PRODUCT_CATEGORIES:
        if value in (zh, en) or value.lower() == en.lower():
            return zh
    return None


def trial_available(account, workflow):
    if StoreTrialUse.objects.filter(account=account, workflow=workflow).exists():
        return False
    return not StoreRun.objects.filter(account=account, workflow=workflow, trial_units__gt=0,
                                       state__in=('queued', 'running')).exists()


def _utc_day_start(now):
    return now.astimezone(dt_timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)


def daily_used(account=None):
    """Images Sage has sent or will send to the workbench today (UTC day, as the workbench counts)."""
    start = _utc_day_start(timezone.now())
    rows = StoreRun.objects.filter(Q(submitted_at__gte=start) | Q(state='queued', job_id=''))
    if account is not None:
        rows = rows.filter(account=account)
    return rows.aggregate(total=Sum('units'))['total'] or 0


def _check_daily(account, units):
    if (daily_used(account) + units > settings.STORE_REVIEW_DAILY_IMAGES or
            daily_used() + units > settings.STORE_REVIEW_DAILY_SITE_IMAGES):
        raise StoreError('DAILY_LIMIT_REACHED', 429, '今天的审核量已满，请明天再试。')


# ---- Spending against key and account budgets ----

def month_start(now):
    return timezone.localtime(now).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def key_runs(account, key=None):
    rows = StoreRun.objects.filter(account=account, key__isnull=False)
    return rows.filter(key=key) if key is not None else rows


def month_spent(account, key=None):
    rows = key_runs(account, key).filter(finished_at__gte=month_start(timezone.now()))
    totals = rows.aggregate(charged=Sum('charged'), refunded=Sum('refunded'))
    return max(0, (totals['charged'] or 0) - (totals['refunded'] or 0))


def month_reserved(account, key=None):
    return key_runs(account, key).filter(state__in=('queued', 'running')).aggregate(
        total=Sum('reserved'))['total'] or 0


def _check_budgets(account, key, amount):
    if not amount:
        return
    if month_spent(account, key) + month_reserved(account, key) + amount > key.monthly_budget:
        raise StoreError('BUDGET_BLOCKED', 409, '超出这把 Key 的本月预算，请让账户所有者调高预算或下月再试。')
    budget = StoreAccountBudget.objects.filter(account=account).first()
    if budget and budget.monthly_budget is not None and (
            month_spent(account) + month_reserved(account) + amount > budget.monthly_budget):
        raise StoreError('ACCOUNT_BUDGET_BLOCKED', 409, '超出账户本月总预算，请让账户所有者调高总预算或下月再试。')


# ---- Credits available to a run ----

def _funding_scope(account, source, membership):
    """(membership_id, shared_only). Business keys and seatless owners/admins use company-shared Credits."""
    if account.kind != 'business':
        return None, False
    if source == 'agent' or membership is None:
        return None, True
    from .commerce.billing import _usable_business_seats
    if _usable_business_seats(account, membership.pk, timezone.now()).exists():
        return membership.pk, False
    if membership.role in ('owner', 'billing_admin'):
        return None, True
    return membership.pk, False


def funding(account, source, membership):
    """What this run could hold now, split for the business banner; never raises for display."""
    from .commerce.billing import _lock_account, _text, store_credit_batches
    membership_id, shared_only = _funding_scope(account, source, membership)
    result = {'scope': 'business_shared' if shared_only else ('business_member' if membership_id else 'account'),
              'available': '0', 'seat': None, 'shared': None, 'cap': None, 'seatless': False}
    try:
        with transaction.atomic():
            locked = _lock_account(account)
            _, _, _, _, batches, cap_limited = store_credit_batches(
                locked, membership_id=membership_id, shared_only=shared_only,
                usable_after=timezone.now() + EXPIRY_MARGIN)
    except ValueError:
        result['seatless'] = membership_id is not None
        return result
    total = sum((value for _, value in batches), Fraction(0))
    result['available'] = _text(total)
    if account.kind == 'business':
        seat = sum((value for batch, value in batches if batch.seat_id is not None), Fraction(0))
        result['seat'], result['shared'] = _text(seat), _text(total - seat)
        if membership_id:
            latest = membership.shared_limit_changes.order_by('-version').first()
            if latest and latest.quantity is not None:
                from .commerce.billing import _business_credit_scope
                with transaction.atomic():
                    remaining = _business_credit_scope(_lock_account(account), membership_id)[4]
                limit = Fraction(latest.quantity)
                result['cap'] = {'limit': _text(limit), 'used': _text(max(Fraction(0), limit - remaining)),
                                 'reached': bool(cap_limited and remaining == 0)}
    return result


def _blocked(account, amount, fund):
    if amount <= Fraction(fund['available']):
        return None
    if fund.get('cap') and fund['cap']['reached']:
        return 'MEMBER_SHARED_CAP_REACHED'
    return 'INSUFFICIENT_CREDITS'


# ---- Quotes ----

def _input_files(account, file_ids, *, user, key):
    if (not isinstance(file_ids, list) or not 1 <= len(file_ids) <= MAX_UNITS or
            len(set(map(str, file_ids))) != len(file_ids)):
        raise StoreError('INPUT_INVALID', 422, f'请选 1 到 {MAX_UNITS} 张图片。')
    rows = []
    now = timezone.now()
    for value in file_ids:
        try:
            file_id = uuid.UUID(str(value))
        except ValueError:
            raise StoreError('INPUT_INVALID', 422, '文件编号不对，请重新上传。') from None
        row = StoreFile.objects.select_related('run').filter(pk=file_id, account=account, purpose='input').first()
        owner_ok = row is not None and (row.key_id == key.pk if key is not None else row.uploaded_by_id == user.pk)
        reusable = row is not None and (row.run is None or row.run.state == 'failed')
        if not owner_ok or not reusable or row.deleted_at is not None or row.expires_at <= now:
            raise StoreError('INPUT_INVALID', 422, '有文件已过期或不可用，请重新上传。')
        rows.append(row)
    return rows


def create_quote(account, slug, *, source, user=None, key=None, membership=None, category=None, file_ids=()):
    row = workflow_row(slug)
    if row is None or row.slug not in store_catalog.DETAILS:
        raise StoreError('WORKFLOW_NOT_FOUND', 404, '没有这个工作流编号。')
    state = access(account, row)
    if state == 'preparing':
        raise StoreError('WORKFLOW_NOT_READY', 409, '这个工作流正在准备，暂不能报价，请到网页登记需求。')
    if key is not None and row.slug not in key.workflows:
        raise StoreError('WORKFLOW_NOT_ENABLED', 409, '这个工作流还没开通给当前 Key。')
    if row.slug not in RUNNABLE:
        raise StoreError('WORKFLOW_NOT_READY', 409, '这个工作流暂时不能运行。')
    normalized = normalize_category(category)
    if normalized is None:
        raise StoreError('INPUT_INVALID', 422, '请选择品类：' + '、'.join(zh for zh, _ in store_review.PRODUCT_CATEGORIES) + '。')
    files = _input_files(account, list(file_ids), user=user, key=key)
    units = len(files)
    _check_daily(account, units)
    price, placeholder = store_catalog.PRICES[row.slug]
    trial = min(TRIAL_UNITS, units) if trial_available(account, row) else 0
    list_max = price * (units - trial)
    beta = state == 'beta'
    maximum = 0 if beta else list_max
    needs_confirm = False
    if key is not None:
        _check_budgets(account, key, maximum)
        needs_confirm = maximum > key.per_run_cap
    now = timezone.now()
    for _ in range(8):
        try:
            with transaction.atomic():
                quote = StoreQuote.objects.create(
                    code=_code('Q', 5), account=account, workflow=row, key=key, source=source, created_by=user,
                    category=normalized, file_ids=[str(item.pk) for item in files], units=units, unit_price=price,
                    price_placeholder=placeholder, trial_units=trial, beta=beta, list_max=list_max,
                    max_credits=maximum, needs_confirm=needs_confirm, expires_at=now + QUOTE_TTL)
            break
        except IntegrityError:
            continue
    else:
        raise StoreError('CONFIG_INCOMPLETE', 503, '暂时无法报价，请稍后重试。')
    return quote


def confirm_url(quote, lang='zh'):
    from .store_keys import site
    return site() + '/pages/store-confirm' + ('-en' if lang == 'en' else '') + '.html?quote=' + quote.code


def quote_dict(quote, *, membership=None, lang='zh'):
    files = {str(row.pk): row for row in StoreFile.objects.filter(pk__in=quote.file_ids)}
    fund = funding(quote.account, quote.source, membership)
    decided = bool(quote.decision) or StoreRun.objects.filter(quote=quote).exists()
    result = {'quote_id': quote.code, 'workflow': quote.workflow_id, 'category': quote.category,
              'units': quote.units, 'unit_price': quote.unit_price, 'price_placeholder': quote.price_placeholder,
              'trial_units': quote.trial_units, 'paid_units': quote.units - quote.trial_units,
              'beta': quote.beta, 'list_max': quote.list_max, 'max_credits': quote.max_credits,
              'estimated_credits': quote.max_credits, 'needs_confirm': quote.needs_confirm,
              'decision': quote.decision or None, 'processed': decided,
              'expires_at': quote.expires_at.isoformat(), 'expired': quote.expires_at <= timezone.now(),
              'files': [file_dict(files[item]) for item in quote.file_ids if item in files],
              'funding': fund, 'blocked': _blocked(quote.account, Fraction(quote.max_credits), fund),
              'summary': quote_summary(quote, lang)}
    if quote.needs_confirm:
        result['confirm_url'] = confirm_url(quote, lang)
    if quote.key_id:
        from .store_keys import display
        result['key'] = {'name': quote.key.name, 'display': display(quote.key), 'client_name': quote.key.client_name,
                         'per_run_cap': quote.key.per_run_cap, 'monthly_budget': quote.key.monthly_budget,
                         'month_used': str(month_spent(quote.account, quote.key))}
    return result


def quote_summary(quote, lang='zh'):
    """The price sentence shown on the quote page and returned to AI tools."""
    price, paid = quote.unit_price, quote.units - quote.trial_units
    placeholder = (' · 占位价' if lang != 'en' else ' · placeholder price') if quote.price_placeholder else ''
    if lang == 'en':
        unit = 'image' if quote.units == 1 else 'images'
        if quote.beta:
            return (f'Estimated 0 credits (free during the beta; list price {price} credits / image, '
                    f'{quote.list_max} credits in total{placeholder})')
        if quote.trial_units and paid:
            return (f'First free trial of {quote.trial_units} images + {paid} {unit} at {price} credits / image: '
                    f'up to {quote.max_credits} credits{placeholder}')
        if quote.trial_units:
            return f'First free trial of {quote.trial_units} images: 0 credits this time (list price {price} credits / image{placeholder})'
        return f'Estimated {quote.max_credits} credits, up to {quote.max_credits} credits ({price} credits / image × {quote.units}{placeholder})'
    if quote.beta:
        return f'预计消耗 0 credit（内测期间不收费，原价 {price} credits / 图，共 {quote.list_max} credits{placeholder}）'
    if quote.trial_units and paid:
        return f'首次免费试用 {quote.trial_units} 张 + {paid} 张按价：最多 {quote.max_credits} credits（{price} credits / 图{placeholder}）'
    if quote.trial_units:
        return f'首次免费试用 {quote.trial_units} 张：本次 0 credit（原价 {price} credits / 图，共 {price * quote.units} credits{placeholder}）'
    return f'预计消耗 {quote.max_credits} credits，最多 {quote.max_credits} credits（{price} credits / 图 × {quote.units} 张{placeholder}）'


def find_quote(account, code):
    if not isinstance(code, str) or not 2 <= len(code) <= 8:
        return None
    return StoreQuote.objects.select_related('workflow', 'key', 'account').filter(
        account=account, code=code.strip().upper()).first()


def decide_quote(quote, user, membership, decision):
    """Owner or billing admin confirms or rejects an over-cap quote from an AI tool."""
    if membership is None or membership.role not in ('owner', 'billing_admin'):
        raise StoreError('FORBIDDEN', 403, '请让账户所有者或计费管理员确认。')
    with transaction.atomic():
        quote = StoreQuote.objects.select_for_update().get(pk=quote.pk)
        if quote.decision or StoreRun.objects.filter(quote=quote).exists() or not quote.needs_confirm:
            raise StoreError('QUOTE_PROCESSED', 409, '这笔报价已处理。')
        if quote.expires_at <= timezone.now():
            raise StoreError('QUOTE_EXPIRED', 409, '报价已过期，请回到 AI 工具重新发起。')
        quote.decision, quote.decided_by, quote.decided_at = decision, user, timezone.now()
        quote.save(update_fields=['decision', 'decided_by', 'decided_at'])
    return quote


# ---- Starting a run ----

def _reserve(run, quote, membership):
    from .commerce.billing import reserve_credits
    membership_id, shared_only = _funding_scope(run.account, run.source, membership)
    try:
        reservation = reserve_credits(run.account, f'store-run:{run.pk}', str(quote.max_credits),
                                      membership_id=membership_id, shared_only=shared_only,
                                      usable_after=timezone.now() + EXPIRY_MARGIN)
    except ValueError as exc:
        if str(exc) in ('INSUFFICIENT_CREDITS', 'NOT_FOUND'):
            fund = funding(run.account, run.source, membership)
            code = _blocked(run.account, Fraction(quote.max_credits), fund) or 'INSUFFICIENT_CREDITS'
            message = ('你本周期的企业共享额度已用完，请联系企业管理员调高你的上限。' if code == 'MEMBER_SHARED_CAP_REACHED'
                       else f'credits 不足，需要 {quote.max_credits} credits，当前可用 {fund["available"]} credits。')
            raise StoreError(code, 409, message, needed=quote.max_credits, funding=fund) from None
        raise
    return reservation['id'], membership_id


def start_run(account, code, *, user=None, key=None, membership=None, idempotency_key=''):
    """Hold the quoted maximum and create the run; submission happens after commit via advance()."""
    with transaction.atomic():
        BillingAccount.objects.select_for_update().get(pk=account.pk)
        quote = find_quote(account, code)
        if quote is not None:
            quote = StoreQuote.objects.select_for_update().select_related('workflow', 'key').get(pk=quote.pk)
        if quote is None or (key is not None and quote.key_id != key.pk) or (
                key is None and (quote.source not in MEMBER_SOURCES or quote.created_by_id != user.pk)):
            raise StoreError('QUOTE_EXPIRED', 409, '报价不存在或已过期，请重新报价。')
        if key is not None and idempotency_key:
            same = StoreRun.objects.filter(key=key, idempotency_key=idempotency_key).first()
            if same is not None:
                if same.quote_id != quote.pk:
                    raise StoreError('IDEMPOTENCY_CONFLICT', 409, '这个幂等键已用于另一笔报价。')
                return same, False
        existing = StoreRun.objects.filter(quote=quote).first()
        if existing is not None:
            return existing, False
        if quote.decision == 'rejected':
            raise StoreError('QUOTE_REJECTED', 409, '这笔报价已被拒绝，请重新报价。')
        if quote.expires_at <= timezone.now():
            raise StoreError('QUOTE_EXPIRED', 409, '报价已过期（30 分钟有效），请重新报价。')
        if quote.needs_confirm and quote.decision != 'confirmed':
            raise StoreError('NEEDS_WEB_CONFIRM', 409, '超出这把 Key 的单次上限，请把确认链接交给账户所有者或计费管理员。',
                             confirm_url=confirm_url(quote))
        state = access(account, quote.workflow)
        if state == 'preparing' or (state == 'beta') != quote.beta:
            raise StoreError('QUOTE_EXPIRED', 409, '工作流状态已变化，请重新报价。')
        if quote.trial_units and not trial_available(account, quote.workflow):
            raise StoreError('TRIAL_USED', 409, '首次免费试用已用过，请重新报价。')
        if key is not None and (quote.workflow_id not in key.workflows):
            raise StoreError('WORKFLOW_NOT_ENABLED', 409, '这个工作流还没开通给当前 Key。')
        files = _input_files(account, quote.file_ids, user=quote.created_by, key=quote.key)
        if key is not None:
            _check_budgets(account, key, quote.max_credits)
        _check_daily(account, quote.units)
        now = timezone.now()
        run = StoreRun(
            number=_code('R', 9), account=account, workflow=quote.workflow, quote=quote, key=key,
            source=quote.source, started_by=user, confirmed_by=quote.decided_by if quote.decision else None,
            idempotency_key=idempotency_key or '', category=quote.category, beta=quote.beta,
            trial_units=quote.trial_units, unit_price=quote.unit_price, units=quote.units,
            reserved=quote.max_credits, list_charge=0, retain_until=now + RETENTION, next_sync_at=now)
        run.membership_id = membership.pk if membership is not None and account.kind == 'business' and key is None else None
        if quote.max_credits:
            run.reservation_id, _ = _reserve(run, quote, membership)
        run.save()
        for position, row in enumerate(files, 1):
            StoreRunUnit.objects.create(run=run, position=position, file=row, filename=row.filename)
            row.run, row.expires_at = run, run.retain_until
            row.save(update_fields=['run', 'expires_at'])
    return run, True


# ---- Advancing a run (submission, sync, settlement) ----

def _claim(run_id, force):
    """Lease the run for one step so a cron pass and a page refresh do not overlap."""
    with transaction.atomic():
        run = StoreRun.objects.select_for_update().select_related('account', 'workflow').filter(pk=run_id).first()
        now = timezone.now()
        if run is None or run.state in TERMINAL:
            return None
        if not force and run.next_sync_at and run.next_sync_at > now:
            return None
        run.next_sync_at, run.last_synced_at = now + LEASE, now
        run.save(update_fields=['next_sync_at', 'last_synced_at'])
        return run


def _later(run, seconds, **fields):
    run.next_sync_at = timezone.now() + timedelta(seconds=seconds)
    for name, value in fields.items():
        setattr(run, name, value)
    run.save(update_fields=['next_sync_at', 'updated_at', *fields])


def advance(run_id, *, force=False):
    run = _claim(run_id, force)
    if run is None:
        return
    try:
        if run.state == 'queued':
            if run.cancel_requested:
                return finalize(run.pk, 'cancelled')
            return _submit(run)
        return _sync(run)
    except store_review.ReviewError as exc:
        logger.warning('store_run_step_failed run=%s code=%s', run.number, exc.code)
        _later(run, max(30, exc.retry_after or 0))


def _images(run):
    expires = timezone.now() + INPUT_LINK_TTL
    exp = run.engine.get('link_exp')
    if exp and exp - time_now() > 3600:
        expires = datetime.fromtimestamp(exp, dt_timezone.utc)
    images = []
    for unit in run.unit_rows.select_related('file').order_by('position'):
        images.append({'image_id': f'u{unit.position}', 'url': signed_link('input', str(unit.file_id), expires),
                       'sha256': unit.file.sha256, 'filename': unit.filename, 'bytes': unit.file.size})
    return images, int(expires.timestamp())


def _submit(run):
    now = timezone.now()
    if not store_review.configured():
        return finalize(run.pk, 'failed', failure='ENGINE_UNAVAILABLE')
    if now - run.created_at > BUSY_DEADLINE:
        return finalize(run.pk, 'failed', failure=run.engine.get('waiting') or 'ENGINE_UNAVAILABLE')
    active = StoreRun.objects.filter(account=run.account, state='running').count()
    if active >= settings.STORE_REVIEW_CONCURRENT_JOBS:
        run.engine = {**run.engine, 'waiting': 'BUSY'}
        return _later(run, 30, engine=run.engine)
    attempt = run.submit_attempts or 1
    images, exp = _images(run)
    arguments = {'request_id': f'{run.number}:attempt-{attempt}', 'run_ref': run.number, 'images': images,
                 'product_category': run.category, 'knowledge_stage': 'internal_beta',
                 'options': {'locale': 'zh-CN', 'annotate': True}}
    try:
        result = store_review.call(run.account, 'review_submit', arguments)
    except store_review.ReviewError as exc:
        if exc.code == 'RATE_LIMITED':
            run.engine = {**run.engine, 'waiting': 'BUSY', 'link_exp': exp}
            return _later(run, max(10, exc.retry_after or 30), engine=run.engine, submit_attempts=attempt + 1)
        if exc.code == 'QUOTA_EXCEEDED':
            return finalize(run.pk, 'failed', failure='DAILY_LIMIT_REACHED')
        if exc.retryable and now - run.created_at < RETRY_DEADLINE:
            # The same request_id and links are resent, so a lost response is replayed, not duplicated.
            run.engine = {**run.engine, 'waiting': 'ENGINE_UNAVAILABLE', 'link_exp': exp}
            return _later(run, max(30, exc.retry_after or 0), engine=run.engine, submit_attempts=attempt)
        logger.warning('store_run_submit_rejected run=%s code=%s', run.number, exc.code)
        return finalize(run.pk, 'failed', failure='ENGINE_UNAVAILABLE' if exc.retryable else 'INPUT_REJECTED')
    job_id = result.get('job_id')
    if not isinstance(job_id, str) or not job_id or len(job_id) > 128:
        raise store_review.ReviewError('BAD_RESPONSE', retryable=True)
    rejected = {item.get('image_id'): str(item.get('reason') or 'rejected')[:80]
                for item in result.get('rejected') or [] if isinstance(item, dict)}
    with transaction.atomic():
        locked = StoreRun.objects.select_for_update().get(pk=run.pk)
        if locked.state != 'queued':
            return
        for unit in locked.unit_rows.all():
            if f'u{unit.position}' in rejected:
                unit.state, unit.reason = 'rejected', rejected[f'u{unit.position}']
                unit.save(update_fields=['state', 'reason'])
        engine = {key: value for key, value in locked.engine.items() if key != 'waiting'}
        engine['estimated_seconds'] = result.get('estimated_seconds') if type(result.get('estimated_seconds')) is int else None
        locked.state, locked.job_id, locked.submitted_at = 'running', job_id, timezone.now()
        locked.submit_attempts, locked.engine = attempt, engine
        locked.next_sync_at = timezone.now() + timedelta(seconds=10)
        locked.save()


def _clean_items(items):
    keep = ('item_no', 'rule_ref', 'category', 'verdict', 'severity', 'reason_code', 'explanation',
            'suggestion', 'evidence', 'location')
    return [{key: item.get(key) for key in keep if key in item} for item in items if isinstance(item, dict)]


def _fetch_unit(run, unit, has_annotation):
    items, observations, coverage, cursor = [], [], {}, None
    for _ in range(20):
        page = store_review.call(run.account, 'review_get_image',
                                 {'job_id': run.job_id, 'image_id': f'u{unit.position}', 'cursor': cursor, 'limit': 50})
        items.extend(_clean_items(page.get('items') or []))
        if not observations and isinstance(page.get('observations'), list):
            observations = page['observations'][:50]
        if isinstance(page.get('coverage'), dict):
            coverage = page['coverage']
        cursor = page.get('next_cursor')
        if not cursor:
            break
    annotation_state, annotation_name = 'absent', ''
    if has_annotation:
        try:
            link = store_review.call(run.account, 'review_get_annotation',
                                     {'job_id': run.job_id, 'image_id': f'u{unit.position}'})
            if link.get('status') == 'available' and isinstance(link.get('url'), str):
                content = store_review.fetch_annotation(link['url'])
                annotation_name = f'{run.account.pk.hex}/{run.pk.hex}-a{unit.position}.png'
                _write(annotation_name, content)
                annotation_state = 'available'
        except store_review.ReviewError as exc:
            tries = int(unit.annotation_state[5:] or 0) + 1 if unit.annotation_state.startswith('retry') else 1
            if exc.retryable and tries < 3:
                unit.annotation_state = f'retry{tries}'
                unit.save(update_fields=['annotation_state'])
                return
            annotation_state = 'absent'
    unit.items, unit.observations, unit.coverage = items, observations, coverage
    unit.annotation_state, unit.annotation_name, unit.fetched = annotation_state, annotation_name, True
    unit.save(update_fields=['items', 'observations', 'coverage', 'annotation_state', 'annotation_name', 'fetched'])


def _sync(run):
    now = timezone.now()
    if run.cancel_requested and not run.engine.get('cancel_sent'):
        store_review.call(run.account, 'review_cancel', {'job_id': run.job_id})
        run.engine = {**run.engine, 'cancel_sent': True}
        run.save(update_fields=['engine', 'updated_at'])
    try:
        job = store_review.call(run.account, 'review_get_job', {'job_id': run.job_id})
    except store_review.ReviewError as exc:
        if exc.code == 'JOB_NOT_FOUND':
            return finalize(run.pk, 'failed', failure='ENGINE_UNAVAILABLE')
        raise
    states = {item.get('image_id'): item for item in job.get('images') or [] if isinstance(item, dict)}
    pending = []
    for unit in run.unit_rows.order_by('position'):
        info = states.get(f'u{unit.position}')
        if info is None:
            continue
        state = UNIT_STATES.get(info.get('state'), unit.state)
        counts = info.get('counts') if isinstance(info.get('counts'), dict) else unit.counts
        if (state, counts) != (unit.state, unit.counts):
            unit.state, unit.counts = state, counts
            unit.save(update_fields=['state', 'counts'])
        if state in ('reviewed', 'no_content') and not unit.fetched:
            # The workbench job summary always reports has_annotation=false, so ask for every reviewed image.
            pending.append((unit, state == 'reviewed' or bool(info.get('has_annotation'))))
    for unit, has_annotation in pending[:5]:
        _fetch_unit(run, unit, has_annotation)
    engine = {**run.engine, 'progress': job.get('progress') if isinstance(job.get('progress'), dict) else None}
    snapshot = job.get('snapshot')
    if isinstance(snapshot, dict) and isinstance(snapshot.get('engine'), dict):
        engine['snapshot'] = {key: snapshot['engine'].get(key) for key in ('rule_snapshot', 'control_points_version')}
    run.engine = engine
    run.save(update_fields=['engine', 'updated_at'])
    unfinished = run.unit_rows.filter(Q(state__in=('reviewed', 'no_content'), fetched=False)).exists()
    if job.get('status') in JOB_TERMINAL and not unfinished:
        return finalize(run.pk, 'cancelled' if run.cancel_requested else 'done')
    if now - (run.submitted_at or run.created_at) > RUN_DEADLINE:
        return finalize(run.pk, 'done', failure='TIMEOUT')
    _later(run, 5 if pending[5:] else 15)


def billable(unit):
    return unit.state == 'reviewed' and unit.fetched and unit.coverage.get('coverage_state') != 'missing'


def finalize(run_id, outcome, *, failure=''):
    """Settle once: qualified units are charged (trial units first free), everything else is released."""
    from .commerce.billing import release_credits, settle_credits
    with transaction.atomic():
        run = StoreRun.objects.select_for_update().select_related('account', 'workflow').get(pk=run_id)
        if run.state in TERMINAL:
            return run
        units = list(run.unit_rows.order_by('position').select_for_update())
        for unit in units:
            if unit.state in ('queued', 'reviewing') or (unit.state in ('reviewed', 'no_content') and not unit.fetched):
                unit.state = 'cancelled' if outcome == 'cancelled' else 'failed'
            unit.billable = billable(unit)
        free_left = run.trial_units
        for unit in units:
            unit.free = unit.billable and free_left > 0
            free_left -= unit.free
            unit.save(update_fields=['state', 'billable', 'free'])
        count = sum(unit.billable for unit in units)
        free = sum(unit.free for unit in units)
        list_charge = (count - free) * run.unit_price
        charge = 0 if run.beta else list_charge
        delivered = any(unit.state in ('reviewed', 'no_content') for unit in units)
        now = timezone.now()
        run.billable_units, run.free_units, run.list_charge = count, free, list_charge
        run.state = 'cancelled' if outcome == 'cancelled' else ('delivered' if delivered else 'failed')
        run.failure_code = '' if run.state == 'delivered' and failure != 'TIMEOUT' else (failure or run.failure_code)
        run.finished_at, run.next_sync_at = now, None
        run.retain_until = now + RETENTION
        if delivered:
            run.appeal_deadline = now + APPEAL_WINDOW
        if run.reservation_id:
            charge = min(charge, run.reserved)
            try:
                if charge:
                    settle_credits(run.account, run.reservation_id, str(charge))
                else:
                    release_credits(run.account, run.reservation_id)
                run.charged = charge
            except ValueError as exc:
                # Left reserved for reconciliation; never guess a deduction.
                run.settle_error, run.charged = str(exc)[:40], 0
                logger.error('store_run_settle_failed run=%s code=%s', run.number, exc)
        run.save()
        if run.trial_units and count:
            try:
                with transaction.atomic():
                    StoreTrialUse.objects.create(account=run.account, workflow=run.workflow, run=run)
            except IntegrityError:
                pass
        StoreFile.objects.filter(run=run).update(expires_at=run.retain_until)
    return run


def request_cancel(run):
    with transaction.atomic():
        run = StoreRun.objects.select_for_update().get(pk=run.pk)
        if run.state not in ('queued', 'running'):
            raise StoreError('RUN_FINISHED', 409, '这次运行已结束，不能取消。')
        run.cancel_requested, run.next_sync_at = True, timezone.now()
        run.save(update_fields=['cancel_requested', 'next_sync_at', 'updated_at'])
    advance(run.pk, force=True)
    return StoreRun.objects.get(pk=run.pk)


def refresh(run):
    """Page and AI-tool reads move an unattended run forward, at most once every few seconds."""
    if run.state in ('queued', 'running') and (run.next_sync_at is None or run.next_sync_at <= timezone.now()):
        advance(run.pk)
        run = StoreRun.objects.get(pk=run.pk)
    return run


def sync_due(limit=50):
    done = 0
    for run_id in StoreRun.objects.filter(state__in=('queued', 'running')).filter(
            Q(next_sync_at__isnull=True) | Q(next_sync_at__lte=timezone.now())).order_by(
            'next_sync_at').values_list('pk', flat=True)[:limit]:
        try:
            advance(run_id)
        except Exception:  # one bad run must not stop the pass
            logger.exception('store_run_sync_error run=%s', run_id)
        done += 1
    return done


# ---- Acceptance and appeals ----

def _window_open(run):
    return run.appeal_deadline is not None and run.accepted_at is None and run.appeal_deadline > timezone.now()


def accept(run, *, user=None, key=None):
    with transaction.atomic():
        run = StoreRun.objects.select_for_update().get(pk=run.pk)
        if run.accepted_at is not None:
            return run
        if not _window_open(run):
            raise StoreError('APPEAL_WINDOW_CLOSED', 409, '申诉期已结束，不需要再验收。')
        if StoreAppeal.objects.filter(run=run, state='open').exists():
            raise StoreError('APPEAL_OPEN', 409, '申诉处理中，判定后再验收。')
        if StoreAppeal.objects.filter(run=run).exists():
            raise StoreError('APPEAL_DECIDED', 409, '申诉已有结论，这次运行已结束。')
        run.accepted_at, run.accepted_by = timezone.now(), user
        run.save(update_fields=['accepted_at', 'accepted_by', 'updated_at'])
    return run


def _appeal_files(run, file_ids, *, user, key):
    if not isinstance(file_ids, list) or len(file_ids) > APPEAL_MAX_FILES:
        raise StoreError('INPUT_INVALID', 422, f'最多附 {APPEAL_MAX_FILES} 张图。')
    rows = []
    for value in file_ids:
        try:
            file_id = uuid.UUID(str(value))
        except ValueError:
            raise StoreError('INPUT_INVALID', 422, '附件编号不对，请重新上传。') from None
        row = StoreFile.objects.filter(pk=file_id, account=run.account, purpose='appeal', run__isnull=True,
                                       deleted_at__isnull=True, expires_at__gt=timezone.now()).first()
        if row is None or (row.key_id != key.pk if key is not None else row.uploaded_by_id != user.pk):
            raise StoreError('INPUT_INVALID', 422, '附件已过期或不可用，请重新上传。')
        rows.append(row)
    for row in rows:
        row.run, row.expires_at = run, run.retain_until
        row.save(update_fields=['run', 'expires_at'])
    return [str(row.pk) for row in rows]


def _unit_refs(run, values):
    units = {str(unit.position): unit for unit in run.unit_rows.all()}
    by_name = {unit.filename: key for key, unit in units.items()}
    if not isinstance(values, list) or not values or len(values) > MAX_UNITS:
        raise StoreError('INPUT_INVALID', 422, '请选择要申诉的图片。')
    result = []
    for value in values:
        ref = str(value).strip()
        ref = ref if ref in units else by_name.get(ref)
        if ref is None or ref in result:
            raise StoreError('INPUT_INVALID', 422, '申诉的图片不在这次运行里。')
        result.append(ref)
    return sorted(result, key=int)


def create_appeal(run, *, user=None, key=None, units=None, item='', reason='', file_ids=()):
    with transaction.atomic():
        run = StoreRun.objects.select_for_update().get(pk=run.pk)
        if not _window_open(run):
            raise StoreError('APPEAL_WINDOW_CLOSED', 409, '已过 3 天申诉期，或已确认验收，不能申诉。')
        if StoreAppeal.objects.filter(run=run).exists():
            raise StoreError('APPEAL_EXISTS', 409, '这次运行已提交过申诉，可以补充材料。')
        refs = _unit_refs(run, units if units else [str(unit.position) for unit in run.unit_rows.all()])
        item = _clean_text(item, 20)
        reason = _clean_text(reason, required=True)
        files = _appeal_files(run, list(file_ids), user=user, key=key)
        for _ in range(8):
            try:
                with transaction.atomic():
                    appeal = StoreAppeal.objects.create(number=_code('A', 9), run=run, account=run.account,
                                                        created_by=user, key=key, units=refs, item=item, reason=reason,
                                                        file_ids=files)
                break
            except IntegrityError:
                continue
        else:
            raise StoreError('CONFIG_INCOMPLETE', 503, '暂时无法提交，请稍后重试。')
    return appeal


def add_material(appeal, *, user=None, key=None, note='', file_ids=()):
    with transaction.atomic():
        appeal = StoreAppeal.objects.select_for_update().select_related('run').get(pk=appeal.pk)
        if appeal.state != 'open':
            raise StoreError('APPEAL_DECIDED', 409, '申诉已有结论，不能再补充。')
        if appeal.materials.count() >= APPEAL_MAX_MATERIALS:
            raise StoreError('INPUT_INVALID', 422, f'最多补充 {APPEAL_MAX_MATERIALS} 次。')
        note = _clean_text(note)
        files = _appeal_files(appeal.run, list(file_ids), user=user, key=key)
        if not note and not files:
            raise StoreError('INPUT_INVALID', 422, '请写补充说明或附图。')
        return StoreAppealMaterial.objects.create(appeal=appeal, note=note, file_ids=files, created_by=user, key=key)


def refund_for(appeal, decisions):
    run = appeal.run
    units = {str(unit.position): unit for unit in run.unit_rows.all()}
    upheld = [units[ref] for ref, value in decisions.items() if value == 'upheld']
    amount = sum(run.unit_price for unit in upheld if unit.billable and not unit.free) if not run.beta else 0
    return min(amount, max(0, run.charged - run.refunded))


def decide_appeal(appeal, decisions, reason, operator):
    """Operator decision per unit; upheld charged units come back as a 12-month purchased batch."""
    from .commerce.billing import grant_credits
    from .commerce.models import BillingNotification
    if set(decisions) != set(appeal.units) or any(value not in ('upheld', 'rejected') for value in decisions.values()):
        raise StoreError('INPUT_INVALID', 422, '每张申诉的图片都要判成立或不成立。')
    reason = _clean_text(reason, 2000, required=True)
    with transaction.atomic():
        appeal = StoreAppeal.objects.select_for_update().select_related('run', 'account').get(pk=appeal.pk)
        run = StoreRun.objects.select_for_update().get(pk=appeal.run_id)
        if appeal.state != 'open':
            raise StoreError('APPEAL_DECIDED', 409, '这条申诉已有结论。')
        now = timezone.now()
        refund = refund_for(appeal, decisions)
        if refund:
            batch = grant_credits(appeal.account, 'purchased', f'store-appeal:{appeal.number}', str(refund),
                                  now + REFUND_VALIDITY)
            appeal.refund_batch = batch['id']
            run.refunded += refund
            run.save(update_fields=['refunded', 'updated_at'])
        appeal.state, appeal.decisions, appeal.decision_reason = 'decided', decisions, reason
        appeal.decided_by, appeal.decided_at, appeal.refund_credits = operator[:120], now, refund
        appeal.save()
        recipient = appeal.created_by or (appeal.key.created_by if appeal.key_id else None)
        BillingNotification.objects.create(account=appeal.account, recipient_user=recipient,
                                           type='store_appeal_decided', source_event=f'store-appeal:{appeal.number}',
                                           occurred_at=now)
    return appeal


def appeal_recipient(appeal):
    return appeal.created_by or (appeal.key.created_by if appeal.key_id else None)


def appeal_channel_ready(channel):
    from .store import sms_channel_ready
    from .views import email_ready
    if channel == 'sms':
        return sms_channel_ready(settings.STORE_APPEAL_SMS_TEMPLATE_ID, settings.STORE_APPEAL_SMS_TEMPLATE_APPROVED)
    return bool(settings.AUTH_EMAIL_TRANSPORT == 'ses' and email_ready(settings.STORE_APPEAL_SES_TEMPLATE_ID))


def send_appeal_notice(appeal):
    """SMS for a bound phone, otherwise the sign-in email; commit 'sending' before provider I/O."""
    from .store import _contact
    from .store_keys import site
    recipient = appeal_recipient(appeal)
    identities = {}
    if recipient is not None:
        for identity in LoginIdentity.objects.filter(user=recipient).order_by('id'):
            identities.setdefault(identity.method, identity)
    channel, identifier = _contact(identities)
    with transaction.atomic():
        row = StoreAppeal.objects.select_for_update().get(pk=appeal.pk)
        if row.state != 'decided' or row.notice_state in ('sending', 'sent'):
            return row.notice_state
        row.notice_channel, row.notice_attempts = channel or '', row.notice_attempts + 1
        if channel is None or not appeal_channel_ready(channel):
            row.notice_state = 'failed'
            row.notice_failure = 'NO_CONTACT' if channel is None else 'CHANNEL_UNAVAILABLE'
            row.save(update_fields=['notice_channel', 'notice_attempts', 'notice_state', 'notice_failure'])
            return row.notice_state
        row.notice_state, row.notice_failure = 'sending', ''
        row.save(update_fields=['notice_channel', 'notice_attempts', 'notice_state', 'notice_failure'])
    upheld = sum(value == 'upheld' for value in row.decisions.values())
    result_zh = f'成立 {upheld} 张，退回 {row.refund_credits} credits' if upheld else '不成立'
    reference = ''
    try:
        if channel == 'sms':
            from .sms import send_notice
            reference = send_notice(identifier, settings.STORE_APPEAL_SMS_TEMPLATE_ID, [row.number, result_zh])
        else:
            from .email import send_notice
            reference = send_notice(identifier, settings.STORE_APPEAL_SES_TEMPLATE_ID, {
                'appeal_number': row.number, 'result': result_zh, 'reason': row.decision_reason[:500],
                'run_url': site() + '/pages/profile.html#review'})
    except (OSError, ValueError):
        logger.warning('store_appeal_notice_failed appeal=%s', row.number)
    with transaction.atomic():
        row = StoreAppeal.objects.select_for_update().get(pk=appeal.pk)
        if isinstance(reference, str) and reference:
            row.notice_state, row.notice_reference = 'sent', reference[:128]
        else:
            row.notice_state, row.notice_failure = 'failed', 'DELIVERY_FAILED'
        row.save(update_fields=['notice_state', 'notice_reference', 'notice_failure'])
        return row.notice_state


# ---- Presentation ----

def _when(value):
    return value.isoformat() if value else None


def _counts(unit):
    counts = {'not_compliant': 0, 'cannot_judge': 0}
    for item in unit.items:
        if item.get('verdict') in counts:
            counts[item['verdict']] += 1
    if not unit.items and isinstance(unit.counts, dict):
        for key in counts:
            if type(unit.counts.get(key)) is int:
                counts[key] = unit.counts[key]
    return counts


def unit_dict(run, unit, *, detail, links):
    result = {'position': unit.position, 'unit_id': str(unit.position), 'filename': unit.filename,
              'state': unit.state, 'reason': unit.reason, 'billable': unit.billable, 'free': unit.free,
              'counts': _counts(unit)}
    if detail:
        result.update(items=unit.items, observations=unit.observations, coverage=unit.coverage)
    if links and run.purged_at is None:
        expires = min(timezone.now() + LINK_TTL, run.retain_until)
        if unit.file_id:
            result['input_url'] = signed_link('download', f'{run.number}/u{unit.position}-input', expires)
        if unit.annotation_state == 'available':
            result['annotation_url'] = signed_link('download', f'{run.number}/u{unit.position}-annotation', expires)
    return result


def category_summary(units):
    totals = {key: 0 for key in store_review.CATEGORY_LABELS}
    uncovered = set()
    for unit in units:
        if not unit.billable:
            continue
        for item in unit.items:
            if item.get('category') in totals:
                totals[item['category']] += 1
        uncovered.update(category for category in unit.coverage.get('uncovered_categories') or []
                         if category in totals)
    return [{'category': key, 'label_zh': store_review.CATEGORY_LABELS[key][0],
             'label_en': store_review.CATEGORY_LABELS[key][1], 'count': totals[key],
             'covered': key not in uncovered or totals[key] > 0} for key in totals]


def appeal_dict(appeal):
    if appeal is None:
        return None
    materials = [{'note': row.note, 'files': len(row.file_ids), 'created_at': _when(row.created_at)}
                 for row in appeal.materials.order_by('created_at')]
    return {'number': appeal.number, 'state': appeal.state, 'units': appeal.units, 'item': appeal.item,
            'reason': appeal.reason, 'files': len(appeal.file_ids), 'created_at': _when(appeal.created_at),
            'materials': materials,
            'decisions': appeal.decisions if appeal.state == 'decided' else None,
            'decision_reason': appeal.decision_reason if appeal.state == 'decided' else '',
            'decided_at': _when(appeal.decided_at), 'refund_credits': appeal.refund_credits}


def run_dict(run, *, detail=False, links=True):
    from .store_keys import display
    units = list(run.unit_rows.order_by('position'))
    appeal = StoreAppeal.objects.filter(run=run).first()
    done = sum(unit.state in UNIT_DONE for unit in units)
    open_window = _window_open(run)
    result = {
        'run_id': run.number, 'workflow': run.workflow_id, 'workflow_name_zh': run.workflow.name_zh,
        'workflow_name_en': run.workflow.name_en, 'state': run.state,
        'waiting': run.state == 'queued' and bool(run.engine.get('waiting')),
        'cancel_requested': run.cancel_requested, 'source': run.source,
        'key': {'name': run.key.name, 'display': display(run.key), 'client_name': run.key.client_name} if run.key_id else None,
        'started_by': run.started_by.first_name if run.started_by_id else '',
        'confirmed_by': run.confirmed_by.first_name if run.confirmed_by_id else '',
        'category': run.category, 'units': run.units, 'progress': {'done': done, 'total': len(units)},
        'beta': run.beta, 'trial_units': run.trial_units, 'unit_price': run.unit_price,
        'price_placeholder': run.quote.price_placeholder, 'reserved': run.reserved if run.state in ('queued', 'running') else 0,
        'max_credits': run.reserved, 'charged': run.charged, 'list_charge': run.list_charge, 'refunded': run.refunded,
        'billable_units': run.billable_units, 'free_units': run.free_units, 'failure_code': run.failure_code,
        'settle_pending': bool(run.settle_error), 'created_at': _when(run.created_at),
        'finished_at': _when(run.finished_at), 'appeal_deadline': _when(run.appeal_deadline),
        'accepted_at': _when(run.accepted_at), 'can_cancel': run.state in ('queued', 'running') and not run.cancel_requested,
        'can_accept': open_window and appeal is None,
        'can_appeal': open_window and appeal is None, 'appeal': appeal_dict(appeal),
        'purged': run.purged_at is not None, 'retain_until': _when(run.retain_until),
        'unit_rows': [unit_dict(run, unit, detail=detail, links=links) for unit in units]}
    if detail:
        result['categories'] = category_summary(units)
        result['engine'] = {'snapshot': run.engine.get('snapshot'), 'estimated_seconds': run.engine.get('estimated_seconds')}
    if links and run.state in ('delivered', 'cancelled') and run.purged_at is None and any(unit.state in ('reviewed', 'no_content') for unit in units):
        expires = min(timezone.now() + LINK_TTL, run.retain_until)
        result['summary_csv'] = {'zh': signed_link('download', f'{run.number}/summary-zh.csv', expires),
                                 'en': signed_link('download', f'{run.number}/summary-en.csv', expires)}
    return result


STATE_LABELS = {'reviewed': ('已审核', 'Reviewed'), 'no_content': ('无可审核内容', 'No reviewable content'),
                'rejected': ('图片被拒', 'Image rejected'), 'failed': ('出错', 'Error'),
                'cancelled': ('已取消', 'Cancelled'), 'queued': ('未开始', 'Not started'),
                'reviewing': ('审核中', 'Reviewing')}
VERDICTS = {'not_compliant': ('不符合', 'Fail'), 'cannot_judge': ('无法判断', 'Undetermined')}


def _text_of(value, index):
    if isinstance(value, dict):
        return str(value.get('zh' if index == 0 else 'en') or value.get('zh') or '')
    return str(value or '')


def _location(item, index):
    location = item.get('location') if isinstance(item.get('location'), dict) else {}
    if location.get('kind') == 'text_span' and location.get('quote'):
        return ('原文：' if index == 0 else 'Text: ') + str(location['quote'])
    if location.get('kind') == 'image_region':
        return ('画面：' if index == 0 else 'Image: ') + str(location.get('region') or '')
    return ''


def summary_csv(run, lang):
    index = 1 if lang == 'en' else 0
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Image no.', 'File', 'Status', 'Charged', 'Item no.', 'Category', 'Result', 'Rule',
                     'Explanation', 'Suggestion', 'Location'] if index else
                    ['图片序号', '文件名', '状态', '是否计费', '条目序号', '类别', '结论', '依据规则', '说明', '建议', '问题位置'])
    for unit in run.unit_rows.order_by('position'):
        label = STATE_LABELS.get(unit.state, (unit.state, unit.state))[index]
        if unit.state == 'reviewed' and not unit.billable:
            label = 'Not qualified · not charged' if index else '不合格 · 未计费'
        charged = ('Free trial' if index else '免费试用') if unit.free else (
            ('Yes' if index else '是') if unit.billable else ('No' if index else '否'))
        if run.beta and unit.billable:
            charged = 'Free during beta' if index else '内测不收费'
        base = [unit.position, unit.filename, label, charged]
        if not unit.items:
            writer.writerow(base + ['', '', ('No issues found' if index else '未发现问题') if unit.billable else '', '', '', '', ''])
            continue
        for item in unit.items:
            category = store_review.CATEGORY_LABELS.get(item.get('category'), (item.get('category'),) * 2)[index]
            rule = item.get('rule_ref') if isinstance(item.get('rule_ref'), dict) else {}
            writer.writerow(base + [item.get('item_no', ''), category,
                                    VERDICTS.get(item.get('verdict'), (item.get('verdict'),) * 2)[index],
                                    rule.get('control_code') or rule.get('rule_key') or '',
                                    _text_of(item.get('explanation'), index), _text_of(item.get('suggestion'), index),
                                    _location(item, index)])
    return '\ufeff' + output.getvalue()


# ---- Retention ----

def purge_expired(now=None):
    """Delete input, appeal and annotation bytes past retention; rows stay for the ledger."""
    now = now or timezone.now()
    removed = 0
    for row in StoreFile.objects.filter(expires_at__lte=now, deleted_at__isnull=True):
        _remove(row.storage_name)
        row.deleted_at = now
        row.save(update_fields=['deleted_at'])
        removed += 1
    for run in StoreRun.objects.filter(state__in=TERMINAL, retain_until__lte=now, purged_at__isnull=True):
        for unit in run.unit_rows.exclude(annotation_name=''):
            _remove(unit.annotation_name)
        run.unit_rows.update(items=[], observations=[], annotation_state='purged', annotation_name='')
        run.purged_at = now
        run.save(update_fields=['purged_at'])
        removed += 1
    return removed
