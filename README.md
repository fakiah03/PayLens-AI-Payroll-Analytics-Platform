# PayLens AI — Intelligent Payroll Analytics & Automation Platform

> **Independent Educational Portfolio Project** — Built to demonstrate practical capabilities in full-stack software engineering, payroll automation, machine learning anomaly detection, time-series financial forecasting, privacy-preserving AI, and enterprise application security. All employee names, payroll records, and statutory figures are 100% fictional synthetic data.

---

## 1. Business Problem & Proposed Solution

### Business Problem
Mid-to-large organisations processing hundreds of monthly payroll records face recurring operational risks:
- Manual spreadsheet reconciliation leads to duplicate payments, miscalculated overtime, omitted statutory deductions, and unapproved bonuses.
- Finance leaders lack real-time visibility into department budget variance and seasonal payroll spikes (e.g., festive and year-end bonuses).
- Sensitive compensation data requires strict role-based access control (RBAC), auditability, and privacy safeguards before any AI assistant can query payroll metrics.

### Proposed Solution
**PayLens AI** is a full-stack enterprise payroll analytics and automation platform that combines:
1. **Decimal-Precision Payroll Processing**: End-to-end 9-step payroll workflow with duplicate prevention and configurable, effective-dated Malaysian statutory deduction estimates (EPF/KWSP, SOCSO/PERKESO, EIS/SIP, PCB).
2. **Hybrid ML Anomaly Detection**: Scikit-learn `IsolationForest` combined with deterministic payroll integrity rules and transparent feature-level explanations.
3. **Chronological Time-Series Forecasting**: Seasonal Ridge Regression benchmarked against a Naive Last-Period Baseline with 95% empirical prediction intervals.
4. **Privacy-Preserving AI Assistant**: Powered by Google Gemini API (`google-genai` / `gemini-4-hydrogen`) using strictly aggregated, anonymised backend metrics — with a clearly labelled Local Analytics Assistant fallback when no API key is configured.
5. **Enterprise Security & Auditability**: JWT authentication, `bcrypt` password hashing, backend-enforced RBAC across 4 roles, API rate limiting, sensitive data masking, and immutable audit logs.

---

## 2. Key Features

- **Executive Dashboard**: 6 dynamic KPI cards, 6 interactive Recharts visualisations, AI-generated insights, high-risk anomaly alerts, pending approvals, upcoming payroll schedule, and multi-dimensional filters.
- **Employee Management**: Full CRUD, search/filter/sort/pagination, bulk CSV import, authorised CSV export, and employee profile drawers with salary trends and anomaly history.
- **Payroll Management**: Period creation, automated active-employee calculation, duplicate payroll prevention (`409 Conflict`), deterministic validation, AI anomaly scan, multi-stage approval workflow (`Draft → Processing → Under Review → Approved → Paid`), and printable payslips.
- **AI Anomaly Detection & ML Evaluation**: Risk-tiered alerts (`Low`, `Medium`, `High`, `Critical`), investigation drawer (`Investigating`, `Resolved`, `False Positive`, `Escalated`), and a dedicated ML Evaluation tab displaying real Precision, Recall, F1-score, Confusion Matrix, and False Positive Rate.
- **Payroll Forecasting**: 1, 3, 6, and 12-month projections for Total Payroll, Department Payroll, Overtime, Bonuses, and Total Workforce Cost.
- **AI Payroll Assistant**: Interactive chat with suggested questions, Markdown responses, data source badges, copy/clear controls, and zero PII exposure.
- **Advanced Analytics & Reports**: YoY growth, budget variance, overtime trends, and PDF / Excel / CSV exports across 6 report types.
- **Security & Admin**: Audit logs, configurable effective-dated statutory rules, and Admin user/role provisioning.

---

## 3. Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 19, TypeScript, Vite, Tailwind CSS v4, Lucide React, Recharts, Framer Motion |
| **Backend** | Python 3.13, FastAPI, SQLAlchemy 2.0, Pydantic v2, Alembic, SlowAPI |
| **Database** | SQLite (local development default), PostgreSQL 16 (production / Docker Compose) |
| **Machine Learning** | Scikit-learn (`IsolationForest`, `Ridge`, `StandardScaler`), Pandas, NumPy, SciPy |
| **AI Assistant** | `google-genai` SDK (`gemini-4-hydrogen`) + Local Analytics Assistant fallback |
| **Reports & Testing** | ReportLab (PDF), OpenPyXL (Excel), Pytest, HTTPX, Jupyter Notebook (`nbformat`) |
| **Security** | PyJWT (HS256), bcrypt (12 rounds), Backend RBAC, CORS restriction, Security Headers |

