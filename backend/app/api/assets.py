import csv
import io
import uuid
import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, status
from sqlalchemy.orm import Session
from sqlalchemy import or_

from app.database.session import get_db
from app.models.models import Asset, ElectricityTelemetry, Finding
from app.schemas.schemas import AssetCreate, AssetUpdate, AssetOut
from app.api.auth import get_current_user, get_current_user_flexible
from app.services.audit_service import AuditService

router = APIRouter(prefix="/assets", tags=["Asset Inventory"])

def _format_asset_out(a: Asset, cnt: int = 0) -> AssetOut:
    return AssetOut(
        id=a.id,
        name=a.name,
        asset_type=a.asset_type,
        domain=a.domain,
        manufacturer=a.manufacturer,
        product_model=a.product_model,
        software_version=a.software_version,
        ip_address=a.ip_address,
        location=a.location,
        description=a.description,
        network_zone=a.network_zone,
        criticality=a.criticality,
        status=a.status,
        data_source=a.data_source,
        last_seen=a.last_seen,
        created_at=a.created_at,
        updated_at=a.updated_at,
        finding_count=cnt
    )

def validate_domain(domain):
    domains = {value.casefold(): value for value in ("Water", "Electricity", "IT/OT Network")}
    if not isinstance(domain, str) or domain.strip().casefold() not in domains:
        raise ValueError("Asset domain must be Water, Electricity, or IT/OT Network.")
    return domains[domain.strip().casefold()]


@router.get("", response_model=List[AssetOut])
def list_assets(
    domain: Optional[str] = None,
    criticality: Optional[str] = None,
    status_filter: Optional[str] = None,
    search: Optional[str] = None,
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

    clean_domain = _clean(domain)
    clean_crit = _clean(criticality)
    clean_status = _clean(status_filter)
    clean_search = _clean(search)

    query = db.query(Asset)
    if clean_domain:
        query = query.filter(Asset.domain.ilike(f"%{clean_domain}%"))
    if clean_crit:
        query = query.filter(Asset.criticality.ilike(clean_crit))
    if clean_status:
        query = query.filter(Asset.status.ilike(clean_status))
    if clean_search:
        s = f"%{clean_search}%"
        query = query.filter(
            or_(
                Asset.id.ilike(s),
                Asset.name.ilike(s),
                Asset.manufacturer.ilike(s),
                Asset.product_model.ilike(s),
                Asset.software_version.ilike(s),
                Asset.ip_address.ilike(s),
                Asset.location.ilike(s),
                Asset.description.ilike(s)
            )
        )
    
    assets = query.order_by(Asset.created_at.desc()).offset(offset).limit(limit).all()
    results = []
    for a in assets:
        cnt = db.query(Finding).filter(Finding.asset_id == a.id).count()
        results.append(_format_asset_out(a, cnt))
    return results

@router.post("", response_model=AssetOut)
def create_asset(
    asset_in: AssetCreate,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user_flexible)
):
    try:
        domain = validate_domain(asset_in.domain)
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc

    # 1. Clean & validate Asset ID
    raw_id = (asset_in.id or "").strip()
    if raw_id:
        asset_id = raw_id
    else:
        domain_prefix = domain[:3].upper()
        asset_id = f"AST-{domain_prefix}-{uuid.uuid4().hex[:6].upper()}"
    
    existing = db.query(Asset).filter(Asset.id == asset_id).first()
    if existing:
        raise HTTPException(
            status_code=400,
            detail=f"Asset with ID '{asset_id}' already exists. Please specify a unique identifier."
        )

    # 2. Check for duplicate IP address if provided
    clean_ip = (asset_in.ip_address or "").strip() or None
    if clean_ip:
        ip_conflict = db.query(Asset).filter(Asset.ip_address == clean_ip).first()
        if ip_conflict:
            raise HTTPException(
                status_code=400,
                detail=f"IP Address '{clean_ip}' is already assigned to asset '{ip_conflict.name}' ({ip_conflict.id}). Duplicate IP addresses are not permitted within industrial OT network segments."
            )

    new_asset = Asset(
        id=asset_id,
        name=asset_in.name.strip(),
        asset_type=asset_in.asset_type,
        domain=domain,
        manufacturer=asset_in.manufacturer.strip(),
        product_model=asset_in.product_model.strip(),
        software_version=(asset_in.software_version or "1.0.0").strip(),
        ip_address=clean_ip,
        location=(asset_in.location or "").strip() or None,
        description=(asset_in.description or "").strip() or None,
        network_zone=asset_in.network_zone,
        criticality=asset_in.criticality,
        status=asset_in.status,
        data_source=asset_in.data_source or "Manual Entry"
    )
    db.add(new_asset)
    db.commit()
    db.refresh(new_asset)

    AuditService.record_event(
        db,
        event_type="ASSET_CREATED",
        actor=current_user.username,
        details={"asset_id": asset_id, "name": new_asset.name, "domain": new_asset.domain, "ip": clean_ip}
    )

    return _format_asset_out(new_asset, 0)

