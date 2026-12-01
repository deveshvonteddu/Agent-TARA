"""Push policy and subscription tests use a disposable API database and a fake provider."""
import base64
from datetime import datetime, timezone
import pytest

from app.api import push
from app.models.models import Finding, PushAlertDispatch, PushSubscription, User
from app.services import push_alerts
from test_release_workflows import ASSET, runtime


def encode(value):
    return base64.urlsafe_b64encode(value).decode().rstrip("=")


@pytest.mark.parametrize("endpoint", [
    "https://fcm.googleapis.com/wp/fixture",
    "https://fcm.googleapis.com/wp/fixture:APA91-test",
    "https://fcm.googleapis.com/fcm/send/fixture:APA91-test",
])
def test_current_chrome_subscription_lifecycle(runtime, monkeypatch, endpoint):
    client, headers, sessions = runtime
    monkeypatch.setattr(push, "push_enabled", lambda: True)
    url = "/api/push/subscription"
    body = {"endpoint": endpoint, "keys": {
        "p256dh": encode(b"\x04" + b"a" * 64), "auth": encode(b"b" * 16)}}
    # These are controlled endpoint fixtures, never actual provider requests.
    for _ in range(2):
        response = client.put(url, headers=headers, json=body)
        assert response.status_code == 200, response.text
    with sessions() as db:
        assert db.query(PushSubscription).count() == 1
    for _ in range(2):
        response = client.request("DELETE", url, headers=headers, json={"endpoint": endpoint})
        assert response.status_code == 200, response.text
    with sessions() as db:
        assert db.query(PushSubscription).count() == 0
    assert client.put(url, headers=headers, json=body).status_code == 200
    with sessions() as db:
        assert db.query(PushSubscription).count() == 1


def test_remove_stale_endpoint_is_owned_lookup_not_delivery(runtime, monkeypatch):
    client, headers, sessions = runtime
    endpoint = "https://retired-provider.example.invalid/old/push:fixture"
    with sessions() as db:
        user = db.query(User).filter_by(username="qa-user").one()
        db.add(PushSubscription(endpoint=endpoint, user_id=user.id,
                                p256dh="retired", auth="retired"))
        db.commit()
    # Removing a stale subscription requires neither VAPID configuration nor keys.
    monkeypatch.setattr(push, "push_enabled", lambda: False)
    for _ in range(2):
        response = client.request("DELETE", "/api/push/subscription", headers=headers,
                                  json={"endpoint": endpoint})
        assert response.status_code == 200, response.text
    with sessions() as db:
        assert db.query(PushSubscription).count() == 0


@pytest.mark.parametrize("body", [{}, {"endpoint": ""}, {"endpoint": " "},
                                  {"endpoint": None}, {"endpoint": 123}, {"endpoint": "a" * 2049}])
def test_remove_requires_bounded_nonempty_endpoint(runtime, body):
    client, headers, _ = runtime
    response = client.request("DELETE", "/api/push/subscription", headers=headers, json=body)
    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid push subscription."}


@pytest.mark.parametrize("endpoint", [
    "http://fcm.googleapis.com/wp/fixture", "https://127.0.0.1/wp/fixture",
    "https://fcm.googleapis.com.evil.invalid/wp/fixture",
    "https://user@fcm.googleapis.com/wp/fixture", "https://fcm.googleapis.com:443/wp/fixture",
    "https://fcm.googleapis.com/wp/fixture?query=1", "https://fcm.googleapis.com/wp/fixture#fragment",
    "https://fcm.googleapis.com/wp/", "https://fcm.googleapis.com/wp/../fixture",
    "https://fcm.googleapis.com/wp/a/b", "https://fcm.googleapis.com/wp/fixture%2Fother",
    "https://fcm.googleapis.com/wp/fixture\n", "https://fcm.googleapis.com/other/fixture",
])
def test_delivery_endpoint_allowlist_remains_strict(endpoint):
    with pytest.raises(ValueError):
        push_alerts.validate_endpoint(endpoint)


def test_current_chrome_endpoint_uses_same_delivery_validation():
    assert push_alerts.validate_endpoint("https://fcm.googleapis.com/wp/fixture:APA91-test")


