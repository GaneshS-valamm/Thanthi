"""Application configuration loaded from environment variables and optional .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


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
            default_from_name=os.getenv("DEFAULT_FROM_NAME", "Virtualizing Humans"),
            default_from_email=os.getenv("DEFAULT_FROM_EMAIL", "askus@virtualizinghumans.ai"),
            default_reply_to=os.getenv("DEFAULT_REPLY_TO", "askus@virtualizinghumans.ai"),
            mail_provider=os.getenv("MAIL_PROVIDER", "smtp").strip().lower() or "smtp",
            smtp_host=os.getenv("SMTP_HOST", "smtp.hostinger.com").strip(),
            smtp_port=_parse_int(os.getenv("SMTP_PORT"), 465),
            smtp_username=os.getenv("SMTP_USERNAME", "askus@virtualizinghumans.ai").strip(),
            smtp_password=os.getenv("SMTP_PASSWORD", ""),
            smtp_use_tls=_parse_bool(os.getenv("SMTP_USE_TLS"), False),
            smtp_use_ssl=_parse_bool(os.getenv("SMTP_USE_SSL"), True),
            resend_api_key=os.getenv("RESEND_API_KEY", "").strip(),
            sendgrid_api_key=os.getenv("SENDGRID_API_KEY", "").strip(),
            send_delay_seconds=max(0.0, _parse_float(os.getenv("SEND_DELAY_SECONDS"), 0.5)),
            max_recipients_per_campaign=max(1, _parse_int(os.getenv("MAX_RECIPIENTS_PER_CAMPAIGN"), 500)),
            ai_provider=os.getenv("AI_PROVIDER", "auto").strip().lower() or "auto",
            gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip(),
            vertex_project_id=os.getenv("VERTEX_PROJECT_ID", "").strip(),
            vertex_location=os.getenv("VERTEX_LOCATION", "us-central1").strip(),
            vertex_model=os.getenv("VERTEX_MODEL", "gemini-3.5-flash-lite").strip(),
            vertex_api_key=os.getenv("VERTEX_API_KEY", "").strip(),
            vertex_access_token=os.getenv("VERTEX_ACCESS_TOKEN", "").strip(),
            openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
            openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip(),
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
