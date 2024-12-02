from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    tenant_slug: str
    email: str
    password: str


class RegisterRequest(BaseModel):
    tenant_slug: str
    email: str
    password: str = Field(..., min_length=8)
    role: str | None = "viewer"


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str


class RefreshRequest(BaseModel):
    refresh_token: str


class UserResponse(BaseModel):
    id: str
    email: str
    role: str
    is_active: bool
