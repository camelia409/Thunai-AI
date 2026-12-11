"""PROTOTYPE-ONLY demo authentication: HS256 signed, expiring bearer tokens
for synthetic users (owner: Abi). Not a production identity system.

Identity (user, role, patient scope) comes only from a verified token that also
matches the demo role assignments. Client-supplied patient IDs are never used.
"""
from __future__ import annotations

import os
import time

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.auth.demo_users import ASSIGNMENTS
from app.core.contracts.schemas import CallerContext, Role
from app.core.errors import ApiError

DEMO_INSECURE_SECRET = "thunai-demo-only-insecure-secret-do-not-use"
DEMO_ENVS = {"development", "test", "demo"}


def release_simulation_allowed() -> bool:
    """I06 server-side guard: legacy release may be SIMULATED only in local synthetic demo environments.
    Read at call time from THUNAI_ENV (allowlist; unknown names such as staging, production or a typo
    are refused). Mock mode deliberately does NOT widen this: a staging or production server running
    with MOCK_MODE=true must still never simulate a release, even with stored approvals."""
    env = (os.getenv("THUNAI_ENV", "development").strip() or "development").lower()
    return env in DEMO_ENVS
ISSUER = "thunai-demo"
_bearer = HTTPBearer(auto_error=False)


def signing_secret() -> str:
    secret = os.getenv("THUNAI_AUTH_SECRET", "").strip()
    env = os.getenv("THUNAI_ENV", "development").strip() or "development"
    if env not in DEMO_ENVS and (not secret or secret == DEMO_INSECURE_SECRET or len(secret) < 32):
        raise RuntimeError("THUNAI_AUTH_SECRET must be a strong secret outside demo environments")
    return secret or DEMO_INSECURE_SECRET


def issue_token(user_id: str, role: str, patient_id: str, ttl_seconds: int = 3600,
                now: int | None = None) -> str:
    now = int(time.time()) if now is None else now
    claims = {"sub": user_id, "role": role, "patient_id": patient_id,
              "iss": ISSUER, "iat": now, "exp": now + ttl_seconds}
    return jwt.encode(claims, signing_secret(), algorithm="HS256")


def verify_token(token: str) -> CallerContext:
    try:
        claims = jwt.decode(token, signing_secret(), algorithms=["HS256"], issuer=ISSUER,
                            options={"require": ["sub", "role", "patient_id", "exp", "iat"]})
        caller = CallerContext(user_id=claims["sub"], role=claims["role"], patient_id=claims["patient_id"])
    except Exception as exc:  # invalid signature, expired, malformed, bad claims
        raise ApiError("UNAUTHENTICATED") from exc
    if ASSIGNMENTS.get(caller.user_id) != (caller.role.value, caller.patient_id):
        raise ApiError("UNAUTHENTICATED")
    return caller


def get_caller(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> CallerContext:
    if creds is None or creds.scheme.lower() != "bearer":
        raise ApiError("UNAUTHENTICATED")
    return verify_token(creds.credentials)


def require_roles(*roles: Role):
    def dep(caller: CallerContext = Depends(get_caller)) -> CallerContext:
        if caller.role not in roles:
            raise ApiError("FORBIDDEN")
        return caller
    return dep
