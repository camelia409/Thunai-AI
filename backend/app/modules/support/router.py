"""Support router (owner: Rishi). Prefix /v1/support is frozen."""
import io
import wave
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import Response

from app.core.auth.tokens import require_roles
from app.core.config import get_settings
from app.core.contracts.schemas import (
    MAX_UPLOAD_BYTES, CallerContext, ConsentListResponse, ConsentState, ConsentUpdateRequest, EmotionEvent, Id,
    LegacyConfirmRequest, LegacyConfirmResponse, LegacyListResponse, LegacyMessage, LegacyUpdateRequest,
    MoodCreateRequest, MoodListResponse, ResolvedLanguage, Role,
)
from app.core.errors import ApiError

router = APIRouter(prefix="/v1/support", tags=["support"])
patient = require_roles(Role.patient)
patient_or_caregiver = require_roles(Role.patient, Role.caregiver)
LEGACY_FORMATS = {"wav", "webm", "ogg", "m4a", "mp3"}


def svc(request: Request):
    return request.app.state.support_service


@router.get("/status", include_in_schema=False)
def status() -> dict:
    """Temporary development endpoint (not part of the product contract)."""
    return {"module": "support", "owner": "Rishi", "status": "poc", "mock_mode": get_settings().mock_mode}


@router.get("/mood", response_model=MoodListResponse)
def list_mood(request: Request, from_: datetime | None = Query(None, alias="from"), to: datetime | None = None,
              limit: int = Query(50, ge=1, le=200), caller: CallerContext = Depends(patient_or_caregiver)):
    items = svc(request).list_mood(caller, from_, to, limit)
    return MoodListResponse(items=items, count=len(items))


@router.post("/mood", response_model=EmotionEvent, status_code=201)
def create_mood(body: MoodCreateRequest, request: Request, caller: CallerContext = Depends(patient)):
    return svc(request).create_mood(caller, body)


@router.get("/consent", response_model=ConsentListResponse)
def get_consent(request: Request, caller: CallerContext = Depends(patient_or_caregiver)):
    return ConsentListResponse(items=svc(request).list_consent(caller))


@router.put("/consent", response_model=ConsentState)
def put_consent(body: ConsentUpdateRequest, request: Request, caller: CallerContext = Depends(patient)):
    return svc(request).update_consent(caller, body)


@router.get("/legacy", response_model=LegacyListResponse)
def list_legacy(request: Request, caller: CallerContext = Depends(patient)):
    return LegacyListResponse(items=svc(request).list_legacy(caller))


@router.post("/legacy", response_model=LegacyMessage, status_code=201)
async def create_legacy(request: Request, audio: UploadFile = File(...), title: str = Form(..., min_length=1, max_length=120),
                        language: ResolvedLanguage = Form(...), original_recording: bool = Form(...),
                        trusted_contact_id: Id | None = Form(None), caller: CallerContext = Depends(patient)):
    if original_recording is not True:
        raise ApiError("VALIDATION_ERROR")
    data = await audio.read(MAX_UPLOAD_BYTES + 1)
    if not data:
        raise ApiError("VALIDATION_ERROR")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ApiError("PAYLOAD_TOO_LARGE")
    name = audio.filename or ""
    fmt = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if fmt not in LEGACY_FORMATS:
        raise ApiError("UNSUPPORTED_MEDIA_TYPE")
    if fmt == "wav":
        try:
            with wave.open(io.BytesIO(data)) as wav:
                frames = wav.getnframes()
                frame_size = wav.getnchannels() * wav.getsampwidth()
                if not frames or len(wav.readframes(frames)) != frames * frame_size:
                    raise ApiError("VALIDATION_ERROR")
                duration = max(1, frames * 1000 // wav.getframerate())
        except (EOFError, ValueError, wave.Error) as exc:
            raise ApiError("VALIDATION_ERROR") from exc
    else:  # Preserve the prototype's estimate for compressed audio at 128 kbps.
        duration = max(1, len(data) * 8 // 128)
    return svc(request).create_legacy(caller, audio=data, fmt=fmt, duration_ms=duration, title=title,
                                      language=language.value, trusted_contact_id=trusted_contact_id)


@router.patch("/legacy/{legacy_id}", response_model=LegacyMessage)
def update_legacy(legacy_id: Id, body: LegacyUpdateRequest, request: Request, caller: CallerContext = Depends(patient)):
    return svc(request).update_legacy(caller, legacy_id, body)


@router.delete("/legacy/{legacy_id}", status_code=204)
def delete_legacy(legacy_id: Id, request: Request, caller: CallerContext = Depends(patient)):
    svc(request).delete_legacy(caller, legacy_id)
    return Response(status_code=204)


@router.post("/legacy/{legacy_id}/confirm", response_model=LegacyConfirmResponse)
def confirm_legacy(legacy_id: Id, body: LegacyConfirmRequest, request: Request,
                   caller: CallerContext = Depends(require_roles(Role.trusted_contact))):
    return svc(request).confirm_legacy(caller, legacy_id, body)
