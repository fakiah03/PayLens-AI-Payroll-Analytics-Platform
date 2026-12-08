"""
PayLens AI — Time-Series Payroll Forecasting Engine
Uses chronological train-test splitting (no data leakage) to compare a Seasonal
Ridge Regression model against a Naive Last-Period Baseline.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.models.models import (
    Department,
    Employee,
    ForecastResult,
    ModelRun,
    PayrollPeriod,
    PayrollRecord,
)
from backend.app.services.payroll_calc import money

FORECAST_MODEL_VERSION = "1.0.0-seasonal-ridge"
MIN_HISTORY_MONTHS = 6


def _add_months(year: int, month: int, delta: int) -> Tuple[int, int]:
    total = year * 12 + (month - 1) + delta
    return total // 12, (total % 12) + 1


def _build_time_features(t_indices: np.ndarray, months: np.ndarray) -> np.ndarray:
    sin_m = np.sin(2.0 * np.pi * months / 12.0)
    cos_m = np.cos(2.0 * np.pi * months / 12.0)
    is_dec = (months == 12).astype(float)
    is_apr = (months == 4).astype(float)
    return np.column_stack([t_indices, sin_m, cos_m, is_dec, is_apr])


def _fetch_monthly_series(
    db: Session,
    target_metric: str = "total_payroll",
    department_id: Optional[int] = None,
) -> pd.DataFrame:
    q = (
        db.query(
            PayrollPeriod.year,
            PayrollPeriod.month,
            PayrollPeriod.period_code,
            func.sum(PayrollRecord.gross_salary).label("total_gross"),
            func.sum(PayrollRecord.overtime_pay).label("total_overtime"),
            func.sum(PayrollRecord.bonuses).label("total_bonuses"),
            func.sum(PayrollRecord.net_salary).label("total_net"),
            func.sum(PayrollRecord.statutory_deductions).label("total_statutory"),
        )
        .join(PayrollRecord, PayrollRecord.payroll_period_id == PayrollPeriod.id)
        .join(Employee, Employee.id == PayrollRecord.employee_id)
        .filter(PayrollPeriod.status != "Draft")
    )
    if department_id is not None:
        q = q.filter(Employee.department_id == department_id)

    rows = (
        q.group_by(PayrollPeriod.year, PayrollPeriod.month, PayrollPeriod.period_code)
        .order_by(PayrollPeriod.year.asc(), PayrollPeriod.month.asc())
        .all()
    )
    if not rows:
        return pd.DataFrame()

    data = []
    for r in rows:
        gross = float(r.total_gross or 0)
        ot = float(r.total_overtime or 0)
        bonus = float(r.total_bonuses or 0)
        # Employer workforce cost includes gross + ~14% estimated employer EPF/SOCSO/EIS
        workforce = gross * 1.14
        if target_metric in ("total_payroll", "department_payroll"):
            val = gross
        elif target_metric == "overtime":
            val = ot
        elif target_metric == "bonuses":
            val = bonus
        elif target_metric == "workforce_cost":
            val = workforce
        else:
            val = gross

        data.append({
            "year": int(r.year),
            "month": int(r.month),
            "period_code": r.period_code,
            "value": round(val, 2),
        })
    return pd.DataFrame(data)


def run_payroll_forecast(
    db: Session,
    target_metric: str = "total_payroll",
    horizon_months: int = 6,
    department_id: Optional[int] = None,
    triggered_by: Optional[int] = None,
    persist: bool = True,
) -> Dict[str, Any]:
    """
    Chronological train-test split forecasting using Seasonal Ridge Regression vs Naive Baseline.
    """
    horizon_months = max(1, min(int(horizon_months), 12))
    df = _fetch_monthly_series(db, target_metric=target_metric, department_id=department_id)

    if df.empty:
        return {
            "warning": "No historical payroll data available for forecasting.",
            "historical": [],
            "forecast": [],
            "metrics": {},
        }

    n = len(df)
    warning = None
    if n < MIN_HISTORY_MONTHS:
        warning = (
            f"Insufficient historical data ({n} months). At least {MIN_HISTORY_MONTHS} months "
            "are recommended for reliable seasonal forecasting; results carry elevated uncertainty."
        )

    t_all = np.arange(n, dtype=float)
    m_all = df["month"].values.astype(float)
    y_all = df["value"].values.astype(float)
    X_all = _build_time_features(t_all, m_all)

    # Chronological train-test split (hold out last ~20%, min 2, max 4 months when n >= 6)
    if n >= 6:
        test_size = min(4, max(2, n // 5))
        split_idx = n - test_size
        X_train, X_test = X_all[:split_idx], X_all[split_idx:]
        y_train, y_test = y_all[:split_idx], y_all[split_idx:]

        eval_model = Ridge(alpha=0.05)
        eval_model.fit(X_train, y_train)
        y_pred_test = np.clip(eval_model.predict(X_test), 0.0, None)

        # Naive baseline: predict previous month's value
        y_naive_test = y_all[split_idx - 1 : n - 1]

        mae = float(mean_absolute_error(y_test, y_pred_test))
        rmse = float(root_mean_squared_error(y_test, y_pred_test))
        safe_y = np.where(y_test == 0, 1.0, y_test)
        mape = float(np.mean(np.abs((y_test - y_pred_test) / safe_y)) * 100.0)
        accuracy = max(0.0, min(100.0, 100.0 - mape))

        baseline_mae = float(mean_absolute_error(y_test, y_naive_test))
        baseline_rmse = float(root_mean_squared_error(y_test, y_naive_test))
        baseline_mape = float(np.mean(np.abs((y_test - y_naive_test) / safe_y)) * 100.0)
        baseline_accuracy = max(0.0, min(100.0, 100.0 - baseline_mape))
        residual_std = float(np.std(y_test - y_pred_test)) if len(y_test) > 1 else mae
    else:
        split_idx = n
        mae = rmse = mape = baseline_mae = baseline_rmse = baseline_mape = 0.0
        accuracy = baseline_accuracy = 0.0
        residual_std = float(np.std(y_all)) if n > 1 else float(y_all[0] * 0.1)

    # Fit final model on all available chronological history
    final_model = Ridge(alpha=0.05)
    final_model.fit(X_all, y_all)
    in_sample_pred = np.clip(final_model.predict(X_all), 0.0, None)
    if residual_std <= 0:
        residual_std = max(float(np.std(y_all - in_sample_pred)), float(np.mean(y_all) * 0.03))

    # Generate future horizon forecasts
    last_year = int(df.iloc[-1]["year"])
    last_month = int(df.iloc[-1]["month"])
    last_actual = float(y_all[-1])

    forecast_points: List[Dict[str, Any]] = []
    for step in range(1, horizon_months + 1):
        fy, fm = _add_months(last_year, last_month, step)
        fcode = f"{fy:04d}-{fm:02d}"
        X_fut = _build_time_features(np.array([float(n - 1 + step)]), np.array([float(fm)]))
        pred = max(0.0, float(final_model.predict(X_fut)[0]))
        margin = 1.96 * residual_std * math.sqrt(1.0 + 0.12 * step)
        lower = max(0.0, pred - margin)
        upper = pred + margin
        forecast_points.append({
            "period_code": fcode,
            "predicted": round(pred, 2),
            "lower_bound": round(lower, 2),
            "upper_bound": round(upper, 2),
            "baseline": round(last_actual, 2),
        })

    historical_points = [
        {
            "period_code": df.iloc[i]["period_code"],
            "actual": round(float(y_all[i]), 2),
            "fitted": round(float(in_sample_pred[i]), 2),
            "split": "train" if i < split_idx else "test",
        }
        for i in range(n)
    ]

    metrics = {
        "train_months": int(split_idx),
        "test_months": int(n - split_idx),
        "mae": round(mae, 2),
        "rmse": round(rmse, 2),
        "mape": round(mape, 2),
        "forecast_accuracy_pct": round(accuracy, 2),
        "baseline_mae": round(baseline_mae, 2),
        "baseline_rmse": round(baseline_rmse, 2),
        "baseline_accuracy_pct": round(baseline_accuracy, 2),
        "improvement_over_baseline_pct": round(
            ((baseline_mae - mae) / baseline_mae * 100.0) if baseline_mae > 0 else 0.0,
            2,
        ),
    }

    model_run_id = None
    if persist:
        run = ModelRun(
            model_type="forecasting",
            model_name="Seasonal Ridge Regression vs Naive Baseline",
            model_version=FORECAST_MODEL_VERSION,
            trained_at=datetime.now(timezone.utc),
            dataset_size=n,
            parameters_json=json.dumps({
                "target_metric": target_metric,
                "horizon_months": horizon_months,
                "department_id": department_id,
                "alpha": 1.0,
                "split_method": "chronological",
            }),
            metrics_json=json.dumps(metrics),
            status="Completed",
            triggered_by=triggered_by,
        )
        db.add(run)
        db.flush()
        model_run_id = run.id

        for fp in forecast_points:
            db.add(
                ForecastResult(
                    model_run_id=model_run_id,
                    target_metric=target_metric,
                    department_id=department_id,
                    forecast_month=fp["period_code"],
                    horizon_months=horizon_months,
                    predicted_value=money(fp["predicted"]),
                    lower_bound=money(fp["lower_bound"]),
                    upper_bound=money(fp["upper_bound"]),
                    baseline_value=money(fp["baseline"]),
                )
            )
        db.commit()

    return {
        "model_run_id": model_run_id,
        "model_version": FORECAST_MODEL_VERSION,
        "target_metric": target_metric,
        "department_id": department_id,
        "horizon_months": horizon_months,
        "warning": warning,
        "historical": historical_points,
        "forecast": forecast_points,
        "metrics": metrics,
    }
