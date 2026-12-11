# Thunai AI — Windows demo runbook (hackathon finale, 13 December 2026)

Owner: Abi. Synthetic demo users only (`patient_a`, `patient_b`, `caregiver_a`, `trusted_a`). No real
patient data, no real legacy delivery, no voice cloning. All commands are Windows **CMD**, run from the
repository root `F:\AI\ThunaiAI`.

| Setup | What runs where |
|---|---|
| **Primary** | Laptop: FastAPI backend on `127.0.0.1:8010`, Ollama embeddings, ChromaDB + SQLite in `data\demo-live`. Phone: full Flutter app over **USB** (`adb reverse`). Internet for Groq, Gemini, Sarvam. |
| Backup 1 | Same, phone on the laptop's **private hotspot** instead of USB. |
| Backup 2 | Laptop **mock mode** (no internet, labelled MOCK MODE everywhere). |
| Backup 3 | Recorded demonstration videos. |

Routing (A08): English → Groq, then Gemini. Tamil and Tanglish → Gemini, then Groq.
Voice: Sarvam first; if Sarvam fails or has no credits, Groq speech-to-text and Edge TTS take over.

---

## 1. One-time laptop preparation

```cmd
cd /d F:\AI\ThunaiAI
```
```cmd
.venv\Scripts\python -m pip install "edge-tts>=7.4"
```
```cmd
ollama pull nomic-embed-text
```
```cmd
copy /-y .env.example .env
```
Open `.env` in Notepad and fill only `GROQ_API_KEY`, `GEMINI_API_KEY`, `SARVAM_API_KEY` (free tier). Never
share or commit `.env`. `copy /-y` asks before overwriting an existing `.env` — answer **No** if you have one.

**Android build tools** (needed once, about 3–5 GB, not yet installed on this laptop):
1. Install Android Studio. In SDK Manager install *Android SDK Platform*, *SDK Platform-Tools*, *Build-Tools*.
2. Point Flutter to them:
```cmd
flutter config --android-sdk "%LOCALAPPDATA%\Android\Sdk"
```
```cmd
flutter config --jdk-dir "C:\Program Files\Android\Android Studio\jbr"
```
```cmd
flutter doctor --android-licenses
```
3. Phone: Settings → About → tap *Build number* 7 times → Developer options → **USB debugging** on.

Check everything (prints availability only, never key values):
```cmd
scripts\check_demo.cmd
```

## 2. Start the live backend

```cmd
scripts\start_demo_live.cmd
```
Preflight checks keys (presence only), Ollama + `nomic-embed-text`, and the port, then starts the
existing app (`app.main:app`) on `http://127.0.0.1:8010`, `THUNAI_ENV=demo`, memory prewarmed in the
background. Other port: `scripts\start_demo_live.cmd 8020`. Stop with **Ctrl+C**.

If Sarvam reports no credits, it falls back automatically. To skip Sarvam entirely:
```cmd
set THUNAI_DEMO_STT=groq& set THUNAI_DEMO_TTS=edge_tts& scripts\start_demo_live.cmd
```

## 3. Start the offline mock backend (backup)

```cmd
scripts\start_demo_mock.cmd
```
No internet, no keys (the `.env` file is not even read), no Ollama. Replies, transcripts and audio are
samples; the app shows a yellow **MOCK MODE** bar. Data in `data\demo-mock`, separate from live data.
Say "this is mock mode" out loud.

## 4. Connect the Android phone (USB)

Plug in the cable, unlock the phone, tap **Allow USB debugging**, then:
```cmd
scripts\connect_android.cmd
```
Several devices? Pick one by serial (shown in the list):
```cmd
scripts\connect_android.cmd R58N12ABCDE
```
The phone's `127.0.0.1:8010` now reaches the laptop over the cable only. No firewall change.

**Backup: private hotspot.** Turn on the laptop's Mobile hotspot (Settings → Network → Mobile hotspot,
private password), connect the phone, find the laptop's hotspot address (`ipconfig`, adapter
"Local Area Connection* …", IPv4, e.g. 192.168.137.1), then start the backend on that address only:
```cmd
set THUNAI_HOST=192.168.137.1& scripts\start_demo_live.cmd
```
and build the app for it (section 5) with `http://192.168.137.1:8010`. If Windows Firewall asks, allow
**Private networks only**. Never use public Wi-Fi, `0.0.0.0`, or disable the firewall.

## 5. Build and install the app

```cmd
scripts\build_demo_apk.cmd http://127.0.0.1:8010 install
```
Builds the **complete app** (`lib\main.dart`: Voice, Support dashboard, memory controls, legacy
messages) as a debug APK into `dist\thunai-demo-debug.apk` (git-ignored) and installs it. No keys and no
tokens are inside the APK. Debug build on purpose: it allows plain `http` to the laptop.

