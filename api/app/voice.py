"""Voice providers.

Sarvam is the default: Saaras v4 speech to text (codemix), Bulbul v4 Flash text to speech
(batch and WebSocket streaming), instant voice cloning with a stock-speaker fallback.
The legacy Gnani (vachana.ai) path stays behind VOICE_PROVIDER=gnani, and both fall back to a
mock tone when no key is configured.
"""
import io, base64, json, math, re, struct, wave, time, asyncio, httpx, logging
from . import config
log = logging.getLogger("voice")

def provider():
    return config.VOICE_PROVIDER

def ready():
    return config.voice_ready()

H = lambda: {"X-API-Key-ID": config.GNANI_API_KEY}

# ---------------- Sarvam (default) ----------------
def _sh():
    return {"api-subscription-key": config.SARVAM_API_KEY}

# Bulbul v4 Flash voices are language-tagged personas. Only the ones confirmed to exist are
# listed; anything else uses the default speaker, so a turn never fails on voice selection.
SPEAKERS = {"hi-IN": "kavya_hi_conversational", "en-IN": "ishita_en_customer",
            "bn-IN": "roopa_bn_conversational", "as-IN": "kangkana_as_conversational"}

def speaker_for(language):
    return SPEAKERS.get(language or "", config.SARVAM_DEFAULT_SPEAKER)

async def sarvam_stt(audio: bytes, filename="audio.wav"):
    """Saaras v4 REST in codemix mode: English words stay Latin, Indic words in native script.
    REST takes clips of 30 s or less, so long takes are split and sent in parallel."""
    parts = _split_wav(audio)
    async with httpx.AsyncClient(timeout=45) as c:
        async def one(part):
            r = await retry(lambda: c.post(f"{config.SARVAM_BASE}/speech-to-text", headers=_sh(),
                files={"file": (filename, part, "audio/wav")},
                data={"model": config.SARVAM_STT_MODEL, "mode": config.SARVAM_STT_MODE}))
            return r.json()
        js = await asyncio.gather(*(one(p) for p in parts))
    lang = next((j.get("language_code") for j in js if j.get("language_code")), "en-IN")
    return {"transcript": " ".join(j.get("transcript", "") for j in js).strip(),
            "language": lang, "mock": False, "chunks": len(parts)}

async def sarvam_tts(text: str, language="hi-IN", voice_id: str = ""):
    """Batch synthesis, returns WAV bytes. A cloned voice goes through /voices/clone; anything
    that fails there falls back to a stock Bulbul speaker so the turn still speaks."""
    language = {"hinglish": "hi-IN"}.get(language, language) or "hi-IN"
    async with httpx.AsyncClient(timeout=45) as c:
        if voice_id:
            try:
                # /voices/clone takes multipart/form-data, not JSON.
                form = {k: (None, v) for k, v in {
                    "voice_id": voice_id, "text": text, "language_code": language,
                    "output_audio_codec": "wav",
                    "speech_sample_rate": str(config.SARVAM_TTS_SAMPLE_RATE)}.items()}
                r = await retry(lambda: c.post(f"{config.SARVAM_BASE}/voices/clone", headers=_sh(), files=form))
                js = r.json()
                audio = js.get("audio_b64") or js.get("audio")
                if audio: return base64.b64decode(audio), False
                log.warning("voice clone synthesis returned no audio; using the stock speaker")
            except Exception as e:
                log.warning("voice clone synthesis failed (%s); using the stock speaker", type(e).__name__)
        body = {"text": text, "target_language_code": language, "model": config.SARVAM_TTS_MODEL,
                "speaker": speaker_for(language), "speech_sample_rate": config.SARVAM_TTS_SAMPLE_RATE,
                "output_audio_codec": "wav"}
        r = await retry(lambda: c.post(f"{config.SARVAM_BASE}/text-to-speech", headers=_sh(), json=body))
        return base64.b64decode(r.json()["audios"][0]), False

