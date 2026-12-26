"""Telling the owner something arrived.

Two layers, on purpose. The studio always counts what is new since the owner last looked, which
works with no third party at all. Email is the part that reaches them while they are away, and it
sits behind one key: with RESEND_API_KEY set, sends go out; without it, every send is a logged
no-op so nothing about the product breaks and nothing is claimed that did not happen.
"""
import logging
import httpx
from . import config

log = logging.getLogger("proxy.notify")

def enabled() -> bool:
    return bool(config.RESEND_API_KEY)

def _send(to: str, subject: str, text: str) -> bool:
    if not (config.RESEND_API_KEY and to):
        log.info("notify skipped (no key or no address): %s", subject)
        return False
    try:
        r = httpx.post("https://api.resend.com/emails", timeout=10,
                       headers={"Authorization": f"Bearer {config.RESEND_API_KEY}", "Content-Type": "application/json"},
                       json={"from": config.NOTIFY_FROM, "to": [to], "subject": subject, "text": text})
        if r.is_error:
            log.warning("notify failed: %s %s", r.status_code, (r.text or "")[:200])
            return False
        return True
    except Exception:
        log.warning("notify failed: request error", exc_info=True)
        return False

def owner_address(owner) -> str:
    return (config.NOTIFY_EMAIL or getattr(owner, "email", "") or "").strip()

def booking_arrived(owner, persona, guest: str, email: str, label: str, topic: str, on_calendar: bool) -> bool:
    where = "on your calendar" if on_calendar else "saved in StandIn only, your calendar did not confirm it"
    return _send(owner_address(owner), f"New booking: {guest} — {label}",
                 f"{guest} ({email}) booked {label} with {persona.name}.\n\n"
                 f"About: {topic or 'no topic given'}\nStatus: {where}\n\n"
                 f"Open your studio to cancel or move it: {config.WEB_ORIGIN}/studio/bookings")

def lead_arrived(owner, persona, name: str, contact: str, intent: str) -> bool:
    return _send(owner_address(owner), f"New lead: {name or contact}",
                 f"{name or 'Someone'} ({contact}) came through {persona.name}'s page.\n\n"
                 f"What they wanted: {intent or 'not stated'}\n\n{config.WEB_ORIGIN}/studio/leads")

def question_arrived(owner, persona, text: str) -> bool:
    return _send(owner_address(owner), "Your StandIn could not answer a question",
                 f"A visitor asked: {text}\n\nAnswer it once and it stops being a gap:\n"
                 f"{config.WEB_ORIGIN}/studio/gaps")
