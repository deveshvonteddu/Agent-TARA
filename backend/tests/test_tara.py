import pytest
import datetime
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.session import Base
from app.models.models import User, Asset, Finding, FindingEvidence, RiskAssessment, AuditEvent, WaterTelemetry
from app.core.security import hash_password, verify_password, create_access_token, decode_access_token, compute_hmac_sha256, verify_hmac_sha256
from app.services.risk_engine import RiskEngine
from app.services.audit_service import AuditService
from app.services.water_service import WaterService
from app.assessment.engine import assessment_engine

# Use an in-memory SQLite database for deterministic isolated tests
TEST_DB_URL = "sqlite:///:memory:"
test_engine = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

@pytest.fixture(scope="function")
def db():
    Base.metadata.create_all(bind=test_engine)
    session = TestingSessionLocal()
    yield session
    session.close()
    Base.metadata.drop_all(bind=test_engine)

def test_password_hashing_and_jwt():
    plain = "SuperSecure@2026!"
    hashed = hash_password(plain)
    assert hashed != plain
    assert verify_password(plain, hashed) is True
    assert verify_password("WrongPassword", hashed) is False

    # Test JWT token
    token = create_access_token({"sub": "analyst1", "role": "Analyst"})
    decoded = decode_access_token(token)
    assert decoded is not None
    assert decoded["sub"] == "analyst1"
    assert decoded["role"] == "Analyst"

def test_hmac_sha256_telemetry_signature():
    secret = "test-secret-key-32bytes-minimum"
    message = "AST-WTR-01|2026-10-28T12:00:00Z|101|120.50|24.20"
    signature = compute_hmac_sha256(secret, message)
    assert verify_hmac_sha256(secret, message, signature) is True
    # Tampered message
    tampered_msg = "AST-WTR-01|2026-10-28T12:00:00Z|101|220.50|24.20"
    assert verify_hmac_sha256(secret, tampered_msg, signature) is False

def test_risk_score_calculation_formula():
    """Verify exact formula: 0.30*Impact + 0.25*Exposure + 0.20*Exploitation + 0.15*Criticality + 0.10*Difficulty"""
    # Test case 1:
    # Impact=80, Exposure=60, Exploitation=90, Criticality=80, Difficulty=40
    # Expected: 0.30*80 + 0.25*60 + 0.20*90 + 0.15*80 + 0.10*40
    # = 24.0 + 15.0 + 18.0 + 12.0 + 4.0 = 73.0 (High)
    score, severity, rationale = RiskEngine.calculate_score(
        impact=80.0,
        exposure=60.0,
        exploitation=90.0,
        criticality=80.0,
        difficulty=40.0
    )
    assert score == 73.0
    assert severity == "High"
    assert "73.0/100" in rationale

    # Test case 2: Low severity
    score_low, sev_low, _ = RiskEngine.calculate_score(20, 20, 20, 20, 20)
    assert score_low == 20.0
    assert sev_low == "Low"

def test_cryptographic_audit_hash_chaining(db):
    """Test genesis chaining, multiple sequential events, and tamper detection."""
    # Record event 1
    ev1 = AuditService.record_event(db, "TEST_INIT", "admin", {"step": 1})
    assert ev1.sequence == 1
    assert ev1.previous_hash == AuditService.GENESIS_HASH

    # Record event 2
    ev2 = AuditService.record_event(db, "TEST_ACTION", "operator", {"step": 2})
    assert ev2.sequence == 2
    assert ev2.previous_hash == ev1.event_hash

    # Record event 3
    ev3 = AuditService.record_event(db, "TEST_COMPLETE", "admin", {"step": 3})
    assert ev3.sequence == 3
    assert ev3.previous_hash == ev2.event_hash

    # Verify chain intact
    res = AuditService.verify_chain_integrity(db)
    assert res["is_valid"] is True
    assert res["total_events"] == 3
    assert res["tampered_index"] is None

    # Simulate unauthorized tampering with event 2 payload
    ev2.details_json = '{"step": 999, "tampered": true}'
    db.commit()

    tamper_res = AuditService.verify_chain_integrity(db)
    assert tamper_res["is_valid"] is False
    assert tamper_res["tampered_index"] == 2
    assert "Cryptographic integrity violation" in tamper_res["message"]

