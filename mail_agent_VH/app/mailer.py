"""Multi-provider mail delivery engine supporting SMTP, Resend, SendGrid, and Dry-Run."""

from __future__ import annotations

import asyncio
import base64
import binascii
import imaplib
import logging
import re
import smtplib
import ssl
import time
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel

from app.config import settings

logger = logging.getLogger(__name__)


MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024  # 10 MB per file
MAX_TOTAL_ATTACHMENT_BYTES = 20 * 1024 * 1024  # 20 MB combined


class EmailAttachment(BaseModel):
    """File attachment passed as Base64-encoded content."""

    filename: str
    content_base64: str
    content_type: str = "application/octet-stream"

    def clean_filename(self) -> str:
        name = Path(self.filename.strip()).name
        if not name:
            raise ValueError("Attachment filename cannot be empty.")
        return name

    def clean_base64(self) -> str:
        raw_b64 = self.content_base64.strip()
        if "," in raw_b64 and raw_b64.lower().startswith("data:"):
            raw_b64 = raw_b64.split(",", 1)[1]
        return raw_b64

    def decoded_bytes(self) -> bytes:
        try:
            data = base64.b64decode(self.clean_base64(), validate=True)
        except binascii.Error as exc:
            raise ValueError(f"Invalid Base64 content for attachment '{self.filename}'.") from exc
        if len(data) > MAX_ATTACHMENT_BYTES:
            raise ValueError(f"Attachment '{self.filename}' exceeds the 10 MB limit.")
        return data


def validate_attachments(attachments: list[EmailAttachment] | None) -> list[EmailAttachment]:
    """Validate attachment filenames, Base64 payloads, and size limits."""
    items = list(attachments or [])
    total = 0
    for att in items:
        att.clean_filename()
        total += len(att.decoded_bytes())
        if total > MAX_TOTAL_ATTACHMENT_BYTES:
            raise ValueError("Total attachment size exceeds the 20 MB limit.")
    return items


class ProviderOverrides(BaseModel):
    """Optional runtime overrides from the UI settings panel (falls back to env vars)."""

    provider: str | None = None
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_use_tls: bool | None = None
    smtp_use_ssl: bool | None = None
    imap_save_sent: bool | None = None
    imap_host: str | None = None
    imap_port: int | None = None
    imap_sent_folder: str | None = None
    resend_api_key: str | None = None
    sendgrid_api_key: str | None = None


@dataclass
class ResolvedMailConfig:
    provider: str
    smtp_host: str
    smtp_port: int
    smtp_username: str
    smtp_password: str
    smtp_use_tls: bool
    smtp_use_ssl: bool
    resend_api_key: str
    sendgrid_api_key: str
    imap_save_sent: bool = True
    imap_host: str = ""
    imap_port: int = 993
    imap_sent_folder: str = ""

    @classmethod
    def resolve(cls, overrides: ProviderOverrides | None = None) -> "ResolvedMailConfig":
        ov = overrides or ProviderOverrides()
        smtp_host = (ov.smtp_host or settings.smtp_host or "").strip()
        raw_imap_host = (ov.imap_host if ov.imap_host is not None else settings.imap_host or "").strip()
        return cls(
            provider=(ov.provider or settings.mail_provider or "smtp").strip().lower(),
            smtp_host=smtp_host,
            smtp_port=ov.smtp_port or settings.smtp_port,
            smtp_username=(ov.smtp_username or settings.smtp_username or "").strip(),
            smtp_password=ov.smtp_password if (ov.smtp_password is not None and ov.smtp_password != "") else settings.smtp_password,
            smtp_use_tls=settings.smtp_use_tls if ov.smtp_use_tls is None else ov.smtp_use_tls,
            smtp_use_ssl=settings.smtp_use_ssl if ov.smtp_use_ssl is None else ov.smtp_use_ssl,
            resend_api_key=(ov.resend_api_key or settings.resend_api_key or "").strip(),
            sendgrid_api_key=(ov.sendgrid_api_key or settings.sendgrid_api_key or "").strip(),
            imap_save_sent=settings.imap_save_sent if ov.imap_save_sent is None else ov.imap_save_sent,
            imap_host=_derive_imap_host(smtp_host, raw_imap_host),
            imap_port=ov.imap_port or settings.imap_port,
            imap_sent_folder=(ov.imap_sent_folder if ov.imap_sent_folder is not None else settings.imap_sent_folder or "").strip(),
        )

    def validate_for_sending(self) -> None:
        if self.provider == "smtp":
            if not self.smtp_host or not self.smtp_username or not self.smtp_password:
                raise ValueError(
                    "SMTP credentials are incomplete. Set SMTP_HOST, SMTP_USERNAME, and SMTP_PASSWORD "
                    "(or enter them in Mail Settings)."
                )
        elif self.provider == "resend":
            if not self.resend_api_key:
                raise ValueError("Resend API key is missing. Set RESEND_API_KEY or enter it in Mail Settings.")
        elif self.provider == "sendgrid":
            if not self.sendgrid_api_key:
                raise ValueError("SendGrid API key is missing. Set SENDGRID_API_KEY or enter it in Mail Settings.")
        elif self.provider == "dry_run":
            return
        else:
            raise ValueError(f"Unsupported mail provider: {self.provider}")


