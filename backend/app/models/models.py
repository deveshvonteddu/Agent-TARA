import datetime
import json
import math
from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, Text, ForeignKey, Index
)
from sqlalchemy.orm import relationship
from app.database.session import Base

def utcnow():
    return datetime.datetime.now(datetime.timezone.utc)

class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(100), nullable=True)
    role = Column(String(30), default="Analyst", nullable=False) # Administrator, Analyst, Operator, Viewer
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

class RevokedAccessToken(Base):
    __tablename__ = "revoked_access_tokens"

    token_digest = Column(String(64), primary_key=True)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"

    endpoint = Column(String(2048), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    p256dh = Column(String(128), nullable=False)
    auth = Column(String(64), nullable=False)


class PushAlertDispatch(Base):
    __tablename__ = "push_alert_dispatches"

    finding_id = Column(String(255), primary_key=True)


class Asset(Base):
    __tablename__ = "assets"
    
    id = Column(String(50), primary_key=True, index=True) # e.g. "AST-WTR-001"
    name = Column(String(100), nullable=False)
    asset_type = Column(String(50), nullable=False) # Sensor, PLC, RTU, SCADA, Pump, Inverter, etc.
    domain = Column(String(30), nullable=False) # Water, Electricity, IT/OT Network
    manufacturer = Column(String(100), nullable=False)
    product_model = Column(String(100), nullable=False)
    software_version = Column(String(50), nullable=False)
    ip_address = Column(String(50), nullable=True) # e.g. "192.168.1.50"
    location = Column(String(100), nullable=True) # e.g. "Water Treatment Plant - Building B"
    description = Column(Text, nullable=True) # Operational purpose & description
    network_zone = Column(String(50), default="Control Zone (L2)")
    criticality = Column(String(20), default="High") # Low, Medium, High, Critical
    status = Column(String(30), default="Operational") # Operational, Degraded, Maintenance, Offline
    data_source = Column(String(50), default="Manual Entry") # Manual Entry, CSV Import, Live Telemetry
    last_seen = Column(DateTime(timezone=True), default=utcnow)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    
    findings = relationship("Finding", back_populates="asset", cascade="all, delete-orphan")

class VulnerabilityRecord(Base):
    __tablename__ = "vulnerability_records"
    
    id = Column(Integer, primary_key=True, index=True)
    cve_id = Column(String(50), unique=True, index=True, nullable=False)
    description = Column(Text, nullable=False)
    cvss_score = Column(Float, nullable=True)
    severity = Column(String(20), default="UNKNOWN") # CRITICAL, HIGH, MEDIUM, LOW, UNKNOWN
    published_date = Column(String(50), nullable=True)
    last_modified_date = Column(String(50), nullable=True)
    affected_products = Column(Text, default="[]") # JSON string
    references_json = Column(Text, default="[]") # JSON string
    weaknesses = Column(String(100), default="NVD/CWE")
    is_cisa_kev = Column(Boolean, default=False)
    source = Column(String(50), default="NVD API")
    retrieved_at = Column(DateTime(timezone=True), default=utcnow)

class CisaKevRecord(Base):
    __tablename__ = "cisa_kev_records"
    
    id = Column(Integer, primary_key=True, index=True)
    cve_id = Column(String(50), unique=True, index=True, nullable=False)
    vendor_project = Column(String(100), nullable=True)
    product = Column(String(100), nullable=True)
    vulnerability_name = Column(String(255), nullable=True)
    date_added = Column(String(50), nullable=True)
    short_description = Column(Text, nullable=True)
    required_action = Column(Text, nullable=True)
    due_date = Column(String(50), nullable=True)
    notes = Column(Text, nullable=True)
    synced_at = Column(DateTime(timezone=True), default=utcnow)

class CveCache(Base):
    __tablename__ = "cve_cache"
    
    id = Column(Integer, primary_key=True, index=True)
    query_key = Column(String(255), unique=True, index=True, nullable=False)
    response_json = Column(Text, nullable=False)
    cached_at = Column(DateTime(timezone=True), default=utcnow)

class Finding(Base):
    __tablename__ = "findings"
    
    id = Column(String(50), primary_key=True, index=True) # e.g. "FND-2026-001"
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    category = Column(String(50), nullable=False) # Vulnerability Intelligence, Telemetry Anomaly, Configuration, Network
    severity = Column(String(20), nullable=False) # Critical, High, Medium, Low, Informational
    confidence = Column(String(20), default="High") # High, Medium, Low
    detection_method = Column(String(100), nullable=False) # Deterministic Rule, CVE Match, Statistical Z-Score
    source = Column(String(100), nullable=False) # NVD, CISA KEV, Water Telemetry, Electricity Ingestion
    status = Column(String(30), default="Confirmed") # Confirmed, Suspected, Informational, Not assessed, Assessment failed
    remediation_status = Column(String(30), default="New") # New, Triaged, Awaiting approval, In progress, Awaiting verification, Verified resolved, Reopened, Accepted risk
    risk_score = Column(Float, default=0.0)
    recommended_mitigation = Column(Text, nullable=False)
    verification_method = Column(Text, nullable=False)
    asset_id = Column(String(50), ForeignKey("assets.id", ondelete="CASCADE"), nullable=True)
    cve_id = Column(String(50), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    
    asset = relationship("Asset", back_populates="findings")
    evidences = relationship("FindingEvidence", back_populates="finding", cascade="all, delete-orphan")
    risk_assessment = relationship("RiskAssessment", back_populates="finding", uselist=False, cascade="all, delete-orphan")
    remediations = relationship("RemediationAction", back_populates="finding", cascade="all, delete-orphan")

class FindingEvidence(Base):
    __tablename__ = "finding_evidences"
    
    id = Column(Integer, primary_key=True, index=True)
    finding_id = Column(String(50), ForeignKey("findings.id", ondelete="CASCADE"), nullable=False)
    evidence_type = Column(String(50), nullable=False) # Telemetry Reading, CVE Match, Firmware Check, Stale Signal
    details = Column(Text, nullable=False)
    observed_value = Column(String(100), nullable=True)
    expected_value = Column(String(100), nullable=True)
    raw_payload = Column(Text, nullable=True)
    timestamp = Column(DateTime(timezone=True), default=utcnow)
    
    finding = relationship("Finding", back_populates="evidences")

class RiskAssessment(Base):
    __tablename__ = "risk_assessments"
    
    id = Column(Integer, primary_key=True, index=True)
    finding_id = Column(String(50), ForeignKey("findings.id", ondelete="CASCADE"), unique=True, nullable=False)
    impact_score = Column(Float, nullable=False) # 0-100
    exposure_score = Column(Float, nullable=False) # 0-100
    exploitation_score = Column(Float, nullable=False) # 0-100
    criticality_score = Column(Float, nullable=False) # 0-100
    difficulty_score = Column(Float, nullable=False) # 0-100
    total_risk_score = Column(Float, nullable=False) # Formula: 0.30*Imp + 0.25*Exp + 0.20*Expl + 0.15*Crit + 0.10*Diff
    severity_label = Column(String(20), nullable=False)
    rationale = Column(Text, nullable=False)
    assessed_at = Column(DateTime(timezone=True), default=utcnow)
    
    finding = relationship("Finding", back_populates="risk_assessment")

class WaterTelemetry(Base):
    __tablename__ = "water_telemetry"
    
    id = Column(Integer, primary_key=True, index=True)
    device_id = Column(String(50), index=True, nullable=False)
    timestamp = Column(DateTime(timezone=True), nullable=False)
    sequence_number = Column(Integer, nullable=False)
    water_level_cm = Column(Float, nullable=False)
    flow_rate_lpm = Column(Float, nullable=False)
    sensor_status = Column(String(30), default="OK") # OK, WARNING, ERROR, DISCONNECTED
    is_authenticated = Column(Boolean, default=False)
    anomaly_flag = Column(Boolean, default=False)
    anomaly_details = Column(Text, nullable=True)
    is_simulated = Column(Boolean, default=False)
    ingestion_time = Column(DateTime(timezone=True), default=utcnow)

class ElectricityTelemetry(Base):
    __tablename__ = "electricity_telemetry"

    asset_id = Column(String(50), ForeignKey("assets.id", ondelete="SET NULL"), index=True, nullable=True)
    model_features = Column(Text, nullable=True)
    
    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime(timezone=True), nullable=False)
    global_active_power = Column(Float, nullable=False)
    global_reactive_power = Column(Float, nullable=True)
    voltage = Column(Float, nullable=True)
    global_intensity = Column(Float, nullable=True)
    sub_metering_1 = Column(Float, default=0.0)
    sub_metering_2 = Column(Float, default=0.0)
    sub_metering_3 = Column(Float, default=0.0)
    anomaly_flag = Column(Boolean, default=False)
    anomaly_details = Column(Text, nullable=True)
    is_simulated = Column(Boolean, default=False)
    ingestion_time = Column(DateTime(timezone=True), default=utcnow)

    def _features(self):
        try:
            value = json.loads(self.model_features or '{}')
            return value if isinstance(value, dict) else {}
        except (ValueError, TypeError):
            return {}

    @property
    def frequency_hz(self):
        value = self._features().get('frequency_hz')
        return value if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None

    @property
    def simulation_scenario_id(self):
        provenance = self._features().get('_simulation', {})
        value = provenance.get('scenario_id') if isinstance(provenance, dict) else None
        return value if self.is_simulated and isinstance(value, str) else None

class RemediationAction(Base):
    __tablename__ = "remediation_actions"
    
    id = Column(String(50), primary_key=True, index=True) # e.g. "REM-2026-001"
    finding_id = Column(String(50), ForeignKey("findings.id", ondelete="CASCADE"), nullable=False)
    action_type = Column(String(50), nullable=False) # Patch, Isolation, Config Change, Firmware Update
    description = Column(Text, nullable=False)
    assigned_to = Column(String(100), default="Unassigned")
    approved_by = Column(String(100), nullable=True)
    status = Column(String(30), default="Awaiting approval") # Awaiting approval, In progress, Awaiting verification, Completed
    initiated_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    
    finding = relationship("Finding", back_populates="remediations")
    verification_results = relationship("VerificationResult", back_populates="remediation", cascade="all, delete-orphan")

class VerificationResult(Base):
    __tablename__ = "verification_results"
    
    id = Column(Integer, primary_key=True, index=True)
    remediation_id = Column(String(50), ForeignKey("remediation_actions.id", ondelete="CASCADE"), nullable=False)
    finding_id = Column(String(50), nullable=False)
    verification_method = Column(Text, nullable=False)
    passed = Column(Boolean, default=False)
    verification_evidence = Column(Text, nullable=False)
    verified_by = Column(String(100), nullable=False)
    verified_at = Column(DateTime(timezone=True), default=utcnow)
    
    remediation = relationship("RemediationAction", back_populates="verification_results")

class AuditEvent(Base):
    __tablename__ = "audit_events"
    
    id = Column(Integer, primary_key=True, index=True)
    sequence = Column(Integer, unique=True, index=True, nullable=False)
    previous_hash = Column(String(64), nullable=False)
    event_hash = Column(String(64), nullable=False)
    timestamp = Column(DateTime(timezone=True), default=utcnow)
    event_type = Column(String(50), nullable=False) # AUTH_LOGIN, ASSET_CREATE, ASSESSMENT_RUN, MITIGATION_APPROVE, etc.
    actor = Column(String(100), nullable=False)
    ip_address = Column(String(50), default="127.0.0.1")
    details_json = Column(Text, nullable=False)

class DatasetRecord(Base):
    __tablename__ = "dataset_records"
    
    id = Column(String(50), primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    filename = Column(String(100), nullable=False)
    file_path = Column(String(255), nullable=False)
    domain = Column(String(30), nullable=False) # Water, Electricity
    row_count = Column(Integer, default=0)
    column_names_json = Column(Text, default="[]")
    file_size_bytes = Column(Integer, default=0)
    missing_values_json = Column(Text, default="{}")
    status = Column(String(30), default="Validated")
    uploaded_at = Column(DateTime(timezone=True), default=utcnow)

class MLModelRecord(Base):
    __tablename__ = "ml_model_records"
    
    id = Column(String(50), primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    domain = Column(String(30), nullable=False)
    version = Column(String(20), nullable=False)
    algorithm = Column(String(50), nullable=False) # Isolation Forest, Statistical Rule, Local Outlier Factor
    training_dataset = Column(String(100), default="None (Unsupervised / Pre-configured)")
    features_json = Column(Text, default="[]")
    metrics_json = Column(Text, default="{}")
    status = Column(String(30), default="Ready") # Ready, Staging, Training, Deprecated
    limitations = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

class ReportRecord(Base):
    __tablename__ = "report_records"
    
    id = Column(String(50), primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    report_type = Column(String(50), nullable=False) # Executive, Technical, Water, Electricity, Audit
    format = Column(String(10), default="PDF") # PDF, CSV
    file_path = Column(String(255), nullable=False)
    generated_by = Column(String(100), nullable=False)
    summary_json = Column(Text, default="{}")
    generated_at = Column(DateTime(timezone=True), default=utcnow)

class IntegrationStatus(Base):
    __tablename__ = "integration_statuses"
    
    id = Column(String(50), primary_key=True, index=True) # nvd, cisa, water_sensor, electricity_dataset, llm, db, sim_lab
    service_name = Column(String(100), nullable=False)
    status = Column(String(30), default="Healthy") # Healthy, Warning, Error, Disconnected, Unconfigured
    last_successful_sync = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(Text, nullable=True)
    records_retrieved = Column(Integer, default=0)
    data_freshness = Column(String(50), default="Real-time")
    config_requirements = Column(Text, nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
