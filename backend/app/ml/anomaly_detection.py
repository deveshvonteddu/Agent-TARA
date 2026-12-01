"""
TARA Unsupervised Anomaly Detection Module
Utilizes Scikit-Learn IsolationForest with calibrated score mapping and explainability.
"""

from typing import Dict, Any, List, Tuple
import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.metrics import precision_recall_curve

class IsolationForestAnomalyDetector:
    def __init__(
        self,
        n_estimators: int = 150,
        contamination: float = 0.045,
        random_state: int = 42
    ):
        self.n_estimators = n_estimators
        self.contamination = contamination
        self.random_state = random_state
        self.model = IsolationForest(
            n_estimators=n_estimators,
            contamination=contamination,
            random_state=random_state,
            n_jobs=-1
        )
        self.is_fitted = False
        self.min_score = 0.0
        self.max_score = 1.0
        self.validation_threshold = None

    def fit(self, X_scaled: np.ndarray):
        """Fit isolation forest on scaled training data."""
        self.model.fit(X_scaled)
        self.is_fitted = True

        # Calibrate decision function bounds for min-max probability normalization
        raw_scores = -self.model.score_samples(X_scaled) # higher means more anomalous
        self.min_score = float(np.percentile(raw_scores, 1))
        self.max_score = float(np.percentile(raw_scores, 99.5))

    def predict(self, X_scaled: np.ndarray) -> np.ndarray:
        """Returns binary predictions: 1 for anomaly, 0 for normal."""
        if not self.is_fitted:
            raise RuntimeError("IsolationForest model is not fitted.")
        threshold = getattr(self, "validation_threshold", None)
        if threshold is not None:
            return (self.raw_score(X_scaled) >= threshold).astype(int)
        preds = self.model.predict(X_scaled)
        # sklearn outputs -1 for anomaly and 1 for inlier
        return np.where(preds == -1, 1, 0)

    def raw_score(self, X_scaled: np.ndarray) -> np.ndarray:
        """Unclipped ranking score. Larger values indicate less typical samples."""
        return -self.model.score_samples(X_scaled)

    def calibrate(self, X_validation: np.ndarray, y_validation: np.ndarray) -> float:
        """Maximize validation anomaly F1, breaking ties toward fewer alerts."""
        if set(np.unique(y_validation)) != {0, 1}:
            raise ValueError("Threshold calibration requires both validation labels")
        precision, recall, thresholds = precision_recall_curve(y_validation, self.raw_score(X_validation))
        denom = np.maximum(precision[:-1] + recall[:-1], np.finfo(float).eps)
        f1 = 2 * precision[:-1] * recall[:-1] / denom
        best = np.flatnonzero(f1 == f1.max())[-1]
        self.validation_threshold = float(thresholds[best])
        return self.validation_threshold

    def score(self, X_scaled: np.ndarray) -> np.ndarray:
        """
        Calculates calibrated anomaly score between 0.0 (normal) and 1.0 (anomalous).
        """
        if not self.is_fitted:
            raise RuntimeError("IsolationForest model is not fitted.")
        raw_scores = self.raw_score(X_scaled)
        # Min-max clamp between 0.0 and 1.0
        denom = max(1e-5, (self.max_score - self.min_score))
        norm_scores = (raw_scores - self.min_score) / denom
        return np.clip(norm_scores, 0.0, 1.0)
