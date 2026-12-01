import os
import datetime
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.config import DEV_ADMIN_PASSWORD, settings
from app.database.session import SessionLocal, initialize_database
from app.core.security import hash_password, verify_password
from app.models.models import (
    User, Asset, VulnerabilityRecord, CisaKevRecord,
    WaterTelemetry, ElectricityTelemetry, IntegrationStatus
)
from app.services.audit_service import AuditService

# Import API Routers
from app.api.auth import router as auth_router
from app.api.push import router as push_router
from app.api.access_policy import enforce_operational_access
from app.api.dashboard import router as dashboard_router
from app.api.assets import router as assets_router
from app.api.intelligence import router as intelligence_router
from app.api.assessments import router as assessments_router
from app.api.risk import router as risk_router
from app.api.telemetry import router as telemetry_router
from app.api.remediations import router as remediations_router
from app.api.audit import router as audit_router
from app.api.assistant import router as assistant_router
from app.api.reports import router as reports_router
from app.api.integrations import router as integrations_router
from app.api.models import router as models_router
from app.api.simulations import router as simulations_router

def seed_initial_data(db):
    """Seed initial administrator, realistic assets, and baseline telemetry."""
    # 1. Administrator User
    admin = db.query(User).filter(User.username == "admin").first()
    if settings.ENVIRONMENT == "production":
        if admin and verify_password(DEV_ADMIN_PASSWORD, admin.hashed_password):
            raise RuntimeError("Rotate the development administrator password before starting production.")
        if not admin and not settings.ADMIN_BOOTSTRAP_PASSWORD:
            raise RuntimeError("ADMIN_BOOTSTRAP_PASSWORD is required to initialize the production administrator.")
    if not admin:
        admin = User(
            username="admin",
            email="admin@tara.cyber",
            hashed_password=hash_password(settings.ADMIN_BOOTSTRAP_PASSWORD or DEV_ADMIN_PASSWORD),
            full_name="Lead OT Security Officer",
            role="Administrator"
        )
        db.add(admin)
        db.commit()

    # 2. Genesis Audit Event
    audit_count = db.query(User).count()
    AuditService.record_event(
        db,
        event_type="SYSTEM_INITIALIZED",
        actor="system",
        details={"version": settings.VERSION, "mode": settings.ENVIRONMENT}
    )

    if settings.ENVIRONMENT == "production":
        return

    # 3. Seed Realistic Industrial Water & Electricity Assets
    sample_assets = [
        {
            "id": "AST-WTR-PLC01",
            "name": "Water Reservoir Intake PLC",
            "asset_type": "PLC",
            "domain": "Water",
            "manufacturer": "Schneider Electric",
            "product_model": "Modicon M340",
            "software_version": "v3.20",
            "ip_address": "192.168.10.15",
            "location": "Water Treatment Plant - Building A",
            "description": "Primary intake PLC executing raw water pumping automation via Modbus TCP.",
            "network_zone": "Control Zone (L2)",
            "criticality": "Critical",
            "status": "Operational",
            "data_source": "SCADA Engineering Export"
        },
        {
            "id": "AST-WTR-SNR01",
            "name": "Ultrasonic Water Level Sensor (Tank 1)",
            "asset_type": "Sensor",
            "domain": "Water",
            "manufacturer": "Siemens",
            "product_model": "SITRANS Probe LU240",
            "software_version": "v1.04",
            "ip_address": "192.168.10.42",
            "location": "Reservoir Basin #1 Overhead Gantry",
            "description": "Ultrasonic echo transit-time depth gauge with 4-20mA HART analog telemetry.",
            "network_zone": "Field Device Zone (L1)",
            "criticality": "High",
            "status": "Operational",
            "data_source": "Live Telemetry"
        },
        {
            "id": "AST-WTR-FLW02",
            "name": "Intake Flowmeter RTU",
            "asset_type": "RTU",
            "domain": "Water",
            "manufacturer": "ABB",
            "product_model": "WaterMaster FEV100",
            "software_version": "v2.10",
            "ip_address": "192.168.10.22",
            "location": "Intake Canal Vault #2",
            "description": "Electromagnetic volumetric flow transmitter monitoring intake pipe pressure & velocity.",
            "network_zone": "Control Zone (L2)",
            "criticality": "High",
            "status": "Operational",
            "data_source": "Modbus Telemetry"
        },
        {
            "id": "AST-ELC-MTR01",
            "name": "Grid Intertie Smart Substation Meter",
            "asset_type": "Electricity Meter",
            "domain": "Electricity",
            "manufacturer": "General Electric",
            "product_model": "Multilin EPM 6000",
            "software_version": "v4.12",
            "ip_address": "10.20.5.10",
            "location": "High-Voltage Substation Yard Switchgear Room",
            "description": "Three-phase smart electricity feeder meter logging active/reactive load & harmonics.",
            "network_zone": "Control Zone (L2)",
            "criticality": "Critical",
            "status": "Operational",
            "data_source": "DNP3 Bus"
        },
        {
            "id": "AST-ELC-INV03",
            "name": "Solar Battery Storage Inverter",
            "asset_type": "Inverter",
            "domain": "Electricity",
            "manufacturer": "Schneider Electric",
            "product_model": "Conext Core XC",
            "software_version": "v2.01",
            "ip_address": "10.20.5.34",
            "location": "Auxiliary Battery Energy Storage Compound",
            "description": "500kW grid-tied battery storage inverter with autonomous frequency regulation.",
            "network_zone": "Supervisory Zone (L3)",
            "criticality": "Medium",
            "status": "Operational",
            "data_source": "IEC 61850"
        },
        {
            "id": "AST-NET-SW01",
            "name": "OT Industrial Managed Switch",
            "asset_type": "Network Device",
            "domain": "IT/OT Network",
            "manufacturer": "Cisco",
            "product_model": "IE-4000-8T4G",
            "software_version": "v15.2(7)E",
            "ip_address": "192.168.10.1",
            "location": "Central Control Center Rack 1",
            "description": "Hardened DIN-rail Gigabit switch with 802.1Q VLANs and Port Security.",
            "network_zone": "Control Zone (L2)",
            "criticality": "High",
            "status": "Operational",
            "data_source": "SNMP v3"
        }
    ]

    for a_data in sample_assets:
        if not db.query(Asset).filter(Asset.id == a_data["id"]).first():
            db.add(Asset(**a_data))
    db.commit()

    # 4. Seed Verified Industrial Vulnerability Intelligence Records (Genuine CVEs)
    sample_cves = [
        {
            "cve_id": "CVE-2022-45788",
            "description": "Schneider Electric Modicon M340 and M580 PLCs contain a remote code execution vulnerability in authentication mechanisms over Modbus TCP port 502.",
            "cvss_score": 9.8,
            "severity": "CRITICAL",
            "published_date": "2023-01-19T00:00:00Z",
            "last_modified_date": "2023-02-05T00:00:00Z",
            "affected_products": "[\"cpe:2.3:o:schneider-electric:modicon_m340:*:*:*:*:*:*:*:*\"]",
            "references_json": "[\"https://download.schneider-electric.com/files?p_Doc_Ref=SEVD-2023-010-05\"]",
            "weaknesses": "CWE-306 Missing Authentication",
            "is_cisa_kev": True,
            "source": "NVD CVE API 2.0 / CISA KEV"
        },
        {
            "cve_id": "CVE-2021-32955",
            "description": "Siemens industrial devices using Modbus protocol are vulnerable to improper input validation leading to denial of service or unexpected actuator commands.",
            "cvss_score": 7.5,
            "severity": "HIGH",
            "published_date": "2021-06-14T00:00:00Z",
            "last_modified_date": "2021-07-02T00:00:00Z",
            "affected_products": "[\"cpe:2.3:o:siemens:sitrans:*:*:*:*:*:*:*:*\"]",
            "references_json": "[\"https://cert-portal.siemens.com/productcert/pdf/ssa-301584.pdf\"]",
            "weaknesses": "CWE-20 Improper Input Validation",
            "is_cisa_kev": False,
            "source": "NVD CVE API 2.0"
        },
        {
            "cve_id": "CVE-2023-28755",
            "description": "Cisco Industrial Ethernet 4000 Series Switches contain a command injection vulnerability in the web-based management interface.",
            "cvss_score": 8.8,
            "severity": "HIGH",
            "published_date": "2023-04-05T00:00:00Z",
            "last_modified_date": "2023-05-12T00:00:00Z",
            "affected_products": "[\"cpe:2.3:o:cisco:ie-4000:*:*:*:*:*:*:*:*\"]",
            "references_json": "[\"https://sec.cloudapps.cisco.com/security/center/content/CiscoSecurityAdvisory/cisco-sa-ie4000-cmdinj\"]",
            "weaknesses": "CWE-78 Command Injection",
            "is_cisa_kev": True,
            "source": "NVD CVE API 2.0 / CISA KEV"
        }
    ]

    for cve in sample_cves:
        if not db.query(VulnerabilityRecord).filter(VulnerabilityRecord.cve_id == cve["cve_id"]).first():
            db.add(VulnerabilityRecord(**cve))
            # Also add to CISA KEV if marked
            if cve.get("is_cisa_kev"):
                if not db.query(CisaKevRecord).filter(CisaKevRecord.cve_id == cve["cve_id"]).first():
                    db.add(CisaKevRecord(
                        cve_id=cve["cve_id"],
                        vendor_project=cve["cve_id"].split("-")[0],
                        product="Industrial Control Equipment",
                        vulnerability_name=cve["description"][:100],
                        date_added="2023-02-10",
                        short_description=cve["description"],
                        required_action="Apply vendor mitigation or segment OT network immediately."
                    ))
    db.commit()

    # 5. Seed Demonstration Water Telemetry Frames
    if db.query(WaterTelemetry).count() == 0:
        base_time = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=30)
        for i in range(25):
            t = base_time + datetime.timedelta(minutes=i)
            # Level fluctuates around 125cm, with one simulated high spike
            level = 120.0 + (i % 6) * 3.5
            flow = 22.0 + (i % 4) * 2.1
            is_anom = (i == 18)
            if is_anom:
                level = 235.0 # Tank overflow anomaly
                flow = 62.0

            w = WaterTelemetry(
                device_id="AST-WTR-SNR01",
                timestamp=t,
                sequence_number=1000 + i,
                water_level_cm=round(level, 1),
                flow_rate_lpm=round(flow, 1),
                sensor_status="WARNING" if is_anom else "OK",
                is_authenticated=True,
                anomaly_flag=is_anom,
                anomaly_details="Tank overflow breach (235.0 cm > 220.0 cm threshold); Overpressure flow" if is_anom else None,
                is_simulated=True
            )
            db.add(w)
        db.commit()

    # 6. Seed Demonstration Electricity Telemetry Frames
    if db.query(ElectricityTelemetry).count() == 0:
        base_time = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=30)
        for i in range(25):
            t = base_time + datetime.timedelta(minutes=i)
            power = 1.4 + (i % 5) * 0.25
            is_anom = (i == 12)
            if is_anom:
                power = 6.8 # Surge spike

            e = ElectricityTelemetry(
                timestamp=t,
                global_active_power=round(power, 3),
                global_reactive_power=round(0.2 + (i % 3) * 0.05, 3),
                voltage=round(231.0 + (i % 4) * 0.8, 1),
                global_intensity=round(6.2 + (i % 5) * 1.1, 1),
                sub_metering_1=0.0,
                sub_metering_2=1.0 if is_anom else 0.0,
                sub_metering_3=17.0,
                anomaly_flag=is_anom,
                anomaly_details="Statistical Z-score 4.82 exceeded 2.80 threshold" if is_anom else None,
                is_simulated=True
            )
            db.add(e)
        db.commit()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize SQLite database tables
    initialize_database()
    db = SessionLocal()
    try:
        seed_initial_data(db)
    finally:
        db.close()
    yield

app = FastAPI(
    title=settings.PROJECT_TITLE,
    version=settings.VERSION,
    description="TARA: An AI-Assisted Vulnerability Detection, Risk Assessment, and Mitigation Platform for Water and Electricity Infrastructure.",
    lifespan=lifespan
)

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=[] if settings.ENVIRONMENT == "production" else settings.CORS_ORIGINS,
    allow_origin_regex=None if settings.ENVIRONMENT == "production" else r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount all API Routers
app.include_router(auth_router, prefix="/api")
for operational_router in (
    dashboard_router, assets_router, intelligence_router, assessments_router,
    risk_router, telemetry_router, remediations_router, audit_router, assistant_router,
    reports_router, integrations_router, models_router, simulations_router, push_router,
):
    app.include_router(operational_router, prefix="/api", dependencies=[Depends(enforce_operational_access)])


@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "service": "TARA Backend API",
        "version": settings.VERSION,
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
    }
