import os
from datetime import timedelta

from app.core.ids import utcnow
from app.modules.voice.providers import MockSTT, tone_wav

T = "/v1/voice/transcribe"


def _up(client, h, data=None, name="a.wav", ctype="audio/wav", lang="en"):
    return client.post(T, headers=h, data={"language": lang}, files={"audio": (name, data if data is not None else tone_wav(1.0), ctype)})


def test_transcribe_mock(client, auth):
    for lang in ("en", "ta", "mixed"):
        r = _up(client, auth("patient_a"), lang=lang)
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["mock"] is True and j["language"] == lang and j["duration_ms"] == 1000 and j["transcript"]


def test_transcribe_validation(client, auth):
    h = auth("patient_a")
    assert _up(client, h, b"abc", "clip.avi", "video/x-msvideo").json()["code"] == "UNSUPPORTED_MEDIA_TYPE"
    assert _up(client, h, b"not a wav", "x.wav").status_code == 415
    assert _up(client, h, b"").json()["code"] == "VALIDATION_ERROR"
    assert _up(client, h, b"\0" * (10 * 1024 * 1024 + 1), "big.mp3", "audio/mpeg").status_code == 413
    assert _up(client, h, tone_wav(61.0, rate=8000)).json()["code"] == "PAYLOAD_TOO_LARGE"
    assert _up(client, h, lang="fr").status_code == 400


def test_transcribe_auth_and_roles(client, auth):
    assert _up(client, {}).status_code == 401
    assert _up(client, auth("caregiver_a")).status_code == 403


def test_temp_file_deleted(client, auth, monkeypatch):
    seen = {}

    def spy(self, path, hint):
        seen["path"], seen["existed"] = path, os.path.exists(path)
        return MockSTT.transcribe.__wrapped__(self, path, hint) if hasattr(MockSTT.transcribe, "__wrapped__") else orig(self, path, hint)
    orig = MockSTT.transcribe
    monkeypatch.setattr(MockSTT, "transcribe", spy)
    assert _up(client, auth("patient_a")).status_code == 200
    assert seen["existed"] and not os.path.exists(seen["path"])


def test_speak_and_audio_ownership(client, auth):
    a = client.post("/v1/voice/speak", headers=auth("patient_a"), json={"text": "நான் உங்களுடன் இருக்கிறேன்.", "language": "ta"})
    assert a.status_code == 200 and a.json()["mock"] is True and a.json()["format"] == "mp3"
    url = a.json()["audio_url"]
    got = client.get(url, headers=auth("patient_a"))
    assert got.status_code == 200 and got.content[:2] == b"\xff\xfb" and got.headers["x-thunai-mock"] == "true"
    assert client.get(url, headers=auth("patient_b")).status_code == 404
    assert client.get(url).status_code == 401
    w = client.post("/v1/voice/speak", headers=auth("patient_a"), json={"text": "hello", "language": "en", "format": "wav"})
    assert client.get(w.json()["audio_url"], headers=auth("patient_a")).content[:4] == b"RIFF"


def test_audio_expiry(client, auth):
    a = client.post("/v1/voice/speak", headers=auth("patient_a"), json={"text": "hello", "language": "en"}).json()
    store = client.app.state.voice_service._audio
    store[a["audio_id"]]["expires_at"] = utcnow() - timedelta(seconds=1)
    assert client.get(a["audio_url"], headers=auth("patient_a")).status_code == 404


def test_speak_rejects_cloning_style_fields(client, auth):
    r = client.post("/v1/voice/speak", headers=auth("patient_a"),
                    json={"text": "hi", "language": "en", "voice": "patient_clone"})
    assert r.status_code == 400
