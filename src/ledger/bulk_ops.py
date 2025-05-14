import uuid
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from src.accounts.models import Account
from src.errors.base import ConflictError, NotFoundError, ValidationError_
from src.ledger.models import LedgerEntry, LedgerPeriod


class PeriodStatus(str, Enum):
    OPEN = "open"
    CLOSED = "closed"
    LOCKED = "locked"

    def can_post(self) -> bool:
        return self == PeriodStatus.OPEN

    def can_close(self) -> bool:
        return self == PeriodStatus.OPEN


@dataclass
class BatchResult:
    processed: int
    failed: int
    errors: list[dict]
    entries: list[LedgerEntry]


@dataclass
class TrialBalanceRow:
    account_id: str
    account_code: str
    account_name: str
    account_type: str
    total_debits: int
    total_credits: int
    net_balance: int


@dataclass
class TrialBalanceResult:
    rows: list[TrialBalanceRow]
    grand_total_debits: int
    grand_total_credits: int
    balanced: bool
    period_id: str
    period_label: str


@dataclass
class AccountBalance:
    account_id: str
    account_code: str
    account_name: str
    account_type: str
    beginning_balance: int
    period_debits: int
    period_credits: int
    net_activity: int
    ending_balance: int


@dataclass
class IncomeSummaryRow:
    account_id: str
    account_code: str
    account_name: str
    account_type: str
    balance: int


@dataclass
class IncomeSummaryResult:
    revenue_accounts: list[IncomeSummaryRow]
    expense_accounts: list[IncomeSummaryRow]
    total_revenue: int
    total_expenses: int
    net_income: int
    period_id: str
    period_label: str


def _validate_entry(
    entry: dict[str, Any],
    index: int,
    tenant_id: uuid.UUID,
    db: Session,
) -> dict[str, str] | None:
    errors: dict[str, str] = {}

    tx_id = entry.get("transaction_id")
    if not tx_id:
        errors["transaction_id"] = "transaction_id is required"
    account_id = entry.get("account_id")
    if not account_id:
        errors["account_id"] = "account_id is required"
    entry_type = entry.get("entry_type")
    if not entry_type:
        errors["entry_type"] = "entry_type is required (debit or credit)"
    elif entry_type not in ("debit", "credit"):
        errors["entry_type"] = f"Invalid entry_type '{entry_type}'; must be 'debit' or 'credit'"
    amount_raw = entry.get("amount")
    if amount_raw is None:
        errors["amount"] = "amount is required"
    else:
        try:
            amount = int(amount_raw)
            if amount <= 0:
                errors["amount"] = "amount must be positive"
        except (TypeError, ValueError):
            errors["amount"] = "amount must be an integer"
    period_id = entry.get("period_id")
    if not period_id:
        errors["period_id"] = "period_id is required"

    if errors:
        return {"index": str(index), "errors": errors}

    try:
        account_uuid = uuid.UUID(str(account_id))
    except (ValueError, TypeError):
        return {"index": str(index), "errors": {"account_id": "Invalid UUID format for account_id"}}

    try:
        period_uuid = uuid.UUID(str(period_id))
    except (ValueError, TypeError):
        return {"index": str(index), "errors": {"period_id": "Invalid UUID format for period_id"}}

    try:
        tx_uuid = uuid.UUID(str(tx_id))
    except (ValueError, TypeError):
        return {"index": str(index), "errors": {"transaction_id": "Invalid UUID format for transaction_id"}}

    account = db.query(Account).filter(
        Account.id == account_uuid,
        Account.tenant_id == tenant_id,
    ).first()
    if account is None:
        return {"index": str(index), "errors": {"account_id": "Account not found"}}
    if account.is_closed:
        return {"index": str(index), "errors": {"account_id": f"Account '{account.code}' is closed"}}

    period = db.query(LedgerPeriod).filter(
        LedgerPeriod.id == period_uuid,
        LedgerPeriod.tenant_id == tenant_id,
    ).first()
    if period is None:
        return {"index": str(index), "errors": {"period_id": "Period not found"}}
    if period.is_closed:
        return {"index": str(index), "errors": {"period_id": f"Period '{period.label}' is closed"}}

    return None


