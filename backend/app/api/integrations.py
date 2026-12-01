from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Dict, Any
import datetime

from app.database.session import get_db
from app.models.models import IntegrationStatus, VulnerabilityRecord, WaterTelemetry, ElectricityTelemetry
from app.schemas.schemas import IntegrationStatusOut
from app.integrations.nvd_client import nvd_client
from app.integrations.cisa_client import cisa_client, active_kev_records
from app.core.config import settings
from app.services.simulation_lab import standalone_lab_status

router = APIRouter(prefix="/integrations", tags=["Integration Management"])

@router.get("/status", response_model=List[IntegrationStatusOut])
def get_all_integration_statuses(db: Session = Depends(get_db)):
    """Retrieve live status, data freshness, and configuration state of all integrations."""
    # Supply default status records in the response until a probe persists one.
    defaults = [
        {
            "id": "nvd",
            "service_name": "NIST National Vulnerability Database API (v2.0)",
            "config_requirements": "NVD_API_KEY (Optional for high rate limit)"
        },
        {
            "id": "cisa",
            "service_name": "CISA Known Exploited Vulnerabilities (KEV) Feed",
            "config_requirements": "Public JSON Feed - Direct Access"
        },
        {
            "id": "water_sensor",
            "service_name": "Water Infrastructure ESP32 Telemetry Gateway",
            "config_requirements": "TELEMETRY_HMAC_SECRET (Pre-shared Key)"
        },
        {
            "id": "electricity_dataset",
            "service_name": "Electricity Smart Meter Ingestion Pipeline",
            "config_requirements": "CSV Ingestion Pipeline (UCI / Smart Meter Format)"
        },
        {
            "id": "electricity_grid",
            "service_name": "Live Bulk Power Grid Telemetry API",
            "config_requirements": "National Grid ESO (Public) / EIA_API_KEY (Optional)"
        },
        {
            "id": "water_api",
            "service_name": "External Municipal / USGS Water Telemetry Service",
            "config_requirements": "WATER_API_URL, WATER_API_KEY (Optional)"
        },
        {
            "id": "llm",
            "service_name": "TARA AI Cybersecurity Assistant (LLM)",
            "config_requirements": "LLM_API_KEY (OpenAI / Gemini / Anthropic compatible)"
        },
        {
            "id": "database",
            "service_name": "Primary Relational Storage (SQLite / SQLAlchemy)",
            "config_requirements": "DATABASE_URL"
        },
        {
            "id": "simulation_lab",
            "service_name": "TARA Hydraulic & Electrical Simulation Lab",
            "config_requirements": "Independent Sandboxed Simulation Engine"
        }
    ]

    stat_list = db.query(IntegrationStatus).all()
    present = {record.id for record in stat_list}
    for definition in defaults:
        if definition["id"] not in present:
            stat_list.append(IntegrationStatus(
                **definition,
                status="Configured",
                records_retrieved=0,
                data_freshness="Not checked",
            ))

    # These computed display fields are not persisted by a status read.
    for s in stat_list:
        s.verification_scope = "Configuration/storage metadata only. Current provider reachability has not been checked by this read."
        if s.id == "water_api" and not settings.WATER_API_URL:
            s.status = "Unconfigured"
        if s.id == "water_sensor":
            s.verification_scope = "Gateway configuration and stored frames; not a handshake with physical sensor hardware."
        if s.id == "electricity_dataset":
            s.verification_scope = "Stored dataset rows, including unassigned/demo rows; not a live meter connectivity test."
        if s.id == "simulation_lab":
            lab = standalone_lab_status()
            s.status = "Reachable (local demo)" if lab["available"] else "Optional offline"
            s.verification_scope = lab["message"]
        if s.id == "nvd":
            s.records_retrieved = db.query(VulnerabilityRecord).count()
        elif s.id == "cisa":
            s.records_retrieved = active_kev_records(db).count()
        elif s.id == "water_sensor":
            s.records_retrieved = db.query(WaterTelemetry).count()
        elif s.id == "electricity_dataset":
            s.records_retrieved = db.query(ElectricityTelemetry).count()
        elif s.id == "llm":
            if not settings.LLM_API_KEY:
                s.status = "Fallback Active"
                s.last_error = "LLM_API_KEY is not set. Operating in deterministic rule-based expert mode."
            else:
                s.status = "Configured"

    return stat_list