class TTSSession:
    """One Bulbul stream, prepared before its text exists.

    A sentence cannot be spoken until the model has written it, but the socket handshake and
    the config message can happen while the model is still writing. preopen() starts that work;
    stream() waits for it, sends the text and yields PCM. One session carries one sentence, so
    the "final" event keeps its meaning: this sentence is done.
    """

    def __init__(self, language="hi-IN", voice_id=""):
        self.language = {"hinglish": "hi-IN"}.get(language, language) or "hi-IN"
        self.voice_id = voice_id
        self._ws = None
        self._task = None

    def preopen(self):
        if self._task is None:
            self._task = asyncio.create_task(self._connect())
        return self._task

    async def _connect(self):
        if provider() != "sarvam" or not config.SARVAM_API_KEY: return
        import websockets
        url = f"{config.SARVAM_WS}?model={config.SARVAM_TTS_MODEL}&send_completion_event=true"
        self._ws = await websockets.connect(url, additional_headers=_sh(), open_timeout=15, close_timeout=5)
        await self._ws.send(json.dumps({"type": "config", "data": {
            "language_code": self.language, "speaker": speaker_for(self.language),
            "speech_sample_rate": config.SARVAM_TTS_SAMPLE_RATE,
            "output_audio_codec": "linear16", "min_buffer_size": config.SARVAM_TTS_MIN_BUFFER}}))

    async def stream(self, text: str):
        if self._task is not None:
            try: await self._task
            except Exception as e:
                log.warning("preopened speech socket failed (%s); opening one now", type(e).__name__)
                self._ws = None
        if self._ws is None:
            # No Sarvam socket (other provider or mock): use the ordinary path for this text.
            async for chunk in tts_stream(text, self.language, self.voice_id): yield chunk
            return
        await self._ws.send(json.dumps({"type": "text", "data": {"text": text}}))
        await self._ws.send(json.dumps({"type": "flush"}))
        while True:
            raw = await asyncio.wait_for(self._ws.recv(), timeout=30)
            msg = json.loads(raw)
            if msg.get("type") == "audio":
                audio = (msg.get("data") or {}).get("audio")
                if audio:
                    chunk = base64.b64decode(audio)
                    if chunk[:4] == b"RIFF": chunk = chunk[44:]
                    yield chunk
            elif msg.get("type") == "event":
                if (msg.get("data") or {}).get("event_type") == "final": return
            elif msg.get("type") == "error":
                raise RuntimeError(json.dumps(msg.get("data"))[:200])

    async def close(self):
        task, self._task = self._task, None
        ws, self._ws = self._ws, None
        if ws is not None:
            try: await ws.close()
            except Exception: pass
        elif task is not None and not task.done():
            task.cancel()   # a socket still connecting is not left open behind us


def tts_session(language="hi-IN", speaker_embedding=""):
    """A speech socket for one sentence, with its handshake already under way."""
    return TTSSession(language, _voice_id(speaker_embedding))


async def sarvam_tts_stream(text: str, language="hi-IN", voice_id: str = ""):
    """Bulbul over the WebSocket streaming API: config, then text, then flush, yielding raw
    16-bit mono PCM at STREAM_RATE so the browser can play the first chunk immediately."""
    session = TTSSession(language, voice_id)
    try:
        async for chunk in session.stream(text): yield chunk
    finally:
        await session.close()

async def sarvam_clone_voice(audio: bytes, filename="sample.wav", name="standin-voice"):
    """Instant voice cloning (beta). Returns a JSON blob holding a voice_id; raises so the caller
    can keep the stock speaker instead."""
    async with httpx.AsyncClient(timeout=90) as c:
        r = await c.post(f"{config.SARVAM_BASE}/voices/create", headers=_sh(),
                         files={"file": (filename, audio, "audio/wav")},
                         data={"name": name[:40], "language": "hi-IN"})
    if r.status_code not in (200, 201):
        log.error("Sarvam voice clone error %s", r.status_code)
        raise RuntimeError(f"Sarvam voice clone error ({r.status_code})")
    js = r.json()
    vid = js.get("voice_id") or (js.get("data") or {}).get("voice_id")
    if not vid: raise RuntimeError("Sarvam voice clone returned no voice_id")
    # Shared contract with the voice-first flow: provider, kind, voice_id, language.
    return json.dumps({"provider": "sarvam", "kind": "voice_clone", "voice_id": vid, "language": "hi-IN"})

