from fastapi import HTTPException, status


def validate_balance(lines) -> None:
    total_debits = sum(line.amount for line in lines if line.entry_type == "debit")
    total_credits = sum(line.amount for line in lines if line.entry_type == "credit")
    if total_debits != total_credits:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Debits must equal credits",
        )


def _check_precision(value, max_decimals: int = 2) -> bool:
    from decimal import Decimal
    d = Decimal(str(value))
    return d.as_tuple().exponent >= -max_decimals


def validate_transaction_lines(lines) -> list[str]:
    errors = []
    has_debit = False
    has_credit = False
    seen_accounts = set()

    for line in lines:
        if line.entry_type == "debit":
            has_debit = True
        elif line.entry_type == "credit":
            has_credit = True
        else:
            errors.append(f"Invalid entry type: {line.entry_type}")

        if line.amount <= 0:
            errors.append(f"Amount must be positive for account {line.account_id}")

        if not _check_precision(line.amount):
            errors.append(f"Amount has too many decimal places (at most 2 allowed) for account {line.account_id}")

        key = f"{line.account_id}_{line.entry_type}"
        if key in seen_accounts:
            errors.append(f"Duplicate entry for account {line.account_id} with type {line.entry_type}")
        seen_accounts.add(key)

    if not has_debit:
        errors.append("Transaction must have at least one debit line")
    if not has_credit:
        errors.append("Transaction must have at least one credit line")

    if errors:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="; ".join(errors),
        )

    return errors
