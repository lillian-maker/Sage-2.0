#!/usr/bin/env bash
# Back up the production Logto database and, to a DIFFERENT directory, its SECRET_VAULT_KEK.
# Rationale: the KEK (plus the DB password) decrypts every connector credential stored inside
# the dump, so a backup that keeps both in one place protects nothing. /root/backup previously
# held prod-logto.env and the .sql.gz side by side. Off-host copy stays disabled until a COS
# destination is configured; until then a host loss still loses the IdP.
set -euo pipefail

DB_CONTAINER="${DB_CONTAINER:-sage-logto-production-logto-db-1}"
DEST="${DEST:-/root/backup/logto-prod}"
SECRET_SOURCES="${SECRET_SOURCES:-/etc/sage/logto-prod/prod-logto.env /etc/sage/logto-prod/secrets/logto_db_pass}"
KEK_DEST="${KEK_DEST:-/root/backup-kek/logto-prod}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
KEK_RETENTION_DAYS="${KEK_RETENTION_DAYS:-60}"
OFFHOST="${OFFHOST:-}"
# Guard tables must exist AND be populated in a healthy Logto; pg_dump omits TABLE DATA
# rows for empty tables, so never list an empty-by-design table such as "secrets" here.
GUARD_TABLES="${GUARD_TABLES:-applications connectors oidc_model_instances users}"

if [ "$KEK_DEST" = "$DEST" ]; then
  echo "REFUSING: KEK_DEST must not be the same directory as DEST" >&2
  exit 1
fi

umask 077
mkdir -p "$DEST" "$KEK_DEST"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DUMP="$DEST/logto-$STAMP.dump"
LIST="$DEST/logto-$STAMP.contents.txt"

if ! docker inspect --format '{{.State.Running}}' "$DB_CONTAINER" 2>/dev/null | grep -qx true; then
  echo "REFUSING: $DB_CONTAINER is not running" >&2
  exit 1
fi

# Inside the container libpq authenticates over the unix socket, so no password is needed.
# Owner and privileges MUST be kept: Logto 1.46 runs each tenant as its own PostgreSQL role,
# and a dump without GRANTs restores into a database the application cannot use.
docker exec "$DB_CONTAINER" sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  --format=custom' > "$DUMP"

# Readback, not hope: the archive must parse and must contain the identity tables.
test -s "$DUMP"
docker exec -i "$DB_CONTAINER" pg_restore --list < "$DUMP" > "$LIST"
for table in $GUARD_TABLES; do
  grep -q "TABLE DATA public $table " "$LIST" || {
    echo "FAILED: dump carries no data for $table" >&2; exit 1; }
done
ROWS="$(grep -c 'TABLE DATA public' "$LIST")"
BYTES="$(wc -c < "$DUMP" | tr -d ' ')"
( cd "$DEST" && sha256sum "$(basename "$DUMP")" >> SHA256SUMS )
echo "dump ok bytes=$BYTES data_tables=$ROWS file=$DUMP"

# Role definitions live outside pg_dump. They carry SCRAM password hashes, so they belong on
# the key-material side of the split, never next to the data dump.
GLOBALS="$KEK_DEST/logto-$STAMP.globals.sql.gz"
docker exec "$DB_CONTAINER" sh -c 'pg_dumpall -U "$POSTGRES_USER" --globals-only' | gzip -9 > "$GLOBALS"
chmod 600 "$GLOBALS"
gunzip -t "$GLOBALS" || { echo "FAILED: globals archive is unreadable" >&2; exit 1; }
# Extracted on the host: a stray `docker exec -i` without a redirect would swallow this
# script's own stdin (the SSH channel) and silently truncate the gzip stream.
ROLES="$(gunzip -c "$GLOBALS" | grep -oE '^CREATE ROLE [^ ]+' | awk '{print $3}' | tr '\n' ' ')"
[ -n "$ROLES" ] || { echo "FAILED: globals dump defines no roles" >&2; exit 1; }
( cd "$KEK_DEST" && sha256sum "$(basename "$GLOBALS")" >> SHA256SUMS )
echo "globals ok roles=[$ROLES] file=$GLOBALS"

# Key material goes somewhere else, and only the names are printed.
for src in $SECRET_SOURCES; do
  if [ -f "$src" ]; then
    base="$(basename "$src")"
    cp -p "$src" "$KEK_DEST/$base.$STAMP"
    chmod 600 "$KEK_DEST/$base.$STAMP"
    echo "secret copied $src -> $KEK_DEST/$base.$STAMP"
  else
    echo "WARNING: $src missing; restore would be impossible without it" >&2
  fi
done

if [ -n "$OFFHOST" ]; then
  # Refused on purpose: $DEST holds the credential store, so a recursive upload from here
  # would ship SES and SMS secrets in the clear. Off-host copies go through
  # logto-prod-offhost.sh, which encrypts and proves the bundle decrypts before it leaves.
  echo "FAILED: OFFHOST is set here, but this job never uploads plaintext. Use /root/logto-prod-offhost.sh" >&2
  exit 1
else
  echo "offhost SKIPPED - run /root/logto-prod-offhost.sh for the encrypted copy"
fi

find "$DEST" -name 'logto-*.dump' -mtime "+$RETENTION_DAYS" -delete
find "$DEST" -name 'logto-*.contents.txt' -mtime "+$RETENTION_DAYS" -delete
find "$DEST" -name 'logto-*.offhost.tar.gz.gpg' -mtime "+$RETENTION_DAYS" -delete
find "$KEK_DEST" -name 'logto-*.globals.sql.gz' -mtime "+$RETENTION_DAYS" -delete
find "$KEK_DEST" -name '*.[0-9]*T[0-9]*Z' -mtime "+$KEK_RETENTION_DAYS" -delete
echo "done at $(date -u +%FT%TZ)"
