from datetime import datetime, date, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from backend.app.db.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Role(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), unique=True, nullable=False, index=True)
    description = Column(String(255), nullable=False, default="")
    permissions_json = Column(Text, nullable=False, default="[]")

    users = relationship("User", back_populates="role")


class Department(Base):
    __tablename__ = "departments"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(20), unique=True, nullable=False, index=True)
    name = Column(String(100), unique=True, nullable=False, index=True)
    monthly_budget = Column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    cost_center = Column(String(30), nullable=False, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    employees = relationship("Employee", back_populates="department")


class Employee(Base):
    __tablename__ = "employees"

    id = Column(Integer, primary_key=True, index=True)
    employee_code = Column(String(30), unique=True, nullable=False, index=True)
    full_name = Column(String(150), nullable=False, index=True)
    email = Column(String(150), unique=True, nullable=False, index=True)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=False, index=True)
    job_title = Column(String(120), nullable=False)
    employment_type = Column(String(40), nullable=False, index=True)  # Full-Time, Contract, Part-Time, Executive
    joining_date = Column(Date, nullable=False, default=date.today)
    basic_salary = Column(Numeric(12, 2), nullable=False)
    allowances = Column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    status = Column(String(30), nullable=False, default="Active", index=True)  # Active, On Leave, Archived
    bank_account_masked = Column(String(40), nullable=False, default="****-****-0000")
    tax_ref_masked = Column(String(40), nullable=False, default="SG-****0000")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    department = relationship("Department", back_populates="employees")
    payroll_records = relationship("PayrollRecord", back_populates="employee")
    anomalies = relationship("AnomalyRecord", back_populates="employee")
    user_account = relationship("User", back_populates="employee", uselist=False)

    __table_args__ = (
        Index("ix_employees_dept_status", "department_id", "status"),
    )


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(150), unique=True, nullable=False, index=True)
    full_name = Column(String(150), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role_id = Column(Integer, ForeignKey("roles.id"), nullable=False, index=True)
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=True, unique=True)
    is_active = Column(Boolean, nullable=False, default=True)
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    role = relationship("Role", back_populates="users")
    employee = relationship("Employee", back_populates="user_account")


class PayrollPeriod(Base):
    __tablename__ = "payroll_periods"

    id = Column(Integer, primary_key=True, index=True)
    period_code = Column(String(20), unique=True, nullable=False, index=True)  # YYYY-MM
    year = Column(Integer, nullable=False, index=True)
    month = Column(Integer, nullable=False, index=True)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    pay_date = Column(Date, nullable=False)
    status = Column(String(30), nullable=False, default="Draft", index=True)
    total_gross = Column(Numeric(16, 2), nullable=False, default=Decimal("0.00"))
    total_deductions = Column(Numeric(16, 2), nullable=False, default=Decimal("0.00"))
    total_net = Column(Numeric(16, 2), nullable=False, default=Decimal("0.00"))
    employee_count = Column(Integer, nullable=False, default=0)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    records = relationship("PayrollRecord", back_populates="period", cascade="all, delete-orphan")
    approvals = relationship("PayrollApproval", back_populates="period", cascade="all, delete-orphan")


