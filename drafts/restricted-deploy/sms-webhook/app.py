"""Logto custom-SMS webhook -> Tencent Cloud SMS.

Logto posts a verification request to this endpoint; we map Logto's request type to a
Tencent template and forward one SendSms call. Delivery outcomes are appended to
requests.jsonl as non-identifying receipts only: the phone number, the verification code
and the raw Logto body never reach the log (identity contract section 8, G3 gate 5).
"""
import hashlib
import hmac
import json
import os
import re
import time
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REGION = os.environ.get("SMSREGION", "ap-guangzhou")
HOST = "sms.tencentcloudapi.com"
VERSION = "2021-01-11"
SDK_APP_ID = os.environ["SMS_SDKAPPID"]
SIGN = os.environ["SMS_SIGN_CONTENT"]
SECRET_ID = os.environ["TENCENTCLOUD_SECRET_ID"]
SECRET_KEY = os.environ["TENCENTCLOUD_SECRET_KEY"]
LOG = os.environ.get("WEBHOOK_LOG", "/app/requests.jsonl")

# Unsalted hashes of phone numbers are reversible by enumeration, so a recipient
# pseudonym is only emitted when the operator supplies a private salt.
PHONE_HASH_SALT = os.environ.get("SMS_PHONE_HASH_SALT", "")
# Logto's http-sms connector already sends an Authorization header; set both sides
# together or leave this empty, otherwise every real send starts failing with 401.
SHARED_SECRET = os.environ.get("WEBHOOK_SHARED_SECRET", "")

TEMPLATES = {
    "Register": os.environ["SMSTEMPLATEREGISTER"],
    "SignIn": os.environ["SMSTEMPLATESIGNIN"],
    "ForgotPassword": os.environ["SMSTEMPLATEFORGOT"],
}
GENERIC = os.environ["SMSTEMPLATEGENERIC"]

ALLOWED_ENTRY_KEYS = ("at", "type", "recipient", "body_keys", "template", "result")
_DIGIT_RUN = re.compile(r"\d{4,}")


def _hmac(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode(), hashlib.sha256).digest()


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _digits(phone: str) -> str:
    digits = "".join(ch for ch in phone if ch.isdigit())
    # Logto sends "+8613800001111", the console form may send "13800001111".
    if len(digits) == 13 and digits.startswith("86"):
        digits = digits[2:]
    return digits


def recipient_ref(phone: str) -> str:
    """Correlatable recipient pseudonym, or a constant when no salt is configured."""
    if not PHONE_HASH_SALT:
        return "redacted"
    digest = hmac.new(PHONE_HASH_SALT.encode(), _digits(phone).encode(), hashlib.sha256).hexdigest()
    return "hmac:" + digest[:16]


def safe_text(value: object, limit: int = 160) -> str:
    """Free-form error text with any long digit run (codes, phone numbers) removed."""
    return _DIGIT_RUN.sub("<redacted>", str(value))[:limit]


def _keep(text: str, *secrets: str) -> str:
    """Keep an operator-facing id only when it does not carry the phone number or code."""
    haystack = _digits(text)
    for value in secrets:
        needle = _digits(value)
        if len(needle) >= 6 and needle in haystack:
            return "<redacted>"
    return text[:64]


def receipt(outcome: dict, phone: str = "", code: str = "") -> dict:
    """Keep the delivery verdict, drop the phone number Tencent echoes back."""
    status = (outcome.get("SendStatusSet") or [{}])[0]
    return {
        "code": str(status.get("Code") or "Unknown"),
        "message": safe_text(status.get("Message") or "", 64),
        "serial": _keep(str(status.get("SerialNo") or ""), phone, code),
        "fee": status.get("Fee"),
    }


