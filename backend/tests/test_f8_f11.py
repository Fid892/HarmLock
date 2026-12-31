"""
Isolated F8-F11 backend verification suite.

Runs entirely against an in-memory SQLite database by overriding `database.engine`
and `get_db` BEFORE importing `main`, so your live PostgreSQL database and `.env`
files are never accessed or modified.

Run with:
    cd backend
    python -m unittest tests.test_f8_f11 -v
"""

import asyncio
import json
import sys
import types
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import urlencode

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Build isolated in-memory SQLite engine & fake `database` module before importing `main`
TEST_ENGINE = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=TEST_ENGINE)

from sqlalchemy.orm import DeclarativeBase


class TestBase(DeclarativeBase):
    pass


def test_get_db():
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()


fake_database = types.ModuleType("database")
fake_database.Base = TestBase
fake_database.engine = TEST_ENGINE
fake_database.SessionLocal = TestSessionLocal
fake_database.get_db = test_get_db
sys.modules["database"] = fake_database

import main as backend_main  # noqa: E402
from models import Evidence, Report, ReportEvidence  # noqa: E402


async def _asgi_request(
    method: str,
    path: str,
    *,
    query: dict | None = None,
    json_body: dict | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    body_bytes = b""
    req_headers: list[tuple[bytes, bytes]] = []
    if json_body is not None:
        body_bytes = json.dumps(json_body).encode("utf-8")
        req_headers.append((b"content-type", b"application/json"))
        req_headers.append((b"content-length", str(len(body_bytes)).encode("ascii")))
    if headers:
        for k, v in headers.items():
            req_headers.append((k.lower().encode("latin-1"), v.encode("latin-1")))

    query_string = urlencode(query, doseq=True).encode("ascii") if query else b""
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": query_string,
        "headers": req_headers,
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }

    sent = False
    done_event = asyncio.Event()

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body_bytes, "more_body": False}
        await done_event.wait()
        return {"type": "http.disconnect"}

    status_code = 500
    resp_headers: dict[str, str] = {}
    resp_chunks: list[bytes] = []

    async def send(message):
        nonlocal status_code
        if message["type"] == "http.response.start":
            status_code = message["status"]
            for hk, hv in message.get("headers", []):
                resp_headers[hk.decode("latin-1").lower()] = hv.decode("latin-1")
        elif message["type"] == "http.response.body":
            resp_chunks.append(message.get("body", b""))
            if not message.get("more_body", False):
                done_event.set()

    await backend_main.app(scope, receive, send)
    return status_code, resp_headers, b"".join(resp_chunks)


def call_api(method: str, path: str, **kwargs):
    return asyncio.run(_asgi_request(method, path, **kwargs))


def parse_json(raw: bytes) -> dict:
    return json.loads(raw.decode("utf-8"))


