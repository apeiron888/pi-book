import uuid

import pytest
from fastapi import status
from sqlalchemy.exc import IntegrityError

from src.tenants.models import Tenant


def test_create_tenant_happy_path(db, make_tenant):
    tenant = make_tenant(name="Acme Corp", slug="acme-corp")
    assert tenant.id is not None
    assert tenant.name == "Acme Corp"
    assert tenant.slug == "acme-corp"
    assert tenant.is_active is True


def test_tenant_slug_unique(db, make_tenant):
    make_tenant(name="First", slug="same-slug")
    with pytest.raises(IntegrityError):
        make_tenant(name="Second", slug="same-slug")
        db.flush()


def test_tenant_default_active(db, make_tenant):
    tenant = make_tenant()
    assert tenant.is_active is True
    assert tenant.suspended_at is None


def test_create_tenant_via_api(client, db):
    response = client.post("/tenants", json={"name": "API Corp", "slug": "api-corp"})
    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert data["name"] == "API Corp"
    assert data["slug"] == "api-corp"
    assert data["is_active"] is True


def test_get_tenant_via_api(client, db, make_tenant):
    tenant = make_tenant(name="Get Test", slug="get-test")
    response = client.get(f"/tenants/{tenant.id}")
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["name"] == "Get Test"


def test_get_nonexistent_tenant_404(client, db):
    response = client.get(f"/tenants/{uuid.uuid4()}")
    assert response.status_code == status.HTTP_404_NOT_FOUND


def test_suspend_tenant_via_api(client, db, make_tenant):
    tenant = make_tenant(name="Suspend Test", slug="suspend-test")
    response = client.post(f"/tenants/{tenant.id}/suspend")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["is_active"] is False
    assert data["suspended_at"] is not None


def test_reactivate_tenant_via_api(client, db, make_tenant):
    tenant = make_tenant(name="Reactivate Test", slug="reactivate-test", is_active=False)
    response = client.post(f"/tenants/{tenant.id}/reactivate")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["is_active"] is True
    assert data["suspended_at"] is None


def test_create_tenant_duplicate_slug_409(client, db, make_tenant):
    make_tenant(name="Original", slug="dupe-slug")
    response = client.post("/tenants", json={"name": "Duplicate", "slug": "dupe-slug"})
    assert response.status_code == status.HTTP_409_CONFLICT
