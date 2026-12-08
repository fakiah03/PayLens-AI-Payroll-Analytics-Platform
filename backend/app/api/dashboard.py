import json
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from backend.app.core.deps import get_current_user, require_roles
from backend.app.db.session import get_db
from backend.app.models.models import (
    AnomalyRecord,
    AuditLog,
    Department,
    Employee,
    ForecastResult,
    Notification,
    PayrollPeriod,
    PayrollRecord,
    SystemSetting,
    User,
)

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/executive")
def get_executive_dashboard(
    start_period: Optional[str] = Query(None, description="YYYY-MM"),
    end_period: Optional[str] = Query(None, description="YYYY-MM"),
    department_id: Optional[int] = Query(None),
    employment_type: Optional[str] = Query(None),
    payroll_status: Optional[str] = Query(None),
    current_user: User = Depends(require_roles("admin", "payroll_officer", "data_analyst")),
    db: Session = Depends(get_db),
):
    # Base filtered query for payroll records
    def apply_filters(q):
        if start_period:
            q = q.filter(PayrollPeriod.period_code >= start_period)
        if end_period:
            q = q.filter(PayrollPeriod.period_code <= end_period)
        if department_id:
            q = q.filter(Employee.department_id == department_id)
        if employment_type:
            q = q.filter(Employee.employment_type == employment_type)
        if payroll_status:
            q = q.filter(PayrollRecord.status == payroll_status)
        return q

    # 1. Monthly Payroll Trends
    monthly_q = apply_filters(
        db.query(
            PayrollPeriod.period_code,
            PayrollPeriod.year,
            PayrollPeriod.month,
            func.sum(PayrollRecord.gross_salary).label("gross"),
            func.sum(PayrollRecord.net_salary).label("net"),
            func.sum(PayrollRecord.overtime_pay).label("overtime"),
            func.sum(PayrollRecord.bonuses).label("bonuses"),
            func.count(PayrollRecord.id).label("headcount"),
        )
        .join(PayrollRecord, PayrollRecord.payroll_period_id == PayrollPeriod.id)
        .join(Employee, Employee.id == PayrollRecord.employee_id)
    )
    monthly_rows = (
        monthly_q.group_by(PayrollPeriod.period_code, PayrollPeriod.year, PayrollPeriod.month)
        .order_by(PayrollPeriod.year.asc(), PayrollPeriod.month.asc())
        .all()
    )

    monthly_trends = [
        {
            "period": r.period_code,
            "gross": round(float(r.gross or 0), 2),
            "net": round(float(r.net or 0), 2),
            "overtime": round(float(r.overtime or 0), 2),
            "bonuses": round(float(r.bonuses or 0), 2),
            "headcount": int(r.headcount or 0),
        }
        for r in monthly_rows
    ]

    latest_period_code = monthly_trends[-1]["period"] if monthly_trends else None
    prev_period_code = monthly_trends[-2]["period"] if len(monthly_trends) >= 2 else None

    # Latest month KPIs (or filtered aggregate)
    latest_gross = monthly_trends[-1]["gross"] if monthly_trends else 0.0
    prev_gross = monthly_trends[-2]["gross"] if len(monthly_trends) >= 2 else latest_gross
    mom_change_pct = round(((latest_gross - prev_gross) / prev_gross * 100.0) if prev_gross else 0.0, 2)
    latest_ot = monthly_trends[-1]["overtime"] if monthly_trends else 0.0

    # Active employees count
    emp_q = db.query(Employee).filter(Employee.status != "Archived")
    if department_id:
        emp_q = emp_q.filter(Employee.department_id == department_id)
    if employment_type:
        emp_q = emp_q.filter(Employee.employment_type == employment_type)
    total_employees = emp_q.count()
    avg_salary = float(emp_q.with_entities(func.avg(Employee.basic_salary)).scalar() or 0.0)

    # Anomalies count & risk distribution
    anom_q = (
        db.query(AnomalyRecord)
        .join(PayrollPeriod, PayrollPeriod.id == AnomalyRecord.payroll_period_id)
        .join(Employee, Employee.id == AnomalyRecord.employee_id)
    )
    if start_period:
        anom_q = anom_q.filter(PayrollPeriod.period_code >= start_period)
    if end_period:
        anom_q = anom_q.filter(PayrollPeriod.period_code <= end_period)
    if department_id:
        anom_q = anom_q.filter(Employee.department_id == department_id)
    if employment_type:
        anom_q = anom_q.filter(Employee.employment_type == employment_type)

    total_anomalies = anom_q.count()
    open_anomalies = anom_q.filter(AnomalyRecord.review_status.in_(["Open", "Investigating", "Escalated"])).count()

    risk_counts_raw = dict(
        anom_q.with_entities(AnomalyRecord.risk_level, func.count(AnomalyRecord.id))
        .group_by(AnomalyRecord.risk_level)
        .all()
    )
    risk_distribution = [
        {"risk": lvl, "count": int(risk_counts_raw.get(lvl, 0))}
        for lvl in ["Critical", "High", "Medium", "Low"]
    ]

    # 2. Payroll Cost by Department (latest period in filter)
    dept_q = (
        db.query(
            Department.id,
            Department.code,
            Department.name,
            Department.monthly_budget,
            func.sum(PayrollRecord.gross_salary).label("gross"),
            func.sum(PayrollRecord.overtime_pay).label("overtime"),
            func.count(PayrollRecord.id).label("headcount"),
        )
        .join(Employee, Employee.department_id == Department.id)
        .join(PayrollRecord, PayrollRecord.employee_id == Employee.id)
        .join(PayrollPeriod, PayrollPeriod.id == PayrollRecord.payroll_period_id)
    )
    if latest_period_code:
        dept_q = dept_q.filter(PayrollPeriod.period_code == latest_period_code)
    if department_id:
        dept_q = dept_q.filter(Department.id == department_id)
    if employment_type:
        dept_q = dept_q.filter(Employee.employment_type == employment_type)
    if payroll_status:
        dept_q = dept_q.filter(PayrollRecord.status == payroll_status)

    dept_rows = (
        dept_q.group_by(Department.id, Department.code, Department.name, Department.monthly_budget)
        .order_by(func.sum(PayrollRecord.gross_salary).desc())
        .all()
    )
    dept_costs = [
        {
            "department_id": r.id,
            "code": r.code,
            "name": r.name,
            "gross": round(float(r.gross or 0), 2),
            "budget": round(float(r.monthly_budget or 0), 2),
            "overtime": round(float(r.overtime or 0), 2),
            "headcount": int(r.headcount or 0),
        }
        for r in dept_rows
    ]

    # 3. Salary Distribution histogram (active employees)
    salaries = [float(s[0]) for s in emp_q.with_entities(Employee.basic_salary).all()]
    buckets = [
        ("RM 2k–4k", 0, 4000),
        ("RM 4k–6k", 4000, 6000),
        ("RM 6k–8k", 6000, 8000),
        ("RM 8k–10k", 8000, 10000),
        ("RM 10k–13k", 10000, 13000),
        ("RM 13k+", 13000, 9999999),
    ]
    salary_distribution = [
        {"range": label, "count": sum(1 for v in salaries if lo <= v < hi)}
        for label, lo, hi in buckets
    ]

    # 4. Actual vs Forecast Payroll
    latest_forecasts = (
        db.query(ForecastResult)
        .filter(ForecastResult.target_metric == "total_payroll", ForecastResult.department_id.is_(None))
        .order_by(ForecastResult.created_at.desc(), ForecastResult.forecast_month.asc())
        .limit(6)
        .all()
    )
    # Deduplicate by forecast_month keeping newest
    forecast_by_month = {}
    for fr in latest_forecasts:
        if fr.forecast_month not in forecast_by_month:
            forecast_by_month[fr.forecast_month] = fr
    sorted_forecasts = [forecast_by_month[k] for k in sorted(forecast_by_month.keys())]

    predicted_next_month = float(sorted_forecasts[0].predicted_value) if sorted_forecasts else round(latest_gross * 1.02, 2)
    actual_vs_forecast = [
        {"period": m["period"], "actual": m["gross"], "forecast": None, "lower": None, "upper": None}
        for m in monthly_trends[-6:]
    ] + [
        {
            "period": fr.forecast_month,
            "actual": None,
            "forecast": round(float(fr.predicted_value), 2),
            "lower": round(float(fr.lower_bound), 2),
            "upper": round(float(fr.upper_bound), 2),
        }
        for fr in sorted_forecasts[:6]
    ]

    # 5. High-risk anomaly alerts
    high_risk_alerts_raw = (
        anom_q.filter(AnomalyRecord.risk_level.in_(["Critical", "High"]))
        .order_by(AnomalyRecord.anomaly_score.desc(), AnomalyRecord.detected_at.desc())
        .limit(6)
        .all()
    )
    high_risk_alerts = [
        {
            "id": a.id,
            "employee_code": a.employee.employee_code if a.employee else "",
            "department": a.employee.department.name if (a.employee and a.employee.department) else "",
            "period_code": a.period.period_code if a.period else "",
            "anomaly_type": a.anomaly_type,
            "risk_level": a.risk_level,
            "score": round(a.anomaly_score, 3),
            "review_status": a.review_status,
            "explanation": a.explanation,
        }
        for a in high_risk_alerts_raw
    ]

    # 6. Pending payroll approvals
    pending_periods = (
        db.query(PayrollPeriod)
        .filter(PayrollPeriod.status.in_(["Draft", "Processing", "Under Review"]))
        .order_by(PayrollPeriod.year.desc(), PayrollPeriod.month.desc())
        .limit(5)
        .all()
    )
    pending_approvals = [
        {
            "id": p.id,
            "period_code": p.period_code,
            "status": p.status,
            "employee_count": p.employee_count,
            "total_gross": float(p.total_gross),
            "total_net": float(p.total_net),
            "pay_date": p.pay_date.isoformat(),
        }
        for p in pending_periods
    ]

    # 7. Recent payroll activities from audit logs
    recent_logs = (
        db.query(AuditLog)
        .order_by(AuditLog.created_at.desc())
        .limit(8)
        .all()
    )
    recent_activities = [
        {
            "id": lg.id,
            "action": lg.action,
            "resource_type": lg.resource_type,
            "resource_id": lg.resource_id,
            "user_email": lg.user_email,
            "status": lg.status,
            "created_at": lg.created_at.isoformat(),
        }
        for lg in recent_logs
    ]

    # 8. Dynamic AI-generated insights (derived strictly from live DB statistics)
    insights = []
    if dept_costs:
        top_dept = dept_costs[0]
        share = round((top_dept["gross"] / latest_gross * 100.0) if latest_gross else 0.0, 1)
        insights.append({
            "title": f"{top_dept['name']} leads payroll spend ({share}%)",
            "detail": f"RM {top_dept['gross']:,.2f} across {top_dept['headcount']} employees in {latest_period_code}.",
            "type": "info",
        })
    if mom_change_pct != 0:
        direction = "increased" if mom_change_pct > 0 else "decreased"
        insights.append({
            "title": f"Month-over-month payroll {direction} by {abs(mom_change_pct):.1f}%",
            "detail": f"Compared {latest_period_code} (RM {latest_gross:,.2f}) against {prev_period_code} (RM {prev_gross:,.2f}).",
            "type": "warning" if abs(mom_change_pct) > 8 else "success",
        })
    if open_anomalies > 0:
        crit_cnt = risk_counts_raw.get("Critical", 0)
        insights.append({
            "title": f"{open_anomalies} payroll anomalies awaiting review",
            "detail": f"Includes {crit_cnt} critical-risk records flagged by Isolation Forest + deterministic integrity rules.",
            "type": "critical" if crit_cnt > 0 else "warning",
        })
    if sorted_forecasts:
        next_m = sorted_forecasts[0]
        diff = float(next_m.predicted_value) - latest_gross
        insights.append({
            "title": f"Forecast for {next_m.forecast_month}: RM {float(next_m.predicted_value):,.2f}",
            "detail": f"Projected {'+' if diff >= 0 else '-'}RM {abs(diff):,.2f} vs {latest_period_code} (95% CI: RM {float(next_m.lower_bound):,.0f}–RM {float(next_m.upper_bound):,.0f}).",
            "type": "info",
        })

    # 9. Upcoming payroll schedule
    sched_setting = db.query(SystemSetting).filter(SystemSetting.key == "payroll_schedule").first()
    sched_cfg = json.loads(sched_setting.value_json) if sched_setting else {"cutoff_day": 20, "approval_deadline_day": 24, "pay_day": 28}
    today = date.today()
    upcoming_schedule = [
        {"milestone": "Attendance & Overtime Cutoff", "date": date(today.year, today.month, min(28, sched_cfg.get("cutoff_day", 20))).isoformat(), "status": "Upcoming"},
        {"milestone": "AI Anomaly Review & Approval Deadline", "date": date(today.year, today.month, min(28, sched_cfg.get("approval_deadline_day", 24))).isoformat(), "status": "Scheduled"},
        {"milestone": "Salary Disbursement & Payslip Release", "date": date(today.year, today.month, min(28, sched_cfg.get("pay_day", 28))).isoformat(), "status": "Scheduled"},
    ]

    all_periods = [
        p[0] for p in db.query(PayrollPeriod.period_code).order_by(PayrollPeriod.year.asc(), PayrollPeriod.month.asc()).all()
    ]

    return {
        "kpis": {
            "total_payroll_expenses": round(latest_gross, 2),
            "mom_change_pct": mom_change_pct,
            "total_employees": total_employees,
            "average_salary": round(avg_salary, 2),
            "total_overtime_expenses": round(latest_ot, 2),
            "anomalies_detected": total_anomalies,
            "open_anomalies": open_anomalies,
            "predicted_next_month_payroll": round(predicted_next_month, 2),
            "latest_period": latest_period_code,
        },
        "charts": {
            "monthly_trends": monthly_trends,
            "department_costs": dept_costs,
            "salary_distribution": salary_distribution,
            "overtime_by_department": [
                {"department": d["name"], "code": d["code"], "overtime": d["overtime"]}
                for d in sorted(dept_costs, key=lambda x: x["overtime"], reverse=True)
            ],
            "actual_vs_forecast": actual_vs_forecast,
            "anomaly_risk_distribution": risk_distribution,
        },
        "recent_activities": recent_activities,
        "ai_insights": insights,
        "pending_approvals": pending_approvals,
        "high_risk_alerts": high_risk_alerts,
        "upcoming_schedule": upcoming_schedule,
        "available_periods": all_periods,
    }


