"""
Database seeder for PayLens AI.
Creates roles, demo users, statutory deduction configuration, departments,
500 synthetic employees, 24 historical payroll periods, and payroll records.
"""

from __future__ import annotations

import calendar
import csv
import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Dict

from sqlalchemy.orm import Session

from backend.app.core.security import hash_password
from backend.app.db.session import Base, SessionLocal, engine
from backend.app.models.models import (
    AuditLog,
    Department,
    Employee,
    Notification,
    PayrollApproval,
    PayrollDeduction,
    PayrollPeriod,
    PayrollRecord,
    Role,
    SystemSetting,
    User,
)
from backend.app.services.payroll_calc import DEFAULT_STATUTORY_RULES, compute_payroll_components, money
from datasets.generate_dataset import DATASETS_DIR, generate_synthetic_dataset


ROLES_SEED = [
    {
        "name": "admin",
        "description": "Full system access, user & role management, audit logs, and system settings.",
        "permissions": ["*"],
    },
    {
        "name": "payroll_officer",
        "description": "Manage employees, process payroll, review anomalies, and generate payroll reports.",
        "permissions": [
            "dashboard:read",
            "employees:read",
            "employees:write",
            "payroll:read",
            "payroll:write",
            "payroll:approve",
            "anomalies:read",
            "anomalies:review",
            "analytics:read",
            "forecasts:read",
            "assistant:use",
            "reports:export",
        ],
    },
    {
        "name": "data_analyst",
        "description": "View authorised payroll analytics, run ML models, generate forecasts, and export analytical reports.",
        "permissions": [
            "dashboard:read",
            "employees:read",
            "anomalies:read",
            "anomalies:run",
            "forecasts:read",
            "forecasts:run",
            "analytics:read",
            "assistant:use",
            "reports:export_analytics",
        ],
    },
    {
        "name": "employee",
        "description": "Self-service access to view own payroll history and download own payslips.",
        "permissions": ["self:read", "self:payslip"],
    },
]


