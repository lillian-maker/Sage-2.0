#!/usr/bin/env bash
# Idempotent provisioning of the desktop API resource, scope, reader role and
# user bindings inside a self-hosted Logto database (verified against 1.46 schema).
#
# Everything below was reverse-engineered from the working staging tenant, so the
# column shapes and enum spellings are the ones Logto itself writes:
#   resources(tenant_id,id,name,indicator,is_default,access_token_ttl)
#   scopes(tenant_id,id,resource_id,name,description,created_at)
#   roles(tenant_id,id,name,description,type,is_default)          type = 'User'
#   roles_scopes(tenant_id,id,role_id,scope_id)
#   users_roles(tenant_id,id,user_id,role_id)   -- id has NO default, must be supplied
#
# The indicator is an RFC 8707 resource indicator: it lands in the JWT `aud` claim and
# is never resolved as a hostname. Do not point it at a URL that serves traffic.
#
# Usage:
#   INDICATOR=https://api.sagegogo.com ROLE_USERS=<logto-user-id[,id2]> \
#   LOGTO_DB_CONTAINER=sage-logto-production-logto-db-1 bash logto-desktop-rbac.sh
#
# Add --check to report current state without writing anything.
set -euo pipefail

LOGTO_DB_CONTAINER="${LOGTO_DB_CONTAINER:-}"
LOGTO_DB_USER="${LOGTO_DB_USER:-logto}"
LOGTO_DB_NAME="${LOGTO_DB_NAME:-logto}"
TENANT_ID="${TENANT_ID:-default}"
INDICATOR="${INDICATOR:-}"
RESOURCE_NAME="${RESOURCE_NAME:-Sage API}"
RESOURCE_ID="${RESOURCE_ID:-}"
SCOPE_NAME="${SCOPE_NAME:-desktop.commerce.read}"
SCOPE_DESCRIPTION="${SCOPE_DESCRIPTION:-Read the signed-in user account billing, orders and usage}"
ROLE_NAME="${ROLE_NAME:-Sage desktop commerce reader}"
ROLE_DESCRIPTION="${ROLE_DESCRIPTION:-Read-only personal commerce data for the desktop client}"
ROLE_ID="${ROLE_ID:-}"
SCOPE_ID="${SCOPE_ID:-}"
ACCESS_TOKEN_TTL="${ACCESS_TOKEN_TTL:-3600}"
ROLE_USERS="${ROLE_USERS:-}"

if [ -z "$LOGTO_DB_CONTAINER" ] || [ -z "$INDICATOR" ]; then
  echo "LOGTO_DB_CONTAINER and INDICATOR are required" >&2
  exit 2
fi

# Logto generates these ids as 21-character nanoids; any unique string works, but a
# random id per run keeps re-runs from colliding with an unrelated row.
new_id() {
  python3 -c "import secrets,string;print(''.join(secrets.choice(string.ascii_letters+string.digits+'_-') for _ in range(21)))"
}
RESOURCE_ID="${RESOURCE_ID:-$(new_id)}"
SCOPE_ID="${SCOPE_ID:-$(new_id)}"
ROLE_ID="${ROLE_ID:-$(new_id)}"

# Every value here is operator-supplied configuration, so an unexpected character means a
# mistake at the call site. Refuse loudly rather than trying to escape it into a SQL literal.
q() {
  if [[ "$1" =~ [^A-Za-z0-9_.:@/,()\ -] ]]; then
    echo "refusing unsafe character in value: $1" >&2
    exit 2
  fi
  printf "'%s'" "$1"
}

SQL="
insert into resources (tenant_id, id, name, indicator, is_default, access_token_ttl)
select $(q "$TENANT_ID"), $(q "$RESOURCE_ID"), $(q "$RESOURCE_NAME"), $(q "$INDICATOR"), false, ${ACCESS_TOKEN_TTL}::integer
where not exists (select 1 from resources where tenant_id=$(q "$TENANT_ID") and indicator=$(q "$INDICATOR"));

insert into scopes (tenant_id, id, resource_id, name, description, created_at)
select $(q "$TENANT_ID"), $(q "$SCOPE_ID"), r.id, $(q "$SCOPE_NAME"), $(q "$SCOPE_DESCRIPTION"), now()
from resources r
where r.tenant_id=$(q "$TENANT_ID") and r.indicator=$(q "$INDICATOR")
  and not exists (select 1 from scopes s where s.tenant_id=$(q "$TENANT_ID")
                   and s.resource_id=r.id and s.name=$(q "$SCOPE_NAME"));

