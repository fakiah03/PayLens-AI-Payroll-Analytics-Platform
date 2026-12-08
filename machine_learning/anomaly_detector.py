"""
PayLens AI — Hybrid Payroll Anomaly Detection Engine
Combines Scikit-learn Isolation Forest with deterministic payroll integrity rules.
Ground-truth synthetic labels are NEVER passed as model input features and are
only loaded inside `evaluate_against_ground_truth` for post-hoc evaluation.
"""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score
from sklearn.preprocessing import StandardScaler
from sqlalchemy.orm import Session

from backend.app.models.models import (
    AnomalyRecord,
    Department,
    Employee,
    ModelRun,
    PayrollPeriod,
    PayrollRecord,
)
from datasets.generate_dataset import DATASETS_DIR

MODEL_VERSION = "1.0.0-iforest-hybrid"
FEATURE_COLUMNS = [
    "basic_salary_ratio",
    "overtime_hours",
    "overtime_to_basic_ratio",
    "bonus_to_basic_ratio",
    "statutory_to_gross_ratio",
    "net_to_gross_ratio",
    "other_ded_to_gross_ratio",
    "dept_gross_zscore",
]


def _build_feature_dataframe(db: Session, period_id: Optional[int] = None) -> pd.DataFrame:
    query = (
        db.query(
            PayrollRecord.id.label("record_id"),
            PayrollRecord.payroll_period_id,
            PayrollPeriod.period_code,
            PayrollPeriod.month,
            PayrollRecord.employee_id,
            Employee.employee_code,
            Employee.department_id,
            Department.code.label("department_code"),
            Department.name.label("department_name"),
            PayrollRecord.payment_sequence,
            PayrollRecord.basic_salary,
            PayrollRecord.overtime_hours,
            PayrollRecord.overtime_pay,
            PayrollRecord.allowances,
            PayrollRecord.bonuses,
            PayrollRecord.unpaid_leave_deduction,
            PayrollRecord.other_deductions,
            PayrollRecord.statutory_deductions,
            PayrollRecord.gross_salary,
            PayrollRecord.net_salary,
        )
        .join(PayrollPeriod, PayrollPeriod.id == PayrollRecord.payroll_period_id)
        .join(Employee, Employee.id == PayrollRecord.employee_id)
        .join(Department, Department.id == Employee.department_id)
    )
    rows = query.all()
    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame([dict(r._mapping) for r in rows])
    numeric_cols = [
        "basic_salary", "overtime_hours", "overtime_pay", "allowances",
        "bonuses", "unpaid_leave_deduction", "other_deductions",
        "statutory_deductions", "gross_salary", "net_salary",
    ]
    for col in numeric_cols:
        df[col] = df[col].astype(float)

    # Employee historical median basic salary (robust against a single jump)
    emp_median_basic = df.groupby("employee_id")["basic_salary"].transform("median").clip(lower=1.0)
    df["emp_median_basic"] = emp_median_basic
    df["basic_salary_ratio"] = df["basic_salary"] / emp_median_basic

    safe_basic = df["basic_salary"].clip(lower=1.0)
    safe_gross = df["gross_salary"].clip(lower=1.0)

    df["overtime_to_basic_ratio"] = df["overtime_pay"] / safe_basic
    df["bonus_to_basic_ratio"] = df["bonuses"] / safe_basic
    df["statutory_to_gross_ratio"] = df["statutory_deductions"] / safe_gross
    df["net_to_gross_ratio"] = df["net_salary"] / safe_gross
    df["other_ded_to_gross_ratio"] = df["other_deductions"] / safe_gross

    # Department baselines
    dept_gross_mean = df.groupby("department_id")["gross_salary"].transform("mean")
    dept_gross_std = df.groupby("department_id")["gross_salary"].transform("std").fillna(1.0).clip(lower=1.0)
    df["dept_gross_mean"] = dept_gross_mean
    df["dept_gross_zscore"] = (df["gross_salary"] - dept_gross_mean) / dept_gross_std
    df["dept_ot_mean"] = df.groupby("department_id")["overtime_hours"].transform("mean")

    # Duplicate count within same period + employee
    df["dup_count"] = df.groupby(["payroll_period_id", "employee_id"])["record_id"].transform("count")

    if period_id is not None:
        df["in_target_period"] = df["payroll_period_id"] == period_id
    else:
        df["in_target_period"] = True

    return df


