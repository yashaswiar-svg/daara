"""Loopback defaults and optional multi-user public deployment tests."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from studio import accounts, store
from studio.app import app


class Deployment(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.enterContext(patch.object(store, "DATA", Path(self.tmp.name) / "data"))
        for key in (
            "DHAAGA_PUBLIC", "DHAAGA_ALLOWED_HOSTS", "DHAAGA_ORIGINS",
            "DHAAGA_AUTH_DB", "DHAAGA_MAX_PHOTOS", "DHAAGA_MAX_BYTES",
            "DHAAGA_RATE_PER_MIN", "DHAAGA_SECURE_COOKIES", "DHAAGA_HSTS",
            "DHAAGA_OWNER",
        ):
            self.enterContext(patch.dict(os.environ, {key: ""}, clear=False))
        accounts.RATES.clear()

    def client(self):
        c = TestClient(app)
        self.addCleanup(c.close)
        return c

    def test_loopback_mode_requires_no_account_and_rejects_foreign_host(self):
        c = self.client()
        self.assertFalse(c.get("/api/auth/me").json()["auth_required"])
        self.assertEqual(c.get("/api/photos").status_code, 200)
        r = c.get("/api/photos", headers={"Host": "evil.example"})
        self.assertEqual(r.status_code, 403)

    def test_password_hashing_and_session_validation(self):
        h = accounts.hash_password("correct horse battery", b"0123456789abcdef")
        self.assertTrue(accounts.verify_password("correct horse battery", h))
        self.assertFalse(accounts.verify_password("wrong password", h))
        self.assertFalse(accounts.verify_password("x", "not-a-hash"))
        owner, token = accounts.register("weaver", "a-long-password")
        self.assertEqual(accounts.owner_from_token(token), owner)
        accounts.logout(token)
        self.assertIsNone(accounts.owner_from_token(token))
        with self.assertRaises(ValueError):
            accounts.login("weaver", "wrong-password")
        with self.assertRaises(ValueError):
            accounts.register("bad name", "a-long-password")

    def test_public_mode_isolates_accounts_and_storage(self):
        self.enterContext(patch.dict(os.environ, {
            "DHAAGA_PUBLIC": "1",
            "DHAAGA_ALLOWED_HOSTS": "testserver,studio.example",
            "DHAAGA_RATE_PER_MIN": "100",
        }))
        c = self.client()
        self.assertTrue(c.get("/api/status").json()["auth_required"])
        self.assertEqual(c.get("/api/photos").status_code, 401)
        a = c.post("/api/auth/register", json={"username": "user_one", "password": "password-one"})
        self.assertEqual(a.status_code, 200)
        owner_a = a.json()["user"]
        doc = c.post("/api/sample/flat").json()
        self.assertEqual(len(c.get("/api/photos").json()), 1)
        self.assertEqual(c.get("/api/photos/" + doc["id"]).status_code, 200)
        c.post("/api/auth/logout")
        self.assertEqual(c.get("/api/photos").status_code, 401)
        self.assertEqual(c.post("/api/auth/login", json={"username": "user_one", "password": "bad-password"}).status_code, 400)

        b = c.post("/api/auth/register", json={"username": "user_two", "password": "password-two"})
        self.assertEqual(b.status_code, 200)
        self.assertNotEqual(b.json()["user"], owner_a)
        self.assertEqual(c.get("/api/photos").json(), [])
        self.assertEqual(c.get("/api/photos/" + doc["id"]).status_code, 404)
        self.assertEqual(c.get("/api/photos/" + doc["id"] + "/mask").status_code, 404)
        self.assertEqual(c.delete("/api/photos/" + doc["id"]).status_code, 404)
        headers = {"Host": "studio.example"}
        self.assertEqual(c.get("/api/photos", headers=headers).status_code, 200)
        self.assertEqual(c.get("/api/photos", headers={"Host": "evil.example"}).status_code, 403)

    def test_public_mode_enforces_quotas_and_rate_limits(self):
        self.enterContext(patch.dict(os.environ, {
            "DHAAGA_PUBLIC": "1",
            "DHAAGA_RATE_PER_MIN": "3",
            "DHAAGA_MAX_PHOTOS": "1",
        }))
        c = self.client()
        c.post("/api/auth/register", json={"username": "limited", "password": "password-one"})
        self.assertEqual(c.post("/api/sample/flat").status_code, 200)
        self.assertEqual(c.post("/api/sample/flat").status_code, 429)
        self.enterContext(patch.dict(os.environ, {"DHAAGA_RATE_PER_MIN": "100"}))
        accounts.RATES.clear()
        r = c.post("/api/sample/worn")
        self.assertEqual(r.status_code, 429)
        self.assertIn("Photo limit", r.json()["detail"])

    def test_rate_limit_returns_429(self):
        self.enterContext(patch.dict(os.environ, {
            "DHAAGA_PUBLIC": "1",
            "DHAAGA_MAX_PHOTOS": "10",
            "DHAAGA_RATE_PER_MIN": "2",
        }))
        c = self.client()
        c.post("/api/auth/register", json={"username": "paced", "password": "password-one"})
        self.assertEqual(c.get("/api/photos").status_code, 200)
        self.assertEqual(c.get("/api/photos").status_code, 200)
        r = c.get("/api/photos")
        self.assertEqual(r.status_code, 429)
        self.assertIn("Too many requests", r.json()["detail"])


if __name__ == "__main__":
    unittest.main()
