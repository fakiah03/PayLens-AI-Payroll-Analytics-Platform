import calendar
import json
from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from backend.app.core.deps import get_client_ip, get_current_user, log_audit, require_roles
from backend.app.db.session import get_db
from backend.app.models.models import (
    Employee,
    Notification,
    PayrollApproval,
    PayrollDeduction,
    PayrollPeriod,
    PayrollRecord,
    SystemSetting,
    User,
)
from backend.app.services.payroll_calc import DEFAULT_STATUTORY_RULES, compute_payroll_components, money
from machine_learning.anomaly_detector import run_anomaly_detection

router = APIRouter(prefix="/api/payroll", tags=["Payroll"])


class CreatePeriodRequest(BaseModel):
    year: int = Field(..., ge=2020, le=2035)
    month: int = Field(..., ge=1, le=12)


class PayrollRecordUpdateRequest(BaseModel):
    overtime_hours: Optional[Decimal] = Field(None, ge=0, le=200)
    bonuses: Optional[Decimal] = Field(None, ge=0, le=500000)
    unpaid_leave_days: Optional[Decimal] = Field(None, ge=0, le=31)
    other_deductions: Optional[Decimal] = Field(None, ge=0, le=500000)
    allowances: Optional[Decimal] = Field(None, ge=0, le=100000)


class ApprovalActionRequest(BaseModel):
    comment: str = Field(default="", max_length=500)


class SinglePayrollCreateRequest(BaseModel):
    payroll_period_id: int
    employee_id: int
    overtime_hours: Decimal = Field(default=Decimal("0.00"), ge=0, le=200)
    bonuses: Decimal = Field(default=Decimal("0.00"), ge=0, le=500000)
    unpaid_leave_days: Decimal = Field(default=Decimal("0.00"), ge=0, le=31)
    other_deductions: Decimal = Field(default=Decimal("0.00"), ge=0, le=500000)


def _get_statutory_rules(db: Session) -> dict:
    setting = db.query(SystemSetting).filter(SystemSetting.key == "malaysia_statutory_rules").first()
    if setting and setting.value_json:
        try:
            return json.loads(setting.value_json)
        except json.JSONDecodeError:
            pass
    return DEFAULT_STATUTORY_RULES


def _refresh_period_totals(db: Session, period: PayrollPeriod) -> None:
    agg = (
        db.query(
            func.coalesce(func.sum(PayrollRecord.gross_salary), 0),
            func.coalesce(
                func.sum(
                    PayrollRecord.statutory_deductions
                    + PayrollRecord.unpaid_leave_deduction
                    + PayrollRecord.other_deductions
                ),
                0,
            ),
            func.coalesce(func.sum(PayrollRecord.net_salary), 0),
            func.count(PayrollRecord.id),
        )
        .filter(PayrollRecord.payroll_period_id == period.id)
        .first()
    )
    period.total_gross = money(agg[0])
    period.total_deductions = money(agg[1])
    period.total_net = money(agg[2])
    period.employee_count = int(agg[3])


@router.get("/periods")
def list_periods(
    current_user: User = Depends(require_roles("admin", "payroll_officer", "data_analyst")),
    db: Session = Depends(get_db),
):
    periods = (
        db.query(PayrollPeriod)
        .options(joinedload(PayrollPeriod.approvals).joinedload(PayrollApproval.actor))
        .order_by(PayrollPeriod.year.desc(), PayrollPeriod.month.desc())
        .all()
    )
    return [
        {
            "id": p.id,
            "period_code": p.period_code,
            "year": p.year,
            "month": p.month,
            "start_date": p.start_date.isoformat(),
            "end_date": p.end_date.isoformat(),
            "pay_date": p.pay_date.isoformat(),
            "status": p.status,
            "total_gross": float(p.total_gross),
            "total_deductions": float(p.total_deductions),
            "total_net": float(p.total_net),
            "employee_count": p.employee_count,
            "approvals": [
                {
                    "id": a.id,
                    "action": a.action,
                    "actor": a.actor.full_name if a.actor else "System",
                    "comment": a.comment,
                    "created_at": a.created_at.isoformat(),
                }
                for a in sorted(p.approvals, key=lambda x: x.created_at, reverse=True)
            ],
        }
        for p in periods
    ]


