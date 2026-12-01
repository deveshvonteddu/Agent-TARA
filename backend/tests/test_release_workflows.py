"""Release workflows exercised through the in-process FastAPI transport."""
import csv
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import main
from app.core.security import hash_password
from app.database import session
from app.models.models import Asset, AuditEvent, ReportRecord, User, VerificationResult, WaterTelemetry
from app.services import report_generator

ASSET = {"name": "QA water meter", "asset_type": "Sensor", "domain": "Water",
         "manufacturer": "Fixture", "product_model": "QA-Model"}


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'tara.db').as_posix()}")
    sessions = sessionmaker(bind=engine, autoflush=False)
    monkeypatch.setattr(session, "engine", engine)
    monkeypatch.setattr(session, "SessionLocal", sessions)
    monkeypatch.setattr(main, "SessionLocal", sessions)
    monkeypatch.setattr(report_generator, "__file__", str(tmp_path / "app/services/report_generator.py"))
    with TestClient(main.app) as client:
        with sessions() as db:
            db.add(User(username="qa-user", email="qa@example.invalid", hashed_password=hash_password("qa-pass"),
                        full_name="QA User", role="Administrator", is_active=True))
            db.commit()
        login = client.post("/api/auth/login", json={"username": "qa-user", "password": "qa-pass"})
        assert login.status_code == 200, login.text
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        yield client, headers, sessions
    engine.dispose()


def test_login_cors_and_rejected_mutations(runtime):
    client, headers, sessions = runtime
    assert client.get("/api/auth/me", headers=headers).json()["username"] == "qa-user"
    assert client.post("/api/auth/login", json={"username": "qa-user", "password": "wrong"}).status_code == 401
    with sessions() as db:
        before = db.query(Asset).count(), db.query(AuditEvent).count()
    for bad in ({}, {"Authorization": "Bearer invalid"}):
        assert client.post("/api/assets", headers=bad, json=ASSET).status_code == 401
        assert client.post("/api/assessments/run", headers=bad).status_code == 401
    assert client.post("/api/assets", headers=headers, json={**ASSET, "domain": "Other"}).status_code == 422
    with sessions() as db:
        assert (db.query(Asset).count(), db.query(AuditEvent).count()) == before
    preflight = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "authorization"}
    allowed = client.options("/api/assets", headers={**preflight, "Origin": "http://localhost:5173"})
    assert allowed.status_code == 200 and allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert client.options("/api/assets", headers={**preflight, "Origin": "https://example.invalid"}).status_code == 400


def test_telemetry_to_assessment_risk_report_and_audit(runtime):
    client, headers, sessions = runtime
    a = client.post("/api/assets", headers=headers, json=ASSET).json()
    b = client.post("/api/assets", headers=headers, json={**ASSET, "name": "Other sensor"}).json()
    aid = a["id"]
    assert client.get(f"/api/assets/{aid}", headers=headers).json()["domain"] == "Water"
    sample = {"device_id": aid, "sequence_number": 1, "water_level_cm": 230, "flow_rate_lpm": 25}
    assert client.post("/api/telemetry/water", headers=headers, json={**sample, "timestamp": "invalid"}).status_code == 400
    extreme = ('{"device_id":"' + aid + '","timestamp":"' + datetime.now(timezone.utc).isoformat()
               + '","sequence_number":1,"water_level_cm":1e309,"flow_rate_lpm":25}')
    assert client.post("/api/telemetry/water", content=extreme, headers={**headers, "Content-Type": "application/json"}).status_code == 400
    with sessions() as db:
        assert db.query(WaterTelemetry).filter_by(device_id=aid).count() == 0
    good = client.post("/api/telemetry/water", headers=headers, json={**sample, "timestamp": datetime.now(timezone.utc).isoformat()})
    assert good.status_code == 200, good.text
    rid = good.json()["id"]
    latest = client.get("/api/telemetry/water/latest", headers=headers, params={"device_id": aid}).json()
    assert latest["id"] == rid and latest["water_level_cm"] == 230 and latest["flow_rate_lpm"] == 25
    assessed = client.post("/api/assessments/run", headers=headers, json={"asset_id": aid})
    assert assessed.status_code == 200, assessed.text
    findings = client.get("/api/findings", headers=headers, params={"asset_id": aid}).json()
    f = next(f for f in findings if f["category"] == "Telemetry Anomaly")
    assert str(rid) in f["evidences"][0]["details"]
    assert client.get(f"/api/risk/{f['id']}", headers=headers).json()["total_risk_score"] == f["risk_score"]
    assert not client.get("/api/findings", headers=headers, params={"asset_id": b["id"]}).json()
    assert client.post("/api/assessments/run", headers=headers, json={"asset_id": "unknown"}).status_code == 404
    assert client.get("/api/dashboard/summary", headers=headers).status_code == 200
    assert client.get("/api/dashboard/trends", headers=headers).status_code == 200
    assert client.get("/api/telemetry/electricity", headers=headers).status_code == 200
    assert client.get("/api/telemetry/electricity/consumption-summary", headers=headers).status_code == 200
    assert client.post("/api/reports/generate", headers=headers, json={"format": "XLSX"}).status_code == 422
    for _ in range(2):
        report = client.post("/api/reports/generate", headers=headers, json={"format": "PDF"})
        assert report.status_code == 200, report.text
    with sessions() as db:
        rows = db.query(ReportRecord).all()
        assert len(rows) == 2 and rows[0].id != rows[1].id
        for row in rows:
            assert Path(row.file_path).read_bytes().startswith(b"%PDF")
            assert client.get(f"/api/reports/{row.id}/download", headers=headers).content.startswith(b"%PDF")
    exported = client.get("/api/reports/export/findings-csv", headers=headers)
    assert any(f["id"] in row for row in csv.reader(StringIO(exported.text)))
    events = client.get("/api/audit/events", headers=headers).json()
    assert {"AUTH_LOGIN_SUCCESS", "ASSET_CREATED", "ASSESSMENT_SUITE_RUN", "REPORT_GENERATED"} <= {event["event_type"] for event in events}
    assert client.post("/api/audit/verify", headers=headers).json()["is_valid"] is True


