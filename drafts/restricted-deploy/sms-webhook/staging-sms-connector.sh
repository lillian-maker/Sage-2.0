#!/usr/bin/env bash
# Bring up the staging twin of the production SMS webhook and register it as the staging
# tenant's http-sms connector. Run on the server as root.
#
# Why a second container instead of joining the production network: `sage-sms-webhook` is only
# attached to sage-logto-production_logto_edge, so the staging IdP cannot resolve its name at
# all. Connecting the two stacks would hand staging a route into the production IdP's network
# and let a mis-typed connector config send on the production SMS channel.
#
# Tencent credentials never pass through this file or the terminal: they are copied
# server-side out of the running production container, and only key names and lengths print.
set -euo pipefail
umask 077

PROD_CONTAINER=sage-sms-webhook
STAGING_CONTAINER=sage-sms-webhook-staging
STAGING_DB=sage-logto-staging-logto-db-1
STAGING_LOGTO=sage-logto-staging-logto-1
STAGING_NETWORK=sage-logto-staging_logto_edge
CODE_DIR=/opt/sage-sms-webhook-staging
ENV_FILE=/etc/sage/sms-webhook-staging.env

test -f /opt/sage-sms-webhook/app.py || { echo "FAILED: production app.py missing" >&2; exit 1; }
mkdir -p "$CODE_DIR" /etc/sage /root/backup/logto-staging
cp -p /opt/sage-sms-webhook/app.py "$CODE_DIR/app.py"
chmod 600 "$CODE_DIR/app.py"
echo "app.py sha[:24] prod=$(sha256sum /opt/sage-sms-webhook/app.py | cut -c1-24) staging=$(sha256sum "$CODE_DIR/app.py" | cut -c1-24)"

if [ ! -s "$ENV_FILE" ]; then
  docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$PROD_CONTAINER" \
    | grep -E '^(SMSREGION|SMS_SDKAPPID|SMS_SIGN_CONTENT|SMSTEMPLATEREGISTER|SMSTEMPLATESIGNIN|SMSTEMPLATEFORGOT|SMSTEMPLATEGENERIC|TENCENTCLOUD_SECRET_ID|TENCENTCLOUD_SECRET_KEY)=' \
    > "$ENV_FILE"
  {
    echo "WEBHOOK_LOG=/app/requests.jsonl"
    echo "WEBHOOK_SHARED_SECRET=$(openssl rand -hex 20)"
    echo "SMS_PHONE_HASH_SALT=$(openssl rand -hex 16)"
  } >> "$ENV_FILE"
  chmod 600 "$ENV_FILE"
  echo "env written keys=$(cut -d= -f1 "$ENV_FILE" | tr '\n' ' ')"
else
  echo "env already present, left untouched: $ENV_FILE"
fi

docker rm -f "$STAGING_CONTAINER" >/dev/null 2>&1 || true
docker run -d --name "$STAGING_CONTAINER" --restart unless-stopped \
  --network "$STAGING_NETWORK" --network-alias "$PROD_CONTAINER" \
  --env-file "$ENV_FILE" \
  -v "$CODE_DIR:/app" \
  python:3.12-slim python /app/app.py >/dev/null
sleep 2
docker ps --format '{{.Names}}\t{{.Status}}' | grep "$STAGING_CONTAINER"

# Rollback point before touching the IdP database.
BACKUP="/root/backup/logto-staging/pre-sms-connector-$(date -u +%FT%TZ).sql"
docker exec -i "$STAGING_DB" pg_dump -U logto -d logto -t public.connectors -t public.sign_in_experiences \
  --data-only > "$BACKUP"
chmod 600 "$BACKUP"
echo "backup bytes=$(wc -c < "$BACKUP") -> $BACKUP"

AUTH="$(grep '^WEBHOOK_SHARED_SECRET=' "$ENV_FILE" | cut -d= -f2-)"
CID="$(openssl rand -hex 7 | cut -c1-13)"
# The trailing `</dev/null` is load-bearing: `docker exec -i` otherwise eats the rest of this
# heredoc as its own stdin and the statements after the first one never run.
docker exec -i "$STAGING_DB" psql -U logto -d logto -v ON_ERROR_STOP=1 -v auth="$AUTH" -v cid="$CID" </dev/null <<'SQL'
begin;
insert into connectors (tenant_id, id, sync_profile, enable_token_storage, connector_id, config, metadata)
select 'default', :'cid', false, false, 'http-sms',
       jsonb_build_object('endpoint', 'http://sage-sms-webhook:3210/', 'authorization', :'auth'), '{}'::jsonb
where not exists (select 1 from connectors where connector_id = 'http-sms');
update sign_in_experiences
   set sign_in = jsonb_set(sign_in, '{methods}',
        (sign_in->'methods') || jsonb_build_array(jsonb_build_object(
            'identifier', 'phone', 'password', false, 'verificationCode', true, 'isPasswordPrimary', true)))
 where tenant_id = 'default'
   and not exists (
        select 1 from jsonb_array_elements(sign_in->'methods') m where m->>'identifier' = 'phone');
commit;
SQL

docker restart "$STAGING_LOGTO" >/dev/null
for i in $(seq 1 20); do
  sleep 2
  [ "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:3101/api/status" || echo 000)" = "204" ] && break
done

q() { docker exec -i "$STAGING_DB" psql -U logto -d logto -At -c "$1" </dev/null; }
echo "connector: $(q "select concat(id, ' ', connector_id, ' ', config->>'endpoint', ' auth_len=', length(config->>'authorization')) from connectors where connector_id='http-sms';")"
echo "sign_in identifiers: $(q "select jsonb_agg(e->>'identifier') from sign_in_experiences s, jsonb_array_elements(s.sign_in->'methods') e where s.tenant_id='default';")"
echo "experience api: $(curl -s http://127.0.0.1:3101/api/.well-known/sign-in-exp | tr -d '\n' | grep -o '"identifier":"phone"' | head -1)"
echo
echo "Gate check from inside the IdP container (no Tencent traffic; empty body => skipped):"
echo "  expected: no-auth 401 {\"ok\": false, \"code\": \"Unauthorized\"} / with-auth 200 {\"ok\": true, \"skipped\": true}"
docker exec "$STAGING_LOGTO" node -e '
  const a = process.argv[1];
  const go = (h, label) => fetch("http://sage-sms-webhook:3210/", {method: "POST",
      headers: Object.assign({"content-type": "application/json"}, h), body: "{}"})
    .then(async r => console.log(label, r.status, (await r.text()).slice(0, 60)))
    .catch(e => console.log(label, "ERR", e.message));
  go({}, "no-auth").then(() => go({authorization: a}, "with-auth"));
' "$AUTH"
echo
echo "Next (needs the operator, sends a real SMS): staging sign-in with the agreed test number."
