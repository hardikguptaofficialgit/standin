"""Feature: voice-first persona creation.

One spoken self-introduction becomes a working StandIn: Saaras v4 transcribes it (code-mix
included), Sarvam 105B turns it into the profile fields, instant voice cloning clones the
speaker from the same clip, and Bulbul speaks the first greeting back in their language.

Everything here is additive: no schema change. The cloned voice id lives in the existing
`personas.voice_embedding` column as a JSON object tagged with its provider, so a reader
that expects an embedding can tell the two apart.
"""
import base64, json, logging, re, time, uuid

from . import rag, sarvam_ai, storage

log = logging.getLogger("voice_first")

# App language codes (used by the web app) <-> BCP-47 codes the speech APIs accept.
APP_TO_BCP = {"en": "en-IN", "hi": "hi-IN", "hinglish": "hi-IN", "ta": "ta-IN", "te": "te-IN",
              "kn": "kn-IN", "bn": "bn-IN", "mr": "mr-IN", "gu": "gu-IN", "ml": "ml-IN", "pa": "pa-IN"}
BCP_TO_APP = {"en-IN": "en", "hi-IN": "hi", "ta-IN": "ta", "te-IN": "te", "kn-IN": "kn",
              "bn-IN": "bn", "mr-IN": "mr", "gu-IN": "gu", "ml-IN": "ml", "pa-IN": "pa"}
# Bulbul speaks 11 languages; anything else is spoken in Hindi rather than refused.
TTS_LANGS = {"bn-IN", "en-IN", "gu-IN", "hi-IN", "kn-IN", "ml-IN", "mr-IN", "od-IN", "pa-IN", "ta-IN", "te-IN"}
LANGUAGE_NAMES = {"en-IN": "English", "hi-IN": "Hindi", "ta-IN": "Tamil", "te-IN": "Telugu", "kn-IN": "Kannada",
                  "bn-IN": "Bengali", "mr-IN": "Marathi", "gu-IN": "Gujarati", "ml-IN": "Malayalam", "pa-IN": "Punjabi",
                  "od-IN": "Odia"}

PROFILE_PROMPT = """You turn a spoken self-introduction into the profile of a personal AI agent ("StandIn").
Return ONLY a JSON object, no prose, with these keys:
{
  "name": "the speaker's name if they said it, else \\"\\"",
  "headline": "under 10 words: what they do, in English",
  "bio": "2 to 3 first-person sentences in English, using only facts the speaker actually said",
  "rates": "what they charge or how they price work, in English, if they said it, else \\"\\"",
  "faqs": [{"q": "a question a visitor would ask", "a": "the answer, using only what the speaker said"}],
  "languages": ["app language codes the speaker used or offered: en, hi, hinglish, ta, te, kn, bn, mr, gu, ml, pa"],
  "tone": "one of: warm, concise, professional | friendly and casual | crisp and professional | playful",
  "handle": "lowercase a-z0-9- suggestion from the name, 3 to 24 chars",
  "greeting": "one spoken greeting in the language the speaker used, first person, under 20 words, no emojis"
}
Rules: never invent employers, prices, dates or skills the speaker did not mention. If they
mentioned something only vaguely, leave it out. faqs must be answerable from the introduction."""


def _clean(value, limit: int) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text[:limit]


def _normalise(extracted: dict) -> dict:
    faqs = []
    for item in extracted.get("faqs") or []:
        if isinstance(item, dict):
            q, a = _clean(item.get("q"), 160), _clean(item.get("a"), 600)
            if q and a:
                faqs.append({"q": q, "a": a})
    languages = []
    for code in extracted.get("languages") or []:
        code = str(code or "").strip()
        if code in APP_TO_BCP and code not in languages:
            languages.append(code)
    tone = _clean(extracted.get("tone"), 60)
    return {"name": _clean(extracted.get("name"), 60),
            "headline": _clean(extracted.get("headline"), 90),
            "bio": _clean(extracted.get("bio"), 900),
            "rates": _clean(extracted.get("rates"), 400),
            "faqs": faqs[:5],
            "languages": languages,
            "tone": tone,
            "handle": re.sub(r"[^a-z0-9-]", "", _clean(extracted.get("handle"), 24).lower()),
            "greeting": _clean(extracted.get("greeting"), 200)}


