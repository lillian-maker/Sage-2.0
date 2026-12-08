"""Sage Store M1: public workflow catalog, demand signup and launch notices."""
import logging
import re
from urllib.parse import urlsplit

from django.conf import settings
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from .http import error
from .models import (AccountProfile, AuditEvent, LoginIdentity, StoreDemandSignup,
                     StoreLaunchNotice, StoreWorkflow)

WORKFLOW_CATALOG = (
    ('content-review', '工业级内容审核', 'Industrial-grade content review'),
    ('storyboard', '商品分镜', 'Product storyboard'),
    ('data-collect', '外部数据采集', 'External data collection'),
    ('ad-diagnosis', '广告诊断', 'Ad diagnosis'),
    ('viral-remake', '爆款复刻', 'Viral video remake'),
)
_WORKFLOW_ORDER = {slug: index for index, (slug, _, _) in enumerate(WORKFLOW_CATALOG)}
_WORKFLOW_NAMES = {slug: (name_zh, name_en) for slug, name_zh, name_en in WORKFLOW_CATALOG}

NOTICE_COUNTERS = ('eligible_sms', 'eligible_email', 'sent', 'failed', 'waiting_sms_channel',
                   'waiting_email_channel', 'skipped_notify_off', 'skipped_product_updates_off',
                   'skipped_no_contact', 'already_sent', 'outcome_unknown')


def _site_url():
    """Public https origin used in notice links; invalid configuration closes the channel."""
    return _https_origin(getattr(settings, 'SITE_URL', ''))


def _https_origin(url):
    url = str(url)
    try:
        parsed = urlsplit(url)
    except ValueError:
        return None
    if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or
            parsed.query or parsed.fragment or parsed.port not in (None, 443)):
        return None
    return 'https://' + parsed.netloc + parsed.path.rstrip('/')


def _product_updates(user):
    """A missing profile keeps the default opt-in, matching account/preferences."""
    profile = AccountProfile.objects.filter(user=user).only('product_updates').first()
    return True if profile is None else bool(profile.product_updates)


def _signup_dict(signup):
    return {'notify': signup.notify, 'created_at': signup.created_at.isoformat()}


_SESSION = object()


def workflows(request, member=_SESSION):
    """The web reads the member from the session; the desktop App passes the one it resolved (or None)."""
    if request.GET:
        raise ValueError('INVALID_REQUEST')
    rows = sorted(StoreWorkflow.objects.all(),
                  key=lambda row: (_WORKFLOW_ORDER.get(row.slug, len(_WORKFLOW_ORDER)), row.slug))
    from .store_catalog import PRICES
    from .store_runs import RUNNABLE, beta_slugs, trial_available
    from .views import membership
    signups = {}
    product_updates = None
    account = None
    if request.user.is_authenticated:
        signups = {row.workflow_id: row for row in StoreDemandSignup.objects.filter(user=request.user)}
        product_updates = _product_updates(request.user)
        if member is _SESSION:
            member = membership(request)
        account = member.account if member else None
    beta = beta_slugs(account) if account is not None else set()
    items = []
    for row in rows:
        # Beta accounts see the listed page; nothing marks it as a beta to them.
        status = 'listed' if row.slug in beta else row.status
        item = {'slug': row.slug, 'status': status, 'name_zh': row.name_zh, 'name_en': row.name_en,
                'signup': _signup_dict(signups[row.slug]) if row.slug in signups else None,
                'runnable': status == 'listed' and row.slug in RUNNABLE,
                'unit_price': PRICES.get(row.slug, (None, True))[0]}
        if account is not None and item['runnable']:
            item['trial_available'] = trial_available(account, row)
        items.append(item)
    response = JsonResponse({'authenticated': request.user.is_authenticated,
                             'account_id': str(account.pk) if account else None,
                             'product_updates': product_updates, 'items': items})
    response['Cache-Control'] = 'no-store'
    return response


@sensitive_variables()
def signup(request, member=_SESSION):
    from .views import membership, payload, throttle
    if request.GET:
        raise ValueError('INVALID_REQUEST')
    data = payload(request, ('workflow', 'notify'))
    if not isinstance(data['workflow'], str) or type(data['notify']) is not bool:
        raise ValueError('INVALID_REQUEST')
    with transaction.atomic():
        workflow = StoreWorkflow.objects.select_for_update().filter(pk=data['workflow']).first()
        if workflow is None:
            return error(request, 'WORKFLOW_NOT_FOUND', 404)
        existing = StoreDemandSignup.objects.filter(workflow=workflow, user=request.user).first()
        if existing:
            return JsonResponse({'workflow': workflow.slug, **_signup_dict(existing), 'created': False})
        if workflow.status != 'preparing':
            return error(request, 'WORKFLOW_NOT_PREPARING', 409)
        if not throttle('store-signup:' + str(request.user.pk), 30):
            return error(request, 'RATE_LIMITED', 429, '请求较频繁，请稍后重试。')
        if member is _SESSION:
            member = membership(request)
        item = StoreDemandSignup.objects.create(workflow=workflow, user=request.user,
                                                account=member.account if member else None,
                                                notify=data['notify'])
        AuditEvent.objects.create(actor=request.user, account=item.account,
                                  action='store.demand_signup', request_id=request.request_id)
    return JsonResponse({'workflow': workflow.slug, **_signup_dict(item), 'created': True}, status=201)


