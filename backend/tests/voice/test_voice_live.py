"""Live voice adapters, tested with fake transports: no network, no keys, no audio services."""
import base64
import json

import httpx
import pytest

from app.core.config import Settings
from app.core.contracts.schemas import OutputAudioFormat, ResolvedLanguage, StockVoice
from app.core.errors import ApiError
from app.modules.voice.live_providers import (
    Deadline, EdgeTTS, FallbackSTT, FallbackTTS, GroqSTT, SarvamSTT, SarvamTTS, build_stt, build_tts, clean,
    resolve_language, voice_language,
)
from app.modules.voice.providers import MockSTT, MockTTS, tone_wav


def _audio(tmp_path):
    p = tmp_path / "a.wav"
    p.write_bytes(tone_wav(1.0))
    return str(p)


def _client(replies):
    """httpx client whose successive responses are the given (status, json) pairs; records the requests."""
    seen, it = [], iter(replies)

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        status, body = next(it)
        return httpx.Response(status, json=body)
    return httpx.Client(transport=httpx.MockTransport(handler)), seen


def _ok(text, lang="tamil", avg=-0.2):
    return 200, {"text": text, "language": lang, "segments": [{"avg_logprob": avg, "no_speech_prob": 0.01}]}


def test_clean_strips_tokens():
    assert clean("<|ta|> வணக்கம்   டாக்டர் <|endoftext|>") == "வணக்கம் டாக்டர்"


def test_resolve_language():
    assert resolve_language("எனக்கு பயமா இருக்கு", "tamil", "auto") == ResolvedLanguage.ta
    assert resolve_language("I feel scared", "english", "auto") == ResolvedLanguage.en
    assert resolve_language("romba bayama irukku", "tamil", "auto") == ResolvedLanguage.mixed
    assert resolve_language("நாளைக்கு scan irukku", "tamil", "auto") == ResolvedLanguage.mixed


def test_groq_success(tmp_path):
    client, seen = _client([_ok("எனக்கு பயமா இருக்கு")])
    out = GroqSTT("k", client=client).transcribe(_audio(tmp_path), "ta")
    assert out.transcript == "எனக்கு பயமா இருக்கு" and out.language == ResolvedLanguage.ta
    assert out.mock is False and 0 < out.confidence <= 1
    assert seen[0].headers["authorization"] == "Bearer k"


def test_groq_low_confidence_is_marked_and_not_retried(tmp_path):
    client, seen = _client([_ok("kimchi", "english", -1.8)])
    out = GroqSTT("k", client=client).transcribe(_audio(tmp_path), "auto")
    assert out.confidence <= 0.3 and len(seen) == 1


def test_groq_rereads_other_language_as_tamil_once(tmp_path):
    client, seen = _client([_ok("मुझे डर लग रहा है", "hindi"), _ok("எனக்கு பயமா இருக்கு")])
    out = GroqSTT("k", client=client).transcribe(_audio(tmp_path), "auto")
    assert out.language == ResolvedLanguage.ta and len(seen) == 2


def test_sarvam_stt_is_primary(tmp_path):
    client, seen = _client([(200, {"transcript": "வணக்கம்", "language_code": "ta-IN"})])
    out = FallbackSTT([SarvamSTT("s", client=client), GroqSTT("g", client=_client([])[0])]).transcribe(_audio(tmp_path), "auto")
    assert out.transcript == "வணக்கம்" and len(seen) == 1
    assert seen[0].headers["api-subscription-key"] == "s" and b"unknown" in seen[0].content


def test_sarvam_keeps_english_words_in_english_letters(tmp_path):
    client, seen = _client([(200, {"transcript": "நாளைக்கு scan இருக்கு"})])
    SarvamSTT("s", client=client).transcribe(_audio(tmp_path), "auto")
    assert b"codemix" in seen[0].content


def test_stt_falls_back_to_groq(tmp_path):
    chain = FallbackSTT([SarvamSTT("s", client=_client([(500, {})])[0]),
                         GroqSTT("g", client=_client([_ok("hello", "english")])[0])])
    assert chain.transcribe(_audio(tmp_path), "en").transcript == "hello"


def test_silence_returns_empty_with_zero_confidence(tmp_path):
    chain = FallbackSTT([SarvamSTT("s", client=_client([(200, {"transcript": ""})])[0])])
    out = chain.transcribe(_audio(tmp_path), "auto")
    assert out.transcript == "" and out.confidence == 0


def test_groq_punctuation_only_is_silence(tmp_path):
    out = GroqSTT("g", client=_client([_ok(" .", "english", -0.2)])[0]).transcribe(_audio(tmp_path), "auto")
    assert out.transcript == "" and out.confidence == 0