def send_sms(phone: str, code: str, logto_type: str) -> dict:
    template = TEMPLATES.get(logto_type, GENERIC)
    digits = _digits(phone)
    payload = json.dumps({
        "PhoneNumberSet": ["+" + (digits if digits.startswith("86") else "86" + digits)],
        "SmsSdkAppId": SDK_APP_ID,
        "SignName": SIGN,
        "TemplateId": template,
        "TemplateParamSet": [code],
    })
    ts = int(time.time())
    date = datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d")
    headers = "content-type;host;x-tc-action"
    canonical_headers = (
        "content-type:application/json; charset=utf-8\n"
        f"host:{HOST}\n"
        "x-tc-action:sendsms\n"
    )
    canonical_request = f"POST\n/\n\n{canonical_headers}\n{headers}\n{_sha256(payload)}"
    scope = f"{date}/sms/tc3_request"
    string_to_sign = f"TC3-HMAC-SHA256\n{ts}\n{scope}\n{_sha256(canonical_request)}"
    key = _hmac(_hmac(_hmac(("TC3" + SECRET_KEY).encode(), date), "sms"), "tc3_request")
    signature = hmac.new(key, string_to_sign.encode(), hashlib.sha256).hexdigest()
    request = urllib.request.Request(
        f"https://{HOST}",
        data=payload.encode(),
        method="POST",
        headers={
            "content-type": "application/json; charset=utf-8",
            "host": HOST,
            "x-tc-action": "SendSms",
            "x-tc-region": REGION,
            "x-tc-timestamp": str(ts),
            "x-tc-version": VERSION,
            "authorization": (
                f"TC3-HMAC-SHA256 Credential={SECRET_ID}/{scope}, "
                f"SignedHeaders={headers}, Signature={signature}"
            ),
        },
    )
    with urllib.request.urlopen(request, timeout=8) as response:
        return json.loads(response.read().decode())["Response"]


def record(entry: dict) -> None:
    allowed = {key: entry[key] for key in ALLOWED_ENTRY_KEYS if key in entry}
    directory = os.path.dirname(LOG)
    if directory:
        os.makedirs(directory, exist_ok=True)
    descriptor = os.open(LOG, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(descriptor, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(allowed, ensure_ascii=False) + "\n")
    # os.open applies the umask; chmod guarantees an already-existing 0644 file is closed.
    os.chmod(LOG, 0o600)


_RECENT: dict[str, float] = {}
DEDUPE_SECONDS = 30


def _fresh(phone: str) -> bool:
    key = recipient_ref(phone) if PHONE_HASH_SALT else _digits(phone)
    now = time.time()
    last = _RECENT.get(key)
    if last is not None and now - last < DEDUPE_SECONDS:
        return False
    _RECENT[key] = now
    return True


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802 - stdlib naming
        length = int(self.headers.get("content-length") or 0)
        raw = self.rfile.read(length).decode("utf-8", "replace") if length else ""
        try:
            body = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            body = {}
        if not isinstance(body, dict):
            body = {}
        if not self._authorized():
            self._reply(401, {"ok": False, "code": "Unauthorized"})
            return
        phone = str(body.get("to") or body.get("phone") or "")
        code = str((body.get("payload") or {}).get("code") or body.get("code") or "")
        kind = str(body.get("type") or "")
        entry = {
            "at": datetime.now(timezone.utc).isoformat(),
            "type": kind,
            "recipient": recipient_ref(phone),
            "body_keys": sorted(str(key)[:32] for key in body)[:8],
        }
        if not phone or not code:
            # Not every Logto call carries a code; acknowledge so a probe can inspect it.
            entry["result"] = {"skipped": "missing phone or code"}
            record(entry)
            self._reply(200, {"ok": True, "skipped": True})
            return
        if not _fresh(phone):
            entry["result"] = {"skipped": "dedupe-30s"}
            record(entry)
            self._reply(429, {"ok": False, "code": "RateLimited", "message": "验证码 30 秒内只能发送一次，请稍后重试"})
            return
        try:
            outcome = send_sms(phone, code, kind)
        except Exception as error:  # noqa: BLE001 - surface every failure to Logto and the log
            entry["result"] = {"error": error.__class__.__name__, "detail": safe_text(error)}
            record(entry)
            self._reply(500, {"ok": False, "error": safe_text(error, 80)})
            return
        entry["template"] = TEMPLATES.get(kind, GENERIC)
        entry["result"] = receipt(outcome, phone, code)
        record(entry)
        status = entry["result"]["code"]
        if status == "Ok":
            self._reply(200, {"ok": True, "code": status})
        elif status.startswith("LimitExceeded"):
            self._reply(429, {"ok": False, "code": status, "message": "发送过于频繁，请稍后重试"})
        else:
            self._reply(500, {"ok": False, "code": status})

    def _authorized(self) -> bool:
        if not SHARED_SECRET:
            return True
        supplied = self.headers.get("authorization") or self.headers.get("Authorization") or ""
        return hmac.compare_digest(str(supplied), SHARED_SECRET)

    def _reply(self, status: int, payload: dict) -> None:
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):  # noqa: A002 - stdlib signature; requests.jsonl is the record
        return


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 3210), Handler).serve_forever()
