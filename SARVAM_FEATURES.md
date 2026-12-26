# Sarvam feature layer

Three features added on top of the speech port. They use Sarvam products for things a generic
voice stack cannot do, and every one of them is visible to a caller or an owner inside the
first minute.

Branch: `sarvam-swap`, merged with the Saaras / Bulbul / 105B speech port. Everything below runs on
one Sarvam key alongside the public turn pipeline.

Everything here is additive: new modules, new endpoints, no schema change, no new Python
dependency (plain `httpx`). The public turn pipeline (`chat`, `voice`, `voice/stream`) is
untouched.

| Feature | Sarvam products | Owner or caller sees it | Build cost paid |
| --- | --- | --- | --- |
| 1. Voice-first persona | Saaras v4, Sarvam 105B, Instant Voice Cloning, Bulbul v4 Flash | Owner: speak 30 s, get a finished StandIn that sounds like them | ~₹0.6 per run |
| 2. Sarvam Vision intake | Sarvam Vision (`/doc-ai/v1/job/parse`) | Caller: asks about a scanned or handwritten document and gets an answer | per page, see pricing |
| 3. Voice debrief | Sarvam 105B, Bulbul (cloned voice) | Owner: a 20 s memo in their own voice after every call | ~₹0.2 per call |

Prices from https://docs.sarvam.ai/api/getting-started/pricing.md (read 2026-12-25):
STT ₹0.49/min, Bulbul v4 Flash ₹2 per 1,000 characters, Instant Voice Cloning ₹2 per 1,000
characters, Sarvam 105B ₹10 per 1M input and ₹25 per 1M output tokens.

---

## 1. Voice-first persona creation — "Say who you are, get a persona"

**What it is.** The owner records one 20 to 45 second introduction: what they do, what they
charge, what people ask them. One request returns a persona with name, headline, bio, rates,
FAQs and conversation languages filled in, a cloned voice made from the same clip, and a
spoken greeting in the language they actually spoke.

**Why it is different.** Every other entry will make you type a profile and then upload a
voice sample. Here one Hinglish voice note does both, because Saaras transcribes code-mixed
speech, 105B structures it into fields, and instant cloning needs only the clip it already
heard. It is the fastest path from "nothing" to "a link that answers in my voice", and it
only works because the three Sarvam products share the same 11-language speech stack.

**Demo (about 50 seconds).** Open `/voice-start`, press record, talk for 30 seconds, press
"Build my StandIn from this". Watch the four stages, hear the greeting come back in the cloned
voice, then open `/p/<handle>` and ask a question the introduction answers.

**Cost.** About ₹0.6: STT for 40 seconds (~₹0.33), one 105B call (~₹0.02), Bulbul + cloning
for a 100-character greeting (~₹0.4).

**Risk.** Instant voice cloning is in beta and refuses a short reference clip: a live call with
a 2 second clip returns 422, a 19 second clip works. So the endpoint needs at least 10 seconds
of speech, and for a longer introduction it cuts the most energetic 14 second window
(`sarvam_ai.clip_for_clone`) instead of refusing the take. If cloning is not enabled on the
account, the response still returns a persona, sets `voice.cloned: false`, gives the reason,
and speaks the greeting in a stock Bulbul voice instead of pretending.

**Endpoints**

```
POST /api/personas/voice-first            multipart: audio, handle?, language_hint?
POST /api/personas/{pid}/voice-first      same, rewrites an existing persona
GET  /api/personas/{pid}/voice/preview-sarvam
```

The cloned voice id is stored in the existing `personas.voice_embedding` column as
`{"provider": "sarvam", "kind": "voice_clone", "voice_id": "svc-...", "language": "hi-IN"}`.
Readers that expect a Gnani embedding can tell them apart with `voice_first.clone_metadata()`;
the speech port should branch on `provider` when it builds the TTS call.

---

## 2. Sarvam Vision document intake — "StandIn reads what pypdf cannot"

**What it is.** The existing knowledge upload reads PDFs with `pypdf`, which returns nothing
for a scan, a phone photo, handwriting or most Indic-script documents. The new endpoint sends
the file to Sarvam Vision, gets Markdown back with layout, reading order and tables intact,
and indexes it into the same `chunks` table the RAG already searches.

**Why it is different.** Most hackathon entries use speech plus an LLM. Document
intelligence is the Sarvam product almost nobody touches, and it is the one that makes an
Indian small business usable: a scanned GST invoice, a handwritten loan form, a Tamil
brochure. Asking a question about a photo of a page and hearing the answer is a 40 second
demo that no generic RAG stack can copy.

