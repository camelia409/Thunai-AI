"""Voice router (owner: Janet). Prefix /v1/voice is frozen."""
from fastapi import APIRouter

from app.core.config import get_settings

router = APIRouter(prefix="/v1/voice", tags=["voice"])


@router.get("/status")
def status() -> dict:
    """Temporary development endpoint verifying router registration."""
    return {
        "module": "voice",
        "owner": "Janet",
        "status": "scaffold",
        "mock_mode": get_settings().mock_mode,
    }
