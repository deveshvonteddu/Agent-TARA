import json
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from typing import Dict, Any
import httpx
from sqlalchemy import func

from app.core.config import settings
from app.integrations.cisa_client import active_kev_records
from app.integrations.cve_id import normalize_cve_id
from app.models.models import VulnerabilityRecord, CveCache, CisaKevRecord

VERIFIED_SOURCE = "NVD CVE API 2.0 (verified response)"
DETAIL_TTL = timedelta(days=7)
DETAIL_STALE_LIMIT = timedelta(days=30)
SEARCH_TTL = timedelta(hours=12)
SEARCH_STALE_LIMIT = timedelta(days=7)


class NvdError(Exception):
    def __init__(self, status, code, message, retry_after=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.retry_after = retry_after

    @property
    def allows_stale(self):
        return self.code in {"nvd_upstream_unavailable", "nvd_connection_failed", "nvd_timeout"}


def retry_after(response):
    value = response.headers.get("Retry-After", "").strip()
    if value.isascii() and value.isdigit() and len(value) <= 10:
        return value
    try:
        if value and parsedate_to_datetime(value).tzinfo is not None:
            return value
    except (TypeError, ValueError, OverflowError):
        pass
    return None


def age(timestamp):
    if timestamp is None:
        return timedelta.max
    return datetime.now(timezone.utc) - (
        timestamp.replace(tzinfo=timezone.utc) if timestamp.tzinfo is None else timestamp
    )


class NvdClient:
    def __init__(self):
        self.base_url = settings.NVD_BASE_URL
        self.api_key = settings.NVD_API_KEY

    def _get_headers(self):
        headers = {"User-Agent": "TARA-Cybersecurity-Platform/1.0"}
        if self.api_key:
            headers["apiKey"] = self.api_key
        return headers

    async def _request(self, params, timeout):
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.get(self.base_url, params=params, headers=self._get_headers())
        except httpx.TimeoutException as exc:
            raise NvdError(504, "nvd_timeout", "NVD did not respond in time.") from exc
        except httpx.DecodingError as exc:
            raise NvdError(502, "nvd_invalid_response", "NVD returned an invalid response.") from exc
        except httpx.RequestError as exc:
            raise NvdError(503, "nvd_connection_failed", "Could not connect to NVD.") from exc

        if response.status_code == 429:
            raise NvdError(429, "nvd_rate_limited", "NVD rate limit reached. Try again later.", retry_after(response))
        if response.status_code >= 500:
            raise NvdError(503, "nvd_upstream_unavailable", "NVD is temporarily unavailable.", retry_after(response))
        if response.status_code != 200:
            raise NvdError(502, "nvd_upstream_rejected", "NVD rejected the request.")
        try:
            data = response.json()
            total = data["totalResults"]
            items = data["vulnerabilities"]
            if (type(total) is not int or not isinstance(items, list)
                or total < len(items) or bool(total) != bool(items)):
                raise ValueError("Inconsistent result count")
            return total, [self._parse_nvd_item(row["cve"]) for row in items]
        except (AttributeError, KeyError, TypeError, ValueError, IndexError) as exc:
            raise NvdError(502, "nvd_invalid_response", "NVD returned an invalid response.") from exc

    async def test_connection(self):
        try:
            await self._request({"resultsPerPage": 1}, timeout=10.0)
        except NvdError as exc:
            return {"success": False, "status_code": exc.status, "error": exc.code, "message": str(exc)}
        return {"success": True, "status_code": 200, "message": "NIST NVD API reachable."}

    def _with_kev(self, db, results):
        if not results:
            return results
        ids = {item["cve_id"] for item in results}
        listed = {cve_id for (cve_id,) in active_kev_records(db).with_entities(
            func.upper(CisaKevRecord.cve_id)
        ).filter(func.upper(CisaKevRecord.cve_id).in_(ids))}
        return [{**item, "is_cisa_kev": item["cve_id"] in listed} for item in results]

    def _cached_detail(self, row):
        return {
            "cve_id": row.cve_id.upper(), "description": row.description,
            "cvss_score": row.cvss_score, "severity": row.severity,
            "published_date": row.published_date, "last_modified_date": row.last_modified_date,
            "affected_products": json.loads(row.affected_products or "[]"),
            "references": json.loads(row.references_json or "[]"),
            "weaknesses": row.weaknesses, "source": row.source,
            "cached": True, "stale": False, "retrieved_at": row.retrieved_at.isoformat(),
        }

    async def fetch_cve_by_id(self, cve_id, db):
        cve_id = normalize_cve_id(cve_id)
        row = db.query(VulnerabilityRecord).filter(func.upper(VulnerabilityRecord.cve_id) == cve_id).first()
        verified = row is not None and row.source == VERIFIED_SOURCE
        if verified and age(row.retrieved_at) < DETAIL_TTL:
            return self._with_kev(db, [self._cached_detail(row)])[0]
        try:
            total, results = await self._request({"cveId": cve_id}, timeout=12.0)
            if total and (total != 1 or len(results) != 1 or results[0]["cve_id"] != cve_id):
                raise NvdError(502, "nvd_invalid_response", "NVD returned an unexpected CVE.")
        except NvdError as exc:
            if verified and age(row.retrieved_at) < DETAIL_STALE_LIMIT and exc.allows_stale:
                detail = self._with_kev(db, [self._cached_detail(row)])[0]
                return {**detail, "stale": True, "upstream_error": exc.code, "error_notice": str(exc)}
            raise
        if total == 0:
            if verified and row.retrieved_at is not None:
                row.retrieved_at = None
                db.commit()
            return None
        now = datetime.now(timezone.utc)
        result = self._with_kev(db, results)[0]
        self._store_records(db, [result], now, existing_rows={cve_id: row} if row else {})
        db.commit()
        return {**result, "cached": False, "stale": False, "retrieved_at": now.isoformat()}

    async def search_cves(self, keyword, limit, db):
        # A new namespace distinguishes validated search responses from legacy payloads.
        key = f"nvd_v2_search_{limit}_{keyword}"
        entry = db.query(CveCache).filter_by(query_key=key).first()
        if entry and age(entry.cached_at) < SEARCH_TTL:
            result = json.loads(entry.response_json)
            return {**result, "source": "local_cache", "cached": True, "stale": False,
                    "results": self._with_kev(db, result["results"])}
        try:
            total, results = await self._request({"resultsPerPage": limit, "keywordSearch": keyword}, timeout=15.0)
        except NvdError as exc:
            if entry and age(entry.cached_at) < SEARCH_STALE_LIMIT and exc.allows_stale:
                result = json.loads(entry.response_json)
                if result["results"]:
                    return {**result, "source": "local_cache_fallback", "cached": True, "stale": True,
                            "results": self._with_kev(db, result["results"]),
                            "upstream_error": exc.code, "error_notice": f"{exc} Showing stale cached results."}
            raise
        now = datetime.now(timezone.utc)
        results = self._with_kev(db, results)
        result = {"total_results": total, "results": results, "source": "live_nvd_api",
                  "timestamp": now.isoformat(), "cached": False, "stale": False}
        if results:
            self._store_records(db, results, now)
            if entry is None:
                entry = CveCache(query_key=key)
                db.add(entry)
            entry.response_json = json.dumps(result)
            entry.cached_at = now
        elif entry is not None:
            db.delete(entry)
        db.commit()
        return result

    def _store_records(self, db, records, now, existing_rows=None):
        if existing_rows is None:
            ids = {record["cve_id"] for record in records}
            existing_rows = {row.cve_id.upper(): row for row in db.query(VulnerabilityRecord).filter(
                func.upper(VulnerabilityRecord.cve_id).in_(ids)
            )}
        for result in records:
            cve_id = result["cve_id"]
            row = existing_rows.get(cve_id)
            if row is None:
                row = VulnerabilityRecord(cve_id=cve_id)
                db.add(row)
                existing_rows[cve_id] = row
            for attr in ("description", "cvss_score", "severity", "published_date", "last_modified_date",
                         "weaknesses", "is_cisa_kev", "source"):
                setattr(row, attr, result[attr])
            row.affected_products = json.dumps(result["affected_products"])
            row.references_json = json.dumps(result["references"])
            row.retrieved_at = now

    def _parse_nvd_item(self, item: Dict[str, Any]) -> Dict[str, Any]:
        cve_id = normalize_cve_id(item["id"])
        
        # Descriptions
        descriptions = item.get("descriptions", [])
        desc_text = "No description provided."
        for d in descriptions:
            if d.get("lang") == "en":
                desc_text = d.get("value", "")
                break

        # CVSS Metrics
        metrics = item.get("metrics", {})
        cvss_score = None
        severity = "UNKNOWN"
        
        # Check CVSS v3.1, v3.0, then v2
        if "cvssMetricV31" in metrics and metrics["cvssMetricV31"]:
            data_v31 = metrics["cvssMetricV31"][0].get("cvssData", {})
            cvss_score = data_v31.get("baseScore")
            severity = data_v31.get("baseSeverity", "UNKNOWN")
        elif "cvssMetricV30" in metrics and metrics["cvssMetricV30"]:
            data_v30 = metrics["cvssMetricV30"][0].get("cvssData", {})
            cvss_score = data_v30.get("baseScore")
            severity = data_v30.get("baseSeverity", "UNKNOWN")
        elif "cvssMetricV2" in metrics and metrics["cvssMetricV2"]:
            data_v2 = metrics["cvssMetricV2"][0].get("cvssData", {})
            cvss_score = data_v2.get("baseScore")
            severity = metrics["cvssMetricV2"][0].get("baseSeverity", "UNKNOWN")

        # Affected products (CPEs)
        products = []
        configurations = item.get("configurations", [])
        for conf in configurations:
            for node in conf.get("nodes", []):
                for match in node.get("cpeMatch", []):
                    cpe = match.get("criteria", "")
                    if cpe:
                        products.append(cpe)

        # References
        references = [r.get("url") for r in item.get("references", []) if r.get("url")]

        # Weaknesses (CWE)
        weaknesses = []
        for w in item.get("weaknesses", []):
            for d in w.get("description", []):
                val = d.get("value")
                if val and val != "NVD-CWE-noinfo":
                    weaknesses.append(val)

        if not isinstance(desc_text, str) or any(not isinstance(v, str) for v in products + references):
            raise ValueError("Invalid vulnerability fields")
        if cvss_score is not None and (type(cvss_score) not in (int, float) or not 0 <= cvss_score <= 10):
            raise ValueError("Invalid CVSS score")
        if any(item.get(key) is not None and not isinstance(item[key], str) for key in ("published", "lastModified")):
            raise ValueError("Invalid vulnerability dates")

        return {
            "cve_id": cve_id,
            "description": desc_text,
            "cvss_score": cvss_score,
            "severity": severity.upper() if severity else "UNKNOWN",
            "published_date": item.get("published"),
            "last_modified_date": item.get("lastModified"),
            "affected_products": products[:15],
            "references": references[:10],
            "weaknesses": ", ".join(weaknesses[:3]) if weaknesses else "CWE-Unspecified",
            "is_cisa_kev": False,
            "source": VERIFIED_SOURCE
        }



nvd_client = NvdClient()
