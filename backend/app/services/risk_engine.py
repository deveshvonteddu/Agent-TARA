from typing import Dict, Any, Tuple

class RiskEngine:
    """
    TARA Transparent Multi-Factor Risk Assessment Engine.
    Formula:
        Risk Score = 0.30 * Impact + 0.25 * Exposure + 0.20 * Exploitation + 0.15 * Asset Criticality + 0.10 * Detection Difficulty
    Normalized scale: 0 to 100.
    """
    
    WEIGHTS = {
        "impact": 0.30,
        "exposure": 0.25,
        "exploitation": 0.20,
        "criticality": 0.15,
        "difficulty": 0.10
    }

    @staticmethod
    def calculate_score(
        impact: float,
        exposure: float,
        exploitation: float,
        criticality: float,
        difficulty: float,
        is_safety_critical: bool = False
    ) -> Tuple[float, str, str]:
        # Normalize clamp between 0.0 and 100.0
        imp = max(0.0, min(100.0, float(impact)))
        exp = max(0.0, min(100.0, float(exposure)))
        expl = max(0.0, min(100.0, float(exploitation)))
        crit = max(0.0, min(100.0, float(criticality)))
        diff = max(0.0, min(100.0, float(difficulty)))

        raw_score = (
            RiskEngine.WEIGHTS["impact"] * imp +
            RiskEngine.WEIGHTS["exposure"] * exp +
            RiskEngine.WEIGHTS["exploitation"] * expl +
            RiskEngine.WEIGHTS["criticality"] * crit +
            RiskEngine.WEIGHTS["difficulty"] * diff
        )
        total_score = round(raw_score, 1)

        # Thresholds:
        # 0–19: Informational, 20–39: Low, 40–59: Medium, 60–79: High, 80–100: Critical
        if total_score >= 80.0:
            severity = "Critical"
        elif total_score >= 60.0:
            severity = "High"
        elif total_score >= 40.0:
            severity = "Medium"
        elif total_score >= 20.0:
            severity = "Low"
        else:
            severity = "Informational"

        # Safety override safeguard: Do not downgrade life-safety/physical process hazards
        if is_safety_critical and severity not in ("Critical", "High"):
            severity = "High"
            override_note = " (Adjusted to High due to Physical OT Safety Criticality Override)"
        else:
            override_note = ""

        rationale = (
            f"Calculated composite score {total_score}/100 using TARA multi-factor formula: "
            f"Impact ({imp} * 0.30) + Exposure ({exp} * 0.25) + Exploitation Evidence ({expl} * 0.20) + "
            f"Asset Criticality ({crit} * 0.15) + Detection Difficulty ({diff} * 0.10). "
            f"Classified as {severity}{override_note}."
        )

        return total_score, severity, rationale

    @staticmethod
    def evaluate_cve_finding(cvss_score: float, is_cisa_kev: bool, asset_criticality_str: str, network_zone: str) -> Dict[str, Any]:
        """Derive risk parameters for a CVE matched against an asset."""
        # Impact: based on CVSS score
        impact = (cvss_score * 10.0) if cvss_score is not None else 50.0

        # Exposure: based on Network Zone
        zone_lower = (network_zone or "").lower()
        if "enterprise" in zone_lower or "dmz" in zone_lower or "internet" in zone_lower:
            exposure = 85.0
        elif "supervisory" in zone_lower or "l3" in zone_lower:
            exposure = 60.0
        elif "control" in zone_lower or "l2" in zone_lower or "safety" in zone_lower:
            exposure = 40.0
        else:
            exposure = 50.0

        # Exploitation Evidence: CISA KEV presence heavily increases score
        exploitation = 95.0 if is_cisa_kev else (65.0 if impact > 70 else 30.0)

        # Asset Criticality
        crit_map = {"Critical": 95.0, "High": 80.0, "Medium": 50.0, "Low": 25.0}
        criticality = crit_map.get(asset_criticality_str, 50.0)

        # Detection Difficulty
        difficulty = 40.0 # Public CVE signatures are relatively easy to detect

        is_safety = asset_criticality_str == "Critical" or "safety" in zone_lower
        total_score, severity, rationale = RiskEngine.calculate_score(
            impact, exposure, exploitation, criticality, difficulty, is_safety_critical=is_safety
        )

        return {
            "impact_score": impact,
            "exposure_score": exposure,
            "exploitation_score": exploitation,
            "criticality_score": criticality,
            "difficulty_score": difficulty,
            "total_risk_score": total_score,
            "severity_label": severity,
            "rationale": rationale
        }

    @staticmethod
    def evaluate_ml_anomaly(
        anomaly_score: float,
        predicted_threat_type: str,
        asset_criticality_str: str,
        network_zone: str
    ) -> Dict[str, Any]:
        """Derive transparent multi-factor risk parameters from real-time ML anomaly inference."""
        # Impact: scales with anomaly score severity and physical threat type
        is_attack = predicted_threat_type not in ("Normal", "Anomaly", "0", 0, "Nominal")
        base_impact = anomaly_score * 85.0
        if is_attack and any(label in predicted_threat_type.lower() for label in ("overflow", "surge")):
            impact = min(100.0, base_impact + 20.0)
        else:
            impact = min(100.0, base_impact)

        # Exposure: based on Network Zone
        zone_lower = (network_zone or "").lower()
        if "enterprise" in zone_lower or "dmz" in zone_lower or "internet" in zone_lower:
            exposure = 80.0
        elif "supervisory" in zone_lower or "l3" in zone_lower:
            exposure = 65.0
        elif "control" in zone_lower or "l2" in zone_lower:
            exposure = 50.0
        else:
            exposure = 45.0

        # Exploitation Evidence: high anomaly score or verified attack pattern indicates live execution
        if is_attack and anomaly_score > 0.70:
            exploitation = 90.0
        elif anomaly_score > 0.50:
            exploitation = 65.0
        else:
            exploitation = 35.0

        # Asset Criticality
        crit_map = {"Critical": 95.0, "High": 80.0, "Medium": 50.0, "Low": 25.0}
        criticality = crit_map.get(asset_criticality_str, 50.0)

        # Detection Difficulty: multivariable ML anomalies are moderately subtle
        difficulty = 65.0

        is_safety = asset_criticality_str == "Critical" or "safety" in zone_lower or is_attack
        total_score, severity, rationale = RiskEngine.calculate_score(
            impact, exposure, exploitation, criticality, difficulty, is_safety_critical=is_safety
        )

        return {
            "impact_score": impact,
            "exposure_score": exposure,
            "exploitation_score": exploitation,
            "criticality_score": criticality,
            "difficulty_score": difficulty,
            "total_risk_score": total_score,
            "severity_label": severity,
            "rationale": f"ML Layer 4 Inference: {predicted_threat_type} (Score: {anomaly_score:.2f}). {rationale}"
        }
