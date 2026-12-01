import uuid
import datetime
import json
import math
from typing import List, Dict, Any, Optional, Tuple
from sqlalchemy.orm import Session

from app.models.models import (
    Asset, Finding, FindingEvidence, RiskAssessment,
    WaterTelemetry, ElectricityTelemetry, VulnerabilityRecord,
    CisaKevRecord, RemediationAction
)
from app.services.risk_engine import RiskEngine
from app.ml.inference import MLInferenceService, ModelUnavailableError
from app.ml.data_validation import DataValidator

def metadata_gaps(asset):
    missing = []
    if (asset.software_version or "").strip().casefold() in {"", "unknown", "none"}:
        missing.append("Software/Firmware Version")
    if (asset.manufacturer or "").strip().casefold() in {"", "generic", "unknown"}:
        missing.append("Manufacturer")
    if not (asset.network_zone or "").strip() or "unassigned" in asset.network_zone.casefold():
        missing.append("Network Zone")
    return missing


class AssessmentEngine:
    """
    TARA Extensible Security & Vulnerability Assessment Engine.
    Executes deterministic OT cybersecurity rules, telemetry integrity checks,
    and CVE/CISA enrichment against registered water and electricity assets.
    """

    def run_all_assessments(self, db: Session, target_asset_id: Optional[str] = None) -> Dict[str, Any]:
        """Run full suite of security assessment checks, optionally targeted to a specific asset."""
        findings_created = 0
        checks_executed = 0

        # 1. Asset Metadata Completeness Checks
        checks_executed += 1
        findings_created += self._check_asset_metadata_completeness(db, target_asset_id)

        # 2. Stale Telemetry Checks
        checks_executed += 1
        findings_created += self._check_stale_telemetry(db, target_asset_id)

        alert_ids = []

        # 3. Telemetry Boundary & Anomaly Checks
        checks_executed += 1
        findings_created += self._check_telemetry_physical_boundaries(db, target_asset_id, alert_ids)

        # 4. Outdated / Known-Exploited Component Checks
        checks_executed += 1
        findings_created += self._check_known_cves_on_assets(db, target_asset_id, alert_ids)

        # 5. Remediation Verification Audit Check
        checks_executed += 1
        findings_created += self._check_unverified_remediations(db, target_asset_id)

        # 6. AI/ML Multivariable Anomaly Detection (Layer 4)
        checks_executed += 1
        ml_findings, telemetry_checks = self._check_ml_telemetry_anomalies(db, target_asset_id)
        findings_created += ml_findings

        db.commit()

        return {
            "checks_executed": checks_executed,
            "new_findings_created": findings_created,
            "alert_finding_ids": alert_ids,
            "target_asset_id": target_asset_id,
            "telemetry_checks": telemetry_checks,
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }

    def _get_target_assets(self, db: Session, target_asset_id: Optional[str] = None) -> List[Asset]:
        if target_asset_id:
            asset = db.query(Asset).filter(Asset.id == target_asset_id).first()
            return [asset] if asset else []
        return db.query(Asset).all()

    def _check_asset_metadata_completeness(self, db: Session, target_asset_id: Optional[str] = None) -> int:
        assets = self._get_target_assets(db, target_asset_id)
        created = 0
        for asset in assets:
            missing_fields = metadata_gaps(asset)

            if missing_fields:
                fnd_id = f"FND-METADATA-{asset.id}"
                existing = db.query(Finding).filter(Finding.id == fnd_id).first()
                if not existing:
                    eval_risk = RiskEngine.evaluate_cve_finding(
                        cvss_score=3.5,
                        is_cisa_kev=False,
                        asset_criticality_str=asset.criticality,
                        network_zone=asset.network_zone
                    )
                    fnd = Finding(
                        id=fnd_id,
                        title=f"Incomplete Asset Security Metadata: {asset.name}",
                        description=(
                            f"Asset '{asset.name}' ({asset.id}) is missing required security configuration fields: "
                            f"{', '.join(missing_fields)}. Without verified version and network zone metadata, "
                            f"automated vulnerability matching and OT segmentation enforcement cannot be guaranteed."
                        ),
                        category="Configuration",
                        severity=eval_risk["severity_label"],
                        confidence="High",
                        detection_method="Deterministic Metadata Verification Rule",
                        source="Asset Inventory Audit",
                        status="Confirmed",
                        remediation_status="New",
                        risk_score=eval_risk["total_risk_score"],
                        recommended_mitigation=(
                            "Update the asset inventory with verified firmware release notes, vendor details, "
                            "and Purdue model network zone classification (IEC 62443 / NIST SP 800-82)."
                        ),
                        verification_method="Re-query asset record to verify non-empty version and assigned zone.",
                        asset_id=asset.id
                    )
                    db.add(fnd)
                    db.flush()

                    # Add Evidence
                    ev = FindingEvidence(
                        finding_id=fnd_id,
                        evidence_type="Metadata Completeness",
                        details=f"Missing fields detected: {', '.join(missing_fields)}",
                        observed_value=f"Missing: {len(missing_fields)} fields",
                        expected_value="All fields populated with validated OT metadata",
                    )
                    db.add(ev)

                    # Add Risk Assessment
                    risk = RiskAssessment(
                        finding_id=fnd_id,
                        impact_score=eval_risk["impact_score"],
                        exposure_score=eval_risk["exposure_score"],
                        exploitation_score=eval_risk["exploitation_score"],
                        criticality_score=eval_risk["criticality_score"],
                        difficulty_score=eval_risk["difficulty_score"],
                        total_risk_score=eval_risk["total_risk_score"],
                        severity_label=eval_risk["severity_label"],
                        rationale=eval_risk["rationale"]
                    )
                    db.add(risk)
                    created += 1
        return created

    def _check_stale_telemetry(self, db: Session, target_asset_id: Optional[str] = None) -> int:
        assets = self._get_target_assets(db, target_asset_id)
        water_assets = [
            a for a in assets if a.domain.strip().lower() == "water"
            and a.asset_type in ("Sensor", "Flow Sensor", "RTU")
        ]
        created = 0
        now = datetime.datetime.now(datetime.timezone.utc)
        ten_mins_ago = now - datetime.timedelta(minutes=10)

        for asset in water_assets:
            latest_reading = db.query(WaterTelemetry).filter(
                WaterTelemetry.device_id == asset.id
            ).order_by(WaterTelemetry.timestamp.desc(), WaterTelemetry.id.desc()).first()

            if latest_reading and latest_reading.timestamp:
                reading_ts = latest_reading.timestamp
                if reading_ts.tzinfo is None:
                    reading_ts = reading_ts.replace(tzinfo=datetime.timezone.utc)

                if reading_ts < ten_mins_ago:
                    fnd_id = f"FND-STALE-{asset.id}"
                    existing = db.query(Finding).filter(Finding.id == fnd_id).first()
                    if not existing:
                        eval_risk = RiskEngine.evaluate_cve_finding(
                            cvss_score=6.0,
                            is_cisa_kev=False,
                            asset_criticality_str=asset.criticality,
                            network_zone=asset.network_zone
                        )
                        fnd = Finding(
                            id=fnd_id,
                            title=f"Stale Sensor Telemetry Signal: {asset.name}",
                            description=(
                                f"No live telemetry received from telemetry endpoint '{asset.id}' in over 10 minutes. "
                                f"Last reported timestamp was {reading_ts.isoformat()}. Potential link loss, "
                                f"firmware crash, or network interception."
                            ),
                            category="Telemetry Anomaly",
                            severity=eval_risk["severity_label"],
                            confidence="High",
                            detection_method="Temporal Telemetry Heartbeat Monitor",
                            source="Water Telemetry Service",
                            status="Confirmed",
                            remediation_status="New",
                            risk_score=eval_risk["total_risk_score"],
                            recommended_mitigation="Verify sensor power supply, network link/gateway connectivity, and physical cable integrity.",
                            verification_method="Await fresh authenticated sequence transmission with timestamp skew < 60s.",
                            asset_id=asset.id
                        )
                        db.add(fnd)
                        db.flush()

                        ev = FindingEvidence(
                            finding_id=fnd_id,
                            evidence_type="Signal Loss Timeout",
                            details=f"Water telemetry record #{latest_reading.id} last reported at {reading_ts.isoformat()} (>10m ago).",
                            observed_value="Stale / Inactive",
                            expected_value="Heartbeat interval <= 60s",
                            raw_payload=json.dumps(self._telemetry_reference(latest_reading))
                        )
                        db.add(ev)

                        risk = RiskAssessment(
                            finding_id=fnd_id,
                            impact_score=eval_risk["impact_score"],
                            exposure_score=eval_risk["exposure_score"],
                            exploitation_score=eval_risk["exploitation_score"],
                            criticality_score=eval_risk["criticality_score"],
                            difficulty_score=eval_risk["difficulty_score"],
                            total_risk_score=eval_risk["total_risk_score"],
                            severity_label=eval_risk["severity_label"],
                            rationale=eval_risk["rationale"]
                        )
                        db.add(risk)
                        created += 1
        return created

    def _check_telemetry_physical_boundaries(self, db: Session, target_asset_id: Optional[str] = None, alert_ids: Optional[List[str]] = None) -> int:
        query = db.query(WaterTelemetry, Asset).join(Asset, WaterTelemetry.device_id == Asset.id).filter(
            WaterTelemetry.anomaly_flag.is_(True),
            Asset.domain.ilike("water"),
        )
        if target_asset_id:
            query = query.filter(WaterTelemetry.device_id == target_asset_id)
        anomalies = query.order_by(WaterTelemetry.timestamp.desc(), WaterTelemetry.id.desc()).limit(10).all()
        created = 0
        for anom, asset in anomalies:
            fnd_id = f"FND-ANOM-{anom.device_id}-{anom.sequence_number}"
            existing = db.query(Finding).filter(Finding.id == fnd_id).first()
            if not existing:
                eval_risk = RiskEngine.evaluate_cve_finding(
                    cvss_score=7.8,
                    is_cisa_kev=False,
                    asset_criticality_str=asset.criticality,
                    network_zone=asset.network_zone
                )
                fnd = Finding(
                    id=fnd_id,
                    title=f"Hydraulic Anomaly Detected on {anom.device_id}",
                    description=(
                        f"Telemetry record (Seq: #{anom.sequence_number}) breached safe hydraulic physical bounds. "
                        f"Details: {anom.anomaly_details or 'Unexpected level/flow deviation'}. "
                        f"Observed Level: {anom.water_level_cm} cm, Flow: {anom.flow_rate_lpm} L/min."
                    ),
                    category="Telemetry Anomaly",
                    severity="High",
                    confidence="High",
                    detection_method="Hydraulic Boundary & Flow Rate Rules",
                    source="Water Infrastructure Monitor",
                    status="Confirmed",
                    remediation_status="New",
                    risk_score=eval_risk["total_risk_score"],
                    recommended_mitigation="Check tank inlet valve status, inspect ultrasonic sensor placement for acoustic echoes, and verify pump RPM.",
                    verification_method="Inspect subsequent 20 telemetry frames for stability within normal operating envelope (20-180cm, 5-45 L/min).",
                    asset_id=asset.id
                )
                if alert_ids is not None and fnd.severity in {"High", "Critical"} and not anom.is_simulated:
                    alert_ids.append(fnd.id)
                db.add(fnd)
                db.flush()

                ev = FindingEvidence(
                    finding_id=fnd_id,
                    evidence_type="Sensor Telemetry Threshold Exceeded",
                    details=f"Water telemetry record #{anom.id}. {anom.anomaly_details or 'Out-of-bound measurement'}",
                    observed_value=f"Level: {anom.water_level_cm}cm, Flow: {anom.flow_rate_lpm} L/min",
                    expected_value="Level: 20-180 cm, Flow: 5-45 L/min",
                    raw_payload=json.dumps(self._telemetry_reference(anom))
                )
                db.add(ev)

                risk = RiskAssessment(
                    finding_id=fnd_id,
                    impact_score=eval_risk["impact_score"],
                    exposure_score=eval_risk["exposure_score"],
                    exploitation_score=eval_risk["exploitation_score"],
                    criticality_score=eval_risk["criticality_score"],
                    difficulty_score=eval_risk["difficulty_score"],
                    total_risk_score=eval_risk["total_risk_score"],
                    severity_label="High",
                    rationale=eval_risk["rationale"]
                )
                db.add(risk)
                created += 1
        return created

    def _check_known_cves_on_assets(self, db: Session, target_asset_id: Optional[str] = None, alert_ids: Optional[List[str]] = None) -> int:
        """
        Check registered assets against stored CVE and CISA KEV records.
        Records vendor/product matches as suspected pending firmware applicability verification.
        """
        assets = self._get_target_assets(db, target_asset_id)
        vulnerabilities = db.query(VulnerabilityRecord).all()
        created = 0

        for asset in assets:
            mfg_clean = (asset.manufacturer or "").strip().lower()
            model_clean = (asset.product_model or "").strip().lower()
            if not mfg_clean or not model_clean:
                continue

            for vuln in vulnerabilities:
                # Check if asset product/vendor is mentioned in description or affected_products
                desc_lower = vuln.description.lower()
                affected_list = json.loads(vuln.affected_products or "[]")
                
                matched = False
                # Reliable match: requires manufacturer and model match
                if mfg_clean and model_clean and (mfg_clean in desc_lower and model_clean in desc_lower):
                    matched = True
                else:
                    for aff in affected_list:
                        aff_lower = aff.lower()
                        if mfg_clean in aff_lower and model_clean in aff_lower:
                            matched = True
                            break

                if matched:
                    fnd_id = f"FND-CVE-{vuln.cve_id}-{asset.id}"
                    existing = db.query(Finding).filter(Finding.id == fnd_id).first()
                    if not existing:
                        eval_risk = RiskEngine.evaluate_cve_finding(
                            cvss_score=vuln.cvss_score,
                            is_cisa_kev=vuln.is_cisa_kev,
                            asset_criticality_str=asset.criticality,
                            network_zone=asset.network_zone
                        )
                        fnd = Finding(
                            id=fnd_id,
                            title=f"Potential CVE Applicability: {vuln.cve_id} on {asset.name}",
                            description=(
                                f"Asset '{asset.name}' running {asset.product_model} v{asset.software_version} "
                                f"has a vendor/product match for {vuln.cve_id}. Firmware applicability has not been verified. "
                                f"{vuln.description[:250]}..."
                            ),
                            category="Vulnerability Intelligence",
                            severity=eval_risk["severity_label"],
                            confidence="Low",
                            detection_method="Vendor and Product Candidate Match",
                            source=f"NVD CVE API / {'CISA KEV' if vuln.is_cisa_kev else 'NVD'}",
                            status="Suspected",
                            remediation_status="New",
                            risk_score=eval_risk["total_risk_score"],
                            recommended_mitigation=(
                                f"Apply vendor patch or upgrade firmware past affected version range. "
                                f"Restrict remote access via OT DMZ and implement deep packet inspection."
                            ),
                            verification_method="Verify updated firmware hash or rerun CVE asset matching check.",
                            asset_id=asset.id,
                            cve_id=vuln.cve_id
                        )
                        if alert_ids is not None and fnd.severity in {"High", "Critical"}:
                            alert_ids.append(fnd.id)
                        db.add(fnd)
                        db.flush()

                        ev = FindingEvidence(
                            finding_id=fnd_id,
                            evidence_type="CVE Vulnerability Match",
                            details=f"Vendor: {asset.manufacturer}, Model: {asset.product_model}, Version: {asset.software_version}",
                            observed_value=f"Inventory firmware {asset.software_version or 'unknown'} (applicability unverified)",
                            expected_value="Patched / mitigated firmware release"
                        )
                        db.add(ev)

                        risk = RiskAssessment(
                            finding_id=fnd_id,
                            impact_score=eval_risk["impact_score"],
                            exposure_score=eval_risk["exposure_score"],
                            exploitation_score=eval_risk["exploitation_score"],
                            criticality_score=eval_risk["criticality_score"],
                            difficulty_score=eval_risk["difficulty_score"],
                            total_risk_score=eval_risk["total_risk_score"],
                            severity_label=eval_risk["severity_label"],
                            rationale=eval_risk["rationale"]
                        )
                        db.add(risk)
                        created += 1
        return created

    def _check_unverified_remediations(self, db: Session, target_asset_id: Optional[str] = None) -> int:
        query = db.query(RemediationAction).filter(RemediationAction.status == "In progress")
        if target_asset_id is not None:
            query = query.join(RemediationAction.finding).filter(Finding.asset_id == target_asset_id)
        remeds = query.all()
        now = datetime.datetime.now(datetime.timezone.utc)
        created = 0
        for rem in remeds:
            if rem.initiated_at and (now - rem.initiated_at.replace(tzinfo=datetime.timezone.utc) > datetime.timedelta(days=14)):
                fnd_id = f"FND-REM-OVERDUE-{rem.id}"
                existing = db.query(Finding).filter(Finding.id == fnd_id).first()
                if not existing:
                    fnd = Finding(
                        id=fnd_id,
                        title=f"Overdue Remediation Action: {rem.id}",
                        description=f"Remediation action '{rem.description}' has been in progress for over 14 days without completion or verification.",
                        category="Configuration",
                        severity="Medium",
                        confidence="High",
                        detection_method="Remediation SLA Audit Rule",
                        source="Remediation Engine",
                        status="Confirmed",
                        remediation_status="New",
                        risk_score=45.0,
                        recommended_mitigation="Re-evaluate remediation blocker and assign to primary OT engineer.",
                        verification_method="Mark remediation verified or re-schedule.",
                        asset_id=rem.finding.asset_id if rem.finding else None,
                    )
                    db.add(fnd)
                    created += 1
        return created

    @staticmethod
    def _telemetry_reference(reading) -> Dict[str, Any]:
        return {
            "table": reading.__tablename__,
            "record_id": reading.id,
            "timestamp": reading.timestamp.isoformat(),
            "asset_id": reading.device_id if isinstance(reading, WaterTelemetry) else reading.asset_id,
            "is_simulated": reading.is_simulated,
        }

    def _check_ml_telemetry_anomalies(
        self, db: Session, target_asset_id: Optional[str] = None
    ) -> Tuple[int, List[Dict[str, Any]]]:
        """Evaluate complete, measured feature vectors from the asset's own telemetry."""
        created = 0
        checks = []
        ml_service = MLInferenceService()
        for asset in self._get_target_assets(db, target_asset_id):
            domain = asset.domain.strip().lower()
            if domain == "water":
                tel = db.query(WaterTelemetry).filter(
                    WaterTelemetry.device_id == asset.id
                ).order_by(WaterTelemetry.timestamp.desc(), WaterTelemetry.id.desc()).first()
                expected = DataValidator.WATER_FEATURES
                # The existing signed water message carries only these two measurements.
                measured = {"L_T1": tel.water_level_cm / 100, "F_PU1": tel.flow_rate_lpm / 60} if tel else {}
            elif domain == "electricity":
                tel = db.query(ElectricityTelemetry).filter(
                    ElectricityTelemetry.asset_id == asset.id
                ).order_by(ElectricityTelemetry.timestamp.desc(), ElectricityTelemetry.id.desc()).first()
                expected = DataValidator.ELECTRICITY_FEATURES
                measured = json.loads(tel.model_features) if tel and tel.model_features else {}
            else:
                continue

            if tel is None:
                checks.append({"asset_id": asset.id, "status": "no_attributed_telemetry"})
                continue

            check = self._telemetry_reference(tel)
            missing = [name for name in expected if name not in measured or not math.isfinite(measured[name])]
            if missing:
                checks.append({
                    **check, "status": "missing_features", "missing_features": missing,
                    "measured_features": measured,
                })
                continue

            try:
                ml_result = ml_service.run_inference(domain, [measured[name] for name in expected])
            except ModelUnavailableError:
                checks.append({**check, "status": "model_unavailable"})
                continue
            checks.append({**check, "status": "evaluated"})

            if ml_result["is_anomaly"]:
                reading_key = f"tara:{domain}:{asset.id}:{tel.id}"
                fnd_id = f"FND-ML-{uuid.uuid5(uuid.NAMESPACE_URL, reading_key).hex}"
                existing = db.query(Finding).filter(Finding.id == fnd_id).first()
                if not existing:
                    eval_risk = RiskEngine.evaluate_ml_anomaly(
                        anomaly_score=ml_result["anomaly_score"],
                        predicted_threat_type=ml_result["predicted_threat_type"],
                        asset_criticality_str=asset.criticality,
                        network_zone=asset.network_zone
                    )

                    fnd = Finding(
                        id=fnd_id,
                        title=f"AI/ML Anomaly Detected: {asset.name} ({ml_result['diagnostic_label']})",
                        description=(
                            f"Isolation Forest flagged unusual telemetry on '{asset.name}'. "
                            f"{ml_result['explanation']} Detector result: '{ml_result['predicted_threat_type']}' "
                            f"(Isolation Forest score: {ml_result['anomaly_score']:.2f})."
                        ),
                        category="Anomaly",
                        severity=eval_risk["severity_label"],
                        confidence="Low",
                        detection_method=f"Isolation Forest with independent XGBoost classification (Anomaly Score: {ml_result['anomaly_score']:.2f})",
                        source="ML Telemetry Pipeline",
                        status="Suspected",
                        remediation_status="New",
                        risk_score=eval_risk["total_risk_score"],
                        recommended_mitigation=ml_result["recommended_mitigation"],
                        verification_method="Verify telemetry parameters and run model inference validation.",
                        asset_id=asset.id
                    )
                    db.add(fnd)
                    db.flush()

                    # Add Evidence
                    ev = FindingEvidence(
                        finding_id=fnd_id,
                        evidence_type="ML Anomaly Inference",
                        details=(
                            f"{domain.capitalize()} telemetry record #{tel.id} at {check['timestamp']}. "
                            + json.dumps(ml_result.get("top_contributing_features", []))
                        ),
                        observed_value=f"Anomaly Score: {ml_result['anomaly_score']:.2f}",
                        expected_value="Below the validated Isolation Forest alert threshold",
                        raw_payload=json.dumps(self._telemetry_reference(tel))
                    )
                    db.add(ev)

                    # Add Risk Assessment
                    risk = RiskAssessment(
                        finding_id=fnd_id,
                        impact_score=eval_risk["impact_score"],
                        exposure_score=eval_risk["exposure_score"],
                        exploitation_score=eval_risk["exploitation_score"],
                        criticality_score=eval_risk["criticality_score"],
                        difficulty_score=eval_risk["difficulty_score"],
                        total_risk_score=eval_risk["total_risk_score"],
                        severity_label=eval_risk["severity_label"],
                        rationale=eval_risk["rationale"]
                    )
                    db.add(risk)
                    created += 1

        return created, checks

assessment_engine = AssessmentEngine()
