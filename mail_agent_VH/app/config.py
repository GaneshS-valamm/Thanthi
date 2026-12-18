"""Application configuration loaded from environment variables and optional .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
RENDER_SECRETS_DIR = Path("/etc/secrets")
load_dotenv(BASE_DIR / ".env")
load_dotenv(RENDER_SECRETS_DIR / ".env")


def _get_env(*keys: str, default: str = "") -> str:
    """Read the first non-empty env var, tolerating whitespace in key names or Render secret files."""
    for key in keys:
        val = os.getenv(key)
        if val is not None and val != "":
            return val

    normalized = {k.strip().upper(): v for k, v in os.environ.items() if v != ""}
    for key in keys:
        val = normalized.get(key.upper())
        if val is not None and val != "":
            return val

    if RENDER_SECRETS_DIR.is_dir():
        for key in keys:
            secret_file = RENDER_SECRETS_DIR / key
            if secret_file.is_file():
                text = secret_file.read_text(encoding="utf-8").strip()
                if text:
                    return text

    return default


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_int(value: str | None, default: int) -> int:
    if value is None or not value.strip():
        return default
    try:
        return int(value.strip())
    except ValueError:
        return default


def _parse_float(value: str | None, default: float) -> float:
    if value is None or not value.strip():
        return default
    try:
        return float(value.strip())
    except ValueError:
        return default


@dataclass
class Settings:
    default_from_name: str
    default_from_email: str
    default_reply_to: str
    mail_provider: str
    smtp_host: str
    smtp_port: int
    smtp_username: str
    smtp_password: str
    smtp_use_tls: bool
    smtp_use_ssl: bool
    imap_save_sent: bool
    imap_host: str
    imap_port: int
    imap_sent_folder: str
    resend_api_key: str
    sendgrid_api_key: str
    send_delay_seconds: float
    max_recipients_per_campaign: int
    ai_provider: str
    gemini_api_key: str
    gemini_model: str
    vertex_project_id: str
    vertex_location: str
    vertex_model: str
    vertex_api_key: str
    vertex_access_token: str
    openai_api_key: str
    openai_model: str

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            default_from_name=_get_env("DEFAULT_FROM_NAME", default="Virtualizing Humans"),
            default_from_email=_get_env("DEFAULT_FROM_EMAIL", default="askus@virtualizinghumans.ai"),
            default_reply_to=_get_env("DEFAULT_REPLY_TO", default="askus@virtualizinghumans.ai"),
            mail_provider=_get_env("MAIL_PROVIDER", default="smtp").strip().lower() or "smtp",
            smtp_host=_get_env("SMTP_HOST", default="smtp.hostinger.com").strip(),
            smtp_port=_parse_int(_get_env("SMTP_PORT"), 465),
            smtp_username=_get_env("SMTP_USERNAME", "SMTP_USER", "MAIL_USERNAME", default="askus@virtualizinghumans.ai").strip(),
            smtp_password=_get_env("SMTP_PASSWORD", "SMTP_PASS", "MAIL_PASSWORD", "EMAIL_PASSWORD"),
            smtp_use_tls=_parse_bool(_get_env("SMTP_USE_TLS") or None, False),
            smtp_use_ssl=_parse_bool(_get_env("SMTP_USE_SSL") or None, True),
            imap_save_sent=_parse_bool(_get_env("IMAP_SAVE_SENT") or None, True),
            imap_host=_get_env("IMAP_HOST").strip(),
            imap_port=_parse_int(_get_env("IMAP_PORT"), 993),
            imap_sent_folder=_get_env("IMAP_SENT_FOLDER").strip(),
            resend_api_key=_get_env("RESEND_API_KEY", "RESEND_KEY").strip(),
            sendgrid_api_key=_get_env("SENDGRID_API_KEY").strip(),
            send_delay_seconds=max(0.0, _parse_float(_get_env("SEND_DELAY_SECONDS"), 0.5)),
            max_recipients_per_campaign=max(1, _parse_int(_get_env("MAX_RECIPIENTS_PER_CAMPAIGN"), 500)),
            ai_provider=_get_env("AI_PROVIDER", default="auto").strip().lower() or "auto",
            gemini_api_key=_get_env("GEMINI_API_KEY").strip(),
            gemini_model=_get_env("GEMINI_MODEL", default="gemini-3.5-flash-lite").strip(),
            vertex_project_id=_get_env("VERTEX_PROJECT_ID").strip(),
            vertex_location=_get_env("VERTEX_LOCATION", default="us-central1").strip(),
            vertex_model=_get_env("VERTEX_MODEL", default="gemini-3.5-flash-lite").strip(),
            vertex_api_key=_get_env("VERTEX_API_KEY").strip(),
            vertex_access_token=_get_env("VERTEX_ACCESS_TOKEN").strip(),
            openai_api_key=_get_env("OPENAI_API_KEY").strip(),
            openai_model=_get_env("OPENAI_MODEL", default="gpt-4o-mini").strip(),
        )

    def to_public_dict(self) -> dict:
        """Return safe configuration metadata without exposing secrets."""
        return {
            "default_from_name": self.default_from_name,
            "default_from_email": self.default_from_email,
            "default_reply_to": self.default_reply_to,
            "mail_provider": self.mail_provider,
            "smtp_host": self.smtp_host,
            "smtp_port": self.smtp_port,
            "smtp_username": self.smtp_username,
            "smtp_use_tls": self.smtp_use_tls,
            "smtp_use_ssl": self.smtp_use_ssl,
            "imap_save_sent": self.imap_save_sent,
            "imap_host": self.imap_host,
            "imap_port": self.imap_port,
            "smtp_password_configured": bool(self.smtp_password),
            "resend_configured": bool(self.resend_api_key),
            "sendgrid_configured": bool(self.sendgrid_api_key),
            "send_delay_seconds": self.send_delay_seconds,
            "max_recipients_per_campaign": self.max_recipients_per_campaign,
            "ai_provider": self.ai_provider,
            "gemini_configured": bool(self.gemini_api_key),
            "gemini_model": self.gemini_model,
            "vertex_configured": bool((self.vertex_project_id and self.vertex_access_token) or self.vertex_api_key),
            "vertex_project_id": self.vertex_project_id,
            "vertex_location": self.vertex_location,
            "vertex_model": self.vertex_model,
            "openai_configured": bool(self.openai_api_key),
        }


settings = Settings.from_env()
