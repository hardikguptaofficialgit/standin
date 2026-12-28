"""Telling the owner something arrived.

Email goes out through the owner's own Google connection, from their own address, so nothing new
has to be signed up for and the mail comes from a sender a visitor will recognise. The Google
grant this app asks for does not include a Gmail send scope today, so a send that is not permitted
fails cleanly and is reported as such rather than being retried or faked.
"""
import base64
import logging
import secrets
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

def _rfc822_html(sender: str, to: str, subject: str, text: str, html: str) -> str:
    """Multipart/alternative: plain text first, HTML second, both base64 so no line wraps.

    Table layout and inline styles only. Gmail strips <style> blocks in some clients and Outlook
    ignores most modern CSS, so nothing here depends on either.
    """
    b = "standin-" + secrets.token_hex(8)
    def part(ctype, body):
        raw = base64.b64encode(body.encode("utf-8")).decode("ascii")
        return (f"Content-Type: {ctype}; charset=UTF-8\r\nContent-Transfer-Encoding: base64\r\n\r\n"
                + "\r\n".join(raw[i:i + 76] for i in range(0, len(raw), 76)) + "\r\n")
    head = [f"From: {sender}", f"To: {to}", f"Subject: {subject}", "MIME-Version: 1.0",
            f'Content-Type: multipart/alternative; boundary="{b}"', ""]
    return "\r\n".join(head) + f"--{b}\r\n" + part("text/plain", text) + f"--{b}\r\n" + part("text/html", html) + f"--{b}--\r\n"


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


def send_to(owner_id: str, to: str, subject: str, text: str, html: str = "") -> dict:
    """Send one email from the owner to an arbitrary address (the visitor who booked).

    Same Google connection and the same grant as everything else: it goes out from the owner's own
    address, so the visitor sees a sender they recognise and nothing new has to be signed up for.
    """
    s = SessionLocal()
    try:
        owner = s.get(Owner, owner_id) if owner_id else None
        if not owner or not (to or "").strip(): return {"sent": False, "reason": "no_owner"}
        to = to.strip()
        token = calendar_svc.google_access_token(owner, s)
        if not token: return {"sent": False, "reason": "no_grant"}
        sender = owner_address(owner) or to
        raw = base64.urlsafe_b64encode((_rfc822_html(sender, to, subject, text, html) if html
                                        else _rfc822(sender, to, subject, text)).encode("utf-8")).decode("ascii")
        r = httpx.post(GMAIL_SEND, timeout=15, headers={"Authorization": f"Bearer {token}"}, json={"raw": raw})
        if r.is_error:
            body = (r.text or "")[:300]
            log.warning("gmail send failed: %s %s", r.status_code, body)
            reason = "no_scope" if (r.status_code == 403 and ("insufficient" in body.lower() or "scope" in body.lower())) else "failed"
            return {"sent": False, "reason": reason, "status": r.status_code, "detail": body}
        return {"sent": True, "reason": "sent", "id": (r.json() or {}).get("id", "")}
    except Exception:
        log.warning("gmail send failed", exc_info=True)
        return {"sent": False, "reason": "failed"}
    finally:
        s.close()


def guest_confirmation(owner_id, persona_name: str, guest: str, email: str, label: str, topic: str,
                       manage_url: str, meet: str = "") -> dict:
    """The visitor's own copy: what they booked, and the one link that lets them move or drop it."""
    if not (email or "").strip(): return {"sent": False, "reason": "no_owner"}
    name = (guest or "").strip().split(" ")[0] or "there"
    who = persona_name or "StandIn"
    lines = [f"Hi {name},", "", f"Your call with {who} is booked.", "",
             f"When: {label}", f"With: {who}"]
    if topic: lines.append(f"About: {topic}")
    if meet: lines.append(f"Meet link: {meet}")
    lines += ["", "Move or cancel it here (no account needed):", manage_url, "",
              "Keep this email: that link is the only way back to your booking.", "", "StandIn"]
    text = "\n".join(lines)
    return send_to(owner_id, email, f"Booked: {label} with {who}", text,
                   _guest_html(name, who, label, topic, meet, manage_url))


def _guest_html(name: str, who: str, label: str, topic: str, meet: str, manage_url: str) -> str:
    ink, soft, mute, canvas, paper = "#12100e", "#4a443c", "#8a8178", "#faf7f2", "#ffffff"
    accent, line = "#12100e", "#e7e1d6"
    row = "padding:10px 0;border-bottom:1px solid " + line + ";font-size:15px;color:" + ink + ";"
    key = "padding:10px 0;border-bottom:1px solid " + line + ";font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:" + mute + ";width:88px;vertical-align:top;"
    meet_row = (f'<tr><td style="{key}">Meet</td><td style="{row}"><a href="{meet}" style="color:{ink};">{meet.replace("https://", "")}</a></td></tr>' if meet else "")
    topic_row = (f'<tr><td style="{key}">About</td><td style="{row}">{topic}</td></tr>' if topic else "")
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Booked: {label}</title></head>
<body style="margin:0;padding:0;background:{canvas};">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{canvas};">
<tr><td align="center" style="padding:24px 12px;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background:{paper};border:1px solid {line};border-radius:16px;">
    <tr><td style="padding:20px 24px;border-bottom:1px solid {line};">
      <span style="font:600 15px/1.2 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;letter-spacing:-.01em;color:{ink};">StandIn</span>
    </td></tr>
    <tr><td style="padding:24px 24px 8px;">
      <p style="margin:0 0 6px;font:400 13px/1.4 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:{mute};">Hi {name},</p>
      <h1 style="margin:0 0 4px;font:600 24px/1.25 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;letter-spacing:-.02em;color:{ink};">You&rsquo;re booked.</h1>
      <p style="margin:0 0 18px;font:400 15px/1.5 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:{soft};">{label} with {who}.</p>
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;">
        <tr><td style="{key}">When</td><td style="{row}">{label}</td></tr>
        <tr><td style="{key}">With</td><td style="{row}">{who}</td></tr>
        {topic_row}
        {meet_row}
      </table>
    </td></tr>
    <tr><td style="padding:22px 24px 6px;">
      <table role="presentation" cellpadding="0" cellspacing="0"><tr>
        <td style="border-radius:12px;background:{accent};">
          <a href="{manage_url}" style="display:inline-block;padding:13px 22px;font:600 15px/1 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:{paper};text-decoration:none;border-radius:12px;">Move or cancel</a>
        </td></tr></table>
      <p style="margin:12px 0 0;font:400 13px/1.5 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:{mute};">No account needed. That link is the only way back to your booking, so keep this email.</p>
    </td></tr>
    <tr><td style="padding:20px 24px 24px;">
      <p style="margin:0;padding-top:16px;border-top:1px solid {line};font:400 12px/1.5 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:{mute};">Sent because you booked a call on {who}&rsquo;s page. Replies go to {who}.</p>
    </td></tr>
  </table>
</td></tr></table>
</body></html>"""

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