# Voices are model-specific (a v2.5 voice sent to v3.0 is a 400). v3.0 voices speak all 10 languages.
V25_VOICES = {"hi-IN": "Nalini", "en-IN": "Kaveri", "ta-IN": "Asmita", "te-IN": "Suhana", "kn-IN": "Saanvi", "bn-IN": "Kirra", "ml-IN": "Reshma", "mr-IN": "Zahira", "gu-IN": "Falak", "pa-IN": "Mehuli"}
V3_VOICES = {"Avinash", "Shivani", "Lakshmi", "Kalpana", "Chetana", "Vasudha", "Riyaa", "Tarika", "Shubham", "Prakash", "Devansh", "Yashraj", "Harshad"}

def pick_voice(model, language):
    want = config.GNANI_DEFAULT_VOICE
    if model.startswith("timbre-v3"):
        return want if want in V3_VOICES else "Shivani"
    return want if want and want not in V3_VOICES and language == "hi-IN" else V25_VOICES.get(language, "Nalini")

def _split_wav(data: bytes, max_s=29):
    """Cut a WAV into <=29 s parts. Streamed WAVs (Gnani TTS, some browsers) carry a bogus
    0xFFFFFFFF length, so frame counts come from the bytes actually present, and every part
    is re-written with a correct header."""
    try:
        w = wave.open(io.BytesIO(data)); ch, sw, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
        frames = w.readframes(2**31 - 1)
    except Exception:
        return [data]
    step = rate * max_s * ch * sw
    out = []
    for i in range(0, max(len(frames), 1), step):
        b = io.BytesIO(); o = wave.open(b, "wb"); o.setnchannels(ch); o.setsampwidth(sw); o.setframerate(rate)
        o.writeframes(frames[i:i + step]); o.close(); out.append(b.getvalue())
    return out

async def gnani_stt(audio: bytes, filename="audio.wav"):
    if not config.GNANI_API_KEY:
        return {"transcript": "", "language": "en-IN", "mock": True}
    parts = _split_wav(audio)  # REST accepts <=30 s, so long takes are cut and sent in parallel
    async with httpx.AsyncClient(timeout=30) as c:
        async def one(part):
            r = await retry(lambda: c.post(f"{config.GNANI_BASE}/stt/v3", headers=H(),
                files={"audio_file": (filename, part, "audio/wav")},
                data={"model": "prisma-v3.0", "language_code": "indic-auto", "format": "codemix"}))
            return r.json()
        js = await asyncio.gather(*(one(p) for p in parts))
    lang = next((j.get("detected_language_code") for j in js if j.get("detected_language_code")), "en-IN")
    return {"transcript": " ".join(j.get("transcript", "") for j in js).strip(), "language": lang, "mock": False, "chunks": len(parts)}

async def retry(call, tries=3):
    """Retry timeouts, 5xx and 429 (honouring Retry-After, capped); other 4xx fail fast."""
    for i in range(tries):
        wait = 0.8 * (i + 1)
        try:
            r = await call()
            if r.status_code < 500 and r.status_code != 429: r.raise_for_status(); return r
            if i == tries - 1: r.raise_for_status()
            try: wait = min(3.0, float(r.headers.get("retry-after", wait)))
            except ValueError: pass
        except (httpx.TimeoutException, httpx.TransportError):
            if i == tries - 1: raise
        await asyncio.sleep(wait)

def sentences(text: str, max_len=220):
    """Split a reply into speakable segments so the first one can play while the rest synthesize."""
    parts = [p.strip() for p in re.split(r"(?<=[.!?\u0964])\s+", text or "") if p.strip()]
    out = []
    for p in parts:
        if out and len(out[-1]) + len(p) < 60: out[-1] += " " + p
        else: out.append(p[:max_len])
    return out or ([text] if text else [])

