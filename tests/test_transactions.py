import uuid
from decimal import Decimal

import pytest
from fastapi import HTTPException, status

from src.accounts.service import create_account
from src.accounts.schemas import AccountCreate
from src.transactions.service import create_transaction, void_transaction, list_transactions, get_transaction
from src.transactions.schemas import TransactionCreate, TransactionLineCreate
from src.transactions.validators import validate_balance
from src.errors.base import NotFoundError, ConflictError
from src.validation.validation_error import ValidationException


def _fake_uuid():
    return uuid.uuid4()


def test_validate_balance_equal():
    fid = _fake_uuid()
    lines = [
        TransactionLineCreate(account_id=fid, entry_type="debit", amount=Decimal("100.00")),
        TransactionLineCreate(account_id=fid, entry_type="credit", amount=Decimal("100.00")),
    ]
    validate_balance(lines)


def test_validate_balance_unequal():
    fid = _fake_uuid()
    lines = [
        TransactionLineCreate(account_id=fid, entry_type="debit", amount=Decimal("100.00")),
        TransactionLineCreate(account_id=fid, entry_type="credit", amount=Decimal("99.00")),
    ]
    with pytest.raises((HTTPException, ValueError)):
        validate_balance(lines)


def test_validate_transaction_lines():
    fid = _fake_uuid()
    from src.transactions.validators import validate_transaction_lines
    with pytest.raises(HTTPException) as exc:
        lines = [
            type("Line", (), {"account_id": fid, "entry_type": "invalid", "amount": Decimal("100.00")})(),
        ]
        validate_transaction_lines(lines)
    assert exc.value.status_code == 422


def test_valiate_balance_multiple_lines():
    fid = _fake_uuid()
    lines = [
        TransactionLineCreate(account_id=fid, entry_type="debit", amount=Decimal("50.00")),
        TransactionLineCreate(account_id=fid, entry_type="debit", amount=Decimal("50.00")),
        TransactionLineCreate(account_id=fid, entry_type="credit", amount=Decimal("100.00")),
    ]
    validate_balance(lines)


def test_create_transaction_service(db, make_tenant, make_user):
    tenant = make_tenant()
    user = make_user(tenant_id=tenant.id, role="accountant")
    asset = create_account(AccountCreate(code="1000", name="Cash", account_type="asset"), tenant.id, db)
    income = create_account(AccountCreate(code="4000", name="Revenue", account_type="income"), tenant.id, db)

    data = TransactionCreate(
        reference="INV-001",
        description="Test transaction",
        lines=[
            TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("500.00")),
            TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("500.00")),
        ],
    )
    tx = create_transaction(data, tenant.id, user.id, db)
    assert tx.id is not None
    assert tx.status == "posted"
    assert len(tx.lines) == 2


def test_create_transaction_unbalanced(db, make_tenant, make_user):
    tenant = make_tenant()
    user = make_user(tenant_id=tenant.id)
    asset = create_account(AccountCreate(code="2000", name="Bank", account_type="asset"), tenant.id, db)

    data = TransactionCreate(
        lines=[
            TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("100.00")),
            TransactionLineCreate(account_id=asset.id, entry_type="credit", amount=Decimal("50.00")),
        ],
    )
    with pytest.raises((HTTPException, ValidationException)):
        create_transaction(data, tenant.id, user.id, db)


def test_void_transaction(db, make_tenant, make_user):
    tenant = make_tenant()
    user = make_user(tenant_id=tenant.id)
    asset = create_account(AccountCreate(code="3000", name="Cash", account_type="asset"), tenant.id, db)
    income = create_account(AccountCreate(code="5000", name="Revenue", account_type="income"), tenant.id, db)

    tx = create_transaction(
        TransactionCreate(
            lines=[
                TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("250.00")),
                TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("250.00")),
            ],
        ),
        tenant.id, user.id, db,
    )

    voided = void_transaction(tx.id, tenant.id, db, reason="Test void")
    assert voided.status == "voided"
    assert voided.voided_at is not None


def test_void_transaction_twice_409(db, make_tenant, make_user):
    tenant = make_tenant()
    user = make_user(tenant_id=tenant.id)
    asset = create_account(AccountCreate(code="6000", name="Cash", account_type="asset"), tenant.id, db)
    income = create_account(AccountCreate(code="7000", name="Revenue", account_type="income"), tenant.id, db)

    tx = create_transaction(
        TransactionCreate(
            lines=[
                TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("100.00")),
                TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("100.00")),
            ],
        ),
        tenant.id, user.id, db,
    )

    void_transaction(tx.id, tenant.id, db, reason="First void")
    with pytest.raises(ConflictError):
        void_transaction(tx.id, tenant.id, db, reason="Second void")


def test_list_transactions(db, make_tenant, make_user):
    tenant = make_tenant()
    user = make_user(tenant_id=tenant.id)
    asset = create_account(AccountCreate(code="8000", name="Cash", account_type="asset"), tenant.id, db)
    income = create_account(AccountCreate(code="9000", name="Revenue", account_type="income"), tenant.id, db)

    create_transaction(
        TransactionCreate(
            lines=[
                TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("100.00")),
                TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("100.00")),
            ],
        ),
        tenant.id, user.id, db,
    )

    result = list_transactions(tenant.id, db)
    assert len(result["items"]) == 1
    assert result.get("next_cursor") is None


def test_list_transactions_by_status(db, make_tenant, make_user):
    tenant = make_tenant()
    user = make_user(tenant_id=tenant.id)
    asset = create_account(AccountCreate(code="1111", name="Cash", account_type="asset"), tenant.id, db)
    income = create_account(AccountCreate(code="2222", name="Revenue", account_type="income"), tenant.id, db)

    create_transaction(
        TransactionCreate(
            lines=[
                TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("100.00")),
                TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("100.00")),
            ],
        ),
        tenant.id, user.id, db,
    )

    result = list_transactions(tenant.id, db, status_filter="voided")
    assert len(result["items"]) == 0


def test_create_transaction_via_api(client, db, make_tenant, make_user, auth_headers):
    tenant = make_tenant(slug="tx-api")
    user = make_user(tenant_id=tenant.id, role="admin")
    headers = auth_headers(user=user)
    asset = create_account(AccountCreate(code="3333", name="Cash", account_type="asset"), tenant.id, db)
    income = create_account(AccountCreate(code="4444", name="Revenue", account_type="income"), tenant.id, db)

    response = client.post("/transactions", json={
        "reference": "API-TX-001",
        "description": "API created",
        "lines": [
            {"account_id": str(asset.id), "entry_type": "debit", "amount": "150.00"},
            {"account_id": str(income.id), "entry_type": "credit", "amount": "150.00"},
        ],
    }, headers=headers)
    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert data["status"] == "posted"


def test_create_transaction_half_cent_precision(db, make_tenant, make_user):
    tenant = make_tenant()
    user = make_user(tenant_id=tenant.id)
    asset = create_account(AccountCreate(code="5555", name="Cash", account_type="asset"), tenant.id, db)
    income = create_account(AccountCreate(code="6666", name="Revenue", account_type="income"), tenant.id, db)

    with pytest.raises((HTTPException, ValueError)):
        create_transaction(
            TransactionCreate(
                lines=[
                    TransactionLineCreate(account_id=asset.id, entry_type="debit", amount=Decimal("123.456")),
                    TransactionLineCreate(account_id=income.id, entry_type="credit", amount=Decimal("123.456")),
                ],
            ),
            tenant.id, user.id, db,
        )
