import csv
import io
from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import asc, desc, func, or_
from sqlalchemy.orm import Session, joinedload

from backend.app.core.deps import get_client_ip, get_current_user, log_audit, require_roles
from backend.app.db.session import get_db
from backend.app.models.models import AnomalyRecord, Department, Employee, PayrollPeriod, PayrollRecord, User
from backend.app.services.payroll_calc import money

router = APIRouter(prefix="/api/employees", tags=["Employees"])


class EmployeeCreate(BaseModel):
    employee_code: str = Field(..., min_length=3, max_length=30)
    full_name: str = Field(..., min_length=2, max_length=150)
    email: EmailStr
    department_id: int
    job_title: str = Field(..., min_length=2, max_length=120)
    employment_type: str = Field(..., pattern="^(Full-Time|Contract|Part-Time|Executive)$")
    joining_date: date
    basic_salary: Decimal = Field(..., gt=0, le=500000)
    allowances: Decimal = Field(default=Decimal("0.00"), ge=0, le=100000)
    status: str = Field(default="Active", pattern="^(Active|On Leave|Archived)$")


class EmployeeUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=150)
    email: Optional[EmailStr] = None
    department_id: Optional[int] = None
    job_title: Optional[str] = Field(None, min_length=2, max_length=120)
    employment_type: Optional[str] = Field(None, pattern="^(Full-Time|Contract|Part-Time|Executive)$")
    joining_date: Optional[date] = None
    basic_salary: Optional[Decimal] = Field(None, gt=0, le=500000)
    allowances: Optional[Decimal] = Field(None, ge=0, le=100000)
    status: Optional[str] = Field(None, pattern="^(Active|On Leave|Archived)$")


def _serialize_employee(emp: Employee) -> dict:
    return {
        "id": emp.id,
        "employee_code": emp.employee_code,
        "full_name": emp.full_name,
        "email": emp.email,
        "department_id": emp.department_id,
        "department_code": emp.department.code if emp.department else "",
        "department_name": emp.department.name if emp.department else "",
        "job_title": emp.job_title,
        "employment_type": emp.employment_type,
        "joining_date": emp.joining_date.isoformat(),
        "basic_salary": float(emp.basic_salary),
        "allowances": float(emp.allowances),
        "status": emp.status,
        "bank_account_masked": emp.bank_account_masked,
        "tax_ref_masked": emp.tax_ref_masked,
    }


@router.get("/departments")
def list_departments(
    current_user: User = Depends(require_roles("admin", "payroll_officer", "data_analyst")),
    db: Session = Depends(get_db),
):
    depts = db.query(Department).order_by(Department.name.asc()).all()
    counts = dict(
        db.query(Employee.department_id, func.count(Employee.id))
        .filter(Employee.status != "Archived")
        .group_by(Employee.department_id)
        .all()
    )
    return [
        {
            "id": d.id,
            "code": d.code,
            "name": d.name,
            "cost_center": d.cost_center,
            "monthly_budget": float(d.monthly_budget),
            "active_employees": int(counts.get(d.id, 0)),
        }
        for d in depts
    ]


