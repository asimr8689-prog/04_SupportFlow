"""Redaction helpers and password hashing (standard library only)."""

import hashlib
import hmac
import re
import secrets

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(r"(?<![\w-])\+?\d[\d ()-]{8,}\d(?![\w-])")
CARD_RE = re.compile(r"(?<![\w-])(?:\d[ -]?){13,19}(?![\w-])")
SECRET_RE = re.compile(
    r"(?i)\b(password|passcode|api[_ -]?key|secret|token)(\s*(?:is|[:=])\s*)(\S+)"
)


def _luhn_ok(digits: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char)
        if index % 2:
            value = value * 2 - 9 if value > 4 else value * 2
        total += value
    return total % 10 == 0


def mask_sensitive(text: str) -> str:
    """Mask card numbers and disclosed secrets. Applied to customer text before storage."""

    def card(match: re.Match) -> str:
        raw = match.group(0)
        digits = re.sub(r"\D", "", raw)
        if 13 <= len(digits) <= 19 and _luhn_ok(digits):
            tail = " " if raw.endswith(" ") else ""
            return f"[card ending {digits[-4:]}]{tail}"
        return raw

    return SECRET_RE.sub(r"\1\2[redacted]", CARD_RE.sub(card, text))


def redact(text: str) -> str:
    """Stronger redaction for anything leaving the system (logs, external AI)."""
    text = mask_sensitive(text)
    return PHONE_RE.sub("[phone]", EMAIL_RE.sub("[email]", text))


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt, digest = stored.split("$")
        if scheme != "scrypt":
            return False
        actual = hashlib.scrypt(
            password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1, dklen=32
        )
        return hmac.compare_digest(actual.hex(), digest)
    except (ValueError, TypeError):
        return False
