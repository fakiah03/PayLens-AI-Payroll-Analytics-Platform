import csv
import io
from datetime import datetime, timezone
from typing import Any, List, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from backend.app.core.deps import get_client_ip, get_current_user, log_audit, require_roles
from backend.app.db.session import get_db
from backend.app.models.models import (
    AnomalyRecord,
    Department,
    Employee,
    ForecastResult,
    PayrollPeriod,
    PayrollRecord,
    User,
)

router = APIRouter(prefix="/api/reports", tags=["Reports & Export"])


REPORT_TYPES = {
    "monthly_payroll_summary": "Monthly Payroll Summary Report",
    "employee_payroll": "Employee Payroll Report",
    "department_cost": "Department Cost Report",
    "anomaly_detection": "Anomaly Detection Report",
    "payroll_forecast": "Payroll Forecast Report",
    "overtime_analysis": "Overtime Analysis Report",
}


def _build_report_data(
    db: Session,
    report_type: str,
    period_code: Optional[str],
    department_id: Optional[int],
    user_role: str,
) -> Tuple[str, List[str], List[List[Any]]]:
    title = REPORT_TYPES[report_type]

    if report_type == "monthly_payroll_summary":
        q = db.query(PayrollPeriod).order_by(PayrollPeriod.year.desc(), PayrollPeriod.month.desc())
        if period_code:
            q = q.filter(PayrollPeriod.period_code == period_code)
        rows = [
            [
                p.period_code, p.status, p.employee_count,
                f"{p.total_gross:,.2f}", f"{p.total_deductions:,.2f}", f"{p.total_net:,.2f}", p.pay_date.isoformat(),
            ]
            for p in q.all()
        ]
        return title, ["Period", "Status", "Employees", "Gross (MYR)", "Deductions (MYR)", "Net (MYR)", "Pay Date"], rows

    if report_type == "employee_payroll":
        if user_role == "data_analyst":
            raise HTTPException(status_code=403, detail="Data Analysts are not authorised to export individual employee payroll records.")
        q = (
            db.query(PayrollRecord)
            .options(joinedload(PayrollRecord.employee).joinedload(Employee.department), joinedload(PayrollRecord.period))
            .join(PayrollPeriod, PayrollPeriod.id == PayrollRecord.payroll_period_id)
            .join(Employee, Employee.id == PayrollRecord.employee_id)
        )
        if period_code:
            q = q.filter(PayrollPeriod.period_code == period_code)
        else:
            latest_p = db.query(PayrollPeriod).order_by(PayrollPeriod.year.desc(), PayrollPeriod.month.desc()).first()
            if latest_p:
                q = q.filter(PayrollRecord.payroll_period_id == latest_p.id)
        if department_id:
            q = q.filter(Employee.department_id == department_id)
        recs = q.order_by(Employee.employee_code.asc()).limit(600).all()
        rows = [
            [
                r.period.period_code, r.employee.employee_code, r.employee.full_name,
                r.employee.department.name if r.employee.department else "",
                f"{r.basic_salary:,.2f}", f"{r.overtime_pay:,.2f}", f"{r.bonuses:,.2f}",
                f"{r.statutory_deductions:,.2f}", f"{r.gross_salary:,.2f}", f"{r.net_salary:,.2f}",
            ]
            for r in recs
        ]
        return title, ["Period", "Emp ID", "Full Name", "Department", "Basic", "Overtime", "Bonus", "Statutory", "Gross", "Net"], rows

    if report_type == "department_cost":
        q = (
            db.query(
                Department.code,
                Department.name,
                Department.monthly_budget,
                func.count(PayrollRecord.id).label("hc"),
                func.sum(PayrollRecord.gross_salary).label("gross"),
                func.sum(PayrollRecord.overtime_pay).label("ot"),
                func.sum(PayrollRecord.bonuses).label("bonus"),
                func.sum(PayrollRecord.net_salary).label("net"),
            )
            .join(Employee, Employee.department_id == Department.id)
            .join(PayrollRecord, PayrollRecord.employee_id == Employee.id)
            .join(PayrollPeriod, PayrollPeriod.id == PayrollRecord.payroll_period_id)
        )
        if period_code:
            q = q.filter(PayrollPeriod.period_code == period_code)
        else:
            latest_p = db.query(PayrollPeriod).order_by(PayrollPeriod.year.desc(), PayrollPeriod.month.desc()).first()
            if latest_p:
                q = q.filter(PayrollRecord.payroll_period_id == latest_p.id)
        if department_id:
            q = q.filter(Department.id == department_id)
        rows = [
            [
                r.code, r.name, int(r.hc), f"{float(r.monthly_budget or 0):,.2f}",
                f"{float(r.gross or 0):,.2f}", f"{float(r.ot or 0):,.2f}",
                f"{float(r.bonus or 0):,.2f}", f"{float(r.net or 0):,.2f}",
            ]
            for r in q.group_by(Department.code, Department.name, Department.monthly_budget).all()
        ]
        return title, ["Code", "Department", "Headcount", "Budget (MYR)", "Gross (MYR)", "Overtime (MYR)", "Bonuses (MYR)", "Net (MYR)"], rows

    if report_type == "anomaly_detection":
        q = (
            db.query(AnomalyRecord)
            .options(joinedload(AnomalyRecord.employee).joinedload(Employee.department), joinedload(AnomalyRecord.period))
            .join(PayrollPeriod, PayrollPeriod.id == AnomalyRecord.payroll_period_id)
            .join(Employee, Employee.id == AnomalyRecord.employee_id)
        )
        if period_code:
            q = q.filter(PayrollPeriod.period_code == period_code)
        if department_id:
            q = q.filter(Employee.department_id == department_id)
        items = q.order_by(AnomalyRecord.anomaly_score.desc()).limit(500).all()
        rows = [
            [
                a.period.period_code if a.period else "",
                a.employee.employee_code if a.employee else "",
                a.employee.department.name if (a.employee and a.employee.department) else "",
                a.anomaly_type, a.risk_level, f"{a.anomaly_score:.3f}", a.review_status, a.recommended_action,
            ]
            for a in items
        ]
        return title, ["Period", "Emp ID", "Department", "Anomaly Type", "Risk", "Score", "Status", "Recommended Action"], rows

    if report_type == "payroll_forecast":
        items = db.query(ForecastResult).order_by(ForecastResult.created_at.desc(), ForecastResult.forecast_month.asc()).limit(60).all()
        rows = [
            [
                f.forecast_month, f.target_metric, f.horizon_months,
                f"{f.predicted_value:,.2f}", f"{f.lower_bound:,.2f}", f"{f.upper_bound:,.2f}", f"{f.baseline_value:,.2f}",
            ]
            for f in items
        ]
        return title, ["Forecast Month", "Metric", "Horizon", "Predicted (MYR)", "Lower 95% (MYR)", "Upper 95% (MYR)", "Baseline (MYR)"], rows

    # overtime_analysis
    q = (
        db.query(
            PayrollPeriod.period_code,
            Department.name,
            func.sum(PayrollRecord.overtime_hours).label("ot_hrs"),
            func.sum(PayrollRecord.overtime_pay).label("ot_pay"),
            func.avg(PayrollRecord.overtime_hours).label("avg_hrs"),
        )
        .join(PayrollRecord, PayrollRecord.payroll_period_id == PayrollPeriod.id)
        .join(Employee, Employee.id == PayrollRecord.employee_id)
        .join(Department, Department.id == Employee.department_id)
    )
    if period_code:
        q = q.filter(PayrollPeriod.period_code == period_code)
    if department_id:
        q = q.filter(Department.id == department_id)
    rows = [
        [r.period_code, r.name, f"{float(r.ot_hrs or 0):,.1f}", f"{float(r.ot_pay or 0):,.2f}", f"{float(r.avg_hrs or 0):,.2f}"]
        for r in q.group_by(PayrollPeriod.period_code, Department.name).order_by(PayrollPeriod.period_code.desc()).limit(300).all()
    ]
    return title, ["Period", "Department", "Total OT Hours", "Total OT Pay (MYR)", "Avg OT Hours/Emp"], rows