def _evaluate_deterministic_rules(row: pd.Series) -> List[Tuple[str, str, float, str, Dict[str, Any]]]:
    """
    Returns list of (anomaly_type, explanation, rule_severity_score, recommended_action, feature_detail)
    """
    hits = []

    if int(row["payment_sequence"]) > 1 or int(row["dup_count"]) > 1:
        if int(row["payment_sequence"]) > 1:
            hits.append((
                "Duplicate Salary Payment",
                f"Detected duplicate payroll record (sequence #{int(row['payment_sequence'])}) for employee {row['employee_code']} in period {row['period_code']}.",
                0.98,
                "Verify bank disbursement batch and void duplicate entry before payment release.",
                {"feature": "payment_sequence", "value": int(row["payment_sequence"]), "baseline": 1, "deviation": "Duplicate entry"},
            ))

    if row["net_salary"] < 0:
        hits.append((
            "Negative Net Salary",
            f"Net salary is negative (RM {row['net_salary']:,.2f}) due to total deductions exceeding gross pay (RM {row['gross_salary']:,.2f}).",
            0.96,
            "Audit other deductions and unpaid leave entries with HR and Payroll Officer before approval.",
            {"feature": "net_salary", "value": round(row["net_salary"], 2), "baseline": ">= 0.00", "deviation": f"RM {row['net_salary']:,.2f}"},
        ))

    if row["gross_salary"] >= 1500.0 and row["statutory_deductions"] == 0.0:
        hits.append((
            "Missing Statutory Deductions",
            f"Statutory deductions (EPF/SOCSO/EIS/PCB) are RM 0.00 despite gross salary of RM {row['gross_salary']:,.2f}.",
            0.91,
            "Verify statutory exemption status or re-run statutory deduction calculation.",
            {"feature": "statutory_to_gross_ratio", "value": 0.0, "baseline": 0.13, "deviation": "-100%"},
        ))

    if row["overtime_hours"] >= 45.0:
        dept_avg = max(row["dept_ot_mean"], 0.5)
        mult = row["overtime_hours"] / dept_avg
        hits.append((
            "Abnormal Overtime",
            f"Logged {row['overtime_hours']:.1f} overtime hours (RM {row['overtime_pay']:,.2f}), which is {mult:.1f}x the {row['department_name']} department average ({dept_avg:.1f} hrs).",
            0.86 if row["overtime_hours"] >= 70 else 0.74,
            "Cross-check approved timesheets and supervisor overtime authorisation.",
            {"feature": "overtime_hours", "value": round(row["overtime_hours"], 2), "baseline": round(dept_avg, 2), "deviation": f"{mult:.1f}x dept avg"},
        ))

    if row["basic_salary_ratio"] >= 1.45 or row["basic_salary_ratio"] <= 0.55:
        pct = (row["basic_salary_ratio"] - 1.0) * 100
        hits.append((
            "Unexpected Salary Change",
            f"Basic salary RM {row['basic_salary']:,.2f} deviates by {pct:+.1f}% from employee's historical median (RM {row['emp_median_basic']:,.2f}).",
            0.88,
            "Confirm promotion, salary revision letter, or data-entry error with HR.",
            {"feature": "basic_salary_ratio", "value": round(row["basic_salary"], 2), "baseline": round(row["emp_median_basic"], 2), "deviation": f"{pct:+.1f}%"},
        ))

    bonus_thresh = 1.60 if int(row["month"]) == 12 else 1.25
    if row["bonus_to_basic_ratio"] >= bonus_thresh and row["bonuses"] >= 2000.0:
        hits.append((
            "Abnormal Bonus Payment",
            f"Bonus of RM {row['bonuses']:,.2f} equals {row['bonus_to_basic_ratio']*100:.0f}% of basic salary outside standard seasonal bonus range.",
            0.84,
            "Verify bonus approval memo and compensation committee sign-off.",
            {"feature": "bonus_to_basic_ratio", "value": round(row["bonuses"], 2), "baseline": f"< {int(bonus_thresh*100)}% basic", "deviation": f"{row['bonus_to_basic_ratio']*100:.0f}% of basic"},
        ))

    return hits


def _risk_from_score(score: float) -> str:
    if score >= 0.90:
        return "Critical"
    if score >= 0.75:
        return "High"
    if score >= 0.58:
        return "Medium"
    return "Low"


