"""Application configuration loaded from environment variables and optional .secrets file."""

from __future__ import annotations

import base64
import binascii
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values, load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _decode_b64(encoded: str) -> str:
    raw = encoded.strip()
    if not raw:
        return ""
    try:
        return base64.b64decode(raw.encode("ascii"), validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError) as exc:
        raise ValueError("Invalid Base64 value in SMTP_PASSWORD_B64 / .secrets.") from exc


def _load_secrets_dict() -> dict[str, str]:
    candidates: list[Path] = []
    custom = os.getenv("SECRETS_FILE", "").strip()
    if custom:
        candidates.append(Path(custom))
    candidates.extend([BASE_DIR / ".secrets", Path("/etc/secrets/.secrets")])

    for path in candidates:
        if path.is_file():
            return {k: v for k, v in dotenv_values(path).items() if v is not None}
    return {}


def _resolve_secret(env_key: str, b64_key: str, secrets: dict[str, str]) -> str:
    direct_env = os.getenv(env_key, "")
    if direct_env:
        return direct_env
    b64_env = os.getenv(b64_key, "").strip()
    if b64_env:
        return _decode_b64(b64_env)
    b64_file = secrets.get(b64_key, "").strip()
    if b64_file:
        return _decode_b64(b64_file)
    return secrets.get(env_key, "")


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
        secrets = _load_secrets_dict()
        return cls(
            default_from_name=os.getenv("DEFAULT_FROM_NAME", "Virtualizing Humans"),
            default_from_email=os.getenv("DEFAULT_FROM_EMAIL", "askus@virtualizinghumans.ai"),
            default_reply_to=os.getenv("DEFAULT_REPLY_TO", "askus@virtualizinghumans.ai"),
            mail_provider=os.getenv("MAIL_PROVIDER", "smtp").strip().lower() or "smtp",
            smtp_host=os.getenv("SMTP_HOST", "smtp.hostinger.com").strip(),
            smtp_port=_parse_int(os.getenv("SMTP_PORT"), 465),
            smtp_username=os.getenv("SMTP_USERNAME", "askus@virtualizinghumans.ai").strip(),
            smtp_password=_resolve_secret("SMTP_PASSWORD", "SMTP_PASSWORD_B64", secrets),
            smtp_use_tls=_parse_bool(os.getenv("SMTP_USE_TLS"), False),
            smtp_use_ssl=_parse_bool(os.getenv("SMTP_USE_SSL"), True),
            resend_api_key=_resolve_secret("RESEND_API_KEY", "RESEND_API_KEY_B64", secrets).strip(),
            sendgrid_api_key=_resolve_secret("SENDGRID_API_KEY", "SENDGRID_API_KEY_B64", secrets).strip(),
            send_delay_seconds=max(0.0, _parse_float(os.getenv("SEND_DELAY_SECONDS"), 0.5)),
            max_recipients_per_campaign=max(1, _parse_int(os.getenv("MAX_RECIPIENTS_PER_CAMPAIGN"), 500)),
            ai_provider=os.getenv("AI_PROVIDER", "auto").strip().lower() or "auto",
            gemini_api_key=_resolve_secret("GEMINI_API_KEY", "GEMINI_API_KEY_B64", secrets).strip(),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip(),
            vertex_project_id=os.getenv("VERTEX_PROJECT_ID", "").strip(),
            vertex_location=os.getenv("VERTEX_LOCATION", "us-central1").strip(),
            vertex_model=os.getenv("VERTEX_MODEL", "gemini-3.5-flash-lite").strip(),
            vertex_api_key=_resolve_secret("VERTEX_API_KEY", "VERTEX_API_KEY_B64", secrets).strip(),
            vertex_access_token=_resolve_secret("VERTEX_ACCESS_TOKEN", "VERTEX_ACCESS_TOKEN_B64", secrets).strip(),
            openai_api_key=_resolve_secret("OPENAI_API_KEY", "OPENAI_API_KEY_B64", secrets).strip(),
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
