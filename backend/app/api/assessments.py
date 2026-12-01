from typing import List, Optional, Dict, Any
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Body
from sqlalchemy.orm import Session
from sqlalchemy import case, or_, select

from app.database.session import get_db
from app.models.models import Asset, Finding, FindingEvidence, RiskAssessment, VerificationResult
from app.schemas.schemas import FindingOut
from app.services.finding_assurance import METADATA_RULE, METADATA_VERIFICATION, assurance_for
from app.assessment.engine import assessment_engine
from app.api.auth import get_current_user, get_current_user_flexible
from app.services.audit_service import AuditService
from app.services.push_alerts import dispatch_findings

router = APIRouter(prefix="", tags=["Security Assessment & Findings"])

@router.post("/assessments/run")
def run_security_assessment(
    background_tasks: BackgroundTasks,
    asset_id: Optional[str] = Query(None),
    payload: Optional[Dict[str, Any]] = Body(None),
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user_flexible)
):
    """Execute complete TARA security assessment engine checks across all assets, or target a specific asset."""
    supplied = [asset_id] if asset_id is not None else []
    if payload is not None and "asset_id" in payload:
        supplied.append(payload["asset_id"])
    if any(not isinstance(value, str) or not value.strip() or len(value) > 50 for value in supplied):
        raise HTTPException(status_code=422, detail="Asset ID must be a nonempty string of up to 50 characters.")
    if len(set(supplied)) > 1:
        raise HTTPException(status_code=422, detail="Conflicting assessment asset IDs.")
    target_id = supplied[0] if supplied else None
    if target_id is not None and db.get(Asset, target_id) is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    summary = assessment_engine.run_all_assessments(db, target_asset_id=target_id)
    
    AuditService.record_event(
        db,
        event_type="ASSESSMENT_SUITE_RUN",
        actor=current_user.username,
        details=summary
    )
    alert_ids = summary.pop("alert_finding_ids", [])
    if alert_ids:
        background_tasks.add_task(dispatch_findings, alert_ids, db.get_bind())
    return summary

@router.get("/findings", response_model=List[FindingOut])
def list_findings(
    severity: Optional[str] = None,
    category: Optional[str] = None,
    status_filter: Optional[str] = None,
    remediation_status: Optional[str] = None,
    asset_id: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
    db: Session = Depends(get_db)
):
    def _clean(val: Optional[str]) -> Optional[str]:
        if not val:
            return None
        s = val.strip()
        if not s or s.lower() in ("undefined", "null", "all", "none"):
            return None
        return s

    clean_sev = _clean(severity)
    clean_cat = _clean(category)
    clean_status = _clean(status_filter)
    clean_rem = _clean(remediation_status)
    clean_asset_id = _clean(asset_id)

    query = db.query(Finding)
    if clean_sev:
        query = query.filter(Finding.severity.ilike(clean_sev))
    if clean_cat:
        query = query.filter(Finding.category.ilike(clean_cat))
    if clean_status:
        effective_status = case(
            ((Finding.category == "Vulnerability Intelligence") & (Finding.status == "Confirmed"), "Suspected"),
            else_=Finding.status,
        )
        query = query.filter(effective_status.ilike(clean_status))
    if clean_rem:
        evidence = select(VerificationResult.id).where(
            VerificationResult.finding_id == Finding.id,
            VerificationResult.passed.is_(True),
            VerificationResult.verification_method == METADATA_VERIFICATION,
        ).exists()
        effective_remediation = case(
            ((Finding.remediation_status == "Verified resolved")
             & ~((Finding.detection_method == METADATA_RULE) & evidence), "Recorded complete (unverified)"),
            else_=Finding.remediation_status,
        )
        query = query.filter(effective_remediation.ilike(clean_rem))
    if clean_asset_id:
        query = query.filter(Finding.asset_id == clean_asset_id)

    findings = query.order_by(Finding.risk_score.desc()).offset(offset).limit(limit).all()
    return [FindingOut.model_validate(finding).model_copy(update=assurance_for(finding)) for finding in findings]

@router.get("/findings/{finding_id}", response_model=FindingOut)
def get_finding_detail(finding_id: str, db: Session = Depends(get_db)):
    finding = db.query(Finding).filter(Finding.id == finding_id).first()
    if not finding:
        raise HTTPException(status_code=404, detail="Finding not found")
    return FindingOut.model_validate(finding).model_copy(update=assurance_for(finding))
