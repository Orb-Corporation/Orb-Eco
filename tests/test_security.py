import unittest
from datetime import datetime, timedelta, timezone
from eco.core.manifest import AppManifest
from eco.security import passwords, sessions, scopes


class PasswordTests(unittest.TestCase):
    def test_roundtrip_and_wrong_password(self):
        h = passwords.hash_password("correct horse battery")
        self.assertTrue(passwords.verify_password("correct horse battery", h))
        self.assertFalse(passwords.verify_password("wrong horse battery", h))

    def test_salts_differ(self):
        a = passwords.hash_password("same password 123")
        b = passwords.hash_password("same password 123")
        self.assertNotEqual(a, b)

    def test_short_password_rejected(self):
        with self.assertRaises(passwords.WeakPasswordError):
            passwords.hash_password("short")

    def test_malformed_hash_fails_closed(self):
        self.assertFalse(passwords.verify_password("x" * 12, "garbage"))
        self.assertFalse(passwords.verify_password("x" * 12, "md5$1$2$3$aa$bb"))

    def test_untrusted_scrypt_parameters_are_rejected_before_derivation(self):
        valid_salt = "00" * passwords.SALT_BYTES
        valid_hash = "00" * passwords.KEY_BYTES
        self.assertFalse(passwords.verify_password(
            "password", f"scrypt$999999999$8$1${valid_salt}${valid_hash}"))
        self.assertFalse(passwords.verify_password(
            "password", f"scrypt$32768$999$1${valid_salt}${valid_hash}"))
        self.assertFalse(passwords.verify_password(
            "password", f"scrypt$32768$8$1${valid_salt}$00"))
        self.assertTrue(passwords.needs_rehash(
            f"scrypt$999999999$8$1${valid_salt}${valid_hash}"))

    def test_password_verifier_rejects_oversized_input(self):
        self.assertFalse(passwords.verify_password("x" * 257, "garbage"))

    def test_rehash_detection(self):
        self.assertFalse(passwords.needs_rehash(passwords.hash_password("long enough pw")))
        self.assertTrue(passwords.needs_rehash("scrypt$1024$8$1$aa$bb"))


class SessionTests(unittest.TestCase):
    def test_token_digest_matches_and_raw_not_stored(self):
        raw, stored = sessions.new_token()
        self.assertEqual(sessions.digest(raw), stored)
        self.assertNotEqual(raw, stored)

    def test_expiry_rules(self):
        now = datetime(2026, 11, 30, tzinfo=timezone.utc)
        fresh = sessions.SessionTimes(now - timedelta(days=1), now - timedelta(hours=1))
        idle = sessions.SessionTimes(now - timedelta(days=10), now - timedelta(days=8))
        old = sessions.SessionTimes(now - timedelta(days=31), now - timedelta(hours=1))
        self.assertTrue(sessions.is_valid(fresh, now))
        self.assertFalse(sessions.is_valid(idle, now))
        self.assertFalse(sessions.is_valid(old, now))
        self.assertFalse(sessions.is_valid(
            sessions.SessionTimes(now, now, revoked=True), now))


class ScopeTests(unittest.TestCase):
    def setUp(self):
        self.app = AppManifest.from_dict(dict(
            id="notes", name="Notes", version="1.0", source="orb_official",
            availability="integrated", summary="Notes.", publisher="Orb",
            permissions=["files.read", "profile.read"]))

    def test_only_declared_scopes_grantable(self):
        self.assertEqual(scopes.grantable(self.app, {"files.read", "files.write"}), {"files.read"})
        self.assertEqual(scopes.unknown_scopes(self.app, {"files.write"}), {"files.write"})

    def test_deny_by_default(self):
        self.assertFalse(scopes.is_allowed(set(), "files.read"))
        self.assertTrue(scopes.is_allowed({"files.read"}, "files.read"))


if __name__ == "__main__":
    unittest.main()
