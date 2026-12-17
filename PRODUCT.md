# Product

<!-- impeccable:product-schema 1 -->

## Platform
web

## Stack
HTML, CSS, and JavaScript with a Python FastAPI backend; Web Speech API for speech recognition, Groq for language-model responses, browser SpeechSynthesis for spoken output, and SQLite for conversation history. The user chose this stack in the project brief.

## Users
General users interacting with a browser-based voice assistant.

## Product Purpose
CKMHTO.AI lets users speak naturally in Hindi, English, or Hinglish, receive an AI response, and hear it spoken aloud. Success means a user can move between voice and typed chat, understand the current listening/speaking state, and revisit or clear saved conversation history.

## Positioning
The interaction combines browser-native multilingual speech input and speech output with Groq-powered responses and locally stored conversation history in a lightweight web app.

## Operating Context
Users access the assistant in a desktop or mobile web browser. Speech recognition and speech synthesis depend on browser support and permissions; the backend serves chat and conversation history.

## Capabilities and Constraints
- Voice and typed chat, Hindi/English/Hinglish language selection, voice selection, mute, stop, and clear controls.
- SQLite conversation history with REST API access.
- Groq credentials are supplied through a local `.env` file and must never be exposed to the browser.
- A user-provided Groq key is configured only in the local, git-ignored `.env`; never include the key in source, logs, or documentation. AI usage may be billed and is not assumed to be free or unlimited.
- Browser speech recognition availability and language quality vary by browser and platform.

## Brand Commitments
The product name is CKMHTO.AI. The user pinned a premium black interface with electric-blue and cyan highlights, a modern voice-assistant feel, and the supplied CKMHTO.AI workflow/UI image as the design reference.

## Evidence on Hand
The user supplied a CKMHTO.AI architecture and UI reference image. A user-provided key was used for one minimal live text-only connectivity smoke test; the exact charge was not measured locally. No production logo asset, customer evidence, or commercial claims were supplied.

## Product Principles
- Keep voice and typed conversation equally usable.
- Make microphone, response, and speech states visible and controllable.
- Preserve the selected language and voice as user-facing settings.
- Keep secrets on the backend and conversation storage local to the application.
