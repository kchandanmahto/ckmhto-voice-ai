# CKMHTO.AI

A multilingual browser voice assistant built with HTML, CSS, JavaScript, FastAPI, Groq, browser speech APIs, SQLAlchemy, and SQLite or PostgreSQL. Users create an account to keep private, user-scoped conversation history. The CKMHTO.AI interface retains its dark navy, electric-blue and cyan design, continuous voice conversation, and microphone, stop, mute, language, voice, and history controls.

## Live Demo

[https://ckmhto-voice-ai.onrender.com/](https://ckmhto-voice-ai.onrender.com/)

## Features

- Type or speak messages; select Hindi, English (India/US), or Hinglish (best-effort browser recognition).
- Browser Web Speech API for speech recognition and SpeechSynthesis for spoken responses.
- Groq-powered replies through an asynchronous FastAPI REST endpoint.
- Account registration and login with Argon2id password hashes and expiring JWT access tokens.
- User-scoped conversation history with list, open, and clear operations.
- SQLite for local development and PostgreSQL through `DATABASE_URL` for hosted environments.
- Alembic schema migrations; existing conversations are preserved and remain unassigned until ownership is explicitly resolved.
- Exact-origin CORS configuration and per-process request rate limits for authentication, chat, and history.
- Browser voice selection, mute/unmute, stop speech, accessible status and error messages.
- Responsive desktop and mobile layouts.
- `.env`-based backend secrets; no API key is sent to browser code.

## Architecture

The browser owns the interface, speech recognition, and speech synthesis. It sends recognized text and the selected language to FastAPI; microphone audio is not sent to FastAPI or Groq by this application. The browser sends a short-lived JWT as a Bearer token for protected requests.

```text
Browser (HTML/CSS/JavaScript)
  ├─ Web Speech API: microphone -> transcript
  ├─ REST + JWT -> FastAPI
  │  ├─ registration/login -> Argon2id hashes + signed JWTs
  │  ├─ user-scoped conversation operations -> SQLAlchemy -> SQLite/PostgreSQL
  │  └─ async Groq chat completion
  └─ SpeechSynthesis API: assistant text -> spoken response
```

FastAPI validates request data, verifies JWT issuer/audience/expiration, and checks conversation ownership before reading or writing history. Passwords are hashed with Argon2id and never returned. SQLAlchemy sessions are short-lived; SQLite enables foreign keys and a busy timeout. Alembic migrations run before application startup. CORS is disabled by default for same-origin use; cross-origin access requires an explicit trusted-origin allowlist.

### Continuous voice workflow

1. Selecting the microphone starts a voice session and browser recognition.
2. A final transcript stops recognition before it is sent to `/api/chat`.
3. The assistant response is spoken in the selected browser voice. Recognition stays stopped throughout playback to avoid transcribing the assistant.
4. When playback ends—or is muted or unavailable—recognition restarts if the session is still active.
5. Stop invalidates the session, aborts recognition, and cancels speech. Late API replies do not restart the microphone or speak after Stop.

Browser recognition may end or fail depending on browser support and permissions. No-speech events retry with backoff; microphone permission and service errors are surfaced and require user action.

## Requirements

- Python 3.12 or newer.
- SQLite for local development, or PostgreSQL for a hosted deployment.
- A modern browser with Web Speech API support for voice input. Support and available recognition locales vary by browser.
- A Groq API key to receive AI responses. Without it, typed chat and browser speech transcription remain available and the API explains how to configure the key.
- A `JWT_SECRET_KEY` of at least 32 bytes.

Speech recognition is performed by the browser's Web Speech implementation. Depending on the browser and platform, audio may be sent to that browser provider for recognition; this app does not upload or persist microphone audio itself.

## Install and run on Windows

From the project directory in PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

If Windows Application Control blocks SQLAlchemy's compiled wheel, build its supported pure-Python package in a fresh virtual environment:

```powershell
$env:DISABLE_SQLALCHEMY_CEXT = "1"
python -m pip install --no-binary SQLAlchemy -r requirements.txt
Remove-Item Env:DISABLE_SQLALCHEMY_CEXT
```

Set `JWT_SECRET_KEY` in `.env` to a new random value (at least 32 bytes). Generate one with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Also set `GROQ_API_KEY` for AI replies. A user-provided key was used for one minimal live text-only connectivity smoke test; the key is not part of this source tree. Do not paste credentials into chat, add them to frontend files, or commit `.env`; rotate exposed keys. The default model is `openai/gpt-oss-20b`; change `GROQ_MODEL` only to a currently supported model ID.

### Environment variables

| Variable | Required | Purpose |
|---|---|---|
| `JWT_SECRET_KEY` | Yes | At least 32 bytes; signs access tokens. Keep stable across restarts and instances. |
| `GROQ_API_KEY` | For AI replies | Server-only provider credential. Never expose it to the browser. |
| `GROQ_MODEL` | No | Groq model ID; defaults to `openai/gpt-oss-20b`. |
| `DATABASE_URL` | Hosted PostgreSQL | Preferred database setting; takes precedence over `DATABASE_PATH`. PostgreSQL URLs use psycopg. |
| `DATABASE_PATH` | No | SQLite file path; defaults to `data/ckmhto.sqlite3`. |
| `CORS_ORIGINS` | No | Comma-separated exact `http(s)` browser origins; blank means same-origin only. Wildcards are rejected. |
| `PORT` | Render supplies | Port passed to Uvicorn by the Render start command. |
| `LOG_LEVEL` | No | Python logging level; defaults to `INFO`. |

Apply the schema migration before starting the API:

```powershell
python -m alembic upgrade head
```

This migration adds `users` and `conversation_owners` tables and adds the nullable `language` column only if an older database lacks it. It does not rewrite, delete, or auto-assign existing conversations. Existing conversations stay in SQLite but are not returned to authenticated users unless an ownership mapping is later created after verifying their owner. Take a database backup before migrating. The first migration is intentionally forward-only; `alembic downgrade` is blocked to avoid silently removing account or ownership data.

Start the app:

```powershell
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>, create an account, and sign in. The first migration creates `data/ckmhto.sqlite3`; subsequent schema changes use Alembic. Microphone access works on `localhost` and on secure HTTPS origins.

## Groq usage and cost

The official Groq model page currently lists `openai/gpt-oss-20b` at **$0.17 per million input tokens** and **$0.36 per million output tokens**, with model/account limits. Pricing and availability can change; confirm the current terms before configuring a key. This project does not assume free or unlimited usage. One minimal live text-only smoke request was made to verify connectivity; its exact charge was not measured locally and any usage is shown by the user's Groq account. The automated test suite mocks Groq and makes no provider requests.

- [Official supported models and pricing](https://console.groq.com/docs/models)
- [Official GPT-OSS 20B model details](https://console.groq.com/docs/model/openai/gpt-oss-20b)
- [Official rate limits](https://console.groq.com/docs/rate-limits)

The app sends text and conversation context to Groq; it does not send microphone audio to Groq. The default request includes at most the latest 20 saved messages and asks for a response of up to 1,024 completion tokens.

## API documentation

FastAPI's interactive API documentation is available at <http://127.0.0.1:8000/docs>; the OpenAPI schema is at <http://127.0.0.1:8000/openapi.json>. Protected endpoints require `Authorization: Bearer <access_token>`.

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | Public database/schema status, configured-model name, and whether a Groq key is present (never returns the key). |
| `POST` | `/api/auth/register` | Create an account and return a 30-minute JWT. Password must be at least 12 characters. |
| `POST` | `/api/auth/login` | Verify credentials and return a 30-minute JWT. |
| `GET` | `/api/auth/me` | Return the authenticated account profile. |
| `GET` | `/api/conversations?limit=50` | List only the authenticated user's conversations; `limit` is 1–100. |
| `GET` | `/api/conversations/{conversation_id}` | Retrieve an owned conversation and its messages; foreign IDs return 404. |
| `POST` | `/api/chat` | Send a message and save the exchange to the authenticated user's conversation after a successful provider response. |
| `DELETE` | `/api/conversations` | Permanently clear only the authenticated user's conversation history. |

Example request:

```json
{
  "message": "Kal ke meeting ke liye ek short agenda bana do.",
  "language": "hinglish",
  "conversation_id": null
}
```

Supported `language` values are `hinglish`, `hi-IN`, `en-IN`, and `en-US`. Hinglish recognition maps to the browser's `hi-IN` locale because Web Speech does not define a Hinglish locale; code-switch recognition quality depends on the browser.

Registration is limited to 5 requests/minute per client IP, login to 10/minute, chat to 30/minute, history reads to 60/minute, and clear-history to 5/minute. The in-memory limiter is per process and resets on restart; configure trusted proxy forwarding when behind Render and use a shared limiter before running multiple instances.

### Authentication flow

1. Register with a valid email and a password of 12–128 characters, or sign in.
2. The API stores only an Argon2id hash and returns a JWT signed with `JWT_SECRET_KEY`.
3. Tokens are validated with a fixed HS256 algorithm, issuer, audience, and expiration. The browser keeps the token in `sessionStorage` and sends it as a Bearer token.
4. Sign out removes the browser token. Tokens are not server-revocable and expire after 30 minutes; sign in again after expiry.

## Tests

Install the test dependencies and run the offline suite:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Tests use isolated SQLite databases and mocked Groq responses; they do not call an external service or incur model usage. They cover registration, Argon2id storage, login, invalid/expired JWTs, protected endpoints, data isolation, rate limits, CORS allowlisting, provider failures, health checks, and forward-only migrations that preserve legacy records.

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
  config.py             Environment and database URL settings
  database.py           SQLAlchemy models, sessions, and user-scoped persistence
  main.py               FastAPI app, auth, health, and REST routes
  security.py           Argon2id, JWTs, and rate limiting
  static/
    index.html          Accessible assistant interface
    styles.css          Responsive dark/blue/cyan design
    app.js              Browser chat, speech recognition and synthesis
tests/
  test_ai.py             Mocked async Groq client tests; no network calls
  test_api.py           API and SQLite tests; Groq is mocked
data/                   Created at runtime; SQLite file is gitignored
alembic.ini             Database migration settings
migrations/             Versioned, forward-only database schema migrations
.env.example            Safe environment-variable template
.gitignore              Secrets, runtime data, caches, and local design artifacts
PRODUCT.md              Product requirements and operating constraints
requirements.txt        Pinned runtime dependencies
requirements-dev.txt    Test dependencies
README.md
```

## Deployment

**Render preparation (not deployed):**

1. Configure a persistent PostgreSQL service and set its private connection string as `DATABASE_URL`. No Render service has been provisioned and no paid service has been used.
2. Set `JWT_SECRET_KEY`, `GROQ_API_KEY`, `GROQ_MODEL`, and (if using a separate frontend) exact `CORS_ORIGINS` in Render's environment settings. Never commit these values.
3. Set the Render health check path to `/api/health`.
4. Use this start command so migrations run before Uvicorn and the Render-provided `PORT` is honored:

   ```sh
   python -m alembic upgrade head && python -m uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --proxy-headers --forwarded-allow-ips="*"
   ```

5. Keep the service behind Render's trusted proxy. The in-memory rate limiter is suitable only for a single process; use a shared limiter before scaling horizontally. Restrict account registration or add email verification/password recovery before treating this as a public SaaS.

The SQLite database path is suitable for local development only unless mounted on persistent storage. Do not expose `.env`, database files, or backups. The existing migration is additive and tested on SQLite; a live PostgreSQL connection was not available for verification.

## Future improvements

- Add email verification, password recovery, and a policy for account registration before public launch.
- Use a shared rate-limit backend and add token revocation if scaling beyond one process.
- Add browser-driven tests on supported browsers/devices with explicit microphone permission.
- Add a live PostgreSQL migration/integration test before production traffic.
- Consider streaming responses only if product usage requires them.
