# CKMHTO.AI

A lightweight multilingual browser voice assistant built with HTML, CSS, JavaScript, FastAPI, Groq, browser speech APIs, and SQLite. The interface follows the supplied CKMHTO.AI reference: dark navy, electric-blue and cyan accents, a readable conversation transcript, and direct microphone, stop, mute, language, voice, and history controls.

## Features

- Type or speak messages; select Hindi, English (India/US), or Hinglish (best-effort browser recognition).
- Browser Web Speech API for speech recognition and SpeechSynthesis for spoken responses.
- Groq-powered replies through an asynchronous FastAPI REST endpoint.
- Local SQLite conversation history with list, open, and clear operations.
- Browser voice selection, mute/unmute, stop speech, accessible status and error messages.
- Responsive desktop and mobile layouts.
- `.env`-based backend secrets; no API key is sent to browser code.

## Architecture

The browser owns the interface, speech recognition, and speech synthesis. It sends recognized text and the selected language to the same-origin FastAPI service; microphone audio is not sent to FastAPI or Groq by this application.

```text
Browser (HTML/CSS/JavaScript)
  ├─ Web Speech API: microphone -> transcript
  ├─ REST: text + language -> FastAPI
  │  ├─ async Groq chat completion
  │  └─ SQLite conversation history
  └─ SpeechSynthesis API: assistant text -> spoken response
```

FastAPI validates message length, language, and conversation IDs before provider calls. Conversation SQL uses bound parameters; database connections are short-lived and enable foreign keys and a busy timeout. The UI and API share an origin, so CORS is intentionally not enabled. The app has no authentication or per-user data isolation and is for local/private use, not direct public exposure.

### Continuous voice workflow

1. Selecting the microphone starts a voice session and browser recognition.
2. A final transcript stops recognition before it is sent to `/api/chat`.
3. The assistant response is spoken in the selected browser voice. Recognition stays stopped throughout playback to avoid transcribing the assistant.
4. When playback ends—or is muted or unavailable—recognition restarts if the session is still active.
5. Stop invalidates the session, aborts recognition, and cancels speech. Late API replies do not restart the microphone or speak after Stop.

Browser recognition may end or fail depending on browser support and permissions. No-speech events retry with backoff; microphone permission and service errors are surfaced and require user action.

## Requirements

- Python 3.12 or newer.
- A modern browser with Web Speech API support for voice input. Support and available recognition locales vary by browser.
- A Groq API key to receive AI responses. Without it, typed chat and browser speech transcription remain available and the API explains how to configure the key.

Speech recognition is performed by the browser's Web Speech implementation. Depending on the browser and platform, audio may be sent to that browser provider for recognition; this app does not upload or persist microphone audio itself.

## Install and run on Windows

From the project directory in PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Edit `.env` locally and set `GROQ_API_KEY`. A user-provided key was used for one minimal live text-only connectivity smoke test; the key is not part of this source tree. Do not send credentials in chat, add them to frontend files, or commit `.env`. Rotate a key if it is exposed. The default model is `openai/gpt-oss-20b`; change `GROQ_MODEL` only to a currently supported model ID.

Start the app:

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>. Microphone access works on `localhost` and on secure HTTPS origins. The first run creates `data/ckmhto.sqlite3`.

## Groq usage and cost

The official Groq model page currently lists `openai/gpt-oss-20b` at **$0.17 per million input tokens** and **$0.36 per million output tokens**, with model/account limits. Pricing and availability can change; confirm the current terms before configuring a key. This project does not assume free or unlimited usage. One minimal live text-only smoke request was made to verify connectivity; its exact charge was not measured locally and any usage is shown by the user's Groq account. The automated test suite mocks Groq and makes no provider requests.

