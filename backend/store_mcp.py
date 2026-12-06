"""Sage Store remote MCP (Streamable HTTP, JSON responses only), authenticated by account keys."""
import json
import logging
import re

from django.core.exceptions import RequestDataTooBig
from django.db import DatabaseError, IntegrityError, transaction
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from . import store_catalog
from .http import client_ip
from .models import StoreApiKey, StoreDemandSignup, StoreKeyCall, StoreWorkflow
from .store import WORKFLOW_CATALOG
from .store_keys import (KEY_PATTERN, account_balance, budget_dict, key_hash, month_spent, site, usable)

logger = logging.getLogger('sage')
PROTOCOL_VERSIONS = ('2025-06-18', '2025-03-26', '2024-11-05')
RATE_LIMIT = 60
RATE_WINDOW = 60
MAX_BODY = 8192
_ORDER = {slug: index for index, (slug, _, _) in enumerate(WORKFLOW_CATALOG)}

INSTRUCTIONS = ('Sage Store 提供按结果计费的出海工作流。运行前必须先调用 sage_quote 报价，把预计消耗和上限告诉用户，'
                '用户同意后才能调用 sage_run；超出单次上限时把网页确认链接交给用户。完整说明：'
                'https://sagegogo.com/install/market.md')


def _schema(properties=None, required=()):
    return {'type': 'object', 'properties': properties or {}, 'required': list(required),
            'additionalProperties': False}


_LANG = {'type': 'string', 'enum': ['zh', 'en'], 'description': '返回语言，默认 zh'}
_WORKFLOW = {'type': 'string', 'description': '工作流编号，例如 content-review'}
_RUN = {'type': 'string', 'description': '运行编号'}

TOOLS = (
    ('sage_search', '找当前 Key 可用的工作流；include_market 为 true 时列出全市场工作流。返回编号、名称、结果单位、单价、状态和是否可用。',
     _schema({'query': {'type': 'string', 'description': '关键词，可选'},
              'scene': {'type': 'string', 'description': '场景，可选'},
              'include_market': {'type': 'boolean', 'description': '是否列出全市场，默认 false'},
              'lang': _LANG}), True),
    ('sage_describe', '读一个工作流的输入要求、交付物、结果单位、不收费情形和申诉规则。',
     _schema({'workflow': _WORKFLOW, 'lang': _LANG}, ('workflow',)), True),
    ('sage_upload', '上传本次运行的输入文件，返回文件编号。',
     _schema({'filename': {'type': 'string'}, 'content_base64': {'type': 'string'}}, ('filename', 'content_base64')),
     False),
    ('sage_quote', '运行前报价：返回报价编号、预计消耗、上限和有效期；超出单次上限时返回网页确认链接。必须把费用告诉用户并得到同意。',
     _schema({'workflow': _WORKFLOW, 'inputs': {'type': 'object', 'description': '按 sage_describe 的输入要求填写'},
              'file_ids': {'type': 'array', 'items': {'type': 'string'}}}, ('workflow', 'inputs')), False),
    ('sage_run', '按报价发起运行。同一幂等键 24 小时内重复调用返回同一运行。',
     _schema({'quote_id': {'type': 'string'}, 'idempotency_key': {'type': 'string'}},
             ('quote_id', 'idempotency_key')), False),
    ('sage_provide_input', '运行需要补充输入时（NEED_INPUT），提交用户的回答后继续运行。',
     _schema({'run_id': _RUN, 'answers': {'type': 'object'}}, ('run_id', 'answers')), False),
    ('sage_get_run', '查运行状态，取交付物、实际扣的 credits 和申诉截止时间。',
     _schema({'run_id': _RUN}, ('run_id',)), True),
    ('sage_accept', '用户确认验收，提前结束申诉期。',
     _schema({'run_id': _RUN}, ('run_id',)), False),
    ('sage_appeal', '对交付结果提交申诉。',
     _schema({'run_id': _RUN, 'units': {'type': 'array', 'items': {'type': 'string'}, 'description': '申诉的单位范围'},
              'item': {'type': 'string', 'description': '结果定义条目'},
              'reason': {'type': 'string'}}, ('run_id', 'reason')), False),
    ('sage_balance', '查账户可用 credits、账户本月总预算、这把 Key 的本月预算和单次上限。', _schema(), True),
)
_TOOL_SCHEMAS = {name: schema for name, _, schema, _ in TOOLS}


