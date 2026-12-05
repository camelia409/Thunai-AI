"""Voice service (owner: Janet). Validation, temp-file handling, owner-scoped audio store."""
from __future__ import annotations

import io
import os
import tempfile
import threading
import wave
from datetime import timedelta

from app.core.contracts.interfaces import SpeechToText, TextToSpeech
from app.core.contracts.schemas import (
    MAX_TRANSCRIBE_MS, MAX_UPLOAD_BYTES, TTS_AUDIO_TTL_SECONDS, CallerContext, SpeechRequest, SpeechResponse,
    TranscriptionResponse,
)
from app.core.errors import ApiError
from app.core.ids import new_id, utcnow

EXT_FORMATS = {"wav", "webm", "ogg", "m4a", "mp3"}
MIME_FORMATS = {"audio/wav": "wav", "audio/x-wav": "wav", "audio/wave": "wav", "audio/webm": "webm",
                "audio/ogg": "ogg", "audio/mp4": "m4a", "audio/m4a": "m4a", "audio/x-m4a": "m4a",
                "audio/mpeg": "mp3", "audio/mp3": "mp3"}
MEDIA = {"mp3": "audio/mpeg", "wav": "audio/wav"}


def detect_format(filename: str | None, content_type: str | None) -> str:
    ext = (filename or "").rsplit(".", 1)[-1].lower() if "." in (filename or "") else ""
    fmt = ext if ext in EXT_FORMATS else MIME_FORMATS.get((content_type or "").split(";")[0].strip().lower())
    if not fmt:
        raise ApiError("UNSUPPORTED_MEDIA_TYPE")
    return fmt


def wav_duration_ms(data: bytes) -> int | None:
    try:
        with wave.open(io.BytesIO(data)) as w:
            return int(w.getnframes() * 1000 / w.getframerate())
    except Exception:  # noqa: BLE001 - not a readable wav
        return None


class VoiceService:
    def __init__(self, stt: SpeechToText, tts: TextToSpeech):
        self.stt, self.tts = stt, tts
        self._audio: dict[str, dict] = {}
        self._lock = threading.Lock()

    def transcribe(self, caller: CallerContext, data: bytes, filename: str | None, content_type: str | None,
                   language: str) -> TranscriptionResponse:
        if not data:
            raise ApiError("VALIDATION_ERROR")
        if len(data) > MAX_UPLOAD_BYTES:
            raise ApiError("PAYLOAD_TOO_LARGE")
        fmt = detect_format(filename, content_type)
        dur = wav_duration_ms(data) if fmt == "wav" else None
        if fmt == "wav" and dur is None:
            raise ApiError("UNSUPPORTED_MEDIA_TYPE")
        if dur is not None and dur > MAX_TRANSCRIBE_MS:
            raise ApiError("PAYLOAD_TOO_LARGE")
        fd, path = tempfile.mkstemp(suffix=f".{fmt}", prefix="thunai_stt_")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            result = self.stt.transcribe(path, language)
        finally:
            os.remove(path)  # never persisted
        return result.model_copy(update={"duration_ms": dur if dur is not None else result.duration_ms})

    def speak(self, caller: CallerContext, req: SpeechRequest) -> SpeechResponse:
        audio = self.tts.synthesize(req.text, req.language, req.voice, req.format)
        audio_id, now = new_id("aud"), utcnow()
        expires = now + timedelta(seconds=TTS_AUDIO_TTL_SECONDS)
        with self._lock:
            self._sweep()
            self._audio[audio_id] = {"user_id": caller.user_id, "patient_id": caller.patient_id,
                                     "bytes": audio, "format": req.format.value, "expires_at": expires}
        dur = wav_duration_ms(audio) or round(len(audio) / 417 * 26)
        return SpeechResponse(audio_id=audio_id, audio_url=f"/v1/voice/audio/{audio_id}", format=req.format,
                              duration_ms=dur, expires_at=expires, mock=getattr(self.tts, "is_mock", True))

    def get_audio(self, caller: CallerContext, audio_id: str) -> tuple[bytes, str]:
        with self._lock:
            self._sweep()
            item = self._audio.get(audio_id)
        if not item or (item["user_id"], item["patient_id"]) != (caller.user_id, caller.patient_id):
            raise ApiError("NOT_FOUND")
        return item["bytes"], MEDIA[item["format"]]

    def _sweep(self) -> None:
        now = utcnow()
        for k in [k for k, v in self._audio.items() if v["expires_at"] <= now]:
            del self._audio[k]
