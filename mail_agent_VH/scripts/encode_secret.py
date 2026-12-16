"""Encode a password into Base64 and save it to .secrets without echoing it to the terminal."""

from __future__ import annotations

import base64
import getpass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SECRETS_PATH = ROOT_DIR / ".secrets"


def save_encoded_secret(key_name: str, secret_value: str, secrets_path: Path = SECRETS_PATH) -> None:
    encoded = base64.b64encode(secret_value.encode("utf-8")).decode("ascii")
    existing_lines: list[str] = []
    if secrets_path.exists():
        existing_lines = secrets_path.read_text(encoding="utf-8").splitlines()

    updated_lines: list[str] = []
    replaced = False
    for line in existing_lines:
        if line.strip().startswith(f"{key_name}="):
            updated_lines.append(f"{key_name}={encoded}")
            replaced = True
        else:
            updated_lines.append(line)

    if not replaced:
        if not updated_lines:
            updated_lines.append("# Local encoded secrets (git-ignored; never commit to Git)")
        updated_lines.append(f"{key_name}={encoded}")

    secrets_path.write_text("\n".join(updated_lines) + "\n", encoding="utf-8")


def main() -> None:
    import sys

    key_name = sys.argv[1].strip() if len(sys.argv) > 1 else "SMTP_PASSWORD_B64"
    label = "Hostinger SMTP password" if key_name == "SMTP_PASSWORD_B64" else key_name
    pw = getpass.getpass(f"Enter {label} (input hidden): ")
    if not pw:
        print("Aborted: secret cannot be empty.")
        raise SystemExit(1)

    confirm = getpass.getpass(f"Confirm {label}: ")
    if pw != confirm:
        print("Aborted: values did not match.")
        raise SystemExit(1)

    save_encoded_secret(key_name, pw)
    print(f"Saved encoded {key_name} to {SECRETS_PATH.name}.")


if __name__ == "__main__":
    main()
