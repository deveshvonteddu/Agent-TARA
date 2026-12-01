import datetime
import json
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

from app.core.security import create_access_token
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import main
from app.database import session
from app.ml.data_validation import DataValidator
from app.ml.model_registry import ModelRegistry
from app.models.models import ElectricityTelemetry, Finding, FindingEvidence, User, WaterTelemetry

def test_assessment_attributes_exact_reading_and_skips_missing_channels(tmp_path, monkeypatch):
    test_engine = create_engine(f"sqlite:///{(tmp_path / 'tara.db').as_posix()}")
    test_sessions = sessionmaker(bind=test_engine, autoflush=False)
    monkeypatch.setattr(session, "engine", test_engine)
    monkeypatch.setattr(session, "SessionLocal", test_sessions)
    monkeypatch.setattr(main, "SessionLocal", test_sessions)

    r = ModelRegistry()
    p = r.load_artifact("electricity_preprocessor")
    iso = r.load_artifact("electricity_isolation_forest")
    sample = pd.read_csv(Path(__file__).resolve().parents[2] / "data/processed/electricity_telemetry_clean.csv")
    scores = iso.score(p.transform(sample))
    measured = sample.loc[scores.argmax(), DataValidator.ELECTRICITY_FEATURES].tolist()
    assert scores.max() > 0.60
    now = datetime.datetime.now(datetime.timezone.utc)

    with TestClient(main.app) as client:
        with test_sessions() as db:
            user = db.query(User).first()
            headers = {"Authorization": "Bearer " + create_access_token({"sub": user.username})}
        asset_ids = {}
        for name, domain in [("water-a", "Water"), ("water-b", "Water"),
                             ("elec-a", "Electricity"), ("elec-b", "Electricity"),
                             ("elec-c", "Electricity")]:
            response = client.post("/api/assets", headers=headers, json={
                "name": name, "asset_type": "Sensor" if domain == "Water" else "Electricity Meter",
                "domain": domain, "manufacturer": "QA", "product_model": "QA",
            })
            assert response.status_code == 200, response.text
            asset_ids[name] = response.json()["id"]

        def upload(asset, timestamp, values, columns, auth=True):
            csv = "timestamp," + ",".join(columns) + "\n" + timestamp.isoformat() + "," + ",".join(map(str, values))
            return client.post("/api/datasets/electricity/upload",
                headers=headers if auth else {}, data={"asset_id": asset},
                files={"file": ("meter.csv", csv, "text/csv")})

        features = DataValidator.ELECTRICITY_FEATURES
        assert upload(asset_ids["elec-a"], now, measured, features, auth=False).status_code == 401
        assert upload("missing", now, measured, features).status_code == 404
        assert upload(asset_ids["water-a"], now, measured, features).status_code == 400
        first_upload = upload(asset_ids["elec-a"], now, measured, features)
        assert first_upload.status_code == 200, first_upload.text
        assert upload(asset_ids["elec-b"], now + datetime.timedelta(seconds=1), [0, 0], features[:2]).status_code == 200

        with test_sessions() as db:
            db.add_all([
                WaterTelemetry(device_id=asset_ids["water-a"], timestamp=now,
                    sequence_number=1, water_level_cm=8, flow_rate_lpm=6, anomaly_flag=True),
                WaterTelemetry(device_id=asset_ids["water-b"], timestamp=now + datetime.timedelta(seconds=1),
                    sequence_number=2, water_level_cm=100, flow_rate_lpm=30, anomaly_flag=True),
                ElectricityTelemetry(timestamp=now + datetime.timedelta(seconds=2), global_active_power=200),
            ])
            db.commit()
            water_id = db.query(WaterTelemetry).filter_by(device_id=asset_ids["water-a"]).one().id
            elec_id = db.query(ElectricityTelemetry).filter_by(asset_id=asset_ids["elec-a"]).one().id

        def assess(name):
            res = client.post("/api/assessments/run", headers=headers, json={"asset_id": asset_ids[name]})
            assert res.status_code == 200, res.text
            return res.json()["telemetry_checks"][0]

        water = assess("water-a")
        assert water["record_id"] == water_id
        assert water["status"] == "missing_features" and len(water["missing_features"]) == 24
        assert water["measured_features"] == {"L_T1": 0.08, "F_PU1": 0.1}
        assert assess("elec-c")["status"] == "no_attributed_telemetry"
        incomplete = assess("elec-b")
        assert incomplete["status"] == "missing_features"
        assert len(incomplete["missing_features"]) == 6 and incomplete["measured_features"][features[1]] == 0
        complete = assess("elec-a")
        assert complete["status"] == "evaluated" and complete["record_id"] == elec_id
        assert assess("elec-a") == complete

        rows = client.get("/api/telemetry/electricity", headers=headers, params={"asset_id": asset_ids["elec-a"]}).json()
        assert [r["id"] for r in rows] == [elec_id]
        with test_sessions() as db:
            for asset_name, record_id, category in [
                ("water-a", water_id, "Telemetry Anomaly"), ("elec-a", elec_id, "Anomaly")
            ]:
                row = db.query(Finding).filter_by(asset_id=asset_ids[asset_name], category=category).one()
                evidence = db.query(FindingEvidence).filter_by(finding_id=row.id).one()
                assert json.loads(evidence.raw_payload)["record_id"] == record_id
                assert json.loads(evidence.raw_payload)["asset_id"] == asset_ids[asset_name]
            assert not db.query(Finding).filter(
                Finding.asset_id.in_([asset_ids["elec-b"], asset_ids["elec-c"]]), Finding.category == "Anomaly"
            ).count()


        assert client.delete("/api/assets/" + asset_ids["elec-a"], headers=headers).status_code == 200
        with test_sessions() as db:
            assert db.get(ElectricityTelemetry, elec_id).asset_id is None

    test_engine.dispose()
