"""Deterministic, explainable ticket analysis. No model downloads, no network."""

import re

from .constants import CATEGORIES, PRIORITIES
from .text import normalise, sentences, truncate

CATEGORY_TERMS = {
    "billing": {
        "invoice": 3,
        "charged": 3,
        "charge": 2,
        "billing": 3,
        "payment": 2,
        "refund": 1.5,
        "credit card": 2,
        "subscription": 1.5,
        "price": 1,
        "overcharged": 3,
        "receipt": 2,
    },
    "technical": {
        "error": 3,
        "bug": 3,
        "crash": 3,
        "crashes": 3,
        "not working": 2.5,
        "broken": 1.5,
        "slow": 1.5,
        "install": 2,
        "update": 1,
        "app": 1,
        "website": 1,
        "sync": 2,
        "firmware": 3,
        "outage": 3,
        "server": 2,
        "connect": 1.5,
    },
    "account": {
        "password": 3,
        "login": 3,
        "log in": 3,
        "sign in": 3,
        "account": 1.5,
        "locked out": 3,
        "email address": 2,
        "profile": 2,
        "two-factor": 3,
        "verification code": 3,
        "hacked": 2,
    },
    "shipping": {
        "shipping": 3,
        "delivery": 3,
        "delivered": 2.5,
        "package": 2.5,
        "parcel": 2.5,
        "tracking": 3,
        "courier": 3,
        "shipment": 3,
        "arrived": 1.5,
        "address": 1,
    },
    "returns": {
        "return": 3,
        "exchange": 3,
        "replacement": 2,
        "damaged": 2.5,
        "defective": 2.5,
        "send it back": 3,
        "wrong item": 3,
        "warranty": 2,
        "rma": 3,
    },
    "general": {
        "question": 1,
        "information": 1.5,
        "opening hours": 3,
        "feedback": 1.5,
        "suggestion": 1.5,
    },
}
NEGATIVE = {
    "angry": 2,
    "furious": 3,
    "terrible": 2.5,
    "awful": 2.5,
    "horrible": 2.5,
    "worst": 3,
    "unacceptable": 3,
    "disappointed": 2,
    "disappointing": 2,
    "frustrated": 2,
    "frustrating": 2,
    "annoyed": 1.5,
    "upset": 1.5,
    "useless": 2.5,
    "ridiculous": 2.5,
    "scam": 3,
    "hate": 2.5,
    "broken": 1,
    "damaged": 1,
    "never": 0.5,
    "poor": 1.5,
    "fed up": 2.5,
    "complaint": 1.5,
}
POSITIVE = {
    "thank you": 1,
    "thanks": 0.5,
    "great": 2,
    "excellent": 2.5,
    "love": 2,
    "happy": 2,
    "appreciate": 1.5,
    "helpful": 2,
    "amazing": 2.5,
    "good": 1,
    "perfect": 2,
}
NEGATORS = ("not", "no", "never", "don't", "dont", "isn't", "wasn't", "without", "cannot", "can't")
INTENT_PATTERNS = {
    "refund_request": [r"\brefund\b", r"money back", r"\breimburse"],
    "cancellation_request": [r"\bcancel(?:l?ing|l?ation)?\b", r"\bterminate my\b"],
    "return_request": [
        r"\breturn(?:ing)? (?:it|this|the|my)\b",
        r"send (?:it|this) back",
        r"\bexchange\b",
        r"\breplacement\b",
    ],
    "complaint": [
        r"\bcomplain(?:t|ing)?\b",
        r"unacceptable",
        r"very (?:disappointed|unhappy)",
        r"worst (?:service|experience)",
    ],
    "escalation_request": [
        r"\bescalate\b",
        r"(?:speak|talk) (?:to|with) (?:a |your )?(?:manager|"
        r"supervisor|human|real person)",
        r"\bmanager\b",
    ],
    "account_change": [
        r"(?:change|update|reset|delete|close) (?:my|the) (?:account|email|"
        r"password|address|payment method)"
    ],
    "status_inquiry": [r"where is (?:my|the)", r"\bstatus of\b", r"any update", r"when will"],
    "technical_issue": [r"\berror\b", r"\bcrash", r"not working", r"doesn't work", r"\bbug\b"],
    "feedback": [r"\bfeedback\b", r"\bsuggestion\b", r"just wanted to say"],
}
URGENT_TERMS = {
    "urgent": 3,
    "urgently": 3,
    "asap": 3,
    "immediately": 2.5,
    "emergency": 4,
    "outage": 4,
    "production is down": 5,
    "system is down": 5,
    "hacked": 5,
    "fraud": 5,
    "unauthorized": 4,
    "unauthorised": 4,
    "data breach": 5,
    "charged twice": 2.5,
    "locked out": 2,
    "cannot access": 2,
    "can't access": 2,
    "today": 1,
    "deadline": 2,
    "not working": 1,
}
RISK_TERMS = {
    "security": ("hacked", "fraud", "unauthorized", "unauthorised", "data breach", "stolen"),
    "legal": ("lawyer", "legal action", "lawsuit", "chargeback", "ombudsman", "trading standards"),
    "safety": ("caught fire", "smoke", "electric shock", "injured", "overheating"),
}
PRODUCTS = (
    "SmartHub",
    "AirSensor",
    "PowerDock",
    "CloudSync",
    "FitBand",
    "HomeCam",
    "Premium Plan",
    "Basic Plan",
    "Business Plan",
)
ORDER_RE = re.compile(
    r"\bORD[- ]?(\d{4,10})\b|\border\s*(?:number|no\.?|id|#)?\s*[:#]?\s*(\d{4,10})\b", re.I
)
SKU_RE = re.compile(r"\bSKU[- ]?[A-Z0-9]{3,12}\b", re.I)
TRACKING_RE = re.compile(r"\bTRK[A-Z0-9]{6,20}\b", re.I)
INVOICE_RE = re.compile(r"\bINV[- ]?\d{3,10}\b", re.I)
AMOUNT_RE = re.compile(
    r"(?:[$£€]\s?\d+(?:,\d{3})*(?:\.\d{2})?|\b\d+(?:\.\d{2})?\s?(?:USD|EUR|GBP)\b)"
)
DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")


