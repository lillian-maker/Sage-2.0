"""Sage Store for the desktop App: `/api/desktop/store/*`.

Authentication is the native bearer access token only (see `desktop_auth`); a Django
session or cookie never selects the user or the account. Store writes need their own
scope, read from `SAGE_DESKTOP_STORE_SCOPE` (default `desktop.store`).

The App names the billing account in `X-Billing-Account`. It must be one of the
user's active memberships; account-bound routes refuse without it. Runs, quotes,
uploads, usage and funding reuse the web Store handlers with `source='app'`, so
prices, Credits holds and visibility rules are the same as on the web.

Authentication refusals use the desktop `{'state': 'refused', 'code': ...}` shape;
everything after that uses the web Store `{'error': {...}}` shape.
"""
import logging
import os
import uuid

from django.db import DatabaseError
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from . import store, store_web
from .desktop_auth import DesktopAuthError, authenticate_desktop_request
from .http import error
from .models import Membership

logger = logging.getLogger('sage')

DEFAULT_STORE_SCOPE = 'desktop.store'
SOURCE = 'app'


def store_scope():
    return os.environ.get('SAGE_DESKTOP_STORE_SCOPE', DEFAULT_STORE_SCOPE).strip() or DEFAULT_STORE_SCOPE


def _method(request, allowed):
    if request.method == allowed:
        return None
    response = error(request, 'METHOD_NOT_ALLOWED', 405)
    response['Allow'] = allowed
    return response


def _member(request, user, required):
    """(membership, refusal) for the account the App named in `X-Billing-Account`."""
    raw = request.headers.get('X-Billing-Account', '')
    if raw == '':
        if required:
            return None, error(request, 'ACCOUNT_REQUIRED', 400, '请先选择账户。')
        return None, None
    try:
        account_id = uuid.UUID(raw)
    except ValueError:
        account_id = None
    member = account_id and Membership.objects.select_related('account').filter(
        user=user, account_id=account_id, is_active=True).first()
    if not member:
        return None, error(request, 'ACCOUNT_UNAVAILABLE', 403, '这个账户已不可用，请重新选择账户。')
    return member, None


def accounts(request, user):
    if request.GET:
        raise ValueError('INVALID_REQUEST')
    rows = Membership.objects.select_related('account').filter(user=user, is_active=True).order_by('id')
    return JsonResponse({
        'user': {'id': str(user.pk), 'display_name': user.first_name or user.username},
        'accounts': [{'id': str(row.account_id), 'name': row.account.name, 'kind': row.account.kind,
                      'role': row.role} for row in rows]})


def _route(request, user, path):
    if path == 'accounts':
        return _method(request, 'GET') or accounts(request, user)
    if path in ('workflows', 'signups'):
        refused = _method(request, 'GET' if path == 'workflows' else 'POST')
        if refused:
            return refused
        member, refused = _member(request, user, required=path == 'signups')
        if refused:
            return refused
        return store.workflows(request, member) if path == 'workflows' else store.signup(request, member)
    member, refused = _member(request, user, required=True)
    if refused:
        return refused
    result = store_web.dispatch(request, 'store/' + path, member=member, source=SOURCE)
    return error(request, 'NOT_FOUND', 404) if result is None else result


@csrf_exempt
def store_api(request, path):
    try:
        user = authenticate_desktop_request(request, scope=store_scope())
    except DesktopAuthError as refusal:
        return JsonResponse({'state': 'refused', 'code': refusal.code}, status=refusal.status)
    # The Store handlers read the actor from request.user; never let a session supply it.
    request.user = user
    from .views import value_error_response
    try:
        return _route(request, user, path)
    except DatabaseError:
        logger.error('desktop_store_database_unavailable request_id=%s', request.request_id)
        return error(request, 'DATABASE_UNAVAILABLE', 503)
    except ValueError as exc:
        return value_error_response(request, str(exc))
