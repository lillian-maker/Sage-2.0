#!/usr/bin/env bash
# Encrypted off-host copy of the Logto production backup set.
#
# Why encrypt before it leaves: measured on 2026-12-08, the production tenant holds ZERO
# envelope-encrypted values (no `encryptedDek` anywhere), while connectors.config carries the
# SES `auth` and the SMS webhook `authorization` as plain JSON. The database dump IS the
# credential store, and SECRET_VAULT_KEK protects nothing today. An unencrypted bucket copy
# would hand anyone who can read that bucket the identity provider.
#
# The passphrase lives only on this host, inside the key-material directory, and the operator
# escrows it separately. Losing it makes the remote copy unreadable; that is the intended
# trade, not a bug. Nothing in this script prints the passphrase or the bundle contents.
#
# Transport is pluggable because installing network tooling on a production host is an
# operator decision: COSCMD=1 uses the vendor CLI, RCLONE=1 uses rclone, OFFHOST_URL issues a
# plain PUT. With no transport configured the bundle is still produced and the script exits 2.
set -euo pipefail
umask 077

DEST="${DEST:-/root/backup/logto-prod}"
KEK_DEST="${KEK_DEST:-/root/backup-kek/logto-prod}"
PASSFILE="${PASSFILE:-$KEK_DEST/offhost.pass}"
DB_CONTAINER="${DB_CONTAINER:-sage-logto-production-logto-db-1}"

# /root/logto-prod-offhost.conf is the operator's switch: it holds COSCMD=1 / RCLONE=1 /
# OFFHOST_URL plus the bucket and prefix. Vendor secrets do NOT live here - coscmd and rclone
# read their own 0600 config files. Absent this file the script builds and proves the bundle
# and exits 2, so the cron entry can stay installed without alerting about an undecided
# destination.
CONF="${CONF:-/root/logto-prod-offhost.conf}"
if [ -s "$CONF" ]; then
  # shellcheck disable=SC1090
  set -a; . "$CONF"; set +a
fi
PREFIX="${COS_PREFIX:-sage/logto-prod}"

log() { echo "$(date -Is) logto-offhost $*"; logger -t logto-offhost "$*" 2>/dev/null || true; }
need() { command -v "$1" >/dev/null 2>&1 || { echo "FAILED: $1 is not installed" >&2; exit 1; }; }

if [ "$KEK_DEST" = "$DEST" ]; then
  echo "FAILED: key-material directory must not be the data directory" >&2
  exit 1
fi

DUMP="$(ls -t "$DEST"/logto-*.dump 2>/dev/null | head -1)"
GLOBALS="$(ls -t "$KEK_DEST"/logto-*.globals.sql.gz 2>/dev/null | head -1)"
ENVCOPY="$(ls -t "$KEK_DEST"/prod-logto.env.* 2>/dev/null | head -1)"
DBPASS="$(ls -t "$KEK_DEST"/logto_db_pass.* 2>/dev/null | head -1)"
[ -n "$DUMP" ] && [ -n "$GLOBALS" ] || { echo "FAILED: nothing to ship (dump=$DUMP globals=$GLOBALS)" >&2; exit 1; }
[ -n "$ENVCOPY" ] && [ -n "$DBPASS" ] || log "WARNING: env or db-password copy missing in $KEK_DEST; restore would be impossible without them"

STAMP="$(basename "$DUMP" .dump)"; STAMP="${STAMP#logto-}"
STAGE="$(mktemp -d /tmp/logto-offhost-XXXXXX)"
trap 'rm -rf "$STAGE"' EXIT
INNER="$STAGE/logto-$STAMP"
mkdir -p "$INNER"
cp -p "$DUMP" "$GLOBALS" "$INNER/"
if [ -n "$ENVCOPY" ]; then cp -p "$ENVCOPY" "$INNER/"; fi
if [ -n "$DBPASS" ]; then cp -p "$DBPASS" "$INNER/"; fi
tar --owner=0 --group=0 --numeric-owner -cf "$STAGE/bundle.tar" -C "$STAGE" "logto-$STAMP"

BUNDLE="$DEST/logto-$STAMP.offhost.tar.gz.gpg"
test -s "$STAGE/bundle.tar"
gpg --batch --yes --symmetric --cipher-algo AES256 --passphrase-file "$PASSFILE" \
  -o "$BUNDLE" "$STAGE/bundle.tar"
