"""Thin Sarvam API client used by the Sarvam feature layer (voice-first creation,
Sarvam Vision document intake, voice debrief).

Deliberately plain httpx: no SDK dependency, same style as the existing voice module.
Every function raises SarvamError with the service's own message so callers can decide
between falling back and reporting the failure.

Endpoints used (docs.sarvam.ai, read 2026-12-25):
  POST /speech-to-text            Saaras v4, modes transcribe|translate|verbatim|translit|codemix
  POST /v2/chat/completions       Sarvam 105B, OpenAI-compatible
  POST /text-to-speech            Bulbul v4 Flash (bulbul:v3 for non hi/en default speaker)
  POST /voices/create             instant voice cloning -> voice_id (svc-...)
  POST /voices/clone              speech in a cloned voice, cross-lingual
  POST /doc-ai/v1/job/parse       Sarvam Vision parse (async job)
  GET  /doc-ai/v1/job/{id}/status
  GET  /doc-ai/v1/job/{id}/download-url
"""
import asyncio, base64, io, json, logging, time, wave, zipfile
import httpx
from . import config

log = logging.getLogger("sarvam")


class SarvamError(RuntimeError):
    """A Sarvam call failed. The message is safe to log and to show to an owner."""


def available() -> bool:
    return bool(config.SARVAM_API_KEY)


def _headers() -> dict:
    return {"api-subscription-key": config.SARVAM_API_KEY}


def _detail(r: httpx.Response) -> str:
    try:
        body = r.json()
    except Exception:
        return (r.text or "")[:200]
    for key in ("error", "detail", "message"):
        value = body.get(key) if isinstance(body, dict) else None
        if isinstance(value, str) and value:
            return value[:200]
        if isinstance(value, dict):
            for inner in ("message", "detail", "title"):
                if isinstance(value.get(inner), str):
                    return value[inner][:200]
    return (r.text or "")[:200]


async def _request(method: str, path: str, *, json_body=None, files=None, data=None,
                   timeout: float | None = None, tries: int = 3, raw: bool = False):
    """Call Sarvam with bounded retries. 402 (credits) and 401/403 (key) fail immediately:
    retrying those only burns time."""
    if not available():
        raise SarvamError("SARVAM_API_KEY is not configured")
    url = f"{config.SARVAM_BASE}{path}"
    last: Exception | None = None
    for attempt in range(tries):
        try:
            async with httpx.AsyncClient(timeout=timeout or config.SARVAM_TIMEOUT) as client:
                r = await client.request(method, url, headers=_headers(), json=json_body, files=files, data=data)
            if 200 <= r.status_code < 300:
                # /voices/create answers 201 and a doc-ai job can answer 202, so accept the
                # whole 2xx range rather than only 200.
                return r.content if raw else r.json()
            if r.status_code == 402:
                raise SarvamError("Sarvam credits are exhausted (402). Top up Indus credits and retry.")
            if r.status_code in (401, 403):
                raise SarvamError(f"Sarvam rejected the key ({r.status_code}): {_detail(r)}")
            if r.status_code == 429 or r.status_code >= 500:
                last = SarvamError(f"Sarvam {r.status_code}: {_detail(r)}")
                retry_after = r.headers.get("retry-after")
                try:
                    wait = min(4.0, float(retry_after)) if retry_after else 0.7 * (attempt + 1)
                except ValueError:
                    wait = 0.7 * (attempt + 1)
                await asyncio.sleep(wait)
                continue
            raise SarvamError(f"Sarvam {r.status_code}: {_detail(r)}")
        except (httpx.TimeoutException, httpx.TransportError) as e:
            last = SarvamError(f"Sarvam network error: {type(e).__name__}")
            await asyncio.sleep(0.7 * (attempt + 1))
    raise last or SarvamError("Sarvam request failed")