def tool_list():
    return [{'name': name, 'title': name, 'description': description, 'inputSchema': schema,
             'annotations': {'readOnlyHint': read_only, 'openWorldHint': False}}
            for name, description, schema, read_only in TOOLS]


class ToolError(Exception):
    def __init__(self, code, message, **extra):
        super().__init__(code)
        self.code, self.message, self.extra = code, message, extra


def _rpc(id_, result=None, error=None, status=200, headers=None):
    body = {'jsonrpc': '2.0', 'id': id_}
    body['error' if error else 'result'] = error or result
    response = JsonResponse(body, status=status, json_dumps_params={'ensure_ascii': False})
    response['Cache-Control'] = 'no-store'
    for name, value in (headers or {}).items():
        response[name] = value
    return response


def _rpc_error(id_, code, message, data=None, **kwargs):
    error = {'code': code, 'message': message}
    if data is not None:
        error['data'] = data
    return _rpc(id_, error=error, **kwargs)


def _check_arguments(name, arguments):
    schema = _TOOL_SCHEMAS[name]
    if not isinstance(arguments, dict) or set(arguments) - set(schema['properties']):
        raise ToolError('INVALID_ARGUMENTS', '参数不符合工具说明，请按 inputSchema 传参。')
    for field in schema['required']:
        if field not in arguments:
            raise ToolError('INVALID_ARGUMENTS', f'缺少参数 {field}。')
    types = {'string': str, 'boolean': bool, 'object': dict, 'array': list}
    for field, value in arguments.items():
        expected = types[schema['properties'][field]['type']]
        if type(value) is not expected or (expected is str and len(value) > 2000):
            raise ToolError('INVALID_ARGUMENTS', f'参数 {field} 类型不对。')
        allowed = schema['properties'][field].get('enum')
        if allowed and value not in allowed:
            raise ToolError('INVALID_ARGUMENTS', f'参数 {field} 只能是 {"、".join(allowed)}。')


def _page(slug, lang):
    return site() + f'/pages/store-{slug}' + ('-en' if lang == 'en' else '') + '.html'


def _keys_page(lang):
    return site() + '/pages/profile' + ('-en' if lang == 'en' else '') + '.html#api-keys'


def _workflow_row(slug):
    return StoreWorkflow.objects.filter(pk=slug).first() if isinstance(slug, str) else None


def _summary(row, key, lang):
    detail = store_catalog.describe(row.slug, lang)
    return {'workflow': row.slug, 'name': row.name_en if lang == 'en' else row.name_zh,
            'scene': detail['scene'], 'summary': detail['summary'], 'result_unit': detail['unit'],
            'price': detail['price'], 'status': row.status,
            'available': row.status == 'listed' and row.slug in key.workflows,
            'enabled_on_key': row.slug in key.workflows, 'detail_url': _page(row.slug, lang)}


def sage_search(key, args):
    lang = args.get('lang', 'zh')
    rows = sorted((row for row in StoreWorkflow.objects.all() if row.slug in store_catalog.DETAILS),
                  key=lambda row: _ORDER.get(row.slug, len(_ORDER)))
    if not args.get('include_market'):
        rows = [row for row in rows if row.slug in key.workflows]
    items = [_summary(row, key, lang) for row in rows]
    for field in ('query', 'scene'):
        needle = args.get(field, '').strip().lower()
        if needle:
            haystack = ('name', 'summary', 'scene', 'workflow') if field == 'query' else ('scene',)
            items = [item for item in items if any(needle in item[name].lower() for name in haystack)]
    result = {'items': items}
    if not items and not args.get('include_market'):
        result['hint'] = ('这把 Key 还没有可用的工作流。传 include_market=true 查看全市场，或请账户所有者在 API Key 页开通。'
                          if lang != 'en' else 'This key has no enabled workflows. Pass include_market=true to see the '
                          'whole market, or ask the account owner to enable workflows on the API keys page.')
        result['keys_url'] = _keys_page(lang)
    return result


