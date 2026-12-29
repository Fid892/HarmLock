"""Isolated unit and API integration tests for HarmLock auth & ML endpoints.

Uses a temporary SQLite database and mocks ML inference so no real PostgreSQL
database, secrets, or model weights are touched.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Point backend database config at an isolated temp SQLite file before importing main.
_TEMP_DIR = tempfile.TemporaryDirectory()
_TEST_DB_PATH = Path(_TEMP_DIR.name) / "test_harmlock.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_PATH.as_posix()}"

import database  # noqa: E402
import main as backend_main  # noqa: E402
from ml_service.inference import ModelLoadError  # noqa: E402


class AuthAndMLIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = create_engine(
            f"sqlite:///{_TEST_DB_PATH.as_posix()}",
            connect_args={"check_same_thread": False},
        )

        @event.listens_for(cls.engine, "connect")
        def _fk_on(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        cls.TestingSessionLocal = sessionmaker(
            autocommit=False, autoflush=False, bind=cls.engine
        )
        database.Base.metadata.drop_all(bind=cls.engine)
        database.Base.metadata.create_all(bind=cls.engine)

        def override_get_db():
            db = cls.TestingSessionLocal()
            try:
                yield db
            finally:
                db.close()

        backend_main.app.dependency_overrides[database.get_db] = override_get_db

    @classmethod
    def tearDownClass(cls) -> None:
        backend_main.app.dependency_overrides.clear()
        cls.engine.dispose()
        _TEMP_DIR.cleanup()

    def setUp(self) -> None:
        # Clean rows between tests while keeping tables intact.
        database.Base.metadata.drop_all(bind=self.engine)
        database.Base.metadata.create_all(bind=self.engine)
        self.client = TestClient(backend_main.app)

    def test_health_endpoints(self) -> None:
        res = self.client.get("/health")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["auth"], "enabled")
        self.assertIn(body["database"], ("sqlite", "postgresql"))

        db_res = self.client.get("/health/db")
        self.assertEqual(db_res.status_code, 200)
        self.assertEqual(db_res.json()["database"], "connected")

    def test_cors_preflight_allows_local_dev_origins(self) -> None:
        allowed_origins = (
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:5174",
            "http://127.0.0.1:5174",
        )
        for origin in allowed_origins:
            with self.subTest(origin=origin):
                res = self.client.options(
                    "/api/auth/register",
                    headers={
                        "Origin": origin,
                        "Access-Control-Request-Method": "POST",
                        "Access-Control-Request-Headers": "content-type",
                    },
                )
                self.assertEqual(res.status_code, 200, res.text)
                self.assertEqual(res.headers.get("access-control-allow-origin"), origin)
                self.assertEqual(res.headers.get("access-control-allow-credentials"), "true")

        blocked = self.client.options(
            "/api/auth/register",
            headers={
                "Origin": "http://untrusted.example.com",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        self.assertEqual(blocked.status_code, 400)
        self.assertIsNone(blocked.headers.get("access-control-allow-origin"))

    def test_auth_me_requires_session(self) -> None:
        res = self.client.get("/api/auth/me")
        self.assertEqual(res.status_code, 401)

    def test_register_me_logout_login_flow(self) -> None:
        reg_res = self.client.post(
            "/api/auth/register",
            json={
                "full_name": "Nadia Karim",
                "email": "Nadia@Example.com",
                "password": "Password123",
                "role": "normal",
            },
        )
        self.assertEqual(reg_res.status_code, 201)
        data = reg_res.json()
        self.assertEqual(data["user"]["email"], "nadia@example.com")
        self.assertEqual(data["user"]["role"], "normal")
        self.assertEqual(data["user"]["avatarInitials"], "NK")
        self.assertIn("harmlock_session", reg_res.cookies)

        # Duplicate email rejected
        dup_res = self.client.post(
            "/api/auth/register",
            json={
                "full_name": "Nadia Again",
                "email": "nadia@example.com",
                "password": "Password123",
                "role": "normal",
            },
        )
        self.assertEqual(dup_res.status_code, 409)

        # Authenticated /me succeeds
        me_res = self.client.get("/api/auth/me")
        self.assertEqual(me_res.status_code, 200)
        self.assertEqual(me_res.json()["user"]["email"], "nadia@example.com")

        # Logout revokes session
        logout_res = self.client.post("/api/auth/logout")
        self.assertEqual(logout_res.status_code, 200)

        # /me now fails with 401
        me_after_logout = self.client.get("/api/auth/me")
        self.assertEqual(me_after_logout.status_code, 401)

        # Wrong password rejected
        bad_login = self.client.post(
            "/api/auth/login",
            json={
                "email": "nadia@example.com",
                "password": "WrongPassword1",
                "remember_me": False,
            },
        )
        self.assertEqual(bad_login.status_code, 401)

        # Correct password succeeds with remember_me=True
        login_res = self.client.post(
            "/api/auth/login",
            json={
                "email": "nadia@example.com",
                "password": "Password123",
                "remember_me": True,
            },
        )
        self.assertEqual(login_res.status_code, 200)
        self.assertEqual(login_res.json()["user"]["email"], "nadia@example.com")

    def test_register_rejects_weak_password(self) -> None:
        res = self.client.post(
            "/api/auth/register",
            json={
                "full_name": "Test User",
                "email": "weak@example.com",
                "password": "lowercaseonly",
                "role": "normal",
            },
        )
        self.assertEqual(res.status_code, 422)

    def test_forgot_password_honest_501(self) -> None:
        res = self.client.post(
            "/api/auth/forgot-password",
            json={"email": "nadia@example.com"},
        )
        self.assertEqual(res.status_code, 501)
        body = res.json()
        self.assertFalse(body["email_configured"])
        self.assertIn("not configured", body["message"].lower())

    def test_ml_predict_validation_and_mocked_response(self) -> None:
        empty_res = self.client.post("/api/ml/predict", json={"text": "   "})
        self.assertEqual(empty_res.status_code, 422)

        fake_predictor = MagicMock()
        fake_predictor.predict.return_value = {
            "success": True,
            "severity": "Moderate",
            "confidence": 0.78,
            "probabilities": {
                "Neither": 0.05,
                "Low": 0.12,
                "Moderate": 0.78,
                "Severe": 0.05,
            },
        }
        with patch.object(backend_main, "get_predictor", return_value=fake_predictor):
            res = self.client.post("/api/ml/predict", json={"text": "Sample comment"})
            self.assertEqual(res.status_code, 200)
            body = res.json()
            self.assertTrue(body["success"])
            self.assertEqual(body["severity"], "Moderate")
            self.assertAlmostEqual(body["confidence"], 0.78)
            self.assertEqual(
                set(body["probabilities"].keys()),
                {"Neither", "Low", "Moderate", "Severe"},
            )

        broken_predictor = MagicMock()
        broken_predictor.predict.side_effect = ModelLoadError("Checkpoint not configured")
        with patch.object(backend_main, "get_predictor", return_value=broken_predictor):
            err_res = self.client.post("/api/ml/predict", json={"text": "Sample comment"})
            self.assertEqual(err_res.status_code, 503)


if __name__ == "__main__":
    unittest.main()
