"""Voice provider adapters (owner: Janet). F05 ships MOCK adapters only.

Real adapters (Sarvam, Groq Whisper, Edge-TTS) implement the same
SpeechToText / TextToSpeech protocols and are swapped in by main.py.
Mock audio is a generated tone/silence, never presented as real speech.
"""
from __future__ import annotations

import io
import math
import struct
import wave

from app.core.contracts.schemas import OutputAudioFormat, ResolvedLanguage, StockVoice, TranscriptionResponse

MOCK_TRANSCRIPTS = {
    "en": "I feel scared about tomorrow's scan.",
    "ta": "நாளைக்கு ஸ்கேன் இருக்கு, எனக்கு பயமா இருக்கு.",
    "mixed": "Naalaikku scan irukku, romba bayama irukku.",
}


def tone_wav(seconds: float = 1.0, freq: float = 440.0, rate: int = 16000) -> bytes:
    """Synthetic sine tone (test fixture / mock TTS)."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        frames = b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * freq * i / rate)))
                          for i in range(int(seconds * rate)))
        w.writeframes(frames)
    return buf.getvalue()


def silent_mp3(seconds: float = 1.0) -> bytes:
    """MPEG-1 Layer III frames (128 kbps, 44.1 kHz) with zero payload = silence."""
    frame = b"\xff\xfb\x90\x64" + b"\x00" * 413  # 417-byte frame, ~26 ms
    return frame * max(1, round(seconds / 0.026))


class MockSTT:
    name = "mock"
    is_mock = True

    def transcribe(self, audio_path: str, language_hint: str) -> TranscriptionResponse:
        lang = language_hint if language_hint in MOCK_TRANSCRIPTS else "en"
        return TranscriptionResponse(transcript=MOCK_TRANSCRIPTS[lang], language=lang,
                                     confidence=0.5, duration_ms=1000, mock=True)


class MockTTS:
    name = "mock"
    is_mock = True

    def synthesize(self, text: str, language: ResolvedLanguage, voice: StockVoice,
                   fmt: OutputAudioFormat) -> bytes:
        seconds = min(10.0, max(1.0, len(text) / 15))
        return silent_mp3(seconds) if fmt == OutputAudioFormat.mp3 else tone_wav(seconds)
