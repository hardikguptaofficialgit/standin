"""What the owner reads when a visitor writes in another language.

The visitor is answered in their own language. The owner reads the same
conversation in theirs. Where that cannot be done honestly, the visitor's own
words are shown with a line saying so, never a silently wrong translation.
"""
import json

from . import sarvam_ai

READING = ("en", "hi", "bn", "ta", "te", "kn", "ml", "mr", "gu", "pa", "or", "as", "ur")

NAMES = {"en": "English", "hi": "Hindi", "bn": "Bengali", "ta": "Tamil", "te": "Telugu",
         "kn": "Kannada", "ml": "Malayalam", "mr": "Marathi", "gu": "Gujarati",
         "pa": "Punjabi", "or": "Odia", "as": "Assamese", "ur": "Urdu"}

# The script a correct translation has to arrive in. Urdu is written in Latin by
# plenty of people, so it accepts either.
SCRIPT = {"hi": (0x0900, 0x097F), "mr": (0x0900, 0x097F), "bn": (0x0980, 0x09FF),
          "as": (0x0980, 0x09FF), "pa": (0x0A00, 0x0A7F), "gu": (0x0A80, 0x0AFF),
          "or": (0x0B00, 0x0B7F), "ta": (0x0B80, 0x0BFF), "te": (0x0C00, 0x0C7F),
          "kn": (0x0C80, 0x0CFF), "ml": (0x0D00, 0x0D7F)}

HINGLISH = "hinglish"


def app_code(value: str) -> str:
    """'ta-IN' / 'ta' / 'hinglish' -> 'ta' / 'ta' / 'hi'."""
    code = (value or "").strip()
    if not code:
        return ""
    if code.lower() == HINGLISH:
        return "hi"
    return code.split("-")[0].lower()


def owner_language(persona) -> str:
    """The language the owner reads in: their first configured language."""
    try:
        codes = json.loads(getattr(persona, "languages", "") or "[]")
    except (TypeError, ValueError):
        codes = []
    for code in codes:
        app = app_code(code)
        if app in READING:
            return app
    return "en"


def in_script(text: str, code: str) -> bool:
    if not (text or "").strip():
        return False
    if code == "ur":
        return True
    span = SCRIPT.get(code)
    if span is None:
        return True
    return any(span[0] <= ord(ch) <= span[1] for ch in text)


def name(code: str) -> str:
    return NAMES.get(code, code or "that language")


async def _translate(text: str, source: str, target: str) -> str:
    prompt = (f"Translate the message into {name(target)} ({target}-IN). Keep names, numbers, "
              "times and amounts exactly as they are. Do not add or explain anything. "
              "Output only the translation.")
    return await sarvam_ai.chat_text([{"role": "system", "content": prompt},
                                     {"role": "user", "content": text}])


async def for_owner(text: str, source: str = "", target: str = "en", *, translate=None) -> dict:
    """The owner's view of one visitor message.

    Returns {"text", "language", "translated", "note"}. When translated is false
    the text is the visitor's own words and note says why, in plain language.
    """
    text = (text or "").strip()
    src, tgt = app_code(source), app_code(target) or "en"
    if not text:
        return {"text": "", "language": tgt, "translated": False, "note": ""}
    if not src or src == tgt:
        return {"text": text, "language": src or tgt, "translated": False, "note": ""}
    if src not in READING or tgt not in READING:
        return {"text": text, "language": src, "translated": False,
                "note": f"Showing what the visitor wrote: {name(src)} to {name(tgt)} is not a pair we can translate."}
    if not sarvam_ai.available():
        return {"text": text, "language": src, "translated": False,
                "note": "Showing what the visitor wrote: translation is off in this demo."}
    try:
        out = await (translate or _translate)(text, src, tgt)
    except Exception:
        out = ""
    out = (out or "").strip()
    if not out or out == text or not in_script(out, tgt):
        return {"text": text, "language": src, "translated": False,
                "note": f"Showing what the visitor wrote: the {name(tgt)} translation did not come through."}
    return {"text": out, "language": tgt, "translated": True, "note": ""}


async def for_conversation(messages, source: str, target: str) -> list[dict]:
    """Owner view of every visitor message in a conversation, cached in its meta."""
    views = []
    for message in messages:
        if getattr(message, "role", "") != "visitor":
            continue
        try:
            meta = json.loads(message.meta or "{}")
        except ValueError:
            meta = {}
        cached = (meta.get("read") or {}).get(target)
        if cached:
            views.append(cached | {"message_id": message.id})
            continue
        view = await for_owner(message.text, source, target)
        if view["translated"]:  # only a real translation is worth keeping; a note is recomputed
            meta.setdefault("read", {})[target] = view
            message.meta = json.dumps(meta)
        views.append(view | {"message_id": message.id})
    return views
