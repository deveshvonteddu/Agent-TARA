"""Validated inference with independent detector and classifier outputs."""
from .data_validation import DataValidationError, DataValidator
from .explanations import FeatureExplainer
from .model_registry import ModelRegistry

MODEL_TYPES = ("isolation_forest", "random_forest", "xgboost")
LAYERED_MODE = "detector_and_classifier"


class ModelUnavailableError(RuntimeError):
    pass


class MLInferenceService:
    def __init__(self, registry=None):
        self.registry = registry or ModelRegistry()

    def run_inference(self, domain, features, model_type=LAYERED_MODE, *, manifest=None):
        domain = domain.lower()
        # Accept the former public selector for existing callers.
        mode = LAYERED_MODE if model_type == "ensemble" else model_type
        if mode not in (*MODEL_TYPES, LAYERED_MODE):
            raise DataValidationError(f"Unsupported model type: {model_type}")
        vector = DataValidator.validate_inference_features(domain, features)
        names = DataValidator.features_for(domain)
        prep_key = f"{domain}_preprocessor"
        detector_key = f"{domain}_isolation_forest" if mode in ("isolation_forest", LAYERED_MODE) else None
        classifier_key = f"{domain}_{'xgboost' if mode == LAYERED_MODE else mode}" if mode != "isolation_forest" else None
        keys = [key for key in (detector_key, classifier_key) if key]
        try:
            if manifest is None:
                manifest = self.registry.load_all_metadata()
            prep = self.registry.load_artifact(prep_key, manifest)
            if prep is None or prep.feature_names != names or manifest[prep_key]["features"] != names:
                raise ModelUnavailableError(f"Missing or incompatible preprocessor: {prep_key}")
            models = {}
            for key in keys:
                meta = manifest.get(key, {})
                model = self.registry.load_artifact(key, manifest)
                if (model is None or meta.get("features") != names
                    or meta.get("run_id") != manifest[prep_key].get("run_id")
                    or list(getattr(model, "classes_", [])) != meta.get("classes", [])):
                    raise ModelUnavailableError(f"Missing or incompatible model: {key}")
                models[key] = model

            scaled = prep.transform_vector(vector)
            detector = None
            if detector_key:
                model = models[detector_key]
                detector = {
                    "model": detector_key,
                    "is_anomaly": bool(model.predict(scaled)[0]),
                    "score": float(model.score(scaled)[0]),
                    "raw_score": float(model.raw_score(scaled)[0]),
                    "threshold": getattr(model, "validation_threshold", None),
                }

            classifier = None
            if classifier_key:
                model = models[classifier_key]
                label = str(model.predict(scaled)[0])
                confidence = float(model.predict_proba(scaled)[0][model.classes_.index(label)])
                classifier = {"model": classifier_key, "label": label, "confidence": confidence}
        except ModelUnavailableError:
            raise
        except Exception as exc:
            raise ModelUnavailableError(f"Unable to run requested models: {', '.join(keys)}") from exc

        # The calibrated detector decides anomalies in layered mode. Classification is
        # independent context and cannot create an anomaly alert by itself in this mode.
        is_anomaly = detector["is_anomaly"] if detector else classifier["label"] != "Normal"
        label = "Normal"
        if is_anomaly:
            label = classifier["label"] if classifier and classifier["label"] != "Normal" else "Anomaly"
        score = detector["score"] if detector else None
        confidence = classifier["confidence"] if classifier and classifier["label"] == label else None
        explanation = FeatureExplainer.explain_prediction(
            domain=domain, features_dict=dict(zip(names, vector)),
            z_scores=prep.get_z_scores(vector), anomaly_score=score if score is not None else 0.0,
            predicted_class=label, is_anomaly=is_anomaly,
        )
        return {
            "domain": domain.capitalize(),
            "status": "Success",
            "is_anomaly": is_anomaly,
            "anomaly_score": round(score, 4) if score is not None else None,
            "ml_risk_score": round(score * 100, 1) if score is not None else None,
            "predicted_threat_type": label,
            "confidence": round(confidence, 3) if confidence is not None else None,
            "severity": explanation["severity"],
            "diagnostic_label": explanation["diagnostic_label"],
            "explanation": explanation["human_summary"],
            "recommended_mitigation": explanation["recommended_investigation_action"],
            "top_contributing_features": explanation["top_contributing_features"],
            "detector": detector,
            "classification": classifier,
            "model_metadata": {
                "mode": mode,
                "preprocessor": prep_key,
                "anomaly_detector": detector_key,
                "classifier": classifier_key,
                "models_used": keys,
                "run_id": manifest[prep_key].get("run_id"),
            },
        }
