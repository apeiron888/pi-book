from decimal import Decimal


def validate_debits_equal_credits(lines: list[dict], issues_list: list) -> list:
    total_debits = sum(l.get("amount", 0) for l in lines if l.get("entry_type") == "debit")
    total_credits = sum(l.get("amount", 0) for l in lines if l.get("entry_type") == "credit")
    if total_debits != total_credits:
        issues_list.append({
            "field": "lines",
            "code": "UNBALANCED",
            "message": f"Total debits ({total_debits}) must equal total credits ({total_credits})",
        })
    return issues_list


def validate_at_least_one_debit_and_credit(lines: list[dict], issues_list: list) -> list:
    has_debit = any(l.get("entry_type") == "debit" for l in lines)
    has_credit = any(l.get("entry_type") == "credit" for l in lines)
    if not has_debit:
        issues_list.append({
            "field": "lines",
            "code": "NO_DEBIT",
            "message": "At least one debit line is required",
        })
    if not has_credit:
        issues_list.append({
            "field": "lines",
            "code": "NO_CREDIT",
            "message": "At least one credit line is required",
        })
    return issues_list


def validate_unique_accounts_per_entry(lines: list[dict], issues_list: list) -> list:
    debit_accounts = [l.get("account_id") for l in lines if l.get("entry_type") == "debit"]
    credit_accounts = [l.get("account_id") for l in lines if l.get("entry_type") == "credit"]
    if len(debit_accounts) != len(set(debit_accounts)):
        issues_list.append({
            "field": "lines",
            "code": "DUPLICATE_DEBIT_ACCOUNT",
            "message": "Each account can only appear once per entry type in a transaction",
        })
    return issues_list