**Demo (about 40 seconds).** Studio → Persona → "Scan or handwritten (Sarvam Vision)", pick a
scanned Hindi invoice, then on the public page ask "total kitna hai?" and hear the answer.

**Risk.** Document AI is beta and asynchronous: submit, poll, download. A one-page document
took a few seconds in the docs' own examples, but a big scan can take a minute, so the
endpoint waits up to 150 seconds and then reports. Fallback is explicit, never silent: the
response's `engine` is `sarvam-vision` or `pypdf`, and `vision_error` says why Vision was
skipped (no key, job failed, no text).

**Endpoints**

```
POST /api/personas/{pid}/docs/scan    multipart: file, language?, content_type?
```

`language` is the document's language (`hi-IN`, `ta-IN`, ...); omit it and Sarvam Vision uses
its Indic default. `content_type` is `printed`, `handwritten` or `mixed`.

---

## 3. Voice debrief — "Your StandIn calls you back"

**What it is.** After a chat or a call, the owner taps one button and gets a 20 second voice
memo in their own cloned voice: who called, what they wanted, what got booked, and what still
needs their reply. 105B writes it from the real transcript; Bulbul speaks it.

**Why it is different.** Owners do not read dashboards while walking. A voice note in your own
voice is the one notification you will actually play, and it closes the loop the product
already promises ("it books the meeting and logs the lead") by telling the owner what
happened, out loud, in their language.

**Demo (about 25 seconds).** Make a call on `/p/<handle>` as a visitor, open Studio →
Conversations, press "Voice debrief", play it.

**Latency note.** Batch TTS takes 2.0 to 4.4 s for a full clip, while the WebSocket path
returns first audio in about 1.1 s. A 20 second memo arriving in ~3 s is fine for tap-to-play;
if it ever feels slow, the WebSocket path is where to look, not the model.

**Risk.** The memo is only as good as the transcript, and a cloned voice needs a cloned voice
to exist; without one it speaks in a stock Bulbul voice and says so in the response
(`voice: "stock_fallback"`). The memo text overwrites `conversations.summary`, which the
existing summariser also writes, so the last writer wins: acceptable because both are
summaries of the same conversation, but worth knowing.

**Endpoints**

```
POST /api/conversations/{cid}/debrief         generate (or regenerate) the memo
GET  /api/conversations/{cid}/debrief         memo text + audio_url
GET  /api/conversations/{cid}/debrief/audio   the WAV
```

---

## Configuration

Copy `.env.example` to `api/.env` and set one key; every Sarvam product above uses it. The
defaults in `api/app/config.py` are already the models used in the demo:

```
SARVAM_API_KEY=...                 # or SARVAM_API_KEY_FILE=/path/to/a/chmod-600/file
SARVAM_STT_MODEL=saaras:v4
SARVAM_TTS_MODEL=bulbul:v4-flash
SARVAM_CHAT_MODEL=sarvam-105b
SARVAM_VOICE_MODEL=sarvam-105b-conversations
```

`GET /api/health` reports `sarvam_features: "on"` when a key is present, `"mock"` otherwise.

---

## What was verified, and what was not

Verified here:

- The Python suite: `cd api && ../.venv/bin/python -m pytest -q tests/test_sarvam_features.py`
  (24 tests, all Sarvam calls monkeypatched, no key and no network needed). It covers WAV
  splitting and joining, the 14 second clone window, text chunking at the endpoint limits,
  tolerant JSON extraction, a 201 from `/voices/create` with `data.voice_id`, `audio_b64` from
  `/voices/clone`, multipart (not JSON) clone requests, the voice-first flow end to end
  (persona created, profile re-indexed, voice id stored, greeting served), the short-clip and
  no-key errors, Sarvam Vision ingest with the engine reported, the explicit
  Vision-unavailable message, and the debrief (text, cloned voice, audio served, owner-only
  access).
- Endpoint shapes, limits and model ids against `docs.sarvam.ai` on 2026-12-25: Saaras v4
  modes and 30 second REST limit, Bulbul 11 languages and 2,500 character limit, `/voices/clone`
  1,000 character limit and cross-lingual cloning, `/voices/create` 10 to 15 second reference
  clip, `/doc-ai/v1/job/parse` + status + download-url, Sarvam 105B tool calling.

Confirmed against a real key by the speech-port agent, and now coded to match:

- `/voices/clone` is multipart form-data; sending JSON returns "text: Field required" even when
  text is present. This client always sends multipart.
