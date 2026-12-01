import datetime
from uuid import uuid4
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.models import Finding, RemediationAction, VerificationResult, Asset
from app.schemas.schemas import (
    RemediationOut, RemediationApproveRequest, RemediationStartRequest,
    RemediationVerifyRequest, VerificationResultOut
)
from app.api.auth import get_current_user
from app.assessment.engine import metadata_gaps
from app.services.finding_assurance import METADATA_RULE, METADATA_VERIFICATION
from app.services.audit_service import AuditService

router = APIRouter(prefix="/remediations", tags=["Mitigation & Verification Center"])

@router.get("", response_model=List[RemediationOut])
def list_remediations(
    status_filter: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = db.query(RemediationAction)
    if status_filter:
        query = query.filter(RemediationAction.status == status_filter)
    return query.order_by(RemediationAction.created_at.desc()).all()

@router.post("/{finding_id}/approve")
def approve_remediation(
    finding_id: str,
    req: RemediationApproveRequest,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    finding = db.query(Finding).filter(Finding.id == finding_id).first()
    if not finding:
        raise HTTPException(status_code=404, detail="Finding not found")

    pending = db.query(RemediationAction).filter(
        RemediationAction.finding_id == finding_id,
        RemediationAction.status.in_(("Awaiting implementation", "In progress")),
    ).first()
    if pending:
        raise HTTPException(409, detail="This finding already has an active remediation.")
    action_id = f"REM-{uuid4().hex}"
    action = RemediationAction(
        id=action_id,
        finding_id=finding.id,
        action_type="Mitigation / Patch",
        description=finding.recommended_mitigation,
        assigned_to=req.assigned_to or "OT Security Team",
        approved_by=current_user.username,
        status="Awaiting implementation"
    )
    db.add(action)

    finding.remediation_status = "In progress"
    AuditService.record_event(
        db,
        event_type="REMEDIATION_APPROVED",
        actor=current_user.username,
        details={"finding_id": finding_id, "action_id": action_id, "approved_by": current_user.username}
    )

    return {"message": "Remediation action approved", "remediation_id": action_id}

@router.post("/{finding_id}/start")
def start_remediation(
    finding_id: str,
    req: RemediationStartRequest,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    action = db.query(RemediationAction).filter(RemediationAction.finding_id == finding_id).order_by(RemediationAction.created_at.desc()).first()
    if not action:
        raise HTTPException(status_code=404, detail="No approved remediation action found for this finding")

    if action.status != "Awaiting implementation":
        raise HTTPException(409, detail="Only an approved action awaiting implementation can be started.")

    action.status = "In progress"
    action.initiated_at = datetime.datetime.now(datetime.timezone.utc)
    AuditService.record_event(
        db,
        event_type="REMEDIATION_INITIATED",
        actor=current_user.username,
        details={"finding_id": finding_id, "action_id": action.id}
    )

    return {"message": "Remediation execution started", "action_id": action.id}

@router.post("/{finding_id}/complete")
def record_completion(finding_id: str, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    finding = db.get(Finding, finding_id)
    if finding is None:
        raise HTTPException(404, detail="Finding not found")
    action = db.query(RemediationAction).filter_by(finding_id=finding_id).order_by(
        RemediationAction.created_at.desc()
    ).first()
    if action is None or action.status != "In progress":
        raise HTTPException(409, detail="Only an in-progress remediation can be recorded complete.")
    previous_status = finding.remediation_status
    action.status = "Completed"
    action.completed_at = datetime.datetime.now(datetime.timezone.utc)
    finding.remediation_status = "Recorded complete"
    AuditService.record_event(
        db, event_type="REMEDIATION_COMPLETION_RECORDED", actor=current_user.username,
        details={"finding_id": finding_id, "action_id": action.id,
                 "previous_state": previous_status, "resulting_state": finding.remediation_status},
    )
    return {"new_status": finding.remediation_status, "verification_passed": False}


@router.post("/{finding_id}/verify")
def verify_remediation(
    finding_id: str,
    req: RemediationVerifyRequest,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """
    Recheck supported inventory metadata and record the observed result.
    """
    finding = db.query(Finding).filter(Finding.id == finding_id).first()
    if not finding:
        raise HTTPException(status_code=404, detail="Finding not found")

    if finding.detection_method != METADATA_RULE:
        raise HTTPException(409, detail="TARA cannot independently verify this finding from the available evidence.")
    asset = db.get(Asset, finding.asset_id) if finding.asset_id else None
    if asset is None:
        raise HTTPException(409, detail="The finding has no registered asset to verify.")

    missing = metadata_gaps(asset)
    previous_status = finding.remediation_status
    verification_passed = not missing
    evidence_notes = [
        f"Asset {asset.id} still has incomplete metadata: {', '.join(missing)}."
        if missing else f"Asset {asset.id} now has the required firmware, manufacturer and network-zone fields."
    ]

    action = db.query(RemediationAction).filter(RemediationAction.finding_id == finding_id).order_by(RemediationAction.created_at.desc()).first()
    if not action:
        action = RemediationAction(
            id=f"REM-{finding.id}-AUTO",
            finding_id=finding.id,
            action_type="Direct Verification",
            description=finding.recommended_mitigation,
            assigned_to=current_user.username,
            status="In progress"
        )
        db.add(action)
        db.flush()

    if req.notes:
        evidence_notes.append(f"Operator notes: {req.notes}")

    # Record Verification Result
    ver_res = VerificationResult(
        remediation_id=action.id,
        finding_id=finding.id,
        verification_method=METADATA_VERIFICATION,
        passed=verification_passed,
        verification_evidence=" | ".join(evidence_notes),
        verified_by=current_user.username
    )
    db.add(ver_res)

    if verification_passed:
        finding.remediation_status = "Verified resolved"
        finding.status = "Confirmed" # Remains historical confirmed finding with resolved remediation
        action.status = "Completed"
        action.completed_at = datetime.datetime.now(datetime.timezone.utc)
    else:
        finding.remediation_status = "Reopened"

    AuditService.record_event(
        db,
        event_type="REMEDIATION_VERIFIED",
        actor=current_user.username,
        details={
            "finding_id": finding_id,
            "passed": verification_passed,
            "verification_method": METADATA_VERIFICATION,
            "previous_state": previous_status,
            "resulting_state": finding.remediation_status,
            "verified_by": current_user.username,
            "evidence": " | ".join(evidence_notes)
        }
    )

    return {
        "success": True,
        "verification_passed": verification_passed,
        "new_status": finding.remediation_status,
        "evidence": " | ".join(evidence_notes)
    }
