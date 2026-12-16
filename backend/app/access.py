"""Require a Google owner's signed Access application token."""

import hashlib
import os
import re
import secrets
from datetime import UTC, datetime
from functools import lru_cache

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Mapped, mapped_column

from app.core import config  # noqa: F401  Load local environment before the database.
from app.core.api import SessionDep
from app.core.database import Base

router = APIRouter()
LIFETIME = 30 * 24 * 60 * 60
COOKIE = "__Host-workspace"


@lru_cache(maxsize=1)
def signing_keys(issuer: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{issuer}/cdn-cgi/access/certs", timeout=5)


def owner(request: Request) -> dict:
    issuer = os.getenv("ACCESS_ISSUER", "")
    audience = os.getenv("ACCESS_AUDIENCE")
    email = os.getenv("OWNER_EMAIL")
    origin = os.getenv("APP_ORIGIN")
    if (not re.fullmatch(r"https://[a-z0-9-]+\.cloudflareaccess\.com", issuer)
            or not audience or not email or not origin):
        raise HTTPException(503, "Private access unavailable")
    if request.method != "GET" and request.headers.get("origin") != origin:
        raise HTTPException(403, "Same origin required")
    token = request.headers.get("Cf-Access-Jwt-Assertion")
    if not token:
        raise HTTPException(401, "Sign in required")
    try:
        key = signing_keys(issuer).get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token, key.key, algorithms=["RS256"], issuer=issuer, audience=audience,
            options={"require": ["exp", "iat", "sub", "email", "type"]},
        )
    except jwt.PyJWKClientConnectionError:
        raise HTTPException(503, "Private access unavailable") from None
    except (jwt.PyJWTError, ValueError, TypeError, OverflowError):
        raise HTTPException(401, "Invalid assertion") from None
    if claims["type"] != "app" or not claims["sub"] or claims["email"] != email:
        raise HTTPException(403, "Owner required")
    return claims


class OwnerSession(Base):
    __tablename__ = "owner_sessions"

    digest: Mapped[str] = mapped_column(primary_key=True)
    subject: Mapped[str]
    expires_at: Mapped[int]
    revoked_at: Mapped[int | None]


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def require_session(request: Request, db: SessionDep, claims: dict = Depends(owner)) -> OwnerSession:
    session = db.get(OwnerSession, digest(request.cookies.get(COOKIE, "")))
    if (not session or session.subject != claims["sub"] or session.revoked_at is not None
            or session.expires_at <= datetime.now(UTC).timestamp()):
        raise HTTPException(401, "Sign in required")
    return session


@router.post("/session", status_code=204)
def sign_in(response: Response, db: SessionDep, claims: dict = Depends(owner)) -> None:
    # Access can still accept old credentials for up to 30 seconds after logout.
    now = int(datetime.now(UTC).timestamp())
    last_logout = db.scalar(select(func.max(OwnerSession.revoked_at)))
    if last_logout is not None and int(claims["iat"]) <= last_logout + 30:
        raise HTTPException(401, "Sign in again after Access logout")
    db.execute(delete(OwnerSession).where(
        OwnerSession.expires_at <= now, OwnerSession.revoked_at.is_(None)
    ))
    token = secrets.token_urlsafe()
    db.add(OwnerSession(digest=digest(token), subject=claims["sub"],
                        expires_at=now + LIFETIME))
    db.commit()
    response.set_cookie(COOKIE, token, max_age=LIFETIME, secure=True, httponly=True, samesite="strict")


@router.post("/logout", status_code=204)
def sign_out(response: Response, db: SessionDep, session: OwnerSession = Depends(require_session)) -> None:
    session.revoked_at = int(datetime.now(UTC).timestamp())
    db.commit()
    response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="strict")
