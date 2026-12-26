import os
from pathlib import Path

def _load_env():
    for p in (Path(__file__).resolve().parents[2] / ".env", Path(__file__).resolve().parents[1] / ".env"):
        if p.exists():
            for line in p.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())
_load_env()

def _db_url():
    u = os.getenv("DATABASE_URL", "").strip() or ("sqlite:///" + str(Path(__file__).resolve().parents[1] / "proxy.db"))
    for pre in ("postgres://", "postgresql://"):
        if u.startswith(pre):
            u = "postgresql+psycopg://" + u[len(pre):]
    if u.startswith("postgresql+psycopg://") and "sslmode=" not in u:
        u += ("&" if "?" in u else "?") + "sslmode=require"
    return u

def _secret(name: str) -> str:
    """Normalize Secret Manager/env values without ever logging their contents."""
    return os.getenv(name, "").strip()

DATABASE_URL = _db_url()
GNANI_API_KEY = _secret("GNANI_API_KEY")
GNANI_BASE = os.getenv("GNANI_BASE_URL", "https://api.vachana.ai")
GNANI_TTS_MODEL = os.getenv("GNANI_TTS_MODEL", "timbre-v3.0")
GNANI_DEFAULT_VOICE = os.getenv("GNANI_DEFAULT_VOICE", "Shivani")
NVIDIA_API_KEY = _secret("NVIDIA_API_KEY")
NVIDIA_MODEL = os.getenv("NVIDIA_MODEL", "openai/gpt-oss-20b")
META_API_KEY = _secret("META_API_KEY")
META_MODEL = os.getenv("META_MODEL", "muse-spark-1.3")
GROQ_API_KEY = _secret("GROQ_API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
OPENROUTER_API_KEY = _secret("OPENROUTER_API_KEY")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini")
# Ordered fastest-first for visitor turns. Keep this configurable so a provider
# can be promoted without changing application code or secrets.
LLM_PROVIDER_ORDER = [x.strip().lower() for x in os.getenv("LLM_PROVIDER_ORDER", "sarvam,meta,groq,nvidia,openrouter").split(",") if x.strip()]
# ---- Sarvam (default voice provider) ----
def _secret_file(name: str, default_path: str) -> str:
    """Read a secret from the environment, or from a private file the vault wrote.
    The value is never logged or echoed."""
    v = os.getenv(name, "").strip()
    if v: return v
    p = Path(os.getenv(name + "_FILE", "").strip() or default_path)
    try:
        return p.read_text().strip() if p.exists() else ""
    except Exception:
        return ""

SARVAM_API_KEY_FILE = os.getenv("SARVAM_API_KEY_FILE", str(Path.home() / ".secrets" / "sarvam_api_key"))
SARVAM_API_KEY = _secret_file("SARVAM_API_KEY", SARVAM_API_KEY_FILE)
SARVAM_BASE = os.getenv("SARVAM_BASE_URL", "https://api.sarvam.ai").rstrip("/")
SARVAM_WS = os.getenv("SARVAM_WS_URL", "wss://api.sarvam.ai/text-to-speech/ws")
SARVAM_STT_WS = os.getenv("SARVAM_STT_WS_URL", "wss://api.sarvam.ai/speech-to-text-realtime/ws")
SARVAM_STT_RATE = int(os.getenv("SARVAM_STT_SAMPLE_RATE", "16000"))
SARVAM_STT_MODEL = os.getenv("SARVAM_STT_MODEL", "saaras:v4")
SARVAM_STT_MODE = os.getenv("SARVAM_STT_MODE", "codemix")
SARVAM_TTS_MODEL = os.getenv("SARVAM_TTS_MODEL", "bulbul:v4-flash")
SARVAM_DEFAULT_SPEAKER = os.getenv("SARVAM_DEFAULT_SPEAKER", "kavya_hi_conversational")
SARVAM_TTS_SAMPLE_RATE = int(os.getenv("SARVAM_TTS_SAMPLE_RATE", "24000"))
# Characters Bulbul buffers before it starts sending audio. Sarvam accepts 30 to 200; 30 is the
# first chunk soonest. Below 30 the socket answers with an error and the turn falls back to the
# browser voice, so this is a floor, not a tuning dial.
SARVAM_TTS_MIN_BUFFER = int(os.getenv("SARVAM_TTS_MIN_BUFFER", "30"))
SARVAM_CHAT_MODEL = os.getenv("SARVAM_CHAT_MODEL", "sarvam-105b")
SARVAM_VOICE_MODEL = os.getenv("SARVAM_VOICE_MODEL", "sarvam-105b-conversations")
# A 105B MoE needs more headroom than the Groq/NVIDIA providers this chain was tuned for.
SARVAM_FAST_MODEL = os.getenv("SARVAM_FAST_MODEL", "sarvam-105b-conversations")
SARVAM_TIMEOUT_SECONDS = float(os.getenv("SARVAM_TIMEOUT_SECONDS", "5"))
SARVAM_DEEP_TIMEOUT_SECONDS = float(os.getenv("SARVAM_DEEP_TIMEOUT_SECONDS", "12"))
VOICE_PROVIDER = (os.getenv("VOICE_PROVIDER", "").strip().lower()
                  or ("sarvam" if SARVAM_API_KEY else "gnani"))

def voice_ready() -> bool:
    return bool(SARVAM_API_KEY if VOICE_PROVIDER == "sarvam" else GNANI_API_KEY)

def sarvam_status() -> dict:
    """Say out loud whether Sarvam is wired, so a fresh clone cannot quietly demo in mock."""
    if SARVAM_API_KEY:
        return {"sarvam": "configured", "sarvam_source": "env" if os.getenv("SARVAM_API_KEY") else SARVAM_API_KEY_FILE}
    return {
        "sarvam": "UNCONFIGURED",
        "warning": ("SARVAM IS UNCONFIGURED: speech, voice cloning and the Sarvam feature layer are "
                    "running MOCK. Set SARVAM_API_KEY, or put the key in SARVAM_API_KEY_FILE "
                    f"(currently {SARVAM_API_KEY_FILE}, which does not exist or is empty)."),
    }

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = _secret("GOOGLE_CLIENT_SECRET")
WEB_ORIGIN = os.getenv("WEB_ORIGIN", "http://localhost:3100")
GOOGLE_REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:8100/api/auth/google/callback")
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(Path(__file__).resolve().parents[1] / "uploads")))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
OBJECT_STORAGE_ENDPOINT = os.getenv("R2_ENDPOINT", os.getenv("OBJECT_STORAGE_ENDPOINT", os.getenv("AWS_ENDPOINT_URL_S3", ""))).strip()
OBJECT_STORAGE_REGION = os.getenv("R2_REGION", os.getenv("OBJECT_STORAGE_REGION", os.getenv("AWS_REGION", "auto"))).strip()
OBJECT_STORAGE_ACCESS_KEY_ID = os.getenv("R2_ACCESS_KEY_ID", os.getenv("OBJECT_STORAGE_ACCESS_KEY_ID", os.getenv("AWS_ACCESS_KEY_ID", ""))).strip()
OBJECT_STORAGE_SECRET_ACCESS_KEY = os.getenv("R2_SECRET_ACCESS_KEY", os.getenv("OBJECT_STORAGE_SECRET_ACCESS_KEY", os.getenv("AWS_SECRET_ACCESS_KEY", ""))).strip()
OBJECT_STORAGE_BUCKET = os.getenv("R2_BUCKET_NAME", os.getenv("OBJECT_STORAGE_BUCKET", "")).strip()
OBJECT_STORAGE_ENABLED = bool(OBJECT_STORAGE_ENDPOINT and OBJECT_STORAGE_ACCESS_KEY_ID and OBJECT_STORAGE_SECRET_ACCESS_KEY and OBJECT_STORAGE_BUCKET)
if any((OBJECT_STORAGE_ENDPOINT, OBJECT_STORAGE_ACCESS_KEY_ID, OBJECT_STORAGE_SECRET_ACCESS_KEY, OBJECT_STORAGE_BUCKET)) and not OBJECT_STORAGE_ENABLED:
    raise RuntimeError("Set the object storage endpoint, access key, secret key, and bucket together.")

