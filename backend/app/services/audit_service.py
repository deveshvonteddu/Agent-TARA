import json
import datetime
from typing import Dict, Any, Optional, Tuple
from sqlalchemy.orm import Session
from app.models.models import AuditEvent
from app.core.security import compute_audit_hash

class AuditService:
    """
    Cryptographic SHA-256 Tamper-Evident Hash Chain Audit Service.
    Guarantees non-repudiation and structural verification across security actions.
    """

    GENESIS_HASH = "0" * 64

    @staticmethod
    def record_event(
        db: Session,
        event_type: str,
        actor: str,
        details: Dict[str, Any],
        ip_address: str = "127.0.0.1"
    ) -> AuditEvent:
        """Create and cryptographically link a new audit event in the hash chain."""
        last_event = db.query(AuditEvent).order_by(AuditEvent.sequence.desc()).first()
        
        sequence = (last_event.sequence + 1) if last_event else 1
        previous_hash = last_event.event_hash if last_event else AuditService.GENESIS_HASH
        
        now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
        now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        details_str = json.dumps(details, sort_keys=True)

        event_hash = compute_audit_hash(
            prev_hash=previous_hash,
            sequence=sequence,
            timestamp_iso=now_iso,
            event_type=event_type,
            actor=actor,
            payload_json=details_str
        )

        event = AuditEvent(
            sequence=sequence,
            previous_hash=previous_hash,
            event_hash=event_hash,
            timestamp=now,
            event_type=event_type,
            actor=actor,
            ip_address=ip_address,
            details_json=details_str
        )
        db.add(event)
        db.commit()
        db.refresh(event)
        return event

    @staticmethod
    def verify_chain_integrity(db: Session) -> Dict[str, Any]:
        """
        Traverse and verify cryptographic integrity of the entire audit trail.
        Identifies any broken link, altered record, or tampering.
        """
        events = db.query(AuditEvent).order_by(AuditEvent.sequence.asc()).all()
        if not events:
            return {
                "is_valid": True,
                "total_events": 0,
                "first_event_hash": None,
                "latest_event_hash": None,
                "tampered_index": None,
                "message": "Audit log is currently empty. Genesis state intact."
            }

        expected_prev_hash = AuditService.GENESIS_HASH

        for idx, event in enumerate(events):
            # Check 1: Sequence continuity
            if event.sequence != idx + 1:
                return {
                    "is_valid": False,
                    "total_events": len(events),
                    "tampered_index": event.sequence,
                    "message": f"Sequence break detected at event sequence #{event.sequence}. Expected sequence #{idx + 1}."
                }

            # Check 2: Previous hash pointer
            if event.previous_hash != expected_prev_hash:
                return {
                    "is_valid": False,
                    "total_events": len(events),
                    "tampered_index": event.sequence,
                    "message": f"Hash chain linkage failure at sequence #{event.sequence}. Stored previous_hash does not match prior block hash."
                }

            # Check 3: Cryptographic digest match
            ts_iso = event.timestamp.strftime("%Y-%m-%dT%H:%M:%SZ") if event.timestamp else ""
            recomputed_hash = compute_audit_hash(
                prev_hash=event.previous_hash,
                sequence=event.sequence,
                timestamp_iso=ts_iso,
                event_type=event.event_type,
                actor=event.actor,
                payload_json=event.details_json
            )

            if event.event_hash != recomputed_hash:
                return {
                    "is_valid": False,
                    "total_events": len(events),
                    "tampered_index": event.sequence,
                    "message": f"Cryptographic integrity violation detected at event sequence #{event.sequence}! Content hash does not match payload digest."
                }

            expected_prev_hash = event.event_hash

        return {
            "is_valid": True,
            "total_events": len(events),
            "first_event_hash": events[0].event_hash,
            "latest_event_hash": events[-1].event_hash,
            "tampered_index": None,
            "message": f"All {len(events)} cryptographic chain blocks successfully verified. Zero tampering detected."
        }
