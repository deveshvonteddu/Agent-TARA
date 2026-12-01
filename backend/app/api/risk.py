from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database.session import get_db
from app.models.models import Finding, RiskAssessment, Asset, VulnerabilityRecord
from app.services.risk_engine import RiskEngine
from app.services.risk_provenance import factor_provenance

router = APIRouter(prefix="/risk", tags=["Risk Assessment"])

@router.get("/summary")
def get_risk_summary(db: Session = Depends(get_db)):
    """Aggregate risk profile across all assessed infrastructure findings."""
    total_findings = db.query(Finding).count()
    
    avg_score = db.query(func.avg(Finding.risk_score)).scalar() or 0.0
    max_score = db.query(func.max(Finding.risk_score)).scalar() or 0.0

    critical_count = db.query(Finding).filter(Finding.severity == "Critical").count()
    high_count = db.query(Finding).filter(Finding.severity == "High").count()
    medium_count = db.query(Finding).filter(Finding.severity == "Medium").count()
    low_count = db.query(Finding).filter(Finding.severity == "Low").count()
    info_count = db.query(Finding).filter(Finding.severity == "Informational").count()

    # Top high risk findings
    top_risks = db.query(Finding).order_by(Finding.risk_score.desc()).limit(5).all()

    return {
        "formula": {
            "equation": "Risk Score = 0.30×Impact + 0.25×Exposure + 0.20×Exploitation + 0.15×Criticality + 0.10×Difficulty",
            "weights": RiskEngine.WEIGHTS,
            "thresholds": "0-19: Informational, 20-39: Low, 40-59: Medium, 60-79: High, 80-100: Critical"
        },
        "metrics": {
            "total_assessed_findings": total_findings,
            "average_risk_score": round(float(avg_score), 1),
            "peak_risk_score": round(float(max_score), 1),
            "distribution": {
                "Critical": critical_count,
                "High": high_count,
                "Medium": medium_count,
                "Low": low_count,
                "Informational": info_count
            }
        },
        "top_findings": [
            {
                "id": f.id,
                "title": f.title,
                "severity": f.severity,
                "risk_score": f.risk_score,
                "category": f.category,
                "asset_id": f.asset_id
            }
            for f in top_risks
        ]
    }

@router.get("/{finding_id}")
def get_finding_risk_detail(finding_id: str, db: Session = Depends(get_db)):
    """Retrieve detailed 5-factor mathematical breakdown and rationale for a specific finding."""
    risk = db.query(RiskAssessment).filter(RiskAssessment.finding_id == finding_id).first()
    if not risk:
        # Check if finding exists
        fnd = db.query(Finding).filter(Finding.id == finding_id).first()
        if not fnd:
            raise HTTPException(status_code=404, detail="Finding not found")
        # Return fallback risk calculation
        eval_risk = RiskEngine.evaluate_cve_finding(
            cvss_score=fnd.risk_score / 10.0,
            is_cisa_kev=False,
            asset_criticality_str="High",
            network_zone="Control Zone (L2)"
        )
        eval_risk.update({"is_reconstructed": True, "stored_finding_score": fnd.risk_score,
                          "provenance": {"basis": "No saved five-factor assessment exists. These fallback values are hypothetical reconstruction, not original evidence.", "factors": []}})
        return eval_risk
    
    finding = db.get(Finding, finding_id)
    provenance = factor_provenance(finding, risk)
    asset = db.get(Asset, finding.asset_id) if finding.asset_id else None
    provenance["current_inventory_context"] = {"network_zone": asset.network_zone, "criticality": asset.criticality,
        "domain": asset.domain, "note": "Current inventory, not a retained assessment-time snapshot."} if asset else None
    vulnerability = db.query(VulnerabilityRecord).filter_by(cve_id=finding.cve_id).first() if finding.cve_id else None
    provenance["current_intelligence_context"] = {"cvss_base_score": vulnerability.cvss_score,
        "kev_flag": vulnerability.is_cisa_kev,
        "provenance": "Verified NVD response record" if vulnerability.source == "NVD CVE API 2.0 (verified response)" else "Seed/legacy or otherwise unverified stored record",
        "note": "Current stored intelligence; not proof of original inputs or current external availability."} if vulnerability else None
    return {
        "finding_id": risk.finding_id,
        "impact_score": risk.impact_score,
        "exposure_score": risk.exposure_score,
        "exploitation_score": risk.exploitation_score,
        "criticality_score": risk.criticality_score,
        "difficulty_score": risk.difficulty_score,
        "total_risk_score": risk.total_risk_score,
        "severity_label": risk.severity_label,
        "rationale": risk.rationale,
        "assessed_at": risk.assessed_at,
        "is_reconstructed": False,
        "provenance": provenance
    }
