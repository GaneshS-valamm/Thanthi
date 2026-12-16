"""Template personalization ({{firstname}} and CSV column tags) and HTML-to-text conversion."""

from __future__ import annotations

import hashlib
import html
import re
from html.parser import HTMLParser
from typing import Any

PLACEHOLDER_PATTERN = re.compile(r"\{\{\s*([^{}|]+?)(?:\|([^{}]*))?\s*\}\}")
SPINTAX_PATTERN = re.compile(r"(?<!\{)\{([^{}|]+(?:\|[^{}|]+)+)\}(?!\})")
OPTIONAL_PLACEHOLDERS = {"note", "notes", "conferencenote", "conferencenotes"}

GREETING_VARIANTS = ("Dear", "Hi", "Hello", "Good day")
OPENING_VARIANTS = (
    "Thank you so much for stopping by and connecting with us at the",
    "It was wonderful meeting and speaking with you at the",
    "We truly enjoyed connecting with you at the",
    "Thank you for taking the time to connect with our team at the",
)
STALL_OPENING_VARIANTS = (
    "Thanks for stopping by the",
    "Thank you for stopping by the",
    "Appreciate you stopping by the",
    "Great having you stop by the",
)
CLOSING_VARIANTS = (
    "Good to have met you,",
    "Great connecting with you,",
    "Pleasure meeting you,",
    "Warm regards,",
)


def _recipient_seed(recipient: dict[str, Any]) -> int:
    key = f"{recipient.get('row_index', '')}:{str(recipient.get('email', '')).strip().lower()}"
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big")


def apply_spintax(text: str, seed: int) -> str:
    """Resolve {option A|option B|option C} spintax deterministically per recipient."""
    idx_counter = 0

    def _pick(match: re.Match[str]) -> str:
        nonlocal idx_counter
        options = [opt.strip() for opt in match.group(1).split("|") if opt.strip()]
        if not options:
            return match.group(0)
        choice = options[(seed + idx_counter * 7) % len(options)]
        idx_counter += 1
        return choice

    return SPINTAX_PATTERN.sub(_pick, text or "")


def apply_greeting_variation(html_template: str, recipient: dict[str, Any]) -> str:
    """Vary the opening greeting and default intro line deterministically per recipient."""
    seed = _recipient_seed(recipient)
    greeting = GREETING_VARIANTS[seed % len(GREETING_VARIANTS)]
    opening = OPENING_VARIANTS[(seed >> 8) % len(OPENING_VARIANTS)]
    stall_opening = STALL_OPENING_VARIANTS[(seed >> 8) % len(STALL_OPENING_VARIANTS)]
    closing = CLOSING_VARIANTS[(seed >> 16) % len(CLOSING_VARIANTS)]

    updated = re.sub(
        r"\b(?:Dear|Hi|Hello|Good day)\b(?=\s+(?:\{\{\s*(?:firstname|first_name|first name)(?:\|[^{}]*)?\s*\}\}|[A-Z]))",
        greeting,
        html_template or "",
        count=1,
    )
    updated = updated.replace(OPENING_VARIANTS[0], opening, 1)
    updated = updated.replace(STALL_OPENING_VARIANTS[0], stall_opening, 1)
    updated = updated.replace(CLOSING_VARIANTS[0], closing, 1)
    return updated
EMPTY_NOTE_BLOCK_PATTERN = re.compile(
    r"<(p|div)(?:\s[^>]*)?>\s*(?:\{\{\s*(?:note|notes)\s*\}\}|&nbsp;|\s|<br\s*/?>)*\s*</\1>",
    re.IGNORECASE,
)


def _build_lookup(recipient: dict[str, Any]) -> dict[str, str]:
    """Build case-insensitive and whitespace/underscore-tolerant variable lookup."""
    lookup: dict[str, str] = {}

    def add_key(key: str, value: str) -> None:
        norm = key.strip().lower()
        if not norm:
            return
        lookup.setdefault(norm, value)
        compact = re.sub(r"[\s_-]+", "", norm)
        lookup.setdefault(compact, value)

    data = recipient.get("data") or {}
    if isinstance(data, dict):
        for k, v in data.items():
            add_key(str(k), "" if v is None else str(v).strip())

    # Canonical aliases from mapped columns always take precedence
    if "firstname" in recipient and recipient["firstname"] is not None:
        fname = str(recipient["firstname"]).strip()
        lookup["firstname"] = fname
        lookup["first_name"] = fname
        lookup["first name"] = fname

    if "email" in recipient and recipient["email"] is not None:
        email = str(recipient["email"]).strip()
        lookup["email"] = email

    if "note" in recipient and recipient["note"] is not None:
        note = str(recipient["note"]).strip()
        lookup["note"] = note
        lookup["notes"] = note

    if not lookup.get("company"):
        for alias in (
            "companyaccount",
            "companyname",
            "organization",
            "organisation",
            "org",
            "accountname",
            "account",
            "employer",
        ):
            if lookup.get(alias):
                lookup["company"] = lookup[alias]
                break

    return lookup


