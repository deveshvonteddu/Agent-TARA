from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from datetime import datetime, timezone

from app.database.session import get_db
from app.models.models import User, RevokedAccessToken
from app.schemas.schemas import LoginRequest, Token, UserOut, UserCreate
from app.core.security import hash_password, verify_password, create_access_token, decode_access_token, compute_sha256_hash
from typing import Optional
from app.services.audit_service import AuditService

router = APIRouter(prefix="/auth", tags=["Authentication"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")
oauth2_scheme_optional = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if db.get(RevokedAccessToken, compute_sha256_hash(payload["jti"])) is not None:
        raise HTTPException(401, detail="Session has ended", headers={"WWW-Authenticate": "Bearer"})
    username = payload.get("sub")
    if not username:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token payload")
    
    user = db.query(User).filter(User.username == username).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account disabled or deleted")
    return user

def get_current_user_flexible(token: Optional[str] = Depends(oauth2_scheme_optional), db: Session = Depends(get_db)) -> User:
    """Require a valid session for authenticated mutation routes."""
    if not token:
        raise HTTPException(401, detail="Authentication required", headers={"WWW-Authenticate": "Bearer"})
    return get_current_user(token=token, db=db)


@router.post("/login", response_model=Token)
def login(request: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == request.username).first()
    if not user or not user.is_active or not verify_password(request.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password"
        )
    
    access_token = create_access_token(data={"sub": user.username, "role": user.role, "user_id": user.id})
    
    # Cryptographic Audit Log
    AuditService.record_event(
        db,
        event_type="AUTH_LOGIN_SUCCESS",
        actor=user.username,
        details={"role": user.role, "status": "authenticated"}
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role
        }
    }

@router.post("/logout")
def logout(token: str = Depends(oauth2_scheme), current_user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(401, detail="Invalid or expired authentication token")
    db.query(RevokedAccessToken).filter(
        RevokedAccessToken.expires_at <= datetime.now(timezone.utc)
    ).delete(synchronize_session=False)
    db.add(RevokedAccessToken(token_digest=compute_sha256_hash(payload["jti"]),
                              expires_at=datetime.fromtimestamp(payload["exp"], timezone.utc)))
    AuditService.record_event(
        db,
        event_type="AUTH_LOGOUT",
        actor=current_user.username,
        details={"status": "session_terminated"}
    )
    return {"message": "Logged out successfully"}

@router.get("/me", response_model=UserOut)
def get_current_user_profile(current_user: User = Depends(get_current_user)):
    return current_user