@router.get("")
def list_employees(
    search: Optional[str] = Query(None, max_length=100),
    department_id: Optional[int] = Query(None),
    employment_type: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    sort_by: str = Query("employee_code"),
    sort_dir: str = Query("asc", pattern="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=5, le=100),
    current_user: User = Depends(require_roles("admin", "payroll_officer", "data_analyst")),
    db: Session = Depends(get_db),
):
    q = db.query(Employee).options(joinedload(Employee.department))
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(
            or_(
                Employee.employee_code.ilike(term),
                Employee.full_name.ilike(term),
                Employee.email.ilike(term),
                Employee.job_title.ilike(term),
            )
        )
    if department_id:
        q = q.filter(Employee.department_id == department_id)
    if employment_type:
        q = q.filter(Employee.employment_type == employment_type)
    if status_filter:
        q = q.filter(Employee.status == status_filter)

    total = q.count()
    sort_map = {
        "employee_code": Employee.employee_code,
        "full_name": Employee.full_name,
        "basic_salary": Employee.basic_salary,
        "joining_date": Employee.joining_date,
        "status": Employee.status,
    }
    col = sort_map.get(sort_by, Employee.employee_code)
    q = q.order_by(asc(col) if sort_dir == "asc" else desc(col))

    items = q.offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
        "items": [_serialize_employee(e) for e in items],
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_employee(
    payload: EmployeeCreate,
    request: Request,
    current_user: User = Depends(require_roles("admin", "payroll_officer")),
    db: Session = Depends(get_db),
):
    if db.query(Employee).filter(
        or_(Employee.employee_code == payload.employee_code, Employee.email == payload.email.lower())
    ).first():
        raise HTTPException(status_code=409, detail="Employee code or email already exists.")

    dept = db.query(Department).filter(Department.id == payload.department_id).first()
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found.")

    emp = Employee(
        employee_code=payload.employee_code.strip().upper(),
        full_name=payload.full_name.strip(),
        email=payload.email.lower().strip(),
        department_id=payload.department_id,
        job_title=payload.job_title.strip(),
        employment_type=payload.employment_type,
        joining_date=payload.joining_date,
        basic_salary=money(payload.basic_salary),
        allowances=money(payload.allowances),
        status=payload.status,
    )
    db.add(emp)
    db.commit()
    db.refresh(emp)
    emp.department = dept

    log_audit(
        db,
        action="EMPLOYEE_CREATED",
        resource_type="employee",
        resource_id=emp.employee_code,
        user=current_user,
        details={"department": dept.code, "employment_type": emp.employment_type},
        ip_address=get_client_ip(request),
    )
    return _serialize_employee(emp)


@router.get("/export-csv")
def export_employees_csv(
    request: Request,
    department_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    current_user: User = Depends(require_roles("admin", "payroll_officer", "data_analyst")),
    db: Session = Depends(get_db),
):
    q = db.query(Employee).options(joinedload(Employee.department))
    if department_id:
        q = q.filter(Employee.department_id == department_id)
    if status_filter:
        q = q.filter(Employee.status == status_filter)
    employees = q.order_by(Employee.employee_code.asc()).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Employee ID", "Full Name", "Email", "Department", "Job Title",
        "Employment Type", "Joining Date", "Basic Salary (MYR)", "Allowances (MYR)", "Status",
    ])
    for e in employees:
        writer.writerow([
            e.employee_code, e.full_name, e.email,
            e.department.name if e.department else "",
            e.job_title, e.employment_type, e.joining_date.isoformat(),
            f"{e.basic_salary:.2f}", f"{e.allowances:.2f}", e.status,
        ])
    buf.seek(0)

    log_audit(
        db,
        action="EMPLOYEES_EXPORTED",
        resource_type="employee",
        resource_id="bulk_csv",
        user=current_user,
        details={"count": len(employees)},
        ip_address=get_client_ip(request),
    )

    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=paylens_employees.csv"},
    )


@router.post("/import-csv")
async def import_employees_csv(
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles("admin", "payroll_officer")),
    db: Session = Depends(get_db),
):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Please upload a valid .csv file.")

    content = (await file.read()).decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(content))
    dept_by_code = {d.code.upper(): d for d in db.query(Department).all()}
    dept_by_name = {d.name.lower(): d for d in db.query(Department).all()}

    created, skipped, errors = 0, 0, []
    for idx, row in enumerate(reader, start=2):
        code = (row.get("employee_code") or row.get("Employee ID") or "").strip().upper()
        name = (row.get("full_name") or row.get("Full Name") or "").strip()
        email = (row.get("email") or row.get("Email") or "").strip().lower()
        dept_raw = (row.get("department_code") or row.get("Department") or "").strip()
        job = (row.get("job_title") or row.get("Job Title") or "Executive").strip()
        emp_type = (row.get("employment_type") or row.get("Employment Type") or "Full-Time").strip()
        join_raw = (row.get("joining_date") or row.get("Joining Date") or date.today().isoformat()).strip()
        salary_raw = (row.get("basic_salary") or row.get("Basic Salary (MYR)") or "0").strip()
        allow_raw = (row.get("allowances") or row.get("Allowances (MYR)") or "0").strip()

        if not code or not name or not email:
            errors.append(f"Row {idx}: missing required fields (employee_code, full_name, email).")
            skipped += 1
            continue

        dept = dept_by_code.get(dept_raw.upper()) or dept_by_name.get(dept_raw.lower())
        if not dept:
            errors.append(f"Row {idx}: unknown department '{dept_raw}'.")
            skipped += 1
            continue

        if db.query(Employee).filter(or_(Employee.employee_code == code, Employee.email == email)).first():
            skipped += 1
            continue

        try:
            emp = Employee(
                employee_code=code,
                full_name=name,
                email=email,
                department_id=dept.id,
                job_title=job,
                employment_type=emp_type if emp_type in ("Full-Time", "Contract", "Part-Time", "Executive") else "Full-Time",
                joining_date=date.fromisoformat(join_raw),
                basic_salary=money(salary_raw),
                allowances=money(allow_raw),
                status="Active",
            )
            db.add(emp)
            created += 1
        except Exception as exc:
            errors.append(f"Row {idx}: {exc}")
            skipped += 1

    db.commit()
    log_audit(
        db,
        action="EMPLOYEES_IMPORTED",
        resource_type="employee",
        resource_id="bulk_csv",
        user=current_user,
        details={"created": created, "skipped": skipped},
        ip_address=get_client_ip(request),
    )
    return {"created": created, "skipped": skipped, "errors": errors[:15]}


