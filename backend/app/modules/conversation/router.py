"""Conversation router (owner: Abi). Prefix /v1/conversation is frozen."""
from fastapi import APIRouter

from app.core.config import get_settings

router = APIRouter(prefix="/v1/conversation", tags=["conversation"])


@router.get("/status")
def status() -> dict:
    """Temporary development endpoint verifying router registration."""
    return {
        "module": "conversation",
        "owner": "Abi",
        "status": "scaffold",
        "mock_mode": get_settings().mock_mode,
    }
