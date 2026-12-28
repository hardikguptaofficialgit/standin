import time
import hashlib
import hashlib
import hmac
import re
import secrets
import json, base64, re, datetime as dt, asyncio, urllib.parse, uuid, threading
from collections import defaultdict
import httpx
from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Header, Cookie, Request, Response, WebSocket, WebSocketDisconnect, Depends, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, StreamingResponse
from pydantic import BaseModel, field_validator
from sqlalchemy import select, func
from . import config, rag, llm, voice, calendar_svc, storage, language
from . import sarvam_ai, voice_first, vision_docs, debrief, notify
from .answer_style import tidy
from .db import SessionLocal, Owner, Persona, Chunk, DocumentAsset, Conversation, Message, Lead, Booking, AuthSession, UnansweredQuestion, row, now, avatar_marker

import logging
log = logging.getLogger("proxy")
if not config.SARVAM_API_KEY:
    log.warning(config.sarvam_status()["warning"])
    print("!! " + config.sarvam_status()["warning"], flush=True)
app = FastAPI(title="StandIn API")

# ---------------- realtime hub (visitor + owner sockets per conversation) ----------------
class Hub:
    def __init__(self): self.rooms = defaultdict(set)
    async def send(self, cid, payload):
        for ws in list(self.rooms[cid]):
            try: await ws.send_json(payload)
            except Exception: self.rooms[cid].discard(ws)
hub = Hub()

# ---------------- hardening: per-IP rate limit on public turns, size caps, safe names ----------------
from pathlib import Path as _P
_hits = defaultdict(list)          # ip -> turns in the last minute
_ip_10 = defaultdict(list)         # "kind|ip" -> turns in the last ten minutes
_handle_hour = defaultdict(list)   # handle -> expensive turns in the last hour
_ws_opens = defaultdict(list)      # ip -> speech socket opens in the last hour

def _meter(bucket, key, limit: int, window: float) -> bool:
    """Count this call against a bucket. False means the caller is over its limit."""
    nowt = time.time()
    q = [t for t in bucket[key] if nowt - t < window]
    bucket[key] = q
    if len(q) >= limit: return False
    q.append(nowt); return True

_TURN_KINDS = (("/chat", "chat", "CHAT_PER_IP_10MIN"), ("/voice", "voice", "VOICE_PER_IP_10MIN"))

@app.middleware("http")
async def rate_limit(request, call_next):
    path = request.url.path
    if request.method == "POST" and path.startswith("/api/p/"):
        from fastapi.responses import JSONResponse
        ip = (request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "?"))
        if not _meter(_hits, ip, config.RATE_LIMIT_PER_MIN, 60):
            return JSONResponse({"detail": "Too many requests, try again in a minute."}, status_code=429, headers={"Retry-After": "60"})
        # A minute cap does not bound a day, so the expensive turns are metered twice more: per
        # visitor IP, and in total per persona so one caller cannot spend another's budget.
        kind = next((k for suffix, k, _ in _TURN_KINDS if path.endswith(suffix) or path.endswith(suffix + "/stream")), "")
        if kind:
            limit = getattr(config, next(attr for suffix, k, attr in _TURN_KINDS if k == kind))
            if not _meter(_ip_10, f"{kind}|{ip}", limit, 600):
                return JSONResponse({"detail": "That is a lot of questions in a row. Try again in a few minutes."}, status_code=429, headers={"Retry-After": "600"})
            handle = path.split("/")[3] if path.count("/") >= 3 else ""
            if handle and not _meter(_handle_hour, handle, config.TURNS_PER_HANDLE_HOUR, 3600):
                return JSONResponse({"detail": "This page has taken as many conversations as it can right now."}, status_code=429, headers={"Retry-After": "3600"})
    return await call_next(request)

def safe_name(name: str) -> str:
    n = re.sub(r"[^A-Za-z0-9._-]", "_", _P(name or "file").name)[:80].lstrip(".")
    return n or "file"

async def read_capped(f: UploadFile, cap: int) -> bytes:
    data = await f.read(cap + 1)
    if len(data) > cap: raise HTTPException(413, f"File too large (max {cap // (1024*1024)} MB).")
    return data

def db():
    s = SessionLocal()
    try: yield s
    finally: s.close()

def current_owner(authorization: str = Header(default=""), s=Depends(db)):
    tok = authorization.replace("Bearer ", "").strip()
    sess = s.get(AuthSession, tok) if tok else None
    if sess and (now() - sess.created_at).days >= config.SESSION_DAYS:
        s.delete(sess); s.commit(); raise HTTPException(401, "session expired")
    o = s.get(Owner, sess.owner_id) if sess else (s.get(Owner, tok) if tok and config.ALLOW_DEV_LOGIN else None)
    if not o: raise HTTPException(401, "sign in required")
    return o

def owned(s, pid, owner):
    p = s.get(Persona, pid)
    if not p or p.owner_id != owner.id: raise HTTPException(404, "persona not found")
    return p

# ---------------- auth ----------------
def public_owner(o):
    st = calendar_svc.status_of(o)
    pic = ""
    try: pic = json.loads(o.google_tokens or "{}").get("picture", "")
    except Exception: pass
    is_google = False
    try:
        tok = json.loads(o.google_tokens or "{}")
        is_google = bool(tok.get("google_email") or tok.get("refresh_token") or tok.get("access_token") or tok.get("picture") or o.google_tokens)
    except Exception: pass
    return {k: v for k, v in row(o).items() if k != "google_tokens"} | {"google_tokens": st == "connected", "google_connected": is_google, "calendar_status": st, "calendar_connected": st == "connected", "picture": pic}
class DevLogin(BaseModel):
    email: str
    name: str = ""

@app.get("/")
def root():
    return {"ok": True, "service": "StandIn API", "docs": "/docs", "version": "1.0.0"}

@app.get("/api/health")
def health(): return {"ok": True, "modes": config.modes(), **config.sarvam_status()}

@app.get("/api/health/db")
def health_db():
    from sqlalchemy import text
    from .db import engine
    with engine.connect() as c:
        c.execute(text("SELECT 1"))
    return {"ok": True, "db": config.modes()["db"]}

@app.post("/api/auth/dev")
def dev_login(b: DevLogin, s=Depends(db)):
    if not config.ALLOW_DEV_LOGIN: raise HTTPException(403, "dev sign-in disabled")
    if config.ALLOWED_EMAILS and b.email.strip().lower() not in config.ALLOWED_EMAILS: raise HTTPException(403, "this account is not allowed")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", b.email.strip()): raise HTTPException(422, "valid email required")
    o = s.scalar(select(Owner).where(Owner.email == b.email.lower()))
    if not o:
        o = Owner(email=b.email.lower(), name=b.name or b.email.split("@")[0]); s.add(o); s.commit()
    sess = AuthSession(owner_id=o.id); s.add(sess); s.commit()
    return {"token": sess.id, "owner": public_owner(o)}

AUTH_SCOPES = "openid email profile"
# gmail.send is here so one consent covers everything the product does with his Google account:
# reading his calendar, writing bookings to it, and emailing him from his own address. It is not
# granted by the existing tokens, which is why sending reports no_scope until he approves once more.
CALENDAR_SCOPES = ("openid email profile https://www.googleapis.com/auth/calendar.events "
                   "https://www.googleapis.com/auth/calendar.readonly https://www.googleapis.com/auth/gmail.send")
OAUTH_STATE_COOKIE = "standin_oauth_state"
OAUTH_STATE_TTL = 600

def _redirect_uri(): return config.GOOGLE_REDIRECT_URI

def _safe_next(value: str) -> str:
    return value if value.startswith("/") and not value.startswith("//") else ""

def _oauth_state(next_path: str, calendar: bool = False) -> str:
    """A signed, short-lived state value. The matching HttpOnly cookie binds it to the browser."""
    import secrets
    payload = json.dumps({"iat": int(time.time()), "next": _safe_next(next_path), "calendar": calendar, "nonce": secrets.token_urlsafe(12)}, separators=(",", ":")).encode()
    raw = base64.urlsafe_b64encode(payload).decode().rstrip("=")
    sig = hmac.new(config.GOOGLE_CLIENT_SECRET.encode(), raw.encode(), hashlib.sha256).digest()
    return raw + "." + base64.urlsafe_b64encode(sig).decode().rstrip("=")

def _read_oauth_state(state: str) -> dict | None:
    try:
        raw, supplied_sig = state.split(".", 1)
        expected_sig = base64.urlsafe_b64encode(hmac.new(config.GOOGLE_CLIENT_SECRET.encode(), raw.encode(), hashlib.sha256).digest()).decode().rstrip("=")
        if not hmac.compare_digest(supplied_sig, expected_sig): return None
        payload = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
        if not isinstance(payload.get("iat"), int) or time.time() - payload["iat"] > OAUTH_STATE_TTL: return None
        return {"next": _safe_next(str(payload.get("next", ""))), "calendar": payload.get("calendar") is True}
    except (ValueError, TypeError, json.JSONDecodeError):
        return None

@app.get("/api/auth/google/login")
def google_login(next: str = "", calendar: bool = True, auth_only: bool = False):
    if not (config.GOOGLE_CLIENT_ID and config.GOOGLE_CLIENT_SECRET): return RedirectResponse(config.WEB_ORIGIN + "/login?mock=1", status_code=302)
    want_calendar = calendar and not auth_only
    st = _oauth_state(next, want_calendar)
    q = urllib.parse.urlencode({"client_id": config.GOOGLE_CLIENT_ID, "redirect_uri": _redirect_uri(), "response_type": "code",
        # Google still shows consent when it is needed, but do not force the
        # full consent screen on every reconnect once access is already granted.
        "scope": CALENDAR_SCOPES if want_calendar else AUTH_SCOPES, "access_type": "offline", "prompt": "consent select_account", "include_granted_scopes": "true", "state": st})
    response = RedirectResponse("https://accounts.google.com/o/oauth2/v2/auth?" + q, status_code=302)
    response.set_cookie(OAUTH_STATE_COOKIE, st, httponly=True, secure=config.WEB_ORIGIN.startswith("https://"), samesite="lax", max_age=OAUTH_STATE_TTL, path="/api/auth/google")
    return response

app.get("/api/auth/google/start")(google_login)   # old links in the web app keep working

@app.get("/api/auth/google/callback")
def google_callback(code: str = "", state: str = "", error: str = "", oauth_cookie: str = Cookie(default="", alias=OAUTH_STATE_COOKIE), s=Depends(db)):
    def fail(why: str):
        response = RedirectResponse(f"{config.WEB_ORIGIN}/login?error={urllib.parse.quote(why)}", status_code=302)
        response.delete_cookie(OAUTH_STATE_COOKIE, path="/api/auth/google")
        return response
    log.info("google_oauth_stage=callback error_present=%s code_present=%s state_present=%s cookie_present=%s", bool(error), bool(code), bool(state), bool(oauth_cookie))
    if error: return fail(error)
    requested = _read_oauth_state(state) if oauth_cookie and hmac.compare_digest(state, oauth_cookie) else None
    if not code or requested is None: return fail("Sign-in expired, please try again.")
    try:
        r = httpx.post("https://oauth2.googleapis.com/token", data={"code": code, "client_id": config.GOOGLE_CLIENT_ID,
            "client_secret": config.GOOGLE_CLIENT_SECRET, "redirect_uri": _redirect_uri(), "grant_type": "authorization_code"}, timeout=15)
        if r.is_error:
            try: detail = r.json()
            except Exception: detail = {}
            log.warning("google_oauth_stage=token_exchange status=%s error=%s error_description=%s", r.status_code, detail.get("error", ""), detail.get("error_description", ""))
        r.raise_for_status(); t = r.json()
    except Exception:
        log.exception("google_oauth_stage=token_exchange_failed"); return fail("Google sign-in failed, please try again.")
    log.info("google_oauth_stage=token_exchange_success")
    try:
        profile = httpx.get("https://openidconnect.googleapis.com/v1/userinfo", headers={"Authorization": f"Bearer {t['access_token']}"}, timeout=15)
        if profile.is_error:
            try: detail = profile.json()
            except Exception: detail = {}
            log.warning("google_oauth_stage=userinfo status=%s error=%s error_description=%s", profile.status_code, detail.get("error", ""), detail.get("error_description", ""))
        profile.raise_for_status()
        info = profile.json()
    except Exception:
        log.exception("google_oauth_stage=userinfo_failed"); return fail("Google sign-in failed, please try again.")
    log.info("google_oauth_stage=userinfo_success email_present=%s", bool(info.get("email")))
    email = (info.get("email") or "").lower()
    if not email or not info.get("email_verified", True): return fail("Google account has no verified email.")
    if config.ALLOWED_EMAILS and email not in config.ALLOWED_EMAILS:
        log.warning("google_oauth_stage=email_not_allowed")
        return fail("This Google account is not allowed to sign in to this StandIn.")
    o = s.scalar(select(Owner).where(Owner.email == email))
    if not o: o = Owner(email=email, name=info.get("name", "") or email.split("@")[0]); s.add(o); s.flush()
    old = json.loads(o.google_tokens or "{}") if o.google_tokens else {}
    granted = t.get("scope", "")
    has_cal = ("calendar" in granted)
    rt = t.get("refresh_token") or old.get("refresh_token", "")
    pic = info.get("picture", "") or old.get("picture", "")
    if has_cal and rt:
        cal_status = "connected"
    elif requested.get("calendar") and not has_cal:
        cal_status = "needs_reconnect"
    else:
        cal_status = "disconnected"
    tok = {
        "access_token": t.get("access_token", "") if has_cal else old.get("access_token", ""),
        "refresh_token": rt if has_cal else (old.get("refresh_token", "") if old.get("status") == "connected" else ""),
        "expires_at": int(time.time()) + int(t.get("expires_in", 3600)),
        "scope": granted,
        "picture": pic,
        "status": cal_status,
        "google_email": email
    }
    o.google_tokens = json.dumps(tok)   # server-side only; never returned to the browser
    sess = AuthSession(owner_id=o.id); s.add(sess); s.commit()
    log.info("google_oauth_stage=session_created owner_exists=%s", bool(o))
    has = s.scalar(select(Persona).where(Persona.owner_id == o.id))
    if has and has.published:
        nxt = requested["next"] if requested["next"] and not requested["next"].startswith("/onboarding") else "/studio"
    else:
        nxt = requested["next"] or "/onboarding"
    response = RedirectResponse(f"{config.WEB_ORIGIN}/login?token={sess.id}&next={urllib.parse.quote(nxt, safe='/')}", status_code=302)
    response.delete_cookie(OAUTH_STATE_COOKIE, path="/api/auth/google")
    return response

@app.post("/api/me/google/disconnect")
def google_disconnect(o=Depends(current_owner), s=Depends(db)):
    try:
        t = json.loads(o.google_tokens or "{}")
        if t.get("refresh_token") or t.get("access_token"):
            httpx.post("https://oauth2.googleapis.com/revoke", data={"token": t.get("refresh_token") or t.get("access_token")}, timeout=10)
    except Exception: pass
    o = s.get(Owner, o.id); pic = ""; g_email = o.email
    try:
        old_tok = json.loads(o.google_tokens or "{}")
        pic = old_tok.get("picture", "")
        g_email = old_tok.get("google_email", o.email)
    except Exception: pass
    o.google_tokens = json.dumps({"status": "disconnected", "picture": pic, "google_email": g_email}); s.commit()
    return public_owner(o)

