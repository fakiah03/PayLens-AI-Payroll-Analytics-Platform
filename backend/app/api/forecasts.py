from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.core.deps import get_client_ip, log_audit, require_roles
from backend.app.db.session import get_db
from backend.app.models.models import User
from machine_learning.forecaster import run_payroll_forecast

router = APIRouter(prefix="/api/forecasts", tags=["Forecasting"])


class ForecastRequest(BaseModel):
    target_metric: str = Field(
        default="total_payroll",
        pattern="^(total_payroll|department_payroll|overtime|bonuses|workforce_cost)$",
    )
    horizon_months: int = Field(default=6, ge=1, le=12)
    department_id: Optional[int] = None


@router.get("")
def get_forecast(
    target_metric: str = Query("total_payroll", pattern="^(total_payroll|department_payroll|overtime|bonuses|workforce_cost)$"),
    horizon_months: int = Query(6, ge=1, le=12),
    department_id: Optional[int] = Query(None),
    current_user: User = Depends(require_roles("admin", "payroll_officer", "data_analyst")),
    db: Session = Depends(get_db),
):
    return run_payroll_forecast(
        db,
        target_metric=target_metric,
        horizon_months=horizon_months,
        department_id=department_id,
        triggered_by=current_user.id,
        persist=False,
    )


@router.post("/run")
def run_and_persist_forecast(
    payload: ForecastRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin", "payroll_officer", "data_analyst")),
    db: Session = Depends(get_db),
):
    result = run_payroll_forecast(
        db,
        target_metric=payload.target_metric,
        horizon_months=payload.horizon_months,
        department_id=payload.department_id,
        triggered_by=current_user.id,
        persist=True,
    )
    log_audit(
        db,
        action="ML_FORECAST_MODEL_RUN",
        resource_type="model_run",
        resource_id=str(result.get("model_run_id") or ""),
        user=current_user,
        details={
            "target_metric": payload.target_metric,
            "horizon_months": payload.horizon_months,
            "department_id": payload.department_id,
        },
        ip_address=get_client_ip(request),
    )
    return result
