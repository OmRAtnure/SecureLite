from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import crypto
from .config import custody_key, jwt_key, number
from .database import session
from .models import User
from .schemas import Registration, Token, UserView

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])
DB = Annotated[Session, Depends(session)]
passwords = PasswordHasher(type=Type.ID)
dummy_hash = passwords.hash(str(uuid4()))
oauth = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


@router.post("/register", response_model=UserView, status_code=201)
def register(body: Registration, db: DB):
    username = body.username.lower()
    if db.scalar(select(User.id).where(User.username == username)):
        raise HTTPException(409, "Username unavailable")
    user_id = uuid4()
    public, private = crypto.kem.generate_keypair()
    user = User(id=user_id, username=username, password_hash=passwords.hash(body.password.get_secret_value()),
                kem_public_key=public, encrypted_kem_private_key=crypto.seal(
                    custody_key(), private, crypto.context("private", user_id)))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Username unavailable") from None
    return user


@router.post("/login", response_model=Token)
def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], db: DB):
    user = db.scalar(select(User).where(User.username == form.username.lower()))
    try:
        if len(form.password) > 128:
            raise VerificationError()
        passwords.verify(user.password_hash if user else dummy_hash, form.password)
    except VerificationError:
        raise HTTPException(401, "Invalid credentials") from None
    if user is None:
        raise HTTPException(401, "Invalid credentials")
    now = datetime.now(UTC)
    expiry = now + timedelta(minutes=number("ACCESS_TOKEN_EXPIRE_MINUTES", 30, 1440))
    token = jwt.encode({"sub": str(user.id), "iat": now, "exp": expiry, "iss": "secureshare-lite"},
                       jwt_key(), algorithm="HS256")
    return Token(access_token=token)


def current_user(db: DB, token: Annotated[str, Depends(oauth)]):
    try:
        claims = jwt.decode(token, jwt_key(), algorithms=["HS256"], issuer="secureshare-lite",
                            options={"require": ["exp", "iat", "sub"]})
        user = db.get(User, UUID(claims["sub"]))
    except (ValueError, jwt.InvalidTokenError):
        user = None
    if user is None:
        raise HTTPException(401, "Invalid credentials", headers={"WWW-Authenticate": "Bearer"})
    return user


Actor = Annotated[User, Depends(current_user)]


@router.get("/me", response_model=UserView)
def me(user: Actor):
    return user