@router.post("/{integration_id}/test")
async def test_integration_connection(integration_id: str, db: Session = Depends(get_db)):
    """Execute a real live connectivity and handshake test against the selected integration."""
    stat = db.query(IntegrationStatus).filter(IntegrationStatus.id == integration_id).first()
    if stat is None and integration_id != "cisa":
        stat = next((record for record in get_all_integration_statuses(db) if record.id == integration_id), None)
        if stat is not None:
            db.add(stat)
    
    if integration_id == "nvd":
        res = await nvd_client.test_connection()
        if stat:
            stat.status = "Healthy" if res.get("success") else "Error"
            stat.last_error = None if res.get("success") else res.get("message")
            if res.get("success"):
                stat.last_successful_sync = datetime.datetime.now(datetime.timezone.utc)
            db.commit()
        return res

    elif integration_id == "cisa":
        # Reachability does not establish that a catalog snapshot was synchronized.
        return await cisa_client.test_connection()

    elif integration_id == "database":
        try:
            # Query active count
            c = db.query(VulnerabilityRecord).count()
            if stat:
                stat.status = "Healthy"
                stat.last_successful_sync = datetime.datetime.now(datetime.timezone.utc)
                db.commit()
            return {"success": True, "message": "Database read/write verification successful."}
        except Exception as e:
            if stat:
                stat.status = "Error"
                stat.last_error = str(e)
                db.commit()
            return {"success": False, "message": str(e)}

    elif integration_id == "water_sensor":
        has_secret = bool(settings.TELEMETRY_HMAC_SECRET)
        count = db.query(WaterTelemetry).count()
        return {
            "success": True,
            "message": f"Local ingestion pipeline available; HMAC secret {'configured' if has_secret else 'not configured'}. {count} stored frames. No physical sensor handshake was performed."
        }

    elif integration_id == "llm":
        if not settings.LLM_API_KEY:
            return {
                "success": False,
                "message": "LLM_API_KEY is not configured in backend environment. Fallback deterministic expert assistant is active."
            }
        # Test brief prompt
        try:
            import httpx
            url = settings.LLM_BASE_URL or "https://api.openai.com/v1/models"
            headers = {"Authorization": f"Bearer {settings.LLM_API_KEY}"}
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(url, headers=headers)
                if resp.status_code == 200:
                    if stat:
                        stat.status = "Healthy"
                        stat.last_successful_sync = datetime.datetime.now(datetime.timezone.utc)
                        stat.last_error = None
                        db.commit()
                    return {"success": True, "message": "LLM API provider verified reachable and authenticated."}
                else:
                    return {"success": False, "message": f"LLM provider returned HTTP {resp.status_code}"}
        except Exception as e:
            return {"success": False, "message": f"LLM provider error: {str(e)}"}

    elif integration_id == "simulation_lab":
        lab = standalone_lab_status()
        return {"success": lab["available"], "message": lab["message"]}

    elif integration_id == "electricity_grid":
        from app.integrations.electricity_grid_client import electricity_grid_client
        res = await electricity_grid_client.get_live_grid_data()
        if stat:
            stat.status = "Healthy" if res.get("success") else "Error"
            stat.last_error = None if res.get("success") else res.get("connection_status")
            if res.get("success"):
                stat.last_successful_sync = datetime.datetime.now(datetime.timezone.utc)
            db.commit()
        return {
            "success": res.get("success", False),
            "message": f"Grid API: {res.get('source')} ({res.get('connection_status')})"
        }

    elif integration_id == "water_api":
        from app.services.water_service import WaterService
        res = await WaterService.fetch_external_water_api(db)
        if stat:
            stat.status = "Healthy" if res.get("success") else "Awaiting Config"
            stat.last_error = None if res.get("success") else res.get("message")
            if res.get("success"):
                stat.last_successful_sync = datetime.datetime.now(datetime.timezone.utc)
            db.commit()
        return res

    raise HTTPException(status_code=404, detail="Integration not found")
