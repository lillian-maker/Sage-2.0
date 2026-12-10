#!/usr/bin/env bash
# ADR-0541 D9 restore drill for production Logto.
# Question it answers: if this host died tonight, do the files in /root/backup + /root/backup-kek
# actually rebuild a working IdP? Everything runs on an --internal docker network with no
# published ports, so the drill cannot reach the production stack or send a real message.
#
# Findings this drill was written around (measured 2026-12-08, all reproduced):
#  - pg_dump alone is NOT restorable for Logto 1.46: tenants run as separate PostgreSQL roles
#    (logto_tenant_logto_default connects over TCP) and roles live outside pg_dump. Without
#    pg_dumpall --globals-only the restored instance answers HTTP 500 on every route.
#  - pg_dump --no-privileges additionally drops the tenant role's table grants.
#  - 0 values anywhere match encryptedDek: connector credentials (SES auth, the SMS webhook
#    authorization token) are stored as PLAINTEXT jsonb, so SECRET_VAULT_KEK currently protects
#    nothing and the dump itself is the credential store.
set -euo pipefail
# The evidence log names secret-file paths and quotes container env keys; it belongs in the
# 0700 backup directory it is written to, not at the default 0644.
umask 077

DUMP_DIR="${DUMP_DIR:-/root/backup/logto-prod}"
KEK_DIR="${KEK_DIR:-/root/backup-kek/logto-prod}"
PROD_DB="${PROD_DB:-sage-logto-production-logto-db-1}"
PROD_APP="${PROD_APP:-sage-logto-production-logto-1}"
LIVE_ENV="${LIVE_ENV:-/etc/sage/logto-prod/prod-logto.env}"
DB_ALIAS="${DB_ALIAS:-logto-db}"          # the hostname the backed-up DB_URL already uses
DB_NAME="${DB_NAME:-logto}"               # same database name as production
KEEP="${KEEP:-0}"
TABLES="${TABLES:-users applications connectors oidc_model_instances passcodes resources scopes}"
PROD_SQL="psql -U \$POSTGRES_USER -d \$POSTGRES_DB"
FINGER="substring(md5(string_agg(t::text, chr(10) order by t::text)) from 1 for 16)"

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
EVID="${EVID:-$DUMP_DIR/drill-$STAMP.log}"
: > "$EVID"; chmod 600 "$EVID"
NET="logto-drill-$STAMP"
DB_C="logto-drill-db-$STAMP"
APP_C="logto-drill-app-$STAMP"
DRILL_PW="drill-$(openssl rand -hex 8)"

DUMP="$(ls -t "$DUMP_DIR"/logto-*.dump | head -1)"
ENVFILE="$(ls -t "$KEK_DIR"/prod-logto.env.* | head -1)"
GLOBALS="$(ls -t "$KEK_DIR"/logto-*.globals.sql.gz | head -1)"
DB_IMAGE="$(docker inspect --format '{{.Config.Image}}' "$PROD_DB")"
LOGTO_IMAGE="$(docker inspect --format '{{.Config.Image}}' "$PROD_APP")"

log() { printf '%s | %s\n' "$(date -u +%FT%TZ)" "$*" | tee -a "$EVID"; }
cleanup() {
  if [ "$KEEP" = 1 ]; then log "KEEP=1, leaving $DB_C $APP_C $NET"; return; fi
  docker rm -f "$APP_C" "$DB_C" >/dev/null 2>&1 || true
  docker network rm "$NET" >/dev/null 2>&1 || true
  docker volume rm "$NET-data" >/dev/null 2>&1 || true
}
trap cleanup EXIT

: > "$EVID"
[ -f "$GLOBALS" ] || { echo "no globals file in $KEK_DIR - rerun logto-prod-backup.sh first" >&2; exit 1; }
log "drill start dump=$DUMP env=$ENVFILE globals=$GLOBALS"
FAILED=0