def sms_channel_ready(template=None, approved=None):
    """Store SMS needs the verified real-delivery transport AND its own approved template
    (launch notice by default; appeal results pass theirs)."""
    if template is None:
        template, approved = settings.STORE_LAUNCH_SMS_TEMPLATE_ID, settings.STORE_LAUNCH_SMS_TEMPLATE_APPROVED
    required = ('SMS_SECRET_ID', 'SMS_SECRET_KEY', 'SMS_REGION', 'SMS_SDK_APP_ID', 'SMS_SIGN')
    return bool(approved and
        isinstance(template, str) and re.fullmatch(r'[1-9][0-9]*', template) and
        settings.AUTH_PHONE_ENABLED and settings.SMS_REAL_DELIVERY_VERIFIED and
        all(isinstance(getattr(settings, key, None), str) and getattr(settings, key).strip()
            for key in required) and
        settings.SMS_REGION in ('ap-beijing', 'ap-guangzhou', 'ap-nanjing') and
        re.fullmatch(r'[1-9][0-9]*', settings.SMS_SDK_APP_ID) and
        isinstance(settings.SMS_ALLOWED_COUNTRY_CODES, (tuple, list)) and
        settings.SMS_ALLOWED_COUNTRY_CODES and
        all(isinstance(code, str) and re.fullmatch(r'[1-9][0-9]{0,2}', code)
            for code in settings.SMS_ALLOWED_COUNTRY_CODES))


def email_channel_ready():
    from .views import email_ready
    return bool(settings.AUTH_EMAIL_TRANSPORT == 'ses' and
                email_ready(settings.STORE_LAUNCH_SES_TEMPLATE_ID) and _site_url())


def _contact(identities):
    """A bound phone means SMS only; email is never a fallback for phone users."""
    phone = identities.get('phone')
    if phone:
        return 'sms', phone.identifier
    email = identities.get('email')
    if email:
        return 'email', email.identifier
    google = identities.get('google')
    if google and google.provider_email:
        return 'email', google.provider_email
    return None, None


def _prepare_notice(signup, channel, row):
    """Commit the attempt BEFORE provider I/O; a leftover 'sending' row is never auto-retried."""
    with transaction.atomic():
        StoreDemandSignup.objects.select_for_update().get(pk=signup.pk)
        notice = row if row is not None else StoreLaunchNotice(signup=signup)
        notice.channel = channel
        notice.state = 'sending'
        notice.attempts = (notice.attempts or 0) + 1
        notice.failure_reason = ''
        notice.save()
        return notice


def _send_launch_notice(notice, channel, identifier, workflow):
    name_zh, name_en = _WORKFLOW_NAMES[workflow.slug]
    reference = ''
    try:
        if channel == 'sms':
            from .sms import send_notice
            reference = send_notice(identifier, settings.STORE_LAUNCH_SMS_TEMPLATE_ID, [name_zh])
        else:
            from .email import send_store_launch_notice
            reference = send_store_launch_notice(identifier, settings.STORE_LAUNCH_SES_TEMPLATE_ID, {
                'workflow_name': name_zh, 'workflow_name_en': name_en,
                'detail_url': _site_url() + '/pages/store-' + workflow.slug + '.html'})
    except OSError:
        # A lost response can follow a real send; this row becomes failed and is
        # retried only by an explicit rerun, matching the failed-retry contract.
        logging.getLogger('sage').warning('store_launch_notice_failed notice_id=%s', notice.pk)
    if isinstance(reference, str) and re.fullmatch(r'[A-Za-z0-9._:-]{1,128}', reference or ''):
        sent_reference = reference
    else:
        sent_reference = ''
    with transaction.atomic():
        row = StoreLaunchNotice.objects.select_for_update().get(pk=notice.pk)
        row.provider_reference = sent_reference
        if sent_reference:
            row.state, row.sent_at, row.failure_reason = 'sent', timezone.now(), ''
        else:
            row.state, row.failure_reason = 'failed', 'DELIVERY_FAILED'
        row.save(update_fields=['provider_reference', 'state', 'sent_at', 'failure_reason'])
        return row.state


def run_launch_notices(workflow, *, send):
    """Classify every signup; with send=True deliver eligible rows through approved channels."""
    counts = {key: 0 for key in NOTICE_COUNTERS}
    channel_ready = {'sms': sms_channel_ready(), 'email': email_channel_ready()}
    signups = list(StoreDemandSignup.objects.filter(workflow=workflow).order_by('pk'))
    user_ids = [row.user_id for row in signups]
    profiles = {row.user_id: row.product_updates
                for row in AccountProfile.objects.filter(user_id__in=user_ids)}
    identities = {}
    for identity in LoginIdentity.objects.filter(user_id__in=user_ids).order_by('id'):
        slot = identities.setdefault(identity.user_id, {})
        slot.setdefault(identity.method, identity)
    existing = {row.signup_id: row for row in StoreLaunchNotice.objects.filter(signup__in=signups)}
    for signup in signups:
        row = existing.get(signup.pk)
        if row is not None and row.state == 'sent':
            counts['already_sent'] += 1
            continue
        if row is not None and row.state == 'sending':
            counts['outcome_unknown'] += 1
            continue
        if not signup.notify:
            counts['skipped_notify_off'] += 1
            continue
        if not profiles.get(signup.user_id, True):
            counts['skipped_product_updates_off'] += 1
            continue
        channel, identifier = _contact(identities.get(signup.user_id, {}))
        if channel is None:
            counts['skipped_no_contact'] += 1
            continue
        if not channel_ready[channel]:
            counts['waiting_sms_channel' if channel == 'sms' else 'waiting_email_channel'] += 1
            continue
        counts['eligible_sms' if channel == 'sms' else 'eligible_email'] += 1
        if not send:
            continue
        notice = _prepare_notice(signup, channel, row)
        counts[_send_launch_notice(notice, channel, identifier, workflow)] += 1
    return counts
