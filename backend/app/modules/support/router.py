"""Support router (owner: Rishi). Prefix /v1/support is frozen."""
from fastapi import APIRouter

from app.core.config import get_settings

router = APIRouter(prefix="/v1/support", tags=["support"])


@router.get("/status")
def status() -> dict:
    """Temporary development endpoint verifying router registration."""
    return {
        "module": "support",
        "owner": "Rishi",
        "status": "scaffold",
        "mock_mode": get_settings().mock_mode,
    }
