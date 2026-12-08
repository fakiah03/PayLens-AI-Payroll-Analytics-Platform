"""
PayLens AI — Reproducible Synthetic Malaysian Payroll Dataset Generator
Fixed seed = 42. All employee names, IDs, and payroll figures are 100% fictional.
Injected anomaly ground-truth labels are stored strictly in a separate file
(datasets/anomaly_ground_truth.csv) and never included in model input features.
"""

from __future__ import annotations

import calendar
import csv
import random
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Tuple

from backend.app.services.payroll_calc import compute_payroll_components, money

RANDOM_SEED = 42
DATASETS_DIR = Path(__file__).resolve().parent

DEPARTMENTS = [
    {"code": "ENG", "name": "Engineering", "cost_center": "CC-100", "base_min": 5200, "base_max": 14500, "headcount": 95, "budget_mult": 1.12},
    {"code": "OPS", "name": "Operations", "cost_center": "CC-200", "base_min": 2800, "base_max": 7800, "headcount": 75, "budget_mult": 1.10},
    {"code": "SLS", "name": "Sales & Business Dev", "cost_center": "CC-300", "base_min": 3600, "base_max": 11500, "headcount": 65, "budget_mult": 1.15},
    {"code": "CS", "name": "Customer Success", "cost_center": "CC-400", "base_min": 2600, "base_max": 6800, "headcount": 55, "budget_mult": 1.08},
    {"code": "FIN", "name": "Finance & Accounting", "cost_center": "CC-500", "base_min": 4200, "base_max": 12800, "headcount": 45, "budget_mult": 1.10},
    {"code": "MKT", "name": "Marketing", "cost_center": "CC-600", "base_min": 3400, "base_max": 9800, "headcount": 42, "budget_mult": 1.12},
    {"code": "DAT", "name": "Data & Analytics", "cost_center": "CC-700", "base_min": 5500, "base_max": 15200, "headcount": 38, "budget_mult": 1.14},
    {"code": "ITI", "name": "IT Infrastructure", "cost_center": "CC-800", "base_min": 4400, "base_max": 11800, "headcount": 35, "budget_mult": 1.10},
    {"code": "HR", "name": "Human Resources", "cost_center": "CC-900", "base_min": 3500, "base_max": 9500, "headcount": 28, "budget_mult": 1.09},
    {"code": "LGL", "name": "Legal & Compliance", "cost_center": "CC-950", "base_min": 5800, "base_max": 16500, "headcount": 22, "budget_mult": 1.10},
]

JOB_TITLES: Dict[str, List[str]] = {
    "ENG": ["Software Engineer", "Senior Software Engineer", "Backend Engineer", "Frontend Engineer", "QA Engineer", "Engineering Manager", "Tech Lead"],
    "OPS": ["Operations Executive", "Logistics Coordinator", "Supply Chain Analyst", "Operations Lead", "Warehouse Supervisor", "Operations Manager"],
    "SLS": ["Account Executive", "Senior Sales Executive", "Business Development Manager", "Inside Sales Specialist", "Regional Sales Lead"],
    "CS": ["Customer Support Specialist", "Client Success Executive", "Senior Support Engineer", "Onboarding Specialist", "CS Team Lead"],
    "FIN": ["Accountant", "Senior Accountant", "Financial Analyst", "Payroll Specialist", "Treasury Executive", "Finance Manager"],
    "MKT": ["Digital Marketing Executive", "Content Strategist", "Performance Marketer", "Brand Executive", "Marketing Manager"],
    "DAT": ["Data Analyst", "Senior Data Analyst", "Data Engineer", "Machine Learning Engineer", "Analytics Lead"],
    "ITI": ["Systems Administrator", "Cloud Engineer", "Network Engineer", "DevOps Engineer", "Security Analyst"],
    "HR": ["HR Executive", "Talent Acquisition Specialist", "HR Business Partner", "Compensation & Benefits Analyst", "HR Manager"],
    "LGL": ["Legal Counsel", "Compliance Officer", "Risk & Governance Analyst", "Senior Compliance Manager"],
}