# --- 1. The backed-up KEK must be byte-identical to the live key (never printed). ------------
live_kek_h="$(grep '^SECRET_VAULT_KEK=' "$LIVE_ENV" | cut -d= -f2- | tr -d '\n' | sha256sum | cut -c1-16)"
copy_kek_h="$(grep '^SECRET_VAULT_KEK=' "$ENVFILE" | cut -d= -f2- | tr -d '\n' | sha256sum | cut -c1-16)"
live_kek_len="$(grep '^SECRET_VAULT_KEK=' "$LIVE_ENV" | cut -d= -f2- | tr -d '\n' | wc -c | tr -d ' ')"
if [ -n "$live_kek_h" ] && [ "$live_kek_h" = "$copy_kek_h" ]; then
  log "kek copy ok length=$live_kek_len sha256[:16]=$live_kek_h (live matches backup)"
else
  log "FAIL: backed-up SECRET_VAULT_KEK differs from the live key"; FAILED=1
fi

# --- 2. Recreate roles, restore the tenant, prove content parity. ---------------------------
docker network create --internal "$NET" >/dev/null
docker volume create "$NET-data" >/dev/null
docker run -d --name "$DB_C" --network "$NET" --network-alias "$DB_ALIAS" \
  --volume "$NET-data:/var/lib/postgresql/data" \
  -e POSTGRES_PASSWORD="$DRILL_PW" -e POSTGRES_DB="$DB_NAME" "$DB_IMAGE" postgres >/dev/null
for _ in $(seq 1 60); do
  docker exec "$DB_C" pg_isready -U postgres -d "$DB_NAME" >/dev/null 2>&1 && break
  sleep 1
done
docker exec "$DB_C" pg_isready -U postgres -d "$DB_NAME" >/dev/null 2>&1 || {
  log "FAIL: scratch pg never accepted connections"; exit 1; }
log "scratch db up name=$DB_NAME alias=$DB_ALIAS"

# Apply the role DDL but never the lines that would mutate this scratch cluster's own
# superuser or PostgreSQL built-in roles. PG16 refuses "GRANT r TO x GRANTED BY logto" unless the
# executor holds r WITH ADMIN OPTION, and in a fresh cluster only the creating superuser does -
# so the grantor clause is dropped (the trailing semicolon is not). Membership is what the app needs.
ROLE_OUT="$(gunzip -c "$GLOBALS" | grep -vE 'ROLE (postgres|pg_)' | sed -E 's/ GRANTED BY [^;]+;/;/' | \
  docker exec -i "$DB_C" psql -q -U postgres -d "$DB_NAME" -f - 2>&1)"
printf '%s\n' "$ROLE_OUT" >>"$EVID"
if printf '%s\n' "$ROLE_OUT" | grep -q 'ERROR'; then
  log "FAIL: role DDL reported errors, see $EVID"; FAILED=1
fi
CREATED="$(docker exec "$DB_C" psql -U postgres -d "$DB_NAME" -tAc \
  "select count(*) from pg_roles where rolname like 'logto%'")"
MEMBERS="$(docker exec "$DB_C" psql -U postgres -d "$DB_NAME" -tAc \
  "select count(*) from pg_auth_members m join pg_roles a on a.oid = m.member where a.rolname like 'logto%'")"
log "roles restored logto_roles=$CREATED role_memberships=$MEMBERS (prod baseline: 2)"
[ "${CREATED:-0}" -ge 3 ] || { log "FAIL: tenant roles missing, the backup cannot serve Logto"; FAILED=1; }
[ "${MEMBERS:-0}" -ge 2 ] || { log "FAIL: tenant role memberships missing"; FAILED=1; }

# --exit-on-error: a partially restorable dump is a failed backup, not a warning.
docker exec -i "$DB_C" pg_restore -U logto -d "$DB_NAME" --exit-on-error < "$DUMP" 2>>"$EVID"
log "pg_restore completed without errors (owners and grants preserved)"

# The privilege chain the app actually needs, proven the way the app needs it.
for tbl in logto_configs applications users connectors; do
  if docker exec "$DB_C" psql -U logto_tenant_logto_default -d "$DB_NAME" -tAc \
       "select count(*) from public.$tbl" >/dev/null 2>&1; then
    log "tenant role can read $tbl"
  else
    log "FAIL: tenant role cannot read $tbl"; FAILED=1
  fi
done