def seed_database(db: Session, force_regenerate_csv: bool = False) -> Dict[str, int]:
    Base.metadata.create_all(bind=engine)

    # Generate synthetic CSVs if missing
    if force_regenerate_csv or not (DATASETS_DIR / "payroll_records.csv").exists():
        generate_synthetic_dataset()

    # 1. Roles
    role_map: Dict[str, Role] = {}
    for r in ROLES_SEED:
        role = db.query(Role).filter(Role.name == r["name"]).first()
        if not role:
            role = Role(
                name=r["name"],
                description=r["description"],
                permissions_json=json.dumps(r["permissions"]),
            )
            db.add(role)
            db.flush()
        role_map[r["name"]] = role

    # 2. System settings (configurable statutory deduction rules)
    if not db.query(SystemSetting).filter(SystemSetting.key == "malaysia_statutory_rules").first():
        db.add(SystemSetting(
            key="malaysia_statutory_rules",
            category="payroll_statutory",
            value_json=json.dumps(DEFAULT_STATUTORY_RULES),
            effective_date=date(2025, 1, 1),
            description="Configurable effective-dated Malaysian statutory deduction estimates (EPF, SOCSO, EIS, PCB).",
        ))
    if not db.query(SystemSetting).filter(SystemSetting.key == "payroll_schedule").first():
        db.add(SystemSetting(
            key="payroll_schedule",
            category="payroll_operations",
            value_json=json.dumps({
                "cutoff_day": 20,
                "approval_deadline_day": 24,
                "pay_day": 28,
                "currency": "MYR",
                "currency_symbol": "RM",
                "company_name": "PayLens Demo Enterprise Sdn. Bhd.",
            }),
            effective_date=date(2025, 1, 1),
            description="Monthly payroll cutoff, approval, and disbursement schedule.",
        ))
    db.flush()

    # 3. Departments
    dept_map: Dict[str, Department] = {}
    if db.query(Department).count() == 0:
        with (DATASETS_DIR / "departments.csv").open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                dept = Department(
                    code=row["code"],
                    name=row["name"],
                    cost_center=row["cost_center"],
                    monthly_budget=money(row["monthly_budget"]),
                )
                db.add(dept)
                db.flush()
                dept_map[dept.code] = dept
    else:
        for d in db.query(Department).all():
            dept_map[d.code] = d

    # 4. Employees
    emp_map: Dict[str, Employee] = {}
    if db.query(Employee).count() == 0:
        with (DATASETS_DIR / "employees.csv").open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                emp = Employee(
                    employee_code=row["employee_code"],
                    full_name=row["full_name"],
                    email=row["email"],
                    department_id=dept_map[row["department_code"]].id,
                    job_title=row["job_title"],
                    employment_type=row["employment_type"],
                    joining_date=date.fromisoformat(row["joining_date"]),
                    basic_salary=money(row["basic_salary"]),
                    allowances=money(row["allowances"]),
                    status=row["status"],
                    bank_account_masked=row["bank_account_masked"],
                    tax_ref_masked=row["tax_ref_masked"],
                )
                db.add(emp)
        db.flush()
    for e in db.query(Employee).all():
        emp_map[e.employee_code] = e

    # 5. Demo Users (4 roles)
    sample_employee = db.query(Employee).filter(Employee.employee_code == "EMP-1001").first()
    demo_users = [
        ("admin@paylens.ai", "Aina Sofea (Admin)", "Admin@123", "admin", None),
        ("payroll@paylens.ai", "Hakim Roslan (Payroll Officer)", "Payroll@123", "payroll_officer", None),
        ("analyst@paylens.ai", "Wei Lin Tan (Data Analyst)", "Analyst@123", "data_analyst", None),
        (
            "employee@paylens.ai",
            sample_employee.full_name if sample_employee else "Employee Demo",
            "Employee@123",
            "employee",
            sample_employee.id if sample_employee else None,
        ),
    ]
    admin_user = None
    payroll_user = None
    for email, name, pwd, rname, emp_id in demo_users:
        u = db.query(User).filter(User.email == email).first()
        if not u:
            u = User(
                email=email,
                full_name=name,
                password_hash=hash_password(pwd),
                role_id=role_map[rname].id,
                employee_id=emp_id,
                is_active=True,
            )
            db.add(u)
            db.flush()
        if rname == "admin":
            admin_user = u
        if rname == "payroll_officer":
            payroll_user = u

    # 6. Payroll Periods & Records (bulk-optimized)
    if db.query(PayrollRecord).count() == 0:
        period_map: Dict[str, PayrollPeriod] = {}
        period_totals: Dict[str, Dict[str, Decimal | int]] = {}
        records_to_add = []
        deductions_for_latest = []

        with (DATASETS_DIR / "payroll_records.csv").open("r", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))

        # Create periods first
        seen_periods = sorted({(int(r["year"]), int(r["month"]), r["period_code"], r["status"]) for r in rows})
        for yr, mo, pcode, pstatus in seen_periods:
            last_day = calendar.monthrange(yr, mo)[1]
            period = PayrollPeriod(
                period_code=pcode,
                year=yr,
                month=mo,
                start_date=date(yr, mo, 1),
                end_date=date(yr, mo, last_day),
                pay_date=date(yr, mo, min(28, last_day)),
                status=pstatus,
                created_by=payroll_user.id if payroll_user else None,
            )
            db.add(period)
            db.flush()
            period_map[pcode] = period
            period_totals[pcode] = {
                "gross": Decimal("0.00"),
                "deductions": Decimal("0.00"),
                "net": Decimal("0.00"),
                "count": 0,
            }

        latest_period_codes = {seen_periods[-1][2], seen_periods[-2][2]} if len(seen_periods) >= 2 else set()

        for r in rows:
            pcode = r["period_code"]
            period = period_map[pcode]
            emp = emp_map[r["employee_code"]]
            gross = money(r["gross_salary"])
            stat_ded = money(r["statutory_deductions"])
            ul_ded = money(r["unpaid_leave_deduction"])
            other_ded = money(r["other_deductions"])
            net = money(r["net_salary"])

            rec = PayrollRecord(
                payroll_period_id=period.id,
                employee_id=emp.id,
                payment_sequence=int(r["payment_sequence"]),
                basic_salary=money(r["basic_salary"]),
                overtime_hours=money(r["overtime_hours"]),
                overtime_pay=money(r["overtime_pay"]),
                allowances=money(r["allowances"]),
                bonuses=money(r["bonuses"]),
                unpaid_leave_days=money(r["unpaid_leave_days"]),
                unpaid_leave_deduction=ul_ded,
                other_deductions=other_ded,
                statutory_deductions=stat_ded,
                gross_salary=gross,
                net_salary=net,
                status=r["status"],
            )
            records_to_add.append(rec)

            pt = period_totals[pcode]
            pt["gross"] = Decimal(pt["gross"]) + gross
            pt["deductions"] = Decimal(pt["deductions"]) + stat_ded + ul_ded + other_ded
            pt["net"] = Decimal(pt["net"]) + net
            pt["count"] = int(pt["count"]) + 1

        db.bulk_save_objects(records_to_add)
        db.flush()

        # Update period aggregates & add approval records
        for pcode, period in period_map.items():
            pt = period_totals[pcode]
            period.total_gross = money(pt["gross"])
            period.total_deductions = money(pt["deductions"])
            period.total_net = money(pt["net"])
            period.employee_count = int(pt["count"])
            if period.status == "Paid" and admin_user and payroll_user:
                db.add(PayrollApproval(
                    payroll_period_id=period.id,
                    action="Approved",
                    actor_id=admin_user.id,
                    comment="Verified and approved for disbursement.",
                ))
            elif period.status == "Under Review" and payroll_user:
                db.add(PayrollApproval(
                    payroll_period_id=period.id,
                    action="Submitted",
                    actor_id=payroll_user.id,
                    comment="Submitted for anomaly review and executive approval.",
                ))

        # Populate itemized PayrollDeduction rows for the most recent 2 periods + EMP-1001 full history
        recent_period_ids = [period_map[pc].id for pc in latest_period_codes]
        emp1001_id = sample_employee.id if sample_employee else -1
        target_records = (
            db.query(PayrollRecord)
            .filter(
                (PayrollRecord.payroll_period_id.in_(recent_period_ids))
                | (PayrollRecord.employee_id == emp1001_id)
            )
            .all()
        )
        for rec in target_records:
            skip_stat = rec.statutory_deductions == Decimal("0.00")
            _, items = compute_payroll_components(
                basic_salary=rec.basic_salary,
                allowances=rec.allowances,
                overtime_hours=rec.overtime_hours,
                bonuses=rec.bonuses,
                unpaid_leave_days=rec.unpaid_leave_days,
                other_deductions=rec.other_deductions,
                overtime_pay_override=rec.overtime_pay,
                skip_statutory=skip_stat,
            )
            for item in items:
                deductions_for_latest.append(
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
        db.bulk_save_objects(deductions_for_latest)

        # Initial notifications & audit log
        db.add(Notification(
            role_target="payroll_officer",
            title="November 2026 Payroll Under Review",
            message="Period 2026-11 has been calculated and awaits anomaly review before approval.",
            severity="warning",
            link="/payroll",
        ))
        db.add(Notification(
            role_target="admin",
            title="PayLens AI Platform Initialised",
            message="500 fictional employees and 24 months of historical Malaysian payroll data loaded.",
            severity="info",
            link="/",
        ))
        db.add(AuditLog(
            user_id=admin_user.id if admin_user else None,
            user_email="system@paylens.ai",
            user_role="system",
            action="DATABASE_SEEDED",
            resource_type="system",
            resource_id="init",
            status="success",
            details_json=json.dumps({"employees": len(emp_map), "periods": len(period_map)}),
        ))

    db.commit()
    return {
        "roles": db.query(Role).count(),
        "users": db.query(User).count(),
        "departments": db.query(Department).count(),
        "employees": db.query(Employee).count(),
        "payroll_periods": db.query(PayrollPeriod).count(),
        "payroll_records": db.query(PayrollRecord).count(),
    }


if __name__ == "__main__":
    db = SessionLocal()
    try:
        counts = seed_database(db)
        print("PayLens AI database seeded successfully:")
        for k, v in counts.items():
            print(f"  {k}: {v}")
    finally:
        db.close()
