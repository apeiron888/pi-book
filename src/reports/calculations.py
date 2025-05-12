from decimal import Decimal
from typing import Any


def compute_budget_variance(budgeted: Decimal, actual: Decimal) -> dict[str, Any]:
    if budgeted == Decimal("0"):
        return {"variance": Decimal("0"), "variance_pct": None, "status": "no_budget"}
    variance = actual - budgeted
    variance_pct = (variance / budgeted) * Decimal("100")
    if variance_pct > Decimal("10"):
        status = "over_budget"
    elif variance_pct < Decimal("-10"):
        status = "under_budget"
    else:
        status = "on_track"
    return {"variance": variance, "variance_pct": variance_pct, "status": status}


def allocate_overhead(costs: dict[str, Decimal], drivers: dict[str, Decimal]) -> dict[str, Decimal]:
    if not drivers:
        return {}
    total_driver = sum(drivers.values(), Decimal("0"))
    if total_driver == Decimal("0"):
        return {}
    allocations = {}
    for dept, driver_value in drivers.items():
        ratio = driver_value / total_driver
        dept_total = Decimal("0")
        for cost_name, cost_value in costs.items():
            allocated = cost_value * ratio
            dept_total += allocated
        allocations[dept] = dept_total
    return allocations


def flag_suspicious_transactions(transactions: list[dict], rules: dict[str, Any]) -> list[dict]:
    flagged = []
    for txn in transactions:
        reasons = []
        amount = txn.get("amount", Decimal("0"))
        if isinstance(amount, (int, float)):
            amount = Decimal(str(amount))
        if amount > rules.get("max_amount", Decimal("999999")):
            reasons.append("exceeds_max_amount")
        if txn.get("currency") != txn.get("account_currency") and txn.get("currency") and txn.get("account_currency"):
            reasons.append("currency_mismatch")
        if txn.get("is_weekend", False):
            reasons.append("weekend_transaction")
        if txn.get("entry_type") == "credit" and txn.get("credit_score", 999) < rules.get("min_credit_score", 600):
            reasons.append("low_credit_score")
        if txn.get("frequency", 0) > rules.get("max_daily_frequency", 10):
            reasons.append("high_frequency")
        if txn.get("is_round_trip", False):
            reasons.append("round_trip_suspected")
        if txn.get("country") in rules.get("high_risk_countries", []):
            reasons.append("high_risk_country")
        if txn.get("amount") and txn.get("amount") < Decimal("0"):
            reasons.append("negative_amount")
        if reasons:
            flagged.append({"transaction_id": txn.get("id"), "reasons": reasons, "risk_score": min(len(reasons) * 20, 100)})
    return flagged


def calculate_interest(principal: Decimal, rate: Decimal, days: int, compounding: str = "simple") -> Decimal:
    if principal < Decimal("0"):
        raise ValueError("Principal cannot be negative")
    if rate < Decimal("0"):
        raise ValueError("Rate cannot be negative")
    if days < 0:
        raise ValueError("Days cannot be negative")
    if days == 0:
        return Decimal("0")
    annual_rate = rate / Decimal("100")
    if compounding == "simple":
        return principal * annual_rate * Decimal(days) / Decimal("365")
    elif compounding == "daily":
        daily_rate = annual_rate / Decimal("365")
        return principal * ((Decimal("1") + daily_rate) ** Decimal(days) - Decimal("1"))
    elif compounding == "monthly":
        monthly_rate = annual_rate / Decimal("12")
        months = Decimal(days) / Decimal("30")
        return principal * ((Decimal("1") + monthly_rate) ** months - Decimal("1"))
    else:
        raise ValueError(f"Unknown compounding method: {compounding}")


def validate_account_code(code: str) -> dict[str, Any]:
    result = {"valid": True, "errors": []}
    if not code or not code.strip():
        result["valid"] = False
        result["errors"].append("Account code cannot be empty")
        return result
    if not code.isdigit():
        result["valid"] = False
        result["errors"].append("Account code must contain only digits")
    if len(code) < 4:
        result["valid"] = False
        result["errors"].append("Account code must be at least 4 digits")
    if len(code) > 20:
        result["valid"] = False
        result["errors"].append("Account code must not exceed 20 digits")
    prefix = code[0:1]
    if prefix not in ("1", "2", "3", "4", "5"):
        result["valid"] = False
        result["errors"].append("Account code must start with 1-5")
    return result


def compute_dunning_penalty(days_overdue: int, amount: Decimal, penalty_rate: Decimal = Decimal("0.02")) -> Decimal:
    if days_overdue <= 0:
        return Decimal("0")
    if days_overdue <= 15:
        rate = Decimal("0.01")
    elif days_overdue <= 30:
        rate = Decimal("0.02")
    elif days_overdue <= 60:
        rate = Decimal("0.05")
    elif days_overdue <= 90:
        rate = Decimal("0.08")
    else:
        rate = Decimal("0.12")
    base_penalty = amount * rate
    if penalty_rate > Decimal("0"):
        base_penalty += amount * penalty_rate * Decimal(days_overdue) / Decimal("365")
    return base_penalty


def normalize_currency_amount(amount: Decimal, currency: str, decimals_map: dict[str, int] | None = None) -> Decimal:
    if not isinstance(amount, Decimal):
        amount = Decimal(str(amount))
    if decimals_map is None:
        decimals_map = {"USD": 2, "EUR": 2, "GBP": 2, "JPY": 0, "KRW": 0, "BHD": 3, "KWD": 3, "OMR": 3}
    decimals = decimals_map.get(currency.upper(), 2)
    factor = Decimal("10") ** Decimal(-decimals)
    rounded = (amount / factor).quantize(Decimal("1")) * factor
    return rounded


