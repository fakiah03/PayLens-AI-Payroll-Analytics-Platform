import json
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.core.deps import require_roles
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

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("/overview")
def get_advanced_analytics(
    start_period: Optional[str] = Query(None),
    end_period: Optional[str] = Query(None),
    department_id: Optional[int] = Query(None),
    current_user: User = Depends(require_roles("admin", "payroll_officer", "data_analyst")),
    db: Session = Depends(get_db),
):
    # 1. Monthly payroll growth rate & overtime trends
    mq = (
        db.query(
            PayrollPeriod.period_code,
            PayrollPeriod.year,
            PayrollPeriod.month,
            func.sum(PayrollRecord.gross_salary).label("gross"),
            func.sum(PayrollRecord.basic_salary).label("basic"),
            func.sum(PayrollRecord.overtime_pay).label("overtime_pay"),
            func.sum(PayrollRecord.overtime_hours).label("overtime_hours"),
            func.sum(PayrollRecord.bonuses).label("bonuses"),
            func.sum(PayrollRecord.allowances).label("allowances"),
            func.count(PayrollRecord.id).label("records"),
        )
        .join(PayrollRecord, PayrollRecord.payroll_period_id == PayrollPeriod.id)
        .join(Employee, Employee.id == PayrollRecord.employee_id)
    )
    if start_period:
        mq = mq.filter(PayrollPeriod.period_code >= start_period)
    if end_period:
        mq = mq.filter(PayrollPeriod.period_code <= end_period)
    if department_id:
        mq = mq.filter(Employee.department_id == department_id)

    mrows = (
        mq.group_by(PayrollPeriod.period_code, PayrollPeriod.year, PayrollPeriod.month)
        .order_by(PayrollPeriod.year.asc(), PayrollPeriod.month.asc())
        .all()
    )

    growth_series = []
    overtime_trends = []
    compensation_trends = []
    prev_gross = None
    for r in mrows:
        g = round(float(r.gross or 0), 2)
        growth = round(((g - prev_gross) / prev_gross * 100.0), 2) if prev_gross else 0.0
        prev_gross = g
        growth_series.append({"period": r.period_code, "gross": g, "growth_rate_pct": growth})
        overtime_trends.append({
            "period": r.period_code,
            "overtime_pay": round(float(r.overtime_pay or 0), 2),
            "overtime_hours": round(float(r.overtime_hours or 0), 1),
        })
        compensation_trends.append({
            "period": r.period_code,
            "basic": round(float(r.basic or 0), 2),
            "allowances": round(float(r.allowances or 0), 2),
            "overtime": round(float(r.overtime_pay or 0), 2),
            "bonuses": round(float(r.bonuses or 0), 2),
        })

    latest_period = mrows[-1].period_code if mrows else None

    # 2. Department salary distribution, average salary & budget variance
    dq = (
        db.query(
            Department.id,
            Department.code,
            Department.name,
            Department.monthly_budget,
            func.count(PayrollRecord.id).label("headcount"),
            func.sum(PayrollRecord.gross_salary).label("actual_gross"),
            func.avg(PayrollRecord.basic_salary).label("avg_basic"),
            func.min(PayrollRecord.basic_salary).label("min_basic"),
            func.max(PayrollRecord.basic_salary).label("max_basic"),
        )
        .join(Employee, Employee.department_id == Department.id)
        .join(PayrollRecord, PayrollRecord.employee_id == Employee.id)
        .join(PayrollPeriod, PayrollPeriod.id == PayrollRecord.payroll_period_id)
    )
    if latest_period:
        dq = dq.filter(PayrollPeriod.period_code == latest_period)
    if department_id:
        dq = dq.filter(Department.id == department_id)

    drows = dq.group_by(Department.id, Department.code, Department.name, Department.monthly_budget).all()
    dept_analytics = []
    for r in drows:
        actual = round(float(r.actual_gross or 0), 2)
        budget = round(float(r.monthly_budget or 0), 2)
        variance = round(actual - budget, 2)
        variance_pct = round((variance / budget * 100.0) if budget else 0.0, 2)
        dept_analytics.append({
            "department_id": r.id,
            "code": r.code,
            "name": r.name,
            "headcount": int(r.headcount or 0),
            "actual_gross": actual,
            "monthly_budget": budget,
            "variance": variance,
            "variance_pct": variance_pct,
            "avg_salary": round(float(r.avg_basic or 0), 2),
            "min_salary": round(float(r.min_basic or 0), 2),
            "max_salary": round(float(r.max_basic or 0), 2),
        })

    # 3. Processing error rate & anomaly detection performance
    total_records = db.query(func.count(PayrollRecord.id)).scalar() or 0
    total_anomalies = db.query(func.count(AnomalyRecord.id)).scalar() or 0
    resolved_anomalies = (
        db.query(func.count(AnomalyRecord.id))
        .filter(AnomalyRecord.review_status.in_(["Resolved", "False Positive"]))
        .scalar()
        or 0
    )
    error_rate_pct = round((total_anomalies / total_records * 100.0) if total_records else 0.0, 3)

    latest_model = (
        db.query(ModelRun)
        .filter(ModelRun.model_type == "anomaly_detection")
        .order_by(ModelRun.trained_at.desc())
        .first()
    )
    model_metrics = json.loads(latest_model.metrics_json) if (latest_model and latest_model.metrics_json) else {}

    # YoY growth rate (latest vs 12 months earlier)
    yoy_growth_pct = 0.0
    if len(growth_series) >= 13 and growth_series[-13]["gross"] > 0:
        yoy_growth_pct = round(
            (growth_series[-1]["gross"] - growth_series[-13]["gross"]) / growth_series[-13]["gross"] * 100.0,
            2,
        )

    return {
        "latest_period": latest_period,
        "summary": {
            "yoy_growth_pct": yoy_growth_pct,
            "processing_error_rate_pct": error_rate_pct,
            "total_records_analysed": int(total_records),
            "total_anomalies": int(total_anomalies),
            "anomaly_resolution_rate_pct": round((resolved_anomalies / total_anomalies * 100.0) if total_anomalies else 100.0, 1),
            "model_precision": model_metrics.get("precision"),
            "model_recall": model_metrics.get("recall"),
            "model_f1": model_metrics.get("f1_score"),
        },
        "growth_series": growth_series,
        "overtime_trends": overtime_trends,
        "compensation_trends": compensation_trends,
        "department_analytics": sorted(dept_analytics, key=lambda x: x["actual_gross"], reverse=True),
    }
