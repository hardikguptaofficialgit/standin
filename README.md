<div align="center">

<img src="web/public/brand/mark.svg" alt="StandIn logo" width="96" height="96" />

# StandIn

### A version of you, on call.

One link. Visitors chat or talk to your AI persona. It answers from your own material,
in your cloned voice, in the caller's language, and it books the meeting.

![Next.js](https://img.shields.io/badge/Next.js_15-000000?style=for-the-badge&logo=nextdotjs&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Sarvam](https://img.shields.io/badge/Sarvam-Saaras_·_Bulbul_·_105B_·_Vision-1B4DFF?style=for-the-badge)

[What it is](#what-it-is) · [Sarvam products and where they are called](#sarvam-products-and-where-each-one-is-called) · [Latency](#latency-measured) · [Run it](#fresh-machine-clone-to-a-voice-turn) · [Demo run sheet](#demo-run-sheet) · [Unfinished](#what-is-unfinished)

</div>

---

## What it is

A freelancer or small business shares one link, `/p/<handle>`. The live demo is
`https://standin.takealookatmy.cv/p/strykerin`; a fresh local seed creates `/p/hardik`. A visitor opens it and either types or presses talk. StandIn
transcribes the caller, answers from the owner's own profile, documents and rates, speaks the
answer in the owner's cloned voice, and can check a calendar, book a slot and capture a lead
during the same turn. The owner builds the persona in Studio, watches conversations live, and
can take over mid-call.

Every speech, voice and language model in the product is a Sarvam product. That is the point of
this build.

### What was built during the build week

Stated plainly, because a judge should not have to infer it.

The product around the voice already existed: the Next.js app, the Studio, the persona and
knowledge model, retrieval, the chat turn, the tool loop, the calendar and lead plumbing, the
mock providers. What was built for this entry is the entire Sarvam layer and the work that
makes a voice call feel live:

- **The speech port.** Sarvam Saaras for speech to text, Bulbul for text to speech, instant
  voice cloning, and Sarvam 105B as the chat model, replacing the previous voice provider
  behind a single switch (`VOICE_PROVIDER`). Every call site is in the table below.
- **The streaming turn.** Realtime speech to text over a WebSocket, tokens streamed from the
  model, sentences split and spoken as they arrive, and a cached filler line while a tool runs.
  This is the change that took a turn from about 9 s to 6.2 s.
- **Voice-first persona creation.** One Hinglish voice note becomes a persona and a cloned
  voice (`/voice-start`).
- **Sarvam Vision intake.** A scanned or handwritten document is read, indexed and answerable,
  where `pypdf` returned nothing.
- **Voice debrief.** A 20 s memo in the owner's cloned voice after every conversation.

The Sarvam work is the entry. The rest is the product it lands in.

---

## Sarvam products and where each one is called

One key (`SARVAM_API_KEY`, or `SARVAM_API_KEY_FILE`) covers all six. Base URL
`https://api.sarvam.ai`, auth header `api-subscription-key`.

| Sarvam product | What it does in StandIn | Where it is called | Where you see it |
|---|---|---|---|
| **Saaras** speech to text, `saaras:v4`, `mode=codemix` | Transcribes the caller's turn, Hinglish and Indic scripts included, auto language | `api/app/voice.py` → `sarvam_stt()` → `POST /speech-to-text`; dispatcher `stt()`; routes `POST /api/p/{handle}/voice` and `POST /api/p/{handle}/voice/stream` in `api/app/main.py` | Every voice turn, and the "Hear" timing pill in the Talk tab |
| **Saaras realtime** streaming speech to text | Streams the mic up while the caller is still talking, so the transcript is ready when they stop | `api/app/main.py` → `ws_stt()` → browser socket `WS /ws/stt/{handle}` → `wss://api.sarvam.ai/speech-to-text-realtime/ws` (`stream_type=fast`, `endpointing=manual`, linear16 16 kHz) | Words appearing under the orb while the caller speaks |
| **Bulbul** text to speech, `bulbul:v4-flash` | Speaks the answer, sentence by sentence, in the caller's language | `api/app/voice.py` → `sarvam_tts()` → `POST /text-to-speech` (batch WAV) and `sarvam_tts_stream()` → `WS /text-to-speech/ws` (linear16, 24 kHz); dispatchers `tts()` / `tts_stream()` | Its voice; the "Speak" and "First audio" pills |
| **Instant Voice Cloning** | Turns a 10 to 15 s clip into a saved voice id, then speaks in it | `api/app/voice.py` → `sarvam_clone_voice()` → `POST /voices/create`; clone synthesis `POST /voices/clone` (multipart, `audio_b64`) inside `sarvam_tts()`; id contract `_voice_id()`, stored in `personas.voice_embedding` as `{provider, kind, voice_id, language}`. Feature layer: `api/app/voice_first.py` → `_clone_voice()`, `api/app/sarvam_ai.py` → `create_voice()`, `clip_for_clone()` | Onboarding voice step, `/voice-start`, and the voice the caller hears |
| **Sarvam 105B** chat model | Understands the turn, picks tools (`get_slots`, `book_meeting`, `capture_lead`), writes the reply in the caller's language | `api/app/llm.py` → `providers()` / `complete()` / `stream()`: `sarvam-105b-conversations` on the fast path, `sarvam-105b` as the deep retry (`reasoning_effort=low`); raw client `api/app/sarvam_ai.py` → `chat()` → `POST /v2/chat/completions` | Every chat and voice answer; the tool pills under it |
| **Sarvam Vision** document AI | Reads a scanned, photographed or handwritten document into Markdown and indexes it, where `pypdf` returns nothing | `api/app/vision_docs.py` → `extract_text()` (`POST /doc-ai/v1/job/parse`, poll, download) and `ingest()` (chunk + index); route `POST /api/personas/{pid}/docs/scan` | Studio → Persona → "Scan or handwritten" |

Three features built on top of that stack, each in its own module:

| Feature | Products it uses | Code | Try it |
|---|---|---|---|
| Voice-first persona: speak 30 s, get a finished persona and a greeting in your own cloned voice | Saaras, 105B, Instant Voice Cloning, Bulbul | `api/app/voice_first.py`, routes `POST /api/personas/voice-first` | `/voice-start` |
| Voice debrief: a 20 s memo in the owner's voice after a call | 105B, Bulbul (cloned voice) | `api/app/debrief.py`, routes `POST/GET /api/conversations/{cid}/debrief` | Studio → Conversations |
| Document intake | Sarvam Vision, with an explicit `pypdf` fallback | `api/app/vision_docs.py` | Studio → Persona |

Deeper write-up, including the fallback matrix and the pricing per feature: [`SARVAM_FEATURES.md`](SARVAM_FEATURES.md).

---

## Architecture

```
Browser (Next.js 15, /p/<handle>)                FastAPI (api/, port 8100)
  Talk  mic ── WS /ws/stt/{h} ────────────────►  Sarvam realtime STT (Saaras)  → interim + final transcript
        ── POST /api/p/{h}/voice/stream ──────►  Sarvam 105B + tools, streamed
                                                 Bulbul WS (PCM16 24 kHz) ─────►  audio chunks, played as they arrive
  Chat  ── POST /api/p/{h}/chat ──────────────►  RAG (fastembed multilingual) → Sarvam 105B + tools
  Studio ── WS /ws/conversations/{id} ────────►  live view, owner takeover
                                                 SQLite via SQLAlchemy (Postgres via DATABASE_URL)
```

Tools available to the model: `get_slots`, `book_meeting`, `capture_lead`. Calendar is Google
free/busy when credentials are set, a mock calendar otherwise.

---

## Latency, measured

Measured on the development machine (single uvicorn worker, SQLite, Sarvam over the public
internet), warm, three or more turns each:

| Stage | Measured | What it means |
|---|---|---|
| Streaming STT, final transcript | **234 ms** after the caller stops speaking | The transcript is already there when the turn starts |
| `stt_ms` inside a turn | **1 to 22 ms** | Down from about 1,900 ms on the batch path |
| First audio out | **0.88 to 0.90 s** | A cached filler line ("ek second, calendar dekh raha hoon") that plays while the calendar tool runs |
| The answer's own speech starts | **2.5 to 3.0 s** | Same turn, once the model has the tool result |
| Full spoken turn | **6.2 s** (availability question) / **8.3 s** (with a booking) | End of caller speech to last audio chunk |
| First turn after a restart | 10.8 to 15.9 s | Why the pre-warm script exists |
| Chat turn, no tools | 1.4 to 1.8 s | |
| Bulbul batch TTS | 2.0 to 4.4 s per clip | Used for greeting and debrief |
| Bulbul WS first audio | 1.07 to 1.31 s | The Talk path |

Two things stated plainly, because they are easy to misread:

- **The sub-second first audio is a filler line, not the answer.** The model has not spoken yet
  at 0.9 s. The real answer starts at 2.5 to 3.0 s. The filler is in `api/app/main.py`
  (`FILLERS`), cached per language, and only plays when a tool call is in flight.
- **These are typical observed numbers, not a benchmark.** They depend on the Sarvam API's
  network latency from wherever you run it. The 6.2 s figure is a full sentence answer; a
  longer answer takes longer because it is spoken in full.

The one change that mattered most: streaming STT instead of a batch call after the caller
stops, which removed roughly 1.7 s from every turn, and putting the non-reasoning 105B model on
the fast path. `sarvam-105b` reasons before answering and can take 15 s, so it is only the
retry.

---

## Fresh machine: clone to a voice turn

Verified on Python 3.13 and Node 22. About five minutes, most of it `npm install`.

```bash
git clone https://github.com/hardikguptaofficialgit/standin && cd standin

python3.13 -m venv .venv
.venv/bin/pip install -r api/requirements.txt pytest

cp .env.example api/.env
mkdir -p ~/.secrets
printf '%s' 'YOUR_SARVAM_KEY' > ~/.secrets/sarvam_api_key
chmod 600 ~/.secrets/sarvam_api_key
echo "SARVAM_API_KEY_FILE=$HOME/.secrets/sarvam_api_key" >> api/.env

cd api
../.venv/bin/python -m alembic upgrade head
../.venv/bin/python -m app --seed-demo        # creates the demo persona /p/hardik
../.venv/bin/uvicorn app.main:app --port 8100
```

In a second terminal:

```bash
curl -s localhost:8100/api/health
# must contain "sarvam":"configured" and "sarvam_features":"on"
```

Then the web app:

```bash
cd web
npm install
echo NEXT_PUBLIC_API_URL=http://localhost:8100 > .env.local
npx next dev -p 3100
```

Open <http://localhost:3100>, sign in with the dev sign-in on `/login`, then open
`/p/strykerin` on the deployment (`/p/hardik` from a local seed) and press talk. Allow the microphone.

**The shortest honest path from clone to a working voice turn** is the API alone, no browser:

```bash
# any 5 to 20 s recording works; convert it to wav first if it is not one
#   ffmpeg -i memo.m4a -ar 16000 -ac 1 sample.wav
curl -s -X POST localhost:8100/api/p/hardik/voice -F audio=@sample.wav | python3 -m json.tool
```

That returns `transcript`, `reply`, `segments` (base64 WAV, one per sentence) and `latency`
(`stt_ms`, `llm_ms`, `tts_ms`, `total_ms`). If `reply` is populated and `segments` is not
empty, Sarvam speech to text, 105B and Bulbul all worked end to end.

Before a demo, warm the path so the first turn is not cold:

```bash
cd api && ../.venv/bin/python ../scripts_prewarm.py
```

It makes one trivial call each to speech to text, the chat model and text to speech, and prints
the timings. It says `SARVAM IS UNCONFIGURED` if the key did not resolve, which is the same
warning the API prints at startup and `/api/health` reports.

Notes that save an hour:

- **No Sarvam key still runs.** The app starts, everything Sarvam does returns mock audio and
  mock text, and both the startup log and `/api/health` say so. Useful for looking at the UI,
  not for judging the voice.
- **The first run downloads the embedding model** (fastembed multilingual, once, ~100 MB).
  `EMBED_MODEL=hash` in `api/.env` skips the download with weaker retrieval.
- **If the repo lives on a network volume, run `web/` from local disk.** Next's native SWC
  binary can fail to map there (SIGBUS); copy `web/` to `/tmp/webapp` and run it from there.
- The demo calendar is mock by default (slots 10:00 to 21:00 for the next seven days), so a
  booking still books without Google credentials. Real free/busy needs `GOOGLE_CLIENT_ID` and
  `GOOGLE_CLIENT_SECRET`.
- To clone a voice from a file: `cd api && ../.venv/bin/python ../scripts_clone_voice.py /path/sample.wav --handle hardik`.

---

## Demo run sheet

45 seconds, rehearsed in this order. Before the clock: `/api/health` shows
`"sarvam":"configured"`, the pre-warm has printed its timings, the tab is already on
`/p/hardik` with the microphone granted.

| Time | On screen | Say | What appears |
|---|---|---|---|
| 0:00 | `/p/hardik`, Talk tab, orb idle | "This is my StandIn. One link, and it answers as me." | Orb pulses |
| 0:02 | Press talk, speak Hinglish | "Hi, main Ravi bol raha hoon. Aapka rate kya hai, aur kal shaam ko call ho sakta hai?" | Transcript streams in mixed script |
| 0:14 | StandIn speaking | (silence) | Filler line at ~0.9 s, then the real answer in the cloned voice, naming a free slot and offering to book |
| 0:26 | Same | "Haan, kar do. Mera email ravi@example.com hai." | `get_slots` then `book_meeting` pills under the reply |
| 0:33 | StandIn speaking | (silence) | "Ho gaya. Kal subah 10 baje ka meeting confirm hai." |
| 0:38 | Studio → Bookings and Leads | "And the meeting is on the calendar, the lead is logged." | Booking row with the name and time, lead row with the email |
| 0:42 | Stop | | |

Safety nets, all verified in Chrome with a fake microphone:

- **The square button ends the caller's turn immediately** and posts whatever transcript exists,
  even if the room is quiet and the automatic pause detection never fires. Tap it rather than
  waiting on stage.
- **Short confirmations get mangled** ("haan" came back as "AAN"). Say "haan, kar do" as a
  full phrase, or type it in the chat tab.
- **Spoken emails drift** (ravi@example.com came back as ravii@...). Type the address in the
  chat tab, or spell it slowly and check the lead row before cutting to Studio.
- If the voice clone is unavailable, the StandIn speaks in a stock Bulbul voice and says so.
  Never let the demo depend on the clone.

---

## The two-minute microphone check

Only a real room proves the microphone path. Do this once on the machine you will present from,
before anything else, and keep the tab open afterwards.

1. Start the API and the web app (commands above), then confirm the key resolved:
   `curl -s localhost:8100/api/health` must show `"sarvam":"configured"`.
2. Open <http://localhost:3100/p/hardik> and press **Talk**. The browser asks for the microphone
   once. If it was denied earlier, click the lock in the address bar, set Microphone to Allow,
   and reload.
3. Say one full sentence and stop: *"Hi, main Ravi. Aapka rate kya hai?"*
4. **Good looks like this, in this order.** Your words appear under the orb while you are still
   speaking, and the final line lands within about 0.3 s of you stopping. Thinking shows for
   about a second. Audio starts at about 0.9 s (the filler line), the answer's own voice at 2.5
   to 3 s, and the answer is in the persona's cloned voice and names a real slot.
5. **Bad looks like this, and here is what each one means.**
   - Nothing appears at all: the socket never connected. Check the browser console for `/ws/stt`
     and that `NEXT_PUBLIC_API_URL` points at port 8100.
   - The transcript only appears about 2 s after you stop: the streaming socket failed and the
     page fell back to the batch call. The API log says `streaming STT failed`.
   - Words come back mangled or in the wrong language: microphone gain or distance. Use
     headphones, speak about 20 cm from the mic, and say confirmations as full phrases.
   - The answer is in a stock voice: the persona's clone did not resolve, and the response says
     `voice.cloned: false` with the reason.
   - You hear your own echo: speakers are feeding the microphone. Headphones.
6. If the room is quiet and the automatic stop never fires, tap the square button. It ends the
   turn with whatever transcript exists and answers immediately. That is the safety net, not a
   failure.
7. Run the same sentence a second time. The second turn is the honest latency; the first pays
   for a cold connection.

No microphone to hand? The same chain proves itself over HTTP, and prints the timings:

```bash
curl -s -X POST localhost:8100/api/p/hardik/voice -F audio=@sample.wav | python3 -m json.tool
```

---

## What is unfinished

Stated plainly, because a judge should hear it from the repo and not from a question.

- **No phone number.** Calling a real number would need Sarvam Voice Agents (Samvaad), which
  rents a number and replaces the orchestration here. Not built.
- **No barge-in.** The StandIn cannot be interrupted mid-sentence; the caller ends their own turn
  with the square button.
- **A fresh clone seeds the demo persona with a stock Bulbul voice.** The voice id of a real
  clone lives in the database, not in the repo, so `scripts_clone_voice.py` with a sample is
  what makes the persona sound like its owner.
- **Instant Voice Cloning and Sarvam Vision are beta on the account.** Both fail soft and say
  so (`voice.cloned: false`, `engine: "pypdf"`), so the demo degrades instead of dying, but a
  judge may see the fallback rather than the feature.
- **Three tests fail when a Sarvam key is present** (`api/tests/test_core.py`): they assert the
  no-provider-key mock behaviour. They pass without a key. Everything else passes; the Sarvam
  feature suite is 24 tests, all green.
- **This branch has not been deployed.** The API builds and runs locally (`api/Dockerfile`
  included); the web app builds with `next build`. Nothing here is pushed to the public site
  yet.
- **No real auth beyond the dev sign-in.** `ALLOW_DEV_LOGIN=0` plus Google OAuth is wired but
  unconfigured.

---

## Tests

```bash
cd api && ../.venv/bin/python -m pytest -q                                # 79 passed, 9 skipped (3 known failures with a key, above)
cd api && ../.venv/bin/python -m pytest -q tests/test_sarvam_features.py   # 24 passed, no key or network needed
```

The Sarvam suite monkeypatches the transport and forces every failure path: short reference
clip, cloning refused, model silent, Bulbul down, Saaras down, Vision job failed, image without
Vision, debrief without a cloned voice. The fallbacks are exercised, not just written.

---

## Repo map

```
api/app/voice.py         Sarvam Saaras + Bulbul + Instant Voice Cloning clients, Gnani kept behind VOICE_PROVIDER
api/app/main.py          FastAPI app: turns, the streaming STT socket, the voice-first / Vision / debrief routes
api/app/llm.py           provider order, Sarvam 105B fast and deep paths, tool calling, mock
api/app/sarvam_ai.py     the feature layer's Sarvam client (STT, chat, Bulbul, cloning, Vision)
api/app/voice_first.py   voice-first persona creation
api/app/vision_docs.py   Sarvam Vision intake with a pypdf fallback
api/app/debrief.py       voice debrief after a call
api/app/config.py        settings, key resolution from env or a private file, health
web/app/p/[handle]/      the public page: chat and talk
web/app/studio/          persona, knowledge, availability, conversations, bookings, leads
web/app/voice-start/     speak once, get a persona
SARVAM_FEATURES.md       the three Sarvam features in detail
```

---

## Security and limits

- Keys are read from the environment or a `chmod 600` file outside the repo, and are never
  logged or returned by any endpoint. `/api/health` reports whether a key resolved, not what it
  is.
- Public turns are rate-limited per IP (`RATE_LIMIT_PER_MIN`, default 30).
- Uploads are size-capped (8 MB audio, 10 MB document), filenames are sanitized, chat text is
  capped.
- Dev sign-in is for local demos: set `ALLOW_DEV_LOGIN=0` before exposing an instance.

---

<div align="center">

Built by [Hardik Gupta](https://github.com/hardikguptaofficialgit)

</div>
