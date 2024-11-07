import uuid
from datetime import date, datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from src.budgets.models import Budget
from src.budgets.schemas import BudgetCreate, BudgetUpdate, UtilizationReport
from src.transactions.models import Transaction, TransactionLine
from src.errors.base import NotFoundError, ConflictError
from src.audit.event_bus import EVENT_BUS
from src.audit.event_types import BudgetExceeded


def create_budget(data: BudgetCreate, tenant_id: uuid.UUID, db: Session) -> Budget:
    if data.period_start > data.period_end:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Period start must be before period end")

    existing = (
        db.query(Budget)
        .filter(
            Budget.tenant_id == tenant_id,
            Budget.account_id == data.account_id,
            Budget.period_start <= data.period_end,
            Budget.period_end >= data.period_start,
        )
        .first()
    )
    if existing:
        raise ConflictError("Budget", "An overlapping budget already exists for this account and period")

    budget = Budget(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        account_id=data.account_id,
        name=data.name,
        period_start=data.period_start,
        period_end=data.period_end,
        amount=int(data.amount * 100),
        alert_threshold=data.alert_threshold or 80,
        created_at=datetime.now(timezone.utc),
    )
    db.add(budget)
    db.commit()
    db.refresh(budget)
    return budget


def update_budget(budget_id: uuid.UUID, data: BudgetUpdate, tenant_id: uuid.UUID, db: Session) -> Budget:
    budget = db.query(Budget).filter(Budget.id == budget_id, Budget.tenant_id == tenant_id).first()
    if budget is None:
        raise NotFoundError("Budget", str(budget_id))

    if data.name is not None:
        budget.name = data.name
    if data.amount is not None:
        budget.amount = int(data.amount * 100)
    if data.alert_threshold is not None:
        budget.alert_threshold = data.alert_threshold

    db.commit()
    db.refresh(budget)
    return budget


def delete_budget(budget_id: uuid.UUID, tenant_id: uuid.UUID, db: Session) -> None:
    budget = db.query(Budget).filter(Budget.id == budget_id, Budget.tenant_id == tenant_id).first()
    if budget is None:
        raise NotFoundError("Budget", str(budget_id))
    db.delete(budget)
    db.commit()


def check_headroom(account_id: uuid.UUID, amount: int, period: date, tenant_id: uuid.UUID, db: Session) -> bool:
    budget = (
        db.query(Budget)
        .filter(
            Budget.tenant_id == tenant_id,
            Budget.account_id == account_id,
            Budget.period_start <= period,
            Budget.period_end >= period,
        )
        .first()
    )
    if budget is None:
        return True

    utilization = compute_utilization(budget.id, db)
    headroom = budget.amount - utilization.utilized
    return headroom >= amount


def compute_utilization(budget_id: uuid.UUID, db: Session) -> UtilizationReport:
    budget = db.query(Budget).filter(Budget.id == budget_id).first()
    if budget is None:
        raise NotFoundError("Budget", str(budget_id))

    # INTENTIONAL BUG (Task 05): filters by voided_at IS NULL instead of status != "voided"
    utilized = (
        db.query(TransactionLine.amount)
        .join(Transaction)
        .filter(
            TransactionLine.account_id == budget.account_id,
            Transaction.created_at >= budget.period_start,
            Transaction.created_at <= budget.period_end,
            Transaction.voided_at.is_(None),
        )
        .all()
    )

    total = sum(row.amount for row in utilized)
    pct = float(total) / float(budget.amount) if budget.amount > 0 else 0.0

    if pct > budget.alert_threshold / 100.0:
        EVENT_BUS.emit(BudgetExceeded(
            budget_id=str(budget.id),
            account_id=str(budget.account_id),
            utilized=total,
            budget_amount=budget.amount,
        ))

    return UtilizationReport(
        budget_id=budget.id,
        budget_amount=budget.amount,
        utilized=total,
        utilization_pct=round(pct, 4),
    )


def list_budgets(tenant_id: uuid.UUID, db: Session, account_id: uuid.UUID | None = None) -> list[Budget]:
    query = db.query(Budget).filter(Budget.tenant_id == tenant_id)
    if account_id:
        query = query.filter(Budget.account_id == account_id)
    return query.order_by(Budget.period_start.desc()).all()


def get_budget(budget_id: uuid.UUID, tenant_id: uuid.UUID, db: Session) -> Budget:
    budget = db.query(Budget).filter(Budget.id == budget_id, Budget.tenant_id == tenant_id).first()
    if budget is None:
        raise NotFoundError("Budget", str(budget_id))
    return budget
