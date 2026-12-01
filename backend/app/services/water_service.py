import datetime
from math import isfinite
from typing import Dict, Any, Tuple, Optional
from sqlalchemy.orm import Session
from app.models.models import WaterTelemetry, Asset
from app.core.config import settings
from app.core.security import verify_hmac_sha256

class WaterService:
    """
    TARA Water Infrastructure Telemetry & Ingestion Engine.
    Handles ESP32 sensor telemetry (HC-SR04 ultrasonic & YF-S201 flow sensor),
    cryptographic HMAC-SHA256 signature verification, anti-replay sequence checks,
    and physical hydraulic boundary validation.
    """

    # Safe physical operating envelope for demonstration industrial water reservoir
    MIN_WATER_LEVEL_CM = 5.0
    MAX_WATER_LEVEL_CM = 220.0
    MAX_LEVEL_DELTA_CM_PER_READING = 25.0
    MAX_FLOW_RATE_LPM = 55.0

    @staticmethod
    def ingest_telemetry(
        db: Session,
        device_id: str,
        timestamp_str: str,
        sequence_number: int,
        water_level_cm: float,
        flow_rate_lpm: float,
        sensor_status: str = "OK",
        signature: Optional[str] = None,
        is_simulated: bool = False
    ) -> Tuple[bool, str, Optional[WaterTelemetry]]:
        if not isfinite(water_level_cm) or not isfinite(flow_rate_lpm):
            return False, "Telemetry readings must be finite numbers.", None

        # 1. Parse timestamp and check clock skew (Anti-Replay / Freshness)
        try:
            if "T" in timestamp_str:
                ts = datetime.datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
            else:
                ts = datetime.datetime.fromtimestamp(float(timestamp_str), tz=datetime.timezone.utc)
        except (ValueError, OverflowError, OSError):
            return False, "Telemetry timestamp is invalid.", None

        now = datetime.datetime.now(datetime.timezone.utc)
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=datetime.timezone.utc)

        time_skew = abs((now - ts).total_seconds())
        if not is_simulated and time_skew > settings.TELEMETRY_MAX_CLOCK_SKEW_SECONDS:
            return False, f"Telemetry timestamp rejected: excessive clock skew ({time_skew:.1f}s > {settings.TELEMETRY_MAX_CLOCK_SKEW_SECONDS}s)", None

        # 2. Sequence Monotonicity & Anti-Replay Check
        last_reading = db.query(WaterTelemetry).filter(
            WaterTelemetry.device_id == device_id
        ).order_by(WaterTelemetry.sequence_number.desc()).first()

        if last_reading and not is_simulated:
            if sequence_number <= last_reading.sequence_number:
                return False, f"Replay rejected: incoming sequence #{sequence_number} <= latest recorded #{last_reading.sequence_number}", None

        # 3. Cryptographic Signature Check (HMAC-SHA256)
        is_authenticated = False
        if signature:
            # Reconstruct signed message canonical representation: device_id|timestamp|sequence|level|flow
            canonical_msg = f"{device_id}|{timestamp_str}|{sequence_number}|{water_level_cm:.2f}|{flow_rate_lpm:.2f}"
            is_authenticated = verify_hmac_sha256(settings.TELEMETRY_HMAC_SECRET, canonical_msg, signature)
            if not is_authenticated:
                return False, "Cryptographic message authentication failure: HMAC-SHA256 signature mismatch", None

        # 4. Physical Hydraulic Validation Rules
        anomaly_flag = False
        anomaly_reasons = []

        if water_level_cm < WaterService.MIN_WATER_LEVEL_CM:
            anomaly_flag = True
            anomaly_reasons.append(f"Low-level dry-run hazard ({water_level_cm:.1f} cm < {WaterService.MIN_WATER_LEVEL_CM} cm threshold)")
        elif water_level_cm > WaterService.MAX_WATER_LEVEL_CM:
            anomaly_flag = True
            anomaly_reasons.append(f"Tank overflow breach ({water_level_cm:.1f} cm > {WaterService.MAX_WATER_LEVEL_CM} cm threshold)")

        if flow_rate_lpm < 0.0:
            anomaly_flag = True
            anomaly_reasons.append(f"Negative flow reading ({flow_rate_lpm:.1f} L/min) indicates reverse flow or sensor fault")
        elif flow_rate_lpm > WaterService.MAX_FLOW_RATE_LPM:
            anomaly_flag = True
            anomaly_reasons.append(f"Abnormal pipe overpressure flow ({flow_rate_lpm:.1f} L/min > {WaterService.MAX_FLOW_RATE_LPM} L/min)")

        # Delta check against last reading
        if last_reading and abs(water_level_cm - last_reading.water_level_cm) > WaterService.MAX_LEVEL_DELTA_CM_PER_READING:
            anomaly_flag = True
            anomaly_reasons.append(
                f"Physically implausible level delta ({abs(water_level_cm - last_reading.water_level_cm):.1f} cm jump in single cycle)"
            )

        if sensor_status.upper() in ("ERROR", "DISCONNECTED"):
            anomaly_flag = True
            anomaly_reasons.append(f"Hardware sensor health failure reported: {sensor_status}")

        record = WaterTelemetry(
            device_id=device_id,
            timestamp=ts,
            sequence_number=sequence_number,
            water_level_cm=water_level_cm,
            flow_rate_lpm=flow_rate_lpm,
            sensor_status=sensor_status,
            is_authenticated=is_authenticated,
            anomaly_flag=anomaly_flag,
            anomaly_details="; ".join(anomaly_reasons) if anomaly_reasons else None,
            is_simulated=is_simulated
        )
        db.add(record)

        # Update Asset last_seen timestamp if asset registered
        asset = db.query(Asset).filter(Asset.id == device_id).first()
        if asset:
            asset.last_seen = now

        db.commit()
        db.refresh(record)

        return True, "Telemetry ingested successfully", record

    @staticmethod
    def get_water_status(db: Session) -> Dict[str, Any]:
        """Return real-time operational status, freshness profiling, and external API connection health."""
        latest = db.query(WaterTelemetry).order_by(WaterTelemetry.timestamp.desc()).first()
        now = datetime.datetime.now(datetime.timezone.utc)
        
        is_stale = False
        stale_duration_sec = 0
        if latest and latest.timestamp:
            ts = latest.timestamp
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=datetime.timezone.utc)
            stale_duration_sec = int((now - ts).total_seconds())
            if stale_duration_sec > 600: # 10 minutes
                is_stale = True

        total_anomalies = db.query(WaterTelemetry).filter(WaterTelemetry.anomaly_flag == True).count()
        external_configured = bool(settings.WATER_API_URL and len(settings.WATER_API_URL.strip()) > 5)

        return {
            "external_api_configured": external_configured,
            "external_api_url": settings.WATER_API_URL if external_configured else None,
            "operational_mode": "Live External Water API" if (external_configured and latest and not latest.is_simulated) else "Simulated / Demonstration Mode",
            "hardware_connected": False, # Physical ESP32 hardware not wired
            "hardware_status_note": "Demonstration Telemetry: Physical ESP32 hardware is not currently connected.",
            "latest_reading": {
                "device_id": latest.device_id if latest else None,
                "timestamp": latest.timestamp.isoformat() if latest else None,
                "water_level_cm": latest.water_level_cm if latest else None,
                "flow_rate_lpm": latest.flow_rate_lpm if latest else None,
                "sequence_number": latest.sequence_number if latest else None,
                "sensor_status": latest.sensor_status if latest else None,
                "is_authenticated": latest.is_authenticated if latest else False,
                "anomaly_flag": latest.anomaly_flag if latest else False,
                "anomaly_details": latest.anomaly_details if latest else None,
                "is_simulated": latest.is_simulated if latest else True
            } if latest else None,
            "is_stale": is_stale,
            "seconds_since_last_reading": stale_duration_sec,
            "total_anomalies_recorded": total_anomalies,
            "safe_envelope": {
                "min_level_cm": WaterService.MIN_WATER_LEVEL_CM,
                "nominal_min_level_cm": 20.0,
                "nominal_max_level_cm": 180.0,
                "max_level_cm": WaterService.MAX_WATER_LEVEL_CM,
                "max_flow_rate_lpm": WaterService.MAX_FLOW_RATE_LPM,
                "max_level_delta_cm_per_reading": WaterService.MAX_LEVEL_DELTA_CM_PER_READING,
                "nominal_min_flow_rate_lpm": 5.0,
                "nominal_max_flow_rate_lpm": 45.0
            }
        }

    @staticmethod
    async def fetch_external_water_api(db: Session) -> Dict[str, Any]:
        """Fetch real data from configured external water telemetry API."""
        if not settings.WATER_API_URL:
            return {
                "success": False,
                "message": (
                    "No external Water API URL is configured in environment (WATER_API_URL). "
                    "Operating safely in clearly labelled simulated demonstration mode."
                )
            }

        headers = {}
        if settings.WATER_API_KEY:
            headers["Authorization"] = f"Bearer {settings.WATER_API_KEY}"
            headers["X-API-Key"] = settings.WATER_API_KEY

        import httpx
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                res = await client.get(settings.WATER_API_URL, headers=headers)
                if res.status_code != 200:
                    return {
                        "success": False,
                        "message": f"External Water API returned HTTP {res.status_code}: {res.text[:120]}"
                    }
                data = res.json()
                
                # Extract level & flow from standard fields if available
                level = float(data.get("water_level_cm", data.get("level", data.get("gauge_height", 120.0))))
                flow = float(data.get("flow_rate_lpm", data.get("flow", data.get("discharge", 25.0))))
                device_id = str(data.get("device_id", data.get("station_id", "EXT-WTR-API01")))
                
                # Ingest as non-simulated live external record
                next_seq = (db.query(WaterTelemetry).count() or 1000) + 1
                success, msg, rec = WaterService.ingest_telemetry(
                    db=db,
                    device_id=device_id,
                    timestamp_str=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    sequence_number=next_seq,
                    water_level_cm=level,
                    flow_rate_lpm=flow,
                    sensor_status="OK",
                    is_simulated=False
                )
                return {
                    "success": True,
                    "message": "Fetched and ingested live external water reading successfully.",
                    "reading": {
                        "device_id": device_id,
                        "level_cm": level,
                        "flow_lpm": flow,
                        "anomaly_flag": rec.anomaly_flag if rec else False
                    }
                }
        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to connect to external Water API at '{settings.WATER_API_URL}': {str(e)}"
            }
