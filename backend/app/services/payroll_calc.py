from decimal import Decimal, ROUND_HALF_UP
from datetime import date
from typing import Dict, Any, List, Tuple


TWO_PLACES = Decimal("0.01")


def money(value: Decimal | int | float | str) -> Decimal:
    return Decimal(str(value)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


DEFAULT_STATUTORY_RULES: Dict[str, Any] = {
    "effective_date": "2025-01-01",
    "is_demo_estimate": True,
    "disclaimer": (
        "Configurable demonstration estimates for Malaysian statutory payroll components "
        "(EPF/KWSP, SOCSO/PERKESO, EIS/SIP, PCB). Verify against official statutory schedules before production use."
    ),
    "epf": {
        "component_name": "EPF / KWSP (Demo Estimate)",
        "employee_rate": "0.11",
        "employer_rate_low": "0.13",
        "employer_rate_standard": "0.12",
        "employer_threshold": "5000.00",
    },
    "socso": {
        "component_name": "SOCSO / PERKESO (Demo Estimate)",
        "employee_rate": "0.005",
        "employer_rate": "0.0175",
        "wage_ceiling": "6000.00",
    },
    "eis": {
        "component_name": "EIS / SIP (Demo Estimate)",
        "employee_rate": "0.002",
        "employer_rate": "0.002",
        "wage_ceiling": "6000.00",
    },
    "pcb": {
        "component_name": "PCB / Monthly Tax Deduction (Demo Estimate)",
        "brackets": [
            {"up_to": "3500.00", "rate": "0.00"},
            {"up_to": "5000.00", "rate": "0.02"},
            {"up_to": "8000.00", "rate": "0.06"},
            {"up_to": "12000.00", "rate": "0.11"},
            {"up_to": "9999999.00", "rate": "0.16"},
        ],
    },
}


def compute_payroll_components(
    basic_salary: Decimal,
    allowances: Decimal = Decimal("0.00"),
    overtime_hours: Decimal = Decimal("0.00"),
    bonuses: Decimal = Decimal("0.00"),
    unpaid_leave_days: Decimal = Decimal("0.00"),
    other_deductions: Decimal = Decimal("0.00"),
    rules: Dict[str, Any] | None = None,
    overtime_pay_override: Decimal | None = None,
    skip_statutory: bool = False,
) -> Tuple[Dict[str, Decimal], List[Dict[str, Any]]]:
    """
    Decimal-based payroll calculation engine.
    Returns (summary_totals_dict, list_of_deduction_line_items).
    All statutory contributions are configurable, effective-dated, and explicitly flagged as demo estimates.
    """
    cfg = rules or DEFAULT_STATUTORY_RULES
    eff_date = date.fromisoformat(cfg.get("effective_date", "2025-01-01"))
    is_demo = bool(cfg.get("is_demo_estimate", True))
    disclaimer = cfg.get("disclaimer", "Demonstration estimate")

    basic = money(basic_salary)
    allow = money(allowances)
    ot_hrs = money(overtime_hours)
    bonus = money(bonuses)
    ul_days = money(unpaid_leave_days)
    other_ded = money(other_deductions)

    # Hourly rate based on 26 working days * 8 hours = 208 hrs/month, 1.5x OT multiplier
    if overtime_pay_override is not None:
        ot_pay = money(overtime_pay_override)
    else:
        hourly_rate = basic / Decimal("208")
        ot_pay = money(hourly_rate * Decimal("1.5") * ot_hrs)

    # Daily rate based on 26 working days/month
    unpaid_ded = money((basic / Decimal("26")) * ul_days) if ul_days > Decimal("0") else Decimal("0.00")

    gross = money(basic + allow + ot_pay + bonus)
    deduction_items: List[Dict[str, Any]] = []

    if unpaid_ded > Decimal("0.00"):
        deduction_items.append({
            "component_code": "UNPAID_LEAVE",
            "component_name": f"Unpaid Leave ({ul_days} days)",
            "employee_amount": unpaid_ded,
            "employer_amount": Decimal("0.00"),
            "rate_applied": Decimal("0.0000"),
            "effective_date": eff_date,
            "is_demo_estimate": False,
            "notes": "Calculated at basic_salary / 26 working days",
        })

    if other_ded > Decimal("0.00"):
        deduction_items.append({
            "component_code": "OTHER",
            "component_name": "Other Deductions",
            "employee_amount": other_ded,
            "employer_amount": Decimal("0.00"),
            "rate_applied": Decimal("0.0000"),
            "effective_date": eff_date,
            "is_demo_estimate": False,
            "notes": "Authorized payroll deduction",
        })

    statutory_total = Decimal("0.00")
    if not skip_statutory:
        # EPF / KWSP
        epf_cfg = cfg["epf"]
        epf_emp_rate = Decimal(str(epf_cfg["employee_rate"]))
        epf_er_rate = (
            Decimal(str(epf_cfg["employer_rate_low"]))
            if basic <= Decimal(str(epf_cfg["employer_threshold"]))
            else Decimal(str(epf_cfg["employer_rate_standard"]))
        )
        epf_base = max(Decimal("0.00"), gross - unpaid_ded)
        epf_emp = money(epf_base * epf_emp_rate)
        epf_er = money(epf_base * epf_er_rate)
        deduction_items.append({
            "component_code": "EPF",
            "component_name": epf_cfg["component_name"],
            "employee_amount": epf_emp,
            "employer_amount": epf_er,
            "rate_applied": epf_emp_rate,
            "effective_date": eff_date,
            "is_demo_estimate": is_demo,
            "notes": disclaimer,
        })

        # SOCSO / PERKESO
        socso_cfg = cfg["socso"]
        socso_emp_rate = Decimal(str(socso_cfg["employee_rate"]))
        socso_er_rate = Decimal(str(socso_cfg["employer_rate"]))
        socso_cap = min(max(Decimal("0.00"), gross - unpaid_ded), Decimal(str(socso_cfg["wage_ceiling"])))
        socso_emp = money(socso_cap * socso_emp_rate)
        socso_er = money(socso_cap * socso_er_rate)
        deduction_items.append({
            "component_code": "SOCSO",
            "component_name": socso_cfg["component_name"],
            "employee_amount": socso_emp,
            "employer_amount": socso_er,
            "rate_applied": socso_emp_rate,
            "effective_date": eff_date,
            "is_demo_estimate": is_demo,
            "notes": disclaimer,
        })

        # EIS / SIP
        eis_cfg = cfg["eis"]
        eis_emp_rate = Decimal(str(eis_cfg["employee_rate"]))
        eis_er_rate = Decimal(str(eis_cfg["employer_rate"]))
        eis_cap = min(max(Decimal("0.00"), gross - unpaid_ded), Decimal(str(eis_cfg["wage_ceiling"])))
        eis_emp = money(eis_cap * eis_emp_rate)
        eis_er = money(eis_cap * eis_er_rate)
        deduction_items.append({
            "component_code": "EIS",
            "component_name": eis_cfg["component_name"],
            "employee_amount": eis_emp,
            "employer_amount": eis_er,
            "rate_applied": eis_emp_rate,
            "effective_date": eff_date,
            "is_demo_estimate": is_demo,
            "notes": disclaimer,
        })

        # PCB (progressive demo estimate on taxable monthly income)
        pcb_cfg = cfg["pcb"]
        taxable = max(Decimal("0.00"), gross - unpaid_ded - epf_emp)
        pcb_rate = Decimal("0.00")
        for bracket in pcb_cfg["brackets"]:
            if taxable <= Decimal(str(bracket["up_to"])):
                pcb_rate = Decimal(str(bracket["rate"]))
                break
        pcb_emp = money(max(Decimal("0.00"), (taxable - Decimal("3500.00")) * pcb_rate)) if pcb_rate > Decimal("0") else Decimal("0.00")
        deduction_items.append({
            "component_code": "PCB",
            "component_name": pcb_cfg["component_name"],
            "employee_amount": pcb_emp,
            "employer_amount": Decimal("0.00"),
            "rate_applied": pcb_rate,
            "effective_date": eff_date,
            "is_demo_estimate": is_demo,
            "notes": disclaimer,
        })

        statutory_total = money(epf_emp + socso_emp + eis_emp + pcb_emp)

    net = money(gross - unpaid_ded - other_ded - statutory_total)

    totals = {
        "basic_salary": basic,
        "overtime_hours": ot_hrs,
        "overtime_pay": ot_pay,
        "allowances": allow,
        "bonuses": bonus,
        "unpaid_leave_days": ul_days,
        "unpaid_leave_deduction": unpaid_ded,
        "other_deductions": other_ded,
        "statutory_deductions": statutory_total,
        "gross_salary": gross,
        "net_salary": net,
    }
    return totals, deduction_items
