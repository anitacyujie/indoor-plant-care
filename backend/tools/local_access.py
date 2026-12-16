"""Synthetic Access identity for isolated local HTTP examples and tests."""

import json
import time
from contextlib import contextmanager
from functools import cache

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

ORIGIN = "https://workspace.example.test"
ISSUER = "https://synthetic.cloudflareaccess.com"
HEADER = "Cf-Access-Jwt-Assertion"
SETTINGS = {
    "ACCESS_ISSUER": ISSUER,
    "ACCESS_AUDIENCE": "catalogue",
    "OWNER_EMAIL": "owner@example.test",
    "APP_ORIGIN": ORIGIN,
}


class LocalAccess:
    """Issue application assertions and serve only the corresponding public key."""

    def __init__(self):
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def jwks(self):
        public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key()))
        return {"keys": [dict(public, kid="local", alg="RS256", use="sig")]}

    def assertion(self, **overrides):
        now = int(time.time())
        claims = {
            "iss": ISSUER, "aud": ["catalogue"], "type": "app",
            "sub": "synthetic-grower", "email": "owner@example.test",
            "iat": now, "nbf": now, "exp": now + 3600,
        }
        return jwt.encode(claims | overrides, self.key, algorithm="RS256", headers={"kid": "local"})


@cache
def _guide_provider():
    """Keep one synthetic key per interpreter while the verifier caches its JWK."""
    return LocalAccess()


@contextmanager
def local_owner():
    """Run a guide in its own process with a disposable, signed-in catalogue."""
    import os
    from unittest.mock import patch

    from fastapi.testclient import TestClient
    from sqlalchemy.orm import Session
    from sqlalchemy.pool import StaticPool

    from app.core.database import Base, create_db_engine, get_session
    from app.main import app

    provider = _guide_provider()
    engine = create_db_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False},
    )

    def session():
        with Session(engine) as db:
            yield db

    try:
        Base.metadata.create_all(engine)
        with (
            patch.dict(os.environ, SETTINGS),
            patch.dict(app.dependency_overrides, {get_session: session}),
            patch.object(jwt.PyJWKClient, "fetch_data", provider.jwks),
            TestClient(app, base_url=ORIGIN, headers={
                "Origin": ORIGIN, HEADER: provider.assertion(),
            }) as client,
        ):
            with patch("socket.socket.connect", side_effect=ValueError("network disabled")):
                client.post("/session").raise_for_status()
                yield client
    finally:
        engine.dispose()
