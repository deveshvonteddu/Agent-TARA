"""Release-blocker checks through the production route dependencies."""
import datetime as dt
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app import main
from app.api.access_policy import POLICY
from app.core.config import DEV_ADMIN_PASSWORD, DEV_JWT_SECRET, Settings, settings
from app.core.security import compute_hmac_sha256, create_access_token, hash_password
from app.database.session import Base, get_db
from app.models.models import Finding, User, VerificationResult

PASSWORD = "independent test account password"
ROLES = {"admin-test": "Administrator", "analyst": "Security Analyst",
         "operator": "OT Operator", "viewer": "Read-Only Viewer"}


@pytest.fixture(scope="module")
def accounts(tmp_path_factory):
    path = tmp_path_factory.mktemp("auth") / "auth.db"
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False)
    hashed = hash_password(PASSWORD)
    with sessions() as db:
        for username, role in ROLES.items():
            db.add(User(username=username, email=f"{username}@example.invalid", hashed_password=hashed, role=role))
        db.commit()
    yield engine, sessions
    engine.dispose()


@pytest.fixture
def access(accounts, monkeypatch):
    engine, sessions = accounts

    def test_db():
        with sessions() as db:
            yield db

    def snapshot():
        with engine.connect() as connection:
            return {table.name: connection.execute(select(table).order_by(*table.primary_key.columns)).all()
                    for table in Base.metadata.sorted_tables}

    monkeypatch.setitem(main.app.dependency_overrides, get_db, test_db)
    async_client = httpx.AsyncClient
    upstream = httpx.MockTransport(lambda req: httpx.Response(503, request=req))
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: async_client(transport=upstream, **kwargs))
    client = TestClient(main.app, raise_server_exceptions=False)
    headers = {name: {"Authorization": "Bearer " + create_access_token({"sub": name})} for name in ROLES}
    return SimpleNamespace(client=client, headers=headers, sessions=sessions, snapshot=snapshot)


