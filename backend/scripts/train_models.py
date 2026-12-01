"""Train and publish a single auditable run using the existing chronological partitions."""
import hashlib
from pathlib import Path
import sys
from uuid import uuid4

import joblib
import numpy as np
import pandas as pd
import sklearn
import xgboost

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
sys.path.insert(0, str(BACKEND))

from app.ml.anomaly_detection import IsolationForestAnomalyDetector
from app.ml.data_validation import DataValidator
from app.ml.evaluation import ModelEvaluator
from app.ml.model_registry import ModelRegistry
from app.ml.preprocessing import Preprocessor
from app.ml.random_forest import RandomForestThreatClassifier
from app.ml.xgboost_model import XGBoostThreatClassifier

DATASETS = {
    "water": "batadal_water_clean.csv",
    "electricity": "electricity_telemetry_clean.csv",
}
MODELS = ("isolation_forest", "random_forest", "xgboost")


def dataset_partitions(root, domain):
    path = root / "data" / "processed" / DATASETS[domain]
    frame, _ = DataValidator.validate_dataset(pd.read_csv(path), domain)
    return path, Preprocessor().chronological_split(frame)


def split_metadata(parts):
    result = {}
    for name, part in zip(("train", "validation", "test"), parts):
        result[name] = {
            "start_row": int(part.index[0]), "end_row": int(part.index[-1]),
            "start": part.timestamp.iloc[0].isoformat(), "end": part.timestamp.iloc[-1].isoformat(),
            "class_counts": part.attack_type.value_counts().to_dict(),
        }
    return result


def train_domain(root, domain):
    path, parts = dataset_partitions(root, domain)
    train, validation, test = parts
    features = DataValidator.features_for(domain)
    prep = Preprocessor(scaler_type="robust")
    prep.fit(train, features)
    x_train, x_validation = (prep.transform(part) for part in (train, validation))

    iso = IsolationForestAnomalyDetector(contamination=0.045 if domain == "water" else 0.035)
    iso.fit(x_train)
    threshold = iso.calibrate(x_validation, validation.is_anomaly)
    rf = RandomForestThreatClassifier(max_depth=10)
    xgb = XGBoostThreatClassifier()
    for classifier in (rf, xgb):
        classifier.fit(x_train, train.attack_type.to_numpy(), features)

    # All model choices and thresholds are fixed before the test partition is scored.
    x_test = prep.transform(test)
    train_classes = set(train.attack_type)
    shared = {
        "domain": domain.capitalize(),
        "version": "2.1.0",
        "status": "Research",
        "training_dataset": f"Synthetic {domain} telemetry ({path.name})",
        "dataset_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "features": features,
        "splits": split_metadata(parts),
        "unseen_validation_classes": sorted(set(validation.attack_type) - train_classes),
        "unseen_test_classes": sorted(set(test.attack_type) - train_classes),
        "limitations": "Synthetic single-episode incident classes. The final period contains no known incident class.",
        "libraries": {"sklearn": sklearn.__version__, "xgboost": xgboost.__version__,
                      "joblib": joblib.__version__, "numpy": np.__version__, "pandas": pd.__version__},
        "random_seed": 42,
    }
    artifacts = {
        f"{domain}_preprocessor": (prep, {**shared, "type": "Preprocessor", "scaler": "RobustScaler"}),
        f"{domain}_isolation_forest": (iso, {
            **shared, "type": "AnomalyDetector", "algorithm": "Isolation Forest",
            "validation_threshold": threshold, "contamination": iso.contamination,
            "threshold_policy": "Maximum validation anomaly F1; higher score threshold breaks ties",
            "metrics": ModelEvaluator.evaluate_binary(test.is_anomaly, iso.predict(x_test), iso.raw_score(x_test)),
            "validation_metrics": ModelEvaluator.evaluate_binary(
                validation.is_anomaly, iso.predict(x_validation), iso.raw_score(x_validation)
            ),
        }),
    }
    for name, classifier in (("random_forest", rf), ("xgboost", xgb)):
        artifacts[f"{domain}_{name}"] = (classifier, {
            **shared, "type": "ThreatClassifier",
            "algorithm": "Random Forest" if name == "random_forest" else "XGBoost",
            "classes": list(classifier.classes_), "feature_importances": classifier.feature_importances_,
            "metrics": ModelEvaluator.evaluate_multiclass(test.attack_type, classifier.predict(x_test), classifier.classes_),
            "validation_metrics": ModelEvaluator.evaluate_multiclass(
                validation.attack_type, classifier.predict(x_validation), classifier.classes_
            ),
        })
    return artifacts


if __name__ == "__main__":
    artifacts = {}
    for domain in DATASETS:
        artifacts.update(train_domain(ROOT, domain))
    run_id = uuid4().hex[:12]
    ModelRegistry(str(ROOT / "models")).publish_run(artifacts, run_id)
    print(f"Published model run {run_id} with {len(artifacts)} artifacts")
