import os
import jwt

from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from pwdlib import PasswordHash

from fastapi import Depends, HTTPException
from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials
)

from sqlalchemy.orm import Session

from database import get_db
from models import User


load_dotenv()

JWT_SECRET = os.getenv("JWT_SECRET")

JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")

ACCESS_TOKEN_EXPIRE_MINUTES = int(
    os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440")
)

if not JWT_SECRET or len(JWT_SECRET) < 32:
    raise ValueError("Configure a secure JWT_SECRET")

if ACCESS_TOKEN_EXPIRE_MINUTES <= 0:
    raise ValueError("Token lifetime must be positive")

if JWT_ALGORITHM != "HS256":
    raise ValueError("Only HS256 is supported")


password_hasher = PasswordHash.recommended()

DUMMY_HASH = password_hasher.hash(
    "dummy-password-for-verification"
)

bearer_scheme = HTTPBearer(auto_error=False)


# Hash password
def hash_password(password: str):

    return password_hasher.hash(password)


# Verify password
def verify_password(password: str, hashed_password: str):

    return password_hasher.verify(
        password,
        hashed_password
    )


# Generate JWT token
def create_access_token(user_id: str):

    now = datetime.now(timezone.utc)

    payload = {
        "sub": user_id,
        "iat": now,
        "exp": now + timedelta(
            minutes=ACCESS_TOKEN_EXPIRE_MINUTES
        ),
        "iss": "twiggy-genie",
        "aud": "twiggy-api"
    }

    return jwt.encode(
        payload,
        JWT_SECRET,
        algorithm=JWT_ALGORITHM
    )


def authentication_error():

    return HTTPException(
        status_code=401,
        detail="Invalid or expired authentication token",
        headers={"WWW-Authenticate": "Bearer"}
    )


# Validate JWT token
def get_user_from_token(token: str, db: Session):

    try:

        payload = jwt.decode(
            token,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM],
            issuer="twiggy-genie",
            audience="twiggy-api",
            options={
                "require": ["sub", "iat", "exp", "iss", "aud"]
            }
        )

        user_id = payload["sub"]

    except jwt.InvalidTokenError:

        raise authentication_error()

    user = db.get(User, user_id)

    if user is None:
        raise authentication_error()

    return user


# Get authenticated user
def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db)
):

    if credentials is None:
        raise authentication_error()

    return get_user_from_token(
        credentials.credentials,
        db
    )