from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
import datetime

from app.database.session import get_db
from app.models.models import (
    Asset, Finding, VulnerabilityRecord, CisaKevRecord,
    WaterTelemetry, ElectricityTelemetry, IntegrationStatus
)
from app.services.audit_service import AuditService

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])

@router.get("/summary")
def get_dashboard_summary(db: Session = Depends(get_db)):
    total_assets = db.query(Asset).count()
    assets_operational = db.query(Asset).filter(Asset.status == "Operational").count()
    
    total_findings = db.query(Finding).count()
    open_findings = db.query(Finding).filter(Finding.remediation_status.in_(["New", "Triaged", "In progress", "Awaiting approval"])).count()
    critical_findings = db.query(Finding).filter(Finding.severity == "Critical").count()
    high_findings = db.query(Finding).filter(Finding.severity == "High").count()
    medium_findings = db.query(Finding).filter(Finding.severity == "Medium").count()
    low_findings = db.query(Finding).filter(Finding.severity == "Low").count()
    
    cisa_count = db.query(CisaKevRecord).count()
    cve_cached_count = db.query(VulnerabilityRecord).count()
    
    # Telemetry health
    latest_water = db.query(WaterTelemetry).order_by(WaterTelemetry.timestamp.desc()).first()
    water_health = {
        "connected": latest_water is not None,
        "latest_level_cm": latest_water.water_level_cm if latest_water else None,
        "latest_flow_lpm": latest_water.flow_rate_lpm if latest_water else None,
        "has_anomaly": latest_water.anomaly_flag if latest_water else False,
        "last_seen": latest_water.timestamp.isoformat() if latest_water else None,
        "is_simulated": latest_water.is_simulated if latest_water else True,
        "source_label": ("No telemetry" if not latest_water else "Simulated Demo" if latest_water.is_simulated else "Authenticated gateway record" if latest_water.is_authenticated else "Non-simulated / origin unverified")
    }

    latest_elec = db.query(ElectricityTelemetry).order_by(ElectricityTelemetry.timestamp.desc(), ElectricityTelemetry.id.desc()).first()
    elec_health = {
        "has_data": latest_elec is not None,
        "latest_kw": latest_elec.global_active_power if latest_elec else None,
        "has_anomaly": latest_elec.anomaly_flag if latest_elec else False,
        "last_seen": latest_elec.timestamp.isoformat() if latest_elec else None,
        "is_simulated": latest_elec.is_simulated if latest_elec else True,
        "source_label": ("No telemetry" if not latest_elec else "Scenario simulation (not a physical meter)" if latest_elec.simulation_scenario_id else "Unassigned dataset" if latest_elec.asset_id is None else "Assigned simulated dataset" if latest_elec.is_simulated else "Assigned recorded dataset")
    }

    # Audit integrity status (verified live)
    audit_status = AuditService.verify_chain_integrity(db)

    # Integration statuses
    integrations = db.query(IntegrationStatus).all()
    integ_map = {i.id: i.status for i in integrations}

    return {
        "assets": {
            "total": total_assets,
            "operational": assets_operational,
            "offline": total_assets - assets_operational
        },
        "findings": {
            "total": total_findings,
            "open": open_findings,
            "critical": critical_findings,
            "high": high_findings,
            "medium": medium_findings,
            "low": low_findings,
            "by_severity": [
                {"name": "Critical", "value": critical_findings, "color": "#ef4444"},
                {"name": "High", "value": high_findings, "color": "#f97316"},
                {"name": "Medium", "value": medium_findings, "color": "#eab308"},
                {"name": "Low", "value": low_findings, "color": "#3b82f6"},
            ]
        },
        "vulnerability_intelligence": {
            "cve_cached": cve_cached_count,
            "cisa_kev_total": cisa_count,
            "nvd_status": integ_map.get("nvd", "Not checked"),
            "cisa_status": integ_map.get("cisa", "Not checked")
        },
        "water_monitoring": water_health,
        "electricity_monitoring": elec_health,
        "audit_integrity": {
            "is_valid": audit_status["is_valid"],
            "total_blocks": audit_status["total_events"],
            "status_percentage": 100 if audit_status["is_valid"] else 0,
            "tamper_localized": audit_status.get("tamper_at_index"),
            "message": audit_status["message"]
        },
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
    }

@router.get("/trends")
def get_dashboard_trends(db: Session = Depends(get_db)):
    """Retrieve historical trends for findings, water level, and electricity."""
    water_readings = db.query(WaterTelemetry).order_by(WaterTelemetry.timestamp.asc()).limit(30).all()
    water_trend = [
        {
            "time": r.timestamp.strftime("%H:%M:%S") if r.timestamp else "",
            "level_cm": r.water_level_cm,
            "flow_lpm": r.flow_rate_lpm,
            "anomaly": r.anomaly_flag
        }
        for r in water_readings
    ]

    elec_readings = list(reversed(db.query(ElectricityTelemetry).order_by(ElectricityTelemetry.timestamp.desc(), ElectricityTelemetry.id.desc()).limit(30).all()))
    elec_trend = [
        {
            "time": r.timestamp.strftime("%H:%M:%S") if r.timestamp else "",
            "power_kw": r.global_active_power,
            "frequency_hz": r.frequency_hz,
            "current_a": r.global_intensity,
            "voltage": r.voltage,
            "anomaly": r.anomaly_flag
        }
        for r in elec_readings
    ]

    return {
        "water_trend": water_trend,
        "electricity_trend": elec_trend
    }