class TestF8F11Backend(unittest.TestCase):
    def setUp(self):
        TestBase.metadata.drop_all(bind=TEST_ENGINE)
        TestBase.metadata.create_all(bind=TEST_ENGINE)

        # Create User A and User B
        s, _, raw = call_api("POST", "/users", json_body={"email": "meharin@example.com"})
        self.assertEqual(s, 200)
        self.user_a = parse_json(raw)["id"]

        s, _, raw = call_api("POST", "/users", json_body={"email": "other@example.com"})
        self.assertEqual(s, 200)
        self.user_b = parse_json(raw)["id"]

        # Create Incident for User A
        s, _, raw = call_api(
            "POST",
            "/incidents",
            json_body={
                "user_id": self.user_a,
                "title": "Harassment incident",
                "description": "Initial incident note",
            },
        )
        self.assertEqual(s, 200)
        self.incident_a = parse_json(raw)["id"]

    def _save_sample_genuine_evidence(self, **overrides):
        payload = {
            "incident_id": self.incident_a,
            "user_id": self.user_a,
            "comment_id": "YT-CMT-1001",
            "comment_text": "Genuine abusive threat comment for testing.",
            "author_name": "BadActor",
            "author_handle": "@badactor",
            "comment_published_at": "2026-12-28T10:00:00Z",
            "video_id": "vid123",
            "video_title": "Test Public Video",
            "channel_name": "Test Channel",
            "video_published_at": "2026-12-27",
            "video_url": "https://www.youtube.com/watch?v=vid123",
            "classification": "Direct Threat",
            "severity": "Severe",
            "confidence_score": 94.5,
            "explanation": "Contains explicit threat language.",
            "is_demo": False,
        }
        payload.update(overrides)
        return call_api("POST", "/evidence", json_body=payload)

    def test_health_and_cors_expose_content_disposition(self):
        s, headers, raw = call_api(
            "GET",
            "/health",
            headers={"Origin": "http://localhost:5173"},
        )
        self.assertEqual(s, 200)
        self.assertEqual(parse_json(raw)["status"], "ok")
        self.assertIn("content-disposition", headers.get("access-control-expose-headers", "").lower())

    def test_f8_rejects_demo_and_cross_user_and_enforces_immutability(self):
        # Reject demo evidence
        s, _, raw = self._save_sample_genuine_evidence(is_demo=True)
        self.assertEqual(s, 400)
        self.assertIn("demo", parse_json(raw)["detail"].lower())

        # Reject User B saving into User A's incident
        s, _, _ = self._save_sample_genuine_evidence(user_id=self.user_b)
        self.assertEqual(s, 403)

        # Save valid genuine evidence with missing optional source metadata
        s, _, raw = self._save_sample_genuine_evidence(
            comment_id=None,
            author_name=None,
            author_handle=None,
            comment_published_at=None,
            screenshot_url=None,
        )
        self.assertEqual(s, 200)
        saved = parse_json(raw)
        self.assertEqual(len(saved["sha256_hash"]), 64)
        self.assertIsNone(saved["comment_id"])
        self.assertIsNone(saved["author_handle"])
        for field in ("comment_id", "author_name", "author_handle", "comment_published_at", "screenshot_url"):
            self.assertIn(field, saved["missing_fields"])

        ev_id = saved["evidence_id"]

        # GET /evidence scoped by user
        s, _, raw = call_api("GET", "/evidence", query={"user_id": self.user_a, "incident_id": self.incident_a})
        self.assertEqual(s, 200)
        self.assertEqual(len(parse_json(raw)["evidence"]), 1)

        # Cross-user access blocked
        s, _, _ = call_api("GET", f"/evidence/{ev_id}", query={"user_id": self.user_b})
        self.assertEqual(s, 403)
        s, _, _ = call_api("GET", "/evidence", query={"user_id": self.user_b, "incident_id": self.incident_a})
        self.assertEqual(s, 403)

        # No mutation endpoints allowed on evidence
        for method in ("PUT", "PATCH", "DELETE"):
            s, _, _ = call_api(method, f"/evidence/{ev_id}", json_body={"comment_text": "tampered"})
            self.assertEqual(s, 405)

    def test_f9_f10_draft_edit_immutability_finalize_and_delete(self):
        s, _, raw = self._save_sample_genuine_evidence(screenshot_url=None)
        self.assertEqual(s, 200)
        ev = parse_json(raw)
        ev_id = ev["evidence_id"]
        orig_hash = ev["sha256_hash"]
        orig_text = ev["comment_text"]
        orig_captured = ev["captured_at"]

        # List incidents shows evidence_count=1
        s, _, raw = call_api("GET", "/incidents", query={"user_id": self.user_a})
        self.assertEqual(s, 200)
        self.assertEqual(parse_json(raw)["incidents"][0]["evidence_count"], 1)

        # Cannot generate finalized report with empty evidence_ids
        s, _, _ = call_api(
            "POST",
            "/reports",
            json_body={
                "user_id": self.user_a,
                "incident_id": self.incident_a,
                "title": "Empty Report",
                "status": "Generated",
                "evidence_ids": [],
            },
        )
        self.assertEqual(s, 400)

        # Reject duplicate evidence_ids
        s, _, _ = call_api(
            "POST",
            "/reports",
            json_body={
                "user_id": self.user_a,
                "incident_id": self.incident_a,
                "title": "Dup Report",
                "evidence_ids": [ev_id, ev_id],
            },
        )
        self.assertEqual(s, 400)

        # Create Draft report (can omit evidence initially or include it)
        s, _, raw = call_api(
            "POST",
            "/reports",
            json_body={
                "user_id": self.user_a,
                "incident_id": self.incident_a,
                "title": "Initial Draft",
                "summary": "",
                "remarks": "Working notes",
                "status": "Draft",
                "evidence_ids": [ev_id],
                "owner_role": "normal",
            },
        )
        self.assertEqual(s, 200)
        draft = parse_json(raw)
        draft_id = draft["report_id"]
        self.assertEqual(draft["status"], "Draft")
        self.assertTrue(draft["report_number"].startswith("HL-DRF-"))
        self.assertIsNone(draft["generated_at"])
        self.assertEqual(draft["highest_severity"], "Severe")
        self.assertIn("report.summary", draft["missing_fields"])
        self.assertIn("evidence[1].screenshot_url", draft["missing_fields"])

        # Filter Drafts vs Generated
        s, _, raw = call_api("GET", "/reports", query={"user_id": self.user_a, "status": "Draft"})
        self.assertEqual(s, 200)
        self.assertEqual(len(parse_json(raw)["reports"]), 1)

        s, _, raw = call_api("GET", "/reports", query={"user_id": self.user_a, "status": "Generated"})
        self.assertEqual(s, 200)
        self.assertEqual(len(parse_json(raw)["reports"]), 0)

        # Cross-user blocked on view/edit/finalize/delete
        s, _, _ = call_api("GET", f"/reports/{draft_id}", query={"user_id": self.user_b})
        self.assertEqual(s, 403)
        s, _, _ = call_api(
            "PATCH",
            f"/reports/{draft_id}",
            json_body={"user_id": self.user_b, "title": "Hacked"},
        )
        self.assertEqual(s, 403)
        s, _, _ = call_api("POST", f"/reports/{draft_id}/finalize", query={"user_id": self.user_b})
        self.assertEqual(s, 403)
        s, _, _ = call_api("DELETE", f"/reports/{draft_id}", query={"user_id": self.user_b})
        self.assertEqual(s, 403)

        # Edit Draft via PATCH
        s, _, raw = call_api(
            "PATCH",
            f"/reports/{draft_id}",
            json_body={
                "user_id": self.user_a,
                "title": "Reviewed Cybercrime Report",
                "summary": "Updated summary after user review.",
                "remarks": "Verified URL manually.",
            },
        )
        self.assertEqual(s, 200)
        updated = parse_json(raw)
        self.assertEqual(updated["title"], "Reviewed Cybercrime Report")
        self.assertNotIn("report.summary", updated["missing_fields"])

        # Linked evidence is bit-for-bit unchanged
        self.assertEqual(updated["evidence"][0]["sha256_hash"], orig_hash)
        self.assertEqual(updated["evidence"][0]["comment_text"], orig_text)
        self.assertEqual(updated["evidence"][0]["captured_at"], orig_captured)

        # Finalize Draft -> Generated
        s, _, raw = call_api("POST", f"/reports/{draft_id}/finalize", query={"user_id": self.user_a})
        self.assertEqual(s, 200)
        finalized = parse_json(raw)
        self.assertEqual(finalized["status"], "Generated")
        self.assertTrue(finalized["report_number"].startswith("HL-RPT-"))
        self.assertIsNotNone(finalized["generated_at"])

        # Double-finalize returns 409
        s, _, _ = call_api("POST", f"/reports/{draft_id}/finalize", query={"user_id": self.user_a})
        self.assertEqual(s, 409)

        # Cannot delete finalized Generated report
        s, _, _ = call_api("DELETE", f"/reports/{draft_id}", query={"user_id": self.user_a})
        self.assertEqual(s, 409)

        # Create a second Draft and delete it -> evidence MUST survive
        s, _, raw = call_api(
            "POST",
            "/reports",
            json_body={
                "user_id": self.user_a,
                "incident_id": self.incident_a,
                "title": "Disposable Draft",
                "status": "Draft",
                "evidence_ids": [ev_id],
            },
        )
        self.assertEqual(s, 200)
        draft2_id = parse_json(raw)["report_id"]

        s, _, _ = call_api("DELETE", f"/reports/{draft2_id}", query={"user_id": self.user_a})
        self.assertEqual(s, 200)

        db = TestSessionLocal()
        try:
            self.assertIsNone(db.query(Report).filter(Report.id == draft2_id).first())
            self.assertEqual(db.query(ReportEvidence).filter(ReportEvidence.report_id == draft2_id).count(), 0)
            ev_row = db.query(Evidence).filter(Evidence.id == ev_id).first()
            self.assertIsNotNone(ev_row)
            self.assertEqual(ev_row.sha256_hash, orig_hash)
            self.assertEqual(ev_row.comment_text, orig_text)
        finally:
            db.close()

    def test_f11_pdf_export_success_multipage_and_failure_retains_draft(self):
        ev_ids = []
        long_text = (
            "Repeated severe harassment and threat message documenting persistent abuse "
            "across replies with long context details to exercise clean multi-page pagination. "
        ) * 6
        for i in range(6):
            s, _, raw = self._save_sample_genuine_evidence(
                comment_id=f"YT-CMT-LONG-{i}",
                comment_text=f"[{i}] {long_text}",
                author_handle=f"@harasser_{i}",
            )
            self.assertEqual(s, 200)
            ev_ids.append(parse_json(raw)["evidence_id"])

        s, _, raw = call_api(
            "POST",
            "/reports",
            json_body={
                "user_id": self.user_a,
                "incident_id": self.incident_a,
                "title": "Multi-Page Evidence Report",
                "summary": "Summary covering six preserved evidence items.",
                "remarks": "Ready for manual review.",
                "status": "Draft",
                "evidence_ids": ev_ids,
            },
        )
        self.assertEqual(s, 200)
        report_data = parse_json(raw)
        report_id = report_data["report_id"]

        # Cross-user blocked on PDF download
        s, _, _ = call_api("GET", f"/reports/{report_id}/pdf", query={"user_id": self.user_b})
        self.assertEqual(s, 403)

        # Valid PDF download
        s, headers, pdf_bytes = call_api("GET", f"/reports/{report_id}/pdf", query={"user_id": self.user_a})
        self.assertEqual(s, 200)
        self.assertEqual(headers.get("content-type"), "application/pdf")
        self.assertIn(f"HarmLock_Report_{report_data['report_number']}.pdf", headers.get("content-disposition", ""))
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
        self.assertGreater(len(pdf_bytes), 2000)
        # Verify multi-page PDF actually spans multiple pages
        self.assertGreaterEqual(pdf_bytes.count(b"/Type /Page\n") + pdf_bytes.count(b"/Type /Page "), 2)

        s, _, raw = call_api("GET", f"/reports/{report_id}", query={"user_id": self.user_a})
        self.assertEqual(parse_json(raw)["pdf_export_status"], "Exported")

        # Simulated PDF failure retains saved draft & records Failed status
        with mock.patch.object(backend_main.SimpleDocTemplate, "build", side_effect=RuntimeError("Boom")):
            s, _, raw = call_api("GET", f"/reports/{report_id}/pdf", query={"user_id": self.user_a})
            self.assertEqual(s, 500)
            self.assertIn("draft remains saved", parse_json(raw)["detail"].lower())

        s, _, raw = call_api("GET", f"/reports/{report_id}", query={"user_id": self.user_a})
        self.assertEqual(s, 200)
        retained = parse_json(raw)
        self.assertEqual(retained["status"], "Draft")
        self.assertEqual(retained["pdf_export_status"], "Failed")
        self.assertEqual(retained["evidence_count"], 6)


if __name__ == "__main__":
    unittest.main()