@pytest.mark.parametrize("method,route,roles", [
    ("GET", "/dashboard/summary", ("viewer", "analyst", "operator")),
    ("GET", "/assets", ("viewer", "analyst", "operator")),
    ("POST", "/assets", ()),
    ("PUT", "/assets/{asset_id}", ()),
    ("DELETE", "/assets/{asset_id}", ()),
    ("POST", "/assets/import/csv", ()),
    ("GET", "/telemetry/water", ("viewer", "analyst", "operator")),
    ("GET", "/telemetry/electricity", ("viewer", "analyst", "operator")),
    ("POST", "/telemetry/water", ("operator",)),
    ("POST", "/telemetry/water/sync-external", ("operator",)),
    ("POST", "/datasets/electricity/upload", ("operator",)),
    ("POST", "/assessments/run", ("analyst",)),
    ("GET", "/findings", ("viewer", "analyst", "operator")),
    ("GET", "/risk/summary", ("viewer", "analyst", "operator")),
    ("GET", "/remediations", ("viewer", "analyst", "operator")),
    ("POST", "/remediations/{finding_id}/approve", ("operator",)),
    ("POST", "/remediations/{finding_id}/start", ("operator",)),
    ("POST", "/remediations/{finding_id}/verify", ("operator",)),
    ("POST", "/remediations/{finding_id}/complete", ("operator",)),
    ("GET", "/reports", ("viewer", "analyst", "operator")),
    ("GET", "/reports/{report_id}/download", ("viewer", "analyst", "operator")),
    ("POST", "/reports/generate", ("analyst",)),
    ("GET", "/reports/export/findings-csv", ("analyst",)),
    ("GET", "/audit/events", ("viewer", "analyst", "operator")),
    ("POST", "/audit/verify", ()),
    ("GET", "/models", ("viewer", "analyst", "operator")),
    ("GET", "/models/registry/metadata", ("viewer", "analyst", "operator")),
    ("POST", "/models/predict", ("analyst", "operator")),
    ("GET", "/intelligence/cves", ("analyst",)),
    ("GET", "/intelligence/cves/{cve_id}", ("analyst",)),
    ("GET", "/intelligence/cisa/status", ("viewer", "analyst", "operator")),
    ("POST", "/intelligence/cisa/sync", ()),
    ("GET", "/integrations/status", ("viewer", "analyst", "operator")),
    ("POST", "/integrations/{integration_id}/test", ()),
    ("GET", "/simulations/state", ("viewer", "analyst", "operator")),
    ("POST", "/simulations/select/{scenario_id}", ("operator",)),
    ("POST", "/simulations/step", ("operator",)),
    ("POST", "/simulations/control", ("operator",)),
    ("GET", "/assistant/status", ("viewer", "analyst", "operator")),
    ("POST", "/assistant/chat", ("analyst", "operator")),
    ("GET", "/dashboard/trends", ("viewer", "analyst", "operator")),
    ("GET", "/assets/{asset_id}", ("viewer", "analyst", "operator")),
    ("GET", "/findings/{finding_id}", ("viewer", "analyst", "operator")),
    ("GET", "/risk/{finding_id}", ("viewer", "analyst", "operator")),
    ("GET", "/telemetry/water/status", ("viewer", "analyst", "operator")),
    ("GET", "/telemetry/water/latest", ("viewer", "analyst", "operator")),
    ("GET", "/telemetry/electricity/grid-live", ("viewer", "analyst", "operator")),
    ("GET", "/telemetry/electricity/consumption-summary", ("viewer", "analyst", "operator")),
    ("GET", "/intelligence/cisa/list", ("viewer", "analyst", "operator")),
    ("GET", "/intelligence/search", ("analyst",)),
    ("GET", "/models/{model_id}/metrics", ("viewer", "analyst", "operator")),
    ("POST", "/models/{model_id}/predict", ("analyst", "operator")),
    ("GET", "/simulations/scenarios", ("viewer", "analyst", "operator")),
])
def test_role_permissions_and_denied_requests_are_side_effect_free(access, method, route, roles):
    params = dict(asset_id="missing", finding_id="missing", report_id="missing",
                  cve_id="CVE-2099-9999", model_id="missing", integration_id="missing", scenario_id="missing")
    url = "/api" + route.format(**params)
    data = {}
    if method in {"POST", "PUT"}:
        data["json"] = {"asset_id": "missing"} if route == "/assessments/run" else {}
    before = access.snapshot()
    assert access.client.request(method, url, **data).status_code == 401
    for user in ROLES.keys() - {"admin-test", *roles}:
        assert access.client.request(method, url, headers=access.headers[user], **data).status_code == 403
    assert access.snapshot() == before

    if method == "GET" and "viewer" in roles:
        assert access.client.request(method, url, headers=access.headers["viewer"], **data).status_code in (200, 404, 503)
        assert access.snapshot() == before
    for user in {"admin-test", *roles}:
        response = access.client.request(method, url, headers=access.headers[user], **data)
        assert response.status_code in (200, 400, 404, 409, 422, 502, 503), response.text


def test_policy_classifies_every_operational_route(access):
    paths = access.client.get("/openapi.json").json()["paths"]
    actual = {(method.upper(), path.removeprefix("/api"))
              for path, methods in paths.items() if path.startswith("/api/")
              and not path.startswith("/api/auth/") and path != "/api/health"
              for method in methods}
    assert set(POLICY) == actual
    assert access.client.get("/api/auth/me").status_code == 401
    assert access.client.get("/api/auth/me", headers=access.headers["viewer"]).status_code == 200
    assert access.client.get("/api/health").status_code == 200


def test_water_gateway_signed_request_is_a_distinct_credential(access):
    reading = dict(device_id="signed-fixture", timestamp=dt.datetime.now(dt.timezone.utc).isoformat(),
                   sequence_number=1, water_level_cm=75, flow_rate_lpm=20)
    url = "/api/telemetry/water"
    before = access.snapshot()
    assert access.client.post(url, json=reading).status_code == 401
    assert access.client.post(url, json={**reading, "signature": "invalid"}).status_code == 401
    assert access.snapshot() == before
    text = f"{reading['device_id']}|{reading['timestamp']}|1|75.00|20.00"
    reading["signature"] = compute_hmac_sha256(settings.TELEMETRY_HMAC_SECRET, text)
    assert access.client.post(url, headers=access.headers["viewer"], json=reading).status_code == 403
    assert access.client.post(url, json=reading).status_code == 200


