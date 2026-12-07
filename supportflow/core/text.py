import math
import re
from collections import Counter

STOPWORDS = frozenset(
    """a an and are as at be been but by can could did do does for from had has have
hello hi how i if in into is it its just me my no not of on or our please so thank thanks that the
their them there these they this to too us was we were what when where which who why will with would
you your am im ive get got also very really still any some one two about after again all because
before being both here more most other out over same than then up down""".split()
)
TOKEN_RE = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
SYNONYMS = {
    "parcel": "package",
    "delivery": "ship",
    "delivered": "ship",
    "shipment": "ship",
    "shipping": "ship",
    "shipped": "ship",
    "invoice": "bill",
    "billing": "bill",
    "charged": "charge",
    "login": "signin",
    "logon": "signin",
    "reimbursement": "refund",
}


def normalise(text: str) -> str:
    return text.lower().replace("’", "'")


def stem(word: str) -> str:
    word = SYNONYMS.get(word, word)
    for suffix in ("ing", "ed", "es", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix) and not word.endswith("ss"):
            word = word[: -len(suffix)]
            break
    if len(word) > 4 and word.endswith("e"):
        word = word[:-1]
    return word


def tokens(text: str) -> list[str]:
    return [stem(w) for w in TOKEN_RE.findall(normalise(text)) if w not in STOPWORDS and len(w) > 1]


def cosine(a: str, b: str) -> float:
    left, right = Counter(tokens(a)), Counter(tokens(b))
    if not left or not right:
        return 0.0
    dot = sum(count * right[term] for term, count in left.items())
    norm = math.sqrt(sum(v * v for v in left.values()) * sum(v * v for v in right.values()))
    return dot / norm


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def truncate(text: str, limit: int) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rsplit(" ", 1)[0] + "…"