def fallback_fields(transcript: str) -> dict:
    """Used when Sarvam 105B does not answer: the speaker's own words, unedited, instead of
    an invented profile."""
    words = transcript.split()
    return _normalise({"name": "", "headline": " ".join(words[:8]), "bio": transcript[:900],
                       "rates": "", "faqs": [], "languages": [], "tone": "", "handle": "",
                       "greeting": ""})


def apply_profile(persona, fields: dict) -> list[str]:
    """Write the extracted fields onto the persona. Empty values never erase what is there."""
    changed = []
    for key in ("name", "headline", "bio", "rates", "tone"):
        value = fields.get(key)
        if value and getattr(persona, key, "") != value:
            setattr(persona, key, value)
            changed.append(key)
    if fields.get("faqs"):
        persona.faqs = json.dumps(fields["faqs"], ensure_ascii=False)
        changed.append("faqs")
    if fields.get("languages"):
        persona.languages = json.dumps(fields["languages"])
        changed.append("languages")
    return changed


def speech_language(bcp: str, fallback: str = "en-IN") -> str:
    return bcp if bcp in TTS_LANGS else fallback


def clone_metadata(persona) -> dict:
    """Read the stored voice marker, tolerating the older embedding format."""
    raw = persona.voice_embedding or ""
    if not raw.strip().startswith("{"):
        return {}
    try:
        value = json.loads(raw)
    except Exception:
        return {}
    return value if isinstance(value, dict) and value.get("provider") == "sarvam" else {}


async def _clone_voice(s, persona, audio: bytes, filename: str, bcp_language: str) -> dict:
    """Instant voice cloning. A failure here is reported, not fatal: the persona still saves."""
    sample_path = ""
    try:
        sample_path = storage.put(f"personas/{persona.id}/voice/{uuid.uuid4().hex}-{filename}", audio, "audio/wav")
        clip = sarvam_ai.clip_for_clone(audio)  # cloning takes one 10-15 s window, not the whole intro
        voice_id = await sarvam_ai.create_voice(clip, name=f"standin-{persona.handle}", language=speech_language(bcp_language))
        persona.voice_sample_path = sample_path
        persona.voice_embedding = json.dumps({"provider": "sarvam", "kind": "voice_clone", "voice_id": voice_id,
                                              "language": speech_language(bcp_language), "model": "instant-clone"}, ensure_ascii=False)
        return {"cloned": True, "voice_id": voice_id, "language": speech_language(bcp_language)}
    except Exception as e:
        log.warning("voice clone failed: %s", e)
        if sample_path:
            try:
                storage.delete(sample_path)
            except Exception:
                log.exception("could not remove the unused voice sample")
        return {"cloned": False, "reason": str(e)[:200], "language": speech_language(bcp_language)}


async def _greeting_audio(persona, greeting: str, language: str, voice: dict) -> tuple[str, bytes]:
    """Speak the first greeting. Prefers the cloned voice; falls back to a stock Bulbul voice."""
    text = greeting or f"Hi, I'm {persona.name or 'my'}'s StandIn. Ask me anything about my work."
    if voice.get("cloned"):
        try:
            return text, await sarvam_ai.speak_cloned(text, voice["voice_id"], language)
        except Exception as e:
            log.warning("cloned greeting failed (%s); using a stock voice", e)
            voice["cloned"] = False
            voice["fallback_reason"] = str(e)[:200]
    return text, await sarvam_ai.speak(text, language)


