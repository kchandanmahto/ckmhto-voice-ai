# Product

<!-- impeccable:product-schema 1 -->

## Platform
web

## Stack
HTML, CSS, and JavaScript with a Python FastAPI backend; Web Speech API for speech recognition, Groq for language-model responses, browser SpeechSynthesis for spoken output, and SQLAlchemy over SQLite or PostgreSQL for conversation history. JWT authentication and Alembic migrations support account-scoped data.

## Users
Users with an account interacting with a browser-based voice assistant. Account registration is currently open and rate-limited.

## Product Purpose
CKMHTO.AI lets users speak naturally in Hindi, English, or Hinglish, receive an AI response, and hear it spoken aloud. Success means a user can move between voice and typed chat, understand the current listening/speaking state, and revisit or clear saved conversation history.

## Positioning
The interaction combines browser-native multilingual speech input and speech output with Groq-powered responses and account-scoped conversation history in a lightweight web app.

## Operating Context
Users access the assistant in a desktop or mobile web browser and authenticate with a short-lived JWT. Speech recognition and speech synthesis depend on browser support and permissions; the backend serves chat and private conversation history.

## Capabilities and Constraints
- Voice and typed chat, Hindi/English/Hinglish language selection, voice selection, mute, stop, and clear controls.
- Account registration/login, Argon2id password hashing, and 30-minute JWT bearer tokens.
- User-scoped conversation ownership enforced by a database mapping and protected REST endpoints.
- SQLAlchemy persistence with local SQLite and PostgreSQL URL support; Alembic migrations preserve legacy rows.
- Exact-origin CORS configuration and process-local rate limits for authentication, chat, and history endpoints.
- Groq credentials are supplied through a local `.env` file and must never be exposed to the browser.
- A user-provided Groq key is configured only in the local, git-ignored `.env`; never include the key in source, logs, or documentation. AI usage may be billed and is not assumed to be free or unlimited.
- Existing pre-authentication conversations remain unassigned and hidden until their owner is verified; migrations do not delete or claim them.
- Email verification, password recovery, token revocation, and shared rate-limit storage are not implemented. The current rate limiter is process-local and does not coordinate across instances.
- Browser speech recognition availability and language quality vary by browser and platform.

## Brand Commitments
The product name is CKMHTO.AI. The user pinned a premium black interface with electric-blue and cyan highlights, a modern voice-assistant feel, and the supplied CKMHTO.AI workflow/UI image as the design reference.

## Evidence on Hand
The user supplied a CKMHTO.AI architecture and UI reference image. A user-provided key was used for one minimal live text-only connectivity smoke test; the exact charge was not measured locally. No production logo asset, customer evidence, or commercial claims were supplied.

## Product Principles
- Keep voice and typed conversation equally usable.
- Make microphone, response, and speech states visible and controllable.
- Preserve the selected language and voice as user-facing settings.
- Keep secrets on the backend and ensure a user can only access conversations mapped to their account.