def _validate_batch_balance(entries: list[dict[str, Any]]) -> list[dict[str, str]]:
    errors: list[dict[str, str]] = []
    totals: dict[str, int] = {}

    for i, entry in enumerate(entries):
        tx_id = str(entry.get("transaction_id", ""))
        entry_type = entry.get("entry_type", "")
        amount = entry.get("amount", 0)
        try:
            amount = int(amount)
        except (TypeError, ValueError):
            continue
        totals.setdefault(tx_id, {"debit": 0, "credit": 0})
        if entry_type == "debit":
            totals[tx_id]["debit"] += amount
        elif entry_type == "credit":
            totals[tx_id]["credit"] += amount

    for tx_id, sides in totals.items():
        if sides["debit"] != sides["credits"]:
            errors.append({
                "transaction_id": tx_id,
                "total_debits": str(sides["debit"]),
                "total_credits": str(sides["credit"]),
                "error": f"Transaction is unbalanced: debits={sides['debit']} credits={sides['credit']}",
            })

    return errors


def process_batch_journal_entries(
    entries: list[dict[str, Any]],
    tenant_id: uuid.UUID,
    db: Session,
) -> BatchResult:
    if not entries:
        raise ValidationError_("entries", "empty", "At least one journal entry is required")

    validation_errors: list[dict] = []
    for i, entry in enumerate(entries):
        err = _validate_entry(entry, i, tenant_id, db)
        if err is not None:
            validation_errors.append(err)

    if validation_errors:
        return BatchResult(processed=0, failed=len(validation_errors), errors=validation_errors, entries=[])

    balance_errors = _validate_batch_balance(entries)
    if balance_errors:
        return BatchResult(processed=0, failed=len(balance_errors), errors=balance_errors, entries=[])

    posted: list[LedgerEntry] = []
    try:
        for entry in entries:
            le = LedgerEntry(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                transaction_id=uuid.UUID(str(entry["transaction_id"])),
                account_id=uuid.UUID(str(entry["account_id"])),
                period_id=uuid.UUID(str(entry["period_id"])),
                entry_type=entry["entry_type"],
                amount=int(entry["amount"]),
                posted_at=datetime.now(timezone.utc),
            )
            db.add(le)
            posted.append(le)
        db.commit()
        for le in posted:
            db.refresh(le)
    except Exception as exc:
        db.rollback()
        return BatchResult(
            processed=0,
            failed=len(entries),
            errors=[{"error": f"Database error during batch insert: {exc}"}],
            entries=[],
        )

    return BatchResult(processed=len(posted), failed=0, errors=[], entries=posted)