@router.get("/{asset_id}", response_model=AssetOut)
def get_asset(asset_id: str, db: Session = Depends(get_db)):
    asset = db.query(Asset).filter(Asset.id == asset_id).first()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    cnt = db.query(Finding).filter(Finding.asset_id == asset.id).count()
    return _format_asset_out(asset, cnt)

@router.put("/{asset_id}", response_model=AssetOut)
def update_asset(
    asset_id: str,
    asset_in: AssetUpdate,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user_flexible)
):
    asset = db.query(Asset).filter(Asset.id == asset_id).first()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    update_data = asset_in.model_dump(exclude_unset=True)
    if "domain" in update_data:
        try:
            update_data["domain"] = validate_domain(update_data["domain"])
        except ValueError as exc:
            raise HTTPException(422, detail=str(exc)) from exc
    if "ip_address" in update_data and update_data["ip_address"]:
        clean_ip = update_data["ip_address"].strip()
        ip_conflict = db.query(Asset).filter(Asset.ip_address == clean_ip, Asset.id != asset_id).first()
        if ip_conflict:
            raise HTTPException(
                status_code=400,
                detail=f"IP Address '{clean_ip}' is already in use by asset '{ip_conflict.name}' ({ip_conflict.id})."
            )
        update_data["ip_address"] = clean_ip

    for field, val in update_data.items():
        setattr(asset, field, val)

    asset.updated_at = datetime.datetime.now(datetime.timezone.utc)
    db.commit()
    db.refresh(asset)

    AuditService.record_event(
        db,
        event_type="ASSET_UPDATED",
        actor=current_user.username,
        details={"asset_id": asset_id, "updated_fields": list(update_data.keys())}
    )

    cnt = db.query(Finding).filter(Finding.asset_id == asset.id).count()
    return _format_asset_out(asset, cnt)

@router.delete("/{asset_id}")
def delete_asset(
    asset_id: str,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user_flexible)
):
    asset = db.query(Asset).filter(Asset.id == asset_id).first()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    # Keep historical readings even if SQLite foreign key enforcement is disabled.
    db.query(ElectricityTelemetry).filter(ElectricityTelemetry.asset_id == asset_id).update(
        {ElectricityTelemetry.asset_id: None}, synchronize_session=False
    )
    db.delete(asset)
    db.commit()

    AuditService.record_event(
        db,
        event_type="ASSET_DELETED",
        actor=current_user.username,
        details={"asset_id": asset_id, "name": asset.name}
    )

    return {"message": f"Asset '{asset_id}' deleted successfully"}

@router.post("/import/csv")
async def import_assets_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Import assets from uploaded CSV file with schema validation."""
    content = await file.read()
    try:
        text = content.decode("utf-8")
        reader = csv.DictReader(io.StringIO(text))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to read CSV file: {str(e)}")

    imported_count = 0
    errors = []
    
    for row_idx, row in enumerate(reader):
        try:
            name = row.get("name") or row.get("Name")
            asset_type = row.get("asset_type") or row.get("Asset_Type") or "PLC"
            domain = validate_domain(row.get("domain") or row.get("Domain") or "Water")
            mfg = row.get("manufacturer") or row.get("Manufacturer") or "Schneider Electric"
            model = row.get("product_model") or row.get("Product_Model") or "Modicon M340"
            version = row.get("software_version") or row.get("Software_Version") or "v3.20"
            zone = row.get("network_zone") or row.get("Network_Zone") or "Control Zone (L2)"
            crit = row.get("criticality") or row.get("Criticality") or "High"
            
            if not name:
                errors.append(f"Row {row_idx+1}: Missing required 'name' field")
                continue

            asset_id = row.get("id") or row.get("Asset_ID") or f"AST-{domain[:3].upper()}-{1000 + row_idx}"
            
            existing = db.query(Asset).filter(Asset.id == asset_id).first()
            if not existing:
                a = Asset(
                    id=asset_id,
                    name=name,
                    asset_type=asset_type,
                    domain=domain,
                    manufacturer=mfg,
                    product_model=model,
                    software_version=version,
                    network_zone=zone,
                    criticality=crit,
                    status="Operational",
                    data_source="CSV Import"
                )
                db.add(a)
                imported_count += 1
        except Exception as e:
            errors.append(f"Row {row_idx+1}: {str(e)}")

    db.commit()

    AuditService.record_event(
        db,
        event_type="ASSETS_IMPORTED_CSV",
        actor=current_user.username,
        details={"imported_count": imported_count, "filename": file.filename}
    )

    return {
        "success": True,
        "imported_count": imported_count,
        "errors": errors
    }