test -s "$BUNDLE"
rm -f "$STAGE/bundle.tar"

# Readback, not hope: decrypt on this host and prove the dump inside still parses and still
# carries the connector rows. A bundle that only decrypts after a bucket round-trip is tested
# too late.
gpg --batch --quiet --decrypt --passphrase-file "$PASSFILE" -o "$STAGE/rt.tar" "$BUNDLE"
tar -xf "$STAGE/rt.tar" -C "$STAGE"
[ -s "$INNER/logto-$STAMP.dump" ] || { echo "FAILED: bundle does not contain the dump" >&2; exit 1; }
need docker
if ! docker exec -i "$DB_CONTAINER" pg_restore --list < "$INNER/logto-$STAMP.dump" > "$STAGE/contents" 2>/dev/null; then
  echo "FAILED: decrypted dump cannot be listed" >&2
  exit 1
fi
grep -q "TABLE DATA public connectors " "$STAGE/contents" || { echo "FAILED: decrypted dump lost connector rows" >&2; exit 1; }
log "roundtrip ok bundle_bytes=$(wc -c < "$BUNDLE" | tr -d ' ') dump_bytes=$(wc -c < "$INNER/logto-$STAMP.dump" | tr -d ' ')"
( cd "$DEST" && sha256sum "logto-$STAMP.offhost.tar.gz.gpg" >> SHA256SUMS-OFFHOST )

shipped=0
if [ "${COSCMD:-0}" = "1" ]; then
  need coscmd
  : "${COS_BUCKET:?COS_BUCKET required (name-appid)}" "${COS_REGION:?COS_REGION required}"
  coscmd upload "$BUNDLE" "$PREFIX/logto-$STAMP.offhost.tar.gz.gpg"
  coscmd info "$PREFIX/logto-$STAMP.offhost.tar.gz.gpg" >/dev/null
  shipped=1
  log "uploaded via coscmd -> $COS_BUCKET/$PREFIX/logto-$STAMP.offhost.tar.gz.gpg"
elif [ "${RCLONE:-0}" = "1" ]; then
  need rclone
  : "${RCLONE_REMOTE:?RCLONE_REMOTE required, e.g. cosbackup:sage-backups}"
  rclone copyto "$BUNDLE" "$RCLONE_REMOTE/$PREFIX/logto-$STAMP.offhost.tar.gz.gpg"
  log "uploaded via rclone -> $RCLONE_REMOTE/$PREFIX; remote says: $(rclone size "$RCLONE_REMOTE/$PREFIX" | tr '\n' ' ')"
  shipped=1
elif [ -n "${OFFHOST_URL:-}" ]; then
  need curl
  : "${OFFHOST_TOKEN_FILE:?OFFHOST_TOKEN_FILE required (single line, mode 0600)}"
  [ -s "$OFFHOST_TOKEN_FILE" ] || { echo "FAILED: $OFFHOST_TOKEN_FILE is empty" >&2; exit 1; }
  chmod 600 "$OFFHOST_TOKEN_FILE"
  url="${OFFHOST_URL%/}/logto-$STAMP.offhost.tar.gz.gpg"
  # Token goes to curl through a header read from the file, never argv, so it stays out of
  # the process list and out of this log.
  code="$(curl -s -o "$STAGE/put.out" -w '%{http_code}' -X PUT -T "$BUNDLE" \
    -H "Authorization: Bearer $(head -1 "$OFFHOST_TOKEN_FILE")" "$url")"
  case "$code" in
    2*) shipped=1; log "uploaded via PUT -> $url (http $code)";;
    *)  echo "FAILED: PUT returned http $code: $(head -c 160 "$STAGE/put.out" | tr -d '\n')" >&2; exit 1;;
  esac
fi

if [ "$shipped" = "0" ]; then
  log "ENCRYPTED BUT NOT SHIPPED - set COSCMD=1, RCLONE=1 or OFFHOST_URL to send it"
  log "bundle ready at $BUNDLE"
  exit 2
fi
log "done. passphrase escrow: run 'cat $PASSFILE' yourself and store it outside this host"