@app.delete("/api/me")
def delete_account(o=Depends(current_owner), s=Depends(db)):
    from sqlalchemy import delete
    try:
        tokens = json.loads(o.google_tokens or "{}")
        revoke_token = tokens.get("refresh_token") or tokens.get("access_token")
        if revoke_token: httpx.post("https://oauth2.googleapis.com/revoke", data={"token": revoke_token}, timeout=10)
    except Exception:
        log.warning("Google token revoke failed during account deletion", exc_info=True)
    pids = [p.id for p in s.scalars(select(Persona).where(Persona.owner_id == o.id))]
    personas = list(s.scalars(select(Persona).where(Persona.owner_id == o.id)))
    assets = list(s.scalars(select(DocumentAsset).where(DocumentAsset.persona_id.in_(pids))))
    for asset in assets:
        try: storage.delete(asset.object_path)
        except Exception: log.exception("Failed to remove document object during account deletion: %s", asset.id)
    for persona in personas:
        for path in (persona.avatar_path, persona.voice_sample_path):
            if path and not path.startswith("avatar://"):
                try: storage.delete(path)
                except Exception: log.exception("Failed to remove persona object during account deletion: %s", persona.id)
    for M in (Chunk, DocumentAsset, Lead, Booking):
        s.execute(delete(M).where(M.persona_id.in_(pids)))
    cids = [c.id for c in s.scalars(select(Conversation).where(Conversation.persona_id.in_(pids)))]
    s.execute(delete(Message).where(Message.conversation_id.in_(cids)))
    s.execute(delete(Conversation).where(Conversation.id.in_(cids)))
    s.execute(delete(Persona).where(Persona.id.in_(pids)))
    s.execute(delete(AuthSession).where(AuthSession.owner_id == o.id))
    s.execute(delete(Owner).where(Owner.id == o.id)); s.commit()
    return {"deleted": True}

@app.post("/api/auth/logout")
def logout(authorization: str = Header(default=""), s=Depends(db)):
    x = s.get(AuthSession, authorization.replace("Bearer ", "").strip())
    if x: s.delete(x); s.commit()
    return {"ok": True}

@app.get("/api/me")
def me(o=Depends(current_owner)): return public_owner(o)

# ---------------- personas ----------------
READ_LANGUAGES = ("en", "hi", "bn", "ta", "te", "kn", "ml", "mr", "gu", "pa", "or", "as", "ur")
# The voice layer takes BCP-47 codes; the persona stores the short form.
READ_LANGUAGE_BCP = {c: c + "-IN" for c in READ_LANGUAGES}

class PersonaIn(BaseModel):
    handle: str; name: str; headline: str = ""; bio: str = ""; rates: str = ""
    faqs: list = []; links: list = []; tone: str = "warm, concise, professional"; accent: str = "lilac"
    languages: list = ["en", "hi"]; availability: dict = {}; published: bool = False; onboarding_step: int = 0; avatar_seed: str = "standin-01"
    read_language: str = ""

    @field_validator("read_language")
    @classmethod
    def _read_language(cls, v):
        """The language the owner wants the Twyn read back in. Empty means the caller's language.
        Anything not on the list is ignored rather than stored, so a bad value can never reach TTS."""
        code = (v or "").strip().lower()[:5]
        return code if code in READ_LANGUAGES else ""

def reindex_profile(s, p):
    for c in s.scalars(select(Chunk).where(Chunk.persona_id == p.id, Chunk.source.like("profile:%"))): s.delete(c)
    parts = [("profile:bio", f"About {p.name}: {p.headline}. {p.bio}"), ("profile:rates", f"Rates and pricing: {p.rates}")]
    parts += [(f"profile:faq", f"Q: {f.get('q','')} A: {f.get('a','')}") for f in json.loads(p.faqs)]
    parts += [("profile:links", "Links: " + ", ".join(f"{l.get('label')}: {l.get('url')}" for l in json.loads(p.links)))] if json.loads(p.links) else []
    parts = [(a, t) for a, t in parts if t.strip()]
    for (src, text), v in zip(parts, rag.embed_many([t for _, t in parts])): s.add(Chunk(persona_id=p.id, source=src, text=text, embedding=json.dumps(v)))

@app.get("/api/handles/{h}")
def handle_check(h: str, s=Depends(db)):
    c = re.sub(r"[^a-z0-9-]", "", h.lower())
    ok = 3 <= len(c) <= 30 and c not in ("api", "login", "studio", "dashboard", "onboarding", "admin") and not s.scalar(select(Persona).where(Persona.handle == c))
    return {"handle": c, "available": ok}

@app.get("/api/me/personas")
def my_personas(o=Depends(current_owner), s=Depends(db)):
    return [p.to_dict() for p in s.scalars(select(Persona).where(Persona.owner_id == o.id))]

@app.post("/api/personas")
def create_persona(b: PersonaIn, o=Depends(current_owner), s=Depends(db)):
    h = re.sub(r"[^a-z0-9-]", "", b.handle.lower())
    if not h or s.scalar(select(Persona).where(Persona.handle == h)): raise HTTPException(409, "handle taken")
    payload = b.model_dump(exclude={"avatar_seed"})
    p = Persona(owner_id=o.id, **(payload | {"handle": h, "faqs": json.dumps(b.faqs), "links": json.dumps(b.links), "languages": json.dumps(b.languages), "availability": json.dumps(b.availability), "avatar_path": avatar_marker(b.avatar_seed)}))
    s.add(p); s.flush(); reindex_profile(s, p); s.commit(); return p.to_dict()

@app.put("/api/personas/{pid}")
def update_persona(pid: str, b: PersonaIn, o=Depends(current_owner), s=Depends(db)):
    p = owned(s, pid, o)
    for k, v in b.model_dump(exclude={"avatar_seed"}).items():
        if k == "handle": continue
        setattr(p, k, json.dumps(v) if k in ("faqs", "links", "languages", "availability") else v)
    if b.avatar_seed and (not (p.avatar_path or "").strip() or (p.avatar_path or "").startswith("avatar://")):
        p.avatar_path = avatar_marker(b.avatar_seed)
    reindex_profile(s, p); s.commit(); return p.to_dict()

@app.get("/api/personas/{pid}/docs")
def list_docs(pid: str, o=Depends(current_owner), s=Depends(db)):
    owned(s, pid, o); out = defaultdict(int)
    for c in s.scalars(select(Chunk).where(Chunk.persona_id == pid, Chunk.source.like("doc:%"))): out[c.source[4:]] += 1
    assets = {a.original_name: a for a in s.scalars(select(DocumentAsset).where(DocumentAsset.persona_id == pid)).all()}
    return [{"name": k, "chunks": v, "document_id": assets[k].id if k in assets else None,
             "size_bytes": assets[k].size_bytes if k in assets else None,
             "content_type": assets[k].content_type if k in assets else None,
             "download_url": f"/api/personas/{pid}/docs/{assets[k].id}/download" if k in assets else None}
            for k, v in out.items()]

class KnowledgeIn(BaseModel):
    entries: list   # [{title, text}]

@app.post("/api/personas/{pid}/knowledge")
def import_knowledge(pid: str, b: KnowledgeIn, o=Depends(current_owner), s=Depends(db)):
    """Pasted answers from ChatGPT/Claude/etc, already split into sections client-side. Re-imports replace earlier ones."""
    p = owned(s, pid, o)
    items = [(str(e.get("title", "")).strip()[:80] or "Note", str(e.get("text", "")).strip()[:4000]) for e in b.entries[:60] if isinstance(e, dict)]
    items = [(t, x) for t, x in items if x]
    if not items: raise HTTPException(422, "Nothing to import.")
    for c in s.scalars(select(Chunk).where(Chunk.persona_id == p.id, Chunk.source.like("doc:AI import%"))): s.delete(c)
    texts = [f"{t}: {x}" for t, x in items]
    for t, v in zip(texts, rag.embed_many(texts)): s.add(Chunk(persona_id=p.id, source="doc:AI import", text=t, embedding=json.dumps(v)))
    s.commit(); return {"name": "AI import", "chunks": len(texts)}

@app.delete("/api/personas/{pid}/docs/{name}")
def delete_doc(pid: str, name: str, o=Depends(current_owner), s=Depends(db)):
    p = owned(s, pid, o); n = 0
    assets = list(s.scalars(select(DocumentAsset).where(DocumentAsset.persona_id == p.id, DocumentAsset.original_name == name)))
    # Delete remote objects before committing the DB deletion. If storage fails,
    # keep the metadata/chunks so the operator can retry without an orphan.
    for asset in assets: storage.delete(asset.object_path)
    for c in s.scalars(select(Chunk).where(Chunk.persona_id == p.id, Chunk.source == "doc:" + name)): s.delete(c); n += 1
    for asset in assets: s.delete(asset)
    s.commit(); return {"deleted": n}

@app.get("/api/personas/{pid}/docs/{document_id}/download")
def download_doc(pid: str, document_id: str, o=Depends(current_owner), s=Depends(db)):
    from fastapi.responses import Response
    p = owned(s, pid, o)
    asset = s.scalar(select(DocumentAsset).where(DocumentAsset.id == document_id, DocumentAsset.persona_id == p.id))
    if not asset or not storage.exists(asset.object_path): raise HTTPException(404, "document not found")
    signed = storage.presigned_get(asset.object_path, content_type=asset.content_type, filename=safe_name(asset.original_name))
    if signed: return RedirectResponse(signed, status_code=307)
    return Response(storage.get(asset.object_path), media_type=asset.content_type,
                    headers={"Content-Disposition": f'attachment; filename="{safe_name(asset.original_name)}"'})

@app.post("/api/personas/{pid}/docs")
async def upload_doc(pid: str, file: UploadFile = File(...), o=Depends(current_owner), s=Depends(db)):
    p = owned(s, pid, o); data = await read_capped(file, config.MAX_DOC_BYTES)
    original_name = safe_name(file.filename or "document")
    if original_name.lower().endswith(".pdf"):
        import io; from pypdf import PdfReader
        text = "\n".join((pg.extract_text() or "") for pg in PdfReader(io.BytesIO(data)).pages)
    else: text = data.decode("utf-8", "ignore")
    if not text.strip(): raise HTTPException(422, "No readable text found in document.")
    chunks = rag.chunk_text(text)
    object_path = storage.put(f"personas/{p.id}/documents/{uuid.uuid4().hex}-{original_name}", data, file.content_type or "application/octet-stream")
    try:
        s.add(DocumentAsset(persona_id=p.id, original_name=original_name, object_path=object_path,
                            content_type=file.content_type or "application/octet-stream", size_bytes=len(data),
                            checksum_sha256=hashlib.sha256(data).hexdigest()))
        for c, v in zip(chunks, rag.embed_many(chunks)):
            s.add(Chunk(persona_id=p.id, source="doc:" + original_name, text=c, embedding=json.dumps(v)))
        s.commit()
    except Exception:
        s.rollback()
        try: storage.delete(object_path)
        except Exception: log.exception("Failed to clean up document object after DB failure")
        raise
    return {"name": original_name, "chunks": len(chunks)}

@app.post("/api/personas/{pid}/voice")
async def upload_voice(pid: str, file: UploadFile = File(...), o=Depends(current_owner), s=Depends(db)):
    p = owned(s, pid, o); data = await read_capped(file, config.MAX_AUDIO_BYTES); file.filename = safe_name(file.filename)
    secs = voice.wav_seconds(data)
    # Sarvam needs a 10 s floor; the voice-first flow cuts the best 14 s window from a longer take.
    lo, hi = (10, 900) if config.VOICE_PROVIDER == "sarvam" else (5, 31)
    if secs is not None and not lo <= secs <= hi: raise HTTPException(422, f"Sample is {secs:.0f}s. Voice cloning needs {lo} to {hi - 1} seconds.")
    old_sample = p.voice_sample_path
    new_sample = storage.put(f"personas/{p.id}/voice/{uuid.uuid4().hex}-{file.filename}", data, file.content_type or "application/octet-stream")
    try: p.voice_embedding = await voice.clone_embedding(data, file.filename)
    except Exception as e:
        try: storage.delete(new_sample)
        except Exception: log.exception("Failed to clean up an unsuccessful voice upload")
        log.exception("Voice clone error: %s", e)
        if isinstance(e, (httpx.ConnectError, httpx.TimeoutException)):
            raise HTTPException(503, "Voice cloning service is temporarily unavailable. Please try again.")
        raise HTTPException(502, f"voice clone failed: {getattr(e, 'message', str(e)) or type(e).__name__}")
    p.voice_sample_path = new_sample
    preview_key = f"personas/{p.id}/voice-preview.wav"
    preview_ref = f"object://{preview_key}" if config.OBJECT_STORAGE_ENABLED else str(config.UPLOAD_DIR / preview_key)
    if storage.exists(preview_ref): storage.delete(preview_ref)
    s.commit()
    if old_sample and old_sample != new_sample:
        try: storage.delete(old_sample)
        except Exception: log.exception("Failed to remove the replaced voice sample")
    return {"ok": True, "mock": not config.voice_ready(), "seconds": secs, "dims": (json.loads(p.voice_embedding).get("shape") if p.voice_embedding else None)}

@app.post("/api/personas/{pid}/avatar")
async def upload_avatar(pid: str, file: UploadFile = File(...), o=Depends(current_owner), s=Depends(db)):
    p = owned(s, pid, o)
    data = await read_capped(file, config.MAX_IMAGE_BYTES)
    kinds = {
        b"\xff\xd8\xff": ("jpg", "image/jpeg"),
        b"\x89PNG\r\n\x1a\n": ("png", "image/png"),
    }
    ext = media = None
    for signature, value in kinds.items():
        if data.startswith(signature): ext, media = value; break
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP": ext, media = "webp", "image/webp"
    if not ext or not media: raise HTTPException(422, "Upload a JPG, PNG, or WebP image.")
    old = p.avatar_path
    p.avatar_path = storage.put(f"personas/{p.id}/avatar.{ext}", data, media)
    s.commit()
    if old and old != p.avatar_path:
        try: storage.delete(old)
        except Exception: log.exception("Failed to remove the replaced avatar")
    return {"avatar_url": f"/api/p/{p.handle}/avatar"}

@app.post("/api/personas/{pid}/voice/preview")
async def preview_voice(pid: str, o=Depends(current_owner), s=Depends(db)):
    """Short line in the owner's cloned voice (Timbre vachana-vc-v1). Cached per embedding so
    replaying the preview costs no extra credits."""
    from fastapi.responses import Response
    p = owned(s, pid, o)
    if not p.voice_embedding: raise HTTPException(400, "No voice sample yet")
    path = f"personas/{p.id}/voice-preview.wav"
    ref = f"object://{path}" if config.OBJECT_STORAGE_ENABLED else str(config.UPLOAD_DIR / path)
    if not storage.exists(ref):
        line = f"Hi, this is {p.name.split()[0] if p.name else 'me'}'s StandIn. Thanks for reaching out, how can I help you today?"
        emb = "" if "mock" in p.voice_embedding else p.voice_embedding
        try: wav, mock = await voice.tts(line, "en-IN", emb)
        except Exception as e: raise HTTPException(502, f"preview failed: {type(e).__name__}")
        if mock: return Response(wav, media_type="audio/wav", headers={"X-Mock": "1"})
        ref = storage.put(path, wav, "audio/wav")
    return Response(storage.get(ref), media_type="audio/wav")

