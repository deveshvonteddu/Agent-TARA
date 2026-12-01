from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.models import AuditEvent
from app.schemas.schemas import AuditEventOut, AuditVerifyResponse
from app.services.audit_service import AuditService

router = APIRouter(prefix="/audit", tags=["Cryptographic Audit & Integrity"])

@router.get("/events", response_model=List[AuditEventOut])
def get_audit_events(
    limit: int = Query(100, ge=1, le=500),
    offset: int = 0,
    db: Session = Depends(get_db)
):
    """Retrieve chronologically ordered cryptographically hash-chained audit records."""
    return db.query(AuditEvent).order_by(AuditEvent.sequence.desc()).offset(offset).limit(limit).all()

@router.post("/verify", response_model=AuditVerifyResponse)
def verify_audit_integrity(db: Session = Depends(get_db)):
    """
    Cryptographically verify the entire audit log hash chain.
    Re-computes every block digest from genesis (000...0) to latest sequence.
    """
    res = AuditService.verify_chain_integrity(db)
    return AuditVerifyResponse(**res)