def modes():
    configured = {"sarvam": SARVAM_API_KEY, "meta": META_API_KEY, "groq": GROQ_API_KEY,
                  "nvidia": NVIDIA_API_KEY, "openrouter": OPENROUTER_API_KEY}
    primary = next((name for name in LLM_PROVIDER_ORDER if configured.get(name)), "mock")
    return {
        "llm": primary,
        "voice": VOICE_PROVIDER if voice_ready() else "mock",
        "voice_provider": VOICE_PROVIDER,
        "sarvam_features": "on" if SARVAM_API_KEY else "mock",
        "calendar": "google" if GOOGLE_CLIENT_ID else "mock",
        "google_login": bool(GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET),
        "dev_login": ALLOW_DEV_LOGIN,
        "db": DATABASE_URL.split(":")[0],
    }
ALLOW_DEV_LOGIN = os.getenv("ALLOW_DEV_LOGIN", "1") == "1"   # set 0 in production once Google sign-in is live
# Only these addresses may create an owner or sign in. Empty = no restriction (local dev).
ALLOWED_EMAILS = [x.strip().lower() for x in os.getenv("ALLOWED_EMAILS", "").split(",") if x.strip()]
RATE_LIMIT_PER_MIN = int(os.getenv("RATE_LIMIT_PER_MIN", "30"))  # public chat/voice turns per IP per minute
# The per-minute cap alone lets a script spend real money slowly: one call a second for an hour is
# 3600 model turns and still under 30 a minute. These are the caps that bound the bill.
CHAT_PER_IP_10MIN = int(os.getenv("CHAT_PER_IP_10MIN", "40"))
VOICE_PER_IP_10MIN = int(os.getenv("VOICE_PER_IP_10MIN", "15"))
TURNS_PER_HANDLE_HOUR = int(os.getenv("TURNS_PER_HANDLE_HOUR", "300"))   # chat + voice, per persona
STT_SOCKETS_PER_IP_HOUR = int(os.getenv("STT_SOCKETS_PER_IP_HOUR", "60"))
# Owner notifications go out through Resend because it needs one key and one verified from-address
# and nothing else. With no key set, every send is a logged no-op: the studio still shows the
# count, so the feature degrades to in-app rather than failing.
RESEND_API_KEY = os.getenv("RESEND_API_KEY", "").strip()
NOTIFY_FROM = os.getenv("NOTIFY_FROM", "StandIn <onboarding@resend.dev>").strip()
NOTIFY_EMAIL = os.getenv("NOTIFY_EMAIL", "").strip()   # blank = the owner's own sign-in address
# A question a visitor types is unauthenticated and writes a row, so it is metered twice: per
# visitor per persona, and in total per persona, so one visitor cannot fill another's list.
QUESTION_PER_VISITOR_10MIN = int(os.getenv("QUESTION_PER_VISITOR_10MIN", "10"))
QUESTION_PER_HANDLE_HOUR = int(os.getenv("QUESTION_PER_HANDLE_HOUR", "200"))
MAX_AUDIO_BYTES = int(os.getenv("MAX_AUDIO_BYTES", str(8 * 1024 * 1024)))
MAX_IMAGE_BYTES = int(os.getenv("MAX_IMAGE_BYTES", str(3 * 1024 * 1024)))
MAX_DOC_BYTES = int(os.getenv("MAX_DOC_BYTES", str(10 * 1024 * 1024)))
MAX_TEXT_CHARS = int(os.getenv("MAX_TEXT_CHARS", "1500"))
# A voice call is a real call, so it has real limits and the page states them. Both are enforced
# here, not in the browser, so a stale tab or a hand-built request cannot talk past them.
CALL_MAX_MINUTES = int(os.getenv("CALL_MAX_MINUTES", "10"))     # hard cap per conversation
CALL_SILENCE_SECONDS = int(os.getenv("CALL_SILENCE_SECONDS", "45"))  # no audio this long ends it
SESSION_DAYS = int(os.getenv("SESSION_DAYS", "30"))
DB_POOL_SIZE = int(os.getenv("DB_POOL_SIZE", "2"))
DB_MAX_OVERFLOW = int(os.getenv("DB_MAX_OVERFLOW", "2"))
CORS_ORIGINS = [o.strip().rstrip("/") for o in os.getenv("CORS_ORIGINS", WEB_ORIGIN).split(",") if o.strip()]

# --- Sarvam feature layer (voice-first creation, Sarvam Vision intake, voice debrief) ---
# Kept separate from the speech pipeline settings so the voice port and these features can
# be enabled or debugged independently.
# Key from the environment, or from the private file the vault wrote (see _secret_file above).
SARVAM_API_KEY = _secret_file("SARVAM_API_KEY", SARVAM_API_KEY_FILE)
SARVAM_BASE = os.getenv("SARVAM_BASE_URL", "https://api.sarvam.ai").rstrip("/")
SARVAM_STT_MODEL = os.getenv("SARVAM_STT_MODEL", "saaras:v4")
SARVAM_TTS_MODEL = os.getenv("SARVAM_TTS_MODEL", "bulbul:v4-flash")
SARVAM_TTS_SPEAKER = os.getenv("SARVAM_TTS_SPEAKER", "kavya_hi_conversational")
SARVAM_TTS_FALLBACK_SPEAKER = os.getenv("SARVAM_TTS_FALLBACK_SPEAKER", "kavya_hi_conversational")
SARVAM_LLM_MODEL = os.getenv("SARVAM_LLM_MODEL", "sarvam-105b")
SARVAM_TIMEOUT = float(os.getenv("SARVAM_TIMEOUT", "30"))
