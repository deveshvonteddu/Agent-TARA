"""Simulation and assessment API contracts against an isolated database."""
import importlib.util
import random
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.api import simulations
from app.api.assessments import get_current_user_flexible
from app.database.session import Base, get_db
from app.main import app
from app.core.security import create_access_token
from app.models.models import User
from app.models.models import Asset, Finding, RemediationAction
from app.simulations.engine import SimulationEngine

SIM = "/api/simulations"


@pytest.fixture
def system(tmp_path, monkeypatch):
    sql = create_engine(f"sqlite:///{(tmp_path / 'simulation.db').as_posix()}")
    Base.metadata.create_all(sql)
    sessions = sessionmaker(bind=sql, autoflush=False)
    with sessions() as db:
        db.add(User(username="tester", email="sim@example.invalid", hashed_password="unused", role="Administrator"))
        for asset_id, domain in (("W-A", "Water"), ("E-B", "Electricity")):
            db.add(Asset(id=asset_id, name=asset_id, domain=domain, asset_type="Sensor",
                         manufacturer="Fixture", product_model="Fixture", software_version="1.0"))
        db.commit()

    def test_db():
        with sessions() as db:
            yield db

    def database_snapshot():
        with sql.connect() as connection:
            return {
                table.name: connection.execute(select(table).order_by(*table.primary_key.columns)).all()
                for table in Base.metadata.sorted_tables
            }

    engine = SimulationEngine()
    monkeypatch.setitem(app.dependency_overrides, get_db, test_db)
    monkeypatch.setitem(app.dependency_overrides, get_current_user_flexible, lambda: SimpleNamespace(username="tester"))
    monkeypatch.setattr(simulations, "simulation_engine", engine)
    headers = {"Authorization": "Bearer " + create_access_token({"sub": "tester"})}
    yield TestClient(app, headers=headers), engine, sessions, database_snapshot
    sql.dispose()


def engine_snapshot(engine):
    return (
        engine.snapshot(), deepcopy(engine.water_state), deepcopy(engine.electricity_state),
        engine.step_counter, random.getstate(),
    )


def test_status_reads_leave_state_database_and_random_generator_unchanged(system):
    client, engine, _, database_snapshot = system
    initial_db = database_snapshot()
    initial = engine_snapshot(engine)
    assert initial[0]["step"] == 0
    for url in (SIM + "/state", SIM + "/scenarios"):
        first = client.get(url)
        second = client.get(url)
        assert first.status_code == second.status_code == 200
        assert first.json() == second.json()
        assert engine_snapshot(engine) == initial
        assert database_snapshot() == initial_db


def test_explicit_steps_pause_reset_and_domain_isolation(system, monkeypatch):
    client, engine, _, database_snapshot = system
    original_db = database_snapshot()
    electricity = deepcopy(engine.electricity_state)
    draws = []

    def deterministic_gauss(mean, sigma):
        draws.append((mean, sigma))
        return 0

    monkeypatch.setattr(random, "gauss", deterministic_gauss)
    def control(action, **fields):
        response = client.post(SIM + "/control", json={"action": action, **fields})
        assert response.status_code == 200, response.text
        return response.json()

    assert client.post(SIM + "/select/nominal_water").json()["step"] == 0
    assert control("pause")["is_running"] is False
    assert control("pause")["step"] == 0
    for tick in range(1, 4):
        advanced = client.post(SIM + "/step").json()
        assert advanced["step"] == tick
        assert client.get(SIM + "/state").json() == advanced
        assert advanced["is_running"] is False
        assert engine.electricity_state == electricity
    assert len(draws) == engine.step_counter == 3
    reset = control("reset")
    assert reset["step"] == 0 and reset["state"]["water_level_m"] == 3.2
    assert reset["is_running"] is False
    assert control("resume")["is_running"] is True
    assert control("close_valve")["state"]["flow_rate_lps"] == 0
    assert control("throttle_pump", value=0)["state"]["pump_rpm"] == 0
    water = deepcopy(engine.water_state)
    selected = client.post(SIM + "/select/nominal_electricity").json()
    assert selected["domain"] == "electricity" and selected["step"] == 0
    assert control("trip_breaker")["step"] == 0
    assert client.get(SIM + "/state").json()["state"]["active_power_kw"] == 0
    assert control("reset")["step"] == 0 and engine.water_state == water
    assert len(draws) == engine.step_counter == 3
    assert database_snapshot() == original_db