---

## 4. System Architecture

```mermaid
flowchart LR
    U[Browser / React + TypeScript UI] -->|JWT Bearer + HTTPS| API[FastAPI REST Backend]
    API --> RBAC[RBAC & SlowAPI Rate Limiter]
    RBAC --> SVC[Payroll Decimal Engine & Services]
    RBAC --> ML[ML Engine: Isolation Forest & Ridge Forecasting]
    RBAC --> AI[Privacy-Preserving AI Assistant]
    RBAC --> REP[PDF / Excel / CSV Report Exporter]
    SVC --> DB[(SQLite / PostgreSQL 14 Tables)]
    ML --> DB
    AI -->|Aggregated Anonymised JSON Only| GEM[Gemini API / Local Fallback]
```

---

## 5. Entity Relationship Diagram

```mermaid
erDiagram
    ROLES ||--o{ USERS : assigns
    DEPARTMENTS ||--o{ EMPLOYEES : contains
    EMPLOYEES ||--o| USERS : links_self_service
    EMPLOYEES ||--o{ PAYROLL_RECORDS : receives
    PAYROLL_PERIODS ||--o{ PAYROLL_RECORDS : groups
    PAYROLL_RECORDS ||--o{ PAYROLL_DEDUCTIONS : itemises
    PAYROLL_PERIODS ||--o{ PAYROLL_APPROVALS : tracks
    PAYROLL_RECORDS ||--o{ ANOMALY_RECORDS : flags
    MODEL_RUNS ||--o{ ANOMALY_RECORDS : produces
    MODEL_RUNS ||--o{ FORECAST_RESULTS : produces
    USERS ||--o{ AUDIT_LOGS : generates
    USERS ||--o{ NOTIFICATIONS : receives
```

---

## 6. Synthetic Dataset & Machine Learning Methodology

### Synthetic Malaysian Payroll Dataset (`seed=42`)
Generated reproducibly via `datasets/generate_dataset.py`:
- **500 fictional employees** across **10 departments** (`ENG`, `OPS`, `SLS`, `CS`, `FIN`, `MKT`, `DAT`, `ITI`, `HR`, `LGL`).
- **24 monthly periods** (`2024-12` to `2026-11`) totalling **11,943 payroll records** with seasonal variations (December year-end bonus, April festive bonus, Q4 overtime surge).
- **203 labelled synthetic anomalies** stored strictly in a separate file (`datasets/anomaly_ground_truth.csv`) and excluded from all ML input features:
  - `unexpected_bonus` (48), `abnormal_overtime` (46), `salary_inconsistency` (41), `missing_deductions` (34), `duplicate_payment` (21), `negative_net_salary` (13).

### Actual Model Evaluation Results (Measured on Full 11,943-Record Dataset)

#### Anomaly Detection (`1.0.0-iforest-hybrid` — Isolation Forest + Deterministic Rules)
| Metric | Measured Result |
|---|---|
| **Dataset Size** | 11,943 payroll records (203 true synthetic anomalies) |
| **Precision** | **78.08%** (`0.7808`) |
| **Recall** | **100.00%** (`1.0000`) |
| **F1-Score** | **87.69%** (`0.8769`) |
| **False Positive Rate** | **0.49%** (`0.0049`) |
| **Confusion Matrix** | `TP = 203`, `FP = 57`, `TN = 11,683`, `FN = 0` |

*See `notebooks/paylens_ml_evaluation.ipynb` for full EDA, feature engineering, per-category recall, and methodology.*

#### Time-Series Payroll Forecasting (`1.0.0-seasonal-ridge` — Chronological 20M Train / 4M Test Split)
| Model | MAE (MYR) | RMSE (MYR) | MAPE | Forecast Accuracy |
|---|---|---|---|---|
| **Seasonal Ridge Regression (`α=0.05`)** | RM 118,854.46 | RM 123,450.76 | 2.73% | **97.27%** |
| **Naive Last-Period Baseline** | RM 83,393.01 | RM 113,380.68 | 1.93% | **98.07%** |

