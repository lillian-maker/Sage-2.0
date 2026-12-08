"""Sage Store web API for runs: uploads, quotes, runs, acceptance, appeals, usage and signed downloads."""
import re
import uuid

from django.db import transaction
from django.db.models import Count, Q, Sum
from django.http import HttpResponse, JsonResponse
from django.utils import timezone

from . import store_runs
from .http import error
from .models import StoreAppeal, StoreFile, StoreRun, StoreRunUnit
from .store_runs import StoreError

PAGE = 20
UPLOADS_PER_HOUR = 300


def _fail(request, exc):
    response = JsonResponse({'error': {'code': exc.code, 'message': exc.message, **exc.extra},
                             'request_id': str(request.request_id)}, status=exc.status)
    return response


def _member(request, write):
    from .views import membership
    member = membership(request)
    if member is None:
        return None, error(request, 'FORBIDDEN', 403, '请先选择账户。')
    expected = request.headers.get('X-Billing-Account')
    if (write and not expected) or (expected and expected != str(member.account_id)):
        return None, error(request, 'ACCOUNT_CHANGED', 409, '当前账户已改变，请刷新确认后重新操作。')
    return member, None


def _manager(member):
    return member.role in ('owner', 'billing_admin')


def _visible_runs(member):
    rows = StoreRun.objects.filter(account=member.account).select_related(
        'workflow', 'key', 'started_by', 'confirmed_by', 'quote')
    return rows if _manager(member) else rows.filter(started_by=member.user, key__isnull=True)


def _run(member, number):
    if not isinstance(number, str) or not re.fullmatch(r'R[0-9A-Z]{9}', number):
        return None
    return _visible_runs(member).filter(number=number).first()


def _query(request, allowed):
    if set(request.GET) - set(allowed) or any(len(request.GET.getlist(name)) > 1 for name in request.GET):
        raise ValueError('INVALID_REQUEST')
    return request.GET


def upload(request, member):
    from .views import throttle
    _query(request, ())
    purpose = request.POST.get('purpose', 'input')
    files = request.FILES.getlist('file')
    if purpose not in ('input', 'appeal') or len(files) != 1 or set(request.POST) - {'purpose'}:
        raise ValueError('INVALID_REQUEST')
    with transaction.atomic():
        allowed = throttle('store-upload:' + str(member.account_id), UPLOADS_PER_HOUR)
    if not allowed:
        return error(request, 'RATE_LIMITED', 429, '上传太频繁，请稍后再试。')
    upload_file = files[0]
    limit = store_runs.INPUT_MAX_BYTES if purpose == 'input' else store_runs.APPEAL_MAX_BYTES
    if upload_file.size > limit:
        raise StoreError('INPUT_INVALID', 422, f'单个文件不能超过 {limit // (1024 * 1024)} MB。')
    row = store_runs.save_file(member.account, purpose, upload_file.name, upload_file.read(), user=request.user)
    return JsonResponse({'file': store_runs.file_dict(row)}, status=201)


def quote(request, member, source='web'):
    from .views import payload
    _query(request, ())
    data = payload(request, ('workflow', 'category', 'file_ids'), optional=('lang',))
    lang = 'en' if data.get('lang') == 'en' else 'zh'
    item = store_runs.create_quote(member.account, data['workflow'], source=source, user=request.user,
                                   membership=member, category=data['category'], file_ids=data['file_ids'])
    return JsonResponse({'quote': store_runs.quote_dict(item, membership=member, lang=lang)}, status=201)


def quote_detail(request, member, code):
    lang = 'en' if _query(request, ('lang',)).get('lang') == 'en' else 'zh'
    item = store_runs.find_quote(member.account, code)
    if item is not None and item.source == 'agent' and not _manager(member):
        return error(request, 'FORBIDDEN', 403, '请让账户所有者或计费管理员确认。')
    if item is None or not (_manager(member) or item.created_by_id == request.user.pk):
        return error(request, 'QUOTE_NOT_FOUND', 404, '没有找到这笔报价。')
    result = store_runs.quote_dict(item, membership=member if item.source in store_runs.MEMBER_SOURCES else None, lang=lang)
    result['can_decide'] = _manager(member) and item.needs_confirm and not result['processed'] and not result['expired']
    run = StoreRun.objects.filter(quote=item).first()
    result['run_id'] = run.number if run else None
    return JsonResponse({'quote': result, 'role': member.role})


