"""
TARA ML Data Validation Module
Ensures schema adherence, non-negative physical checks, and clean imputation.
"""

from typing import List, Dict, Any, Tuple, Optional
import numpy as np
import pandas as pd

class DataValidationError(ValueError):
    """Raised when incoming dataset or vector violates physical or schema constraints."""
    pass

class DataValidator:
    WATER_FEATURES = [
        "L_T1", "L_T2", "L_T3", "L_T4", "L_T5", "L_T6", "L_T7",
        "F_PU1", "F_PU2", "F_PU3", "F_PU4", "F_PU5", "F_PU6", "F_PU7", "F_PU8", "F_PU9", "F_PU10", "F_PU11",
        "F_V2", "P_J280", "P_J269", "P_J300", "P_J307", "P_J317",
        "turbidity_ntu", "free_chlorine_mg_l"
    ]

    ELECTRICITY_FEATURES = [
        "global_active_power_kw", "global_reactive_power_kvar", "voltage_v",
        "current_a", "power_factor", "frequency_hz", "thd_percent", "substation_temp_c"
    ]

    PHYSICAL_BOUNDS = {
        # Water bounds
        "L_T1": (0.0, 10.0), "L_T2": (0.0, 10.0), "L_T3": (0.0, 10.0),
        "L_T4": (0.0, 10.0), "L_T5": (0.0, 10.0), "L_T6": (0.0, 10.0), "L_T7": (0.0, 10.0),
        "F_PU1": (0.0, 300.0), "F_PU2": (0.0, 300.0), "F_PU3": (0.0, 300.0),
        "F_V2": (0.0, 150.0),
        "turbidity_ntu": (0.0, 50.0),
        "free_chlorine_mg_l": (0.0, 10.0),
        # Electricity bounds
        "global_active_power_kw": (0.0, 500.0),
        "global_reactive_power_kvar": (0.0, 300.0),
        "voltage_v": (100.0, 350.0),
        "current_a": (0.0, 1000.0),
        "power_factor": (0.1, 1.0),
        "frequency_hz": (40.0, 70.0),
        "thd_percent": (0.0, 50.0),
        "substation_temp_c": (-20.0, 150.0)
    }

    @classmethod
    def features_for(cls, domain: str) -> List[str]:
        if domain == "water":
            return cls.WATER_FEATURES
        if domain == "electricity":
            return cls.ELECTRICITY_FEATURES
        raise DataValidationError(f"Unsupported domain: {domain}")

    @classmethod
    def validate_dataset(cls, df: pd.DataFrame, domain: str) -> Tuple[pd.DataFrame, Dict[str, Any]]:
        """Reject ambiguous records without using later observations to fill earlier ones."""
        features = cls.features_for(domain)
        required = ["timestamp", "is_anomaly", "attack_type", *features]
        if missing := [column for column in required if column not in df]:
            raise DataValidationError(f"Missing dataset columns: {missing}")
        clean = df.copy()
        clean["timestamp"] = pd.to_datetime(clean["timestamp"], utc=True, errors="raise")
        if clean.timestamp.isna().any() or clean.timestamp.duplicated().any() or not clean.timestamp.is_monotonic_increasing:
            raise DataValidationError("Timestamps must be present, unique and in chronological order")
        if not clean.is_anomaly.isin([0, 1]).all() or not clean.attack_type.map(
            lambda value: isinstance(value, str) and bool(value.strip())
        ).all() or not clean.is_anomaly.eq(clean.attack_type.ne("Normal").astype(int)).all():
            raise DataValidationError("Inconsistent anomaly and incident labels")
        for feature in features:
            values = pd.to_numeric(clean[feature], errors="raise")
            if not np.isfinite(values).all():
                raise DataValidationError(f"Non-finite or missing dataset feature: {feature}")
            if feature in cls.PHYSICAL_BOUNDS:
                low, high = cls.PHYSICAL_BOUNDS[feature]
                if not values.between(low, high).all():
                    raise DataValidationError(f"Out-of-range dataset feature: {feature}")
            clean[feature] = values
        return clean, {"initial_rows": len(df), "domain": domain, "missing_values_imputed": 0, "out_of_bounds_clipped": 0}

    @classmethod
    def validate_inference_features(cls, domain: str, features: Any) -> np.ndarray:
        names = cls.features_for(domain)
        if isinstance(features, dict):
            missing = sorted(set(names) - features.keys())
            extra = sorted(features.keys() - set(names))
            if missing or extra:
                raise DataValidationError(f"Feature names do not match {domain}. Missing: {missing}. Unknown: {extra}.")
            features = [features[name] for name in names]
        if len(features) != len(names):
            raise DataValidationError(f"{domain} requires exactly {len(names)} features in registry order")
        if any(isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.number))
               for value in features):
            raise DataValidationError("Features must be numbers")
        try:
            vector = np.asarray(features, dtype=float)
        except (OverflowError, TypeError, ValueError) as exc:
            raise DataValidationError("Features must be finite numbers") from exc
        if vector.ndim != 1 or not np.isfinite(vector).all():
            raise DataValidationError("Features must be finite numbers")
        return vector

    @classmethod
    def validate_feature_vector(cls, features: List[float], expected_dim: int, domain: str = "water") -> np.ndarray:
        """Validate input vector for real-time inference."""
        if not features or len(features) == 0:
            raise DataValidationError("Feature vector cannot be empty.")
        
        arr = np.array(features, dtype=np.float64)
        if np.any(np.isnan(arr)) or np.any(np.isinf(arr)):
            raise DataValidationError("Feature vector contains NaN or Infinite values.")

        if len(arr) < expected_dim:
            # Pad with sensible default / zeros if vector is partially provided
            padded = np.zeros(expected_dim, dtype=np.float64)
            padded[:len(arr)] = arr
            return padded
        elif len(arr) > expected_dim:
            return arr[:expected_dim]
        
        return arr