def sage_describe(key, args):
    lang = args.get('lang', 'zh')
    row = _workflow_row(args['workflow'])
    if row is None or row.slug not in store_catalog.DETAILS:
        raise ToolError('WORKFLOW_NOT_FOUND', '没有这个工作流编号，请先用 sage_search 查找。')
    return {**_summary(row, key, lang), **store_catalog.describe(row.slug, lang)}


def _not_open(message):
    raise ToolError('WORKFLOW_NOT_READY', message)


def sage_upload(key, args):
    _not_open('目前还没有可以通过 AI 工具运行的工作流，暂不接收文件。')


def sage_quote(key, args):
    row = _workflow_row(args['workflow'])
    if row is None or row.slug not in store_catalog.DETAILS:
        raise ToolError('WORKFLOW_NOT_FOUND', '没有这个工作流编号，请先用 sage_search 查找。')
    if row.status == 'preparing':
        try:
            with transaction.atomic():
                StoreDemandSignup.objects.get_or_create(workflow=row, user=key.created_by,
                                                        defaults={'account': key.account, 'notify': True})
        except IntegrityError:
            pass
        _not_open('这个工作流正在准备，已记录你的需求。')
    if row.slug not in key.workflows:
        raise ToolError('WORKFLOW_NOT_ENABLED', '这个工作流还没开通给当前 Key。', enable_url=_keys_page('zh'))
    _not_open('这个工作流暂时不能通过 AI 工具运行。')


def sage_run(key, args):
    raise ToolError('QUOTE_EXPIRED', '报价不存在或已过期，请先用 sage_quote 重新报价。')


def _no_run(key, args):
    raise ToolError('RUN_NOT_FOUND', '没有找到这个运行编号。')


def sage_balance(key, args):
    balance, scope = account_balance(key.account)
    if balance is None:
        raise ToolError('BALANCE_UNAVAILABLE', '暂时查不到余额，请稍后重试。')
    used = month_spent(key.account, key)
    return {'account_name': key.account.name, 'account_kind': key.account.kind, 'credits_available': balance,
            'credits_scope': scope, 'account_budget': budget_dict(key.account),
            'key_budget': {'monthly_budget': key.monthly_budget, 'month_used': str(used),
                           'remaining': str(max(0, key.monthly_budget - used))},
            'per_run_cap': key.per_run_cap, 'billing_url': site() + '/pages/billing.html#credits'}


HANDLERS = {'sage_search': sage_search, 'sage_describe': sage_describe, 'sage_upload': sage_upload,
            'sage_quote': sage_quote, 'sage_run': sage_run, 'sage_provide_input': _no_run,
            'sage_get_run': _no_run, 'sage_accept': _no_run, 'sage_appeal': _no_run,
            'sage_balance': sage_balance}


def _tool_result(data, is_error=False):
    return {'content': [{'type': 'text', 'text': json.dumps(data, ensure_ascii=False)}],
            'structuredContent': data, 'isError': is_error}


def _authenticate(request):
    """Returns (key, retry_after); a bad key gives (None, None)."""
    header = request.headers.get('Authorization', '')
    match = re.fullmatch(r'Bearer ([!-~]{1,100})', header)
    if not match or not KEY_PATTERN.fullmatch(match.group(1)):
        return None, None
    now = timezone.now()
    with transaction.atomic():
        key = StoreApiKey.objects.select_for_update().select_related('account', 'created_by').filter(
            key_hash=key_hash(match.group(1))).first()
        if key is None or not usable(key, now):
            return None, None
        if key.rate_window_at is None or (now - key.rate_window_at).total_seconds() >= RATE_WINDOW:
            key.rate_window_at, key.rate_count = now, 0
        if key.rate_count >= RATE_LIMIT:
            return key, max(1, int(RATE_WINDOW - (now - key.rate_window_at).total_seconds()))
        key.rate_count += 1
        key.last_used_at = now
        key.save(update_fields=['rate_window_at', 'rate_count', 'last_used_at'])
    return key, None