@router.post("/periods", status_code=status.HTTP_201_CREATED)
def create_period(
    payload: CreatePeriodRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin", "payroll_officer")),
    db: Session = Depends(get_db),
):
    pcode = f"{payload.year:04d}-{payload.month:02d}"
    if db.query(PayrollPeriod).filter(PayrollPeriod.period_code == pcode).first():
        raise HTTPException(status_code=409, detail=f"Payroll period {pcode} already exists.")

    last_day = calendar.monthrange(payload.year, payload.month)[1]
    period = PayrollPeriod(
        period_code=pcode,
        year=payload.year,
        month=payload.month,
        start_date=date(payload.year, payload.month, 1),
        end_date=date(payload.year, payload.month, last_day),
        pay_date=date(payload.year, payload.month, min(28, last_day)),
        status="Draft",
        created_by=current_user.id,
    )
    db.add(period)
    db.commit()
    db.refresh(period)

    log_audit(
        db,
        action="PAYROLL_PERIOD_CREATED",
        resource_type="payroll_period",
        resource_id=pcode,
        user=current_user,
        ip_address=get_client_ip(request),
    )
    return {
        "id": period.id,
        "period_code": period.period_code,
        "status": period.status,
        "pay_date": period.pay_date.isoformat(),
    }


@router.post("/periods/{period_id}/calculate")
def calculate_period_payroll(
    period_id: int,
    request: Request,
    current_user: User = Depends(require_roles("admin", "payroll_officer")),
    db: Session = Depends(get_db),
):
    """
    Steps 2 & 3 of Payroll Workflow:
    Retrieve active employees and calculate Decimal-based payroll + configurable Malaysian statutory deductions.
    Prevents duplicate payroll records for the same employee and period.
    """
    period = db.query(PayrollPeriod).filter(PayrollPeriod.id == period_id).first()
    if not period:
        raise HTTPException(status_code=404, detail="Payroll period not found.")
    if period.status in ("Approved", "Paid"):
        raise HTTPException(status_code=400, detail=f"Cannot recalculate a payroll period in '{period.status}' status.")

    rules = _get_statutory_rules(db)
    active_employees = db.query(Employee).filter(Employee.status == "Active").all()
    existing_emp_ids = {
        r[0]
        for r in db.query(PayrollRecord.employee_id)
        .filter(PayrollRecord.payroll_period_id == period.id)
        .all()
    }

    created_count = 0
    for emp in active_employees:
        if emp.id in existing_emp_ids:
            continue
        totals, ded_items = compute_payroll_components(
            basic_salary=emp.basic_salary,
            allowances=emp.allowances,
            rules=rules,
        )
        rec = PayrollRecord(
            payroll_period_id=period.id,
            employee_id=emp.id,
            payment_sequence=1,
            basic_salary=totals["basic_salary"],
            overtime_hours=totals["overtime_hours"],
            overtime_pay=totals["overtime_pay"],
            allowances=totals["allowances"],
            bonuses=totals["bonuses"],
            unpaid_leave_days=totals["unpaid_leave_days"],
            unpaid_leave_deduction=totals["unpaid_leave_deduction"],
            other_deductions=totals["other_deductions"],
            statutory_deductions=totals["statutory_deductions"],
            gross_salary=totals["gross_salary"],
            net_salary=totals["net_salary"],
            status="Processing",
        )
        db.add(rec)
        db.flush()
        for item in ded_items:
            db.add(
                PayrollDeduction(
                    payroll_record_id=rec.id,
                    component_code=item["component_code"],
                    component_name=item["component_name"],
                    employee_amount=item["employee_amount"],
                    employer_amount=item["employer_amount"],
                    rate_applied=item["rate_applied"],
                    effective_date=item["effective_date"],
                    is_demo_estimate=item["is_demo_estimate"],
                    notes=item["notes"],
                )
            )
        created_count += 1

    period.status = "Processing"
    _refresh_period_totals(db, period)
    db.commit()

    log_audit(
        db,
        action="PAYROLL_CALCULATED",
        resource_type="payroll_period",
        resource_id=period.period_code,
        user=current_user,
        details={"records_created": created_count, "total_employees": period.employee_count},
        ip_address=get_client_ip(request),
    )

    return {
        "period_code": period.period_code,
        "status": period.status,
        "records_created": created_count,
        "skipped_existing": len(existing_emp_ids),
        "total_gross": float(period.total_gross),
        "total_net": float(period.total_net),
        "statutory_disclaimer": rules.get("disclaimer", ""),
    }


