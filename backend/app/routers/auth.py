"""Authentication routes: login, logout, and current user profile."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, LoginResponse, UserProfile
from app.services.audit_service import record_audit_event
from app.utils.auth import create_access_token, get_current_user, verify_password

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def build_user_profile(user: User) -> UserProfile:
    trustee = user.trustee_profile
    center = user.center_profile
    return UserProfile(
        id=user.id,
        name=user.name,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
        trustee_id=trustee.id if trustee else None,
        share_index=trustee.share_index if trustee else None,
        trustee_public_key_b64=trustee.public_key_b64 if trustee else None,
        center_id=center.id if center else None,
        center_code=center.center_code if center else None,
        center_name=center.name if center else None,
        center_location=center.location if center else None,
    )


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated",
        )

    token = create_access_token(user)
    record_audit_event(
        db,
        actor=user,
        action="user_login",
        entity_type="user",
        entity_id=user.id,
        metadata={"role": user.role},
    )
    db.commit()
    return LoginResponse(access_token=token, user=build_user_profile(user))


@router.post("/logout")
def logout(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    record_audit_event(
        db,
        actor=current_user,
        action="user_logout",
        entity_type="user",
        entity_id=current_user.id,
    )
    db.commit()
    return {"message": "Logged out successfully"}


@router.get("/me", response_model=UserProfile)
def get_me(current_user: User = Depends(get_current_user)):
    return build_user_profile(current_user)