# ---------------------------------------------------------------- audio helpers
def split_wav(data: bytes, max_seconds: float = 29.0) -> list[bytes]:
    """REST speech-to-text accepts 30 s per request, so long takes are cut into parts and
    transcribed in parallel. Non-WAV input is sent as one part."""
    try:
        src = wave.open(io.BytesIO(data))
        channels, width, rate = src.getnchannels(), src.getsampwidth(), src.getframerate()
        frames = src.readframes(2 ** 31 - 1)
    except Exception:
        return [data]
    step = max(1, int(rate * max_seconds) * channels * width)
    parts = []
    for i in range(0, max(len(frames), 1), step):
        buf = io.BytesIO()
        out = wave.open(buf, "wb")
        out.setnchannels(channels)
        out.setsampwidth(width)
        out.setframerate(rate)
        out.writeframes(frames[i:i + step])
        out.close()
        parts.append(buf.getvalue())
    return parts or [data]


def concat_wav(parts: list[bytes]) -> bytes:
    """Join WAV chunks that share a format. Anything else returns the first usable chunk."""
    usable = []
    params = None
    for part in parts:
        try:
            w = wave.open(io.BytesIO(part))
            this = (w.getnchannels(), w.getsampwidth(), w.getframerate())
            frames = w.readframes(2 ** 31 - 1)
        except Exception:
            continue
        if params is None:
            params = this
        if this != params:
            continue
        usable.append(frames)
    if not usable:
        return parts[0] if parts else b""
    channels, width, rate = params
    buf = io.BytesIO()
    out = wave.open(buf, "wb")
    out.setnchannels(channels)
    out.setsampwidth(width)
    out.setframerate(rate)
    out.writeframes(b"".join(usable))
    out.close()
    return buf.getvalue()


def wav_seconds(data: bytes) -> float | None:
    """Duration of a WAV clip, or None when it is not a WAV we can read."""
    try:
        w = wave.open(io.BytesIO(data))
        return w.getnframes() / float(w.getframerate() or 1)
    except Exception:
        return None


CLONE_MIN_SECONDS = 10.0
CLONE_WINDOW_SECONDS = 14.0


def clip_for_clone(data: bytes, seconds: float = CLONE_WINDOW_SECONDS,
                   min_seconds: float = CLONE_MIN_SECONDS) -> bytes:
    """Instant cloning wants one clean speaker for 10 to 15 s. A longer introduction is cut to
    its most energetic window instead of being refused, so a 40 s self-introduction still clones.
    Raises ValueError for a clip shorter than `min_seconds`."""
    try:
        src = wave.open(io.BytesIO(data))
        channels, width, rate = src.getnchannels(), src.getsampwidth(), src.getframerate()
        frames = src.readframes(2 ** 31 - 1)
    except Exception:
        return data  # not a WAV: hand it to the service unchanged and let it decide
    total = len(frames) / float(max(1, rate * channels * width))
    if total < min_seconds:
        raise ValueError(f"That clip is {total:.0f} seconds. Voice cloning needs at least {int(min_seconds)} seconds of clean speech.")
    window = min(seconds, total) * rate * channels * width
    if total <= seconds:
        start = 0
    else:
        step = int(rate * channels * width * 0.5) or 1
        start, best = 0, -1.0
        for offset in range(0, max(1, len(frames) - int(window)) + 1, step):
            chunk = frames[offset:offset + int(window)]
            energy = 0
            if width == 2:
                for i in range(0, len(chunk) - 1, 2 * channels * 8):  # sample every 8th frame
                    sample = int.from_bytes(chunk[i:i + 2], "little", signed=True)
                    energy += sample * sample
            if energy > best:
                best, start = energy, offset
    buf = io.BytesIO()
    out = wave.open(buf, "wb")
    out.setnchannels(channels)
    out.setsampwidth(width)
    out.setframerate(rate)
    out.writeframes(frames[start:start + int(window)])
    out.close()
    return buf.getvalue()