insert into roles (tenant_id, id, name, description, type, is_default)
select $(q "$TENANT_ID"), $(q "$ROLE_ID"), $(q "$ROLE_NAME"), $(q "$ROLE_DESCRIPTION"), 'User', false
where not exists (select 1 from roles where tenant_id=$(q "$TENANT_ID") and name=$(q "$ROLE_NAME"));

insert into roles_scopes (tenant_id, id, role_id, scope_id)
select $(q "$TENANT_ID"), $(q "$(new_id)"), ro.id, s.id
from roles ro, scopes s
where ro.tenant_id=$(q "$TENANT_ID") and ro.name=$(q "$ROLE_NAME")
  and s.tenant_id=$(q "$TENANT_ID") and s.name=$(q "$SCOPE_NAME")
  and s.resource_id = (select id from resources where tenant_id=$(q "$TENANT_ID") and indicator=$(q "$INDICATOR"))
  and not exists (select 1 from roles_scopes rs where rs.role_id=ro.id and rs.scope_id=s.id);
"

# One guarded insert per requested user; users_roles refuses a null surrogate id.
IFS=', ' read -r -a USER_LIST <<< "$ROLE_USERS"
for uid in "${USER_LIST[@]:-}"; do
  [ -z "$uid" ] && continue
  SQL+="
insert into users_roles (tenant_id, id, user_id, role_id)
select $(q "$TENANT_ID"), $(q "$(new_id)"), $(q "$uid"), ro.id
from roles ro
where ro.tenant_id=$(q "$TENANT_ID") and ro.name=$(q "$ROLE_NAME")
  and not exists (select 1 from users_roles ur where ur.user_id=$(q "$uid") and ur.role_id=ro.id);
"
done

VERIFY_SQL="
select 'resource: '||id||' indicator='||indicator||' ttl='||access_token_ttl::text
  from resources where tenant_id=$(q "$TENANT_ID") and indicator=$(q "$INDICATOR");
select 'scope: '||id||' name='||name from scopes
  where tenant_id=$(q "$TENANT_ID") and name=$(q "$SCOPE_NAME");
select 'role: '||id||' name='||name from roles
  where tenant_id=$(q "$TENANT_ID") and name=$(q "$ROLE_NAME");
select 'binding: '||ur.user_id||' -> '||ro.name from users_roles ur join roles ro on ro.id=ur.role_id
  where ro.tenant_id=$(q "$TENANT_ID") and ro.name=$(q "$ROLE_NAME");
select 'scope_carriers: '||coalesce(string_agg(distinct ur.user_id, ','), 'NONE')
  from users_roles ur
  join roles ro on ro.id = ur.role_id
  join roles_scopes rs on rs.role_id = ro.id
  join scopes s on s.id = rs.scope_id
  where ro.tenant_id=$(q "$TENANT_ID") and ro.name=$(q "$ROLE_NAME")
    and s.name=$(q "$SCOPE_NAME");
"

if [ "${1:-}" = "--check" ]; then
  printf '%s' "$VERIFY_SQL" | docker exec -i "$LOGTO_DB_CONTAINER" \
    psql -U "$LOGTO_DB_USER" -d "$LOGTO_DB_NAME" -v ON_ERROR_STOP=1 -tA -f -
  exit 0
fi

printf '%s' "$SQL$VERIFY_SQL" | docker exec -i "$LOGTO_DB_CONTAINER" \
  psql -U "$LOGTO_DB_USER" -d "$LOGTO_DB_NAME" -v ON_ERROR_STOP=1 -tA -f -

cat <<'NOTE'

After a successful run:
  * Scopes only appear on tokens minted AFTER the binding exists. An access token issued
    earlier keeps its old (possibly empty) scope until it expires.
  * The token request must send resource=<indicator> or Logto returns an opaque token that
    a Django resource server cannot verify locally.
  * refresh_token requires BOTH scope=...offline_access and prompt=consent on the authorize
    request; offline_access alone yields no refresh token (measured on staging 2026-12-08).
NOTE