@router.post("/records", status_code=status.HTTP_201_CREATED)
def create_single_payroll_record(
    payload: SinglePayrollCreateRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin", "payroll_officer")),
    db: Session = Depends(get_db),
):
    """
    Creates a single payroll record while strictly preventing duplicate payroll processing
    for the same employee and payroll period.
    """
    period = db.query(PayrollPeriod).filter(PayrollPeriod.id == payload.payroll_period_id).first()
    if not period:
        raise HTTPException(status_code=404, detail="Payroll period not found.")
    if period.status in ("Approved", "Paid"):
        raise HTTPException(status_code=400, detail="Cannot add records to an Approved or Paid period.")

    emp = db.query(Employee).filter(Employee.id == payload.employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")

    duplicate = (
        db.query(PayrollRecord)
        .filter(
            PayrollRecord.payroll_period_id == payload.payroll_period_id,
            PayrollRecord.employee_id == payload.employee_id,
        )
        .first()
    )
    if duplicate:
        raise HTTPException(
            status_code=409,
            detail=f"Duplicate payroll prevented: employee {emp.employee_code} already has a payroll record for period {period.period_code}.",
        )

    rules = _get_statutory_rules(db)
    totals, ded_items = compute_payroll_components(
        basic_salary=emp.basic_salary,
        allowances=emp.allowances,
        overtime_hours=payload.overtime_hours,
        bonuses=payload.bonuses,
        unpaid_leave_days=payload.unpaid_leave_days,
        other_deductions=payload.other_deductions,
        rules=rules,
    )
    rec = PayrollRecord(
        payroll_period_id=period.id,
        employee_id=emp.id,
        payment_sequence=1,
        status=period.status,
        **totals,
    )
    db.add(rec)
    db.flush()
    for item in ded_items:
        db.add(PayrollDeduction(payroll_record_id=rec.id, **item))

    _refresh_period_totals(db, period)
    db.commit()
    db.refresh(rec)

    log_audit(
        db,
        action="PAYROLL_RECORD_CREATED",
        resource_type="payroll_record",
        resource_id=str(rec.id),
        user=current_user,
        details={"period": period.period_code, "employee_code": emp.employee_code},
        ip_address=get_client_ip(request),
    )
    return {
        "id": rec.id,
        "period_code": period.period_code,
        "employee_code": emp.employee_code,
        "gross_salary": float(rec.gross_salary),
        "net_salary": float(rec.net_salary),
        "statutory_deductions": float(rec.statutory_deductions),
    }


@router.get("/periods/{period_id}/records")
def list_period_records(
    period_id: int,
    search: Optional[str] = Query(None),
    department_id: Optional[int] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=5, le=100),
    current_user: User = Depends(require_roles("admin", "payroll_officer", "data_analyst")),
    db: Session = Depends(get_db),
):
    q = (
        db.query(PayrollRecord)
        .options(joinedload(PayrollRecord.employee).joinedload(Employee.department))
        .join(Employee, Employee.id == PayrollRecord.employee_id)
        .filter(PayrollRecord.payroll_period_id == period_id)
    )
    if search:
        term = f"%{search.strip()}%"
        q = q.filter((Employee.employee_code.ilike(term)) | (Employee.full_name.ilike(term)))
    if department_id:
        q = q.filter(Employee.department_id == department_id)

    total = q.count()
    records = q.order_by(Employee.employee_code.asc()).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
        "items": [
            {
                "id": r.id,
                "employee_id": r.employee_id,
                "employee_code": r.employee.employee_code if r.employee else "",
                "full_name": r.employee.full_name if r.employee else "",
                "department_name": r.employee.department.name if (r.employee and r.employee.department) else "",
                "basic_salary": float(r.basic_salary),
                "overtime_hours": float(r.overtime_hours),
                "overtime_pay": float(r.overtime_pay),
                "allowances": float(r.allowances),
                "bonuses": float(r.bonuses),
                "unpaid_leave_days": float(r.unpaid_leave_days),
                "unpaid_leave_deduction": float(r.unpaid_leave_deduction),
                "other_deductions": float(r.other_deductions),
                "statutory_deductions": float(r.statutory_deductions),
                "gross_salary": float(r.gross_salary),
                "net_salary": float(r.net_salary),
                "status": r.status,
                "payment_sequence": r.payment_sequence,
            }
            for r in records
        ],
    }


