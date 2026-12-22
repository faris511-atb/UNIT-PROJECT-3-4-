"""Send the site's emails with the Mailjet API (HTTPS) instead of SMTP.

Why: Railway's free / trial / hobby plans block SMTP (Gmail's port 587), so the e-tickets could not leave the server.
An email API sends over HTTPS (port 443), which is never blocked. Mailjet's free plan: 6,000 emails a month,
200 a day, and it keeps the inline images (cid:), so the QR tickets, the logo and the poster show inside the email.

It is a normal Django email backend: the emails are built exactly as before (bookings/emails.py, the password codes),
only the way they leave changes. settings.py picks it when MAILJET_API_KEY and MAILJET_SECRET_KEY are set
(on the server, in Railway > Variables); without them the site uses Gmail SMTP (on your computer) or the console.

    MAILJET_API_KEY      Mailjet > Account settings > API keys: the API key
    MAILJET_SECRET_KEY   the secret key next to it
    DEFAULT_FROM_EMAIL   optional: "ClassicCinema <you@gmail.com>"; the address must be a verified sender in Mailjet
"""

import base64
from email.mime.base import MIMEBase
from email.utils import parseaddr

import requests
from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

SEND_URL = "https://api.mailjet.com/v3.1/send"


class EmailAPIError(OSError):
    """Mailjet could not send now (network, 429, 5xx): worth one more try."""


class EmailAPIRejected(EmailAPIError):
    """Mailjet refused the email (wrong keys, unverified sender, bad address): trying again won't help."""


def person(address: str) -> dict:
    """ "ClassicCinema <a@b.com>" -> {"Email": "a@b.com", "Name": "ClassicCinema"}"""
    name, email = parseaddr(address)
    return {"Email": email, "Name": name} if name else {"Email": email}


def file_entry(content: bytes, mimetype: str, filename: str) -> dict:
    return {"ContentType": mimetype, "Filename": filename, "Base64Content": base64.b64encode(content).decode("ascii")}


def to_mailjet(message) -> dict:
    """One Django EmailMessage / EmailMultiAlternatives -> one message of Mailjet's Send API v3.1."""
    data = {"From": person(message.from_email), "To": [person(a) for a in message.to], "Subject": message.subject}
    if message.cc:
        data["Cc"] = [person(a) for a in message.cc]
    if message.bcc:
        data["Bcc"] = [person(a) for a in message.bcc]
    if message.reply_to:
        data["ReplyTo"] = person(message.reply_to[0])
    if message.content_subtype == "html":
        data["HTMLPart"] = message.body
    else:
        data["TextPart"] = message.body
    for content, mimetype in getattr(message, "alternatives", []):
        if mimetype == "text/html":
            data["HTMLPart"] = content

    inline, attached = [], []
    for item in message.attachments:
        if isinstance(item, MIMEBase):                      # e.g. the QR images: MIMEImage with a Content-ID
            content = item.get_payload(decode=True) or b""
            cid = (item.get("Content-ID") or "").strip().strip("<>")
            filename = item.get_filename() or (f"{cid}.{item.get_content_subtype()}" if cid else "attachment")
            entry = file_entry(content, item.get_content_type(), filename)
            if cid:
                entry["ContentID"] = cid                    # shown where the HTML has <img src="cid:...">
                inline.append(entry)
            else:
                attached.append(entry)
        else:                                               # (filename, content, mimetype)
            filename, content, mimetype = item
            if isinstance(content, str):
                content = content.encode("utf-8")
            attached.append(file_entry(content, mimetype or "application/octet-stream", filename or "attachment"))
    if inline:
        data["InlinedAttachments"] = inline
    if attached:
        data["Attachments"] = attached
    headers = {k: v for k, v in (message.extra_headers or {}).items()
               if k.lower() not in ("from", "to", "cc", "bcc", "reply-to", "subject")}
    if headers:
        data["Headers"] = headers
    return data


def error_text(response) -> str:
    """The reason Mailjet gives (never the keys)."""
    try:
        body = response.json()
    except ValueError:
        return f"Mailjet answered {response.status_code}"
    reason = body.get("ErrorMessage", "") if isinstance(body, dict) else ""
    for message in (body.get("Messages", []) if isinstance(body, dict) else []):
        for error in message.get("Errors", []):
            reason = error.get("ErrorMessage", "") or reason
            break
    return f"Mailjet answered {response.status_code}" + (f": {reason}" if reason else "")


class MailjetEmailBackend(BaseEmailBackend):
    def __init__(self, fail_silently=False, **kwargs):
        super().__init__(fail_silently=fail_silently, **kwargs)
        self.auth = (settings.MAILJET_API_KEY, settings.MAILJET_SECRET_KEY)
        self.timeout = getattr(settings, "EMAIL_TIMEOUT", None) or 20

    def send_messages(self, email_messages) -> int:
        sent = 0
        for message in email_messages:
            if not message.recipients():
                continue
            try:
                self.send_one(message)
                sent += 1
            except Exception:
                if not self.fail_silently:
                    raise
        return sent

    def send_one(self, message) -> None:
        try:
            response = requests.post(SEND_URL, json={"Messages": [to_mailjet(message)]}, auth=self.auth,
                                     timeout=self.timeout)
        except requests.RequestException as error:
            raise EmailAPIError(f"Mailjet could not be reached: {error.__class__.__name__}") from error
        if response.status_code in (400, 401, 403):
            raise EmailAPIRejected(error_text(response))
        if response.status_code >= 300:
            raise EmailAPIError(error_text(response))
        statuses = [m.get("Status") for m in response.json().get("Messages", [])]
        if statuses and any(status != "success" for status in statuses):
            raise EmailAPIRejected(error_text(response))