*Honest Finding:* On the 4-month non-festive holdout window (`2026-08` to `2026-11`), total payroll is relatively smooth so the naive last-period baseline achieves slightly lower MAE. Seasonal Ridge explicitly models December and April festive bonus spikes (where a naive model under-predicts by >35%), making it valuable for year-end cashflow planning.

---

## 7. Dashboard Screenshots

| Executive Dashboard | AI Anomaly Detection & Evaluation |
|---|---|
| ![Executive Dashboard](screenshots/dashboard.png) | ![Anomaly Detection](screenshots/anomalies.png) |

| Payroll Forecasting | AI Payroll Assistant |
|---|---|
| ![Payroll Forecasting](screenshots/forecasting.png) | ![AI Assistant](screenshots/assistant.png) |

---

## 8. Installation & Local Setup

### Prerequisites
- Python 3.11+ (tested on Python 3.13)
- Node.js 20+ & npm
- Optional: Docker & Docker Compose for PostgreSQL deployment

### 1. Clone & Configure Environment
```bash
cp .env.example .env
# Optional: set GEMINI_API_KEY in .env to enable Gemini API; otherwise Local Analytics Assistant is used.
```

### 2. Backend & Synthetic Dataset Setup
```bash
python -m venv venv
# Windows PowerShell:
.\venv\Scripts\Activate.ps1
# macOS / Linux:
# source venv/bin/activate

pip install -r requirements.txt

# Generate synthetic dataset (seed=42) and seed local SQLite database
python datasets/generate_dataset.py
python backend/app/db/seed.py

# Run initial ML Anomaly Detection & Forecasting models
python -c "from backend.app.db.session import SessionLocal; from machine_learning.anomaly_detector import run_anomaly_detection; from machine_learning.forecaster import run_payroll_forecast; db=SessionLocal(); run_anomaly_detection(db); run_payroll_forecast(db, 'total_payroll', 6); db.close()"

# Start FastAPI server (http://127.0.0.1:8000, Swagger docs at /docs)
uvicorn backend.app.main:app --reload --port 8000
```

### 3. Frontend Setup
```bash
cd frontend
npm install
npm run dev
# Open http://127.0.0.1:5173
```

### 4. Demo Role Accounts
| Role | Email | Password | Access Scope |
|---|---|---|---|
| **Admin** | `admin@paylens.ai` | `Admin@123` | Full access, Audit Logs, Settings, User Provisioning |
| **Payroll Officer** | `payroll@paylens.ai` | `Payroll@123` | Employees, Payroll Workflow, Anomaly Review, Reports |
| **Data Analyst** | `analyst@paylens.ai` | `Analyst@123` | Analytics, ML Models, Forecasting, Aggregated Reports |
| **Employee** | `employee@paylens.ai` | `Employee@123` | Self-service own payroll history & printable payslips |

### 5. Run Automated Tests
```bash
pytest tests/test_paylens.py -v
```

---

## 9. Security Considerations

- **Backend-Enforced RBAC**: Every endpoint validates JWT tokens and role permissions server-side; unauthorised attempts return `403 Forbidden` and are logged to `audit_logs`.
- **Password & Secret Hygiene**: Passwords hashed with `bcrypt`; secrets loaded strictly from environment variables (`.env` excluded via `.gitignore`).
- **Privacy-Preserving AI**: The AI Assistant never sends employee names, bank accounts, tax references, or individual salaries to external LLMs, and cannot execute arbitrary SQL or write to the database.
- **Monetary Precision**: All payroll calculations use Python `Decimal` with `ROUND_HALF_UP` to prevent floating-point rounding drift.
- **Rate Limiting & Headers**: SlowAPI rate limiting, strict CORS origins, and `X-Content-Type-Options`, `X-Frame-Options`, and `Referrer-Policy` headers.

---

## 10. Known Limitations & Future Improvements

### Known Limitations
- **Statutory Deduction Estimates**: EPF/KWSP, SOCSO/PERKESO, EIS/SIP, and PCB rates are configurable demonstration estimates and are not official LHDN/KWSP/PERKESO statutory filing tables.
- **Synthetic Data Scope**: All 500 employees and 24 months of payroll are synthetically generated for educational evaluation.

### Future Improvements
- Integrate official statutory contribution lookup tables and e-filing export formats (e.g., Bank Giro / PCB CP39).
- Add TreeSHAP explainability charts for Isolation Forest feature attributions.
- Add multi-year rolling-origin cross-validation and SARIMAX / Prophet forecasting comparisons once 36+ months of history are available.