FIRST_NAMES = [
    "Ahmad", "Muhammad", "Nurul", "Siti", "Aisyah", "Farah", "Amir", "Hafiz", "Zainab", "Izzat",
    "Syafiq", "Nadia", "Khairul", "Intan", "Danish", "Wei Ming", "Jia Hui", "Mei Ling", "Kok Wai", "Xin Yi",
    "Zhi Hao", "Pei Shan", "Jun Jie", "Siew Mei", "Boon Kiat", "Priya", "Kavitha", "Arjun", "Deepak", "Shalini",
    "Vikram", "Ananya", "Suresh", "Meera", "Ramesh", "Daniel", "Michelle", "Darren", "Grace", "Kelvin",
    "Dayang", "Awang", "Firdaus", "Hidayah", "Liyana", "Hakim", "Nabila", "Rizal", "Yasmin", "Taufik",
]

LAST_NAMES = [
    "Abdullah", "Rahman", "Ismail", "Hassan", "Ibrahim", "Yusof", "Othman", "Razak", "Aziz", "Zulkifli",
    "Tan", "Lim", "Lee", "Wong", "Ng", "Chong", "Ong", "Goh", "Teoh", "Liew",
    "Subramaniam", "Krishnan", "Nair", "Pillai", "Muniandy", "Rajendran", "Selvam", "Gopal", "Maniam", "Rao",
    "Kamaruddin", "Salleh", "Mansor", "Bakar", "Hamid", "Chew", "Yap", "Koh", "Sim", "Fong",
]

EMPLOYMENT_TYPES = ["Full-Time", "Contract", "Part-Time", "Executive"]
EMPLOYMENT_WEIGHTS = [0.74, 0.14, 0.06, 0.06]


def generate_months(end_year: int = 2026, end_month: int = 11, count: int = 24) -> List[Tuple[int, int]]:
    months = []
    y, m = end_year, end_month
    for _ in range(count):
        months.append((y, m))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    months.reverse()
    return months


