"""Live voice adapters (owner: Janet).

STT: Sarvam (primary) -> Groq Whisper (fallback).
TTS: Sarvam Bulbul v3 (primary) -> Edge-TTS (fallback, mp3 only).

Rules:
* Mocks are used only in mock mode, or when "mock" is explicitly selected. A live selection with no usable
  key raises PROVIDER_UNAVAILABLE - it never returns mock text or audio.
* Every request has a total time budget; each network call has its own timeout; HTTP clients are closed.
* Sarvam reports no confidence score, so the UI must always let the patient confirm the transcript.
"""
from __future__ import annotations

import asyncio
import base64
import io
import logging
import math
import os
import re
import time
from contextlib import contextmanager
from typing import Callable

from app.core.contracts.schemas import (
    OutputAudioFormat, ResolvedLanguage, StockVoice, TranscriptionResponse,
)
from app.core.errors import ApiError
from app.modules.voice.providers import MockSTT, MockTTS

log = logging.getLogger("thunai.voice")

SARVAM_STT_URL = "https://api.sarvam.ai/speech-to-text"
SARVAM_TTS_URL = "https://api.sarvam.ai/text-to-speech"
GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
DEFAULT_GROQ_MODEL = "whisper-large-v3"
DEFAULT_SARVAM_TTS_MODEL = "bulbul:v3"

CALL_TIMEOUT = 8.0    # seconds, one network call
TOTAL_BUDGET = 18.0   # seconds, one whole request across retries and fallbacks
UNREPORTED_CONFIDENCE = 0.7  # Sarvam gives no score; not a measurement

TAMIL = re.compile(r"[஀-௿]")
LATIN = re.compile(r"[A-Za-z]")

class Deadline:
    def __init__(self, total: float = TOTAL_BUDGET):
        self._end = time.monotonic() + total

    def timeout(self) -> float:
        """Timeout for the next call; raises once the budget is spent."""
        left = self._end - time.monotonic()
        if left <= 0.5:
            raise TimeoutError("voice request budget exhausted")
        return min(CALL_TIMEOUT, left)


@contextmanager
def _http(client):
    """Yield the injected client (tests), or a new one that is always closed."""
    if client is not None:
        yield client
        return
    import httpx
    with httpx.Client() as own:
        yield own


def clean(text: str) -> str:
    """Strip Whisper control tokens like <|ta|> and collapse whitespace."""
    return re.sub(r"\s+", " ", re.sub(r"<\|[^|>]*\|>", "", text or "")).strip()


def resolve_language(text: str, provider_lang: str, hint: str) -> ResolvedLanguage:
    """Map a transcript to ta / en / mixed (the only languages the contract allows)."""
    tamil, latin = len(TAMIL.findall(text)), len(LATIN.findall(text))
    if tamil and latin and latin > tamil * 0.3:
        return ResolvedLanguage.mixed
    if tamil:
        return ResolvedLanguage.ta
    if latin and (provider_lang.lower().startswith(("ta", "tamil")) or hint == "mixed"):
        return ResolvedLanguage.mixed  # Tamil spoken, written in English letters (Tanglish)
    return ResolvedLanguage.en


def voice_language(text: str) -> ResolvedLanguage:
    """The script decides the voice: any Tamil letters need a Tamil voice, Latin-only text an Indian English one."""
    return ResolvedLanguage.ta if TAMIL.search(text) else ResolvedLanguage.en


def _response(text: str, provider_lang: str, hint: str, confidence: float) -> TranscriptionResponse:
    return TranscriptionResponse(transcript=text[:2000], language=resolve_language(text, provider_lang, hint),
                                 confidence=confidence if text else 0.0, duration_ms=0, mock=False)


def _read(path: str) -> tuple[bytes, str]:
    with open(path, "rb") as fh:
        return fh.read(), os.path.basename(path)


class SarvamSTT:
    name, is_mock = "sarvam", False

    def __init__(self, api_key: str, client=None):
        self.api_key, self._client = api_key, client

    def transcribe(self, audio_path: str, language_hint: str, deadline: Deadline | None = None) -> TranscriptionResponse:
        deadline = deadline or Deadline()
        audio, filename = _read(audio_path)
        code = {"ta": "ta-IN", "en": "en-IN", "mixed": "ta-IN"}.get(language_hint, "unknown")
        with _http(self._client) as client:
            r = client.post(SARVAM_STT_URL, headers={"api-subscription-key": self.api_key},
                            # codemix: English words stay in English letters inside Tamil speech
                            data={"language_code": code, "mode": "codemix"},
                            files={"file": (filename, audio)},
                            timeout=deadline.timeout())
            r.raise_for_status()
            j = r.json()
        return _response(clean(j.get("transcript")), str(j.get("language_code") or ""), language_hint,
                         UNREPORTED_CONFIDENCE)


