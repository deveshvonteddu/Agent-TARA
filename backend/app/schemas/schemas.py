from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field

# Auth schemas
class Token(BaseModel):
    access_token: str
    token_type: str
    user: Dict[str, Any]

class LoginRequest(BaseModel):
    username: str
    password: str

class UserCreate(BaseModel):
    username: str
    email: str
    password: str
    full_name: Optional[str] = None
    role: str = "Analyst"

class UserOut(BaseModel):
    id: int
    username: str
    email: str
    full_name: Optional[str] = None
    role: str
    is_active: bool
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True

# Asset schemas
class AssetBase(BaseModel):
    name: str
    asset_type: str
    domain: str
    manufacturer: str
    product_model: str
    software_version: Optional[str] = "1.0.0"
    ip_address: Optional[str] = None
    location: Optional[str] = None
    description: Optional[str] = None
    network_zone: Optional[str] = "Control Zone (L2)"
    criticality: Optional[str] = "High"
    status: Optional[str] = "Operational"
    data_source: Optional[str] = "Manual Entry"

class AssetCreate(AssetBase):
    id: Optional[str] = None

class AssetUpdate(BaseModel):
    name: Optional[str] = None
    asset_type: Optional[str] = None
    domain: Optional[str] = None
    manufacturer: Optional[str] = None
    product_model: Optional[str] = None
    software_version: Optional[str] = None
    ip_address: Optional[str] = None
    location: Optional[str] = None
    description: Optional[str] = None
    network_zone: Optional[str] = None
    criticality: Optional[str] = None
    status: Optional[str] = None

class AssetOut(AssetBase):
    id: str
    last_seen: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    finding_count: Optional[int] = 0

    class Config:
        from_attributes = True

# Vulnerability & CISA schemas
class CveDetail(BaseModel):
    cve_id: str
    description: str
    cvss_score: Optional[float] = None
    severity: str = "UNKNOWN"
    published_date: Optional[str] = None
    last_modified_date: Optional[str] = None
    affected_products: List[str] = []
    references: List[str] = []
    weaknesses: Optional[str] = None
    is_cisa_kev: bool = False
    source: str = "NVD API"
    retrieved_at: Optional[datetime] = None

class CisaSyncStatus(BaseModel):
    status: str
    total_records: int
    last_synced: Optional[datetime] = None
    message: Optional[str] = None

# Assessment & Finding schemas
class FindingEvidenceOut(BaseModel):
    id: int
    evidence_type: str
    details: str
    observed_value: Optional[str] = None
    expected_value: Optional[str] = None
    timestamp: Optional[datetime] = None

    class Config:
        from_attributes = True

class RiskAssessmentOut(BaseModel):
    impact_score: float
    exposure_score: float
    exploitation_score: float
    criticality_score: float
    difficulty_score: float
    total_risk_score: float
    severity_label: str
    rationale: str
    assessed_at: Optional[datetime] = None

    class Config:
        from_attributes = True

class FindingOut(BaseModel):
    id: str
    title: str
    description: str
    category: str
    severity: str
    confidence: str
    detection_method: str
    source: str
    status: str
    remediation_status: str
    risk_score: float
    recommended_mitigation: str
    verification_method: str
    asset_id: Optional[str] = None
    cve_id: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    verification_supported: bool = False
    assurance_status: str = "Unsupported"
    historical_confirmation_unverified: bool = False
    recorded_status: Optional[str] = None
    recorded_remediation_status: Optional[str] = None
    evidences: List[FindingEvidenceOut] = []
    risk_assessment: Optional[RiskAssessmentOut] = None

    class Config:
        from_attributes = True

# Telemetry schemas
class WaterTelemetryIn(BaseModel):
    device_id: str
    timestamp: str # ISO formatted string or int timestamp
    sequence_number: int
    water_level_cm: float
    flow_rate_lpm: float
    sensor_status: Optional[str] = "OK"
    signature: Optional[str] = None # Optional HMAC-SHA256 signature

class WaterTelemetryOut(BaseModel):
    id: int
    device_id: str
    timestamp: datetime
    sequence_number: int
    water_level_cm: float
    flow_rate_lpm: float
    sensor_status: str
    is_authenticated: bool
    anomaly_flag: bool
    anomaly_details: Optional[str] = None
    is_simulated: bool
    ingestion_time: datetime

    class Config:
        from_attributes = True

class ElectricityTelemetryOut(BaseModel):
    frequency_hz: Optional[float] = None
    simulation_scenario_id: Optional[str] = None
    id: int
    asset_id: Optional[str] = None
    timestamp: datetime
    global_active_power: float
    global_reactive_power: Optional[float] = None
    voltage: Optional[float] = None
    global_intensity: Optional[float] = None
    sub_metering_1: float
    sub_metering_2: float
    sub_metering_3: float
    anomaly_flag: bool
    anomaly_details: Optional[str] = None
    is_simulated: bool

    class Config:
        from_attributes = True

# Remediation & Verification schemas
class RemediationApproveRequest(BaseModel):
    approved_by: str
    assigned_to: Optional[str] = "OT Security Team"

class RemediationStartRequest(BaseModel):
    operator: str

class RemediationVerifyRequest(BaseModel):
    verified_by: str
    notes: Optional[str] = ""

class RemediationOut(BaseModel):
    id: str
    finding_id: str
    action_type: str
    description: str
    assigned_to: str
    approved_by: Optional[str] = None
    status: str
    initiated_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True

class VerificationResultOut(BaseModel):
    id: int
    remediation_id: str
    finding_id: str
    verification_method: str
    passed: bool
    verification_evidence: str
    verified_by: str
    verified_at: Optional[datetime] = None

    class Config:
        from_attributes = True

# Audit schemas
class AuditEventOut(BaseModel):
    id: int
    sequence: int
    previous_hash: str
    event_hash: str
    timestamp: datetime
    event_type: str
    actor: str
    ip_address: str
    details_json: str

    class Config:
        from_attributes = True

class AuditVerifyResponse(BaseModel):
    is_valid: bool
    total_events: int
    first_event_hash: Optional[str] = None
    latest_event_hash: Optional[str] = None
    tampered_index: Optional[int] = None
    message: str

# Assistant chat schemas
class AssistantChatRequest(BaseModel):
    prompt: str
    finding_id: Optional[str] = None
    asset_id: Optional[str] = None
    context_type: Optional[str] = "general" # general, finding, asset, water, electricity, audit
    history: Optional[List[Dict[str, str]]] = None

class AssistantChatResponse(BaseModel):
    response: str
    source_type: str # "llm_live", "rule_deterministic_fallback"
    references: List[str] = []
    generated_at: datetime

# Integration status schemas
class IntegrationStatusOut(BaseModel):
    verification_scope: Optional[str] = None
    id: str
    service_name: str
    status: str
    last_successful_sync: Optional[datetime] = None
    last_error: Optional[str] = None
    records_retrieved: int
    data_freshness: str
    config_requirements: Optional[str] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True
