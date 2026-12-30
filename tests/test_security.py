import os
import tempfile
import unittest

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="local_it_test_"))

from app.auth import (
    LoginRateLimiter,
    create_session_token,
    decode_session_token,
    hash_password,
    verify_password,
)
from app.db import quote_ident


class TestSecurityHardening(unittest.TestCase):
    def test_quote_ident_accepts_valid_identifiers(self):
        self.assertEqual(quote_ident("assets"), "`assets`")
        self.assertEqual(quote_ident("dyn_ledger_lab_01"), "`dyn_ledger_lab_01`")
        self.assertEqual(quote_ident("custom_fields_json"), "`custom_fields_json`")

    def test_quote_ident_rejects_invalid_identifiers(self):
        bad_inputs = [
            "",
            "123abc",
            "assets; DROP TABLE admin_users;--",
            "assets` OR 1=1--",
            "Assets",
            "col name",
            "a" * 65,
            "bad-ident",
        ]
        for bad in bad_inputs:
            with self.assertRaises(ValueError, msg=f"Should reject {bad!r}"):
                quote_ident(bad)

    def test_password_hash_and_verify(self):
        hashed = hash_password("StrongPass!2026")
        self.assertTrue(verify_password("StrongPass!2026", hashed))
        self.assertFalse(verify_password("WrongPass", hashed))
        self.assertFalse(verify_password("anything", "malformed_hash"))

    def test_session_token_carries_token_version(self):
        user = {
            "id": 7,
            "username": "onsite_op",
            "display_name": "Onsite Engineer",
            "role": "operator",
            "token_version": 3,
        }
        tok = create_session_token(user)
        payload = decode_session_token(tok)
        self.assertIsNotNone(payload)
        self.assertEqual(payload["uid"], 7)
        self.assertEqual(payload["tv"], 3)
        self.assertEqual(payload["role"], "operator")

        raw, sig = tok.split(".", 1)
        tampered = f"{raw}.{'A' * len(sig)}"
        self.assertIsNone(decode_session_token(tampered))

    def test_login_rate_limiter_locks_after_five_failures(self):
        limiter = LoginRateLimiter(max_attempts=5, window_seconds=600, lock_seconds=600)
        for _ in range(4):
            self.assertIsNone(limiter.record_failure("10.0.0.5", "alice"))
            self.assertIsNone(limiter.check_locked("10.0.0.5", "alice"))
        locked = limiter.record_failure("10.0.0.5", "alice")
        self.assertIsNotNone(locked)
        self.assertGreater(limiter.check_locked("10.0.0.5", "alice") or 0, 0)
        self.assertIsNone(limiter.check_locked("10.0.0.5", "bob"))
        limiter.record_success("10.0.0.5", "alice")
        self.assertIsNone(limiter.check_locked("10.0.0.5", "alice"))


if __name__ == "__main__":
    unittest.main()