@router.get("/{employee_id}")
def get_employee_profile(
    employee_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role = current_user.role.name if current_user.role else "employee"
    if role == "employee" and current_user.employee_id != employee_id:
        raise HTTPException(status_code=403, detail="Employees can only view their own profile.")

    emp = (
        db.query(Employee)
        .options(joinedload(Employee.department))
        .filter(Employee.id == employee_id)
        .first()
    )
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")

    records = (
        db.query(PayrollRecord)
        .options(joinedload(PayrollRecord.period))
        .filter(PayrollRecord.employee_id == emp.id)
        .join(PayrollPeriod, PayrollPeriod.id == PayrollRecord.payroll_period_id)
        .order_by(PayrollPeriod.year.desc(), PayrollPeriod.month.desc())
        .limit(24)
        .all()
    )

    alerts = (
        db.query(AnomalyRecord)
        .options(joinedload(AnomalyRecord.period))
        .filter(AnomalyRecord.employee_id == emp.id)
        .order_by(AnomalyRecord.detected_at.desc())
        .limit(10)
        .all()
    )

    history = [
        {
            "id": r.id,
            "period_code": r.period.period_code if r.period else "",
            "basic_salary": float(r.basic_salary),
            "overtime_pay": float(r.overtime_pay),
            "allowances": float(r.allowances),
            "bonuses": float(r.bonuses),
            "statutory_deductions": float(r.statutory_deductions),
            "gross_salary": float(r.gross_salary),
            "net_salary": float(r.net_salary),
            "status": r.status,
        }
        for r in records
    ]

    return {
        "employee": _serialize_employee(emp),
        "payroll_history": history,
        "salary_trend": list(reversed(history)),
        "alerts": [
            {
                "id": a.id,
                "period_code": a.period.period_code if a.period else "",
                "anomaly_type": a.anomaly_type,
                "risk_level": a.risk_level,
                "anomaly_score": a.anomaly_score,
                "review_status": a.review_status,
                "explanation": a.explanation,
            }
            for a in alerts
        ],
    }


@router.put("/{employee_id}")
def update_employee(
    employee_id: int,
    payload: EmployeeUpdate,
    request: Request,
    current_user: User = Depends(require_roles("admin", "payroll_officer")),
    db: Session = Depends(get_db),
):
    emp = db.query(Employee).options(joinedload(Employee.department)).filter(Employee.id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")

    changed_fields = []
    update_data = payload.model_dump(exclude_unset=True)
    for field, val in update_data.items():
        if field in ("basic_salary", "allowances") and val is not None:
            val = money(val)
        setattr(emp, field, val)
        changed_fields.append(field)

    db.commit()
    db.refresh(emp)

    log_audit(
        db,
        action="EMPLOYEE_UPDATED",
        resource_type="employee",
        resource_id=emp.employee_code,
        user=current_user,
        details={"changed_fields": changed_fields},
        ip_address=get_client_ip(request),
    )
    return _serialize_employee(emp)


@router.delete("/{employee_id}")
def archive_employee(
    employee_id: int,
    request: Request,
    current_user: User = Depends(require_roles("admin", "payroll_officer")),
    db: Session = Depends(get_db),
):
    emp = db.query(Employee).filter(Employee.id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")

    emp.status = "Archived"
    db.commit()

    log_audit(
        db,
        action="EMPLOYEE_ARCHIVED",
        resource_type="employee",
        resource_id=emp.employee_code,
        user=current_user,
        ip_address=get_client_ip(request),
    )
    return {"message": f"Employee {emp.employee_code} archived successfully."}
