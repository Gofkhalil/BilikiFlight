import secrets
from datetime import datetime, timedelta, timezone
import hmac
import jwt
from fastapi import Depends, HTTPException, Request
from argon2 import PasswordHasher, exceptions as argon2_exceptions
from sqlalchemy.orm import Session
from .config import get_settings
from .db import get_db
from .models import User, SessionVersion

_password = PasswordHasher(time_cost=2, memory_cost=65536, parallelism=2)


def hash_password(password: str) -> str:
    return _password.hash(password)


def verify_password(raw: str, hashed: str) -> bool:
    try:
        return _password.verify(hashed, raw)
    except (argon2_exceptions.VerifyMismatchError, argon2_exceptions.VerificationError):
        return False


def make_token(user_id: str, version: int = 0) -> str:
    return jwt.encode(
        {
            "sub": user_id,
            "ver": version,
            "exp": datetime.now(timezone.utc) + timedelta(days=3),
        },
        get_settings().JWT_SECRET,
        algorithm="HS256",
    )


def auth_required(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get("bf_session")
    if not token:
        raise HTTPException(401, "Connexion requise")
    try:
        claims = jwt.decode(token, get_settings().JWT_SECRET, algorithms=["HS256"])
        user = db.get(User, claims["sub"])
        if not user:
            raise ValueError("Session invalide")
        version = db.get(SessionVersion, user.id)
        if claims.get("ver", 0) != (version.version if version else 0):
            raise ValueError()
        return user
    except (jwt.PyJWTError, ValueError, KeyError):
        raise HTTPException(401, "Session expirée ou invalide")


def guard_csrf(request: Request):
    cookie = request.cookies.get("bf_csrf", "")
    header = request.headers.get("x-csrf-token", "")
    origin = request.headers.get("origin")
    if not cookie or not header or not hmac.compare_digest(cookie, header):
        raise HTTPException(403, "Jeton CSRF manquant ou invalide")
    if origin and origin.rstrip("/") not in get_settings().origins:
        raise HTTPException(403, "Origine non autorisée")


def set_session(response, user_id: str, version: int = 0):
    s = get_settings()
    response.set_cookie(
        "bf_session",
        make_token(user_id, version),
        httponly=True,
        secure=s.COOKIE_SECURE,
        samesite="lax",
        max_age=3 * 86400,
        path="/",
    )
    response.set_cookie(
        "bf_csrf",
        secrets.token_urlsafe(32),
        httponly=False,
        secure=s.COOKIE_SECURE,
        samesite="lax",
        max_age=3 * 86400,
        path="/",
    )