def _unauthorized(id_):
    return _rpc_error(id_, -32001, 'KEY_INVALID: Key 无效、过期或已吊销。', {
        'code': 'KEY_INVALID', 'keys_url': _keys_page('zh'),
        'install_url': 'https://sagegogo.com/install/market.md'}, status=401,
        headers={'WWW-Authenticate': 'Bearer realm="sage-store", error="invalid_token"'})


@csrf_exempt
def mcp(request):
    if request.method != 'POST':
        response = HttpResponse(status=405)
        response['Allow'] = 'POST'
        return response
    origin = request.headers.get('Origin')
    if (origin and origin != site()) or request.GET:
        return _rpc_error(None, -32600, 'Request rejected.', status=403)
    try:
        raw = request.body
    except RequestDataTooBig:
        return _rpc_error(None, -32600, 'Request body too large.', status=413)
    if len(raw) > MAX_BODY:
        return _rpc_error(None, -32600, 'Request body too large.', status=413)
    try:
        message = json.loads(raw)
    except (ValueError, UnicodeDecodeError, RecursionError):
        return _rpc_error(None, -32700, 'Parse error.', status=400)
    if not isinstance(message, dict) or message.get('jsonrpc') != '2.0' or not isinstance(message.get('method'), str):
        return _rpc_error(None, -32600, 'Invalid request; batches are not supported.', status=400)
    id_ = message.get('id')
    if 'id' in message and (type(id_) not in (str, int) or (isinstance(id_, str) and len(id_) > 200)):
        return _rpc_error(None, -32600, 'Invalid id.', status=400)
    try:
        key, retry_after = _authenticate(request)
    except DatabaseError:
        logger.error('store_mcp_database_unavailable request_id=%s', request.request_id)
        return _rpc_error(id_, -32603, 'Service unavailable.', status=503)
    if key is None:
        return _unauthorized(id_)
    if retry_after is not None:
        return _rpc_error(id_, -32002, f'RATE_LIMITED: 请求过多，请 {retry_after} 秒后重试。',
                          {'code': 'RATE_LIMITED', 'retry_after': retry_after}, status=429,
                          headers={'Retry-After': str(retry_after)})
    if 'id' not in message:
        return HttpResponse(status=202)
    method, params = message['method'], message.get('params', {})
    if not isinstance(params, dict):
        return _rpc_error(id_, -32602, 'Invalid params.')
    if method == 'initialize':
        requested = params.get('protocolVersion')
        return _rpc(id_, {'protocolVersion': requested if requested in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
                          'capabilities': {'tools': {'listChanged': False}},
                          'serverInfo': {'name': 'sage-store', 'title': 'Sage Store', 'version': '1.0.0'},
                          'instructions': INSTRUCTIONS})
    if method == 'ping':
        return _rpc(id_, {})
    if method == 'tools/list':
        return _rpc(id_, {'tools': tool_list()})
    if method != 'tools/call':
        return _rpc_error(id_, -32601, 'Method not found.')
    name = params.get('name')
    if name not in HANDLERS:
        return _rpc_error(id_, -32602, f'Unknown tool: {str(name)[:60]}')
    outcome = 'ok'
    try:
        _check_arguments(name, params.get('arguments', {}))
        result = _tool_result(HANDLERS[name](key, params.get('arguments', {})))
    except ToolError as exc:
        outcome = exc.code
        result = _tool_result({'error': {'code': exc.code, 'message': exc.message, **exc.extra}}, True)
    except DatabaseError:
        logger.error('store_mcp_database_unavailable request_id=%s', request.request_id)
        return _rpc_error(id_, -32603, 'Service unavailable.', status=503)
    StoreKeyCall.objects.create(key=key, tool=name, ip=client_ip(request), outcome=outcome[:40], credits='0')
    return _rpc(id_, result)
