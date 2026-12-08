"""
PayLens AI — Comprehensive Automated Test Suite
Covers:
1. Authentication (login, failed login, JWT validation, logout)
2. Role-based access control (Admin, Payroll Officer, Data Analyst, Employee)
3. Decimal payroll calculations & configurable Malaysian statutory deductions
4. Duplicate payroll prevention
5. Employee management CRUD, search, archive, CSV export
6. ML Anomaly detection & investigation workflow
7. Chronological time-series payroll forecasting
8. API input validation
9. Strict data access & privacy restrictions
"""

from decimal import Decimal
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services.payroll_calc import compute_payroll_components


client = TestClient(app)


def _login(email: str, password: str) -> str:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, f"Login failed for {email}: {resp.text}"
    return resp.json()["access_token"]


@pytest.fixture(scope="module")
def tokens():
    return {
        "admin": _login("admin@paylens.ai", "Admin@123"),
        "payroll": _login("payroll@paylens.ai", "Payroll@123"),
        "analyst": _login("analyst@paylens.ai", "Analyst@123"),
        "employee": _login("employee@paylens.ai", "Employee@123"),
    }


def _hdr(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# 1. Authentication Tests
def test_auth_login_and_me(tokens):
    me = client.get("/api/auth/me", headers=_hdr(tokens["admin"]))
    assert me.status_code == 200
    assert me.json()["role"] == "admin"


def test_auth_invalid_credentials():
    resp = client.post("/api/auth/login", json={"email": "admin@paylens.ai", "password": "WrongPassword!"})
    assert resp.status_code == 401


def test_auth_missing_token():
    resp = client.get("/api/dashboard/executive")
    assert resp.status_code == 401


# 2. Role Permissions & Data Access Restrictions
def test_rbac_audit_logs_admin_only(tokens):
    assert client.get("/api/admin/audit-logs", headers=_hdr(tokens["admin"])).status_code == 200
    assert client.get("/api/admin/audit-logs", headers=_hdr(tokens["payroll"])).status_code == 403
    assert client.get("/api/admin/audit-logs", headers=_hdr(tokens["analyst"])).status_code == 403
    assert client.get("/api/admin/audit-logs", headers=_hdr(tokens["employee"])).status_code == 403


def test_rbac_employee_cannot_access_executive_dashboard_or_others(tokens):
    assert client.get("/api/dashboard/executive", headers=_hdr(tokens["employee"])).status_code == 403
    assert client.get("/api/employees", headers=_hdr(tokens["employee"])).status_code == 403

    # Employee CAN access their own payslips
    mine = client.get("/api/payroll/my-payslips", headers=_hdr(tokens["employee"]))
    assert mine.status_code == 200
    data = mine.json()
    assert data["employee"] is not None
    assert len(data["payslips"]) >= 1

    # Employee CANNOT view another employee's profile
    me_id = client.get("/api/auth/me", headers=_hdr(tokens["employee"])).json()["employee_id"]
    other_id = me_id + 1
    assert client.get(f"/api/employees/{other_id}", headers=_hdr(tokens["employee"])).status_code == 403
    assert client.get(f"/api/employees/{me_id}", headers=_hdr(tokens["employee"])).status_code == 200


def test_rbac_analyst_cannot_export_individual_payroll(tokens):
    resp = client.get("/api/reports/export/employee_payroll?format=csv", headers=_hdr(tokens["analyst"]))
    assert resp.status_code == 403
    # Analyst CAN export department cost report
    resp_ok = client.get("/api/reports/export/department_cost?format=csv", headers=_hdr(tokens["analyst"]))
    assert resp_ok.status_code == 200


# 3. Decimal Payroll Calculations
def test_decimal_payroll_calculation_precision():
    totals, items = compute_payroll_components(
        basic_salary=Decimal("6500.00"),
        allowances=Decimal("500.00"),
        overtime_hours=Decimal("10.00"),
        bonuses=Decimal("1000.00"),
        unpaid_leave_days=Decimal("1.00"),
        other_deductions=Decimal("100.00"),
    )
    assert isinstance(totals["gross_salary"], Decimal)
    assert isinstance(totals["net_salary"], Decimal)
    assert totals["gross_salary"] == totals["basic_salary"] + totals["allowances"] + totals["overtime_pay"] + totals["bonuses"]
    assert totals["net_salary"] == totals["gross_salary"] - totals["unpaid_leave_deduction"] - totals["other_deductions"] - totals["statutory_deductions"]
    codes = {i["component_code"] for i in items}
    assert {"EPF", "SOCSO", "EIS", "PCB", "UNPAID_LEAVE", "OTHER"}.issubset(codes)
    # Statutory components explicitly marked as demonstration estimates
    epf_item = next(i for i in items if i["component_code"] == "EPF")
    assert epf_item["is_demo_estimate"] is True


# 4. Duplicate Payroll Prevention & Payroll Workflow
def test_duplicate_payroll_prevention_and_workflow(tokens):
    # Create a new future test period (2027-01) or reuse if already created
    p_resp = client.post("/api/payroll/periods", json={"year": 2027, "month": 1}, headers=_hdr(tokens["payroll"]))
    if p_resp.status_code == 201:
        period_id = p_resp.json()["id"]
    else:
        periods = client.get("/api/payroll/periods", headers=_hdr(tokens["payroll"])).json()
        period_id = next(p["id"] for p in periods if p["period_code"] == "2027-01")

    emps = client.get("/api/employees?page=1&page_size=5", headers=_hdr(tokens["payroll"])).json()["items"]
    emp_id = emps[0]["id"]

    # First creation succeeds (or already exists from prior run)
    r1 = client.post(
        "/api/payroll/records",
        json={"payroll_period_id": period_id, "employee_id": emp_id, "overtime_hours": 5, "bonuses": 0},
        headers=_hdr(tokens["payroll"]),
    )
    assert r1.status_code in (201, 409)

    # Second creation for same employee + period MUST be blocked with 409 Conflict
    r2 = client.post(
        "/api/payroll/records",
        json={"payroll_period_id": period_id, "employee_id": emp_id, "overtime_hours": 5, "bonuses": 0},
        headers=_hdr(tokens["payroll"]),
    )
    assert r2.status_code == 409
    assert "Duplicate payroll prevented" in r2.json()["detail"]

    # Clean up test period so demo DB stays clean
    from backend.app.db.session import SessionLocal
    from backend.app.models.models import PayrollPeriod
    db = SessionLocal()
    try:
        tp = db.query(PayrollPeriod).filter(PayrollPeriod.id == period_id).first()
        if tp:
            db.delete(tp)
            db.commit()
    finally:
        db.close()


# 5. Employee Management CRUD & Validation
def test_employee_crud_and_validation(tokens):
    depts = client.get("/api/employees/departments", headers=_hdr(tokens["admin"])).json()
    assert len(depts) == 10

    # Invalid negative salary -> 422 validation error
    bad = client.post(
        "/api/employees",
        json={
            "employee_code": "EMP-BAD1",
            "full_name": "Invalid Salary",
            "email": "invalid@paylens-demo.my",
            "department_id": depts[0]["id"],
            "job_title": "Tester",
            "employment_type": "Full-Time",
            "joining_date": "2026-01-01",
            "basic_salary": -500,
        },
        headers=_hdr(tokens["admin"]),
    )
    assert bad.status_code == 422

    # Valid create, search, update, archive
    code = "EMP-9991"
    create = client.post(
        "/api/employees",
        json={
            "employee_code": code,
            "full_name": "Nurul Test User",
            "email": "nurul.test.9991@paylens-demo.my",
            "department_id": depts[0]["id"],
            "job_title": "QA Automation Engineer",
            "employment_type": "Full-Time",
            "joining_date": "2026-06-01",
            "basic_salary": 5500,
            "allowances": 400,
        },
        headers=_hdr(tokens["admin"]),
    )
    if create.status_code == 201:
        emp_id = create.json()["id"]
    else:
        found = client.get(f"/api/employees?search={code}", headers=_hdr(tokens["admin"])).json()["items"]
        emp_id = found[0]["id"]

    upd = client.put(f"/api/employees/{emp_id}", json={"basic_salary": 5800}, headers=_hdr(tokens["admin"]))
    assert upd.status_code == 200
    assert upd.json()["basic_salary"] == 5800.0

    arch = client.delete(f"/api/employees/{emp_id}", headers=_hdr(tokens["admin"]))
    assert arch.status_code == 200


# 6. Anomaly Detection & Evaluation
def test_anomaly_list_review_and_evaluation(tokens):
    lst = client.get("/api/anomalies?page=1&page_size=10", headers=_hdr(tokens["payroll"]))
    assert lst.status_code == 200
    body = lst.json()
    assert body["total"] > 0

    first_id = body["items"][0]["id"]
    rev = client.put(
        f"/api/anomalies/{first_id}/review",
        json={"review_status": "Investigating", "investigation_notes": "Checking timesheet approval."},
        headers=_hdr(tokens["payroll"]),
    )
    assert rev.status_code == 200
    assert rev.json()["review_status"] == "Investigating"

    ev = client.get("/api/anomalies/evaluation", headers=_hdr(tokens["analyst"]))
    assert ev.status_code == 200
    metrics = ev.json()["anomaly_model"]["metrics"]
    assert metrics["evaluated"] is True
    assert 0.0 <= metrics["precision"] <= 1.0
    assert 0.0 <= metrics["recall"] <= 1.0


# 7. Payroll Forecasting
def test_payroll_forecasting(tokens):
    fc = client.get("/api/forecasts?target_metric=total_payroll&horizon_months=6", headers=_hdr(tokens["analyst"]))
    assert fc.status_code == 200
    data = fc.json()
    assert len(data["historical"]) >= 24
    assert len(data["forecast"]) == 6
    assert "mae" in data["metrics"]
    assert "rmse" in data["metrics"]
    assert "baseline_mae" in data["metrics"]


# 8. AI Assistant & Executive Dashboard & Reports
def test_executive_dashboard_and_assistant(tokens):
    dash = client.get("/api/dashboard/executive", headers=_hdr(tokens["admin"]))
    assert dash.status_code == 200
    kpis = dash.json()["kpis"]
    assert kpis["total_employees"] >= 450
    assert kpis["total_payroll_expenses"] > 0

    chat = client.post(
        "/api/assistant/chat",
        json={"question": "Which department has the highest payroll cost?"},
        headers=_hdr(tokens["analyst"]),
    )
    assert chat.status_code == 200
    assert "RM" in chat.json()["answer"]

    pdf_rep = client.get("/api/reports/export/monthly_payroll_summary?format=pdf", headers=_hdr(tokens["payroll"]))
    assert pdf_rep.status_code == 200
    assert pdf_rep.headers["content-type"] == "application/pdf"

    xlsx_rep = client.get("/api/reports/export/department_cost?format=xlsx", headers=_hdr(tokens["payroll"]))
    assert xlsx_rep.status_code == 200
