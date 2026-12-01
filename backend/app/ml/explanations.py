"""
TARA ML Explainability & Attribution Module
Provides human-understandable interpretations, top contributing features,
and structured incident categorization for OT engineers.
"""

from typing import Dict, Any, List, Optional
import numpy as np

class FeatureExplainer:
    INCIDENT_TYPES = {
        "NORMAL": "Normal Baseline Operation",
        "STATISTICAL_ANOMALY": "Statistical Process Deviation",
        "PHYSICAL_BOUNDARY": "Physical Operating Limit Breach",
        "CYBER_ANOMALY": "Potential Cyber-Physical Attack",
        "REPLAY_OR_STALE": "Stale / Replay Telemetry Signature"
    }

    @staticmethod
    def explain_prediction(
        domain: str,
        features_dict: Dict[str, float],
        z_scores: Dict[str, float],
        anomaly_score: float,
        predicted_class: str = "Normal",
        confidence: float = 0.95,
        is_anomaly: Optional[bool] = None
    ) -> Dict[str, Any]:
        """
        Synthesizes model anomaly score, z-score deviations, and domain physics
        into an actionable, plain-English root-cause summary and recommended action.
        """
        # Sort features by highest z-score deviation
        sorted_contributors = sorted(
            z_scores.items(),
            key=lambda x: x[1],
            reverse=True
        )

        top_contributors = [
            {
                "feature": k,
                "current_value": round(float(features_dict.get(k, 0.0)), 2),
                "deviation_sigma": round(float(v), 2),
                "relative_impact": "High" if v >= 3.0 else ("Moderate" if v >= 2.0 else "Low")
            }
            for k, v in sorted_contributors[:4]
            if v >= 1.2 or anomaly_score > 0.5
        ]

        # Determine diagnostic category
        is_breach = False
        if domain.lower() == "water":
            # Check physical limits
            for k, val in features_dict.items():
                if k.startswith("L_T") and (val > 6.0 or val < 0.8):
                    is_breach = True
                if k.startswith("F_PU") and val > 170.0:
                    is_breach = True
                if k == "free_chlorine_mg_l" and val > 3.8:
                    is_breach = True
        else:
            # Electricity limits
            v = features_dict.get("voltage_v", 230.0)
            f = features_dict.get("frequency_hz", 50.0)
            thd = features_dict.get("thd_percent", 1.8)
            temp = features_dict.get("substation_temp_c", 45.0)
            if v > 265.0 or v < 185.0 or f > 52.0 or f < 48.0 or thd > 10.0 or temp > 85.0:
                is_breach = True

        if is_anomaly is False or (is_anomaly is None and anomaly_score < 0.40 and predicted_class == "Normal"):
            category = "NORMAL"
            severity = "Informational"
            summary = "The selected model did not flag this sample as anomalous."
            action = "Continue monitoring and assess any separate evidence of an abnormal condition."
        elif is_breach:
            category = "PHYSICAL_BOUNDARY"
            severity = "Critical" if anomaly_score > 0.80 else "High"
            summary = (
                f"Physical operating boundaries exceeded. Primary deviation observed on "
                f"'{top_contributors[0]['feature'] if top_contributors else 'process channel'}' "
                f"({top_contributors[0]['deviation_sigma'] if top_contributors else 'N/A'}σ from baseline)."
            )
            action = (
                "Have qualified operations staff verify the reading and follow the site response procedure. "
                "Dispatch field instrumentation team to verify transducer calibration and hydraulic/electrical line integrity."
            )
        elif predicted_class not in ("Normal", "Anomaly", "0", 0):
            category = "CYBER_ANOMALY"
            severity = "High" if anomaly_score > 0.70 else "Medium"
            summary = (
                f"The classifier assigned the incident label '{predicted_class}'. "
                f"Verify the label against independent telemetry and operational records."
            )
            action = (
                f"Inspect OT firewall logs (Purdue L2/L3 boundary), verify PLC setpoint checksums, "
                f"and check for unauthorized remote desktop or Modbus command injections on the network segment."
            )
        else:
            category = "STATISTICAL_ANOMALY"
            severity = "Medium"
            summary = (
                f"Statistical drift detected without an overt physical boundary breach. "
                f"Highest contributor: '{top_contributors[0]['feature'] if top_contributors else 'telemetry'}'."
            )
            action = "Monitor trend for persistent bias drift. Schedule sensor zero-point recalibration at next maintenance window."

        return {
            "diagnostic_category": category,
            "diagnostic_label": FeatureExplainer.INCIDENT_TYPES.get(category, category),
            "severity": severity,
            "anomaly_score": round(float(anomaly_score), 4),
            "predicted_threat_type": predicted_class,
            "confidence": round(float(confidence), 3),
            "top_contributing_features": top_contributors,
            "human_summary": summary,
            "recommended_investigation_action": action
        }