async def speak(text, language, embedding=""):
    """Synthesize sentence segments in parallel. Any Gnani failure falls back cleanly to the
    mock tone (client then uses browser speech) instead of failing the turn."""
    t0 = time.perf_counter(); segs = sentences(text)
    try:
        # Gnani rate-limits bursts (429), so its segments go one at a time. Sarvam's batch
        # endpoint takes them together: the reply is whole in about the time of its longest
        # sentence instead of the sum of all of them.
        sem = asyncio.Semaphore(4 if provider() == "sarvam" else 1)
        async def one(s):
            async with sem: return await tts(s, language, embedding)
        res = await asyncio.gather(*(one(s) for s in segs))
        return [r[0] for r in res], any(r[1] for r in res), None, round((time.perf_counter() - t0) * 1000)
    except Exception as e:
        log.warning("Segmented TTS failed (%s); trying one full-text call", e)
        try:
            await asyncio.sleep(1.0)
            wav, mock = await tts(text, language, embedding)
            return [wav], mock, None, round((time.perf_counter() - t0) * 1000)
        except Exception as e2:
            e = e2
        log.warning("TTS failed, falling back: %s", e)
        return [_mock_wav(text)], True, f"tts:{type(e).__name__}", round((time.perf_counter() - t0) * 1000)

async def gnani_tts(text: str, language="hi-IN", speaker_embedding: str = ""):
    if not config.GNANI_API_KEY:
        return _mock_wav(text), True
    language = {"hinglish": "hi-IN"}.get(language, language)  # Gnani has no separate Hinglish code
    body = {"text": text, "audio_config": {"sample_rate": 24000, "encoding": "linear_pcm", "container": "wav"}}
    if speaker_embedding:
        body.update(model="vachana-vc-v1", speaker_embedding=json.loads(speaker_embedding))
    else:
        body.update(model=config.GNANI_TTS_MODEL, voice=pick_voice(config.GNANI_TTS_MODEL, language), language=language if language else "hi-IN")
    async with httpx.AsyncClient(timeout=20) as c:
        r = await retry(lambda: c.post(f"{config.GNANI_BASE}/api/v1/tts/inference", headers=H(), json=body))
    return r.content, False

async def gnani_clone_embedding(audio: bytes, filename="sample.wav"):
    if not config.GNANI_API_KEY:
        return json.dumps({"embedding": "mock", "shape": [1, 768], "dtype": "torch.bfloat16"})
    async with httpx.AsyncClient(timeout=90) as c:
        r = await c.post(f"{config.GNANI_BASE}/api/v1/tts/voice-clone/embeddings", headers=H(), files={"audio_file": (filename, audio)})
    if r.status_code != 200:
        log.error("Gnani voice clone error %s: %s", r.status_code, r.text)
        try:
            err_msg = r.json().get("message") or r.text
        except Exception:
            err_msg = r.text
        raise RuntimeError(f"Gnani API error ({r.status_code}): {err_msg}")
    return json.dumps(r.json()["data"]["voice_clone_embedding"])

def wav_seconds(data: bytes):
    """Duration of a WAV clip from its bytes (None when it is not a WAV we can read)."""
    if data[:4] != b"RIFF": return None
    try:
        w = wave.open(io.BytesIO(data)); rate, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
        i = data.find(b"data", 12)
        return (len(data) - i - 8) / (rate * ch * sw) if i > 0 else w.getnframes() / rate
    except Exception: return None