# ---------------- public persona + agent loop ----------------
@app.get("/api/p/{handle}")
def public_persona(handle: str, s=Depends(db)):
    p = s.scalar(select(Persona).where(Persona.handle == handle))
    if not p: raise HTTPException(404, "not found")
    # The limits the call actually enforces, from the same config the enforcement reads, so the
    # page can print them and cannot drift from them.
    return {**p.to_dict(public=True),
            "call_max_minutes": config.CALL_MAX_MINUTES,
            "call_silence_seconds": config.CALL_SILENCE_SECONDS}

@app.get("/api/p/{handle}/avatar")
def public_avatar(handle: str, s=Depends(db)):
    from fastapi.responses import Response
    p = s.scalar(select(Persona).where(Persona.handle == handle))
    path = p.avatar_path if p and p.avatar_path else ""
    if not path or not storage.exists(path): raise HTTPException(404, "avatar not found")
    ext = _P(path.removeprefix("object://")).suffix.lower()
    media = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}.get(ext, "application/octet-stream")
    return Response(storage.get(path), media_type=media, headers={"Cache-Control": "public, max-age=3600"})

def call_expired(conv) -> bool:
    """True once a voice call has run past its hard cap. Measured from the conversation's start."""
    if not conv or not conv.created_at: return False
    return (dt.datetime.utcnow() - conv.created_at).total_seconds() > config.CALL_MAX_MINUTES * 60

@app.get("/api/p/{handle}/top-questions")
def top_questions(handle: str, limit: int = 5, s=Depends(db)):
    """The questions visitors actually ask, in order. Public, so only the redacted text and a
    count leave the building: no ids, no conversation, no language, no name."""
    p = s.scalar(select(Persona).where(Persona.handle == handle))
    if not p: raise HTTPException(404, "not found")
    try: limit = max(1, min(int(limit), 20))
    except (TypeError, ValueError): limit = 5
    rows = list(s.scalars(select(UnansweredQuestion).where(UnansweredQuestion.persona_id == p.id,
                                                           UnansweredQuestion.status == "open")
                          .order_by(UnansweredQuestion.asked_count.desc(),
                                    UnansweredQuestion.last_asked_at.desc()).limit(limit)))
    return {"questions": [{"text": r.text, "asked_count": r.asked_count} for r in rows]}

# ---------------- warm-up ----------------
# The first model call of the day can sit for many seconds while the provider wakes up, and on a
# demo the first call is the one on camera. This makes that call here instead, off camera, and
# reports how long each piece took. Cheap on purpose: one short completion and one short TTS chunk.
_warm = {"at": 0.0, "result": None}

@app.post("/api/warm")
@app.get("/api/warm")
async def warm():
    if time.time() - _warm["at"] < 10 and _warm["result"]:
        return {**_warm["result"], "cached": True}
    out = {"ok": True}
    t0 = time.perf_counter()
    try:
        await asyncio.wait_for(llm.complete([{"role": "user", "content": "Say hi in one word."}], voice=True), timeout=45)
    except Exception as e:
        out["ok"] = False; out["llm_error"] = type(e).__name__
    out["llm_ms"] = round((time.perf_counter() - t0) * 1000)
    t1 = time.perf_counter()
    try:
        async def _first_chunk():
            async for pcm in voice.tts_stream("Hi.", "en-IN", ""):
                if pcm: return len(pcm)
            return 0
        if not await asyncio.wait_for(_first_chunk(), timeout=30): out["ok"] = False; out["tts_error"] = "no audio"
    except Exception as e:
        out["ok"] = False; out["tts_error"] = type(e).__name__
    out["tts_ms"] = round((time.perf_counter() - t1) * 1000)
    out["cached"] = False
    _warm.update(at=time.time(), result=out)
    return out

# ---------------- questions a visitor asked that StandIn could not answer ----------------
# The visitor types this, so it is untrusted: contact details are stripped before anything is
# stored, the text is capped, and both the write and the counter are rate-limited.
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?<![\w])\+?\d[\d\s().-]{7,}\d(?![\w])")

def redact_contact(text: str) -> str:
    text = _EMAIL_RE.sub("[email]", text or "")
    return _PHONE_RE.sub("[phone]", text)

def client_ip(request: Request) -> str:
    return (request.headers.get("x-forwarded-for", "").split(",")[0].strip()
            or (request.client.host if request.client else "?"))

_q_hits = defaultdict(list)   # "handle|ip" -> times of accepted questions
_q_cap = defaultdict(list)    # handle -> times of accepted questions
_q_bumps = {}                 # (ip, question id) -> last time that visitor pushed the count

class QuestionIn(BaseModel):
    text: str
    conversation_id: str = ""
    language: str = ""
    asker_name: str = ""

@app.post("/api/p/{handle}/questions", status_code=201)
def ask_question(handle: str, b: QuestionIn, request: Request, background: BackgroundTasks, response: Response, s=Depends(db)):
    p = s.scalar(select(Persona).where(Persona.handle == handle))
    if not p or not p.published: raise HTTPException(404, "not found")
    text = " ".join(redact_contact(b.text or "").split())[:1000].strip()
    if len(text) < 2: raise HTTPException(422, "Ask the question in a few words.")
    ip = client_ip(request); nowt = time.time()
    visitor = [t for t in _q_hits[f"{handle}|{ip}"] if nowt - t < 600]
    if len(visitor) >= config.QUESTION_PER_VISITOR_10MIN:
        raise HTTPException(429, "That is a lot of questions in a row. Try again in a few minutes.", headers={"Retry-After": "600"})
    total = [t for t in _q_cap[handle] if nowt - t < 3600]
    if len(total) >= config.QUESTION_PER_HANDLE_HOUR:
        raise HTTPException(429, "This page has taken as many questions as it can right now.", headers={"Retry-After": "3600"})
    _q_hits[f"{handle}|{ip}"] = visitor + [nowt]
    _q_cap[handle] = total + [nowt]
    norm = " ".join(text.lower().split())
    existing = s.scalar(select(UnansweredQuestion).where(UnansweredQuestion.persona_id == p.id,
                                                        UnansweredQuestion.text_norm == norm,
                                                        UnansweredQuestion.status == "open"))
    if existing:
        # One visitor may raise a count once an hour; the same visitor cannot push it in a loop.
        key = (ip, existing.id)
        if nowt - _q_bumps.get(key, 0) > 3600:
            existing.asked_count = (existing.asked_count or 1) + 1
            _q_bumps[key] = nowt
        existing.last_asked_at = now()
        if b.language: existing.language = b.language[:12]
        s.commit()
        return {"id": existing.id, "status": existing.status, "asked_count": existing.asked_count,
                "created_at": existing.created_at.isoformat() + "Z", "duplicate": True}
    conversation_id = ""
    if b.conversation_id:
        c = s.get(Conversation, b.conversation_id)
        if c and c.persona_id == p.id: conversation_id = c.id
    q = UnansweredQuestion(persona_id=p.id, conversation_id=conversation_id, text=text, text_norm=norm,
                           language=(b.language or "")[:12], status="open", asked_count=1)
    s.add(q); s.commit()
    if p.owner_id:
        # TEMPORARY: synchronous while the Gmail send permission is being verified, so the outcome
        # can be read from the response. Back to a background task once it is known to work.
        result = notify.question_arrived(p.owner_id, p.name, text)
        _detail = " ".join(str(result.get("detail", ""))[:220].split())
        response.headers["X-Notify"] = f"{result.get('reason', '')}:{result.get('status', '')}:{_detail}"
    return {"id": q.id, "status": q.status, "asked_count": q.asked_count,
            "created_at": q.created_at.isoformat() + "Z", "duplicate": False}

@app.get("/api/persona/{pid}/questions")
@app.get("/api/personas/{pid}/questions")
def list_questions(pid: str, status: str = "open", limit: int = 50, o=Depends(current_owner), s=Depends(db)):
    p = s.get(Persona, pid)
    if not p or p.owner_id != o.id: raise HTTPException(404, "not found")
    try: limit = max(1, min(int(limit), 200))
    except (TypeError, ValueError): limit = 50
    wanted = (status or "open").strip().lower()
    rows = list(s.scalars(select(UnansweredQuestion).where(UnansweredQuestion.persona_id == p.id)
                          .order_by(UnansweredQuestion.last_asked_at.desc()).limit(500)))
    counts = {"open": 0, "answered": 0, "dismissed": 0}
    for r in rows: counts[r.status] = counts.get(r.status, 0) + 1
    picked = [r for r in rows if wanted in ("", "all") or r.status == wanted][:limit]
    return {"questions": [{"id": r.id, "text": r.text, "language": r.language, "status": r.status,
                           "asked_count": r.asked_count, "conversation_id": r.conversation_id,
                           "created_at": r.created_at.isoformat() + "Z",
                           "last_asked_at": r.last_asked_at.isoformat() + "Z"} for r in picked],
            "counts": counts}

# ---------------- gaps: what the page could not answer ----------------
# A question a visitor asked and the persona refused is the cheapest thing to fix, because the
# owner already knows the answer. One click drafts it from what the page already says, the owner
# edits, and saving it turns the question into a knowledge note the persona can use next time.

class GapAnswerIn(BaseModel):
    answer: str

def _gap_or_404(s, pid: str, qid: str) -> UnansweredQuestion:
    q = s.get(UnansweredQuestion, qid)
    if not q or q.persona_id != pid: raise HTTPException(404, "question not found")
    return q

@app.post("/api/personas/{pid}/gaps/{qid}/draft")
async def gap_draft(pid: str, qid: str, o=Depends(current_owner), s=Depends(db)):
    p = owned(s, pid, o); q = _gap_or_404(s, p.id, qid)
    chunks = list(s.scalars(select(Chunk).where(Chunk.persona_id == p.id)))
    notes = "\n".join(f"<k>{c.text}</k>" for _, c in rag.search(chunks, q.text)) or "(no matching notes)"
    msgs = [{"role": "system", "content": (
        "You draft one short answer that the owner will edit before it is published. "
        "Use ONLY the profile and notes given. Never invent a fact, a number, a date or a commitment. "
        "Where a fact is missing, write the sentence with a bracketed placeholder such as "
        "[your notice period] instead of guessing. Two sentences at most, first person, plain language, "
        "no preamble and no quotation marks.")},
        {"role": "user", "content": f"Owner: {p.name} — {p.headline}\nBio: {p.bio}\nRates: {p.rates}\nNotes:\n{notes}\n\nVisitor asked: {q.text}"}]
    try:
        m, _provider = await llm.complete(msgs)
        draft = tidy((m.get("content") or "").strip())
    except Exception:
        log.warning("gap draft failed", exc_info=True)
        raise HTTPException(502, "The draft could not be written just now. You can still write the answer yourself.")
    if not draft: raise HTTPException(502, "The draft came back empty. Write the answer yourself.")
    return {"draft": draft, "needs_filling": "[" in draft}

@app.post("/api/personas/{pid}/gaps/{qid}/answer")
def gap_answer(pid: str, qid: str, b: GapAnswerIn, o=Depends(current_owner), s=Depends(db)):
    p = owned(s, pid, o); q = _gap_or_404(s, p.id, qid)
    answer = " ".join((b.answer or "").split())[:2000]
    if len(answer) < 2: raise HTTPException(422, "Write the answer first.")
    if "[" in answer and "]" in answer:
        raise HTTPException(422, "There is still a placeholder in brackets. Fill it in or remove it.")
    source = f"gap:{q.id}"
    for old in s.scalars(select(Chunk).where(Chunk.persona_id == p.id, Chunk.source == source)): s.delete(old)
    text = f"Q: {q.text} A: {answer}"
    s.add(Chunk(persona_id=p.id, source=source, text=text, embedding=json.dumps(rag.embed_many([text])[0])))
    q.status = "answered"; s.commit()
    return {"saved": True, "status": q.status, "source": source}

@app.post("/api/personas/{pid}/gaps/{qid}/dismiss")
def gap_dismiss(pid: str, qid: str, o=Depends(current_owner), s=Depends(db)):
    p = owned(s, pid, o); q = _gap_or_404(s, p.id, qid)
    q.status = "dismissed"; s.commit()
    return {"status": q.status}

class DirectBook(BaseModel):
    start: str; name: str = ""; email: str = ""; topic: str = ""; conversation_id: str = ""

@app.get("/api/p/{handle}/slots")
def public_slots(handle: str, days: int = 14, s=Depends(db)):
    p = s.scalar(select(Persona).where(Persona.handle == handle))
    if not p or not p.published: raise HTTPException(404, "not found")
    owner = s.get(Owner, p.owner_id); cal = calendar_svc.for_owner(owner, s); rules = calendar_svc.rules_of(p)
    bookings = list(s.scalars(select(Booking).where(Booking.persona_id == p.id, Booking.status != "cancelled")))
    try: days = max(1, min(int(days), 370))
    except (TypeError, ValueError): days = 14
    slots = calendar_svc.generate(rules, calendar_svc.all_busy(cal, bookings, days), days=days, limit=500, per_day=8)
    slots = calendar_svc.cap_by_day(slots, rules, bookings)
    return {"minutes": int(rules["duration"]), "daily": int(rules.get("daily") or 0),
            "slots": [{"start": x["start"], "label": calendar_svc.label(dt.datetime.fromisoformat(x["start"]))} for x in slots]}

