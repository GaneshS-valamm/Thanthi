"""Multi-provider mail delivery engine supporting SMTP, Resend, SendGrid, and Dry-Run."""

from __future__ import annotations

import asyncio
import base64
import binascii
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel

from app.config import settings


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

    @classmethod
    def resolve(cls, overrides: ProviderOverrides | None = None) -> "ResolvedMailConfig":
        ov = overrides or ProviderOverrides()
        return cls(
            provider=(ov.provider or settings.mail_provider or "smtp").strip().lower(),
            smtp_host=(ov.smtp_host or settings.smtp_host or "").strip(),
            smtp_port=ov.smtp_port or settings.smtp_port,
            smtp_username=(ov.smtp_username or settings.smtp_username or "").strip(),
            smtp_password=ov.smtp_password if (ov.smtp_password is not None and ov.smtp_password != "") else settings.smtp_password,
            smtp_use_tls=settings.smtp_use_tls if ov.smtp_use_tls is None else ov.smtp_use_tls,
            smtp_use_ssl=settings.smtp_use_ssl if ov.smtp_use_ssl is None else ov.smtp_use_ssl,
            resend_api_key=(ov.resend_api_key or settings.resend_api_key or "").strip(),
            sendgrid_api_key=(ov.sendgrid_api_key or settings.sendgrid_api_key or "").strip(),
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

    async def __aenter__(self) -> "MailSession":
        self.cfg.validate_for_sending()
        if self.cfg.provider in {"resend", "sendgrid"}:
            self._http = httpx.AsyncClient()
        elif self.cfg.provider == "smtp":
            self._smtp = await asyncio.to_thread(_open_smtp_connection, self.cfg)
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
            return {"mode": "smtp", "to": to_email}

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
