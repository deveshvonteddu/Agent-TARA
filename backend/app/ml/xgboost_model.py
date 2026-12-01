"""
TARA Supervised Threat Attribution Module (XGBoost)
Gradient-boosted decision trees for precision cyber attack classification.
"""

from typing import Dict, Any, List, Optional
import numpy as np

try:
    import xgboost as xgb
    XGB_AVAILABLE = True
except ImportError:
    XGB_AVAILABLE = False

class XGBoostThreatClassifier:
    def __init__(
        self,
        n_estimators: int = 150,
        max_depth: int = 6,
        learning_rate: float = 0.08,
        random_state: int = 42
    ):
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.learning_rate = learning_rate
        self.random_state = random_state
        self.classes_: List[Any] = []
        self.feature_importances_: Dict[str, float] = {}
        self.is_fitted = False
        self.model = None

        if XGB_AVAILABLE:
            self.model = xgb.XGBClassifier(
                n_estimators=n_estimators,
                max_depth=max_depth,
                learning_rate=learning_rate,
                random_state=random_state,
                eval_metric="logloss",
                n_jobs=-1
            )

    def fit(self, X_scaled: np.ndarray, y: np.ndarray, feature_names: List[str]):
        if not XGB_AVAILABLE or self.model is None:
            raise RuntimeError("XGBoost library is not installed in the environment.")

        # In case y is strings/objects, encode integers
        unique_classes, y_encoded = np.unique(y, return_inverse=True)
        self.classes_ = list(unique_classes)

        self.model.fit(X_scaled, y_encoded)
        self.is_fitted = True

        raw_imp = self.model.feature_importances_
        self.feature_importances_ = {
            feature_names[i]: round(float(raw_imp[i]), 4)
            for i in range(min(len(feature_names), len(raw_imp)))
        }

    def predict(self, X_scaled: np.ndarray) -> np.ndarray:
        if not self.is_fitted or self.model is None:
            raise RuntimeError("XGBoost model is not fitted.")
        pred_indices = self.model.predict(X_scaled)
        return np.array([self.classes_[i] for i in pred_indices])

    def predict_proba(self, X_scaled: np.ndarray) -> np.ndarray:
        if not self.is_fitted or self.model is None:
            raise RuntimeError("XGBoost model is not fitted.")
        return self.model.predict_proba(X_scaled)