def test_water_telemetry_boundaries_and_replay(db):
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    # Ingest valid telemetry frame
    ok, msg, rec = WaterService.ingest_telemetry(
        db,
        device_id="TEST-SNR-01",
        timestamp_str=now_iso,
        sequence_number=1,
        water_level_cm=110.0,
        flow_rate_lpm=25.0
    )
    assert ok is True
    assert rec.anomaly_flag is False

    # Ingest replayed sequence number (should be rejected)
    ok_replay, msg_replay, _ = WaterService.ingest_telemetry(
        db,
        device_id="TEST-SNR-01",
        timestamp_str=now_iso,
        sequence_number=1, # Replayed sequence <= 1
        water_level_cm=110.0,
        flow_rate_lpm=25.0
    )
    assert ok_replay is False
    assert "Replay rejected" in msg_replay

    # Ingest out-of-boundary anomaly (overflow level > 220cm)
    ok_anom, _, rec_anom = WaterService.ingest_telemetry(
        db,
        device_id="TEST-SNR-01",
        timestamp_str=now_iso,
        sequence_number=2,
        water_level_cm=230.0, # Breaches threshold
        flow_rate_lpm=60.0
    )
    assert ok_anom is True
    assert rec_anom.anomaly_flag is True
    assert "overflow" in rec_anom.anomaly_details.lower()

def test_assessment_engine_execution(db):
    # Add an asset with missing software version
    asset = Asset(
        id="AST-TEST-01",
        name="Test Incomplete PLC",
        asset_type="PLC",
        domain="Water",
        manufacturer="Schneider Electric",
        product_model="Modicon M340",
        software_version="Unknown", # Triggers metadata rule
        network_zone="Control Zone (L2)",
        criticality="High"
    )
    db.add(asset)
    db.commit()

    summary = assessment_engine.run_all_assessments(db)
    assert summary["checks_executed"] >= 5
    assert summary["new_findings_created"] >= 1

    finding = db.query(Finding).filter(Finding.asset_id == "AST-TEST-01").first()
    assert finding is not None
    assert "Incomplete Asset Security Metadata" in finding.title
    assert finding.status == "Confirmed"
    assert finding.risk_score > 0
    assert len(finding.evidences) >= 1

def test_asset_registration_and_validation(db):
    """Test full asset registration, IP collision prevention, and targeted security assessment."""
    from app.api.assets import create_asset
    from app.schemas.schemas import AssetCreate

    # 1. Register valid asset with IP and location
    asset_in = AssetCreate(
        id="AST-WTR-TEST99",
        name="Emergency Chemical Dosing Pump",
        asset_type="PLC",
        domain="Water",
        manufacturer="Siemens",
        product_model="Simatic S7-1200",
        software_version="v4.4.1",
        ip_address="192.168.10.99",
        location="Chemical Treatment Vault C",
        description="Controls chlorination dosing pump actuators via PROFINET.",
        network_zone="Control Zone (L2)",
        criticality="Critical"
    )
    admin_user = User(username="test_admin", email="test@admin.local", hashed_password="pwd", role="Administrator")
    created = create_asset(asset_in, db, admin_user)

    assert created.id == "AST-WTR-TEST99"
    assert created.ip_address == "192.168.10.99"
    assert created.location == "Chemical Treatment Vault C"
    assert created.description is not None

    # Verify persisted in database
    db_asset = db.query(Asset).filter(Asset.id == "AST-WTR-TEST99").first()
    assert db_asset is not None
    assert db_asset.name == "Emergency Chemical Dosing Pump"

    # 2. Test duplicate ID prevention
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_id:
        create_asset(asset_in, db, admin_user)
    assert exc_id.value.status_code == 400
    assert "already exists" in exc_id.value.detail

    # 3. Test duplicate IP prevention
    duplicate_ip_asset = AssetCreate(
        id="AST-WTR-TEST100",
        name="Secondary Backup Pump",
        asset_type="PLC",
        domain="Water",
        manufacturer="Siemens",
        product_model="Simatic S7-1200",
        software_version="v4.4.1",
        ip_address="192.168.10.99", # Same IP as AST-WTR-TEST99
        network_zone="Control Zone (L2)",
        criticality="High"
    )
    with pytest.raises(HTTPException) as exc_ip:
        create_asset(duplicate_ip_asset, db, admin_user)
    assert exc_ip.value.status_code == 400
    assert "already assigned" in exc_ip.value.detail

    # 4. Test targeted assessment on the new asset
    res = assessment_engine.run_all_assessments(db, target_asset_id="AST-WTR-TEST99")
    assert res["checks_executed"] >= 5
    assert res["target_asset_id"] == "AST-WTR-TEST99"

