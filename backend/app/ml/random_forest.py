"""
TARA Supervised Threat Classification Module (Random Forest)
Provides high-interpretability ensemble classification with class-weight balancing.
"""

from typing import Dict, Any, List, Optional
import numpy as np
from sklearn.ensemble import RandomForestClassifier

class RandomForestThreatClassifier:
    def __init__(
        self,
        n_estimators: int = 120,
        max_depth: Optional[int] = 12,
        class_weight: str = "balanced",
        random_state: int = 42
    ):
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.class_weight = class_weight
        self.random_state = random_state
        self.model = RandomForestClassifier(
            n_estimators=n_estimators,
            max_depth=max_depth,
            class_weight=class_weight,
            random_state=random_state,
            n_jobs=-1
        )
        self.classes_: List[Any] = []
        self.feature_importances_: Dict[str, float] = {}
        self.is_fitted = False

    def fit(self, X_scaled: np.ndarray, y: np.ndarray, feature_names: List[str]):
        """Fit Random Forest on scaled features with class balancing."""
        self.model.fit(X_scaled, y)
        self.classes_ = list(self.model.classes_)
        self.is_fitted = True

        # Extract global feature importances
        raw_imp = self.model.feature_importances_
        self.feature_importances_ = {
            feature_names[i]: round(float(raw_imp[i]), 4)
            for i in range(min(len(feature_names), len(raw_imp)))
        }

    def predict(self, X_scaled: np.ndarray) -> np.ndarray:
        if not self.is_fitted:
            raise RuntimeError("RandomForest model is not fitted.")
        return self.model.predict(X_scaled)

    def predict_proba(self, X_scaled: np.ndarray) -> np.ndarray:
        if not self.is_fitted:
            raise RuntimeError("RandomForest model is not fitted.")
        return self.model.predict_proba(X_scaled)