def quote_decide(request, member, code, decision):
    from .views import payload
    _query(request, ())
    payload(request, ())
    item = store_runs.find_quote(member.account, code)
    if item is None or item.source != 'agent':
        return error(request, 'QUOTE_NOT_FOUND', 404, '没有找到这笔报价。')
    item = store_runs.decide_quote(item, request.user, member, 'confirmed' if decision == 'confirm' else 'rejected')
    return JsonResponse({'quote': store_runs.quote_dict(item)})


def start(request, member):
    from .views import payload
    _query(request, ())
    data = payload(request, ('quote_id',))
    run, created = store_runs.start_run(member.account, data['quote_id'], user=request.user, membership=member)
    if created:
        store_runs.advance(run.pk, force=True)
        run = StoreRun.objects.get(pk=run.pk)
    return JsonResponse({'run': store_runs.run_dict(run)}, status=201 if created else 200)


def runs(request, member):
    query = _query(request, ('offset', 'view', 'workflow'))
    raw = query.get('offset', '0')
    view = query.get('view', 'all')
    if not re.fullmatch(r'[0-9]{1,6}', raw) or view not in ('all', 'review', 'appeals'):
        raise ValueError('INVALID_REQUEST')
    rows = _visible_runs(member)
    if query.get('workflow'):
        rows = rows.filter(workflow_id=query['workflow'])
    now = timezone.now()
    if view == 'review':
        rows = rows.filter(appeal_deadline__gt=now, accepted_at__isnull=True).exclude(appeal__state='decided')
    elif view == 'appeals':
        rows = rows.filter(appeal__isnull=False)
    offset = int(raw)
    page = list(rows.order_by('-created_at')[offset:offset + PAGE + 1])
    for run in page[:PAGE]:
        if run.state in ('queued', 'running'):
            store_runs.refresh(run)
    page = [StoreRun.objects.select_related('workflow', 'key', 'started_by', 'confirmed_by', 'quote').get(pk=run.pk)
            for run in page]
    counts = {'review': _visible_runs(member).filter(appeal_deadline__gt=now, accepted_at__isnull=True)
              .exclude(appeal__state='decided').count(),
              'appeals_open': _visible_runs(member).filter(appeal__state='open').count()}
    return JsonResponse({'items': [store_runs.run_dict(run, links=False) for run in page[:PAGE]], 'offset': offset,
                         'next_offset': offset + PAGE if len(page) > PAGE else None, 'counts': counts,
                         'role': member.role, 'scope': 'account' if _manager(member) else 'mine'})


def run_detail(request, member, number):
    _query(request, ())
    run = _run(member, number)
    if run is None:
        return error(request, 'RUN_NOT_FOUND', 404, '没有找到这次运行。')
    run = store_runs.refresh(run)
    return JsonResponse({'run': store_runs.run_dict(run, detail=True), 'role': member.role})


def run_action(request, member, number, action, source='web'):
    from .views import payload
    _query(request, ())
    run = _run(member, number)
    if run is None:
        return error(request, 'RUN_NOT_FOUND', 404, '没有找到这次运行。')
    if action == 'cancel':
        payload(request, ())
        run = store_runs.request_cancel(run)
    elif action == 'accept':
        payload(request, ())
        run = store_runs.accept(run, user=request.user)
    elif action == 'appeal':
        data = payload(request, ('reason',), optional=('units', 'item', 'file_ids'))
        store_runs.create_appeal(run, user=request.user, units=data.get('units'), item=data.get('item', ''),
                                 reason=data['reason'], file_ids=data.get('file_ids', []))
    elif action == 'materials':
        data = payload(request, (), optional=('note', 'file_ids'))
        appeal = StoreAppeal.objects.filter(run=run).first()
        if appeal is None:
            return error(request, 'APPEAL_NOT_FOUND', 404, '这次运行还没有申诉。')
        store_runs.add_material(appeal, user=request.user, note=data.get('note', ''), file_ids=data.get('file_ids', []))
    elif action == 'retry':
        data = payload(request, (), optional=('lang',))
        if run.state != 'failed' or run.source not in store_runs.MEMBER_SOURCES or run.started_by_id != request.user.pk:
            return error(request, 'RUN_NOT_RETRYABLE', 409, '只有自己发起的失败运行可以重试。')
        files = [str(unit.file_id) for unit in run.unit_rows.order_by('position') if unit.file_id]
        item = store_runs.create_quote(member.account, run.workflow_id, source=source, user=request.user,
                                       membership=member, category=run.category, file_ids=files)
        return JsonResponse({'quote': store_runs.quote_dict(item, membership=member,
                                                            lang='en' if data.get('lang') == 'en' else 'zh')}, status=201)
    run = StoreRun.objects.get(pk=run.pk)
    return JsonResponse({'run': store_runs.run_dict(run, detail=True)})


