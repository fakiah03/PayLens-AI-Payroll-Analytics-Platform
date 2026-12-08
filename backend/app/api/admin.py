import json
from datetime import date
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from backend.app.core.deps import get_client_ip, log_audit, require_roles
from backend.app.core.security import hash_password
from backend.app.db.session import get_db
from backend.app.models.models import AuditLog, Role, SystemSetting, User

router = APIRouter(prefix="/api/admin", tags=["Admin, Audit & Settings"])


class SettingUpdateRequest(BaseModel):
    value: Dict[str, Any]
    effective_date: Optional[date] = None
    description: Optional[str] = None


class CreateUserRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=150)
    password: str = Field(..., min_length=8, max_length=128)
    role_name: str = Field(..., pattern="^(admin|payroll_officer|data_analyst|employee)$")


class UpdateUserRoleRequest(BaseModel):
    role_name: str = Field(..., pattern="^(admin|payroll_officer|data_analyst|employee)$")
    is_active: Optional[bool] = None


@router.get("/audit-logs")
def list_audit_logs(
    action: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    user_email: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=5, le=100),
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog)
    if action:
        q = q.filter(AuditLog.action.ilike(f"%{action.strip()}%"))
    if status_filter:
        q = q.filter(AuditLog.status == status_filter)
    if user_email:
        q = q.filter(AuditLog.user_email.ilike(f"%{user_email.strip()}%"))

    total = q.count()
    items = (
        q.order_by(desc(AuditLog.created_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
        "items": [
            {
                "id": l.id,
                "user_email": l.user_email,
                "user_role": l.user_role,
                "action": l.action,
                "resource_type": l.resource_type,
                "resource_id": l.resource_id,
                "status": l.status,
                "ip_address": l.ip_address,
                "details": json.loads(l.details_json or "{}"),
                "created_at": l.created_at.isoformat(),
            }
            for l in items
        ],
    }


@router.get("/settings")
def list_settings(
    current_user: User = Depends(require_roles("admin", "payroll_officer")),
    db: Session = Depends(get_db),
):
    settings = db.query(SystemSetting).order_by(SystemSetting.category.asc(), SystemSetting.key.asc()).all()
    return [
        {
            "id": s.id,
            "key": s.key,
            "category": s.category,
            "value": json.loads(s.value_json or "{}"),
            "effective_date": s.effective_date.isoformat() if s.effective_date else None,
            "description": s.description,
            "updated_at": s.updated_at.isoformat(),
        }
        for s in settings
    ]


@router.put("/settings/{key}")
def update_setting(
    key: str,
    payload: SettingUpdateRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    setting = db.query(SystemSetting).filter(SystemSetting.key == key).first()
    if not setting:
        raise HTTPException(status_code=404, detail="Setting not found.")

    setting.value_json = json.dumps(payload.value)
    if payload.effective_date is not None:
        setting.effective_date = payload.effective_date
    if payload.description is not None:
        setting.description = payload.description
    setting.updated_by = current_user.id
    db.commit()

    log_audit(
        db,
        action="SYSTEM_SETTING_UPDATED",
        resource_type="system_setting",
        resource_id=key,
        user=current_user,
        ip_address=get_client_ip(request),
    )
    return {"key": setting.key, "status": "updated"}


@router.get("/users")
def list_users(
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    users = db.query(User).options(joinedload(User.role)).order_by(User.id.asc()).all()
    return [
        {
            "id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "role": u.role.name if u.role else "",
            "is_active": u.is_active,
            "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
            "created_at": u.created_at.isoformat(),
        }
        for u in users
    ]


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(
    payload: CreateUserRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    if db.query(User).filter(User.email == payload.email.lower().strip()).first():
        raise HTTPException(status_code=409, detail="Email already registered.")
    role = db.query(Role).filter(Role.name == payload.role_name).first()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found.")

    u = User(
        email=payload.email.lower().strip(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role_id=role.id,
        is_active=True,
    )
    db.add(u)
    db.commit()
    db.refresh(u)

    log_audit(
        db,
        action="USER_CREATED",
        resource_type="user",
        resource_id=str(u.id),
        user=current_user,
        details={"role": role.name},
        ip_address=get_client_ip(request),
    )
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "role": role.name}


@router.put("/users/{user_id}")
def update_user_role(
    user_id: int,
    payload: UpdateUserRoleRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(status_code=404, detail="User not found.")
    role = db.query(Role).filter(Role.name == payload.role_name).first()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found.")

    u.role_id = role.id
    if payload.is_active is not None:
        u.is_active = payload.is_active
    db.commit()

    log_audit(
        db,
        action="USER_UPDATED",
        resource_type="user",
        resource_id=str(u.id),
        user=current_user,
        details={"role": role.name, "is_active": u.is_active},
        ip_address=get_client_ip(request),
    )
    return {"id": u.id, "role": role.name, "is_active": u.is_active}