def _negated(text: str, start: int) -> bool:
    clause = re.split(r"[.!?,;]|\bbut\b", text[:start])[-1]
    return any(word in NEGATORS for word in clause.split()[-4:])


def _hits(text: str, lexicon: dict, check_negation: bool = False) -> list[tuple[str, float]]:
    found = []
    for term, weight in lexicon.items():
        for match in re.finditer(rf"(?<![a-z]){re.escape(term)}(?![a-z])", text):
            if check_negation and _negated(text, match.start()):
                continue
            found.append((term, weight))
            break
    return found


def classify_category(subject: str, body: str) -> dict:
    text, head = normalise(f"{subject}\n{body}"), normalise(subject)
    scores, matched = {}, {}
    for category in CATEGORIES:
        hits = _hits(text, CATEGORY_TERMS[category])
        scores[category] = sum(w for _, w in hits) + sum(
            w * 0.5 for _, w in _hits(head, CATEGORY_TERMS[category])
        )
        matched[category] = [t for t, _ in hits]
    best = max(CATEGORIES, key=lambda c: scores[c])
    if scores[best] <= 0:
        return {
            "value": "general",
            "confidence": 0.3,
            "reasons": ["No category keywords matched; defaulted to general."],
        }
    ordered = sorted(scores.values(), reverse=True)
    margin = (ordered[0] - ordered[1]) / ordered[0]
    strength = min(ordered[0] / 8, 1)
    return {
        "value": best,
        "confidence": round(min(0.35 + 0.35 * margin + 0.27 * strength, 0.97), 2),
        "reasons": [f"Matched {best} terms: {', '.join(matched[best])}."],
    }


def analyse_sentiment(body: str) -> dict:
    text = normalise(body)
    negative, positive = _hits(text, NEGATIVE, True), _hits(text, POSITIVE, True)
    score = sum(w for _, w in positive) - sum(w for _, w in negative)
    if body.count("!") >= 3 and score <= 0:
        score -= 1
    value = "negative" if score <= -1.5 else "positive" if score >= 1.5 else "neutral"
    reasons = []
    if negative:
        reasons.append("Negative wording: " + ", ".join(t for t, _ in negative) + ".")
    if positive:
        reasons.append("Positive wording: " + ", ".join(t for t, _ in positive) + ".")
    confidence = 0.55 if not reasons else min(0.55 + 0.08 * abs(score), 0.95)
    return {
        "value": value,
        "score": round(score, 2),
        "confidence": round(confidence, 2),
        "reasons": reasons or ["No strong sentiment wording found."],
    }


def detect_intents(body: str) -> list[dict]:
    text = normalise(body)
    found = []
    for intent, patterns in INTENT_PATTERNS.items():
        for pattern in patterns:
            match = next(
                (m for m in re.finditer(pattern, text) if not _negated(text, m.start())), None
            )
            if match:
                found.append(
                    {"intent": intent, "confidence": 0.85, "reason": f"Phrase '{match.group(0)}'."}
                )
                break
    return found