async def build(s, persona, audio: bytes, filename: str, reindex, language_hint: str = "",
                text_hint: str = "") -> dict:
    """Transcribe -> structure -> clone -> greet. `reindex(session, persona)` re-embeds the profile.

    Every stage degrades instead of failing the request: a live demo must not stop because one
    Sarvam product is slow, refuses the clip or is not enabled on the account.
    """
    started = time.perf_counter()
    steps: dict = {}
    notices: list[str] = []

    transcript = (text_hint or "").strip()
    detected = language_hint or "en-IN"
    if not transcript:
        try:
            stt = await sarvam_ai.transcribe(audio, filename, mode="transcribe",
                                             language_code=language_hint or "unknown")
            transcript = stt["transcript"].strip()
            detected = stt.get("language_code") or detected
        except sarvam_ai.SarvamError as e:
            raise ValueError(f"Sarvam could not transcribe that clip ({e}). Type what you said and try again.")
    steps["stt_ms"] = round((time.perf_counter() - started) * 1000)
    if len(transcript) < 8:
        raise ValueError("I could not hear enough speech in that clip. Record 20 to 40 seconds and try again.")

    fields, fields_engine = None, "sarvam"
    try:
        candidate = _normalise(sarvam_ai.extract_json(await sarvam_ai.chat_text([
            {"role": "system", "content": PROFILE_PROMPT},
            {"role": "user", "content": f"Spoken introduction (detected language {detected}):\n{transcript}"},
        ], temperature=0.2)))
        if candidate["bio"] or candidate["headline"] or candidate["name"]:
            fields = candidate
        else:
            raise sarvam_ai.SarvamError("the model returned an empty profile")
    except Exception as e:
        log.warning("profile extraction failed (%s); using the transcript", e)
        fields = fallback_fields(transcript)
        fields_engine = "transcript"
        notices.append("Sarvam 105B did not answer, so the profile is your own words, unedited.")
    steps["profile_ms"] = round((time.perf_counter() - started) * 1000)

    if not fields.get("name") and not persona.name:
        fields["name"] = "My StandIn"
    changed = apply_profile(persona, fields)
    reindex(s, persona)
    s.commit()

    seconds = sarvam_ai.wav_seconds(audio)
    if seconds is not None and seconds < sarvam_ai.CLONE_MIN_SECONDS:
        voice = {"cloned": False, "language": speech_language(detected),
                 "reason": f"the clip is {seconds:.0f} seconds and cloning needs at least {int(sarvam_ai.CLONE_MIN_SECONDS)}"}
    else:
        voice = await _clone_voice(s, persona, audio, filename, detected)
    steps["clone_ms"] = round((time.perf_counter() - started) * 1000)
    if not voice.get("cloned"):
        notices.append("This persona is using a stock Sarvam voice" +
                       (f": {voice['reason']}." if voice.get("reason") else "."))

    spoken = speech_language(detected)
    greeting_text, preview, greeting_error = "", b"", ""
    try:
        greeting_text, preview = await _greeting_audio(persona, fields.get("greeting", ""), spoken, voice)
        preview_ref = storage.put(f"personas/{persona.id}/voice-preview-sarvam.wav", preview, "audio/wav")
    except Exception as e:
        log.warning("greeting audio failed: %s", e)
        greeting_text = fields.get("greeting") or f"Hi, I'm {persona.name or 'my'}'s StandIn."
        preview_ref, greeting_error = "", str(e)[:200]
        notices.append("The greeting audio could not be generated just now. The profile is saved and the greeting is written above.")
    s.commit()
    steps["greeting_ms"] = round((time.perf_counter() - started) * 1000)

    return {"persona": persona.to_dict(), "transcript": transcript, "detected_language": detected,
            "speech_language": spoken, "app_language": BCP_TO_APP.get(detected, "en"),
            "fields": fields, "fields_engine": fields_engine, "changed": changed, "voice": voice,
            "greeting": greeting_text, "preview_ref": preview_ref,
            "preview_audio_b64": base64.b64encode(preview).decode() if preview else "",
            "greeting_error": greeting_error, "notice": " ".join(notices),
            "engine": "sarvam", "latency": steps}
