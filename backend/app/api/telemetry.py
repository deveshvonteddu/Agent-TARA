import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.models import Asset, WaterTelemetry, ElectricityTelemetry
from app.api.auth import get_current_user, oauth2_scheme_optional
from app.schemas.schemas import WaterTelemetryIn, WaterTelemetryOut, ElectricityTelemetryOut
from app.services.water_service import WaterService
from app.services.electricity_service import ElectricityService
from app.integrations.electricity_grid_client import electricity_grid_client
from app.services.audit_service import AuditService

router = APIRouter(prefix="", tags=["Infrastructure Telemetry & Datasets"])

@router.get("/telemetry/water", response_model=List[WaterTelemetryOut])
def get_water_telemetry(
    limit: int = Query(50, ge=1, le=500),
    device_id: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = db.query(WaterTelemetry)
    if device_id:
        query = query.filter(WaterTelemetry.device_id == device_id)
    return query.order_by(WaterTelemetry.timestamp.desc()).limit(limit).all()

@router.get("/telemetry/water/status")
def get_water_telemetry_status(db: Session = Depends(get_db)):
    """Retrieve operational status, freshness checks, and external API connection status."""
    return WaterService.get_water_status(db)

@router.post("/telemetry/water/sync-external")
async def sync_external_water_telemetry(db: Session = Depends(get_db)):
    """Trigger live poll of external water telemetry API if configured."""
    res = await WaterService.fetch_external_water_api(db)
    return res

@router.get("/telemetry/water/latest")
def get_latest_water_telemetry(device_id: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(WaterTelemetry)
    if device_id:
        query = query.filter(WaterTelemetry.device_id == device_id)
    latest = query.order_by(WaterTelemetry.timestamp.desc()).first()
    if not latest:
        return {"status": "No telemetry recorded yet", "connected": False}
    return latest

@router.post("/telemetry/water")
def ingest_water_telemetry(
    telemetry_in: WaterTelemetryIn,
    db: Session = Depends(get_db)
):
    """Ingest authenticated water sensor message (HC-SR04 ultrasonic & YF-S201 flow)."""
    success, message, record = WaterService.ingest_telemetry(
        db=db,
        device_id=telemetry_in.device_id,
        timestamp_str=telemetry_in.timestamp,
        sequence_number=telemetry_in.sequence_number,
        water_level_cm=telemetry_in.water_level_cm,
        flow_rate_lpm=telemetry_in.flow_rate_lpm,
        sensor_status=telemetry_in.sensor_status or "OK",
        signature=telemetry_in.signature,
        is_simulated=False
    )
    if not success:
        raise HTTPException(status_code=400, detail=message)
    return {"success": True, "message": message, "id": record.id, "anomaly_flag": record.anomaly_flag}

@router.get("/telemetry/electricity", response_model=List[ElectricityTelemetryOut])
def get_electricity_telemetry(
    limit: int = Query(50, ge=1, le=500),
    asset_id: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = db.query(ElectricityTelemetry)
    if asset_id is not None:
        query = query.filter(ElectricityTelemetry.asset_id == asset_id)
    return query.order_by(ElectricityTelemetry.timestamp.desc(), ElectricityTelemetry.id.desc()).limit(limit).all()

@router.get("/telemetry/electricity/grid-live")
async def get_live_grid_telemetry():
    """Fetch genuine live power grid generation mix and regional metrics from official public API."""
    return await electricity_grid_client.get_live_grid_data()

@router.get("/telemetry/electricity/consumption-summary")
def get_electricity_consumption_summary(db: Session = Depends(get_db)):
    """Calculate facility kWh energy consumption, peak analysis, and cost across configured tariffs."""
    return ElectricityService.get_consumption_summary(db)

@router.post("/datasets/electricity/upload")
async def upload_electricity_dataset(
    file: UploadFile = File(...),
    asset_id: Optional[str] = Form(None),
    token: Optional[str] = Depends(oauth2_scheme_optional),
    db: Session = Depends(get_db)
):
    """Upload and process CSV dataset (e.g. UCI Household Electric Power or Industrial Meter feed)."""
    if asset_id is not None:
        if not token:
            raise HTTPException(status_code=401, detail="Authentication required")
        get_current_user(token=token, db=db)
        asset = db.get(Asset, asset_id)
        if asset is None:
            raise HTTPException(status_code=404, detail="Asset not found")
        if asset.domain.strip().lower() != "electricity":
            raise HTTPException(status_code=400, detail="Select an electricity asset")
    file_bytes = await file.read()
    res = ElectricityService.process_csv_upload(db, file_bytes, file.filename, asset_id=asset_id)
    if not res.get("success"):
        raise HTTPException(status_code=400, detail=res.get("error"))
    return res
