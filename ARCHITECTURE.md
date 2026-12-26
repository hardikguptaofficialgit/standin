# StandIn: architecture

What runs, what talks to what, and where Sarvam is called. For setup and the demo, read
[`README.md`](README.md); for the three Sarvam feature modules, [`SARVAM_FEATURES.md`](SARVAM_FEATURES.md).

```
Browser (Next.js 15, /p/<handle>)                 FastAPI (api/, port 8100)
  Talk  mic ── WS /ws/stt/{h} ─────────────────►  Sarvam realtime STT (Saaras)
        ◄─ partial / final transcript
        ── POST /api/p/{h}/voice/stream ───────►  RAG → Sarvam 105B + tools, streamed
                                                  Bulbul WS (PCM16 24 kHz)
        ◄─ NDJSON: transcript, text, audio, done{latency}
  Chat  ── POST /api/p/{h}/chat ───────────────►  RAG → Sarvam 105B + tools
  Studio ── WS /ws/conversations/{id} ─────────►  live conversation view, owner takeover
                                                  SQLite via SQLAlchemy (Postgres via DATABASE_URL)
```

## Processes

| Process | Code | Port | Notes |
|---|---|---|---|
| API | `api/app/main.py`, served by uvicorn | 8100 | FastAPI + WebSockets, 44 routes, one worker is enough for a demo |
| Web | `web/`, Next.js 15 App Router | 3100 | Calls the API through `NEXT_PUBLIC_API_URL` |

The API also exposes a maintenance entry point, `python -m app --seed-demo`, which creates or
updates the demo persona.

## Request paths

**Voice turn, streaming (the Talk tab).**
1. The browser opens `WS /ws/stt/{handle}` and streams linear16 audio at 16 kHz. `ws_stt()` in
   `main.py` forwards it to `wss://api.sarvam.ai/speech-to-text-realtime/ws` and relays
   `transcript.partial` and `transcript.final` back. On the first partial that looks like a
   meeting request it pre-fetches calendar slots in the background.
2. On the final transcript the browser posts `POST /api/p/{handle}/voice/stream`. The route
   runs RAG over the persona's chunks, calls Sarvam 105B with the tool schema, streams tokens,
   splits them into sentences (`split_ready()`), and sends each sentence to Bulbul over its
   WebSocket as it is ready, so the first sentence is being spoken while the model is still
   writing. A cached filler line (`FILLERS`) plays while a tool call is in flight.
3. Every response carries `latency` (`stt_ms`, `llm_ms`, `tts_ms`, `total_ms`) and a `fallback`
   list naming anything that degraded.

**Voice turn, batch.** `POST /api/p/{handle}/voice` takes a multipart `audio` file, runs the
same turn with `sarvam_stt()` and batch `sarvam_tts()`, and returns the transcript, the reply
and one base64 WAV per sentence. This is the shortest path to prove the stack works.

**Chat turn.** `POST /api/p/{handle}/chat` (and `/chat/stream`): RAG, then 105B with tools.

**Tools.** `get_slots`, `book_meeting`, `capture_lead`, defined with the model call in
`main.py`. Calendar is Google free/busy when credentials are set and a mock calendar
(10:00 to 21:00, next seven days) otherwise. A booking writes a `bookings` row; a lead writes
a `leads` row; both are visible in Studio immediately.

**Studio.** Owner sign-in (Google OAuth when configured, dev sign-in otherwise), persona and
knowledge editing, availability, conversations with a live WebSocket feed and takeover,
bookings, leads, and the voice debrief button.

## Modules

| Module | Owns |
|---|---|
| `api/app/main.py` | App, routes, the turn pipeline, the streaming STT socket, the agent loop |
| `api/app/voice.py` | Sarvam Saaras, Bulbul (batch and WebSocket), Instant Voice Cloning; Gnani kept behind `VOICE_PROVIDER=gnani` |
| `api/app/llm.py` | Provider order, 105B fast and deep paths, tool calling, mock provider, Meta budget guard |
| `api/app/rag.py` | Chunking, fastembed multilingual embeddings, cosine search, Hinglish glossing |
| `api/app/sarvam_ai.py` | The feature layer's Sarvam client: STT, chat, Bulbul, cloning, Vision |
| `api/app/voice_first.py` | Voice-first persona creation |
| `api/app/vision_docs.py` | Sarvam Vision document intake, `pypdf` fallback |
| `api/app/debrief.py` | Voice debrief after a conversation |
| `api/app/config.py` | Settings, key resolution (env or private file), health, mode reporting |
| `api/app/db.py` | SQLAlchemy models: `owners`, `sessions`, `personas`, `chunks`, `document_assets`, `conversations`, `messages`, `leads`, `bookings`, `provider_spend` |
| `api/app/storage.py` | Uploads: local disk, or S3-compatible object storage when configured |
| `api/app/calendar_svc.py` | Google free/busy and event creation, mock slots |

## Providers

Chat order (`LLM_PROVIDER_ORDER`, first configured wins): `sarvam`, then `meta`, `groq`,
`nvidia`, `openrouter`, then the mock. Within Sarvam, `sarvam-105b-conversations` answers live
turns because it does not reason first, and `sarvam-105b` is the retry when the fast call fails.

Voice is Sarvam by default. `VOICE_PROVIDER=gnani` keeps the previous provider reachable; with
no key at all the app runs mock audio and says so.

## Degrading instead of dying

Nothing in a live turn raises to the caller. Speech to text failure continues from a typed
hint; text to speech failure returns text and reports the fallback; a missing tool result still
answers the question; a missing Sarvam key runs the whole app in mock with a warning at startup
and on `/api/health`. The fallback matrix for the three feature modules is in
`SARVAM_FEATURES.md`.

## Testing

`api/tests/` covers retrieval, language detection, the turn pipeline, rate limits, upload
safety, and the Sarvam feature layer with a forced failure per fallback. Commands and current
counts are in the README.