@router.put("/records/{record_id}")
def update_payroll_record(
    record_id: int,
    payload: PayrollRecordUpdateRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin", "payroll_officer")),
    db: Session = Depends(get_db),
):
    rec = (
        db.query(PayrollRecord)
        .options(joinedload(PayrollRecord.period))
        .filter(PayrollRecord.id == record_id)
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Payroll record not found.")
    if rec.period.status in ("Approved", "Paid"):
        raise HTTPException(status_code=400, detail="Cannot edit records in an Approved or Paid period.")

    rules = _get_statutory_rules(db)
    ot_hrs = payload.overtime_hours if payload.overtime_hours is not None else rec.overtime_hours
    bonuses = payload.bonuses if payload.bonuses is not None else rec.bonuses
    ul_days = payload.unpaid_leave_days if payload.unpaid_leave_days is not None else rec.unpaid_leave_days
    other_ded = payload.other_deductions if payload.other_deductions is not None else rec.other_deductions
    allowances = payload.allowances if payload.allowances is not None else rec.allowances

    totals, ded_items = compute_payroll_components(
        basic_salary=rec.basic_salary,
        allowances=allowances,
        overtime_hours=ot_hrs,
        bonuses=bonuses,
        unpaid_leave_days=ul_days,
        other_deductions=other_ded,
        rules=rules,
    )
    for k, v in totals.items():
        setattr(rec, k, v)

    db.query(PayrollDeduction).filter(PayrollDeduction.payroll_record_id == rec.id).delete()
    for item in ded_items:
        db.add(PayrollDeduction(payroll_record_id=rec.id, **item))

    _refresh_period_totals(db, rec.period)
    db.commit()

    log_audit(
        db,
        action="PAYROLL_RECORD_UPDATED",
        resource_type="payroll_record",
        resource_id=str(rec.id),
        user=current_user,
        details={"period": rec.period.period_code},
        ip_address=get_client_ip(request),
    )
    return {
        "id": rec.id,
        "gross_salary": float(rec.gross_salary),
        "net_salary": float(rec.net_salary),
        "statutory_deductions": float(rec.statutory_deductions),
    }


@router.post("/periods/{period_id}/validate")
def validate_period(
    period_id: int,
    current_user: User = Depends(require_roles("admin", "payroll_officer")),
    db: Session = Depends(get_db),
):
    """Step 4: Deterministic payroll data validation before anomaly scan & approval."""
    period = db.query(PayrollPeriod).filter(PayrollPeriod.id == period_id).first()
    if not period:
        raise HTTPException(status_code=404, detail="Payroll period not found.")

    records = db.query(PayrollRecord).filter(PayrollRecord.payroll_period_id == period_id).all()
    if not records:
        return {"valid": False, "issues": ["No payroll records found. Run Calculate Payroll first."], "checked_records": 0}

    neg_net = sum(1 for r in records if r.net_salary < Decimal("0"))
    missing_stat = sum(1 for r in records if r.gross_salary >= Decimal("1500") and r.statutory_deductions == Decimal("0"))
    dup_pairs = (
        db.query(PayrollRecord.employee_id)
        .filter(PayrollRecord.payroll_period_id == period_id)
        .group_by(PayrollRecord.employee_id)
        .having(func.count(PayrollRecord.id) > 1)
        .count()
    )

    issues = []
    if neg_net:
        issues.append(f"{neg_net} record(s) have negative net salary.")
    if missing_stat:
        issues.append(f"{missing_stat} record(s) are missing statutory deductions.")
    if dup_pairs:
        issues.append(f"{dup_pairs} employee(s) have duplicate payroll entries in this period.")

    return {
        "period_code": period.period_code,
        "valid": len(issues) == 0,
        "checked_records": len(records),
        "issues": issues,
    }


@router.post("/periods/{period_id}/scan-anomalies")
def scan_period_anomalies(
    period_id: int,
    request: Request,
    current_user: User = Depends(require_roles("admin", "payroll_officer", "data_analyst")),
    db: Session = Depends(get_db),
):
    """Step 5: Run Isolation Forest + deterministic rules on a payroll period."""
    period = db.query(PayrollPeriod).filter(PayrollPeriod.id == period_id).first()
    if not period:
        raise HTTPException(status_code=404, detail="Payroll period not found.")

    result = run_anomaly_detection(db, period_id=period_id, triggered_by=current_user.id, persist=True)
    log_audit(
        db,
        action="ANOMALY_SCAN_EXECUTED",
        resource_type="payroll_period",
        resource_id=period.period_code,
        user=current_user,
        details={"flagged_count": result["flagged_count"], "model_version": result.get("model_version")},
        ip_address=get_client_ip(request),
    )
    return result


@router.post("/periods/{period_id}/workflow/{action}")
def transition_payroll_workflow(
    period_id: int,
    action: str,
    payload: ApprovalActionRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin", "payroll_officer")),
    db: Session = Depends(get_db),
):
    """
    Steps 7, 8, 9: submit -> Under Review, approve -> Approved, reject -> Rejected, pay -> Paid.
    """
    period = db.query(PayrollPeriod).filter(PayrollPeriod.id == period_id).first()
    if not period:
        raise HTTPException(status_code=404, detail="Payroll period not found.")

    transitions = {
        "submit": ("Under Review", "Submitted", ["Draft", "Processing", "Rejected"]),
        "approve": ("Approved", "Approved", ["Under Review", "Processing"]),
        "reject": ("Rejected", "Rejected", ["Under Review", "Processing"]),
        "pay": ("Paid", "Paid", ["Approved"]),
    }
    if action not in transitions:
        raise HTTPException(status_code=400, detail="Invalid workflow action. Use submit, approve, reject, or pay.")

    new_status, approval_label, allowed_from = transitions[action]
    if period.status not in allowed_from:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot perform '{action}' when period status is '{period.status}'.",
        )

    period.status = new_status
    db.query(PayrollRecord).filter(PayrollRecord.payroll_period_id == period.id).update({"status": new_status})
    db.add(
        PayrollApproval(
            payroll_period_id=period.id,
            action=approval_label,
            actor_id=current_user.id,
            comment=payload.comment or f"Status transitioned to {new_status}",
        )
    )
    db.add(
        Notification(
            role_target="admin" if action == "submit" else "payroll_officer",
            title=f"Payroll {period.period_code}: {new_status}",
            message=f"{current_user.full_name} updated period {period.period_code} to {new_status}.",
            severity="success" if new_status in ("Approved", "Paid") else ("critical" if new_status == "Rejected" else "info"),
            link="/payroll",
        )
    )
    db.commit()

    log_audit(
        db,
        action=f"PAYROLL_{approval_label.upper()}",
        resource_type="payroll_period",
        resource_id=period.period_code,
        user=current_user,
        details={"new_status": new_status, "comment": payload.comment},
        ip_address=get_client_ip(request),
    )
    return {"period_code": period.period_code, "status": period.status}


