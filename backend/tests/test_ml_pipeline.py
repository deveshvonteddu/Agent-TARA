"""Regression checks for chronological training and the public inference contract."""
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api import models
from app.database.session import Base, get_db
from app.core.security import create_access_token
from app.models.models import User
from app.main import app
from app.ml.anomaly_detection import IsolationForestAnomalyDetector
from app.ml.data_validation import DataValidationError, DataValidator
from app.ml.inference import LAYERED_MODE, MLInferenceService
from app.ml.model_registry import ModelRegistry
from app.ml.preprocessing import Preprocessor

ROOT = Path(__file__).resolve().parents[2]
DATASETS = {
    "water": ("batadal_water_clean.csv", "Chemical_Overdose", "Replay_Attack"),
    "electricity": ("electricity_telemetry_clean.csv", None, "Thermal_Overload"),
}


@pytest.mark.parametrize("domain", DATASETS)
def test_chronology_feature_schema_and_artifact_manifest(domain):
    filename, unseen_validation, unseen_test = DATASETS[domain]
    path = ROOT / "data/processed" / filename
    frame, _ = DataValidator.validate_dataset(pd.read_csv(path), domain)
    train, validation, test = Preprocessor().chronological_split(frame)
    assert [(s.index[0], s.index[-1]) for s in (train, validation, test)] == [
        (0, 6131), (6132, 7006), (7007, 8759)
    ]
    assert train.timestamp.iloc[-1] < validation.timestamp.iloc[0] < test.timestamp.iloc[0]
    assert set(validation.attack_type) - set(train.attack_type) == ({unseen_validation} if unseen_validation else set())
    assert set(test.attack_type) - set(train.attack_type) == {unseen_test}

    registry = ModelRegistry()
    manifest = registry.load_all_metadata()
    expected = DataValidator.features_for(domain)
    prep = registry.load_artifact(domain + "_preprocessor", manifest)
    for feature in expected:
        assert prep.feature_means[feature] == pytest.approx(train[feature].mean())
        assert prep.feature_stds[feature] == pytest.approx(train[feature].std())
    np.testing.assert_allclose(prep.scaler.center_, train[expected].median())
    prefix = f"{domain}_"
    for name in ("preprocessor", "isolation_forest", "random_forest", "xgboost"):
        meta = manifest[prefix + name]
        artifact = registry.load_artifact(prefix + name, manifest)
        assert meta["dataset_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
        assert hashlib.sha256((registry.models_dir / meta["artifact_file"]).read_bytes()).hexdigest() == meta["sha256"]
        assert meta["run_id"] == manifest[prefix + "preprocessor"]["run_id"]
        assert meta["features"] == expected
        if name in ("random_forest", "xgboost"):
            assert set(meta["classes"]) == set(artifact.classes_) == set(train.attack_type)
            assert artifact.predict_proba(prep.transform(train.iloc[:3])).shape == (3, len(artifact.classes_))
        elif name == "isolation_forest":
            cutoff = artifact.calibrate(prep.transform(validation), validation.is_anomaly)
            assert cutoff == meta["validation_threshold"]

    # Missing values in a future or earlier row cannot change the training inputs.
    broken = frame.copy()
    broken.loc[0, expected[0]] = np.nan
    with pytest.raises(DataValidationError, match="Non-finite"):
        DataValidator.validate_dataset(broken, domain)
    with pytest.raises(DataValidationError, match="chronological"):
        DataValidator.validate_dataset(frame.iloc[::-1], domain)


@pytest.mark.parametrize("domain", DATASETS)
def test_real_models_and_layered_output(domain):
    frame = pd.read_csv(ROOT / "data/processed" / DATASETS[domain][0]).iloc[:6132]
    registry = ModelRegistry()
    service = MLInferenceService(registry)
    prep = registry.load_artifact(f"{domain}_preprocessor")
    iso = registry.load_artifact(f"{domain}_isolation_forest")
    data = prep.transform(frame)
    flags = iso.predict(data)
    normal_idx = np.flatnonzero((flags == 0) & frame.attack_type.eq("Normal"))[0]
    anomaly_idx = np.flatnonzero((flags == 1) & frame.is_anomaly.eq(1))[0]
    for idx, expected in ((normal_idx, False), (anomaly_idx, True)):
        vector = frame.iloc[idx][prep.feature_names].astype(float).tolist()
        result = service.run_inference(domain, vector, "ensemble")
        assert result["is_anomaly"] is expected
        assert result["detector"]["is_anomaly"] is expected
        assert result["model_metadata"]["mode"] == LAYERED_MODE
        assert result["model_metadata"]["models_used"] == [f"{domain}_isolation_forest", f"{domain}_xgboost"]
        assert (result["predicted_threat_type"] != "Normal") is expected
        for name in ("random_forest", "xgboost"):
            direct = service.run_inference(domain, vector, name)
            model = registry.load_artifact(f"{domain}_{name}")
            assert direct["model_metadata"]["models_used"] == [f"{domain}_{name}"]
            assert direct["predicted_threat_type"] == model.predict(data[idx:idx+1])[0]
            assert direct["detector"] is None


def test_no_or_when_real_detector_and_classifier_disagree():
    domain = "electricity"
    registry = ModelRegistry()
    frame = pd.read_csv(ROOT / "data/processed" / DATASETS[domain][0])
    prep = registry.load_artifact(f"{domain}_preprocessor")
    iso = registry.load_artifact(f"{domain}_isolation_forest")
    xgb = registry.load_artifact(f"{domain}_xgboost")
    validation = frame.iloc[6132:7007]
    x = prep.transform(validation)
    disagreements = np.flatnonzero((iso.predict(x) == 0) & (xgb.predict(x) != "Normal"))
    assert len(disagreements) > 0
    vector = validation.iloc[disagreements[0]][prep.feature_names].astype(float).tolist()
    result = MLInferenceService(registry).run_inference(domain, vector)
    assert result["classification"]["label"] != "Normal"
    assert result["is_anomaly"] is False
    assert result["predicted_threat_type"] == "Normal"


@pytest.fixture
def ml_client(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'registry.db').as_posix()}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(User(username="ml-test", email="ml@example.invalid", hashed_password="unused", role="Security Analyst"))
        db.commit()

    def test_db():
        with Session(engine) as db:
            yield db

    monkeypatch.setitem(app.dependency_overrides, get_db, test_db)
    headers = {"Authorization": "Bearer " + create_access_token({"sub": "ml-test"})}
    yield TestClient(app, headers=headers, raise_server_exceptions=False)
    engine.dispose()