- [Official supported models and pricing](https://console.groq.com/docs/models)
- [Official GPT-OSS 20B model details](https://console.groq.com/docs/model/openai/gpt-oss-20b)
- [Official rate limits](https://console.groq.com/docs/rate-limits)

The app sends text and conversation context to Groq; it does not send microphone audio to Groq. The default request includes at most the latest 20 saved messages and asks for a response of up to 1,024 completion tokens.

## API documentation

FastAPI's interactive API documentation is available at <http://127.0.0.1:8000/docs>; the OpenAPI schema is at <http://127.0.0.1:8000/openapi.json>.

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | SQLite status, configured-model name, and whether a Groq key is present (never returns the key). |
| `GET` | `/api/conversations?limit=50` | List recent conversations; `limit` is 1–100. |
| `GET` | `/api/conversations/{conversation_id}` | Retrieve a conversation and its messages. |
| `POST` | `/api/chat` | Send a message and save the user/assistant exchange after a successful provider response. |
| `DELETE` | `/api/conversations` | Permanently clear all local conversation history. |

Example request:

```json
{
  "message": "Kal ke meeting ke liye ek short agenda bana do.",
  "language": "hinglish",
  "conversation_id": null
}
```

Supported `language` values are `hinglish`, `hi-IN`, `en-IN`, and `en-US`. Hinglish recognition maps to the browser's `hi-IN` locale because Web Speech does not define a Hinglish locale; code-switch recognition quality depends on the browser.

## Tests

Install the test dependencies and run the offline suite:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Tests use a temporary SQLite database and a mocked Groq response; they do not call an external service or incur model usage.

The continuous voice workflow was also exercised with a client-side harness using simulated Web Speech events and an intercepted chat response. This checked the listening → response → speech → listening cycle, Stop during listening/speaking/pending response, mute, language selection, no-speech retry, and permission-denial handling. This does not replace testing microphone capture and spoken audio on the user's actual browser/device.

## Troubleshooting

- **AI setup needed / HTTP 503:** verify `GROQ_API_KEY` in `.env`, then restart Uvicorn.
- **HTTP 401 or 404:** check the key or confirm `GROQ_MODEL` is currently supported.
- **HTTP 429:** the Groq account or model limit was reached; check current account limits.
- **Microphone unavailable:** use a supported browser on `localhost` or HTTPS and grant microphone access.
- **No speech detected:** check the selected language and microphone input; browser recognition quality varies, especially for code-switching.
- **Voice does not resume:** press Stop, check browser speech permissions, and start a new voice session. Permission errors intentionally do not auto-retry.

## Project structure

```text
app/
  __init__.py            Python package marker
  ai.py                 Async Groq client and provider error mapping
  config.py             .env and runtime settings
  database.py           SQLite schema and conversation persistence
  main.py               FastAPI app and REST routes
  static/
    index.html          Accessible assistant interface
    styles.css          Responsive dark/blue/cyan design
    app.js              Browser chat, speech recognition and synthesis
tests/
  test_ai.py             Mocked async Groq client tests; no network calls
  test_api.py           API and SQLite tests; Groq is mocked
data/                   Created at runtime; SQLite file is gitignored
.env.example            Safe environment-variable template
.gitignore              Secrets, runtime data, caches, and local design artifacts
PRODUCT.md              Product requirements and operating constraints
requirements.txt        Pinned runtime dependencies
requirements-dev.txt    Test dependencies
README.md
```

## Deployment

Deploy behind an HTTPS reverse proxy and set `GROQ_API_KEY`, `GROQ_MODEL`, and `DATABASE_PATH` as server-side environment variables. Mount persistent storage at the directory containing the SQLite database; SQLite data is otherwise lost when an ephemeral deployment is replaced. Run Uvicorn without `--reload` in production.

This starter is intended for local or private use and has no user authentication or per-user conversation isolation. **Do not expose it directly to the public internet**: add authentication, request throttling, and user-scoped history before doing so, to protect stored conversations and prevent unauthorized use of the configured Groq account. Keep `.env` and the database out of source control and backups that are not access-controlled.

## Future improvements

- Add authentication, user-scoped conversation storage, and rate limiting before any public deployment.
- Add browser-driven tests on supported browsers/devices with explicit microphone permission.
- Consider streaming responses and a managed database only if product usage outgrows the lightweight local design.
