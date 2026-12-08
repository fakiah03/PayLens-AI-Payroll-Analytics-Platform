import json
from typing import Any, Callable, Dict, Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, joinedload

from backend.app.core.security import decode_access_token
from backend.app.db.session import get_db
from backend.app.models.models import AuditLog, User

bearer_scheme = HTTPBearer(auto_error=False)


def get_client_ip(request: Optional[Request]) -> str:
    if not request:
        return "127.0.0.1"
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "127.0.0.1"


def log_audit(
    db: Session,
    *,
    action: str,
    resource_type: str,
    resource_id: str = "",
    status_str: str = "success",
    user: Optional[User] = None,
    user_email: Optional[str] = None,
    user_role: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
    ip_address: str = "127.0.0.1",
) -> None:
    """
    Records security & operational audit events without logging sensitive credentials or raw salary PII.
    """
    safe_details = {}
    if details:
        for k, v in details.items():
            if any(s in k.lower() for s in ("password", "secret", "token", "bank", "ic_number")):
                continue
            safe_details[k] = v

    entry = AuditLog(
        user_id=user.id if user else None,
        user_email=user.email if user else (user_email or "anonymous"),
        user_role=(user.role.name if (user and user.role) else (user_role or "anonymous")),
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id),
        status=status_str,
        ip_address=ip_address,
        details_json=json.dumps(safe_details, default=str),
    )
    db.add(entry)
    db.commit()


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = (
        db.query(User)
        .options(joinedload(User.role))
        .filter(User.id == int(payload["sub"]))
        .first()
    )
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or no longer exists.",
        )
    return user


def require_roles(*allowed_roles: str) -> Callable:
    def dependency(
        request: Request,
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        role_name = current_user.role.name if current_user.role else ""
        if role_name not in allowed_roles:
            log_audit(
                db,
                action="ACCESS_DENIED",
                resource_type="endpoint",
                resource_id=request.url.path,
                status_str="denied",
                user=current_user,
                details={"required_roles": list(allowed_roles), "method": request.method},
                ip_address=get_client_ip(request),
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{role_name}' is not authorised to access this resource.",
            )
        return current_user

    return dependency