def test_model_http_validation_and_identity(tmp_path, monkeypatch, ml_client):
    vector = [52.0, 18.0, 230.0, 232.0, 0.94, 50.0, 1.8, 46.5]
    client = ml_client
    base = "/api/models"
    body = {"domain": "electricity", "features": vector}
    for invalid in (
        {"domain": "invalid"}, {"features": []}, {"features": [1]},
        {"features": vector + [1]}, {"features": [True] + vector[1:]},
        {"features": ["1"] + vector[1:]}, {"features": [None] + vector[1:]},
        {"features": {"unknown": 1}}, {"model_type": "unknown"},
        {"model_type": None}, {"domain": None},
    ):
        assert client.post(base + "/predict", json={**body, **invalid}).status_code == 422
    for value in (float("nan"), float("inf"), float("-inf")):
        req = json.dumps({**body, "features": [value] + vector[1:]})
        assert client.post(base + "/predict", content=req, headers={"content-type": "application/json"}).status_code == 422
    assert client.post(base + "/UNKNOWN/predict", json=body).status_code == 404
    assert client.get(base + "/UNKNOWN/metrics").status_code == 404

    mapping = dict(zip(DataValidator.ELECTRICITY_FEATURES, vector))
    for algorithm in ("isolation_forest", "random_forest", "xgboost"):
        model_id = f"MOD-ELECTRICITY-{algorithm.upper().replace('_', '-')}"
        endpoint = f"{base}/{model_id}/predict"
        res = client.post(endpoint, json={"features": mapping})
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["model_id"] == model_id
        assert data["model_metadata"]["models_used"] == [f"electricity_{algorithm}"]
        assert client.get(f"{base}/{model_id}/metrics").json()["run_id"] == data["model_metadata"]["run_id"]
        assert client.post(endpoint, json={**body, "domain": "water"}).status_code == 422

    manifest = models.registry.load_all_metadata()
    path = tmp_path / "model_registry_metadata.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    missing = ModelRegistry(str(tmp_path))
    monkeypatch.setattr(models, "registry", missing)
    monkeypatch.setattr(models, "inference_service", MLInferenceService(missing))
    failure = client.post(base + "/predict", json=body)
    assert failure.status_code == 503
    assert "Unable to run" in failure.json()["detail"]

def test_registry_list_serializes_active_rows(ml_client):
    client = ml_client
    result = client.get("/api/models")
    assert result.status_code == 200
    rows = result.json()
    assert len(rows) == 6
    assert all(row["status"] == "Research" and row["version"] == "2.1.0" for row in rows)
    assert all(json.loads(row["metrics_json"]) for row in rows)

