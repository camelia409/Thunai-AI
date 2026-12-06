"""Voice router (owner: Janet). Prefix /v1/voice is frozen."""
from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response

from app.core.auth.tokens import require_roles
from app.core.config import get_settings
from app.core.contracts.schemas import (
    MAX_UPLOAD_BYTES, CallerContext, Language, Role, SpeechRequest, SpeechResponse, TranscriptionResponse,
)
from app.core.errors import ApiError

router = APIRouter(prefix="/v1/voice", tags=["voice"])
patient_only = require_roles(Role.patient)


@router.get("/status", include_in_schema=False)
def status() -> dict:
    """Temporary development endpoint (not part of the product contract)."""
    return {"module": "voice", "owner": "Janet", "status": "poc-mock", "mock_mode": get_settings().mock_mode}


@router.post("/transcribe", response_model=TranscriptionResponse)
async def transcribe(request: Request, audio: UploadFile = File(...), language: Language = Form(Language.auto),
                     caller: CallerContext = Depends(patient_only)) -> TranscriptionResponse:
    data = await audio.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise ApiError("PAYLOAD_TOO_LARGE")
    # Provider calls are blocking: run them off the event loop so one slow request cannot stall the server.
    return await run_in_threadpool(request.app.state.voice_service.transcribe, caller, data, audio.filename,
                                   audio.content_type, language.value)


@router.post("/speak", response_model=SpeechResponse)
def speak(body: SpeechRequest, request: Request, caller: CallerContext = Depends(patient_only)) -> SpeechResponse:
    return request.app.state.voice_service.speak(caller, body)


@router.get("/audio/{audio_id}")
def get_audio(audio_id: str, request: Request, caller: CallerContext = Depends(patient_only)) -> Response:
    data, media = request.app.state.voice_service.get_audio(caller, audio_id)
    return Response(content=data, media_type=media,
                    headers={"Cache-Control": "no-store",
                             "X-Thunai-Mock": str(getattr(request.app.state.voice_service.tts, "is_mock", True)).lower()})
