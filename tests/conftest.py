import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.database import Base
from src.dependencies import get_db
from src.main import app
from src.tenants.models import Tenant
from src.auth.models import User
from src.auth.utils import create_access_token


@pytest.fixture(scope="session")
def engine():
    eng = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=eng)
    yield eng
    Base.metadata.drop_all(bind=eng)


@pytest.fixture
def db(engine):
    connection = engine.connect()
    transaction = connection.begin()
    session = sessionmaker(bind=connection)()
    yield session
    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture
def client(db):
    def override_get_db():
        yield db
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def make_tenant(db):
    def _make_tenant(name: str = "Test Tenant", slug: str = None, is_active: bool = True):
        if slug is None:
            slug = f"test-{uuid.uuid4().hex[:8]}"
        tenant = Tenant(
            id=uuid.uuid4(),
            name=name,
            slug=slug,
            is_active=is_active,
            created_at=datetime.now(timezone.utc),
        )
        db.add(tenant)
        db.commit()
        return tenant
    return _make_tenant


@pytest.fixture
def make_user(db):
    def _make_user(tenant_id: uuid.UUID, role: str = "accountant", email: str = None, password_hash: str = None):
        if email is None:
            email = f"user-{uuid.uuid4().hex[:8]}@example.com"
        if password_hash is None:
            password_hash = "hashed_password_placeholder"
        user = User(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            email=email,
            password_hash=password_hash,
            role=role,
            is_active=True,
            created_at=datetime.now(timezone.utc),
        )
        db.add(user)
        db.commit()
        return user
    return _make_user


@pytest.fixture
def auth_headers(client, db):
    def _auth_headers(user: User = None, tenant_id: uuid.UUID = None):
        if user is None:
            if tenant_id is None:
                raise ValueError("Must provide user or tenant_id")
            user = User(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                email="auth-header@example.com",
                password_hash="hash",
                role="accountant",
                is_active=True,
                created_at=datetime.now(timezone.utc),
            )
            db.add(user)
            db.commit()

        token = create_access_token(data={"user_id": str(user.id), "tenant_id": str(user.tenant_id)})
        return {"Authorization": f"Bearer {token}"}
    return _auth_headers
