"""Best-effort Web Push delivery for committed findings."""
import base64
import binascii
import json
import logging
import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import Finding, PushAlertDispatch, PushSubscription, User

logger = logging.getLogger(__name__)
# Explicit provider hosts prevent the app from becoming an arbitrary HTTP client.
PROVIDERS = {
    "fcm.googleapis.com": ("/fcm/send/", "/wp/"),
    "updates.push.services.mozilla.com": ("/wpush/v2/", "/wpush/v1/"),
    "web.push.apple.com": ("/",),
}


def validate_endpoint(endpoint):
    try:
        url = urlsplit(endpoint)
        prefixes = PROVIDERS.get(url.hostname, ())
        token_pattern = r"[A-Za-z0-9_.~:-]+" if url.hostname == "fcm.googleapis.com" else r"[A-Za-z0-9_.~-]+"
        if (url.scheme == "https" and url.netloc == url.hostname and not url.query and not url.fragment
                and endpoint.isascii() and not any(char.isspace() for char in endpoint)
                and any(url.path.startswith(prefix) and re.fullmatch(token_pattern, url.path[len(prefix):])
                        for prefix in prefixes)):
            return endpoint
    except ValueError:
        pass
    raise ValueError("Unsupported browser push endpoint")


def decode_key(value, length):
    if not re.fullmatch(r"[A-Za-z0-9_-]+={0,2}", value):
        raise ValueError("Invalid push key encoding")
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except binascii.Error as exc:
        raise ValueError("Invalid push key encoding") from exc
    if len(raw) != length or (length == 65 and raw[0] != 4):
        raise ValueError("Invalid push key size")
    return raw


@lru_cache(maxsize=4)
def _configured_key(public_key, private_file, subject):
    if not (private_file and subject.startswith(("mailto:", "https://"))):
        return False
    try:
        if not Path(private_file).is_file():
            return False
        from cryptography.hazmat.primitives import serialization
        from py_vapid import Vapid
        import pywebpush  # Verify the transport dependency is installed.
        expected = decode_key(public_key, 65)
        key = Vapid.from_file(str(Path(private_file)))
        actual = key.public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        return expected == actual
    except Exception:
        # Configuration failure must not expose paths, keys or dependency internals.
        return False


def push_enabled():
    return _configured_key(settings.WEB_PUSH_PUBLIC_KEY, settings.WEB_PUSH_PRIVATE_KEY_FILE, settings.WEB_PUSH_SUBJECT)


def send_web_push(subscription, payload):
    import requests
    from pywebpush import WebPushException, webpush

    class NoRedirectSession(requests.Session):
        def post(self, url, *args, **kwargs):
            return super().post(validate_endpoint(url), *args, **{**kwargs, "allow_redirects": False})

    with NoRedirectSession() as client:
        try:
            response = webpush(
                subscription_info={"endpoint": subscription.endpoint,
                                   "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth}},
                data=json.dumps(payload), vapid_private_key=settings.WEB_PUSH_PRIVATE_KEY_FILE,
                vapid_claims={"sub": settings.WEB_PUSH_SUBJECT}, ttl=300, timeout=5,
                requests_session=client,
            )
            return response.status_code
        except WebPushException as exc:
            return exc.response.status_code if exc.response is not None else None


def dispatch_findings(finding_ids, bind):
    if not push_enabled():
        return
    try:
        with Session(bind) as db:
            for finding_id in finding_ids:
                finding = db.get(Finding, finding_id)
                if finding is None or finding.severity not in {"High", "Critical"}:
                    continue
                payload = {"title": "TARA security alert", "severity": finding.severity, "route": "/assessments"}
                db.add(PushAlertDispatch(finding_id=finding_id))
                try:
                    db.commit()
                except IntegrityError:
                    db.rollback()
                    continue

                subscriptions = db.query(PushSubscription).join(User, User.id == PushSubscription.user_id).filter(
                    User.is_active.is_(True)
                ).all()
                for subscription in subscriptions:
                    try:
                        validate_endpoint(subscription.endpoint)
                        result = send_web_push(subscription, payload)
                        if result in {404, 410}:
                            db.query(PushSubscription).filter_by(
                                endpoint=subscription.endpoint, user_id=subscription.user_id,
                                p256dh=subscription.p256dh, auth=subscription.auth,
                            ).delete(synchronize_session=False)
                            db.commit()
                        elif result not in {200, 201, 202, 204}:
                            logger.warning("Web Push provider did not accept an alert")
                    except Exception:
                        db.rollback()
                        logger.warning("Web Push delivery failed")
    except Exception:
        logger.warning("Web Push dispatch failed")
