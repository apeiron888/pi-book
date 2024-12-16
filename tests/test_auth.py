import pytest
from fastapi import status

from src.auth.utils import hash_password, verify_password, create_access_token, create_refresh_token, decode_token


def test_password_hashing():
    password = "super-secret-123"
    hashed = hash_password(password)
    assert hashed != password
    assert verify_password(password, hashed) is True
    assert verify_password("wrong-password", hashed) is False


def test_create_user(db, make_tenant, make_user):
    tenant = make_tenant()
    user = make_user(tenant_id=tenant.id, role="admin")
    assert user.id is not None
    assert user.tenant_id == tenant.id
    assert user.role == "admin"


def test_user_unique_email_per_tenant(db, make_tenant, make_user):
    tenant = make_tenant()
    make_user(tenant_id=tenant.id, email="dupe@example.com")
    from sqlalchemy.exc import IntegrityError
    with pytest.raises(IntegrityError):
        make_user(tenant_id=tenant.id, email="dupe@example.com")
        db.flush()


def test_token_creation(db, make_tenant):
    tenant = make_tenant()
    token = create_access_token(data={"user_id": "123", "tenant_id": str(tenant.id)})
    payload = decode_token(token)
    assert payload["user_id"] == "123"
    assert payload["tenant_id"] == str(tenant.id)


def test_token_type_distinct():
    access = create_access_token(data={"user_id": "1"})
    refresh = create_refresh_token(data={"user_id": "1"})
    assert access != refresh


def test_login_success(client, db, make_tenant, make_user):
    tenant = make_tenant(slug="login-test")
    password_hash = hash_password("testpass123")
    make_user(tenant_id=tenant.id, email="user@example.com", password_hash=password_hash, role="accountant")
    response = client.post("/auth/login", json={
        "email": "user@example.com",
        "password": "testpass123",
        "tenant_slug": "login-test",
    })
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"


def test_login_wrong_password_401(client, db, make_tenant, make_user):
    tenant = make_tenant(slug="wrong-pass")
    password_hash = hash_password("correctpass")
    make_user(tenant_id=tenant.id, email="user@example.com", password_hash=password_hash)
    response = client.post("/auth/login", json={
        "email": "user@example.com",
        "password": "wrongpass",
        "tenant_slug": "wrong-pass",
    })
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_login_wrong_tenant_slug_401(client, db, make_tenant, make_user):
    tenant = make_tenant(slug="real-tenant")
    password_hash = hash_password("testpass")
    make_user(tenant_id=tenant.id, email="user@example.com", password_hash=password_hash)
    response = client.post("/auth/login", json={
        "email": "user@example.com",
        "password": "testpass",
        "tenant_slug": "fake-tenant",
    })
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_refresh_token_success(client, db, make_tenant, make_user):
    tenant = make_tenant(slug="refresh-test")
    password_hash = hash_password("testpass")
    make_user(tenant_id=tenant.id, email="user@example.com", password_hash=password_hash)
    login_resp = client.post("/auth/login", json={
        "email": "user@example.com",
        "password": "testpass",
        "tenant_slug": "refresh-test",
    })
    refresh_token = login_resp.json()["refresh_token"]
    refresh_resp = client.post("/auth/refresh", json={"refresh_token": refresh_token})
    assert refresh_resp.status_code == status.HTTP_200_OK
    data = refresh_resp.json()
    assert "access_token" in data
    assert "refresh_token" in data


def test_refresh_token_invalid_401(client, db):
    response = client.post("/auth/refresh", json={"refresh_token": "totally-fake-token"})
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
