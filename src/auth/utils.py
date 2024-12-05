import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from jose import JWTError, jwt
from passlib.context import CryptContext

from src.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

RESET_TOKEN_EXPIRE_HOURS = 1


def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(data: dict) -> str:
    to_encode = data.copy()
    to_encode["jti"] = str(uuid.uuid4())
    expire = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


def generate_reset_token(user_id: str, email: str) -> str:
    if not user_id or not email:
        raise ValueError("user_id and email are required")

    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "jti": str(uuid.uuid4()),
        "type": "password_reset",
        "iat": now,
        "exp": now + timedelta(hours=RESET_TOKEN_EXPIRE_HOURS),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def verify_reset_token(token: str) -> dict:
    if not token:
        raise HTTPException(status_code=400, detail="Reset token is required")

    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=400, detail="Invalid or malformed reset token")

    token_type = payload.get("type")
    if token_type != "password_reset":
        raise HTTPException(status_code=400, detail="Token is not a password reset token")

    exp = payload.get("exp")
    if not validate_token_not_expired(exp):
        raise HTTPException(status_code=400, detail="Reset token has expired")

    user_id = payload.get("sub")
    email = payload.get("email")
    if not user_id or not email:
        raise HTTPException(status_code=400, detail="Reset token payload is incomplete")

    return {"user_id": user_id, "email": email}


def mask_email(email: str) -> str:
    if not email:
        return ""

    at_index = email.find("@")
    if at_index <= 1:
        return email

    local_part = email[:at_index]
    domain_part = email[at_index:]

    visible_chars = min(2, len(local_part))
    masked_local = local_part[:visible_chars] + "*" * (len(local_part) - visible_chars)
    return masked_local + domain_part


def validate_token_not_expired(exp: int | float | None) -> bool:
    if exp is None:
        return False
    now = datetime.now(timezone.utc)
    exp_dt = datetime.fromtimestamp(exp, tz=timezone.utc)
    return now < exp_dt
