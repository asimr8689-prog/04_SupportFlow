import math

from .errors import ValidationError
from .privacy import EMAIL_RE


def text(value, field: str, limit: int, required: bool = True) -> str:
    if value is None and not required:
        return ""
    if not isinstance(value, str) or (required and not value.strip()):
        raise ValidationError(f"{field} is required and must be text.")
    value = value.strip()
    if len(value) > limit:
        raise ValidationError(f"{field} must be at most {limit} characters.")
    return value


def choice(value, field: str, allowed) -> str:
    if value not in allowed:
        raise ValidationError(f"{field} must be one of: {', '.join(allowed)}.")
    return value


def email(value) -> str:
    value = text(value, "email", 254).lower()
    if not EMAIL_RE.fullmatch(value):
        raise ValidationError("A valid email address is required.")
    return value


def tags(value) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > 20:
        raise ValidationError("tags must be a list of at most 20 items.")
    return list(dict.fromkeys(text(v, "tag", 40).lower() for v in value))


def approval_payload(kind: str, payload, complete: bool) -> dict:
    """Validate a proposed action. `complete` is required before it can be approved."""
    if not isinstance(payload, dict):
        raise ValidationError("payload must be an object.")
    allowed = {
        "send_reply": {"body"},
        "refund": {"amount", "currency", "order_id", "note"},
        "cancellation": {"subject_of_cancellation", "order_id", "note"},
        "account_change": {"change", "note"},
    }[kind]
    if set(payload) - allowed:
        raise ValidationError(f"{kind} payload allows only: {', '.join(sorted(allowed))}.")
    clean = {}
    for key, value in payload.items():
        if key == "amount":
            if (
                isinstance(value, bool)
                or not isinstance(value, int | float)
                or not math.isfinite(value)
                or not 0 < value <= 1_000_000
            ):
                raise ValidationError("amount must be a positive number.")
            clean[key] = round(float(value), 2)
        else:
            clean[key] = text(value, key, 5000 if key == "body" else 500)
    if kind == "send_reply" and "body" not in clean:
        raise ValidationError("send_reply requires a body.")
    if complete:
        needed = {
            "send_reply": ("body",),
            "refund": ("amount", "currency"),
            "cancellation": ("subject_of_cancellation",),
            "account_change": ("change",),
        }[kind]
        missing = [k for k in needed if k not in clean]
        if missing:
            raise ValidationError(f"Add {', '.join(missing)} before approving.")
        if "[agent:" in clean.get("body", "").lower():
            raise ValidationError("Remove the agent placeholder before approving the reply.")
    return clean
