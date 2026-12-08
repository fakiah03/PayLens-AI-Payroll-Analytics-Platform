# PayLens AI — REST API Reference

Interactive OpenAPI / Swagger documentation is available automatically at `http://127.0.0.1:8000/docs` when the backend is running.

## Authentication
- `POST /api/auth/login` — Authenticate with email/password, returns JWT access token and user profile.
- `GET /api/auth/me` — Retrieve authenticated user profile and permissions.
- `POST /api/auth/logout` — Record logout audit event.

## Executive Dashboard & Global Utilities
- `GET /api/dashboard/executive` — Dynamic KPIs, 6 charts, AI insights, high-risk alerts, pending approvals, schedule.
- `GET /api/dashboard/search?q=` — Global search across employees, periods, and anomalies.
- `GET /api/dashboard/notifications` — Role-scoped notifications.

## Employee Management
- `GET /api/employees` — Paginated, searchable, filterable employee directory.
- `GET /api/employees/departments` — Department list with budgets and active headcounts.
- `POST /api/employees` — Create employee (Admin, Payroll Officer).
- `GET /api/employees/{id}` — Employee profile, salary trend, payroll history, and alerts (self-only for Employee role).
- `PUT /api/employees/{id}` — Update employee record.
- `DELETE /api/employees/{id}` — Archive employee.
- `POST /api/employees/import-csv` — Bulk CSV employee import.
- `GET /api/employees/export-csv` — Export authorised employee CSV.

## Payroll Processing & Workflow
- `GET /api/payroll/periods` / `POST /api/payroll/periods` — List or create payroll periods.
- `POST /api/payroll/periods/{id}/calculate` — Decimal-based payroll calculation for active employees.
- `POST /api/payroll/records` — Create single payroll record (returns `409 Conflict` on duplicate employee + period).
- `PUT /api/payroll/records/{id}` — Edit draft/processing overtime, bonuses, unpaid leave, or deductions.
- `POST /api/payroll/periods/{id}/validate` — Run deterministic validation checks.
- `POST /api/payroll/periods/{id}/scan-anomalies` — Run Isolation Forest + deterministic rules on period.
- `POST /api/payroll/periods/{id}/workflow/{submit|approve|reject|pay}` — Transition payroll status with approval log.
- `GET /api/payroll/my-payslips` — Self-service employee payslips.
- `GET /api/payroll/records/{id}/payslip` — Detailed printable payslip with itemized deductions.

## AI Intelligence
- `GET /api/anomalies` — Filterable anomaly alerts with feature explanations.
- `POST /api/anomalies/run` — Execute Isolation Forest + deterministic rule scan.
- `PUT /api/anomalies/{id}/review` — Update review status and investigation notes.
- `GET /api/anomalies/evaluation` — Real Precision, Recall, F1, Confusion Matrix, and FPR metrics.
- `GET /api/forecasts` / `POST /api/forecasts/run` — Chronological time-series forecasts (1/3/6/12 months).
- `GET /api/analytics/overview` — Growth rates, budget variance, overtime & compensation trends.
- `GET /api/assistant/suggested-questions` / `POST /api/assistant/chat` — Privacy-preserving AI Assistant.

## Reports, Audit Logs & Settings
- `GET /api/reports/catalog` — Authorised report catalog.
- `GET /api/reports/export/{report_type}?format=csv|xlsx|pdf` — Export reports with audit logging.
- `GET /api/admin/audit-logs` — Admin-only security & operational audit log viewer.
- `GET /api/admin/settings` / `PUT /api/admin/settings/{key}` — Statutory rules & schedule configuration.
- `GET /api/admin/users` / `POST /api/admin/users` / `PUT /api/admin/users/{id}` — Admin user & role management.
