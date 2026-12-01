import httpx
from datetime import date, datetime, timezone
from typing import Optional, Dict, Any
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.integrations.cve_id import normalize_cve_id
from app.models.models import CisaKevRecord, VulnerabilityRecord, IntegrationStatus

COMPLETE_SNAPSHOT = "Complete catalog synchronized"
FIELDS = {
    "vendor_project": "vendorProject", "product": "product", "vulnerability_name": "vulnerabilityName",
    "date_added": "dateAdded", "short_description": "shortDescription", "required_action": "requiredAction",
    "due_date": "dueDate", "notes": "notes",
}


def active_kev_records(db):
    """Use the last complete snapshot, retaining older rows for data preservation."""
    status = db.get(IntegrationStatus, "cisa")
    query = db.query(CisaKevRecord)
    if status and status.data_freshness == COMPLETE_SNAPSHOT and status.last_successful_sync:
        return query.filter(CisaKevRecord.synced_at == status.last_successful_sync)
    return query


class CatalogError(ValueError):
    pass


class CisaKevClient:
    def __init__(self):
        self.catalog_url = settings.CISA_KEV_URL

    async def test_connection(self):
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.head(self.catalog_url)
            if response.status_code in (200, 301, 302):
                return {"success": True, "status_code": response.status_code, "message": "CISA KEV catalog endpoint accessible."}
            return {"success": False, "status_code": response.status_code, "message": f"CISA KEV returned HTTP {response.status_code}."}
        except httpx.RequestError:
            return {"success": False, "message": "Could not connect to CISA KEV."}

    def _parse_catalog(self, response):
        try:
            data = response.json()
            items = data["vulnerabilities"]
            count = data["count"]
            if not isinstance(items, list) or type(count) is not int or count != len(items) or count == 0:
                raise ValueError()
            version = data.get("catalogVersion", "Unknown")
            if not isinstance(version, str):
                raise ValueError()
        except (ValueError, TypeError, KeyError) as exc:
            raise CatalogError("CISA KEV returned an invalid or incomplete catalog.") from exc

        records = {}
        duplicates = 0
        for index, item in enumerate(items, start=1):
            try:
                cve_id = normalize_cve_id(item["cveID"])
                fields = {column: item.get(source) for column, source in FIELDS.items()}
                if any(value is not None and not isinstance(value, str) for value in fields.values()):
                    raise ValueError()
                for field in ("date_added", "due_date"):
                    value = fields[field]
                    if value is not None and date.fromisoformat(value).isoformat() != value:
                        raise ValueError()
            except (ValueError, TypeError, KeyError) as exc:
                raise CatalogError(f"Invalid CISA KEV entry at position {index}.") from exc
            if cve_id in records:
                if records[cve_id] != fields:
                    raise CatalogError(f"Conflicting duplicate CISA KEV entry at position {index}.")
                duplicates += 1
            records[cve_id] = fields
        return records, count, version, duplicates

    def _status_row(self, db):
        status = db.get(IntegrationStatus, "cisa")
        if status is None:
            status = IntegrationStatus(id="cisa", service_name="CISA Known Exploited Vulnerabilities Catalog",
                                       config_requirements="Public JSON Feed - No API Key Required")
            db.add(status)
        return status

    async def sync_catalog(self, db: Session):
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(self.catalog_url)
            if response.status_code != 200:
                raise CatalogError(f"CISA KEV returned HTTP {response.status_code}.")
            records, count, version, duplicates = self._parse_catalog(response)
            now = datetime.now(timezone.utc)
            existing = {row.cve_id.upper(): row for row in db.query(CisaKevRecord)}
            for cve_id, fields in records.items():
                row = existing.get(cve_id)
                if row is None:
                    row = CisaKevRecord(cve_id=cve_id)
                    db.add(row)
                for field, value in fields.items():
                    setattr(row, field, value)
                row.synced_at = now

            db.flush()
            active_ids = select(func.upper(CisaKevRecord.cve_id)).where(CisaKevRecord.synced_at == now)
            db.query(VulnerabilityRecord).update(
                {VulnerabilityRecord.is_cisa_kev: func.upper(VulnerabilityRecord.cve_id).in_(active_ids)},
                synchronize_session=False,
            )
            status = self._status_row(db)
            status.status = "Healthy"
            status.last_error = None
            status.last_successful_sync = now
            status.records_retrieved = len(records)
            status.data_freshness = COMPLETE_SNAPSHOT
            stored_count = db.query(CisaKevRecord).count()
            db.commit()
        except (CatalogError, httpx.RequestError, SQLAlchemyError) as exc:
            db.rollback()
            if isinstance(exc, CatalogError):
                error = str(exc)
            elif isinstance(exc, httpx.RequestError):
                error = "Could not retrieve the CISA KEV catalog."
            else:
                error = "Could not store the CISA KEV catalog."
            try:
                status = self._status_row(db)
                status.status = "Error"
                status.last_error = error
                db.commit()
            except SQLAlchemyError:
                db.rollback()
            return {"success": False, "error": error, "message": error}

        return {
            "success": True, "catalog_version": version, "total_synced_this_batch": len(records),
            "total_in_db": stored_count, "count": count, "duplicate_entries": duplicates, "timestamp": now.isoformat(),
        }

    def get_status(self, db: Session) -> Dict[str, Any]:
        """Get current CISA KEV sync status and record counts."""
        total = active_kev_records(db).count()
        status_rec = db.query(IntegrationStatus).filter(IntegrationStatus.id == "cisa").first()
        return {
            "status": status_rec.status if status_rec else "Unsynchronized",
            "total_records": total,
            "last_synced": status_rec.last_successful_sync.isoformat() if status_rec and status_rec.last_successful_sync else None,
            "last_error": status_rec.last_error if status_rec else None,
            "data_freshness": status_rec.data_freshness if status_rec else "Pending initial sync"
        }

    def search(self, db: Session, keyword: Optional[str] = None, limit: int = 50, offset: int = 0) -> Dict[str, Any]:
        """Search CISA KEV records in local database."""
        query = active_kev_records(db)
        if keyword:
            kw = f"%{keyword}%"
            query = query.filter(
                (CisaKevRecord.cve_id.ilike(kw)) |
                (CisaKevRecord.vendor_project.ilike(kw)) |
                (CisaKevRecord.product.ilike(kw)) |
                (CisaKevRecord.short_description.ilike(kw))
            )
        total = query.count()
        items = query.order_by(CisaKevRecord.date_added.desc(), CisaKevRecord.cve_id).offset(offset).limit(limit).all()
        return {
            "total": total,
            "items": [
                {
                    "cve_id": r.cve_id,
                    "vendor_project": r.vendor_project,
                    "product": r.product,
                    "vulnerability_name": r.vulnerability_name,
                    "date_added": r.date_added,
                    "short_description": r.short_description,
                    "required_action": r.required_action,
                    "due_date": r.due_date,
                    "notes": r.notes
                }
                for r in items
            ]
        }



cisa_client = CisaKevClient()
