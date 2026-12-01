import pytest
import numpy as np
import pandas as pd

from app.ml.data_validation import DataValidator, DataValidationError
from app.ml.preprocessing import Preprocessor
from app.ml.anomaly_detection import IsolationForestAnomalyDetector
from app.ml.random_forest import RandomForestThreatClassifier
from app.ml.xgboost_model import XGBoostThreatClassifier
from app.ml.evaluation import ModelEvaluator
from app.ml.explanations import FeatureExplainer
from app.ml.inference import MLInferenceService

def test_data_validator_bounds_and_padding():
    # Valid vector
    vec = [3.2, 25.0]
    padded = DataValidator.validate_feature_vector(vec, expected_dim=26, domain="water")
    assert len(padded) == 26
    assert padded[0] == 3.2
    assert padded[1] == 25.0
    assert padded[2] == 0.0

    # Empty raises DataValidationError
    with pytest.raises(DataValidationError):
        DataValidator.validate_feature_vector([], expected_dim=8, domain="electricity")

def test_preprocessor_chronological_split():
    df = pd.DataFrame({
        "timestamp": pd.date_range("2025-01-01", periods=100, freq="h"),
        "val": np.arange(100)
    })
    prep = Preprocessor()
    train_df, val_df, test_df = prep.chronological_split(df, train_ratio=0.70, val_ratio=0.10)
    
    assert len(train_df) == 70
    assert len(val_df) == 10
    assert len(test_df) == 20
    # Ensure chronological order
    assert train_df["val"].iloc[-1] < val_df["val"].iloc[0]
    assert val_df["val"].iloc[-1] < test_df["val"].iloc[0]

def test_isolation_forest_detector():
    np.random.seed(42)
    X_train = np.random.normal(loc=0.0, scale=1.0, size=(200, 5))
    iso = IsolationForestAnomalyDetector(n_estimators=50, contamination=0.05, random_state=42)
    iso.fit(X_train)

    X_test = np.array([[0.1, -0.2, 0.0, 0.3, -0.1], [15.0, 20.0, -18.0, 25.0, 19.0]])
    preds = iso.predict(X_test)
    scores = iso.score(X_test)

    assert preds[0] == 0 # Normal
    assert preds[1] == 1 # Anomaly
    assert 0.0 <= scores[0] <= 1.0
    assert 0.0 <= scores[1] <= 1.0
    assert scores[1] > scores[0]

def test_random_forest_threat_classifier():
    np.random.seed(42)
    X = np.random.normal(loc=0.0, scale=1.0, size=(100, 4))
    y = np.array(["Normal"] * 80 + ["Overflow"] * 20)
    features = ["feat1", "feat2", "feat3", "feat4"]

    rf = RandomForestThreatClassifier(n_estimators=30, max_depth=5, random_state=42)
    rf.fit(X, y, features)

    preds = rf.predict(X[:5])
    probas = rf.predict_proba(X[:5])

    assert len(preds) == 5
    assert probas.shape == (5, 2)
    assert len(rf.feature_importances_) == 4

def test_xgboost_threat_classifier():
    np.random.seed(42)
    X = np.random.normal(loc=0.0, scale=1.0, size=(80, 4))
    y = np.array(["Normal"] * 60 + ["CyberAttack"] * 20)
    features = ["feat1", "feat2", "feat3", "feat4"]

    xgb = XGBoostThreatClassifier(n_estimators=30, max_depth=4, random_state=42)
    xgb.fit(X, y, features)

    preds = xgb.predict(X[:5])
    assert len(preds) == 5
    assert "feat1" in xgb.feature_importances_

def test_model_evaluator_binary():
    y_true = np.array([0, 0, 0, 1, 1])
    y_pred = np.array([0, 0, 1, 1, 1])
    metrics = ModelEvaluator.evaluate_binary(y_true, y_pred)

    assert metrics["accuracy"] == 0.8
    assert metrics["confusion_matrix"]["true_positive"] == 2
    assert metrics["confusion_matrix"]["false_positive"] == 1
    assert "roc_auc" in metrics

def test_feature_explainer():
    features_dict = {"L_T1": 6.8, "F_PU1": 150.0}
    z_scores = {"L_T1": 4.5, "F_PU1": 2.1}
    exp = FeatureExplainer.explain_prediction(
        domain="water",
        features_dict=features_dict,
        z_scores=z_scores,
        anomaly_score=0.88,
        predicted_class="Tank_Overflow_Surge"
    )

    assert exp["diagnostic_category"] == "PHYSICAL_BOUNDARY"
    assert exp["severity"] == "Critical"
    assert len(exp["top_contributing_features"]) > 0
    assert "L_T1" in exp["top_contributing_features"][0]["feature"]

def test_ml_inference_service_end_to_end():
    service = MLInferenceService()
    # Water vector (normal values)
    water_res = service.run_inference(
        domain="water",
        features=[3.2, 3.2, 4.0, 3.5, 3.0, 4.5, 3.8, 25.0] + [100.0]*10 + [35.0, 3.5, 3.8, 4.0, 3.6, 4.2, 0.45, 1.25]
    )
    assert water_res["status"] in ("Success", "Fallback Rule Execution")
    assert "ml_risk_score" in water_res
    assert "explanation" in water_res

    # Electricity vector
    elec_res = service.run_inference(
        domain="electricity",
        features=[52.0, 18.0, 230.0, 232.0, 0.94, 50.0, 1.8, 46.5]
    )
    assert elec_res["status"] in ("Success", "Fallback Rule Execution")
    assert 0.0 <= elec_res["ml_risk_score"] <= 100.0
