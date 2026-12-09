"""Conversation router (owner: Abi). Prefix /v1/conversation is frozen."""
from fastapi import APIRouter, Depends, Query, Request

from app.core.auth.tokens import require_roles
from app.core.config import get_settings
from app.core.contracts.schemas import (MEMORY_DELETE_CONFIRMATION, CallerContext, ConversationRequest,
                                       ConversationResponse, MemoryDeletionResponse, Role)
from app.core.errors import ApiError

router = APIRouter(prefix="/v1/conversation", tags=["conversation"])


@router.get("/status", include_in_schema=False)
def status() -> dict:
    """Temporary development endpoint (not part of the product contract)."""
    return {"module": "conversation", "owner": "Abi", "status": "poc", "mock_mode": get_settings().mock_mode}


@router.post("/reply", response_model=ConversationResponse)
def reply(body: ConversationRequest, request: Request,
          caller: CallerContext = Depends(require_roles(Role.patient))) -> ConversationResponse:
    return request.app.state.conversation_service.reply(caller, body)


@router.delete("/memory", response_model=MemoryDeletionResponse)
def delete_memory(request: Request, confirm: str | None = Query(default=None),
                  caller: CallerContext = Depends(require_roles(Role.patient))) -> MemoryDeletionResponse:
    """A05-D: the patient deletes ALL of their own conversation memories and turns memory consent off.
    Requires ?confirm=delete-my-memories exactly. Identity comes only from the bearer token."""
    if confirm != MEMORY_DELETE_CONFIRMATION:
        raise ApiError("VALIDATION_ERROR")
    return request.app.state.conversation_service.delete_memories(caller)