def extract_entities(text: str) -> dict:
    def unique(values):
        return list(dict.fromkeys(values))

    lowered = text.lower()
    return {
        "order_ids": unique(f"ORD-{a or b}" for a, b in ORDER_RE.findall(text)),
        "products": [p for p in PRODUCTS if re.search(rf"\b{re.escape(p.lower())}\b", lowered)],
        "skus": unique(m.upper().replace(" ", "-") for m in SKU_RE.findall(text)),
        "tracking_numbers": unique(m.upper() for m in TRACKING_RE.findall(text)),
        "invoice_ids": unique(m.upper().replace(" ", "-") for m in INVOICE_RE.findall(text)),
        "amounts": unique(AMOUNT_RE.findall(text)),
        "dates": unique(DATE_RE.findall(text)),
    }


def assess_priority(
    text: str, sentiment: str, intents: list[str], customer_type: str, risks: list[str]
) -> tuple[dict, dict]:
    hits = _hits(normalise(text), URGENT_TERMS, True)
    score = sum(w for _, w in hits)
    reasons = [f"Urgency wording: {', '.join(t for t, _ in hits)}."] if hits else []
    if risks:
        score += 5 if {"security", "safety"} & set(risks) else 3
        reasons.append(f"Risk indicators: {', '.join(risks)}.")
    urgency = (
        "critical"
        if score >= 6
        else "high"
        if score >= 3
        else "medium"
        if score >= 1 or intents
        else "low"
    )
    level = {"low": 0, "medium": 1, "high": 2, "critical": 3}[urgency]
    priority_reasons = [f"Urgency is {urgency}."]
    if sentiment == "negative" and level < 3:
        level += 1
        priority_reasons.append("Raised one level for negative sentiment.")
    if customer_type == "enterprise" and level < 3:
        level += 1
        priority_reasons.append("Raised one level for an enterprise customer.")
    elif customer_type == "premium" and level < 1:
        level = 1
        priority_reasons.append("Premium customers are at least medium.")
    confidence = 0.8 if hits or risks else 0.6
    return (
        {
            "value": urgency,
            "score": round(score, 2),
            "confidence": confidence,
            "reasons": reasons or ["No urgency wording found."],
        },
        {"value": PRIORITIES[level], "confidence": confidence, "reasons": priority_reasons},
    )


def analyse_ticket(
    subject: str, customer_texts: list[str], customer_type: str = "standard"
) -> dict:
    """Analyse the subject plus customer-authored text only (never agent notes)."""
    body = "\n".join(customer_texts)
    text = f"{subject}\n{body}"
    category = classify_category(subject, body)
    sentiment = analyse_sentiment(text)
    intents = detect_intents(text)
    names = [i["intent"] for i in intents]
    lowered = normalise(text)
    risks = [
        kind for kind, terms in RISK_TERMS.items() if _hits(lowered, dict.fromkeys(terms, 1), True)
    ]
    urgency, priority = assess_priority(text, sentiment["value"], names, customer_type, risks)
    flags = {
        "refund": "refund_request" in names,
        "cancellation": "cancellation_request" in names,
        "complaint": "complaint" in names or sentiment["score"] <= -4,
        "escalation": "escalation_request" in names,
    }
    human = []
    for key, label in (("refund", "Refund decisions"), ("cancellation", "Cancellations")):
        if flags[key]:
            human.append(f"{label} need a person.")
    if flags["escalation"]:
        human.append("Customer asked for escalation.")
    if "account_change" in names:
        human.append("Account changes need a person.")
    if risks:
        human.append(f"Possible {', '.join(risks)} issue.")
    if category["confidence"] < 0.5 and not (sentiment["value"] == "positive" and not intents):
        human.append("Low classification confidence.")
    if len(customer_texts) >= 4:
        human.append("Customer has followed up repeatedly.")
    entities = extract_entities(text)
    first = next(
        (s for s in sentences(customer_texts[0] if customer_texts else "") if len(s.split()) > 3),
        subject,
    )
    summary = f"{category['value'].title()}: {truncate(subject, 80)}. {truncate(first, 160)}"
    if entities["order_ids"]:
        summary += f" (Orders: {', '.join(entities['order_ids'])})"
    if len(customer_texts) > 1:
        summary += f" Latest: {truncate(customer_texts[-1], 100)}"
    return {
        "category": category,
        "urgency": urgency,
        "priority": priority,
        "sentiment": sentiment,
        "intents": intents
        or [
            {
                "intent": "general_inquiry",
                "confidence": 0.4,
                "reason": "No specific intent phrase matched.",
            }
        ],
        "entities": entities,
        "flags": flags,
        "risks": risks,
        "summary": summary,
        "needs_human": bool(human),
        "human_reasons": human,
    }