@router.get("/catalog")
def list_report_catalog(
    current_user: User = Depends(require_roles("admin", "payroll_officer", "data_analyst")),
):
    role = current_user.role.name if current_user.role else ""
    catalog = []
    for key, name in REPORT_TYPES.items():
        if key == "employee_payroll" and role == "data_analyst":
            continue
        catalog.append({"key": key, "name": name, "formats": ["csv", "xlsx", "pdf"]})
    return catalog


@router.get("/export/{report_type}")
def export_report(
    report_type: str,
    request: Request,
    export_format: str = Query("csv", alias="format", pattern="^(csv|xlsx|pdf)$"),
    period_code: Optional[str] = Query(None),
    department_id: Optional[int] = Query(None),
    current_user: User = Depends(require_roles("admin", "payroll_officer", "data_analyst")),
    db: Session = Depends(get_db),
):
    if report_type not in REPORT_TYPES:
        raise HTTPException(status_code=404, detail="Unknown report type.")

    role = current_user.role.name if current_user.role else ""
    title, headers, rows = _build_report_data(db, report_type, period_code, department_id, role)
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    filter_summary = f"Period: {period_code or 'All/Latest'} | Department ID: {department_id or 'All'}"

    log_audit(
        db,
        action="REPORT_EXPORTED",
        resource_type="report",
        resource_id=report_type,
        user=current_user,
        details={"format": export_format, "rows": len(rows), "period_code": period_code},
        ip_address=get_client_ip(request),
    )

    if export_format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([f"PayLens AI — {title}"])
        writer.writerow([f"Generated: {generated_at} | Filters: {filter_summary}"])
        writer.writerow([])
        writer.writerow(headers)
        writer.writerows(rows)
        buf.seek(0)
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename=paylens_{report_type}.csv"},
        )

    if export_format == "xlsx":
        wb = Workbook()
        ws = wb.active
        ws.title = "Report"
        ws.append([f"PayLens AI — {title}"])
        ws.append([f"Generated: {generated_at} | {filter_summary}"])
        ws.append([])
        ws.append(headers)
        header_fill = PatternFill(start_color="6366F1", end_color="6366F1", fill_type="solid")
        for cell in ws[4]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = header_fill
        for row in rows:
            ws.append(row)
        out = io.BytesIO()
        wb.save(out)
        out.seek(0)
        return StreamingResponse(
            out,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename=paylens_{report_type}.xlsx"},
        )

    # PDF export
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=landscape(A4), leftMargin=24, rightMargin=24, topMargin=28, bottomMargin=28)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(f"<b>PayLens AI — {title}</b>", styles["Title"]),
        Paragraph(f"Generated: {generated_at} | {filter_summary}", styles["Normal"]),
        Spacer(1, 12),
    ]
    table_data = [headers] + [[str(c)[:38] for c in r] for r in rows[:120]]
    tbl = Table(table_data, repeatRows=1)
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#6366F1")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    elements.append(tbl)
    doc.build(elements)
    out.seek(0)
    return StreamingResponse(
        out,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=paylens_{report_type}.pdf"},
    )