def test_rejected_simulation_commands_do_not_mutate_anything(system):
    client, engine, _, database_snapshot = system
    before = engine_snapshot(engine), database_snapshot()
    for endpoint, body in (
        ("/control", {"action": "unknown"}),
        ("/control", {"action": "trip_breaker"}),
        ("/control", {"action": "throttle_pump", "value": -1}),
        ("/control", {"action": "pause", "asset_id": "W-A"}),
        ("/step", {"asset_id": "missing"}),
    ):
        assert client.post(SIM + endpoint, json=body).status_code == 422
    for asset_id in ("", "missing", "W-A", "E-B"):
        assert client.get(SIM + "/state", params={"asset_id": asset_id}).status_code == 422
    assert client.post(SIM + "/select/missing").status_code == 404
    assert (engine_snapshot(engine), database_snapshot()) == before


def test_assessment_rejects_unknown_empty_deleted_and_conflicting_ids(system):
    client, _, sessions, database_snapshot = system
    url = "/api/assessments/run"
    with sessions() as db:
        db.delete(db.get(Asset, "E-B"))
        db.commit()
    baseline = database_snapshot()
    for asset_id in ("unknown", "E-B"):
        assert client.post(url, params={"asset_id": asset_id}).status_code == 404
    for invalid in ("", " ", None, [], 123):
        assert client.post(url, json={"asset_id": invalid}).status_code == 422
    assert client.post(url, params={"asset_id": ""}).status_code == 422
    assert client.post(url, params={"asset_id": "W-A"}, json={"asset_id": "E-B"}).status_code == 422
    assert database_snapshot() == baseline
    good = client.post(url, params={"asset_id": "W-A"})
    assert good.status_code == 200 and good.json()["target_asset_id"] == "W-A"
    assert client.post(url).status_code == 200


def test_targeted_assessment_does_not_create_other_assets_remediation_findings(system):
    client, _, sessions, _ = system
    with sessions() as db:
        db.add(Finding(id="existing", title="Fixture", category="Configuration", severity="Low",
                       description="Fixture", asset_id="E-B", detection_method="Fixture", source="Fixture",
                       recommended_mitigation="Fixture", verification_method="Fixture"))
        db.add(RemediationAction(id="old", finding_id="existing", action_type="Review",
                                 description="Fixture", status="In progress",
                                 initiated_at=datetime.now(timezone.utc) - timedelta(days=20)))
        db.commit()
    assert client.post("/api/assessments/run", params={"asset_id": "W-A"}).status_code == 200
    with sessions() as db:
        assert db.get(Finding, "FND-REM-OVERDUE-old") is None
    assert client.post("/api/assessments/run", params={"asset_id": "E-B"}).status_code == 200
    with sessions() as db:
        assert db.get(Finding, "FND-REM-OVERDUE-old").asset_id == "E-B"


def test_overlapping_step_requests_are_serialized(system, monkeypatch):
    client, engine, _, database_snapshot = system
    entered, release, second_attempt = Event(), Event(), Event()
    original = engine._update_water_physics
    original_step = engine.step
    baseline = database_snapshot()

    def delayed_physics(step):
        if step == 1:
            entered.set()
            assert release.wait(5)
        original(step)

    def track_step():
        if entered.is_set():
            second_attempt.set()
        return original_step()

    monkeypatch.setattr(engine, "_update_water_physics", delayed_physics)
    monkeypatch.setattr(engine, "step", track_step)
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(client.post, SIM + "/step")
        try:
            assert entered.wait(5)
            second = pool.submit(client.post, SIM + "/step")
            assert second_attempt.wait(5)
        finally:
            release.set()
        assert first.result(timeout=5).json()["step"] == 1
        assert second.result(timeout=5).json()["step"] == 2
    assert engine.step_counter == 2
    assert client.get(SIM + "/state").json()["step"] == 2
    assert database_snapshot() == baseline
    assert SimulationEngine().snapshot()["step"] == 0


def test_standalone_read_and_lifecycle():
    path = Path(__file__).resolve().parents[2] / "simulation-lab/app/main.py"
    spec = importlib.util.spec_from_file_location("tara_simulation_lab", path)
    lab = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lab)
    client = TestClient(lab.app)
    initial = deepcopy(lab.simulation_state)
    rng = random.getstate()
    assert client.get("/").status_code == 200
    assert client.get("/api/state").json() == client.get("/api/state").json()
    assert lab.simulation_state == initial and random.getstate() == rng
    assert client.post("/api/scenario/select", json={"scenario": "missing"}).status_code == 404
    assert lab.simulation_state == initial
    assert client.post("/api/step").json()["step"] == 1
    assert client.post("/api/remediation/toggle").json()["step"] == 1
    assert client.post("/api/scenario/select", json={"scenario": "nominal_water"}).json()["step"] == 0
