"""Feature: the StandIn leaves the owner a voice memo.

After a chat or a call, the owner gets a short first-person memo in their own cloned voice:
who called, what they wanted, what got booked, and what still needs a reply. It is written by
Sarvam 105B from the real transcript and spoken by Bulbul (cloned voice when one exists), so
the owner can listen while walking instead of reading a dashboard.

The memo text is stored in the existing `conversations.summary` column and the audio in
object storage, so no schema change is needed.
"""
import json, logging, re, time

from . import config, sarvam_ai, storage
from .voice_first import APP_TO_BCP, clone_metadata, speech_language

log = logging.getLogger("debrief")

MEMO_PROMPT = """You are the AI persona ("StandIn") of {owner}. A conversation just ended. Write the
short voice memo you would leave for {owner} on their phone, in first person, in {language}.
Rules:
- 2 or 3 sentences, under 55 words, natural spoken {language}. No lists, no markdown, no emojis.
- Say who it was, what they wanted, and what you did about it (booked, captured, unanswered).
- If something needs {owner}'s own reply, say exactly what.
- Use only facts in the transcript. If the caller's name is unknown, say so instead of inventing one.
- If the caller spoke another language, you may quote one short phrase of theirs as they said it."""


def _owner_language(persona) -> tuple[str, str]:
    """Owner's speaking language as (app code, BCP-47 code)."""
    try:
        codes = json.loads(persona.languages or "[]")
    except Exception:
        codes = []
    code = codes[0] if codes else "en"
    return code, speech_language(APP_TO_BCP.get(code, "en-IN"))


def transcript_of(conversation, limit: int = 6000) -> str:
    lines = []
    visitor = (conversation.visitor_name or "").strip()
    caller = f"caller ({visitor})" if visitor and visitor not in ("Visitor", "Voice caller") else "caller"
    for message in conversation.messages:
        if message.role not in ("visitor", "persona", "owner"):
            continue
        who = {"visitor": caller, "persona": "standin", "owner": "owner"}[message.role]
        flat = re.sub(r'\s+', ' ', message.text or '').strip()
        lines.append(f"{who}: {flat}")
    return "\n".join(lines)[-limit:]


def _key(persona, conversation) -> str:
    return f"personas/{persona.id}/debriefs/{conversation.id}.wav"


def audio_path(persona, conversation) -> str:
    """The storage reference storage.put() returns for this conversation's memo."""
    key = _key(persona, conversation)
    return f"object://{key}" if config.OBJECT_STORAGE_ENABLED else str(config.UPLOAD_DIR / key)


def stored(persona, conversation) -> bool:
    return storage.exists(audio_path(persona, conversation))


async def build(persona, conversation) -> dict:
    started = time.perf_counter()
    transcript = transcript_of(conversation)
    if not transcript.strip():
        raise ValueError("This conversation has nothing to summarise yet.")
    app_language, speech = _owner_language(persona)
    engine = "sarvam"
    try:
        memo = await sarvam_ai.chat_text([
            {"role": "system", "content": MEMO_PROMPT.format(owner=persona.name or "the owner",
                                                            language=_language_name(speech))},
            {"role": "user", "content": transcript},
        ], temperature=0.4)
    except Exception as e:
        log.warning("memo model failed (%s); falling back to the transcript", e)
        memo, engine = fallback_memo(conversation), "transcript"
    memo = re.sub(r"\s+", " ", re.sub(r"[*#`]", "", memo)).strip()
    if not memo:
        memo, engine = fallback_memo(conversation), "transcript"

    voice = clone_metadata(persona)
    spoken_with = "cloned" if voice.get("voice_id") else "stock"
    audio, audio_error = b"", ""
    if voice.get("voice_id"):
        try:
            audio = await sarvam_ai.speak_cloned(memo, voice["voice_id"], speech)
        except Exception as e:
            log.warning("cloned debrief failed (%s); speaking with a stock voice", e)
            spoken_with = "stock_fallback"
    if not audio:
        try:
            audio = await sarvam_ai.speak(memo, speech)
        except Exception as e:
            log.warning("debrief speech failed: %s", e)
            audio_error, spoken_with = str(e)[:200], "none"

    path = storage.put(_key(persona, conversation), audio, "audio/wav") if audio else ""
    caller_words = next((m.text for m in conversation.messages if m.role == "visitor" and (m.text or "").strip()), "")
    return {"text": memo, "language": speech, "app_language": app_language, "voice": spoken_with,
            "audio": bool(audio), "audio_error": audio_error, "audio_path": path,
            "caller_words": (caller_words or "")[:240],
            "ms": round((time.perf_counter() - started) * 1000), "engine": engine}


def fallback_memo(conversation) -> str:
    """No model: say what was actually said, in the owner's own transcript, so nothing is lost."""
    visitor = [m.text.strip() for m in conversation.messages if m.role == "visitor" and (m.text or "").strip()]
    if not visitor:
        return "Someone opened your StandIn but did not say anything yet."
    first = visitor[0][:180]
    who = (conversation.visitor_name or "").strip()
    who = "" if who in ("", "Visitor", "Voice caller") else f"{who} "
    return f"{who}called and said: \"{first}\". {len(visitor)} message(s) so far; listen back for the rest."


def _language_name(bcp: str) -> str:
    return {"en-IN": "Indian English", "hi-IN": "Hindi", "ta-IN": "Tamil", "te-IN": "Telugu", "kn-IN": "Kannada",
            "bn-IN": "Bengali", "mr-IN": "Marathi", "gu-IN": "Gujarati", "ml-IN": "Malayalam",
            "pa-IN": "Punjabi", "od-IN": "Odia"}.get(bcp, "Indian English")