class GroqSTT:
    name, is_mock = "groq", False

    def __init__(self, api_key: str, model: str = "", client=None):
        self.api_key, self.model, self._client = api_key, model or DEFAULT_GROQ_MODEL, client

    def _once(self, client, audio: bytes, filename: str, language: str, timeout: float):
        data = {"model": self.model, "response_format": "verbose_json", "temperature": "0"}  # no prompt: on silence Whisper reads it back
        if language:
            data["language"] = language
        r = client.post(GROQ_URL, headers={"Authorization": f"Bearer {self.api_key}"},
                        files={"file": (filename, audio)}, data=data, timeout=timeout)
        r.raise_for_status()
        j = r.json()
        segs = j.get("segments") or []
        avg = sum(s.get("avg_logprob", 0) for s in segs) / len(segs) if segs else -2.0
        no_speech = max((s.get("no_speech_prob", 0) for s in segs), default=1.0)
        text = clean(j.get("text"))
        if not re.search(r"\w", text):  # only punctuation, e.g. "." on silence
            text = ""
        return text, str(j.get("language", "")), bool(text) and avg > -1.0 and no_speech < 0.6, avg

    def transcribe(self, audio_path: str, language_hint: str, deadline: Deadline | None = None) -> TranscriptionResponse:
        deadline = deadline or Deadline()
        audio, filename = _read(audio_path)
        forced = language_hint if language_hint in ("ta", "en") else ""
        with _http(self._client) as client:
            text, lang, ok, avg = self._once(client, audio, filename, forced, deadline.timeout())
            if ok and not forced and lang.lower() not in ("tamil", "ta", "english", "en", ""):
                # One re-read only, and only of a confident read: Whisper sometimes labels accented Tamil as
                # Hindi etc. Forcing Tamil on noise makes it invent confident Tamil words.
                text, lang, ok, avg = self._once(client, audio, filename, "ta", deadline.timeout())
        if not ok:
            # Whisper makes up words from silence and noise, so an unreliable read is treated as silence:
            # empty text, and the app says it could not hear anything.
            return _response("", lang, language_hint, 0.0)
        return _response(text, lang, language_hint, round(min(1.0, max(0.0, math.exp(avg))), 2))


class FallbackSTT:
    """Try providers in order inside one shared time budget; the next one is used only if one fails."""
    is_mock = False

    def __init__(self, providers: list, total: float = TOTAL_BUDGET):
        self.providers, self.total = providers, total
        self.name = "+".join(p.name for p in providers) or "unavailable"

    def transcribe(self, audio_path: str, language_hint: str) -> TranscriptionResponse:
        deadline = Deadline(self.total)
        for p in self.providers:
            try:
                result = p.transcribe(audio_path, language_hint, deadline)
            except Exception as exc:  # noqa: BLE001 - log the type only: no audio, text or keys
                log.warning("stt provider %s failed: %s", p.name, type(exc).__name__)
                continue
            # An empty answer means silence; asking another service invites made-up words.
            log.warning("stt answered by %s, empty=%s", p.name, not result.transcript)
            return result
        raise ApiError("PROVIDER_UNAVAILABLE")


SARVAM_SPEAKERS = {StockVoice.stock_female: "priya", StockVoice.stock_male: "shubh"}
EDGE_VOICES = {
    (ResolvedLanguage.ta, StockVoice.stock_female): "ta-IN-PallaviNeural",
    (ResolvedLanguage.ta, StockVoice.stock_male): "ta-IN-ValluvarNeural",
    (ResolvedLanguage.en, StockVoice.stock_female): "en-IN-NeerjaNeural",
    (ResolvedLanguage.en, StockVoice.stock_male): "en-IN-PrabhatNeural",
}


def _is_format(audio: bytes, fmt: OutputAudioFormat) -> bool:
    if fmt == OutputAudioFormat.wav:
        return audio[:4] == b"RIFF"
    return audio[:3] == b"ID3" or (len(audio) > 1 and audio[0] == 0xFF and audio[1] & 0xE0 == 0xE0)