class PayrollRecord(Base):
    __tablename__ = "payroll_records"

    id = Column(Integer, primary_key=True, index=True)
    payroll_period_id = Column(Integer, ForeignKey("payroll_periods.id"), nullable=False, index=True)
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=False, index=True)
    payment_sequence = Column(Integer, nullable=False, default=1)
    basic_salary = Column(Numeric(12, 2), nullable=False)
    overtime_hours = Column(Numeric(8, 2), nullable=False, default=Decimal("0.00"))
    overtime_pay = Column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    allowances = Column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    bonuses = Column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    unpaid_leave_days = Column(Numeric(6, 2), nullable=False, default=Decimal("0.00"))
    unpaid_leave_deduction = Column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    other_deductions = Column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    statutory_deductions = Column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    gross_salary = Column(Numeric(12, 2), nullable=False)
    net_salary = Column(Numeric(12, 2), nullable=False)
    status = Column(String(30), nullable=False, default="Draft", index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    period = relationship("PayrollPeriod", back_populates="records")
    employee = relationship("Employee", back_populates="payroll_records")
    deductions = relationship("PayrollDeduction", back_populates="payroll_record", cascade="all, delete-orphan")
    anomalies = relationship("AnomalyRecord", back_populates="payroll_record", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("payroll_period_id", "employee_id", "payment_sequence", name="uq_payroll_period_emp_seq"),
        Index("ix_payroll_period_emp", "payroll_period_id", "employee_id"),
    )


class PayrollDeduction(Base):
    __tablename__ = "payroll_deductions"

    id = Column(Integer, primary_key=True, index=True)
    payroll_record_id = Column(Integer, ForeignKey("payroll_records.id"), nullable=False, index=True)
    component_code = Column(String(30), nullable=False, index=True)  # EPF, SOCSO, EIS, PCB, UNPAID_LEAVE, OTHER
    component_name = Column(String(120), nullable=False)
    employee_amount = Column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    employer_amount = Column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    rate_applied = Column(Numeric(6, 4), nullable=False, default=Decimal("0.0000"))
    effective_date = Column(Date, nullable=False, default=date(2025, 1, 1))
    is_demo_estimate = Column(Boolean, nullable=False, default=True)
    notes = Column(String(255), nullable=False, default="Demonstration estimate — verify against official statutory tables")

    payroll_record = relationship("PayrollRecord", back_populates="deductions")


class PayrollApproval(Base):
    __tablename__ = "payroll_approvals"

    id = Column(Integer, primary_key=True, index=True)
    payroll_period_id = Column(Integer, ForeignKey("payroll_periods.id"), nullable=False, index=True)
    action = Column(String(30), nullable=False)  # Submitted, Approved, Rejected, Paid
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    comment = Column(Text, nullable=False, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    period = relationship("PayrollPeriod", back_populates="approvals")
    actor = relationship("User")


class ModelRun(Base):
    __tablename__ = "model_runs"

    id = Column(Integer, primary_key=True, index=True)
    model_type = Column(String(40), nullable=False, index=True)  # anomaly_detection, forecasting
    model_name = Column(String(100), nullable=False)
    model_version = Column(String(40), nullable=False)
    trained_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    dataset_size = Column(Integer, nullable=False, default=0)
    parameters_json = Column(Text, nullable=False, default="{}")
    metrics_json = Column(Text, nullable=False, default="{}")
    status = Column(String(30), nullable=False, default="Completed")
    triggered_by = Column(Integer, ForeignKey("users.id"), nullable=True)


class AnomalyRecord(Base):
    __tablename__ = "anomaly_records"

    id = Column(Integer, primary_key=True, index=True)
    payroll_record_id = Column(Integer, ForeignKey("payroll_records.id"), nullable=False, index=True)
    payroll_period_id = Column(Integer, ForeignKey("payroll_periods.id"), nullable=False, index=True)
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=False, index=True)
    model_run_id = Column(Integer, ForeignKey("model_runs.id"), nullable=True, index=True)
    anomaly_type = Column(String(80), nullable=False, index=True)
    detected_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    anomaly_score = Column(Float, nullable=False)
    risk_level = Column(String(20), nullable=False, index=True)  # Low, Medium, High, Critical
    explanation = Column(Text, nullable=False)
    contributing_features_json = Column(Text, nullable=False, default="[]")
    recommended_action = Column(String(255), nullable=False)
    review_status = Column(String(30), nullable=False, default="Open", index=True)  # Open, Investigating, Resolved, False Positive, Escalated
    investigation_notes = Column(Text, nullable=False, default="")
    reviewed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)

    payroll_record = relationship("PayrollRecord", back_populates="anomalies")
    employee = relationship("Employee", back_populates="anomalies")
    period = relationship("PayrollPeriod")
    model_run = relationship("ModelRun")
    reviewer = relationship("User")


class ForecastResult(Base):
    __tablename__ = "forecast_results"

    id = Column(Integer, primary_key=True, index=True)
    model_run_id = Column(Integer, ForeignKey("model_runs.id"), nullable=False, index=True)
    target_metric = Column(String(50), nullable=False, index=True)  # total_payroll, department_payroll, overtime, bonuses, workforce_cost
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=True, index=True)
    forecast_month = Column(String(10), nullable=False, index=True)  # YYYY-MM
    horizon_months = Column(Integer, nullable=False, default=6)
    predicted_value = Column(Numeric(16, 2), nullable=False)
    lower_bound = Column(Numeric(16, 2), nullable=False)
    upper_bound = Column(Numeric(16, 2), nullable=False)
    baseline_value = Column(Numeric(16, 2), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    model_run = relationship("ModelRun")
    department = relationship("Department")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    user_email = Column(String(150), nullable=False, default="system")
    user_role = Column(String(50), nullable=False, default="system")
    action = Column(String(80), nullable=False, index=True)
    resource_type = Column(String(60), nullable=False, index=True)
    resource_id = Column(String(60), nullable=False, default="")
    status = Column(String(20), nullable=False, default="success")  # success, failure, denied
    ip_address = Column(String(64), nullable=False, default="127.0.0.1")
    details_json = Column(Text, nullable=False, default="{}")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    role_target = Column(String(50), nullable=True, index=True)
    title = Column(String(160), nullable=False)
    message = Column(Text, nullable=False)
    severity = Column(String(20), nullable=False, default="info")  # info, warning, critical, success
    is_read = Column(Boolean, nullable=False, default=False, index=True)
    link = Column(String(200), nullable=False, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class SystemSetting(Base):
    __tablename__ = "system_settings"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(100), unique=True, nullable=False, index=True)
    category = Column(String(50), nullable=False, index=True)
    value_json = Column(Text, nullable=False, default="{}")
    effective_date = Column(Date, nullable=True)
    description = Column(String(255), nullable=False, default="")
    updated_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