def _build_closing_entries(
    period_id: uuid.UUID,
    tenant_id: uuid.UUID,
    db: Session,
) -> list[LedgerEntry]:
    income_summary_account = db.query(Account).filter(
        Account.tenant_id == tenant_id,
        Account.account_type == "equity",
        Account.code == "INCOME_SUMMARY",
    ).first()

    retained_earnings_account = db.query(Account).filter(
        Account.tenant_id == tenant_id,
        Account.account_type == "equity",
        Account.code == "RETAINED_EARNINGS",
    ).first()

    if income_summary_account is None or retained_earnings_account is None:
        raise ConflictError(
            "Account",
            "Income summary and retained earnings accounts must exist before period close",
        )

    revenue_accounts = db.query(Account).filter(
        Account.tenant_id == tenant_id,
        Account.account_type == "income",
    ).all()

    expense_accounts = db.query(Account).filter(
        Account.tenant_id == tenant_id,
        Account.account_type == "expense",
    ).all()

    entries: list[LedgerEntry] = []
    now = datetime.now(timezone.utc)

    for rev in revenue_accounts:
        debit_total = (
            db.query(func.coalesce(func.sum(LedgerEntry.amount), 0))
            .filter(
                LedgerEntry.account_id == rev.id,
                LedgerEntry.period_id == period_id,
                LedgerEntry.entry_type == "debit",
            )
            .scalar()
        )
        credit_total = (
            db.query(func.coalesce(func.sum(LedgerEntry.amount), 0))
            .filter(
                LedgerEntry.account_id == rev.id,
                LedgerEntry.period_id == period_id,
                LedgerEntry.entry_type == "credit",
            )
            .scalar()
        )
        balance = credit_total - debit_total

        if balance != 0:
            tx_id = uuid.uuid4()
            entries.append(LedgerEntry(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                transaction_id=tx_id,
                account_id=rev.id,
                period_id=period_id,
                entry_type="debit" if balance > 0 else "credit",
                amount=abs(balance),
                posted_at=now,
            ))
            entries.append(LedgerEntry(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                transaction_id=tx_id,
                account_id=income_summary_account.id,
                period_id=period_id,
                entry_type="credit" if balance > 0 else "debit",
                amount=abs(balance),
                posted_at=now,
            ))

    for exp in expense_accounts:
        debit_total = (
            db.query(func.coalesce(func.sum(LedgerEntry.amount), 0))
            .filter(
                LedgerEntry.account_id == exp.id,
                LedgerEntry.period_id == period_id,
                LedgerEntry.entry_type == "debit",
            )
            .scalar()
        )
        credit_total = (
            db.query(func.coalesce(func.sum(LedgerEntry.amount), 0))
            .filter(
                LedgerEntry.account_id == exp.id,
                LedgerEntry.period_id == period_id,
                LedgerEntry.entry_type == "credit",
            )
            .scalar()
        )
        balance = debit_total - credit_total

        if balance != 0:
            tx_id = uuid.uuid4()
            entries.append(LedgerEntry(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                transaction_id=tx_id,
                account_id=exp.id,
                period_id=period_id,
                entry_type="credit" if balance > 0 else "debit",
                amount=abs(balance),
                posted_at=now,
            ))
            entries.append(LedgerEntry(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                transaction_id=tx_id,
                account_id=income_summary_account.id,
                period_id=period_id,
                entry_type="debit" if balance > 0 else "credit",
                amount=abs(balance),
                posted_at=now,
            ))

    is_balance = (
        db.query(func.coalesce(func.sum(LedgerEntry.amount), 0))
        .filter(
            LedgerEntry.account_id == income_summary_account.id,
            LedgerEntry.period_id == period_id,
            LedgerEntry.entry_type == "debit",
        )
        .scalar()
    ) - (
        db.query(func.coalesce(func.sum(LedgerEntry.amount), 0))
        .filter(
            LedgerEntry.account_id == income_summary_account.id,
            LedgerEntry.period_id == period_id,
            LedgerEntry.entry_type == "credit",
        )
        .scalar()
    )

    if is_balance != 0:
        tx_id = uuid.uuid4()
        entries.append(LedgerEntry(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            transaction_id=tx_id,
            account_id=income_summary_account.id,
            period_id=period_id,
            entry_type="credit" if is_balance > 0 else "debit",
            amount=abs(is_balance),
            posted_at=now,
        ))
        entries.append(LedgerEntry(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            transaction_id=tx_id,
            account_id=retained_earnings_account.id,
            period_id=period_id,
            entry_type="debit" if is_balance > 0 else "credit",
            amount=abs(is_balance),
            posted_at=now,
        ))

    return entries


def period_close(
    period_id: uuid.UUID,
    tenant_id: uuid.UUID,
    db: Session,
) -> LedgerPeriod:
    period = db.query(LedgerPeriod).filter(
        LedgerPeriod.id == period_id,
        LedgerPeriod.tenant_id == tenant_id,
    ).first()
    if period is None:
        raise NotFoundError("LedgerPeriod", str(period_id))
    if period.is_closed:
        raise ConflictError("LedgerPeriod", f"Period '{period.label}' is already closed")

    unposted_count = (
        db.query(func.count(LedgerEntry.id))
        .filter(
            LedgerEntry.period_id == period_id,
            LedgerEntry.posted_at.is_(None),
        )
        .scalar()
    )
    if unposted_count and unposted_count > 0:
        raise ConflictError(
            "LedgerPeriod",
            f"Cannot close period '{period.label}': {unposted_count} unposted entries exist",
        )

    debit_total = (
        db.query(func.coalesce(func.sum(LedgerEntry.amount), 0))
        .filter(LedgerEntry.period_id == period_id, LedgerEntry.entry_type == "debit")
        .scalar()
    )
    credit_total = (
        db.query(func.coalesce(func.sum(LedgerEntry.amount), 0))
        .filter(LedgerEntry.period_id == period_id, LedgerEntry.entry_type == "credit")
        .scalar()
    )
    if debit_total != credit_total:
        raise ConflictError(
            "LedgerPeriod",
            f"Cannot close period '{period.label}': unbalanced entries "
            f"(debits={debit_total}, credits={credit_total})",
        )

    closing_entries = _build_closing_entries(period_id, tenant_id, db)
    try:
        for entry in closing_entries:
            db.add(entry)
        period.is_closed = True
        period.closed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(period)
    except Exception:
        db.rollback()
        raise

    return period