def _wrap_html_document(html_body: str) -> str:
    body = (html_body or "<p></p>").strip()
    if "<html" in body.lower():
        return body
    return (
        "<!DOCTYPE html>"
        "<html><head><meta charset=\"utf-8\"></head>"
        "<body style=\"margin:0;padding:0;font-family:Arial,Helvetica,sans-serif;"
        "font-size:14px;line-height:1.55;color:#1f2937;\">"
        f"{body}"
        "</body></html>"
    )


def _build_mime_message(
    from_name: str,
    from_email: str,
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
    reply_to: str | None = None,
    attachments: list[EmailAttachment] | None = None,
) -> EmailMessage:
    msg = EmailMessage()
    clean_from = from_email.strip()
    msg["From"] = formataddr((from_name.strip(), clean_from)) if from_name.strip() else clean_from
    msg["To"] = to_email.strip()
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=clean_from.split("@")[-1] if "@" in clean_from else "virtualizinghumans.ai")
    if reply_to and reply_to.strip() and reply_to.strip().lower() != clean_from.lower():
        msg["Reply-To"] = reply_to.strip()

    msg.set_content(text_body or " ")
    msg.add_alternative(_wrap_html_document(html_body), subtype="html")

    for att in attachments or []:
        ctype = (att.content_type or "application/octet-stream").strip()
        maintype, subtype = ctype.split("/", 1) if "/" in ctype else ("application", "octet-stream")
        msg.add_attachment(
            att.decoded_bytes(),
            maintype=maintype,
            subtype=subtype,
            filename=att.clean_filename(),
        )

    return msg


def _derive_imap_host(smtp_host: str, explicit_imap_host: str = "") -> str:
    explicit = explicit_imap_host.strip()
    if explicit:
        return explicit
    clean_smtp = smtp_host.strip()
    if clean_smtp.lower().startswith("smtp."):
        return "imap." + clean_smtp[5:]
    return ""