def test_candidate_cve_and_evidence_based_remediation(runtime):
    client, headers, sessions = runtime
    assert client.post("/api/assessments/run", headers=headers).status_code == 200
    cve = next(f for f in client.get("/api/findings", headers=headers).json() if f["category"] == "Vulnerability Intelligence")
    assert cve["status"] == "Suspected"
    verify = {"verified_by": "untrusted display name"}
    assert client.post(f"/api/remediations/{cve['id']}/verify", headers=headers, json=verify).status_code == 409
    with sessions() as db:
        assert db.query(VerificationResult).count() == 0

    bad = client.post("/api/assets", headers=headers, json={**ASSET, "manufacturer": "Unknown", "network_zone": "Unassigned"}).json()
    aid = bad["id"]
    assert client.post("/api/assessments/run", headers=headers, json={"asset_id": aid}).status_code == 200
    url = f"/api/remediations/FND-METADATA-{aid}"
    assert client.post(url + "/start", headers=headers, json={"operator": "qa-user"}).status_code == 404
    approve = {"approved_by": "qa-user"}
    assert client.post(url + "/approve", headers=headers, json=approve).status_code == 200
    assert client.post(url + "/approve", headers=headers, json=approve).status_code == 409
    assert client.post(url + "/start", headers=headers, json={"operator": "qa-user"}).status_code == 200
    assert client.post(url + "/start", headers=headers, json={"operator": "qa-user"}).status_code == 409
    failed = client.post(url + "/verify", headers=headers, json=verify).json()
    assert failed["verification_passed"] is False and failed["new_status"] == "Reopened"
    assert client.put(f"/api/assets/{aid}", headers=headers, json={"manufacturer": "Fixture", "network_zone": "Control Zone (L2)"}).status_code == 200
    passed = client.post(url + "/verify", headers=headers, json=verify).json()
    assert passed["verification_passed"] is True and passed["new_status"] == "Verified resolved"
    assert client.get(f"/api/findings/FND-METADATA-{aid}", headers=headers).json()["assurance_status"] == "Verified"
    events = client.get("/api/audit/events", headers=headers).json()
    assert {"REMEDIATION_APPROVED", "REMEDIATION_INITIATED", "REMEDIATION_VERIFIED"} <= {event["event_type"] for event in events}
    import json
    remediation_events = sorted(
        (event for event in events if event["event_type"].startswith("REMEDIATION_")),
        key=lambda event: event["sequence"],
    )
    assert [event["event_type"] for event in remediation_events] == [
        "REMEDIATION_APPROVED", "REMEDIATION_INITIATED", "REMEDIATION_VERIFIED", "REMEDIATION_VERIFIED"
    ]
    assert all(event["actor"] == "qa-user" for event in remediation_events)
    failed_event, passed_event = [json.loads(event["details_json"]) for event in remediation_events[-2:]]
    assert (failed_event["previous_state"], failed_event["resulting_state"], failed_event["passed"]) == ("In progress", "Reopened", False)
    assert (passed_event["previous_state"], passed_event["resulting_state"], passed_event["passed"]) == ("Reopened", "Verified resolved", True)
    assert passed_event["verification_method"] == "TARA inventory metadata recheck"
    assert passed_event["verified_by"] == "qa-user"
    assert client.post("/api/audit/verify", headers=headers).json()["is_valid"] is True


def test_assistant_offline_integrations_and_logout(runtime):
    client, headers, _ = runtime
    assert client.get("/api/assistant/status", headers=headers).status_code == 200
    answer = client.post("/api/assistant/chat", headers=headers, json={"prompt": "How many assets are registered?"})
    assert answer.status_code == 200
    assert answer.json()["response"]
    assert client.get("/api/integrations/status", headers=headers).status_code == 200
    assert client.post("/api/integrations/database/test", headers=headers).json()["success"] is True
    assert client.post("/api/auth/logout", headers=headers).status_code == 200

def test_report_renderer_failure_is_not_published(runtime, monkeypatch):
    from reportlab.platypus import SimpleDocTemplate

    client, headers, sessions = runtime

    def fail_render(self, elements):
        Path(self.filename).write_text("partial output")
        raise RuntimeError("private renderer details")

    monkeypatch.setattr(SimpleDocTemplate, "build", fail_render)
    response = client.post("/api/reports/generate", headers=headers, json={"format": "PDF"})
    assert response.status_code == 500 and response.json()["detail"] == "Could not render the PDF report."
    with sessions() as db:
        assert db.query(ReportRecord).count() == 0
        assert db.query(AuditEvent).filter_by(event_type="REPORT_GENERATED").count() == 0
    assert not list(Path(report_generator.__file__).resolve().parents[2].glob("reports_generated/*.pdf"))