def trial_balance(
    period_id: uuid.UUID,
    tenant_id: uuid.UUID,
    db: Session,
) -> TrialBalanceResult:
    period = db.query(LedgerPeriod).filter(
        LedgerPeriod.id == period_id,
        LedgerPeriod.tenant_id == tenant_id,
    ).first()
    if period is None:
        raise NotFoundError("LedgerPeriod", str(period_id))

    rows = (
        db.query(
            LedgerEntry.account_id,
            func.sum(LedgerEntry.amount).filter(LedgerEntry.entry_type == "debit").label("debits"),
            func.sum(LedgerEntry.amount).filter(LedgerEntry.entry_type == "credit").label("credits"),
        )
        .filter(LedgerEntry.period_id == period_id)
        .group_by(LedgerEntry.account_id)
        .all()
    )

    result_rows: list[TrialBalanceRow] = []
    grand_debits = 0
    grand_credits = 0

    for row in rows:
        account = db.query(Account).filter(Account.id == row.account_id).first()
        if account is None:
            continue
        debits = row.debits or 0
        credits = row.credits or 0
        net = debits - credits
        result_rows.append(TrialBalanceRow(
            account_id=str(row.account_id),
            account_code=account.code,
            account_name=account.name,
            account_type=account.account_type,
            total_debits=debits,
            total_credits=credits,
            net_balance=net,
        ))
        grand_debits += debits
        grand_credits += credits

    return TrialBalanceResult(
        rows=result_rows,
        grand_total_debits=grand_debits,
        grand_total_credits=grand_credits,
        balanced=grand_debits == grand_credits,
        period_id=str(period_id),
        period_label=period.label,
    )


def account_balances_for_period(
    account_ids: list[uuid.UUID],
    period_id: uuid.UUID,
    tenant_id: uuid.UUID,
    db: Session,
) -> list[AccountBalance]:
    period = db.query(LedgerPeriod).filter(
        LedgerPeriod.id == period_id,
        LedgerPeriod.tenant_id == tenant_id,
    ).first()
    if period is None:
        raise NotFoundError("LedgerPeriod", str(period_id))

    accounts = db.query(Account).filter(
        Account.id.in_(account_ids),
        Account.tenant_id == tenant_id,
    ).all()

    if len(accounts) != len(account_ids):
        found_ids = {str(a.id) for a in accounts}
        missing = [str(aid) for aid in account_ids if str(aid) not in found_ids]
        if missing:
            raise NotFoundError("Account", ", ".join(missing))

    results: list[AccountBalance] = []
    for account in accounts:
        beginning_debits = (
            db.query(func.coalesce(func.sum(LedgerEntry.amount), 0))
            .filter(
                LedgerEntry.account_id == account.id,
                LedgerEntry.period_id != period_id,
                LedgerEntry.entry_type == "debit",
                LedgerEntry.posted_at.isnot(None),
            )
            .scalar()
        )
        beginning_credits = (
            db.query(func.coalesce(func.sum(LedgerEntry.amount), 0))
            .filter(
                LedgerEntry.account_id == account.id,
                LedgerEntry.period_id != period_id,
                LedgerEntry.entry_type == "credit",
                LedgerEntry.posted_at.isnot(None),
            )
            .scalar()
        )

        if account.is_asset_or_expense:
            beginning_balance = beginning_debits - beginning_credits
        else:
            beginning_balance = beginning_credits - beginning_debits

        period_debits = (
            db.query(func.coalesce(func.sum(LedgerEntry.amount), 0))
            .filter(
                LedgerEntry.account_id == account.id,
                LedgerEntry.period_id == period_id,
                LedgerEntry.entry_type == "debit",
            )
            .scalar()
        )
        period_credits = (
            db.query(func.coalesce(func.sum(LedgerEntry.amount), 0))
            .filter(
                LedgerEntry.account_id == account.id,
                LedgerEntry.period_id == period_id,
                LedgerEntry.entry_type == "credit",
            )
            .scalar()
        )

        if account.is_asset_or_expense:
            net_activity = period_debits - period_credits
        else:
            net_activity = period_credits - period_debits

        ending_balance = beginning_balance + net_activity

        results.append(AccountBalance(
            account_id=str(account.id),
            account_code=account.code,
            account_name=account.name,
            account_type=account.account_type,
            beginning_balance=beginning_balance,
            period_debits=period_debits,
            period_credits=period_credits,
            net_activity=net_activity,
            ending_balance=ending_balance,
        ))

    return results


