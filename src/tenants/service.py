import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from src.tenants.models import Tenant
from src.tenants.schemas import TenantCreate


def create_tenant(data: TenantCreate, db: Session) -> Tenant:
    existing = db.query(Tenant).filter(Tenant.slug == data.slug).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Tenant slug already exists")

    tenant = Tenant(
        id=uuid.uuid4(),
        name=data.name,
        slug=data.slug,
        is_active=True,
        created_at=datetime.now(timezone.utc),
    )
    db.add(tenant)
    db.commit()
    db.refresh(tenant)
    return tenant


def get_tenant(tenant_id: uuid.UUID, db: Session) -> Tenant:
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found")
    return tenant


def suspend_tenant(tenant_id: uuid.UUID, db: Session) -> Tenant:
    tenant = get_tenant(tenant_id, db)
    tenant.is_active = False
    tenant.suspended_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(tenant)
    return tenant


def reactivate_tenant(tenant_id: uuid.UUID, db: Session) -> Tenant:
    tenant = get_tenant(tenant_id, db)
    tenant.is_active = True
    tenant.suspended_at = None
    db.commit()
    db.refresh(tenant)
    return tenant