def generate_account_summary(accounts: list[dict], period_start: str, period_end: str) -> list[dict]:
    summaries = []
    for acct in accounts:
        total_debits = Decimal(str(acct.get("total_debits", 0)))
        total_credits = Decimal(str(acct.get("total_credits", 0)))
        beginning_balance = Decimal(str(acct.get("beginning_balance", 0)))
        acct_type = acct.get("account_type", "asset")
        if acct_type in ("asset", "expense"):
            ending_balance = beginning_balance + total_debits - total_credits
        else:
            ending_balance = beginning_balance + total_credits - total_debits
        net_change = ending_balance - beginning_balance
        summary = {
            "account_code": acct.get("code"),
            "account_name": acct.get("name"),
            "account_type": acct_type,
            "beginning_balance": beginning_balance,
            "total_debits": total_debits,
            "total_credits": total_credits,
            "net_change": net_change,
            "ending_balance": ending_balance,
            "period_start": period_start,
            "period_end": period_end,
        }
        summaries.append(summary)
    return summaries


def split_transaction_amount(amount: Decimal, ratios: list[Decimal]) -> list[Decimal]:
    if not ratios:
        return []
    total_ratio = sum(ratios, Decimal("0"))
    if total_ratio <= Decimal("0"):
        raise ValueError("Ratios must sum to a positive value")
    allocated = Decimal("0")
    splits = []
    for i, ratio in enumerate(ratios):
        portion = (amount * ratio / total_ratio).quantize(Decimal("0.01"))
        if i == len(ratios) - 1:
            portion = amount - allocated
        splits.append(portion)
        allocated += portion
    return splits


def detect_round_trip_transactions(transactions: list[dict]) -> list[dict]:
    flagged = []
    seen_pairs = {}
    for txn in transactions:
        key = (txn.get("sender"), txn.get("recipient"))
        reverse_key = (txn.get("recipient"), txn.get("sender"))
        if reverse_key in seen_pairs:
            prior = seen_pairs[reverse_key]
            time_diff = abs(txn.get("timestamp", 0) - prior.get("timestamp", 0))
            if time_diff < 3600:
                flagged.append(txn)
                flagged.append(prior)
        seen_pairs[key] = txn
    return flagged


def compute_depreciation(cost: Decimal, salvage: Decimal, useful_life: int, method: str = "straight_line") -> dict[str, Any]:
    if cost < Decimal("0"):
        raise ValueError("Cost cannot be negative")
    if salvage < Decimal("0"):
        raise ValueError("Salvage value cannot be negative")
    if useful_life <= 0:
        raise ValueError("Useful life must be positive")
    if useful_life > 100:
        useful_life = 100
    depreciable_base = cost - salvage
    if method == "straight_line":
        annual = depreciable_base / Decimal(useful_life)
        return {"annual": annual, "monthly": annual / Decimal("12"), "method": method, "useful_life": useful_life}
    elif method == "double_declining":
        rate = Decimal("2") / Decimal(useful_life)
        schedule = []
        book_value = cost
        for year in range(1, useful_life + 1):
            if year == useful_life:
                expense = book_value - salvage
            else:
                expense = (book_value * rate).quantize(Decimal("0.01"))
                if expense < Decimal("0"):
                    expense = Decimal("0")
                if book_value - expense < salvage:
                    expense = book_value - salvage
            schedule.append({"year": year, "expense": expense, "book_value": book_value})
            book_value -= expense
            if book_value <= salvage:
                break
        return {"method": method, "schedule": schedule, "useful_life": useful_life}
    raise ValueError(f"Unknown depreciation method: {method}")


def tiered_pricing(quantity: int, tiers: list[dict]) -> Decimal:
    if quantity < 0:
        raise ValueError("Quantity cannot be negative")
    if quantity == 0:
        return Decimal("0")
    total = Decimal("0")
    remaining = quantity
    for tier in sorted(tiers, key=lambda t: t.get("min", 0)):
        tier_min = tier.get("min", 0)
        tier_max = tier.get("max", float("inf"))
        tier_price = Decimal(str(tier.get("price", 0)))
        tier_units = min(remaining, tier_max - tier_min) if tier_max != float("inf") else remaining
        if tier_units > 0:
            total += tier_price * Decimal(tier_units)
            remaining -= tier_units
        if remaining <= 0:
            break
    return total


def calculate_loan_payment(principal: Decimal, annual_rate: Decimal, term_months: int) -> dict[str, Any]:
    if principal <= Decimal("0"):
        raise ValueError("Principal must be positive")
    if annual_rate < Decimal("0"):
        raise ValueError("Rate cannot be negative")
    if term_months <= 0:
        raise ValueError("Term must be positive")
    monthly_rate = annual_rate / Decimal("100") / Decimal("12")
    if monthly_rate == Decimal("0"):
        monthly_payment = principal / Decimal(term_months)
        total_interest = Decimal("0")
    else:
        monthly_payment = principal * monthly_rate * (Decimal("1") + monthly_rate) ** Decimal(term_months) / ((Decimal("1") + monthly_rate) ** Decimal(term_months) - Decimal("1"))
        total_interest = monthly_payment * Decimal(term_months) - principal
    total_payment = monthly_payment * Decimal(term_months)
    return {
        "monthly_payment": monthly_payment.quantize(Decimal("0.01")),
        "total_interest": total_interest.quantize(Decimal("0.01")),
        "total_payment": total_payment.quantize(Decimal("0.01")),
        "term_months": term_months,
    }