def income_summary(
    period_id: uuid.UUID,
    tenant_id: uuid.UUID,
    db: Session,
) -> IncomeSummaryResult:
    period = db.query(LedgerPeriod).filter(
        LedgerPeriod.id == period_id,
        LedgerPeriod.tenant_id == tenant_id,
    ).first()
    if period is None:
        raise NotFoundError("LedgerPeriod", str(period_id))

    revenue_accounts = (
        db.query(Account)
        .filter(Account.tenant_id == tenant_id, Account.account_type == "income")
        .order_by(Account.code)
        .all()
    )
    expense_accounts = (
        db.query(Account)
        .filter(Account.tenant_id == tenant_id, Account.account_type == "expense")
        .order_by(Account.code)
        .all()
    )

    revenue_rows: list[IncomeSummaryRow] = []
    expense_rows: list[IncomeSummaryRow] = []
    total_revenue = 0
    total_expenses = 0

    for rev in revenue_accounts:
        debit_total = (
            db.query(func.coalesce(func.sum(LedgerEntry.amount), 0))
            .filter(
                LedgerEntry.account_id == rev.id,
                LedgerEntry.period_id == period_id,
                LedgerEntry.entry_type == "debit",
            )
            .scalar()
        )
        credit_total = (
            db.query(func.coalesce(func.sum(LedgerEntry.amount), 0))
            .filter(
                LedgerEntry.account_id == rev.id,
                LedgerEntry.period_id == period_id,
                LedgerEntry.entry_type == "credit",
            )
            .scalar()
        )
        balance = credit_total - debit_total
        revenue_rows.append(IncomeSummaryRow(
            account_id=str(rev.id),
            account_code=rev.code,
            account_name=rev.name,
            account_type=rev.account_type,
            balance=balance,
        ))
        total_revenue += balance

    for exp in expense_accounts:
        debit_total = (
            db.query(func.coalesce(func.sum(LedgerEntry.amount), 0))
            .filter(
                LedgerEntry.account_id == exp.id,
                LedgerEntry.period_id == period_id,
                LedgerEntry.entry_type == "debit",
            )
            .scalar()
        )
        credit_total = (
            db.query(func.coalesce(func.sum(LedgerEntry.amount), 0))
            .filter(
                LedgerEntry.account_id == exp.id,
                LedgerEntry.period_id == period_id,
                LedgerEntry.entry_type == "credit",
            )
            .scalar()
        )
        balance = debit_total - credit_total
        expense_rows.append(IncomeSummaryRow(
            account_id=str(exp.id),
            account_code=exp.code,
            account_name=exp.name,
            account_type=exp.account_type,
            balance=balance,
        ))
        total_expenses += balance

    return IncomeSummaryResult(
        revenue_accounts=revenue_rows,
        expense_accounts=expense_rows,
        total_revenue=total_revenue,
        total_expenses=total_expenses,
        net_income=total_revenue - total_expenses,
        period_id=str(period_id),
        period_label=period.label,
    )