def _parse_imap_mailbox_line(line: bytes | str) -> tuple[str, str] | None:
    raw = line.decode("utf-8", errors="replace") if isinstance(line, (bytes, bytearray)) else str(line)
    match = re.match(r'^\(([^)]*)\)\s+(?:"[^"]*"|NIL)\s+(.+)$', raw.strip())
    if not match:
        return None
    flags = match.group(1).lower()
    folder = match.group(2).strip()
    if folder.startswith('"') and folder.endswith('"') and len(folder) >= 2:
        folder = folder[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    return flags, folder


def _quote_imap_mailbox(folder: str) -> str:
    clean = folder.strip()
    if clean.startswith('"') and clean.endswith('"'):
        return clean
    escaped = clean.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _detect_sent_folder(imap_conn: imaplib.IMAP4_SSL, preferred: str = "") -> str:
    if preferred.strip():
        return preferred.strip()
    try:
        status, mailboxes = imap_conn.list()
    except Exception:
        return "Sent"
    if status != "OK" or not mailboxes:
        return "Sent"

    candidates: list[str] = []
    for item in mailboxes:
        if not item:
            continue
        parsed = _parse_imap_mailbox_line(item)
        if not parsed:
            continue
        flags, folder = parsed
        if re.search(r"\\sent\b", flags):
            return folder
        candidates.append(folder)

    priority = ["sent", "inbox.sent", "sent items", "sent messages", "[gmail]/sent mail"]
    lowered = {name.lower(): name for name in candidates}
    for key in priority:
        if key in lowered:
            return lowered[key]
    return "Sent"


class _ImapSentSync:
    """Maintains an IMAP_SSL connection to append copies of SMTP-sent messages to Sent."""

    def __init__(self, cfg: ResolvedMailConfig) -> None:
        self.cfg = cfg
        self._conn: imaplib.IMAP4_SSL | None = None
        self.sent_folder: str = cfg.imap_sent_folder or "Sent"

    def connect(self) -> None:
        context = ssl.create_default_context()
        conn = imaplib.IMAP4_SSL(self.cfg.imap_host, self.cfg.imap_port, timeout=20, ssl_context=context)
        conn.login(self.cfg.smtp_username, self.cfg.smtp_password)
        self._conn = conn
        self.sent_folder = _detect_sent_folder(conn, self.cfg.imap_sent_folder)

    def append_sent(self, raw_message: bytes) -> bool:
        if self._conn is None:
            self.connect()
        assert self._conn is not None
        mailbox = _quote_imap_mailbox(self.sent_folder)
        flags = r"(\Seen)"
        date_time = imaplib.Time2Internaldate(time.time())
        try:
            status, _ = self._conn.append(mailbox, flags, date_time, raw_message)
            return status == "OK"
        except (imaplib.IMAP4.abort, OSError):
            self.close()
            self.connect()
            assert self._conn is not None
            mailbox = _quote_imap_mailbox(self.sent_folder)
            status, _ = self._conn.append(mailbox, flags, date_time, raw_message)
            return status == "OK"

    def close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.logout()
            except Exception:
                pass
            self._conn = None


def _open_smtp_connection(cfg: ResolvedMailConfig) -> smtplib.SMTP:
    context = ssl.create_default_context()
    if cfg.smtp_use_ssl or cfg.smtp_port == 465:
        server: smtplib.SMTP = smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, timeout=25, context=context)
    else:
        server = smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=25)
        server.ehlo()
        if cfg.smtp_use_tls:
            server.starttls(context=context)
            server.ehlo()
    server.login(cfg.smtp_username, cfg.smtp_password)
    return server


def _send_via_smtp_sync(cfg: ResolvedMailConfig, msg: EmailMessage) -> None:
    with _open_smtp_connection(cfg) as server:
        server.send_message(msg)


async def _send_via_resend(
    cfg: ResolvedMailConfig,
    http_client: httpx.AsyncClient,
    from_name: str,
    from_email: str,
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
    reply_to: str | None = None,
    attachments: list[EmailAttachment] | None = None,
) -> dict[str, Any]:
    from_header = f"{from_name.strip()} <{from_email.strip()}>" if from_name.strip() else from_email.strip()
    payload: dict[str, Any] = {
        "from": from_header,
        "to": [to_email.strip()],
        "subject": subject,
        "html": _wrap_html_document(html_body),
        "text": text_body,
    }
    if reply_to and reply_to.strip():
        payload["reply_to"] = reply_to.strip()
    if attachments:
        payload["attachments"] = [
            {
                "filename": att.clean_filename(),
                "content": att.clean_base64(),
                "contentType": (att.content_type or "application/octet-stream").strip(),
            }
            for att in attachments
        ]

    headers = {"Authorization": f"Bearer {cfg.resend_api_key}", "Content-Type": "application/json"}
    resp: httpx.Response | None = None
    for attempt in range(3):
        resp = await http_client.post(
            "https://api.resend.com/emails",
            headers=headers,
            json=payload,
            timeout=25.0,
        )
        if resp.status_code != 429 or attempt == 2:
            break
        retry_after = resp.headers.get("Retry-After", "").strip()
        try:
            wait_s = min(5.0, max(0.6, float(retry_after)))
        except ValueError:
            wait_s = 1.0 * (attempt + 1)
        await asyncio.sleep(wait_s)

    assert resp is not None
    if resp.status_code >= 400:
        raise RuntimeError(f"Resend API error ({resp.status_code}): {resp.text}")
    return resp.json()