def test_asset_registration_and_inventory_persistence(db):
    """Regression test: Newly registered asset persists in SQLite and appears in inventory queries."""
    from app.api.assets import create_asset, list_assets
    from app.schemas.schemas import AssetCreate

    admin_user = User(username="admin", role="Administrator")

    # 1. Register asset with exact fields from user prompt
    asset_input = AssetCreate(
        id="PLC07-REGTEST",
        name="Tank",
        asset_type="PLC",
        domain="Water",
        manufacturer="SK",
        product_model="AIML",
        software_version="v1.0.0",
        network_zone="Control Zone (L2)",
        criticality="High"
    )

    created = create_asset(asset_input, db, admin_user)
    assert created.id == "PLC07-REGTEST"
    assert created.name == "Tank"
    assert created.domain == "Water"
    assert created.criticality == "High"

    # 2. Call list_assets with no params (standard inventory load)
    inventory = list_assets(db=db)
    ids = [a.id for a in inventory]
    assert "PLC07-REGTEST" in ids

    # 3. Call list_assets with sector/criticality filters
    water_inventory = list_assets(domain="Water", db=db)
    assert "PLC07-REGTEST" in [a.id for a in water_inventory]

    # 4. REGRESSION CHECK: Verify query parameter resilience against JS "undefined" string serialization
    # Previously, new URLSearchParams({ search: undefined, domain: undefined, criticality: undefined })
    # serialized to "search=undefined&domain=undefined&criticality=undefined", causing empty results.
    resilient_inventory = list_assets(
        domain="undefined",
        criticality="undefined",
        search="undefined",
        db=db
    )
    assert "PLC07-REGTEST" in [a.id for a in resilient_inventory]

    # 5. Simulate page refresh by querying from a new, isolated DB session
    new_session = TestingSessionLocal()
    try:
        refreshed_asset = new_session.query(Asset).filter(Asset.id == "PLC07-REGTEST").first()
        assert refreshed_asset is not None
        assert refreshed_asset.name == "Tank"
        assert refreshed_asset.manufacturer == "SK"
        assert refreshed_asset.product_model == "AIML"
    finally:
        new_session.close()

