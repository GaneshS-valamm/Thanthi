"""CSV parsing, column detection, and recipient validation."""

from __future__ import annotations

import csv
import io
import re
from typing import Any

EMAIL_REGEX = re.compile(r"^[^@\s,;<>()\[\]\\\"']+@[^@\s,;<>()\[\]\\\"']+\.[^@\s,;<>()\[\]\\\"']{2,}$")

EMAIL_CANDIDATES = {
    "email",
    "e-mail",
    "email_address",
    "email address",
    "mail",
    "recipient",
    "recipient_email",
    "work_email",
    "work email",
}

FIRSTNAME_CANDIDATES = {
    "firstname",
    "first_name",
    "first name",
    "fname",
    "given_name",
    "given name",
    "first",
}

FULLNAME_CANDIDATES = {
    "full_name",
    "fullname",
    "full name",
    "contact_name",
    "contact name",
    "lead_name",
    "lead name",
    "person_name",
    "person name",
    "name",
}

COMPANY_CANDIDATES = {
    "company",
    "company_account",
    "company account",
    "company_name",
    "company name",
    "organization",
    "organisation",
    "org",
    "account",
    "account_name",
    "employer",
}

HONORIFIC_PREFIXES = {"mr", "mr.", "mrs", "mrs.", "ms", "ms.", "dr", "dr.", "prof", "prof."}


def is_fullname_header(header: str | None) -> bool:
    if not header:
        return False
    norm = normalize_header(header)
    return norm in FULLNAME_CANDIDATES or ("full" in norm and "name" in norm)


def extract_first_name(raw_value: str, from_fullname: bool = False) -> str:
    val = re.sub(r"\s+", " ", (raw_value or "").strip())
    if not val:
        return ""
    if not from_fullname:
        return val
    parts = [p for p in val.split(" ") if p]
    while parts and parts[0].lower() in HONORIFIC_PREFIXES:
        parts.pop(0)
    return parts[0] if parts else val

NOTE_CANDIDATES = {
    "note",
    "notes",
    "conference_note",
    "conference_notes",
    "conference note",
    "conference notes",
    "meeting_note",
    "meeting_notes",
    "meeting note",
    "meeting notes",
    "gitex_note",
    "gitex_notes",
    "dubai_notes",
    "remarks",
}


def decode_csv_bytes(raw_bytes: bytes) -> str:
    """Decode CSV bytes safely handling UTF-8 BOM and common Windows encodings."""
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw_bytes.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("utf-8", errors="replace")


def normalize_header(header: str) -> str:
    return re.sub(r"\s+", " ", header.strip().lower())


def is_valid_email(email: str) -> bool:
    return bool(EMAIL_REGEX.match(email.strip()))


def detect_column(headers: list[str], candidates: set[str], fallback_substring: str) -> str | None:
    normalized = {h: normalize_header(h) for h in headers}
    for h, norm in normalized.items():
        if norm in candidates:
            return h
    for h, norm in normalized.items():
        if fallback_substring in norm:
            return h
    return None


