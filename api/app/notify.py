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
    lines = ["You're booked.", "", label, f"With: {who}"]
    if topic: lines.append(f"About: {topic}")
    if meet: lines.append(f"Meet: {meet}")
    lines += ["", f"Manage or cancel (no account needed): {manage_url}", "", "StandIn"]
    text = "\n".join(lines)
    return send_to(owner_id, email, f"Booked: {label} with {who}", text,
                   _guest_html(name, who, label, topic, meet, manage_url))


def _guest_html(name: str, who: str, label: str, topic: str, meet: str, manage_url: str) -> str:
    """The visitor's confirmation: flat brand colours, the real logo, and nothing that is not needed.

    Solid colour blocks only, no gradients and no shadows doing decoration. Table layout and inline
    styles because Gmail drops <style> blocks and Outlook ignores most modern CSS.
    """
    ink, soft, mute, canvas, paper = "#191926", "#4b4c59", "#73737f", "#f5f0e6", "#ffffff"
    rule, accent = "#d8d0c4", "#6a51a4"
    logo = f"{config.WEB_ORIGIN}/brand/mark-email.png"
    key = ("padding:9px 0;font:600 11px/1.2 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;"
           "letter-spacing:.08em;text-transform:uppercase;color:" + mute + ";width:70px;vertical-align:top;")
    val = ("padding:9px 0;border-top:1px solid " + rule + ";font:400 15px/1.35 -apple-system,Segoe UI,"
           "Roboto,Helvetica,Arial,sans-serif;color:" + ink + ";")
    def row(k, v):
        return (f'<tr><td style="{key}">{k}</td><td style="{val}">{v}</td></tr>')
    meet_row = row("Meet", f'<a href="{meet}" style="color:{accent};text-decoration:none;">{meet.replace("https://", "")}</a>') if meet else ""
    topic_row = row("About", topic) if topic else ""
    strip = "".join(f'<td style="width:25%;height:6px;background:{c};font-size:0;line-height:0;">&nbsp;</td>'
                    for c in ("#6a51a4", "#176e4a", "#a44c1d", "#1f689d"))
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Booked: {label}</title></head>
<body style="margin:0;padding:0;background:{canvas};">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{canvas};">
<tr><td align="center" style="padding:20px 12px;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:520px;background:{paper};border-radius:14px;overflow:hidden;">
    <tr><td style="padding:0;"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>{strip}</tr></table></td></tr>
    <tr><td style="padding:18px 22px 0;">
      <table role="presentation" cellpadding="0" cellspacing="0"><tr>
        <td style="padding-right:9px;"><img src="{logo}" width="28" height="28" alt="" style="display:block;border:0;width:28px;height:28px;"></td>
        <td style="font:600 15px/28px -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;letter-spacing:-.01em;color:{ink};">StandIn</td>
      </tr></table>
    </td></tr>
    <tr><td style="padding:16px 22px 0;">
      <h1 style="margin:0 0 2px;font:600 26px/1.2 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;letter-spacing:-.02em;color:{ink};">You&rsquo;re booked.</h1>
      <p style="margin:0 0 14px;font:400 15px/1.4 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:{soft};">{label}</p>
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
        {row("With", who)}
        {topic_row}
        {meet_row}
      </table>
    </td></tr>
    <tr><td style="padding:18px 22px 0;">
      <table role="presentation" cellpadding="0" cellspacing="0"><tr>
        <td style="border-radius:11px;background:{accent};">
          <a href="{manage_url}" style="display:inline-block;padding:12px 20px;font:600 15px/1 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:{paper};text-decoration:none;border-radius:11px;">Manage booking</a>
        </td></tr></table>
      <p style="margin:9px 0 0;font:400 12px/1.4 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:{mute};">No account needed.</p>
    </td></tr>
    <tr><td style="padding:16px 22px 18px;">
      <p style="margin:0;font:400 11.5px/1.45 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:{mute};">You booked this on {who}&rsquo;s page.</p>
    </td></tr>
  </table>
</td></tr></table>
</body></html>"""