def test_ai_assistant_deterministic_knowledgebase(db):
    """Test AI assistant offline deterministic knowledge base and factual grounding across required questions."""
    from app.services.ai_assistant import ai_assistant

    # Test deterministic question generation directly
    facts = {
        "registered_assets_count": 1,
        "water_assets_count": 1,
        "electricity_assets_count": 0,
        "network_assets_count": 0,
        "open_findings_count": 1,
        "critical_findings_count": 0,
        "high_findings_count": 1,
        "medium_findings_count": 0,
        "top_findings": [{"id": "FND-TEST-CVE01", "title": "Schneider PLC Firmware Vulnerability", "severity": "High", "risk_score": 78.5}],
        "assets_summary": [{"id": "AST-WTR-PLC50", "name": "Water Reservoir Intake PLC", "domain": "Water", "criticality": "Critical"}],
        "latest_water_telemetry": {"water_level_cm": 120.0, "flow_rate_lpm": 25.0, "anomaly_flag": False},
        "latest_electricity_telemetry": {"active_power_kw": 50.0, "voltage": 230.0},
        "audit_summary": {"total_events": 5, "is_valid": True}
    }

    # 1. Platform features
    res_feat = ai_assistant._generate_deterministic_explanation("What features are available in the TARA platform?", facts, None, None, "general")
    assert "Features Implemented in the TARA Platform" in res_feat
    assert "Asset Inventory (`/assets`)" in res_feat
    assert "Simulation Lab (`http://localhost:8050`)" in res_feat

    # 2. Module interaction
    res_collab = ai_assistant._generate_deterministic_explanation("Explain how the Asset Inventory and Vulnerability Intelligence modules work together.", facts, None, None, "general")
    assert "How TARA Modules Work Together" in res_collab
    assert "Asset Inventory" in res_collab

    # 3. Purpose of simulation lab
    res_sim = ai_assistant._generate_deterministic_explanation("What is the purpose of the Simulation Lab?", facts, None, None, "general")
    assert "Purpose and Architecture of the TARA Simulation Lab" in res_sim

    # 4. Greeting
    res_intro = ai_assistant._generate_deterministic_explanation("Hello, introduce yourself.", facts, None, None, "general")
    assert "Hello! I am TARA AI" in res_intro

    # 5. Asset count
    res_count = ai_assistant._generate_deterministic_explanation("How many assets are registered in my database?", facts, None, None, "general")
    assert "Registered Industrial Assets" in res_count
    assert "AST-WTR-PLC50" in res_count

    # 6. Replay mitigation
    res_rep = ai_assistant._generate_deterministic_explanation("Explain how to mitigate a replay attack in a water infrastructure system.", facts, None, None, "general")
    assert "Replay Attacks in Water Infrastructure" in res_rep

@pytest.mark.asyncio
async def test_gemini_api_integration_live(db):
    """Test live Gemini API call when GEMINI_API_KEY is present in the environment or .env file."""
    import os
    from dotenv import load_dotenv
    from app.core.config import env_file_path
    from app.services.ai_assistant import ai_assistant

    if env_file_path.exists():
        load_dotenv(dotenv_path=env_file_path, override=True)

    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        pytest.skip("GEMINI_API_KEY is not configured; skipping live API test.")

    ai_assistant.gemini_key = key

    res = await ai_assistant.generate_response(
        prompt="Introduce yourself and state your purpose concisely.",
        db=db,
        context_type="general"
    )
    assert res["source_type"] == "llm_live"
    assert any("GEMINI" in r.upper() for r in res.get("references", []))
    assert len(res["response"]) > 10

def test_electricity_consumption_and_tariffs(db):
    """Test facility kWh energy calculation and tariff comparison."""
    from app.services.electricity_service import ElectricityService
    from app.models.models import ElectricityTelemetry

    now = datetime.datetime.now(datetime.timezone.utc)
    # Add 60 minutes of 2.0 kW readings
    for i in range(60):
        t = now - datetime.timedelta(minutes=(60 - i))
        e = ElectricityTelemetry(
            timestamp=t,
            global_active_power=2.0, # 2.0 kW constantly for 1 hour = 2.0 kWh
            voltage=230.0,
            is_simulated=True
        )
        db.add(e)
    db.commit()

    summary = ElectricityService.get_consumption_summary(db)
    assert summary["has_data"] is True
    assert summary["is_simulated"] is True
    # 2 kW for 60 min (1 hr) should be approx 2.0 kWh
    assert abs(summary["total_consumption_kwh"] - 2.0) < 0.2
    assert summary["financial_estimates"]["time_of_use_cost"] > 0
    assert summary["tariffs"]["standard_rate_per_kwh"] == 0.14