def _mock_wav(text: str):
    """Soft syllable-like hum so the voice orb has real audio to react to without a key."""
    rate = 16000; dur = min(6.0, 0.35 + len(text) * 0.045)
    b = io.BytesIO(); w = wave.open(b, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
    frames = bytearray()
    for i in range(int(rate * dur)):
        t = i / rate
        env = max(0.0, math.sin(math.pi * (t * 4.2 % 1))) ** 2
        s = 0.18 * env * (math.sin(2 * math.pi * 180 * t) + 0.4 * math.sin(2 * math.pi * 360 * t))
        frames += struct.pack("<h", int(s * 32767 * 0.6))
    w.writeframes(bytes(frames)); w.close()
    return b.getvalue()

STREAM_RATE = 24000

async def gnani_tts_stream(text: str, language="hi-IN", speaker_embedding: str = ""):
    """Timbre SSE: yields raw 16-bit mono PCM at STREAM_RATE as chunks are generated, so the
    browser can start playing well before the sentence is fully synthesized."""
    if not config.GNANI_API_KEY:
        w = wave.open(io.BytesIO(_mock_wav(text))); yield w.readframes(w.getnframes()); return
    language = {"hinglish": "hi-IN"}.get(language, language) or "hi-IN"
    body = {"text": text, "audio_config": {"sample_rate": STREAM_RATE, "encoding": "linear_pcm", "container": "raw", "num_channels": 1, "sample_width": 2}}
    if speaker_embedding:
        body.update(model="vachana-vc-v1", speaker_embedding=json.loads(speaker_embedding), language=language)
    else:
        body.update(model=config.GNANI_TTS_MODEL, voice=pick_voice(config.GNANI_TTS_MODEL, language), language=language)
    for attempt in range(3):
        got = False
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(20, read=20)) as c:
                async with c.stream("POST", f"{config.GNANI_BASE}/api/v1/tts/sse", headers=H(), json=body) as r:
                    if r.status_code == 429 or r.status_code >= 500:
                        await r.aread(); raise httpx.HTTPStatusError("retryable", request=r.request, response=r)
                    r.raise_for_status()
                    event = ""
                    async for line in r.aiter_lines():
                        if line.startswith("event:"): event = line[6:].strip()
                        elif line.startswith("data:"):
                            d = json.loads(line[5:].strip() or "{}")
                            if event == "error": raise RuntimeError(d.get("message", "tts error"))
                            if d.get("audio"):
                                a = base64.b64decode(d["audio"])
                                if a[:4] == b"RIFF": a = a[44:]  # guard: some servers prepend a WAV header
                                got = True; yield a
                            if d.get("is_final"): return
            return
        except httpx.HTTPStatusError as e:
            if got or attempt == 2 or e.response.status_code not in (429,) and e.response.status_code < 500: raise
            await asyncio.sleep(0.8 * (attempt + 1))


# ---------------- dispatchers: same signatures the API layer already calls ----------------
def _voice_id(embedding: str) -> str:
    """A cloned voice is stored in personas.voice_embedding as JSON:
    {"provider":"sarvam","kind":"voice_clone","voice_id":"svc-...","language":"hi-IN"}.
    Branch on provider so a clone written by another flow still works here, and so a legacy
    Gnani embedding (768 floats) is never mistaken for one."""
    if not embedding or "mock" in embedding: return ""
    try:
        js = json.loads(embedding)
    except Exception:
        return ""
    if not isinstance(js, dict): return ""
    if js.get("provider") and js.get("provider") != "sarvam": return ""
    return js.get("voice_id", "")

async def stt(audio: bytes, filename="audio.wav"):
    if provider() == "sarvam":
        if not config.SARVAM_API_KEY: return {"transcript": "", "language": "en-IN", "mock": True}
        return await sarvam_stt(audio, filename)
    return await gnani_stt(audio, filename)

async def tts(text: str, language="hi-IN", speaker_embedding: str = ""):
    if provider() == "sarvam":
        if not config.SARVAM_API_KEY: return _mock_wav(text), True
        return await sarvam_tts(text, language, _voice_id(speaker_embedding))
    return await gnani_tts(text, language, speaker_embedding)

async def tts_stream(text: str, language="hi-IN", speaker_embedding: str = ""):
    if provider() == "sarvam":
        if not config.SARVAM_API_KEY:
            w = wave.open(io.BytesIO(_mock_wav(text))); yield w.readframes(w.getnframes()); return
        async for chunk in sarvam_tts_stream(text, language, _voice_id(speaker_embedding)): yield chunk
        return
    async for chunk in gnani_tts_stream(text, language, speaker_embedding): yield chunk

async def clone_embedding(audio: bytes, filename="sample.wav", name="standin-voice"):
    if provider() == "sarvam":
        if not config.SARVAM_API_KEY: return json.dumps({"voice_id": "mock"})
        return await sarvam_clone_voice(audio, filename, name)
    return await gnani_clone_embedding(audio, filename)