def test_groq_unreliable_read_is_silence_not_made_up_words(tmp_path):
    out = GroqSTT("g", client=_client([_ok("Kjell Kronstrom", "english", -1.3)])[0]).transcribe(_audio(tmp_path), "auto")
    assert out.transcript == "" and out.confidence == 0


def test_groq_unreliable_foreign_read_is_not_forced_into_tamil(tmp_path):
    client, seen = _client([_ok("noise words", "malay", -1.5)])
    out = GroqSTT("g", client=client).transcribe(_audio(tmp_path), "auto")
    assert out.transcript == "" and len(seen) == 1


def test_silence_is_not_passed_to_the_backup_service(tmp_path):
    backup, seen = _client([_ok("made up words")])
    chain = FallbackSTT([SarvamSTT("s", client=_client([(200, {"transcript": ""})])[0]), GroqSTT("g", client=backup)])
    assert chain.transcribe(_audio(tmp_path), "auto").transcript == "" and not seen


def test_all_stt_failing_or_unconfigured_is_a_safe_error(tmp_path):
    for chain in (FallbackSTT([]), FallbackSTT([GroqSTT("g", client=_client([(401, {})])[0])])):
        with pytest.raises(ApiError) as e:
            chain.transcribe(_audio(tmp_path), "en")
        assert e.value.code == "PROVIDER_UNAVAILABLE"


def test_time_budget_stops_further_calls(tmp_path):
    with pytest.raises(TimeoutError):
        Deadline(0).timeout()
    client, seen = _client([])
    with pytest.raises(ApiError):
        FallbackSTT([SarvamSTT("s", client=client)], total=0).transcribe(_audio(tmp_path), "en")
    assert seen == []


def _fake_stream(chunks):
    async def stream(text, voice):
        stream.voice = voice
        for c in chunks:
            yield c
    return stream


MP3 = b"\xff\xf3fake"
WAV = b"RIFFfake"


def _say(tts, text, fmt=OutputAudioFormat.mp3, lang=ResolvedLanguage.mixed, voice=StockVoice.stock_female):
    return tts.synthesize(text, lang, voice, fmt)


def test_voice_follows_the_script():
    assert voice_language("நாளைக்கு scan இருக்கு") == ResolvedLanguage.ta
    assert voice_language("naalaikku scan irukku") == ResolvedLanguage.en
    s = _fake_stream([{"type": "audio", "data": MP3}])
    _say(EdgeTTS(stream=s), "நாளைக்கு scan இருக்கு")
    assert s.voice == "ta-IN-PallaviNeural"
    _say(EdgeTTS(stream=s), "see you", voice=StockVoice.stock_male)
    assert s.voice == "en-IN-PrabhatNeural"


@pytest.mark.parametrize("fmt,audio", [(OutputAudioFormat.mp3, MP3), (OutputAudioFormat.wav, WAV)])
def test_sarvam_tts_sends_the_requested_codec(fmt, audio):
    client, seen = _client([(200, {"audios": [base64.b64encode(audio).decode()]})])
    assert _say(FallbackTTS([SarvamTTS("s", client=client)]), "வணக்கம்", fmt) == audio
    body = json.loads(seen[0].content)
    assert body["output_audio_codec"] == fmt.value and body["model"] == "bulbul:v3"
    assert body["target_language_code"] == "ta-IN"


def test_tts_falls_back_to_edge_for_mp3_but_not_wav():
    def chain():
        return FallbackTTS([SarvamTTS("s", client=_client([(429, {})])[0]),
                            EdgeTTS(stream=_fake_stream([{"type": "audio", "data": MP3}]))])
    assert _say(chain(), "hi") == MP3
    with pytest.raises(ApiError) as e:
        _say(chain(), "hi", OutputAudioFormat.wav)
    assert e.value.code == "PROVIDER_UNAVAILABLE"


def test_edge_tts_timeout(monkeypatch):
    import asyncio
    from app.modules.voice import live_providers as lp

    async def slow(text, voice):
        await asyncio.sleep(5)
        yield {"type": "audio", "data": MP3}
    monkeypatch.setattr(lp, "CALL_TIMEOUT", 0.05)
    with pytest.raises(ApiError):
        _say(FallbackTTS([EdgeTTS(stream=slow)]), "hi")


def test_factories(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "g")
    monkeypatch.setenv("SARVAM_API_KEY", "s")
    assert isinstance(build_stt(Settings()), MockSTT) and isinstance(build_tts(Settings()), MockTTS)
    live = Settings(mock_mode=False, stt_provider="sarvam", tts_provider="sarvam")
    assert build_stt(live).name == "sarvam+groq" and build_tts(live).name == "sarvam+edge_tts"
    monkeypatch.delenv("GROQ_API_KEY")
    monkeypatch.delenv("SARVAM_API_KEY")
    stt = build_stt(live)
    assert not isinstance(stt, MockSTT) and stt.is_mock is False and stt.name == "unavailable"
