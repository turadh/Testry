"""Register and sign in."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import current_user
from app.models.user import User
from app.schemas.auth import LoginBody, RegisterBody, TokenResponse, UserPublic
from app.security import create_token, hash_password, verify_password

router = APIRouter()


@router.post("/register", response_model=UserPublic, status_code=201)
def register(body: RegisterBody, db: Session = Depends(get_db)) -> User:
    user = User(
        email=body.email,
        display_name=body.display_name.strip(),
        password_hash=hash_password(body.password),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="这个邮箱已经注册") from None
    db.refresh(user)
    return user


@router.post("/login", response_model=TokenResponse)
def login(body: LoginBody, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.scalar(select(User).where(User.email == body.email))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="邮箱或密码不正确")
    return TokenResponse(access_token=create_token(user.id))


@router.get("/me", response_model=UserPublic)
def me(user: User = Depends(current_user)) -> User:
    return user