def run_anomaly_detection(
    db: Session,
    period_id: Optional[int] = None,
    triggered_by: Optional[int] = None,
    contamination: float = 0.018,
    persist: bool = True,
) -> Dict[str, Any]:
    """
    Runs Isolation Forest + deterministic payroll rules across payroll records.
    If `period_id` is given, fits on full historical corpus and flags anomalies for that period.
    If `period_id` is None, flags anomalies across all records and evaluates against synthetic ground truth if present.
    """
    df = _build_feature_dataframe(db, period_id=period_id)
    if df.empty:
        return {"flagged_count": 0, "dataset_size": 0, "model_run_id": None, "metrics": {}}

    X = df[FEATURE_COLUMNS].replace([np.inf, -np.inf], 0.0).fillna(0.0).values
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    clf = IsolationForest(
        n_estimators=150,
        contamination=contamination,
        random_state=42,
        n_jobs=1,
    )
    clf.fit(X_scaled)

    # decision_function: lower (more negative) = more anomalous
    raw_scores = -clf.decision_function(X_scaled)
    min_s, max_s = float(raw_scores.min()), float(raw_scores.max())
    denom = (max_s - min_s) if (max_s - min_s) > 1e-9 else 1.0
    norm_scores = (raw_scores - min_s) / denom
    iso_preds = clf.predict(X_scaled)  # -1 = anomaly, 1 = normal

    df["iso_score"] = norm_scores
    df["iso_flag"] = iso_preds == -1

    flagged_rows = []
    predicted_flags = np.zeros(len(df), dtype=int)

    for idx, row in df.iterrows():
        rule_hits = _evaluate_deterministic_rules(row)
        iso_score = float(row["iso_score"])
        is_iso_strong = bool(row["iso_flag"]) and iso_score >= 0.62

        if rule_hits:
            predicted_flags[idx] = 1
            primary = max(rule_hits, key=lambda h: h[2])
            combined_score = min(0.99, round(max(primary[2], 0.65 * primary[2] + 0.35 * iso_score), 4))
            contrib = [h[4] for h in rule_hits]
            contrib.append({
                "feature": "isolation_forest_score",
                "value": round(iso_score, 3),
                "baseline": "< 0.62",
                "deviation": "ML outlier" if row["iso_flag"] else "Within ML cluster",
            })
            explanation = (
                f"{primary[1]} (Isolation Forest anomaly score: {iso_score:.2f}. "
                "Flagged for review only — does not confirm misconduct.)"
            )
            anomaly_type = primary[0]
            rec_action = primary[3]
        elif is_iso_strong:
            predicted_flags[idx] = 1
            combined_score = round(iso_score, 4)
            # Explain top deviating feature
            z_ot = abs(row["overtime_hours"] - row["dept_ot_mean"])
            anomaly_type = "Statistical Payroll Outlier"
            explanation = (
                f"Multi-feature Isolation Forest outlier (score {iso_score:.2f}). "
                f"Gross RM {row['gross_salary']:,.2f} (dept z-score {row['dept_gross_zscore']:+.2f}), "
                f"OT {row['overtime_hours']:.1f} hrs, Bonus RM {row['bonuses']:,.2f}. "
                "Requires payroll verification — not confirmation of fraud."
            )
            contrib = [
                {"feature": "dept_gross_zscore", "value": round(row["dept_gross_zscore"], 2), "baseline": "[-2.0, +2.0]", "deviation": f"{row['dept_gross_zscore']:+.2f}σ"},
                {"feature": "overtime_hours", "value": round(row["overtime_hours"], 2), "baseline": round(row["dept_ot_mean"], 2), "deviation": f"{z_ot:+.1f} hrs"},
                {"feature": "bonus_to_basic_ratio", "value": round(row["bonus_to_basic_ratio"], 2), "baseline": "< 0.75", "deviation": f"{row['bonus_to_basic_ratio']*100:.0f}%"},
            ]
            rec_action = "Review payroll breakdown against approved HR compensation changes."
        else:
            continue

        if row["in_target_period"]:
            flagged_rows.append({
                "payroll_record_id": int(row["record_id"]),
                "payroll_period_id": int(row["payroll_period_id"]),
                "employee_id": int(row["employee_id"]),
                "anomaly_type": anomaly_type,
                "anomaly_score": combined_score,
                "risk_level": _risk_from_score(combined_score),
                "explanation": explanation,
                "contributing_features_json": json.dumps(contrib),
                "recommended_action": rec_action,
            })

    # Post-hoc evaluation against separate synthetic ground truth (if present and full run)
    eval_metrics = evaluate_against_ground_truth(df, predicted_flags)

    model_run_id = None
    if persist:
        run = ModelRun(
            model_type="anomaly_detection",
            model_name="IsolationForest + Deterministic Rules",
            model_version=MODEL_VERSION,
            trained_at=datetime.now(timezone.utc),
            dataset_size=len(df),
            parameters_json=json.dumps({
                "n_estimators": 150,
                "contamination": contamination,
                "random_state": 42,
                "features": FEATURE_COLUMNS,
                "period_scope": period_id or "all",
            }),
            metrics_json=json.dumps(eval_metrics),
            status="Completed",
            triggered_by=triggered_by,
        )
        db.add(run)
        db.flush()
        model_run_id = run.id

        # Avoid duplicating open anomaly records for the same payroll_record_id
        existing_q = db.query(AnomalyRecord.payroll_record_id)
        if period_id is not None:
            existing_q = existing_q.filter(AnomalyRecord.payroll_period_id == period_id)
        existing_record_ids = {r[0] for r in existing_q.all()}

        new_anomalies = []
        for item in flagged_rows:
            if item["payroll_record_id"] in existing_record_ids:
                continue
            new_anomalies.append(
                AnomalyRecord(
                    payroll_record_id=item["payroll_record_id"],
                    payroll_period_id=item["payroll_period_id"],
                    employee_id=item["employee_id"],
                    model_run_id=model_run_id,
                    anomaly_type=item["anomaly_type"],
                    anomaly_score=item["anomaly_score"],
                    risk_level=item["risk_level"],
                    explanation=item["explanation"],
                    contributing_features_json=item["contributing_features_json"],
                    recommended_action=item["recommended_action"],
                    review_status="Open",
                )
            )
        if new_anomalies:
            db.bulk_save_objects(new_anomalies)
        db.commit()

    return {
        "model_run_id": model_run_id,
        "model_version": MODEL_VERSION,
        "dataset_size": len(df),
        "flagged_count": len(flagged_rows),
        "metrics": eval_metrics,
    }


