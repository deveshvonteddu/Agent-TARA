"""Role rules for the operational API. An unclassified route fails closed."""
from fastapi import Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError

from app.api.auth import get_current_user, oauth2_scheme_optional
from app.core.config import settings
from app.core.security import verify_hmac_sha256
from app.database.session import get_db
from app.schemas.schemas import WaterTelemetryIn

ADMIN = "administrator"
ANALYST = "analyst"
OPERATOR = "operator"
VIEWER = "viewer"

ROLE_NAMES = {
    "administrator": ADMIN, "admin": ADMIN,
    "security analyst": ANALYST, "analyst": ANALYST,
    "ot operator": OPERATOR, "operator": OPERATOR,
    "read-only viewer": VIEWER, "viewer": VIEWER,
}
READERS = frozenset({ADMIN, ANALYST, OPERATOR, VIEWER})
ANALYSIS = frozenset({ADMIN, ANALYST})
OPERATIONS = frozenset({ADMIN, OPERATOR})
PRACTITIONERS = frozenset({ADMIN, ANALYST, OPERATOR})

READ_PATHS = (
    "/dashboard/summary", "/dashboard/trends",
    "/assets", "/assets/{asset_id}", "/findings", "/findings/{finding_id}",
    "/risk/summary", "/risk/{finding_id}", "/remediations", "/audit/events",
    "/telemetry/water", "/telemetry/water/status", "/telemetry/water/latest",
    "/telemetry/electricity", "/telemetry/electricity/grid-live", "/telemetry/electricity/consumption-summary",
    "/intelligence/cisa/status", "/intelligence/cisa/list", "/integrations/status",
    "/models", "/models/registry/metadata", "/models/{model_id}/metrics",
    "/simulations/scenarios", "/simulations/state",
    "/assistant/status", "/reports", "/reports/{report_id}/download",
)
POLICY = {("GET", path): READERS for path in READ_PATHS}
for path in ("/intelligence/cves", "/intelligence/cves/{cve_id}", "/intelligence/search", "/reports/export/findings-csv"):
    POLICY["GET", path] = ANALYSIS
for path in ("/assets", "/assets/import/csv", "/intelligence/cisa/sync",
             "/integrations/{integration_id}/test", "/audit/verify"):
    POLICY["POST", path] = frozenset({ADMIN})
POLICY["PUT", "/assets/{asset_id}"] = frozenset({ADMIN})
POLICY["DELETE", "/assets/{asset_id}"] = frozenset({ADMIN})
for path in ("/assessments/run", "/reports/generate"):
    POLICY["POST", path] = ANALYSIS
for path in ("/telemetry/water", "/telemetry/water/sync-external", "/datasets/electricity/upload",
             "/remediations/{finding_id}/approve", "/remediations/{finding_id}/start",
             "/remediations/{finding_id}/verify", "/remediations/{finding_id}/complete", "/simulations/select/{scenario_id}",
             "/simulations/step", "/simulations/control"):
    POLICY["POST", path] = OPERATIONS
for path in ("/models/predict", "/models/{model_id}/predict", "/assistant/chat"):
    POLICY["POST", path] = PRACTITIONERS

for method in ("GET", "PUT", "DELETE"):
    POLICY[method, "/push/subscription"] = READERS


async def enforce_operational_access(request: Request, token=Depends(oauth2_scheme_optional), db=Depends(get_db)):
    path = request.scope["route"].path.removeprefix("/api")
    key = (request.method, path)
    if not token:
        # Sensors have a separate, existing credential. A browser account must
        # still pass role checks if it supplies any Authorization header.
        if key == ("POST", "/telemetry/water") and "authorization" not in request.headers:
            try:
                reading = WaterTelemetryIn.model_validate(await request.json())
            except (ValidationError, ValueError):
                reading = None
            if reading is not None and reading.signature:
                message = (f"{reading.device_id}|{reading.timestamp}|{reading.sequence_number}|"
                           f"{reading.water_level_cm:.2f}|{reading.flow_rate_lpm:.2f}")
                if verify_hmac_sha256(settings.TELEMETRY_HMAC_SECRET, message, reading.signature):
                    return
        raise HTTPException(401, detail="Authentication required", headers={"WWW-Authenticate": "Bearer"})
    user = await run_in_threadpool(get_current_user, token, db)
    if ROLE_NAMES.get(user.role.strip().casefold()) not in POLICY.get(key, ()):
        raise HTTPException(403, detail="Your role does not have permission for this operation")
