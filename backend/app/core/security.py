import hmac
import hashlib
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError
import jwt
from uuid import uuid4

from app.core.config import settings

# Argon2id password hasher with secure defaults
ph = PasswordHasher(time_cost=2, memory_cost=65536, parallelism=1, hash_len=32)

def hash_password(password: str) -> str:
    """Hash a plain text password using Argon2id."""
    return ph.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain password against an Argon2id hash."""
    try:
        return ph.verify(hashed_password, plain_password)
    except (VerifyMismatchError, VerificationError):
        return False

def create_access_token(data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    """Create a signed JWT access token."""
    to_encode = data.copy()
    now = datetime.now(timezone.utc)
    if expires_delta is not None:
        expire = now + expires_delta
    else:
        expire = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire, "iat": now, "jti": uuid4().hex})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

def decode_access_token(token: str) -> Optional[Dict[str, Any]]:
    """Decode and validate a JWT access token."""
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM], options={"require": ["exp", "sub", "jti"]})
        return payload
    except jwt.PyJWTError:
        return None

def compute_hmac_sha256(key: str, message: str) -> str:
    """Compute HMAC-SHA256 signature for message authentication."""
    return hmac.new(key.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()

def verify_hmac_sha256(key: str, message: str, expected_signature: str) -> bool:
    """Verify HMAC-SHA256 signature with constant-time comparison to prevent timing attacks."""
    computed = compute_hmac_sha256(key, message)
    return hmac.compare_digest(computed.lower(), expected_signature.lower())

def compute_sha256_hash(data: str) -> str:
    """Compute SHA-256 digest of a string."""
    return hashlib.sha256(data.encode("utf-8")).hexdigest()

def compute_audit_hash(prev_hash: str, sequence: int, timestamp_iso: str, event_type: str, actor: str, payload_json: str) -> str:
    """Compute cryptographic hash chaining for audit records."""
    chain_material = f"{prev_hash}|{sequence}|{timestamp_iso}|{event_type}|{actor}|{payload_json}"
    return hashlib.sha256(chain_material.encode("utf-8")).hexdigest()