def _text_parts(text: str, limit: int) -> list[str]:
    """Split on sentence ends so each part stays under the endpoint's character limit."""
    text = (text or "").strip()
    if len(text) <= limit:
        return [text] if text else []
    parts, current = [], ""
    for piece in text.replace("\n", " ").split(". "):
        candidate = (piece + ". ") if piece else ""
        if len(current) + len(candidate) > limit and current:
            parts.append(current.strip())
            current = candidate
        else:
            current += candidate
    if current.strip():
        parts.append(current.strip())
    out = []
    for part in parts:  # a single over-long sentence still has to be cut
        while len(part) > limit:
            out.append(part[:limit])
            part = part[limit:]
        if part:
            out.append(part)
    return out


def extract_json(text: str) -> dict:
    """Pull the first JSON object out of a model reply (models still add prose sometimes)."""
    text = text or ""
    decoder = json.JSONDecoder()
    for i, ch in enumerate(text):
        if ch != "{":
            continue
        try:
            value, _ = decoder.raw_decode(text[i:])
        except Exception:
            continue
        if isinstance(value, dict):
            return value
    return {}


# ---------------------------------------------------------------- speech to text
async def transcribe(audio: bytes, filename: str = "audio.wav", mode: str = "transcribe",
                     language_code: str = "unknown", keyterms: list[str] | None = None) -> dict:
    """Saaras v4. `keyterms` (max 50) biases recognition toward names, brands and product words."""
    parts = split_wav(audio)

    async def one(index: int, part: bytes):
        name = filename if len(parts) == 1 else f"part{index}{'.wav' if filename.lower().endswith('.wav') else ''}"
        data = {"model": config.SARVAM_STT_MODEL, "mode": mode, "language_code": language_code or "unknown"}
        if keyterms:
            data["keyterms"] = json.dumps([str(k)[:64] for k in keyterms[:50]], ensure_ascii=False)
        return await _request("POST", "/speech-to-text",
                              files={"file": (name, part, "audio/wav")}, data=data, timeout=60)

    results = await asyncio.gather(*(one(i, p) for i, p in enumerate(parts)))
    transcript = " ".join((r.get("transcript") or "").strip() for r in results).strip()
    language = next((r.get("language_code") for r in results if r.get("language_code")), "")
    return {"transcript": transcript, "language_code": language, "parts": len(parts)}


# ---------------------------------------------------------------- chat
async def chat(messages: list[dict], model: str | None = None, tools: list | None = None,
               temperature: float = 0.3, timeout: float = 60) -> dict:
    body = {"model": model or config.SARVAM_LLM_MODEL, "messages": messages, "temperature": temperature, "stream": False}
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"
    payload = await _request("POST", "/v2/chat/completions", json_body=body, timeout=timeout)
    return ((payload.get("choices") or [{}])[0] or {}).get("message") or {}


async def chat_text(messages: list[dict], **kwargs) -> str:
    message = await chat(messages, **kwargs)
    return (message.get("content") or "").strip()


# ---------------------------------------------------------------- text to speech
def _tts_target(language_code: str, speaker: str | None) -> tuple[str, str]:
    """Bulbul v4 Flash ships 200+ named personas; the default one speaks Hindi/English.
    For other languages fall back to bulbul:v3, whose plain speaker names cover all 11."""
    if speaker:
        return config.SARVAM_TTS_MODEL, speaker
    if language_code in ("en-IN", "hi-IN", ""):
        return config.SARVAM_TTS_MODEL, config.SARVAM_TTS_SPEAKER
    return "bulbul:v3", config.SARVAM_TTS_FALLBACK_SPEAKER


async def speak(text: str, language_code: str = "en-IN", speaker: str | None = None,
                sample_rate: int = 24000) -> bytes:
    """Bulbul. Returns one WAV built from the returned base64 chunks."""
    model, chosen = _tts_target(language_code, speaker)
    chunks = []
    for part in _text_parts(text, 2400):
        body = {"text": part, "language_code": language_code or "en-IN", "model": model,
                "speaker": chosen, "speech_sample_rate": sample_rate, "output_audio_codec": "wav"}
        payload = await _request("POST", "/text-to-speech", json_body=body, timeout=60)
        for item in payload.get("audios") or []:
            chunks.append(base64.b64decode(item))
    if not chunks:
        raise SarvamError("Bulbul returned no audio")
    return concat_wav(chunks)