- `/voices/clone` returns `audio_b64` (`audio` is a deprecated alias), read first here.
- `/voices/create` returns HTTP **201**, not 200, with `voice_id` nested at `data.voice_id`;
  the client accepts any 2xx and either shape.
- A 2 second reference clip returns 422; 10 to 19 seconds is the working window, so the
  endpoint refuses under 10 s up front and cuts a 14 s window from longer takes.

Not verified here:

- Whether Instant Voice Cloning and Document AI are enabled on the account you demo from. Both
  are beta. If cloning is off, feature 1 still works and says so; if Document AI is off,
  feature 2 falls back to `pypdf` and says so.

Verified against a live key since the merge (2026-12-25): the speech port's Saaras, Bulbul,
Bulbul WebSocket, realtime streaming STT and 105B paths all answered, and the voice-first flow
cloned a voice and returned a greeting in it. `next build` and `tsc --noEmit` pass on the web
changes.

## Files

```
api/app/sarvam_ai.py            Sarvam client: STT, chat, Bulbul, cloning, Vision parse
api/app/voice_first.py          feature 1
api/app/vision_docs.py          feature 2
api/app/debrief.py              feature 3
api/app/config.py               Sarvam settings + health flag
api/app/main.py                 five new routes, clearly marked section
api/tests/test_sarvam_features.py
web/app/voice-start/page.tsx    record, build, hear the greeting
web/app/studio/persona/page.tsx "Scan or handwritten (Sarvam Vision)" + link to /voice-start
web/app/studio/conversations/page.tsx  "Voice debrief" button and player
```

## Considered and not built

- **A real phone number (Sarvam Voice Agents / Samvaad).** The single most impressive demo
  ("call this number and talk to my StandIn") but it rents a number, spends credits per minute,
  and replaces the orchestration the speech port is building. Worth doing only if the port
  is abandoned in favour of Samvaad.
- **Barge-in with realtime WebSocket STT.** Big perceptual win, but it rewrites the streaming
  voice path that the port owns, so it would collide rather than add.
- **Two-way real-time translation.** Already rejected as something any AI can do.

---

## Degrading instead of dying

A live demo dies when a call fails and the screen shows an error. Every path here fails soft
and says what it is doing, in plain words the presenter can read out:

| Failure | What still happens | What the user sees |
| --- | --- | --- |
| Reference clip under 10 s | Profile and greeting still produced | `voice.cloned: false`, notice: "This persona is using a stock Sarvam voice: the clip is 4 seconds and cloning needs at least 10" |
| Cloning refused or not enabled (403/422/500) | Profile, greeting in a stock voice | Same notice, with the service's own reason |
| Sarvam 105B does not answer | Profile built from the speaker's own words, unedited | `fields_engine: "transcript"`, notice: "Sarvam 105B did not answer, so the profile is your own words, unedited" |
| Bulbul fails as well | Persona saved, greeting written as text | `preview_audio_b64: ""`, notice: "The greeting audio could not be generated just now" |
| Saaras fails | Nothing to work from, so a 422 with plain words; a typed `text_hint` still builds the persona | "Sarvam could not transcribe that clip (…). Type what you said and try again." |
| Vision parse fails | Local pypdf text path, indexed as usual | `engine: "pypdf"`, `needs_review: true`, `vision_error` with the reason |
| Vision only partly read a document | What it read is indexed | `needs_review: true` |
| Image with Vision unavailable | 422 explaining that an image needs Vision | "Image documents need Sarvam Vision. …" |
| Debrief speech fails | Memo text is still saved to the conversation | `audio: false`, `audio_url: null`, `audio_error`; the text is in the response and in the Studio header |
| Debrief model fails | Memo written from the transcript | `engine: "transcript"`, e.g. "Rekha called and said: …" |

Every one of those rows has a test that forces the failure through a fake transport
(`api/tests/test_sarvam_features.py`), so the fallback is exercised, not just present.

---

## Run sheet, in order, every time

1. Start the API: `cd api && ../.venv/bin/uvicorn app.main:app --port 8100`.
2. Start the web app: `cd web && npx next dev -p 3100` (or `next build && next start` for the demo).
3. Run the pre-warm: `cd api && ../.venv/bin/python ../scripts_prewarm.py`. Wait until it prints all four lines (stt, chat, tts, tts ws) with timings, not an error. This is not optional: the first turn after a restart costs about 2.5 extra seconds.
4. Check `curl -s localhost:8100/api/health` says `"sarvam":"configured"` and `"sarvam_features":"on"`.
5. Open `/p/hardik` on the Talk tab, grant the mic, then start the clock.
6. Know the safety net: the square button ends the turn immediately and answers with whatever transcript exists, even if the room is quiet and the automatic pause detection never fires. Tap it rather than waiting on stage. Verified in Chrome with a fake microphone: tapping it posted the turn with the interim transcript and the page went straight to Thinking.

