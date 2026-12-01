"""Authenticated Web Push subscription management."""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.auth import get_current_user
from app.core.config import settings
from app.core.security import compute_sha256_hash
from app.database.session import get_db
from app.models.models import PushSubscription, User
from app.services.push_alerts import decode_key, push_enabled, validate_endpoint

class PrivateSubscriptionRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request):
            try:
                return await handler(request)
            except RequestValidationError as exc:
                raise HTTPException(422, "Invalid push subscription.") from exc

        return handle


router = APIRouter(prefix="/push", tags=["Web Push"], route_class=PrivateSubscriptionRoute)


class EndpointRequest(BaseModel):
    # DELETE only performs an owned database lookup, never an outbound request.
    # Retired provider URLs must remain removable even if no longer deliverable.
    endpoint: str = Field(min_length=1, max_length=2048, strict=True)

    @field_validator("endpoint")
    @classmethod
    def nonempty_endpoint(cls, value):
        if not value.strip():
            raise ValueError("Missing push endpoint")
        return value


class PushKeys(BaseModel):
    p256dh: str = Field(max_length=128)
    auth: str = Field(max_length=64)

    @field_validator("p256dh", "auth")
    @classmethod
    def validate_key(cls, value, info):
        decode_key(value, 65 if info.field_name == "p256dh" else 16)
        return value


class SubscriptionRequest(EndpointRequest):
    keys: PushKeys

    @field_validator("endpoint")
    @classmethod
    def validate_delivery_url(cls, value):
        return validate_endpoint(value)


@router.get("/subscription")
def subscription_config(include_subscription_status: bool = False,
                        user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    enabled = push_enabled()
    result = {"enabled": enabled, "public_key": settings.WEB_PUSH_PUBLIC_KEY if enabled else None}
    if include_subscription_status:
        # Match this browser without returning push credentials or other users' rows.
        endpoints = db.query(PushSubscription.endpoint).filter_by(user_id=user.id).all()
        result["registered_endpoint_hashes"] = [compute_sha256_hash(endpoint) for (endpoint,) in endpoints]
        missing = [name for name in ("WEB_PUSH_PUBLIC_KEY", "WEB_PUSH_PRIVATE_KEY_FILE", "WEB_PUSH_SUBJECT") if not getattr(settings, name)]
        result["configuration_reason"] = ("Configured; delivery has not been tested by this status read." if enabled else
            "Backend process is missing " + ", ".join(missing) + ". Configure these variables and restart the backend." if missing else
            "Backend key validation or Web Push dependency check failed. Check the backend setup; no private key details are returned.")
    return result


@router.put("/subscription")
def register_subscription(body: SubscriptionRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not push_enabled():
        raise HTTPException(503, "Web Push is not configured.")
    row = db.get(PushSubscription, body.endpoint)
    if row is not None and row.user_id != user.id:
        raise HTTPException(409, "This browser subscription belongs to another account.")
    if row is None:
        row = PushSubscription(endpoint=body.endpoint, user_id=user.id)
        db.add(row)
    row.p256dh = body.keys.p256dh
    row.auth = body.keys.auth
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Subscription changed concurrently. Try again.") from exc
    return {"subscribed": True}


@router.delete("/subscription")
def remove_subscription(body: EndpointRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.query(PushSubscription).filter_by(endpoint=body.endpoint, user_id=user.id).delete(synchronize_session=False)
    db.commit()
    return {"subscribed": False}
