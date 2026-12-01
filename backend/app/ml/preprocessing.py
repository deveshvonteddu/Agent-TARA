"""
TARA ML Preprocessing Module
Chronological time-series splitting and zero-leakage feature scaling.
"""

from typing import Tuple, List, Dict, Any, Optional
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler, RobustScaler

class Preprocessor:
    def __init__(self, scaler_type: str = "robust"):
        self.scaler_type = scaler_type
        self.scaler = RobustScaler() if scaler_type == "robust" else StandardScaler()
        self.is_fitted = False
        self.feature_names: List[str] = []
        self.feature_means: Dict[str, float] = {}
        self.feature_stds: Dict[str, float] = {}

    def chronological_split(
        self,
        df: pd.DataFrame,
        train_ratio: float = 0.70,
        val_ratio: float = 0.10
    ) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """
        Splits dataset chronologically into train, validation, and test sets.
        Ensures zero future-looking data leakage for time-series OT telemetry.
        """
        if "timestamp" in df and (df.timestamp.isna().any() or df.timestamp.duplicated().any()
                                  or not df.timestamp.is_monotonic_increasing):
            raise ValueError("Expected unique timestamps in chronological order")
        n = len(df)
        train_end = int(n * train_ratio)
        val_end = int(n * (train_ratio + val_ratio))
        if not 0 < train_end < val_end < n:
            raise ValueError("All three chronological partitions must be nonempty")

        train_df = df.iloc[:train_end].copy()
        val_df = df.iloc[train_end:val_end].copy()
        test_df = df.iloc[val_end:].copy()

        return train_df, val_df, test_df

    def fit(self, X: pd.DataFrame, feature_names: List[str]):
        """Fit scaler strictly on training distribution."""
        self.feature_names = list(feature_names)
        self.scaler.fit(X[self.feature_names])
        self.is_fitted = True

        # Store baseline statistical moments for feature contribution explanations
        means = X[self.feature_names].mean().to_dict()
        stds = X[self.feature_names].std().replace(0, 1e-6).to_dict()
        self.feature_means = {k: float(v) for k, v in means.items()}
        self.feature_stds = {k: float(v) for k, v in stds.items()}

    def transform(self, X: pd.DataFrame) -> np.ndarray:
        """Transform dataframe features using fitted scaler."""
        if not self.is_fitted:
            raise RuntimeError("Preprocessor has not been fitted yet.")
        return self.scaler.transform(X[self.feature_names])

    def transform_vector(self, vector: np.ndarray) -> np.ndarray:
        """Transform a single 1D or 2D feature vector."""
        if not self.is_fitted:
            raise RuntimeError("Preprocessor has not been fitted yet.")
        if vector.ndim == 1:
            vector = vector.reshape(1, -1)
        return self.scaler.transform(pd.DataFrame(vector, columns=self.feature_names))

    def get_z_scores(self, raw_vector: np.ndarray) -> Dict[str, float]:
        """Compute absolute standard score deviations from training baseline for explainability."""
        z_scores = {}
        arr = raw_vector.flatten()
        for i, name in enumerate(self.feature_names):
            if i < len(arr):
                mean = self.feature_means.get(name, 0.0)
                std = self.feature_stds.get(name, 1.0)
                z = (float(arr[i]) - mean) / std
                z_scores[name] = round(abs(z), 3)
        return z_scores