@router.get("/search")
def global_search(
    q: str = Query(..., min_length=2, max_length=80),
    current_user: User = Depends(require_roles("admin", "payroll_officer", "data_analyst")),
    db: Session = Depends(get_db),
):
    term = f"%{q.strip()}%"
    employees = (
        db.query(Employee)
        .filter(or_(Employee.employee_code.ilike(term), Employee.full_name.ilike(term), Employee.job_title.ilike(term)))
        .limit(6)
        .all()
    )
    periods = db.query(PayrollPeriod).filter(PayrollPeriod.period_code.ilike(term)).limit(5).all()
    anomalies = (
        db.query(AnomalyRecord)
        .filter(or_(AnomalyRecord.anomaly_type.ilike(term), AnomalyRecord.risk_level.ilike(term)))
        .limit(5)
        .all()
    )
    return {
        "employees": [{"id": e.id, "code": e.employee_code, "name": e.full_name, "title": e.job_title} for e in employees],
        "periods": [{"id": p.id, "period_code": p.period_code, "status": p.status} for p in periods],
        "anomalies": [{"id": a.id, "type": a.anomaly_type, "risk": a.risk_level} for a in anomalies],
    }


@router.get("/notifications")
def list_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role_name = current_user.role.name if current_user.role else "employee"
    items = (
        db.query(Notification)
        .filter(
            or_(
                Notification.user_id == current_user.id,
                Notification.role_target == role_name,
                Notification.role_target.is_(None),
            )
        )
        .order_by(Notification.created_at.desc())
        .limit(20)
        .all()
    )
    return [
        {
            "id": n.id,
            "title": n.title,
            "message": n.message,
            "severity": n.severity,
            "is_read": n.is_read,
            "link": n.link,
            "created_at": n.created_at.isoformat(),
        }
        for n in items
    ]


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    n = db.query(Notification).filter(Notification.id == notification_id).first()
    if n:
        n.is_read = True
        db.commit()
    return {"status": "ok"}
