import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from src.auth.models import User, RefreshToken
from src.auth.schemas import LoginRequest, RegisterRequest
from src.auth.utils import hash_password, verify_password, create_access_token, create_refresh_token
from src.auth.permission_checker import has_permission, get_permissions_for_role
from src.auth.password_policy import validate_password_strength, check_password_history
from src.auth.session_manager import SessionManager
from src.config import settings
from src.tenants.models import Tenant
from src.errors.base import NotFoundError, ConflictError, UnauthorizedError, ForbiddenError


SESSION_MANAGER = SessionManager()


def register(req: RegisterRequest, db: Session) -> dict:
    tenant = db.query(Tenant).filter(Tenant.slug == req.tenant_slug).first()
    if tenant is None:
        raise NotFoundError("Tenant", req.tenant_slug)

    existing = db.query(User).filter(User.tenant_id == tenant.id, User.email == req.email).first()
    if existing:
        raise ConflictError("User", f"Email {req.email} already exists")

    pw_result = validate_password_strength(req.password)
    if not pw_result.is_valid:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=pw_result.errors)

    password_hash = hash_password(req.password)
    user = User(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        email=req.email,
        password_hash=password_hash,
        role=req.role or "viewer",
        is_active=True,
        created_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    access_token = create_access_token(data={"user_id": str(user.id), "tenant_id": str(user.tenant_id)})
    refresh_token_str = create_refresh_token(data={"user_id": str(user.id), "tenant_id": str(user.tenant_id)})

    return {
        "user_id": str(user.id),
        "email": user.email,
        "role": user.role,
        "access_token": access_token,
        "refresh_token": refresh_token_str,
        "token_type": "bearer",
    }


def login(req: LoginRequest, db: Session) -> dict:
    tenant = db.query(Tenant).filter(Tenant.slug == req.tenant_slug).first()
    if tenant is None:
        raise UnauthorizedError("Invalid tenant slug")

    user = db.query(User).filter(User.tenant_id == tenant.id, User.email == req.email).first()
    if user is None or not verify_password(req.password, user.password_hash):
        raise UnauthorizedError("Invalid email or password")

    if not user.is_active:
        raise UnauthorizedError("User is inactive")

    access_token = create_access_token(data={"user_id": str(user.id), "tenant_id": str(user.tenant_id)})
    refresh_token_str = create_refresh_token(data={"user_id": str(user.id), "tenant_id": str(user.tenant_id)})

    refresh_token_record = RefreshToken(
        id=uuid.uuid4(),
        user_id=user.id,
        token=refresh_token_str,
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(refresh_token_record)
    db.commit()

    SESSION_MANAGER.create_session(str(user.id), str(user.tenant_id))

    return {"access_token": access_token, "refresh_token": refresh_token_str, "token_type": "bearer"}


def refresh_token(refresh_token_str: str, db: Session) -> dict:
    token_record = db.query(RefreshToken).filter(RefreshToken.token == refresh_token_str).first()
    if token_record is None:
        raise UnauthorizedError("Invalid refresh token")

    expires_at = token_record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < datetime.now(timezone.utc):
        db.delete(token_record)
        db.commit()
        raise UnauthorizedError("Refresh token expired")

    user = db.query(User).filter(User.id == token_record.user_id).first()
    if user is None or not user.is_active:
        raise UnauthorizedError("User not found or inactive")

    # INTENTIONAL BUG (Task 01): old refresh token is NOT deleted before issuing new one
    new_access_token = create_access_token(data={"user_id": str(user.id), "tenant_id": str(user.tenant_id)})
    new_refresh_token_str = create_refresh_token(data={"user_id": str(user.id), "tenant_id": str(user.tenant_id)})

    new_token_record = RefreshToken(
        id=uuid.uuid4(),
        user_id=user.id,
        token=new_refresh_token_str,
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(new_token_record)
    db.commit()

    return {"access_token": new_access_token, "refresh_token": new_refresh_token_str, "token_type": "bearer"}


def logout(refresh_token_str: str, db: Session) -> None:
    token_record = db.query(RefreshToken).filter(RefreshToken.token == refresh_token_str).first()
    if token_record:
        db.delete(token_record)
        db.commit()


def get_user(user_id: uuid.UUID, tenant_id: uuid.UUID, db: Session) -> User:
    user = db.query(User).filter(User.id == user_id, User.tenant_id == tenant_id).first()
    if user is None:
        raise NotFoundError("User", str(user_id))
    return user


def list_users(tenant_id: uuid.UUID, db: Session) -> list[User]:
    return db.query(User).filter(User.tenant_id == tenant_id).all()


def update_user_role(user_id: uuid.UUID, new_role: str, actor_role: str, db: Session) -> User:
    if not has_permission(actor_role, "users:manage"):
        raise ForbiddenError("users", "manage role")
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise NotFoundError("User", str(user_id))
    user.role = new_role
    db.commit()
    db.refresh(user)
    return user


def deactivate_user(user_id: uuid.UUID, actor_role: str, db: Session) -> User:
    if not has_permission(actor_role, "users:manage"):
        raise ForbiddenError("users", "deactivate")
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise NotFoundError("User", str(user_id))
    user.is_active = False
    SESSION_MANAGER.invalidate_user_sessions(str(user_id))
    db.commit()
    db.refresh(user)
    return user
