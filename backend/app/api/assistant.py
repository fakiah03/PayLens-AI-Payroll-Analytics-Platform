"""
PayLens AI — Privacy-Preserving AI Payroll Assistant
- Uses current `google-genai` SDK (`gemini-4-hydrogen`) when GEMINI_API_KEY is configured.
- Strictly retrieves AGGREGATED / ANONYMISED database statistics through read-only backend functions.
- NEVER sends employee names, bank details, IC/tax numbers, or individual salary records to external AI services.
- NEVER allows SQL generation or database writes.
- Gracefully falls back to a clearly labelled Local Analytics Assistant when GEMINI_API_KEY is unavailable.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.deps import get_client_ip, log_audit, require_roles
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

router = APIRouter(prefix="/api/assistant", tags=["AI Assistant"])
settings = get_settings()


class ChatMessage(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., min_length=1, max_length=2000)


class AssistantQueryRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=1000)
    history: List[ChatMessage] = Field(default_factory=list)


SUGGESTED_QUESTIONS = [
    "What is our total payroll expense this month?",
    "Which department has the highest payroll cost?",
    "Why did payroll expenses increase?",
    "Which payroll records require investigation?",
    "Summarise this month's payroll performance.",
    "Compare payroll expenses between Engineering and Operations.",
    "What is the predicted payroll cost next month?",
]


def _gather_anonymised_payroll_context(db: Session) -> Dict[str, Any]:
    """
    Collects strictly aggregated, privacy-safe statistics from the database.
    Zero employee names, emails, bank accounts, or individual salaries are included.
    """
    periods = (
        db.query(PayrollPeriod)
        .order_by(PayrollPeriod.year.desc(), PayrollPeriod.month.desc())
        .limit(6)
        .all()
    )
    latest = periods[0] if periods else None
    previous = periods[1] if len(periods) > 1 else None

    dept_rows = []
    if latest:
        dq = (
            db.query(
                Department.code,
                Department.name,
                Department.monthly_budget,
                func.count(PayrollRecord.id).label("headcount"),
                func.sum(PayrollRecord.gross_salary).label("gross"),
                func.sum(PayrollRecord.overtime_pay).label("overtime"),
                func.sum(PayrollRecord.bonuses).label("bonuses"),
                func.avg(PayrollRecord.basic_salary).label("avg_basic"),
            )
            .join(Employee, Employee.department_id == Department.id)
            .join(PayrollRecord, PayrollRecord.employee_id == Employee.id)
            .filter(PayrollRecord.payroll_period_id == latest.id)
            .group_by(Department.code, Department.name, Department.monthly_budget)
            .order_by(func.sum(PayrollRecord.gross_salary).desc())
            .all()
        )
        dept_rows = [
            {
                "code": r.code,
                "name": r.name,
                "headcount": int(r.headcount or 0),
                "gross_myr": round(float(r.gross or 0), 2),
                "budget_myr": round(float(r.monthly_budget or 0), 2),
                "overtime_myr": round(float(r.overtime or 0), 2),
                "bonuses_myr": round(float(r.bonuses or 0), 2),
                "avg_basic_myr": round(float(r.avg_basic or 0), 2),
            }
            for r in dq
        ]

    # Month-over-month component breakdown (latest vs previous)
    def period_breakdown(p: Optional[PayrollPeriod]) -> Dict[str, Any]:
        if not p:
            return {}
        agg = (
            db.query(
                func.sum(PayrollRecord.basic_salary),
                func.sum(PayrollRecord.allowances),
                func.sum(PayrollRecord.overtime_pay),
                func.sum(PayrollRecord.bonuses),
                func.sum(PayrollRecord.gross_salary),
                func.sum(PayrollRecord.net_salary),
                func.count(PayrollRecord.id),
            )
            .filter(PayrollRecord.payroll_period_id == p.id)
            .first()
        )
        return {
            "period_code": p.period_code,
            "status": p.status,
            "headcount": int(agg[6] or 0),
            "basic_myr": round(float(agg[0] or 0), 2),
            "allowances_myr": round(float(agg[1] or 0), 2),
            "overtime_myr": round(float(agg[2] or 0), 2),
            "bonuses_myr": round(float(agg[3] or 0), 2),
            "gross_myr": round(float(agg[4] or 0), 2),
            "net_myr": round(float(agg[5] or 0), 2),
        }

    # Anonymised anomaly summary (uses employee_code only, never full_name)
    open_anomalies = (
        db.query(
            AnomalyRecord.id,
            Employee.employee_code,
            Department.name.label("dept_name"),
            PayrollPeriod.period_code,
            AnomalyRecord.anomaly_type,
            AnomalyRecord.risk_level,
            AnomalyRecord.anomaly_score,
            AnomalyRecord.review_status,
        )
        .join(Employee, Employee.id == AnomalyRecord.employee_id)
        .join(Department, Department.id == Employee.department_id)
        .join(PayrollPeriod, PayrollPeriod.id == AnomalyRecord.payroll_period_id)
        .filter(AnomalyRecord.review_status.in_(["Open", "Investigating", "Escalated"]))
        .order_by(AnomalyRecord.anomaly_score.desc())
        .limit(8)
        .all()
    )
    anomaly_counts = dict(
        db.query(AnomalyRecord.risk_level, func.count(AnomalyRecord.id))
        .filter(AnomalyRecord.review_status.in_(["Open", "Investigating", "Escalated"]))
        .group_by(AnomalyRecord.risk_level)
        .all()
    )

    # Latest forecasts
    forecasts = (
        db.query(ForecastResult)
        .filter(ForecastResult.target_metric == "total_payroll", ForecastResult.department_id.is_(None))
        .order_by(ForecastResult.created_at.desc())
        .limit(6)
        .all()
    )
    fc_map = {}
    for f in forecasts:
        if f.forecast_month not in fc_map:
            fc_map[f.forecast_month] = {
                "month": f.forecast_month,
                "predicted_myr": round(float(f.predicted_value), 2),
                "lower_myr": round(float(f.lower_bound), 2),
                "upper_myr": round(float(f.upper_bound), 2),
            }

    return {
        "currency": "MYR (RM)",
        "latest_period": period_breakdown(latest),
        "previous_period": period_breakdown(previous),
        "departments_latest_period": dept_rows,
        "open_anomalies_by_risk": {k: int(v) for k, v in anomaly_counts.items()},
        "top_open_anomalies_anonymised": [
            {
                "anomaly_id": a.id,
                "employee_code": a.employee_code,
                "department": a.dept_name,
                "period": a.period_code,
                "type": a.anomaly_type,
                "risk": a.risk_level,
                "score": round(a.anomaly_score, 3),
                "status": a.review_status,
            }
            for a in open_anomalies
        ],
        "forecasts": [fc_map[k] for k in sorted(fc_map.keys())],
    }


def _local_analytics_answer(question: str, ctx: Dict[str, Any]) -> tuple[str, List[str]]:
    """
    Deterministic, clearly labelled Local Analytics Assistant when Gemini API key is not configured.
    Answers directly from live aggregated database context.
    """
    q = question.lower()
    latest = ctx.get("latest_period", {})
    prev = ctx.get("previous_period", {})
    depts = ctx.get("departments_latest_period", [])
    anoms = ctx.get("top_open_anomalies_anonymised", [])
    anom_counts = ctx.get("open_anomalies_by_risk", {})
    forecasts = ctx.get("forecasts", [])

    p_code = latest.get("period_code", "N/A")
    sources = [f"payroll_periods ({p_code})", "payroll_records (aggregated)"]

    # 1. Compare two departments
    if "compare" in q and depts:
        matched = [d for d in depts if d["name"].lower().split()[0] in q or d["code"].lower() in q.split()]
        if len(matched) < 2 and len(depts) >= 2:
            matched = depts[:2]
        a, b = matched[0], matched[1]
        diff = a["gross_myr"] - b["gross_myr"]
        sources.append("departments")
        return (
            f"### Department Payroll Comparison ({p_code})\n\n"
            f"| Metric | {a['name']} | {b['name']} |\n"
            f"|---|---|---|\n"
            f"| Headcount | {a['headcount']} | {b['headcount']} |\n"
            f"| Total Gross | **RM {a['gross_myr']:,.2f}** | **RM {b['gross_myr']:,.2f}** |\n"
            f"| Monthly Budget | RM {a['budget_myr']:,.2f} | RM {b['budget_myr']:,.2f} |\n"
            f"| Overtime Cost | RM {a['overtime_myr']:,.2f} | RM {b['overtime_myr']:,.2f} |\n"
            f"| Avg Basic Salary | RM {a['avg_basic_myr']:,.2f} | RM {b['avg_basic_myr']:,.2f} |\n\n"
            f"**Key Takeaway:** {a['name']} spends **RM {abs(diff):,.2f}** {'more' if diff >= 0 else 'less'} than {b['name']} in {p_code}."
        ), sources

    # 2. Highest department
    if ("highest" in q or "top" in q) and "department" in q and depts:
        top = depts[0]
        total_g = latest.get("gross_myr", 1) or 1
        share = top["gross_myr"] / total_g * 100
        rows_md = "\n".join(
            f"- **{d['name']}**: RM {d['gross_myr']:,.2f} ({d['headcount']} staff, OT: RM {d['overtime_myr']:,.2f})"
            for d in depts[:5]
        )
        sources.append("departments")
        return (
            f"### Highest Payroll Cost Department ({p_code})\n\n"
            f"**{top['name']}** has the highest payroll cost at **RM {top['gross_myr']:,.2f}** "
            f"({share:.1f}% of total payroll across {top['headcount']} employees).\n\n"
            f"**Top 5 Departments:**\n{rows_md}"
        ), sources

    # 3. Why did payroll increase / change
    if "why" in q or "increase" in q or "change" in q or "variance" in q:
        diff_gross = latest.get("gross_myr", 0) - prev.get("gross_myr", 0)
        diff_ot = latest.get("overtime_myr", 0) - prev.get("overtime_myr", 0)
        diff_bonus = latest.get("bonuses_myr", 0) - prev.get("bonuses_myr", 0)
        diff_basic = latest.get("basic_myr", 0) - prev.get("basic_myr", 0)
        pct = (diff_gross / prev["gross_myr"] * 100) if prev.get("gross_myr") else 0.0
        direction = "increased" if diff_gross >= 0 else "decreased"
        return (
            f"### Payroll Variance Analysis ({prev.get('period_code', 'Prev')} → {p_code})\n\n"
            f"Total gross payroll **{direction} by RM {abs(diff_gross):,.2f} ({pct:+.2f}%)**.\n\n"
            f"**Component Drivers:**\n"
            f"- **Basic Salary:** {diff_basic:+,.2f} MYR\n"
            f"- **Overtime Pay:** {diff_ot:+,.2f} MYR\n"
            f"- **Bonuses:** {diff_bonus:+,.2f} MYR\n"
            f"- **Headcount Change:** {latest.get('headcount', 0) - prev.get('headcount', 0):+d} records"
        ), sources

    # 4. Anomalies / investigation
    if "anomal" in q or "investigat" in q or "flag" in q or "risk" in q or "suspicious" in q:
        sources.append("anomaly_records (anonymised)")
        total_open = sum(anom_counts.values())
        items_md = "\n".join(
            f"- **{a['employee_code']}** ({a['department']}, {a['period']}) — `{a['anomaly_type']}` | Risk: **{a['risk']}** (score {a['score']:.2f})"
            for a in anoms[:6]
        )
        return (
            f"### Payroll Records Requiring Investigation\n\n"
            f"There are currently **{total_open} open/active anomalies** "
            f"(Critical: {anom_counts.get('Critical', 0)}, High: {anom_counts.get('High', 0)}, "
            f"Medium: {anom_counts.get('Medium', 0)}, Low: {anom_counts.get('Low', 0)}).\n\n"
            f"**Highest Priority Flagged Records (Anonymised IDs):**\n{items_md}\n\n"
            f"*Note: Anomaly scores indicate statistical or rule-based deviations requiring human verification, not confirmed fraud.*"
        ), sources

    # 5. Forecast / predicted next month
    if "predict" in q or "forecast" in q or "next month" in q or "future" in q:
        sources.append("forecast_results")
        if not forecasts:
            return "No forecast results are stored yet. Run the Payroll Forecasting model to generate predictions.", sources
        nxt = forecasts[0]
        rows_md = "\n".join(
            f"- **{f['month']}**: RM {f['predicted_myr']:,.2f} (95% CI: RM {f['lower_myr']:,.0f} – RM {f['upper_myr']:,.0f})"
            for f in forecasts[:6]
        )
        return (
            f"### Payroll Cost Forecast\n\n"
            f"Predicted total payroll for **{nxt['month']}** is **RM {nxt['predicted_myr']:,.2f}** "
            f"(95% prediction interval: RM {nxt['lower_myr']:,.2f} – RM {nxt['upper_myr']:,.2f}).\n\n"
            f"**Upcoming Forecast Horizon:**\n{rows_md}"
        ), sources

    # 6. Default / Total payroll & monthly summary
    sources.extend(["departments", "anomaly_records (anonymised)"])
    top_dept = depts[0]["name"] if depts else "N/A"
    return (
        f"### Payroll Performance Summary — {p_code}\n\n"
        f"- **Total Gross Payroll:** RM {latest.get('gross_myr', 0):,.2f}\n"
        f"- **Total Net Payroll:** RM {latest.get('net_myr', 0):,.2f}\n"
        f"- **Total Overtime Pay:** RM {latest.get('overtime_myr', 0):,.2f}\n"
        f"- **Total Bonuses:** RM {latest.get('bonuses_myr', 0):,.2f}\n"
        f"- **Processed Records:** {latest.get('headcount', 0)} (Status: `{latest.get('status', 'N/A')}`)\n"
        f"- **Largest Cost Centre:** {top_dept}\n"
        f"- **Open Anomalies:** {sum(anom_counts.values())} (Critical: {anom_counts.get('Critical', 0)}, High: {anom_counts.get('High', 0)})"
    ), sources


@router.get("/suggested-questions")
def get_suggested_questions(
    current_user: User = Depends(require_roles("admin", "payroll_officer", "data_analyst")),
):
    return {
        "mode": "gemini" if bool(settings.GEMINI_API_KEY) else "local_analytics",
        "model": settings.GEMINI_MODEL if settings.GEMINI_API_KEY else "Local Analytics Engine (No External API Key)",
        "questions": SUGGESTED_QUESTIONS,
    }


@router.post("/chat")
def chat_with_assistant(
    payload: AssistantQueryRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin", "payroll_officer", "data_analyst")),
    db: Session = Depends(get_db),
):
    ctx = _gather_anonymised_payroll_context(db)
    mode = "local_analytics"
    model_used = "Local Analytics Assistant"
    sources = ["payroll_periods", "payroll_records (aggregated)", "departments", "anomaly_records (anonymised)", "forecast_results"]

    answer_text = ""
    if settings.GEMINI_API_KEY:
        try:
            from google import genai

            client = genai.Client(api_key=settings.GEMINI_API_KEY)
            system_prompt = (
                "You are PayLens AI, an enterprise payroll analytics assistant for Malaysian payroll operations (MYR / RM). "
                "Answer ONLY using the provided anonymised, aggregated JSON payroll statistics. "
                "Never invent figures, never claim anomaly flags are confirmed fraud, and format answers clearly in Markdown."
            )
            prompt = (
                f"Aggregated Payroll Context (strictly anonymised, zero PII):\n"
                f"```json\n{json.dumps(ctx, indent=2)}\n```\n\n"
                f"User Question: {payload.question}"
            )
            interaction = client.interactions.create(
                model=settings.GEMINI_MODEL,
                system_instruction=system_prompt,
                input=prompt,
                store=False,
            )
            if interaction.output_text:
                answer_text = interaction.output_text
                mode = "gemini"
                model_used = settings.GEMINI_MODEL
        except Exception:
            answer_text = ""

    if not answer_text:
        answer_text, sources = _local_analytics_answer(payload.question, ctx)
        mode = "local_analytics"
        model_used = "Local Analytics Assistant (Offline Fallback)"

    log_audit(
        db,
        action="AI_ASSISTANT_QUERY",
        resource_type="ai_assistant",
        resource_id=mode,
        user=current_user,
        details={"mode": mode, "question_length": len(payload.question)},
        ip_address=get_client_ip(request),
    )

    return {
        "answer": answer_text,
        "mode": mode,
        "model_used": model_used,
        "sources": sources,
        "privacy_notice": "Only aggregated and anonymised payroll metrics are analysed. No personal names, bank details, or ID numbers are sent externally.",
    }
