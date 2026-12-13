"""Local launch sessions for the hackathon demo (owner: Abi; drafted by Janet). SYNTHETIC identities only.

Lets the app open straight into Voice and Support without a typed token. Deliberately narrow:
  * OFF unless the launcher sets THUNAI_LOCAL_SESSIONS to a role list (e.g. "patient,caregiver") AND
    THUNAI_ENV is a demo environment. When off, the route does not exist (404).
  * Only the roles the operator listed can be issued; each maps to ONE fixed synthetic identity.
  * Only a trusted launch path: the TCP peer is loopback (the USB `adb reverse` tunnel and a same-machine
    browser both arrive as loopback), the Host header is a loopback name, any Origin must be same-origin,
    and a custom header is required (a web page on another site cannot send it without CORS approval).
  * Short-lived: THUNAI_LOCAL_SESSION_TTL seconds (default 3600, clamped 60..14400).
  * Tokens are returned only in the response body with Cache-Control: no-store. They are never logged,
    put in URLs, or compiled into any build. Existing token verification is unchanged.
"""
from __future__ import annotations

import os
from urllib.parse import urlsplit

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core.auth.demo_users import DEMO_USERS
from app.core.auth.tokens import DEMO_ENVS, issue_token
from app.core.errors import ApiError

# role -> the single synthetic identity that may be issued for it (a fixed allowlist, never client-chosen)
ROLE_IDENTITY = {"patient": "patient_a", "caregiver": "caregiver_a"}
LAUNCH_HEADER = "x-thunai-launch"
_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}


def enabled_roles() -> set[str]:
    """Roles the operator enabled for this run. Empty (the default) means the feature is off."""
    env = (os.getenv("THUNAI_ENV", "development").strip() or "development").lower()
    if env not in DEMO_ENVS:
        return set()
    raw = os.getenv("THUNAI_LOCAL_SESSIONS", "")
    return {r.strip().lower() for r in raw.split(",") if r.strip().lower() in ROLE_IDENTITY}


def session_ttl() -> int:
    try:
        ttl = int(os.getenv("THUNAI_LOCAL_SESSION_TTL", "3600"))
    except ValueError:
        ttl = 3600
    return max(60, min(ttl, 14400))


def _host_name(value: str) -> str:
    value = value.strip().lower()
    if value.startswith("["):  # [::1]:8010
        return value.split("]")[0] + "]"
    return value.split(":")[0]


def _trusted_launch_path(request: Request) -> bool:
    peer = request.client.host if request.client else ""
    if peer not in {"127.0.0.1", "::1"}:
        return False
    if _host_name(request.headers.get("host", "")) not in _LOOPBACK_HOSTS:
        return False
    if request.headers.get("x-forwarded-for") or request.headers.get("forwarded"):
        return False  # came through a proxy: not a direct local launch
    if request.headers.get(LAUNCH_HEADER) != "1":
        return False
    origin = request.headers.get("origin")
    if origin and urlsplit(origin).netloc.lower() != request.headers.get("host", "").lower():
        return False  # a page from another site
    return True


class LocalSessionRequest(BaseModel):
    role: str


def build_router(roles: set[str]) -> APIRouter:
    router = APIRouter(prefix="/v1/local", tags=["local-launch"], include_in_schema=False)

    @router.post("/session")
    def open_session(body: LocalSessionRequest, request: Request) -> JSONResponse:
        if not _trusted_launch_path(request):
            raise ApiError("FORBIDDEN")
        role = body.role.strip().lower()
        if role not in roles:  # not enabled by the operator for this run
            raise ApiError("FORBIDDEN")
        user = DEMO_USERS[ROLE_IDENTITY[role]]
        ttl = session_ttl()
        token = issue_token(user["user_id"], user["role"], user["patient_id"], ttl_seconds=ttl)
        return JSONResponse({"access_token": token, "role": role, "expires_in": ttl},
                            headers={"Cache-Control": "no-store"})

    return router