class SarvamTTS:
    name, is_mock = "sarvam", False

    def __init__(self, api_key: str, model: str = "", speaker: str = "", client=None):
        self.api_key, self.model = api_key, model or DEFAULT_SARVAM_TTS_MODEL
        self.speaker, self._client = speaker, client

    def synthesize(self, text: str, language: ResolvedLanguage, voice: StockVoice,
                   fmt: OutputAudioFormat, deadline: Deadline | None = None) -> bytes:
        deadline = deadline or Deadline()
        body = {"text": text, "model": self.model, "target_language_code": f"{voice_language(text).value}-IN",
                "speaker": self.speaker or SARVAM_SPEAKERS[voice], "output_audio_codec": fmt.value}
        with _http(self._client) as client:
            r = client.post(SARVAM_TTS_URL, headers={"api-subscription-key": self.api_key},
                            json=body, timeout=deadline.timeout())
            r.raise_for_status()
            return base64.b64decode(r.json()["audios"][0])


class EdgeTTS:
    name, is_mock = "edge_tts", False

    def __init__(self, voice_override: str = "", stream: Callable | None = None):
        self.voice_override = voice_override
        self._stream = stream  # injectable async generator of {"type","data"} chunks (tests)

    async def _collect(self, text: str, voice: str) -> bytes:
        if self._stream:
            chunks = self._stream(text, voice)
        else:
            import edge_tts
            chunks = edge_tts.Communicate(text, voice, rate="-8%").stream()
        buf = io.BytesIO()
        async for ch in chunks:
            if ch["type"] == "audio":
                buf.write(ch["data"])
        return buf.getvalue()

    def synthesize(self, text: str, language: ResolvedLanguage, voice: StockVoice,
                   fmt: OutputAudioFormat, deadline: Deadline | None = None) -> bytes:
        if fmt != OutputAudioFormat.mp3:
            raise ValueError("edge-tts produces mp3 only")
        deadline = deadline or Deadline()
        name = self.voice_override or EDGE_VOICES[(voice_language(text), voice)]
        return asyncio.run(asyncio.wait_for(self._collect(text, name), deadline.timeout()))


class FallbackTTS:
    """Try each provider once; audio is accepted only if it really is the requested format."""
    is_mock = False

    def __init__(self, providers: list, total: float = TOTAL_BUDGET):
        self.providers, self.total = providers, total
        self.name = "+".join(p.name for p in providers) or "unavailable"

    def synthesize(self, text: str, language: ResolvedLanguage, voice: StockVoice,
                   fmt: OutputAudioFormat) -> bytes:
        deadline = Deadline(self.total)
        for p in self.providers:
            try:
                audio = p.synthesize(text, language, voice, fmt, deadline)
            except Exception as exc:  # noqa: BLE001
                log.warning("tts provider %s failed: %s", p.name, type(exc).__name__)
                continue
            if audio and _is_format(audio, fmt):
                return audio
            log.warning("tts provider %s returned no usable %s audio", p.name, fmt.value)
        raise ApiError("PROVIDER_UNAVAILABLE")


def _key(name: str) -> str:
    return os.getenv(name, "").strip()


def build_stt(settings):
    if settings.mock_mode or settings.stt_provider == "mock":
        return MockSTT()
    chain = []
    if settings.stt_provider == "sarvam" and _key("SARVAM_API_KEY"):
        chain.append(SarvamSTT(_key("SARVAM_API_KEY")))
    if settings.stt_provider in ("sarvam", "groq") and _key("GROQ_API_KEY"):
        chain.append(GroqSTT(_key("GROQ_API_KEY"), settings.stt_model if settings.stt_provider == "groq" else ""))
    return FallbackSTT(chain)  # empty chain -> PROVIDER_UNAVAILABLE, never mock


def build_tts(settings):
    if settings.mock_mode or settings.tts_provider == "mock":
        return MockTTS()
    chain = []
    if settings.tts_provider == "sarvam" and _key("SARVAM_API_KEY"):
        chain.append(SarvamTTS(_key("SARVAM_API_KEY"), settings.tts_model, settings.tts_voice))
    if settings.tts_provider in ("sarvam", "edge_tts"):
        chain.append(EdgeTTS(settings.tts_voice if settings.tts_provider == "edge_tts" else ""))
    return FallbackTTS(chain)