def parse_csv_text(
    csv_text: str,
    email_column: str | None = None,
    firstname_column: str | None = None,
    note_column: str | None = None,
) -> dict[str, Any]:
    """Parse CSV text and return structured recipients and validation summary."""
    cleaned_text = csv_text.lstrip("\ufeff").strip()
    if not cleaned_text:
        raise ValueError("The uploaded CSV is empty.")

    sample = cleaned_text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel

    reader = csv.reader(io.StringIO(cleaned_text), dialect=dialect)
    all_rows = [row for row in reader if any(cell.strip() for cell in row)]
    if not all_rows:
        raise ValueError("The uploaded CSV contains no rows.")

    first_row = all_rows[0]
    headerless = any(is_valid_email(cell.strip()) for cell in first_row)

    if headerless:
        max_cols = max(len(r) for r in all_rows)
        email_idx = next((i for i, c in enumerate(first_row) if is_valid_email(c.strip())), None)
        fn_idx = next((i for i in range(max_cols) if i != email_idx), None)
        headers = []
        used_names: set[str] = set()
        for idx in range(max_cols):
            sample_val = first_row[idx].strip() if idx < len(first_row) else ""
            if idx == email_idx:
                name = "email"
            elif idx == fn_idx:
                name = "firstname"
            elif len(sample_val) > 55 and "notes" not in used_names:
                name = "notes"
            elif "company" not in used_names:
                name = "company"
            elif "notes" not in used_names:
                name = "notes"
            else:
                name = f"column_{idx + 1}"
            used_names.add(name)
            headers.append(name)
        data_rows = all_rows
    else:
        raw_headers = first_row
        headers = []
        seen_headers: dict[str, int] = {}
        for idx, h in enumerate(raw_headers):
            base = h.strip() or f"column_{idx + 1}"
            if base in seen_headers:
                seen_headers[base] += 1
                base = f"{base}_{seen_headers[base]}"
            else:
                seen_headers[base] = 1
            headers.append(base)
        data_rows = all_rows[1:]

    detected_email = email_column if email_column in headers else detect_column(headers, EMAIL_CANDIDATES, "email")
    detected_firstname = (
        firstname_column
        if firstname_column in headers
        else detect_column(headers, FIRSTNAME_CANDIDATES, "first")
    )
    if detected_firstname is None:
        detected_firstname = detect_column(headers, FULLNAME_CANDIDATES, "name")
    detected_company = detect_column(headers, COMPANY_CANDIDATES, "company")
    detected_note = (
        note_column
        if note_column in headers
        else detect_column(headers, NOTE_CANDIDATES, "note")
    )
    take_first_word = is_fullname_header(detected_firstname)

    rows: list[dict[str, Any]] = []
    seen_emails: set[str] = set()
    valid_count = 0
    invalid_count = 0
    duplicate_count = 0
    missing_firstname_count = 0
    with_note_count = 0

    for row_num, raw_row in enumerate(data_rows, start=1):
        row_data: dict[str, str] = {}
        for col_idx, header in enumerate(headers):
            val = raw_row[col_idx].strip() if col_idx < len(raw_row) else ""
            row_data[header] = val

        email_val = row_data.get(detected_email, "").strip() if detected_email else ""
        raw_fn_val = row_data.get(detected_firstname, "").strip() if detected_firstname else ""
        firstname_val = extract_first_name(raw_fn_val, from_fullname=take_first_word)
        note_val = row_data.get(detected_note, "").strip() if detected_note else ""
        if note_val:
            with_note_count += 1

        warnings: list[str] = []
        valid_email = bool(email_val) and is_valid_email(email_val)
        is_duplicate = False

        if not email_val:
            warnings.append("Missing email")
        elif not valid_email:
            warnings.append("Invalid email format")
        else:
            lowered = email_val.lower()
            if lowered in seen_emails:
                is_duplicate = True
                warnings.append("Duplicate email")
            else:
                seen_emails.add(lowered)

        if not firstname_val:
            warnings.append("Missing first name")
            missing_firstname_count += 1

        is_sendable = valid_email and not is_duplicate
        if is_sendable:
            valid_count += 1
        elif is_duplicate:
            duplicate_count += 1
        else:
            invalid_count += 1

        rows.append(
            {
                "row_index": row_num,
                "email": email_val,
                "firstname": firstname_val,
                "note": note_val,
                "valid": is_sendable,
                "duplicate": is_duplicate,
                "warnings": warnings,
                "data": row_data,
            }
        )

    return {
        "headers": headers,
        "detected_email_column": detected_email,
        "detected_firstname_column": detected_firstname,
        "detected_company_column": detected_company,
        "detected_note_column": detected_note,
        "rows": rows,
        "summary": {
            "total": len(rows),
            "valid": valid_count,
            "invalid": invalid_count,
            "duplicates": duplicate_count,
            "missing_firstname": missing_firstname_count,
            "with_note": with_note_count,
        },
    }