## 6. Sign in with a synthetic demo token

Tokens are short-lived (2 hours) and typed at runtime. In the app, tap the token field, then on the laptop:
```cmd
scripts\send_token_android.cmd patient_a
```
It types a fresh `patient_a` token into the focused field (never printed or stored). Tap **Connect**
(Voice) or **Open dashboard** (Support). Other users: `caregiver_a`, `trusted_a`, `patient_b`.

## 7. Demo flow

1. **Voice** (patient_a): pick Auto, tap mic, speak, check the words, **Send**, hear the reply.
2. **Memory opt-in**: Support → patient_a dashboard → turn on **Remember conversation details**. Say
   "My daughter Meera's wedding is in June", later ask "Tell me about my daughter". **Delete My
   Memories** shows patient-controlled deletion.
3. **Caregiver access**: as patient_a turn on **Share mood with caregiver**; Sign out; sign in with
   `scripts\send_token_android.cmd caregiver_a` → the mood chart appears. Turn sharing off → it disappears
   on refresh.
4. **Legacy messages**: patient_a → Legacy messages → New recording → add trusted contact → Seal.
5. **Legacy simulation** (simulated only, `THUNAI_ENV=demo` only). Find the sealed message id:
```cmd
for /f "delims=" %T in ('.venv\Scripts\python scripts\issue_demo_token.py patient_a --ttl 900') do @set PT=%T
```
```cmd
curl -s http://127.0.0.1:8010/v1/support/legacy -H "Authorization: Bearer %PT%"
```
   Record the patient's approval and a later check-in (prompts for the patient token; paste `%PT%`'s value
   by running `echo %PT%` only on your own screen, never on the projector):
```cmd
set THUNAI_ENV=demo& set THUNAI_SQLITE_PATH=data\demo-live\thunai.db& set PYTHONPATH=backend& .venv\Scripts\python -m app.modules.support.simulation_cli approve LEGACY_ID
```
```cmd
set THUNAI_ENV=demo& set THUNAI_SQLITE_PATH=data\demo-live\thunai.db& set PYTHONPATH=backend& .venv\Scripts\python -m app.modules.support.simulation_cli check-in LEGACY_ID
```
   Trusted contact confirms (only now is a release *simulated*):
```cmd
for /f "delims=" %T in ('.venv\Scripts\python scripts\issue_demo_token.py trusted_a --ttl 900') do @set TT=%T
```
```cmd
curl -s -X POST http://127.0.0.1:8010/v1/support/legacy/LEGACY_ID/confirm -H "Authorization: Bearer %TT%" -H "Content-Type: application/json" -d "{\"attestation\":true,\"simulation\":true}"
```
   Without approval + check-in the answer is `release_blocked`. Staging/production always block.

## 8. Recovery

| Problem | What to do |
|---|---|
| Reply fails / "It did not send" (503 PROVIDER_UNAVAILABLE) | Free-tier limit or network. Wait 30 s and retry; Groq↔Gemini fall back automatically. Still failing: switch to mock (section 3) and say so, or play the video. |
| No voice reply audio | Sarvam out of credits → Edge TTS is used automatically (needs internet). Check `scripts\check_demo.cmd` shows edge-tts installed. |
| Memory never recalled | Ollama not running: start Ollama, restart the live backend. Memory consent must be on. |
| USB unplugged / phone reconnected | Replug, unlock, Allow USB debugging, run `scripts\connect_android.cmd` again (forwarding is lost on every disconnect). |
| Token expired (after 2 h: "Access was denied") | Sign out, tap the token field, `scripts\send_token_android.cmd patient_a`. |
| Port 8010 busy | Close the other backend window, or use another port everywhere (`start_demo_live.cmd 8020`, `connect_android.cmd "" 8020`, rebuild with `http://127.0.0.1:8020`). |
| Phone app shows MOCK MODE unexpectedly | The laptop is running the mock backend (or "Use mock" was tapped). Restart with `start_demo_live.cmd`. |

## 9. Demo data isolation

- Live data: `data\demo-live\thunai.db` and `data\demo-live\chroma\`. Mock data: `data\demo-mock\`.
  Both are git-ignored and contain synthetic users only. The scripts never overwrite existing data.
- Fresh start before the finale (deletes demo data only, after you confirm):
```cmd
rmdir /s data\demo-live
```
- Never commit `.env`, `data\`, `dist\` or any `.apk`.

## 10. Shutdown

1. **Ctrl+C** in the backend window.
2. Remove USB forwarding:
```cmd
adb reverse --remove-all
```
3. Turn off the Mobile hotspot if used. Optionally stop the embedding model: `ollama stop nomic-embed-text`.
