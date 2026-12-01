"""Registered ML model metadata and prediction routes."""
import json
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.ml.data_validation import DataValidationError
from app.ml.inference import LAYERED_MODE, MODEL_TYPES, MLInferenceService, ModelUnavailableError
from app.ml.model_registry import ModelRegistry
from app.models.models import MLModelRecord

router = APIRouter(prefix="/models", tags=["AI/ML Model Registry"])
registry = ModelRegistry()
inference_service = MLInferenceService(registry)


class PredictRequest(BaseModel):
    domain: Optional[str] = None
    features: list[Any] | dict[str, Any]
    model_type: Optional[str] = None


def registered_models(manifest):
    return {
        f"MOD-{key.upper().replace('_', '-')}": (key, domain, algorithm, manifest[key])
        for domain in ("water", "electricity")
        for algorithm in MODEL_TYPES
        if (key := f"{domain}_{algorithm}") in manifest
    }


def read_manifest():
    try:
        return registry.load_all_metadata()
    except (OSError, ValueError) as exc:
        raise HTTPException(503, "Model registry unavailable") from exc


def find_model(model_id, manifest):
    result = registered_models(manifest).get(model_id)
    if result is None:
        raise HTTPException(404, "Model ID is not registered")
    return result


@router.get("")
def list_models():
    return [
        {
            "id": model_id, "name": f"{meta['domain']} {meta['algorithm']}",
            "domain": meta["domain"], "algorithm": meta["algorithm"],
            "version": meta.get("version", "Legacy"),
            "training_dataset": meta.get("training_dataset", "Legacy synthetic telemetry"),
            "features_json": json.dumps(meta["features"]),
            "metrics_json": json.dumps(meta.get("metrics", {})),
            "status": meta.get("status", "Research"),
            "limitations": meta.get("limitations", "Legacy evaluation"),
        }
        for model_id, (_, _, _, meta) in registered_models(read_manifest()).items()
    ]


@router.get("/registry/metadata")
def get_registry_metadata():
    return read_manifest()


@router.get("/{model_id}/metrics")
def get_model_metrics(model_id: str):
    _, _, _, meta = find_model(model_id, read_manifest())
    return {
        "model_id": model_id,
        "name": f"{meta['domain']} {meta['algorithm']}",
        "algorithm": meta["algorithm"],
        "version": meta.get("version", "Legacy"),
        "metrics": meta.get("metrics", {}),
        "features": meta["features"],
        "limitations": meta.get("limitations", "Legacy evaluation"),
        "status": meta.get("status", "Research"),
        "run_id": meta.get("run_id"),
    }


def predict(domain, features, model_type, manifest):
    try:
        return inference_service.run_inference(domain, features, model_type, manifest=manifest)
    except DataValidationError as exc:
        raise HTTPException(422, str(exc)) from exc
    except ModelUnavailableError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.post("/predict")
def run_general_prediction(req: PredictRequest):
    if req.domain is None:
        raise HTTPException(422, "Domain is required")
    if req.model_type is None and "model_type" in req.model_fields_set:
        raise HTTPException(422, "Model type cannot be null")
    return predict(req.domain, req.features, req.model_type if req.model_type is not None else LAYERED_MODE, read_manifest())


@router.post("/{model_id}/predict")
def predict_with_specific_model(model_id: str, req: PredictRequest):
    manifest = read_manifest()
    _, domain, model_type, _ = find_model(model_id, manifest)
    if "domain" in req.model_fields_set and (req.domain or "").lower() != domain:
        raise HTTPException(422, "Requested domain conflicts with registered model")
    if "model_type" in req.model_fields_set and req.model_type != model_type:
        raise HTTPException(422, "Requested model type conflicts with registered model")
    result = predict(domain, req.features, model_type, manifest)
    result["model_id"] = model_id
    return result
