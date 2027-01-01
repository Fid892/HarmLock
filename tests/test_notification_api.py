import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

BACKEND = Path(__file__).resolve().parents[1] / "backend"

if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from database import Base, get_db
from models import User
from auth_router import get_current_session_user
from notification_models import Notification
from notification_router import router


class NotificationAPITests(unittest.TestCase):

    def setUp(self):
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        Base.metadata.create_all(bind=self.engine)

        self.Session = sessionmaker(bind=self.engine)

        with self.Session() as db:
            db.add_all([
                User(
                    id=1,
                    full_name="Test User A",
                    email="a@example.com",
                    password_hash="test-only",
                    role="normal",
                    is_active=True,
                ),
                User(
                    id=2,
                    full_name="Test User B",
                    email="b@example.com",
                    password_hash="test-only",
                    role="normal",
                    is_active=True,
                ),
            ])
            db.flush()

            for notification_id, user_id in [(1, 1), (2, 1), (3, 2)]:
                db.add(Notification(
                    id=notification_id,
                    user_id=user_id,
                    video_id="test-video",
                    title="Offline test alert",
                    description="Test notification",
                    category="severe-detection",
                    severity="Severe",
                    dedup_key=str(notification_id) * 64,
                    is_read=False,
                ))

            db.commit()

        self.user_id = 1

        def override_db():
            with self.Session() as db:
                yield db

        def override_auth():
            if self.user_id is None:
                raise HTTPException(
                    status_code=401,
                    detail="Not authenticated",
                )
            return SimpleNamespace(id=self.user_id), None

        self.app = FastAPI()
        self.app.include_router(router)

        self.app.dependency_overrides[get_db] = override_db
        self.app.dependency_overrides[
            get_current_session_user
        ] = override_auth

        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()
        self.app.dependency_overrides.clear()
        self.engine.dispose()

    def test_list_only_current_user_notifications(self):
        response = self.client.get("/api/notifications")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["unreadCount"], 2)
        self.assertEqual(
            {item["id"] for item in data["items"]},
            {"1", "2"},
        )

    def test_mark_one_read_persists(self):
        response = self.client.patch(
            "/api/notifications/1/read"
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["notification"]["read"])

        with self.Session() as db:
            self.assertTrue(db.get(Notification, 1).is_read)
            self.assertFalse(db.get(Notification, 2).is_read)

        data = self.client.get("/api/notifications").json()
        self.assertEqual(data["unreadCount"], 1)

    def test_cross_user_notification_access_denied(self):
        response = self.client.patch(
            "/api/notifications/3/read"
        )
        self.assertEqual(response.status_code, 404)

        with self.Session() as db:
            self.assertFalse(db.get(Notification, 3).is_read)

    def test_missing_notification_returns_404(self):
        response = self.client.patch(
            "/api/notifications/999/read"
        )
        self.assertEqual(response.status_code, 404)

    def test_mark_all_read_is_user_scoped(self):
        response = self.client.patch(
            "/api/notifications/read-all"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["updatedCount"], 2)

        self.assertEqual(
            self.client.get("/api/notifications").json()["unreadCount"],
            0,
        )

        self.user_id = 2
        self.assertEqual(
            self.client.get("/api/notifications").json()["unreadCount"],
            1,
        )

    def test_mark_all_read_is_idempotent(self):
        self.client.patch("/api/notifications/read-all")
        response = self.client.patch(
            "/api/notifications/read-all"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["updatedCount"], 0)

    def test_default_preferences(self):
        response = self.client.get(
            "/api/notifications/preferences"
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["severeInstantAlerts"])
        self.assertFalse(data["emailAlerts"])
        self.assertFalse(data["emailDeliveryEnabled"])

    def test_preferences_persist_and_are_user_scoped(self):
        response = self.client.patch(
            "/api/notifications/preferences",
            json={"severeInstantAlerts": False},
        )
        self.assertEqual(response.status_code, 200)

        data = self.client.get(
            "/api/notifications/preferences"
        ).json()
        self.assertFalse(data["severeInstantAlerts"])
        self.assertTrue(data["channelCommentAlerts"])

        self.user_id = 2

        data = self.client.get(
            "/api/notifications/preferences"
        ).json()
        self.assertTrue(data["severeInstantAlerts"])

    def test_invalid_preferences_rejected(self):
        for payload in [
            {"severeInstantAlerts": "false"},
            {"unknownField": True},
        ]:
            with self.subTest(payload=payload):
                response = self.client.patch(
                    "/api/notifications/preferences",
                    json=payload,
                )
                self.assertEqual(response.status_code, 422)

    def test_unauthenticated_requests_rejected(self):
        self.user_id = None

        requests = [
            ("GET", "/api/notifications", None),
            ("GET", "/api/notifications/preferences", None),
            ("PATCH", "/api/notifications/read-all", None),
            ("PATCH", "/api/notifications/1/read", None),
            (
                "PATCH",
                "/api/notifications/preferences",
                {"severeInstantAlerts": False},
            ),
        ]

        for method, url, payload in requests:
            with self.subTest(method=method, url=url):
                response = self.client.request(
                    method, url, json=payload
                )
                self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