@app.post("/api/p/{handle}/book")
def public_book(handle: str, b: DirectBook, background: BackgroundTasks, s=Depends(db)):
    p = s.scalar(select(Persona).where(Persona.handle == handle))
    if not p or not p.published: raise HTTPException(404, "not found")
    context = None
    if b.conversation_id:
        context = s.get(Conversation, b.conversation_id)
        if not context or context.persona_id != p.id: context = None
    known = booking_context(s, context) if context else {"name": "", "email": ""}
    name, email = (b.name.strip() or known["name"])[:60], (b.email.strip() or known["email"])[:120]
    if not name or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email): raise HTTPException(422, "Add your name and a valid email.")
    owner = s.get(Owner, p.owner_id); cal = calendar_svc.for_owner(owner, s); rules = calendar_svc.rules_of(p); dur = int(rules["duration"])
    bookings = list(s.scalars(select(Booking).where(Booking.persona_id == p.id, Booking.status != "cancelled")))
    start = b.start[:16] if isinstance(b.start, str) else ""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", start): raise HTTPException(422, "Choose a valid time slot.")
    if s.scalar(select(Booking).where(Booking.persona_id == p.id, Booking.start == start, Booking.status != "cancelled")):
        raise HTTPException(409, "That time was just taken. Pick another.")
    if calendar_svc.day_is_full(rules, bookings, start):
        _cap = int(rules["daily"])
        raise HTTPException(409, f"That day already has {_cap} meeting{'' if _cap == 1 else 's'} booked. Pick another day.")
    if not calendar_svc.is_valid(rules, calendar_svc.all_busy(cal, bookings, 30), start): raise HTTPException(409, "That time was just taken. Pick another.")
    topic = " ".join(b.topic.split())[:400]   # the pre-call form: what they want to talk about
    try: ev = calendar_svc.book_safe(cal, start, dur, f"{topic or 'Meeting'} with {name}", email)
    except Exception as e:
        # Which failure it is decides what the owner has to do about it, so it is logged with
        # Google's own words and returned as a small reason code. No token or email goes out.
        detail = ""
        response = getattr(e, "response", None)
        if response is not None:
            try: detail = (response.text or "")[:600]
            except Exception: detail = ""
        log.warning("calendar booking failed: %s status=%s body=%s", type(e).__name__,
                    getattr(response, "status_code", ""), detail)
        # Temporary: the exact Google sentence, so the failure can be diagnosed from outside the
        # Render log. Removed again as soon as the cause is known; it carries no token or address.
        short = ""
        try:
            short = (json.loads(detail).get("error", {}) or {}).get("message", "") if detail else ""
        except Exception:
            short = ""
        short = " ".join((short or detail or type(e).__name__).split())[:200]
        raise HTTPException(502, "The calendar could not confirm this booking. Please try again.",
                            headers={"X-Calendar-Reason": calendar_svc.classify(e), "X-Calendar-Detail": short})
    st = dt.datetime.fromisoformat(start)
    booking = Booking(persona_id=p.id, conversation_id=b.conversation_id or "direct", guest_name=name, guest_email=email, start=start,
                      end=(st + dt.timedelta(minutes=dur)).isoformat()[:16], topic=topic, calendar_event_id=ev,
                      cancel_token=secrets.token_urlsafe(18))
    s.add(booking)
    s.add(Lead(persona_id=p.id, conversation_id=b.conversation_id or "direct", name=name, contact=email, intent=topic or "Booked a meeting"))
    s.commit()
    # Sent after the response so a slow mail provider never delays a visitor's confirmation.
    background.add_task(_mail, notify.booking_arrived, owner.id, p.name, name, email, calendar_svc.label(st), topic,
                        not str(ev).startswith("mock-"))
    # The visitor's own copy, carrying the /b/<token> link that is their only way back in.
    background.add_task(_mail, notify.guest_confirmation, owner.id, p.name, name, email, calendar_svc.label(st), topic,
                        f"{config.WEB_ORIGIN}/b/{booking.cancel_token}", getattr(cal, "meet_link", "") or "")
    # "On the calendar" is only true when a real Google event exists. With no connected calendar the
    # booking lives in StandIn alone, and the visitor is told that instead of being told it is booked
    # on a calendar that never saw it.
    return {"booked": True, "label": calendar_svc.label(st), "minutes": dur, "meet": getattr(cal, "meet_link", ""),
            "on_calendar": not str(ev).startswith("mock-"), "cancel_token": booking.cancel_token}

# ---------------- a booking the visitor can manage ----------------
# The token is the visitor's only credential. It is unguessable, it is not the booking id, and it
# grants exactly three things: see this booking, cancel it, move it.