def evaluate_against_ground_truth(
    df: pd.DataFrame,
    predicted_flags: np.ndarray,
    ground_truth_path: Path = DATASETS_DIR / "anomaly_ground_truth.csv",
) -> Dict[str, Any]:
    """
    Evaluates anomaly detector predictions against the strictly separated synthetic ground-truth CSV.
    """
    if not ground_truth_path.exists() or df.empty:
        return {"evaluated": False}

    gt_map: Dict[Tuple[str, str, int], str] = {}
    with ground_truth_path.open("r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            key = (r["period_code"], r["employee_code"], int(r["payment_sequence"]))
            gt_map[key] = r["anomaly_type"]

    y_true = np.array([
        1 if (row["period_code"], row["employee_code"], int(row["payment_sequence"])) in gt_map else 0
        for _, row in df.iterrows()
    ])
    y_pred = predicted_flags.astype(int)

    if y_true.sum() == 0:
        return {"evaluated": False}

    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    precision = float(precision_score(y_true, y_pred, zero_division=0))
    recall = float(recall_score(y_true, y_pred, zero_division=0))
    f1 = float(f1_score(y_true, y_pred, zero_division=0))
    fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0

    # Per-injected-type recall
    per_type: Dict[str, Dict[str, int | float]] = {}
    for idx, row in df.iterrows():
        key = (row["period_code"], row["employee_code"], int(row["payment_sequence"]))
        if key in gt_map:
            atype = gt_map[key]
            if atype not in per_type:
                per_type[atype] = {"total": 0, "detected": 0, "recall": 0.0}
            per_type[atype]["total"] = int(per_type[atype]["total"]) + 1
            if y_pred[idx] == 1:
                per_type[atype]["detected"] = int(per_type[atype]["detected"]) + 1
    for atype, stats in per_type.items():
        stats["recall"] = round(int(stats["detected"]) / max(int(stats["total"]), 1), 4)

    return {
        "evaluated": True,
        "dataset_size": int(len(df)),
        "true_anomalies": int(y_true.sum()),
        "predicted_anomalies": int(y_pred.sum()),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1, 4),
        "false_positive_rate": round(fpr, 4),
        "confusion_matrix": {
            "tp": int(tp),
            "fp": int(fp),
            "tn": int(tn),
            "fn": int(fn),
        },
        "per_type_recall": per_type,
    }
