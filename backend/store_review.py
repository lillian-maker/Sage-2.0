"""Client for the content-review workbench MCP (content-audit-mcp/v1, Streamable HTTP, JSON)."""
import hashlib
import hmac
import json
import logging
import time
import uuid
from urllib.parse import urlsplit

from django.conf import settings

logger = logging.getLogger('sage')
SCHEMA = 'content-audit-mcp/v1'
MAX_ANNOTATION_BYTES = 25 * 1024 * 1024
CATEGORY_LABELS = {'legal': ('法务合规', 'Legal compliance'), 'wording': ('措辞', 'Wording'),
                   'platform': ('平台规则', 'Platform rules'), 'design': ('设计常识', 'Design basics'),
                   'na_culture': ('北美文化', 'North American culture')}
PRODUCT_CATEGORIES = (('吸奶器', 'Breast pumps'), ('婴幼儿', 'Baby products'), ('家纺', 'Home textiles'),
                      ('家居', 'Home goods'), ('喂养', 'Feeding'), ('服纺', 'Apparel'), ('护肤', 'Skincare'),
                      ('孕产', 'Maternity'), ('快消', 'FMCG'))


class ReviewError(Exception):
    """`code` is the workbench error_code, or TRANSPORT / NOT_CONFIGURED / BAD_RESPONSE."""

    def __init__(self, code, retryable=False, retry_after=None):
        super().__init__(code)
        self.code, self.retryable, self.retry_after = code, retryable, retry_after


def configured():
    key = settings.STORE_REVIEW_KEY
    try:
        parsed = urlsplit(settings.STORE_REVIEW_MCP_URL)
    except ValueError:
        return False
    secure = parsed.scheme == 'https' or (parsed.scheme == 'http' and parsed.hostname in ('127.0.0.1', 'localhost'))
    return bool(secure and parsed.hostname and isinstance(key, str) and key.count('.') == 1 and all(key.split('.')))


def account_ref(account):
    """Opaque per-account reference: quotas and isolation on the workbench are per Sage account."""
    return 'sage_' + hashlib.sha256(('store:' + str(account.pk)).encode()).hexdigest()[:32]


def _headers(ref):
    key_id, secret = settings.STORE_REVIEW_KEY.split('.', 1)
    request_id = 'sage-' + uuid.uuid4().hex
    timestamp = str(int(time.time()))
    signature = hmac.new(secret.encode(), '\n'.join((key_id, ref, request_id, timestamp)).encode(),
                         hashlib.sha256).hexdigest()
    return {'Authorization': f'Bearer {key_id}.{secret}', 'X-Account-Ref': ref, 'X-Request-Id': request_id,
            'X-Account-Timestamp': timestamp, 'X-Account-Signature': signature,
            'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream'}


def _error_payload(text):
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get('status') == 'error' else None


def call(account, tool, arguments):
    """One stateless tools/call. Raises ReviewError; never logs URLs, keys or report text."""
    import requests
    if not configured():
        raise ReviewError('NOT_CONFIGURED')
    body = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': tool, 'arguments': arguments}}
    try:
        response = requests.post(settings.STORE_REVIEW_MCP_URL, data=json.dumps(body, ensure_ascii=False).encode(),
                                 headers=_headers(account_ref(account)), timeout=settings.STORE_REVIEW_TIMEOUT,
                                 allow_redirects=False)
    except requests.RequestException:
        logger.warning('store_review_transport tool=%s', tool)
        raise ReviewError('TRANSPORT', retryable=True) from None
    if response.status_code != 200:
        data = _error_payload(response.text[:4000]) or {}
        code = data.get('error_code') or ('UNAUTHORIZED' if response.status_code == 401 else 'TRANSPORT')
        retry = data.get('retry_after_seconds') or response.headers.get('Retry-After')
        logger.warning('store_review_http tool=%s status=%s code=%s', tool, response.status_code, code)
        raise ReviewError(code, retryable=response.status_code in (429, 500, 502, 503, 504),
                          retry_after=int(retry) if str(retry or '').isdigit() else None)
    try:
        message = response.json()
        result = message['result']
        text = ''.join(part.get('text', '') for part in result.get('content', []) if part.get('type') == 'text')
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ReviewError('BAD_RESPONSE', retryable=True) from None
    if result.get('isError'):
        data = _error_payload(text)
        if data is None:
            raise ReviewError('INTERNAL', retryable=True)
        retry = data.get('retry_after_seconds')
        raise ReviewError(str(data.get('error_code') or 'INTERNAL')[:40], retryable=bool(data.get('retryable')),
                          retry_after=retry if type(retry) is int else None)
    try:
        data = json.loads(text)
    except ValueError:
        raise ReviewError('BAD_RESPONSE', retryable=True) from None
    if not isinstance(data, dict):
        raise ReviewError('BAD_RESPONSE', retryable=True)
    return data


def fetch_annotation(url):
    """Download a signed annotation PNG; only from the configured workbench origin."""
    import requests
    target, origin = urlsplit(url), urlsplit(settings.STORE_REVIEW_MCP_URL)
    if (target.scheme, target.netloc) != (origin.scheme, origin.netloc) or not target.path.startswith('/mcp-artifacts/'):
        raise ReviewError('BAD_RESPONSE')
    try:
        response = requests.get(url, timeout=settings.STORE_REVIEW_TIMEOUT, stream=True, allow_redirects=False)
        if response.status_code != 200:
            raise ReviewError('TRANSPORT', retryable=response.status_code >= 500)
        content = b''
        for chunk in response.iter_content(65536):
            content += chunk
            if len(content) > MAX_ANNOTATION_BYTES:
                raise ReviewError('BAD_RESPONSE')
    except requests.RequestException:
        raise ReviewError('TRANSPORT', retryable=True) from None
    if not content.startswith(b'\x89PNG\r\n\x1a\n'):
        raise ReviewError('BAD_RESPONSE')
    return content
