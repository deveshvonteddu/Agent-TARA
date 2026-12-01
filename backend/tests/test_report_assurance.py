"""Verify new report assurance counts without relying on PDF text extraction."""
from app.models.models import Finding
from test_release_workflows import runtime


def test_reports_distinguish_legacy_assurance_and_workflow_states(runtime, monkeypatch):
    from reportlab.platypus import SimpleDocTemplate, Table

    client, headers, sessions = runtime
    fixture = {
        "title": "Historical finding", "description": "Fixture",
        "category": "Vulnerability Intelligence", "severity": "High",
        "detection_method": "Legacy match", "source": "Fixture",
        "recommended_mitigation": "Review advisory", "verification_method": "Legacy",
    }
    with sessions() as db:
        for i, status in enumerate(("Verified resolved", "New", "In progress", "Awaiting verification", "Reopened")):
            db.add(Finding(id=f"report-fixture-{i}", status="Confirmed", remediation_status=status, **fixture))
        db.commit()

    original = SimpleDocTemplate.build
    counts = {}

    def inspect(doc, flowables):
        for table in (item for item in flowables if isinstance(item, Table)):
            for row in table._cellvalues:
                counts[str(row[0])] = str(row[1])
        return original(doc, flowables)

    monkeypatch.setattr(SimpleDocTemplate, "build", inspect)
    assert client.post("/api/reports/generate", headers=headers, json={"format": "PDF"}).status_code == 200
    assert {key: counts[key] for key in ("Verified Remediations", "Recorded completions",
                                        "Remediations in progress", "Awaiting verification", "Reopened")} == {
        "Verified Remediations": "0", "Recorded completions": "1",
        "Remediations in progress": "1", "Awaiting verification": "1", "Reopened": "1",
    }
    export = client.get("/api/reports/export/findings-csv", headers=headers)
    assert "Recorded complete (unverified)" in export.text and "Verified resolved" not in export.text
