"""Conversation router (owner: Abi). Prefix /v1/conversation is frozen."""
from fastapi import APIRouter, Depends, Request

from app.core.auth.tokens import require_roles
from app.core.config import get_settings
from app.core.contracts.schemas import CallerContext, ConversationRequest, ConversationResponse, Role

router = APIRouter(prefix="/v1/conversation", tags=["conversation"])


@router.get("/status", include_in_schema=False)
def status() -> dict:
    """Temporary development endpoint (not part of the product contract)."""
    return {"module": "conversation", "owner": "Abi", "status": "poc", "mock_mode": get_settings().mock_mode}


@router.post("/reply", response_model=ConversationResponse)
def reply(body: ConversationRequest, request: Request,
          caller: CallerContext = Depends(require_roles(Role.patient))) -> ConversationResponse:
    return request.app.state.conversation_service.reply(caller, body)