def render_string(template: str, recipient: dict[str, Any], escape_html: bool = False) -> tuple[str, list[str]]:
    """Substitute {{variable}} or {{variable|fallback}} placeholders."""
    lookup = _build_lookup(recipient)
    unresolved: list[str] = []

    raw_template = template or ""
    if escape_html and not lookup.get("note"):
        # Remove paragraphs/divs that only contain an optional {{note}} when note is blank
        raw_template = re.sub(
            r"<(p|div)(?:\s[^>]*)?>\s*\{\{\s*(?:note|notes)\s*\}\}\s*(?:<br\s*/?>)?\s*</\1>",
            "",
            raw_template,
            flags=re.IGNORECASE,
        )

    def replace_match(match: re.Match[str]) -> str:
        raw_key = match.group(1).strip()
        fallback = match.group(2)
        norm_key = raw_key.lower()
        compact_key = re.sub(r"[\s_-]+", "", norm_key)

        val = lookup.get(norm_key)
        if val is None:
            val = lookup.get(compact_key)

        if val is None or val == "":
            if fallback is not None:
                val = fallback
            else:
                if compact_key not in OPTIONAL_PLACEHOLDERS and raw_key not in unresolved:
                    unresolved.append(raw_key)
                val = ""

        return html.escape(val) if escape_html else val

    rendered = PLACEHOLDER_PATTERN.sub(replace_match, raw_template)
    return rendered, unresolved


class _HTMLToTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._in_href: str | None = None
        self._link_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in {"p", "div", "section", "blockquote", "h1", "h2", "h3", "h4"}:
            if self.parts and not self.parts[-1].endswith("\n"):
                self.parts.append("\n")
        elif tag == "br":
            self.parts.append("\n")
        elif tag == "li":
            self.parts.append("\n• ")
        elif tag == "a":
            attr_map = dict(attrs)
            self._in_href = attr_map.get("href")
            self._link_text = []

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in {"p", "div", "section", "blockquote", "h1", "h2", "h3", "h4", "ul", "ol"}:
            if self.parts and not self.parts[-1].endswith("\n\n"):
                self.parts.append("\n")
        elif tag == "a":
            text = "".join(self._link_text).strip()
            href = (self._in_href or "").strip()
            if href and href != text and href != f"mailto:{text}":
                self.parts.append(f"{text} ({href})" if text else href)
            else:
                self.parts.append(text)
            self._in_href = None
            self._link_text = []

    def handle_data(self, data: str) -> None:
        if self._in_href is not None:
            self._link_text.append(data)
        else:
            self.parts.append(data)


def html_to_text(html_content: str) -> str:
    """Convert rendered HTML email body into a clean plain-text alternative."""
    parser = _HTMLToTextParser()
    parser.feed(html_content or "")
    parser.close()
    text = "".join(parser.parts)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def render_email(
    subject_template: str,
    html_template: str,
    recipient: dict[str, Any],
    vary_greeting: bool = False,
) -> dict[str, Any]:
    """Render personalized subject, HTML body, and plain-text body for one recipient."""
    seed = _recipient_seed(recipient)
    subject_src = apply_spintax(subject_template, seed)
    body_src = apply_spintax(html_template, seed + 3)
    if vary_greeting:
        body_src = apply_greeting_variation(body_src, recipient)

    subject, subject_missing = render_string(subject_src, recipient, escape_html=False)
    html_body, body_missing = render_string(body_src, recipient, escape_html=True)
    text_body = html_to_text(html_body)

    missing: list[str] = []
    for key in subject_missing + body_missing:
        if key not in missing:
            missing.append(key)

    return {
        "subject": subject.strip(),
        "html": html_body,
        "text": text_body,
        "missing_placeholders": missing,
    }