async def _send_via_sendgrid(
    cfg: ResolvedMailConfig,
    http_client: httpx.AsyncClient,
    from_name: str,
    from_email: str,
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
    reply_to: str | None = None,
    attachments: list[EmailAttachment] | None = None,
) -> dict[str, Any]:
    from_obj: dict[str, str] = {"email": from_email.strip()}
    if from_name.strip():
        from_obj["name"] = from_name.strip()

    payload: dict[str, Any] = {
        "personalizations": [{"to": [{"email": to_email.strip()}]}],
        "from": from_obj,
        "subject": subject,
        "content": [
            {"type": "text/plain", "value": text_body or " "},
            {"type": "text/html", "value": _wrap_html_document(html_body)},
        ],
    }
    if reply_to and reply_to.strip():
        payload["reply_to"] = {"email": reply_to.strip()}
    if attachments:
        payload["attachments"] = [
            {
                "content": att.clean_base64(),
                "type": (att.content_type or "application/octet-stream").strip(),
                "filename": att.clean_filename(),
                "disposition": "attachment",
            }
            for att in attachments
        ]

    resp = await http_client.post(
        "https://api.sendgrid.com/v3/mail/send",
        headers={"Authorization": f"Bearer {cfg.sendgrid_api_key}", "Content-Type": "application/json"},
        json=payload,
        timeout=25.0,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"SendGrid API error ({resp.status_code}): {resp.text}")
    return {"status_code": resp.status_code, "message_id": resp.headers.get("X-Message-Id")}


class MailSession:
    """Reusable session for sending one or many emails efficiently."""

    def __init__(self, cfg: ResolvedMailConfig) -> None:
        self.cfg = cfg
        self._http: httpx.AsyncClient | None = None
        self._smtp: smtplib.SMTP | None = None
        self._imap_sync: _ImapSentSync | None = None
        self._imap_disabled: bool = False

    def _init_imap_sync(self) -> None:
        if not (self.cfg.imap_save_sent and self.cfg.imap_host) or self._imap_disabled:
            return
        sync = _ImapSentSync(self.cfg)
        try:
            sync.connect()
            self._imap_sync = sync
        except Exception as exc:
            logger.warning("Could not connect to IMAP Sent folder (%s:%s): %s", self.cfg.imap_host, self.cfg.imap_port, exc)
            self._imap_disabled = True
            sync.close()

    def _save_to_sent_sync(self, raw_message: bytes) -> bool:
        if not (self.cfg.imap_save_sent and self.cfg.imap_host) or self._imap_disabled:
            return False
        try:
            if self._imap_sync is None:
                self._init_imap_sync()
            if self._imap_sync is None:
                return False
            return self._imap_sync.append_sent(raw_message)
        except Exception as exc:
            logger.warning("Could not append sent email to IMAP Sent folder: %s", exc)
            return False

    async def __aenter__(self) -> "MailSession":
        self.cfg.validate_for_sending()
        if self.cfg.provider in {"resend", "sendgrid"}:
            self._http = httpx.AsyncClient()
        elif self.cfg.provider == "smtp":
            self._smtp = await asyncio.to_thread(_open_smtp_connection, self.cfg)
            if self.cfg.imap_save_sent and self.cfg.imap_host:
                await asyncio.to_thread(self._init_imap_sync)
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self._http is not None:
            await self._http.aclose()
            self._http = None
        if self._smtp is not None:
            try:
                await asyncio.to_thread(self._smtp.quit)
            except Exception:
                pass
            self._smtp = None
        if self._imap_sync is not None:
            await asyncio.to_thread(self._imap_sync.close)
            self._imap_sync = None

    async def send(
        self,
        *,
        from_name: str,
        from_email: str,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
        reply_to: str | None = None,
        attachments: list[EmailAttachment] | None = None,
    ) -> dict[str, Any]:
        if self.cfg.provider == "dry_run":
            await asyncio.sleep(0.03)
            return {"mode": "dry_run", "to": to_email, "attachments": len(attachments or [])}

        if self.cfg.provider == "smtp":
            msg = _build_mime_message(
                from_name,
                from_email,
                to_email,
                subject,
                html_body,
                text_body,
                reply_to,
                attachments=attachments,
            )
            try:
                if self._smtp is None:
                    self._smtp = await asyncio.to_thread(_open_smtp_connection, self.cfg)
                await asyncio.to_thread(self._smtp.send_message, msg)
            except smtplib.SMTPServerDisconnected:
                # Reconnect once if the server closed the idle socket
                self._smtp = await asyncio.to_thread(_open_smtp_connection, self.cfg)
                await asyncio.to_thread(self._smtp.send_message, msg)
            saved_to_sent = await asyncio.to_thread(self._save_to_sent_sync, msg.as_bytes())
            return {"mode": "smtp", "to": to_email, "saved_to_sent": saved_to_sent}

        if self._http is None:
            self._http = httpx.AsyncClient()

        if self.cfg.provider == "resend":
            return await _send_via_resend(
                self.cfg,
                self._http,
                from_name,
                from_email,
                to_email,
                subject,
                html_body,
                text_body,
                reply_to,
                attachments=attachments,
            )

        if self.cfg.provider == "sendgrid":
            return await _send_via_sendgrid(
                self.cfg,
                self._http,
                from_name,
                from_email,
                to_email,
                subject,
                html_body,
                text_body,
                reply_to,
                attachments=attachments,
            )

        raise ValueError(f"Unsupported provider: {self.cfg.provider}")


