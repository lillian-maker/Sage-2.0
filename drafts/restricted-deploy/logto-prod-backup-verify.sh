#!/usr/bin/env bash
# Daily guard for the Logto backup job. A backup that silently stops running is worse than
# none at all: the production tenant went from 2026-11-26 to today with no dump and nobody
# noticed, because nothing read the exit status. This script proves four independent things
# about the newest backup set and appends an operator-visible alert when any of them fails.
#
# Checks: freshness, archive still parses with identity data, checksum matches the ledger,
# key material stayed in the separate directory, and no file is group/world readable.
set -uo pipefail
umask 077

DEST="${DEST:-/root/backup/logto-prod}"
KEK_DEST="${KEK_DEST:-/root/backup-kek/logto-prod}"
DB_CONTAINER="${DB_CONTAINER:-sage-logto-production-logto-db-1}"
MAX_AGE_HOURS="${MAX_AGE_HOURS:-26}"
ALERTS="${ALERTS:-/var/log/sage-cron-alerts.log}"

FAILURES=""
LIST=""
trap 'if [ -n "$LIST" ]; then rm -f "$LIST"; fi' EXIT
fail() { FAILURES="${FAILURES}$1"$'\n'; echo "FAIL: $1" >&2; }
hours_old() { echo $(( ($(date +%s) - $(stat -c %Y "$1" 2>/dev/null || echo 0)) / 3600 )); }

if [ "$KEK_DEST" = "$DEST" ]; then
  fail "data and key-material directories are the same path: $DEST"
fi

# --- the data side ---
DUMP="$(ls -t "$DEST"/logto-*.dump 2>/dev/null | head -1)"
if [ -z "$DUMP" ]; then
  fail "no logto-*.dump exists in $DEST - the backup job has never produced one"
else
  AGE="$(hours_old "$DUMP")"
  [ "$AGE" -lt "$MAX_AGE_HOURS" ] || fail "newest dump is ${AGE}h old (limit ${MAX_AGE_HOURS}h): $DUMP"

  # Read the bytes, don't trust the ledger alone: a truncated or corrupted archive still has
  # a matching line in SHA256SUMS if it was never rewritten.
  # Written to a file, not piped into `grep -q`: grep exits at the first match, the writer
  # then takes SIGPIPE, and `set -o pipefail` turns that successful match into a failure.
  LIST="$(mktemp)"
  docker exec -i "$DB_CONTAINER" pg_restore --list < "$DUMP" > "$LIST" 2>/dev/null \
    || fail "pg_restore cannot read $DUMP"
  for table in applications connectors users; do
    grep -q "TABLE DATA public $table " "$LIST" || fail "$DUMP carries no rows for $table"
  done

  WANT="$(grep " $(basename "$DUMP")\$" "$DEST/SHA256SUMS" 2>/dev/null | awk '{print $1}')"
  if [ -z "$WANT" ]; then
    fail "$DUMP is not recorded in $DEST/SHA256SUMS"
  else
    GOT="$(sha256sum "$DUMP" | awk '{print $1}')"
    [ "$WANT" = "$GOT" ] || fail "checksum mismatch for $DUMP (bit-rot or tampering)"
  fi
fi

# --- the key-material side ---
GLOBALS="$(ls -t "$KEK_DEST"/logto-*.globals.sql.gz 2>/dev/null | head -1)"
if [ -z "$GLOBALS" ]; then
  fail "no globals archive in $KEK_DEST - a restored database would have no tenant roles"
else
  AGE="$(hours_old "$GLOBALS")"
  [ "$AGE" -lt "$MAX_AGE_HOURS" ] || fail "globals archive is ${AGE}h old: $GLOBALS"
  gunzip -t "$GLOBALS" 2>/dev/null || fail "globals archive is unreadable: $GLOBALS"
  ROLES="$(gunzip -c "$GLOBALS" 2>/dev/null | grep -c '^CREATE ROLE logto')"
  [ "$ROLES" -ge 3 ] || fail "globals archive defines only $ROLES logto roles (expected >= 3)"
fi

for name in prod-logto.env logto_db_pass; do
  COPY="$(ls -t "$KEK_DEST/$name."* 2>/dev/null | head -1)"
  [ -n "$COPY" ] || fail "no copy of $name in $KEK_DEST"
done

# Off-host shipping becomes a gate only once a destination exists. While the operator has not
# chosen one the shipper exits 2 on purpose, so alerting about it would bury the real signals.
if [ -s /root/logto-prod-offhost.conf ]; then
  BUNDLE="$(ls -t "$DEST"/logto-*.offhost.tar.gz.gpg 2>/dev/null | head -1)"
  if [ -z "$BUNDLE" ]; then
    fail "shipping is configured but no encrypted bundle exists in $DEST"
  else
    BAGE="$(hours_old "$BUNDLE")"
    [ "$BAGE" -lt "$MAX_AGE_HOURS" ] || fail "encrypted bundle is ${BAGE}h old: $BUNDLE"
    grep -q " $(basename "$BUNDLE")\$" "$DEST/SHA256SUMS-OFFHOST" 2>/dev/null \
      || fail "$BUNDLE is not recorded in $DEST/SHA256SUMS-OFFHOST"
  fi
fi

# The whole point of the split: nothing that decrypts or authenticates may sit with the dumps.
LEAK="$(find "$DEST" -maxdepth 1 \( -name '*prod-logto.env*' -o -name '*logto_db_pass*' -o -name '*.globals.sql.gz' \) 2>/dev/null | tr '\n' ' ')"
[ -z "$LEAK" ] || fail "key material found inside the data directory: $LEAK"

# --- permissions ---
LOOSE="$(find "$DEST" "$KEK_DEST" -type f -perm /077 2>/dev/null | tr '\n' ' ')"
[ -z "$LOOSE" ] || fail "group/world readable backup files: $LOOSE"

if [ -n "$FAILURES" ]; then
  umask 077
  mkdir -p "$(dirname "$ALERTS")"
  while IFS= read -r line; do
    [ -n "$line" ] || continue
    echo "$(date -Is) ALERT logto-backup-verify $line" >> "$ALERTS"
  done <<< "$FAILURES"
  echo "verify FAILED - $(printf '%s' "$FAILURES" | grep -c .) problem(s), logged to $ALERTS"
  exit 1
fi

ROWS="$(grep -c 'TABLE DATA public' "$LIST" || echo 0)"
echo "verify ok dump=$(basename "$DUMP") globals=$(basename "$GLOBALS") dump_age_h=$(hours_old "$DUMP") data_tables=$ROWS"
exit 0
