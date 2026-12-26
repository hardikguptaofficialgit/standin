"""Answer shape for spoken and typed replies.

Small models and voice-first prompts drift in the same few ways: a preamble before the answer,
markdown that reads as symbols when spoken, and a reply that runs long enough that a caller
stops listening. This pass is deliberately conservative: it never adds a fact, never reorders
meaning, and leaves the sentence alone if the rewrite would change what is being said.
"""
import re

PREAMBLES = (
    "sure, ", "sure! ", "sure thing, ", "of course, ", "of course! ", "certainly, ", "certainly! ",
    "absolutely, ", "absolutely! ", "great question, ", "great question! ", "good question, ",
    "good question! ", "yes, of course, ", "no problem, ",
)
HEDGES = (
    "as an ai language model, ", "as an ai, ", "as a language model, ",
    "i'm just an ai, ", "i am just an ai, ",
)
# "I can pass your message to you" is the model talking to itself; the clause goes, the
# offer that follows it stays.
SELF_REFERRAL = re.compile(r"\bpass (?:your|a|the|this)?\s*(?:[\w-]+\s+){0,1}(?:(?:to you(?:rself)?)\s*(?:or|,)?|(?:or|,)|(?=[.!?\u0964]|$))\s*", re.I)
# One offer of the call per reply is enough; a second ask adds nothing.
OFFER = re.compile(r"(discovery call|free (?:30|thirty) minute)", re.I)
# A sentence that only asks permission to look at the calendar, after the call was already offered.
ASK_ONLY = re.compile(r"^(?:would you like|shall i|should i|do you want|want me)\b.*\b(check|schedule|book|call|availab|slot)", re.I)

MAX_CHAT_CHARS = 700
MAX_VOICE_CHARS = 420


def _strip_markdown(text: str) -> str:
    text = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: m.group(1) or m.group(2), text)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"^\s*#{1,6}\s*", "", text, flags=re.M)
    text = re.sub(r"\[(.+?)\]\((https?://\S+)\)", r"\1, \2", text)
    return text


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?\u0964])\s+", text) if s.strip()]


def _shorten(text: str, limit: int) -> str:
    """Cut at a sentence boundary near the limit. Never mid-sentence, never adds words."""
    if len(text) <= limit:
        return text
    kept, total = [], 0
    for sentence in _sentences(text):
        if total + len(sentence) + 1 > limit and kept:
            break
        kept.append(sentence)
        total += len(sentence) + 1
    if not kept:  # a single long sentence: fall back to the last full clause before the limit
        head = text[:limit]
        cut = max(head.rfind(". "), head.rfind("? "), head.rfind(", "))
        return (head[:cut + 1] if cut > limit * 0.5 else head).strip()
    return " ".join(kept).strip()


def _drop_self_referral(text: str) -> str:
    """Remove "pass your message to you". A sentence that was only that clause goes entirely,
    so the reply never ends up saying "I can ." A real recipient ("to Hardik") is left alone."""
    kept = []
    for sentence in _sentences(text):
        cleaned = SELF_REFERRAL.sub("", sentence).strip(" ,;.")
        if cleaned == sentence.strip():
            kept.append(sentence)
            continue
        if len(re.findall(r"[^\W\d_]+", cleaned)) < 3 or re.fullmatch(r"(?i)i (?:can|could|will|would|am able to)(?: be happy to)?", cleaned):
            continue
        ending = sentence.rstrip()[-1:]
        kept.append(cleaned + ending if ending in ".!?\u0964" else cleaned)
    return " ".join(kept)


def _one_offer(text: str) -> str:
    """Keep the first offer of a call. Later offers and repeat asks add nothing."""
    sentences = _sentences(text)
    if len(sentences) < 2:
        return text
    kept, offered = [], False
    for sentence in sentences:
        is_offer = bool(OFFER.search(sentence))
        if offered and (is_offer or ASK_ONLY.match(sentence)):
            continue
        kept.append(sentence)
        offered = offered or is_offer
    return " ".join(kept) if kept else text


REFUSAL = "i do not know that yet"

def drop_stray_refusal(text: str) -> str:
    """A reply that answers and then denies it is worse than either. The refusal sentence is
    dropped when it sits beside real content; it survives only when it is the whole reply, which
    is the case the visitor's page is built to handle."""
    if not text: return text
    parts = [p for p in re.split(r"(?<=[.!?\u0964])\s+", text.strip()) if p.strip()]
    if len(parts) < 2: return text
    kept = [p for p in parts if REFUSAL not in p.lower()]
    return " ".join(kept).strip() if kept else text


def tidy(reply: str, voice: bool = False) -> str:
    original = (reply or "").strip()
    text = drop_stray_refusal(_strip_markdown(reply or "").strip())
    if not text:
        return ""
    # Models stack them ("Great question, of course, ..."), so strip repeatedly. Only strip when
    # a real answer follows, so a bare "Of course." survives as the answer it is.
    opener = re.compile(r"^(?:sure|of course|certainly|absolutely|great question|good question|no problem|happy to help)"
                        r"[\s,!.\u2014-]+", re.I)
    for _ in range(3):
        candidate = opener.sub("", text, count=1)
        if candidate == text or len(candidate.split()) < 3:
            break
        text = candidate
    lowered = text.lower()
    for hedge in HEDGES:
        if hedge in lowered:
            text = text[:lowered.index(hedge)] + text[lowered.index(hedge) + len(hedge):]
            break
    text = _drop_self_referral(text)
    text = re.sub(r"\s+", " ", text).strip()
    text = _one_offer(text)
    if text and text[0].islower():
        text = text[0].upper() + text[1:]
    text = _shorten(text, MAX_VOICE_CHARS if voice else MAX_CHAT_CHARS).strip()
    # Purely subtractive: if nothing is left, hand back the original and let the app's own
    # empty-answer path decide. This pass never writes a sentence of its own.
    return text or original