def generate_synthetic_dataset(output_dir: Path = DATASETS_DIR, seed: int = RANDOM_SEED) -> Dict[str, Any]:
    rng = random.Random(seed)
    output_dir.mkdir(parents=True, exist_ok=True)

    # 1. Generate 500 fictional employees across 10 departments
    employees: List[Dict[str, Any]] = []
    dept_salary_sums: Dict[str, Decimal] = {d["code"]: Decimal("0.00") for d in DEPARTMENTS}
    used_emails = set()
    emp_num = 1001

    for dept in DEPARTMENTS:
        for _ in range(dept["headcount"]):
            first = rng.choice(FIRST_NAMES)
            last = rng.choice(LAST_NAMES)
            full_name = f"{first} {last}"
            emp_code = f"EMP-{emp_num}"
            emp_num += 1

            base_email = f"{first.lower().replace(' ', '.')}.{last.lower()}.{emp_code.lower()}@paylens-demo.my"
            while base_email in used_emails:
                base_email = f"{first.lower().replace(' ', '')}{rng.randint(10, 99)}@paylens-demo.my"
            used_emails.add(base_email)

            emp_type = rng.choices(EMPLOYMENT_TYPES, weights=EMPLOYMENT_WEIGHTS, k=1)[0]
            base_low, base_high = dept["base_min"], dept["base_max"]
            if emp_type == "Executive":
                basic = money(rng.uniform(base_high * 0.92, base_high * 1.30))
            elif emp_type == "Part-Time":
                basic = money(rng.uniform(base_low * 0.55, base_low * 0.85))
            elif emp_type == "Contract":
                basic = money(rng.uniform(base_low * 0.85, base_high * 0.85))
            else:
                basic = money(rng.uniform(base_low, base_high))

            # Round basic salary to nearest RM 50 for realism
            basic = money((basic / Decimal("50")).quantize(Decimal("1")) * Decimal("50"))
            allowances = money(rng.choice([200, 300, 400, 500, 650, 800, 1000, 1200]))
            if emp_type == "Part-Time":
                allowances = money(rng.choice([100, 150, 200]))

            join_offset_days = rng.randint(180, 2400)
            joining_date = date(2026, 11, 1) - timedelta(days=join_offset_days)
            status = "Active" if rng.random() > 0.04 else rng.choice(["On Leave", "Archived"])

            job_title = rng.choice(JOB_TITLES[dept["code"]])
            if emp_type == "Executive" and "Manager" not in job_title and "Lead" not in job_title:
                job_title = f"Senior {job_title}"

            bank_last4 = f"{rng.randint(1000, 9999)}"
            tax_last4 = f"{rng.randint(1000, 9999)}"

            emp_row = {
                "employee_code": emp_code,
                "full_name": full_name,
                "email": base_email,
                "department_code": dept["code"],
                "job_title": job_title,
                "employment_type": emp_type,
                "joining_date": joining_date.isoformat(),
                "basic_salary": str(basic),
                "allowances": str(allowances),
                "status": status,
                "bank_account_masked": f"****-****-{bank_last4}",
                "tax_ref_masked": f"SG-****{tax_last4}",
            }
            employees.append(emp_row)
            if status != "Archived":
                dept_salary_sums[dept["code"]] += basic + allowances

    # Build department rows with realistic monthly budgets
    dept_rows = []
    for d in DEPARTMENTS:
        monthly_budget = money(dept_salary_sums[d["code"]] * Decimal(str(d["budget_mult"])))
        dept_rows.append({
            "code": d["code"],
            "name": d["name"],
            "cost_center": d["cost_center"],
            "monthly_budget": str(monthly_budget),
        })

    # 2. Generate 24 months of historical payroll records (2024-12 to 2026-11)
    months = generate_months(2026, 11, 24)
    payroll_rows: List[Dict[str, Any]] = []
    ground_truth_rows: List[Dict[str, Any]] = []

    # Track anomaly counts by type
    anomaly_counts: Dict[str, int] = {}

    for m_idx, (year, month) in enumerate(months):
        period_code = f"{year:04d}-{month:02d}"
        # Gradual realistic wage inflation (~3% per year across the 24-month window)
        growth_factor = Decimal("1.00") + Decimal(str(round(0.0025 * m_idx, 4)))
        # Seasonal effects: December year-end bonus, April festive bonus, Q4 higher OT
        is_dec = month == 12
        is_festive = month == 4
        q4_ot_boost = 1.35 if month in (10, 11, 12) else 1.0

        for emp in employees:
            # Skip archived employees in the last 6 months to mimic attrition
            if emp["status"] == "Archived" and m_idx >= 18:
                continue

            base_basic = money(Decimal(emp["basic_salary"]) * growth_factor)
            base_allow = money(Decimal(emp["allowances"]))

            # Normal overtime hours (higher in OPS, ITI, ENG, CS)
            dept_code = emp["department_code"]
            if dept_code in ("OPS", "ITI", "CS") and emp["employment_type"] != "Executive":
                ot_hours = money(max(0.0, rng.gauss(7.5 * q4_ot_boost, 3.5)))
            elif dept_code in ("ENG", "DAT") and emp["employment_type"] != "Executive":
                ot_hours = money(max(0.0, rng.gauss(4.0 * q4_ot_boost, 2.5)))
            else:
                ot_hours = money(max(0.0, rng.gauss(1.5, 1.5))) if rng.random() < 0.35 else Decimal("0.00")
            ot_hours = min(ot_hours, Decimal("24.00"))

            # Seasonal bonuses
            bonus = Decimal("0.00")
            if is_dec:
                bonus = money(base_basic * Decimal(str(round(rng.uniform(0.35, 0.75), 2))))
            elif is_festive and rng.random() < 0.55:
                bonus = money(rng.choice([300, 500, 750, 1000]))
            elif dept_code == "SLS" and month in (3, 6, 9) and rng.random() < 0.35:
                bonus = money(rng.uniform(400, 1400))

            unpaid_days = Decimal(str(rng.choice([1, 2]))) if rng.random() < 0.03 else Decimal("0.00")
            other_ded = money(rng.choice([50, 100, 150])) if rng.random() < 0.08 else Decimal("0.00")

            # Decide whether to inject a labelled synthetic anomaly (~1.8% of records)
            inject_type = None
            inject_reason = ""
            skip_statutory = False
            basic_used = base_basic
            ot_used = ot_hours
            bonus_used = bonus
            other_ded_used = other_ded

            if rng.random() < 0.0175:
                inject_type = rng.choices(
                    [
                        "abnormal_overtime",
                        "unexpected_bonus",
                        "missing_deductions",
                        "salary_inconsistency",
                        "negative_net_salary",
                        "duplicate_payment",
                    ],
                    weights=[0.26, 0.22, 0.18, 0.16, 0.08, 0.10],
                    k=1,
                )[0]

                if inject_type == "abnormal_overtime":
                    ot_used = money(rng.uniform(65.0, 125.0))
                    inject_reason = f"Injected extreme overtime ({ot_used} hrs vs normal <=24 hrs)"
                elif inject_type == "unexpected_bonus":
                    bonus_used = money(base_basic * Decimal(str(round(rng.uniform(1.8, 3.2), 2))))
                    inject_reason = f"Injected unscheduled large bonus (RM {bonus_used})"
                elif inject_type == "missing_deductions":
                    skip_statutory = True
                    inject_reason = "Injected missing statutory deductions (EPF/SOCSO/EIS/PCB = RM 0.00)"
                elif inject_type == "salary_inconsistency":
                    basic_used = money(base_basic * Decimal(str(round(rng.uniform(1.85, 2.60), 2))))
                    inject_reason = f"Injected sudden basic salary jump (RM {basic_used} vs expected RM {base_basic})"
                elif inject_type == "negative_net_salary":
                    other_ded_used = money(base_basic * Decimal("1.35"))
                    inject_reason = f"Injected excessive deduction (RM {other_ded_used}) causing negative net salary"
                elif inject_type == "duplicate_payment":
                    inject_reason = "Injected duplicate payroll disbursement for same employee and period"

            totals, _ = compute_payroll_components(
                basic_salary=basic_used,
                allowances=base_allow,
                overtime_hours=ot_used,
                bonuses=bonus_used,
                unpaid_leave_days=unpaid_days,
                other_deductions=other_ded_used,
                skip_statutory=skip_statutory,
            )

            row_base = {
                "period_code": period_code,
                "year": year,
                "month": month,
                "employee_code": emp["employee_code"],
                "department_code": dept_code,
                "payment_sequence": 1,
                "basic_salary": str(totals["basic_salary"]),
                "overtime_hours": str(totals["overtime_hours"]),
                "overtime_pay": str(totals["overtime_pay"]),
                "allowances": str(totals["allowances"]),
                "bonuses": str(totals["bonuses"]),
                "unpaid_leave_days": str(totals["unpaid_leave_days"]),
                "unpaid_leave_deduction": str(totals["unpaid_leave_deduction"]),
                "other_deductions": str(totals["other_deductions"]),
                "statutory_deductions": str(totals["statutory_deductions"]),
                "gross_salary": str(totals["gross_salary"]),
                "net_salary": str(totals["net_salary"]),
                "status": "Paid" if m_idx < 23 else "Under Review",
            }
            payroll_rows.append(row_base)

            if inject_type and inject_type != "duplicate_payment":
                anomaly_counts[inject_type] = anomaly_counts.get(inject_type, 0) + 1
                ground_truth_rows.append({
                    "period_code": period_code,
                    "employee_code": emp["employee_code"],
                    "payment_sequence": 1,
                    "is_anomaly": 1,
                    "anomaly_type": inject_type,
                    "injection_reason": inject_reason,
                })
            elif inject_type == "duplicate_payment":
                # Emit second duplicate record with payment_sequence = 2
                dup_row = dict(row_base)
                dup_row["payment_sequence"] = 2
                payroll_rows.append(dup_row)
                anomaly_counts["duplicate_payment"] = anomaly_counts.get("duplicate_payment", 0) + 1
                ground_truth_rows.append({
                    "period_code": period_code,
                    "employee_code": emp["employee_code"],
                    "payment_sequence": 2,
                    "is_anomaly": 1,
                    "anomaly_type": "duplicate_payment",
                    "injection_reason": inject_reason,
                })

    # Write CSV files
    _write_csv(output_dir / "departments.csv", dept_rows)
    _write_csv(output_dir / "employees.csv", employees)
    _write_csv(output_dir / "payroll_records.csv", payroll_rows)
    _write_csv(output_dir / "anomaly_ground_truth.csv", ground_truth_rows)

    return {
        "seed": seed,
        "departments": len(dept_rows),
        "employees": len(employees),
        "months": len(months),
        "payroll_records": len(payroll_rows),
        "injected_anomalies": len(ground_truth_rows),
        "anomaly_breakdown": anomaly_counts,
    }


def _write_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    summary = generate_synthetic_dataset()
    print("Generated PayLens AI synthetic dataset:")
    for k, v in summary.items():
        print(f"  {k}: {v}")
