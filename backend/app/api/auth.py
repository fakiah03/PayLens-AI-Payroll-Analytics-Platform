import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session, joinedload

from backend.app.core.deps import get_client_ip, get_current_user, log_audit
from backend.app.core.security import create_access_token, verify_password
from backend.app.db.session import get_db
from backend.app.models.models import User

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)


class UserProfileResponse(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    role_description: str
    permissions: list[str]
    employee_id: int | None = None
    last_login_at: str | None = None


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfileResponse


def _serialize_user(user: User) -> UserProfileResponse:
    perms = []
    if user.role and user.role.permissions_json:
        try:
            perms = json.loads(user.role.permissions_json)
        except json.JSONDecodeError:
            perms = []
    return UserProfileResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role.name if user.role else "employee",
        role_description=user.role.description if user.role else "",
        permissions=perms,
        employee_id=user.employee_id,
        last_login_at=user.last_login_at.isoformat() if user.last_login_at else None,
    )


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    ip = get_client_ip(request)
    user = (
        db.query(User)
        .options(joinedload(User.role))
        .filter(User.email == payload.email.lower().strip())
        .first()
    )

    if not user or not verify_password(payload.password, user.password_hash):
        log_audit(
            db,
            action="LOGIN_FAILED",
            resource_type="auth",
            resource_id=payload.email.lower().strip(),
            status_str="failure",
            user_email=payload.email.lower().strip(),
            details={"reason": "invalid_credentials"},
            ip_address=ip,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active:
        log_audit(
            db,
            action="LOGIN_BLOCKED",
            resource_type="auth",
            resource_id=str(user.id),
            status_str="denied",
            user=user,
            details={"reason": "inactive_account"},
            ip_address=ip,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This user account is inactive.",
        )

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)

    token = create_access_token({
        "sub": str(user.id),
        "email": user.email,
        "role": user.role.name if user.role else "employee",
    })

    log_audit(
        db,
        action="LOGIN_SUCCESS",
        resource_type="auth",
        resource_id=str(user.id),
        status_str="success",
        user=user,
        ip_address=ip,
    )

    return LoginResponse(access_token=token, user=_serialize_user(user))


@router.get("/me", response_model=UserProfileResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return _serialize_user(current_user)


@router.post("/logout")
def logout(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    log_audit(
        db,
        action="LOGOUT",
        resource_type="auth",
        resource_id=str(current_user.id),
        status_str="success",
        user=current_user,
        ip_address=get_client_ip(request),
    )
    return {"message": "Logged out successfully."}