## The 30 second run

The bar: one person speaks Hinglish for about 20 seconds, the StandIn answers in Hindi, and a
meeting lands on the calendar. Rehearse this exact order.

Before the clock starts: `/api/health` shows `sarvam_features: "on"`; the demo persona
(`/p/hardik`) exists with its voice cloned; the calendar is connected (or mock slots are on,
which still book); the browser tab is already on the public page with the mic permission
granted from the rehearsal.

| Time | Screen | Out loud | What appears |
| --- | --- | --- | --- |
| 0:00 | Phone or laptop on `/p/hardik`, Talk tab open, orb idle | "Yeh mera StandIn hai. Main isse Hindi mein baat karta hoon." | The orb pulses; the Talk tab is armed |
| 0:02 | Hold to talk | "Hi, main Ravi bol raha hoon. Aapka rate kya hai, aur kal shaam ko call ho sakta hai?" | Transcript streams in as Hinglish, in mixed script |
| 0:14 | StandIn speaking | (silence, let it talk) | Hinglish reply in the cloned voice, e.g. "Mera rate 25,000 rupaye per week se shuru hota hai. Kal shaam ka koi slot nahi hai, par 26 December subah 10 baje free hai, book karoon?" |
| 0:26 | Same screen | "Haan, kar do. Mera email ravi@example.com hai." | `check_availability` then `book_meeting` pills appear under the reply |
| 0:33 | StandIn speaking | (silence) | "Ho gaya. 26 December subah 10 baje ka meeting confirm hai. Invite aapke email par aa jayega." |
| 0:38 | Cut to Studio, Bookings + Leads | "Aur meeting calendar par hai, lead bhi log ho gaya." | The booking row with Ravi's name and time, the lead with the email, the conversation summary |
| 0:42 | Stop | | |

### Measured on the demo machine, not hoped for

Warm, three or more turns, on the development machine with the Sarvam key live:

- Streaming speech to text: the final transcript lands 234 ms after the caller stops, and
  `stt_ms` inside the turn is 1 to 22 ms. This replaced a batch call that cost about 1,900 ms
  per turn.
- First audio out: 0.88 to 0.90 s, and that first audio is a cached filler line while the
  calendar tool runs. The answer's own speech starts at 2.5 to 3.0 s.
- Full spoken turn, end of speech to last audio chunk: 6.2 s for an availability question,
  8.3 s when it also books. The first turn after a restart costs 10.8 to 15.9 s, which is what
  the pre-warm script is for. Before the fast-model-first change one turn took 25 s because a
  single reasoning call took 15 s; the chain now tries the non-reasoning model first with a 5 s
  budget and only falls back to `sarvam-105b` if that fails.
- Chat turn with no tools: 1.4 to 1.8 s.

### Two speech-recognition cautions for whoever drives the demo

- Short confirmations get mangled: "Haan" came back as "AAN" / "H A A N". Say "haan, kar do" as a full phrase, or type the confirmation in the chat tab.
- Spoken email addresses drift: ravi@example.com was transcribed as ravii@example.com and ravie@example.com. Type the address in the chat tab, or spell it slowly and check the lead row before cutting to Studio.

The mock calendar offers weekday and weekend slots from 10:00 to 21:00 for the next seven days on the demo persona, so "kal shaam" finds something to book. A genuinely impossible request still returns no slots, which is the fail-soft path, not a bug.

Two optional beats around it, if there is time:

- **The opener (50 s, before the call):** `/voice-start`, record 20 s about yourself in
  Hinglish, press build, hear the greeting come back in your own voice. Then open the link and
  run the 30 second call, so the audience has seen where the voice came from.
- **The closer (10 s, after the call):** Studio → Conversations → "Voice debrief". The memo
  plays in the owner's cloned voice: who called, what they wanted, what got booked.

If a stage is slow on the day: the Talk tab shows Hear / Think / Speak timings, so say the
timing out loud instead of waiting silently ("that is the speech-to-text at about a second").
If cloning fell back to a stock voice, say so first: "cloning is beta and the account is on a
stock voice today; the profile and the booking are the same either way."