def test_stale_endpoint_deletion_requires_auth_and_preserves_other_owner(runtime):
    client, headers, sessions = runtime
    endpoint = "https://retired.example.invalid/fixture"
    with sessions() as db:
        user = db.query(User).filter_by(username="qa-user").one()
        db.add(PushSubscription(endpoint=endpoint, user_id=user.id, p256dh="fixture", auth="fixture"))
        db.commit()
    url = "/api/push/subscription"
    body = {"endpoint": endpoint}
    assert client.request("DELETE", url, json=body).status_code == 401
    from app.core.security import create_access_token
    other = {"Authorization": "Bearer " + create_access_token({"sub": "admin"})}
    assert client.request("DELETE", url, headers=other, json=body).status_code == 200
    with sessions() as db:
        assert db.query(PushSubscription).count() == 1
    assert client.request("DELETE", url, headers=headers, json=body).status_code == 200


def test_subscription_auth_validation_ownership_and_removal(runtime, monkeypatch):
    client, headers, sessions = runtime
    url = "/api/push/subscription"
    monkeypatch.setattr(push, "push_enabled", lambda: True)
    monkeypatch.setattr(push.settings, "WEB_PUSH_PUBLIC_KEY", "fixture-public")
    monkeypatch.setattr(push.settings, "WEB_PUSH_PRIVATE_KEY_FILE", "fixture-private-path")
    assert client.get(url).status_code == 401
    assert client.get(url, headers=headers).json() == {"enabled": True, "public_key": "fixture-public"}
    body = {"endpoint": "https://fcm.googleapis.com/fcm/send/fixture",
            "keys": {"p256dh": encode(b"\x04" + b"a" * 64), "auth": encode(b"b" * 16)}}
    assert client.put(url, headers=headers, json={**body, "endpoint": "https://127.0.0.1/"}).status_code == 422
    assert client.put(url, headers=headers, json={**body, "keys": {"p256dh": "bad", "auth": "bad"}}).status_code == 422
    assert client.put(url, json=body).status_code == 401
    assert client.put(url, headers=headers, json=body).json() == {"subscribed": True}
    assert client.put(url, headers=headers, json=body).status_code == 200
    with sessions() as db:
        assert db.query(PushSubscription).count() == 1
    from app.core.security import create_access_token
    other = {"Authorization": "Bearer " + create_access_token({"sub": "admin"})}
    assert client.put(url, headers=other, json=body).status_code == 409
    client.request("DELETE", url, headers=other, json={"endpoint": body["endpoint"]})
    with sessions() as db:
        assert db.query(PushSubscription).count() == 1
    assert client.request("DELETE", url, headers=headers, json={"endpoint": body["endpoint"]}).status_code == 200
    with sessions() as db:
        assert db.query(PushSubscription).count() == 0


def test_assessment_push_nominal_dedupe_expiry_and_failure(runtime, monkeypatch):
    client, headers, sessions = runtime
    monkeypatch.setattr(push_alerts, "push_enabled", lambda: True)
    attempts = []

    def provider(subscription, payload):
        attempts.append((subscription.endpoint.rsplit("/", 1)[-1], payload))
        if subscription.endpoint.endswith("/expired"):
            return 410
        raise RuntimeError("internal provider error fixture")

    monkeypatch.setattr(push_alerts, "send_web_push", provider)
    asset = client.post("/api/assets", headers=headers, json=ASSET).json()
    with sessions() as db:
        user = db.query(User).filter_by(username="qa-user").one()
        for token in ("expired", "failure"):
            db.add(PushSubscription(user_id=user.id, endpoint=f"https://fcm.googleapis.com/fcm/send/{token}",
                                    auth="fixture-secret", p256dh="fixture-key"))
        db.commit()

    def ingest(sequence, level):
        return client.post("/api/telemetry/water", headers=headers, json={
            "device_id": asset["id"], "timestamp": datetime.now(timezone.utc).isoformat(),
            "sequence_number": sequence, "water_level_cm": level, "flow_rate_lpm": 20,
        })

    def assess():
        return client.post("/api/assessments/run", headers=headers, json={"asset_id": asset["id"]})

    assert ingest(1, 120).status_code == 200
    assert assess().status_code == 200
    assert attempts == []
    assert ingest(2, 221.5).json()["anomaly_flag"] is True
    assert assess().status_code == 200
    assert {name for name, _ in attempts} == {"expired", "failure"}
    assert all(payload == {"title": "TARA security alert", "severity": "High", "route": "/assessments"}
               for _, payload in attempts)
    assert assess().status_code == 200 and len(attempts) == 2
    with sessions() as db:
        finding = db.query(Finding).filter_by(asset_id=asset["id"], category="Telemetry Anomaly").one()
        assert db.get(PushAlertDispatch, finding.id) is not None
        push_alerts.dispatch_findings([finding.id], db.get_bind())
        assert len(attempts) == 2
        assert db.query(PushSubscription).one().endpoint.endswith("/failure")
