from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from app.database.session import get_db
from app.integrations.nvd_client import nvd_client, NvdError
from app.integrations.cve_id import normalize_cve_id
from app.integrations.cisa_client import cisa_client
from app.api.auth import get_current_user
from app.services.audit_service import AuditService

router = APIRouter(prefix="/intelligence", tags=["Vulnerability Intelligence"])

async def nvd_result(operation, db):
    try:
        return await operation
    except NvdError as exc:
        headers = {"Retry-After": exc.retry_after} if exc.retry_after else None
        raise HTTPException(exc.status, detail={"code": exc.code, "message": str(exc)}, headers=headers) from exc
    except (SQLAlchemyError, ValueError, KeyError, TypeError) as exc:
        db.rollback()
        raise HTTPException(500, detail={"code": "intelligence_internal_error",
                                         "message": "Could not read or store vulnerability intelligence."}) from exc


def search_keyword(value):
    keyword = value.strip()
    if len(keyword) < 2:
        raise HTTPException(422, detail="Search keyword must contain at least two characters.")
    return keyword


@router.get("/cves")
async def get_cves(
    keyword: Optional[str] = Query(None, min_length=2, max_length=200, description="Search keyword, e.g. 'scada', 'modbus', 'siemens'"),
    limit: int = Query(15, ge=1, le=50),
    db: Session = Depends(get_db)
):
    """Retrieve vulnerability intelligence from NVD API, utilizing verified local cache when offline."""
    term = search_keyword(keyword) if keyword is not None else "industrial control"
    return await nvd_result(nvd_client.search_cves(keyword=term, limit=limit, db=db), db)

@router.get("/cves/{cve_id}")
async def get_cve_detail(
    cve_id: str,
    db: Session = Depends(get_db)
):
    """Get single CVE details including CVSS scores, CPEs, and CISA KEV status."""
    try:
        cve_id = normalize_cve_id(cve_id)
    except ValueError as exc:
        raise HTTPException(422, detail="Invalid CVE identifier.") from exc
    detail = await nvd_result(nvd_client.fetch_cve_by_id(cve_id=cve_id, db=db), db)
    if not detail:
        raise HTTPException(status_code=404, detail=f"Vulnerability record for '{cve_id}' not found.")
    return detail

@router.get("/search")
async def search_intelligence(
    q: str = Query(..., min_length=2, max_length=200),
    limit: int = Query(15, ge=1, le=50),
    db: Session = Depends(get_db)
):
    """Search CVEs and CISA advisories by keyword."""
    return await nvd_result(nvd_client.search_cves(keyword=search_keyword(q), limit=limit, db=db), db)

@router.post("/cisa/sync")
async def trigger_cisa_sync(
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Synchronize official CISA Known Exploited Vulnerabilities catalog to local database."""
    res = await cisa_client.sync_catalog(db)
    if res.get("success"):
        AuditService.record_event(
            db,
            event_type="CISA_KEV_CATALOG_SYNC",
            actor=current_user.username,
            details={"synced_count": res.get("total_synced_this_batch"), "total": res.get("total_in_db")}
        )
    return res

@router.get("/cisa/status")
def get_cisa_status(db: Session = Depends(get_db)):
    """Get current synchronization status of CISA KEV feed."""
    return cisa_client.get_status(db)

@router.get("/cisa/list")
def list_cisa_records(
    keyword: Optional[str] = Query(None, max_length=200),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db)
):
    """Query localized CISA KEV records with keyword filtering."""
    return cisa_client.search(db, keyword=keyword, limit=limit, offset=offset)