def funding_view(request, member, source='web'):
    """What the web or App run page can show before a quote: funds, trial and list price."""
    query = _query(request, ('workflow',))
    row = store_runs.workflow_row(query.get('workflow', 'content-review'))
    from .store_catalog import DETAILS, PRICES
    if row is None or row.slug not in DETAILS:
        return error(request, 'WORKFLOW_NOT_FOUND', 404, '没有这个工作流编号。')
    state = store_runs.access(member.account, row)
    price, placeholder = PRICES[row.slug]
    runnable = state != 'preparing' and row.slug in store_runs.RUNNABLE
    return JsonResponse({
        'workflow': row.slug, 'runnable': runnable, 'beta': state == 'beta', 'unit_price': price,
        'price_placeholder': placeholder, 'trial_units': store_runs.TRIAL_UNITS,
        'trial_available': runnable and store_runs.trial_available(member.account, row),
        'funding': store_runs.funding(member.account, source, member),
        'account': {'id': str(member.account_id), 'name': member.account.name, 'kind': member.account.kind},
        'role': member.role})


def usage(request, member):
    query = _query(request, ('group',))
    group = query.get('group', 'workflow')
    if group not in ('workflow', 'key', 'source'):
        raise ValueError('INVALID_REQUEST')
    rows = _visible_runs(member)
    month = store_runs.month_start(timezone.now())
    field = {'workflow': 'workflow_id', 'key': 'key_id', 'source': 'source'}[group]
    # Annotation names must differ from the model fields they sum.
    aggregates = rows.values(field).annotate(
        n_runs=Count('id'), n_units=Sum('billable_units'), n_charged=Sum('charged'), n_refunded=Sum('refunded'),
        n_month_charged=Sum('charged', filter=Q(finished_at__gte=month)),
        n_reserved=Sum('reserved', filter=Q(state__in=('queued', 'running'))),
        n_list_charge=Sum('list_charge')).order_by(field)
    names = {}
    if group == 'key':
        from .models import StoreApiKey
        from .store_keys import display
        names = {key.pk: {'name': key.name, 'display': display(key)}
                 for key in StoreApiKey.objects.filter(account=member.account)}
    elif group == 'workflow':
        from .models import StoreWorkflow
        names = {row.slug: {'name_zh': row.name_zh, 'name_en': row.name_en} for row in StoreWorkflow.objects.all()}
    items = []
    for row in aggregates:
        ident = row[field]
        items.append({'id': str(ident) if ident is not None else None, **names.get(ident, {}),
                      'runs': row['n_runs'], 'units': row['n_units'] or 0, 'charged': row['n_charged'] or 0,
                      'refunded': row['n_refunded'] or 0, 'month_charged': row['n_month_charged'] or 0,
                      'reserved': row['n_reserved'] or 0, 'list_charge': row['n_list_charge'] or 0})
    return JsonResponse({'group': group, 'items': items, 'scope': 'account' if _manager(member) else 'mine'})