def test_logout_revokes_one_token_and_allows_independent_sessions(access):
    credentials = {"username": "operator", "password": PASSWORD}

    def login():
        response = access.client.post("/api/auth/login", json=credentials)
        assert response.status_code == 200, response.text
        return {"Authorization": "Bearer " + response.json()["access_token"]}

    a, b = login(), login()
    assert a != b
    assert access.client.get("/api/auth/me", headers=a).status_code == 200
    assert access.client.post("/api/auth/logout", headers=a).status_code == 200
    assert access.client.get("/api/assets", headers=a).status_code == 401
    assert access.client.post("/api/auth/logout", headers=a).status_code == 401
    assert access.client.get("/api/auth/me", headers=b).status_code == 200
    assert access.client.get("/api/auth/me", headers=login()).status_code == 200
    expired = create_access_token({"sub": "operator"}, expires_delta=dt.timedelta(seconds=-1))
    for token in ("invalid", expired):
        assert access.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_production_config_rejects_shipped_defaults_without_disclosing_secrets():
    with pytest.raises(ValidationError) as failure:
        Settings(ENVIRONMENT="production", SECRET_KEY=DEV_JWT_SECRET, DEBUG=True)
    assert DEV_JWT_SECRET not in str(failure.value)
    valid = dict(ENVIRONMENT="production", DEBUG=False, SECRET_KEY="x" * 40,
                 TELEMETRY_HMAC_SECRET="y" * 40)
    with pytest.raises(ValidationError, match="ADMIN_BOOTSTRAP_PASSWORD"):
        Settings(**valid, ADMIN_BOOTSTRAP_PASSWORD=DEV_ADMIN_PASSWORD)
    assert Settings(**valid).ENVIRONMENT == "production"


def test_production_bootstrap_refuses_missing_and_legacy_credentials(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'production.db').as_posix()}")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine)
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "ADMIN_BOOTSTRAP_PASSWORD", "")
    with sessions() as db:
        with pytest.raises(RuntimeError, match="ADMIN_BOOTSTRAP_PASSWORD"):
            main.seed_initial_data(db)
        db.add(User(username="admin", email="dev@example.invalid",
                    hashed_password=hash_password(DEV_ADMIN_PASSWORD), role="Administrator"))
        db.commit()
        with pytest.raises(RuntimeError, match="Rotate"):
            main.seed_initial_data(db)
        monkeypatch.setattr(settings, "ADMIN_BOOTSTRAP_PASSWORD", "new controlled fixture password")
        db.delete(db.query(User).one())
        db.commit()
        main.seed_initial_data(db)
        assert db.query(User).count() == 1
    engine.dispose()


def test_historical_cve_is_preserved_and_completion_is_not_verification(access):
    with access.sessions() as db:
        db.add(Finding(id="legacy-cve", title="Historical candidate", description="Historical data",
                       category="Vulnerability Intelligence", severity="High", detection_method="Legacy text match",
                       source="Fixture", status="Confirmed", remediation_status="Verified resolved",
                       recommended_mitigation="Review vendor advisory", verification_method="Legacy verification"))
        db.commit()
    h = access.headers["operator"]
    endpoint = "/api/findings/legacy-cve"
    view = access.client.get(endpoint, headers=h).json()
    assert view["historical_confirmation_unverified"]
    assert view["status"] == "Suspected" and view["recorded_status"] == "Confirmed"
    assert view["remediation_status"] == "Recorded complete (unverified)"
    assert view["assurance_status"] == "Unsupported"
    confirmed = access.client.get("/api/findings", params={"status_filter": "Confirmed"}, headers=h).json()
    assert all(row["id"] != "legacy-cve" for row in confirmed)
    verified = access.client.get("/api/findings", params={"remediation_status": "Verified resolved"}, headers=h).json()
    assert all(row["id"] != "legacy-cve" for row in verified)
    with access.sessions() as db:
        assert db.get(Finding, "legacy-cve").remediation_status == "Verified resolved"
    path = "/api/remediations/legacy-cve"
    assert access.client.post(path + "/approve", headers=h, json={"approved_by": "untrusted"}).status_code == 200
    assert access.client.post(path + "/start", headers=h, json={"operator": "untrusted"}).status_code == 200
    assert access.client.post(path + "/complete", headers=h).json()["new_status"] == "Recorded complete"
    assert access.client.post(path + "/verify", headers=h, json={"verified_by": "untrusted"}).status_code == 409
    assert access.client.get(endpoint, headers=h).json()["assurance_status"] == "Unsupported"
    with access.sessions() as db:
        assert db.query(VerificationResult).filter_by(finding_id="legacy-cve").count() == 0
