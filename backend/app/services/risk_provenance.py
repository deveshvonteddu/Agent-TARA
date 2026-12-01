"""Explain saved risk factors without recomputing or rewriting historical inputs."""
import json
from app.services.risk_engine import RiskEngine

def factor_provenance(finding, risk):
    hydraulic = finding.id.startswith("FND-ANOM-")
    ml = finding.category == "Anomaly" or finding.id.startswith("FND-ML-")
    if hydraulic:
        impact = "Hydraulic rule uses fixed pseudo-CVSS 7.8, giving Impact 78; breach magnitude does not continuously scale impact. Historical stored values are retained."
    elif ml:
        impact = "ML rule: min(100, 85 × normalized Isolation Forest score + bonus); bonus 20 only for overflow/surge labels. Original full-precision input is not necessarily retained."
    elif finding.cve_id:
        impact = "Stored CVSS base score × 10 (missing CVSS defaults to 50). A saved score alone does not prove a verified NVD response."
    elif finding.id.startswith("FND-STALE-"):
        impact = "Stale telemetry rule uses fixed pseudo-CVSS 6.0, giving Impact 60."
    elif finding.id.startswith("FND-METADATA-"):
        impact = "Metadata rule uses fixed pseudo-CVSS 3.5, giving Impact 35."
    else:
        impact = "Saved assessment factor; original derivation is not retained for this historical finding."
    exposure = ("ML zone text mapping: enterprise/DMZ/internet 80; supervisory/L3 65; control/L2 50; otherwise 45."
                if ml else "CVE/rule zone text mapping: enterprise/DMZ/internet 85; supervisory/L3 60; control/L2/safety 40; otherwise 50. L1 has no dedicated rule.")
    exploitation = ("ML heuristic: named non-normal label and score >0.70 gives 90; otherwise score >0.50 gives 65; otherwise 35. This is not proof of exploitation."
                    if ml else "CVE/rule heuristic: KEV flag gives 95; otherwise Impact >70 gives 65, else 30. Hydraulic rules supply KEV=False. Not proof of local compromise.")
    sources = {"impact": impact, "exposure": exposure,
               "exploitation": exploitation,
               "criticality": "Asset inventory label at assessment time: Critical 95, High 80, Medium 50, Low 25; unknown defaults to 50. Original inventory snapshot may be absent.",
               "difficulty": "Fixed ML assumption: 65; not classifier confidence or measured monitoring coverage." if ml else "Fixed CVE/rule assumption: 40; not measured monitoring coverage."}
    factors = []
    for name, weight in RiskEngine.WEIGHTS.items():
        value = float(getattr(risk, name + "_score"))
        factors.append({"factor": name, "value": value, "weight": weight,
                        "contribution": round(weight * max(0, min(100, value)), 6), "source": sources[name]})
    references = []
    for evidence in finding.evidences:
        try:
            raw = json.loads(evidence.raw_payload or "null")
        except (TypeError, ValueError):
            raw = None
        if isinstance(raw, dict) and "record_id" in raw:
            references.append({key: raw[key] for key in ("table", "record_id", "timestamp", "asset_id", "is_simulated") if key in raw})
    return {"factors": factors, "basis": "Saved assessment factors; current inventory/intelligence changes do not retroactively rescore this record.",
            "original_input_snapshot_retained": False, "telemetry_references": references,
            "historical_telemetry_attribution_unverified": bool(ml and not references),
            "intelligence_note": "Vendor/product candidate and stored intelligence are not proof of firmware applicability or compromise." if finding.cve_id else None}
