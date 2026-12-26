"""Tests for the Sarvam feature layer: voice-first creation, Sarvam Vision intake, voice debrief.

Everything Sarvam is monkeypatched, so the suite needs no key and no network.
Run: cd api && ../.venv/bin/python -m pytest -q
"""
import asyncio, base64, io, json, wave

import httpx
import pytest
from fastapi.testclient import TestClient

from app import config, debrief, language, sarvam_ai, vision_docs, voice_first
from sqlalchemy import select

from app.db import SessionLocal, Conversation, Message, Persona
from app.main import app

client = TestClient(app)


def wav_bytes(seconds: float = 1.0, rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    w = wave.open(buf, "wb")
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(rate)
    w.writeframes(b"\x00\x00" * int(rate * seconds))
    w.close()
    return buf.getvalue()


def login(email: str = "sarvam-tests@example.com") -> str:
    r = client.post("/api/auth/dev", json={"email": email, "name": "Sarvam Tests"})
    assert r.status_code == 200, r.text
    return r.json()["token"]


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


PROFILE_JSON = json.dumps({
    "name": "Hardik Gupta", "headline": "AI engineer building voice agents",
    "bio": "I build voice agents and full-stack products. I take freelance MVP work.",
    "rates": "Freelance MVP builds start at 25,000 rupees per week.",
    "faqs": [{"q": "Do you take freelance work?", "a": "Yes, MVP builds from 25,000 rupees a week."}],
    "languages": ["en", "hinglish"], "tone": "warm, concise, professional",
    "handle": "hardik-voice", "greeting": "Hi, main Hardik ka StandIn hoon. Poochhiye kuch bhi.",
})


def fake_sarvam(monkeypatch, transcript="Hi, I am Hardik Gupta. I build voice agents and take freelance work."):
    monkeypatch.setattr(config, "SARVAM_API_KEY", "test-key")

    async def transcribe(audio, filename="audio.wav", mode="transcribe", language_code="unknown", keyterms=None):
        return {"transcript": transcript, "language_code": "hi-IN", "parts": 1}

    async def chat_text(messages, **kwargs):
        return PROFILE_JSON

    async def create_voice(audio, name, language="en-IN", filename="sample.wav"):
        return "svc-test-voice"

    async def speak(text, language_code="en-IN", speaker=None, sample_rate=24000):
        return wav_bytes(0.4)

    async def speak_cloned(text, voice_id, language_code="en-IN", sample_rate=24000):
        assert voice_id == "svc-test-voice"
        return wav_bytes(0.4)

    monkeypatch.setattr(sarvam_ai, "transcribe", transcribe)
    monkeypatch.setattr(sarvam_ai, "chat_text", chat_text)
    monkeypatch.setattr(sarvam_ai, "create_voice", create_voice)
    monkeypatch.setattr(sarvam_ai, "speak", speak)
    monkeypatch.setattr(sarvam_ai, "speak_cloned", speak_cloned)


# ------------------------------------------------------------------ client helpers
def test_wav_split_and_concat_round_trip():
    long = wav_bytes(65)
    parts = sarvam_ai.split_wav(long, max_seconds=29)
    assert len(parts) == 3
    joined = sarvam_ai.concat_wav(parts)
    with wave.open(io.BytesIO(joined)) as w:
        assert round(w.getnframes() / w.getframerate()) == 65


def test_text_parts_respect_limit():
    text = ("Yeh ek lamba sentence hai. " * 60).strip()
    parts = sarvam_ai._text_parts(text, 950)
    assert parts and all(len(p) <= 950 for p in parts)
    assert sarvam_ai._text_parts("", 100) == []


def test_extract_json_tolerates_prose():
    assert sarvam_ai.extract_json('Sure! {"name": "Asha", "faqs": []} hope that helps')["name"] == "Asha"
    assert sarvam_ai.extract_json("no json here") == {}


def test_tts_target_uses_v3_for_other_languages():
    assert sarvam_ai._tts_target("hi-IN", None)[0] == config.SARVAM_TTS_MODEL
    model, speaker = sarvam_ai._tts_target("ta-IN", None)
    assert model == "bulbul:v3" and speaker == config.SARVAM_TTS_FALLBACK_SPEAKER


# ------------------------------------------------------------------ feature 1
def test_voice_first_creates_a_persona(monkeypatch):
    fake_sarvam(monkeypatch)
    token = login()
    r = client.post("/api/personas/voice-first", headers=auth(token),
                    files={"audio": ("intro.wav", wav_bytes(20), "audio/wav")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["engine"] == "sarvam"
    assert body["persona"]["name"] == "Hardik Gupta"
    assert body["persona"]["handle"] == "hardik-voice"
    assert body["voice"]["cloned"] is True
    assert base64.b64decode(body["preview_audio_b64"])[:4] == b"RIFF"
    assert body["fields"]["languages"] == ["en", "hinglish"]
    assert body["url"] == "/p/hardik-voice"

    s = SessionLocal()
    try:
        p = s.scalar(select(Persona).where(Persona.handle == "hardik-voice"))
        stored = json.loads(p.voice_embedding)
        assert stored["provider"] == "sarvam" and stored["voice_id"] == "svc-test-voice"
        assert voice_first.clone_metadata(p)["voice_id"] == "svc-test-voice"
    finally:
        s.close()

    # the profile was re-indexed, so the StandIn can answer from what was said
    docs = client.get(f"/api/personas/{body['persona']['id']}/docs", headers=auth(token))
    assert docs.status_code == 200

    preview = client.get(f"/api/personas/{body['persona']['id']}/voice/preview-sarvam", headers=auth(token))
    assert preview.status_code == 200 and preview.content[:4] == b"RIFF"


def test_voice_first_rejects_a_silent_clip(monkeypatch):
    fake_sarvam(monkeypatch, transcript="")
    token = login()
    r = client.post("/api/personas/voice-first", headers=auth(token),
                    files={"audio": ("intro.wav", wav_bytes(12), "audio/wav")})
    assert r.status_code == 422
    assert "could not hear" in r.json()["detail"]


def test_short_clip_still_builds_with_a_stock_voice(monkeypatch):
    """A 2 s reference clip would be refused by the clone endpoint, so skip cloning and still
    deliver the persona, in a stock voice, saying so."""
    fake_sarvam(monkeypatch)
    token = login("shortclip@example.com")
    r = client.post("/api/personas/voice-first", headers=auth(token),
                    files={"audio": ("intro.wav", wav_bytes(2), "audio/wav")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["voice"]["cloned"] is False
    assert body["persona"]["name"] == "Hardik Gupta"
    assert base64.b64decode(body["preview_audio_b64"])[:4] == b"RIFF"
    assert "stock Sarvam voice" in body["notice"]


def test_cloning_disabled_still_builds_and_says_so(monkeypatch):
    """Instant Voice Cloning is beta: a 403 from /voices/create must not stop the demo."""
    fake_sarvam(monkeypatch)

    async def denied(*a, **k):
        raise sarvam_ai.SarvamError("Sarvam rejected the key (403): voice cloning not enabled")

    monkeypatch.setattr(sarvam_ai, "create_voice", denied)
    token = login("noclone@example.com")
    r = client.post("/api/personas/voice-first", headers=auth(token),
                    files={"audio": ("intro.wav", wav_bytes(20), "audio/wav")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["voice"]["cloned"] is False and "403" in body["voice"]["reason"]
    assert "stock Sarvam voice" in body["notice"]
    assert base64.b64decode(body["preview_audio_b64"])[:4] == b"RIFF"  # spoken by the stock voice


def test_every_speech_call_failing_still_returns_the_profile(monkeypatch):
    fake_sarvam(monkeypatch)

    async def boom(*a, **k):
        raise sarvam_ai.SarvamError("Sarvam 503: unavailable")

    monkeypatch.setattr(sarvam_ai, "create_voice", boom)
    monkeypatch.setattr(sarvam_ai, "speak", boom)
    token = login("noaudio@example.com")
    r = client.post("/api/personas/voice-first", headers=auth(token),
                    files={"audio": ("intro.wav", wav_bytes(20), "audio/wav")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["persona"]["name"] == "Hardik Gupta"
    assert body["preview_audio_b64"] == "" and body["greeting"]
    assert "greeting audio could not be generated" in body["notice"]


def test_profile_falls_back_to_the_transcript_when_the_model_fails(monkeypatch):
    fake_sarvam(monkeypatch)

    async def boom(messages, **kwargs):
        raise sarvam_ai.SarvamError("Sarvam 500: model unavailable")

    monkeypatch.setattr(sarvam_ai, "chat_text", boom)
    token = login("nomodel@example.com")
    r = client.post("/api/personas/voice-first", headers=auth(token),
                    files={"audio": ("intro.wav", wav_bytes(20), "audio/wav")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["fields_engine"] == "transcript"
    assert body["persona"]["bio"].startswith("Hi, I am Hardik Gupta")
    assert "105B did not answer" in body["notice"]


def test_stt_failure_and_empty_hint_is_a_clear_422(monkeypatch):
    fake_sarvam(monkeypatch)

    async def boom(*a, **k):
        raise sarvam_ai.SarvamError("Sarvam 503: unavailable")

    monkeypatch.setattr(sarvam_ai, "transcribe", boom)
    token = login("nostt@example.com")
    r = client.post("/api/personas/voice-first", headers=auth(token),
                    files={"audio": ("intro.wav", wav_bytes(20), "audio/wav")})
    assert r.status_code == 422
    assert "could not transcribe" in r.json()["detail"]


def test_stt_failure_can_use_a_typed_hint(monkeypatch):
    fake_sarvam(monkeypatch)

    async def boom(*a, **k):
        raise sarvam_ai.SarvamError("Sarvam 503: unavailable")

    monkeypatch.setattr(sarvam_ai, "transcribe", boom)
    token = login("hint@example.com")
    r = client.post("/api/personas/voice-first", headers=auth(token),
                    files={"audio": ("intro.wav", wav_bytes(20), "audio/wav")},
                    data={"text_hint": "I am Hardik Gupta, I build voice agents and take freelance work."})
    assert r.status_code == 200, r.text
    assert r.json()["persona"]["name"] == "Hardik Gupta"


def test_vision_failure_falls_back_to_pypdf_and_flags_review(monkeypatch):
    monkeypatch.setattr(config, "SARVAM_API_KEY", "test-key")

    async def boom(*a, **k):
        raise sarvam_ai.SarvamError("Sarvam Vision job failed")

    monkeypatch.setattr(sarvam_ai, "parse_document", boom)
    monkeypatch.setattr(vision_docs, "_pypdf_text", lambda data: "Rates start at 25,000 rupees per week.")
    token = login("visiondown@example.com")
    pid = client.post("/api/personas", headers=auth(token), json={
        "handle": "vision-tw", "name": "Vision StandIn", "bio": "bio for the vision fallback", "languages": ["en"], "faqs": [], "links": []}).json()["id"]
    r = client.post(f"/api/personas/{pid}/docs/scan", headers=auth(token),
                    files={"file": ("rates.pdf", b"%PDF-1.4 fake", "application/pdf")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["engine"] == "pypdf" and body["needs_review"] is True
    assert "Sarvam Vision job failed" in body["vision_error"]
    assert body["chunks"] >= 1


def test_vision_partial_result_is_flagged(monkeypatch):
    monkeypatch.setattr(config, "SARVAM_API_KEY", "test-key")

    async def partial(data, filename, language="", content_type="", **kwargs):
        return {"markdown": "Page one read. Page two unreadable.", "job_id": "j", "status": "partially_completed", "pages": 2}

    monkeypatch.setattr(sarvam_ai, "parse_document", partial)
    token = login("partial@example.com")
    pid = client.post("/api/personas", headers=auth(token), json={
        "handle": "partial-tw", "name": "Partial StandIn", "bio": "bio for the partial parse", "languages": ["en"], "faqs": [], "links": []}).json()["id"]
    r = client.post(f"/api/personas/{pid}/docs/scan", headers=auth(token),
                    files={"file": ("mixed.pdf", b"%PDF-1.4 fake", "application/pdf")})
    assert r.status_code == 200 and r.json()["needs_review"] is True


def test_clip_for_clone_cuts_a_long_intro_and_refuses_a_short_one():
    cut = sarvam_ai.clip_for_clone(wav_bytes(40))
    assert 13.5 <= sarvam_ai.wav_seconds(cut) <= 14.5
    with pytest.raises(ValueError):
        sarvam_ai.clip_for_clone(wav_bytes(4))


def test_client_accepts_201_and_prefers_audio_b64(monkeypatch):
    """Live behaviour: /voices/create answers 201 with voice_id nested under data, and
    /voices/clone returns audio_b64 (audio is a deprecated alias)."""
    monkeypatch.setattr(config, "SARVAM_API_KEY", "test-key")
    seen = {}

    class FakeClient:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def request(self, method, url, headers=None, json=None, files=None, data=None):
            seen["url"] = url
            seen["files"] = files
            if url.endswith("/voices/create"):
                return httpx.Response(201, json={"data": {"voice_id": "svc-201"}})
            return httpx.Response(200, json={"audio_b64": base64.b64encode(wav_bytes(0.2)).decode()})

    monkeypatch.setattr(sarvam_ai.httpx, "AsyncClient", FakeClient)
    voice_id = asyncio.run(sarvam_ai.create_voice(wav_bytes(12), "standin-test", "hi-IN"))
    assert voice_id == "svc-201"
    audio = asyncio.run(sarvam_ai.speak_cloned("Namaste", voice_id, "hi-IN"))
    assert audio[:4] == b"RIFF"
    assert seen["files"] and all(isinstance(v, tuple) for v in seen["files"].values())  # multipart, not JSON


def test_voice_first_needs_a_key(monkeypatch):
    monkeypatch.setattr(config, "SARVAM_API_KEY", "")
    token = login()
    r = client.post("/api/personas/voice-first", headers=auth(token),
                    files={"audio": ("intro.wav", wav_bytes(2), "audio/wav")})
    assert r.status_code == 503


def test_voice_first_rebuilds_an_existing_persona(monkeypatch):
    fake_sarvam(monkeypatch)
    token = login("rebuild@example.com")
    created = client.post("/api/personas", headers=auth(token), json={
        "handle": "rebuild-tw", "name": "Old Name", "bio": "placeholder bio for the test",
        "languages": ["en"], "faqs": [], "links": []})
    pid = created.json()["id"]
    r = client.post(f"/api/personas/{pid}/voice-first", headers=auth(token),
                    files={"audio": ("intro.wav", wav_bytes(20), "audio/wav")})
    assert r.status_code == 200, r.text
    assert r.json()["persona"]["name"] == "Hardik Gupta"
    assert "name" in r.json()["changed"]


# ------------------------------------------------------------------ feature 2
def test_scan_uses_sarvam_vision(monkeypatch):
    monkeypatch.setattr(config, "SARVAM_API_KEY", "test-key")

    async def parse_document(data, filename, language="", content_type="", **kwargs):
        return {"markdown": "# Loan form\n\n| Field | Value |\n| --- | --- |\n| ऋण राशि | 3,50,000 |\n\nApplicant: Rekha Verma.",
                "job_id": "job-1", "status": "completed", "pages": 1}

    monkeypatch.setattr(sarvam_ai, "parse_document", parse_document)
    token = login("scan@example.com")
    pid = client.post("/api/personas", headers=auth(token), json={
        "handle": "scan-tw", "name": "Scan StandIn", "bio": "bio for the scan test", "languages": ["en"], "faqs": [], "links": []}).json()["id"]
    r = client.post(f"/api/personas/{pid}/docs/scan", headers=auth(token),
                    files={"file": ("loan-form.pdf", b"%PDF-1.4 fake", "application/pdf")},
                    data={"language": "hi-IN"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["engine"] == "sarvam-vision" and body["chunks"] >= 1 and body["pages"] == 1
    names = [d["name"] for d in client.get(f"/api/personas/{pid}/docs", headers=auth(token)).json()]
    assert "loan-form.pdf" in names


def test_scan_reports_why_vision_was_unavailable(monkeypatch):
    monkeypatch.setattr(config, "SARVAM_API_KEY", "")
    token = login("scan2@example.com")
    pid = client.post("/api/personas", headers=auth(token), json={
        "handle": "scan-tw2", "name": "Scan StandIn", "bio": "bio for the scan test", "languages": ["en"], "faqs": [], "links": []}).json()["id"]
    r = client.post(f"/api/personas/{pid}/docs/scan", headers=auth(token),
                    files={"file": ("photo.png", b"\x89PNG\r\n\x1a\n", "image/png")})
    assert r.status_code == 422
    assert "Sarvam Vision" in r.json()["detail"]


# ------------------------------------------------------------------ feature 3
def test_debrief_writes_and_speaks_a_memo(monkeypatch):
    fake_sarvam(monkeypatch)
    token = login("debrief@example.com")
    pid = client.post("/api/personas", headers=auth(token), json={
        "handle": "debrief-tw", "name": "Hardik", "bio": "bio for the debrief test", "languages": ["en"], "faqs": [], "links": []}).json()["id"]
    s = SessionLocal()
    try:
        p = s.get(Persona, pid)
        p.voice_embedding = json.dumps({"provider": "sarvam", "voice_id": "svc-test-voice", "language": "en-IN"})
        conv = Conversation(persona_id=pid, visitor_name="Rekha", channel="voice", language="hi-IN")
        s.add(conv); s.flush()
        s.add(Message(conversation_id=conv.id, role="visitor", text="Kal shaam call kar sakte hain?"))
        s.add(Message(conversation_id=conv.id, role="persona", text="Haan, kal 6 baje free hoon."))
        s.commit(); cid = conv.id
    finally:
        s.close()

    memo = "Rekha called about a call tomorrow evening. I offered 6 pm and she did not confirm yet. Please reply with a time."

    async def chat_text(messages, **kwargs):
        assert "Rekha" in messages[-1]["content"]
        return memo

    monkeypatch.setattr(sarvam_ai, "chat_text", chat_text)

    r = client.post(f"/api/conversations/{cid}/debrief", headers=auth(token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["text"] == memo
    assert body["voice"] == "cloned"
    assert body["audio_url"] == f"/api/conversations/{cid}/debrief/audio"

    audio = client.get(body["audio_url"], headers=auth(token))
    assert audio.status_code == 200 and audio.content[:4] == b"RIFF"

    meta = client.get(f"/api/conversations/{cid}/debrief", headers=auth(token))
    assert meta.json()["text"] == memo


def test_debrief_is_owner_only(monkeypatch):
    fake_sarvam(monkeypatch)
    owner = login("owner-a@example.com")
    other = login("owner-b@example.com")
    pid = client.post("/api/personas", headers=auth(owner), json={
        "handle": "private-tw", "name": "Owner A", "bio": "bio for the ownership test", "languages": ["en"], "faqs": [], "links": []}).json()["id"]
    s = SessionLocal()
    try:
        conv = Conversation(persona_id=pid, visitor_name="Guest", channel="chat")
        s.add(conv); s.flush()
        s.add(Message(conversation_id=conv.id, role="visitor", text="Hello"))
        s.commit(); cid = conv.id
    finally:
        s.close()
    assert client.post(f"/api/conversations/{cid}/debrief", headers=auth(other)).status_code == 404


def test_debrief_keeps_the_memo_when_speech_fails(monkeypatch):
    fake_sarvam(monkeypatch)
    token = login("debrief-audio-fail@example.com")
    pid = client.post("/api/personas", headers=auth(token), json={
        "handle": "debrief-tw2", "name": "Hardik", "bio": "bio for the debrief test", "languages": ["en"], "faqs": [], "links": []}).json()["id"]
    s = SessionLocal()
    try:
        conv = Conversation(persona_id=pid, visitor_name="Rekha", channel="chat")
        s.add(conv); s.flush()
        s.add(Message(conversation_id=conv.id, role="visitor", text="Rate kya hai?"))
        s.commit(); cid = conv.id
    finally:
        s.close()

    async def boom(*a, **k):
        raise sarvam_ai.SarvamError("Sarvam 503: TTS down")

    monkeypatch.setattr(sarvam_ai, "speak", boom)
    r = client.post(f"/api/conversations/{cid}/debrief", headers=auth(token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["text"] and body["audio"] is False and body["audio_url"] is None
    assert "503" in body["audio_error"]
    stored = client.get(f"/api/conversations/{cid}", headers=auth(token)).json()
    assert stored["summary"] == body["text"]  # the memo text is saved even with no audio
    assert client.get(f"/api/conversations/{cid}/debrief/audio", headers=auth(token)).status_code == 404


def test_debrief_memo_falls_back_to_the_transcript(monkeypatch):
    fake_sarvam(monkeypatch)
    token = login("debrief-nomodel@example.com")
    pid = client.post("/api/personas", headers=auth(token), json={
        "handle": "debrief-tw3", "name": "Hardik", "bio": "bio for the debrief test", "languages": ["en"], "faqs": [], "links": []}).json()["id"]
    s = SessionLocal()
    try:
        conv = Conversation(persona_id=pid, visitor_name="Visitor", channel="chat")
        s.add(conv); s.flush()
        s.add(Message(conversation_id=conv.id, role="visitor", text="Kal shaam call kar sakte hain?"))
        s.commit(); cid = conv.id
    finally:
        s.close()

    async def boom(messages, **kwargs):
        raise sarvam_ai.SarvamError("Sarvam 500: model unavailable")

    monkeypatch.setattr(sarvam_ai, "chat_text", boom)
    r = client.post(f"/api/conversations/{cid}/debrief", headers=auth(token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["engine"] == "transcript"
    assert "Kal shaam call kar sakte hain?" in body["text"]


# ------------------------------------------------------------------ answer shape
def test_tidy_drops_preamble_and_markdown():
    from app.answer_style import tidy
    assert tidy("Sure! **Rates** start at 25,000 rupees per week.") == "Rates start at 25,000 rupees per week."
    assert tidy("Great question, of course I can help.") == "I can help."
    assert tidy("As an AI, I do not know.") == "I do not know."


def test_tidy_shortens_at_a_sentence_boundary():
    from app.answer_style import tidy
    long = " ".join(["This is one full sentence about the work." for _ in range(20)])
    short = tidy(long)
    assert len(short) <= 700
    assert short.endswith(".")


def test_tidy_voice_is_shorter_than_chat():
    from app.answer_style import tidy
    text = " ".join(["This sentence is about the rates and the work I take on." for _ in range(10)])
    assert len(tidy(text, voice=True)) <= 420 < len(tidy(text, voice=False))


def test_tidy_never_invents_text():
    from app.answer_style import tidy
    assert tidy("") == ""
    assert tidy("   ") == ""
    assert tidy("Kal shaam 6 baje free hoon.") == "Kal shaam 6 baje free hoon."


# ---- the owner reads a conversation in their own language -------------------

def test_owner_view_is_untouched_when_languages_match():
    view = asyncio.run(language.for_owner("Kal call kar lete hain", "hi-IN", "hi"))
    assert view["translated"] is False and view["note"] == ""
    assert view["text"] == "Kal call kar lete hain"


def test_unsupported_pair_shows_the_visitors_words_and_says_so(monkeypatch):
    monkeypatch.setattr(language.sarvam_ai, "available", lambda: True)
    view = asyncio.run(language.for_owner("Bonjour, je cherche un dev", "fr-FR", "hi"))
    assert view["translated"] is False
    assert view["text"] == "Bonjour, je cherche un dev"
    assert "fr" in view["note"].lower() or "French" in view["note"]


def test_a_translation_that_fails_never_answers_in_the_wrong_language(monkeypatch):
    monkeypatch.setattr(language.sarvam_ai, "available", lambda: True)

    async def broken(text, source, target):
        raise RuntimeError("sarvam down")

    view = asyncio.run(language.for_owner("Naan oru developer", "ta-IN", "hi", translate=broken))
    assert view["translated"] is False and view["text"] == "Naan oru developer"
    assert "did not come through" in view["note"]


def test_a_translation_in_the_wrong_script_is_rejected(monkeypatch):
    monkeypatch.setattr(language.sarvam_ai, "available", lambda: True)

    async def english_back(text, source, target):
        return "I am a developer"

    view = asyncio.run(language.for_owner("Naan oru developer", "ta-IN", "hi", translate=english_back))
    assert view["translated"] is False and "did not come through" in view["note"]


def test_a_good_translation_is_kept_and_marked_translated(monkeypatch):
    monkeypatch.setattr(language.sarvam_ai, "available", lambda: True)

    async def good(text, source, target):
        return "\u092e\u0948\u0902 \u090f\u0915 \u0921\u0947\u0935\u0932\u092a\u0930 \u0939\u0942\u0901"

    view = asyncio.run(language.for_owner("Naan oru developer", "ta-IN", "hi", translate=good))
    assert view["translated"] is True and view["note"] == ""
    assert view["language"] == "hi"


def test_the_self_referring_clause_is_dropped_and_the_offer_kept():
    from app.answer_style import tidy
    out = tidy("I do not know that yet. I can pass your message to you or book a free 30 minute discovery call if you would like to discuss it.")
    assert "pass your message" not in out
    assert "book a free 30 minute discovery call" in out
    assert out.startswith("I do not know that yet.")


def test_a_repeated_offer_or_second_ask_is_dropped():
    from app.answer_style import tidy
    out = tidy("I build full-stack web apps. I can book a free 30 minute discovery call to discuss the scope. Would you like me to check available slots?")
    assert out.count("discovery call") == 1
    assert "available slots" not in out


def test_the_bare_pass_a_message_clause_goes_too():
    from app.answer_style import tidy
    out = tidy("I do not yet have details on Shopify, so I can pass a message or book a free 30 minute discovery call to discuss it.")
    assert "pass a message" not in out
    assert "book a free 30 minute discovery call" in out


def test_the_varied_self_referring_clause_and_a_repeat_ask_are_dropped():
    from app.answer_style import tidy
    out = tidy("I build full-stack web apps, but I do not yet have details on Shopify. I can pass your requirement to you or book a free 30 minute discovery call to discuss scope. Would you like me to check availability for a call?")
    assert "to you" not in out
    assert "book a free 30 minute discovery call" in out
    assert "Would you like me to check" not in out


def test_a_bare_self_referring_sentence_goes_entirely():
    from app.answer_style import tidy
    assert tidy("I can pass your requirement to you.") == "I can pass your requirement to you."  # nothing left to say, so nothing is invented
    out = tidy("I do not yet have details on Shopify. I can pass your requirement to you.")
    assert out == "I do not yet have details on Shopify."


def test_a_real_recipient_is_never_stripped():
    from app.answer_style import tidy
    out = tidy("I can pass your message to Hardik or book a free 30 minute discovery call to discuss it.")
    assert "to Hardik" in out

# ---- a reply may not state a calendar fact the turn never looked up ----------

def test_a_slot_with_no_check_behind_it_is_replaced():
    from app.main import no_unchecked_calendar_facts
    out = no_unchecked_calendar_facts("I have a free 30-minute slot this Monday 28 December, 12:15 PM.", [], "en-IN")
    assert out == "Let me check the calendar first."
    assert "12:15" not in out and "Monday" not in out


def test_a_slot_with_a_check_behind_it_is_kept():
    from app.main import no_unchecked_calendar_facts
    reply = "Monday 28 December, 12:15 PM is free."
    assert no_unchecked_calendar_facts(reply, [{"name": "check_availability"}], "en-IN") == reply


def test_an_answer_without_a_time_is_untouched():
    from app.main import no_unchecked_calendar_facts
    reply = "Freelance MVP builds start at 25,000 rupees per week."
    assert no_unchecked_calendar_facts(reply, [], "en-IN") == reply
