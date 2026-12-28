"""Isolated API integration tests for HarmLock incidents, evidence & reports.

Uses a temporary SQLite database so no real PostgreSQL database, secrets,
or model weights are touched.
"""

from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_TEMP_DIR = tempfile.TemporaryDirectory()
_TEST_DB_PATH = Path(_TEMP_DIR.name) / "test_evidence_reports.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_PATH.as_posix()}"

import database  # noqa: E402
import main as backend_main  # noqa: E402


def _register_client(email: str, name: str = "Test User") -> TestClient:
    client = TestClient(backend_main.app)
    res = client.post(
        "/api/auth/register",
        json={
            "full_name": name,
            "email": email,
            "password": "Password123",
            "role": "normal",
        },
    )
    assert res.status_code == 201, res.text
    return client


class EvidenceReportsIntegrationTests(unittest.TestCase):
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
        database.Base.metadata.drop_all(bind=self.engine)
        database.Base.metadata.create_all(bind=self.engine)

    def _create_incident(self, client: TestClient, title: str = "Incident A") -> dict:
        res = client.post(
            "/api/incidents",
            json={"title": title, "description": "Testing incident"},
        )
        self.assertEqual(res.status_code, 201, res.text)
        return res.json()

    def _save_evidence(
        self,
        client: TestClient,
        incident_id: int,
        comment_text: str = "Hostile comment text",
        comment_id: str = "cmt-001",
        author_handle: str = "@badactor",
        video_url: str = "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        is_demo: bool = False,
    ):
        return client.post(
            "/api/evidence",
            json={
                "incident_id": incident_id,
                "comment_id": comment_id,
                "comment_text": comment_text,
                "author_handle": author_handle,
                "video_url": video_url,
                "is_demo": is_demo,
            },
        )

    def test_legacy_unauthenticated_users_endpoint_absent(self) -> None:
        anon = TestClient(backend_main.app)
        res = anon.post("/users", json={"email": "legacy@example.com"})
        self.assertEqual(res.status_code, 404)

    def test_unauthenticated_requests_rejected_401(self) -> None:
        anon = TestClient(backend_main.app)
        checks = [
            ("POST", "/api/incidents", {"title": "Test"}),
            ("GET", "/api/incidents", None),
            (
                "POST",
                "/api/evidence",
                {
                    "incident_id": 1,
                    "comment_id": "c1",
                    "comment_text": "hello",
                    "author_handle": "@u",
                    "video_url": "https://www.youtube.com/watch?v=abc",
                },
            ),
            ("GET", "/api/evidence", None),
            (
                "POST",
                "/api/reports",
                {"incident_id": 1, "title": "R1"},
            ),
            ("GET", "/api/reports", None),
            ("GET", "/api/reports/1", None),
            ("PUT", "/api/reports/1", {"title": "Updated"}),
            ("DELETE", "/api/reports/1", None),
            ("GET", "/api/reports/1/pdf", None),
        ]
        for method, path, body in checks:
            with self.subTest(method=method, path=path):
                res = anon.request(method, path, json=body)
                self.assertEqual(res.status_code, 401, f"{method} {path}: {res.text}")

    def test_evidence_sha256_english_and_malayalam_utf8(self) -> None:
        user = _register_client("alice@example.com", "Alice")
        incident = self._create_incident(user)

        eng_text = "  Exact whitespace preserved!  "
        eng_res = self._save_evidence(user, incident["id"], comment_text=eng_text, comment_id="c-eng")
        self.assertEqual(eng_res.status_code, 201, eng_res.text)
        expected_eng_hash = hashlib.sha256(eng_text.encode("utf-8")).hexdigest()
        self.assertEqual(eng_res.json()["sha256_hash"], expected_eng_hash)

        ml_text = "നിനക്ക് ഒന്നും അറിയില്ല, മോശം കമന്റ്"
        ml_res = self._save_evidence(user, incident["id"], comment_text=ml_text, comment_id="c-ml")
        self.assertEqual(ml_res.status_code, 201, ml_res.text)
        expected_ml_hash = hashlib.sha256(ml_text.encode("utf-8")).hexdigest()
        self.assertEqual(ml_res.json()["sha256_hash"], expected_ml_hash)
        self.assertEqual(ml_res.json()["comment_text"], ml_text)

        list_res = user.get(f"/api/evidence?incident_id={incident['id']}")
        self.assertEqual(list_res.status_code, 200)
        self.assertEqual(len(list_res.json()), 2)

        # Incident list includes accurate evidence_count
        inc_list = user.get("/api/incidents")
        self.assertEqual(inc_list.status_code, 200)
        self.assertEqual(inc_list.json()[0]["evidence_count"], 2)

    def test_demo_and_duplicate_evidence_rejected(self) -> None:
        user = _register_client("demo_check@example.com", "Demo Checker")
        incident = self._create_incident(user)

        demo_res = self._save_evidence(user, incident["id"], is_demo=True)
        self.assertEqual(demo_res.status_code, 400)
        self.assertIn("demo", demo_res.json()["detail"].lower())

        ev = self._save_evidence(user, incident["id"]).json()
        dup_report = user.post(
            "/api/reports",
            json={
                "incident_id": incident["id"],
                "title": "Duplicate Evidence Report",
                "status": "Generated",
                "evidence_ids": [ev["id"], ev["id"]],
            },
        )
        self.assertEqual(dup_report.status_code, 400)
        self.assertIn("duplicate", dup_report.json()["detail"].lower())

    def test_cross_user_isolation_and_idor_protection(self) -> None:
        alice = _register_client("alice_iso@example.com", "Alice")
        bob = _register_client("bob_iso@example.com", "Bob")

        alice_inc = self._create_incident(alice, "Alice Incident")
        alice_ev = self._save_evidence(alice, alice_inc["id"], comment_text="Alice private evidence").json()
        alice_rep = alice.post(
            "/api/reports",
            json={
                "incident_id": alice_inc["id"],
                "title": "Alice Private Report",
                "summary": "Sensitive details",
                "status": "Generated",
                "evidence_ids": [alice_ev["id"]],
            },
        )
        self.assertEqual(alice_rep.status_code, 201, alice_rep.text)
        report_id = alice_rep.json()["report_id"]

        # Bob cannot see Alice's incidents, evidence, or reports
        self.assertEqual(bob.get("/api/incidents").json(), [])
        self.assertEqual(bob.get("/api/evidence").json(), [])
        self.assertEqual(bob.get("/api/reports").json(), [])

        # Bob cannot attach evidence to Alice's incident or list Alice's evidence
        self.assertEqual(self._save_evidence(bob, alice_inc["id"]).status_code, 404)
        self.assertEqual(bob.get(f"/api/evidence?incident_id={alice_inc['id']}").status_code, 404)

        # Bob cannot generate a report on Alice's incident or using Alice's evidence
        self.assertEqual(
            bob.post(
                "/api/reports",
                json={"incident_id": alice_inc["id"], "title": "Steal", "status": "Draft"},
            ).status_code,
            404,
        )
        bob_inc = self._create_incident(bob, "Bob Incident")
        self.assertEqual(
            bob.post(
                "/api/reports",
                json={
                    "incident_id": bob_inc["id"],
                    "title": "Cross User Evidence",
                    "status": "Generated",
                    "evidence_ids": [alice_ev["id"]],
                },
            ).status_code,
            400,
        )

        # Bob cannot view, edit, delete, or download PDF of Alice's report
        self.assertEqual(bob.get(f"/api/reports/{report_id}").status_code, 404)
        self.assertEqual(bob.put(f"/api/reports/{report_id}", json={"title": "Hacked"}).status_code, 404)
        self.assertEqual(bob.delete(f"/api/reports/{report_id}").status_code, 404)
        self.assertEqual(bob.get(f"/api/reports/{report_id}/pdf").status_code, 404)

    def test_report_lifecycle_draft_generate_update_delete(self) -> None:
        user = _register_client("lifecycle@example.com", "Lifecycle User")
        incident = self._create_incident(user, "Online Harassment Case")

        # Cannot create Generated report without evidence
        no_ev_gen = user.post(
            "/api/reports",
            json={"incident_id": incident["id"], "title": "No Evidence", "status": "Generated"},
        )
        self.assertEqual(no_ev_gen.status_code, 400)

        # Can create Draft with 0 evidence
        draft_res = user.post(
            "/api/reports",
            json={
                "incident_id": incident["id"],
                "title": "Initial Draft",
                "summary": "WIP summary",
                "status": "Draft",
                "evidence_ids": [],
            },
        )
        self.assertEqual(draft_res.status_code, 201, draft_res.text)
        report_id = draft_res.json()["report_id"]
        self.assertEqual(draft_res.json()["status"], "Draft")
        self.assertEqual(draft_res.json()["evidence_count"], 0)

        # Cannot finalize empty Draft -> Generated
        bad_finalize = user.put(f"/api/reports/{report_id}", json={"status": "Generated"})
        self.assertEqual(bad_finalize.status_code, 400)

        # Attach evidence and finalize
        ev = self._save_evidence(user, incident["id"], comment_text="Threatening message").json()
        upd_res = user.put(
            f"/api/reports/{report_id}",
            json={
                "title": "Final Cybercrime Report",
                "summary": "Updated summary",
                "remarks": "Ready for filing",
                "status": "Generated",
                "evidence_ids": [ev["id"]],
            },
        )
        self.assertEqual(upd_res.status_code, 200, upd_res.text)
        self.assertEqual(upd_res.json()["title"], "Final Cybercrime Report")
        self.assertEqual(upd_res.json()["status"], "Generated")
        self.assertEqual(upd_res.json()["evidence_count"], 1)

        # List with status filter
        gen_list = user.get("/api/reports?status=Generated")
        self.assertEqual(gen_list.status_code, 200)
        self.assertEqual(len(gen_list.json()), 1)
        self.assertEqual(user.get("/api/reports?status=Draft").json(), [])

        # View detail
        detail = user.get(f"/api/reports/{report_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(len(detail.json()["evidence"]), 1)
        self.assertEqual(detail.json()["evidence"][0]["id"], ev["id"])

        # Delete report — evidence stays intact
        del_res = user.delete(f"/api/reports/{report_id}")
        self.assertEqual(del_res.status_code, 200)
        self.assertEqual(user.get(f"/api/reports/{report_id}").status_code, 404)
        self.assertEqual(len(user.get(f"/api/evidence?incident_id={incident['id']}").json()), 1)

    def test_pdf_generation_signature_and_xml_escaping(self) -> None:
        user = _register_client("pdf@example.com", "PDF User")
        incident = self._create_incident(user, "XSS & <Script> Incident")
        ev = self._save_evidence(
            user,
            incident["id"],
            comment_text='<script>alert("xss")</script> & <b>bold</b> "quoted"',
            author_handle="@<evil&user>",
        ).json()

        rep = user.post(
            "/api/reports",
            json={
                "incident_id": incident["id"],
                "title": "Report with <XML> & Characters",
                "summary": "Summary with <tag> & special chars",
                "remarks": "Remarks with <i>markup</i> & \"quotes\"",
                "status": "Generated",
                "evidence_ids": [ev["id"]],
            },
        ).json()

        pdf_res = user.get(f"/api/reports/{rep['report_id']}/pdf")
        self.assertEqual(pdf_res.status_code, 200)
        self.assertEqual(pdf_res.headers["content-type"], "application/pdf")
        self.assertEqual(pdf_res.headers.get("x-content-type-options"), "nosniff")
        self.assertIn("attachment; filename=\"HarmLock_Report_", pdf_res.headers["content-disposition"])
        self.assertTrue(pdf_res.content.startswith(b"%PDF-"))
        self.assertGreater(len(pdf_res.content), 1000)

    def test_input_validation(self) -> None:
        user = _register_client("validate@example.com", "Validate User")

        self.assertEqual(user.post("/api/incidents", json={"title": "   "}).status_code, 422)
        incident = self._create_incident(user)

        bad_url = self._save_evidence(user, incident["id"], video_url="javascript:alert(1)")
        self.assertEqual(bad_url.status_code, 422)

        blank_comment = self._save_evidence(user, incident["id"], comment_text="   ")
        self.assertEqual(blank_comment.status_code, 422)

        blank_title = user.post(
            "/api/reports",
            json={"incident_id": incident["id"], "title": "   ", "status": "Draft"},
        )
        self.assertEqual(blank_title.status_code, 422)

        # Empty update body rejected
        draft = user.post(
            "/api/reports",
            json={"incident_id": incident["id"], "title": "Valid Draft", "status": "Draft"},
        ).json()
        self.assertEqual(user.put(f"/api/reports/{draft['report_id']}", json={}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
