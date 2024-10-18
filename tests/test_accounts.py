import uuid
from datetime import date

import pytest
from fastapi import status

from src.accounts.service import create_account, get_account, get_balance, close_account
from src.accounts.schemas import AccountCreate
from src.accounts.validators import validate_account_type, validate_currency
from src.errors.base import NotFoundError, ConflictError


def test_validate_account_type():
    validate_account_type("asset")
    validate_account_type("liability")
    validate_account_type("equity")
    validate_account_type("income")
    validate_account_type("expense")
    with pytest.raises(ValueError):
        validate_account_type("invalid")


def test_validate_currency():
    validate_currency("USD")
    validate_currency("EUR")
    with pytest.raises(ValueError):
        validate_currency("XYZ")


def test_create_account_service(db, make_tenant):
    tenant = make_tenant()
    data = AccountCreate(code="1010", name="Cash", account_type="asset", currency="USD")
    account = create_account(data, tenant.id, db)
    assert account.code == "1010"
    assert account.account_type == "asset"
    assert account.currency == "USD"
    assert account.is_closed is False


def test_create_account_duplicate_code_409(db, make_tenant):
    tenant = make_tenant()
    data = AccountCreate(code="1010", name="Cash", account_type="asset")
    create_account(data, tenant.id, db)
    with pytest.raises(ConflictError):
        create_account(data, tenant.id, db)


def test_get_account(db, make_tenant):
    tenant = make_tenant()
    data = AccountCreate(code="2020", name="AP", account_type="liability")
    account = create_account(data, tenant.id, db)
    fetched = get_account(account.id, tenant.id, db)
    assert fetched.name == "AP"


def test_get_account_wrong_tenant_404(db, make_tenant):
    t1 = make_tenant(slug="t1")
    t2 = make_tenant(slug="t2")
    data = AccountCreate(code="3030", name="Equity", account_type="equity")
    account = create_account(data, t1.id, db)
    with pytest.raises(NotFoundError):
        get_account(account.id, t2.id, db)


def test_close_account(db, make_tenant):
    tenant = make_tenant()
    data = AccountCreate(code="4040", name="Revenue", account_type="income")
    account = create_account(data, tenant.id, db)
    closed = close_account(account.id, tenant.id, db)
    assert closed.is_closed is True
    assert closed.closed_at is not None


def test_close_account_already_closed_409(db, make_tenant):
    tenant = make_tenant()
    data = AccountCreate(code="5050", name="Expense", account_type="expense")
    account = create_account(data, tenant.id, db)
    close_account(account.id, tenant.id, db)
    with pytest.raises(ConflictError):
        close_account(account.id, tenant.id, db)


def test_create_account_via_api(client, db, make_tenant, make_user, auth_headers):
    tenant = make_tenant(slug="acct-api")
    user = make_user(tenant_id=tenant.id, role="admin")
    headers = auth_headers(user=user)
    response = client.post("/accounts", json={
        "code": "1000", "name": "Cash", "account_type": "asset", "currency": "USD"
    }, headers=headers)
    assert response.status_code == status.HTTP_201_CREATED
    assert response.json()["code"] == "1000"


def test_get_account_balance(db, make_tenant):
    tenant = make_tenant()
    data = AccountCreate(code="6060", name="Test Balance", account_type="asset")
    account = create_account(data, tenant.id, db)
    balance = get_balance(account.id, date(2024, 1, 1), date(2024, 12, 31), tenant.id, db)
    assert balance == 0
