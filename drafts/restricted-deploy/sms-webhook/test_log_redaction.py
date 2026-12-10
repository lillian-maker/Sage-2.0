"""Stdlib-only assertions for the SMS webhook log redaction.

Run: python3 drafts/restricted-deploy/sms-webhook/test_log_redaction.py
Exits non-zero if a verification code, a phone number, or the raw Logto body
reaches requests.jsonl.
"""
import importlib.util
import io
import json
import os
import stat
import sys
import tempfile
import unittest

MODULE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py")

PHONE = "13800001111"
CODE = "993177"


def load_app(phone_hash_salt="", shared_secret=""):
    env = {
        "SMS_SDKAPPID": "sdk-app-id",
        "SMS_SIGN_CONTENT": "sign",
        "TENCENTCLOUD_SECRET_ID": "AKIDdummy",
        "TENCENTCLOUD_SECRET_KEY": "dummy-key",
        "SMSTEMPLATEREGISTER": "2795596",
        "SMSTEMPLATESIGNIN": "2795597",
        "SMSTEMPLATEFORGOT": "2795598",
        "SMSTEMPLATEGENERIC": "2795599",
        "WEBHOOK_LOG": os.path.join(tempfile.mkdtemp(prefix="smslog-"), "requests.jsonl"),
        "SMS_PHONE_HASH_SALT": phone_hash_salt,
        "WEBHOOK_SHARED_SECRET": shared_secret,
    }
    saved = {key: os.environ.get(key) for key in env}
    os.environ.update(env)
    try:
        spec = importlib.util.spec_from_file_location("sms_webhook_app_under_test", MODULE_PATH)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        for key, value in saved.items():
            if value is None:
                del os.environ[key]
            else:
                os.environ[key] = value
    module.LOG = env["WEBHOOK_LOG"]
    return module


class Headers(dict):
    def get(self, key, default=None):  # noqa: D102 - mirrors email.message.Message
        return dict.get(self, str(key).lower(), default)


def post(module, body, extra_headers=None):
    raw = body if isinstance(body, str) else json.dumps(body)
    payload = raw.encode()
    handler = module.Handler.__new__(module.Handler)
    handler.headers = Headers({"content-length": str(len(payload)), **(extra_headers or {})})
    handler.rfile = io.BytesIO(payload)
    handler.command = "POST"
    replies = []
    handler._reply = lambda status, data: replies.append((status, data))
    handler.do_POST()
    return replies


def logged_lines(module):
    if not os.path.exists(module.LOG):
        return []
    with open(module.LOG, encoding="utf-8") as handle:
        return [line for line in handle.read().splitlines() if line]


TENCENT_OK = {"Response": {"SendStatusSet": [{
    "Code": "Ok", "Message": "send success", "PhoneNumber": "+86" + PHONE,
    "SerialNo": "993177-" + PHONE, "Fee": 1}]}}