def dispatch(request, path, *, member=None, source='web'):
    """Logged-in Store run routes; returns None when the path is not a run route.

    The web passes nothing and the member comes from the session; the desktop App
    passes the member it resolved from its bearer token and `source='app'`.
    """
    match = re.fullmatch(r'store/(files|quotes|runs|usage|funding)(?:/([^/]+))?(?:/([a-z]+))?', path)
    if not match:
        return None
    kind, ident, action = match.groups()
    write = request.method == 'POST'
    routes = {('files', None, None): 'POST', ('quotes', None, None): 'POST', ('runs', None, None): ('GET', 'POST'),
              ('usage', None, None): 'GET', ('funding', None, None): 'GET'}
    if kind == 'quotes' and ident:
        allowed = 'POST' if action in ('confirm', 'reject') else ('GET' if action is None else None)
    elif kind == 'runs' and ident:
        allowed = 'POST' if action in ('cancel', 'accept', 'appeal', 'materials', 'retry') else (
            'GET' if action is None else None)
    else:
        allowed = routes.get((kind, ident, action))
    if allowed is None:
        return error(request, 'NOT_FOUND', 404)
    if request.method not in (allowed if isinstance(allowed, tuple) else (allowed,)):
        response = error(request, 'METHOD_NOT_ALLOWED', 405)
        response['Allow'] = allowed if isinstance(allowed, str) else ', '.join(allowed)
        return response
    if member is None:
        member, denied = _member(request, write)
        if denied:
            return denied
    try:
        if kind == 'files':
            return upload(request, member)
        if kind == 'quotes':
            if ident is None:
                return quote(request, member, source)
            if action is None:
                return quote_detail(request, member, ident)
            return quote_decide(request, member, ident, action)
        if kind == 'usage':
            return usage(request, member)
        if kind == 'funding':
            return funding_view(request, member, source)
        if ident is None:
            return start(request, member) if write else runs(request, member)
        if action is None:
            return run_detail(request, member, ident)
        return run_action(request, member, ident, action, source)
    except StoreError as exc:
        return _fail(request, exc)


# ---- Public signed links ----

def _not_found(request):
    return error(request, 'NOT_FOUND', 404)


def _signed(request, kind, ident):
    if request.method not in ('GET', 'HEAD') or set(request.GET) - {'exp', 'sig'}:
        return False
    return store_runs.link_valid(kind, ident, request.GET.get('exp'), request.GET.get('sig'))


def _bytes_response(content, content_type, filename=None):
    response = HttpResponse(content, content_type=content_type)
    response['Cache-Control'] = 'private, no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    response['Content-Security-Policy'] = "default-src 'none'"
    if filename:
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


def input_file(request, file_id):
    """The workbench fetches each input image through a 24-hour signed link."""
    ident = str(file_id)
    if not _signed(request, 'input', ident):
        return _not_found(request)
    row = StoreFile.objects.filter(pk=file_id, purpose='input', deleted_at__isnull=True).first()
    content = store_runs.read_file(row.storage_name) if row else None
    if content is None:
        return _not_found(request)
    return _bytes_response(content, row.content_type)


def download(request, number, name):
    ident = f'{number}/{name}'
    if not _signed(request, 'download', ident):
        return _not_found(request)
    run = StoreRun.objects.filter(number=number, purged_at__isnull=True).first()
    if run is None:
        return _not_found(request)
    match = re.fullmatch(r'summary-(zh|en)\.csv|u([0-9]{1,2})-(input|annotation)', name)
    if not match:
        return _not_found(request)
    if match.group(1):
        return _bytes_response(store_runs.summary_csv(run, match.group(1)).encode('utf-8'),
                               'text/csv; charset=utf-8', f'sage-review-{run.number}-{match.group(1)}.csv')
    unit = StoreRunUnit.objects.select_related('file').filter(run=run, position=int(match.group(2))).first()
    if unit is None:
        return _not_found(request)
    if match.group(3) == 'annotation':
        content = store_runs.read_file(unit.annotation_name) if unit.annotation_state == 'available' else None
        content_type = 'image/png'
    else:
        content = store_runs.read_file(unit.file.storage_name) if unit.file and unit.file.deleted_at is None else None
        content_type = unit.file.content_type if unit.file else ''
    if content is None:
        return _not_found(request)
    return _bytes_response(content, content_type)