def booking_minutes(b) -> int:
    try: return max(1, int((dt.datetime.fromisoformat(b.end) - dt.datetime.fromisoformat(b.start)).total_seconds() // 60))
    except (TypeError, ValueError): return 30

def booking_public(b, p) -> dict:
    try: label = calendar_svc.label(dt.datetime.fromisoformat(b.start))
    except (TypeError, ValueError): label = b.start
    return {"token": b.cancel_token, "start": b.start, "label": label, "minutes": booking_minutes(b),
            "topic": b.topic, "status": b.status or "confirmed",
            "owner": (p.name or "").split(" ")[0] if p else "", "handle": p.handle if p else "",
            "on_calendar": not str(b.calendar_event_id or "").startswith("mock-")}

def _booking_or_404(token: str, s) -> Booking:
    b = s.scalar(select(Booking).where(Booking.cancel_token == token)) if token else None
    if not b or not b.cancel_token: raise HTTPException(404, "This booking link is not valid.")
    return b

def _live_bookings(s, pid, exclude_id=""):
    rows = list(s.scalars(select(Booking).where(Booking.persona_id == pid, Booking.status != "cancelled")))
    return [x for x in rows if x.id != exclude_id]

class RescheduleIn(BaseModel):
    start: str

@app.get("/api/bookings/{token}")
def booking_get(token: str, s=Depends(db)):
    b = _booking_or_404(token, s); p = s.get(Persona, b.persona_id)
    out = booking_public(b, p)
    if out["status"] == "confirmed" and p and p.published:
        owner = s.get(Owner, p.owner_id); cal = calendar_svc.for_owner(owner, s); rules = calendar_svc.rules_of(p)
        live = _live_bookings(s, p.id, b.id)
        slots = calendar_svc.generate(rules, calendar_svc.all_busy(cal, live, 14), days=14, limit=60, per_day=6)
        slots = calendar_svc.cap_by_day(slots, rules, live)
        # The booking's own time is not an alternative to itself, so it never appears in the list.
        out["slots"] = [{"start": x["start"], "label": x["label"]} for x in slots if x["start"] != b.start]
    return out

@app.post("/api/bookings/{token}/cancel")
def booking_cancel(token: str, s=Depends(db)):
    b = _booking_or_404(token, s); p = s.get(Persona, b.persona_id)
    if (b.status or "confirmed") == "cancelled": return booking_public(b, p) | {"already": True, "calendar_removed": True}
    owner = s.get(Owner, p.owner_id) if p else None
    cal = calendar_svc.for_owner(owner, s) if owner else calendar_svc.MockCalendar()
    removed = True
    try: cal.cancel(b.calendar_event_id)
    except Exception as e:  # the calendar may be unreachable; the booking still has to be cancelled here
        removed = False
        if hasattr(cal, "mark"): cal.mark(calendar_svc.classify(e))
        log.warning("calendar cancel failed: %s", type(e).__name__)
    b.status = "cancelled"; b.cancelled_at = now(); s.commit()
    return booking_public(b, p) | {"already": False, "calendar_removed": removed}

@app.post("/api/bookings/{token}/reschedule")
def booking_reschedule(token: str, body: RescheduleIn, s=Depends(db)):
    b = _booking_or_404(token, s); p = s.get(Persona, b.persona_id)
    if (b.status or "confirmed") == "cancelled": raise HTTPException(409, "This booking was cancelled.")
    start = body.start[:16] if isinstance(body.start, str) else ""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", start): raise HTTPException(422, "Choose a valid time slot.")
    if start == b.start: return booking_public(b, p) | {"moved_from": ""}
    owner = s.get(Owner, p.owner_id); cal = calendar_svc.for_owner(owner, s); rules = calendar_svc.rules_of(p); dur = booking_minutes(b)
    if s.scalar(select(Booking).where(Booking.persona_id == p.id, Booking.start == start, Booking.status != "cancelled", Booking.id != b.id)):
        raise HTTPException(409, "That time was just taken. Pick another.")
    if not calendar_svc.is_valid(rules, calendar_svc.all_busy(cal, _live_bookings(s, p.id, b.id), 30), start):
        raise HTTPException(409, "That time is outside availability or already taken.")
    old = b.start
    try: cal.move(b.calendar_event_id, start, dur)
    except Exception:
        raise HTTPException(502, "The calendar could not move this booking. Please try again.")
    st = dt.datetime.fromisoformat(start)
    b.rescheduled_from = old; b.start = start; b.end = (st + dt.timedelta(minutes=dur)).isoformat()[:16]; s.commit()
    try: moved_from = calendar_svc.label(dt.datetime.fromisoformat(old))
    except (TypeError, ValueError): moved_from = old
    return booking_public(b, p) | {"moved_from": moved_from}

@app.post("/api/personas/{pid}/bookings/{bid}/cancel")
def owner_booking_cancel(pid: str, bid: str, o=Depends(current_owner), s=Depends(db)):
    p = owned(s, pid, o)
    b = s.get(Booking, bid)
    if not b or b.persona_id != pid: raise HTTPException(404, "booking not found")
    if (b.status or "confirmed") == "cancelled": return row(b)
    owner = s.get(Owner, p.owner_id); cal = calendar_svc.for_owner(owner, s)
    removed = True
    try: cal.cancel(b.calendar_event_id)
    except Exception as e:
        removed = False
        if hasattr(cal, "mark"): cal.mark(calendar_svc.classify(e))
        log.warning("calendar cancel failed (owner): %s", type(e).__name__)
    b.status = "cancelled"; b.cancelled_at = now(); s.commit()
    return row(b) | {"calendar_removed": removed}

LANG_NAMES = {"hinglish": "Hinglish: Hindi and English mixed, written ONLY in Latin script (e.g. \"Haan, main free hoon, kal 10 baje call kar lete hain\"). Never Devanagari, never pure English",
              "hi-IN": "Hindi in Devanagari script", "ta-IN": "Tamil", "te-IN": "Telugu",
              "kn-IN": "Kannada", "bn-IN": "Bengali", "mr-IN": "Marathi", "gu-IN": "Gujarati", "ml-IN": "Malayalam", "en-IN": "English"}

# The phrases that mean "I could not answer that". They live next to the prompt instruction that
# produces them, and the server decides the flag: a page that guesses from wording stops working
# silently the moment the prompt is reworded.
UNANSWERED_MARKERS = (
    "i do not know", "i don't know", "i do not have that", "i don't have that",
    "i cannot answer that", "i can't answer that",
    "i have no information", "i do not have information", "i don't have information",
    "\u092e\u0941\u091d\u0947 \u0928\u0939\u0940\u0902 \u092a\u0924\u093e", "\u091c\u093e\u0928\u0915\u093e\u0930\u0940 \u0928\u0939\u0940\u0902 \u0939\u0948",
    "pata nahi", "nahi pata", "jaankari nahi",
)

def is_unanswered(reply: str, tools=None) -> bool:
    """True when the reply is a refusal rather than an answer.

    The reply decides, not the tool list: a stray availability check does not turn "I do not know
    that yet" into an answer. A reply that answered something and then hedged is not a gap either,
    and tidy() drops the stray hedge before this runs. An off-topic sentence is not a gap in the
    profile, so it is not on the marker list.
    """
    low = (reply or "").lower().strip()
    if not any(marker in low for marker in UNANSWERED_MARKERS): return False
    rest = low
    for marker in UNANSWERED_MARKERS: rest = rest.replace(marker, " ")
    rest = re.sub(r"[^0-9a-z\u0900-\u0dff]+", " ", rest).strip()
    return len(rest) < 40

def sources_with_use(ctx, answer: str, limit: int = 2):
    """Which retrieved chunks the answer actually leaned on.

    Retrieval fetches more than an answer uses, so a source list built from the fetch credits
    sources the reply never touched. A chunk counts as used only when the answer's own distinctive
    words appear in it; at most `limit` are marked, and the rest are reported as fetched but unused.
    Only ids and a boolean leave the server: the chunks are document text and the page is public.
    """
    words = lambda t: {w for w in re.findall(r"[A-Za-z][A-Za-z-]{4,}", (t or "").lower())}
    asked = words(answer)
    scored = []
    for score, chunk in ctx:
        shared = asked & words(getattr(chunk, "text", ""))
        # Two shared words is the normal bar. One is enough when that word is long enough to be
        # distinctive ("university", "internship"), because a short answer like "I study at KIIT
        # University." can only share one, and a source line that never fires is worse than none.
        if len(shared) >= 2 or any(len(w) >= 8 for w in shared): scored.append((len(shared), chunk.id))
    used = {cid for _, cid in sorted(scored, reverse=True)[:limit]}
    return [{"id": c.source, "used": c.id in used} for _, c in ctx]

def voice_rules():
    """Rules the spoken path needs and the typed path does not.

    Speech recognition mangles short confirmations and email addresses, and a model that narrates
    an action it never took is worse on camera than one that asks for the detail it needs.
    """
    return (
        "\nVOICE RULES, they override anything above that contradicts them:\n"
        "1. Never say an action happened unless a tool result in THIS turn confirms it. If you did "
        "not call book_meeting and see it succeed, you may not say 'book kar deta hoon', 'booked', "
        "'note kar liya', 'confirm hai' or anything similar. Instead say in one sentence what you "
        "still need.\n"
        "2. Never book from an email address you heard in speech. Spoken addresses arrive wrong. "
        "Ask the caller to type the email in the chat box, or read it back letter by letter and "
        "wait for a yes. A booking with a wrong address is worse than no booking.\n"
        "3. Never repeat a name you heard in speech unless you are sure of it. If it came back odd, "
        "ask for it again instead of using it.\n"
        "4. If the caller agrees to a slot you offered and you already have the name and the email, "
        "call book_meeting in this same turn. Do not ask again for what you already have.\n"
    )


def system_prompt(p, ctx, lang, voice_mode):
    k = "\n".join(f"<k>{c.text}</k>" for _, c in ctx) or "(no matching notes)"
    faqs = json.loads(p.faqs or "[]")
    links = json.loads(p.links or "[]")
    faq_text = "\n".join(f"Q: {f.get('q', '')} A: {f.get('a', '')}" for f in faqs if f.get('q') or f.get('a')) or "(none)"
    link_text = ", ".join(f"{l.get('label') or 'Website'}: {l.get('url')}" for l in links if l.get('url')) or "(none)"
    return f"""You are StandIn, the AI persona of {p.name} ({p.headline}). Speak in first person as {p.name}. Tone: {p.tone}.
Profile: {p.headline}. {p.bio} {("Rates: " + p.rates) if p.rates else ""}
Answer ONLY from the profile and knowledge below. Never invent prices, dates or facts. If the answer is not there, say exactly this sentence and nothing else: "I do not know that yet." Then stop: no call offer, no follow-up question, no offer to pass a message. A question about his workplace, his manager, his colleagues, his salary or his plans is a knowledge gap like any other, so it gets that exact sentence. The off-topic sentence below is only for questions with nothing to do with him at all, such as the weather or the news. The page already offers the visitor its own next step, so a second ask from you competes with it.
Offer a discovery call only when the visitor asks about availability, price, timelines or a project. Never end an answer with a call offer after you could not answer, and never offer one on a question that is not about {p.name}'s work.
If a question is not about {p.name}'s work at all, say plainly in one sentence that it is not something you cover, and do not treat it as a gap in the profile. Only say you do not know something when the question was about the work and the profile does not cover it.
Reply in the caller's language: {LANG_NAMES.get(lang, lang)}. {"Open with a short clause, about six words, that answers the question directly, then at most one more short sentence with the detail. No preamble, no restating the question, and never open with a bare yes or no: the first clause carries the answer. The audio starts on that first sentence, so a long warm-up costs the caller a silent wait." if voice_mode else "Keep replies short and clear."}
No emojis, no markdown, no bullet lists, plain sentences. When you mention a link, copy the stored URL character for character: never shorten it, never drop a path, and never say a link you were not given. When offering times, name at most three, and copy each slot's 'say' text from check_availability exactly. Use tools to check availability, book meetings and capture leads. Today is {dt.datetime.now(calendar_svc.IST).strftime('%A %d %B %Y')} (IST).{voice_rules() if voice_mode else ""}
Profile FAQs:
{faq_text}
Profile links:
{link_text}
Knowledge:
{k}"""

MEET_WORDS = ("meet", "meeting", "call", "slot", "available", "availability", "book", "schedule",
              "milna", "milte", "baat", "time hai", "free", "kal", "aaj", "parso", "shaam", "subah", "baje",
              "kab", "samay", "vaqt", "appointment", "mil sakte", "free ho", "khali", "slot hai", "reschedule")

# A reply may only name a time, a slot or a day when check_availability answered in the same turn.
# This pattern is deliberately broad: a false positive costs one "let me check", a false negative
# puts an invented appointment in front of a caller.
TIME_CLAIM = re.compile(
    r"(\d{1,2}([:.]\d{2})?\s*(am|pm|baje|बजे|o'?clock))"
    r"|(\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|today|tonight)\b)"
    r"|(\b(somvar|mangalvar|budhvar|guruvar|shukravar|shanivar|ravivar|kal|aaj|parso)\b)"
    r"|(\b(सोमवार|मंगलवार|बुधवार|गुरुवार|शुक्रवार|शनिवार|रविवार|कल|आज|परसों)\b)",
    re.I)

CHECK_FIRST = {
    "hinglish": "Ek second, pehle calendar check kar leta hoon.",
    "hi-IN": "एक सेकंड, पहले कैलेंडर देख लेता हूँ।",
    "en-IN": "Let me check the calendar first.",
    "ta-IN": "ஒரு நிமிடம், காலெண்டரைப் பார்க்கிறேன்.",
    "te-IN": "ఒక్క క్షణం, క్యాలెండర్ చూస్తున్నాను.",
    "kn-IN": "ಒಂದು ಕ್ಷಣ, ಕ್ಯಾಲೆಂಡರ್ ನೋಡುತ್ತಿದ್ದೇನೆ.",
    "bn-IN": "এক সেকেন্ড, ক্যালেন্ডার দেখছি।",
}


def no_unchecked_calendar_facts(reply: str, tools, language: str) -> str:
    """Never let a reply state a calendar fact the turn did not look up.

    The models do invent "I have a free 30-minute slot on Monday at 12:15" without calling the
    calendar. On the spoken path there is no chance to correct it, so a reply that names a day or
    a time with no check_availability behind it is replaced by a sentence that says it is checking.
    """
    if not reply or any(t.get("name") in ("check_availability", "book_meeting") for t in (tools or [])):
        return reply
    if not TIME_CLAIM.search(reply):
        return reply
    return CHECK_FIRST.get(language, CHECK_FIRST["en-IN"])

def wants_meeting(text: str) -> bool:
    """A visitor asking about time or a call should reach the calendar tools rather than a guess.
    Small models sometimes answer from the profile instead of calling check_availability."""
    low = (text or "").lower()
    return any(w in low for w in MEET_WORDS)

def booking_context(s, conv):
    """Extract reversible booking context from the active conversation."""
    email = ""
    name = conv.visitor_name if conv.visitor_name not in ("", "Visitor", "Voice caller") else ""
    for m in conv.messages:
        text = m.text or ""
        hit = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text)
        if hit: email = hit.group(0)
        if not name:
            hit = re.search(r"(?:my name is|i am|i'm|this is|mera naam|main)\s+([A-Z][A-Za-z.'-]{1,30})", text, re.I)
            if hit and hit.group(1).lower() not in {"not", "a", "an", "the", "raha", "bol", "here", "calling"}:
                name = hit.group(1).strip(" .")[:60]
    return {"name": name, "email": email}

# Speculative availability: while the visitor is still talking, a booking-sounding partial
# transcript warms the calendar so the tool call is already answered when the model asks.
# Reads only, never a booking; book_meeting re-validates the slot against live bookings, so a
# stale suggestion can only be refused, never wrongly confirmed.
_SLOT_CACHE = {}
_SLOT_TTL = 20.0

def _cached_slots(pid):
    hit = _SLOT_CACHE.get(pid)
    if hit and (time.time() - hit[0]) < _SLOT_TTL: return hit[1]
    return None

async def prefetch_slots(pid):
    if _cached_slots(pid) is not None: return
    s = SessionLocal()
    try:
        p = s.get(Persona, pid)
        if not p: return
        rules = calendar_svc.rules_of(p); owner = s.get(Owner, p.owner_id)
        cal = calendar_svc.for_owner(owner, s)
        bookings = list(s.scalars(select(Booking).where(Booking.persona_id == p.id, Booking.status != "cancelled")))
        s.commit()
        slots = calendar_svc.generate(rules, calendar_svc.all_busy(cal, bookings, 7), days=7, limit=200, per_day=8)
        _SLOT_CACHE[pid] = (time.time(), slots)
    except Exception as e:
        log.warning("speculative availability failed: %s", type(e).__name__)
    finally:
        s.close()

async def run_tool(s, p, conv, name, args, spoken="", utterance=""):
    owner = s.get(Owner, p.owner_id); cal = calendar_svc.for_owner(owner, s)
    rules = calendar_svc.rules_of(p); dur = int(rules["duration"])
    bookings = list(s.scalars(select(Booking).where(Booking.persona_id == p.id, Booking.status != "cancelled")))
    # Do not hold a database connection while checking or writing to Google Calendar.
    s.commit()
    if name == "check_availability":
        try: days = max(0, min(int(args.get("days") or 7), 30))
        except (TypeError, ValueError): days = 7
        # "kal" or "tomorrow" in the caller's own words means the window must reach tomorrow.
        # Without this a one-day window answers about today and the reply says there is nothing
        # free tomorrow while the calendar is wide open.
        low = (utterance or "").lower()
        if any(w in low for w in ("kal", "tomorrow", "parso")) and days < 2:
            days = 2
        requested_date = str(args.get("date") or "")[:10]
        tod = str(args.get("time_of_day") or "").lower()
        slots = _cached_slots(p.id) if days <= 7 and not tod else None
        if slots is None:
            # A time-of-day filter is applied after generation, so a per-day cap of 8 would leave
            # no evening slot to find on any day. Generate the day in full when one is asked for.
            slots = calendar_svc.generate(rules, calendar_svc.all_busy(cal, bookings, days), days=days,
                                          limit=400, per_day=40 if tod else 8)
        else:
            slots = list(slots)
        if requested_date:
            slots = [x for x in slots if x["start"].startswith(requested_date)]
        if tod:
            bounds = (5, 12) if "morning" in tod else (12, 17) if "afternoon" in tod else (17, 22) if "evening" in tod else None
            if bounds: slots = [x for x in slots if bounds[0] <= int(x["start"][11:13]) < bounds[1]]
        slots = slots[:8]
        lang = conv.language or "en-IN"
        for x in slots: x["say"] = calendar_svc.local_label(dt.datetime.fromisoformat(x["start"]), lang)
        return {"slots": [{"start": x["start"], "say": x["say"]} for x in slots], "meeting_minutes": dur,
                "note": "When naming a slot, copy its 'say' text exactly, character for character. Do not translate, reorder or recompute days, dates or times." if slots else "No free slots in that range."}
    if name == "book_meeting":
        context = booking_context(s, conv)
        guest_name = str(args.get("guest_name") or context["name"]).strip()[:60]
        guest_email = str(args.get("guest_email") or context["email"]).strip()[:160]
        if not guest_name or not guest_email:
            missing = "name" if not guest_name else "email address"
            return {"booked": False, "booking_status": "needs_details", "missing": missing,
                    "message": f"I need your {missing} before I can book this."}
        # A spoken email arrives mangled often enough that it must never reach a booking. If the
        # address the model wants to use is one it heard in this turn's speech, refuse and ask for
        # the typed address instead: a booking at a wrong address is worse than no booking.
        if spoken and guest_email.lower().replace(" ", "") in spoken.lower().replace(" ", ""):
            typed = booking_context(s, conv)["email"]
            if not typed or typed.lower().replace(" ", "") in spoken.lower().replace(" ", ""):
                return {"booked": False, "booking_status": "needs_details", "missing": "typed email address",
                        "message": ("Spoken email addresses come through wrong, so I will not book against "
                                    "that one. Type the email in the chat box and I will confirm the slot.")}
        start = str(args.get("start") or "")[:16]
        if not re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$", start):
            return {"booked": False, "booking_status": "needs_slot", "message": "Please select one of the available slots."}
        duplicate = s.scalar(select(Booking).where(Booking.persona_id == p.id, Booking.start == start, Booking.status != "cancelled"))
        if duplicate:
            return {"booked": False, "booking_status": "conflict", "error": "That slot has already been booked. Please choose another available slot."}
        if calendar_svc.day_is_full(rules, bookings, start):
            alt = calendar_svc.cap_by_day(calendar_svc.generate(rules, calendar_svc.all_busy(cal, bookings, 7), limit=8), rules, bookings)[:4]
            return {"booked": False, "booking_status": "conflict",
                    "error": f"That day already has {int(rules['daily'])} meeting{'' if int(rules['daily']) == 1 else 's'} booked.", "alternatives": alt}
        if not calendar_svc.is_valid(rules, calendar_svc.all_busy(cal, bookings, 30), start):
            alt = calendar_svc.cap_by_day(calendar_svc.generate(rules, calendar_svc.all_busy(cal, bookings, 7), limit=8), rules, bookings)[:4]
            return {"booked": False, "booking_status": "conflict", "error": "That time is outside availability or already taken.", "alternatives": alt}
        try:
            ev = calendar_svc.book_safe(cal, start, dur, f"{args.get('topic') or 'Meeting'} with {guest_name}", guest_email)
        except Exception as e:
            log.warning("calendar booking failed: %s", type(e).__name__)
            return {"booked": False, "booking_status": "calendar_error", "error": "The calendar could not confirm that booking. Please choose another slot or try again."}
        st = dt.datetime.fromisoformat(start)
        booking = Booking(persona_id=p.id, conversation_id=conv.id, guest_name=guest_name, guest_email=guest_email,
                          start=start, end=(st + dt.timedelta(minutes=dur)).isoformat()[:16], topic=args.get("topic", ""),
                          calendar_event_id=ev, cancel_token=secrets.token_urlsafe(18))
        s.add(booking)
        if conv.visitor_name in ("", "Visitor", "Voice caller") and guest_name: conv.visitor_name = guest_name
        if not s.scalar(select(Lead).where(Lead.conversation_id == conv.id)):  # a booking is always a lead
            s.add(Lead(persona_id=p.id, conversation_id=conv.id, name=guest_name, contact=guest_email, intent=args.get("topic") or "Booked a meeting"))
        s.commit()
        threading.Thread(target=_mail, args=(notify.guest_confirmation, p.owner_id, p.name, guest_name, guest_email,
                        st.strftime("%a %d %b, %I:%M %p IST"), args.get("topic", ""),
                        f"{config.WEB_ORIGIN}/b/{booking.cancel_token}", getattr(cal, "meet_link", "") or ""),
                        daemon=True).start()
        return {"booked": True, "booking_status": "confirmed", "label": st.strftime("%a %d %b, %I:%M %p IST"), "minutes": dur,
                             "timezone": "Asia/Kolkata", "calendar_event_id": ev, "on_calendar": not str(ev).startswith("mock-"),
                             "cancel_token": booking.cancel_token}
    if name == "capture_lead":
        s.add(Lead(persona_id=p.id, conversation_id=conv.id, name=args.get("name", ""), contact=args.get("contact", ""), intent=args.get("intent", "")))
        if owner: notify.lead_arrived(owner.id, p.name, str(args.get("name", "")), str(args.get("contact", "")), str(args.get("intent", "")))
        if conv.visitor_name in ("", "Visitor", "Voice caller") and args.get("name"): conv.visitor_name = args["name"][:60]
        s.commit()
        return {"saved": True}
    return {"error": "unknown tool"}

def _guest_mail(*args) -> None:
    """Fire the visitor's confirmation and never let it break the tool that booked."""
    try: notify.guest_confirmation(*args)
    except Exception: log.warning("guest confirmation failed", exc_info=True)

def _mail(fn, *args) -> None:
    """Send a mail and never let it reach the visitor as a failed booking.

    The booking is the product; the mail is a courtesy. A send that raises is logged, retried once,
    and then dropped, because the alternative is telling someone their booking failed when the
    calendar had already accepted it.
    """
    for attempt in (1, 2):
        try:
            fn(*args); return
        except Exception:
            log.warning("mail attempt %s failed", attempt, exc_info=True)
            time.sleep(1)


def repair_slots(text: str, tools) -> str:
    """The LLM is told to copy each slot's 'say' string, but small models still mangle words
    (seen: Tamil 'நவம்பர்' -> 'நாள்பர்'). Find near-copies that keep the same date number and time
    and swap in the exact string, so the caller always hears the tool's day+date+time."""
    import difflib
    says = [x["say"] for t in tools or [] if t.get("name") == "check_availability" for x in (t.get("result") or {}).get("slots", [])]
    for say in says:
        if say in text: continue
        nums = re.findall(r"\d+(?::\d+)?", say)
        for n in range(len(say) + 4, len(say) - 5, -1):
            best = None
            for i in range(0, max(0, len(text) - n) + 1):
                w = text[i:i + n]
                if re.findall(r"\d+(?::\d+)?", w) != nums: continue
                r = difflib.SequenceMatcher(None, w, say).ratio()
                if r >= 0.8 and (not best or r > best[0]): best = (r, i)
            if best: text = text[:best[1]] + say + text[best[1] + n:]; break
    return text

def plain(t: str) -> str:
    """Strip markdown so replies read as plain sentences in chat and TTS."""
    t = re.sub(r"\*\*|__|`|^#+\s*", "", t or "", flags=re.M)
    t = re.sub(r"(?<![.!?:;,])[ \t]*\n+[ \t]*(?=\S)", "; ", t.strip())  # line-per-item lists become one sentence
    t = re.sub(r"\n+", " ", t)
    t = re.sub(r"\s*(?:^|\s)[-*\u2022]\s+(?=[A-Z0-9])", lambda m: "; " if m.start() else "", t)
    t = re.sub(r"\s{2,}", " ", t)
    t = re.sub(r"(?:;\s*){2,}", "; ", t)
    t = re.sub(r"(AM|PM|IST|\d);\s+(?=(?:Let|Tell|Which|Please|Pick|Reply|Just|Share)\b)", r"\1. ", t)  # list end, new sentence
    return re.sub(r":\s*;\s*", ": ", t).strip()

async def agent_reply(s, p, conv, text, voice_mode=False):
    history = [m for m in conv.messages if m.role in ("visitor", "persona", "owner")][-12:]
    chunks = list(s.scalars(select(Chunk).where(Chunk.persona_id == p.id)))
    ctx = rag.search(chunks, text)
    # The profile rows are always written into the prompt, whether or not retrieval surfaced them,
    # so they are candidates for "which source did this answer use" too. Without this the source
    # line stays silent on the most ordinary question of all, "what is his bio".
    seen = [c for _, c in ctx]
    profile = [(1.0, c) for c in chunks if (c.source or "").startswith("profile:") and c not in seen]
    # Do not hold a Neon connection while waiting on an external model. The
    # RAG read is complete; tool execution and the model call can acquire a
    # connection only when they actually need one.
    s.commit()
    msgs = [{"role": "system", "content": system_prompt(p, ctx, conv.language, voice_mode)}]
    msgs += [{"role": "user" if m.role == "visitor" else "assistant", "content": m.text} for m in history]
    msgs.append({"role": "user", "content": text})
    tools_used, provider = [], "mock"
    done_calls = set()
    for _ in range(4):
        m, provider = await llm.complete(msgs, llm.TOOLS, voice=voice_mode, force_tool=(not tools_used and wants_meeting(text)))
        calls = m.get("tool_calls") or []
        if not calls: return (m.get("content") or "").strip(), tools_used, provider, [c.source for _, c in ctx]
        msgs.append({"role": "assistant", "content": m.get("content"), "tool_calls": calls})
        for c in calls:
            args = json.loads(c["function"].get("arguments") or "{}")
            # The same tool with the same arguments twice in one turn is a loop, not new work: it
            # stacks identical chips in the UI and it is what stops a caller who just agreed from
            # ever reaching book_meeting. Feed the result back and push the model to act on it.
            key = (c["function"]["name"], json.dumps(args, sort_keys=True))
            if key in done_calls:
                msgs.append({"role": "system", "content": (
                    f"You already called {c['function']['name']} with these exact arguments in this turn and its "
                    "result is above. Do not call it again. If the caller agreed to a slot you offered, call "
                    "book_meeting with that slot's exact 'start' value from the result. Otherwise answer now in "
                    "one short spoken sentence from the result you already have.")})
                continue
            done_calls.add(key)
            res = await run_tool(s, p, conv, c["function"]["name"], args, spoken=text if voice_mode else "", utterance=text)
            tools_used.append({"name": c["function"]["name"], "args": args, "result": res})
            if c["function"]["name"] == "book_meeting":
                if res.get("booked"):
                    return (f"Your meeting is confirmed for {res['label']} ({res.get('timezone', 'Asia/Kolkata')}).", tools_used, provider, [c.source for _, c in ctx])
                if res.get("booking_status") in {"needs_details", "needs_slot", "calendar_error", "conflict"}:
                    return (res.get("message") or res.get("error") or "I could not confirm that slot. Please choose another available time.", tools_used, provider, [c.source for _, c in ctx])
            msgs.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(res)})
            if voice_mode:
                # Answer straight away from the tool result instead of deliberating over it.
                msgs.append({"role": "system", "content": "Answer now in one short spoken sentence, using the tool result above. Do not explain or offer options unless the caller asked for them."})
    return "Let me get back to you on that.", tools_used, provider, []

