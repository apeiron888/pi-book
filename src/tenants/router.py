import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.dependencies import get_db
from src.tenants.schemas import TenantCreate, TenantResponse
from src.tenants.service import create_tenant, get_tenant, suspend_tenant, reactivate_tenant

router = APIRouter(prefix="/tenants", tags=["tenants"])


@router.post("", response_model=TenantResponse, status_code=201)
def create(data: TenantCreate, db: Session = Depends(get_db)):
    return create_tenant(data, db)


@router.get("/{tenant_id}", response_model=TenantResponse)
def get(tenant_id: uuid.UUID, db: Session = Depends(get_db)):
    return get_tenant(tenant_id, db)


@router.post("/{tenant_id}/suspend", response_model=TenantResponse)
def suspend(tenant_id: uuid.UUID, db: Session = Depends(get_db)):
    return suspend_tenant(tenant_id, db)


@router.post("/{tenant_id}/reactivate", response_model=TenantResponse)
def reactivate(tenant_id: uuid.UUID, db: Session = Depends(get_db)):
    return reactivate_tenant(tenant_id, db)