class RedactionTests(unittest.TestCase):
    def setUp(self):
        self.module = load_app("salt-for-correlation")
        self.original_send = self.module.send_sms

    def tearDown(self):
        self.module.send_sms = self.original_send

    def test_successful_send_writes_no_phone_code_or_body(self):
        self.module.send_sms = lambda phone, code, kind: TENCENT_OK["Response"]
        replies = post(self.module, {"to": "+" + PHONE, "type": "SignIn", "payload": {"code": CODE}})
        self.assertEqual(replies, [(200, {"ok": True, "code": "Ok"})])
        lines = logged_lines(self.module)
        self.assertEqual(len(lines), 1)
        blob = "".join(lines)
        for secret in (CODE, PHONE, "1380000", "993177"):
            self.assertNotIn(secret, blob, "leaked %r into the request log" % secret)
        entry = json.loads(lines[0])
        self.assertEqual(sorted(entry), ["at", "body_keys", "recipient", "result", "template", "type"])
        self.assertEqual(entry["type"], "SignIn")
        self.assertEqual(entry["template"], "2795597")
        self.assertEqual(entry["result"], {"code": "Ok", "message": "send success",
            "serial": "<redacted>", "fee": 1})
        self.assertTrue(entry["recipient"].startswith("hmac:"))
        self.assertNotIn(entry["recipient"], blob.replace(entry["recipient"], ""))

    def test_log_file_is_owner_only(self):
        self.module.send_sms = lambda phone, code, kind: TENCENT_OK["Response"]
        post(self.module, {"to": PHONE, "type": "SignIn", "payload": {"code": CODE}})
        mode = stat.S_IMODE(os.stat(self.module.LOG).st_mode)
        self.assertEqual(mode, 0o600)

    def test_pre_existing_world_readable_log_is_tightened(self):
        self.module.send_sms = lambda phone, code, kind: TENCENT_OK["Response"]
        with open(self.module.LOG, "w", encoding="utf-8") as handle:
            handle.write('{"at":"old","body":"LEAK ' + CODE + '"}\n')
        os.chmod(self.module.LOG, 0o644)
        post(self.module, {"to": PHONE, "type": "SignIn", "payload": {"code": CODE}})
        self.assertEqual(stat.S_IMODE(os.stat(self.module.LOG).st_mode), 0o600)

    def test_dedupe_and_missing_code_paths_stay_clean(self):
        self.module.send_sms = lambda phone, code, kind: TENCENT_OK["Response"]
        first = post(self.module, {"to": PHONE, "type": "SignIn", "payload": {"code": CODE}})
        second = post(self.module, {"to": PHONE, "type": "SignIn", "payload": {"code": CODE}})
        skipped = post(self.module, {"to": PHONE, "type": "SignIn"})
        self.assertEqual(first[0][0], 200)
        self.assertEqual(second[0][0], 429)
        self.assertEqual(skipped[0], (200, {"ok": True, "skipped": True}))
        blob = "".join(logged_lines(self.module))
        for secret in (CODE, PHONE, "1380000"):
            self.assertNotIn(secret, blob)
        results = [json.loads(line)["result"] for line in logged_lines(self.module)]
        self.assertEqual(results[1], {"skipped": "dedupe-30s"})
        self.assertEqual(results[2], {"skipped": "missing phone or code"})

    def test_provider_error_text_is_digit_masked(self):
        def boom(phone, code, kind):
            raise RuntimeError("SendSms failed for +86" + PHONE + " with code " + CODE)
        self.module.send_sms = boom
        replies = post(self.module, {"to": PHONE, "type": "Register", "payload": {"code": CODE}})
        self.assertEqual(replies[0][0], 500)
        blob = "".join(logged_lines(self.module))
        self.assertNotIn(PHONE, blob)
        self.assertNotIn(CODE, blob)
        entry = json.loads(logged_lines(self.module)[-1])
        self.assertEqual(entry["result"]["error"], "RuntimeError")
        self.assertEqual(entry["result"]["detail"], "SendSms failed for +<redacted> with code <redacted>")

    def test_malformed_json_body_never_echoes_raw(self):
        self.module.send_sms = lambda phone, code, kind: TENCENT_OK["Response"]
        replies = post(self.module, '{"to": "' + PHONE + '", broken')
        self.assertEqual(replies, [(200, {"ok": True, "skipped": True})])
        blob = "".join(logged_lines(self.module))
        self.assertNotIn(PHONE, blob)

    def test_phone_free_serial_survives_for_support_tickets(self):
        self.module.send_sms = lambda phone, code, kind: {"SendStatusSet": [{
            "Code": "Ok", "Message": "send success", "PhoneNumber": "+86" + PHONE,
            "SerialNo": "a1b2c3d4-e5f6-7890-abcd-ef1234567890", "Fee": 1}]}
        post(self.module, {"to": PHONE, "type": "SignIn", "payload": {"code": CODE}})
        entry = json.loads(logged_lines(self.module)[-1])
        self.assertEqual(entry["result"]["serial"], "a1b2c3d4-e5f6-7890-abcd-ef1234567890")
        self.assertNotIn(PHONE, "".join(logged_lines(self.module)))

    def test_tencent_rejection_status_is_forwarded(self):
        self.module.send_sms = lambda phone, code, kind: {
            "SendStatusSet": [{"Code": "LimitExceeded.PhoneNumberDailyLimit",
                "Message": "daily limit", "PhoneNumber": "+86" + PHONE, "SerialNo": "x", "Fee": 0}]}
        replies = post(self.module, {"to": PHONE, "type": "SignIn", "payload": {"code": CODE}})
        self.assertEqual(replies[0][0], 429)
        self.assertEqual(replies[0][1]["code"], "LimitExceeded.PhoneNumberDailyLimit")
        self.assertNotIn(PHONE, "".join(logged_lines(self.module)))

    def test_shared_secret_disables_open_relay_when_configured(self):
        module = load_app("salt", shared_secret="connector-secret")
        module.send_sms = lambda phone, code, kind: TENCENT_OK["Response"]
        rejected = post(module, {"to": PHONE, "type": "SignIn", "payload": {"code": CODE}})
        wrong = post(module, {"to": PHONE, "type": "SignIn", "payload": {"code": CODE}},
            {"authorization": "guessed"})
        accepted = post(module, {"to": PHONE, "type": "Register", "payload": {"code": CODE}},
            {"authorization": "connector-secret"})
        self.assertEqual(rejected, [(401, {"ok": False, "code": "Unauthorized"})])
        self.assertEqual(wrong, [(401, {"ok": False, "code": "Unauthorized"})])
        self.assertEqual(accepted[0][0], 200)
        self.assertEqual(len(logged_lines(module)), 1)

    def test_recipient_pseudonym_is_stable_and_not_a_plain_hash(self):
        module = load_app("salt-a")
        other = load_app("salt-b")
        first = module.recipient_ref(PHONE)
        self.assertEqual(first, module.recipient_ref("+86 " + PHONE))
        self.assertNotEqual(first, other.recipient_ref(PHONE))
        self.assertNotIn(PHONE, first)
        unsalted = load_app("")
        self.assertEqual(unsalted.recipient_ref(PHONE), "redacted")

    def test_send_payload_still_uses_e164_china_number(self):
        captured = {}

        def fake(phone, code, kind):
            captured["phone"] = phone
            captured["code"] = code
            captured["kind"] = kind
            return TENCENT_OK["Response"]

        self.module.send_sms = fake
        post(self.module, {"to": "+86 " + PHONE, "type": "Register", "payload": {"code": CODE}})
        self.assertEqual(captured, {"phone": "+86 " + PHONE, "code": CODE, "kind": "Register"})

    def test_send_sms_builds_e164_and_tc3_signature(self):
        from unittest import mock

        captured = {}

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return json.dumps({"Response": {"SendStatusSet": [{"Code": "Ok"}]}}).encode()

        def fake_open(request, timeout):
            captured["body"] = json.loads(request.data.decode())
            captured["auth"] = request.get_header("Authorization")
            return Resp()

        with mock.patch.object(self.module.urllib.request, "urlopen", fake_open):
            for phone in (PHONE, "+86" + PHONE, "+86 " + PHONE, "138-0000-1111"):
                self.module.send_sms(phone, CODE, "SignIn")
                self.assertEqual(captured["body"]["PhoneNumberSet"], ["+86" + PHONE])
        self.assertEqual(captured["body"]["TemplateParamSet"], [CODE])
        self.assertEqual(captured["body"]["TemplateId"], "2795597")
        self.assertIn("TC3-HMAC-SHA256 Credential=AKIDdummy/", captured["auth"])
        self.assertIn("SignedHeaders=content-type;host;x-tc-action", captured["auth"])


if __name__ == "__main__":
    result = unittest.main(exit=False, verbosity=2).result
    sys.exit(0 if result.wasSuccessful() else 1)
