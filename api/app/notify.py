"""Telling the owner something arrived.

Email goes out through the owner's own Google connection, from their own address, so nothing new
has to be signed up for and the mail comes from a sender a visitor will recognise. The Google
grant this app asks for does not include a Gmail send scope today, so a send that is not permitted
fails cleanly and is reported as such rather than being retried or faked.
"""
import base64
import logging
import httpx
from . import calendar_svc, config
from .db import SessionLocal, Owner

log = logging.getLogger("proxy.notify")
GMAIL_SEND = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"

def owner_address(owner) -> str:
    return (config.NOTIFY_EMAIL or getattr(owner, "email", "") or "").strip()

def _rfc822(sender: str, to: str, subject: str, text: str) -> str:
    lines = [f"From: {sender}", f"To: {to}", f"Subject: {subject}", "MIME-Version: 1.0",
             'Content-Type: text/plain; charset="UTF-8"', "", text]
    return "\r\n".join(lines)

def send(owner_id: str, subject: str, text: str) -> dict:
    """Send one email to the owner from the owner. Returns {sent, reason}.

    reason is one of: sent | no_owner | no_grant | no_scope | failed.
    """
    s = SessionLocal()
    try:
        owner = s.get(Owner, owner_id) if owner_id else None
        if not owner: return {"sent": False, "reason": "no_owner"}
        to = owner_address(owner)
        if not to: return {"sent": False, "reason": "no_owner"}
        token = calendar_svc.google_access_token(owner, s)
        if not token: return {"sent": False, "reason": "no_grant"}
        sender = to if not config.NOTIFY_EMAIL else (owner.email or to)
        raw = base64.urlsafe_b64encode(_rfc822(sender, to, subject, text).encode("utf-8")).decode("ascii")
        r = httpx.post(GMAIL_SEND, timeout=15, headers={"Authorization": f"Bearer {token}"}, json={"raw": raw})
        if r.is_error:
            body = (r.text or "")[:300]
            log.warning("gmail send failed: %s %s", r.status_code, body)
            reason = "no_scope" if (r.status_code == 403 and ("insufficient" in body.lower() or "scope" in body.lower())) else "failed"
            return {"sent": False, "reason": reason, "status": r.status_code, "detail": body}
        return {"sent": True, "reason": "sent"}
    except Exception:
        log.warning("gmail send failed", exc_info=True)
        return {"sent": False, "reason": "failed"}
    finally:
        s.close()

def booking_arrived(owner_id, persona_name: str, guest: str, email: str, label: str, topic: str, on_calendar: bool) -> dict:
    where = "on your calendar" if on_calendar else "saved in StandIn only, your calendar did not confirm it"
    return send(owner_id, f"New booking: {guest} - {label}",
                f"{guest} ({email}) booked {label} with {persona_name}.\n\n"
                f"About: {topic or 'no topic given'}\nStatus: {where}\n\n"
                f"Open your studio to cancel or move it: {config.WEB_ORIGIN}/studio/bookings")

def lead_arrived(owner_id, persona_name: str, name: str, contact: str, intent: str) -> dict:
    return send(owner_id, f"New lead: {name or contact}",
                f"{name or 'Someone'} ({contact}) came through {persona_name}'s page.\n\n"
                f"What they wanted: {intent or 'not stated'}\n\n{config.WEB_ORIGIN}/studio/leads")

def question_arrived(owner_id, persona_name: str, text: str) -> dict:
    return send(owner_id, "Your StandIn could not answer a question",
                f"A visitor asked: {text}\n\nAnswer it once and it stops being a gap:\n"
                f"{config.WEB_ORIGIN}/studio/gaps")
