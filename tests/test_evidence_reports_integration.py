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
        self.assertIsNotNone(detail.json()["generated_at"])

        # Finalized (Generated) report cannot be edited or deleted (409 Conflict)
        edit_final_res = user.patch(
            f"/api/reports/{report_id}",
            json={"summary": "Should be blocked"},
        )
        self.assertEqual(edit_final_res.status_code, 409)

        del_final_res = user.delete(f"/api/reports/{report_id}")
        self.assertEqual(del_final_res.status_code, 409)

        # Create a second Draft report, edit via PATCH, then delete Draft — evidence stays intact
        draft2 = user.post(
            "/api/reports",
            json={
                "incident_id": incident["id"],
                "title": "Draft To Edit And Delete",
                "status": "Draft",
                "evidence_ids": [ev["id"]],
            },
        )
        self.assertEqual(draft2.status_code, 201)
        draft2_id = draft2.json()["report_id"]

        patch_res = user.patch(
            f"/api/reports/{draft2_id}",
            json={"summary": "Patched draft summary", "remarks": "Draft remark"},
        )
        self.assertEqual(patch_res.status_code, 200)
        self.assertEqual(patch_res.json()["summary"], "Patched draft summary")
        self.assertEqual(patch_res.json()["evidence"][0]["sha256_hash"], ev["sha256_hash"])

        del_res = user.delete(f"/api/reports/{draft2_id}")
        self.assertEqual(del_res.status_code, 200)
        self.assertEqual(user.get(f"/api/reports/{draft2_id}").status_code, 404)
        self.assertEqual(len(user.get(f"/api/evidence?incident_id={incident['id']}").json()), 1)

    def test_optional_metadata_missing_fields_finalize_endpoint_and_pdf_failure(self) -> None:
        from unittest import mock
        import evidence_reports_router

        user = _register_client("f8f11@example.com", "Meharin Test")
        incident = self._create_incident(user, "Missing Metadata Case")

        # Save evidence with optional comment_id & author_handle omitted -> no fabrication
        ev_res = user.post(
            "/api/evidence",
            json={
                "incident_id": incident["id"],
                "comment_text": "Targeted threat without available handle",
                "video_url": "https://www.youtube.com/watch?v=optMeta01",
                "is_demo": False,
            },
        )
        self.assertEqual(ev_res.status_code, 201, ev_res.text)
        ev = ev_res.json()
        self.assertIsNone(ev["comment_id"])
        self.assertIsNone(ev["author_handle"])
        for missing_key in ("comment_id", "author_handle", "author_name", "screenshot_url"):
            self.assertIn(missing_key, ev["missing_fields"])

        # Duplicate check still blocks identical comment_text + video_url without comment_id
        dup_no_cid = user.post(
            "/api/evidence",
            json={
                "incident_id": incident["id"],
                "comment_text": "Targeted threat without available handle",
                "video_url": "https://www.youtube.com/watch?v=optMeta01",
                "is_demo": False,
            },
        )
        self.assertEqual(dup_no_cid.status_code, 409)

        # GET /api/evidence/{id} works and cannot be mutated (405)
        get_ev = user.get(f"/api/evidence/{ev['id']}")
        self.assertEqual(get_ev.status_code, 200)
        self.assertEqual(user.put(f"/api/evidence/{ev['id']}", json={}).status_code, 405)

        # Create Draft, then finalize via POST /api/reports/{id}/finalize
        draft = user.post(
            "/api/reports",
            json={
                "incident_id": incident["id"],
                "title": "Draft For Explicit Finalize",
                "status": "Draft",
                "evidence_ids": [ev["id"]],
            },
        ).json()
        self.assertTrue(draft["report_number"].startswith("HL-DRF-"))
        self.assertIn("report.summary", draft["missing_fields"])

        fin = user.post(f"/api/reports/{draft['report_id']}/finalize")
        self.assertEqual(fin.status_code, 200, fin.text)
        fin_data = fin.json()
        self.assertEqual(fin_data["status"], "Generated")
        self.assertTrue(fin_data["report_number"].startswith("HL-RPT-"))
        self.assertIsNotNone(fin_data["generated_at"])

        # Double finalize blocked (409)
        self.assertEqual(
            user.post(f"/api/reports/{draft['report_id']}/finalize").status_code,
            409,
        )

        # Alias POST /api/reports/generate also works
        gen_alias = user.post(
            "/api/reports/generate",
            json={
                "incident_id": incident["id"],
                "title": "Generated Via Alias",
                "summary": "Summary provided",
                "status": "Generated",
                "evidence_ids": [ev["id"]],
            },
        )
        self.assertEqual(gen_alias.status_code, 201, gen_alias.text)
        alias_id = gen_alias.json()["report_id"]

        # Simulated PDF error returns 500 JSON and retains saved report
        with mock.patch.object(
            evidence_reports_router.SimpleDocTemplate,
            "build",
            side_effect=RuntimeError("PDF boom"),
        ):
            fail_pdf = user.get(f"/api/reports/{alias_id}/pdf")
            self.assertEqual(fail_pdf.status_code, 500)
            self.assertIn("remains intact", fail_pdf.json()["detail"].lower())

        retained = user.get(f"/api/reports/{alias_id}")
        self.assertEqual(retained.status_code, 200)
        self.assertEqual(retained.json()["pdf_export_status"], "Failed")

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

    def test_collect_video_evidence_auto_timeline_dedup_and_metadata(self) -> None:
        anon = TestClient(backend_main.app)
        payload = {
            "video_id": "abcDEF12345",
            "video_title": "Monitored Discussion Video",
            "channel_id": "UC1234567890123456789012",
            "channel_name": "Public Watch",
            "video_url": "https://www.youtube.com/watch?v=abcDEF12345",
            "comments": [
                {
                    "comment_id": "c-later",
                    "comment_text": "നീ മോശം മനുഷ്യനാണ്",
                    "author_name": "Author Two",
                    "author_handle": "@authortwo",
                    "comment_url": "https://www.youtube.com/watch?v=abcDEF12345&lc=c-later",
                    "published_at": "2026-12-10T12:00:00Z",
                    "ml_severity": "Severe",
                    "ml_confidence": 0.93,
                    "classification": "ML Severity: Severe",
                    "is_demo": False,
                },
                {
                    "comment_id": "c-earlier",
                    "comment_text": "Stupid take, get lost",
                    "author_name": "Author One",
                    "author_handle": "@authorone",
                    "comment_url": "https://www.youtube.com/watch?v=abcDEF12345&lc=c-earlier",
                    "published_at": "2026-12-09T09:00:00Z",
                    "ml_severity": "Moderate",
                    "ml_confidence": 0.81,
                    "classification": "ML Severity: Moderate",
                    "is_demo": False,
                },
                {
                    "comment_id": "c-benign",
                    "comment_text": "Thanks for sharing this update!",
                    "author_name": "Nice Viewer",
                    "published_at": "2026-12-09T10:00:00Z",
                    "ml_severity": "Neither",
                    "ml_confidence": 0.96,
                    "is_demo": False,
                },
                {
                    "comment_id": "c-unclassified",
                    "comment_text": "Some unclassified text",
                    "author_name": "Viewer",
                    "published_at": "2026-12-09T11:00:00Z",
                    "ml_severity": None,
                    "ml_confidence": None,
                    "is_demo": False,
                },
                # Duplicate of c-earlier in same payload
                {
                    "comment_id": "c-earlier",
                    "comment_text": "Stupid take, get lost",
                    "author_name": "Author One",
                    "published_at": "2026-12-09T09:00:00Z",
                    "ml_severity": "Moderate",
                    "ml_confidence": 0.81,
                    "is_demo": False,
                },
            ],
        }
        # Requires auth
        self.assertEqual(anon.post("/api/evidence/collect-video", json=payload).status_code, 401)

        user = _register_client("autocollect@example.com", "Auto Collect")
        res = user.post("/api/evidence/collect-video", json=payload)
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()

        self.assertEqual(body["saved_count"], 2)
        self.assertEqual(body["skipped_duplicates"], 1)
        self.assertEqual(body["skipped_benign"], 1)
        self.assertEqual(body["skipped_unclassified"], 1)

        timeline = body["all_incident_evidence"]
        self.assertEqual([item["comment_id"] for item in timeline], ["c-earlier", "c-later"])
        self.assertEqual(timeline[0]["video_id"], "abcDEF12345")
        self.assertEqual(timeline[0]["channel_name"], "Public Watch")
        self.assertEqual(timeline[0]["ml_severity"], "Moderate")
        self.assertAlmostEqual(timeline[0]["ml_confidence"], 0.81)
        self.assertEqual(
            timeline[1]["sha256_hash"],
            hashlib.sha256("നീ മോശം മനുഷ്യനാണ്".encode("utf-8")).hexdigest(),
        )

        # Re-collecting same video reuses incident and skips already-saved duplicates
        res_again = user.post("/api/evidence/collect-video", json=payload)
        self.assertEqual(res_again.status_code, 200)
        body_again = res_again.json()
        self.assertEqual(body_again["incident"]["id"], body["incident"]["id"])
        self.assertEqual(body_again["saved_count"], 0)
        self.assertEqual(body_again["skipped_duplicates"], 3)

        # Demo comments are rejected cleanly
        demo_payload = {
            **payload,
            "comments": [{**payload["comments"][0], "is_demo": True}],
        }
        self.assertEqual(user.post("/api/evidence/collect-video", json=demo_payload).status_code, 400)

        # Report generated from collected evidence exposes severity summary + video info + PDF
        rep_res = user.post(
            "/api/reports",
            json={
                "incident_id": body["incident"]["id"],
                "title": "Auto-Collected Report",
                "summary": "Timeline report",
                "status": "Generated",
                "evidence_ids": [item["id"] for item in timeline],
            },
        )
        self.assertEqual(rep_res.status_code, 201, rep_res.text)
        rep = rep_res.json()
        self.assertEqual(rep["highest_severity"], "Severe")
        self.assertEqual(rep["severity_counts"], {"Moderate": 1, "Severe": 1})
        self.assertEqual(rep["video_id"], "abcDEF12345")
        self.assertEqual(rep["channel_name"], "Public Watch")

        pdf_res = user.get(f"/api/reports/{rep['report_id']}/pdf")
        self.assertEqual(pdf_res.status_code, 200)
        self.assertTrue(pdf_res.content.startswith(b"%PDF-"))

        # Cross-user isolation on collect-video against another user's incident_id
        bob = _register_client("bob_auto@example.com", "Bob")
        cross_res = bob.post(
            "/api/evidence/collect-video",
            json={**payload, "incident_id": body["incident"]["id"]},
        )
        self.assertEqual(cross_res.status_code, 404)

    def test_genuine_alerts_lifecycle_and_user_isolation(self) -> None:
        anon = TestClient(backend_main.app)
        self.assertEqual(anon.get("/api/alerts").status_code, 401)
        self.assertEqual(anon.patch("/api/alerts/1", json={"is_read": True}).status_code, 401)
        self.assertEqual(anon.post("/api/alerts/mark-all-read").status_code, 401)
        self.assertEqual(anon.delete("/api/alerts").status_code, 401)

        # New user starts with zero alerts (no fabricated sample alerts)
        alice = _register_client("alice_alerts@example.com", "Alice Alerts")
        self.assertEqual(alice.get("/api/alerts").json(), [])

        # Collecting genuine harmful evidence creates a real alert
        collect_res = alice.post(
            "/api/evidence/collect-video",
            json={
                "video_id": "vidALERT001",
                "video_title": "Alert Test Video",
                "channel_name": "Alert Channel",
                "video_url": "https://www.youtube.com/watch?v=vidALERT001",
                "comments": [
                    {
                        "comment_id": "ac-1",
                        "comment_text": "Threatening abusive comment",
                        "author_name": "User",
                        "published_at": "2026-12-10T10:00:00Z",
                        "ml_severity": "Severe",
                        "ml_confidence": 0.92,
                        "is_demo": False,
                    }
                ],
            },
        )
        self.assertEqual(collect_res.status_code, 200, collect_res.text)
        inc_id = collect_res.json()["incident"]["id"]
        ev_id = collect_res.json()["saved_evidence"][0]["id"]

        alerts = alice.get("/api/alerts").json()
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["severity"], "Severe")
        self.assertFalse(alerts[0]["is_read"])
        alert_id = alerts[0]["id"]

        # Generating a report adds a genuine report-status alert
        rep_res = alice.post(
            "/api/reports",
            json={
                "incident_id": inc_id,
                "title": "Alerted Report",
                "status": "Generated",
                "evidence_ids": [ev_id],
            },
        )
        self.assertEqual(rep_res.status_code, 201)
        alerts_after_rep = alice.get("/api/alerts").json()
        self.assertEqual(len(alerts_after_rep), 2)

        # Bob cannot see or modify Alice's alerts
        bob = _register_client("bob_alerts@example.com", "Bob Alerts")
        self.assertEqual(bob.get("/api/alerts").json(), [])
        self.assertEqual(bob.patch(f"/api/alerts/{alert_id}", json={"is_read": True}).status_code, 404)

        # Alice marks single read, marks all read, then clears alerts
        upd = alice.patch(f"/api/alerts/{alert_id}", json={"is_read": True})
        self.assertEqual(upd.status_code, 200)
        self.assertTrue(upd.json()["is_read"])

        self.assertEqual(alice.post("/api/alerts/mark-all-read").status_code, 200)
        self.assertTrue(all(a["is_read"] for a in alice.get("/api/alerts").json()))

        self.assertEqual(alice.delete("/api/alerts").status_code, 200)
        self.assertEqual(alice.get("/api/alerts").json(), [])


if __name__ == "__main__":
    unittest.main()
