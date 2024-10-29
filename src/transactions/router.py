import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from src.auth.models import User
from src.dependencies import get_db, get_current_user
from src.transactions.schemas import TransactionCreate, TransactionResponse
from src.transactions.service import create_transaction, void_transaction, list_transactions

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.post("", response_model=TransactionResponse, status_code=201)
def create(
    data: TransactionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return create_transaction(data, current_user.tenant_id, current_user.id, db)


@router.get("")
def list_all(
    account_id: uuid.UUID | None = Query(None),
    status: str | None = Query(None),
    limit: int = Query(50, ge=1, le=100),
    cursor: str | None = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return list_transactions(current_user.tenant_id, db, account_id, status, limit, cursor)


@router.patch("/{tx_id}/void", response_model=TransactionResponse)
def void(
    tx_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return void_transaction(tx_id, current_user.tenant_id, db)
