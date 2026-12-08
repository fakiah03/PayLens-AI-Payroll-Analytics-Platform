import json
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import desc, func
from sqlalchemy.orm import Session, joinedload

from backend.app.core.deps import get_client_ip, log_audit, require_roles
from backend.app.db.session import get_db
from backend.app.models.models import (
    AnomalyRecord,
    Department,
    Employee,
    ModelRun,
    PayrollPeriod,
    PayrollRecord,
    User,
)
from machine_learning.anomaly_detector import run_anomaly_detection

router = APIRouter(prefix="/api/anomalies", tags=["Anomaly Detection"])


class AnomalyReviewRequest(BaseModel):
    review_status: str = Field(..., pattern="^(Open|Investigating|Resolved|False Positive|Escalated)$")
    investigation_notes: str = Field(default="", max_length=1500)


class RunDetectionRequest(BaseModel):
    period_id: Optional[int] = None
    contamination: float = Field(default=0.018, ge=0.005, le=0.1)


@router.get("")
def list_anomalies(
    period_code: Optional[str] = Query(None),
    risk_level: Optional[str] = Query(None),
    review_status: Optional[str] = Query(None),
    anomaly_type: Optional[str] = Query(None),
    department_id: Optional[int] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=5, le=100),
    current_user: User = Depends(require_roles("admin", "payroll_officer", "data_analyst")),
    db: Session = Depends(get_db),
):
    q = (
        db.query(AnomalyRecord)
        .options(
            joinedload(AnomalyRecord.employee).joinedload(Employee.department),
            joinedload(AnomalyRecord.period),
            joinedload(AnomalyRecord.payroll_record),
            joinedload(AnomalyRecord.reviewer),
        )
        .join(PayrollPeriod, PayrollPeriod.id == AnomalyRecord.payroll_period_id)
        .join(Employee, Employee.id == AnomalyRecord.employee_id)
    )
    if period_code:
        q = q.filter(PayrollPeriod.period_code == period_code)
    if risk_level:
        q = q.filter(AnomalyRecord.risk_level == risk_level)
    if review_status:
        q = q.filter(AnomalyRecord.review_status == review_status)
    if anomaly_type:
        q = q.filter(AnomalyRecord.anomaly_type == anomaly_type)
    if department_id:
        q = q.filter(Employee.department_id == department_id)

    total = q.count()
    items = (
        q.order_by(desc(AnomalyRecord.anomaly_score), desc(AnomalyRecord.detected_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    # Summary stats
    by_risk = dict(
        db.query(AnomalyRecord.risk_level, func.count(AnomalyRecord.id))
        .group_by(AnomalyRecord.risk_level)
        .all()
    )
    by_status = dict(
        db.query(AnomalyRecord.review_status, func.count(AnomalyRecord.id))
        .group_by(AnomalyRecord.review_status)
        .all()
    )
    by_type = [
        {"type": t, "count": int(c)}
        for t, c in db.query(AnomalyRecord.anomaly_type, func.count(AnomalyRecord.id))
        .group_by(AnomalyRecord.anomaly_type)
        .order_by(func.count(AnomalyRecord.id).desc())
        .all()
    ]

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
        "summary": {
            "by_risk": {lvl: int(by_risk.get(lvl, 0)) for lvl in ["Critical", "High", "Medium", "Low"]},
            "by_status": by_status,
            "by_type": by_type,
        },
        "items": [
            {
                "id": a.id,
                "payroll_record_id": a.payroll_record_id,
                "employee_id": a.employee_id,
                "employee_code": a.employee.employee_code if a.employee else "",
                "department_name": a.employee.department.name if (a.employee and a.employee.department) else "",
                "period_code": a.period.period_code if a.period else "",
                "anomaly_type": a.anomaly_type,
                "detected_at": a.detected_at.isoformat(),
                "anomaly_score": round(a.anomaly_score, 4),
                "risk_level": a.risk_level,
                "explanation": a.explanation,
                "contributing_features": json.loads(a.contributing_features_json or "[]"),
                "recommended_action": a.recommended_action,
                "review_status": a.review_status,
                "investigation_notes": a.investigation_notes,
                "reviewed_by": a.reviewer.full_name if a.reviewer else None,
                "reviewed_at": a.reviewed_at.isoformat() if a.reviewed_at else None,
                "gross_salary": float(a.payroll_record.gross_salary) if a.payroll_record else 0.0,
                "net_salary": float(a.payroll_record.net_salary) if a.payroll_record else 0.0,
            }
            for a in items
        ],
    }


@router.post("/run")
def trigger_anomaly_detection(
    payload: RunDetectionRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin", "payroll_officer", "data_analyst")),
    db: Session = Depends(get_db),
):
    result = run_anomaly_detection(
        db,
        period_id=payload.period_id,
        triggered_by=current_user.id,
        contamination=payload.contamination,
        persist=True,
    )
    log_audit(
        db,
        action="ML_ANOMALY_MODEL_RUN",
        resource_type="model_run",
        resource_id=str(result.get("model_run_id") or ""),
        user=current_user,
        details={
            "dataset_size": result["dataset_size"],
            "flagged_count": result["flagged_count"],
            "period_id": payload.period_id,
        },
        ip_address=get_client_ip(request),
    )
    return result


@router.put("/{anomaly_id}/review")
def review_anomaly(
    anomaly_id: int,
    payload: AnomalyReviewRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin", "payroll_officer")),
    db: Session = Depends(get_db),
):
    record = db.query(AnomalyRecord).filter(AnomalyRecord.id == anomaly_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Anomaly record not found.")

    record.review_status = payload.review_status
    record.investigation_notes = payload.investigation_notes
    record.reviewed_by = current_user.id
    record.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(record)

    log_audit(
        db,
        action="ANOMALY_REVIEWED",
        resource_type="anomaly_record",
        resource_id=str(record.id),
        user=current_user,
        details={"review_status": record.review_status, "anomaly_type": record.anomaly_type},
        ip_address=get_client_ip(request),
    )
    return {
        "id": record.id,
        "review_status": record.review_status,
        "investigation_notes": record.investigation_notes,
        "reviewed_at": record.reviewed_at.isoformat(),
    }


@router.get("/evaluation")
def get_model_evaluation(
    current_user: User = Depends(require_roles("admin", "payroll_officer", "data_analyst")),
    db: Session = Depends(get_db),
):
    """Returns real model evaluation metrics from the latest anomaly detection & forecasting runs."""
    latest_anom = (
        db.query(ModelRun)
        .filter(ModelRun.model_type == "anomaly_detection")
        .order_by(ModelRun.trained_at.desc())
        .first()
    )
    latest_fc = (
        db.query(ModelRun)
        .filter(ModelRun.model_type == "forecasting")
        .order_by(ModelRun.trained_at.desc())
        .first()
    )
    recent_runs = (
        db.query(ModelRun)
        .order_by(ModelRun.trained_at.desc())
        .limit(10)
        .all()
    )

    return {
        "anomaly_model": {
            "id": latest_anom.id,
            "model_name": latest_anom.model_name,
            "model_version": latest_anom.model_version,
            "trained_at": latest_anom.trained_at.isoformat(),
            "dataset_size": latest_anom.dataset_size,
            "parameters": json.loads(latest_anom.parameters_json or "{}"),
            "metrics": json.loads(latest_anom.metrics_json or "{}"),
        } if latest_anom else None,
        "forecast_model": {
            "id": latest_fc.id,
            "model_name": latest_fc.model_name,
            "model_version": latest_fc.model_version,
            "trained_at": latest_fc.trained_at.isoformat(),
            "dataset_size": latest_fc.dataset_size,
            "parameters": json.loads(latest_fc.parameters_json or "{}"),
            "metrics": json.loads(latest_fc.metrics_json or "{}"),
        } if latest_fc else None,
        "recent_runs": [
            {
                "id": r.id,
                "model_type": r.model_type,
                "model_name": r.model_name,
                "model_version": r.model_version,
                "trained_at": r.trained_at.isoformat(),
                "dataset_size": r.dataset_size,
                "status": r.status,
            }
            for r in recent_runs
        ],
    }