def get_conv(s, p, cid, visitor_name, channel):
    conv = s.get(Conversation, cid) if cid else None
    if not conv or conv.persona_id != p.id:
        conv = Conversation(persona_id=p.id, visitor_name=visitor_name or "Visitor", channel=channel)
        s.add(conv)
        # Assign the id without an extra round-trip. The visitor message and
        # conversation row are committed together in handle_turn().
        s.flush()
    return conv

HINGLISH = set("""kya hai hain aap aapka aapki apka tum tera mera meri mujhe hum kitna kitne kaise kaisa kab kahan kyun kaun
nahi nahin haan bhai yaar kar karo karna karte karta sakte sakta chahiye hoga hogi ho tha thi bata batao bolo dekho
acha accha theek thik matlab abhi kal aaj wala wali liye se ko ka ki ke mein bhi toh par lekin aur ya jaldi baat milte""".split())

def guess_lang(text):
    if re.search(r"[\u0B80-\u0BFF]", text): return "ta-IN"
    if re.search(r"[\u0C00-\u0C7F]", text): return "te-IN"
    if re.search(r"[\u0C80-\u0CFF]", text): return "kn-IN"
    if re.search(r"[\u0980-\u09FF]", text): return "bn-IN"
    if re.search(r"[\u0900-\u097F]", text): return "hi-IN"
    return "hinglish" if is_hinglish(text) else "en-IN"

def is_hinglish(text):
    w = re.findall(r"[a-z]+", text.lower())
    hits = sum(x in HINGLISH for x in w)
    return hits >= 2 or (hits == 1 and len(w) <= 4)

def matches_lang(reply, lang):
    if lang == "hinglish": return not re.search(r"[\u0900-\u097F]", reply) and is_hinglish(reply)
    if lang == "en-IN": return not re.search(r"[\u0900-\u0DFF]", reply) and not is_hinglish(reply)
    return guess_lang(reply) == lang

async def rewrite_lang(reply, lang):
    """Second pass when the model drifts from the caller's language (e.g. Hinglish in, English out)."""
    try:
        m, prov = await llm.complete([{"role": "system", "content": f"Rewrite the message in {LANG_NAMES[lang]}. Keep every fact, number, time and name exactly. Output only the rewritten message."},
                                  {"role": "user", "content": reply}], None)
        return (m.get("content") or "").strip() if prov != "mock" else None
    except Exception: return None

async def handle_turn(s, p, conv, text, voice_mode=False):
    turn_started = time.perf_counter()
    visitor_message = Message(conversation_id=conv.id, role="visitor", text=text); s.add(visitor_message); conv.updated_at = now(); s.commit()
    log.info("chat_stage=visitor_saved latency_ms=%s", round((time.perf_counter() - turn_started) * 1000))
    await hub.send(conv.id, {"type": "message", "id": visitor_message.id, "role": "visitor", "text": text})
    if conv.takeover:
        return None, [], "owner", []
    reply, tools, provider, sources = await agent_reply(s, p, conv, text, voice_mode)
    log.info("chat_stage=agent_reply latency_ms=%s provider=%s", round((time.perf_counter() - turn_started) * 1000), provider)
    reply = repair_slots(tidy(plain(reply), voice=voice_mode), tools)
    if voice_mode:
        reply = no_unchecked_calendar_facts(reply, tools, conv.language)
    if reply and conv.language in LANG_NAMES and not matches_lang(reply, conv.language):
        reply = repair_slots(tidy(plain(await rewrite_lang(reply, conv.language) or reply), voice=voice_mode), tools)
    persona_message = Message(conversation_id=conv.id, role="persona", text=reply, meta=json.dumps({"tools": tools, "provider": provider, "sources": sources})); s.add(persona_message)
    s.commit()
    log.info("chat_stage=response_saved latency_ms=%s", round((time.perf_counter() - turn_started) * 1000))
    await hub.send(conv.id, {"type": "message", "id": persona_message.id, "role": "persona", "text": reply, "tools": tools})
    # Summarization is dashboard metadata, not part of the visitor's response.
    # Run it after the response path so a second provider call cannot hold the
    # chat request open or make a normal greeting feel stalled.
    asyncio.create_task(refresh_conversation_summary(conv.id))
    return reply, tools, provider, sources

async def refresh_conversation_summary(conversation_id):
    """Refresh dashboard summary without delaying chat or voice responses."""
    summary_session = SessionLocal()
    try:
        conversation = summary_session.get(Conversation, conversation_id)
        if not conversation:
            return
        transcript = "\n".join(f"{m.role}: {m.text}" for m in conversation.messages)
    except Exception:
        summary_session.rollback()
        log.exception("conversation summary read failed")
        return
    finally:
        # Never hold a pool connection while waiting on an external model.
        summary_session.close()
    try:
        summary = await llm.summarize(transcript)
        save_session = SessionLocal()
        try:
            conversation = save_session.get(Conversation, conversation_id)
            if conversation:
                conversation.summary = summary
                save_session.commit()
        finally:
            save_session.close()
    except Exception:
        log.exception("conversation summary refresh failed")

class ChatIn(BaseModel):
    text: str; conversation_id: str = ""; visitor_name: str = ""; read_in: str = ""

@app.websocket("/ws/stt/{handle}")
async def ws_stt(ws: WebSocket, handle: str):
    """Browser mic -> Sarvam realtime speech to text -> interim and final transcripts.

    The visitor's audio streams up while they are still talking, so by the time they stop the
    final transcript lands in a few hundred milliseconds instead of a full REST call.
    """
    await ws.accept()
    # A speech socket costs money from the first frame and never passes through the HTTP limiter,
    # so each open is metered here. Closing politely beats leaving a script an open pipe.
    ws_ip = (ws.headers.get("x-forwarded-for", "").split(",")[0].strip() or (ws.client.host if ws.client else "?"))
    if not _meter(_ws_opens, ws_ip, config.STT_SOCKETS_PER_IP_HOUR, 3600):
        await ws.send_json({"type": "error", "message": "Too many voice sessions from here. Try again later."})
        await ws.close(); return
    if not config.SARVAM_API_KEY:
        await ws.send_json({"type": "error", "message": "Sarvam is not configured"}); await ws.close(); return
    import websockets as _websockets
    warmed = False
    pid = None
    _s = SessionLocal()
    try:
        _p = _s.scalar(select(Persona).where(Persona.handle == handle))
        pid = _p.id if _p else None
    finally:
        _s.close()
    url = (f"{config.SARVAM_STT_WS}?language_code=auto&model={config.SARVAM_STT_MODEL}"
           f"&mode={config.SARVAM_STT_MODE}&stream_type=fast&endpointing=manual"
           f"&encoding=linear16&sample_rate={config.SARVAM_STT_RATE}")
    try:
        async with _websockets.connect(url, additional_headers={"api-subscription-key": config.SARVAM_API_KEY},
                                       open_timeout=10, close_timeout=3) as up:
            last_audio = {"t": time.time()}
            async def pump_up():
                started = False
                while True:
                    try: msg = await ws.receive()
                    except Exception: break
                    if msg.get("type") == "websocket.disconnect": break
                    if (msg.get("text") or "") == "end":
                        # the browser finished the utterance but keeps the socket open for the final
                        await up.send(json.dumps({"event": "speech_end"}))
                        await up.send(json.dumps({"event": "flush"}))
                        ended = True
                        return
                    chunk = msg.get("bytes")
                    if chunk:
                        if not started:
                            await up.send(json.dumps({"event": "speech_start"})); started = True
                        await up.send(json.dumps({"event": "audio_input", "audio": base64.b64encode(chunk).decode()}))
                if started:
                    await up.send(json.dumps({"event": "speech_end"}))
                    await up.send(json.dumps({"event": "flush"}))
            async def pump_down():
                async for raw in up:
                    try: js = json.loads(raw)
                    except Exception: continue
                    ev = js.get("event")
                    if ev == "transcript.partial":
                        text = js.get("text", "")
                        if text.strip(): last_audio["t"] = time.time()
                        await ws.send_json({"type": "partial", "text": text})
                        if text and wants_meeting(text) and not warmed:
                            warmed = True
                            asyncio.create_task(prefetch_slots(pid))
                    elif ev == "transcript.final":
                        if (js.get("text") or "").strip(): last_audio["t"] = time.time()
                        await ws.send_json({"type": "final", "text": js.get("text", ""), "language": js.get("language", "")})
                        return
            async def silence_watch():
                """A call with no sound in it is over. Enforced here so a stale tab cannot hold it open.

                The clock resets on recognised speech, not on audio packets: a muted or silent
                microphone still sends frames, so counting packets would never end a quiet call.
                """
                while True:
                    await asyncio.sleep(1)
                    if time.time() - last_audio["t"] > config.CALL_SILENCE_SECONDS:
                        try:
                            await ws.send_json({"type": "call_ended", "reason": "silence",
                                                "notice": f"No sound for {config.CALL_SILENCE_SECONDS} seconds, so the call ended."})
                        except Exception: pass
                        try: await ws.close()
                        except Exception: pass
                        return
            up_task = asyncio.create_task(pump_up())
            down_task = asyncio.create_task(pump_down())
            watch_task = asyncio.create_task(silence_watch())
            await up_task                      # browser finished speaking
            watch_task.cancel()
            try: await asyncio.wait_for(down_task, timeout=4)   # give the final transcript a moment
            except Exception: down_task.cancel()
    except WebSocketDisconnect:
        pass
    except Exception as e:
        log.warning("streaming STT failed: %s", type(e).__name__)
        try: await ws.send_json({"type": "error", "message": "streaming speech to text unavailable"})
        except Exception: pass
    finally:
        try: await ws.close()
        except Exception: pass

@app.post("/api/p/{handle}/chat")
async def chat(handle: str, b: ChatIn, s=Depends(db)):
    p = s.scalar(select(Persona).where(Persona.handle == handle))
    if not p: raise HTTPException(404)
    b.text = b.text.strip()[:config.MAX_TEXT_CHARS]; b.visitor_name = b.visitor_name.strip()[:60]
    if not b.text: raise HTTPException(422, "empty message")
    conv = get_conv(s, p, b.conversation_id, b.visitor_name, "chat")
    conv.language = guess_lang(b.text)
    reply, tools, provider, sources = await handle_turn(s, p, conv, b.text)
    return {"conversation_id": conv.id, "reply": reply, "tools": tools, "provider": provider, "sources": sources, "takeover": bool(conv.takeover), "unanswered": is_unanswered(reply, tools)}