async def test_mail_connection(overrides: ProviderOverrides | None = None) -> dict[str, Any]:
    """Validate provider configuration and test connection where supported."""
    cfg = ResolvedMailConfig.resolve(overrides)
    cfg.validate_for_sending()

    if cfg.provider == "dry_run":
        return {"ok": True, "provider": "dry_run", "message": "Dry-run mode is active (no real emails sent)."}

    if cfg.provider == "smtp":
        def _check() -> None:
            with _open_smtp_connection(cfg) as server:
                server.noop()

        await asyncio.to_thread(_check)
        return {
            "ok": True,
            "provider": "smtp",
            "message": f"Connected & authenticated to {cfg.smtp_host}:{cfg.smtp_port} as {cfg.smtp_username}.",
        }

    if cfg.provider == "resend":
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                "https://api.resend.com/domains",
                headers={"Authorization": f"Bearer {cfg.resend_api_key}"},
                timeout=15.0,
            )
            if resp.status_code == 401 and "only send emails" in resp.text.lower():
                return {
                    "ok": True,
                    "provider": "resend",
                    "message": "Resend sending-only API key configured (ready to send).",
                }
            if resp.status_code >= 400:
                raise RuntimeError(f"Resend auth failed ({resp.status_code}): {resp.text}")
        return {"ok": True, "provider": "resend", "message": "Resend API key verified."}

    if cfg.provider == "sendgrid":
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                "https://api.sendgrid.com/v3/user/profile",
                headers={"Authorization": f"Bearer {cfg.sendgrid_api_key}"},
                timeout=15.0,
            )
            if resp.status_code >= 400:
                raise RuntimeError(f"SendGrid auth failed ({resp.status_code}): {resp.text}")
        return {"ok": True, "provider": "sendgrid", "message": "SendGrid API key verified."}

    raise ValueError(f"Unsupported provider: {cfg.provider}")


async def send_single_email(
    *,
    from_name: str,
    from_email: str,
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str,
    reply_to: str | None = None,
    attachments: list[EmailAttachment] | None = None,
    overrides: ProviderOverrides | None = None,
) -> dict[str, Any]:
    validated_attachments = validate_attachments(attachments)
    cfg = ResolvedMailConfig.resolve(overrides)
    async with MailSession(cfg) as session:
        return await session.send(
            from_name=from_name,
            from_email=from_email,
            to_email=to_email,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
            reply_to=reply_to,
            attachments=validated_attachments,
        )
