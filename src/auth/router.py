from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.auth.schemas import LoginRequest, RefreshRequest, TokenResponse
from src.auth.service import login, refresh_token
from src.dependencies import get_db

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login_endpoint(req: LoginRequest, db: Session = Depends(get_db)):
    return login(req, db)


@router.post("/refresh", response_model=TokenResponse)
def refresh_endpoint(req: RefreshRequest, db: Session = Depends(get_db)):
    return refresh_token(req.refresh_token, db)