@app.post("/api/p/{handle}/chat/stream")
async def chat_stream(handle: str, b: ChatIn):
    """Stream the same agent/tool flow used by voice, without adding another model call."""
    async def gen():
        s = SessionLocal()
        try:
            p = s.scalar(select(Persona).where(Persona.handle == handle))
            if not p:
                yield json.dumps({"type": "error", "message": "not found"}) + "\n"; return
            text = b.text.strip()[:config.MAX_TEXT_CHARS]
            if not text:
                yield json.dumps({"type": "error", "message": "empty message"}) + "\n"; return
            conv = get_conv(s, p, b.conversation_id, b.visitor_name.strip()[:60], "chat")
            conv.language = guess_lang(text)
            visitor = Message(conversation_id=conv.id, role="visitor", text=text); s.add(visitor); conv.updated_at = now(); s.commit(); s.refresh(conv)
            await hub.send(conv.id, {"type": "message", "id": visitor.id, "role": "visitor", "text": text})
            yield json.dumps({"type": "conversation", "conversation_id": conv.id}) + "\n"
            if conv.takeover:
                yield json.dumps({"type": "done", "reply": "", "tools": [], "takeover": True}) + "\n"; return
            reply_parts = []; tools_used = []; info = None
            try:
                async for kind, value in agent_stream(s, p, conv, text, voice_mode=False):
                    if kind == "text":
                        reply_parts.append(value); yield json.dumps({"type": "text", "delta": value}, ensure_ascii=False) + "\n"
                    elif kind == "tool":
                        tools_used.append(value); yield json.dumps({"type": "tool", **value}, ensure_ascii=False) + "\n"
                    else: info = value
            except Exception as e:
                log.warning("chat stream failed: %s", type(e).__name__)
                reply_parts = reply_parts or ["Sorry, I missed that. Could you try again?"]
                info = {"content": "".join(reply_parts), "tools": tools_used, "provider": "fallback", "sources": []}
            info = info or {"content": "".join(reply_parts), "tools": tools_used, "provider": "fallback", "sources": []}
            reply = repair_slots(tidy(plain(info.get("content") or "".join(reply_parts))), info.get("tools", tools_used))
            persona_message = Message(conversation_id=conv.id, role="persona", text=reply, meta=json.dumps({"tools": info.get("tools", tools_used), "provider": info.get("provider", "fallback"), "sources": info.get("sources", [])})); s.add(persona_message); s.commit()
            await hub.send(conv.id, {"type": "message", "id": persona_message.id, "role": "persona", "text": reply, "tools": info.get("tools", tools_used)})
            yield json.dumps({"type": "done", "reply": reply, "tools": info.get("tools", tools_used), "provider": info.get("provider", "fallback"), "conversation_id": conv.id, "takeover": bool(conv.takeover), "sources": info.get("sources") or [], "unanswered": is_unanswered(reply, info.get("tools", tools_used))}, ensure_ascii=False) + "\n"
            asyncio.create_task(refresh_conversation_summary(conv.id))
        finally:
            s.close()
    return StreamingResponse(gen(), media_type="application/x-ndjson", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

def voice_lang(text, r):
    """Prisma codemix writes Hindi in Devanagari and keeps English words in Latin. A Hindi
    transcript with 2+ English words is a Hinglish caller, so the reply goes back in Hinglish."""
    if r.get("mock") or r.get("language") == "en-IN": return guess_lang(text)
    if r.get("language") == "hi-IN" and len(re.findall(r"\b[A-Za-z]{2,}\b", text)) >= 2: return "hinglish"
    return r.get("language") or guess_lang(text)

@app.post("/api/p/{handle}/voice")
async def voice_turn(handle: str, audio: UploadFile = File(...), conversation_id: str = Form(""), text_hint: str = Form(""), read_in: str = Form(""), s=Depends(db)):
    p = s.scalar(select(Persona).where(Persona.handle == handle))
    if not p: raise HTTPException(404)
    t0 = time.perf_counter(); ms = lambda a: round((time.perf_counter() - a) * 1000)
    data = await read_capped(audio, config.MAX_AUDIO_BYTES); fallback = []; text_hint = text_hint[:config.MAX_TEXT_CHARS]
    try: r = await voice.stt(data, audio.filename or "audio.wav")
    except Exception as e:
        log.warning("STT failed: %s", e); fallback.append(f"stt:{type(e).__name__}")
        r = {"transcript": "", "language": "en-IN", "mock": True}
    stt_ms = ms(t0)
    text = r["transcript"] or text_hint or ("Hi, are you free for a quick call this week?" if r["mock"] else "")
    if not text:
        # Nothing was heard. Say so in words a visitor can read; internal codes never leave
        # the server, because the public page prints whatever it is given.
        return {"conversation_id": conversation_id, "transcript": "", "reply": "", "audio": None,
                "segments": [], "notice": "I did not catch that. Try again, a little closer to the mic."}
    conv = get_conv(s, p, conversation_id, "Voice caller", "voice"); conv.channel = "voice"
    if call_expired(conv):
        return {"reply": "", "takeover": False, "call_ended": "time",
                "notice": f"This call reached its {config.CALL_MAX_MINUTES} minute limit. Start a new call to keep going."}
    conv.language = voice_lang(text, r); s.commit()
    # Which language the Twyn is read back in: the caller's choice for this turn, then the owner's
    # saved reading language, then the language of the conversation. A language the owner has not
    # configured is ignored, because the cloned voice may not speak it and a silent answer is worse
    # than an answer in the caller's language.
    supported = json.loads(p.languages or "[]")
    asked = (read_in or "").strip().lower()[:5]
    saved = (p.read_language or "").strip().lower()[:5]
    chosen = asked if asked in READ_LANGUAGES and asked in supported else (saved if saved in READ_LANGUAGES and saved in supported else "")
    read_lang = READ_LANGUAGE_BCP.get(chosen, conv.language)
    t1 = time.perf_counter()
    reply, tools, provider, sources = await handle_turn(s, p, conv, text, voice_mode=True)
    llm_ms = ms(t1); segs, mock_audio, tts_ms = [], True, 0
    if reply:
        emb = p.voice_embedding if p.voice_embedding and "mock" not in p.voice_embedding else ""
        wavs, mock_audio, fb, tts_ms = await voice.speak(reply, read_lang, emb)
        if not wavs and read_lang != conv.language:
            # The reading language produced no audio at all; speak it in the caller's language
            # rather than leave the turn silent.
            wavs, mock_audio, fb, tts_ms = await voice.speak(reply, conv.language, emb)
        if fb: fallback.append(fb)
        segs = [base64.b64encode(w).decode() for w in wavs]
    return {"conversation_id": conv.id, "transcript": text, "language": conv.language, "reply": reply, "tools": tools,
            "provider": provider, "audio": segs[0] if segs else None, "segments": segs, "mock_stt": r["mock"], "mock_tts": mock_audio,
            "fallback": fallback, "latency": {"stt_ms": stt_ms, "llm_ms": llm_ms, "tts_ms": tts_ms, "total_ms": ms(t0)}}

FILLERS = {"en-IN": "One sec, checking the calendar.", "hinglish": "Ek second, calendar dekh raha hoon.",
           "hi-IN": "एक सेकंड, कैलेंडर देख रहा हूँ।", "ta-IN": "ஒரு நிமிடம், காலெண்டரைப் பார்க்கிறேன்.",
           "te-IN": "ఒక్క క్షణం, క్యాలెండర్ చూస్తున్నాను.", "kn-IN": "ಒಂದು ಕ್ಷಣ, ಕ್ಯಾಲೆಂಡರ್ ನೋಡುತ್ತಿದ್ದೇನೆ.", "bn-IN": "এক সেকেন্ড, ক্যালেন্ডার দেখছি।"}
FILLER_CACHE = {}
SENT_END = re.compile(r"[.!?\u0964](?=\s)|[.!?\u0964]$")

def split_ready(buf, first):
    """Return (speakable, rest). A sentence is ready at . ! ? or the Devanagari danda followed by
    space. The first chunk may also break at a comma once it is long enough, so audio starts sooner."""
    m = None
    for m in SENT_END.finditer(buf): pass
    if m and m.end() >= 12: return buf[:m.end()].strip(), buf[m.end():]
    if first and len(buf) > 70:
        i = buf.rfind(", ", 30)
        if i > 0: return buf[:i + 1].strip(), buf[i + 1:]
    return "", buf

async def agent_stream(s, p, conv, text, voice_mode=True):
    """Like agent_reply, but yields ("text", delta) tokens from the final answer round."""
    history = [m for m in conv.messages if m.role in ("visitor", "persona", "owner")][-12:]
    chunks = list(s.scalars(select(Chunk).where(Chunk.persona_id == p.id)))
    ctx = rag.search(chunks, text)
    # The profile rows are always written into the prompt, whether or not retrieval surfaced them,
    # so they are candidates for "which source did this answer use" too. Without this the source
    # line stays silent on the most ordinary question of all, "what is his bio".
    seen = [c for _, c in ctx]
    profile = [(1.0, c) for c in chunks if (c.source or "").startswith("profile:") and c not in seen]
    # Streaming provider calls must not reserve a DB connection for their duration.
    s.commit()
    msgs = [{"role": "system", "content": system_prompt(p, ctx, conv.language, voice_mode)}]
    msgs += [{"role": "user" if m.role == "visitor" else "assistant", "content": m.text} for m in history[:-1]]
    msgs.append({"role": "user", "content": text})
    tools_used = []
    done_calls = set()
    for _ in range(4):
        final = None
        async for kind, val in llm.stream(msgs, llm.TOOLS, voice=voice_mode, force_tool=(not tools_used and wants_meeting(text))):
            if kind == "text": yield "text", val
            else: final = val
        calls = final["tool_calls"]
        if not calls:
            yield "done", {"content": final["content"], "tools": tools_used, "provider": final["provider"], "sources": sources_with_use(ctx + profile, final["content"])}; return
        msgs.append({"role": "assistant", "content": final["content"] or None, "tool_calls": calls})
        for c in calls:
            try: args = json.loads(c["function"].get("arguments") or "{}")
            except Exception: args = {}
            key = (c["function"]["name"], json.dumps(args, sort_keys=True))
            if key in done_calls:
                msgs.append({"role": "system", "content": (
                    f"You already called {c['function']['name']} with these exact arguments in this turn and its "
                    "result is above. Do not call it again. If the caller agreed to a slot you offered, call "
                    "book_meeting with that slot's exact 'start' value from the result. Otherwise answer now in "
                    "one short spoken sentence from the result you already have.")})
                continue
            done_calls.add(key)
            res = await run_tool(s, p, conv, c["function"]["name"], args, spoken=text if voice_mode else "", utterance=text)
            yield "tool", {"name": c["function"]["name"], "result": res}
            tools_used.append({"name": c["function"]["name"], "args": args, "result": res})
            msgs.append({"role": "tool", "tool_call_id": c["id"] or "call_0", "content": json.dumps(res, ensure_ascii=False)})
            if voice_mode:
                # Answer straight away from the tool result instead of deliberating over it.
                msgs.append({"role": "system", "content": "Answer now in one short spoken sentence, using the tool result above. Do not explain or offer options unless the caller asked for them."})
    yield "text", "Let me get back to you on that."
    yield "done", {"content": "Let me get back to you on that.", "tools": tools_used, "provider": "fallback", "sources": []}

@app.post("/api/p/{handle}/voice/stream")
async def voice_stream(handle: str, audio: UploadFile = File(...), conversation_id: str = Form(""), text_hint: str = Form(""),
                       skip_stt: str = Form("")):
    """Streaming voice turn as NDJSON events: transcript, text (LLM tokens), audio (raw PCM16
    chunks from Timbre SSE, sentence by sentence), done (latency). TTS of sentence 1 starts as
    soon as the LLM finishes it, while later tokens are still arriving."""
    data = await read_capped(audio, config.MAX_AUDIO_BYTES); fname = safe_name(audio.filename or "audio.wav"); text_hint = text_hint[:config.MAX_TEXT_CHARS]
    async def gen():
        s = SessionLocal(); t0 = time.perf_counter(); ms = lambda: round((time.perf_counter() - t0) * 1000)
        ev = lambda o: json.dumps(o, ensure_ascii=False) + "\n"
        lat = {}; fallback = []
        try:
            p = s.scalar(select(Persona).where(Persona.handle == handle))
            if not p: yield ev({"type": "error", "message": "not found"}); return
            if skip_stt and text_hint.strip():
                # The browser streamed the audio to /ws/stt while the visitor was talking, so the
                # transcript is already in hand and this turn owes nothing to speech recognition.
                r = {"transcript": text_hint.strip(), "language": "", "mock": False, "streamed": True}
            else:
                try: r = await voice.stt(data, fname)
                except Exception as e:
                    log.warning("STT failed: %s", e); fallback.append(f"stt:{type(e).__name__}"); r = {"transcript": "", "language": "en-IN", "mock": True}
            lat["stt_ms"] = ms()
            text = r["transcript"] or text_hint or ("Hi, are you free for a quick call this week?" if r["mock"] else "")
            if not text:
                yield ev({"type": "done", "reply": "", "latency": lat,
                          "notice": "I did not catch that. Try again, a little closer to the mic."}); return
            conv = get_conv(s, p, conversation_id, "Voice caller", "voice"); conv.channel = "voice"; conv.language = voice_lang(text, r)
            if call_expired(conv):
                yield ev({"type": "call_ended", "reason": "time",
                          "notice": f"This call reached its {config.CALL_MAX_MINUTES} minute limit. Start a new call to keep going.",
                          "reply": "", "conversation_id": conv.id, "latency": lat | {"total_ms": ms()}}); return
            s.add(Message(conversation_id=conv.id, role="visitor", text=text)); conv.updated_at = now(); s.commit(); s.refresh(conv)
            await hub.send(conv.id, {"type": "message", "role": "visitor", "text": text})
            yield ev({"type": "transcript", "text": text, "language": conv.language, "conversation_id": conv.id, "mock_stt": r["mock"], "rate": voice.STREAM_RATE})
            if conv.takeover:
                yield ev({"type": "done", "reply": "", "takeover": True, "latency": lat | {"total_ms": ms()}}); return
            emb = p.voice_embedding if p.voice_embedding and "mock" not in p.voice_embedding else ""
            out = asyncio.Queue(); sentences_q = asyncio.Queue()
            # The first speech socket connects now, while the model is still deciding what to say,
            # so its handshake is not part of the wait for the first sound. Each following
            # sentence opens its socket while the sentence before it is being spoken.
            session = voice.tts_session(conv.language, emb)
            warming = session.preopen()
            async def tts_worker():
                nonlocal session, warming
                seq = 0; mock = not config.voice_ready()
                while (sent := await sentences_q.get()) is not None:
                    key = None
                    if isinstance(sent, tuple):  # cached filler: same text every time, so pay for it once
                        sent = sent[1]; key = (sent, conv.language, emb[:32])
                        if key in FILLER_CACHE:
                            if "first_audio_ms" not in lat: lat["first_audio_ms"] = ms()
                            for pcm in FILLER_CACHE[key]:
                                await out.put({"type": "audio", "seq": seq, "pcm": base64.b64encode(pcm).decode(), "mock": mock}); seq += 1
                            continue
                    got = []
                    current, ready = session, warming
                    nxt = voice.tts_session(conv.language, emb)   # warm the next sentence now
                    session, warming = nxt, nxt.preopen()
                    try:
                        await ready
                    except Exception:
                        pass  # stream() opens its own socket when the warm one failed
                    try:
                        async for pcm in current.stream(sent):
                            got.append(pcm)
                            if "first_audio_ms" not in lat: lat["first_audio_ms"] = ms()
                            await out.put({"type": "audio", "seq": seq, "pcm": base64.b64encode(pcm).decode(), "mock": mock}); seq += 1
                    except Exception as e:
                        log.warning("stream TTS failed: %s", e)
                        # A socket that failed before it spoke is worth one plain retry: the
                        # sentence must be heard, and the fallback voice is the last resort.
                        try:
                            async for pcm in voice.tts_stream(sent, conv.language, emb):
                                got.append(pcm)
                                if "first_audio_ms" not in lat: lat["first_audio_ms"] = ms()
                                await out.put({"type": "audio", "seq": seq, "pcm": base64.b64encode(pcm).decode(), "mock": mock}); seq += 1
                        except Exception as e2:
                            log.warning("retry TTS failed: %s", e2); fallback.append(f"tts:{type(e).__name__}")
                            await out.put({"type": "speak_fallback", "text": sent})  # client speaks it with the browser voice
                    else:
                        if key and not mock: FILLER_CACHE[key] = got
                    finally:
                        await current.close()
                await out.put(None)
            worker = asyncio.create_task(tts_worker())
            async def llm_worker():
                buf, first, info, filled, seen = "", True, None, False, []
                try:
                    async for kind, val in agent_stream(s, p, conv, text):
                        if kind == "text":
                            if "first_token_ms" not in lat: lat["first_token_ms"] = ms()
                            await out.put({"type": "text", "delta": val}); buf += val
                            ready, buf = split_ready(buf, first)
                            if ready:
                                if first: lat["first_sentence_ms"] = ms()
                                first = False; await sentences_q.put(repair_slots(plain(ready), seen))
                        elif kind == "tool":
                            seen.append(val)
                            if first and not buf.strip() and not filled:
                                filled = True; lat["filler_ms"] = ms(); await sentences_q.put(("filler", FILLERS.get(conv.language, FILLERS["en-IN"])))
                        else: info = val
                except Exception as e:
                    log.warning("LLM stream failed: %s", e); fallback.append(f"llm:{type(e).__name__}")
                    info = {"content": buf or "Sorry, I missed that. Could you say it again?", "tools": [], "provider": "fallback", "sources": []}
                    if not buf: await out.put({"type": "text", "delta": info["content"]}); buf = info["content"]
                if buf.strip(): await sentences_q.put(repair_slots(plain(buf.strip()), seen))
                lat["llm_ms"] = ms() - lat["stt_ms"]
                await sentences_q.put(None)
                return info
            llm_task = asyncio.create_task(llm_worker())
            while (item := await out.get()) is not None:
                yield ev(item)
            info = await llm_task; await worker
            await session.close()   # the sentence socket that was warmed but never needed
            reply = repair_slots(tidy(plain(info["content"]), voice=True), info["tools"])
            s.add(Message(conversation_id=conv.id, role="persona", text=reply, meta=json.dumps({"tools": info["tools"], "provider": info["provider"], "sources": info["sources"], "latency": lat})))
            s.commit()
            await hub.send(conv.id, {"type": "message", "role": "persona", "text": reply, "tools": info["tools"]})
            lat["total_ms"] = ms()
            yield ev({"type": "done", "reply": reply, "tools": info["tools"], "provider": info["provider"], "fallback": fallback, "latency": lat, "conversation_id": conv.id, "unanswered": is_unanswered(reply, info["tools"])})
            asyncio.create_task(refresh_conversation_summary(conv.id))
        finally:
            s.close()
    return StreamingResponse(gen(), media_type="application/x-ndjson", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

# ---------------- Sarvam feature layer ----------------
# Three additive features on top of the turn pipeline:
#   1. voice-first persona creation   (Saaras + 105B + instant voice cloning + Bulbul)
#   2. Sarvam Vision document intake  (scans, handwriting, Indic PDFs)
#   3. the owner's voice debrief      (105B memo spoken in the owner's cloned voice)

def _unique_handle(s, wanted: str) -> str:
    base = re.sub(r"[^a-z0-9-]", "", (wanted or "").lower())[:24] or "my-standin"
    if len(base) < 3: base = (base + "-standin")[:24]
    candidate, n = base, 1
    while s.scalar(select(Persona).where(Persona.handle == candidate)):
        n += 1; candidate = f"{base[:20]}-{n}"
    return candidate

def _maybe_rename(s, p, wanted: str, locked: bool) -> None:
    """A brand-new persona starts on a placeholder handle; the extracted name replaces it
    once the profile is known, unless the owner typed a handle or the name is taken."""
    if locked or not (p.handle or "").startswith("my-standin"):
        return
    candidate = re.sub(r"[^a-z0-9-]", "", (wanted or "").lower())[:24]
    if len(candidate) < 3 or s.scalar(select(Persona).where(Persona.handle == candidate)):
        return
    p.handle = candidate
    s.commit()


@app.post("/api/personas/voice-first")
async def create_from_voice(audio: UploadFile = File(...), handle: str = Form(""), language_hint: str = Form(""),
                            text_hint: str = Form(""), o=Depends(current_owner), s=Depends(db)):
    """Create a persona from one spoken introduction: transcript -> profile -> cloned voice -> greeting."""
    if not sarvam_ai.available(): raise HTTPException(503, "Sarvam is not configured (SARVAM_API_KEY).")
    data = await read_capped(audio, config.MAX_AUDIO_BYTES)
    p = Persona(owner_id=o.id, handle=_unique_handle(s, handle), name="")
    s.add(p); s.flush()
    try:
        out = await voice_first.build(s, p, data, safe_name(audio.filename or "intro.wav"), reindex_profile,
                                      language_hint, text_hint)
    except ValueError as e:
        s.rollback(); raise HTTPException(422, str(e))
    except sarvam_ai.SarvamError as e:
        s.rollback(); raise HTTPException(502, f"Sarvam: {e}")
    _maybe_rename(s, p, out["fields"].get("handle", ""), locked=bool(handle))
    out["persona"] = p.to_dict()
    out["url"] = f"/p/{p.handle}"
    return out

@app.post("/api/personas/{pid}/voice-first")
async def rebuild_from_voice(pid: str, audio: UploadFile = File(...), language_hint: str = Form(""),
                             text_hint: str = Form(""), o=Depends(current_owner), s=Depends(db)):
    """Same pipeline, applied to an existing persona: say who you are again and it rewrites the profile."""
    p = owned(s, pid, o)
    if not sarvam_ai.available(): raise HTTPException(503, "Sarvam is not configured (SARVAM_API_KEY).")
    data = await read_capped(audio, config.MAX_AUDIO_BYTES)
    try:
        out = await voice_first.build(s, p, data, safe_name(audio.filename or "intro.wav"), reindex_profile,
                                      language_hint, text_hint)
    except ValueError as e:
        raise HTTPException(422, str(e))
    except sarvam_ai.SarvamError as e:
        raise HTTPException(502, f"Sarvam: {e}")
    out["url"] = f"/p/{p.handle}"
    return out

@app.get("/api/personas/{pid}/voice/preview-sarvam")
def voice_preview_sarvam(pid: str, o=Depends(current_owner), s=Depends(db)):
    """The greeting Bulbul spoke in the cloned voice when the persona was created."""
    from fastapi.responses import Response
    p = owned(s, pid, o)
    key = f"personas/{p.id}/voice-preview-sarvam.wav"
    ref = f"object://{key}" if config.OBJECT_STORAGE_ENABLED else str(config.UPLOAD_DIR / key)
    if not storage.exists(ref): raise HTTPException(404, "no preview yet")
    return Response(storage.get(ref), media_type="audio/wav", headers={"Cache-Control": "private, max-age=300"})

@app.get("/api/personas/{pid}/docs/insight")
def knowledge_insight(pid: str, o=Depends(current_owner), s=Depends(db)):
    """What the StandIn actually read: per document, which engine read it, how much came back, and a
    preview of the text. Documents read locally are marked for a second look instead of being
    presented as if Sarvam Vision had read them."""
    p = owned(s, pid, o)
    by_source = defaultdict(list)
    for chunk in s.scalars(select(Chunk).where(Chunk.persona_id == p.id, Chunk.source.like("doc:%"))):
        by_source[chunk.source[4:]].append(chunk.text)
    assets = {a.original_name: a for a in s.scalars(select(DocumentAsset).where(DocumentAsset.persona_id == p.id))}
    documents = []
    for name, texts in by_source.items():
        meta = vision_docs.read_meta(p, name)
        preview = " ".join(texts)[:900]
        documents.append({"name": name, "chunks": len(texts), "engine": meta.get("engine", "unknown"),
                          "pages": meta.get("pages"), "needs_review": meta.get("needs_review", meta.get("engine") != "sarvam-vision"),
                          "vision_error": meta.get("vision_error", ""), "read_at": meta.get("read_at", ""),
                          "chars": meta.get("chars") or len(" ".join(texts)),
                          "size_bytes": assets[name].size_bytes if name in assets else None,
                          "preview": preview})
    documents.sort(key=lambda d: (d["needs_review"] is False, d["name"]))
    return {"documents": documents,
            "summary": {"total": len(documents),
                        "by_vision": sum(1 for d in documents if d["engine"] == "sarvam-vision"),
                        "needs_review": sum(1 for d in documents if d["needs_review"])}}

@app.post("/api/personas/{pid}/docs/scan")
async def upload_scan(pid: str, file: UploadFile = File(...), language: str = Form(""), content_type: str = Form(""),
                      o=Depends(current_owner), s=Depends(db)):
    """Index a scanned, handwritten or Indic-script document through Sarvam Vision."""
    p = owned(s, pid, o)
    data = await read_capped(file, config.MAX_DOC_BYTES)
    try:
        return await vision_docs.ingest(s, p, data, safe_name(file.filename or "scan.pdf"),
                                        file.content_type or "application/octet-stream",
                                        language=language, doc_content_type=content_type)
    except ValueError as e:
        raise HTTPException(422, str(e))
    except sarvam_ai.SarvamError as e:
        raise HTTPException(502, f"Sarvam: {e}")

@app.post("/api/conversations/{cid}/debrief")
async def make_debrief(cid: str, o=Depends(current_owner), s=Depends(db)):
    """Write and speak the owner's voice memo for this conversation."""
    c = s.get(Conversation, cid)
    if not c: raise HTTPException(404)
    p = owned(s, c.persona_id, o)
    if not sarvam_ai.available(): raise HTTPException(503, "Sarvam is not configured (SARVAM_API_KEY).")
    try:
        out = await debrief.build(p, c)
    except ValueError as e:
        raise HTTPException(422, str(e))
    except sarvam_ai.SarvamError as e:
        raise HTTPException(502, f"Sarvam: {e}")
    c.summary = out["text"][:1000]  # saved even when speech failed, so the memo is never lost
    s.commit()
    out.pop("audio_path", None)
    out["audio_url"] = f"/api/conversations/{cid}/debrief/audio" if out.get("audio") else None
    return out

@app.get("/api/conversations/{cid}/debrief")
def get_debrief(cid: str, o=Depends(current_owner), s=Depends(db)):
    c = s.get(Conversation, cid)
    if not c: raise HTTPException(404)
    p = owned(s, c.persona_id, o)
    if not debrief.stored(p, c): raise HTTPException(404, "no debrief yet")
    return {"text": c.summary, "audio_url": f"/api/conversations/{cid}/debrief/audio"}

@app.get("/api/conversations/{cid}/debrief/audio")
def debrief_audio(cid: str, o=Depends(current_owner), s=Depends(db)):
    from fastapi.responses import Response
    c = s.get(Conversation, cid)
    if not c: raise HTTPException(404)
    p = owned(s, c.persona_id, o)
    path = debrief.audio_path(p, c)
    if not storage.exists(path): raise HTTPException(404, "no debrief yet")
    return Response(storage.get(path), media_type="audio/wav", headers={"Cache-Control": "private, max-age=300"})

# ---------------- dashboard ----------------
@app.post("/api/me/seen")
def mark_seen(o=Depends(current_owner), s=Depends(db)):
    """Clear the studio's new-arrivals count. Only the owner can, and it is per owner, not per browser."""
    o = s.get(Owner, o.id); o.last_seen_at = now(); s.commit()
    return {"seen_at": o.last_seen_at.isoformat() + "Z"}

@app.get("/api/personas/{pid}/overview")
def overview(pid: str, o=Depends(current_owner), s=Depends(db)):
    p = owned(s, pid, o)
    convs = list(s.scalars(select(Conversation).where(Conversation.persona_id == pid).order_by(Conversation.updated_at.desc())))
    since = o.last_seen_at or (now() - dt.timedelta(days=7))
    def _new(model):
        return s.scalar(select(func.count()).select_from(model).where(model.persona_id == pid, model.created_at > since)) or 0
    return {"since_seen": {"since": since.isoformat() + "Z", "bookings": _new(Booking), "leads": _new(Lead),
                           "questions": s.scalar(select(func.count()).select_from(UnansweredQuestion).where(
                               UnansweredQuestion.persona_id == pid, UnansweredQuestion.status == "open",
                               UnansweredQuestion.last_asked_at > since)) or 0},
            "persona": p.to_dict(),
            "conversations": [row(c) | {"message_count": len(c.messages), "last": c.messages[-1].text if c.messages else ""} for c in convs],
            "leads": [row(l) for l in s.scalars(select(Lead).where(Lead.persona_id == pid).order_by(Lead.created_at.desc()))],
            "bookings": [row(b) for b in s.scalars(select(Booking).where(Booking.persona_id == pid).order_by(Booking.start))]}

@app.get("/api/conversations/{cid}")
async def conversation(cid: str, read_in: str = "", o=Depends(current_owner), s=Depends(db)):
    c = s.get(Conversation, cid)
    if not c: raise HTTPException(404)
    owned(s, c.persona_id, o)
    persona = s.get(Persona, c.persona_id)
    # read_in wins, then the owner's saved reading language, then their first configured language.
    target = language.app_code(read_in) or (getattr(persona, "read_language", "") or "") or language.owner_language(persona)
    before = [m.meta for m in c.messages]
    owner_read = await language.for_conversation(c.messages, c.language, target)
    if [m.meta for m in c.messages] != before:
        s.commit()
    return row(c) | {"read_language": target, "owner_read": owner_read,
                     "messages": [row(m) | {"meta": json.loads(m.meta)} for m in c.messages]}

class TakeoverIn(BaseModel):
    on: bool

@app.post("/api/conversations/{cid}/takeover")
async def takeover(cid: str, b: TakeoverIn, o=Depends(current_owner), s=Depends(db)):
    c = s.get(Conversation, cid); owned(s, c.persona_id, o)
    c.takeover = int(b.on); s.commit()
    await hub.send(cid, {"type": "takeover", "on": b.on}); return {"ok": True}

class OwnerMsg(BaseModel):
    text: str

@app.post("/api/conversations/{cid}/reply")
async def owner_reply(cid: str, b: OwnerMsg, o=Depends(current_owner), s=Depends(db)):
    c = s.get(Conversation, cid); owned(s, c.persona_id, o)
    message = Message(conversation_id=cid, role="owner", text=b.text); s.add(message); c.updated_at = now(); s.commit()
    await hub.send(cid, {"type": "message", "id": message.id, "role": "owner", "text": b.text}); return {"ok": True}

@app.websocket("/ws/conversations/{cid}")
async def ws_conv(ws: WebSocket, cid: str, token: str = ""):
    if token:
        s = SessionLocal()
        try:
            sess = s.get(AuthSession, token); conv = s.get(Conversation, cid)
            if not sess or not conv or not s.scalar(select(Persona).where(Persona.id == conv.persona_id, Persona.owner_id == sess.owner_id)):
                await ws.close(code=1008); return
        finally:
            s.close()
    await ws.accept(); hub.rooms[cid].add(ws)
    try:
        while True: await ws.receive_text()
    except WebSocketDisconnect: hub.rooms[cid].discard(ws)

def seed_demo_data(reindex=False):
    """Explicitly seed the demo persona; never run this from application startup.

    Profile reindexing and stale embedding rewrites are opt-in because they
    delete/rewrite application data and can load the embedding model.
    """
    s = SessionLocal()
    try:
        if not s.scalar(select(Persona).where(Persona.handle == "hardik")):
            o = s.scalar(select(Owner).where(Owner.email == "hardikgupta8792@gmail.com")) or Owner(email="hardikgupta8792@gmail.com", name="Hardik Gupta")
            s.add(o); s.flush()
            p = Persona(owner_id=o.id, handle="hardik", name="Hardik Gupta", headline="Full-stack and AI engineer, KIIT University",
                bio="I build AI products end to end: Next.js frontends, Python backends and voice agents for Indian languages. I take freelance builds and I am open to internships.",
                rates="Freelance MVP builds start at 25,000 rupees per week. A 30 minute discovery call is free.",
                faqs=json.dumps([{"q": "What do you work on?", "a": "Voice AI agents, full-stack web apps and LLM tooling, mostly with Next.js, FastAPI and Postgres."},
                                 {"q": "Are you available for internships?", "a": "Yes, I am open to AI and full-stack internships starting January 2027."},
                                 {"q": "Which languages can I talk to you in?", "a": "English, Hindi and Hinglish work best. My StandIn also understands Tamil, Telugu, Kannada and other Indian languages."}]),
                links=json.dumps([{"label": "GitHub", "url": "https://github.com/hardikguptaofficialgit"},
                                        {"label": "LinkedIn", "url": "https://www.linkedin.com/in/hardik-gupta-b528072b3"}]))
            s.add(p); s.commit(); s.refresh(p); reindex_profile(s, p); s.commit()
        h = s.scalar(select(Persona).where(Persona.handle == "hardik"))
        if h and not h.published:
            h.published = True; h.onboarding_step = 6; s.commit()
        if reindex:
            n = rag.reembed_stale(s, Chunk)
            if n: log.info("re-embedded %s chunks with %s", n, rag.embedder().name)
    finally:
        s.close()

# Wrap the complete application so CORS headers are also present on responses
# generated by outer error handling, not only on successful route responses.
app = CORSMiddleware(
    app,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