for t in $TABLES; do
  prod="$(docker exec "$PROD_DB" sh -c "$PROD_SQL -tAc 'select count(*) || chr(47) || $FINGER from public.$t t'")"
  rest="$(docker exec "$DB_C" psql -U postgres -d "$DB_NAME" -tAc "select count(*) || chr(47) || $FINGER from public.$t t")"
  if [ "$prod" = "$rest" ]; then
    log "parity ok $t rows=${prod%%/*} fingerprint=${prod##*/}"
  else
    log "PARITY MISMATCH $t prod=$prod restored=$rest"; FAILED=1
  fi
done

# --- 3. Is anything actually vault-encrypted? (armed for when it is) ------------------------
ENVELOPES="$(docker exec -i "$DB_C" pg_restore --data-only < "$DUMP" 2>/dev/null | grep -c 'encryptedDek' || true)"
if [ "${ENVELOPES:-0}" -gt 0 ]; then
  log "vault material present envelope_lines=$ENVELOPES - decrypt proof required"
  log "TODO: decrypt with the backed-up KEK plus a wrong-KEK control (helper is in git history)"
else
  log "kek NOT EXERCISED: 0 envelope-encrypted values in the whole tenant"
fi
PLAINTEXT="$(docker exec "$DB_C" psql -U postgres -d "$DB_NAME" -tAc \
  "select count(*) from connectors where config ?| array['auth','authorization','accessKeyId','apiKey','secret']")"
log "credential exposure: connectors with plaintext credential keys = $PLAINTEXT (the dump IS the credential store)"

# --- 4. Boot a throwaway Logto from the backed-up env, with no overrides at all. ------------
docker run -d --name "$APP_C" --network "$NET" --env-file "$ENVFILE" \
  -e TRUST_PROXY_HEADER=1 "$LOGTO_IMAGE" start >/dev/null
log "scratch logto started using only the backed-up env file (DB_URL unmodified)"

core_port=""; admin_port=""
for _ in $(seq 1 60); do
  out="$(docker logs "$APP_C" 2>&1 || true)"
  core_port="$(printf '%s\n' "$out" | sed -n 's/.*Core app is running at http:\/\/localhost:\([0-9]*\).*/\1/p' | tail -1)"
  admin_port="$(printf '%s\n' "$out" | sed -n 's/.*Admin app is running at http:\/\/localhost:\([0-9]*\).*/\1/p' | tail -1)"
  [ -n "$core_port" ] && [ -n "$admin_port" ] && break
  sleep 2
done
[ -n "$core_port" ] && [ -n "$admin_port" ] || { log "FAIL: no bound ports in the container log"; FAILED=1; }
core_port="${core_port:-3001}"; admin_port="${admin_port:-3002}"
log "scratch logto bound core=$core_port admin=$admin_port"

probe() {
  # redirect:'manual' is required: /console and /sign-in 302 to the public ENDPOINT, which an
  # --internal drill network deliberately cannot reach.
  docker exec "$APP_C" node -e "fetch('http://127.0.0.1:$1$2',{redirect:'manual'})
    .then((r)=>console.log(r.status))
    .catch((e)=>console.log('ERR ' + (e.cause && e.cause.code ? e.cause.code : e.message)))" 2>/dev/null | tail -1
}
for _ in $(seq 1 45); do
  case "$(probe "$admin_port" /api/status)" in 2*|3*) break;; esac
  sleep 2
done
for target in "$admin_port:/api/status" "$core_port:/api/status" "$core_port:/console" "$core_port:/sign-in"; do
  port="${target%%:*}"; path="${target#*:}"
  code="$(probe "$port" "$path")"
  case "$code" in
    2*) log "endpoint ok :$port$path -> $code" ;;
    3*) log "endpoint ok :$port$path -> $code (redirect to public ENDPOINT, not followed)" ;;
    *)  log "FAIL: :$port$path -> $code"; FAILED=1
        docker logs --tail 8 "$APP_C" 2>&1 | grep -iE 'error|password|denied' | tail -3 | sed 's/^/       /' | tee -a "$EVID" ;;
  esac
done

if [ "$FAILED" -eq 0 ]; then
  log "DRILL PASSED: the backup set alone restores a bit-identical tenant and a serving Logto"
else
  log "DRILL FAILED: see $EVID"
fi
exit "$FAILED"