# ---------------------------------------------------------------- instant voice cloning
async def create_voice(audio: bytes, name: str, language: str = "en-IN", filename: str = "sample.wav") -> str:
    """POST /voices/create -> saved voice_id. The clip is 10-15 s of clean single-speaker audio."""
    payload = await _request("POST", "/voices/create",
                            files={"file": (filename, audio, "audio/wav")},
                            data={"name": (name or "standin-voice")[:40], "language": language},
                            timeout=120)
    body = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    voice_id = (body or {}).get("voice_id") or (body or {}).get("voiceId") or ""
    if not voice_id:
        raise SarvamError("voice create returned no voice_id")
    return voice_id


async def speak_cloned(text: str, voice_id: str, language_code: str = "en-IN", sample_rate: int = 24000) -> bytes:
    """POST /voices/clone in the cloned voice. Cross-lingual: the clip's language does not matter."""
    chunks = []
    for part in _text_parts(text, 950):  # endpoint limit is 1000 characters
        fields = {"voice_id": voice_id, "text": part, "language_code": language_code or "en-IN",
                  "output_audio_codec": "wav", "speech_sample_rate": str(sample_rate)}
        payload = await _request("POST", "/voices/clone",
                                 files={k: (None, v) for k, v in fields.items()}, timeout=120)
        encoded = payload.get("audio_b64") or payload.get("audio") or ""
        if encoded:
            chunks.append(base64.b64decode(encoded))
    if not chunks:
        raise SarvamError("cloned speech returned no audio")
    return concat_wav(chunks)


# ---------------------------------------------------------------- document AI (Sarvam Vision)
def _markdown_from_zip(data: bytes) -> str:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except Exception:
        return data.decode("utf-8", "ignore")
    names = [n for n in archive.namelist() if n.lower().endswith(".md")]
    if not names:
        return ""
    return "\n\n".join(archive.read(n).decode("utf-8", "ignore") for n in sorted(names)).strip()


async def parse_document(data: bytes, filename: str, language: str = "", content_type: str = "",
                         poll_seconds: float = 2.5, deadline: float = 150.0) -> dict:
    """Sarvam Vision parse job: submit, poll, download the Markdown. Reads scans, handwriting and
    tables in 22 Indian languages, which pypdf cannot do."""
    form = {"output_format": "md"}
    if language:
        form["language"] = language
    if content_type in ("printed", "handwritten", "mixed"):
        form["content_type"] = content_type
    media = "application/pdf" if filename.lower().endswith(".pdf") else "application/octet-stream"
    job = await _request("POST", "/doc-ai/v1/job/parse",
                         files={"file": (filename, data, media)}, data=form, timeout=120)
    job_id = job.get("job_id") or ""
    if not job_id:
        raise SarvamError("parse job returned no job_id")
    started = time.monotonic()
    status = job.get("status") or "pending"
    usage = {}
    while status not in ("completed", "partially_completed"):
        if status in ("failed", "rejected"):
            raise SarvamError(f"Sarvam Vision job {status}")
        if time.monotonic() - started > deadline:
            raise SarvamError("Sarvam Vision job timed out")
        await asyncio.sleep(poll_seconds)
        state = await _request("GET", f"/doc-ai/v1/job/{job_id}/status", timeout=30)
        status = state.get("status") or status
        usage = state.get("usage") or usage
    link = await _request("GET", f"/doc-ai/v1/job/{job_id}/download-url", timeout=30)
    async with httpx.AsyncClient(timeout=90, follow_redirects=True) as client:
        download = await client.get(link.get("url", ""), headers=link.get("headers") or {})
    download.raise_for_status()
    markdown = _markdown_from_zip(download.content)
    if not markdown.strip():
        raise SarvamError("Sarvam Vision returned an empty document")
    return {"markdown": markdown, "job_id": job_id, "status": status,
            "pages": usage.get("pages_processed") or usage.get("pages_total")}