@router.get("/my-payslips")
def get_my_payslips(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Employee self-service endpoint: returns ONLY the logged-in employee's payroll records."""
    if not current_user.employee_id:
        return {"employee": None, "payslips": []}

    emp = db.query(Employee).options(joinedload(Employee.department)).filter(Employee.id == current_user.employee_id).first()
    records = (
        db.query(PayrollRecord)
        .options(joinedload(PayrollRecord.period))
        .join(PayrollPeriod, PayrollPeriod.id == PayrollRecord.payroll_period_id)
        .filter(PayrollRecord.employee_id == current_user.employee_id)
        .order_by(PayrollPeriod.year.desc(), PayrollPeriod.month.desc())
        .all()
    )
    return {
        "employee": {
            "employee_code": emp.employee_code,
            "full_name": emp.full_name,
            "department": emp.department.name if emp.department else "",
            "job_title": emp.job_title,
            "employment_type": emp.employment_type,
            "bank_account_masked": emp.bank_account_masked,
            "tax_ref_masked": emp.tax_ref_masked,
        } if emp else None,
        "payslips": [
            {
                "id": r.id,
                "period_code": r.period.period_code,
                "pay_date": r.period.pay_date.isoformat(),
                "basic_salary": float(r.basic_salary),
                "allowances": float(r.allowances),
                "overtime_pay": float(r.overtime_pay),
                "bonuses": float(r.bonuses),
                "statutory_deductions": float(r.statutory_deductions),
                "gross_salary": float(r.gross_salary),
                "net_salary": float(r.net_salary),
                "status": r.status,
            }
            for r in records
        ],
    }


@router.get("/records/{record_id}/payslip")
def get_payslip_detail(
    record_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = (
        db.query(PayrollRecord)
        .options(
            joinedload(PayrollRecord.period),
            joinedload(PayrollRecord.employee).joinedload(Employee.department),
            joinedload(PayrollRecord.deductions),
        )
        .filter(PayrollRecord.id == record_id)
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Payslip record not found.")

    role = current_user.role.name if current_user.role else "employee"
    if role == "employee" and rec.employee_id != current_user.employee_id:
        raise HTTPException(status_code=403, detail="You are only authorised to view your own payslips.")
    if role == "data_analyst":
        raise HTTPException(status_code=403, detail="Data Analysts cannot view individual employee payslips.")

    deductions = [
        {
            "component_code": d.component_code,
            "component_name": d.component_name,
            "employee_amount": float(d.employee_amount),
            "employer_amount": float(d.employer_amount),
            "rate_applied": float(d.rate_applied),
            "effective_date": d.effective_date.isoformat(),
            "is_demo_estimate": d.is_demo_estimate,
            "notes": d.notes,
        }
        for d in rec.deductions
    ]

    # Compute on the fly for older seeded periods that didn't persist deduction line items
    if not deductions and rec.statutory_deductions > Decimal("0"):
        rules = _get_statutory_rules(db)
        _, items = compute_payroll_components(
            basic_salary=rec.basic_salary,
            allowances=rec.allowances,
            overtime_hours=rec.overtime_hours,
            bonuses=rec.bonuses,
            unpaid_leave_days=rec.unpaid_leave_days,
            other_deductions=rec.other_deductions,
            overtime_pay_override=rec.overtime_pay,
            rules=rules,
        )
        deductions = [
            {
                "component_code": d["component_code"],
                "component_name": d["component_name"],
                "employee_amount": float(d["employee_amount"]),
                "employer_amount": float(d["employer_amount"]),
                "rate_applied": float(d["rate_applied"]),
                "effective_date": d["effective_date"].isoformat(),
                "is_demo_estimate": d["is_demo_estimate"],
                "notes": d["notes"],
            }
            for d in items
        ]

    return {
        "record_id": rec.id,
        "company_name": "PayLens Demo Enterprise Sdn. Bhd.",
        "period_code": rec.period.period_code,
        "pay_date": rec.period.pay_date.isoformat(),
        "status": rec.status,
        "employee": {
            "employee_code": rec.employee.employee_code,
            "full_name": rec.employee.full_name,
            "department": rec.employee.department.name if rec.employee.department else "",
            "job_title": rec.employee.job_title,
            "employment_type": rec.employee.employment_type,
            "bank_account_masked": rec.employee.bank_account_masked,
            "tax_ref_masked": rec.employee.tax_ref_masked,
        },
        "earnings": {
            "basic_salary": float(rec.basic_salary),
            "allowances": float(rec.allowances),
            "overtime_hours": float(rec.overtime_hours),
            "overtime_pay": float(rec.overtime_pay),
            "bonuses": float(rec.bonuses),
            "gross_salary": float(rec.gross_salary),
        },
        "deductions": deductions,
        "summary": {
            "total_deductions": float(rec.statutory_deductions + rec.unpaid_leave_deduction + rec.other_deductions),
            "net_salary": float(rec.net_salary),
        },
        "disclaimer": "Statutory deductions shown are configurable demonstration estimates. Verify against official Malaysian statutory tables.",
    }
